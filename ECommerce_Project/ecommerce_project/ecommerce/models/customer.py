"""Customer model."""

import re
from typing import TYPE_CHECKING, List, Tuple

from ..utils import ValidationError

if TYPE_CHECKING:
    from .order import Order

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s.]+(\.[^@\s.]+)+$")


class Customer:
    """Represents a customer and keeps a history of their orders."""

    def __init__(self, customer_id: str, name: str, email: str):
        if not isinstance(customer_id, str) or not customer_id.strip():
            raise ValidationError("Customer ID cannot be empty.")
        if not isinstance(name, str) or not name.strip():
            raise ValidationError("Customer name cannot be empty.")
        if not isinstance(email, str) or not _EMAIL_RE.match(email.strip()):
            raise ValidationError("Please provide a valid email address.")

        self._customer_id = customer_id.strip()
        self._name = name.strip()
        self._email = email.strip()
        self._orders: List[Order] = []

    @property
    def customer_id(self) -> str:
        return self._customer_id

    @property
    def name(self) -> str:
        return self._name

    @property
    def email(self) -> str:
        return self._email

    @property
    def orders(self) -> Tuple["Order", ...]:
        """Return a read-only view of the customer's order history."""
        return tuple(self._orders)

    def add_order(self, order: "Order") -> None:
        """Add an order belonging to this customer to the order history."""
        if getattr(order, "customer", None) is not self:
            raise ValidationError("The order must belong to this customer.")
        if order not in self._orders:
            self._orders.append(order)

    def __eq__(self, other: object) -> bool:
        return isinstance(other, Customer) and self._customer_id == other._customer_id

    def __hash__(self) -> int:
        return hash(("Customer", self._customer_id))

    def __repr__(self) -> str:
        return f"Customer(id={self._customer_id!r}, name={self._name!r})"
