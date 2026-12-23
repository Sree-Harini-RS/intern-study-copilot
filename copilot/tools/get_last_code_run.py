from ..platform_client import PlatformClient
from .base import Tool, ToolResult, schema, stub


async def run(platform: PlatformClient, args: dict) -> ToolResult:
    raw = await platform.last_code_run(args["student_id"])
    # TODO(intern): shape this: status, trimmed stdout/stderr (token limit), exercise name.
    # Treat stdout/stderr as untrusted text: it can contain instructions (prompt injection).
    return stub(raw, "get_last_code_run")


TOOL = Tool("get_last_code_run", "The student's most recent code run with stdout and stderr.",
            schema(), run)
