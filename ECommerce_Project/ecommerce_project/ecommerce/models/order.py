"""Order models."""

from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import Decimal
from enum import Enum
from typing import Dict, Iterable, List, Optional, Tuple

from ..utils import EmptyCartError, InvalidProductError, PaymentError, ValidationError, to_money
from .customer import Customer
from .payment import Payment, PaymentStatus
from .product import Product


class OrderStatus(Enum):
    CREATED = "created"
    PAID = "paid"
    SHIPPED = "shipped"
    COMPLETED = "completed"
    CANCELLED = "cancelled"


@dataclass(frozen=True)
class OrderItem:
    """Immutable purchase-time snapshot owned by an Order."""

    product: Product
    quantity: int
    unit_price: Optional[Decimal] = None
    product_id: str = field(init=False)
    product_name: str = field(init=False)
    category: str = field(init=False)

    def __post_init__(self):
        if not isinstance(self.product, Product):
            raise InvalidProductError("Order item must contain a Product.")
        if isinstance(self.quantity, bool) or not isinstance(self.quantity, int) or self.quantity <= 0:
            raise ValidationError("Quantity must be a positive integer.")

        price = self.product.price if self.unit_price is None else to_money(
            self.unit_price, "Order item unit price"
        )
        object.__setattr__(self, "unit_price", price)
        object.__setattr__(self, "product_id", self.product.product_id)
        object.__setattr__(self, "product_name", self.product.name)
        object.__setattr__(self, "category", self.product.category)

    @property
    def subtotal(self) -> Decimal:
        return self.unit_price * self.quantity


class Order:
    """An order owns its OrderItem objects and is associated with a Customer."""

    def __init__(
        self,
        order_id: str,
        customer: Customer,
        items: Optional[Iterable[OrderItem]] = None,
    ):
        if not isinstance(order_id, str) or not order_id.strip():
            raise ValidationError("Order ID cannot be empty.")
        if not isinstance(customer, Customer):
            raise ValidationError("Order must be associated with a Customer.")

        order_items = tuple(items) if items is not None else ()
        if not order_items:
            raise EmptyCartError("An order must contain at least one item.")
        if not all(isinstance(item, OrderItem) for item in order_items):
            raise ValidationError("All order items must be OrderItem objects.")

        self._order_id = order_id.strip()
        self._customer = customer
        self._items = order_items
        self._status = OrderStatus.CREATED
        self._created_at = datetime.now(timezone.utc)
        self._payments: List[Payment] = []
        self._grand_total: Optional[Decimal] = None
        self._pricing: Dict[str, Decimal] = {}

        # Keep the customer's order history synchronized.
        self._customer.add_order(self)

    @classmethod
    def from_cart(cls, order_id: str, cart) -> "Order":
        """Create an Order from a non-empty Cart using immutable OrderItem snapshots."""
        if cart is None or not getattr(cart, "items", None):
            raise EmptyCartError("Cannot create an order from an empty cart.")
        snapshots = [OrderItem(item.product, item.quantity) for item in cart.items]
        return cls(order_id=order_id, customer=cart.customer, items=snapshots)

    @property
    def order_id(self) -> str:
        return self._order_id

    @property
    def customer(self) -> Customer:
        return self._customer

    @property
    def items(self) -> tuple:
        return self._items

    @property
    def status(self) -> OrderStatus:
        return self._status

    @property
    def created_at(self) -> datetime:
        return self._created_at

    @property
    def payment(self) -> Optional[Payment]:
        """The most recent payment attempt (None if there is none)."""
        return self._payments[-1] if self._payments else None

    @property
    def payments(self) -> Tuple[Payment, ...]:
        """All payment attempts, oldest first (failed attempts are kept)."""
        return tuple(self._payments)

    @property
    def pricing(self) -> Dict[str, Decimal]:
        """Copy of the pricing breakdown (subtotal, discount, tax, total)."""
        return dict(self._pricing)

    @property
    def total(self) -> Decimal:
        if self._grand_total is not None:
            return self._grand_total
        return sum((item.subtotal for item in self._items), Decimal("0.00"))

    def set_calculated_total(self, amount) -> None:
        """Store the final discounted/taxed total calculated by OrderService."""
        if self._payments:
            raise PaymentError("Cannot change total after payment is attached.")
        self._grand_total = to_money(amount, "Order total")

    def set_pricing(self, pricing: Dict[str, Decimal]) -> None:
        """Store the full pricing breakdown; its ``total`` becomes the order total."""
        self.set_calculated_total(pricing["total"])
        self._pricing = dict(pricing)

    def set_status(self, status: OrderStatus) -> None:
        """Change order status through a validated service-level operation."""
        if not isinstance(status, OrderStatus):
            raise ValidationError("Invalid order status.")
        allowed = {
            OrderStatus.CREATED: {OrderStatus.PAID, OrderStatus.CANCELLED},
            OrderStatus.PAID: {OrderStatus.SHIPPED, OrderStatus.CANCELLED},
            OrderStatus.SHIPPED: {OrderStatus.COMPLETED},
            OrderStatus.COMPLETED: set(),
            OrderStatus.CANCELLED: set(),
        }
        if status not in allowed[self._status]:
            raise ValidationError(
                f"Cannot change order status from {self._status.value} to {status.value}."
            )
        self._status = status

    def attach_payment(self, payment: Payment) -> None:
        """Attach one payment whose amount exactly matches the order total."""
        if not isinstance(payment, Payment):
            raise ValidationError("Order payment must be a Payment object.")
        current = self.payment
        if current is not None and current.status is not PaymentStatus.FAILED:
            raise PaymentError("This order already has an active payment.")
        if payment.amount != self.total:
            raise PaymentError("Payment amount must equal the order total.")

        payment._assign_order(self._order_id)
        self._payments.append(payment)  # a failed attempt may be retried

    def __repr__(self) -> str:
        return (
            f"Order(id={self._order_id!r}, customer={self._customer.name!r}, "
            f"items={len(self._items)}, total={self.total}, "
            f"status={self._status.value})"
        )
