"""Concrete observer: turns events into customer notifications."""

from typing import Any, Callable, Dict, List, Optional, Tuple

from .events import EventBus, Events

Message = Dict[str, str]


class NotificationService:
    """Subscribes to order/payment events and records (and sends) messages.

    ``sender`` is any callable receiving the message dict. The default sender
    does nothing, so a real e-mail/SMS provider can be plugged in later.
    """

    def __init__(self, event_bus: EventBus,
                 sender: Optional[Callable[[Message], Any]] = None) -> None:
        self._messages: List[Message] = []
        self._sender = sender or (lambda message: None)
        self._templates = {
            Events.ORDER_CREATED: "Order {order_id} was created (total {total}).",
            Events.PAYMENT_COMPLETED: "Payment for order {order_id} was received.",
            Events.PAYMENT_FAILED: "Payment for order {order_id} failed. Please try again.",
            Events.PAYMENT_REFUNDED: "Payment for order {order_id} was refunded.",
            Events.ORDER_STATUS_CHANGED: "Order {order_id} is now {new_status}.",
            Events.ORDER_COMPLETED: "Order {order_id} is complete. Thank you!",
            Events.ORDER_CANCELLED: "Order {order_id} was cancelled.",
        }
        for event_name in self._templates:
            event_bus.subscribe(event_name, self._make_handler(event_name))

    def _make_handler(self, event_name: str) -> Callable[[Dict[str, Any]], None]:
        template = self._templates[event_name]

        def handler(payload: Dict[str, Any]) -> None:
            data = {"total": "", "new_status": "", **payload}
            message = {
                "event": event_name,
                "to": str(payload.get("customer_email", "")),
                "message": template.format(**data),
            }
            self._messages.append(message)
            self._sender(message)

        return handler

    @property
    def messages(self) -> Tuple[Message, ...]:
        return tuple(self._messages)
