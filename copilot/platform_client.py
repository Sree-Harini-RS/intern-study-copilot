"""httpx client for the platform API. At port time this points at the real studentservice."""

import os
import re

import httpx


class PlatformError(Exception):
    def __init__(self, message: str, status: int | None = None):
        super().__init__(message)
        self.status = status  # HTTP status when the platform answered, None if unreachable

_SEGMENT = re.compile(r"^[A-Za-z0-9_-]{1,64}$")


def segment(value: str, what: str) -> str:
    """A model-chosen id that goes into a URL path. Anything but a plain id is refused before it
    reaches the platform, so the model can never steer a call to another path (../, ?, a slash)."""
    if not isinstance(value, str) or not _SEGMENT.match(value):
        raise ValueError(f"{what} is not a valid id")
    return value


class PlatformClient:
    def __init__(self, client: httpx.AsyncClient | None = None):
        self._client = client or httpx.AsyncClient(
            base_url=os.getenv("PLATFORM_API_URL", "http://localhost:8010"), timeout=10.0
        )

    async def aclose(self) -> None:
        await self._client.aclose()

    def _headers(self, student_id: str) -> dict:
        # Mock platform needs no auth. PORTING.md: send the student's own bearer token here.
        return {}

    async def _call(self, method: str, path: str, student_id: str, **kw):
        try:
            r = await self._client.request(method, path, headers=self._headers(student_id), **kw)
            r.raise_for_status()
            return r.json()
        except httpx.HTTPStatusError as e:
            detail = e.response.text[:200]
            raise PlatformError(f"platform returned {e.response.status_code}: {detail}",
                                status=e.response.status_code) from e
        except httpx.HTTPError as e:
            raise PlatformError(f"platform unreachable: {type(e).__name__}") from e

    async def today(self, student_id: str):
        sid = segment(student_id, "student_id")
        return await self._call("GET", f"/students/{sid}/today", student_id)

    async def progress(self, student_id: str):
        sid = segment(student_id, "student_id")
        return await self._call("GET", f"/students/{sid}/progress", student_id)

    async def test_result(self, student_id: str, test_id: str):
        return await self._call("GET", f"/tests/{segment(test_id, 'test_id')}", student_id,
                                params={"student_id": student_id})

    async def last_code_run(self, student_id: str):
        return await self._call("GET", "/code-runs/last", student_id,
                                params={"student_id": student_id})

    async def mentor_slots(self, student_id: str, day: str):
        return await self._call("GET", "/mentor-slots", student_id,
                                params={"student_id": student_id, "day": day})

    async def book_slot(self, student_id: str, slot_id: str):
        slot = segment(slot_id, "slot_id")
        return await self._call("POST", f"/mentor-slots/{slot}/book", student_id,
                                json={"student_id": student_id})
