"""Check a tool call's arguments against the tool's own JSON Schema, and say what's wrong in plain words.

This covers the part of JSON Schema that tool definitions actually use: type, enum, minimum, maximum,
minLength, maxLength, maxItems, items, required, additionalProperties and the "date" format. It is not a
general validator, and it doesn't need to be: its job is to catch what models really get wrong ("six"
for 6, "next Saturday" for a date, an argument the tool doesn't have) and to write an error a model can
fix in one more turn.

Every problem names the argument, says what was expected, quotes what was sent, and repeats the
argument's own description from the schema, because that description usually holds the answer.
"""
from __future__ import annotations

import json
import re
from datetime import date
from typing import Any

EXPECTED = {
    "integer": "a whole number, like 6",
    "number": "a number, like 2.5",
    "string": "text in quotes",
    "boolean": "true or false",
    "array": "a list, like [\"a\", \"b\"]",
    "object": "an object, like {\"key\": \"value\"}",
}
DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def shown(value: Any) -> str:
    """A value as the model wrote it (JSON), cut short if it's long."""
    text = json.dumps(value, ensure_ascii=False)
    return text if len(text) <= 60 else text[:57] + "..."


def _is(value: Any, kind: str) -> bool:
    if kind == "integer":  # True is an int in Python; it isn't a whole number to anyone else
        return isinstance(value, int) and not isinstance(value, bool)
    if kind == "number":
        return isinstance(value, int | float) and not isinstance(value, bool)
    return isinstance(value, {"string": str, "boolean": bool, "array": list, "object": dict}[kind])


def _about(name: str, spec: dict[str, Any]) -> str:
    return f" ({name}: {spec['description']})" if spec.get("description") else ""


def check_value(name: str, value: Any, spec: dict[str, Any]) -> list[str]:
    kind = spec.get("type")
    if kind and not _is(value, kind):
        return [f"{name} must be {EXPECTED[kind]}; you sent {shown(value)}{_about(name, spec)}"]
    problems = []
    if "enum" in spec and value not in spec["enum"]:
        options = ", ".join(shown(v) for v in spec["enum"])
        problems.append(f"{name} must be one of {options}; you sent {shown(value)}")
    if "minimum" in spec and value < spec["minimum"]:
        problems.append(f"{name} must be at least {spec['minimum']}; you sent {shown(value)}{_about(name, spec)}")
    if "maximum" in spec and value > spec["maximum"]:
        problems.append(f"{name} must be at most {spec['maximum']}; you sent {shown(value)}{_about(name, spec)}")
    if kind == "string":
        if "minLength" in spec and len(value.strip()) < spec["minLength"]:
            problems.append(f"{name} must not be empty" if spec["minLength"] == 1
                            else f"{name} must be at least {spec['minLength']} characters")
        if "maxLength" in spec and len(value) > spec["maxLength"]:
            problems.append(f"{name} must be at most {spec['maxLength']} characters; yours has {len(value)}")
        if spec.get("format") == "date" and not _is_date(value):
            problems.append(f"{name} must be a date written YYYY-MM-DD, like 2027-01-16; "
                            f"you sent {shown(value)}{_about(name, spec)}")
    if kind == "array":
        if "maxItems" in spec and len(value) > spec["maxItems"]:
            problems.append(f"{name} must have at most {spec['maxItems']} items; you sent {len(value)}")
        if "items" in spec:
            for i, item in enumerate(value):
                problems += check_value(f"{name}[{i}]", item, spec["items"])
    return problems


def _is_date(text: str) -> bool:
    if not DATE.match(text):
        return False
    try:
        date.fromisoformat(text)
    except ValueError:
        return False
    return True


def check(args: dict[str, Any], schema: dict[str, Any]) -> list[str]:
    """Every problem with `args` against an object `schema`, in the order a reader would want them."""
    if not isinstance(args, dict):
        return [f"arguments must be an object; you sent {shown(args)}"]
    props: dict[str, Any] = schema.get("properties", {})
    problems = []
    for name in schema.get("required", []):
        if name not in args:
            problems.append(f"missing required argument {name!r}{_about(name, props.get(name, {}))}")
    if schema.get("additionalProperties") is False:
        for name in args:
            if name not in props:
                known = ", ".join(props) or "none"
                problems.append(f"unknown argument {name!r}; this tool's arguments are: {known}")
    for name, value in args.items():
        if name in props:
            problems += check_value(name, value, props[name])
    return problems
