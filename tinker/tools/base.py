"""A tool is a name, a description the model reads, a JSON schema for its arguments, and a function.

Part 2 adds the three facts the registry needs to run a tool honestly:

    timeout_s    how long to wait before giving up on it
    idempotent   whether calling it twice with the same arguments is the same as calling it once. Only an
                 idempotent tool is ever retried automatically: a search can be repeated, a booking can't
    retries      how many extra tries a retryable failure gets (only if idempotent)

and a check that the schema tells the truth about the function: same argument names, and "required"
means exactly the arguments without defaults. A schema that drifts from its function is a tool that lies
to the model about how to call it.
"""
from __future__ import annotations

import inspect
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any


class SchemaMismatch(ValueError):
    """A tool's schema doesn't match its function. Raised when the tool is registered, not when it's called."""


@dataclass(frozen=True)
class Tool:
    name: str
    description: str
    parameters: dict[str, Any]  # JSON Schema for the arguments, as most LLM APIs expect
    fn: Callable[..., Any]
    timeout_s: float = 10.0
    idempotent: bool = False
    retries: int = 2

    def __call__(self, **kwargs: Any) -> Any:
        return self.fn(**kwargs)

    def spec(self) -> dict[str, Any]:
        """What the model sees: never the function, only its name, description and schema."""
        return {"name": self.name, "description": self.description, "parameters": self.parameters}

    def schema_problems(self) -> list[str]:
        """Ways the schema disagrees with the function's signature. Empty means they agree."""
        try:
            params = inspect.signature(self.fn).parameters
        except (TypeError, ValueError):
            return []
        if any(p.kind is inspect.Parameter.VAR_KEYWORD for p in params.values()):
            return []  # a **kwargs function can take anything; nothing to compare
        props = set(self.parameters.get("properties", {}))
        names = {n for n, p in params.items() if p.kind is not inspect.Parameter.VAR_POSITIONAL}
        problems = []
        if missing := sorted(props - names):
            problems.append(f"schema has {missing} but the function doesn't take them")
        if unlisted := sorted(names - props):
            problems.append(f"function takes {unlisted} but the schema doesn't list them")
        required = {n for n, p in params.items() if p.default is inspect.Parameter.empty and n in props}
        if set(self.parameters.get("required", [])) != required:
            problems.append(f"schema requires {sorted(self.parameters.get('required', []))}, "
                            f"function requires {sorted(required)}")
        return problems
