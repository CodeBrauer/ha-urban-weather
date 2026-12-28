"""
Netatmo Weathermap: private weather stations, read with the user's own account.

Not tied to a city: a hub reads the stations of an area around its locations. The API
thins out its answer for a large box, so the station list comes from several boxes and
the measurements from small boxes around the chosen stations.

Pressure is left out: Netatmo reduces it to sea level, the other networks deliver the
station pressure. Rain and wind are not read.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from itertools import combinations
from typing import TYPE_CHECKING, Any, NamedTuple

from homeassistant.util import dt as dt_util

from custom_components.urban_weather.const import LOGGER, Field, NetworkAccess
from custom_components.urban_weather.geo import distance_m
from custom_components.urban_weather.provider import (
    ApiConnectionError,
    ApiError,
    ApiSensor,
    BulkProvider,
    Measurement,
    Network,
    RequestLimits,
)
from custom_components.urban_weather.stations import Station

from .common import (
    OPENSTREETMAP,
    is_number,
    latest_observation_time,
    parse_epoch_ms,
)
from .netatmo_account import PUBLIC_DATA_URL, REQUESTS_PER_HOUR

if TYPE_CHECKING:
    from collections.abc import Collection, Iterable, Mapping

    from custom_components.urban_weather.provider import Area

    from .netatmo_account import NetatmoAccount

FIELDS: dict[str, Field] = {
    "temperature": Field.TEMPERATURE,
    "humidity": Field.HUMIDITY,
}

# Stations drop out of the answer for hours; the list keeps them this long.
SILENT_STATION_KEPT = timedelta(days=3)

# Station list: 2 x 2 boxes around the centre of the area, each about 4 km wide, then
# the whole area.
LIST_BOX_HEIGHT_DEG = 0.036
LIST_BOX_WIDTH_DEG = 0.055
# Measurements: at most this many boxes around the chosen stations. Stations further
# apart than MAX_BOX_M share a box only if there would be more boxes otherwise.
MAX_BOXES = 3
MAX_BOX_M = 4000
BOX_MARGIN_DEG = 0.002

# Refreshes of an area; the requests themselves count towards the account
# (ACCOUNT_LIMITS), whatever the number of areas.
REFRESH_LIMITS = ((1, 60), (12, 3600))
STATION_LIST_LIMITS = ((2, 900), (4, 3600))
# MAX_BOXES requests with the shortest update interval of 10 minutes.
PLANNED_BUDGET_PER_HOUR = 18

NETATMO = Network(
    id="netatmo",
    name="Netatmo Weathermap",
    operator="Netatmo",
    area="Netatmo Weathermap",
    endpoint=PUBLIC_DATA_URL,
    fields=FIELDS,
    attribution="Netatmo Weathermap (weathermap.netatmo.com)",
    access=NetworkAccess.OWN_CREDENTIALS,
    limits=RequestLimits(
        measurements=REFRESH_LIMITS,
        station_list=STATION_LIST_LIMITS,
        per_hour=REQUESTS_PER_HOUR,
        planned_per_hour=PLANNED_BUDGET_PER_HOUR,
    ),
    tiles=OPENSTREETMAP,
    crowd_sourced=True,
    experimental=True,
    recommend_several=True,
)


class Box(NamedTuple):
    """A bounding box in degrees."""

    west: float
    south: float
    east: float
    north: float

    def union(self, other: Box) -> Box:
        """Return the box around both boxes."""
        return Box(
            min(self.west, other.west),
            min(self.south, other.south),
            max(self.east, other.east),
            max(self.north, other.north),
        )

    @property
    def extent_m(self) -> float:
        """Return the length of the longer side in metres."""
        return max(
            distance_m(self.south, self.west, self.north, self.west),
            distance_m(self.south, self.west, self.south, self.east),
        )

    def params(self) -> dict[str, str]:
        """Return the request parameters."""
        return {
            "lat_ne": f"{self.north:.4f}",
            "lon_ne": f"{self.east:.4f}",
            "lat_sw": f"{self.south:.4f}",
            "lon_sw": f"{self.west:.4f}",
        }


def list_boxes(area: Area) -> list[Box]:
    """Return the boxes of the station list, densest around the centre of the area."""
    inner = [
        Box(west, south, west + LIST_BOX_WIDTH_DEG, south + LIST_BOX_HEIGHT_DEG)
        for south in (area.latitude - LIST_BOX_HEIGHT_DEG, area.latitude)
        for west in (area.longitude - LIST_BOX_WIDTH_DEG, area.longitude)
    ]
    return [*inner, Box(*area.bbox())]


def measurement_boxes(sensors: Iterable[ApiSensor]) -> list[Box]:
    """
    Return at most MAX_BOXES boxes around the sensors.

    The two boxes with the smallest common box are joined until none fit together.
    """
    boxes = [Box(s.longitude, s.latitude, s.longitude, s.latitude) for s in sensors]
    while len(boxes) > 1:
        first, second = min(
            combinations(boxes, 2), key=lambda pair: pair[0].union(pair[1]).extent_m
        )
        joined = first.union(second)
        if len(boxes) <= MAX_BOXES and joined.extent_m > MAX_BOX_M:
            break
        boxes.remove(first)
        boxes.remove(second)
        boxes.append(joined)
    return [
        Box(
            box.west - BOX_MARGIN_DEG,
            box.south - BOX_MARGIN_DEG,
            box.east + BOX_MARGIN_DEG,
            box.north + BOX_MARGIN_DEG,
        )
        for box in boxes
    ]


def _position(station: Mapping[str, Any]) -> tuple[float, float] | None:
    place = station.get("place")
    location = place.get("location") if isinstance(place, dict) else None
    match location:
        case [longitude, latitude, *_] if is_number(longitude) and is_number(latitude):
            return latitude, longitude
    return None


def _latest_row(module: Any, now: datetime) -> tuple[datetime, dict[str, Any]] | None:
    """Return the time and the values by type of a module's newest usable row."""
    if not isinstance(module, dict):
        return None
    types, rows = module.get("type"), module.get("res")
    if not isinstance(types, list) or not isinstance(rows, dict):
        return None
    latest = latest_observation_time(now)
    usable = [
        (timestamp, dict(zip(types, values, strict=False)))
        for epoch, values in rows.items()
        if isinstance(values, list)
        and str(epoch).isdecimal()
        and (timestamp := parse_epoch_ms(int(epoch) * 1000))
        and timestamp <= latest
    ]
    return max(usable, key=lambda row: row[0], default=None)


def parse_station(station: Mapping[str, Any], now: datetime) -> Measurement | None:
    """Return the newest temperature of a station with the values measured with it."""
    modules = station.get("measures")
    newest: Measurement | None = None
    for module in modules.values() if isinstance(modules, dict) else ():
        row = _latest_row(module, now)
        if row is None or not is_number(row[1].get("temperature")):
            continue
        if newest is None or row[0] > newest.timestamp:
            values = {
                field.value: float(value)
                for key, field in FIELDS.items()
                if is_number(value := row[1].get(key))
            }
            newest = Measurement(row[0], values)
    return newest


def station_payload(
    stations: Iterable[Mapping[str, Any]], area: Area, now: datetime
) -> dict[str, Any]:
    """Return the stations to store: those of the area with a recent temperature."""
    listed = {}
    for station in stations:
        position = _position(station)
        measurement = parse_station(station, now)
        if (
            position is None
            or not area.contains(*position)
            or measurement is None
            or now - measurement.timestamp > SILENT_STATION_KEPT
        ):
            continue
        city = station["place"].get("city")
        listed[station["_id"]] = {
            "id": station["_id"],
            "name": city if isinstance(city, str) else None,
            "latitude": position[0],
            "longitude": position[1],
            "fields": sorted(measurement.values),
            "last_seen": measurement.timestamp.isoformat(),
        }
    return {"stations": list(listed.values())}


class NetatmoProvider(BulkProvider):
    """The stations of one area, with their latest values."""

    retries_requests = True

    def __init__(self, network: Network, area: Area, account: NetatmoAccount) -> None:
        """Keep the area and the account."""
        super().__init__(network)
        self.area = area
        self._account = account

    def check_access(self) -> None:
        """Raise AccountError if the account cannot be used."""
        self._account.check_access()

    async def _async_get_stations(self, box: Box) -> list[dict[str, Any]]:
        body = await self._account.async_get_public_data(box.params())
        stations = body.get("body") if isinstance(body, dict) else None
        if not isinstance(stations, list):
            msg = "Unexpected Netatmo response"
            raise ApiError(msg)
        known = [
            station
            for station in stations
            if isinstance(station, dict) and isinstance(station.get("_id"), str)
        ]
        # Without this, a changed format would look like an area without stations.
        if stations and not any("measures" in station for station in known):
            msg = "Netatmo stations without ids or measurements"
            raise ApiError(msg)
        return known

    async def _async_get_boxes(self, boxes: Iterable[Box]) -> list[dict[str, Any]]:
        """
        Return the stations of all boxes, one request after the other.

        Netatmo often fails for a moment, so a box may be missing as long as another
        one was read.
        """
        stations: list[dict[str, Any]] = []
        failure: ApiConnectionError | None = None
        read = False
        for box in boxes:
            try:
                stations += await self._async_get_stations(box)
                read = True
            except ApiConnectionError as err:
                LOGGER.debug("Skipping a box of the Netatmo area: %s", err)
                failure = err
        if failure and not read:
            raise failure
        return stations

    async def async_get_station_payload(self) -> dict[str, Any]:
        """Return the stations of the area that measured the temperature recently."""
        stations = await self._async_get_boxes(list_boxes(self.area))
        return station_payload(stations, self.area, dt_util.utcnow())

    def merge_station_payloads(
        self, previous: dict[str, Any] | None, fresh: dict[str, Any]
    ) -> dict[str, Any]:
        """Keep stations missing from the fresh list for SILENT_STATION_KEPT."""
        listed = {station["id"] for station in fresh["stations"]}
        cutoff = dt_util.utcnow() - SILENT_STATION_KEPT
        kept = [
            station
            for station in (previous or {}).get("stations", [])
            if station["id"] not in listed
            and datetime.fromisoformat(station["last_seen"]) >= cutoff
        ]
        return {"stations": [*fresh["stations"], *kept]}

    def build_stations(self, payload: dict[str, Any]) -> list[Station]:
        """Return a station per stored station."""
        return [
            Station(
                code=station["id"],
                latitude=station["latitude"],
                longitude=station["longitude"],
                temperature_sensor=ApiSensor(
                    id=station["id"],
                    name=station["id"],
                    latitude=station["latitude"],
                    longitude=station["longitude"],
                    parameters=frozenset(Field(field) for field in station["fields"]),
                ),
                wind_sensor=None,
                district=None,
                lcz=None,
                lcz_source=None,
                zone=None,
                height_above_ground=None,
                temperature_height=None,
                name=station["name"],
            )
            for station in payload["stations"]
        ]

    def requests_per_refresh(self, sensors: int) -> int:
        """Return the most requests a refresh can take; stations close by share one."""
        return min(sensors, MAX_BOXES)

    async def async_get_all_measurements(
        self, sensors: Collection[ApiSensor]
    ) -> dict[str, list[Measurement]]:
        """Return the latest values of the stations in the boxes around `sensors`."""
        stations = await self._async_get_boxes(measurement_boxes(sensors))
        now = dt_util.utcnow()
        return {
            station["_id"]: [measurement]
            for station in stations
            if (measurement := parse_station(station, now))
        }
