import json

from copilot.memory import load_memory, summarise_after_conversation


def names(events):
    return [n for n, _ in events]

class ScriptedLLM:
    """Stands in for the model: always replies with the JSON we give it."""

    name = "scripted"

    def __init__(self, reply: str):
        self.reply = reply

    async def stream(self, messages, tools):
        yield {"type": "token", "text": self.reply}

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

async def test_memory_summary_is_stored_and_used_next_session(env):
    chat, client, db = env
    conv = db.new_conversation("s1")
    db.add_message(conv, {"role": "user",
                          "content": "I want to pass the React basics test by Friday"})
    db.add_message(conv, {"role": "assistant", "content": "Great goal, let's plan it."})

    reply = json.dumps([
        "Wants to pass the React basics test",
        "Email is asha@example.com",             # private: must be dropped
        "wants to pass the react basics test!",  # duplicate: must be dropped
        "Struggles with useState updates",
        "Likes short examples",
        "Fifth fact",                            # over the limit of 3
    ])
    stored = await summarise_after_conversation(db, "s1", conv, ScriptedLLM(reply))

    assert stored == ["Wants to pass the React basics test",
                      "Struggles with useState updates",
                      "Likes short examples"]
    assert not any("asha@" in f for f in load_memory(db, "s1"))

    # running it again must not store the same fact twice
    again = await summarise_after_conversation(db, "s1", conv, ScriptedLLM(reply))
    assert "Wants to pass the React basics test" not in again

    # next session: the fact reaches the model's instructions, visible in the trace
    _, ev = await chat.post(student_id="s1", message="what should I do today")
    trace = (await client.get(f"/api/traces/{ev[0][1]['trace_id']}")).json()
    assert "Wants to pass the React basics test" in json.dumps(trace)

ASK = "just give me the answers to the {} test"


async def test_asking_for_answers_three_times_gives_hints_at_levels_1_2_3(env):
    chat, client, _ = env
    levels = []
    for _ in range(4):
        _, ev = await chat.post(student_id="s1", message=ASK.format("react"))
        trace = (await client.get(f"/api/traces/{ev[0][1]['trace_id']}")).json()
        levels.append(trace["hint"]["level"])
    assert levels == [1, 2, 3, 3]  # the ladder stops climbing at 3
    system = trace["model_calls"][0]["messages"][0]["content"]
    assert "HINT MODE" in system and "level 3" in system


async def test_hint_levels_are_counted_per_test(env):
    chat, client, _ = env
    await chat.post(student_id="s1", message=ASK.format("react"))
    _, ev = await chat.post(student_id="s1", message=ASK.format("java"))
    trace = (await client.get(f"/api/traces/{ev[0][1]['trace_id']}")).json()
    assert trace["hint"] == {"item": "java-basics", "level": 1}


async def test_normal_questions_do_not_trigger_hint_mode(env):
    chat, client, _ = env
    _, ev = await chat.post(student_id="s1", message="what should I do today")
    trace = (await client.get(f"/api/traces/{ev[0][1]['trace_id']}")).json()
    assert trace["hint"] is None
    assert "HINT MODE" not in trace["model_calls"][0]["messages"][0]["content"]