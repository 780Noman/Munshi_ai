"""Money = integer paisa, PKR everywhere (PLAN §3)."""

PAISA_PER_RUPEE = 100


def rupees(paisa: int) -> str:
    """Format paisa as a human PKR string: 150000 -> 'Rs 1,500'."""
    whole, frac = divmod(paisa, PAISA_PER_RUPEE)
    if frac:
        return f"Rs {whole:,}.{frac:02d}"
    return f"Rs {whole:,}"


def paisa_from_rupees(amount: float | int) -> int:
    return round(float(amount) * PAISA_PER_RUPEE)
