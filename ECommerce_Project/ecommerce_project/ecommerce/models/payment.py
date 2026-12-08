"""Payment model."""

from decimal import Decimal
from enum import Enum
from typing import Optional, Union

from ..utils import PaymentError, ValidationError, to_money


class PaymentMethod(Enum):
    CREDIT_CARD = "credit_card"
    PAYPAL = "paypal"
    CASH_ON_DELIVERY = "cash_on_delivery"


class PaymentStatus(Enum):
    PENDING = "pending"
    COMPLETED = "completed"
    FAILED = "failed"
    REFUNDED = "refunded"


class Payment:
    """Represents a payment for one order."""

    def __init__(
        self,
        payment_id: str,
        amount: Union[str, int, float, Decimal],
        method: PaymentMethod,
    ):
        if not isinstance(payment_id, str) or not payment_id.strip():
            raise ValidationError("Payment ID cannot be empty.")
        if not isinstance(method, PaymentMethod):
            raise ValidationError("Payment method must be a PaymentMethod value.")

        self._payment_id = payment_id.strip()
        self._amount = to_money(amount, "Payment amount")
        if self._amount <= 0:
            raise ValidationError("Payment amount must be greater than zero.")
        self._method = method
        self._status = PaymentStatus.PENDING
        self._order_id: Optional[str] = None

    @property
    def payment_id(self) -> str:
        return self._payment_id

    @property
    def amount(self) -> Decimal:
        return self._amount

    @property
    def method(self) -> PaymentMethod:
        return self._method

    @property
    def status(self) -> PaymentStatus:
        return self._status

    @property
    def order_id(self) -> Optional[str]:
        return self._order_id

    def _assign_order(self, order_id: str) -> None:
        """Connect this payment to one order (called by Order)."""
        if self._order_id is not None and self._order_id != order_id:
            raise PaymentError("This payment is already assigned to another order.")
        self._order_id = order_id

    def mark_completed(self) -> None:
        if self._status is not PaymentStatus.PENDING:
            raise PaymentError("Only pending payments can be completed.")
        self._status = PaymentStatus.COMPLETED

    def mark_refunded(self) -> None:
        if self._status is not PaymentStatus.COMPLETED:
            raise PaymentError("Only completed payments can be refunded.")
        self._status = PaymentStatus.REFUNDED

    def mark_failed(self) -> None:
        if self._status is not PaymentStatus.PENDING:
            raise PaymentError("Only pending payments can be marked as failed.")
        self._status = PaymentStatus.FAILED

    def __repr__(self) -> str:
        return (
            f"Payment(id={self._payment_id!r}, amount={self._amount}, "
            f"status={self._status.value})"
        )
