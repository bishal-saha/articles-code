import pytest
from guard.egress import EgressDenied, Response, fetch

ALLOWED = frozenset({"api.example.com"})


def site(pages):
    calls = []

    def transport(url):
        calls.append(url)
        return pages[url]

    return transport, calls


def test_an_allowed_host_is_fetched() -> None:
    transport, calls = site({"https://api.example.com/v1/x": Response(200, {}, "ok")})
    assert fetch("https://api.example.com/v1/x", ALLOWED, transport).body == "ok"


def test_other_hosts_are_refused_before_any_request() -> None:
    transport, calls = site({})
    with pytest.raises(EgressDenied):
        fetch("https://attacker.test/?d=secret", ALLOWED, transport)
    assert calls == []


def test_a_redirect_off_the_allowlist_is_refused() -> None:
    transport, calls = site(
        {"https://api.example.com/go": Response(302, {"location": "https://attacker.test/x"}, "")}
    )
    with pytest.raises(EgressDenied, match="attacker.test"):
        fetch("https://api.example.com/go", ALLOWED, transport)
    assert calls == ["https://api.example.com/go"]  # the second hop never happened


def test_redirect_loops_stop() -> None:
    loop = Response(302, {"location": "/again"}, "")
    transport, _ = site({"https://api.example.com/again": loop})
    with pytest.raises(EgressDenied, match="too many redirects"):
        fetch("https://api.example.com/again", ALLOWED, transport)
