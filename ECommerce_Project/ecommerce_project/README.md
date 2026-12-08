# Final Assignment  — E-Commerce Order Management System

A modular object-oriented platform that manages e-commerce data, optimises order processing and analyses sales. Pure Python 3.10+, no third-party packages.

## Requirement → implementation map

### Stage 1 — Architecture design
| Requirement | Where |
|---|---|
| Model classes: Product, Customer, Order, Cart, Payment | `ecommerce/models/` |
| Composition (Order owns multiple product items) | `Order` → `OrderItem`, `Cart` → `CartItem` |
| Modular structure `models/`, `services/`, `utils/` | the three packages (+ `tests/`) |

### Stage 2 — Basic implementation
| Requirement | Where |
|---|---|
| Class methods for creating orders and adding/removing items | `Order.from_cart`, `Cart.for_customer`, `Cart.add_item`, `Cart.remove_item`, `OrderService.checkout` |
| Static methods for tax / discount | `OrderService.calculate_tax`, `calculate_discount`, `calculate_total` |
| Validation and exceptions | `InvalidProductError`, `EmptyCartError` (+ `InsufficientStockError`, `PaymentError`, `ValidationError`) in `utils/exceptions.py` |
| Core operations: products, orders, payments | `ProductCatalog`, `OrderService`, `PaymentService` |
| **Algorithm:** order total with discount rules and tax | `OrderService.calculate_total` |
| **Algorithm:** search and sorting (name, price, stock) | `ProductCatalog.search`, `ProductCatalog.sort` |
| **Algorithm:** basic sales statistics (daily income, most purchased) | `AnalyticsService.sales_statistics` |

### Stage 3 — Advanced application
| Requirement | Where |
|---|---|
| Observer / Event pattern, notification on order completion | `EventBus` (subject), `NotificationService` (observer) in `services/` |
| Test coverage for all modules, mocked payment service | `tests/` — 85 tests; payment gateway replaced with `unittest.mock` |
| Immutability of product objects | see "Immutability" below |
| Trade / store management UI | `admin_console.py` (terminal menu) |
| **Algorithm:** recommendation (top 3 similar products) | `AnalyticsService.recommend_products` |
| **Algorithm:** inventory optimisation (reorder below threshold) | `InventoryService` |
| **Algorithm:** customer behaviour analytics (average order size, frequency, favourite category) | `AnalyticsService.customer_behavior` |

## Immutability
- `Product`: id, name, price and category have no setters (read-only properties). Stock is the only changing state and is modified solely through the validated methods `reduce_stock` / `increase_stock`.
- `OrderItem` and `CartItem` are frozen dataclasses. An `OrderItem` is a snapshot of name, category and unit price at purchase time, so later changes never alter past orders.
- Collections (`Cart.items`, `Order.items`, `Customer.orders`) are returned as tuples.

## Project structure
```text
ecommerce_stage1_improved/
├── README.md
├── docs/architecture.md        diagrams and algorithm descriptions
└── ecommerce/
    ├── main.py                 end-to-end demo
    ├── admin_console.py        store management UI
    ├── models/                 product, customer, cart, order, payment
    ├── services/               catalog, order_service, payment_service,
    │                           events, notifications, analytics, inventory
    ├── utils/                  exceptions, money
    └── tests/
```

## How to run
Open a terminal in the folder that contains `README.md`:
```bash
python -m ecommerce.main                           # demonstration
python -m ecommerce.admin_console                  # store management menu
python -m unittest discover -s ecommerce/tests -v  # all tests
```
(On Windows use `py` if `python` is not recognised.)

## Notes
- Money uses `Decimal` (rounded half-up to 2 places), never `float`.
- Checkout validates everything first and reduces stock last. Demo discount codes: `SAVE10`, `SAVE20`; default tax 18%.
- A declined payment keeps the order unpaid and can be retried; a cancelled order is never charged; cancelling returns items to stock.
- `MockPaymentGateway` is a local simulation; a real provider only needs to implement `PaymentGateway.charge(amount, method)`.
- A failing observer is logged and cannot break checkout or payment.
