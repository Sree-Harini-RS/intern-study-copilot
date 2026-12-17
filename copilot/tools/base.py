from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field

from ..platform_client import PlatformClient


@dataclass
class ToolResult:
    ok: bool
    data: dict
    summary: str  # one line, shown to the student in the page and kept in the trace


def stub(raw: dict, what: str) -> ToolResult:
    """Clear placeholder for tools whose shaping the intern builds."""
    return ToolResult(True, {"stub": True, "note": f"TODO(intern): shape {what}", "raw": raw},
                      f"{what} (unshaped stub)")

_TYPES = {"string": str, "integer": int, "number": (int, float), "boolean": bool,
          "array": list, "object": dict}
_NAMES = {"string": "a string", "integer": "an integer", "number": "a number",
          "boolean": "a boolean", "array": "an array", "object": "an object"}


def _type_ok(value, type_name: str) -> bool:
    if type_name not in _TYPES:
        return True  # a type we do not know about: do not block the call
    if type_name in ("integer", "number") and isinstance(value, bool):
        return False  # True and False are ints in Python, but not numbers for us
    return isinstance(value, _TYPES[type_name])


def check_args(parameters: dict, args) -> str | None:
    """Return a message the model can read to repair its call, or None if the args are fine."""
    if not isinstance(args, dict):
        return "arguments must be a JSON object"
    properties = parameters.get("properties", {})
    for key in parameters.get("required", []):
        if key not in args:
            return f"missing argument: {key}"
    for key, spec in properties.items():
        if key not in args:
            continue
        value = args[key]
        if "type" in spec and not _type_ok(value, spec["type"]):
            return f"argument {key} must be {_NAMES.get(spec['type'], spec['type'])}"
        if "enum" in spec and value not in spec["enum"]:
            return f"argument {key} must be one of: {', '.join(map(str, spec['enum']))}"
    if parameters.get("additionalProperties") is False:
        extra = [k for k in args if k not in properties]
        if extra:
            allowed = ", ".join(k for k in properties if k != "student_id")
            return f"unexpected argument: {', '.join(extra)}. Allowed arguments: {allowed}"
    return None

@dataclass
class Tool:
    name: str
    description: str
    parameters: dict  # JSON schema; every tool takes student_id, which the agent fills in
    run: Callable[[PlatformClient, dict], Awaitable[ToolResult]]
    requires_confirmation: bool = False
    confirm_text: Callable[[dict], str] = field(default=lambda args: "")

    def validate(self, args: dict) -> str | None:
        """Check the model's arguments against the tool's JSON schema."""
        return check_args(self.parameters, args)
        for key in self.parameters.get("required", []):
            if key not in args:
                return f"missing argument: {key}"
        for key, spec in self.parameters["properties"].items():
            if key in args and spec.get("type") == "string" and not isinstance(args[key], str):
                return f"argument {key} must be a string"
        return None


def schema(**props: str) -> dict:
    """Object schema with student_id plus the given string properties (all required)."""
    properties = {"student_id": {"type": "string"}} | {k: {"type": "string", "description": d}
                                                        for k, d in props.items()}
    return {"type": "object", "properties": properties, "required": list(properties),
            "additionalProperties": False}
