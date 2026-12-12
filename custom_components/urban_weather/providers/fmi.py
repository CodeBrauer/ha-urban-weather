"""
City weather monitoring networks of the Finnish Meteorological Institute (FMI).

FMI's SmartMet timeseries service returns the values of a network's stations as rows
of station id, UTC time and values; a station's parameters can arrive in separate
rows, the others `NULL`. Stations are selected by id only (`bbox` and `fmisid` return
nothing for these producers). The station list with positions and names is the JSON
file of FMI's map app, one per city, which lists more stations than send values, so
the station list also asks which stations measured recently. A station stays listed
for a while after it falls silent, so a short gap does not remove it.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import timedelta
from typing import TYPE_CHECKING, Any

from homeassistant.util import dt as dt_util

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
# A station silent at a refresh of the station list stays listed this long after its
# last value; markers that never send stay out.
SILENT_STATION_KEPT = timedelta(days=3)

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
    """Return a positive station id (a number, or digits as text), else ""."""
    value = item.get(STATION_ID)
    if isinstance(value, str):
        value = value.strip()
        return value if value.isdigit() and int(value) > 0 else ""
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


def recent_stations(
    rows: list[dict[str, Any]], fields: Mapping[str, Field]
) -> dict[str, dict[str, Any]]:
    """
    Return the stations that sent values, by station id.

    Each with the time of its newest value (`last_seen`) and the names of the values
    it sent at least once (`values`).
    """
    last_seen: dict[str, datetime] = {}
    measured: dict[str, set[str]] = {}
    for row in rows:
        station_id = _station_id(row)
        timestamp = parse_timestamp(row.get(TIME))
        names = {name for name in fields if is_number(row.get(name))}
        if not station_id or timestamp is None or not names:
            continue
        measured.setdefault(station_id, set()).update(names)
        last_seen[station_id] = max(timestamp, last_seen.get(station_id, timestamp))
    return {
        station_id: {
            "last_seen": last_seen[station_id].isoformat(),
            "values": sorted(names),
        }
        for station_id, names in measured.items()
    }


def keep_silent_stations(
    previous: Mapping[str, Any] | None, fresh: dict[str, Any], now: datetime
) -> dict[str, Any]:
    """
    Return the fresh station payload with the recently silent stations of the old one.

    A station of the previous payload that sent nothing in the station list window is
    kept while its last value is at most SILENT_STATION_KEPT old. Only the values are
    merged, not the markers: a station whose marker is gone drops out at once.
    """
    old = previous.get("stations") if previous else None
    if not isinstance(old, dict):
        return fresh
    kept = {}
    for station_id, entry in old.items():
        seen = entry.get("last_seen") if isinstance(entry, dict) else None
        last_seen = parse_timestamp(seen) if seen else None
        if last_seen and now - last_seen <= SILENT_STATION_KEPT:
            kept[station_id] = entry
    return {**fresh, "stations": {**kept, **fresh["stations"]}}


def build_stations(
    payload: Mapping[str, Any], city: FmiCity, fields: Mapping[str, Field]
) -> list[Station]:
    """
    Return a station for each marker of the city's producer that measured recently.

    The station is a sensor of its own providing the values it sent.
    """
    markers = payload.get("markers")
    recent = payload.get("stations")
    if not isinstance(markers, list) or not isinstance(recent, dict):
        msg = "Unexpected station list format"
        raise ApiError(msg)
    stations: dict[str, Station] = {}
    for marker in markers:
        if not isinstance(marker, dict) or marker.get("producer") != city.producer:
            continue
        station_id = _station_id(marker)
        position = _position(marker)
        entry = recent.get(station_id)
        names = entry.get("values") if isinstance(entry, dict) else None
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
    Return the measurements by station id, newest first: one per row with values.

    Each measurement holds the station's newest value of each field that is not
    `NULL` up to its row's time, as the values can arrive in separate rows. The
    older measurements let the aggregation fall back when a newer value is not
    plausible.
    """
    measurements: dict[str, list[Measurement]] = {}
    newest: dict[str, dict[str, float]] = {}
    for row in sorted(rows, key=_time):
        station_id = _station_id(row)
        timestamp = parse_timestamp(row.get(TIME))
        found: dict[str, float] = {
            mapped: float(row[name])
            for name, mapped in fields.items()
            if is_number(row.get(name))
        }
        if not station_id or timestamp is None or not found:
            continue
        values = newest[station_id] = {**newest.get(station_id, {}), **found}
        measurements.setdefault(station_id, []).insert(
            0, Measurement(timestamp=timestamp, values=values)
        )
    return measurements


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
        markers = await async_get_json(
            self._session, self.city.markers, self.city.markers
        )
        if not isinstance(markers, list):
            msg = "Unexpected station list format"
            raise ApiError(msg)
        station_ids = {
            _station_id(marker)
            for marker in markers
            if isinstance(marker, dict)
            and marker.get("producer") == self.city.producer
            and _position(marker) is not None
        } - {""}
        rows = await self._async_rows(station_ids, STATION_LIST_WINDOW)
        stations = {
            station_id: data
            for station_id, data in recent_stations(rows, self.network.fields).items()
            if station_id in station_ids
        }
        if not stations:
            msg = "No stations with recent measurements in the FMI response"
            raise ApiError(msg)
        return {"markers": markers, "stations": stations}

    def merge_station_payloads(
        self, previous: dict[str, Any] | None, fresh: dict[str, Any]
    ) -> dict[str, Any]:
        """Keep the stations that fell silent recently (see SILENT_STATION_KEPT)."""
        return keep_silent_stations(previous, fresh, dt_util.utcnow())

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
