"""FastAPI app: POST /api/chat (SSE) plus read endpoints for conversations and traces."""

import json
import os
import re
from collections import Counter
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sse_starlette import EventSourceResponse

from . import limits, traces
from .agent import Agent
from .db import DB
from .llm import LLM, FakeLLM, GroqLLM
from .platform_client import PlatformClient
from .schemas import ChatRequest


def make_llm() -> LLM:
    provider = os.getenv("LLM_PROVIDER", "fake")
    if provider == "fake":
        return FakeLLM()
    if provider == "groq":
        return GroqLLM()
    raise RuntimeError(f"unknown LLM_PROVIDER {provider!r} (use fake or groq)")


def create_app(db: DB | None = None, llm: LLM | None = None,
               platform: PlatformClient | None = None) -> FastAPI:
    db, llm, platform = db or DB(), llm or make_llm(), platform or PlatformClient()

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        yield
        await platform.aclose()

    app = FastAPI(title="MentorFox study copilot", lifespan=lifespan)
    app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:5173"],
                       allow_methods=["*"], allow_headers=["*"])
    agent = Agent(db, llm, platform)

    @app.get("/api/health")
    def health():
        return {"ok": True, "provider": llm.name}

    @app.post("/api/chat")
    async def chat(req: ChatRequest):
        # TODO(port): student_id comes from the token, not the body (PORTING.md).
        if req.conversation_id:
            conv = db.conversation(req.conversation_id)
            if conv is None:
                raise HTTPException(404, "unknown conversation")
            if conv["student_id"] != req.student_id:
                raise HTTPException(403, "that conversation belongs to another student")
        if req.confirm is None:  # a confirmation answer is not a new message
            try:
                limits.take_message(db, req.student_id)
            except limits.LimitExceeded as e:
                return JSONResponse(
                    status_code=429, headers={"Retry-After": "3600"},
                    content={"error": "daily_limit_reached", "limit": e.limit,
                             "message": "You have used today's messages. Come back tomorrow."})
        return EventSourceResponse(agent.run_turn(req))

    @app.get("/api/conversations/{conversation_id}")
    def conversation(conversation_id: str):
        conv = db.conversation(conversation_id)
        if conv is None:
            raise HTTPException(404, "unknown conversation")
        return {"id": conv["id"], "student_id": conv["student_id"],
                "created_at": conv["created_at"],
                "messages": db.messages(conversation_id)}

    @app.get("/api/students/{student_id}/conversations")
    def student_conversations(student_id: str):
        rows = db.query(
            "SELECT c.id, c.created_at, (SELECT payload FROM messages m WHERE m.conversation_id"
            "=c.id AND m.role='user' ORDER BY m.id LIMIT 1) AS first FROM conversations c"
            " WHERE c.student_id=? ORDER BY c.created_at DESC, c.rowid DESC", (student_id,))
        return [{"id": r["id"], "created_at": r["created_at"],
                 "title": json.loads(r["first"])["content"][:60] if r["first"] else ""}
                for r in rows]

    @app.get("/api/students/{student_id}/usage")
    def student_usage(student_id: str):
        return limits.get_usage(db, student_id)

    _TEST_PAT = re.compile(
        r"(react|java|css|html|python|javascript)[\s-]*(basics|test|quiz)", re.IGNORECASE)

    @app.get("/api/students/{student_id}/weekly-summary")
    def student_weekly_summary(student_id: str, week_of: str | None = None):
        if week_of:
            start = datetime.fromisoformat(week_of).replace(tzinfo=UTC)
        else:
            start = datetime.now(UTC)
        monday = start - timedelta(days=start.weekday())
        sunday = monday + timedelta(days=6)
        date_from = monday.date().isoformat()
        date_to = sunday.date().isoformat()
        rows = db.query(
            "SELECT m.payload, m.created_at, c.id as conv_id FROM messages m"
            " JOIN conversations c ON m.conversation_id = c.id"
            " WHERE c.student_id=? AND m.role='user'"
            " AND m.created_at >= ? AND m.created_at <= ?"
            " ORDER BY m.created_at",
            (student_id, date_from, date_to + "T23:59:59"),
        )
        questions = []
        for r in rows:
            payload = json.loads(r["payload"])
            content = payload.get("content", "")
            if content.strip():
                questions.append({"text": content, "conversation_id": r["conv_id"],
                                  "at": r["created_at"]})
        topics: Counter = Counter()
        for q in questions:
            m = _TEST_PAT.search(q["text"])
            if m:
                topics[m.group(1).lower()] += 1
            elif any(kw in q["text"].lower() for kw in ("mentor", "book", "slot")):
                topics["mentor booking"] += 1
            elif any(kw in q["text"].lower() for kw in ("plan", "today", "schedule")):
                topics["daily plan"] += 1
            elif any(kw in q["text"].lower() for kw in ("progress", "how am i")):
                topics["progress"] += 1
            elif any(kw in q["text"].lower() for kw in ("code", "run", "error", "fail")):
                topics["code help"] += 1
        return {"student_id": student_id, "week": f"{date_from} to {date_to}",
                "total_messages": len(questions), "questions": questions,
                "top_topics": dict(topics.most_common(10))}

    @app.get("/api/reports/confusion")
    def confusion_report():
        rows = db.query(
            "SELECT h.item, h.student_id, COUNT(*) as ask_count"
            " FROM hints_given h GROUP BY h.item, h.student_id"
            " ORDER BY ask_count DESC", ())
        item_data: dict[str, dict] = {}
        for r in rows:
            item = r["item"]
            if item not in item_data:
                item_data[item] = {"item": item, "students": [], "total_asks": 0}
            item_data[item]["students"].append(
                {"student_id": r["student_id"], "asks": r["ask_count"]})
            item_data[item]["total_asks"] += r["ask_count"]
        return sorted(item_data.values(), key=lambda x: x["total_asks"], reverse=True)

    @app.get("/api/traces")
    def list_traces(
        student_id: str,
        date_from: str | None = None,
        date_to: str | None = None,
        tool_name: str | None = None,
        failed_only: bool = False,
    ):
        return traces.list_traces(
            db, student_id, date_from=date_from, date_to=date_to,
            tool_name=tool_name, failed_only=failed_only,
        )

    @app.get("/api/traces/{trace_id}")
    def get_trace(trace_id: str):
        t = traces.get_trace(db, trace_id)
        if t is None:
            raise HTTPException(404, "unknown trace")
        return t

    return app


app = create_app()
