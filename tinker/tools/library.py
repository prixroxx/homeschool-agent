"""search_library: what the co-op's families have to lend (books, kits, games and 3D-printed toys).

The data (community/library.json) is made up. The tool's one rule of honesty: it never hides that a thing
is out on loan. A model told "here's a volcano kit" will offer it to the parent; the result says
whether it's on a shelf or with another family until a date.
"""
from __future__ import annotations

import json
from functools import cache
from pathlib import Path
from typing import Any

from tinker.tools.base import Tool

LIBRARY = Path(__file__).resolve().parents[2] / "community" / "library.json"
KINDS = ("any", "book", "kit", "game", "printed-toy")


@cache
def load_library(path: Path = LIBRARY) -> dict[str, Any]:
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def search_library(query: str, age: int | None = None, kind: str = "any", available_only: bool = False,
                   limit: int = 5) -> dict[str, Any]:
    data = load_library()
    words = query.lower().split()
    found = []
    for item in data["items"]:
        text = " ".join([item["title"], *item["subjects"], item["description"]]).lower()
        if not all(w in text for w in words):
            continue
        if age is not None and not item["min_age"] <= age <= item["max_age"]:
            continue
        if kind != "any" and item["kind"] != kind:
            continue
        if available_only and item["status"] != "available":
            continue
        found.append(item)
    found.sort(key=lambda i: (i["status"] != "available", i["max_age"] - i["min_age"], i["id"]))
    return {
        "items": [{
            "id": i["id"], "title": i["title"], "kind": i["kind"], "ages": f"{i['min_age']}-{i['max_age']}",
            "lent_by": data["families"][i["owner"]],
            "status": "available" if i["status"] == "available" else f"on loan until {i['due_back']}",
            "description": i["description"],
        } for i in found[:limit]],
        "total": len(found),  # so a model can say "and 4 more", and never thinks 5 shown means 5 exist
    }


search_library_tool = Tool(
    name="search_library",
    description=(
        "Search the co-op's shared library: books, kits, games and 3D-printed toys that families lend. "
        "Every word of `query` must match. Each item says whether it's available or on loan, and until when; "
        "never offer an item on loan as if it were free. `total` is how many matched, which can be more than "
        "the items shown. Returns no items when nothing matches."
    ),
    parameters={
        "type": "object",
        "properties": {
            "query": {"type": "string", "minLength": 1, "maxLength": 100,
                      "description": "Words to match, such as 'volcano' or 'magnets'."},
            "age": {"type": "integer", "minimum": 2, "maximum": 18, "description": "The child's age in years."},
            "kind": {"type": "string", "enum": list(KINDS)},
            "available_only": {"type": "boolean", "description": "Leave out items that are out on loan."},
            "limit": {"type": "integer", "minimum": 1, "maximum": 10},
        },
        "required": ["query"],
        "additionalProperties": False,
    },
    fn=search_library,
    timeout_s=5,
    idempotent=True,
)
