"""Sales statistics, customer behaviour analytics and recommendations."""

from collections import Counter, defaultdict
from decimal import Decimal
from typing import Any, Dict, Iterable, List, Optional

from ..models import Customer, Order, OrderStatus, PaymentStatus, Product
from ..utils import to_money
from .catalog import ProductCatalog


def _active(orders: Iterable[Order]) -> List[Order]:
    """Orders that still count for statistics (cancelled orders are ignored)."""
    return [o for o in orders if o.status is not OrderStatus.CANCELLED]


class AnalyticsService:
    def sales_statistics(self, orders: Iterable[Order], top_n: int = 5) -> Dict[str, Any]:
        """Total/daily income (completed payments) and most purchased products."""
        orders = list(orders)
        active = _active(orders)
        revenue_by_day: Dict[str, Decimal] = defaultdict(lambda: Decimal("0.00"))
        quantities: Counter = Counter()
        names: Dict[str, str] = {}
        total_revenue = Decimal("0.00")
        paid_orders = 0

        for order in active:
            payment = order.payment
            if payment is not None and payment.status is PaymentStatus.COMPLETED:
                paid_orders += 1
                total_revenue += order.total
                revenue_by_day[order.created_at.date().isoformat()] += order.total
            for item in order.items:
                quantities[item.product_id] += item.quantity
                names[item.product_id] = item.product_name

        ranked = sorted(quantities.items(), key=lambda kv: (-kv[1], names[kv[0]].casefold()))
        return {
            "total_orders": len(active),
            "cancelled_orders": len(orders) - len(active),
            "paid_orders": paid_orders,
            "total_revenue": total_revenue,
            "daily_income": dict(sorted(revenue_by_day.items())),
            "most_purchased_products": [(names[pid], qty) for pid, qty in ranked[:max(0, top_n)]],
        }

    def customer_behavior(self, customer: Customer) -> Dict[str, Any]:
        """Average order size/value, purchase frequency and favourite category."""
        orders = _active(customer.orders)
        if not orders:
            return {
                "customer_id": customer.customer_id,
                "order_count": 0,
                "average_order_size": Decimal("0.00"),
                "average_order_value": Decimal("0.00"),
                "purchase_frequency_days": None,
                "favorite_category": None,
            }
        count = len(orders)
        total_items = sum(item.quantity for o in orders for item in o.items)
        total_value = sum((o.total for o in orders), Decimal("0.00"))

        dates = sorted(o.created_at for o in orders)
        frequency: Optional[float] = None
        if count > 1:
            gaps = [(dates[i] - dates[i - 1]).total_seconds() / 86400 for i in range(1, count)]
            frequency = round(sum(gaps) / len(gaps), 2)

        categories: Counter = Counter()
        for o in orders:
            for item in o.items:
                categories[item.category] += item.quantity
        return {
            "customer_id": customer.customer_id,
            "order_count": count,
            "average_order_size": to_money(Decimal(total_items) / count),   # items per order
            "average_order_value": to_money(total_value / count),           # money per order
            "purchase_frequency_days": frequency,                           # avg days between orders
            "favorite_category": categories.most_common(1)[0][0],
        }

    def recommend_products(
        self,
        customer: Customer,
        catalog: ProductCatalog,
        limit: int = 3,
        orders: Optional[Iterable[Order]] = None,
    ) -> List[Product]:
        """Suggest the top ``limit`` similar in-stock products.

        Similarity to the customer's purchase history:
        1. categories bought more often rank first (weighted by quantity);
        2. then products priced closest to the customer's average unit price;
        3. then higher stock, then name (deterministic tie-breaks).
        Without history, the most popular products in ``orders`` (if given) or
        the best-stocked products are returned.
        """
        history = [item for o in _active(customer.orders) for item in o.items]
        purchased_ids = {item.product_id for item in history}
        candidates = [p for p in catalog.products
                      if p.product_id not in purchased_ids and p.stock > 0]

        if not history:
            popularity: Counter = Counter()
            for o in _active(orders or []):
                for item in o.items:
                    popularity[item.product_id] += item.quantity
            candidates.sort(key=lambda p: (-popularity[p.product_id], -p.stock, p.name.casefold()))
            return candidates[:max(0, limit)]

        weights: Counter = Counter()
        spent = Decimal("0.00")
        units = 0
        for item in history:
            weights[item.category] += item.quantity
            spent += item.unit_price * item.quantity
            units += item.quantity
        average_price = spent / units

        candidates.sort(key=lambda p: (
            -weights[p.category],
            abs(p.price - average_price),
            -p.stock,
            p.name.casefold(),
        ))
        return candidates[:max(0, limit)]
