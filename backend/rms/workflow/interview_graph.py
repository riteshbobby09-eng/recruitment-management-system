import sqlite3
import threading
from pathlib import Path
from typing import TypedDict
from zoneinfo import ZoneInfo

from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt

from rms.workflow.calendar import GoogleCalendar
from rms.workflow.lifecycle import validate_invite


class InviteState(TypedDict, total=False):
    details: dict
    event_id: str
    approved: bool
    result: dict


class InterviewWorkflow:
    """prepare -> approve (human interrupt) -> send. No LLM takes part in scheduling."""

    def __init__(self, checkpoint_db: Path, calendar: GoogleCalendar, tz: ZoneInfo):
        self._calendar = calendar
        self._tz = tz
        self._lock = threading.Lock()
        conn = sqlite3.connect(checkpoint_db, check_same_thread=False)
        self._graph = self._build().compile(checkpointer=SqliteSaver(conn))

    def _build(self) -> StateGraph:
        def prepare(state):
            return {"details": validate_invite(state["details"], self._tz)}

        def approve(state):
            decision = interrupt({"type": "recruiter_approval", "details": state["details"]})
            return {"approved": decision == "APPROVE"}

        def send(state):
            if state.get("approved") is not True:
                raise PermissionError("Explicit recruiter approval required.")
            return {"result": self._calendar.send_invite(state["details"], state["event_id"], self._tz)}

        builder = StateGraph(InviteState)
        builder.add_node("prepare", prepare)
        builder.add_node("approve", approve)
        builder.add_node("send", send)
        builder.add_edge(START, "prepare")
        builder.add_edge("prepare", "approve")
        builder.add_conditional_edges("approve", lambda s: "send" if s["approved"] else END, {"send": "send", END: END})
        builder.add_edge("send", END)
        return builder

    @staticmethod
    def _config(thread_id: str) -> dict:
        return {"configurable": {"thread_id": thread_id}}

    def start(self, thread_id: str, details: dict, event_id: str) -> None:
        with self._lock:
            state = self._graph.invoke({"details": details, "event_id": event_id}, config=self._config(thread_id))
        if "__interrupt__" not in state:
            raise RuntimeError("Recruiter approval was not requested.")

    def decide(self, thread_id: str, approved: bool) -> dict | None:
        config = self._config(thread_id)
        with self._lock:
            pending = self._graph.get_state(config).next
            if pending == ("approve",):
                state = self._graph.invoke(Command(resume="APPROVE" if approved else "CANCEL"), config=config)
            elif pending == ("send",) and approved:
                # The approval was recorded but sending failed earlier; retrying reuses the same event id.
                state = self._graph.invoke(None, config=config)
            elif pending == ("send",):
                return None
            else:
                raise RuntimeError("This invitation is no longer awaiting a decision.")
        return state.get("result") if approved else None
