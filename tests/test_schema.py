import pytest

from tinker.tools.schema import check

SCHEMA = {
    "type": "object",
    "properties": {
        "age": {"type": "integer", "minimum": 2, "maximum": 18, "description": "The child's age in years."},
        "setting": {"type": "string", "enum": ["indoor", "outdoor"]},
        "after": {"type": "string", "format": "date", "description": "First day, as YYYY-MM-DD."},
        "query": {"type": "string", "minLength": 1, "maxLength": 10},
        "steps": {"type": "array", "maxItems": 2, "items": {"type": "string", "minLength": 1}},
        "ratio": {"type": "number"},
        "free": {"type": "boolean"},
    },
    "required": ["age"],
    "additionalProperties": False,
}


def test_good_arguments_have_no_problems():
    assert check({"age": 6, "setting": "indoor", "after": "2027-01-16", "query": "moon", "steps": ["a"],
                  "ratio": 1, "free": True}, SCHEMA) == []


def test_a_word_for_a_number_names_the_argument_the_type_and_what_was_sent():
    [problem] = check({"age": "six"}, SCHEMA)
    assert problem == 'age must be a whole number, like 6; you sent "six" (age: The child\'s age in years.)'


@pytest.mark.parametrize("value", [True, 6.5, "6", None])
def test_integer_means_a_whole_number_and_not_a_bool(value):
    assert check({"age": value}, SCHEMA)


def test_bounds_and_enums():
    assert check({"age": 1}, SCHEMA) == ["age must be at least 2; you sent 1 (age: The child's age in years.)"]
    assert "at most 18" in check({"age": 40}, SCHEMA)[0]
    assert check({"age": 6, "setting": "garden"}, SCHEMA) == [
        'setting must be one of "indoor", "outdoor"; you sent "garden"']


@pytest.mark.parametrize("value", ["this Saturday", "16/01/2027", "2027-02-30", "2027-1-6"])
def test_dates_must_be_real_and_written_yyyy_mm_dd(value):
    [problem] = check({"age": 6, "after": value}, SCHEMA)
    assert "YYYY-MM-DD" in problem and "(after: First day, as YYYY-MM-DD.)" in problem


def test_missing_and_unknown_arguments():
    assert check({}, SCHEMA) == ["missing required argument 'age' (age: The child's age in years.)"]
    [problem] = check({"age": 6, "child_age": 6}, SCHEMA)
    assert problem.startswith("unknown argument 'child_age'; this tool's arguments are: age, setting")


def test_strings_and_lists():
    assert check({"age": 6, "query": "   "}, SCHEMA) == ["query must not be empty"]
    assert "at most 10 characters" in check({"age": 6, "query": "x" * 11}, SCHEMA)[0]
    assert check({"age": 6, "steps": ["a", 2]}, SCHEMA)[0].startswith("steps[1] must be text")
    assert "at most 2 items" in check({"age": 6, "steps": ["a", "b", "c"]}, SCHEMA)[0]


def test_every_problem_is_reported_at_once():
    assert len(check({"age": "six", "setting": "garden", "extra": 1}, SCHEMA)) == 3


def test_long_values_are_cut_short_in_the_message():
    problem = check({"age": "x" * 500}, SCHEMA)[0]
    assert len(problem) < 200 and '..."' not in problem and "..." in problem


def test_arguments_that_are_not_an_object():
    assert check(["age", 6], SCHEMA) == ['arguments must be an object; you sent ["age", 6]']
