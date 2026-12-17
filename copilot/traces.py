"""One trace per POST /api/chat: every model call (with the messages it saw), every tool call."""

import json
import time

from .db import DB, new_id, now


class Trace:
    def __init__(self, db: DB, student_id: str, conversation_id: str | None = None):
        self.db, self.student_id, self.conversation_id = db, student_id, conversation_id
        self.id = new_id()
        self.started_at = now()
        self._t0 = time.perf_counter()
        self.model_calls: list[dict] = []
        self.tool_calls: list[dict] = []
        self.hint: dict | None = None  # set when hint mode was forced for this request

    def model_call(self, provider: str, messages: list[dict], text: str, tool_calls: list[dict],
                   usage: dict, ms: int) -> None:
        self.model_calls.append({"provider": provider, "messages": messages, "output_text": text,
                                 "tool_calls": tool_calls, "usage": usage, "ms": ms})

    def tool(self, call_id: str, name: str, args: dict, ok: bool, result: dict, ms: int) -> None:
        self.tool_calls.append({"id": call_id, "name": name, "args": args, "ok": ok,
                                "result": result, "ms": ms})

    def finish(self, status: str, error: str | None = None) -> None:
        ms = int((time.perf_counter() - self._t0) * 1000)
        data = {"model_calls": self.model_calls, "tool_calls": self.tool_calls, "error": error,
                "hint": self.hint}
        self.db.execute(
            "INSERT OR REPLACE INTO traces VALUES (?,?,?,?,?,?,?)",
            (self.id, self.conversation_id, self.student_id, status, self.started_at, ms,
             json.dumps(data)),
        )


def list_traces(db: DB, student_id: str) -> list[dict]:
    rows = db.query(
        "SELECT id, conversation_id, student_id, status, started_at, duration_ms FROM traces"
        " WHERE student_id=? ORDER BY started_at DESC, rowid DESC LIMIT 100", (student_id,))
    return [dict(r) for r in rows]


def get_trace(db: DB, trace_id: str) -> dict | None:
    rows = db.query("SELECT * FROM traces WHERE id=?", (trace_id,))
    if not rows:
        return None
    r = dict(rows[0])
    return {**{k: r[k] for k in ("id", "conversation_id", "student_id", "status", "started_at",
                                  "duration_ms")}, **json.loads(r["data"])}
