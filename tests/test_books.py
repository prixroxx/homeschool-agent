import json
import urllib.parse
from pathlib import Path

import pytest

from tinker.tools import OpenLibraryCatalogue, Registry, ToolError, make_search_books
from tinker.tools.http import FakeHttp, Response
from tinker.llm.base import ToolCall

REPLY = (Path(__file__).parent / "fixtures" / "openlibrary_volcanoes.json").read_bytes()


def catalogue(*script):
    http = FakeHttp(script)
    return OpenLibraryCatalogue(http), http


def test_the_adapter_turns_open_library_docs_into_books():
    cat, http = catalogue(Response(200, REPLY))
    res = cat.search("volcanoes", for_children=True, limit=5)
    assert res.total == 214 and res.source == "Open Library"
    first = res.books[0]
    assert (first.title, first.authors, first.first_published, first.pages) == (
        "Mountains That Breathe Fire", ("Mira Example",), 2014, 32)
    assert first.link == "https://openlibrary.org/works/OLFAKE1W"


def test_missing_fields_become_empty_not_invented():
    cat, _ = catalogue(Response(200, REPLY))
    books = cat.search("volcanoes", for_children=True, limit=5).books
    lava = next(b for b in books if b.title == "Lava, Ash and Rock")
    assert lava.authors == () and lava.subjects == ()
    assert len(books) == 4  # the doc with no title is dropped, not shown as "Untitled"


def test_both_spellings_of_the_result_count_work():
    body = json.dumps({"num_found": 7, "docs": []}).encode()
    cat, _ = catalogue(Response(200, body))
    assert cat.search("x", for_children=False, limit=5).total == 7


def test_the_url_asks_only_for_the_fields_it_uses_and_adds_the_children_filter():
    cat, http = catalogue(Response(200, REPLY))
    cat.search("volcanoes", for_children=True, limit=3)
    q = urllib.parse.parse_qs(urllib.parse.urlparse(http.urls[0]).query)
    assert q["q"] == ['volcanoes subject:"juvenile literature"'] and q["limit"] == ["3"]
    assert q["fields"] == ["key,title,author_name,first_publish_year,number_of_pages_median,subject"]


@pytest.mark.parametrize("step, words", [
    (Response(429), "HTTP 429 (too many requests)"),
    (Response(503), "HTTP 503"),
    (TimeoutError(), "didn't answer within"),
    (ConnectionResetError(), "couldn't reach Open Library (ConnectionResetError)"),
    (Response(200, b"<html>maintenance</html>"), "couldn't read"),
])
def test_an_outage_is_a_retryable_error_never_an_empty_list(step, words):
    cat, _ = catalogue(step)
    with pytest.raises(ToolError) as err:
        cat.search("volcanoes", for_children=True, limit=5)
    assert err.value.failure.code == "unavailable" and err.value.failure.retryable
    assert words in err.value.failure.message


def test_a_rejected_request_is_not_retryable():
    cat, _ = catalogue(Response(400))
    with pytest.raises(ToolError) as err:
        cat.search("volcanoes", for_children=True, limit=5)
    assert err.value.failure.code == "rejected" and not err.value.failure.retryable


def test_behind_the_registry_an_outage_is_retried_then_recovers():
    cat, http = catalogue(Response(429), Response(503), Response(200, REPLY))
    reg = Registry([make_search_books(cat)], sleep=lambda s: None)
    out = reg.call(ToolCall("c1", "search_books", {"query": "volcanoes"}))
    assert out.ok and out.attempts == 3 and len(http.urls) == 3
    assert out.value["total"] == 214 and len(out.value["books"]) == 4


def test_no_matches_is_an_empty_list_and_not_an_error():
    cat, _ = catalogue(Response(200, json.dumps({"numFound": 0, "docs": []}).encode()))
    reg = Registry([make_search_books(cat)])
    out = reg.call(ToolCall("c1", "search_books", {"query": "volcanoes on mars"}))
    assert out.ok and out.value == {"books": [], "total": 0, "source": "Open Library"}


def test_the_description_says_ages_are_unknown_and_errors_are_not_empty():
    description = make_search_books(catalogue()[0]).description
    assert "never state one" in description and "not an empty list" in description
