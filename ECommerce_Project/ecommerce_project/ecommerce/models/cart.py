"""Shopping cart models."""

from dataclasses import dataclass
from decimal import Decimal
from typing import Optional

from ..utils import InsufficientStockError, InvalidProductError, ValidationError
from .customer import Customer
from .product import Product


@dataclass(frozen=True)
class CartItem:
    """An immutable product-and-quantity entry owned by a Cart."""

    product: Product
    quantity: int = 1

    def __post_init__(self):
        if not isinstance(self.product, Product):
            raise InvalidProductError("Cart item must contain a Product.")
        if isinstance(self.quantity, bool) or not isinstance(self.quantity, int) or self.quantity <= 0:
            raise ValidationError("Quantity must be a positive integer.")

    @property
    def subtotal(self) -> Decimal:
        return self.product.price * self.quantity


class Cart:
    """A customer's cart; the Cart owns its CartItem objects (composition)."""

    def __init__(self, customer: Customer):
        if not isinstance(customer, Customer):
            raise ValidationError("Cart must be associated with a Customer.")
        self._customer = customer
        self._items: list[CartItem] = []

    @classmethod
    def for_customer(cls, customer: Customer) -> "Cart":
        """Factory class method creating an empty cart for a customer."""
        return cls(customer)

    @property
    def customer(self) -> Customer:
        return self._customer

    @property
    def items(self) -> tuple:
        """Return an immutable view of the cart items."""
        return tuple(self._items)

    @property
    def total(self) -> Decimal:
        return sum((item.subtotal for item in self._items), Decimal("0.00"))

    def add_item(self, product: Product, quantity: int = 1) -> None:
        """Add a product or increase its quantity in the cart."""
        new_item = CartItem(product, quantity)
        for index, current_item in enumerate(self._items):
            if current_item.product.product_id == product.product_id:
                new_quantity = current_item.quantity + quantity
                if new_quantity > product.stock:
                    raise InsufficientStockError(
                        f"Only {product.stock} units of {product.name} are available."
                    )
                self._items[index] = CartItem(product, new_quantity)
                return

        if quantity > product.stock:
            raise InsufficientStockError(
                f"Only {product.stock} units of {product.name} are available."
            )
        self._items.append(new_item)

    def remove_item(self, product_id: str, quantity: Optional[int] = None) -> bool:
        """Remove a product (or reduce its quantity) by ID. Return True if updated/removed."""
        if quantity is not None:
            if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
                raise ValidationError("Quantity to remove must be a positive integer.")
        for index, item in enumerate(self._items):
            if item.product.product_id == product_id:
                if quantity is None or quantity >= item.quantity:
                    del self._items[index]
                else:
                    self._items[index] = CartItem(item.product, item.quantity - quantity)
                return True
        return False

    def clear(self) -> None:
        self._items.clear()

    def __repr__(self) -> str:
        return f"Cart(customer={self._customer.name!r}, items={len(self._items)})"
