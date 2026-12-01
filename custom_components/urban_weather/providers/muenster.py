"""
Temperature measuring network "Stadt Temperatur" of the city of Münster.

Run by the Stadt Münster. The city's WFS holds the latest values of each station in
the feature type `wetterstationen_aktuell`, one point per station. Values are sent as
text, each with a quality flag, and times are local time without a time zone.
"""

from __future__ import annotations

import math
from datetime import datetime
from typing import TYPE_CHECKING, Any
from zoneinfo import ZoneInfo

from custom_components.urban_weather.const import Field, NetworkAccess
from custom_components.urban_weather.provider import Network, RequestLimits

from .common import BASEMAP_DE
from .geojson import GeoJsonFeed

if TYPE_CHECKING:
    from collections.abc import Mapping

FIELDS: dict[str, Field] = {
    "temperature": Field.TEMPERATURE,
    "air_humidity": Field.HUMIDITY,
}

# Every station name starts with it.
NAME_PREFIX = "Stadt Temperatur"

# The quality flag of a value is `flag_<value>`, one character per check: `0` passed,
# `-` not checked, any other digit failed (e.g. a humidity of 6553.5 with `10-0`).
FLAG_PREFIX = "flag_"
FLAG_PASSED = frozenset("0-")

LOCAL_TIME = ZoneInfo("Europe/Berlin")


def parse_value(properties: Mapping[str, Any], name: str) -> float | None:
    """Return a value sent as text whose quality flag shows no failed check."""
    flag = str(properties.get(FLAG_PREFIX + name) or "")
    if not set(flag) <= FLAG_PASSED:
        return None
    try:
        value = float(str(properties.get(name)))
    except ValueError:
        return None
    return value if math.isfinite(value) else None


def parse_time(value: Any) -> datetime | None:
    """Return a time like `2026-12-01 19:10:00` (local time in Münster), else None."""
    try:
        timestamp = datetime.fromisoformat(str(value))
    except ValueError:
        return None
    return timestamp if timestamp.tzinfo else timestamp.replace(tzinfo=LOCAL_TIME)


def clean_name(value: str) -> str:
    """Return a station name without the network's prefix."""
    return value.strip().removeprefix(NAME_PREFIX).strip()


FEED = GeoJsonFeed(
    station_id="device_id",
    station_name="device_name",
    timestamp="measurement_timestamp",
    params={
        "SERVICE": "WFS",
        "VERSION": "2.0.0",
        "REQUEST": "GetFeature",
        "TYPENAMES": "ms:wetterstationen_aktuell",
        "OUTPUTFORMAT": "application/geo+json",
        "SRSNAME": "EPSG:4326",
    },
    parse_time=parse_time,
    parse_name=clean_name,
    parse_value=parse_value,
)

# No limits are documented. Values arrive every 10 minutes and one request returns
# all stations, so the budget plans for 4 locations at that interval. The cap is the
# integration's own, like for Karlsruhe.
MEASUREMENT_LIMITS = ((2, 60), (30, 3600))
STATION_LIST_LIMITS = ((2, 900), (4, 3600))
PER_HOUR = 30
PLANNED_BUDGET_PER_HOUR = 24

MUENSTER = Network(
    id="muenster",
    name="Stadt Temperatur Münster",
    operator="Stadt Münster",
    area="Münster",
    endpoint="https://geo.stadt-muenster.de/mapserv/wetterstationen_serv",
    fields=FIELDS,
    attribution="Stadt Münster, dl-de/by-2-0",
    access=NetworkAccess.OPEN,
    limits=RequestLimits(
        measurements=MEASUREMENT_LIMITS,
        station_list=STATION_LIST_LIMITS,
        per_hour=PER_HOUR,
        planned_per_hour=PLANNED_BUDGET_PER_HOUR,
    ),
    tiles=BASEMAP_DE,
)
