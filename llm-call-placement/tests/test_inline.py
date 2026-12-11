from fastapi.testclient import TestClient
from placement.inline import create_app


def words(prompt: str):
    yield from ["Hello", ", ", "world"]


def test_the_reply_streams_as_events() -> None:
    client = TestClient(create_app(words, budget_left=lambda: 1.0))
    response = client.post("/chat", json={"message": "hi"})
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    events = [b.split("\n")[0] for b in response.text.strip().split("\n\n")]
    assert events == ["event: start"] + ["event: delta"] * 3 + ["event: done"]
    assert '"message": "Hello, world"' in response.text


def test_refusals_happen_before_the_stream_opens() -> None:
    client = TestClient(create_app(words, budget_left=lambda: 0.0))
    response = client.post("/chat", json={"message": "hi"})
    assert response.status_code == 429  # a real status code, not an event inside a 200
    assert response.json() == {"detail": "monthly AI budget used up"}
    assert client.post("/chat", json={"message": ""}).status_code == 422


def test_a_failure_mid_stream_can_only_be_an_event() -> None:
    def breaks(prompt: str):
        yield "Hel"
        raise RuntimeError("connection reset")

    response = TestClient(create_app(breaks, budget_left=lambda: 1.0)).post(
        "/chat", json={"message": "hi"}
    )
    assert response.status_code == 200
    assert response.text.strip().endswith(
        'data: {"message": "the answer stopped early; please try again"}'
    )
    assert "connection reset" not in response.text  # exception text never reaches the browser
