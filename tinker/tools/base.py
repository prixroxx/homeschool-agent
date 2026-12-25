"""A tool is a name, a description the model reads, a JSON schema for its arguments, and a function.

Part 1 keeps this deliberately thin. Part 2 ("Tools that don't lie") adds argument checks, timeouts
and a registry.
"""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class Tool:
    name: str
    description: str
    parameters: dict[str, Any]  # JSON Schema for the arguments, as most LLM APIs expect
    fn: Callable[..., Any]

    def __call__(self, **kwargs: Any) -> Any:
        return self.fn(**kwargs)
