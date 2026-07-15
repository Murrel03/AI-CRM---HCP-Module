import React from "react";
import { useDispatch, useSelector } from "react-redux";
import { updateDraftField, saveInteractionEdits } from "../store/interactionsSlice";

const TYPES = ["Visit", "Call", "Email", "Conference", "Meeting"];
const SENTIMENTS = [
  { value: "Positive", emoji: "😊" },
  { value: "Neutral", emoji: "😐" },
  { value: "Negative", emoji: "🙁" },
];

function toDateInputValue(isoString) {
  if (!isoString) return "";
  return isoString.slice(0, 10);
}
function toTimeInputValue(isoString) {
  if (!isoString) return "";
  return isoString.slice(11, 16);
}

// This panel is a REVIEW surface, not a manual-entry form. Every field here is
// populated by whatever the LangGraph agent extracted from the rep's chat
// message on the right (see AI-filled badges). Per the assignment's explicit
// rule, the rep must not type directly into this form -- the AI Assistant is
// the only way data gets in or changes. Sentiment still uses onChange because
// a radio click has no natural "blur" moment; every other field saves via the
// same edit_interaction-backed PATCH path.
export default function StructuredForm() {
  const dispatch = useDispatch();
  const draft = useSelector((s) => s.interactions.draftInteraction);
  const status = useSelector((s) => s.interactions.status);

  if (!draft) {
    return (
      <div className="panel form-empty">
        <p className="empty-hint">
          Nothing to review yet. Describe an interaction in the AI Assistant
          on the right — this panel fills in automatically once the agent
          logs it.
        </p>
      </div>
    );
  }

  const saveField = (field, value) => {
    dispatch(updateDraftField({ field, value }));
    dispatch(
      saveInteractionEdits({
        interactionId: draft.id,
        updates: { [field]: value, edited_by: "rep_demo" },
      })
    );
  };

  return (
    <div className="panel">
      <div className="form-section-title">Interaction Details</div>

      <div className="field-row">
        <div className="field">
          <label>HCP Name <span className="ai-badge">AI-filled</span></label>
          <input value={draft.hcp_name || ""} readOnly />
        </div>
        <div className="field">
          <label>Interaction Type <span className="ai-badge">AI-filled</span></label>
          <select
            value={draft.interaction_type || ""}
            onChange={(e) => saveField("interaction_type", e.target.value)}
          >
            {TYPES.map((t) => (
              <option key={t} value={t}>{t}</option>
            ))}
          </select>
        </div>
      </div>

      <div className="field-row">
        <div className="field">
          <label>Date <span className="ai-badge">AI-filled</span></label>
          <input type="date" value={toDateInputValue(draft.interaction_date)} readOnly />
        </div>
        <div className="field">
          <label>Time <span className="ai-badge">AI-filled</span></label>
          <input type="time" value={toTimeInputValue(draft.interaction_date)} readOnly />
        </div>
      </div>

      <div className="field">
        <label>Attendees <span className="ai-badge">AI-extracted</span></label>
        <div className="tag-row">
          {(draft.attendees || []).length === 0 && (
            <span className="empty-hint">None mentioned</span>
          )}
          {(draft.attendees || []).map((a, i) => (
            <span className="tag" key={i}>{a}</span>
          ))}
        </div>
      </div>

      <div className="field">
        <label>Topics Discussed <span className="ai-badge">AI-extracted</span></label>
        <textarea readOnly value={(draft.topics_discussed || []).join(", ")} />
        <button
          className="btn-link"
          type="button"
          disabled
          title="Prototype stub — would transcribe via a speech-to-text API, then run the same extraction pipeline"
        >
          🎙 Summarize from Voice Note (Requires Consent)
        </button>
      </div>

      <div className="field-group-title">Materials Shared / Samples Distributed</div>

      <div className="field">
        <label>Materials Shared <span className="ai-badge">AI-extracted</span></label>
        <div className="materials-row">
          <div className="materials-text">
            {(draft.materials_shared || []).length > 0
              ? draft.materials_shared.join(", ")
              : <span className="empty-hint">None recorded</span>}
          </div>
          <button className="btn-secondary" type="button" disabled title="Prototype stub — would open a materials catalog to attach collateral manually">
            🔍 Search/Add
          </button>
        </div>
      </div>

      <div className="field">
        <label>Samples Distributed <span className="ai-badge">AI-extracted</span></label>
        <div className="materials-row">
          <div className="materials-text">
            {(draft.samples_provided || []).length > 0
              ? draft.samples_provided.map((s) => `${s.product}${s.quantity ? ` × ${s.quantity}` : ""}`).join(", ")
              : <span className="empty-hint">No samples added.</span>}
          </div>
          <button className="btn-secondary" type="button" disabled title="Prototype stub — would open the sample inventory to log a physical drug sample">
            + Add Sample
          </button>
        </div>
      </div>

      <div className="field">
        <label>Observed/Inferred HCP Sentiment <span className="ai-badge">AI-detected</span></label>
        <div className="sentiment-row">
          {SENTIMENTS.map((s) => (
            <label key={s.value} className="sentiment-option">
              <input
                type="radio"
                name="sentiment"
                checked={draft.sentiment === s.value}
                onChange={() => saveField("sentiment", s.value)}
              />
              {s.emoji} {s.value}
            </label>
          ))}
        </div>
      </div>

      <div className="field">
        <label>Outcomes <span className="ai-badge">AI-summarized</span></label>
        <textarea
          readOnly
          value={draft.outcomes || ""}
          placeholder="Key outcomes or agreements..."
        />
      </div>

      <div className="field">
        <label>Follow-up Actions</label>
        <input readOnly value={draft.follow_up_required || ""} placeholder="None" />
      </div>

      {(draft.compliance_flags || []).length > 0 && (
        <div className="field">
          <label>Compliance Flags</label>
          {draft.compliance_flags.map((f, idx) => (
            <div className="compliance-flag" key={idx}>⚠ {f}</div>
          ))}
        </div>
      )}

      {status === "saving" && <p className="empty-hint">Saving edit…</p>}
    </div>
  );
}
