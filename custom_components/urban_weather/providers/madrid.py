"""
Meteorological stations of the city of Madrid (datos.madrid.es).

Run by the Ayuntamiento de Madrid (Servicio de Calidad del Aire). The live file holds
one record per station, quantity (`MAGNITUD`) and day, with a value `H01`…`H24` and a
validity flag `V01`…`V24` for each hour; only values flagged `V` are valid, hours not
measured yet are `0` with `N`. `Hnn` is the mean of the hour ending at nn, local
time. The file has no positions: they come from the station CSV of another dataset,
joined by the short station code. A station is its own sensor.

The quantities of a station are those with a record in the live file. The CSV marks
what a station is equipped for, and also lists stations without any record, which
would otherwise be recommended although they deliver nothing.
"""

from __future__ import annotations

import csv
import math
from datetime import UTC, date, datetime, timedelta
from typing import TYPE_CHECKING, Any
from zoneinfo import ZoneInfo

from custom_components.urban_weather.aggregation import is_plausible
from custom_components.urban_weather.const import LOGGER, Field, NetworkAccess
from custom_components.urban_weather.provider import (
    ApiError,
    ApiSensor,
    BulkProvider,
    Measurement,
    Network,
    RequestLimits,
)
from custom_components.urban_weather.stations import Station, pick_sensor

from .common import OPENSTREETMAP, async_get_json, async_get_text

if TYPE_CHECKING:
    from collections.abc import Collection, Mapping

    import aiohttp

# `MAGNITUD` codes -> Field. Station pressure (87) and precipitation (89) are
# published too, but not used yet.
FIELDS: dict[str, Field] = {
    "83": Field.TEMPERATURE,
    "86": Field.HUMIDITY,
    "81": Field.WIND_SPEED,
    "82": Field.WIND_DIRECTION,
    "88": Field.IRRADIANCE,
}

STATIONS_URL = (
    "https://datos.madrid.es/dataset/300360-0-meteorologicos-estaciones/resource/"
    "300360-1-meteorologicos-estaciones-csv/download/"
    "300360-1-meteorologicos-estaciones-csv.csv"
)
STATIONS_ENCODING = "utf-8"
# The largest page the service returns; far more than the records (stations x
# quantities, 90 in 2026), so one page holds all.
PAGE_SIZE = "4500"

# Columns of the station CSV.
CODE = "CÓDIGO_CORTO"
NAME = "ESTACION"
LATITUDE = "LATITUD"
LONGITUDE = "LONGITUD"
BYTE_ORDER_MARK = "\ufeff"

HOURS_PER_DAY = 24
VALID = "V"
MADRID_TIME = ZoneInfo("Europe/Madrid")

# The newest hour is published 15 to 35 minutes after it ends (seen at 19:16 with the
# hour ending 18:00), so the newest value is up to about two hours old.
MAX_AGE = timedelta(hours=3)
# A quantity missing in a station's newest hour is taken from an hour up to this much
# earlier, as for Dresden.
FILL_WITHIN = timedelta(hours=1)


def station_code(value: Any) -> str:
    """Return a station code without leading zeros (`004` and `4` are the same)."""
    text = str(value or "").strip()
    return str(int(text)) if text.isdigit() else text


def parse_value(value: Any) -> float | None:
    """Return a value sent as text (`"12.3"`) as number, else None."""
    try:
        number = float(str(value))
    except ValueError:
        return None
    return number if math.isfinite(number) else None


def parse_station_csv(text: str) -> list[dict[str, str]]:
    """Return the rows of the station CSV; ApiError for another format (HTML)."""
    reader = csv.DictReader(text.lstrip(BYTE_ORDER_MARK).splitlines(), delimiter=";")
    if not {CODE, LATITUDE, LONGITUDE} <= set(reader.fieldnames or ()):
        msg = "Unexpected station list format"
        raise ApiError(msg)
    return list(reader)


def quantities(records: list[Any]) -> dict[str, list[str]]:
    """Return the quantities (`MAGNITUD`) with a record in the live file by station."""
    found: dict[str, set[str]] = {}
    for record in records:
        if not isinstance(record, dict):
            continue
        code = station_code(record.get("ESTACION"))
        quantity = station_code(record.get("MAGNITUD"))
        if code and quantity:
            found.setdefault(code, set()).add(quantity)
    return {code: sorted(found[code]) for code in sorted(found)}


def build_stations(
    rows: list[dict[str, str]],
    measured: Mapping[str, list[str]],
    fields: Mapping[str, Field],
) -> list[Station]:
    """
    Return one station per row with a code, a position and a mapped quantity.

    `measured` holds the quantities of each station, as returned by `quantities`.
    """
    stations: dict[str, Station] = {}
    for row in rows:
        code = station_code(row.get(CODE))
        latitude = parse_value(row.get(LATITUDE))
        longitude = parse_value(row.get(LONGITUDE))
        if not code or latitude is None or longitude is None or code in stations:
            LOGGER.debug("Skipping station row: %s", row)
            continue
        name = str(row.get(NAME) or "").strip()
        sensor = ApiSensor(
            id=code,
            name=name or code,
            latitude=latitude,
            longitude=longitude,
            parameters=frozenset(
                fields[quantity]
                for quantity in measured.get(code, [])
                if quantity in fields
            ),
        )
        temperature = pick_sensor([sensor], Field.TEMPERATURE)
        wind = pick_sensor([sensor], Field.WIND_SPEED)
        if temperature is None and wind is None:
            continue
        stations[code] = Station(
            code=code,
            latitude=latitude,
            longitude=longitude,
            temperature_sensor=temperature,
            wind_sensor=wind,
            district=None,
            lcz=None,
            lcz_source=None,
            zone=None,
            height_above_ground=None,
            temperature_height=None,
            name=name or None,
        )
    return list(stations.values())


def _day(record: Mapping[str, Any]) -> date | None:
    try:
        return date(int(record["ANO"]), int(record["MES"]), int(record["DIA"]))
    except KeyError, TypeError, ValueError:
        return None


def _hourly_values(record: Mapping[str, Any]) -> dict[datetime, float]:
    """
    Return the valid values of a record by the end of their hour, in UTC.

    The hours are local time. UTC keys keep comparisons and differences right on the
    days the clocks change, which aware times of one zone are not.
    """
    day = _day(record)
    if day is None:
        return {}
    midnight = datetime(day.year, day.month, day.day)  # noqa: DTZ001
    values = {}
    for hour in range(1, HOURS_PER_DAY + 1):
        if record.get(f"V{hour:02d}") != VALID:
            continue
        value = parse_value(record.get(f"H{hour:02d}"))
        if value is not None:
            # H24 ends at midnight of the next day.
            end = midnight + timedelta(hours=hour)
            values[end.replace(tzinfo=MADRID_TIME).astimezone(UTC)] = value
    return values


def parse_measurements(
    records: list[Any], fields: Mapping[str, Field]
) -> dict[str, list[Measurement]]:
    """
    Return the newest measurement by station code.

    It holds the values of the station's newest valid hour. A quantity without a
    plausible value in that hour comes from an older hour within FILL_WITHIN; the
    measurement keeps the newest time, so an old value never makes a fresh one look
    stale.
    """
    by_station: dict[str, dict[datetime, dict[str, float]]] = {}
    for record in records:
        if not isinstance(record, dict):
            continue
        field = fields.get(station_code(record.get("MAGNITUD")))
        code = station_code(record.get("ESTACION"))
        if field is None or not code:
            continue
        hours = by_station.setdefault(code, {})
        for end, value in _hourly_values(record).items():
            hours.setdefault(end, {})[field] = value
    measurements = {}
    for code, hours in by_station.items():
        if not hours:
            continue
        newest = max(hours)
        values: dict[str, float] = {}
        for end in sorted(hours, reverse=True):
            if newest - end > FILL_WITHIN:
                break
            for key, value in hours[end].items():
                if key not in values or not is_plausible(key, values[key]):
                    values[key] = value
        measurements[code] = [Measurement(timestamp=newest, values=values)]
    return measurements


def _records(payload: Any) -> list[Any]:
    records = payload.get("records") if isinstance(payload, dict) else None
    if not isinstance(records, list):
        msg = "Unexpected measurement format"
        raise ApiError(msg)
    total = payload.get("totalRecords")
    if isinstance(total, int) and total > len(records):
        LOGGER.warning(
            "The Madrid live file returned %d of %d records; stations may be missing",
            len(records),
            total,
        )
    return records


class MadridProvider(BulkProvider):
    """One request of the live file for all stations; the station list is a CSV."""

    def __init__(self, network: Network, session: aiohttp.ClientSession) -> None:
        """Use the shared client session."""
        super().__init__(network)
        self._session = session

    async def async_get_station_payload(self) -> dict[str, Any]:
        """Return the rows of the station CSV and the quantities of the live file."""
        text = await async_get_text(
            self._session, STATIONS_URL, STATIONS_URL, STATIONS_ENCODING
        )
        rows = parse_station_csv(text)
        measured = quantities(await self._async_records())
        if not build_stations(rows, measured, self.network.fields):
            # Keeps the stored station list instead of replacing it with an empty one.
            msg = "No usable station in the station list or the live file"
            raise ApiError(msg)
        return {"stations": rows, "quantities": measured}

    def build_stations(self, payload: dict[str, Any]) -> list[Station]:
        """Turn the stored rows and quantities into stations."""
        rows = payload.get("stations")
        measured = payload.get("quantities")
        if not isinstance(rows, list) or not isinstance(measured, dict):
            msg = "Unexpected station list format"
            raise ApiError(msg)
        return build_stations(
            [row for row in rows if isinstance(row, dict)],
            measured,
            self.network.fields,
        )

    async def async_get_all_measurements(
        self, sensors: Collection[ApiSensor]
    ) -> dict[str, list[Measurement]]:
        """Return the newest measurement of all stations (none without sensors)."""
        if not sensors:
            return {}
        return parse_measurements(await self._async_records(), self.network.fields)

    async def _async_records(self) -> list[Any]:
        """Request the records of the live file (all stations, one page)."""
        url = self.network.endpoint
        return _records(
            await async_get_json(
                self._session, url, url, params={"pageSize": PAGE_SIZE}
            )
        )


# No limits are documented. The file is refreshed every 20 minutes (minutes 15, 35
# and 55) with hourly values, and one request returns all stations. A new location
# polls every 15 minutes (the default), so the budget plans for 3 locations at that
# interval, like Dresden. The cap is the integration's own (agreed in #143). The
# daily station list costs two requests: the CSV and the live file.
MEASUREMENT_LIMITS = ((2, 60), (24, 3600))
STATION_LIST_LIMITS = ((2, 900), (4, 3600))
PER_HOUR = 24
PLANNED_BUDGET_PER_HOUR = 12

MADRID = Network(
    id="madrid",
    name="Estaciones meteorológicas de Madrid",
    operator="Ayuntamiento de Madrid, Servicio de Calidad del Aire",
    area="Madrid",
    endpoint=(
        "https://ciudadesabiertas.madrid.es/dynamicAPI/API/query/meteo_tiemporeal.json"
    ),
    fields=FIELDS,
    attribution="Ayuntamiento de Madrid, CC BY 4.0 (datos.madrid.es)",
    access=NetworkAccess.OPEN,
    limits=RequestLimits(
        measurements=MEASUREMENT_LIMITS,
        station_list=STATION_LIST_LIMITS,
        per_hour=PER_HOUR,
        planned_per_hour=PLANNED_BUDGET_PER_HOUR,
    ),
    tiles=OPENSTREETMAP,
    max_age=MAX_AGE,
)
