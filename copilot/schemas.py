"""Pydantic models for the chat request and every SSE event (docs/interns/copilot/CONTRACT.md)."""

from typing import ClassVar

from pydantic import BaseModel, Field, model_validator

ID = r"^[A-Za-z0-9_.-]{1,64}$"


class Confirm(BaseModel):
    id: str
    approved: bool


class ChatRequest(BaseModel):
    student_id: str = Field(pattern=ID)
    conversation_id: str | None = Field(default=None, pattern=ID)
    message: str = Field(default="", max_length=4000)
    confirm: Confirm | None = None

    @model_validator(mode="after")
    def _needs_message_or_confirm(self):
        if self.confirm is None and not self.message.strip():
            raise ValueError("message is required unless confirm is set")
        if self.confirm is not None and self.conversation_id is None:
            raise ValueError("confirm needs the conversation_id of the paused conversation")
        return self


class Usage(BaseModel):
    prompt_tokens: int = 0
    completion_tokens: int = 0
    cost_usd: float = 0.0


class _Event(BaseModel):
    event: ClassVar[str]


class StartEvent(_Event):
    event: ClassVar[str] = "start"
    conversation_id: str
    trace_id: str


class TokenEvent(_Event):
    event: ClassVar[str] = "token"
    text: str


class ToolCallEvent(_Event):
    event: ClassVar[str] = "tool_call"
    id: str
    name: str
    args: dict


class ToolResultEvent(_Event):
    event: ClassVar[str] = "tool_result"
    id: str
    name: str
    ok: bool
    summary: str


class ConfirmEvent(_Event):
    event: ClassVar[str] = "confirm"
    id: str
    action: str
    summary: str


class DoneEvent(_Event):
    event: ClassVar[str] = "done"
    trace_id: str
    usage: Usage


class ErrorEvent(_Event):
    event: ClassVar[str] = "error"
    message: str


def sse(ev: _Event) -> dict:
    """The dict sse-starlette turns into `event: <name>` + `data: <json>`."""
    return {"event": ev.event, "data": ev.model_dump_json()}
