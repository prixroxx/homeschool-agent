"""Part 1 demo: three runs of the loop with a scripted model, so it works offline and prints the same
thing every time.

    python examples/part01_demo.py           # the trace, as the post shows it
    python examples/part01_demo.py --json    # the same runs as JSON, for the post's step lists

1. A plain request: one search, one answer built from what the search returned.
2. A bad argument: the tool fails, the model reads the error and tries again.
3. The failure of the week: nothing fits, and the model keeps searching. The step limit stops it.

Since part 2, the bad argument is caught by the tool registry's schema check, so run 2 prints a plain
"age must be a whole number" instead of part 1's TypeError. `git checkout part-01` for the original.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tinker import Reply, Result, ToolCall, run  # noqa: E402
from tinker.llm import FakeModel  # noqa: E402
from tinker.tools import find_activities_tool  # noqa: E402


def last_tool_result(messages):
    return json.loads(next(m for m in reversed(messages) if m["role"] == "tool")["content"])


def answer_from_results(messages) -> Reply:
    """The scripted model's final turn: it can only mention what the tool actually returned."""
    found = last_tool_result(messages)
    if not found:
        return Reply("Nothing in the catalogue fits that. Want me to loosen the time limit?")
    lines = [f"- {a['title']} ({a['minutes']} min): {a['summary']}" for a in found]
    return Reply("Here are a few that fit:\n" + "\n".join(lines))


def plain_request() -> tuple[str, FakeModel]:
    task = "Asha is 6 and has gone mad for space. Anything indoors, under half an hour?"
    model = FakeModel([
        Reply(tool_calls=(ToolCall("c1", "find_activities",
                                   {"age": 6, "interest": "space", "max_minutes": 30, "setting": "indoor"}),)),
        answer_from_results,
    ])
    return task, model


def bad_argument() -> tuple[str, FakeModel]:
    task = "Something with plants for a six-year-old?"
    model = FakeModel([
        Reply(tool_calls=(ToolCall("c1", "find_activities", {"age": "six", "interest": "plants"}),)),
        Reply("The search wants a number for age. Trying again.",
              tool_calls=(ToolCall("c2", "find_activities", {"age": 6, "interest": "plants"}),)),
        answer_from_results,
    ])
    return task, model


def never_stops() -> tuple[str, FakeModel]:
    task = "My 9-year-old wants to build something with magnets."
    tries = iter(["magnets", "magnet", "magnetism", "magnet build", "magnets engineering", "magnet craft"] * 50)

    def keep_searching(messages) -> Reply:
        n = sum(1 for m in messages if m["role"] == "tool") + 1
        return Reply(f"Nothing yet. Trying another search ({n}).",
                     tool_calls=(ToolCall(f"c{n}", "find_activities", {"age": 9, "interest": next(tries)}),))

    return task, FakeModel.forever(keep_searching)


SCENARIOS = [("A plain request", plain_request), ("A bad argument", bad_argument),
             ("Nothing fits, and the model won't stop", never_stops)]


def show(title: str, task: str, result: Result) -> None:
    print(f"== {title}")
    print(f"parent: {task}")
    for i, step in enumerate(result.steps, 1):
        args = ", ".join(f"{k}={v!r}" for k, v in step.call.args.items())
        if step.ok:
            titles = [a["title"] for a in step.result]
            out = f"{len(titles)} found" + (f": {'; '.join(titles)}" if titles else "")
        else:
            out = f"error: {step.result['message']}"
        print(f"  step {i}: {step.call.name}({args}) -> {out}")
    if result.stopped == "answered":
        print("tinker: " + result.answer.replace("\n", "\n        "))
    else:
        print(f"stopped: hit the step limit after {len(result.steps)} tool calls, with no answer")
    print()


def as_json(title: str, task: str, result: Result) -> dict:
    return {"title": title, "task": task, "stopped": result.stopped, "answer": result.answer,
            "steps": [{"call": s.call.as_dict(), "ok": s.ok,
                       "result": [a["title"] for a in s.result] if s.ok else s.result["message"]} for s in result.steps]}


def main() -> None:
    runs = []
    for title, make in SCENARIOS:
        task, model = make()
        runs.append((title, task, run(model, [find_activities_tool], task, max_steps=6)))
    if "--json" in sys.argv:
        print(json.dumps([as_json(*r) for r in runs], indent=2, ensure_ascii=False))
    else:
        for r in runs:
            show(*r)


if __name__ == "__main__":
    main()
