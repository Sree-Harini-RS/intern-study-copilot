"""LLM providers. Each yields dict chunks:
  {"type": "token", "text": str}
  {"type": "tool_calls", "calls": [{"id", "name", "args"}]}
  {"type": "usage", "prompt_tokens": int, "completion_tokens": int}
"""

import asyncio
import json
import logging
import os
import uuid
from collections.abc import AsyncIterator
from typing import Protocol

from .hints import hint_level

log = logging.getLogger(__name__)

MAX_HISTORY_MESSAGES = 40
MAX_HISTORY_CHARS = 60_000


class ModelError(Exception):
    """A model/provider error translated to a student-readable message."""

    def __init__(self, message: str):
        super().__init__(message)


def cap_history(messages: list[dict], max_msgs: int = MAX_HISTORY_MESSAGES,
                max_chars: int = MAX_HISTORY_CHARS) -> list[dict]:
    if len(messages) <= 1:
        return messages
    system = [messages[0]] if messages and messages[0]["role"] == "system" else []
    rest = messages[len(system):]
    if len(rest) > max_msgs:
        rest = rest[-max_msgs:]
    total = sum(len(json.dumps(m)) for m in rest)
    while total > max_chars and len(rest) > 2:
        total -= len(json.dumps(rest[0]))
        rest = rest[1:]
    # Always start the history at a user message so we never send an orphaned tool reply
    # (Groq rejects assistant tool_calls without the matching tool result).
    while rest and rest[0]["role"] not in ("user",):
        rest = rest[1:]
    return system + rest


class LLM(Protocol):
    name: str

    def stream(self, messages: list[dict], tools: list[dict]) -> AsyncIterator[dict]: ...


class GroqLLM:
    """Groq through its OpenAI-compatible endpoint."""

    name = "groq"

    def __init__(self):
        key = os.getenv("GROQ_API_KEY")
        if not key:
            raise RuntimeError("LLM_PROVIDER=groq needs GROQ_API_KEY (see .env.example)")
        from openai import AsyncOpenAI

        self.model = os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile")
        self.client = AsyncOpenAI(api_key=key, base_url="https://api.groq.com/openai/v1",
                                  timeout=30.0, max_retries=1)

    async def stream(self, messages, tools):
        messages = cap_history(messages)
        try:
            resp = await self.client.chat.completions.create(
                model=self.model, messages=messages, tools=tools or None, stream=True,
                stream_options={"include_usage": True},
            )
        except Exception as e:
            raise _map_error(e) from e
        acc: dict[int, dict] = {}
        try:
            async for chunk in resp:
                if chunk.usage:
                    yield {"type": "usage", "prompt_tokens": chunk.usage.prompt_tokens,
                           "completion_tokens": chunk.usage.completion_tokens}
                if not chunk.choices:
                    continue
                delta = chunk.choices[0].delta
                if delta.content:
                    yield {"type": "token", "text": delta.content}
                for tc in delta.tool_calls or []:
                    slot = acc.setdefault(tc.index, {"id": "", "name": "", "args": ""})
                    slot["id"] = tc.id or slot["id"]
                    if tc.function:
                        slot["name"] += tc.function.name or ""
                        slot["args"] += tc.function.arguments or ""
        except Exception as e:
            raise _map_error(e) from e
        if acc:
            calls = []
            for slot in acc.values():
                try:
                    args = json.loads(slot["args"] or "{}")
                except json.JSONDecodeError:
                    args = {"_invalid_json": slot["args"][:200]}
                calls.append({"id": slot["id"] or f"call_{uuid.uuid4().hex[:8]}",
                              "name": slot["name"], "args": args if isinstance(args, dict) else {}})
            yield {"type": "tool_calls", "calls": calls}


def _map_error(e: Exception) -> Exception:
    from openai import APIStatusError, APITimeoutError, RateLimitError

    if isinstance(e, RateLimitError):
        body = getattr(getattr(e, "response", None), "text", "")
        log.warning("model rate limited: %s | response: %s", e, body)
        return ModelError("The AI is busy right now. Please try again in a moment.")
    if isinstance(e, APITimeoutError):
        log.warning("model timed out: %s", e)
        return ModelError("The AI took too long to respond. Please try again.")
    if isinstance(e, APIStatusError) and e.status_code >= 500:
        log.warning("model server error (%d): %s", e.status_code, e)
        return ModelError("The AI service is having issues. Please try again shortly.")
    if isinstance(e, (ModelError, asyncio.CancelledError)):
        return e
    log.exception("unexpected model error")
    return ModelError("Something went wrong with the AI. Please try again.")


def _call(name: str, **args) -> dict:
    return {"id": f"call_{uuid.uuid4().hex[:8]}", "name": name, "args": args}


class FakeLLM:
    """Deterministic keyword brain so the whole product demos with no key."""

    name = "fake"

    async def stream(self, messages, tools):
        text, calls = self._decide(messages)
        delay = float(os.getenv("FAKE_TOKEN_DELAY_MS", "15")) / 1000
        for i, word in enumerate(text.split(" ")):
            yield {"type": "token", "text": word if i == 0 else " " + word}
            if delay:
                await asyncio.sleep(delay)
        if calls:
            yield {"type": "tool_calls", "calls": calls}
        yield {"type": "usage", "prompt_tokens": len(json.dumps(messages)) // 4,
               "completion_tokens": max(1, len(text) // 4)}

    def _decide(self, messages: list[dict]) -> tuple[str, list[dict]]:
        last_user = max(i for i, m in enumerate(messages) if m["role"] == "user")
        said = messages[last_user]["content"].lower()
        names: dict[str, str] = {}
        results: list[tuple[str, dict]] = []  # (tool name, parsed content) since the last user msg
        for m in messages[last_user + 1:]:
            for tc in m.get("tool_calls") or []:
                names[tc["id"]] = tc["function"]["name"]
            if m["role"] == "tool":
                results.append((names.get(m["tool_call_id"], "?"), json.loads(m["content"])))
        name, data = results[-1] if results else ("", {})
        raw = data.get("raw", data)

        if data and data.get("ok") is False and not data.get("declined"):
            return f"Sorry, I could not do that: {data.get('error', 'something went wrong')}.", []

        if "today" in said:
            if not results:
                return "Let me look at your plan.", [_call("get_today_plan")]
            items = "; ".join(f"{i}. {t['title']} ({t['minutes']} min)"
                              for i, t in enumerate(data["tasks"], 1))
            return (f"Today you have {len(data['tasks'])} things, about "
                    f"{data['total_minutes']} minutes: {items}. Start with the first one."), []

        if "book" in said:
            if not results:
                day = next((d for d in ("monday", "tuesday", "wednesday", "thursday", "friday")
                            if d in said), "thursday")
                return "Let me check the open mentor slots.", [_call("list_mentor_slots", day=day)]
            if name == "list_mentor_slots":
                if not raw["slots"]:
                    return f"There are no free mentor slots on {raw['day']}.", []
                s = raw["slots"][0]
                return (f"I found {s['mentor']} on {s['day']} at {s['start']}. "
                        "I will ask you to confirm before I book it."), [
                    _call("book_mentor_slot", slot_id=s["id"])]
            if data.get("declined"):
                return "No problem, I have not booked anything.", []
            s = data["slot"]
            return f"You are booked with {s['mentor']} on {s['day']} at {s['start']}.", []

        if "fail" in said or "test" in said:
            if not results:
                test_id = "java-basics" if "java" in said else "react-basics"
                call = _call("get_test_result", test_id=test_id)
                return "Let me look at that test result.", [call]
            if raw["status"] == "passed":
                return (f"You passed the {raw['title']} with {raw['score']}/{raw['total']}. "
                        "Well done."), []
            level = hint_level(raw["attempts"] - 1)
            topic = raw["missed_topics"][0] if raw["missed_topics"] else "the lesson"
            hint = {1: f"Revisit the lesson on {topic}. What did you expect to happen?",
                    2: f"Look again at your answers on {topic}. Where does your code or choice "
                       "differ from what the lesson shows?",
                    3: f"Here is a similar example on a different problem about {topic}. Walk "
                       "through it step by step, then apply the same steps to yours."}[level]
            return (f"You scored {raw['score']}/{raw['total']} on the {raw['title']} after "
                    f"{raw['attempts']} tries. I will not give you the answers, but here is a "
                    f"level {level} hint: {hint}"), []

        return ("Hi, I am your study copilot. I can show your plan for today, your progress, "
                "your test results and code runs, and book a mentor slot for you."), []

