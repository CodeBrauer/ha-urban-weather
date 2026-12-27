"""
Air sensors of the city of St. Gallen (daten.stadt.sg.ch, Opendatasoft).

Run by St.Galler Stadtwerke (sgsw). The dataset is a time series with one hourly mean
per sensor, so every request has a time window.
"""

from __future__ import annotations

from datetime import timedelta

from custom_components.urban_weather.const import Field, NetworkAccess
from custom_components.urban_weather.provider import Network, RequestLimits

from .common import OSM_CH
from .opendatasoft import OpendatasoftDataset

# The humidity (`data_humidity`) reads up to 119 % at the Decentlab sensors and too high
# at the others, so it is not offered.
FIELDS: dict[str, Field] = {
    "data_temperature": Field.TEMPERATURE,
}

# Decentlab | SHT35 | 2862: a constant 22 °C and 40 % in winter, so it hangs indoors.
INDOOR_SENSOR = "e1261e36-c9b4-4783-84c8-18f7fcd53be8"

DATASET = OpendatasoftDataset(
    id="luftwerte-stadt-stgallen",
    sensor_id="device_id",
    station_id="device_name",
    sensor_name="device_name",
    position="geo_point_2d",
    timestamp="measured_at_new",
    where=f'device_id != "{INDOOR_SENSOR}"',
    station_window=timedelta(days=3),
    measurement_window=timedelta(hours=3),
)

# Every response reports a quota of 5,000 requests per day (X-RateLimit-Limit); no other
# limits are documented. One request returns all sensors in use and the data changes
# hourly, so a few requests per hour are enough.
MEASUREMENT_LIMITS = ((2, 60), (12, 3600))
STATION_LIST_LIMITS = ((2, 900), (4, 3600))
PER_HOUR = 12
PLANNED_BUDGET_PER_HOUR = 6

ST_GALLEN = Network(
    id="st_gallen",
    name="Luftwerte St. Gallen",
    operator="St.Galler Stadtwerke (sgsw)",
    area="St. Gallen",
    endpoint="https://daten.stadt.sg.ch/api/explore/v2.1",
    fields=FIELDS,
    attribution="St.Galler Stadtwerke (sgsw), CC BY 4.0 (daten.stadt.sg.ch)",
    access=NetworkAccess.OPEN,
    limits=RequestLimits(
        measurements=MEASUREMENT_LIMITS,
        station_list=STATION_LIST_LIMITS,
        per_hour=PER_HOUR,
        planned_per_hour=PLANNED_BUDGET_PER_HOUR,
    ),
    tiles=OSM_CH,
    # One value per hour, published right after the full hour.
    max_age=timedelta(minutes=120),
)
