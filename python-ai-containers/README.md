# Reproducible Containers for Python AI Services

> Code for **[Reproducible Containers for Python AI Services: Slim Images, uv and Pinned Builds](https://iambishal.com/articles/reproducible-python-ai-containers-uv-docker)** on iambishal.com.
> Read the page first; this folder is its runnable companion.

| | |
|---|---|
| Type | Article |
| Tested with | Python 3.12 · uv 0.13.14 · Docker Engine 29.6 (BuildKit) · `python:3.12-slim-trixie` · last verified 2026-12-11 |
| Tests | `uv run pytest` (app + static Dockerfile checks, no Docker needed) |
| Image check | `./scripts/check_image.sh` (needs Docker) |
| Keys | none |

## What's here

| File | What it shows |
|---|---|
| `Dockerfile` | Two stages. Build: uv copied from its image (pinned by version and digest), dependencies installed from `uv.lock` only, in a layer that only the lock file and `pyproject.toml` invalidate, with a cache mount and compiled bytecode. Runtime: the same pinned base, the virtual environment and the code, a non-root user, a health check. |
| `.dockerignore` | Keeps `.venv`, `.env*`, tests and caches out of the build context. |
| `app/main.py` | The service: settings from the environment, liveness (`/healthz`) separate from readiness (`/readyz`). |
| `scripts/check_image.sh` | Builds, runs and checks the image: size, user, no uv at runtime, health, and that a code-only change reuses the dependency layer. |
| `results-2026-12-11.txt` | The output of that script on the day it was last verified. |

To update a pin: resolve the new digest (`docker buildx imagetools inspect python:3.12-slim-trixie`),
change it in the Dockerfile, run `uv lock --upgrade` for dependencies, and rebuild with `--pull`.

## Licence

MIT, see the repository's `LICENSE`.
