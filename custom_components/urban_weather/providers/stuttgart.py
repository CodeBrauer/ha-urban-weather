"""
Meteorological stations of the city of Stuttgart.

Run by the Landeshauptstadt Stuttgart, Amt für Umweltschutz (Stadtklimatologie). The
ArcGIS Online FeatureServer behind the city's climate dashboard holds the latest values
of each station in layer 0; a query returns them as GeoJSON. The service is not
documented and states no licence. It allows edits, so the integration only ever sends
queries (GET).
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from custom_components.urban_weather.const import Field, NetworkAccess
from custom_components.urban_weather.provider import Network, RequestLimits

from .common import BASEMAP_DE, parse_local_time
from .geojson import GeoJsonFeed

# `Luftdruck` is the pressure at the station, not reduced to sea level.
FIELDS: dict[str, Field] = {
    "Temperatur": Field.TEMPERATURE,
    "Feuchtigke": Field.HUMIDITY,
    "Taupunkt": Field.DEW_POINT,
    "Luftdruck": Field.PRESSURE,
    "Regen": Field.PRECIPITATION,
    "Windge": Field.WIND_SPEED,
    "Windboe": Field.WIND_GUST,
    "Windrich": Field.WIND_DIRECTION,
}

# `Regen` is the amount of the last 10 minutes in mm.
TEN_MINUTE_INTERVALS_PER_HOUR = 6

# `Zeit` is local time like `20261201195000`.
TIMEZONE = ZoneInfo("Europe/Berlin")
TIME_FORMAT = "%Y%m%d%H%M%S"

# Values of 10 minutes are uploaded hourly, so the newest value is up to about
# 1.5 hours old.
MAX_AGE = timedelta(hours=2)

# How long the station list remembers a silent station or sensor; after that it counts
# as removed.
KEPT_FOR = timedelta(days=3)


def parse_time(value: Any) -> datetime | None:
    """Return a time like `20261201195000` (Berlin time) as aware time, else None."""
    try:
        naive = datetime.strptime(str(value), TIME_FORMAT)  # noqa: DTZ007
    except ValueError:
        return None
    return parse_local_time(naive, TIMEZONE)


FEED = GeoJsonFeed(
    station_id="Abk",
    station_name="NAME",
    timestamp="Zeit",
    params={
        "where": "1=1",
        "outFields": "Abk,NAME,Zeit," + ",".join(FIELDS),
        "f": "geojson",
    },
    parse_time=parse_time,
    # A sensor that reports null for a while keeps its station and its values.
    keep_known_for=KEPT_FOR,
    factors={"Regen": TEN_MINUTE_INTERVALS_PER_HOUR},  # mm per 10 minutes -> mm/h
)

# No limits are documented. Values are uploaded hourly and one request returns all
# stations, so a refresh every 15 minutes is enough. The cap is the integration's own,
# like for Dresden.
MEASUREMENT_LIMITS = ((2, 60), (24, 3600))
STATION_LIST_LIMITS = ((2, 900), (4, 3600))
PER_HOUR = 24
PLANNED_BUDGET_PER_HOUR = 12

STUTTGART = Network(
    id="stuttgart",
    name="Stadtklima Stuttgart",
    operator="Landeshauptstadt Stuttgart, Amt für Umweltschutz",
    area="Stuttgart",
    endpoint=(
        "https://services-eu1.arcgis.com/dNGo5dqwfogaqfOW/arcgis/rest/services/"
        "UploadMessungen/FeatureServer/0/query"
    ),
    fields=FIELDS,
    attribution="© Landeshauptstadt Stuttgart, Amt für Umweltschutz",
    access=NetworkAccess.UNOFFICIAL,
    limits=RequestLimits(
        measurements=MEASUREMENT_LIMITS,
        station_list=STATION_LIST_LIMITS,
        per_hour=PER_HOUR,
        planned_per_hour=PLANNED_BUDGET_PER_HOUR,
    ),
    tiles=BASEMAP_DE,
    max_age=MAX_AGE,
)
