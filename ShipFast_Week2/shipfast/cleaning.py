"""T4: shipment cleaning."""
from __future__ import annotations

import json
import pathlib

import pandas as pd

from .parsing import normalize_phone, parse_amount, parse_date, parse_datetime, parse_weight  # noqa: F401

CLEAN_COLUMNS = ["shipment_id", "customer_phone", "carrier_code", "origin_city", "dest_city", "created_at",
                 "promised_date", "weight_kg", "cost", "currency", "status", "updated_at"]


def load_reference(data_dir) -> tuple[list[dict], dict]:
    """Given: returns (carriers, cities) from carriers.json and cities.json."""
    d = pathlib.Path(data_dir)
    carriers = json.loads((d / "carriers.json").read_text(encoding="utf-8"))["carriers"]
    cities = json.loads((d / "cities.json").read_text(encoding="utf-8"))
    return carriers, cities


def read_shipments(path) -> pd.DataFrame:
    """Given: every column as a string, empty cells as "" (not NaN)."""
    return pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8")


VALID_STATUSES = {"created", "in_transit", "delivered", "cancelled", "lost"}


def _text(value) -> str:
    if value is None or (isinstance(value, float) and value != value):
        return ""
    return str(value)


def normalize_status(value) -> str:
    s = _text(value).strip().lower().replace("-", "_").replace(" ", "_")
    return "cancelled" if s == "canceled" else s


def city_lookup(cities: dict) -> dict:
    lookup = {}
    for canonical, aliases in cities.items():
        lookup[canonical.strip().casefold()] = canonical
        for alias in aliases:
            lookup[alias.strip().casefold()] = canonical
    return lookup


def _validate(rec, carrier_codes, cities):
    """Returns (clean_row, None) or (None, reason)."""
    try:
        created_at = parse_datetime(_text(rec["created_at"]))
        promised_date = parse_date(_text(rec["promised_date"]))
    except ValueError:
        return None, "BAD_DATE"
    if created_at is None:
        return None, "BAD_DATE"

    try:
        weight = parse_weight(_text(rec["weight_kg"]))
    except ValueError:
        weight = None
    if weight is None or weight <= 0:
        return None, "BAD_WEIGHT"

    try:
        cost = parse_amount(_text(rec["cost"]))
    except ValueError:
        cost = None
    if cost is None or cost <= 0:
        return None, "BAD_COST"

    carrier = _text(rec["carrier_code"]).strip().upper()
    if carrier not in carrier_codes:
        return None, "UNKNOWN_CARRIER"

    origin = cities.get(_text(rec["origin_city"]).strip().casefold())
    dest = cities.get(_text(rec["dest_city"]).strip().casefold())
    if origin is None or dest is None:
        return None, "UNKNOWN_CITY"

    status = normalize_status(rec["status"])
    if status not in VALID_STATUSES:
        return None, "BAD_STATUS"

    return {
        "shipment_id": _text(rec["shipment_id"]).strip(),
        "customer_phone": normalize_phone(_text(rec["customer_phone"])),
        "carrier_code": carrier,
        "origin_city": origin,
        "dest_city": dest,
        "created_at": created_at,
        "promised_date": promised_date,
        "weight_kg": weight,
        "cost": cost,
        "currency": _text(rec["currency"]).strip().upper(),
        "status": status,
        "updated_at": parse_datetime(_text(rec["updated_at"])),
    }, None


def clean_shipments(raw: pd.DataFrame, carriers: list[dict], cities: dict) -> tuple[pd.DataFrame, pd.DataFrame]:
    """T4. Returns (clean, rejects). See TASKS.md for the exact rules, columns and order."""
    carrier_codes = {str(c["code"]).strip().upper() for c in carriers}
    lookup = city_lookup(cities)

    rejects = []
    latest = {}
    for row_no, rec in enumerate(raw.to_dict("records"), start=1):
        sid = _text(rec["shipment_id"]).strip()
        if not sid:
            rejects.append({"row": row_no, "shipment_id": "", "reason": "MISSING_ID"})
            continue
        updated_at = parse_datetime(_text(rec["updated_at"]))
        if sid not in latest or updated_at >= latest[sid][0]:
            latest[sid] = (updated_at, row_no, rec)

    clean_rows = []
    for sid, (_, row_no, rec) in latest.items():
        row, reason = _validate(rec, carrier_codes, lookup)
        if reason:
            rejects.append({"row": row_no, "shipment_id": sid, "reason": reason})
        else:
            clean_rows.append(row)

    clean = pd.DataFrame(clean_rows, columns=CLEAN_COLUMNS, dtype=object)
    clean["created_at"] = pd.to_datetime(clean["created_at"])
    clean["updated_at"] = pd.to_datetime(clean["updated_at"])
    clean["weight_kg"] = clean["weight_kg"].astype(float)
    clean = clean.sort_values("shipment_id", kind="stable").reset_index(drop=True)

    rejects = pd.DataFrame(rejects, columns=["row", "shipment_id", "reason"])
    rejects["row"] = rejects["row"].astype(int)
    rejects = rejects.sort_values("row", kind="stable").reset_index(drop=True)
    return clean, rejects
