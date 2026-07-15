import React, { useEffect } from "react";
import { useDispatch, useSelector } from "react-redux";
import { fetchRecentInteractions } from "../store/interactionsSlice";
import StructuredForm from "./StructuredForm";
import ChatInterface from "./ChatInterface";

function sentimentClass(sentiment) {
  if (sentiment === "Positive") return "sentiment-positive";
  if (sentiment === "Negative") return "sentiment-negative";
  return "";
}

export default function LogInteractionScreen() {
  const dispatch = useDispatch();
  const recentInteractions = useSelector((s) => s.interactions.recentInteractions);

  useEffect(() => {
    dispatch(fetchRecentInteractions());
  }, [dispatch]);

  return (
    <div className="app-shell">
      <header className="app-header">
        <div>
          <div className="eyebrow">AI-First CRM · HCP Module</div>
          <h1>Log Interaction</h1>
        </div>
      </header>

      <div className="split-layout">
        <section className="split-col">
          <StructuredForm />
        </section>
        <section className="split-col">
          <ChatInterface />
        </section>
      </div>

      <div className="history-title">Recent Interactions</div>
      {recentInteractions.length === 0 && (
        <p className="empty-hint">Nothing logged yet.</p>
      )}
      {recentInteractions.map((i) => (
        <div key={i.id} className={`interaction-card ${sentimentClass(i.sentiment)}`}>
          <div className="meta">
            <span>{i.hcp_name} · {i.interaction_type}</span>
            <span>{i.interaction_date ? new Date(i.interaction_date).toLocaleString() : ""}</span>
          </div>
          <div className="summary">{i.outcomes || i.raw_input}</div>
          <div className="topics">
            {(i.topics_discussed || []).map((t, idx) => (
              <span className="tag" key={idx}>{t}</span>
            ))}
          </div>
          {(i.compliance_flags || []).length > 0 &&
            i.compliance_flags.map((f, idx) => (
              <div className="compliance-flag" key={idx}>⚠ {f}</div>
            ))}
        </div>
      ))}
    </div>
  );
}
