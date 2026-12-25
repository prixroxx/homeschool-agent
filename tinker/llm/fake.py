"""A scripted model for tests and demos: no network, no API key, the same answer every run.

Give it a list of turns. Each turn is a Reply, or a function that gets the messages so far and returns
a Reply (so a script can react to what a tool returned). It records every request it receives, so a
test can check exactly what the loop sent.
"""
from __future__ import annotations

import copy
from collections.abc import Callable, Iterable, Iterator
from itertools import repeat
from typing import TYPE_CHECKING

from tinker.llm.base import Message, Reply

if TYPE_CHECKING:
    from tinker.tools.base import Tool

Turn = Reply | Callable[[list[Message]], Reply]


class ScriptExhausted(RuntimeError):
    """The loop asked for more turns than the script has. Usually a bug in the loop, not the script."""


class FakeModel:
    def __init__(self, turns: Iterable[Turn]) -> None:
        self._turns: Iterator[Turn] = iter(turns)
        self.requests: list[list[Message]] = []
        self.tools_seen: list[list[str]] = []

    @classmethod
    def forever(cls, turn: Turn) -> FakeModel:
        """A model that never stops asking for the same thing. Useful for testing the step limit."""
        return cls(repeat(turn))

    def complete(self, messages: list[Message], tools: list[Tool]) -> Reply:
        self.requests.append(copy.deepcopy(messages))
        self.tools_seen.append([t.name for t in tools])
        try:
            turn = next(self._turns)
        except StopIteration:
            raise ScriptExhausted(f"script ran out after {len(self.requests) - 1} turns") from None
        return turn(messages) if callable(turn) else turn
