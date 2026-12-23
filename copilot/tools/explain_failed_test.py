from ..platform_client import PlatformClient
from .base import Tool, ToolResult, schema, stub


async def run(platform: PlatformClient, args: dict) -> ToolResult:
    raw = await platform.test_result(args["student_id"], args["test_id"])
    # TODO(intern): turn the missed topics into a hint-ladder explanation (see hints.py).
    # Never include the correct answers.
    return stub(raw, "explain_failed_test")


TOOL = Tool("explain_failed_test", "Why the student failed a test: topics missed, as hints.",
            schema(test_id="Test id, for example react-basics"), run)
