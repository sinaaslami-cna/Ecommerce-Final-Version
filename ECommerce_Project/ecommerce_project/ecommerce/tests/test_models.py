"""Unit tests for the Stage 1 domain models."""

import unittest
from dataclasses import FrozenInstanceError
from decimal import Decimal

from ecommerce.models import (
    Cart,
    CartItem,
    Customer,
    Order,
    OrderItem,
    OrderStatus,
    Payment,
    PaymentMethod,
    PaymentStatus,
    Product,
)
from ecommerce.utils import (
    ECommerceError,
    EmptyCartError,
    InsufficientStockError,
    PaymentError,
    ValidationError,
    to_money,
)


class MoneyTests(unittest.TestCase):
    def test_rounding_is_half_up(self):
        self.assertEqual(to_money("0.125"), Decimal("0.13"))
        self.assertEqual(to_money("24.985"), Decimal("24.99"))

    def test_decimal_avoids_float_errors(self):
        self.assertEqual(to_money(0.1) + to_money(0.2), Decimal("0.30"))

    def test_invalid_values_are_rejected(self):
        for bad in ("abc", None, "NaN", "Infinity", "-1"):
            with self.assertRaises(ValidationError):
                to_money(bad)


class ExceptionTests(unittest.TestCase):
    def test_hierarchy(self):
        for exc in (ValidationError, EmptyCartError, InsufficientStockError, PaymentError):
            self.assertTrue(issubclass(exc, ECommerceError))
        self.assertTrue(issubclass(ValidationError, ValueError))


class ProductTests(unittest.TestCase):
    def test_product_stores_money_as_decimal(self):
        product = Product("P1", "Book", "19.99", 5)
        self.assertEqual(product.price, Decimal("19.99"))

    def test_negative_price_is_rejected(self):
        with self.assertRaises(ValidationError):
            Product("P1", "Book", "-1.00", 5)

    def test_negative_stock_is_rejected(self):
        with self.assertRaises(ValidationError):
            Product("P1", "Book", "10.00", -1)

    def test_empty_name_and_boolean_stock_are_rejected(self):
        with self.assertRaises(ValidationError):
            Product("P1", "  ", "10.00", 1)
        with self.assertRaises(ValidationError):
            Product("P1", "Book", "10.00", True)

    def test_properties_are_read_only(self):
        product = Product("P1", "Book", "10.00", 1)
        with self.assertRaises(AttributeError):
            product.price = 1

    def test_equality_is_based_on_id(self):
        a = Product("P1", "Book", "10.00", 1)
        b = Product("P1", "Other", "99.00", 7)
        self.assertEqual(a, b)
        self.assertEqual(len({a, b}), 1)
        self.assertNotEqual(a, Product("P2", "Book", "10.00", 1))


class CustomerTests(unittest.TestCase):
    def test_valid_customer_is_trimmed(self):
        customer = Customer(" C1 ", " Ali ", "ali@example.com")
        self.assertEqual(customer.customer_id, "C1")
        self.assertEqual(customer.name, "Ali")

    def test_invalid_emails_are_rejected(self):
        for bad in ("", "plain", "@b.com", "a@@b.com", "a b@c.com", "a@.com", "a@b"):
            with self.subTest(email=bad):
                with self.assertRaises(ValidationError):
                    Customer("C1", "Ali", bad)

    def test_empty_name_is_rejected(self):
        with self.assertRaises(ValidationError):
            Customer("C1", "", "ali@example.com")

    def test_cannot_add_order_of_another_customer(self):
        ali = Customer("C1", "Ali", "ali@example.com")
        sara = Customer("C2", "Sara", "sara@example.com")
        order = Order("O1", ali, [OrderItem(Product("P1", "Pen", "1.00", 5), 1)])
        with self.assertRaises(ValidationError):
            sara.add_order(order)

    def test_orders_view_is_immutable(self):
        customer = Customer("C1", "Ali", "ali@example.com")
        self.assertIsInstance(customer.orders, tuple)


class CartTests(unittest.TestCase):
    def setUp(self):
        self.customer = Customer("C1", "Sara", "sara@example.com")
        self.product = Product("P1", "Notebook", "2.50", 10)
        self.cart = Cart(self.customer)

    def test_cart_total_and_quantity(self):
        self.cart.add_item(self.product, 2)
        self.cart.add_item(self.product, 3)
        self.assertEqual(self.cart.total, Decimal("12.50"))
        self.assertEqual(self.cart.items[0].quantity, 5)

    def test_cart_rejects_quantity_above_stock(self):
        with self.assertRaises(InsufficientStockError):
            self.cart.add_item(self.product, 11)

    def test_cart_rejects_accumulated_quantity_above_stock(self):
        self.cart.add_item(self.product, 8)
        with self.assertRaises(InsufficientStockError):
            self.cart.add_item(self.product, 3)

    def test_invalid_quantities_are_rejected(self):
        for bad in (0, -1, True, 1.5):
            with self.subTest(quantity=bad):
                with self.assertRaises(ValidationError):
                    self.cart.add_item(self.product, bad)

    def test_remove_item(self):
        self.cart.add_item(self.product)
        self.assertTrue(self.cart.remove_item("P1"))
        self.assertEqual(self.cart.total, Decimal("0.00"))

    def test_remove_missing_item_returns_false(self):
        self.assertFalse(self.cart.remove_item("NOPE"))

    def test_clear(self):
        self.cart.add_item(self.product)
        self.cart.clear()
        self.assertEqual(self.cart.items, ())

    def test_cart_item_is_immutable(self):
        item = CartItem(self.product, 1)
        with self.assertRaises(FrozenInstanceError):
            item.quantity = 5

    def test_cart_requires_customer(self):
        with self.assertRaises(ValidationError):
            Cart("not a customer")


class OrderAndPaymentTests(unittest.TestCase):
    def setUp(self):
        self.customer = Customer("C2", "Ali", "ali@example.com")
        self.product = Product("P2", "Pen", "1.20", 20)
        self.items = [OrderItem(self.product, 3)]

    def test_order_total_and_customer_history(self):
        order = Order("O1", self.customer, self.items)
        self.assertEqual(order.total, Decimal("3.60"))
        self.assertEqual(self.customer.orders, (order,))
        self.assertEqual(order.status, OrderStatus.CREATED)

    def test_order_item_is_immutable_snapshot(self):
        item = OrderItem(self.product, 2)
        self.assertEqual(item.unit_price, Decimal("1.20"))
        self.assertEqual(item.product_name, "Pen")
        with self.assertRaises(FrozenInstanceError):
            item.quantity = 5

    def test_empty_order_is_rejected(self):
        with self.assertRaises(EmptyCartError):
            Order("O2", self.customer, [])

    def test_order_rejects_non_order_items(self):
        with self.assertRaises(ValidationError):
            Order("O2", self.customer, ["pen"])

    def test_payment_must_match_order_total(self):
        order = Order("O3", self.customer, self.items)
        payment = Payment("PAY1", "3.00", PaymentMethod.CREDIT_CARD)
        with self.assertRaises(PaymentError):
            order.attach_payment(payment)

    def test_payment_is_linked_and_can_be_completed(self):
        order = Order("O4", self.customer, self.items)
        payment = Payment("PAY2", order.total, PaymentMethod.PAYPAL)
        order.attach_payment(payment)
        self.assertIs(order.payment, payment)
        self.assertEqual(payment.order_id, "O4")
        payment.mark_completed()
        self.assertEqual(payment.status, PaymentStatus.COMPLETED)

    def test_order_accepts_only_one_payment(self):
        order = Order("O5", self.customer, self.items)
        first = Payment("PAY3", order.total, PaymentMethod.PAYPAL)
        second = Payment("PAY4", order.total, PaymentMethod.CREDIT_CARD)
        order.attach_payment(first)
        with self.assertRaises(PaymentError):
            order.attach_payment(second)

    def test_payment_failed_and_state_rules(self):
        payment = Payment("PAY5", "10.00", PaymentMethod.PAYPAL)
        payment.mark_failed()
        self.assertEqual(payment.status, PaymentStatus.FAILED)
        with self.assertRaises(PaymentError):
            payment.mark_completed()

    def test_payment_validation(self):
        with self.assertRaises(ValidationError):
            Payment("PAY6", "0.00", PaymentMethod.PAYPAL)
        with self.assertRaises(ValidationError):
            Payment("PAY7", "5.00", "credit_card")


if __name__ == "__main__":
    unittest.main()
