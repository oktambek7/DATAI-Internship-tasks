import datetime as dt
from decimal import Decimal

import pandas as pd
import pytest
import requests

from shipfast import api
from shipfast.api import ApiClient, ApiError
from shipfast.cleaning import clean_shipments
from shipfast.events import delivery_metrics
from shipfast.parsing import normalize_phone, parse_amount, parse_date, parse_datetime, parse_weight


@pytest.mark.parametrize("raw, expected", [
    ("125 000", Decimal("125000.00")),
    ("1,250.50", Decimal("1250.50")),
    ("1.250,50", Decimal("1250.50")),
    ("98 000 so'm", Decimal("98000.00")),
    ("12,5", Decimal("12.50")),
    ("1.250.000", Decimal("1250000.00")),
    ("-$12.50", Decimal("-12.50")),
    ("1\u00a0250", Decimal("1250.00")),
    (7, Decimal("7.00")),
    (" null ", None),
])
def test_amount_rules(raw, expected):
    assert parse_amount(raw) == expected


@pytest.mark.parametrize("raw", ["1,250.500", "1234,567", "12,5678", "12.", "abc"])
def test_amount_invalid(raw):
    with pytest.raises(ValueError):
        parse_amount(raw)


def test_datetime_rules():
    assert parse_datetime("2026-11-03 09:22:05+03:00") == dt.datetime(2026, 11, 3, 11, 22, 5)
    assert parse_datetime("11/05/2026 10:00") == dt.datetime(2026, 11, 5, 10, 0)
    assert parse_datetime("1795879181") == dt.datetime(2026, 11, 28, 20, 19, 41)
    assert parse_datetime("  ") is None
    for bad in ["31.11.2026 10:00", "2026-11-03", "soon"]:
        with pytest.raises(ValueError):
            parse_datetime(bad)
    assert parse_date("17.11.2026") == dt.date(2026, 11, 17)


def test_weight_and_phone_rules():
    assert parse_weight("2.25 kg") == 2.25
    assert parse_weight("1,5") == 1.5
    assert parse_weight("0.7KG") == 0.7
    with pytest.raises(ValueError):
        parse_weight("heavy")
    assert normalize_phone("8 90 123-45-67") == "+998901234567"
    assert normalize_phone("+998 90 123 45 67") == "+998901234567"
    assert normalize_phone("12345") is None


COLS = ["shipment_id", "customer_phone", "carrier_code", "origin_city", "dest_city", "created_at",
        "promised_date", "weight_kg", "cost", "currency", "status", "updated_at"]


def test_clean_latest_version_and_rejects():
    carriers = [{"code": "SWF", "name": "Swift Cargo"}]
    cities = {"Tashkent": ["toshkent"], "Bukhara": ["buxoro"]}
    rows = [
        ["SF-1", "", "swf", "toshkent", "Bukhara", "2026-11-01 10:00", "", "1", "10", "USD", "Canceled", "2026-11-01 10:00:00"],
        ["SF-1", "", "SWF", "Tashkent", "Bukhara", "2026-11-01 10:00", "", "1", "10", "USD", "in transit", "2026-11-01 10:00:00"],
        ["SF-2", "", "SWF", "Tashkent", "Bukhara", "2026-11-01 10:00", "", "1", "10", "USD", "delivered", "2026-11-02 10:00:00"],
        ["SF-2", "", "SWF", "Tashkent", "Bukhara", "2026-11-01 10:00", "", "0", "10", "USD", "delivered", "2026-11-03 10:00:00"],
        [" ", "", "SWF", "Tashkent", "Bukhara", "", "", "", "", "USD", "", "2026-11-03 10:00:00"],
    ]
    clean, rejects = clean_shipments(pd.DataFrame(rows, columns=COLS), carriers, cities)
    assert list(clean["shipment_id"]) == ["SF-1"]
    assert clean.loc[0, "status"] == "in_transit"
    assert rejects.values.tolist() == [[4, "SF-2", "BAD_WEIGHT"], [5, "", "MISSING_ID"]]


def test_delivery_ignores_events_before_creation():
    clean = pd.DataFrame({"shipment_id": ["SF-1"], "created_at": [dt.datetime(2026, 11, 1, 10)],
                          "promised_date": [dt.date(2026, 11, 2)], "status": ["in_transit"]})
    events = pd.DataFrame({"event_id": ["E1", "E2"], "shipment_id": ["SF-1", "SF-1"],
                           "type": ["delivered", "delivered"],
                           "ts": [dt.datetime(2026, 11, 1, 9), dt.datetime(2026, 11, 3, 4)]})
    row = delivery_metrics(clean, events).iloc[0]
    assert row["delivered_at"] == dt.datetime(2026, 11, 3, 4)
    assert row["transit_hours"] == 42.0
    assert row["on_time"] is False


class FakeResponse:
    def __init__(self, status, body=None, headers=None):
        self.status_code, self.body, self.headers = status, body, headers or {}

    def json(self):
        return self.body


def make_client(monkeypatch, responses):
    sleeps = []

    def fake_get(url, params=None, headers=None, timeout=None):
        item = responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return item

    monkeypatch.setattr(api.requests, "get", fake_get)
    return ApiClient("http://x", "k", sleep=sleeps.append), sleeps


def test_api_retries(monkeypatch):
    client, sleeps = make_client(monkeypatch, [FakeResponse(503), FakeResponse(429, headers={"Retry-After": "3"}),
                                               requests.Timeout(), FakeResponse(200, {"ok": 1})])
    assert client.get_json("/a") == {"ok": 1}
    assert sleeps == [0.5, 3.0, 2.0]


def test_api_no_retry_on_401(monkeypatch):
    client, sleeps = make_client(monkeypatch, [FakeResponse(401)])
    with pytest.raises(ApiError) as e:
        client.get_json("/a")
    assert e.value.status == 401 and sleeps == []


def test_rates_fallback_and_cache(monkeypatch):
    client, _ = make_client(monkeypatch, [FakeResponse(404), FakeResponse(200, {"rates": {"UZS": 2.0}})])
    assert client.get_rate(dt.date(2026, 11, 8), "UZS") == 2.0
    assert client.get_rate(dt.date(2026, 11, 8), "UZS") == 2.0
    assert client.get_rate(dt.date(2026, 11, 8), "USD") == 1.0
