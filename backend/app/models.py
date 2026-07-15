import datetime
import uuid

from sqlalchemy import Column, String, Text, DateTime, ForeignKey, JSON
from sqlalchemy.orm import relationship

from app.database import Base


def gen_uuid():
    return str(uuid.uuid4())


class HCP(Base):
    """A Healthcare Professional. Rows here are created automatically (get-or-
    create by name) by the log_interaction tool the first time a rep mentions
    them in chat -- there's no manual "add HCP" step in the UI."""
    __tablename__ = "hcps"

    id = Column(String, primary_key=True, default=gen_uuid)
    name = Column(String, nullable=False)
    specialty = Column(String, nullable=True)
    institution = Column(String, nullable=True)
    email = Column(String, nullable=True)

    interactions = relationship("Interaction", back_populates="hcp", cascade="all, delete-orphan")


class Interaction(Base):
    """A single logged interaction (visit, call, email) with an HCP.

    hcp_name is intentionally denormalized (duplicated) directly on this row,
    separate from the HCP table's own `name` column. Why: the AI Assistant
    must be able to correct a misheard/mistyped HCP name on THIS interaction
    via chat ("sorry, name was actually Dr. John") without that edit silently
    renaming every other historical interaction linked to the original HCP
    record. hcp_id still links to an HCP row for grouping/history lookups.
    """
    __tablename__ = "interactions"

    id = Column(String, primary_key=True, default=gen_uuid)
    hcp_id = Column(String, ForeignKey("hcps.id"), nullable=True)
    hcp_name = Column(String, nullable=True)

    interaction_type = Column(String, nullable=False)   # "Visit", "Call", "Email", "Conference", "Meeting"
    interaction_date = Column(DateTime, default=datetime.datetime.utcnow)
    attendees = Column(JSON, nullable=True)              # list[str] — other people present besides the HCP

    # Raw input as the rep gave it (the chat transcript). Kept so an edit can
    # show original vs. edited later if needed.
    raw_input = Column(Text, nullable=True)

    topics_discussed = Column(JSON, nullable=True)       # list[str]
    materials_shared = Column(JSON, nullable=True)       # list[str] — brochures, flyers, non-drug collateral
    samples_provided = Column(JSON, nullable=True)       # list[{"product": str, "quantity": int}] — physical drug samples
    sentiment = Column(String, nullable=True)            # "Positive" / "Neutral" / "Negative"
    outcomes = Column(Text, nullable=True)               # key outcomes/agreements from the interaction
    follow_up_required = Column(String, nullable=True)   # free text describing next action
    compliance_flags = Column(JSON, nullable=True)       # list[str] — e.g. off-label mention

    created_by = Column(String, nullable=True)  # rep name/id
    created_at = Column(DateTime, default=datetime.datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.datetime.utcnow, onupdate=datetime.datetime.utcnow)
    edit_history = Column(JSON, nullable=True)  # list of {"timestamp", "field", "old", "new"}

    hcp = relationship("HCP", back_populates="interactions")
