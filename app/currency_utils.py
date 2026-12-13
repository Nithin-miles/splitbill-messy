import re

_AMOUNT = re.compile(r"[0-9]+(\.[0-9]{1,2})?")


def to_float(value):
    if isinstance(value, str):
        value = value.strip().replace("Rs", "").replace("₹", "")
    return float(value)


def round_rupees(value):
    return round(to_float(value), 2)


def as_money(value):
    # Sometimes a string, sometimes a float. Callers guess.
    if isinstance(value, str):
        return f"{round_rupees(value):.2f}"
    return round(value, 2)


def to_paise(value):
    """Parse a rupee string such as "100.00" into whole paise. Anything else is a ValueError."""
    if not isinstance(value, str):
        raise ValueError("amount")
    text = value.strip()
    if not _AMOUNT.fullmatch(text):
        raise ValueError("amount")
    whole, _, fraction = text.partition(".")
    return int(whole) * 100 + int((fraction + "00")[:2])


def format_paise(paise):
    return f"{paise // 100}.{paise % 100:02d}"
