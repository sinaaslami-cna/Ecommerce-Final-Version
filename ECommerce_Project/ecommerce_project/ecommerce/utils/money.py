"""Money-related helpers."""

from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

from .exceptions import ValidationError

CENT = Decimal("0.01")


def to_money(value, field_name: str = "amount") -> Decimal:
    """Convert a numeric value to a non-negative Decimal with 2 places.

    Uses ROUND_HALF_UP (0.125 -> 0.13), the usual rule for prices, instead of
    Python's default banker's rounding.
    """
    try:
        amount = Decimal(str(value))
        if not amount.is_finite():
            raise ValidationError(f"{field_name} must be a finite number.")
        amount = amount.quantize(CENT, rounding=ROUND_HALF_UP)
    except (InvalidOperation, TypeError, ValueError) as exc:
        if isinstance(exc, ValidationError):
            raise
        raise ValidationError(f"{field_name} must be a valid number.") from exc

    if amount < 0:
        raise ValidationError(f"{field_name} cannot be negative.")
    return amount
