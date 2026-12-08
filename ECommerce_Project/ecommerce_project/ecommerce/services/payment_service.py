"""Payment workflow with a replaceable gateway (mock by default)."""

from abc import ABC, abstractmethod
from decimal import Decimal
from typing import Any, Dict, Optional

from ..models import Order, OrderStatus, Payment, PaymentMethod
from ..utils import PaymentError
from .events import EventBus, Events
from .order_service import order_event_payload


class PaymentGateway(ABC):
    """Interface of an external payment provider."""

    @abstractmethod
    def charge(self, amount: Decimal, method: PaymentMethod) -> Dict[str, Any]:
        """Return ``{"success": bool, "reference": str}``."""


class MockPaymentGateway(PaymentGateway):
    """Safe local simulation: it never contacts a bank."""

    def charge(self, amount: Decimal, method: PaymentMethod) -> Dict[str, Any]:
        return {"success": True, "reference": f"MOCK-{method.value}-{amount}"}


class PaymentService:
    def __init__(self, gateway: Optional[PaymentGateway] = None,
                 event_bus: Optional[EventBus] = None) -> None:
        self.gateway = gateway or MockPaymentGateway()
        self.event_bus = event_bus

    def process(self, order: Order, payment: Payment) -> bool:
        """Charge the payment. True on success, False if the gateway declines.

        A failed attempt can be retried with a new Payment object. Raises
        PaymentError for invalid states or when the gateway itself errors.
        """
        if order.status is not OrderStatus.CREATED:
            raise PaymentError(f"Cannot pay an order that is {order.status.value}.")
        order.attach_payment(payment)  # validates amount and duplicate payments
        try:
            result = self.gateway.charge(payment.amount, payment.method)
        except Exception as exc:  # noqa: BLE001 - any provider error fails the payment
            self._fail(order, payment)
            raise PaymentError(f"Payment gateway error: {exc}") from exc

        if result.get("success"):
            payment.mark_completed()
            order.set_status(OrderStatus.PAID)
            self._publish(Events.PAYMENT_COMPLETED, order, payment)
            return True
        self._fail(order, payment)
        return False

    def _fail(self, order: Order, payment: Payment) -> None:
        payment.mark_failed()
        self._publish(Events.PAYMENT_FAILED, order, payment)

    def _publish(self, event_name: str, order: Order, payment: Payment) -> None:
        if self.event_bus:
            self.event_bus.publish(event_name, order_event_payload(
                order, payment_id=payment.payment_id, amount=str(payment.amount)))
