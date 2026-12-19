"""Helpers shared by the providers: HTTP requests and value checks."""

from __future__ import annotations

import math
from dataclasses import replace
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any, TypeGuard

import aiohttp
from homeassistant.util import dt as dt_util

from custom_components.urban_weather.const import (
    DEFAULT_RETRY_AFTER_S,
    MAX_MEASUREMENT_CLOCK_SKEW,
    REPOSITORY_URL,
    REQUEST_TIMEOUT_S,
    Field,
)
from custom_components.urban_weather.provider import (
    ApiConnectionError,
    ApiError,
    ApiRateLimitError,
    TileLayer,
    is_plausible,
)

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable, Mapping
    from datetime import timedelta
    from zoneinfo import ZoneInfo

    from custom_components.urban_weather.provider import Measurement

# Sorts records without a time last.
OLDEST = datetime.min.replace(tzinfo=UTC)

# Drops float artifacts of unit conversions (100.59 kPa x 10 = 1005.9000000000001).
CONVERTED_DIGITS = 6

HTTP_BAD_REQUEST = 400
HTTP_NOT_FOUND = 404
HTTP_TOO_MANY_REQUESTS = 429

# Names the integration to operators of undocumented or rule-based interfaces.
HEADERS = {"User-Agent": f"urban_weather (+{REPOSITORY_URL})"}

# Official German basemap (BKG), open data under CC BY 4.0, no API key needed.
BASEMAP_DE = TileLayer(
    url=(
        "https://sgx.geodatenzentrum.de/wmts_basemapde/tile/1.0.0/"
        "de_basemapde_web_raster_farbe/default/GLOBAL_WEBMERCATOR/{z}/{y}/{x}.png"
    ),
    attribution="© basemap.de / BKG (CC BY 4.0)",
)

# OpenStreetMap in Swiss style, run by the Swiss OSM Association. Covers
# Switzerland only, no API key needed.
OSM_CH = TileLayer(
    url="https://tile.osm.ch/osm-swiss-style/{z}/{x}/{y}.png",
    attribution="© OpenStreetMap contributors (ODbL), tiles: osm.ch",
)

# Fallback for networks without an official basemap. Light use only, within the
# tile usage policy: https://operations.osmfoundation.org/policies/tiles/
OPENSTREETMAP = TileLayer(
    url="https://tile.openstreetmap.org/{z}/{x}/{y}.png",
    attribution="© OpenStreetMap contributors (ODbL)",
)


def latest_observation_time(now: datetime | None = None) -> datetime:
    """Return the latest plausible timestamp, allowing for clock skew."""
    return (dt_util.utcnow() if now is None else now) + MAX_MEASUREMENT_CLOCK_SKEW


def is_number(value: Any) -> TypeGuard[float]:
    """Return True for a finite int or float (not a bool)."""
    return (
        isinstance(value, int | float)
        and not isinstance(value, bool)
        and math.isfinite(value)
    )


def convert_value(value: float, factor: float | None) -> float:
    """Apply the field's unit conversion factor when configured."""
    return round(value * factor, CONVERTED_DIGITS) if factor else value


def fill_hourly_values(
    measurements: list[Measurement], within: timedelta
) -> list[Measurement]:
    """Fill gaps from nearby earlier observations, keeping each hour for fallback."""
    previous: dict[str, tuple[datetime, float]] = {}
    filled = []
    for row in reversed(measurements):  # oldest to newest
        values = dict(row.values)
        for key, value in values.items():
            if is_plausible(key, value):
                previous[key] = (row.timestamp, value)
        temperature_time = None
        for key, (observed, value) in previous.items():
            if observed < row.timestamp and row.timestamp - observed <= within:
                values[key] = value
                if key == Field.TEMPERATURE:
                    temperature_time = observed
        filled.append(replace(row, values=values, temperature_time=temperature_time))
    filled.reverse()
    return filled


def parse_timestamp(value: Any) -> datetime | None:
    """Return an ISO 8601 time as aware datetime (naive times are UTC), else None."""
    try:
        timestamp = datetime.fromisoformat(str(value))
    except ValueError:
        return None
    return timestamp if timestamp.tzinfo else timestamp.replace(tzinfo=UTC)


def parse_epoch_ms(value: Any) -> datetime | None:
    """Return a time in milliseconds since the epoch (ArcGIS dates) as UTC time."""
    if not is_number(value):
        return None
    try:
        return datetime.fromtimestamp(value / 1000, UTC)
    except OverflowError, OSError, ValueError:
        return None


def parse_local_time(value: datetime, zone: ZoneInfo) -> datetime:
    """
    Return a naive local time as aware datetime in `zone`.

    When the clocks go back, a local time occurs twice: the earlier occurrence is used,
    so the reading of a value does not change as time passes. A value of the second
    hour looks an hour older than it is, never newer.
    """
    return value.replace(tzinfo=zone, fold=0)


async def async_get_json(  # noqa: PLR0913
    session: aiohttp.ClientSession,
    url: str,
    label: str,
    *,
    params: Mapping[str, str] | None = None,
    headers: Mapping[str, str] | None = None,
    not_found: type[ApiError] | None = None,
) -> Any:
    """
    Return the JSON response of a GET request.

    `label` names the request in errors. A 404 raises `not_found` if given, else
    ApiError like other HTTP errors. Raises ApiRateLimitError, ApiConnectionError
    or ApiError.
    """
    try:
        return await _async_get(
            session,
            url,
            label,
            lambda response: response.json(content_type=None),
            params=params,
            headers=headers,
            not_found=not_found,
        )
    except ValueError as err:
        msg = f"Invalid JSON for {label}"
        raise ApiError(msg) from err


async def async_get_text(
    session: aiohttp.ClientSession, url: str, label: str, encoding: str
) -> str:
    """
    Return the body of a GET request as text in a known encoding.

    Raises ApiRateLimitError, ApiConnectionError or ApiError like `async_get_json`.
    """
    try:
        return await _async_get(
            session, url, label, lambda response: response.text(encoding)
        )
    except ValueError as err:
        msg = f"Invalid {encoding} text for {label}"
        raise ApiError(msg) from err


async def _async_get[T](  # noqa: PLR0913
    session: aiohttp.ClientSession,
    url: str,
    label: str,
    read: Callable[[aiohttp.ClientResponse], Awaitable[T]],
    *,
    params: Mapping[str, str] | None = None,
    headers: Mapping[str, str] | None = None,
    not_found: type[ApiError] | None = None,
) -> T:
    """Return the body of a GET request as `read` decodes it (errors as above)."""
    try:
        async with session.get(
            url,
            params=params,
            headers=headers,
            timeout=aiohttp.ClientTimeout(total=REQUEST_TIMEOUT_S),
        ) as response:
            if response.status == HTTP_TOO_MANY_REQUESTS:
                raise ApiRateLimitError(retry_after(response.headers))
            if response.status == HTTP_NOT_FOUND and not_found:
                raise not_found(label)
            if response.status >= HTTP_BAD_REQUEST:
                msg = f"HTTP {response.status} for {label}"
                raise ApiError(msg)
            return await read(response)
    except (aiohttp.ClientError, TimeoutError) as err:
        # A timeout has no message of its own: name the error instead.
        msg = f"Error fetching {label}: {str(err) or type(err).__name__}"
        raise ApiConnectionError(msg) from err


def retry_after(headers: Mapping[str, str]) -> float:
    """Return the seconds a 429 response asks to wait (at least 1)."""
    try:
        return max(float(headers.get("Retry-After", "")), 1.0)
    except ValueError:
        return DEFAULT_RETRY_AFTER_S
