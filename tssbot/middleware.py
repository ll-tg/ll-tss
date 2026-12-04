from __future__ import annotations

from threading import Lock
from time import monotonic
from typing import Any, Callable


class StopDispatch(Exception):
    """Middleware may raise this to stop the current handler chain."""


def user_only(predicate: Callable[[dict], bool]):
    def middleware(phase, handler, update, context):
        if phase == "before" and not predicate(context["event"].get("user", {})):
            raise StopDispatch()
    return middleware


def logger_middleware(log=print):
    def middleware(phase, handler, update, context):
        if phase == "before":
            log(f"TSS {handler.name}: update={update.raw.get('update_id', '?')}")
    return middleware


def rate_limit(max_hits: int, window: float = 60.0):
    if max_hits <= 0 or window <= 0:
        raise ValueError("max_hits and window must be positive")
    hits: dict[Any, list[float]] = {}
    lock = Lock()
    max_keys = 10000
    def middleware(phase, handler, update, context):
        if phase != "before":
            return
        user_id = context["event"].get("user", {}).get("id", "anonymous")
        now = monotonic()
        with lock:
            current = [item for item in hits.get(user_id, []) if now - item < window]
            if len(current) >= max_hits:
                hits[user_id] = current
                raise StopDispatch()
            current.append(now)
            hits[user_id] = current
            if len(hits) > max_keys:
                expired = [key for key, values in hits.items() if not values or now - values[-1] >= window]
                for key in expired[: len(hits) - max_keys]:
                    hits.pop(key, None)
    return middleware
