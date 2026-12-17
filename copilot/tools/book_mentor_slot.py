from ..platform_client import PlatformClient, PlatformError
from .base import Tool, ToolResult, schema


async def run(platform: PlatformClient, args: dict) -> ToolResult:
    # The agent only reaches this after the student approved the confirm event.
    # Idempotent: the same booking twice (double approval, retry after a timeout) ends with one
    # booking and a clear message both times. The mock answers already_booked=true; the real
    # platform may answer 409, which we report as "no longer available" instead of crashing.
    try:
        raw = await platform.book_slot(args["student_id"], args["slot_id"])
    except PlatformError as e:
        if e.status == 409:
            return ToolResult(
                False,
                {"error": "slot_unavailable",
                 "note": "That slot is not available any more. Offer to list other slots."},
                "That slot is no longer available")
        raise
    slot = raw["slot"]
    what = f"{slot['mentor']} on {slot['day']} at {slot['start']}"
    if raw.get("already_booked"):
        return ToolResult(True, raw, f"Already booked: {what} (no second booking was made)")
    return ToolResult(True, raw, f"Booked {what}")


TOOL = Tool("book_mentor_slot", "Book a mentor slot for the student. Needs the student's approval.",
            schema(slot_id="Slot id from list_mentor_slots"), run, requires_confirmation=True,
            confirm_text=lambda a: f"Book mentor slot {a.get('slot_id')}?")