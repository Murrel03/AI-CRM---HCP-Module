# AI-First CRM — HCP Module: Log Interaction Screen

> **A note on the LLM models used, checked 2026-07-13:** the assignment brief
> names `gemma2-9b-it` as the mandatory model. **Groq fully shut this model
> down on 2025-10-08** — it's not callable at all anymore, on any account
> (see [Groq's deprecation log](https://console.groq.com/docs/deprecations)).
> The brief's secondary suggestion, `llama-3.3-70b-versatile`, is live today
> but is *also* now scheduled for shutdown on 2026-08-16. This project uses
> Groq's current recommended non-deprecated production models instead —
> `openai/gpt-oss-20b` and `openai/gpt-oss-120b` — configurable via
> `backend/.env`. Both are still Groq-hosted, satisfying the "use Groq" and
> "use an LLM" requirements; only the specific model IDs changed, because the
> brief's named ones no longer exist to use.

A "Log Interaction" screen for a pharma CRM's Healthcare Professional (HCP)
module, built around one hard rule from the assignment: **the rep never types
into the form.** The left panel is a pure display/edit surface driven entirely
by an AI Assistant chat on the right — a LangGraph agent extracts every field
from natural language and fills the form; corrections also happen only
through chat, never by clicking into the form directly.

## Stack

| Layer     | Choice |
|-----------|--------|
| Frontend  | React + Redux Toolkit, Google Inter font |
| Backend   | Python, FastAPI |
| AI Agent  | LangGraph (ReAct-style tool-calling loop) |
| LLM       | Groq — `openai/gpt-oss-20b` for extraction, `openai/gpt-oss-120b` for agent reasoning |
| Database  | SQLAlchemy — works with Postgres, MySQL, or SQLite (default for local dev) |

## How the two-panel flow actually works

1. Rep types free text into the **AI Assistant** panel (right) — e.g. *"Today
   I met with Dr. Smith and discussed product X efficiency. The sentiment was
   positive and I shared the brochures."*
2. This goes to `/interactions/chat`, which hands it to a LangGraph agent.
   The agent has no pre-selected HCP to work with — it extracts the HCP's
   name from the text itself (`log_interaction` tool), gets-or-creates that
   HCP record, and writes a full structured interaction row.
3. The backend returns the resulting record, and the **Interaction Details**
   panel (left) fills in automatically — HCP Name, Date, Time, Topics,
   Materials Shared, Sentiment, Outcomes, all populated, all read-only/AI-filled.
4. If the rep made a mistake, they say so in chat again — e.g. *"Sorry, the
   name was actually Dr. John and the sentiment was negative"* — and the
   agent's `edit_interaction` tool changes **only** those two fields, leaving
   topics/materials/outcomes untouched. This works across separate HTTP
   requests because the frontend sends `current_interaction_id` (whatever's
   currently shown on screen) with every message, so the agent knows which
   record a correction applies to.

## Project structure

```
hcp-crm/
  backend/
    app/
      main.py          FastAPI routes — /interactions/chat is the only write path
      models.py         HCP + Interaction (hcp_name denormalized on Interaction —
                          see the docstring in models.py for why)
      schemas.py         Pydantic request/response schemas
      database.py        DB engine/session setup
      config.py           Env-driven settings, model choice notes
      agent/
        tools.py         The 5 LangGraph tools
        graph.py          The LangGraph agent — system prompt encodes the
                            "new vs. correction vs. question" decision logic
    requirements.txt
    .env.example
  frontend/
    src/
      App.jsx
      store/              Redux Toolkit slice + store
      api/api.js           Axios client
      components/
        LogInteractionScreen.jsx   Screen shell: split layout + recent interactions
        StructuredForm.jsx          Left panel — AI-filled review surface, not manual entry
        ChatInterface.jsx            Right panel — the AI Assistant
    package.json
```

## Running it locally

**Backend**
```bash
cd backend
python -m venv venv && source venv/bin/activate   # Windows: venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env        # add your Groq API key
uvicorn app.main:app --reload --port 8000
```
Default `.env` uses SQLite — zero external DB setup needed to try it. Swap
`DATABASE_URL` to Postgres/MySQL for a real deployment.

**Frontend**
```bash
cd frontend
npm install
npm start
```
Opens at `http://localhost:3000` (or the next free port), talking to the
backend on `:8000`.

**Try it:** type into the AI Assistant panel:
> Today I met with Dr. Smith and discussed product X efficiency. The
> sentiment was positive and I shared the brochures.

Watch the left panel fill in. Then type:
> Sorry, the name was actually Dr. John and the sentiment was negative.

Watch only those two fields change.

## Design notes

- **Why no HCP picker:** the assignment's video specifically shows the AI
  extracting the HCP's name from the very first message — there's no
  "select a doctor first" step. `log_interaction` resolves the HCP by name
  (get-or-create, case-insensitive) purely from what the rep typed.
- **Why `hcp_name` is denormalized onto `Interaction`, separate from the `HCP`
  table's own name:** so a correction ("the name was actually Dr. John") can
  fix *this one interaction* without silently renaming every other
  historical record tied to the original HCP. See the docstring in
  `models.py` for the full reasoning.
- **Why compliance checking doesn't over-flag:** an early version of this
  agent flagged completely routine promotional activity (on-label efficacy
  discussion, approved brochures) as a compliance concern, which is wrong —
  that's the ordinary, legal, everyday job of a field rep. The extraction and
  `check_compliance` prompts are scoped tightly to genuinely irregular things:
  off-label claims, payment/gifts tied to prescribing, or unapproved
  efficacy/safety claims.
- **Audit trail:** every field change (via chat correction or the direct
  PATCH endpoint) appends to `edit_history` — who changed what, from what, to
  what, when.

---

## LangGraph Agent & Tools — written answers

### Role of the LangGraph agent in managing HCP interactions

The agent is the entire interface between the rep's natural language and the
CRM's structured data — not an add-on feature, but the mechanism the brief
requires: the rep is not permitted to type into the form directly, so
everything the form displays has to arrive through the agent's tool calls.
For a first message, it extracts the HCP's name and every other field from
free text and calls `log_interaction`. For a follow-up correction, it
recognizes the message as an edit and calls `edit_interaction` on the record
currently displayed (tracked via a `current_interaction_id` hint passed with
every message, since each HTTP request is a fresh agent invocation with no
server-side memory of earlier turns). It also acts as a compliance safety
net — flagging genuinely irregular language via `check_compliance` — without
ever blocking the log from being written; flags are attached for a human
reviewer, not used to gate data entry.

### The 5 tools

1. **`log_interaction`** *(required)* — Takes only the rep's raw chat text.
   Calls the LLM (`openai/gpt-oss-20b`, temperature 0, strict-JSON prompt) to
   extract: the HCP's name, interaction type, topics, attendees, materials
   shared, samples provided, sentiment, outcomes, follow-up need, and
   compliance flags. Gets-or-creates the HCP record by name and persists a new
   `Interaction` row. This is the only way a new interaction enters the CRM.

2. **`edit_interaction`** *(required)* — Takes an `interaction_id` and a JSON
   blob of only the fields that changed (e.g. correcting a misheard name or
   sentiment). Appends each change to `edit_history` (timestamp, field, old
   value, new value) before applying it, so corrections are auditable rather
   than silently overwriting the original entry. If `hcp_name` changes, this
   also re-links the interaction to the (get-or-create) HCP record matching
   the new name.

3. **`get_hcp_history`** — Fetches the N most recent interactions for an HCP
   by name. Used by the agent to ground itself before logging something new,
   and to answer rep questions like "what did we last discuss with Dr. Rao?"

4. **`schedule_follow_up`** — Attaches a due-dated follow-up note to an
   interaction. In this prototype it writes onto the interaction record; in
   production this is the seam where it would create a task in a
   calendar/task-management service instead.

5. **`check_compliance`** — A standalone compliance pass over a piece of
   text, scoped tightly to genuinely irregular concerns (off-label claims,
   payment/gifts tied to prescribing, unapproved efficacy claims) so it
   doesn't flag the ordinary, legal parts of a rep's job. Exposed separately
   from `log_interaction` so it could also power a future "pre-submit check"
   button.

## What I understood from the task

The core design problem isn't the CRUD — it's putting an agent in the loop
that is the *exclusive* entry point for a form, reliably extracting
structured fields (including who the interaction is even about) from
unstructured text, handling corrections without a persistent server-side
conversation, and staying audit-safe enough for a regulated industry where
"who said what and when" has to be reconstructable.
