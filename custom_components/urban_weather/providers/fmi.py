"""
City weather monitoring networks of the Finnish Meteorological Institute (FMI).

FMI's SmartMet timeseries service returns the values of a network's stations as rows
of station id, UTC time and values; a station's parameters can arrive in separate
rows, the others `NULL`. Stations are selected by id only (`bbox` and `fmisid` return
nothing for these producers). The station list with positions and names is the JSON
file of FMI's map app, one per city, which lists more stations than send values, so
the station list also asks which stations measured recently.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import timedelta
from typing import TYPE_CHECKING, Any

from custom_components.urban_weather.const import LOGGER, Field
from custom_components.urban_weather.provider import (
    ApiError,
    ApiSensor,
    BulkProvider,
    Measurement,
)
from custom_components.urban_weather.stations import Station, pick_sensor

from .common import OLDEST, async_get_json, is_number, parse_timestamp

if TYPE_CHECKING:
    from collections.abc import Collection, Mapping
    from datetime import datetime

    import aiohttp

    from custom_components.urban_weather.provider import Network

# Name of a value in the response (a key of the network's fields) -> FMI parameter.
PARAMETERS = {"temperature": "TA", "relativehumidity": "RH"}
STATION_ID = "station_id"
TIME = "utctime"

# The station list keeps the stations that measured within this window; the
# measurements are the newest values within the shorter one.
STATION_LIST_WINDOW = timedelta(hours=3)
MEASUREMENT_WINDOW = timedelta(minutes=30)

# GeoJSON-style positions are [longitude, latitude].
POSITION_LENGTH = 2


@dataclass(frozen=True, slots=True)
class FmiCity:
    """A city of the FMI city weather monitoring: its producer and station list."""

    producer: str
    # The map app's station list (JSON array of markers).
    markers: str


def _rows(payload: Any) -> list[dict[str, Any]]:
    if not isinstance(payload, list):
        msg = "Unexpected timeseries format"
        raise ApiError(msg)
    return [row for row in payload if isinstance(row, dict)]


def _station_id(item: Mapping[str, Any]) -> str:
    value = item.get(STATION_ID)
    return str(value) if is_number(value) and value > 0 else ""


def _time(row: Mapping[str, Any]) -> datetime:
    return parse_timestamp(row.get(TIME)) or OLDEST


def _position(marker: Mapping[str, Any]) -> tuple[float, float] | None:
    coordinates = marker.get("coordinates")
    if (
        not isinstance(coordinates, list)
        or len(coordinates) < POSITION_LENGTH
        or not all(is_number(value) for value in coordinates[:POSITION_LENGTH])
    ):
        return None
    longitude, latitude = coordinates[:POSITION_LENGTH]
    return float(latitude), float(longitude)


def _text(marker: Mapping[str, Any], *keys: str) -> str:
    """Return the first non-empty text of the keys."""
    for key in keys:
        value = marker.get(key)
        if isinstance(value, str | int) and str(value).strip():
            return str(value).strip()
    return ""


def window(look_back: timedelta) -> str:
    """Return a relative start time of the timeseries service (`-30m`)."""
    return f"-{int(look_back.total_seconds() // 60)}m"


def measured_fields(
    rows: list[dict[str, Any]], fields: Mapping[str, Field]
) -> dict[str, list[str]]:
    """Return the names of the values each station sent at least once, by station."""
    measured: dict[str, set[str]] = {}
    for row in rows:
        station_id = _station_id(row)
        if not station_id:
            continue
        names = {name for name in fields if is_number(row.get(name))}
        if names:
            measured.setdefault(station_id, set()).update(names)
    return {station_id: sorted(names) for station_id, names in measured.items()}


def build_stations(
    payload: Mapping[str, Any], city: FmiCity, fields: Mapping[str, Field]
) -> list[Station]:
    """
    Return a station for each marker of the city's producer that measured recently.

    The station is a sensor of its own providing the values it sent within the
    station list window.
    """
    markers = payload.get("markers")
    measured = payload.get("measured")
    if not isinstance(markers, list) or not isinstance(measured, dict):
        msg = "Unexpected station list format"
        raise ApiError(msg)
    stations: dict[str, Station] = {}
    for marker in markers:
        if not isinstance(marker, dict) or marker.get("producer") != city.producer:
            continue
        station_id = _station_id(marker)
        position = _position(marker)
        names = measured.get(station_id)
        if not station_id or position is None or not isinstance(names, list):
            LOGGER.debug("Skipping marker without id, position or values: %s", marker)
            continue
        if station_id in stations:
            continue
        # The English and Swedish names of some markers have broken umlauts.
        name = _text(marker, "name_fi", "name_en")
        sensor = ApiSensor(
            id=station_id,
            name=name or station_id,
            latitude=position[0],
            longitude=position[1],
            parameters=frozenset(fields[n] for n in names if n in fields),
        )
        temperature = pick_sensor([sensor], Field.TEMPERATURE)
        if temperature is None:
            continue
        stations[station_id] = Station(
            code=_text(marker, "station_code") or station_id,
            latitude=position[0],
            longitude=position[1],
            temperature_sensor=temperature,
            wind_sensor=None,
            district=None,
            lcz=None,
            lcz_source=None,
            zone=None,
            height_above_ground=None,
            temperature_height=None,
            name=name or None,
        )
    return list(stations.values())


def parse_measurements(
    rows: list[dict[str, Any]], fields: Mapping[str, Field]
) -> dict[str, list[Measurement]]:
    """
    Return the latest measurement by station id.

    Each value is the newest one of the station that is not `NULL`, as the values can
    arrive in separate rows; the measurement has the time of the newest value.
    """
    times: dict[str, datetime] = {}
    values: dict[str, dict[str, float]] = {}
    for row in sorted(rows, key=_time, reverse=True):
        station_id = _station_id(row)
        timestamp = parse_timestamp(row.get(TIME))
        if not station_id or timestamp is None:
            continue
        found = {
            mapped: float(row[name])
            for name, mapped in fields.items()
            if is_number(row.get(name))
        }
        if not found:
            continue
        times.setdefault(station_id, timestamp)
        station_values = values.setdefault(station_id, {})
        for key, value in found.items():
            station_values.setdefault(key, value)
    return {
        station_id: [Measurement(timestamp=times[station_id], values=station_values)]
        for station_id, station_values in values.items()
    }


class FmiProvider(BulkProvider):
    """One timeseries request for the measurements of all used stations."""

    def __init__(
        self, network: Network, city: FmiCity, session: aiohttp.ClientSession
    ) -> None:
        """Use the shared client session; `network.endpoint` is the timeseries URL."""
        super().__init__(network)
        self.city = city
        self._session = session

    async def async_get_station_payload(self) -> dict[str, Any]:
        """Return the city's markers and the values each station sent recently."""
        markers = await async_get_json(self._session, self.city.markers, "stations")
        if not isinstance(markers, list):
            msg = "Unexpected station list format"
            raise ApiError(msg)
        station_ids = {
            _station_id(marker)
            for marker in markers
            if isinstance(marker, dict) and marker.get("producer") == self.city.producer
        } - {""}
        rows = await self._async_rows(station_ids, STATION_LIST_WINDOW)
        return {
            "markers": markers,
            "measured": measured_fields(rows, self.network.fields),
        }

    def build_stations(self, payload: dict[str, Any]) -> list[Station]:
        """Turn the stored markers into stations."""
        return build_stations(payload, self.city, self.network.fields)

    async def async_get_all_measurements(
        self, sensors: Collection[ApiSensor]
    ) -> dict[str, list[Measurement]]:
        """Return the latest measurement of the used stations (none without)."""
        if not sensors:
            return {}
        rows = await self._async_rows(
            {sensor.id for sensor in sensors}, MEASUREMENT_WINDOW
        )
        return parse_measurements(rows, self.network.fields)

    async def _async_rows(
        self, station_ids: Collection[str], look_back: timedelta
    ) -> list[dict[str, Any]]:
        """Request the rows of these stations within the last `look_back`."""
        if not station_ids:
            return []
        names = [f"{PARAMETERS[name]} as {name}" for name in self.network.fields]
        params = {
            "producer": self.city.producer,
            "format": "json",
            "tz": "UTC",
            "timeformat": "sql",
            "missingtext": "NULL",
            # Default precision rounds the temperature to whole degrees.
            "precision": "double",
            "station_id": ",".join(sorted(station_ids)),
            "param": ",".join([STATION_ID, TIME, *names]),
            "starttime": window(look_back),
        }
        url = self.network.endpoint
        return _rows(await async_get_json(self._session, url, url, params=params))
