import inspect

import pytest

from tinker.tools import find_activities, find_activities_tool, load_catalogue
from tinker.tools.activities import SETTINGS

FIELDS = {"id", "title", "min_age", "max_age", "minutes", "setting", "subjects", "tags", "materials", "summary"}


def test_catalogue_entries_are_complete_and_sane():
    catalogue = load_catalogue()
    assert len(catalogue) >= 20
    assert len({a["id"] for a in catalogue}) == len(catalogue)
    for a in catalogue:
        assert set(a) == FIELDS, a["id"]
        assert 2 <= a["min_age"] <= a["max_age"] <= 18, a["id"]
        assert a["setting"] in SETTINGS and a["minutes"] > 0 and a["materials"], a["id"]


@pytest.mark.parametrize("age", [3, 6, 10])
def test_every_result_suits_the_age(age):
    found = find_activities(age, limit=10)
    assert found and all(a["min_age"] <= age <= a["max_age"] for a in found)


def test_interest_matches_subjects_tags_and_title_and_every_word():
    assert {a["id"] for a in find_activities(6, "space", limit=10)} >= {"act-001", "act-002", "act-004"}
    assert [a["id"] for a in find_activities(5, "magnets maze")] == ["act-007"]
    assert find_activities(6, "SPACE", limit=10) == find_activities(6, "space", limit=10)


def test_time_and_setting_filters():
    assert all(a["minutes"] <= 20 for a in find_activities(6, max_minutes=20, limit=10))
    outdoor = find_activities(7, setting="outdoor", limit=10)
    assert outdoor and all(a["setting"] in ("outdoor", "either") for a in outdoor)


def test_nothing_fits_returns_an_empty_list_not_an_error():
    assert find_activities(9, "magnets") == []


def test_closest_age_band_comes_first():
    found = find_activities(6, "space", max_minutes=30, setting="indoor")
    spans = [a["max_age"] - a["min_age"] for a in found]
    assert spans == sorted(spans)


def test_limit_and_returned_fields():
    found = find_activities(6, limit=2)
    assert len(found) == 2
    assert set(found[0]) == {"id", "title", "min_age", "max_age", "minutes", "setting", "materials", "summary"}


def test_schema_matches_the_function_signature():
    params = inspect.signature(find_activities).parameters
    schema = find_activities_tool.parameters
    assert set(schema["properties"]) == set(params)
    assert schema["required"] == [n for n, p in params.items() if p.default is inspect.Parameter.empty]
    assert schema["properties"]["setting"]["enum"] == list(SETTINGS)
