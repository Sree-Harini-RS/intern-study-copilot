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


PRICE_TABLE: dict[str, tuple[float, float]] = {
    "llama-3.3-70b-versatile": (0.59, 0.79),
    "llama-3.1-8b-instant": (0.05, 0.08),
    "llama-3.1-70b-versatile": (0.59, 0.79),
    "llama-3.1-405b-reasoning": (2.00, 2.00),
    "mixtral-8x7b-32768": (0.24, 0.24),
    "gemma2-9b-it": (0.20, 0.20),
    "openai/gpt-oss-120b": (0.59, 0.79),
    "fake": (0.0, 0.0),
}

DEFAULT_PRICES = (0.59, 0.79)


def model_prices(model: str | None = None) -> tuple[float, float]:
    model = model or os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile")
    return PRICE_TABLE.get(model, DEFAULT_PRICES)


def cost_usd(prompt_tokens: int, completion_tokens: int, model: str | None = None) -> float:
    p, c = model_prices(model)
    return round((prompt_tokens * p + completion_tokens * c) / 1_000_000, 6)


def record_tokens(
    db: DB, student_id: str, prompt_tokens: int, completion_tokens: int,
    model: str | None = None,
) -> float:
    cost = cost_usd(prompt_tokens, completion_tokens, model)
    db.execute("INSERT OR IGNORE INTO usage (student_id, day) VALUES (?,?)", (student_id, _today()))
    db.execute(
        "UPDATE usage SET prompt_tokens = prompt_tokens + ?, completion_tokens = completion_tokens"
        " + ?, cost_usd = cost_usd + ? WHERE student_id=? AND day=?",
        (prompt_tokens, completion_tokens, cost, student_id, _today()),
    )
    return cost


def get_usage(db: DB, student_id: str) -> list[dict]:
    rows = db.query(
        "SELECT day, messages, prompt_tokens, completion_tokens, cost_usd"
        " FROM usage WHERE student_id=? ORDER BY day DESC LIMIT 30",
        (student_id,),
    )
    return [dict(r) for r in rows]
