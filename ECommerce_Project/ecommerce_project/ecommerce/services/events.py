"""Observer / Event pattern: a small publish-subscribe event bus."""

import logging
from collections import defaultdict
from typing import Any, Callable, Dict, List

logger = logging.getLogger(__name__)

Listener = Callable[[Dict[str, Any]], Any]


class Events:
    """Names of the events published by the services."""

    ORDER_CREATED = "order.created"
    ORDER_STATUS_CHANGED = "order.status_changed"
    ORDER_COMPLETED = "order.completed"
    ORDER_CANCELLED = "order.cancelled"
    PAYMENT_COMPLETED = "payment.completed"
    PAYMENT_FAILED = "payment.failed"
    PAYMENT_REFUNDED = "payment.refunded"


class EventBus:
    """Subject of the Observer pattern.

    Listeners are isolated: if one raises, the error is logged and the other
    listeners (and the business operation that published the event) continue.
    """

    def __init__(self) -> None:
        self._listeners: Dict[str, List[Listener]] = defaultdict(list)

    def subscribe(self, event_name: str, callback: Listener) -> None:
        if callback not in self._listeners[event_name]:
            self._listeners[event_name].append(callback)

    def unsubscribe(self, event_name: str, callback: Listener) -> None:
        if callback in self._listeners.get(event_name, []):
            self._listeners[event_name].remove(callback)

    def publish(self, event_name: str, payload: Dict[str, Any]) -> int:
        """Notify every listener; return the number of listeners that failed."""
        failures = 0
        for callback in tuple(self._listeners.get(event_name, ())):
            try:
                callback(dict(payload))  # each observer gets its own copy
            except Exception:  # noqa: BLE001 - one bad observer must not break others
                failures += 1
                logger.exception("Listener failed for event %r", event_name)
        return failures
