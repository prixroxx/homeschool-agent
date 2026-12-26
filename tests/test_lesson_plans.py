import json
import time

from tinker.llm.base import ToolCall
from tinker.tools import LessonPlanStore, Registry
from tinker.tools.lesson_plans import plan_key

PLAN = {"title": "Kitchen volcano", "age": 7, "steps": ["Build a cone", "Add soda", "Pour vinegar"]}


def test_saving_the_same_plan_twice_keeps_one_copy():
    store = LessonPlanStore()
    first = store.save(**PLAN, subjects=[])
    again = store.save(**PLAN, subjects=["chemistry"])
    assert first["saved"] and not again["saved"] and again["already_saved"]
    assert first["id"] == again["id"] and len(store) == 1


def test_the_key_ignores_case_and_spacing_but_not_content():
    assert plan_key("Kitchen  Volcano", 7, ["Build a cone "]) == plan_key("kitchen volcano", 7, ["build a cone"])
    assert plan_key("Kitchen volcano", 7, ["Build a cone"]) != plan_key("Kitchen volcano", 8, ["Build a cone"])


def test_a_save_that_times_out_after_landing_is_retried_safely():
    store = LessonPlanStore(after_write=lambda: time.sleep(0.4))
    reg = Registry(store.tools(timeout_s=0.1), sleep=lambda s: None)
    out = reg.call(ToolCall("c1", "save_lesson_plan", PLAN))
    assert out.ok and out.attempts == 2 and out.earlier[0].code == "timeout"
    assert out.value["already_saved"] and len(store) == 1


def test_plans_can_be_listed_and_kept_in_a_file(tmp_path):
    path = tmp_path / "plans.json"
    store = LessonPlanStore(path)
    store.save(**PLAN, subjects=["science"])
    reopened = LessonPlanStore(path)
    assert len(reopened) == 1 and reopened.list(age=7)["plans"][0]["title"] == "Kitchen volcano"
    assert reopened.list(age=5) == {"plans": [], "total": 0}
    assert json.loads(path.read_text())["plans"][0]["key"] == plan_key(**PLAN)


def test_steps_are_checked_before_anything_is_saved():
    store = LessonPlanStore()
    reg = Registry(store.tools())
    out = reg.call(ToolCall("c1", "save_lesson_plan", {**PLAN, "steps": ["ok", ""]}))
    assert out.failure.code == "bad_arguments" and "steps[1] must not be empty" in out.failure.message
    assert len(store) == 0
