"""search_books: an Adapter between Tinker's idea of a book and a public catalogue's.

Tinker wants a Book: title, authors, year, pages, subjects, and a link the parent can open. Open Library
(openlibrary.org/search.json) has all of that under its own names (author_name, first_publish_year,
number_of_pages_median, key), in a schema its docs say "is not guaranteed to be stable". Even the count of
results appears in those docs both as numFound and as num_found. The adapter is the one place that knows
any of this. The rest of Tinker, and the model, only ever see a Book.

The adapter's second job is to translate failure honestly. An HTTP 429 or 503, a timeout, a dropped
connection: each becomes an `unavailable` ToolError, retryable, so the registry tries again and the model
is told the catalogue is down if it stays down. None of them becomes an empty list. "No books about
volcanoes" and "the catalogue didn't answer" are different facts, and only one of them is about books.

Open Library doesn't record reading ages, so a Book has no age range, and the tool's description tells
the model not to claim one.
"""
from __future__ import annotations

import json
import urllib.parse
from dataclasses import asdict, dataclass, field
from typing import Any, Protocol

from tinker.tools.base import Tool
from tinker.tools.errors import ToolError, bad_arguments, unavailable
from tinker.tools.http import Http, UrllibHttp

OPEN_LIBRARY = "https://openlibrary.org"
FIELDS = "key,title,author_name,first_publish_year,number_of_pages_median,subject"


@dataclass(frozen=True)
class Book:
    title: str
    authors: tuple[str, ...] = ()
    first_published: int | None = None
    pages: int | None = None
    subjects: tuple[str, ...] = ()
    link: str | None = None

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class BookResults:
    books: tuple[Book, ...] = ()
    total: int = 0
    source: str = ""


class BookCatalogue(Protocol):
    """What Tinker needs from any book catalogue. Open Library is one; a library's own API could be another."""

    def search(self, query: str, *, for_children: bool, limit: int) -> BookResults: ...


@dataclass
class OpenLibraryCatalogue:
    http: Http = field(default_factory=UrllibHttp)
    base_url: str = OPEN_LIBRARY
    timeout_s: float = 8.0

    def url(self, query: str, *, for_children: bool, limit: int) -> str:
        q = f'{query} subject:"juvenile literature"' if for_children else query
        return f"{self.base_url}/search.json?" + urllib.parse.urlencode({"q": q, "fields": FIELDS, "limit": limit})

    def search(self, query: str, *, for_children: bool = True, limit: int = 5) -> BookResults:
        url = self.url(query, for_children=for_children, limit=limit)
        try:
            resp = self.http.get(url, self.timeout_s)
        except TimeoutError:
            raise unavailable(f"Open Library didn't answer within {self.timeout_s:g}s") from None
        except OSError as exc:
            raise unavailable(f"couldn't reach Open Library ({type(exc).__name__})") from None
        if resp.status == 429 or resp.status >= 500:
            raise unavailable(f"Open Library answered HTTP {resp.status}"
                              + (" (too many requests)" if resp.status == 429 else ""))
        if resp.status != 200:
            raise ToolError("rejected", f"Open Library refused the search (HTTP {resp.status})",
                            "Try simpler words in the query.")
        try:
            data = json.loads(resp.body)
            docs = data["docs"]
        except (ValueError, KeyError, TypeError):
            raise unavailable("Open Library sent a reply Tinker couldn't read") from None
        total = data.get("numFound", data.get("num_found", len(docs)))  # the docs show both spellings
        return BookResults(tuple(self._book(d) for d in docs if d.get("title")), int(total), "Open Library")

    def _book(self, doc: dict[str, Any]) -> Book:
        key = doc.get("key")
        return Book(
            title=doc["title"],
            authors=tuple(doc.get("author_name") or ()),
            first_published=doc.get("first_publish_year"),
            pages=doc.get("number_of_pages_median"),
            subjects=tuple((doc.get("subject") or ())[:5]),
            link=f"{self.base_url}{key}" if isinstance(key, str) and key.startswith("/works/") else None,
        )


def make_search_books(catalogue: BookCatalogue | None = None) -> Tool:
    catalogue = catalogue or OpenLibraryCatalogue()

    def search_books(query: str, for_children: bool = True, limit: int = 5) -> dict[str, Any]:
        if not query.strip():
            raise bad_arguments("query is empty", "Say what the books should be about, such as 'volcanoes'.")
        res = catalogue.search(query, for_children=for_children, limit=limit)
        return {"books": [b.as_dict() for b in res.books], "total": res.total, "source": res.source}

    return Tool(
        name="search_books",
        description=(
            "Search a public book catalogue (Open Library) for books on a topic, children's books by default. "
            "`total` is how many the catalogue holds, often far more than shown. The catalogue doesn't record "
            "reading ages, so never state one; describe the book from its subjects instead. An empty list means "
            "no books matched. If the catalogue is down you'll get an error, not an empty list: tell the parent."
        ),
        parameters={
            "type": "object",
            "properties": {
                "query": {"type": "string", "minLength": 1, "maxLength": 100,
                          "description": "What the books are about, such as 'volcanoes' or 'bees'."},
                "for_children": {"type": "boolean", "description": "Only children's books. Default true."},
                "limit": {"type": "integer", "minimum": 1, "maximum": 10},
            },
            "required": ["query"],
            "additionalProperties": False,
        },
        fn=search_books,
        timeout_s=10,  # longer than the HTTP timeout, so the adapter's own message wins
        idempotent=True,
    )
