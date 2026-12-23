"""SQLite via stdlib sqlite3. One short-lived connection per call.

ponytail: connection per call is fine for a starter; use a pool or move to Postgres at port time.
"""

import json
import os
import sqlite3
import uuid
from datetime import UTC, datetime

SCHEMA = """
CREATE TABLE IF NOT EXISTS conversations (
  id TEXT PRIMARY KEY, student_id TEXT NOT NULL, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS messages (
  id INTEGER PRIMARY KEY AUTOINCREMENT, conversation_id TEXT NOT NULL,
  role TEXT NOT NULL, payload TEXT NOT NULL, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS tool_calls (
  id TEXT PRIMARY KEY, conversation_id TEXT NOT NULL, trace_id TEXT NOT NULL,
  name TEXT NOT NULL, args TEXT NOT NULL,
  status TEXT NOT NULL,            -- pending | running | done | declined
  result TEXT, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS traces (
  id TEXT PRIMARY KEY, conversation_id TEXT, student_id TEXT NOT NULL,
  status TEXT NOT NULL, started_at TEXT NOT NULL, duration_ms INTEGER, data TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS student_memory (
  id INTEGER PRIMARY KEY AUTOINCREMENT, student_id TEXT NOT NULL, fact TEXT NOT NULL,
  source_conversation_id TEXT, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS hints_given (
  id INTEGER PRIMARY KEY AUTOINCREMENT, student_id TEXT NOT NULL, item TEXT NOT NULL,
  level INTEGER NOT NULL, conversation_id TEXT, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS usage (
  student_id TEXT NOT NULL, day TEXT NOT NULL, messages INTEGER NOT NULL DEFAULT 0,
  prompt_tokens INTEGER NOT NULL DEFAULT 0, completion_tokens INTEGER NOT NULL DEFAULT 0,
  cost_usd REAL NOT NULL DEFAULT 0, PRIMARY KEY (student_id, day));
"""


def now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def new_id() -> str:
    return uuid.uuid4().hex[:12]


class DB:
    def __init__(self, path: str | None = None):
        self.path = path or os.getenv("COPILOT_DB", "copilot.sqlite")
        con = sqlite3.connect(self.path)
        con.executescript(SCHEMA)
        con.close()

    def _run(self, sql: str, params: tuple):
        con = sqlite3.connect(self.path)
        con.row_factory = sqlite3.Row
        try:
            with con:
                cur = con.execute(sql, params)
                return cur.fetchall(), cur.rowcount
        finally:
            con.close()

    def query(self, sql: str, params: tuple = ()) -> list[sqlite3.Row]:
        return self._run(sql, params)[0]

    def execute(self, sql: str, params: tuple = ()) -> int:
        """Returns the number of rows changed."""
        return self._run(sql, params)[1]

    # --- conversations -------------------------------------------------
    def new_conversation(self, student_id: str) -> str:
        cid = new_id()
        self.execute("INSERT INTO conversations VALUES (?,?,?)", (cid, student_id, now()))
        return cid

    def conversation(self, conversation_id: str):
        rows = self.query("SELECT * FROM conversations WHERE id=?", (conversation_id,))
        return rows[0] if rows else None

    def add_message(self, conversation_id: str, message: dict) -> None:
        self.execute(
            "INSERT INTO messages (conversation_id, role, payload, created_at) VALUES (?,?,?,?)",
            (conversation_id, message["role"], json.dumps(message), now()),
        )

    def messages(self, conversation_id: str) -> list[dict]:
        rows = self.query(
            "SELECT payload FROM messages WHERE conversation_id=? ORDER BY id", (conversation_id,)
        )
        return [json.loads(r["payload"]) for r in rows]
