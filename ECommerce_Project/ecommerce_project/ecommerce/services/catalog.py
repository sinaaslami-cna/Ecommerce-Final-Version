"""Product catalogue: management, search and sorting."""

from typing import Dict, List, Optional, Tuple, Union

from ..models import Product
from ..utils import InvalidProductError, ValidationError, to_money

Number = Union[str, int, float]


class ProductCatalog:
    """Stores products by ID and offers search / sort / stock operations."""

    _SORT_KEYS = {
        "name": lambda p: p.name.casefold(),
        "price": lambda p: p.price,
        "stock": lambda p: p.stock,
    }

    def __init__(self, products: Optional[List[Product]] = None) -> None:
        self._products: Dict[str, Product] = {}
        for product in products or []:
            self.add_product(product)

    def __len__(self) -> int:
        return len(self._products)

    def __contains__(self, product_id: str) -> bool:
        return product_id in self._products

    @property
    def products(self) -> Tuple[Product, ...]:
        return tuple(self._products.values())

    def add_product(self, product: Product) -> Product:
        if not isinstance(product, Product):
            raise InvalidProductError("Only Product objects can be added.")
        if product.product_id in self._products:
            raise InvalidProductError(f"Product ID already exists: {product.product_id}")
        self._products[product.product_id] = product
        return product

    def get_product(self, product_id: str) -> Optional[Product]:
        return self._products.get(product_id)

    def require_product(self, product_id: str) -> Product:
        """Return the product or raise InvalidProductError if it is unknown."""
        product = self._products.get(product_id)
        if product is None:
            raise InvalidProductError(f"Product not found: {product_id}")
        return product

    def remove_product(self, product_id: str) -> Optional[Product]:
        return self._products.pop(product_id, None)

    def restock(self, product_id: str, quantity: int) -> Product:
        product = self.require_product(product_id)
        product.increase_stock(quantity)
        return product

    def search(
        self,
        name: Optional[str] = None,
        min_price: Optional[Number] = None,
        max_price: Optional[Number] = None,
        min_stock: Optional[int] = None,
        max_stock: Optional[int] = None,
        in_stock: bool = False,
    ) -> List[Product]:
        """Filter products by name, price range and stock."""
        low = to_money(min_price, "Minimum price") if min_price is not None else None
        high = to_money(max_price, "Maximum price") if max_price is not None else None
        if low is not None and high is not None and low > high:
            raise ValidationError("Minimum price cannot exceed maximum price.")

        results = list(self._products.values())
        if name:
            term = name.casefold()
            results = [p for p in results if term in p.name.casefold()]
        if low is not None:
            results = [p for p in results if p.price >= low]
        if high is not None:
            results = [p for p in results if p.price <= high]
        if min_stock is not None:
            results = [p for p in results if p.stock >= min_stock]
        if max_stock is not None:
            results = [p for p in results if p.stock <= max_stock]
        if in_stock:
            results = [p for p in results if p.stock > 0]
        return results

    def sort(self, by: str = "name", descending: bool = False) -> List[Product]:
        if by not in self._SORT_KEYS:
            raise ValidationError("Sort field must be name, price, or stock.")
        return sorted(self._products.values(), key=self._SORT_KEYS[by], reverse=descending)
