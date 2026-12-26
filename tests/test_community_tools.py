from datetime import date

import pytest

from tinker.llm.base import ToolCall
from tinker.tools import Registry, make_find_events, search_library, search_library_tool
from tinker.tools.events import load_events
from tinker.tools.library import load_library

TODAY = date(2027, 1, 14)  # a Thursday


def events_registry():
    return Registry([make_find_events(lambda: TODAY)])


def find(**args):
    return events_registry().call(ToolCall("c1", "find_events", args))


def test_library_says_when_an_item_is_on_loan():
    items = search_library("volcano")["items"]
    kit = next(i for i in items if i["kind"] == "kit")
    assert kit["status"] == "on loan until 2027-01-24" and kit["lent_by"] == "the Menons"


def test_library_puts_available_items_first_and_can_leave_loans_out():
    items = search_library("volcano")["items"]
    assert items[-1]["status"].startswith("on loan")
    assert all(i["status"] == "available" for i in search_library("volcano", available_only=True)["items"])


def test_library_total_counts_everything_that_matched_not_just_what_was_shown():
    res = search_library("space", limit=1)
    assert len(res["items"]) == 1 and res["total"] == 3


def test_library_age_and_kind_filters():
    assert all(i["kind"] == "printed-toy" for i in search_library("3d-printed", kind="printed-toy")["items"])
    assert search_library("periodic", age=5)["items"] == []


def test_library_data_is_complete_and_every_owner_is_a_known_family():
    data = load_library()
    for item in data["items"]:
        assert item["owner"] in data["families"]
        assert (item["status"] == "on_loan") == (item["due_back"] is not None), item["id"]


def test_events_description_and_schema_carry_today():
    tool = make_find_events(lambda: TODAY)
    assert "Today is Thursday 2027-01-14" in tool.description
    assert "Today is Thursday 2027-01-14" in tool.parameters["properties"]["after"]["description"]


def test_events_for_a_weekend_and_an_age():
    out = find(after="2027-01-16", before="2027-01-17", age=7)
    titles = [e["title"] for e in out.value["events"]]
    assert titles == ["Rock and fossil swap", "Saturday maths circle", "Build a cardboard volcano", "Night sky walk"]
    assert out.value["events"][0]["weekday"] == "Saturday"


def test_a_date_in_words_comes_back_with_todays_date_in_the_error():
    out = find(after="this Saturday", before="2027-01-17")
    assert out.failure.code == "bad_arguments" and "Today is Thursday 2027-01-14" in out.failure.message


@pytest.mark.parametrize("args, words", [
    ({"after": "2027-01-17", "before": "2027-01-16"}, "earlier than"),
    ({"after": "2027-01-15", "before": "2027-04-30"}, "the most is 62"),
    ({"after": "2026-12-01", "before": "2026-12-31"}, "in the past"),
])
def test_events_refuse_dates_that_make_no_sense_and_say_why(args, words):
    out = find(**args)
    assert out.failure.code == "bad_arguments" and words in out.failure.message


def test_events_topic_filter_and_places_are_areas_not_addresses():
    out = find(after="2027-01-14", before="2027-02-14", topic="space")
    assert [e["id"] for e in out.value["events"]] == ["evt-004"]
    for e in load_events():
        assert not any(ch.isdigit() for ch in e["area"].replace("Ward 9", "").replace("Ward 4", ""))


def test_full_events_say_so():
    out = find(after="2027-01-16", before="2027-01-16", topic="volcano")
    assert out.value["events"][0]["spaces_left"] == 0


def test_every_new_tool_is_registered_without_a_schema_mismatch():
    Registry([search_library_tool, make_find_events(lambda: TODAY)])
