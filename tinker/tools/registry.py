"""The registry: the one place a tool call becomes a result, and the reason Tinker's tools don't lie.

For every call the model makes, `Registry.call` does the same five things, in order:

    1. find the tool, or say there's no such tool and suggest the nearest name
    2. check the arguments against the tool's own schema, and say exactly what's wrong
    3. run the tool with a time limit, in a worker thread, so a hung call can't hang the agent
    4. turn every failure into a Failure the model can read: a ToolError the tool raised on purpose, a
       timeout, or a crash (a bug, said to be one)
    5. retry, with a short pause, only a failure that's marked retryable and only for an idempotent tool

The loop asks the registry for an Outcome and never sees an exception. The model asks for a tool and
never sees a traceback, and never gets an empty list where an outage should be.
"""
from __future__ import annotations

import difflib
import queue
import threading
import time
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass
from typing import Any

from tinker.llm.base import ToolCall
from tinker.tools.base import SchemaMismatch, Tool
from tinker.tools.errors import Failure, ToolError
from tinker.tools.schema import check

BACKOFF_S = (0.2, 1.0, 3.0)  # pause before the 2nd, 3rd and 4th try


@dataclass(frozen=True)
class Outcome:
    ok: bool
    value: Any = None  # the tool's result when ok
    failure: Failure | None = None  # what went wrong when not
    attempts: int = 1
    earlier: tuple[Failure, ...] = ()  # the failures of the tries before the last one


class Registry:
    def __init__(self, tools: Iterable[Tool] = (), *, sleep: Callable[[float], None] = time.sleep,
                 backoff: tuple[float, ...] = BACKOFF_S) -> None:
        self._tools: dict[str, Tool] = {}
        self._sleep = sleep
        self._backoff = backoff
        for tool in tools:
            self.register(tool)

    def register(self, tool: Tool) -> Tool:
        if tool.name in self._tools:
            raise ValueError(f"a tool called {tool.name!r} is already registered")
        if problems := tool.schema_problems():
            raise SchemaMismatch(f"{tool.name}: " + "; ".join(problems))
        self._tools[tool.name] = tool
        return tool

    def __iter__(self) -> Iterator[Tool]:
        return iter(self._tools.values())

    def __len__(self) -> int:
        return len(self._tools)

    def __getitem__(self, name: str) -> Tool:
        return self._tools[name]

    @property
    def names(self) -> list[str]:
        return sorted(self._tools)

    def specs(self) -> list[dict[str, Any]]:
        return [t.spec() for t in self]

    # ---------------------------------------------------------------- running a call

    def call(self, call: ToolCall) -> Outcome:
        tool = self._tools.get(call.name)
        if tool is None:
            return Outcome(False, failure=self._unknown(call.name))
        if problems := check(call.args, tool.parameters):
            return Outcome(False, failure=Failure(
                "bad_arguments", "; ".join(problems),
                f"Fix the arguments and call {tool.name} again.", retryable=False))
        earlier: list[Failure] = []
        tries = 1 + (tool.retries if tool.idempotent else 0)
        for attempt in range(1, tries + 1):
            ok, value = self._run(tool, call.args)
            if ok:
                return Outcome(True, value, attempts=attempt, earlier=tuple(earlier))
            failure: Failure = value
            if not failure.retryable or not tool.idempotent or attempt == tries:
                return Outcome(False, failure=self._final(tool, failure, attempt), attempts=attempt,
                               earlier=tuple(earlier))
            earlier.append(failure)
            self._sleep(self._backoff[min(attempt - 1, len(self._backoff) - 1)])
        raise AssertionError("unreachable")

    def _unknown(self, name: str) -> Failure:
        near = difflib.get_close_matches(name, self.names, n=1)
        hint = f"Did you mean {near[0]!r}?" if near else "Use one of the tools listed."
        return Failure("unknown_tool", f"there's no tool called {name!r}; the tools are {', '.join(self.names)}", hint)

    def _run(self, tool: Tool, args: dict[str, Any]) -> tuple[bool, Any]:
        """Run the tool in a daemon thread and wait at most timeout_s. Returns (True, value) or (False, Failure).

        Python can't kill a thread, so a timed-out call keeps running in the background until it finishes
        on its own. The agent stops waiting for it; that's all a time limit can honestly promise. It's also
        why a timeout on a tool that changes something isn't retried: the change may have happened."""
        box: queue.Queue[tuple[bool, Any]] = queue.Queue(maxsize=1)

        def work() -> None:
            try:
                box.put((True, tool(**args)))
            except ToolError as err:
                box.put((False, err.failure))
            except Exception as exc:  # a bug in the tool, not a problem with the arguments
                box.put((False, Failure(
                    "crashed", f"{tool.name} failed with an internal error ({type(exc).__name__}: {str(exc)[:200]})",
                    "This is a bug in the tool, not in your arguments. Don't retry it; tell the parent it "
                    "isn't working right now.")))

        threading.Thread(target=work, name=f"tool:{tool.name}", daemon=True).start()
        try:
            return box.get(timeout=tool.timeout_s)
        except queue.Empty:
            if tool.idempotent:
                return False, Failure("timeout", f"{tool.name} didn't answer within {tool.timeout_s:g}s",
                                      "Try again in a moment.", retryable=True)
            return False, Failure("timeout", f"{tool.name} didn't answer within {tool.timeout_s:g}s, and it may "
                                  "still have done what it was asked",
                                  "Don't call it again until you've checked whether it worked.")

    @staticmethod
    def _final(tool: Tool, failure: Failure, attempts: int) -> Failure:
        """The failure the model sees. After retries run out, say how many tries there were and what that means."""
        if attempts == 1 or not failure.retryable:
            return failure
        return Failure(failure.code, f"{failure.message}, on all {attempts} tries",
                       "It isn't answering right now. Tell the parent that, and don't treat it as an empty result.",
                       retryable=False)
