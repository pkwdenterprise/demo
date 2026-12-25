"""Money is integer cents everywhere. Floats never touch an amount."""
from decimal import ROUND_HALF_UP, Decimal


def cents(value: str | int | Decimal) -> int:
    text = str(value).replace("$", "").replace(",", "").strip()
    return int((Decimal(text) * 100).quantize(Decimal(1), rounding=ROUND_HALF_UP))


def fmt(amount: int, signed: bool = False) -> str:
    sign = "-" if amount < 0 else ("+" if signed and amount > 0 else "")
    return f"{sign}${abs(amount) // 100:,}.{abs(amount) % 100:02d}"
