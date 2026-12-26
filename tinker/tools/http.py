"""The smallest HTTP client Tinker needs: GET a URL, with a time limit, and get back the status and body.

It's a protocol so tests and demos can hand in a scripted client (FakeHttp) and never touch the network.
UrllibHttp is the real one, standard library only.
"""
from __future__ import annotations

import urllib.error
import urllib.request
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from typing import Protocol

USER_AGENT = "tinker-homeschool-agent/0.2 (+https://github.com/prixroxx/homeschool-agent)"


@dataclass(frozen=True)
class Response:
    status: int
    body: bytes = b""


class Http(Protocol):
    def get(self, url: str, timeout: float) -> Response:
        """Raise TimeoutError or OSError if no answer came back at all."""
        ...


class UrllibHttp:
    def get(self, url: str, timeout: float) -> Response:
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return Response(resp.status, resp.read())
        except urllib.error.HTTPError as err:  # a 4xx or 5xx is still an answer
            return Response(err.code, err.read() or b"")


class FakeHttp:
    """Replays a script of Responses (or exceptions to raise), one per request, and records every URL."""

    def __init__(self, script: Iterable[Response | BaseException]) -> None:
        self._script: Iterator[Response | BaseException] = iter(script)
        self.urls: list[str] = []

    def get(self, url: str, timeout: float) -> Response:
        self.urls.append(url)
        step = next(self._script)
        if isinstance(step, BaseException):
            raise step
        return step
