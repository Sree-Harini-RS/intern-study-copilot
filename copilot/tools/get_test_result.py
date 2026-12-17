from ..platform_client import PlatformClient
from .base import Tool, ToolResult, schema


async def run(platform: PlatformClient, args: dict) -> ToolResult:
    raw = await platform.test_result(args["student_id"], args["test_id"])
    data = {
        "test_id": raw["test_id"],
        "title": raw["title"],
        "status": raw["status"],
        "score": raw["score"],
        "total": raw["total"],
        "attempts": raw["attempts"],
        "missed_topics": raw["missed_topics"],
    }
    return ToolResult(True, data,
                      f"{raw['title']}: {raw['score']}/{raw['total']}, {raw['status']}")


TOOL = Tool("get_test_result", "The student's result on one test (score, attempts, topics missed).",
            schema(test_id="Test id, for example react-basics"), run)
