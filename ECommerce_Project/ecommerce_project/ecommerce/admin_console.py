"""Terminal user interface for store (trade) management.

Input and output are injectable, so the console can be tested without a
keyboard or screen.
"""

from typing import Callable, Dict, Tuple

from .models import Cart, Customer, OrderStatus, Payment, PaymentMethod, Product
from .services import (
    AnalyticsService,
    EventBus,
    InventoryService,
    NotificationService,
    OrderService,
    PaymentService,
    ProductCatalog,
)
from .utils import ECommerceError

MENU = """
=== STORE MANAGEMENT ===
 1. List products (sorted)       6. Create order (and pay)
 2. Search products              7. Orders: list / ship / complete
 3. Add product                  8. Sales statistics
 4. Remove product               9. Customer analytics & recommendations
 5. Restock product             10. Low-stock report / reorder
 0. Exit
"""


class StoreConsole:
    def __init__(self, input_fn: Callable[[str], str] = input,
                 output_fn: Callable[..., None] = print) -> None:
        self._input = input_fn
        self._out = output_fn
        self.events = EventBus()
        # Observer: notifications are printed as soon as events happen.
        self.notifications = NotificationService(
            self.events, sender=lambda m: self._out(f"  [NOTIFY -> {m['to']}] {m['message']}"))
        self.catalog = ProductCatalog([
            Product("P100", "Keyboard", "45.00", 12, "electronics"),
            Product("P101", "Mouse", "20.00", 3, "electronics"),
            Product("P102", "Notebook", "5.00", 50, "stationery"),
        ])
        self.orders = OrderService(self.events)
        self.payments = PaymentService(event_bus=self.events)
        self.analytics = AnalyticsService()
        self.inventory = InventoryService()
        self.customers: Dict[str, Customer] = {
            "C100": Customer("C100", "Demo Customer", "demo@example.com")}
        self._actions: Dict[str, Callable[[], None]] = {
            "1": self.list_products, "2": self.search_products, "3": self.add_product,
            "4": self.remove_product, "5": self.restock_product, "6": self.create_order,
            "7": self.manage_orders, "8": self.sales_statistics,
            "9": self.customer_analytics, "10": self.inventory_report,
        }

    # ------------------------------------------------------------------ helpers
    def _ask(self, prompt: str) -> str:
        return self._input(prompt).strip()

    def _ask_int(self, prompt: str) -> int:
        text = self._ask(prompt)
        try:
            return int(text)
        except ValueError:
            raise ECommerceError(f"'{text}' is not a whole number.") from None

    def _print_product(self, p: Product) -> None:
        self._out(f"  {p.product_id} | {p.name} | {p.category} | ${p.price} | stock={p.stock}")

    def _customer(self) -> Customer:
        """Find a customer by ID; an unknown ID registers a new customer."""
        cid = self._ask("Customer ID [C100]: ") or "C100"
        if cid not in self.customers:
            self.customers[cid] = Customer(cid, self._ask("New customer name: "),
                                           self._ask("Email: "))
        return self.customers[cid]

    # ----------------------------------------------------------------- products
    def list_products(self) -> None:
        for p in self.catalog.sort(self._ask("Sort by name/price/stock [name]: ") or "name"):
            self._print_product(p)

    def search_products(self) -> None:
        found = self.catalog.search(
            name=self._ask("Name contains (blank = any): ") or None,
            min_price=self._ask("Min price (blank = any): ") or None,
            max_price=self._ask("Max price (blank = any): ") or None,
        )
        for p in found:
            self._print_product(p)
        if not found:
            self._out("  No products match.")

    def add_product(self) -> None:
        product = Product(self._ask("ID: "), self._ask("Name: "), self._ask("Price: "),
                          self._ask_int("Stock: "), self._ask("Category [general]: ") or "general")
        self.catalog.add_product(product)
        self._out(f"  Added {product.name}.")

    def remove_product(self) -> None:
        removed = self.catalog.remove_product(self._ask("Product ID: "))
        self._out(f"  Removed {removed.name}." if removed else "  Product not found.")

    def restock_product(self) -> None:
        product = self.catalog.restock(self._ask("Product ID: "), self._ask_int("Quantity: "))
        self._out(f"  {product.name} stock is now {product.stock}.")

    # ------------------------------------------------------------------- orders
    def create_order(self) -> None:
        cart = Cart.for_customer(self._customer())
        for p in self.catalog.products:
            self._print_product(p)
        while True:
            product_id = self._ask("Product ID to add (blank = finish): ")
            if not product_id:
                break
            try:
                cart.add_item(self.catalog.require_product(product_id), self._ask_int("Quantity: "))
            except ECommerceError as exc:  # keep the cart and let the user continue
                self._out(f"  Could not add item: {exc}")
        order_id = f"O{len(self.orders.orders) + 1}"
        order, pricing = self.orders.checkout(cart, order_id, self._ask("Discount code (blank = none): "))
        self._out(f"  Pricing: subtotal {pricing['subtotal']}, discount {pricing['discount']}, "
                  f"tax {pricing['tax']}, total {pricing['total']}")
        self._pay(order)

    def _pay(self, order) -> None:
        methods = {str(i): m for i, m in enumerate(PaymentMethod, 1)}
        label = ", ".join(f"{i}={m.value}" for i, m in methods.items())
        while True:
            method = methods.get(self._ask(f"Payment method ({label}) [1]: ") or "1")
            if method is None:
                raise ECommerceError("Unknown payment method.")
            payment = Payment(f"PAY-{order.order_id}-{len(order.payments) + 1}", order.total, method)
            if self.payments.process(order, payment):
                self._out(f"  Payment succeeded; order is {order.status.value}.")
                return
            self._out("  Payment FAILED.")
            if self._ask("Retry payment? (y/n) [n]: ").lower() != "y":
                return

    def manage_orders(self) -> None:
        for o in self.orders.orders.values():
            self._out(f"  {o}")
        if not self.orders.orders:
            self._out("  No orders yet.")
            return
        order = self.orders.get_order(self._ask("Order ID to ship/complete (blank = back): "))
        if order is None:
            return
        step = {OrderStatus.PAID: OrderStatus.SHIPPED, OrderStatus.SHIPPED: OrderStatus.COMPLETED}
        if order.status not in step:
            raise ECommerceError(f"Order is {order.status.value}; nothing to advance.")
        self.orders.update_status(order, step[order.status])
        self._out(f"  Order is now {order.status.value}.")

    # ---------------------------------------------------------------- analytics
    def sales_statistics(self) -> None:
        for key, value in self.analytics.sales_statistics(self.orders.orders.values()).items():
            self._out(f"  {key}: {value}")

    def customer_analytics(self) -> None:
        customer = self._customer()
        for key, value in self.analytics.customer_behavior(customer).items():
            self._out(f"  {key}: {value}")
        recs = self.analytics.recommend_products(customer, self.catalog, 3, self.orders.orders.values())
        self._out("  Recommended: " + (", ".join(p.name for p in recs) or "none"))

    def inventory_report(self) -> None:
        report = self.inventory.create_reorder_report(self.catalog.products)
        for row in report:
            self._out(f"  {row['product_id']} {row['product_name']}: stock {row['current_stock']} "
                      f"({row['priority']}) -> reorder {row['suggested_reorder_quantity']}")
        if not report:
            self._out("  All products are sufficiently stocked.")
        elif self._ask("Apply reorder now? (y/n) [n]: ").lower() == "y":
            self.inventory.apply_reorder(self.catalog.products)
            self._out("  Stock updated.")

    # --------------------------------------------------------------------- loop
    def run(self) -> None:
        while True:
            self._out(MENU)
            try:
                choice = self._ask("Select: ")
                if choice == "0":
                    self._out("Goodbye.")
                    break
                action = self._actions.get(choice)
                if action is None:
                    self._out("Invalid option.")
                    continue
                action()
            except ECommerceError as exc:
                self._out(f"  Error: {exc}")
            except EOFError:
                break


def run() -> None:
    StoreConsole().run()


if __name__ == "__main__":
    run()
