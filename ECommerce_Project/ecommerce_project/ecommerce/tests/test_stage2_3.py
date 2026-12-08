"""Tests for Stage 2 business logic and Stage 3 advanced features."""
import unittest
from decimal import Decimal
from ecommerce.models import Cart, Customer, OrderStatus, Payment, PaymentMethod, PaymentStatus, Product
from ecommerce.services import (
    AnalyticsService, EventBus, InventoryService, OrderService,
    PaymentService, ProductCatalog,
)
from ecommerce.utils import ValidationError, EmptyCartError, InsufficientStockError

class Stage2Tests(unittest.TestCase):
    def setUp(self):
        self.customer = Customer("C1", "Sara", "sara@example.com")
        self.product = Product("P1", "Book", "100.00", 10, "books")
        self.cart = Cart(self.customer)
        self.cart.add_item(self.product, 2)

    def test_discount_and_tax_calculation(self):
        result = OrderService.calculate_total(
            [type("Line", (), {"subtotal": Decimal("100.00")})()],
            Decimal("0.10"), Decimal("0.20")
        )
        self.assertEqual(result["subtotal"], Decimal("100.00"))
        self.assertEqual(result["discount"], Decimal("10.00"))
        self.assertEqual(result["tax"], Decimal("18.00"))
        self.assertEqual(result["total"], Decimal("108.00"))

    def test_checkout_reduces_stock_and_clears_cart(self):
        service = OrderService(tax_rate=Decimal("0.00"))
        order, pricing = service.checkout(self.cart, "O1")
        self.assertEqual(self.product.stock, 8)
        self.assertEqual(order.total, Decimal("200.00"))
        self.assertEqual(pricing["total"], Decimal("200.00"))
        self.assertEqual(self.cart.items, ())

    def test_invalid_discount_is_rejected(self):
        with self.assertRaises(ValidationError):
            OrderService().checkout(self.cart, "O2", "UNKNOWN")

    def test_empty_cart_is_rejected(self):
        with self.assertRaises(EmptyCartError):
            OrderService().checkout(Cart(self.customer), "O3")

    def test_catalog_search_and_sort(self):
        catalog = ProductCatalog([self.product, Product("P2", "Pen", "2.00", 5, "stationery")])
        self.assertEqual([p.name for p in catalog.search(name="boo")], ["Book"])
        self.assertEqual(catalog.sort("price")[0].name, "Pen")

    def test_mock_gateway_failure_marks_payment_failed(self):
        class DecliningGateway:
            def charge(self, amount, method):
                return {"success": False, "reference": "DECLINED"}
        order, _ = OrderService(tax_rate=0).checkout(self.cart, "O5")
        payment = Payment("PAY-DECLINED", order.total, PaymentMethod.CREDIT_CARD)
        result = PaymentService(gateway=DecliningGateway()).process(order, payment)
        self.assertFalse(result)
        self.assertEqual(payment.status, PaymentStatus.FAILED)
        self.assertEqual(order.status, OrderStatus.CREATED)

    def test_duplicate_order_id_is_rejected(self):
        service = OrderService(tax_rate=0)
        service.checkout(self.cart, "O6")
        another_cart = Cart(self.customer)
        another_cart.add_item(self.product, 1)
        with self.assertRaises(ValidationError):
            service.checkout(another_cart, "O6")

    def test_payment_workflow_updates_order(self):
        order, _ = OrderService(tax_rate=0).checkout(self.cart, "O4")
        payment = Payment("PAY1", order.total, PaymentMethod.CREDIT_CARD)
        self.assertTrue(PaymentService().process(order, payment))
        self.assertEqual(order.status, OrderStatus.PAID)

class Stage3Tests(unittest.TestCase):
    def test_observer_receives_event(self):
        bus = EventBus()
        received = []
        bus.subscribe("order.completed", received.append)
        bus.publish("order.completed", {"order_id": "O1"})
        self.assertEqual(received, [{"order_id": "O1"}])

    def test_inventory_reorder_threshold(self):
        low = Product("P1", "Low", "1.00", 2)
        healthy = Product("P2", "Healthy", "1.00", 20)
        report = InventoryService(5, 15).create_reorder_report([low, healthy])
        self.assertEqual(len(report), 1)
        self.assertEqual(report[0]["suggested_reorder_quantity"], 15)

    def test_customer_analytics_and_recommendations(self):
        customer = Customer("C1", "Ali", "ali@example.com")
        bought = Product("P1", "Book", "10.00", 10, "books")
        suggested = Product("P2", "Novel", "12.00", 8, "books")
        cart = Cart(customer)
        cart.add_item(bought)
        order, _ = OrderService(tax_rate=0).checkout(cart, "O1")
        stats = AnalyticsService().customer_behavior(customer)
        self.assertEqual(stats["order_count"], 1)
        self.assertEqual(stats["favorite_category"], "books")
        recs = AnalyticsService().recommend_products(
            customer, ProductCatalog([bought, suggested]), 3
        )
        self.assertEqual([p.name for p in recs], ["Novel"])

if __name__ == "__main__":
    unittest.main()
