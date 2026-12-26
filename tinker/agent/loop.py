"""The agent loop: ask the model, run the tools it asks for, show it the results, stop when it's done.

That's the whole idea of an agent. Everything else in the series (sources, memory, evals, traces,
budgets, guardrails, approvals) is something wrapped around this loop, not a different loop.

Part 2 moved "run a tool call" out of the loop and into tinker.tools.Registry, which checks arguments,
times calls out, retries the safe ones and turns every failure into an error the model can read.
"""
from __future__ import annotations

import json
from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Any, Literal

from tinker.llm.base import Message, Model, ToolCall
from tinker.tools.base import Tool
from tinker.tools.errors import Failure
from tinker.tools.registry import Registry

SYSTEM_PROMPT = (
    "You are Tinker, a helper for a homeschooling parent. Use the tools to look things up; "
    "never suggest an activity the tools didn't return. If nothing fits, say so plainly. "
    "If a tool reports an error, don't treat it as an empty result: fix your call, or tell the parent "
    "what isn't working."
)


@dataclass(frozen=True)
class Step:
    call: ToolCall
    result: Any  # the tool's result if ok, else the error as a dict (code, message, hint, retryable)
    ok: bool
    attempts: int = 1
    earlier: tuple[Failure, ...] = ()  # failed tries before this one's result, oldest first


@dataclass
class Result:
    answer: str | None
    stopped: Literal["answered", "step_limit"]
    steps: list[Step] = field(default_factory=list)
    messages: list[Message] = field(default_factory=list)


def run(model: Model, tools: Registry | Iterable[Tool], task: str, *, max_steps: int = 6,
        system: str = SYSTEM_PROMPT) -> Result:
    registry = tools if isinstance(tools, Registry) else Registry(tools)
    messages: list[Message] = [{"role": "system", "content": system}, {"role": "user", "content": task}]
    steps: list[Step] = []
    for _ in range(max_steps):
        reply = model.complete(messages, list(registry))
        messages.append({"role": "assistant", "content": reply.text,
                         "tool_calls": [c.as_dict() for c in reply.tool_calls]})
        if not reply.tool_calls:  # no tool calls: the model thinks it's finished
            return Result(reply.text, "answered", steps, messages)
        for call in reply.tool_calls:
            step = execute(call, registry)
            steps.append(step)
            messages.append({"role": "tool", "tool_call_id": call.id, "name": call.name,
                             "content": json.dumps(step.result if step.ok else {"error": step.result},
                                                   ensure_ascii=False)})
    return Result(None, "step_limit", steps, messages)


def execute(call: ToolCall, registry: Registry) -> Step:
    """Run one tool call through the registry. Failures come back as results, never as exceptions."""
    out = registry.call(call)
    result = out.value if out.ok else out.failure.as_dict()
    return Step(call, result, out.ok, out.attempts, out.earlier)
