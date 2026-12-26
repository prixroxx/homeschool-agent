"""What a tool says when it can't do what it was asked: a ToolError, written for the model to read.

A tool error has four parts, because a model needs all four to decide what to do next:

    code       what kind of failure: bad_arguments, not_found, unavailable, timeout, crashed, unknown_tool
    message    what went wrong, in plain words, with the value that caused it
    hint       what to do about it (fix an argument, try later, tell the parent), or None
    retryable  whether calling again with the same arguments could work

The registry turns every failure into one of these, so the loop never sees a traceback and the model never
sees an empty list where an outage should be.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any


@dataclass(frozen=True)
class Failure:
    code: str
    message: str
    hint: str | None = None
    retryable: bool = False

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)

    def short(self) -> str:
        return f"{self.code}: {self.message}"


class ToolError(Exception):
    """Raise this from a tool to fail on purpose, with words the model can act on."""

    def __init__(self, code: str, message: str, hint: str | None = None, retryable: bool = False) -> None:
        super().__init__(message)
        self.failure = Failure(code, message, hint, retryable)


def bad_arguments(message: str, hint: str | None = None) -> ToolError:
    return ToolError("bad_arguments", message, hint or "Fix the arguments and call the tool again.")


def not_found(message: str, hint: str | None = None) -> ToolError:
    return ToolError("not_found", message, hint)


def unavailable(message: str, hint: str | None = None) -> ToolError:
    """Something the tool depends on didn't answer. Worth another try, later."""
    return ToolError("unavailable", message, hint, retryable=True)
