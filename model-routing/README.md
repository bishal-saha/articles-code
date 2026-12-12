# Model Routing

> Code for **[Model Routing: Sending Each Request to the Cheapest Model That Can Handle It](https://iambishal.com/articles/llm-model-routing)** on iambishal.com.
> Read the page first; this folder is its runnable companion.

| | |
|---|---|
| Type | Article |
| Tested with | Python 3.12 · standard library only · last verified 2026-12-11 |
| Tests | `uv run pytest` |
| Keys | none (models are fakes; prices are example values) |

## What's here

| File | What it shows |
|---|---|
| `routing/evals.py` | "Can handle it" as a measurement: run each candidate on a route's eval set and pick the cheapest one that reaches the bar. |
| `routing/router.py` | Rules first (task type, input size), then a cascade: small model, validate the answer, escalate on failure, count escalations. |
| `routing/cost.py` | Cost per call with cache reads and cache writes, the expected cost of a cascade and of a classifier (with misroutes), and the rates at which each stops paying. |

The prices in the tests are **example values** with a 5x gap between the two models. Put in
the provider's current prices before drawing conclusions.

## Run it

```bash
uv sync
uv run pytest
```

## Licence

MIT, see the repository's `LICENSE`.
