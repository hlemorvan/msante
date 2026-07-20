"""Minimal AG-UI-style SSE encoding.

Each event is a plain dict with a `type` key — one of: message, tool_call,
interrupt, state_update, done. `type` becomes the SSE `event:` field so a
browser EventSource can `addEventListener(type, ...)` per kind, matching
the spirit of the AG-UI protocol without pulling in a full client library.
"""

from __future__ import annotations

import json


def sse_format(event: dict) -> str:
    event_type = event.get("type", "message")
    data = json.dumps(event)
    return f"event: {event_type}\ndata: {data}\n\n"
