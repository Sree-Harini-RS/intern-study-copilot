from ..platform_client import PlatformClient
from .base import Tool, ToolResult, schema, stub


async def run(platform: PlatformClient, args: dict) -> ToolResult:
    raw = await platform.mentor_slots(args["student_id"], args["day"])
    # TODO(intern): shape this: sorted slots, readable times, a clear "none free" result.
    return stub(raw, "list_mentor_slots")


TOOL = Tool("list_mentor_slots", "Free mentor slots for a weekday.",
            schema(day="Weekday in lower case, for example thursday"), run)
