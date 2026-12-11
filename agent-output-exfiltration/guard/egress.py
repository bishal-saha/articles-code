"""An agent's fetch tool that can only reach allowed hosts, redirects included."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from urllib.parse import urljoin

from guard.urls import host_allowed


class EgressDenied(Exception):
    pass


@dataclass(frozen=True)
class Response:
    status: int
    headers: dict[str, str]
    body: str


Transport = Callable[[str], Response]  # does the actual HTTP GET, without following redirects


def fetch(
    url: str, allowed_hosts: frozenset[str], transport: Transport, *, max_redirects: int = 3
) -> Response:
    """GET a URL for the agent. Every hop is checked, because an allowed host that redirects
    (an open redirect, a link shortener) would otherwise carry the request anywhere."""
    for _ in range(max_redirects + 1):
        if not host_allowed(url, allowed_hosts):
            raise EgressDenied(f"not an allowed destination: {url}")
        response = transport(url)
        if response.status in (301, 302, 303, 307, 308) and "location" in response.headers:
            url = urljoin(url, response.headers["location"])
            continue
        return response
    raise EgressDenied("too many redirects")
