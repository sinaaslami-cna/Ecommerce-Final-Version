"""Additional tests: lifecycle, payment retry, observers, analytics, console."""

import unittest
from decimal import Decimal
from unittest.mock import Mock

from ecommerce.admin_console import StoreConsole
from ecommerce.models import (
    Cart, Customer, Order, OrderStatus, Payment, PaymentMethod, PaymentStatus, Product,
)
from ecommerce.services import (
    AnalyticsService, EventBus, Events, InventoryService, MockPaymentGateway,
    NotificationService, OrderService, PaymentGateway, PaymentService, ProductCatalog,
)
from ecommerce.utils import (
    EmptyCartError, InvalidProductError, PaymentError, ValidationError,
)


def make_order(service=None, qty=2, order_id="O1", price="10.00", stock=10):
    customer = Customer("C1", "Ali", "ali@example.com")
    product = Product("P1", "Pen", price, stock, "office")
    cart = Cart.for_customer(customer)
    cart.add_item(product, qty)
    service = service or OrderService(tax_rate=0)
    order, _ = service.checkout(cart, order_id)
    return service, customer, product, order


def declining_gateway():
    gateway = Mock(spec=PaymentGateway)
    gateway.charge.return_value = {"success": False, "reference": "DECLINED"}
    return gateway


class ExceptionAndStaticTests(unittest.TestCase):
    def test_invalid_product_errors(self):
        for args in (("", "x", "1", 1), ("P", " ", "1", 1), ("P", "x", "-1", 1), ("P", "x", "abc", 1)):
            with self.assertRaises(InvalidProductError):
                Product(*args)

    def test_static_discount_and_tax(self):
        self.assertEqual(OrderService.calculate_discount("200.00", "0.25"), Decimal("50.00"))
        self.assertEqual(OrderService.calculate_tax("150.00", "0.18"), Decimal("27.00"))
        for bad in ("1.5", "-0.1", "abc"):
            with self.assertRaises(ValidationError):
                OrderService.calculate_discount("10.00", bad)

    def test_class_methods(self):
        customer = Customer("C1", "Ali", "ali@example.com")
        cart = Cart.for_customer(customer)
        with self.assertRaises(EmptyCartError):
            Order.from_cart("O1", cart)
        cart.add_item(Product("P1", "Pen", "1.00", 5), 2)
        self.assertEqual(Order.from_cart("O1", cart).total, Decimal("2.00"))

    def test_cart_partial_remove(self):
        customer = Customer("C1", "Ali", "ali@example.com")
        cart = Cart.for_customer(customer)
        cart.add_item(Product("P1", "Pen", "1.00", 9), 5)
        self.assertTrue(cart.remove_item("P1", 2))
        self.assertEqual(cart.items[0].quantity, 3)
        self.assertTrue(cart.remove_item("P1", 10))
        self.assertEqual(cart.items, ())


class OrderLifecycleTests(unittest.TestCase):
    def test_checkout_reduces_stock_and_stores_pricing(self):
        _, _, product, order = make_order()
        self.assertEqual(product.stock, 8)
        self.assertEqual(order.pricing["total"], Decimal("20.00"))

    def test_orders_mapping_is_read_only(self):
        service, *_ = make_order()
        with self.assertRaises(TypeError):
            service.orders["X"] = None

    def test_order_item_keeps_purchase_time_category(self):
        _, _, product, order = make_order()
        self.assertEqual(order.items[0].category, "office")
        self.assertEqual(order.items[0].product_name, "Pen")

    def test_cancel_restores_stock(self):
        service, _, product, order = make_order()
        service.cancel_order(order)
        self.assertEqual(product.stock, 10)
        self.assertEqual(order.status, OrderStatus.CANCELLED)

    def test_cancel_paid_order_refunds_payment(self):
        service, _, product, order = make_order()
        payment = Payment("PAY1", order.total, PaymentMethod.PAYPAL)
        PaymentService().process(order, payment)
        service.update_status(order, OrderStatus.CANCELLED)
        self.assertEqual(payment.status, PaymentStatus.REFUNDED)
        self.assertEqual(product.stock, 10)

    def test_shipped_order_cannot_be_cancelled(self):
        service, _, product, order = make_order()
        PaymentService().process(order, Payment("PAY1", order.total, PaymentMethod.PAYPAL))
        service.ship_order(order)
        with self.assertRaises(ValidationError):
            service.cancel_order(order)
        self.assertEqual(product.stock, 8)

    def test_cannot_mark_paid_without_payment(self):
        service, _, _, order = make_order()
        with self.assertRaises(PaymentError):
            service.update_status(order, OrderStatus.PAID)

    def test_discount_code_is_case_insensitive(self):
        customer = Customer("C1", "Ali", "ali@example.com")
        cart = Cart.for_customer(customer)
        cart.add_item(Product("P1", "Pen", "100.00", 5), 1)
        _, pricing = OrderService(tax_rate=0).checkout(cart, "O1", " save10 ")
        self.assertEqual(pricing["total"], Decimal("90.00"))


class PaymentTests(unittest.TestCase):
    def test_declined_payment_can_be_retried(self):
        _, _, _, order = make_order()
        failed = Payment("PAY1", order.total, PaymentMethod.CREDIT_CARD)
        gateway = declining_gateway()
        self.assertFalse(PaymentService(gateway=gateway).process(order, failed))
        gateway.charge.assert_called_once()
        retry = Payment("PAY2", order.total, PaymentMethod.CREDIT_CARD)
        self.assertTrue(PaymentService(gateway=MockPaymentGateway()).process(order, retry))
        self.assertEqual(order.status, OrderStatus.PAID)
        self.assertEqual([p.status for p in order.payments],
                         [PaymentStatus.FAILED, PaymentStatus.COMPLETED])

    def test_gateway_exception_marks_payment_failed(self):
        _, _, _, order = make_order()
        gateway = Mock(spec=PaymentGateway)
        gateway.charge.side_effect = ConnectionError("timeout")
        payment = Payment("PAY1", order.total, PaymentMethod.PAYPAL)
        with self.assertRaises(PaymentError):
            PaymentService(gateway=gateway).process(order, payment)
        self.assertEqual(payment.status, PaymentStatus.FAILED)
        self.assertEqual(order.status, OrderStatus.CREATED)

    def test_cancelled_order_is_never_charged(self):
        service, _, _, order = make_order()
        service.cancel_order(order)
        gateway = Mock(spec=PaymentGateway)
        with self.assertRaises(PaymentError):
            PaymentService(gateway=gateway).process(
                order, Payment("PAY1", order.total, PaymentMethod.PAYPAL))
        gateway.charge.assert_not_called()

    def test_paid_order_rejects_second_payment(self):
        _, _, _, order = make_order()
        service = PaymentService()
        service.process(order, Payment("PAY1", order.total, PaymentMethod.PAYPAL))
        with self.assertRaises(PaymentError):
            service.process(order, Payment("PAY2", order.total, PaymentMethod.PAYPAL))

    def test_refund_requires_completed_payment(self):
        with self.assertRaises(PaymentError):
            Payment("PAY1", "5.00", PaymentMethod.PAYPAL).mark_refunded()


class ObserverTests(unittest.TestCase):
    def test_duplicate_subscribe_and_unsubscribe(self):
        bus, listener = EventBus(), Mock()
        bus.subscribe("x", listener)
        bus.subscribe("x", listener)  # duplicate is ignored
        bus.publish("x", {"a": 1})
        listener.assert_called_once_with({"a": 1})
        bus.unsubscribe("x", listener)
        bus.publish("x", {})
        listener.assert_called_once()

    def test_faulty_observer_does_not_break_checkout(self):
        bus = EventBus()
        bus.subscribe(Events.ORDER_CREATED, Mock(side_effect=RuntimeError("boom")))
        good = Mock()
        bus.subscribe(Events.ORDER_CREATED, good)
        with self.assertLogs("ecommerce.services.events", level="ERROR"):
            service, _, product, order = make_order(OrderService(event_bus=bus, tax_rate=0))
        good.assert_called_once()
        self.assertEqual(product.stock, 8)
        self.assertIn(order.order_id, service.orders)

    def test_notification_service_full_flow(self):
        bus = EventBus()
        sender = Mock()
        notifications = NotificationService(bus, sender=sender)
        service, _, _, order = make_order(OrderService(event_bus=bus, tax_rate=0))
        PaymentService(event_bus=bus).process(
            order, Payment("PAY1", order.total, PaymentMethod.PAYPAL))
        service.ship_order(order)
        service.complete_order(order)
        events = [m["event"] for m in notifications.messages]
        self.assertIn(Events.ORDER_CREATED, events)
        self.assertIn(Events.PAYMENT_COMPLETED, events)
        self.assertIn(Events.ORDER_COMPLETED, events)
        self.assertEqual(notifications.messages[0]["to"], "ali@example.com")
        self.assertEqual(sender.call_count, len(notifications.messages))

    def test_payment_failed_event(self):
        bus, listener = EventBus(), Mock()
        bus.subscribe(Events.PAYMENT_FAILED, listener)
        _, _, _, order = make_order()
        PaymentService(gateway=declining_gateway(), event_bus=bus).process(
            order, Payment("PAY1", order.total, PaymentMethod.PAYPAL))
        listener.assert_called_once()
        self.assertEqual(listener.call_args[0][0]["order_id"], "O1")


class CatalogAndInventoryTests(unittest.TestCase):
    def setUp(self):
        self.catalog = ProductCatalog([
            Product("P1", "Laptop", "1000.00", 4, "electronics"),
            Product("P2", "Pen", "2.00", 0, "office"),
            Product("P3", "Mouse", "20.00", 30, "electronics"),
        ])

    def test_duplicate_and_wrong_type(self):
        with self.assertRaises(InvalidProductError):
            self.catalog.add_product(Product("P1", "Dup", "1.00", 1))
        with self.assertRaises(InvalidProductError):
            self.catalog.add_product("not a product")

    def test_search_filters(self):
        names = lambda found: [p.name for p in found]
        self.assertEqual(names(self.catalog.search(min_price="10", max_price=100)), ["Mouse"])
        self.assertEqual(names(self.catalog.search(in_stock=True)), ["Laptop", "Mouse"])
        self.assertEqual(names(self.catalog.search(min_stock=10)), ["Mouse"])
        self.assertEqual(names(self.catalog.search(max_stock=4)), ["Laptop", "Pen"])
        with self.assertRaises(ValidationError):
            self.catalog.search(min_price=50, max_price=10)

    def test_sort_options(self):
        self.assertEqual([p.name for p in self.catalog.sort("price", descending=True)],
                         ["Laptop", "Mouse", "Pen"])
        with self.assertRaises(ValidationError):
            self.catalog.sort("color")

    def test_restock_and_missing_product(self):
        self.assertEqual(self.catalog.restock("P2", 5).stock, 5)
        with self.assertRaises(InvalidProductError):
            self.catalog.restock("NOPE", 1)
        self.assertIsNone(self.catalog.remove_product("NOPE"))
        self.assertEqual(len(self.catalog), 3)

    def test_inventory_priority_and_apply(self):
        inventory = InventoryService(5, 20)
        report = inventory.create_reorder_report(self.catalog.products)
        self.assertEqual([r["product_id"] for r in report], ["P2", "P1"])  # most urgent first
        self.assertEqual(report[0]["priority"], "critical")
        inventory.apply_reorder(self.catalog.products)
        self.assertEqual(self.catalog.get_product("P2").stock, 20)
        self.assertEqual(inventory.create_reorder_report(self.catalog.products), [])

    def test_inventory_validation(self):
        for args in ((-1, 5), (5, 0), (True, 5), ("5", 5)):
            with self.assertRaises(ValidationError):
                InventoryService(*args)


class AnalyticsTests(unittest.TestCase):
    def test_cancelled_orders_are_excluded(self):
        service, _, _, order = make_order()
        service.cancel_order(order)
        stats = AnalyticsService().sales_statistics(service.orders.values())
        self.assertEqual(stats["total_orders"], 0)
        self.assertEqual(stats["cancelled_orders"], 1)
        self.assertEqual(stats["most_purchased_products"], [])

    def test_revenue_counts_only_completed_payments(self):
        service, _, _, order = make_order()
        stats = AnalyticsService().sales_statistics(service.orders.values())
        self.assertEqual(stats["total_revenue"], Decimal("0.00"))
        PaymentService().process(order, Payment("PAY1", order.total, PaymentMethod.PAYPAL))
        stats = AnalyticsService().sales_statistics(service.orders.values())
        self.assertEqual(stats["total_revenue"], Decimal("20.00"))
        self.assertEqual(sum(stats["daily_income"].values()), Decimal("20.00"))
        self.assertEqual(stats["most_purchased_products"], [("Pen", 2)])

    def test_customer_behavior_with_multiple_orders(self):
        service, customer, product, _ = make_order(qty=2)  # 20.00
        cart = Cart.for_customer(customer)
        cart.add_item(product, 4)  # 40.00
        service.checkout(cart, "O2")
        stats = AnalyticsService().customer_behavior(customer)
        self.assertEqual(stats["order_count"], 2)
        self.assertEqual(stats["average_order_size"], Decimal("3.00"))   # items per order
        self.assertEqual(stats["average_order_value"], Decimal("30.00"))
        self.assertIsNotNone(stats["purchase_frequency_days"])
        self.assertEqual(stats["favorite_category"], "office")

    def test_customer_without_orders(self):
        stats = AnalyticsService().customer_behavior(Customer("C9", "New", "new@example.com"))
        self.assertEqual(stats["order_count"], 0)
        self.assertIsNone(stats["favorite_category"])

    def test_recommendations_rank_by_category_then_price(self):
        _, customer, _, _ = make_order(price="25.00")  # bought office, avg price 25
        catalog = ProductCatalog([
            Product("A", "Stapler", "27.00", 5, "office"),
            Product("B", "Desk", "300.00", 5, "office"),
            Product("C", "Cheap toy", "25.00", 5, "toys"),
            Product("D", "Sold out", "25.00", 0, "office"),
            Product("P1", "Pen", "25.00", 5, "office"),  # already purchased
        ])
        recs = AnalyticsService().recommend_products(customer, catalog, 3)
        self.assertEqual([p.name for p in recs], ["Stapler", "Desk", "Cheap toy"])

    def test_recommendations_without_history_use_popularity(self):
        service, _, _, order = make_order()
        newcomer = Customer("C2", "New", "new@example.com")
        catalog = ProductCatalog([Product("P1", "Pen", "10.00", 5), Product("P2", "Cup", "3.00", 50)])
        recs = AnalyticsService().recommend_products(newcomer, catalog, 1, service.orders.values())
        self.assertEqual([p.name for p in recs], ["Pen"])
        self.assertEqual(AnalyticsService().recommend_products(newcomer, catalog, 0), [])


class ConsoleTests(unittest.TestCase):
    def run_console(self, *answers, configure=None):
        script, output = iter(answers), []
        console = StoreConsole(input_fn=lambda prompt: next(script), output_fn=output.append)
        if configure:
            configure(console)
        console.run()
        return console, "\n".join(map(str, output))

    def test_exit_and_invalid_option(self):
        _, text = self.run_console("99", "0")
        self.assertIn("Invalid option.", text)
        self.assertIn("Goodbye.", text)

    def test_end_of_input_exits_cleanly(self):
        def eof(prompt):
            raise EOFError
        StoreConsole(input_fn=eof, output_fn=lambda *a: None).run()  # must not raise

    def test_add_search_and_remove_product(self):
        console, text = self.run_console(
            "3", "P900", "Monitor", "199.99", "7", "electronics",
            "2", "monitor", "", "", "4", "P900", "0")
        self.assertIn("Added Monitor.", text)
        self.assertIn("P900 | Monitor", text)
        self.assertIn("Removed Monitor.", text)
        self.assertNotIn("P900", console.catalog)

    def test_full_order_flow_with_notifications(self):
        console, text = self.run_console(
            "6", "", "P100", "2", "", "SAVE10", "1",   # create order and pay
            "7", "O1", "7", "O1",                      # ship, then complete
            "8", "0")
        order = console.orders.get_order("O1")
        self.assertEqual(order.status, OrderStatus.COMPLETED)
        self.assertEqual(console.catalog.get_product("P100").stock, 10)
        self.assertIn("[NOTIFY -> demo@example.com]", text)
        self.assertIn("paid_orders: 1", text)

    def test_declined_payment_can_be_retried_in_console(self):
        def decline_once(console):
            console.payments.gateway = Mock(spec=PaymentGateway)
            console.payments.gateway.charge.side_effect = [
                {"success": False}, {"success": True}]
        console, text = self.run_console(
            "6", "", "P100", "1", "", "", "1", "y", "1", "0", configure=decline_once)
        order = console.orders.get_order("O1")
        self.assertIn("Payment FAILED.", text)
        self.assertEqual(order.status, OrderStatus.PAID)
        self.assertEqual(len(order.payments), 2)

    def test_errors_are_reported_not_raised(self):
        _, text = self.run_console(
            "5", "P100", "abc",                  # not a number
            "6", "C404", "Bob", "bad-email",     # invalid new customer
            "6", "", "P100", "999", "", "",      # too much -> item rejected, empty cart
            "0")
        self.assertIn("is not a whole number", text)
        self.assertIn("valid email", text)
        self.assertIn("Could not add item", text)
        self.assertIn("Cannot checkout an empty cart", text)

    def test_inventory_report_and_reorder(self):
        console, text = self.run_console("10", "y", "0")
        self.assertIn("P101 Mouse", text)
        self.assertEqual(console.catalog.get_product("P101").stock, 23)

    def test_new_customer_analytics(self):
        console, text = self.run_console("9", "C200", "Sara", "sara@example.com", "0")
        self.assertIn("C200", console.customers)
        self.assertIn("order_count: 0", text)


if __name__ == "__main__":
    unittest.main()
