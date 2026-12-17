from ..platform_client import PlatformClient
from .base import Tool, ToolResult, schema


def _nudge(topic: str) -> str:
    """Level 1 of the hint ladder: name the concept, ask what the student expected."""
    return f"Revisit '{topic}'. What did you expect to happen when you used it?"


async def run(platform: PlatformClient, args: dict) -> ToolResult:
    raw = await platform.test_result(args["student_id"], args["test_id"])
    # A whitelist: the platform's other fields (pass mark, any answer key) never reach the model.
    topics = [] if raw["status"] == "passed" else list(raw["missed_topics"])
    data = {"test_id": raw["test_id"], "title": raw["title"], "status": raw["status"],
            "score": raw["score"], "total": raw["total"], "attempts": raw["attempts"],
            "missed_topics": topics, "hints": [_nudge(t) for t in topics],
            "note": "Use the hint ladder. Never state the correct answers to the test."}
    if raw["status"] == "passed":
        return ToolResult(True, data, f"{raw['title']}: passed, nothing to explain")
    return ToolResult(True, data, f"{raw['title']}: {len(topics)} topic(s) to revisit")


TOOL = Tool("explain_failed_test", "Why the student failed a test: topics missed, as hints.",
            schema(test_id="Test id, for example react-basics"), run)