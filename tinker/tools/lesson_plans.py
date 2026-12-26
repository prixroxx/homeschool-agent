"""A lesson-plan store with two tools: save_lesson_plan and list_lesson_plans.

Saving is the first tool in the series that changes something, which makes retrying it dangerous: if a
save times out after the write landed, trying again stores the plan twice. The fix isn't "never retry".
It's to make the save idempotent, so that saving the same plan twice is the same as saving it once.
Each plan gets a key from its content (title, age and steps, tidied up), and a second save with the
same key returns the plan that's already there and says so.

That's what lets the registry retry save_lesson_plan after a timeout. A tool that can't be made
idempotent (sending a message, booking a place) is marked idempotent=False and is never retried; part 9
puts those behind the parent's yes anyway.

The store keeps plans in memory, or in a JSON file if you give it a path.
"""
from __future__ import annotations

import hashlib
import json
import threading
from collections.abc import Callable
from pathlib import Path
from typing import Any

from tinker.tools.base import Tool

PLAN_FIELDS = ("id", "title", "age", "subjects", "steps")


def plan_key(title: str, age: int, steps: list[str]) -> str:
    tidy = [" ".join(title.lower().split()), age, [" ".join(s.lower().split()) for s in steps]]
    return hashlib.sha256(json.dumps(tidy).encode()).hexdigest()[:16]


class LessonPlanStore:
    def __init__(self, path: Path | None = None, *, after_write: Callable[[], None] | None = None) -> None:
        self.path = path
        self._after_write = after_write  # for demos and tests: a slow acknowledgement after the write lands
        self._lock = threading.Lock()
        self._plans: dict[str, dict[str, Any]] = {}
        if path and path.exists():
            self._plans = {p["key"]: p for p in json.loads(path.read_text(encoding="utf-8"))["plans"]}

    def __len__(self) -> int:
        return len(self._plans)

    def save(self, title: str, age: int, subjects: list[str], steps: list[str]) -> dict[str, Any]:
        key = plan_key(title, age, steps)
        with self._lock:
            if key in self._plans:
                plan = self._plans[key]
                return {"saved": False, "already_saved": True, "id": plan["id"], "title": plan["title"]}
            plan = {"key": key, "id": f"plan-{len(self._plans) + 1}", "title": title.strip(), "age": age,
                    "subjects": subjects, "steps": steps}
            self._plans[key] = plan
            self._flush()
        if self._after_write:
            self._after_write()
        return {"saved": True, "already_saved": False, "id": plan["id"], "title": plan["title"]}

    def list(self, age: int | None = None) -> dict[str, Any]:
        plans = [p for p in self._plans.values() if age is None or p["age"] == age]
        return {"plans": [{k: p[k] for k in PLAN_FIELDS} for p in plans], "total": len(plans)}

    def _flush(self) -> None:
        if self.path:
            self.path.write_text(json.dumps({"plans": list(self._plans.values())}, indent=2, ensure_ascii=False),
                                 encoding="utf-8")

    def tools(self, *, timeout_s: float = 5) -> list[Tool]:
        def save_lesson_plan(title: str, age: int, steps: list[str], subjects: list[str] | None = None) -> dict:
            return self.save(title, age, subjects or [], steps)

        def list_lesson_plans(age: int | None = None) -> dict:
            return self.list(age)

        save = Tool(
            name="save_lesson_plan",
            description=(
                "Save a lesson plan to the family's plans. Saving the same plan again (same title, age and steps) "
                "doesn't make a copy: it returns the saved one with already_saved true."
            ),
            parameters={
                "type": "object",
                "properties": {
                    "title": {"type": "string", "minLength": 1, "maxLength": 120},
                    "age": {"type": "integer", "minimum": 2, "maximum": 18, "description": "The child's age in years."},
                    "steps": {"type": "array", "maxItems": 20, "items": {"type": "string", "minLength": 1},
                              "description": "The plan's steps, in order, one short sentence each."},
                    "subjects": {"type": "array", "maxItems": 6, "items": {"type": "string"}},
                },
                "required": ["title", "age", "steps"],
                "additionalProperties": False,
            },
            fn=save_lesson_plan,
            timeout_s=timeout_s,
            idempotent=True,  # true only because save() dedupes by content; see the module docstring
        )
        listing = Tool(
            name="list_lesson_plans",
            description="List the family's saved lesson plans, optionally for one age.",
            parameters={"type": "object", "properties": {
                "age": {"type": "integer", "minimum": 2, "maximum": 18}}, "additionalProperties": False},
            fn=list_lesson_plans,
            timeout_s=timeout_s,
            idempotent=True,
        )
        return [save, listing]
