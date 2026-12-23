from ..platform_client import PlatformClient
from .base import Tool, ToolResult, schema


async def run(platform: PlatformClient, args: dict) -> ToolResult:
    raw = await platform.today(args["student_id"])
    tasks = [{"title": t["title"], "kind": t["kind"], "minutes": t["minutes"]}
             for t in raw["tasks"]]
    total = sum(t["minutes"] for t in tasks)
    return ToolResult(True, {"date": raw["date"], "tasks": tasks, "total_minutes": total},
                      f"{len(tasks)} tasks today, about {total} minutes")


TOOL = Tool("get_today_plan", "The student's plan for today: lessons, practice and tests.",
            schema(), run)
