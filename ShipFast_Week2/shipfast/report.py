"""T8: carrier report."""
from __future__ import annotations

import pandas as pd

REPORT_COLUMNS = ["carrier_code", "carrier_name", "shipments", "delivered", "on_time_rate",
                  "avg_transit_hours", "revenue_usd"]


def _is_missing(value) -> bool:
    if value is None:
        return True
    try:
        return bool(pd.isna(value))
    except (TypeError, ValueError):
        return False


def carrier_report(clean: pd.DataFrame, metrics: pd.DataFrame, carriers: list[dict], get_rate) -> pd.DataFrame:
    """T8. One row per carrier in carriers.json, sorted by carrier_code. get_rate(date, currency) -> float."""
    by_id = {rec["shipment_id"]: rec for rec in metrics.to_dict("records")}
    stats = {}
    for c in carriers:
        code = str(c["code"]).strip().upper()
        stats[code] = {"carrier_code": code, "carrier_name": c["name"], "shipments": 0, "delivered": 0,
                       "on_time": 0, "on_time_known": 0, "hours": [], "revenue": 0.0}

    for rec in clean.to_dict("records"):
        if rec["status"] == "cancelled":
            continue
        code = str(rec["carrier_code"]).strip().upper()
        if code not in stats:
            continue
        s = stats[code]
        s["shipments"] += 1

        m = by_id.get(rec["shipment_id"], {})
        if not _is_missing(m.get("delivered_at")):
            s["delivered"] += 1
            if not _is_missing(m.get("transit_hours")):
                s["hours"].append(float(m["transit_hours"]))
        if not _is_missing(m.get("on_time")):
            s["on_time_known"] += 1
            if bool(m["on_time"]):
                s["on_time"] += 1

        day = pd.Timestamp(rec["created_at"]).date()
        s["revenue"] += float(rec["cost"]) / get_rate(day, rec["currency"])

    rows = []
    for s in stats.values():
        rows.append({
            "carrier_code": s["carrier_code"],
            "carrier_name": s["carrier_name"],
            "shipments": s["shipments"],
            "delivered": s["delivered"],
            "on_time_rate": round(s["on_time"] / s["on_time_known"], 4) if s["on_time_known"] else None,
            "avg_transit_hours": round(sum(s["hours"]) / len(s["hours"]), 2) if s["hours"] else None,
            "revenue_usd": round(s["revenue"], 2),
        })

    report = pd.DataFrame(rows, columns=REPORT_COLUMNS, dtype=object)
    report["shipments"] = report["shipments"].astype(int)
    report["delivered"] = report["delivered"].astype(int)
    return report.sort_values("carrier_code", kind="stable").reset_index(drop=True)
