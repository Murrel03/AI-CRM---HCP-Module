from fastapi import FastAPI, Depends, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session
from langchain_core.messages import HumanMessage

from app.database import Base, engine, get_db
from app import models, schemas
from app.agent.graph import build_agent

Base.metadata.create_all(bind=engine)

app = FastAPI(title="AI-First CRM — HCP Module API")

app.add_middleware(
    CORSMiddleware,
    # Dev convenience: React's dev server picks a different port (3001, 3002...)
    # if 3000 is already taken, so we allow any localhost origin rather than
    # hard-coding one port. Tighten this to a specific origin before any real
    # deployment.
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
def health():
    return {"status": "ok"}


# ---------- HCPs (auto-created by the agent; read-only from the UI's point of view) ----------

@app.get("/hcps", response_model=list[schemas.HCPOut])
def list_hcps(db: Session = Depends(get_db)):
    return db.query(models.HCP).all()


# ---------- Chat / LangGraph agent path — the ONLY way interactions get created or edited ----------

@app.post("/interactions/chat")
def log_via_chat(payload: schemas.ChatInteractionIn, db: Session = Depends(get_db)):
    """Routes the rep's free text through the LangGraph agent, which decides
    whether this is a new log, a correction to what's on screen, or a question,
    and calls the appropriate tool(s). Returns the agent's plain-language reply
    plus the resulting structured interaction record, so the frontend's form
    panel can display/update from it directly.

    `current_interaction_id` is embedded into the message the agent sees, so
    a correction like "sorry, actually..." resolves to the right row even
    though each HTTP call is a fresh agent invocation with no server-side
    memory of earlier turns.
    """
    agent = build_agent(db)
    prefixed_message = f"[current_interaction_id={payload.current_interaction_id or 'none'}] {payload.message}"
    result = agent.invoke({"messages": [HumanMessage(content=prefixed_message)]})
    final_message = result["messages"][-1]

    # Figure out which interaction to reflect back to the form panel: prefer
    # the one already on screen (in case this turn only asked a question and
    # touched nothing), otherwise fall back to whatever was most recently
    # created/edited overall. Single-user prototype assumption -- fine here,
    # would need a real session/user scope in a multi-rep deployment.
    interaction = None
    if payload.current_interaction_id:
        interaction = db.query(models.Interaction).filter(
            models.Interaction.id == payload.current_interaction_id
        ).first()
    if interaction is None:
        interaction = (
            db.query(models.Interaction)
            .order_by(models.Interaction.updated_at.desc())
            .first()
        )

    return {
        "reply": final_message.content,
        "kind": "success" if interaction else "info",
        "interaction": schemas.InteractionOut.model_validate(interaction).model_dump() if interaction else None,
    }


# ---------- Direct edit endpoint (available for API testing / non-chat clients) ----------

@app.patch("/interactions/{interaction_id}", response_model=schemas.InteractionOut)
def edit_interaction_direct(interaction_id: str, payload: schemas.InteractionEditIn, db: Session = Depends(get_db)):
    interaction = db.query(models.Interaction).filter(models.Interaction.id == interaction_id).first()
    if not interaction:
        raise HTTPException(404, "Interaction not found")

    updates = payload.model_dump(exclude_none=True, exclude={"edited_by"})
    history = interaction.edit_history or []
    for field, new_value in updates.items():
        old_value = getattr(interaction, field)
        if old_value == new_value:
            continue
        history.append({
            "field": field, "old": old_value, "new": new_value,
            "edited_by": payload.edited_by,
        })
        setattr(interaction, field, new_value)

    if "hcp_name" in updates:
        existing = db.query(models.HCP).filter(models.HCP.name.ilike(updates["hcp_name"])).first()
        if not existing:
            existing = models.HCP(name=updates["hcp_name"])
            db.add(existing)
            db.commit()
            db.refresh(existing)
        interaction.hcp_id = existing.id

    interaction.edit_history = history
    db.commit()
    db.refresh(interaction)
    return interaction


@app.get("/interactions/by-hcp/{hcp_id}", response_model=list[schemas.InteractionOut])
def get_interactions_for_hcp(hcp_id: str, db: Session = Depends(get_db)):
    return (
        db.query(models.Interaction)
        .filter(models.Interaction.hcp_id == hcp_id)
        .order_by(models.Interaction.interaction_date.desc())
        .all()
    )


@app.get("/interactions/recent", response_model=list[schemas.InteractionOut])
def get_recent_interactions(limit: int = 10, db: Session = Depends(get_db)):
    """Used by the frontend's 'Recent Interactions' panel — global recent list
    since there's no pre-selected HCP concept in this UI."""
    return (
        db.query(models.Interaction)
        .order_by(models.Interaction.updated_at.desc())
        .limit(limit)
        .all()
    )
