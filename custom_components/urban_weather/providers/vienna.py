"""GeoSphere Austria TAWES weather stations within Vienna."""

from __future__ import annotations

from datetime import timedelta
from typing import TYPE_CHECKING, Any

from custom_components.urban_weather.const import Field, NetworkAccess
from custom_components.urban_weather.provider import ApiError, Network, RequestLimits

from .common import (
    OPENSTREETMAP,
    async_get_json,
    is_number,
    latest_observation_time,
    parse_timestamp,
)
from .geojson import GeoJsonFeed, GeoJsonProvider

if TYPE_CHECKING:
    from datetime import datetime

FIELDS = {
    "TL": Field.TEMPERATURE,
    "RF": Field.HUMIDITY,
    "FF": Field.WIND_SPEED,
    "DD": Field.WIND_DIRECTION,
    "P": Field.PRESSURE,
    "RR": Field.PRECIPITATION,
}
STATIONS = ("11034", "11035", "11040", "11042", "11044", "11080", "11090")
NAMES = dict(
    zip(
        STATIONS,
        (
            "Innere Stadt",
            "Hohe Warte",
            "Unterlaa",
            "Stammersdorf",
            "Jubiläumswarte",
            "Mariabrunn",
            "Donaufeld",
        ),
        strict=True,
    )
)
# How long the station list remembers a silent station or sensor; after that it counts
# as removed.
KEPT_FOR = timedelta(days=3)
FEED = GeoJsonFeed(
    station_id="station",
    station_name="name",
    timestamp="time",
    # A station reports null for a value it did not deliver in time.
    keep_known_for=KEPT_FOR,
)
PARAMS = {
    "station_ids": ",".join(STATIONS),
    "parameters": ",".join(FIELDS),
    "output_format": "geojson",
}
# RR is the amount of ten minutes.
PRECIPITATION_INTERVALS_PER_HOUR = 6
# Far below the documented limit, but above the planned budget, so a location can send
# its first request right after a restart.
PER_HOUR = 8
PLANNED_BUDGET_PER_HOUR = 6
VIENNA = Network(
    id="vienna",
    name="GeoSphere Austria Wien",
    operator="GeoSphere Austria",
    area="Wien",
    endpoint="https://dataset.api.hub.geosphere.at/v1/station/current/tawes-v1-10min",
    fields=FIELDS,
    attribution="GeoSphere Austria, CC BY 4.0",
    access=NetworkAccess.OPEN,
    limits=RequestLimits(
        ((2, 600), (PER_HOUR, 3600)),
        ((2, 900), (4, 3600)),
        PER_HOUR,
        PLANNED_BUDGET_PER_HOUR,
    ),
    tiles=OPENSTREETMAP,
)


def observations(payload: Any, latest: datetime) -> list[dict[str, Any]]:
    """Flatten the feed's aligned timestamps and parameter arrays."""
    if not isinstance(payload, dict) or payload.get("type") != "FeatureCollection":
        msg = "Unexpected Vienna GeoJSON format"
        raise ApiError(msg)
    times, features = payload.get("timestamps"), payload.get("features")
    if not isinstance(times, list) or not isinstance(features, list):
        msg = "Missing Vienna timestamps or features"
        raise ApiError(msg)
    rows = []
    for feature in features:
        props = feature.get("properties") if isinstance(feature, dict) else None
        if not isinstance(props, dict):
            continue
        station = props.get("station")
        params = props.get("parameters")
        if (
            not isinstance(station, str)
            or station not in NAMES
            or not isinstance(params, dict)
        ):
            continue
        for index, value in enumerate(times):
            timestamp = parse_timestamp(value)
            if timestamp is None or timestamp > latest:
                continue
            row = {
                "station": station,
                "time": timestamp.isoformat(),
                "name": NAMES[station],
            }
            for key in FIELDS:
                param = params.get(key)
                series = param.get("data") if isinstance(param, dict) else None
                if (
                    isinstance(series, list)
                    and index < len(series)
                    and is_number(series[index])
                ):
                    row[key] = series[index]
                    if key == "RR":
                        row[key] *= PRECIPITATION_INTERVALS_PER_HOUR
            rows.append({"geometry": feature.get("geometry"), "properties": row})
    return rows


class ViennaProvider(GeoJsonProvider):
    """Read the fixed list of city stations with a single timeseries request."""

    async def _async_features(
        self,
        look_back: timedelta | None,  # noqa: ARG002
    ) -> list[dict[str, Any]]:
        url = self.network.endpoint
        data = await async_get_json(
            self._session, url, "Vienna TAWES GeoJSON", params=PARAMS
        )
        return observations(data, latest_observation_time())
