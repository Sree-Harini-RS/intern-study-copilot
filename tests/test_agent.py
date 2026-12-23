import pytest

from copilot.llm import ModelError, cap_history


def names(events):
    return [n for n, _ in events]


async def test_today_streams_tokens_and_calls_the_tool(env):
    chat, _, _ = env
    status, ev = await chat.post(student_id="s1", message="what should I do today")
    assert status == 200
    assert names(ev)[0] == "start" and names(ev)[-1] == "done"
    assert ("tool_call" in names(ev)) and ("tool_result" in names(ev))
    call = next(d for n, d in ev if n == "tool_call")
    assert call["name"] == "get_today_plan" and call["args"]["student_id"] == "s1"
    text = "".join(d["text"] for n, d in ev if n == "token")
    assert "useState and events" in text  # grounded in the mock plan
    assert ev[-1][1]["usage"]["prompt_tokens"] > 0


async def test_model_cannot_act_for_another_student(env):
    chat, _, _ = env
    _, ev = await chat.post(student_id="s2", message="today please")
    text = "".join(d["text"] for n, d in ev if n == "token")
    assert "Java collections" in text and "useState" not in text


async def test_book_flow_confirm_round_trip(env):
    chat, _, db = env
    _, ev = await chat.post(student_id="s2", message="book a mentor slot on thursday")
    assert names(ev)[-1] == "confirm"  # the agent stops here, no done
    assert "book_mentor_slot" not in [d["name"] for n, d in ev if n == "tool_call"]
    conf = ev[-1][1]
    assert conf["action"] == "book_mentor_slot"
    conv_id = ev[0][1]["conversation_id"]

    _, ev2 = await chat.post(student_id="s2", conversation_id=conv_id,
                             confirm={"id": conf["id"], "approved": True})
    assert [d["name"] for n, d in ev2 if n == "tool_call"] == ["book_mentor_slot"]
    assert next(d for n, d in ev2 if n == "tool_result")["ok"] is True
    assert "booked" in "".join(d["text"] for n, d in ev2 if n == "token")
    assert names(ev2)[-1] == "done"

    # answering the same confirmation twice must not book twice
    _, ev3 = await chat.post(student_id="s2", conversation_id=conv_id,
                             confirm={"id": conf["id"], "approved": True})
    assert names(ev3)[-1] == "error"


async def test_declined_booking_runs_no_tool(env):
    chat, _, _ = env
    _, ev = await chat.post(student_id="s2", message="book me a slot")
    conf = ev[-1][1]
    _, ev2 = await chat.post(student_id="s2", conversation_id=ev[0][1]["conversation_id"],
                             confirm={"id": conf["id"], "approved": False})
    assert "tool_call" not in names(ev2)
    assert "not booked" in "".join(d["text"] for n, d in ev2 if n == "token")


async def test_failed_test_gets_a_hint_not_the_answer(env):
    chat, _, _ = env
    _, ev = await chat.post(student_id="s1", message="why did I fail the react test")
    text = "".join(d["text"] for n, d in ev if n == "token")
    assert "hint" in text and "will not give you the answers" in text


async def test_daily_limit_returns_429(env, monkeypatch):
    chat, _, _ = env
    monkeypatch.setenv("COPILOT_DAILY_MESSAGES", "2")
    for _ in range(2):
        assert (await chat.post(student_id="s1", message="hello"))[0] == 200
    status, body = await chat.post(student_id="s1", message="hello")
    assert status == 429 and body["error"] == "daily_limit_reached" and body["limit"] == 2
    assert (await chat.post(student_id="s2", message="hello"))[0] == 200  # per student


async def test_trace_records_the_conversation(env):
    chat, client, _ = env
    _, ev = await chat.post(student_id="s1", message="what should I do today")
    trace_id = ev[0][1]["trace_id"]
    listed = (await client.get("/api/traces", params={"student_id": "s1"})).json()
    assert [t["id"] for t in listed] == [trace_id]
    t = (await client.get(f"/api/traces/{trace_id}")).json()
    assert t["status"] == "ok" and len(t["model_calls"]) == 2  # tool call, then the answer
    assert t["model_calls"][0]["messages"][0]["role"] == "system"
    assert t["tool_calls"][0]["name"] == "get_today_plan" and t["tool_calls"][0]["ms"] >= 0


async def test_conversation_endpoints_and_ownership(env):
    chat, client, _ = env
    _, ev = await chat.post(student_id="s1", message="hello there")
    cid = ev[0][1]["conversation_id"]
    conv = (await client.get(f"/api/conversations/{cid}")).json()
    assert [m["role"] for m in conv["messages"]] == ["user", "assistant"]
    lst = (await client.get("/api/students/s1/conversations")).json()
    assert lst[0]["id"] == cid and lst[0]["title"] == "hello there"
    status, _ = await chat.post(student_id="s2", conversation_id=cid, message="hi")
    assert status == 403


async def test_bad_request_is_422_and_health_ok(env):
    chat, client, _ = env
    assert (await chat.post(student_id="s1", message="  "))[0] == 422
    assert (await client.get("/api/health")).json()["ok"] is True


async def test_platform_error_becomes_a_failed_tool_result(env):
    chat, _, _ = env
    _, ev = await chat.post(student_id="nobody", message="today")
    assert next(d for n, d in ev if n == "tool_result")["ok"] is False
    assert names(ev)[-1] == "done"


@pytest.mark.skip(reason="TODO(intern): memory summary after a conversation")
async def test_memory_summary_is_stored_and_used_next_session(env):
    ...


def test_cap_history_keeps_system_and_trims_old():
    system = {"role": "system", "content": "You are a helper."}
    msgs = [system] + [{"role": "user", "content": f"msg {i}"} for i in range(100)]
    capped = cap_history(msgs, max_msgs=5)
    assert capped[0] == system
    assert len(capped) == 6  # system + 5
    assert capped[-1]["content"] == "msg 99"


def test_cap_history_trims_by_char_limit():
    system = {"role": "system", "content": "sys"}
    msgs = [system] + [{"role": "user", "content": "x" * 1000} for _ in range(20)]
    capped = cap_history(msgs, max_msgs=20, max_chars=3000)
    assert len(capped) < len(msgs)
    assert capped[0] == system


def test_model_error_is_student_friendly():
    err = ModelError("The AI is busy right now. Please try again in a moment.")
    assert "busy" in str(err)
    assert isinstance(err, Exception)
