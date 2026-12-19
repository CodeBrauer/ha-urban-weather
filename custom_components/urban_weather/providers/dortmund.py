"""
Climate network of the city of Dortmund (open-data.dortmund.de, Opendatasoft).

Built in the research project Data2Resilience with Ruhr University Bochum. Dataset
"Klimasensoren - Aktuelle Messung": the latest values of each sensor, every 5 minutes.
"""

from __future__ import annotations

from dataclasses import replace
from typing import TYPE_CHECKING, Any

from custom_components.urban_weather.const import LOGGER, Field, NetworkAccess
from custom_components.urban_weather.provider import (
    ApiError,
    ApiRateLimitError,
    Network,
    RequestLimits,
    required,
)

from .common import BASEMAP_DE, is_number
from .opendatasoft import OpendatasoftDataset, OpendatasoftProvider

if TYPE_CHECKING:
    from custom_components.urban_weather.stations import Station

FIELDS: dict[str, Field] = {
    "air_temperature": Field.TEMPERATURE,
    "data_relative_humidity": Field.HUMIDITY,
    "data_atmospheric_pressure": Field.PRESSURE,
    "data_precipitation": Field.PRECIPITATION,
    "data_solar_radiation": Field.IRRADIANCE,
    "data_wind_speed": Field.WIND_SPEED,
    "data_maximum_wind_speed": Field.WIND_GUST,
    "data_wind_direction": Field.WIND_DIRECTION,
}

# DOBDKP's current ATM41 reports hourly instead of every five minutes.
HOURLY_GAUGE = "cbdfeec3-ca72-4141-ac07-7f0ec93edc84"
GAUGE_ERROR = 32.767
FIVE_MINUTE_INTERVALS_PER_HOUR = 12


def _rain_rate(sensor_id: str, amount: float) -> float | None:
    if amount == GAUGE_ERROR:
        return None
    if sensor_id == HOURLY_GAUGE:
        return amount
    return round(amount * FIVE_MINUTE_INTERVALS_PER_HOUR, 3)


DATASET = OpendatasoftDataset(
    id="klimasensoren-aktuelle-messungen",
    sensor_id="device_id",
    station_id="data_station_id",
    sensor_name="sensormodell",
    position="standort",
    timestamp="measured_at",
    # Black globe sensors report a radiant temperature as air_temperature; it reads
    # several kelvin above the air temperature in sunshine.
    where='sensormodell != "Blackglobe"',
    converters={"data_precipitation": _rain_rate},
    factors={"data_atmospheric_pressure": 10.0},  # kPa -> hPa
)

# Every response reports a quota of 50,000 requests per day (X-RateLimit-Limit); no
# other limits are documented. New values arrive every 5 minutes, and one request
# returns all sensors in use, so a few requests per hour are enough.
DAILY_QUOTA = 50_000
HOURS_PER_DAY = 24
MEASUREMENT_LIMITS = ((2, 60), (60, 3600))
# Each station list refresh makes two requests, allowing 2 per 15 min and 4 per hour.
STATION_LIST_LIMITS = ((1, 900), (2, 3600))
PLANNED_BUDGET_PER_HOUR = 60

DORTMUND = Network(
    id="dortmund",
    name="Klimamessnetz Dortmund",
    operator="Stadt Dortmund (Open Data)",
    area="Dortmund",
    endpoint="https://open-data.dortmund.de/api/explore/v2.1",
    fields=FIELDS,
    attribution="Stadt Dortmund, dl-de/zero-2-0 (open-data.dortmund.de)",
    access=NetworkAccess.OPEN,
    limits=RequestLimits(
        measurements=MEASUREMENT_LIMITS,
        station_list=STATION_LIST_LIMITS,
        per_hour=DAILY_QUOTA // HOURS_PER_DAY,
        planned_per_hour=PLANNED_BUDGET_PER_HOUR,
    ),
    tiles=BASEMAP_DE,
)

LOCATION_DATASET = "klimasensoren-standorte"
SENSOR_ID = "body_item_id"
STATION_ID = "body_item_fields_gerateinformation_station_id"
STREET = "body_item_fields_gerateinformation_strasse"
HOUSE_NUMBER = "body_item_fields_gerateinformation_hausnummer"
INSTALLATION_HEIGHT = "body_item_fields_gerateinformation_installationshohe"


def _height_in_metres(value: Any) -> float | None:
    height = str(value).strip().lower()
    if not height.endswith("m"):
        return None
    try:
        metres = float(height[:-1].replace(",", "."))
    except ValueError:
        return None
    return metres if is_number(metres) and metres >= 0 else None


class DortmundProvider(OpendatasoftProvider):
    """Enrich stations with the address and installation height of their sensors."""

    async def async_get_station_payload(self) -> dict[str, Any]:
        """Fetch locations alongside the daily sensor list."""
        payload = await super().async_get_station_payload()
        try:
            records = await self._async_export(
                [SENSOR_ID, STATION_ID, STREET, HOUSE_NUMBER, INSTALLATION_HEIGHT],
                'sensorstatus = "aktiv"',
                dataset_id=LOCATION_DATASET,
            )
            locations = [
                row
                for row in records
                if isinstance(row.get(STATION_ID), str)
                and isinstance(row.get(SENSOR_ID), str)
                and row[STATION_ID].strip()
                and row[SENSOR_ID].strip()
            ]
            if locations:
                payload["locations"] = locations
        except ApiRateLimitError as err:
            err.station_payload = payload
            raise
        except ApiError as err:
            LOGGER.warning("Could not refresh Dortmund station locations: %s", err)
        return payload

    def merge_station_payloads(
        self, previous: dict[str, Any] | None, fresh: dict[str, Any]
    ) -> dict[str, Any]:
        """Retain cached locations when the optional export fails."""
        if previous and "locations" in previous:
            fresh.setdefault("locations", previous["locations"])
        return fresh

    def build_stations(self, payload: dict[str, Any]) -> list[Station]:
        """Match the selected sensor within its station to the location record."""
        locations = {
            (record[STATION_ID].strip(), record[SENSOR_ID].strip()): record
            for record in payload.get("locations", [])
        }
        stations = super().build_stations(payload)
        for index, station in enumerate(stations):
            anchor = required(station.temperature_sensor or station.wind_sensor)
            if (record := locations.get((station.code, anchor.id))) is None:
                continue
            street = str(record.get(STREET) or "").strip()
            number = str(record.get(HOUSE_NUMBER) or "").strip()
            stations[index] = replace(
                station,
                name=f"{street} {number}".strip() if street else None,
                temperature_height=(
                    _height_in_metres(record.get(INSTALLATION_HEIGHT))
                    if station.temperature_sensor
                    else None
                ),
            )
        return stations
