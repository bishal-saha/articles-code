"""An LLM call inside the HTTP request, streamed back as Server-Sent Events.

Everything that can refuse (validation, budget) runs before the stream opens. Once the
200 and the first event are sent, the status code can't change, so a refusal after that
point can only be an error *event* the client has to understand.
"""

from __future__ import annotations

import json
import logging
from collections.abc import Callable, Iterator

from fastapi import FastAPI, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

log = logging.getLogger(__name__)

Stream = Callable[[str], Iterator[str]]  # prompt -> text deltas


class ChatIn(BaseModel):
    message: str = Field(min_length=1, max_length=4000)


def sse(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data)}\n\n"


def create_app(stream: Stream, budget_left: Callable[[], float]) -> FastAPI:
    app = FastAPI()

    @app.post("/chat")
    def chat(body: ChatIn) -> StreamingResponse:
        if budget_left() <= 0:  # refuse with a real status code while we still can
            raise HTTPException(status_code=429, detail="monthly AI budget used up")

        def events() -> Iterator[str]:
            yield sse("start", {})
            text = []
            try:
                for delta in stream(body.message):
                    text.append(delta)
                    yield sse("delta", {"text": delta})
            except Exception:  # noqa: BLE001 - after the 200, errors are events
                log.exception("chat stream failed")  # the details stay in the server log
                yield sse("error", {"message": "the answer stopped early; please try again"})
                return
            yield sse("done", {"message": "".join(text)})

        return StreamingResponse(events(), media_type="text/event-stream")

    return app
