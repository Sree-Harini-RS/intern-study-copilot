"""Tool registry. One tool per file; add yours to _TOOLS."""

from . import (
    book_mentor_slot,
    explain_failed_test,
    get_last_code_run,
    get_progress,
    get_test_result,
    get_today_plan,
    list_mentor_slots,
)
from .base import Tool, ToolResult

_TOOLS = [m.TOOL for m in (get_today_plan, get_progress, get_test_result, get_last_code_run,
                           list_mentor_slots, book_mentor_slot, explain_failed_test)]
REGISTRY: dict[str, Tool] = {t.name: t for t in _TOOLS}


def contract_schemas() -> list[dict]:
    """Full schemas (including student_id) as documented in CONTRACT.md."""
    return [{"name": t.name, "description": t.description, "parameters": t.parameters,
             "requires_confirmation": t.requires_confirmation} for t in REGISTRY.values()]


def openai_tools() -> list[dict]:
    """What the model sees. student_id is hidden: the agent sets it from the request,
    so the model can never act for another student."""
    out = []
    for t in REGISTRY.values():
        params = {**t.parameters,
                  "properties": {k: v for k, v in t.parameters["properties"].items()
                                 if k != "student_id"},
                  "required": [k for k in t.parameters["required"] if k != "student_id"]}
        out.append({"type": "function",
                    "function": {"name": t.name, "description": t.description,
                                 "parameters": params}})
    return out


__all__ = ["REGISTRY", "Tool", "ToolResult", "contract_schemas", "openai_tools"]
