"""+92 phone normalization (D10). Store E.164, always."""

import re

_DIGITS = re.compile(r"\D+")


def normalize_pk_phone(raw: str) -> str:
    """Normalize any common Pakistani phone spelling to E.164 (+92XXXXXXXXXX).

    Accepts: 03001234567, 923001234567, +92 300 1234567, 0092-300-1234567,
    and already-normalized +923001234567. Raises ValueError for anything that
    doesn't resolve to a plausible PK mobile/landline number.
    """
    digits = _DIGITS.sub("", raw or "")
    if not digits:
        raise ValueError(f"empty phone: {raw!r}")
    if digits.startswith("0092"):
        digits = digits[4:]
    elif digits.startswith("92"):
        digits = digits[2:]
    elif digits.startswith("0"):
        digits = digits[1:]
    # domestic significant number: 10 digits (mobile 3XXXXXXXXX)
    if len(digits) != 10:
        raise ValueError(f"not a valid PK number: {raw!r}")
    return f"+92{digits}"


def is_pk_phone(raw: str) -> bool:
    try:
        normalize_pk_phone(raw)
        return True
    except ValueError:
        return False
