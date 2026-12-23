"""Memory across sessions: short facts per student, stored in `student_memory`."""

from .db import DB, now


def load_memory(db: DB, student_id: str, limit: int = 20) -> list[str]:
    rows = db.query(
        "SELECT fact FROM student_memory WHERE student_id=? ORDER BY id DESC LIMIT ?",
        (student_id, limit),
    )
    return [r["fact"] for r in rows]


def remember(db: DB, student_id: str, fact: str, conversation_id: str | None = None) -> None:
    db.execute(
        "INSERT INTO student_memory (student_id, fact, source_conversation_id, created_at)"
        " VALUES (?,?,?,?)",
        (student_id, fact, conversation_id, now()),
    )


async def summarise_after_conversation(
    db: DB, student_id: str, conversation_id: str, llm=None
) -> list[str]:
    """Distil a finished conversation into a few durable facts and store them.

    TODO(intern): ask the model for 0-3 facts (goals, struggles, preferences), drop anything
    sensitive or one-off, dedupe against load_memory(), call remember(). Run it after `done`
    without delaying the stream. Returns the facts stored.
    """
    return []
