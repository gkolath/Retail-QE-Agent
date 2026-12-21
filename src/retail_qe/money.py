"""Decimal helpers. Money is never a float in this codebase."""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

CENT = Decimal("0.01")


def D(value) -> Decimal:
    """Build a Decimal from a string, int or Decimal. Floats go through str() first."""
    if isinstance(value, Decimal):
        return value
    return Decimal(str(value))


def q2(value) -> Decimal:
    """Round half up to two decimal places."""
    return D(value).quantize(CENT, rounding=ROUND_HALF_UP)


def try_decimal(value) -> Decimal | None:
    try:
        return q2(value)
    except (InvalidOperation, ValueError, TypeError):
        return None
