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
        self.hint: dict | None = None

    def model_call(self, provider: str, messages: list[dict], text: str, tool_calls: list[dict],
                   usage: dict, ms: int) -> None:
        self.model_calls.append({"provider": provider, "messages": messages, "output_text": text,
                                 "tool_calls": tool_calls, "usage": usage, "ms": ms})

    def tool(self, call_id: str, name: str, args: dict, ok: bool, result: dict, ms: int) -> None:
        self.tool_calls.append({"id": call_id, "name": name, "args": args, "ok": ok,
                                "result": result, "ms": ms})

    def finish(self, status: str, error: str | None = None) -> None:
        ms = int((time.perf_counter() - self._t0) * 1000)
        data = {"model_calls": self.model_calls, "tool_calls": self.tool_calls,
                "hint": self.hint, "error": error}
        self.db.execute(
            "INSERT OR REPLACE INTO traces VALUES (?,?,?,?,?,?,?)",
            (self.id, self.conversation_id, self.student_id, status, self.started_at, ms,
             json.dumps(data)),
        )


def list_traces(
    db: DB, student_id: str, *,
    date_from: str | None = None, date_to: str | None = None,
    tool_name: str | None = None, failed_only: bool = False,
) -> list[dict]:
    sql = ("SELECT id, conversation_id, student_id, status, started_at, duration_ms, data"
           " FROM traces WHERE student_id=?")
    params: list = [student_id]
    if date_from:
        sql += " AND started_at >= ?"
        params.append(date_from)
    if date_to:
        sql += " AND started_at <= ?"
        params.append(date_to + "T23:59:59" if "T" not in date_to else date_to)
    sql += " ORDER BY started_at DESC, rowid DESC LIMIT 200"
    rows = db.query(sql, tuple(params))
    result = []
    for r in rows:
        d = dict(r)
        data = json.loads(d.pop("data"))
        tool_names = [tc["name"] for tc in data.get("tool_calls", [])]
        has_failed = any(not tc.get("ok", True) for tc in data.get("tool_calls", []))
        if tool_name and tool_name not in tool_names:
            continue
        if failed_only and not has_failed and d["status"] != "error":
            continue
        d["tool_names"] = tool_names
        d["has_failed_tool"] = has_failed
        result.append(d)
    return result


def get_trace(db: DB, trace_id: str) -> dict | None:
    rows = db.query("SELECT * FROM traces WHERE id=?", (trace_id,))
    if not rows:
        return None
    r = dict(rows[0])
    return {**{k: r[k] for k in ("id", "conversation_id", "student_id", "status", "started_at",
                                  "duration_ms")}, **json.loads(r["data"])}
