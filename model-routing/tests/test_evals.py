from routing.evals import Candidate, Case, cheapest_passing

CASES = [
    Case(f"ticket {i}", (lambda want: lambda out: out == want)("refund" if i % 4 else "bug"))
    for i in range(20)
]


def always(label):
    return lambda prompt: label


def perfect(prompt):
    return "bug" if int(prompt.split()[1]) % 4 == 0 else "refund"


def test_the_cheapest_model_that_passes_the_bar_wins() -> None:
    lazy = Candidate("small", always("refund"), cost_per_call=0.001)  # 75% right
    big = Candidate("large", perfect, cost_per_call=0.02)
    choice, rates = cheapest_passing([big, lazy], CASES, bar=0.95)
    assert rates == {"large": 1.0, "small": 0.75} and choice is big
    choice, _ = cheapest_passing([big, lazy], CASES, bar=0.7)
    assert choice is lazy  # a lower bar is a product decision, made explicit here


def test_no_candidate_passing_is_an_answer_too() -> None:
    choice, _ = cheapest_passing([Candidate("small", always("x"), 0.001)], CASES, bar=0.5)
    assert choice is None
