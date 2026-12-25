"""The agent loop: ask the model, run the tools it asks for, show it the results, stop when it's done.

That's the whole idea of an agent. Everything else in the series (sources, memory, evals, traces,
budgets, guardrails, approvals) is something wrapped around this loop, not a different loop.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any, Literal

from tinker.llm.base import Message, Model, ToolCall
from tinker.tools.base import Tool

SYSTEM_PROMPT = (
    "You are Tinker, a helper for a homeschooling parent. Use the tools to look things up; "
    "never suggest an activity the tools didn't return. If nothing fits, say so plainly."
)


@dataclass(frozen=True)
class Step:
    call: ToolCall
    result: Any
    ok: bool


@dataclass
class Result:
    answer: str | None
    stopped: Literal["answered", "step_limit"]
    steps: list[Step] = field(default_factory=list)
    messages: list[Message] = field(default_factory=list)


def run(model: Model, tools: list[Tool], task: str, *, max_steps: int = 6,
        system: str = SYSTEM_PROMPT) -> Result:
    by_name = {t.name: t for t in tools}
    messages: list[Message] = [{"role": "system", "content": system}, {"role": "user", "content": task}]
    steps: list[Step] = []
    for _ in range(max_steps):
        reply = model.complete(messages, tools)
        messages.append({"role": "assistant", "content": reply.text,
                         "tool_calls": [c.as_dict() for c in reply.tool_calls]})
        if not reply.tool_calls:  # no tool calls: the model thinks it's finished
            return Result(reply.text, "answered", steps, messages)
        for call in reply.tool_calls:
            step = execute(call, by_name)
            steps.append(step)
            messages.append({"role": "tool", "tool_call_id": call.id, "name": call.name,
                             "content": json.dumps(step.result if step.ok else {"error": step.result})})
    return Result(None, "step_limit", steps, messages)


def execute(call: ToolCall, by_name: dict[str, Tool]) -> Step:
    """Run one tool call. Failures become observations the model can read, not crashes."""
    tool = by_name.get(call.name)
    if tool is None:
        return Step(call, f"no tool called {call.name!r}; tools are {sorted(by_name)}", ok=False)
    try:
        return Step(call, tool(**call.args), ok=True)
    except Exception as exc:  # part 2 narrows this; for now the model sees what went wrong
        return Step(call, f"{type(exc).__name__}: {exc}", ok=False)
