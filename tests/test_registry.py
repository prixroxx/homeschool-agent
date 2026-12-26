import threading
import time

import pytest

from tinker import Reply, Tool, ToolCall, run
from tinker.llm import FakeModel
from tinker.tools import Registry, SchemaMismatch, ToolError, find_activities_tool, unavailable

OBJ = {"type": "object", "properties": {"n": {"type": "integer"}}, "required": ["n"], "additionalProperties": False}


def flaky(failures, *, idempotent=True, retries=2, timeout_s=1.0, error=None):
    """A tool that fails `failures` times, then returns {"n": n}. Counts its calls."""
    calls = []

    def fn(n: int) -> dict:
        calls.append(n)
        if len(calls) <= failures:
            raise error or unavailable("the service is busy")
        return {"n": n}

    return Tool("flaky", "", OBJ, fn, timeout_s=timeout_s, idempotent=idempotent, retries=retries), calls


def registry(*tools):
    pauses = []
    return Registry(tools, sleep=pauses.append), pauses


def call(name="flaky", **args):
    return ToolCall("c1", name, args or {"n": 1})


def test_a_good_call_returns_the_value_first_time():
    tool, calls = flaky(0)
    reg, pauses = registry(tool)
    out = reg.call(call())
    assert (out.ok, out.value, out.attempts, out.earlier, calls, pauses) == (True, {"n": 1}, 1, (), [1], [])


def test_unknown_tool_suggests_the_nearest_name():
    reg, _ = registry(find_activities_tool)
    out = reg.call(ToolCall("c1", "find_activity", {"age": 6}))
    assert out.failure.code == "unknown_tool" and out.failure.hint == "Did you mean 'find_activities'?"


def test_bad_arguments_never_reach_the_function():
    tool, calls = flaky(0)
    reg, _ = registry(tool)
    out = reg.call(call(n="one"))
    assert out.failure.code == "bad_arguments" and not out.failure.retryable and calls == []
    assert out.failure.hint == "Fix the arguments and call flaky again."


def test_a_retryable_failure_is_retried_with_pauses_and_the_earlier_tries_are_kept():
    tool, calls = flaky(2)
    reg, pauses = registry(tool)
    out = reg.call(call())
    assert out.ok and out.attempts == 3 and len(calls) == 3
    assert [f.code for f in out.earlier] == ["unavailable", "unavailable"]
    assert pauses == [0.2, 1.0]


def test_when_retries_run_out_the_model_is_told_how_many_tries_and_not_to_treat_it_as_empty():
    tool, calls = flaky(9)
    reg, _ = registry(tool)
    out = reg.call(call())
    assert not out.ok and len(calls) == 3 and out.attempts == 3
    assert out.failure.message == "the service is busy, on all 3 tries"
    assert "don't treat it as an empty result" in out.failure.hint and not out.failure.retryable


def test_a_tool_that_is_not_idempotent_is_never_retried():
    tool, calls = flaky(1, idempotent=False)
    reg, pauses = registry(tool)
    out = reg.call(call())
    assert not out.ok and len(calls) == 1 and pauses == []


def test_a_failure_that_is_not_retryable_is_not_retried():
    tool, calls = flaky(1, error=ToolError("not_found", "no such plan"))
    reg, _ = registry(tool)
    out = reg.call(call())
    assert out.failure.code == "not_found" and len(calls) == 1


def test_a_crash_is_called_a_bug_and_not_retried():
    def broken(n: int):
        return {}["missing"]

    reg, _ = registry(Tool("broken", "", OBJ, broken, idempotent=True))
    out = reg.call(call("broken"))
    assert out.failure.code == "crashed" and "KeyError" in out.failure.message
    assert "bug in the tool" in out.failure.hint and out.attempts == 1


def test_a_hung_tool_times_out_and_the_agent_keeps_going():
    release = threading.Event()

    def hangs(n: int):
        release.wait(5)
        return {"n": n}

    reg, _ = registry(Tool("hangs", "", OBJ, hangs, timeout_s=0.05, idempotent=False))
    started = time.monotonic()
    out = reg.call(call("hangs"))
    release.set()
    assert time.monotonic() - started < 2
    assert out.failure.code == "timeout" and "may still have done what it was asked" in out.failure.message
    assert "checked whether it worked" in out.failure.hint and not out.failure.retryable


def test_a_timeout_on_an_idempotent_tool_is_retried():
    state = {"calls": 0}

    def slow_once(n: int):
        state["calls"] += 1
        if state["calls"] == 1:
            time.sleep(0.5)
        return {"n": n}

    reg, _ = registry(Tool("slow", "", OBJ, slow_once, timeout_s=0.1, idempotent=True))
    out = reg.call(call("slow"))
    assert out.ok and out.attempts == 2 and out.earlier[0].code == "timeout"


def test_a_schema_that_lies_about_its_function_is_refused_at_registration():
    def fn(age: int, interest: str = ""):
        return []

    lying = Tool("liar", "", {"type": "object", "properties": {"age": {}, "topic": {}}, "required": ["age"]}, fn)
    with pytest.raises(SchemaMismatch, match="schema has \\['topic'\\].*function takes \\['interest'\\]"):
        Registry([lying])
    wrong_required = Tool("liar", "", {"type": "object", "properties": {"age": {}, "interest": {}},
                                       "required": ["age", "interest"]}, fn)
    with pytest.raises(SchemaMismatch, match="requires"):
        Registry([wrong_required])


def test_two_tools_cannot_share_a_name():
    with pytest.raises(ValueError, match="already registered"):
        Registry([find_activities_tool, find_activities_tool])


def test_the_loop_sends_the_error_dict_to_the_model_and_records_the_tries():
    tool, _ = flaky(1)
    model = FakeModel([Reply(tool_calls=(call(),)), Reply("done")])
    result = run(model, Registry([tool], sleep=lambda s: None), "task")
    step = result.steps[0]
    assert step.ok and step.attempts == 2 and step.earlier[0].message == "the service is busy"


def test_the_loop_still_accepts_a_plain_list_of_tools():
    model = FakeModel([Reply("hi")])
    assert run(model, [find_activities_tool], "task").answer == "hi"
    assert model.tools_seen == [["find_activities"]]


def test_specs_are_what_the_model_sees_and_never_the_function():
    reg, _ = registry(find_activities_tool)
    [spec] = reg.specs()
    assert set(spec) == {"name", "description", "parameters"}
