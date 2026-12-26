"""Tinker's first tool: find activities in a small catalogue, by age, interest, time and setting.

The catalogue (community/activities.json) is made up for the series: plain home activities of the
kind a homeschooling parent collects, each with an age range and the materials it needs.
"""
from __future__ import annotations

import json
from functools import cache
from pathlib import Path
from typing import Any

from tinker.tools.base import Tool

CATALOGUE = Path(__file__).resolve().parents[2] / "community" / "activities.json"
SETTINGS = ("indoor", "outdoor", "either")


@cache
def load_catalogue(path: Path = CATALOGUE) -> tuple[dict[str, Any], ...]:
    with open(path, encoding="utf-8") as fh:
        return tuple(json.load(fh)["activities"])


def _matches(activity: dict[str, Any], interest: str) -> bool:
    words = interest.lower().split()
    haystack = " ".join([activity["title"], *activity["subjects"], *activity["tags"]]).lower()
    return all(w in haystack for w in words)


def find_activities(
    age: int,
    interest: str = "",
    max_minutes: int | None = None,
    setting: str = "either",
    limit: int = 5,
) -> list[dict[str, Any]]:
    """Activities that suit a child of `age`, best fit first (shortest first among equals)."""
    found = []
    for a in load_catalogue():
        if not a["min_age"] <= age <= a["max_age"]:
            continue
        if interest and not _matches(a, interest):
            continue
        if max_minutes is not None and a["minutes"] > max_minutes:
            continue
        if setting != "either" and a["setting"] not in (setting, "either"):
            continue
        found.append(a)
    # Closest age band first: a 4-12 activity is a looser fit for a 4-year-old than a 3-5 one.
    found.sort(key=lambda a: (a["max_age"] - a["min_age"], a["minutes"], a["id"]))
    return [
        {k: a[k] for k in ("id", "title", "min_age", "max_age", "minutes", "setting", "materials", "summary")}
        for a in found[:limit]
    ]


find_activities_tool = Tool(
    name="find_activities",
    description=(
        "Search the family's activity catalogue. Returns up to `limit` activities that suit a child "
        "of the given age, optionally matching an interest (words like 'space' or 'magnets'), a time "
        "limit in minutes and a setting. Returns an empty list when nothing matches."
    ),
    parameters={
        "type": "object",
        "properties": {
            "age": {"type": "integer", "minimum": 2, "maximum": 18, "description": "The child's age in years."},
            "interest": {"type": "string", "description": "Words to match, such as 'space' or 'plants'."},
            "max_minutes": {"type": "integer", "minimum": 5, "description": "Longest activity wanted."},
            "setting": {"type": "string", "enum": list(SETTINGS)},
            "limit": {"type": "integer", "minimum": 1, "maximum": 10},
        },
        "required": ["age"],
        "additionalProperties": False,
    },
    fn=find_activities,
    timeout_s=5,
    idempotent=True,
)
