"""T1–T3: parsing helpers. Rules: TASKS.md and DATASET.md."""
from __future__ import annotations

import datetime as dt
import re
from decimal import Decimal

TASHKENT_OFFSET = dt.timedelta(hours=5)
EMPTY_AMOUNTS = {"", "-", "n/a", "na", "null", "none"}
AMOUNT_TOKENS = re.compile(r"so'm|som|uzs|usd|kzt", re.IGNORECASE)
GROUPED = re.compile(r"[0-9]{1,3}(?:X[0-9]{3})*")

DT_ISO = re.compile(r"(\d{4})-(\d{2})-(\d{2})[ T](\d{2}):(\d{2})(?::(\d{2}))?(Z|z|[+-]\d{2}:?\d{2})?", re.ASCII)
DT_DOT = re.compile(r"(\d{2})\.(\d{2})\.(\d{4}) (\d{2}):(\d{2})(?::(\d{2}))?", re.ASCII)
DT_US = re.compile(r"(\d{2})/(\d{2})/(\d{4}) (\d{2}):(\d{2})(?::(\d{2}))?", re.ASCII)
EPOCH = re.compile(r"\d{9,11}", re.ASCII)

D_ISO = re.compile(r"(\d{4})-(\d{2})-(\d{2})", re.ASCII)
D_DOT = re.compile(r"(\d{2})\.(\d{2})\.(\d{4})", re.ASCII)
D_US = re.compile(r"(\d{2})/(\d{2})/(\d{4})", re.ASCII)

WEIGHT = re.compile(r"(\d+(?:[.,]\d+)?) ?(kg|g)?", re.IGNORECASE | re.ASCII)


def _is_grouped(text, sep):
    return GROUPED.fullmatch(text.replace(sep, "X")) is not None


def parse_amount(value) -> Decimal | None:
    """T1. A money string (or int/Decimal) -> Decimal with exactly 2 decimals, None if empty, ValueError if invalid."""
    if value is None:
        return None
    if isinstance(value, bool):
        raise ValueError(f"bad amount: {value!r}")
    if isinstance(value, (int, Decimal)):
        d = Decimal(value)
        if not d.is_finite() or d != d.quantize(Decimal("0.01")):
            raise ValueError(f"bad amount: {value!r}")
        return d.quantize(Decimal("0.01"))
    if not isinstance(value, str):
        raise ValueError(f"bad amount: {value!r}")

    s = value.strip()
    if s.lower() in EMPTY_AMOUNTS:
        return None
    for ch in ("\u00a0", "\u202f", "\u2009"):
        s = s.replace(ch, "")
    s = re.sub(r"\s+", "", s)
    s = s.replace("$", "")
    s = AMOUNT_TOKENS.sub("", s)

    negative = s.startswith("-")
    if negative:
        s = s[1:]
    if not re.fullmatch(r"[0-9.,]+", s):
        raise ValueError(f"bad amount: {value!r}")

    seps = [c for c in ".," if c in s]
    if len(seps) == 2:
        dec = "." if s.rfind(".") > s.rfind(",") else ","
        thou = "," if dec == "." else "."
        int_part, _, frac = s.rpartition(dec)
        has_dec = True
    elif len(seps) == 1:
        sep = seps[0]
        head, _, tail = s.rpartition(sep)
        if s.count(sep) == 1 and len(tail) in (1, 2):
            int_part, frac, thou, has_dec = head, tail, None, True
        else:
            int_part, frac, thou, has_dec = s, "", sep, False
    else:
        int_part, frac, thou, has_dec = s, "", None, False

    if thou and thou in int_part:
        if not _is_grouped(int_part, thou):
            raise ValueError(f"bad amount: {value!r}")
        int_part = int_part.replace(thou, "")
    frac_pattern = r"[0-9]{1,2}" if has_dec else ""
    if not re.fullmatch(r"[0-9]+", int_part) or not re.fullmatch(frac_pattern, frac):
        raise ValueError(f"bad amount: {value!r}")

    d = Decimal(int_part + "." + (frac or "0"))
    if negative:
        d = -d
    return d.quantize(Decimal("0.01"))


def _build_datetime(year, month, day, hour, minute, second):
    return dt.datetime(int(year), int(month), int(day), int(hour), int(minute), int(second or 0))


def parse_datetime(value) -> dt.datetime | None:
    """T2. Any supported timestamp -> NAIVE datetime in Tashkent local time (UTC+5). None if empty."""
    if value is None:
        return None
    s = str(value).strip()
    if not s:
        return None

    if EPOCH.fullmatch(s):
        return dt.datetime(1970, 1, 1) + dt.timedelta(seconds=int(s)) + TASHKENT_OFFSET

    m = DT_ISO.fullmatch(s)
    if m:
        y, mo, d, h, mi, sec, tz = m.groups()
        result = _build_datetime(y, mo, d, h, mi, sec)
        if tz is None:
            return result
        if tz in ("Z", "z"):
            offset = dt.timedelta(0)
        else:
            digits = tz[1:].replace(":", "")
            hours, minutes = int(digits[:2]), int(digits[2:])
            if hours > 23 or minutes > 59:
                raise ValueError(f"bad datetime: {value!r}")
            offset = dt.timedelta(hours=hours, minutes=minutes)
            if tz[0] == "-":
                offset = -offset
        return result - offset + TASHKENT_OFFSET

    m = DT_DOT.fullmatch(s)
    if m:
        d, mo, y, h, mi, sec = m.groups()
        return _build_datetime(y, mo, d, h, mi, sec)

    m = DT_US.fullmatch(s)
    if m:
        mo, d, y, h, mi, sec = m.groups()
        return _build_datetime(y, mo, d, h, mi, sec)

    raise ValueError(f"bad datetime: {value!r}")


def parse_date(value) -> dt.date | None:
    """T2. YYYY-MM-DD, DD.MM.YYYY or MM/DD/YYYY -> date. None if empty."""
    if value is None:
        return None
    s = str(value).strip()
    if not s:
        return None

    m = D_ISO.fullmatch(s)
    if m:
        y, mo, d = m.groups()
        return dt.date(int(y), int(mo), int(d))
    m = D_DOT.fullmatch(s)
    if m:
        d, mo, y = m.groups()
        return dt.date(int(y), int(mo), int(d))
    m = D_US.fullmatch(s)
    if m:
        mo, d, y = m.groups()
        return dt.date(int(y), int(mo), int(d))
    raise ValueError(f"bad date: {value!r}")


def parse_weight(value) -> float | None:
    """T3. '1.5', '1,5', '2.25 kg', '1500g' -> kilograms rounded to 3 decimals. None if empty."""
    if value is None:
        return None
    s = str(value).strip()
    if not s:
        return None

    m = WEIGHT.fullmatch(s)
    if not m:
        raise ValueError(f"bad weight: {value!r}")
    number = float(m.group(1).replace(",", "."))
    unit = (m.group(2) or "kg").lower()
    if unit == "g":
        number = number / 1000
    return round(number, 3)


def normalize_phone(value) -> str | None:
    """T3. Any Uzbek phone spelling -> '+998XXXXXXXXX', or None if it isn't a valid Uzbek number."""
    if value is None:
        return None
    digits = "".join(ch for ch in str(value) if ch in "0123456789")
    if len(digits) == 12 and digits.startswith("998"):
        return "+" + digits
    if len(digits) == 9:
        return "+998" + digits
    if len(digits) == 10 and digits.startswith("8"):
        return "+998" + digits[1:]
    return None
