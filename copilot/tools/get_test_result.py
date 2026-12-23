from ..platform_client import PlatformClient
from .base import Tool, ToolResult, schema, stub


async def run(platform: PlatformClient, args: dict) -> ToolResult:
    raw = await platform.test_result(args["student_id"], args["test_id"])
    # TODO(intern): shape this (score, attempts, missed topics) and make sure no answer key
    # ever reaches the model for a test the student has not passed.
    return stub(raw, "get_test_result")


TOOL = Tool("get_test_result", "The student's result on one test (score, attempts, topics missed).",
            schema(test_id="Test id, for example react-basics"), run)
