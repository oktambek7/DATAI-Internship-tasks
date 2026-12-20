"""T7: client for the ShipFast partner API (mock_api/server.py)."""
from __future__ import annotations

import datetime as dt
import time

import requests

RETRY_STATUSES = {429, 500, 502, 503, 504}


class ApiError(Exception):
    """Raised for API failures. `status` is the HTTP status code, or None for a timeout/connection error."""

    def __init__(self, status, message=""):
        super().__init__(f"API error {status}: {message}")
        self.status = status


def _to_date(day) -> dt.date:
    if isinstance(day, dt.datetime):
        return day.date()
    if isinstance(day, dt.date):
        return day
    return dt.date.fromisoformat(str(day)[:10])


def _retry_after(resp):
    """Seconds from the Retry-After header, or None if it is missing or not a number."""
    try:
        headers = dict(resp.headers)
    except (TypeError, ValueError, AttributeError):
        return None
    for key, value in headers.items():
        if str(key).lower() == "retry-after":
            try:
                return float(value)
            except (TypeError, ValueError):
                return None
    return None


class ApiClient:
    def __init__(self, base_url, api_key, timeout=2.0, max_retries=4, backoff=0.5, sleep=time.sleep):
        """Keep every argument. Always wait with self.sleep (never time.sleep directly): tests replace it."""
        self.base_url = base_url
        self.api_key = api_key
        self.timeout = timeout
        self.max_retries = max_retries
        self.backoff = backoff
        self.sleep = sleep
        self._rates_cache = {}

    def get_json(self, path, params=None):
        """GET base_url + path with retries. Returns the parsed JSON body."""
        url = self.base_url.rstrip("/") + "/" + path.lstrip("/")
        headers = {"X-API-Key": self.api_key}
        status = None

        for attempt in range(self.max_retries + 1):
            wait = None
            try:
                resp = requests.get(url, params=params, headers=headers, timeout=self.timeout)
            except (requests.Timeout, requests.ConnectionError):
                status = None
            else:
                status = resp.status_code
                if status == 200:
                    return resp.json()
                if status not in RETRY_STATUSES:
                    raise ApiError(status, f"GET {path} failed")
                wait = _retry_after(resp)

            if attempt == self.max_retries:
                break
            if wait is None:
                wait = self.backoff * 2 ** attempt
            self.sleep(wait)

        raise ApiError(status, f"GET {path} failed after {self.max_retries} retries")

    def get_rates(self, day: dt.date) -> dict:
        """Rates for `day` (or the closest earlier day that has rates, at most 7 days back). Cached."""
        day = _to_date(day)
        if day in self._rates_cache:
            return self._rates_cache[day]

        for back in range(8):
            current = day - dt.timedelta(days=back)
            if current in self._rates_cache:
                rates = self._rates_cache[current]
            else:
                try:
                    rates = self.get_json("/rates", {"date": current.isoformat()})["rates"]
                except ApiError as e:
                    if e.status == 404:
                        continue
                    raise
                self._rates_cache[current] = rates
            self._rates_cache[day] = rates
            return rates

        raise ApiError(404, f"no rates for {day} or the 7 days before")

    def get_rate(self, day: dt.date, currency: str) -> float:
        """Units of `currency` per 1 USD on `day`. USD is always 1.0 (no request)."""
        currency = str(currency).strip().upper()
        if currency == "USD":
            return 1.0
        return float(self.get_rates(day)[currency])

    def get_all_customers(self) -> list:
        """Every customer, following next_page until it is null."""
        customers = []
        page = 1
        while page is not None:
            data = self.get_json("/customers", {"page": page})
            customers.extend(data["items"])
            page = data.get("next_page")
        return customers
