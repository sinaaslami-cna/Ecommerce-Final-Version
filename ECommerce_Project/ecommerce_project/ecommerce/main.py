"""Runnable demonstration covering Stage 1, Stage 2 and Stage 3 features."""

from .models import Cart, Customer, OrderStatus, Payment, PaymentMethod, Product
from .services import (
    AnalyticsService, EventBus, InventoryService, NotificationService,
    OrderService, PaymentService, ProductCatalog,
)


def main() -> None:
    bus = EventBus()
    NotificationService(bus, sender=lambda m: print(f"[Observer] to {m['to']}: {m['message']}"))

    catalog = ProductCatalog([
        Product("P1", "Laptop", "1200.00", 10, "electronics"),
        Product("P2", "Mouse", "25.00", 100, "electronics"),
        Product("P3", "Keyboard", "45.00", 3, "electronics"),
        Product("P4", "Notebook", "5.00", 50, "stationery"),
    ])
    customer = Customer("C1", "Ali", "ali@example.com")
    cart = Cart.for_customer(customer)
    cart.add_item(catalog.get_product("P2"), 2)

    orders = OrderService(event_bus=bus)
    payments = PaymentService(event_bus=bus)
    order, pricing = orders.checkout(cart, "O1", discount_code="SAVE10")
    print("\n=== E-COMMERCE ORDER MANAGEMENT ===")
    print("Pricing:", pricing)

    payments.process(order, Payment("PAY1", order.total, PaymentMethod.CREDIT_CARD))
    orders.ship_order(order)
    orders.complete_order(order)

    analytics = AnalyticsService()
    print("\nSales statistics:", analytics.sales_statistics([order]))
    print("Customer analytics:", analytics.customer_behavior(customer))
    print("Recommendations:", [p.name for p in analytics.recommend_products(customer, catalog, 3)])
    print("Reorder report:", InventoryService(5, 20).create_reorder_report(catalog.products))
    print("Search 'mouse':", catalog.search(name="mouse"))
    print("Sorted by price:", [p.name for p in catalog.sort(by="price")])
    assert order.status is OrderStatus.COMPLETED


if __name__ == "__main__":
    main()
