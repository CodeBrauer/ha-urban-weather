"""
Sensors of the towns of Bürstadt and Lampertheim (Interkommunale Smart City Strategie).

The towns show their sensors on a dashboard over a FIWARE NGSI-LD platform. Its
backend serves each dashboard as JSON with the newest entity of every map layer,
without a login; neither the backend nor a licence is documented, so the network is
unofficial. Smaller requests do not carry the values, so one refresh is the map
dashboard as a whole (~760 KB, not compressed), which keeps the budget low.

The map holds two layers of `WeatherObserved` entities: "Klimastationen" (Milesight
EM320, temperature and humidity every 10 to 20 minutes) and "Wetterstationen" (road
ice sensors, hourly; Milesight weather stations with wind; third-party entities such
as `wettermanufaktur-*`). Only the towns' own sensors (`IoT-Plan-*`) are used. An
entity carries the newest value of each quantity with its own time (`observedAt`,
UTC). An entity is a station and its own sensor.
"""

from __future__ import annotations

from datetime import timedelta
from typing import TYPE_CHECKING, Any

from homeassistant.util import dt as dt_util

from custom_components.urban_weather.const import Field, NetworkAccess
from custom_components.urban_weather.provider import (
    ApiError,
    ApiSensor,
    BulkProvider,
    Measurement,
    Network,
    RequestLimits,
)
from custom_components.urban_weather.stations import Station

from .common import BASEMAP_DE, HEADERS, async_get_json, is_number, parse_timestamp

if TYPE_CHECKING:
    from collections.abc import Collection, Iterator, Mapping
    from datetime import datetime

    import aiohttp

# NGSI-LD attribute -> Field. The weather stations also publish `precipitation`. It is
# not used, as its unit and interval are not known: the dashboard labels it `ml/h`, and
# stations still report an amount hours after the rain has stopped.
FIELDS: dict[str, Field] = {
    "temperature": Field.TEMPERATURE,
    "relativeHumidity": Field.HUMIDITY,
    "windSpeed": Field.WIND_SPEED,
    "windDirection": Field.WIND_DIRECTION,
}

ENTITY_TYPE = "WeatherObserved"
# The towns' own sensors; the rest of the id is the sensor id.
OWN_SENSOR_PREFIX = "urn:ngsi-ld:WeatherObserved:IoT-Plan-"
QUERY_DATA = "queryData"
# GeoJSON-style positions are [longitude, latitude].
POSITION_LENGTH = 2

# The list keeps the stations whose temperature reported within this window; the
# weather stations fall silent at night in winter.
SILENT_STATION_KEPT = timedelta(days=3)
# Values of an entity measured this much apart from its temperature are not combined.
MAX_VALUE_SPREAD = timedelta(minutes=15)
# The ice sensors report hourly and a refresh runs every 30 minutes at most.
MAX_AGE = timedelta(minutes=90)


def entities(dashboard: Any) -> dict[str, Mapping[str, Any]]:
    """
    Return the towns' own `WeatherObserved` entities of a dashboard by sensor id.

    The entities are the `queryData` lists of the dashboard's widgets, at any depth,
    so a rearranged dashboard still yields them.
    """
    if not isinstance(dashboard, dict) or not isinstance(dashboard.get("panels"), list):
        msg = "Unexpected dashboard format"
        raise ApiError(msg)
    found: dict[str, Mapping[str, Any]] = {}
    for entity in _query_data(dashboard):
        entity_id = entity.get("id")
        if (
            entity.get("type") == ENTITY_TYPE
            and isinstance(entity_id, str)
            and entity_id.startswith(OWN_SENSOR_PREFIX)
            and len(entity_id) > len(OWN_SENSOR_PREFIX)
        ):
            found.setdefault(entity_id.removeprefix(OWN_SENSOR_PREFIX), entity)
    return found


def _query_data(node: Any) -> Iterator[Mapping[str, Any]]:
    """Yield the entities of every `queryData` list below a node."""
    if isinstance(node, dict):
        data = node.get(QUERY_DATA)
        if isinstance(data, list):
            yield from (entity for entity in data if isinstance(entity, dict))
        for value in node.values():
            yield from _query_data(value)
    elif isinstance(node, list):
        for value in node:
            yield from _query_data(value)


def _position(entity: Mapping[str, Any]) -> tuple[float, float] | None:
    location = entity.get("location")
    point = location.get("value") if isinstance(location, dict) else None
    coordinates = point.get("coordinates") if isinstance(point, dict) else None
    if (
        not isinstance(coordinates, list)
        or len(coordinates) < POSITION_LENGTH
        or not all(is_number(value) for value in coordinates[:POSITION_LENGTH])
    ):
        return None
    longitude, latitude = coordinates[:POSITION_LENGTH]
    return float(latitude), float(longitude)


def _name(entity: Mapping[str, Any], sensor_id: str) -> str:
    name = entity.get("name")
    value = name.get("value") if isinstance(name, dict) else None
    return value.strip() if isinstance(value, str) and value.strip() else sensor_id


def _readings(
    entity: Mapping[str, Any], fields: Mapping[str, Field]
) -> dict[Field, tuple[datetime, float]]:
    """Return the time and number of each mapped value of an entity."""
    observed = entity.get("dateObserved")
    fallback = observed.get("value") if isinstance(observed, dict) else None
    readings = {}
    for attribute, field in fields.items():
        prop = entity.get(attribute)
        if not isinstance(prop, dict) or not is_number(value := prop.get("value")):
            continue
        timestamp = parse_timestamp(prop.get("observedAt") or fallback)
        if timestamp is not None:
            readings[field] = (timestamp, float(value))
    return readings


def station_payload(
    found: Mapping[str, Mapping[str, Any]],
    fields: Mapping[str, Field],
    now: datetime,
) -> dict[str, list[dict[str, Any]]]:
    """
    Return the entities to store as station list.

    An entity is listed if it has a position and its temperature reported within
    SILENT_STATION_KEPT.
    """
    listed = []
    for sensor_id, entity in found.items():
        position = _position(entity)
        readings = _readings(entity, fields)
        temperature = readings.get(Field.TEMPERATURE)
        if (
            position is None
            or temperature is None
            or now - temperature[0] > SILENT_STATION_KEPT
        ):
            continue
        listed.append(
            {
                "id": sensor_id,
                "name": _name(entity, sensor_id),
                "latitude": position[0],
                "longitude": position[1],
                "fields": sorted(readings),
            }
        )
    return {"stations": listed}


def build_stations(payload: Mapping[str, Any]) -> list[Station]:
    """Return a station per stored entity; one with wind is its own wind sensor."""
    listed = payload.get("stations")
    if not isinstance(listed, list):
        msg = "Unexpected station list format"
        raise ApiError(msg)
    stations = []
    for entry in listed:
        sensor = ApiSensor(
            id=entry["id"],
            name=entry["name"],
            latitude=entry["latitude"],
            longitude=entry["longitude"],
            parameters=frozenset(Field(field) for field in entry["fields"]),
        )
        stations.append(
            Station(
                code=entry["id"],
                latitude=entry["latitude"],
                longitude=entry["longitude"],
                temperature_sensor=sensor,
                wind_sensor=sensor if Field.WIND_SPEED in sensor.parameters else None,
                district=None,
                lcz=None,
                lcz_source=None,
                zone=None,
                height_above_ground=None,
                temperature_height=None,
                name=entry["name"],
            )
        )
    return stations


def parse_measurements(
    found: Mapping[str, Mapping[str, Any]], fields: Mapping[str, Field]
) -> dict[str, list[Measurement]]:
    """
    Return the latest values of the entities, one measurement each.

    The measurement has the time of the temperature; other values are added if they
    were measured within MAX_VALUE_SPREAD of it.
    """
    result: dict[str, list[Measurement]] = {}
    for sensor_id, entity in found.items():
        readings = _readings(entity, fields)
        if Field.TEMPERATURE not in readings:
            continue
        timestamp = readings[Field.TEMPERATURE][0]
        values: dict[str, float] = {
            field: value
            for field, (measured_at, value) in readings.items()
            if abs(measured_at - timestamp) <= MAX_VALUE_SPREAD
        }
        result[sensor_id] = [Measurement(timestamp, values)]
    return result


class BuerstadtLampertheimProvider(BulkProvider):
    """The map dashboard: the newest values of all stations in one request."""

    def __init__(self, network: Network, session: aiohttp.ClientSession) -> None:
        """Use the shared client session; `network.endpoint` is the dashboard."""
        super().__init__(network)
        self._session = session

    async def _async_get_entities(self) -> dict[str, Mapping[str, Any]]:
        url = self.network.endpoint
        dashboard = await async_get_json(
            self._session,
            url,
            url,
            params={"includeContent": "true"},
            headers=HEADERS,
        )
        return entities(dashboard)

    async def async_get_station_payload(self) -> dict[str, Any]:
        """Return the stations with a position whose temperature reported recently."""
        payload = station_payload(
            await self._async_get_entities(), self.network.fields, dt_util.utcnow()
        )
        if not payload["stations"]:
            # Keeps the stored station list instead of replacing it with an empty one.
            msg = "No usable station on the dashboard"
            raise ApiError(msg)
        return payload

    def build_stations(self, payload: dict[str, Any]) -> list[Station]:
        """Return a station per stored entity."""
        return build_stations(payload)

    async def async_get_all_measurements(
        self, sensors: Collection[ApiSensor]
    ) -> dict[str, list[Measurement]]:
        """Return the newest values of all stations (none without sensors in use)."""
        if not sensors:
            return {}
        return parse_measurements(await self._async_get_entities(), self.network.fields)


# No limits are documented. One response is ~760 KB and the server does not compress
# it, so the integration caps itself low (agreed in #174): the planned budget is one
# refresh every 30 minutes; the sensors report every 10 to 60 minutes.
MEASUREMENT_LIMITS = ((2, 60), (4, 3600))
STATION_LIST_LIMITS = ((2, 900), (4, 3600))
PER_HOUR = 4
PLANNED_BUDGET_PER_HOUR = 2

BUERSTADT_LAMPERTHEIM = Network(
    id="buerstadt_lampertheim",
    name="Smart City Bürstadt und Lampertheim",
    operator="Städte Bürstadt und Lampertheim",
    area="Bürstadt und Lampertheim",
    endpoint=(
        "https://dashboard-service.dashboard.smartes-buerstadt.de"
        "/dashboards/24c1807c-3c5a-4809-a57e-33baf13751ea"
    ),
    fields=FIELDS,
    attribution="Städte Bürstadt und Lampertheim (dashboard.smartes-buerstadt.de)",
    access=NetworkAccess.UNOFFICIAL,
    limits=RequestLimits(
        measurements=MEASUREMENT_LIMITS,
        station_list=STATION_LIST_LIMITS,
        per_hour=PER_HOUR,
        planned_per_hour=PLANNED_BUDGET_PER_HOUR,
    ),
    tiles=BASEMAP_DE,
    max_age=MAX_AGE,
)
