"""The service inside the image. It reads its settings from the environment at start-up,
never from files baked into the image, and reports readiness separately from liveness so a
slow model or warm-up doesn't get the container killed."""

from __future__ import annotations

import os
import sys
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

STATE = {"ready": False}


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    # Real services load a tokenizer or a model here, or open a client pool.
    STATE["ready"] = True
    yield
    STATE["ready"] = False


app = FastAPI(lifespan=lifespan)


@app.get("/healthz")
def healthz() -> dict:
    """Liveness: the process answers."""
    return {"ok": True}


@app.get("/readyz")
def readyz() -> dict:
    """Readiness: warm-up finished, so traffic may come in."""
    return {"ready": STATE["ready"]}


@app.get("/info")
def info() -> dict:
    return {
        "python": sys.version.split()[0],
        "model": os.environ.get("MODEL", "unset"),
        "user": os.getuid(),
    }
