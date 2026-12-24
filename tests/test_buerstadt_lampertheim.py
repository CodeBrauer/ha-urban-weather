"""Tests for the Bürstadt and Lampertheim network: NGSI-LD entities of a dashboard."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any
from unittest.mock import patch

import aiohttp
import pytest
from homeassistant.config_entries import SOURCE_USER
from homeassistant.const import ATTR_ATTRIBUTION, STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from custom_components.urban_weather.aggregation import latest_valid
from custom_components.urban_weather.const import (
    CONF_ENVIRONMENT,
    CONF_NETWORK,
    CONF_SCAN_INTERVAL,
    CONF_TEMPERATURE_SENSORS,
    CONF_WIND_SENSOR,
    DOMAIN,
    Environment,
    Field,
)
from custom_components.urban_weather.provider import (
    ApiConnectionError,
    ApiError,
    ApiRateLimitError,
    ApiSensor,
)
from custom_components.urban_weather.providers import PROVIDERS, async_create_provider
from custom_components.urban_weather.providers.buerstadt_lampertheim import (
    BUERSTADT_LAMPERTHEIM,
    BuerstadtLampertheimProvider,
    build_stations,
    entities,
    parse_measurements,
    station_payload,
)
from custom_components.urban_weather.providers.common import HEADERS
from custom_components.urban_weather.stations import RecommendationReason, recommend

from .common import (
    BUERSTADT_HOME,
    BUERSTADT_NEAREST,
    BUERSTADT_NOW,
    add_home_entry,
    buerstadt_lampertheim_dashboard,
    configure,
    location,
)

if TYPE_CHECKING:
    from collections.abc import Generator

    from freezegun.api import FrozenDateTimeFactory
    from homeassistant.core import HomeAssistant
    from homeassistant.helpers import entity_registry as er
    from pytest_homeassistant.test_util.aiohttp import AiohttpClientMocker

pytestmark = pytest.mark.usefixtures("enable_custom_integrations")

NETWORK = BUERSTADT_LAMPERTHEIM
FIELDS = NETWORK.fields
# Taken before the autouse fixture `only_mannheim` removes it for each test.
CREATE_PROVIDER = PROVIDERS[NETWORK.id]

MARKTPLATZ = "Milesight-lub-weather-01"
RATHAUS = "Milesight-lub-weather-14"
DEVICE_NAMED = "Milesight-lub2-weather-28-252538"
SILENT_FOR_DAYS = "Milesight-lub-weather-4"
ICE_SENSOR = "Glatteis-70B3D57BA0006573"
NO_POSITION = "Milesight-lub-em320-7-2"
LISTED = [
    ICE_SENSOR,
    "Milesight-em320-1",
    "Milesight-lub-em320-18",
    BUERSTADT_NEAREST,
    MARKTPLATZ,
    RATHAUS,
    "Milesight-lub2-em320-82",
    DEVICE_NAMED,
]


@pytest.fixture
def dashboard(
    aioclient_mock: AiohttpClientMocker, freezer: FrozenDateTimeFactory
) -> Generator[AiohttpClientMocker]:
    """Offer the network (the dashboard of the fixture) at the time of the export."""
    freezer.move_to(BUERSTADT_NOW)
    aioclient_mock.get(NETWORK.endpoint, json=buerstadt_lampertheim_dashboard())
    with patch.dict(PROVIDERS, {NETWORK.id: CREATE_PROVIDER}):
        yield aioclient_mock


@pytest.fixture
async def provider(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,  # noqa: ARG001
) -> BuerstadtLampertheimProvider:
    """Return the provider using the mocked aiohttp session."""
    return BuerstadtLampertheimProvider(NETWORK, async_get_clientsession(hass))


def found() -> dict[str, Any]:
    """Return the own entities of the fixture by sensor id."""
    return entities(buerstadt_lampertheim_dashboard())


def stations() -> dict[str, Any]:
    """Return the stations of the fixture by code."""
    payload = station_payload(found(), FIELDS, BUERSTADT_NOW)
    return {station.code: station for station in build_stations(payload)}


def entity(**attributes: Any) -> dict[str, Any]:
    """Return an own entity with a position and the given attributes."""
    return {
        "id": "urn:ngsi-ld:WeatherObserved:IoT-Plan-Test-1",
        "type": "WeatherObserved",
        "location": {"type": "GeoProperty", "value": {"coordinates": [8.45, 49.64]}},
        **attributes,
    }


def reading(value: Any, observed_at: str = "2026-12-06T10:00:00Z") -> dict[str, Any]:
    """Return an NGSI-LD property with its time."""
    return {"type": "Property", "value": value, "observedAt": observed_at}


def sensor(sensor_id: str) -> ApiSensor:
    """Return a sensor as the hub passes it to the provider."""
    return ApiSensor(sensor_id, "Station", *BUERSTADT_HOME, frozenset(FIELDS.values()))


# Requests


async def test_measurements_are_one_request_of_the_dashboard(
    provider: BuerstadtLampertheimProvider, aioclient_mock: AiohttpClientMocker
) -> None:
    """All stations in one request with content, naming the integration."""
    aioclient_mock.get(NETWORK.endpoint, json=buerstadt_lampertheim_dashboard())
    measurements = await provider.async_get_all_measurements(
        [sensor(BUERSTADT_NEAREST)]
    )
    [(_, url, _, headers)] = aioclient_mock.mock_calls
    assert url.query["includeContent"] == "true"
    assert headers == HEADERS
    assert sorted(measurements) == sorted([*LISTED, SILENT_FOR_DAYS, NO_POSITION])
    [nearest] = measurements[BUERSTADT_NEAREST]
    assert nearest.timestamp == datetime(2026, 12, 6, 9, 25, 45, 455000, tzinfo=UTC)
    assert nearest.values == {Field.TEMPERATURE: -1.7, Field.HUMIDITY: 89.5}


async def test_no_request_without_sensors(
    provider: BuerstadtLampertheimProvider, aioclient_mock: AiohttpClientMocker
) -> None:
    """Without sensors in use there is nothing to ask for."""
    assert await provider.async_get_all_measurements([]) == {}
    assert aioclient_mock.call_count == 0


async def test_station_payload_lists_the_stations_of_the_dashboard(
    provider: BuerstadtLampertheimProvider,
    aioclient_mock: AiohttpClientMocker,
    freezer: FrozenDateTimeFactory,
) -> None:
    """The station list is the same request; the hub stores the listed entities."""
    freezer.move_to(BUERSTADT_NOW)
    aioclient_mock.get(NETWORK.endpoint, json=buerstadt_lampertheim_dashboard())
    payload = await provider.async_get_station_payload()
    assert aioclient_mock.call_count == 1
    assert sorted(entry["id"] for entry in payload["stations"]) == sorted(LISTED)
    assert payload["stations"][0] == {
        "id": MARKTPLATZ,
        "name": "Marktplatz Bürstadt",
        "latitude": 49.64090482,
        "longitude": 8.4572,
        "fields": ["humidity", "temperature", "wind_direction", "wind_speed"],
    }
    assert {s.code for s in provider.build_stations(payload)} == set(LISTED)


@pytest.mark.parametrize(
    ("response", "error", "message"),
    [
        ({"status": 500}, ApiError, "HTTP 500"),
        ({"json": []}, ApiError, "Unexpected dashboard format"),
        ({"json": {"statusCode": 404, "message": "Not Found"}}, ApiError, "Unexpected"),
        ({"text": "<html>Wartung</html>"}, ApiError, "Invalid JSON"),
        ({"exc": aiohttp.ClientConnectionError()}, ApiConnectionError, "Error"),
        ({"status": 429}, ApiRateLimitError, "Rate limited"),
    ],
    ids=["server_error", "list", "error_object", "html", "connection", "429"],
)
async def test_measurement_request_errors(
    provider: BuerstadtLampertheimProvider,
    aioclient_mock: AiohttpClientMocker,
    response: dict[str, Any],
    error: type[ApiError],
    message: str,
) -> None:
    """Errors map to the integration's exceptions."""
    aioclient_mock.get(NETWORK.endpoint, **response)
    with pytest.raises(error, match=message) as raised:
        await provider.async_get_all_measurements([sensor(BUERSTADT_NEAREST)])
    assert type(raised.value) is error, "no more specific error than expected"


async def test_station_list_without_usable_stations_is_an_error(
    provider: BuerstadtLampertheimProvider, aioclient_mock: AiohttpClientMocker
) -> None:
    """An empty refresh fails, so the hub keeps its stored list instead."""
    aioclient_mock.get(NETWORK.endpoint, json={"panels": []})
    with pytest.raises(ApiError, match="No usable station"):
        await provider.async_get_station_payload()


@pytest.mark.parametrize("payload", [{}, {"stations": None}], ids=["empty", "none"])
def test_stored_payload_of_another_format(
    provider: BuerstadtLampertheimProvider, payload: dict[str, Any]
) -> None:
    """A stored copy of another format is an error, not an empty network."""
    with pytest.raises(ApiError, match="Unexpected station list format"):
        provider.build_stations(payload)


# Entities


def test_only_the_towns_own_weather_entities() -> None:
    """Third-party entities and other types on the map are left out."""
    ids = set(found())
    assert ids == {*LISTED, SILENT_FOR_DAYS, NO_POSITION}
    assert not any("wettermanufaktur" in sensor_id for sensor_id in ids)


def test_entities_at_any_depth_first_one_wins() -> None:
    """A rearranged dashboard still yields its entities; a repeated id is one entity."""
    first = entity(name={"value": "First"})
    second = entity(name={"value": "Second"})
    dashboard = {"panels": [{"queryData": [first]}, {"a": [{"queryData": [second]}]}]}
    assert entities(dashboard) == {"Test-1": first}


@pytest.mark.parametrize(
    "changes",
    [
        {"type": "PathTrafficObserved"},
        {"id": "urn:ngsi-ld:WeatherObserved:IoT-Plan-"},
        {"id": None},
    ],
    ids=["other_type", "prefix_only", "no_id"],
)
def test_entities_that_are_not_stations(changes: dict[str, Any]) -> None:
    """Entities of other types or without an own id are skipped."""
    dashboard = {"panels": [{"queryData": [entity(**changes), "text", None]}]}
    assert entities(dashboard) == {}


# Stations


def test_stations_with_their_sensors() -> None:
    """Each entity is a station; a weather station is its own wind sensor."""
    built = stations()
    nearest = built[BUERSTADT_NEAREST]
    assert (nearest.latitude, nearest.longitude) == (49.64117334, 8.45635247)
    assert nearest.temperature_sensor.parameters == {Field.TEMPERATURE, Field.HUMIDITY}
    assert nearest.wind_sensor is None
    assert nearest.label == f"Gabionenwand bei Dreyß ({BUERSTADT_NEAREST})"
    rathaus = built[RATHAUS]
    assert rathaus.wind_sensor is rathaus.temperature_sensor
    assert rathaus.temperature_sensor.parameters == set(FIELDS.values()), (
        "precipitation is not mapped, its unit and interval are not known"
    )
    assert built[ICE_SENSOR].temperature_sensor.parameters == {
        Field.TEMPERATURE,
        Field.HUMIDITY,
    }
    assert built[DEVICE_NAMED].name == "lub2-weather-28-252538", "its device id"


@pytest.mark.parametrize(
    ("sensor_id", "listed"),
    [(SILENT_FOR_DAYS, False), (NO_POSITION, False), (MARKTPLATZ, True)],
    ids=["silent_for_days", "no_position", "silent_overnight"],
)
def test_silent_and_unplaced_stations(sensor_id: str, listed: bool) -> None:  # noqa: FBT001
    """Silent for days or without position: not listed; silent overnight: listed."""
    assert (sensor_id in stations()) is listed


@pytest.mark.parametrize(
    "changes",
    [
        {"location": None},
        {"location": {"value": {"coordinates": [8.45]}}},
        {"location": {"value": {"coordinates": ["8.45", "49.64"]}}},
        {"temperature": reading("-1.2")},
        {"temperature": reading(None)},
        {"temperature": reading(-1.2, "yesterday")},
    ],
    ids=["no_location", "short", "text", "text_value", "null", "bad_time"],
)
def test_unusable_entities_give_no_station(changes: dict[str, Any]) -> None:
    """Entities without a numeric position or temperature with a time are skipped."""
    raw = {"temperature": reading(-1.2), **changes}
    found_entities = entities({"panels": [{"queryData": [entity(**raw)]}]})
    assert station_payload(found_entities, FIELDS, BUERSTADT_NOW) == {"stations": []}


def test_station_without_a_name_uses_its_id() -> None:
    """The label falls back to the sensor id."""
    found_entities = {"Test-1": entity(temperature=reading(-1.2), name={"value": " "})}
    [station] = build_stations(station_payload(found_entities, FIELDS, BUERSTADT_NOW))
    assert station.label == "Test-1 (Test-1)"
    assert station.temperature_sensor.name == "Test-1"


def test_recommendation_by_distance() -> None:
    """The nearest station; the nearest weather station for wind."""
    recommendation = recommend(
        list(stations().values()), *BUERSTADT_HOME, Environment.OPEN_BUILT, 3000
    )
    assert recommendation.reason is RecommendationReason.NEAREST_CLOSE
    assert [s.code for s in recommendation.stations] == [BUERSTADT_NEAREST]
    assert recommendation.wind_station.code == MARKTPLATZ


# Measurements


def test_weather_station_measures_wind() -> None:
    """Wind speed in m/s and direction in degrees; precipitation is not mapped."""
    [rathaus] = parse_measurements(found(), FIELDS)[RATHAUS]
    assert rathaus.timestamp == datetime(2026, 12, 5, 17, 51, 39, 846000, tzinfo=UTC)
    assert rathaus.values == {
        Field.TEMPERATURE: 0.8,
        Field.HUMIDITY: 86.0,
        Field.WIND_SPEED: 0.5,
        Field.WIND_DIRECTION: 182.4,
    }


@pytest.mark.parametrize(
    ("sensor_id", "current"),
    [(BUERSTADT_NEAREST, True), (ICE_SENSOR, True), (MARKTPLATZ, False)],
    ids=["climate_sensor_40_minutes", "ice_sensor", "weather_station_silent"],
)
def test_maximum_age(sensor_id: str, current: bool) -> None:  # noqa: FBT001
    """A value up to 90 minutes old is current; one of the evening before is not."""
    measurements = parse_measurements(found(), FIELDS)[sensor_id]
    assert (latest_valid(measurements, BUERSTADT_NOW, NETWORK.max_age) is not None) is (
        current
    )


def test_value_measured_apart_from_the_temperature_is_left_out() -> None:
    """A humidity 20 minutes older than the temperature is not combined with it."""
    raw = entity(
        temperature=reading(-1.2, "2026-12-06T10:00:00Z"),
        relativeHumidity=reading(90, "2026-12-06T09:40:00Z"),
        windSpeed=reading(1.5, "2026-12-06T09:50:00Z"),
    )
    [measurement] = parse_measurements({"Test-1": raw}, FIELDS)["Test-1"]
    assert measurement.values == {Field.TEMPERATURE: -1.2, Field.WIND_SPEED: 1.5}


def test_time_of_the_entity_without_a_time_of_the_value() -> None:
    """A value without `observedAt` has the time of the entity (`dateObserved`)."""
    raw = entity(
        temperature={"type": "Property", "value": -1.2},
        dateObserved={"type": "Property", "value": "2026-12-06T10:00:00Z"},
    )
    [measurement] = parse_measurements({"Test-1": raw}, FIELDS)["Test-1"]
    assert measurement.timestamp == datetime(2026, 12, 6, 10, tzinfo=UTC)


@pytest.mark.parametrize(
    "attributes",
    [
        {"relativeHumidity": reading(90)},
        {"temperature": reading(value=True)},
        {"temperature": reading(float("nan"))},
        {"temperature": {"type": "Property", "value": -1.2}},
        {"temperature": [-1.2]},
    ],
    ids=["no_temperature", "bool", "nan", "no_time", "not_a_property"],
)
def test_unusable_values_give_no_measurement(attributes: dict[str, Any]) -> None:
    """Without a numeric temperature with a time there is no measurement."""
    assert parse_measurements({"Test-1": entity(**attributes)}, FIELDS) == {}


# Integration


def test_budget_fits_one_location_every_30_minutes() -> None:
    """One location at the longest interval fits the planned budget and the cap."""
    requests = 60 // 30
    limits = NETWORK.limits
    assert limits.planned_per_hour >= requests
    assert limits.per_hour >= limits.planned_per_hour
    assert all(
        count >= requests * window / 3600
        for count, window in limits.measurements
        if window >= 3600
    ), "the hourly limit lets the planned requests through"


async def test_registered_as_network(hass: HomeAssistant) -> None:
    """The network has one request per refresh."""
    with patch.dict(PROVIDERS, {NETWORK.id: CREATE_PROVIDER}):
        provider = await async_create_provider(hass, NETWORK.id)
    assert isinstance(provider, BuerstadtLampertheimProvider)
    assert provider.network is NETWORK
    assert provider.requests_per_refresh(5) == 1
    assert provider.requests_per_refresh(0) == 0


async def test_location_in_buerstadt(
    hass: HomeAssistant,
    dashboard: AiohttpClientMocker,
    api: Any,  # noqa: ARG001
    entity_registry: er.EntityRegistry,
) -> None:
    """Set up a location: nearest station, every 30 minutes, its entities."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    result = await configure(hass, result, location(*BUERSTADT_HOME))
    result = await configure(hass, result, {CONF_ENVIRONMENT: Environment.OPEN_BUILT})
    result = await configure(hass, result, {"next_step_id": "accept"})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == NETWORK.area
    entry = result["result"]
    assert entry.data[CONF_NETWORK] == NETWORK.id
    assert entry.options[CONF_TEMPERATURE_SENSORS] == [BUERSTADT_NEAREST]
    assert entry.options[CONF_WIND_SENSOR] == MARKTPLATZ
    assert entry.options[CONF_SCAN_INTERVAL] == 30, "2 requests per hour"
    await hass.async_block_till_done()
    assert dashboard.call_count == 2, "station list, one refresh"

    states = {
        registry_entry.unique_id.removeprefix(f"{entry.entry_id}_"): hass.states.get(
            registry_entry.entity_id
        )
        for registry_entry in entity_registry.entities.get_entries_for_config_entry_id(
            entry.entry_id
        )
    }
    assert states["temperature"].state == "-1.7"
    assert states["humidity"].state == "89.5"
    assert states["temperature"].attributes[ATTR_ATTRIBUTION] == NETWORK.attribution


@pytest.mark.usefixtures("dashboard")
async def test_removing_wind_selection_preserves_registered_entities(
    hass: HomeAssistant,
    entity_registry: er.EntityRegistry,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Deselecting a multisensor for wind keeps its established entity IDs."""
    freezer.move_to("2026-12-05T18:00:00Z")  # Shortly after the Rathaus reading.
    entry = add_home_entry(
        hass,
        network=NETWORK.id,
        **{CONF_TEMPERATURE_SENSORS: [RATHAUS], CONF_WIND_SENSOR: RATHAUS},
    )
    assert await hass.config_entries.async_setup(entry.entry_id)
    registered = []
    for key in ("wind_speed", "wind_direction", "apparent_temperature"):
        entity_id = entity_registry.async_get_entity_id(
            "sensor", DOMAIN, f"{entry.entry_id}_{key}"
        )
        assert hass.states.get(entity_id).state not in {
            STATE_UNAVAILABLE,
            STATE_UNKNOWN,
        }
        registered.append(entity_registry.async_get(entity_id))

    hass.config_entries.async_update_entry(
        entry, options={**entry.options, CONF_WIND_SENSOR: None}
    )
    assert await hass.config_entries.async_reload(entry.entry_id)
    for entity in registered:
        assert entity_registry.async_get(entity.entity_id).id == entity.id
        assert hass.states.get(entity.entity_id).state == STATE_UNAVAILABLE
