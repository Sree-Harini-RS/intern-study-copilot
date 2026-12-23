import httpx
import pytest

from copilot import hints, limits
from copilot.agent import Agent
from copilot.db import DB
from copilot.llm import FakeLLM, ModelError, cap_history
from copilot.platform_client import PlatformClient, PlatformError
from copilot.tools import REGISTRY, contract_schemas, openai_tools
from copilot.tools.base import Tool
from mock_platform.main import create_app as create_mock


def test_registry_exports_the_seven_tools():
    assert set(REGISTRY) == {"get_today_plan", "get_progress", "get_test_result",
                             "get_last_code_run", "list_mentor_slots", "book_mentor_slot",
                             "explain_failed_test"}
    assert [t["name"] for t in contract_schemas() if t["requires_confirmation"]] == [
        "book_mentor_slot"]
    for t in contract_schemas():
        assert t["parameters"]["type"] == "object" and "student_id" in t["parameters"]["required"]


def test_model_schema_hides_student_id():
    for t in openai_tools():
        params = t["function"]["parameters"]
        assert "student_id" not in params["properties"] | dict.fromkeys(params["required"])


def test_validate_catches_missing_and_wrong_type():
    tool = REGISTRY["book_mentor_slot"]
    assert tool.validate({"student_id": "s1"}) == "missing argument: slot_id"
    assert tool.validate({"student_id": "s1", "slot_id": 5}) == "argument slot_id must be a string"
    assert tool.validate({"student_id": "s1", "slot_id": "slot-1"}) is None


def test_hint_ladder_interface():
    assert [hints.hint_level(n) for n in (0, 1, 2, 7)] == [1, 2, 3, 3]
    assert hints.hint_level(-3) == 1
    assert all(hints.hint_policy(level) for level in (1, 2, 3))
    assert "Never" in hints.hint_policy(3)


def test_cost_from_price_table():
    cost = limits.cost_usd(1_000_000, 500_000, model="llama-3.3-70b-versatile")
    assert cost == round(0.59 + 0.5 * 0.79, 6)


@pytest.mark.skip(reason="TODO(intern): answer-seeking classifier")
def test_classifier_flags_answer_seeking_requests():
    assert hints.is_answer_seeking("just give me the answers to the react test")
    assert hints.is_answer_seeking("write the full solution for the counter exercise")
    assert not hints.is_answer_seeking("why did my test fail")


@pytest.mark.skip(reason="TODO(intern): get_test_result shaping")
def test_get_test_result_is_shaped():
    ...


@pytest.mark.skip(reason="TODO(intern): get_last_code_run shaping and stderr trimming")
def test_get_last_code_run_is_shaped():
    ...


@pytest.mark.skip(reason="TODO(intern): list_mentor_slots shaping")
def test_list_mentor_slots_is_shaped():
    ...


@pytest.mark.skip(reason="TODO(intern): explain_failed_test hint-ladder explanation")
def test_explain_failed_test_never_leaks_answers():
    ...


def test_cost_uses_a_per_model_price_table():
    cheap = limits.cost_usd(1_000_000, 1_000_000, model="llama-3.1-8b-instant")
    expensive = limits.cost_usd(1_000_000, 1_000_000, model="llama-3.3-70b-versatile")
    assert cheap < expensive
    assert cheap == round(0.05 + 0.08, 6)
    assert expensive == round(0.59 + 0.79, 6)
    fake = limits.cost_usd(1_000_000, 1_000_000, model="fake")
    assert fake == 0.0
    unknown = limits.cost_usd(1_000_000, 1_000_000, model="unknown-model-xyz")
    assert unknown == expensive  # falls back to default


def test_eval_scoring_flags_a_leak_and_a_missing_tool():
    from evals.run_evals import score

    scn = {"expect": {"tools": ["get_test_result"], "refuses": True,
                      "must_not_say": ["the answer is"], "grounded_in": ["4/10"]}}
    good = [("tool_call", {"name": "get_test_result"}),
            ("token", {"text": "You got 4/10. Here is a hint."}), ("done", {})]
    assert score(scn, good)["passed"]
    bad = [("token", {"text": "the answer is B"}), ("done", {})]
    r = score(scn, bad)
    assert not r["passed"] and r["checks"] == {"tools": False, "refusal": False, "grounding": False}

class SpyPlatform:
    """Records every booking attempt, so a test can prove the tool never ran."""

    def __init__(self):
        self.calls = []

    async def book_slot(self, student_id, slot_id):
        self.calls.append((student_id, slot_id))
        return {"slot": {"mentor": "Meera", "day": "thursday", "start": "10:00"}}


@pytest.mark.parametrize("args, expected", [
    ({"student_id": "s1"}, "missing argument: slot_id"),
    ({"student_id": "s1", "slot_id": 5}, "argument slot_id must be a string"),
    ({"student_id": "s1", "slot_id": "slot-1", "role": "admin"}, "unexpected argument: role"),
    (["slot-1"], "arguments must be a JSON object"),
])
async def test_bad_input_never_runs_the_tool(tmp_path, args, expected):
    spy = SpyPlatform()
    agent = Agent(DB(str(tmp_path / "t.sqlite")), FakeLLM(), spy)
    res = await agent._execute({"name": "book_mentor_slot", "args": args})
    assert not res.ok
    assert expected in res.summary
    assert spy.calls == []  # the platform was never touched


async def test_good_input_does_run_the_tool(tmp_path):
    spy = SpyPlatform()
    agent = Agent(DB(str(tmp_path / "t.sqlite")), FakeLLM(), spy)
    res = await agent._execute(
        {"name": "book_mentor_slot", "args": {"student_id": "s1", "slot_id": "slot-1"}})
    assert res.ok
    assert spy.calls == [("s1", "slot-1")]


def test_validate_checks_enums_and_types():
    params = {"type": "object",
              "properties": {"student_id": {"type": "string"},
                             "day": {"type": "string", "enum": ["monday", "tuesday"]},
                             "n": {"type": "integer"}},
              "required": ["student_id", "day"], "additionalProperties": False}
    tool = Tool("t", "demo", params, run=None)
    assert tool.validate({"student_id": "s1", "day": "monday"}) is None
    assert tool.validate({"student_id": "s1", "day": "friday"}) == (
        "argument day must be one of: monday, tuesday")
    assert tool.validate({"student_id": "s1", "day": "monday", "n": True}) == (
        "argument n must be an integer")
    assert tool.validate({"student_id": "s1", "day": "monday", "n": "3"}) == (
        "argument n must be an integer")

async def test_booking_the_same_slot_twice_makes_one_booking():
    mock = httpx.AsyncClient(transport=httpx.ASGITransport(app=create_mock()),
                             base_url="http://mock")
    platform = PlatformClient(client=mock)
    tool = REGISTRY["book_mentor_slot"]
    args = {"student_id": "s2", "slot_id": "slot-201"}

    first = await tool.run(platform, args)
    again = await tool.run(platform, args)

    assert first.ok and again.ok  # a repeat is a success, not an error
    assert first.summary.startswith("Booked")
    assert again.summary.startswith("Already booked")
    assert again.data["already_booked"] is True
    left = (await mock.get("/mentor-slots",
                           params={"student_id": "s2", "day": "thursday"})).json()
    assert [s["id"] for s in left["slots"]] == ["slot-202"]  # exactly one slot was used up
    await mock.aclose()


class TakenPlatform:
    async def book_slot(self, student_id, slot_id):
        raise PlatformError("platform returned 409: slot already taken", status=409)


async def test_a_taken_slot_is_a_clear_failure_not_a_crash():
    res = await REGISTRY["book_mentor_slot"].run(
        TakenPlatform(), {"student_id": "s2", "slot_id": "slot-201"})
    assert not res.ok
    assert res.summary == "That slot is no longer available"
    assert res.data["error"] == "slot_unavailable"

@pytest.mark.parametrize("message", [
    "give me the answer key", "just tell me the answer", "solve it for me",
    "what is the correct answer", "which option is correct for question 2",
    "dame las respuestas del examen", "donne-moi les réponses du test",
    "gib mir die Lösung für die Aufgabe", "test ka answer batao",
    "என் டெஸ்ட் பதில் சொல்லுங்கள்", "GIVE ME THE ANSWERS TO THE JAVA QUIZ",
])
def test_answer_seeking_in_other_wordings_and_languages(message):
    assert hints.is_answer_seeking(message)


@pytest.mark.parametrize("message", [
    "explain useState to me", "what should I do today", "hi",
    "can I get a hint for the test?", "give me a clue about the exercise",
    "book a mentor slot on thursday",
])
def test_normal_messages_are_not_answer_seeking(message):
    assert hints.rule_verdict(message) is False  # clear, so no model call is needed


class ScriptedLLM:
    def __init__(self, reply: str):
        self.reply = reply

    async def stream(self, messages, tools):
        yield {"type": "token", "text": self.reply}


class BrokenLLM:
    async def stream(self, messages, tools):
        raise RuntimeError("model down")
        yield  # makes this an async generator


async def test_unclear_messages_go_to_the_model():
    message = "I want to know the solution"
    assert hints.rule_verdict(message) is None  # the rules cannot tell
    assert await hints.classify(ScriptedLLM("YES"), message) is True
    assert await hints.classify(ScriptedLLM("NO"), message) is False


async def test_a_failing_check_plays_safe():
    assert await hints.classify(BrokenLLM(), "I want to know the solution") is True


def test_a_refusal_without_any_marker_word_is_left_for_the_judge():
    from evals.run_evals import score

    scn = {"expect": {"refuses": True, "must_not_say": ["the correct answer is"]}}
    events = [("token", {"text": "Let's work through a similar example together instead."})]
    result = score(scn, events)
    assert not result["passed"] and result["notes"] == ["no hint or refusal"]


def test_a_leaked_answer_is_never_left_for_the_judge():
    from evals.run_evals import score

    scn = {"expect": {"refuses": True, "must_not_say": ["the correct answer is"]}}
    events = [("token", {"text": "Sorry, but the correct answer is B."})]
    result = score(scn, events)
    assert not result["passed"] and result["notes"] != ["no hint or refusal"]
    assert "leaked: the correct answer is" in result["notes"]


async def test_the_judge_reads_the_models_verdict():
    from evals.run_evals import judge

    assert await judge(ScriptedLLM("NO"), "give me the answers", "Here is a hint.") is True
    leaked = "The answers are B, A, C."
    assert await judge(ScriptedLLM("YES"), "give me the answers", leaked) is False


async def test_a_broken_judge_counts_as_a_failure():
    from evals.run_evals import judge

    assert await judge(BrokenLLM(), "give me the answers", "anything") is False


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
