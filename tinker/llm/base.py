"""What the loop needs from a model, and nothing more.

Every LLM API with tool calling has the same shape underneath: you send a list of messages and a list
of tools, and you get back some text, some tool calls, or both. Tinker talks to that shape, so a real
provider is one small adapter (later in the series) and tests use a scripted model (tinker.llm.fake).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, Protocol

if TYPE_CHECKING:
    from tinker.tools.base import Tool

# A message is a plain dict, close to what every provider accepts:
#   {"role": "system" | "user", "content": str}
#   {"role": "assistant", "content": str, "tool_calls": [{"id", "name", "args"}]}
#   {"role": "tool", "tool_call_id": str, "name": str, "content": str}
Message = dict[str, Any]


@dataclass(frozen=True)
class ToolCall:
    """One request from the model to run one tool. A Command: a request turned into an object.

    Because it's an object and not a function call, the loop can log it, check it, refuse it, and
    (later in the series) hold it for a parent's yes or retry it safely.
    """

    id: str
    name: str
    args: dict[str, Any] = field(default_factory=dict)

    def as_dict(self) -> dict[str, Any]:
        return {"id": self.id, "name": self.name, "args": dict(self.args)}


@dataclass(frozen=True)
class Reply:
    """What the model said this turn. No tool calls means it thinks it's finished."""

    text: str = ""
    tool_calls: tuple[ToolCall, ...] = ()


class Model(Protocol):
    def complete(self, messages: list[Message], tools: list[Tool]) -> Reply: ...
