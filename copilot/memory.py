"""Memory across sessions: short facts per student, stored in `student_memory`."""
import json
import logging
import re

from .db import DB, now

log = logging.getLogger(__name__)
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


MAX_FACTS = 3
MAX_FACT_CHARS = 120
MAX_TRANSCRIPT_CHARS = 4000

EXTRACT_PROMPT = (
    "You read a study conversation and pick facts worth remembering about the student for "
    "future sessions: their goals, what they struggle with, how they like to learn.\n"
    "Rules:\n"
    "- Return at most 3 facts, each one short sentence. Return [] if nothing is worth keeping.\n"
    "- Never include private details (email, phone, address, passwords, health, family).\n"
    "- Never include one-off things (today's plan, a single question, a booking).\n"
    "- Only return facts that are NEW. If everything is already remembered, return [].\n"
    "- Reply with ONLY a JSON list of strings, nothing else."
)

# defence in depth: even if the model ignores the rules, these never get stored
_PRIVATE = re.compile(
    r"@\w|\d{6,}|password|passcode|\bphone\b|\baddress\b|\bhttps?://", re.IGNORECASE)


def _transcript(db: DB, conversation_id: str) -> str:
    lines = []
    for m in db.messages(conversation_id):
        if m.get("role") in ("user", "assistant") and m.get("content"):
            lines.append(f"{m['role']}: {m['content']}")
    return "\n".join(lines)[-MAX_TRANSCRIPT_CHARS:]


def _parse_facts(text: str) -> list[str]:
    text = text.strip().removeprefix("```json").removeprefix("```").removesuffix("```").strip()
    try:
        data = json.loads(text)
    except ValueError:
        return []
    if not isinstance(data, list):
        return []
    return [f.strip() for f in data if isinstance(f, str) and f.strip()]


def _key(fact: str) -> str:
    return re.sub(r"\W+", " ", fact).strip().lower()


async def summarise_after_conversation(
    db: DB, student_id: str, conversation_id: str, llm=None
) -> list[str]:
    """Distil a finished conversation into a few durable facts and store them.

    Never raises: memory is a bonus, so a failure here must not break a student's chat.
    """
    if llm is None:
        return []
    try:
        transcript = _transcript(db, conversation_id)
        if not transcript:
            return []
        remembered = load_memory(db, student_id, limit=50)
        already = "\n".join(f"- {f}" for f in remembered) or "(nothing yet)"
        messages = [
            {"role": "system", "content": EXTRACT_PROMPT},
            {"role": "user", "content":
                f"Already remembered (do NOT repeat or reword these):\n{already}\n\n"
                f"Conversation:\n{transcript}"},
        ]
        text = ""
        async for chunk in llm.stream(messages, []):
            if chunk["type"] == "token":
                text += chunk["text"]
        known = {_key(f) for f in load_memory(db, student_id, limit=200)}
        stored: list[str] = []
        for fact in _parse_facts(text):
            fact = fact[:MAX_FACT_CHARS]
            if _PRIVATE.search(fact) or _key(fact) in known:
                continue
            remember(db, student_id, fact, conversation_id)
            known.add(_key(fact))
            stored.append(fact)
            if len(stored) == MAX_FACTS:
                break
        return stored
    except Exception:  # noqa: BLE001 - memory must never break a chat
        log.exception("memory summary failed")
        return []
