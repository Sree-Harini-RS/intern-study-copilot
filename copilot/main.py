"""FastAPI app: POST /api/chat (SSE) plus read endpoints for conversations and traces."""

import json
import os
from contextlib import asynccontextmanager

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

    @app.get("/api/traces")
    def list_traces(student_id: str):
        return traces.list_traces(db, student_id)

    @app.get("/api/traces/{trace_id}")
    def get_trace(trace_id: str):
        t = traces.get_trace(db, trace_id)
        if t is None:
            raise HTTPException(404, "unknown trace")
        return t

    return app


app = create_app()
