"""
Cities of the weather stations of GeoSphere Austria (dataset TAWES).

The service returns the current values of the requested stations in one response. Each
city is a network with a fixed list of its stations; all cities share the documented
limits, which apply per IP address.
"""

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
    from collections.abc import Mapping
    from datetime import datetime

    import aiohttp

FIELDS = {
    "TL": Field.TEMPERATURE,
    "RF": Field.HUMIDITY,
    "FF": Field.WIND_SPEED,
    "DD": Field.WIND_DIRECTION,
    "P": Field.PRESSURE,
    "RR": Field.PRECIPITATION,
}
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
# Single stations deliver up to about 50 minutes late.
MAX_AGE = timedelta(minutes=60)
# RR is the amount of ten minutes.
PRECIPITATION_INTERVALS_PER_HOUR = 6
# Far below the documented limit, but above the planned budget, so a location can send
# its first request right after a restart.
PER_HOUR = 8
PLANNED_BUDGET_PER_HOUR = 6


def city_network(network_id: str, *, name: str, area: str) -> Network:
    """Return the network of a city; only its names differ."""
    return Network(
        id=network_id,
        name=name,
        operator="GeoSphere Austria",
        area=area,
        endpoint=(
            "https://dataset.api.hub.geosphere.at/v1/station/current/tawes-v1-10min"
        ),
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
        max_age=MAX_AGE,
    )


def observations(
    payload: Any, names: Mapping[str, str], latest: datetime
) -> list[dict[str, Any]]:
    """Flatten the aligned timestamps and arrays of the stations in `names`."""
    if not isinstance(payload, dict) or payload.get("type") != "FeatureCollection":
        msg = "Unexpected GeoSphere GeoJSON format"
        raise ApiError(msg)
    times, features = payload.get("timestamps"), payload.get("features")
    if not isinstance(times, list) or not isinstance(features, list):
        msg = "Missing GeoSphere timestamps or features"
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
            or station not in names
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
                "name": names[station],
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


class GeoSphereProvider(GeoJsonProvider):
    """Read the fixed list of a city's stations with a single request."""

    def __init__(
        self, network: Network, names: Mapping[str, str], session: aiohttp.ClientSession
    ) -> None:
        """Use the shared client session; `names` maps the station ids to names."""
        super().__init__(network, FEED, session)
        self._names = names

    async def _async_features(
        self,
        look_back: timedelta | None,  # noqa: ARG002
    ) -> list[dict[str, Any]]:
        params = {
            "station_ids": ",".join(self._names),
            "parameters": ",".join(self.network.fields),
            "output_format": "geojson",
        }
        data = await async_get_json(
            self._session, self.network.endpoint, "TAWES GeoJSON", params=params
        )
        return observations(data, self._names, latest_observation_time())
