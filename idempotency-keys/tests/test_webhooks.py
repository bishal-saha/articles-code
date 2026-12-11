from fastapi.testclient import TestClient
from payments.api import create_app
from payments.store import Store


def test_a_redelivered_event_has_no_second_effect(tmp_path) -> None:
    store = Store(tmp_path / "pay.db")
    client = TestClient(create_app(store, now=lambda: 0.0))
    event = {"id": "evt_1", "type": "payment.succeeded", "order_id": "ord_9"}
    first = client.post("/webhooks/stripe", json=event)
    again = client.post("/webhooks/stripe", json=event)
    assert first.status_code == again.status_code == 200  # 200 both times, or it retries
    assert (first.json()["duplicate"], again.json()["duplicate"]) == (False, True)
    paid = store.db.execute("SELECT paid_count FROM orders_paid WHERE order_id = 'ord_9'")
    assert paid.fetchone()[0] == 1
