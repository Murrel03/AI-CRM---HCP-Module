"""
Five tools the LangGraph agent can call. Each tool is a thin wrapper around
a DB operation, but the two "core" ones (log_interaction, edit_interaction)
also call the LLM to turn unstructured rep input into structured CRM fields.

Design note: tools take a db Session injected at graph-build time (closures),
because LangGraph tool functions don't get FastAPI's dependency injection --
see agent/graph.py build_agent() for how these are bound per-request.

Design note 2: there is deliberately NO "pick an HCP first" step anywhere in
this file. The rep's very first chat message ("Today I met with Dr. Smith...")
is the only input -- log_interaction extracts the HCP's name from that text
itself and gets-or-creates the HCP row. This matches the required UX: the
left-hand form is filled entirely by the AI Assistant, never by hand.
"""
import json
import datetime
from typing import List, Dict, Any

from langchain_core.tools import tool
from langchain_groq import ChatGroq

from app.config import settings
from app.models import Interaction, HCP

_extraction_llm = None


def _get_extraction_llm():
    """Lazily construct the Groq client. Building it at import time would crash
    the whole app on startup if GROQ_API_KEY isn't set yet (e.g. fresh clone,
    .env not filled in) -- this way the app still boots and only fails when a
    chat/log request actually needs the LLM."""
    global _extraction_llm
    if _extraction_llm is None:
        _extraction_llm = ChatGroq(
            model=settings.GROQ_MODEL_FAST,
            api_key=settings.GROQ_API_KEY,
            temperature=0,
        )
    return _extraction_llm


def _get_or_create_hcp(db, name: str) -> HCP:
    """Case-insensitive get-or-create. This is what lets the rep just mention
    a doctor's name in chat with no separate 'add HCP' step beforehand."""
    name = (name or "Unknown HCP").strip()
    existing = db.query(HCP).filter(HCP.name.ilike(name)).first()
    if existing:
        return existing
    hcp = HCP(name=name)
    db.add(hcp)
    db.commit()
    db.refresh(hcp)
    return hcp


EXTRACTION_PROMPT = """You are a life-sciences CRM assistant. A pharma field rep just \
described an interaction with a Healthcare Professional (HCP) in free text below.

Extract STRICT JSON with these keys only:
- "hcp_name": string -- the HCP's name as mentioned (e.g. "Dr. Smith"). Best guess \
from the text; "Unknown HCP" only if truly not mentioned at all.
- "interaction_type": one of "Visit", "Call", "Email", "Conference", "Meeting"
- "topics_discussed": list of strings (drug names, therapy areas, topics)
- "attendees": list of strings -- any other people mentioned as present besides \
the HCP themself (colleagues, other reps, other HCPs). Empty list if none mentioned.
- "materials_shared": list of strings -- non-drug collateral mentioned, e.g. \
"Brochures", "Product flyer", "Clinical study reprint". Empty list if none mentioned.
- "samples_provided": list of {{"product": str, "quantity": int}} -- physical DRUG \
samples left with the HCP (distinct from materials_shared above). Empty list if none.
- "sentiment": one of "Positive", "Neutral", "Negative" (HCP's reaction)
- "outcomes": short string -- key outcomes or agreements from the interaction, or \
"" if none stated.
- "follow_up_required": short string describing next action, or "" if none
- "compliance_flags": list of strings -- ONLY genuinely irregular concerns: an \
explicit OFF-LABEL use claim (recommending the drug for a condition/population \
outside its approved indication), a promise of payment, gifts, or other personal \
benefit explicitly tied to prescribing volume, or a safety/efficacy claim that \
goes beyond the approved label (e.g. "cures", "zero side effects", unverified \
superiority claims). Routine, ordinary parts of a rep's job are NOT concerns and \
must NOT be flagged: discussing a drug's on-label efficacy, a positive or neutral \
HCP reaction, or providing approved samples/brochures/materials. Empty list `[]` \
in the ordinary case -- most notes should return an empty list.

Rep's note:
\"\"\"{raw_text}\"\"\"

Return ONLY the JSON object, no markdown fences, no commentary.
"""


def _extract_structured_fields(raw_text: str) -> Dict[str, Any]:
    resp = _get_extraction_llm().invoke(EXTRACTION_PROMPT.format(raw_text=raw_text))
    text = resp.content.strip()
    if text.startswith("```"):
        text = text.strip("`")
        text = text.split("json", 1)[-1] if text.lower().startswith("json") else text
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return {
            "hcp_name": "Unknown HCP",
            "interaction_type": "Call",
            "topics_discussed": [],
            "attendees": [],
            "materials_shared": [],
            "samples_provided": [],
            "sentiment": "Neutral",
            "outcomes": raw_text[:200],
            "follow_up_required": "",
            "compliance_flags": [],
        }


def _interaction_to_dict(interaction: Interaction) -> Dict[str, Any]:
    return {
        "id": interaction.id,
        "hcp_id": interaction.hcp_id,
        "hcp_name": interaction.hcp_name,
        "interaction_type": interaction.interaction_type,
        "attendees": interaction.attendees,
        "topics_discussed": interaction.topics_discussed,
        "materials_shared": interaction.materials_shared,
        "samples_provided": interaction.samples_provided,
        "sentiment": interaction.sentiment,
        "outcomes": interaction.outcomes,
        "follow_up_required": interaction.follow_up_required,
        "compliance_flags": interaction.compliance_flags,
    }


def make_tools(db):
    """Build the 5 tools bound to a specific DB session (per-request)."""

    @tool
    def log_interaction(raw_text: str, created_by: str = "rep_demo") -> str:
        """Log a NEW HCP interaction from the rep's free-text chat message. Uses
        the LLM to extract the HCP's name plus a full structured record (type,
        topics, materials, samples, sentiment, outcomes, follow-up, compliance
        flags) -- the rep never fills any form field by hand, this tool is the
        only way data enters the CRM for a new interaction. Returns the created
        interaction as JSON, including the extracted hcp_name."""
        fields = _extract_structured_fields(raw_text)
        hcp = _get_or_create_hcp(db, fields.get("hcp_name", "Unknown HCP"))

        interaction = Interaction(
            hcp_id=hcp.id,
            hcp_name=hcp.name,
            interaction_type=fields.get("interaction_type", "Call"),
            interaction_date=datetime.datetime.utcnow(),
            attendees=fields.get("attendees", []),
            raw_input=raw_text,
            topics_discussed=fields.get("topics_discussed", []),
            materials_shared=fields.get("materials_shared", []),
            samples_provided=fields.get("samples_provided", []),
            sentiment=fields.get("sentiment"),
            outcomes=fields.get("outcomes"),
            follow_up_required=fields.get("follow_up_required"),
            compliance_flags=fields.get("compliance_flags", []),
            created_by=created_by,
            edit_history=[],
        )
        db.add(interaction)
        db.commit()
        db.refresh(interaction)
        return json.dumps(_interaction_to_dict(interaction))

    @tool
    def edit_interaction(interaction_id: str, updates_json: str, edited_by: str = "rep_demo") -> str:
        """Edit a previously logged interaction -- e.g. the rep says 'sorry, the
        name was actually Dr. John and the sentiment was negative'. `updates_json`
        is a JSON string of ONLY the fields that changed (e.g.
        {"hcp_name": "Dr. John", "sentiment": "Negative"}); every other field on
        the record is left untouched. If hcp_name changes, this also re-links
        the interaction to the (get-or-create) HCP row matching the new name.
        Every changed field is appended to edit_history for audit."""
        interaction = db.query(Interaction).filter(Interaction.id == interaction_id).first()
        if not interaction:
            return json.dumps({"error": f"No interaction found with id {interaction_id}"})

        try:
            updates = json.loads(updates_json)
        except json.JSONDecodeError:
            return json.dumps({"error": "updates_json was not valid JSON"})

        history = interaction.edit_history or []
        timestamp = datetime.datetime.utcnow().isoformat()

        for field, new_value in updates.items():
            if not hasattr(interaction, field):
                continue
            old_value = getattr(interaction, field)
            if old_value == new_value:
                continue
            history.append({
                "timestamp": timestamp, "field": field,
                "old": old_value, "new": new_value, "edited_by": edited_by,
            })
            setattr(interaction, field, new_value)

        if "hcp_name" in updates:
            new_hcp = _get_or_create_hcp(db, updates["hcp_name"])
            interaction.hcp_id = new_hcp.id

        interaction.edit_history = history
        interaction.updated_at = datetime.datetime.utcnow()
        db.commit()
        db.refresh(interaction)
        return json.dumps(_interaction_to_dict(interaction))

    @tool
    def get_hcp_history(hcp_name: str, limit: int = 5) -> str:
        """Fetch the most recent logged interactions for an HCP by name, so the
        agent has context (e.g. what was discussed/promised last time) before
        logging a new one, or to answer a rep's question like 'what did we
        last discuss with Dr. Rao?'."""
        hcp = db.query(HCP).filter(HCP.name.ilike((hcp_name or "").strip())).first()
        if not hcp:
            return json.dumps([])
        interactions = (
            db.query(Interaction)
            .filter(Interaction.hcp_id == hcp.id)
            .order_by(Interaction.interaction_date.desc())
            .limit(limit)
            .all()
        )
        return json.dumps([
            {
                "id": i.id,
                "date": i.interaction_date.isoformat() if i.interaction_date else None,
                "type": i.interaction_type,
                "outcomes": i.outcomes,
                "topics_discussed": i.topics_discussed,
                "follow_up_required": i.follow_up_required,
            }
            for i in interactions
        ])

    @tool
    def schedule_follow_up(interaction_id: str, follow_up_note: str, due_in_days: int = 7) -> str:
        """Attach/update a follow-up task on an interaction (e.g. 'send updated
        efficacy data in 2 weeks'). In this prototype this just writes back onto
        the interaction's follow_up_required field with a due date; in production
        this would create a task in a calendar/task service."""
        interaction = db.query(Interaction).filter(Interaction.id == interaction_id).first()
        if not interaction:
            return json.dumps({"error": f"No interaction found with id {interaction_id}"})

        due_date = (datetime.datetime.utcnow() + datetime.timedelta(days=due_in_days)).date().isoformat()
        interaction.follow_up_required = f"{follow_up_note} (due {due_date})"
        db.commit()
        return json.dumps({"id": interaction.id, "follow_up_required": interaction.follow_up_required})

    @tool
    def check_compliance(text: str) -> str:
        """Run a standalone compliance check on a piece of text. Only genuinely
        irregular things count -- off-label use claims, payment/gifts tied to
        prescribing, or safety/efficacy claims beyond the approved label. Routine
        promotional activity (on-label efficacy discussion, approved marketing
        materials, samples) is normal and should NOT be flagged."""
        prompt = (
            "You are a pharma compliance reviewer. Most rep notes describe "
            "completely normal, legal activity -- discussing a drug's on-label "
            "efficacy, giving out approved brochures/samples, a positive HCP "
            "reaction -- none of that is a concern and should return an empty list. "
            "ONLY flag: (1) an explicit off-label use claim, (2) a promise of "
            "payment/gifts/personal benefit tied to prescribing volume, or "
            "(3) a safety/efficacy claim that goes beyond the approved label "
            "(e.g. unverified superiority or 'cures' claims). "
            "Return a JSON list of short strings, or [] if none of the above apply "
            "-- which should be true for most notes. Note:\n\n" + text
        )
        resp = _get_extraction_llm().invoke(prompt)
        content = resp.content.strip().strip("`")
        try:
            flags = json.loads(content)
        except json.JSONDecodeError:
            flags = [content] if content else []
        return json.dumps({"compliance_flags": flags})

    return [log_interaction, edit_interaction, get_hcp_history, schedule_follow_up, check_compliance]
