import React, { useState } from "react";
import { useDispatch, useSelector } from "react-redux";
import { sendChatMessage, pushUserChatMessage } from "../store/interactionsSlice";

export default function ChatInterface() {
  const dispatch = useDispatch();
  const messages = useSelector((s) => s.interactions.chatMessages);
  const status = useSelector((s) => s.interactions.status);
  const [draft, setDraft] = useState("");

  const send = async () => {
    if (!draft.trim()) return;
    dispatch(pushUserChatMessage(draft));
    const message = draft;
    setDraft("");
    await dispatch(sendChatMessage(message));
  };

  const handleKeyDown = (e) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      send();
    }
  };

  return (
    <div className="panel chat-panel">
      <div className="assistant-header">
        <span className="assistant-icon">🤖</span>
        <div>
          <div className="assistant-title">AI Assistant</div>
          <div className="assistant-subtitle">Log Interaction details here via chat</div>
        </div>
      </div>

      <div className="chat-log">
        <div className="chat-bubble system">
          Log interaction details here (e.g., "Met Dr. Smith, discussed
          Prodo-X efficacy, positive sentiment, shared brochure") or ask
          for help.
        </div>
        {messages.map((m, i) =>
          m.role === "user" ? (
            <div className="chat-bubble user" key={i}>{m.content}</div>
          ) : (
            <div className={`chat-bubble agent ${m.kind === "success" ? "success" : ""}`} key={i}>
              {m.kind === "success" && <span className="check-icon">✅ </span>}
              {m.content}
            </div>
          )
        )}
        {status === "loading" && <div className="chat-bubble agent">Thinking…</div>}
      </div>

      <div className="chat-input-row">
        <textarea
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
          onKeyDown={handleKeyDown}
          placeholder="Describe Interaction…"
        />
        <button className="btn-primary btn-ai-log" onClick={send} disabled={status === "loading"}>
          AI Log
        </button>
      </div>
    </div>
  );
}
