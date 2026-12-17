"""Fake MentorFox platform API (port 8010). Static data, in-memory bookings, no auth."""

import json
from copy import deepcopy
from pathlib import Path

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

DATA = Path(__file__).parent / "data"


def _load(name: str):
    return json.loads((DATA / name).read_text())


class BookIn(BaseModel):
    student_id: str


def create_app() -> FastAPI:
    app = FastAPI(title="MentorFox mock platform")
    students, tests, runs = _load("students.json"), _load("tests.json"), _load("code_runs.json")
    slots = deepcopy(_load("slots.json"))

    def student(student_id: str) -> dict:
        if student_id not in students:
            raise HTTPException(404, f"unknown student {student_id}")
        return students[student_id]

    @app.get("/students/{student_id}/today")
    def today(student_id: str):
        return student(student_id)["today"]

    @app.get("/students/{student_id}/progress")
    def progress(student_id: str):
        return student(student_id)["progress"]

    @app.get("/tests/{test_id}")
    def test_result(test_id: str, student_id: str):
        student(student_id)
        found = tests.get(test_id, {}).get(student_id)
        if not found:
            raise HTTPException(404, f"no result for test {test_id}")
        return found

    @app.get("/code-runs/last")
    def last_code_run(student_id: str):
        student(student_id)
        if student_id not in runs:
            raise HTTPException(404, "no code runs yet")
        return runs[student_id]

    @app.get("/mentor-slots")
    def mentor_slots(student_id: str, day: str):
        student(student_id)
        free = [s for s in slots if s["student_id"] == student_id
                and s["day"] == day.lower() and s["booked_by"] is None]
        return {"day": day.lower(), "slots": [
            {k: s[k] for k in ("id", "day", "start", "mentor")} for s in free]}

    @app.post("/mentor-slots/{slot_id}/book")
    def book(slot_id: str, body: BookIn):
        slot = next((s for s in slots if s["id"] == slot_id and s["student_id"] == body.student_id),
                    None)
        if slot is None:
            raise HTTPException(404, f"no slot {slot_id}")
        if slot["booked_by"] not in (None, body.student_id):
            raise HTTPException(409, "slot already taken")
        already = slot["booked_by"] == body.student_id
        slot["booked_by"] = body.student_id
        return {"booked": True, "already_booked": already, "slot": {
            k: slot[k] for k in ("id", "day", "start", "mentor")}}

    return app


app = create_app()
