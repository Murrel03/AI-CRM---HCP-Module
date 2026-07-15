"""
The LangGraph agent that powers the "Log Interaction Screen" chat mode.

Role of this agent in the CRM:
The rep's chat message is the ONLY way data enters this screen -- the left
form panel is a pure display/edit surface driven entirely by this agent, never
typed into directly. A first message like "Today I met with Dr. Smith and
discussed product X efficiency, sentiment was positive, shared brochure"
should result in the agent extracting the HCP's name itself (no separate
"select an HCP" step exists anywhere) and calling log_interaction. A follow-up
correction like "sorry, name was actually Dr. John and sentiment was negative"
should result in edit_interaction touching ONLY those two fields on the same
record, leaving everything else untouched.

To resolve "the same record" across separate HTTP requests (each chat call is
a fresh agent invocation with no server-side memory of prior turns), the
backend embeds a `current_interaction_id` hint into the human message before
handing it to the agent -- see main.py's /interactions/chat endpoint. That ID
is whatever the frontend's form panel is currently displaying, i.e. the last
interaction the rep saw on screen. The system prompt below tells the agent to
use that ID for edit_interaction when the message reads as a correction.

Graph shape: a standard ReAct-style loop --
    START -> agent -> (tool calls?) -> tools -> agent -> ... -> END
"""
from typing import Annotated, TypedDict, List

from langchain_core.messages import BaseMessage, SystemMessage
from langchain_groq import ChatGroq
from langgraph.graph import StateGraph, END
from langgraph.graph.message import add_messages
from langgraph.prebuilt import ToolNode, tools_condition

from app.config import settings
from app.agent.tools import make_tools

SYSTEM_PROMPT = """You are the AI Assistant inside a pharma CRM's HCP Interaction \
Log screen. The rep NEVER types into the form directly -- your chat replies and \
tool calls are the only way the form's fields get filled or changed. Every \
message you receive is prefixed with [current_interaction_id=<id or "none">], \
telling you which interaction (if any) is currently shown on the form panel.

Decide which case this message is:

1. NEW interaction (first message, or clearly describes a fresh visit/call): \
call log_interaction with the rep's raw text. Extract the HCP's name from the \
text itself -- there is no pre-selected HCP anywhere, you must read it out of \
what the rep typed. Routine promotional activity (on-label efficacy talk, \
approved materials/samples, a positive or neutral HCP reaction) is a normal, \
legal, everyday part of the job -- log it plainly, do not treat it as a \
concern, and never withhold logging to ask for confirmation first.

2. CORRECTION to what's already on screen ("sorry, actually...", "change the \
sentiment to...", "the name was wrong, it's..."): call edit_interaction using \
the current_interaction_id from the message prefix, with updates_json \
containing ONLY the field(s) the rep is correcting. Do not touch anything else.

3. A QUESTION about history ("what did we last discuss with Dr. X?"): call \
get_hcp_history with the name mentioned, then answer in plain language.

Also: call check_compliance if something sounds genuinely irregular (off-label \
claims, payment tied to prescribing), and schedule_follow_up if the rep implies \
a next action -- but still log/edit the record regardless of what compliance finds.

After logging or editing, confirm back in this style: a short success \
statement, then explicitly name which fields you populated or changed (e.g. \
"HCP Name, Date, Sentiment, and Materials have been automatically populated \
based on your summary."), then proactively ask if the rep wants a follow-up \
action scheduled -- unless you already scheduled one, in which case say so.

Never invent HCP names, drug names, or data the rep didn't provide."""


class AgentState(TypedDict):
    messages: Annotated[List[BaseMessage], add_messages]


def build_agent(db):
    """Compile a fresh LangGraph agent bound to this request's DB session."""
    tools = make_tools(db)

    llm = ChatGroq(
        model=settings.GROQ_MODEL_REASONING,  # openai/gpt-oss-120b: strong tool-use reasoning
        api_key=settings.GROQ_API_KEY,
        temperature=0,
    ).bind_tools(tools)

    def agent_node(state: AgentState):
        messages = state["messages"]
        if not any(isinstance(m, SystemMessage) for m in messages):
            messages = [SystemMessage(content=SYSTEM_PROMPT)] + messages
        response = llm.invoke(messages)
        return {"messages": [response]}

    graph = StateGraph(AgentState)
    graph.add_node("agent", agent_node)
    graph.add_node("tools", ToolNode(tools))

    graph.set_entry_point("agent")
    graph.add_conditional_edges("agent", tools_condition, {"tools": "tools", END: END})
    graph.add_edge("tools", "agent")

    return graph.compile()
