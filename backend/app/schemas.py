import datetime
from typing import Optional, List, Dict, Any
from pydantic import BaseModel


class HCPOut(BaseModel):
    id: str
    name: str
    specialty: Optional[str] = None
    institution: Optional[str] = None
    email: Optional[str] = None

    class Config:
        from_attributes = True


class ChatInteractionIn(BaseModel):
    """Payload for every chat turn. current_interaction_id tells the agent
    which record (if any) is currently shown on the form panel, so it can
    resolve corrections ("sorry, actually...") to the right row without the
    backend needing to persist full conversation state between requests."""
    message: str
    current_interaction_id: Optional[str] = None
    created_by: Optional[str] = "rep_demo"


class InteractionEditIn(BaseModel):
    """Direct-edit payload (used by the edit_interaction tool internally, and
    available as a plain REST endpoint too). Only fields the rep actually
    changed should be included."""
    hcp_name: Optional[str] = None
    interaction_type: Optional[str] = None
    attendees: Optional[List[str]] = None
    topics_discussed: Optional[List[str]] = None
    materials_shared: Optional[List[str]] = None
    samples_provided: Optional[List[Dict[str, Any]]] = None
    sentiment: Optional[str] = None
    outcomes: Optional[str] = None
    follow_up_required: Optional[str] = None
    edited_by: Optional[str] = "rep_demo"


class InteractionOut(BaseModel):
    id: str
    hcp_id: Optional[str]
    hcp_name: Optional[str]
    interaction_type: str
    interaction_date: Optional[datetime.datetime]
    attendees: Optional[List[str]]
    raw_input: Optional[str]
    topics_discussed: Optional[List[str]]
    materials_shared: Optional[List[str]]
    samples_provided: Optional[List[Dict[str, Any]]]
    sentiment: Optional[str]
    outcomes: Optional[str]
    follow_up_required: Optional[str]
    compliance_flags: Optional[List[str]]
    edit_history: Optional[List[Dict[str, Any]]]

    class Config:
        from_attributes = True
