"""Part 2 demo: Tinker's tools behind the registry, with a scripted model and a scripted book catalogue,
so it runs offline and prints the same thing every time.

    python examples/part02_demo.py           # the trace, as the post shows it
    python examples/part02_demo.py --json    # the same runs as JSON, for the post's step lists

1. A date in words: the model writes "this Saturday", the schema check says what it wants, and the tool's
   own description (which carries today's date) lets the model fix it.
2. The failure of the week: a book adapter that turns an outage into an empty list, and a model that
   tells the parent there are no children's books about volcanoes.
3. The same outage behind the registry: a 429, a 503, then books. Two retries, because a search is safe
   to repeat.
4. Down for good: three tries, then an error the model passes on honestly.
5. A save that timed out after it landed: the retry finds the plan already there, so there's one copy.

"Today" is fixed at Thursday 14 January 2027. Every family and child is made up, and so is the book
catalogue's reply (tests/fixtures/openlibrary_volcanoes.json, in the shape Open Library's docs show).
"""
from __future__ import annotations

import json
import sys
import time
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tinker import Registry, Reply, Result, Tool, ToolCall, run  # noqa: E402
from tinker.llm import FakeModel  # noqa: E402
from tinker.tools import (LessonPlanStore, OpenLibraryCatalogue, make_find_events,  # noqa: E402
                          make_search_books, search_library_tool)
from tinker.tools.http import FakeHttp, Response  # noqa: E402

TODAY = date(2027, 1, 14)
BOOKS_REPLY = (ROOT / "tests" / "fixtures" / "openlibrary_volcanoes.json").read_bytes()
NO_WAIT = {"sleep": lambda s: None}  # skip the pauses between retries, so the demo is quick


def tool_results(messages) -> dict[str, dict]:
    """The latest result of each tool, by tool name, as the model would read them."""
    out = {}
    for m in messages:
        if m["role"] == "tool":
            out[m["name"]] = json.loads(m["content"])
    return out


# ------------------------------------------------------------------ 1. a date in words

def date_in_words():
    task = "Anything on with the co-op this weekend for Kabir? He's 7."
    tools = Registry([make_find_events(lambda: TODAY)], **NO_WAIT)

    def answer(messages) -> Reply:
        events = tool_results(messages)["find_events"]["events"]
        open_ = [e for e in events if e["spaces_left"] > 0]
        full = [e for e in events if e["spaces_left"] == 0]
        lines = [f"- {e['weekday']} {e['start']}, {e['title']} at {e['area']} ({e['cost']})" for e in open_]
        text = "This weekend:\n" + "\n".join(lines)
        if full:
            text += "\n" + "; ".join(f"{e['title']} is full" for e in full) + "."
        return Reply(text)

    model = FakeModel([
        Reply(tool_calls=(ToolCall("c1", "find_events", {"after": "this Saturday", "before": "this Sunday", "age": 7}),)),
        Reply("The tool wants dates. Today is Thursday 14 January, so the weekend is the 16th and 17th.",
              tool_calls=(ToolCall("c2", "find_events", {"after": "2027-01-16", "before": "2027-01-17", "age": 7}),)),
        answer,
    ])
    return task, model, tools


# ------------------------------------------------------------------ 2-4. the book catalogue

VOLCANO_TASK = "Kabir is obsessed with volcanoes. Any children's books on them, and has anyone in the co-op got a kit?"


def ask_both() -> Reply:
    return Reply(tool_calls=(ToolCall("c1", "search_books", {"query": "volcanoes"}),
                             ToolCall("c2", "search_library", {"query": "volcano", "age": 7})))


def library_line(items) -> str:
    return "In the co-op library: " + "; ".join(f"{i['title']} from {i['lent_by']} ({i['status']})" for i in items) + "."


def volcano_answer(messages) -> Reply:
    """The scripted model's last turn: it says only what the tools said, errors included."""
    res = tool_results(messages)
    books, library = res["search_books"], res["search_library"]["items"]
    if "error" in books:
        head = ("The book catalogue isn't answering right now (" + books["error"]["message"]
                + "), so I couldn't search it. I can try again later.")
    elif not books["books"]:
        head = "I couldn't find any children's books about volcanoes."
    else:
        shown = books["books"][:3]
        head = (f"The catalogue has {books['total']} children's books on volcanoes. Three to start with:\n"
                + "\n".join(f"- {b['title']}" + (f" by {', '.join(b['authors'])}" if b["authors"] else "")
                            + (f" ({b['first_published']})" if b["first_published"] else "") for b in shown))
    return Reply(head + "\n" + library_line(library))


def naive_search_books(query: str, for_children: bool = True, limit: int = 5) -> list[str]:
    """How a first book tool often looks. Every failure turns into "no books"."""
    try:
        resp = OUTAGE.get(f"https://openlibrary.org/search.json?q={query}", 8)
        return [d["title"] for d in json.loads(resp.body)["docs"]][:limit]
    except Exception:
        return []


OUTAGE = FakeHttp([Response(429, b'{"error": "Too many requests"}')])


def naive_answer(messages) -> Reply:
    res = tool_results(messages)
    head = ("I couldn't find any children's books about volcanoes." if not res["search_books"]
            else "Here are some books: " + "; ".join(res["search_books"]))
    return Reply(head + "\n" + library_line(res["search_library"]["items"]))


def naive_adapter():
    naive = Tool("search_books", "Search for books on a topic.", {
        "type": "object", "properties": {"query": {"type": "string"}, "for_children": {"type": "boolean"},
                                         "limit": {"type": "integer"}}, "required": ["query"]},
                 naive_search_books, timeout_s=10, idempotent=True)
    return VOLCANO_TASK, FakeModel([ask_both(), naive_answer]), Registry([naive, search_library_tool], **NO_WAIT)


def honest_adapter():
    http = FakeHttp([Response(429, b'{"error": "Too many requests"}'), Response(503, b""), Response(200, BOOKS_REPLY)])
    tools = Registry([make_search_books(OpenLibraryCatalogue(http)), search_library_tool], **NO_WAIT)
    return VOLCANO_TASK, FakeModel([ask_both(), volcano_answer]), tools


def down_for_good():
    http = FakeHttp([Response(503, b"")] * 3)
    tools = Registry([make_search_books(OpenLibraryCatalogue(http)), search_library_tool], **NO_WAIT)
    return VOLCANO_TASK, FakeModel([ask_both(), volcano_answer]), tools


# ------------------------------------------------------------------ 5. a save that timed out

STORE = LessonPlanStore(after_write=lambda: time.sleep(0.4))  # the write lands at once; the reply is slow
PLAN = {"title": "Kitchen volcano", "age": 7, "subjects": ["earth science", "chemistry"],
        "steps": ["Read a volcano picture book together", "Build a cone from clay round a small bottle",
                  "Add baking soda and a drop of food colouring", "Pour in vinegar and watch it erupt",
                  "Draw what happened and why"]}


def save_timed_out():
    task = "Save that kitchen volcano plan for Kabir, please."
    tools = Registry(STORE.tools(timeout_s=0.1), **NO_WAIT)

    def answer(messages) -> Reply:
        saved = tool_results(messages)["save_lesson_plan"]
        note = " (the first try had already saved it, so there's one copy)" if saved["already_saved"] else ""
        return Reply(f"Saved \"{saved['title']}\" as {saved['id']}{note}.")

    return task, FakeModel([Reply(tool_calls=(ToolCall("c1", "save_lesson_plan", PLAN),)), answer]), tools


SCENARIOS = [
    ("A date in words", date_in_words),
    ("The failure of the week: an outage that looked like no books", naive_adapter),
    ("The same outage, behind the registry", honest_adapter),
    ("The catalogue stays down", down_for_good),
    ("A save that timed out after it landed", save_timed_out),
]


# ------------------------------------------------------------------ printing

def summary(value) -> str:
    """One line for a tool result: what came back, in words."""
    if isinstance(value, list):
        titles = [v if isinstance(v, str) else v["title"] for v in value]
        return f"{len(titles)} found" + (f": {'; '.join(titles)}" if titles else "")
    for key in ("events", "items", "books"):
        if key in value:
            titles = [v["title"] for v in value[key]]
            more = f" (of {value['total']})" if value["total"] > len(titles) else ""
            return f"{len(titles)} found{more}" + (f": {'; '.join(titles)}" if titles else "")
    if "saved" in value:
        return f"already saved as {value['id']}" if value["already_saved"] else f"saved as {value['id']}"
    return json.dumps(value)


def show(title: str, task: str, result: Result, extra: str = "") -> None:
    print(f"== {title}")
    print(f"parent: {task}")
    for i, step in enumerate(result.steps, 1):
        args = ", ".join(f"{k}={v!r}" for k, v in step.call.args.items() if k != "steps")
        out = summary(step.result) if step.ok else f"error ({step.result['code']}): {step.result['message']}"
        print(f"  step {i}: {step.call.name}({args}) -> {out}")
        for n, f in enumerate(step.earlier, 1):
            print(f"          try {n} failed: {f.short()}")
    if result.stopped == "answered":
        print("tinker: " + result.answer.replace("\n", "\n        "))
    else:
        print(f"stopped: hit the step limit after {len(result.steps)} tool calls, with no answer")
    if extra:
        print(extra)
    print()


def as_json(title: str, task: str, result: Result, extra: str = "") -> dict:
    return {"title": title, "task": task, "stopped": result.stopped, "answer": result.answer, "note": extra or None,
            "steps": [{"call": {**s.call.as_dict(), "args": {k: v for k, v in s.call.args.items() if k != "steps"}},
                       "ok": s.ok, "result": summary(s.result) if s.ok else s.result["message"],
                       "retried_after": [f.short() for f in s.earlier]} for s in result.steps]}


def main() -> None:
    runs = []
    for title, make in SCENARIOS:
        task, model, tools = make()
        result = run(model, tools, task, max_steps=6)
        extra = f"plans in the store: {len(STORE)}" if make is save_timed_out else ""
        runs.append((title, task, result, extra))
    if "--json" in sys.argv:
        print(json.dumps([as_json(*r) for r in runs], indent=2, ensure_ascii=False))
    else:
        for r in runs:
            show(*r)


if __name__ == "__main__":
    main()
