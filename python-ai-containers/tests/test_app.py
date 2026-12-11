from app.main import app
from fastapi.testclient import TestClient


def test_health_and_readiness() -> None:
    with TestClient(app) as client:  # runs the lifespan, like a real start
        assert client.get("/healthz").json() == {"ok": True}
        assert client.get("/readyz").json() == {"ready": True}


def test_settings_come_from_the_environment(monkeypatch) -> None:
    monkeypatch.setenv("MODEL", "example-model")
    with TestClient(app) as client:
        assert client.get("/info").json()["model"] == "example-model"
