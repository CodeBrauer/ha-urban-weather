"""
Networks published as a dataset on an Opendatasoft portal (Explore API v2.1).

The dataset holds either one record per sensor with its latest measurement or a time
series of them; the newest record of a sensor is used. Both the station list and the
measurements come from the export endpoint, which returns all matching records in one
response (the records endpoint pages by 100). A time series needs a window for each
request, as the export returns the whole dataset otherwise.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from custom_components.urban_weather.const import LOGGER, STATION_OFFLINE_AFTER, Field
from custom_components.urban_weather.provider import (
    ApiError,
    ApiSensor,
    BulkProvider,
    Measurement,
)
from custom_components.urban_weather.stations import Station, pick_sensor

from .common import OLDEST, async_get_json, is_number, parse_timestamp

if TYPE_CHECKING:
    from collections.abc import Callable, Collection, Mapping
    from datetime import datetime, timedelta

    import aiohttp

    from custom_components.urban_weather.provider import Network

# Drops float artifacts of unit conversions (100.59 kPa x 10 = 1005.9000000000001).
CONVERTED_DIGITS = 6


@dataclass(frozen=True, slots=True)
class OpendatasoftDataset:
    """Where the sensors of a network are in an Opendatasoft dataset."""

    id: str
    # Field names of the sensor id, its station, a readable sensor name, the
    # position (geo_point_2d) and the time of the latest measurement.
    sensor_id: str
    station_id: str
    sensor_name: str
    position: str
    timestamp: str
    # Field name of a readable station name, shown with the station code.
    station_name: str | None = None
    # ODSQL condition selecting the records that are sensors the integration uses.
    where: str | None = None
    # Time series only: how far back the station list and the measurements look.
    # The station list wants a long window (sensors fall silent for days), the
    # measurements a short one, as it is requested often.
    station_window: timedelta | None = None
    measurement_window: timedelta | None = None
    # Field name -> factor to the unit of the integration.
    factors: Mapping[str, float] = field(default_factory=dict)
    # Conversions that depend on the sensor's reporting interval or error codes.
    converters: Mapping[str, Callable[[str, float], float | None]] = field(
        default_factory=dict
    )


def _records(payload: Any) -> list[dict[str, Any]]:
    if not isinstance(payload, list):
        msg = "Unexpected export format"
        raise ApiError(msg)
    return [record for record in payload if isinstance(record, dict)]


def _position(record: Mapping[str, Any], name: str) -> tuple[float, float] | None:
    position = record.get(name)
    if not isinstance(position, dict):
        return None
    latitude, longitude = position.get("lat"), position.get("lon")
    if not (is_number(latitude) and is_number(longitude)):
        return None
    return float(latitude), float(longitude)


def _has_values(record: Mapping[str, Any], fields: Mapping[str, Field]) -> bool:
    # Auxiliary fields alone must not hide an older station record.
    return any(
        is_number(record.get(name))
        for name, mapped in fields.items()
        if mapped in (Field.TEMPERATURE, Field.WIND_SPEED)
    )


def _newest_per_sensor(
    records: list[dict[str, Any]],
    dataset: OpendatasoftDataset,
    fields: Mapping[str, Field],
) -> list[dict[str, Any]]:
    """Return the newest record with a value of each sensor, newest first."""
    newest: dict[str, dict[str, Any]] = {}
    for record in sorted(
        records,
        key=lambda item: parse_timestamp(item.get(dataset.timestamp)) or OLDEST,
        reverse=True,
    ):
        sensor_id = str(record.get(dataset.sensor_id) or "").strip()
        if sensor_id not in newest and _has_values(record, fields):
            newest[sensor_id] = record
    return list(newest.values())


def build_stations(
    records: list[dict[str, Any]],
    dataset: OpendatasoftDataset,
    fields: Mapping[str, Field],
) -> list[Station]:
    """
    Group the sensor records of the station list by their station id.

    A sensor provides the mapped fields that have a value. Within a station the
    sensor with the most fields is used, on a tie the most recent one. Sensors
    silent for STATION_OFFLINE_AFTER are left out if their station has a current
    one, so a sensor that stopped sending does not shadow its replacement. Of a
    repeated sensor the newest record with a value is used.
    """
    by_station: dict[str, list[tuple[ApiSensor, datetime]]] = {}
    dated = [
        (parse_timestamp(record.get(dataset.timestamp)) or OLDEST, record)
        for record in records
    ]
    # The newest measurement stands for the time of the list (fresh or stored).
    listed_at = max((timestamp for timestamp, _ in dated), default=OLDEST)
    seen: set[str] = set()
    names: dict[str, str] = {}
    for timestamp, record in sorted(dated, key=lambda item: item[0], reverse=True):
        sensor_id = str(record.get(dataset.sensor_id) or "").strip()
        station_id = str(record.get(dataset.station_id) or "").strip()
        position = _position(record, dataset.position)
        if not sensor_id or not station_id or position is None:
            LOGGER.debug("Skipping record without id or position: %s", record)
            continue
        if sensor_id in seen or not _has_values(record, fields):
            continue
        seen.add(sensor_id)
        if dataset.station_name and record.get(dataset.station_name):
            names.setdefault(station_id, str(record[dataset.station_name]).strip())
        sensor = ApiSensor(
            id=sensor_id,
            name=str(record.get(dataset.sensor_name) or sensor_id).strip(),
            latitude=position[0],
            longitude=position[1],
            parameters=frozenset(
                mapped for name, mapped in fields.items() if is_number(record.get(name))
            ),
        )
        by_station.setdefault(station_id, []).append((sensor, timestamp))
    stations = []
    for code, members in by_station.items():
        sensors = _current(members, listed_at)
        temperature = pick_sensor(sensors, Field.TEMPERATURE)
        wind = pick_sensor(sensors, Field.WIND_SPEED)
        anchor = temperature or wind
        if anchor is None:
            continue
        stations.append(
            Station(
                code=code,
                latitude=anchor.latitude,
                longitude=anchor.longitude,
                temperature_sensor=temperature,
                wind_sensor=wind,
                district=None,
                lcz=None,
                lcz_source=None,
                zone=None,
                height_above_ground=None,
                temperature_height=None,
                name=names.get(code),
            )
        )
    return stations


def _current(
    members: list[tuple[ApiSensor, datetime]], listed_at: datetime
) -> list[ApiSensor]:
    current = [
        sensor
        for sensor, timestamp in members
        if listed_at - timestamp < STATION_OFFLINE_AFTER
    ]
    return current or [sensor for sensor, _ in members]


def _convert(value: float, factor: float | None) -> float:
    return round(value * factor, CONVERTED_DIGITS) if factor else value


def parse_measurements(
    records: list[dict[str, Any]],
    dataset: OpendatasoftDataset,
    fields: Mapping[str, Field],
) -> dict[str, list[Measurement]]:
    """Return the measurements by sensor id, newest first; undated ones are skipped."""
    measurements: dict[str, list[Measurement]] = {}
    for record in records:
        sensor_id = str(record.get(dataset.sensor_id) or "").strip()
        timestamp = parse_timestamp(record.get(dataset.timestamp))
        if not sensor_id or timestamp is None:
            continue
        values: dict[str, float] = {}
        for name, mapped in fields.items():
            if not is_number(record.get(name)):
                continue
            raw = float(record[name])
            value: float | None
            if converter := dataset.converters.get(name):
                value = converter(sensor_id, raw)
            else:
                value = _convert(raw, dataset.factors.get(name))
            if value is not None:
                values[mapped] = value
        measurements.setdefault(sensor_id, []).append(
            Measurement(timestamp=timestamp, values=values)
        )
    for series in measurements.values():
        series.sort(key=lambda measurement: measurement.timestamp, reverse=True)
    return measurements


def _all_of(*conditions: str | None) -> str:
    present = [condition for condition in conditions if condition]
    if len(present) == 1:
        return present[0]
    return " AND ".join(f"({condition})" for condition in present)


def _within(timestamp: str, window: timedelta | None) -> str | None:
    if window is None:
        return None
    return f"{timestamp} >= now(minutes=-{int(window.total_seconds() // 60)})"


class OpendatasoftProvider(BulkProvider):
    """
    One request for the measurements of all sensors the locations use.

    The request selects these sensors by id, so the response stays small however
    large the dataset is.
    """

    def __init__(
        self,
        network: Network,
        dataset: OpendatasoftDataset,
        session: aiohttp.ClientSession,
    ) -> None:
        """Use the shared client session; `network.endpoint` is the portal's API."""
        super().__init__(network)
        self.dataset = dataset
        self._session = session

    async def async_get_station_payload(self) -> dict[str, Any]:
        """Return the sensor records (the hub stores a dict)."""
        dataset = self.dataset
        select = [
            dataset.sensor_id,
            dataset.station_id,
            dataset.sensor_name,
            dataset.position,
            dataset.timestamp,
            *self.network.fields,
        ]
        if dataset.station_name:
            select.append(dataset.station_name)
        records = await self._async_export(
            select,
            _all_of(dataset.where, _within(dataset.timestamp, dataset.station_window)),
        )
        if dataset.station_window:
            # A time series is long; the stored list keeps what the stations need.
            records = _newest_per_sensor(records, dataset, self.network.fields)
        return {"records": records}

    def build_stations(self, payload: dict[str, Any]) -> list[Station]:
        """Group the stored sensor records into stations."""
        return build_stations(
            _records(payload.get("records")), self.dataset, self.network.fields
        )

    def has_all_fields(self, payload: dict[str, Any]) -> bool:
        """Return True if the stored records were requested with all current fields."""
        records = _records(payload.get("records"))
        return all(
            any(name in record for record in records) for name in self.network.fields
        )

    async def async_get_all_measurements(
        self, sensors: Collection[ApiSensor]
    ) -> dict[str, list[Measurement]]:
        """Return the latest measurement of each of these sensors."""
        if not sensors:
            return {}
        dataset = self.dataset
        by_id = " OR ".join(
            f"{dataset.sensor_id}={json.dumps(sensor.id)}" for sensor in sensors
        )
        records = await self._async_export(
            [dataset.sensor_id, dataset.timestamp, *self.network.fields],
            _all_of(
                by_id,
                dataset.where,
                _within(dataset.timestamp, dataset.measurement_window),
            ),
        )
        return parse_measurements(records, dataset, self.network.fields)

    async def _async_export(
        self, select: list[str], where: str, *, dataset_id: str | None = None
    ) -> list[dict[str, Any]]:
        path = f"/catalog/datasets/{dataset_id or self.dataset.id}/exports/json"
        params = {"select": ",".join(select)}
        if where:
            params["where"] = where
        return _records(
            await async_get_json(
                self._session, f"{self.network.endpoint}{path}", path, params=params
            )
        )
