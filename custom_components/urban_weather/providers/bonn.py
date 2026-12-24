"""Climate stations of the Bonn Urban Data Platform."""

from __future__ import annotations

import csv
from datetime import timedelta
from io import StringIO
from typing import TYPE_CHECKING, Any

from custom_components.urban_weather.const import Field, NetworkAccess
from custom_components.urban_weather.provider import ApiError, Network, RequestLimits

from .common import BASEMAP_DE, async_get_text, latest_observation_time, parse_timestamp
from .geojson import GeoJsonFeed, GeoJsonProvider
from .muenster import parse_value

if TYPE_CHECKING:
    from datetime import datetime

FIELDS = {
    "temperature [°C]": Field.TEMPERATURE,
    "humidity [%]": Field.HUMIDITY,
    "pressure [hPa]": Field.PRESSURE,
}
ID = "sensor_name"
TIME = "timestamp"
LAT = "latitude"
LON = "longitude"
FEED = GeoJsonFeed(
    station_id=ID,
    station_name=ID,
    timestamp=TIME,
    parse_value=parse_value,
    keep_known_for=timedelta(days=3),
)
# No limits are documented. Above the planned budget, so a location can send its first
# request right after a restart.
PER_HOUR = 6
PLANNED_BUDGET_PER_HOUR = 4
MAX_LATITUDE = 90
MAX_LONGITUDE = 180
BONN = Network(
    id="bonn",
    name="Klimamessnetz Bonn",
    operator="Bundesstadt Bonn",
    area="Bonn",
    endpoint="https://storage.udp.bonn.de/public/klimasensoren/downloads/klimasensoren-15min.csv",
    fields=FIELDS,
    attribution="Datengrundlage: Bundesstadt Bonn, www.bonn.de",
    access=NetworkAccess.OPEN,
    limits=RequestLimits(
        ((2, 900), (PER_HOUR, 3600)),
        ((2, 900), (4, 3600)),
        PER_HOUR,
        PLANNED_BUDGET_PER_HOUR,
    ),
    tiles=BASEMAP_DE,
    max_age=timedelta(hours=1),
)


def csv_features(text: str, latest: datetime) -> list[dict[str, Any]]:
    """Read valid station positions and observation times from the current export."""
    try:
        reader = csv.DictReader(StringIO(text))
        columns = set(reader.fieldnames or ())
        rows = list(reader)
    except csv.Error as err:
        # E.g. an error page on one long line.
        msg = f"Invalid Bonn station CSV: {err}"
        raise ApiError(msg) from err
    if not {ID, TIME, LAT, LON, *FIELDS} <= columns:
        msg = "Unexpected Bonn station CSV header"
        raise ApiError(msg)
    features = []
    for row in rows:
        station = (row[ID] or "").strip()
        timestamp = parse_timestamp(row[TIME])
        latitude, longitude = parse_value(row, LAT), parse_value(row, LON)
        if (
            not station
            or timestamp is None
            or timestamp > latest
            or latitude is None
            or not -MAX_LATITUDE <= latitude <= MAX_LATITUDE
            or longitude is None
            or not -MAX_LONGITUDE <= longitude <= MAX_LONGITUDE
        ):
            continue
        row[ID] = station
        features.append(
            {
                "geometry": {"type": "Point", "coordinates": [longitude, latitude]},
                "properties": row,
            }
        )
    return features


class BonnProvider(GeoJsonProvider):
    """Reuse station parsing and caching for the CSV with a row per station."""

    async def _async_features(
        self,
        look_back: timedelta | None,  # noqa: ARG002
    ) -> list[dict[str, Any]]:
        url = self.network.endpoint
        return csv_features(
            await async_get_text(self._session, url, "Bonn station CSV", "utf-8-sig"),
            latest_observation_time(),
        )
