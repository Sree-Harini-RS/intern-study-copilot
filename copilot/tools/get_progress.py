from ..platform_client import PlatformClient
from .base import Tool, ToolResult, schema


async def run(platform: PlatformClient, args: dict) -> ToolResult:
    raw = await platform.progress(args["student_id"])
    data = {"roadmap": raw["roadmap"], "stage": raw["stage"], "percent": raw["percent"],
            "streak_days": raw["streak_days"],
            "lessons": f"{raw['lessons_done']}/{raw['lessons_total']}"}
    return ToolResult(True, data, f"{raw['roadmap']}: {raw['percent']}% done, stage {raw['stage']}")


TOOL = Tool("get_progress", "The student's roadmap progress: stage, percent, streak.",
            schema(), run)
