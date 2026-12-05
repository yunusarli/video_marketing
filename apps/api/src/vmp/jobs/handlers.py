"""Job kinds and the functions that run them."""

from collections.abc import Callable
from typing import Any

HANDLERS: dict[str, Callable[[dict[str, Any]], Any]] = {}


def handler(kind: str):
    """Register a function as the handler for a job kind."""

    def register(func):
        HANDLERS[kind] = func
        return func

    return register
