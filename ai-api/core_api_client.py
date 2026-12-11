import os
import re
from datetime import datetime
from typing import Any

import httpx

DEFAULT_CORE_API_BASE_URL = "http://localhost:8080"
DEFAULT_REQUEST_TIMEOUT_SECONDS = 10.0
MAX_CORE_API_RESPONSE_BYTES = 64_000


def get_core_api_base_url() -> str:
    base = os.getenv("CORE_API_BASE_URL", DEFAULT_CORE_API_BASE_URL).strip()
    return base.rstrip("/")


def get_request_timeout() -> float:
    raw = os.getenv("CORE_API_TIMEOUT", str(DEFAULT_REQUEST_TIMEOUT_SECONDS)).strip()
    try:
        value = float(raw)
        return value if value > 0 else DEFAULT_REQUEST_TIMEOUT_SECONDS
    except ValueError:
        return DEFAULT_REQUEST_TIMEOUT_SECONDS


def get_core_api_api_key() -> str | None:
    key = os.getenv("CORE_API_API_KEY") or os.getenv("CORE_API_AUTH_TOKEN") or ""
    key = key.strip()
    return key or None


def _is_valid_iso_date(value: str) -> bool:
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value or ""):
        return False
    try:
        parsed = datetime.strptime(value, "%Y-%m-%d").date().isoformat()
        return parsed == value
    except ValueError:
        return False


def format_amount(value: Any) -> str:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return "0"
    if not number == number or number in (float("inf"), float("-inf")):
        return "0"
    if number.is_integer():
        return str(int(number))
    return f"{number:.2f}".rstrip("0").rstrip(".")


def format_daily_sales_for_voice(payload: dict[str, Any]) -> str:
    raw_date = str(payload.get("date", ""))
    date = raw_date if _is_valid_iso_date(raw_date) else "requested date"
    try:
        transactions = max(0, int(payload.get("transactions") or 0))
        units = max(0, int(payload.get("unitsSold") or 0))
    except (TypeError, ValueError):
        transactions = 0
        units = 0
    total = format_amount(payload.get("totalSales", 0))

    if transactions == 0 and units == 0 and float(total) == 0:
        return f"No sales recorded for {date}."

    return f"Sales for {date}: {transactions} transactions, {units} units sold, total {total}."


async def get_daily_sales(date: str) -> str:
    if not _is_valid_iso_date(date):
        return "The date must use a real year-month-day calendar date in YYYY-MM-DD format, for example 2026-08-22."

    url = f"{get_core_api_base_url()}/api/reports/sales/daily"
    headers = {"Accept": "application/json"}
    api_key = get_core_api_api_key()
    if api_key:
        headers["X-Core-Api-Key"] = api_key

    try:
        async with httpx.AsyncClient(
            timeout=get_request_timeout(),
            verify=True,
            follow_redirects=False,
            trust_env=False,
            limits=httpx.Limits(max_keepalive_connections=5, max_connections=10),
        ) as client:
            response = await client.get(url, params={"date": date}, headers=headers)
            response.raise_for_status()
            if len(response.content) > MAX_CORE_API_RESPONSE_BYTES:
                return "The sales system response is too large."
            payload = response.json()
    except httpx.TimeoutException:
        return "I couldn't query the sales report because the system took too long to respond."
    except httpx.HTTPStatusError:
        return "I couldn't query the sales report because the system returned an error."
    except httpx.RequestError:
        return "I couldn't query the sales report because there is no connection to the system."
    except ValueError:
        return "I couldn't interpret the response from the sales system."

    if not isinstance(payload, dict):
        return "The response from the sales system is not in the expected format."

    return format_daily_sales_for_voice(payload)
