"""Smart Urban Heat Map of Bern and region."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from custom_components.urban_weather.const import Field, NetworkAccess
from custom_components.urban_weather.provider import Network, RequestLimits

from .common import OSM_CH
from .geojson import GeoJsonFeed, number

if TYPE_CHECKING:
    from collections.abc import Mapping


def _current_value(properties: Mapping[str, Any], name: str) -> float | None:
    """Read only values the operator does not mark as outdated."""
    return number(properties, name) if properties.get("outdated") is False else None


def _plausible(properties: Mapping[str, Any], name: str) -> bool:  # noqa: ARG001
    """Return whether the operator marks the observation as plausible."""
    return properties.get("measurementsPlausible") is True


FIELDS: dict[str, Field] = {
    "temperature": Field.TEMPERATURE,
    "relativeHumidity": Field.HUMIDITY,
}

FEED = GeoJsonFeed(
    station_id="stationId",
    station_name="name",
    timestamp="dateObserved",
    parse_value=_current_value,
    accept_value=_plausible,
)

# No limits are documented. Above the planned budget, so a location can send its first
# request right after a restart.
MEASUREMENT_LIMITS = ((2, 900), (6, 3600))
STATION_LIST_LIMITS = ((2, 900), (4, 3600))
PER_HOUR = 6
PLANNED_BUDGET_PER_HOUR = 4

BERN = Network(
    id="bern",
    name="Smart Urban Heat Map Bern",
    operator="Meteotest / Universität Bern",
    area="Bern",
    endpoint="https://smart-urban-heat-map.ch/api/v2/latest",
    fields=FIELDS,
    attribution="Meteotest / Universität Bern, CC BY 4.0",
    access=NetworkAccess.OPEN,
    limits=RequestLimits(
        measurements=MEASUREMENT_LIMITS,
        station_list=STATION_LIST_LIMITS,
        per_hour=PER_HOUR,
        planned_per_hour=PLANNED_BUDGET_PER_HOUR,
    ),
    tiles=OSM_CH,
)
