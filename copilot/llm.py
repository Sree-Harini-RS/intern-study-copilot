"""LLM providers. Each yields dict chunks:
  {"type": "token", "text": str}
  {"type": "tool_calls", "calls": [{"id", "name", "args"}]}
  {"type": "usage", "prompt_tokens": int, "completion_tokens": int}
"""

import asyncio
import json
import os
import uuid
from collections.abc import AsyncIterator
from typing import Protocol

from .hints import hint_level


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

        self.model = os.getenv("GROQ_MODEL", "openai/gpt-oss-120b")
        self.client = AsyncOpenAI(api_key=key, base_url="https://api.groq.com/openai/v1",
                                                                    timeout=60.0, max_retries=6)

    async def stream(self, messages, tools):
        # TODO(intern): map provider errors (rate limit, timeout, 5xx) to a student-friendly
        # error event, and cap the history sent (token limits).
        resp = await self.client.chat.completions.create(
            model=self.model, messages=messages, tools=tools or None, stream=True,
            stream_options={"include_usage": True},
        )
        acc: dict[int, dict] = {}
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

