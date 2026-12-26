"""find_events: the co-op's meetups and group classes between two dates.

Dates are where models go wrong most quietly. Asked for "this Saturday", a model has to know what today
is, and it doesn't, unless you tell it. So the tool's description carries today's date and weekday, the
schema insists on YYYY-MM-DD, and a date in words comes back as an error that repeats the description,
today's date included. The tool never guesses what "next weekend" means.

Places are made-up areas, never addresses; part 8 is about why that matters.
"""
from __future__ import annotations

import json
from collections.abc import Callable
from datetime import date
from functools import cache
from pathlib import Path
from typing import Any

from tinker.tools.base import Tool
from tinker.tools.errors import bad_arguments

EVENTS = Path(__file__).resolve().parents[2] / "community" / "events.json"
MAX_RANGE_DAYS = 62


@cache
def load_events(path: Path = EVENTS) -> tuple[dict[str, Any], ...]:
    with open(path, encoding="utf-8") as fh:
        return tuple(json.load(fh)["events"])


def make_find_events(today: Callable[[], date] = date.today) -> Tool:
    """Build the tool for a given clock, so tests and demos can say what "today" is."""
    now = today()
    day = f"{now:%A} {now.isoformat()}"

    def find_events(after: str, before: str, age: int | None = None, topic: str = "") -> dict[str, Any]:
        start, end = date.fromisoformat(after), date.fromisoformat(before)  # the schema checked the format
        if end < start:
            raise bad_arguments(f"before ({before}) is earlier than after ({after})",
                                "Swap them, or check which dates the parent meant.")
        if (end - start).days > MAX_RANGE_DAYS:
            raise bad_arguments(f"{after} to {before} is {(end - start).days} days; the most is {MAX_RANGE_DAYS}",
                                "Search a shorter range.")
        if end < today():
            raise bad_arguments(f"{after} to {before} is in the past; today is {day}",
                                "Search from today onwards.")
        words = topic.lower().split()
        found = [e for e in load_events()
                 if start <= date.fromisoformat(e["date"]) <= end
                 and (age is None or e["min_age"] <= age <= e["max_age"])
                 and all(any(w in t for t in [*e["topics"], e["title"].lower()]) for w in words)]
        found.sort(key=lambda e: (e["date"], e["start"]))
        return {
            "events": [{
                "id": e["id"], "title": e["title"], "date": e["date"],
                "weekday": f"{date.fromisoformat(e['date']):%A}", "start": e["start"], "minutes": e["minutes"],
                "area": e["area"], "ages": f"{e['min_age']}-{e['max_age']}", "cost": e["cost"],
                "spaces_left": e["spaces_left"],
            } for e in found],
            "total": len(found),
        }

    return Tool(
        name="find_events",
        description=(
            f"Find co-op meetups and group classes between two dates, inclusive. Today is {day}. "
            "Work out the dates yourself from what the parent said and pass them as YYYY-MM-DD. "
            "An event with spaces_left 0 is full: say so rather than suggest it."
        ),
        parameters={
            "type": "object",
            "properties": {
                "after": {"type": "string", "format": "date",
                          "description": f"First day to search, as YYYY-MM-DD. Today is {day}."},
                "before": {"type": "string", "format": "date",
                           "description": "Last day to search, as YYYY-MM-DD, at most 62 days after `after`."},
                "age": {"type": "integer", "minimum": 2, "maximum": 18, "description": "The child's age in years."},
                "topic": {"type": "string", "maxLength": 60, "description": "Words to match, such as 'space'."},
            },
            "required": ["after", "before"],
            "additionalProperties": False,
        },
        fn=find_events,
        timeout_s=5,
        idempotent=True,
    )
