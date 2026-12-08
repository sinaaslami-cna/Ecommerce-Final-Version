"""Product model."""

from decimal import Decimal
from typing import Union

from ..utils import InsufficientStockError, InvalidProductError, ValidationError, to_money


class Product:
    """Represents a product available in the online store with encapsulated state."""

    def __init__(
        self,
        product_id: str,
        name: str,
        price: Union[str, int, float, Decimal],
        stock: int,
        category: str = "general",
    ):
        if not isinstance(product_id, str) or not product_id.strip():
            raise InvalidProductError("Product ID cannot be empty.")
        if not isinstance(name, str) or not name.strip():
            raise InvalidProductError("Product name cannot be empty.")
        if not isinstance(category, str) or not category.strip():
            raise InvalidProductError("Product category cannot be empty.")
        if isinstance(stock, bool) or not isinstance(stock, int) or stock < 0:
            raise InvalidProductError("Stock must be a non-negative integer.")

        self._product_id = product_id.strip()
        self._name = name.strip()
        try:
            self._price = to_money(price, "Product price")
        except ValidationError as exc:
            raise InvalidProductError(str(exc)) from exc
        self._stock = stock
        self._category = category.strip()

    @property
    def product_id(self) -> str:
        return self._product_id

    @property
    def name(self) -> str:
        return self._name

    @property
    def price(self) -> Decimal:
        return self._price

    @property
    def stock(self) -> int:
        return self._stock

    @property
    def category(self) -> str:
        return self._category

    def reduce_stock(self, quantity: int) -> None:
        """Decrease stock after a successful checkout."""
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise InvalidProductError("Quantity must be a positive integer.")
        if quantity > self._stock:
            raise InsufficientStockError(
                f"Only {self._stock} units of {self._name} are available."
            )
        self._stock -= quantity

    def increase_stock(self, quantity: int) -> None:
        """Increase stock after a restock."""
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise InvalidProductError("Quantity must be a positive integer.")
        self._stock += quantity

    def __eq__(self, other: object) -> bool:
        """Products are identified by their ID."""
        return isinstance(other, Product) and self._product_id == other._product_id

    def __hash__(self) -> int:
        return hash(("Product", self._product_id))

    def __repr__(self) -> str:
        return (
            f"Product(id={self._product_id!r}, name={self._name!r}, "
            f"price={self._price}, stock={self._stock})"
        )
