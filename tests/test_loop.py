import json

import pytest

from tinker import Reply, Tool, ToolCall, run
from tinker.agent import SYSTEM_PROMPT
from tinker.llm import FakeModel, ScriptExhausted


def echo_tool(calls=None):
    def echo(text: str) -> dict:
        if calls is not None:
            calls.append(text)
        return {"echo": text}

    return Tool("echo", "Repeat the text back.", {"type": "object", "properties": {"text": {"type": "string"}},
                                                    "required": ["text"]}, echo)


def call(name="echo", id="c1", **args):
    return ToolCall(id, name, args)


def tool_messages(messages):
    return [m for m in messages if m["role"] == "tool"]


def test_answers_straight_away_when_no_tool_is_needed():
    model = FakeModel([Reply("Hello!")])
    result = run(model, [echo_tool()], "hi")
    assert (result.answer, result.stopped, result.steps) == ("Hello!", "answered", [])
    assert len(model.requests) == 1


def test_first_request_has_system_prompt_task_and_tools():
    model = FakeModel([Reply("ok")])
    run(model, [echo_tool()], "find me something")
    assert model.requests[0] == [{"role": "system", "content": SYSTEM_PROMPT},
                                 {"role": "user", "content": "find me something"}]
    assert model.tools_seen == [["echo"]]


def test_runs_the_tool_and_feeds_the_result_back():
    seen = []
    model = FakeModel([Reply(tool_calls=(call(text="moon"),)), Reply("done")])
    result = run(model, [echo_tool(seen)], "task")
    assert seen == ["moon"]
    assert result.answer == "done" and result.stopped == "answered"
    second = model.requests[1]
    assert second[-2] == {"role": "assistant", "content": "", "tool_calls": [{"id": "c1", "name": "echo",
                                                                             "args": {"text": "moon"}}]}
    assert second[-1] == {"role": "tool", "tool_call_id": "c1", "name": "echo",
                          "content": json.dumps({"echo": "moon"})}


def test_runs_every_call_in_one_reply_in_order():
    seen = []
    model = FakeModel([Reply(tool_calls=(call(id="a", text="1"), call(id="b", text="2"))), Reply("done")])
    result = run(model, [echo_tool(seen)], "task")
    assert seen == ["1", "2"]
    assert [m["tool_call_id"] for m in tool_messages(model.requests[1])] == ["a", "b"]
    assert [s.call.id for s in result.steps] == ["a", "b"]


def test_an_unknown_tool_becomes_an_error_the_model_can_read():
    model = FakeModel([Reply(tool_calls=(call(name="search_web", q="x"),)), Reply("sorry")])
    result = run(model, [echo_tool()], "task")
    assert result.stopped == "answered"
    assert not result.steps[0].ok
    error = json.loads(tool_messages(model.requests[1])[0]["content"])["error"]
    assert error["code"] == "unknown_tool"
    assert "no tool called 'search_web'" in error["message"] and "echo" in error["message"]


def test_a_tool_that_raises_becomes_an_error_and_the_loop_goes_on():
    def broken(**_):
        raise ValueError("catalogue is offline")

    model = FakeModel([Reply(tool_calls=(call(name="broken"),)), Reply("I couldn't search just now.")])
    result = run(model, [Tool("broken", "", {}, broken)], "task")
    assert result.steps[0].result["code"] == "crashed"
    assert "ValueError: catalogue is offline" in result.steps[0].result["message"]
    assert result.answer == "I couldn't search just now."


def test_wrong_arguments_become_an_error_too():
    model = FakeModel([Reply(tool_calls=(call(txt="typo"),)), Reply("ok")])
    result = run(model, [echo_tool()], "task")
    step = result.steps[0]
    assert not step.ok and step.result["code"] == "bad_arguments"
    assert "missing required argument 'text'" in step.result["message"]


def test_the_step_limit_stops_a_model_that_never_finishes():
    model = FakeModel.forever(Reply(tool_calls=(call(text="again"),)))
    result = run(model, [echo_tool()], "task", max_steps=4)
    assert result.stopped == "step_limit" and result.answer is None
    assert len(model.requests) == 4 and len(result.steps) == 4


def test_the_step_limit_counts_model_turns_not_tool_calls():
    model = FakeModel.forever(Reply(tool_calls=(call(id="a", text="1"), call(id="b", text="2"))))
    result = run(model, [echo_tool()], "task", max_steps=3)
    assert len(model.requests) == 3 and len(result.steps) == 6


def test_an_answer_on_the_last_allowed_turn_still_counts():
    model = FakeModel([Reply(tool_calls=(call(text="x"),)), Reply("just in time")])
    assert run(model, [echo_tool()], "task", max_steps=2).stopped == "answered"


def test_result_keeps_the_whole_conversation():
    model = FakeModel([Reply(tool_calls=(call(text="x"),)), Reply("done")])
    result = run(model, [echo_tool()], "task")
    assert [m["role"] for m in result.messages] == ["system", "user", "assistant", "tool", "assistant"]


def test_fake_model_says_when_the_script_runs_out():
    model = FakeModel([Reply(tool_calls=(call(text="x"),))])
    with pytest.raises(ScriptExhausted, match="after 1 turns"):
        run(model, [echo_tool()], "task")


def test_fake_model_keeps_a_copy_of_each_request():
    model = FakeModel([Reply(tool_calls=(call(text="x"),)), Reply("done")])
    run(model, [echo_tool()], "task")
    assert len(model.requests[0]) == 2 and len(model.requests[1]) == 4
