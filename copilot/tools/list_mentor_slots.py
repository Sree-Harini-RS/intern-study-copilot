from ..platform_client import PlatformClient
from .base import Tool, ToolResult, schema

WEEKDAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")


def _readable(start: str) -> str:
    """"16:00" -> "4:00 PM". If the time looks odd, hand it back unchanged."""
    try:
        hour, minute = (int(part) for part in start.split(":")[:2])
    except ValueError:
        return start
    return f"{hour % 12 or 12}:{minute:02d} {'AM' if hour < 12 else 'PM'}"


async def run(platform: PlatformClient, args: dict) -> ToolResult:
    day = str(args["day"]).strip().lower()
    if day not in WEEKDAYS:
        return ToolResult(False, {"error": "invalid_day", "allowed": list(WEEKDAYS)},
                          f"{args['day']!r} is not a weekday")
    raw = await platform.mentor_slots(args["student_id"], day)
    slots = [{"id": s["id"], "day": s["day"], "start": s["start"],
              "time": _readable(s["start"]), "mentor": s["mentor"]}
             for s in sorted(raw["slots"], key=lambda s: s["start"])]
    data = {"day": raw["day"], "slots": slots, "count": len(slots)}
    if not slots:
        data["note"] = "No free slots on this day. Offer to check another weekday."
        return ToolResult(True, data, f"No free mentor slots on {raw['day']}")
    return ToolResult(True, data, f"{len(slots)} free slot(s) on {raw['day']}")


TOOL = Tool("list_mentor_slots", "Free mentor slots for a weekday.",
            schema(day="Weekday in lower case, for example thursday"), run)