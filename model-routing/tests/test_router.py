import json

from routing.router import Request, Router


def small(text):
    return '{"label": "refund"}' if "refund" in text else "I think it might be a refund?"


def large(text):
    return '{"label": "other"}'


def valid_json(request, answer):
    try:
        return "label" in json.loads(answer)
    except json.JSONDecodeError:
        return False


def test_rules_send_hard_tasks_straight_to_the_large_model() -> None:
    router = Router(small, large, valid_json)
    assert router(Request("draft", "write a reply")) == '{"label": "other"}'
    assert router(Request("classify", "x" * 9000)) == '{"label": "other"}'
    assert router.stats["large_by_rule"] == 2 and router.stats["small"] == 0


def test_invalid_small_answers_escalate_and_are_counted() -> None:
    router = Router(small, large, valid_json)
    texts = ["refund please", "refund now", "hmm", "refund", "what?"]
    answers = [router(Request("classify", t)) for t in texts]
    assert answers.count('{"label": "refund"}') == 3 and answers.count('{"label": "other"}') == 2
    assert router.stats == {"small": 3, "escalated": 2}
    assert router.escalation_rate == 0.4
