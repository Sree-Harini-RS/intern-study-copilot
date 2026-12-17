"""Per-student daily message limit and cost from token counts. Env is read at call time."""

import os
from datetime import UTC, datetime

from .db import DB


class LimitExceeded(Exception):
    def __init__(self, limit: int):
        self.limit = limit
        super().__init__(f"daily limit of {limit} messages reached")


def daily_limit() -> int:
    return int(os.getenv("COPILOT_DAILY_MESSAGES", "100"))


def _today() -> str:
    return datetime.now(UTC).date().isoformat()


def take_message(db: DB, student_id: str) -> None:
    """Count one message or raise LimitExceeded. The check and the increment are one UPDATE."""
    limit, day = daily_limit(), _today()
    db.execute("INSERT OR IGNORE INTO usage (student_id, day) VALUES (?,?)", (student_id, day))
    changed = db.execute(
        "UPDATE usage SET messages = messages + 1 WHERE student_id=? AND day=? AND messages < ?",
        (student_id, day, limit),
    )
    if not changed:
        raise LimitExceeded(limit)


def cost_usd(prompt_tokens: int, completion_tokens: int) -> float:
    # TODO(intern): per-model price table (GROQ_MODEL can change) instead of two flat env prices.
    p = float(os.getenv("COPILOT_PRICE_PROMPT_PER_MTOK", "0.59"))
    c = float(os.getenv("COPILOT_PRICE_COMPLETION_PER_MTOK", "0.79"))
    return round((prompt_tokens * p + completion_tokens * c) / 1_000_000, 6)


def record_tokens(db: DB, student_id: str, prompt_tokens: int, completion_tokens: int) -> float:
    cost = cost_usd(prompt_tokens, completion_tokens)
    db.execute("INSERT OR IGNORE INTO usage (student_id, day) VALUES (?,?)", (student_id, _today()))
    db.execute(
        "UPDATE usage SET prompt_tokens = prompt_tokens + ?, completion_tokens = completion_tokens"
        " + ?, cost_usd = cost_usd + ? WHERE student_id=? AND day=?",
        (prompt_tokens, completion_tokens, cost, student_id, _today()),
    )
    return cost
