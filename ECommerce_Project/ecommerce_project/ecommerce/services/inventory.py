"""Inventory optimisation: threshold checks and reorder suggestions."""

from typing import Dict, Iterable, List

from ..models import Product
from ..utils import ValidationError


class InventoryService:
    def __init__(self, reorder_threshold: int = 5, reorder_quantity: int = 20) -> None:
        for value in (reorder_threshold, reorder_quantity):
            if isinstance(value, bool) or not isinstance(value, int):
                raise ValidationError("Inventory settings must be integers.")
        if reorder_threshold < 0 or reorder_quantity <= 0:
            raise ValidationError("Threshold must be >= 0 and reorder quantity > 0.")
        self.reorder_threshold = reorder_threshold
        self.reorder_quantity = reorder_quantity

    def products_to_reorder(self, products: Iterable[Product]) -> List[Product]:
        """Products below the threshold, most urgent (lowest stock) first."""
        low = [p for p in products if p.stock < self.reorder_threshold]
        return sorted(low, key=lambda p: (p.stock, p.name.casefold()))

    def create_reorder_report(self, products: Iterable[Product]) -> List[Dict[str, object]]:
        return [
            {
                "product_id": p.product_id,
                "product_name": p.name,
                "current_stock": p.stock,
                "priority": "critical" if p.stock == 0 else "low",
                "suggested_reorder_quantity": self.reorder_quantity,
            }
            for p in self.products_to_reorder(products)
        ]

    def apply_reorder(self, products: Iterable[Product]) -> List[Dict[str, object]]:
        """Restock every low product by the suggested quantity; return the report."""
        products = list(products)
        report = self.create_reorder_report(products)
        for p in self.products_to_reorder(products):
            p.increase_stock(self.reorder_quantity)
        return report
