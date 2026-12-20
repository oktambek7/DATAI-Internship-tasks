"""T5–T6: tracking events and delivery metrics."""
from __future__ import annotations

import json
import pathlib

import pandas as pd

from .parsing import parse_date, parse_datetime

EVENT_FIELDS = ["event_id", "shipment_id", "type", "ts"]
METRIC_COLUMNS = ["shipment_id", "delivered_at", "transit_hours", "on_time"]


def _is_missing(value) -> bool:
    if value is None:
        return True
    try:
        return bool(pd.isna(value))
    except (TypeError, ValueError):
        return False


def _parse_event(line: str):
    """Returns the event dict, or None if the line is bad."""
    try:
        obj = json.loads(line)
    except ValueError:
        return None
    if not isinstance(obj, dict):
        return None
    for field in EVENT_FIELDS:
        value = obj.get(field)
        if value is None or str(value).strip() == "":
            return None
    try:
        ts = parse_datetime(str(obj["ts"]))
    except ValueError:
        return None
    return {"event_id": str(obj["event_id"]), "shipment_id": str(obj["shipment_id"]),
            "type": str(obj["type"]), "ts": ts}


def read_events(folder) -> tuple[pd.DataFrame, dict]:
    """T5. Read every *.jsonl file in folder -> (events DataFrame, stats dict)."""
    files = sorted((p for p in pathlib.Path(folder).glob("*.jsonl") if p.is_file()), key=lambda p: p.name)
    stats = {"files": 0, "lines": 0, "bad_lines": 0, "duplicates": 0, "events": 0}
    seen = set()
    rows = []

    for path in files:
        stats["files"] += 1
        with open(path, encoding="utf-8-sig", errors="replace") as f:
            for line in f:
                if not line.strip():
                    continue
                stats["lines"] += 1
                event = _parse_event(line)
                if event is None:
                    stats["bad_lines"] += 1
                elif event["event_id"] in seen:
                    stats["duplicates"] += 1
                else:
                    seen.add(event["event_id"])
                    rows.append(event)

    events = pd.DataFrame(rows, columns=EVENT_FIELDS)
    events["ts"] = pd.to_datetime(events["ts"])
    events = events.sort_values(["ts", "event_id"], kind="stable").reset_index(drop=True)
    stats["events"] = len(events)
    return events, stats


def delivery_metrics(clean: pd.DataFrame, events: pd.DataFrame) -> pd.DataFrame:
    """T6. One row per clean shipment: shipment_id, delivered_at, transit_hours, on_time."""
    delivered = {}
    ev = events[events["type"] == "delivered"]
    for sid, ts in zip(ev["shipment_id"], ev["ts"]):
        if not _is_missing(ts):
            delivered.setdefault(sid, []).append(pd.Timestamp(ts))

    rows = []
    for rec in clean.to_dict("records"):
        sid = rec["shipment_id"]
        created = pd.Timestamp(rec["created_at"])
        delivered_at = None
        if rec["status"] != "cancelled":
            times = [t for t in delivered.get(sid, []) if t >= created]
            if times:
                delivered_at = min(times)

        transit_hours = None
        on_time = None
        if delivered_at is not None:
            transit_hours = round((delivered_at - created).total_seconds() / 3600, 2)
            promised = rec.get("promised_date")
            if not _is_missing(promised):
                if isinstance(promised, str):
                    promised = parse_date(promised)
                promised = pd.Timestamp(promised).date()
                on_time = delivered_at.date() <= promised
            delivered_at = delivered_at.to_pydatetime()

        rows.append({"shipment_id": sid, "delivered_at": delivered_at,
                     "transit_hours": transit_hours, "on_time": on_time})

    metrics = pd.DataFrame(rows, columns=METRIC_COLUMNS, dtype=object)
    return metrics.sort_values("shipment_id", kind="stable").reset_index(drop=True)
