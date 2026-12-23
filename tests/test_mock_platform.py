import httpx
import pytest

from mock_platform.main import create_app


@pytest.fixture
async def mock():
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=create_app()),
                                 base_url="http://mock") as c:
        yield c


async def test_students_and_data(mock):
    today = (await mock.get("/students/s1/today")).json()
    assert today["tasks"][0]["title"] == "useState and events"
    t = (await mock.get("/tests/react-basics", params={"student_id": "s1"})).json()
    assert t["status"] == "failed" and t["attempts"] == 2
    run = (await mock.get("/code-runs/last", params={"student_id": "s1"})).json()
    assert "TypeError" in run["stderr"]
    assert (await mock.get("/students/zz/today")).status_code == 404


async def test_booking_is_idempotent_and_exclusive(mock):
    slots = (await mock.get("/mentor-slots", params={"student_id": "s2", "day": "thursday"})).json()
    assert len(slots["slots"]) == 2
    sid = slots["slots"][0]["id"]
    first = (await mock.post(f"/mentor-slots/{sid}/book", json={"student_id": "s2"})).json()
    again = (await mock.post(f"/mentor-slots/{sid}/book", json={"student_id": "s2"})).json()
    assert first["already_booked"] is False and again["already_booked"] is True
    left = (await mock.get("/mentor-slots", params={"student_id": "s2", "day": "thursday"})).json()
    assert len(left["slots"]) == 1
