"""
Sensor City network of the city of Karlsruhe (CityCLIM).

Run by the Stadt Karlsruhe. The ArcGIS FeatureServer "Sensordaten_NodeRED" holds the
latest values of each sensor in layer 1; a query returns them as GeoJSON. The layer
also holds soil, water level and rain sensors, so the query selects the air
temperature sensors.
"""

from __future__ import annotations

from custom_components.urban_weather.const import Field, NetworkAccess
from custom_components.urban_weather.provider import Network, RequestLimits

from .common import BASEMAP_DE, parse_epoch_ms
from .geojson import GeoJsonFeed

FIELDS: dict[str, Field] = {
    "temp": Field.TEMPERATURE,
    "luftfeuchte": Field.HUMIDITY,
    "press": Field.PRESSURE,
    "sonnenstrahlung": Field.IRRADIANCE,
}

AIR_TEMPERATURE_SENSORS = "beschreibung = 'Temperatur-Sensor'"
PA_TO_HPA = 0.01

FEED = GeoJsonFeed(
    station_id="device_id",
    station_name="name",
    timestamp="measured_at",
    params={
        "where": AIR_TEMPERATURE_SENSORS,
        "outFields": "device_id,name,measured_at," + ",".join(FIELDS),
        "f": "geojson",
    },
    parse_time=parse_epoch_ms,
    factors={
        "press": PA_TO_HPA,
    },
)

# No limits are documented; the city tolerates this interface at a moderate request
# rate until its official interface is available. The sensors report about every ten
# minutes and one request returns all stations, so a few requests per hour are
# enough. The cap is the integration's own, below the 60 per hour of the other bulk
# networks.
MEASUREMENT_LIMITS = ((2, 60), (30, 3600))
STATION_LIST_LIMITS = ((2, 900), (4, 3600))
PER_HOUR = 30
PLANNED_BUDGET_PER_HOUR = 24

KARLSRUHE = Network(
    id="karlsruhe",
    name="Sensor City Karlsruhe",
    operator="Stadt Karlsruhe",
    area="Karlsruhe",
    endpoint=(
        "https://geoportal.karlsruhe.de/ags04/rest/services/Hosted/"
        "Sensordaten_NodeRED/FeatureServer/1/query"
    ),
    fields=FIELDS,
    # The citation the city asks for (Stadt Karlsruhe, "Hinweise zur Datennutzung").
    attribution=(
        "Datensatz „Klimasensoren“, Stadt Karlsruhe "
        "(https://geoportal.karlsruhe.de/sensorcity/Dashboard), dl-de/by-2-0"
    ),
    access=NetworkAccess.UNOFFICIAL,
    limits=RequestLimits(
        measurements=MEASUREMENT_LIMITS,
        station_list=STATION_LIST_LIMITS,
        per_hour=PER_HOUR,
        planned_per_hour=PLANNED_BUDGET_PER_HOUR,
    ),
    tiles=BASEMAP_DE,
)
