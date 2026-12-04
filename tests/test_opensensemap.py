"""Tests for the openSenseMap provider: value recognition, areas, flow and entities."""

from __future__ import annotations

import copy
from datetime import timedelta
from http import HTTPStatus
from typing import TYPE_CHECKING, Any
from unittest.mock import patch

import probatio
import pytest
from homeassistant.config_entries import SOURCE_RECONFIGURE, SOURCE_USER
from homeassistant.const import ATTR_ATTRIBUTION, CONF_LATITUDE, CONF_LONGITUDE
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from pytest_homeassistant.common import MockConfigEntry

from custom_components.urban_weather.const import (
    AREA_RADIUS_M,
    CONF_AREA,
    CONF_ENVIRONMENT,
    CONF_NETWORK,
    CONF_SCAN_INTERVAL,
    CONF_TEMPERATURE_SENSORS,
    CONF_WIND_SENSOR,
    DOMAIN,
    STORAGE_KEY,
    Environment,
    Field,
)
from custom_components.urban_weather.diagnostics import (
    async_get_config_entry_diagnostics,
)
from custom_components.urban_weather.geo import distance_m
from custom_components.urban_weather.hub import (
    UnknownNetworkError,
    async_get_hub,
    hub_key,
    network_entries,
)
from custom_components.urban_weather.provider import ApiError, ApiSensor, Area
from custom_components.urban_weather.providers import AREA_PROVIDERS
from custom_components.urban_weather.providers.mannheim import MANNHEIM
from custom_components.urban_weather.providers.opensensemap import (
    OPENSENSEMAP,
    OpenSenseMapProvider,
    box_sensors,
    build_stations,
    classify,
    parse_measurements,
    station_payload,
)

from .common import (
    HOME,
    HOME_DATA,
    OPENSENSEMAP_HOME,
    OPENSENSEMAP_NEAREST,
    OPENSENSEMAP_NOW,
    OPENSENSEMAP_WARM,
    configure,
    location,
    opensensemap_boxes,
)

if TYPE_CHECKING:
    from collections.abc import Generator

    from freezegun.api import FrozenDateTimeFactory
    from homeassistant.config_entries import ConfigEntry, ConfigFlowResult
    from homeassistant.core import HomeAssistant
    from homeassistant.helpers import entity_registry as er
    from pytest_homeassistant.test_util.aiohttp import AiohttpClientMocker

pytestmark = pytest.mark.usefixtures("enable_custom_integrations")

# Taken before the autouse fixture `only_mannheim` removes it for each test.
CREATE_OPENSENSEMAP = AREA_PROVIDERS[OPENSENSEMAP.id]
AREA = Area.around(*OPENSENSEMAP_HOME)
SILENT = "5c0c02f31c28f9001a07d9e9"  # Energiewende2, silent since 2026-10-30
ECOWITT = "6a5dc1d74a30c9000766b31f"  # Wetterstation Ickern, outside the area
NO_TEMPERATURE = "68f1286f2270440008008201"  # des, noise sensors only
FAR_AWAY = "5b3e7f6f5dc1ec001be11cf1"  # listed 54 km away


def boxes_by_id() -> dict[str, dict[str, Any]]:
    """Return the fixture boxes by id."""
    return {box["_id"]: box for box in opensensemap_boxes()}


@pytest.fixture
def opensensemap(
    aioclient_mock: AiohttpClientMocker,
    freezer: FrozenDateTimeFactory,
    api: Any,  # noqa: ARG001
) -> Generator[AiohttpClientMocker]:
    """
    Offer openSenseMap (every request answered from the fixture) after the fetch.

    Mannheim, which every flow loads, answers from its fixture through `api`.
    """
    freezer.move_to(OPENSENSEMAP_NOW)
    aioclient_mock.get(OPENSENSEMAP.endpoint, json=opensensemap_boxes())
    with patch.dict(AREA_PROVIDERS, {OPENSENSEMAP.id: CREATE_OPENSENSEMAP}):
        yield aioclient_mock


@pytest.mark.parametrize(
    ("title", "unit", "field"),
    [
        ("Temperatur", "°C", Field.TEMPERATURE),
        ("Lufttemperatur", "°C", Field.TEMPERATURE),
        ("-🌡- Temperature", "°C", Field.TEMPERATURE),
        ("006  Temperature SHT31_B", "ºC", Field.TEMPERATURE),
        ("Temperatur (BMP280)", "C", Field.TEMPERATURE),
        ("Außentemperatur", "°C", Field.TEMPERATURE),
        ("rel. Luftfeuchte", "%", Field.HUMIDITY),
        ("Luftfeuchtigkeit", "%", Field.HUMIDITY),
        ("0 Humidity BME680", "%RH", Field.HUMIDITY),
        ("Luftdruck", "Pa", Field.PRESSURE),
        ("atm. Luftdruck", "hPa", Field.PRESSURE),
        ("Barometer", "mbar", Field.PRESSURE),
        ("Lufdruck", "hPA", Field.PRESSURE),
    ],
)
def test_classify_known_titles(title: str, unit: str, field: Field) -> None:
    """Standard, English, numbered and misspelt titles are recognised."""
    assert classify(title, unit) is field


@pytest.mark.parametrize(
    ("title", "unit"),
    [
        ("Bodentemperatur", "°C"),
        ("Wassertemperatur", "°C"),
        ("Temperatur Wasserfest 1", "°C"),
        ("Fassadentemperatur", "°C"),
        ("Taupunkt", "°C"),
        ("Innentemperatur", "°C"),
        ("Battery temperature", "°C"),
        ("maximale Temperatur (im Sendeintervall)", "°C"),
        ("Temperatur", "°F"),
        ("Temperatur", None),
        ("Bodenfeuchte", "%"),
        ("Batterie", "%"),
        ("rel. Luftdruck", "hPa"),
        ("Luftdruck N.N.", "hPa"),
        ("Luftdruck normalisiert", "hPa"),
        ("Pressione sul livello del mare", "hPa"),
        ("Höhe (barometrisch)", "hPa"),
        ("PM2.5", "µg/m³"),
        (None, "°C"),
    ],
)
def test_classify_ignores_other_values(title: str | None, unit: str | None) -> None:
    """Soil, water, indoor, sea level and unknown values are not used."""
    assert classify(title, unit) is None


def test_box_sensors_prefers_a_standard_title_with_a_measurement() -> None:
    """Of two temperature sensors, the one with a value and a standard title wins."""
    reading = {"createdAt": "2026-12-04T19:00:00Z", "value": "8.1"}
    box = {
        "sensors": [
            {"title": "Temperatur DHT22", "unit": "°C", "lastMeasurement": reading},
            {"title": "Temperatur", "unit": "°C", "lastMeasurement": None},
            {"title": "Lufttemperatur", "unit": "°C", "lastMeasurement": reading},
            "not a sensor",
        ]
    }
    assert box_sensors(box)[Field.TEMPERATURE]["title"] == "Lufttemperatur"
    assert box_sensors({"sensors": None}) == {}


def test_box_sensors_prefers_a_current_number_to_a_standard_title() -> None:
    """A replaced or broken sensor with a standard title does not hide the other."""
    current = {"createdAt": "2026-12-04T19:00:00Z", "value": "8.1"}
    replaced = {"createdAt": "2021-03-01T12:00:00Z", "value": "4.2"}
    broken = {"createdAt": "2026-12-04T19:00:00Z", "value": "nan?"}
    for standard in (replaced, broken):
        box = {
            "sensors": [
                {"title": "Temperatur", "unit": "°C", "lastMeasurement": standard},
                {"title": "Temp BME280", "unit": "°C", "lastMeasurement": current},
            ]
        }
        assert box_sensors(box)[Field.TEMPERATURE]["title"] == "Temp BME280", standard


def test_station_payload_lists_fresh_boxes_of_the_area() -> None:
    """Silent, temperature-less and outside boxes are left out."""
    payload = station_payload(opensensemap_boxes(), AREA, OPENSENSEMAP_NOW)
    listed = {box["id"]: box for box in payload["boxes"]}
    assert set(listed) == {
        OPENSENSEMAP_NEAREST,
        OPENSENSEMAP_WARM,
        "5fc4d0a4c949b9001b01b72d",  # Gartenbahner
        "669cea8be3b7f10008135d5f",  # Rüdinghausen
    }
    assert listed[OPENSENSEMAP_WARM]["fields"] == [
        "humidity",
        "pressure",
        "temperature",
    ]
    assert listed[OPENSENSEMAP_NEAREST]["name"] == "Wessel Garten"
    later = OPENSENSEMAP_NOW + timedelta(days=3, minutes=2)
    assert not station_payload(opensensemap_boxes(), AREA, later)["boxes"], (
        "silent for more than 3 days"
    )


@pytest.mark.parametrize(
    "box",
    [
        "not a box",
        {"name": "no id"},
        {"_id": "x", "currentLocation": None},
        {"_id": "x", "currentLocation": {"coordinates": [7.48]}},
        {"_id": "x", "currentLocation": {"coordinates": ["east", "north"]}},
    ],
    ids=["not_a_dict", "no_id", "no_location", "short", "not_numbers"],
)
def test_station_payload_skips_broken_boxes(box: Any) -> None:
    """A box without id or position is ignored."""
    assert station_payload([box], AREA, OPENSENSEMAP_NOW) == {"boxes": []}


def test_parse_measurements_normalises_the_pressure() -> None:
    """Pa labelled hPa is converted; sea level pressure and dew point are not used."""
    measurements = parse_measurements(
        opensensemap_boxes(), {SILENT, ECOWITT, NO_TEMPERATURE}
    )
    assert set(measurements) == {SILENT, ECOWITT}, "no temperature, no measurement"
    silent = measurements[SILENT][0]
    assert silent.values[Field.PRESSURE] == pytest.approx(1020.78, abs=0.01)
    assert silent.timestamp.isoformat() == "2026-10-30T15:31:32.755000+00:00"
    assert measurements[ECOWITT][0].values == {
        Field.TEMPERATURE: 7.0,
        Field.HUMIDITY: 92.0,
    }, "rel. Luftdruck, Taupunkt and wind (km/h) left out"


def test_parse_measurements_combines_values_measured_together() -> None:
    """A value far from the temperature's time or not a number is left out."""
    box = copy.deepcopy(boxes_by_id()[OPENSENSEMAP_WARM])
    for sensor in box["sensors"]:
        if sensor["title"] == "rel. Luftfeuchte":
            sensor["lastMeasurement"]["createdAt"] = "2026-12-04T18:00:00Z"
        if sensor["title"] == "Luftdruck":
            sensor["lastMeasurement"]["value"] = "n/a"
    values = parse_measurements([box], {OPENSENSEMAP_WARM})[OPENSENSEMAP_WARM][0]
    assert values.values == {Field.TEMPERATURE: 22.86}
    for sensor in box["sensors"]:
        if sensor["title"] == "Temperatur":
            sensor["lastMeasurement"]["value"] = None
    assert parse_measurements([box], {OPENSENSEMAP_WARM}) == {}


@pytest.mark.parametrize(
    ("latitude", "longitude"),
    [(51.5249, 7.4751), (51.4751, 7.5249), (60.1749, 24.9251), (-33.87, 151.21)],
)
def test_area_reaches_the_radius_beyond_its_locations(
    latitude: float, longitude: float
) -> None:
    """Any location of a grid cell has AREA_RADIUS_M of area in each direction."""
    area = Area.around(latitude, longitude)
    west, south, east, north = area.bbox()
    for lat, lon in ((south, longitude), (north, longitude)):
        assert distance_m(latitude, longitude, lat, lon) >= AREA_RADIUS_M
    for lat, lon in ((latitude, west), (latitude, east)):
        assert distance_m(latitude, longitude, lat, lon) >= AREA_RADIUS_M
    assert area.contains(latitude, longitude)


def test_area_data() -> None:
    """The area is stored as [latitude, longitude] and names its hub."""
    assert Area(51.5, 7.5) == AREA
    assert Area.from_data(AREA.as_data()) == AREA
    assert Area.from_data(None) is None
    assert Area.from_data([51.5]) is None
    assert hub_key(OPENSENSEMAP.id, AREA) == "opensensemap_51.50_7.50"
    assert hub_key(MANNHEIM.id, None) == MANNHEIM.id


async def test_hub_per_area(
    hass: HomeAssistant,
    hass_storage: dict[str, Any],
    opensensemap: AiohttpClientMocker,
) -> None:
    """Locations in one grid cell share a hub; its station list is stored per area."""
    hub = await async_get_hub(hass, OPENSENSEMAP.id, AREA)
    assert await async_get_hub(hass, OPENSENSEMAP.id, Area.around(51.51, 7.51)) is hub
    other = await async_get_hub(hass, OPENSENSEMAP.id, Area(51.55, 7.5))
    assert other is not hub
    stations = await hub.async_get_stations()
    assert len(stations) == len(build_stations(hass_storage_payload(hass_storage)))
    assert opensensemap.call_count == 1
    bbox = opensensemap.mock_calls[0][1].query["bbox"]
    assert bbox == "7.4027,51.43,7.5973,51.57"
    with pytest.raises(UnknownNetworkError):
        await async_get_hub(hass, OPENSENSEMAP.id)
    with pytest.raises(UnknownNetworkError):
        await async_get_hub(hass, MANNHEIM.id, AREA)


def hass_storage_payload(hass_storage: dict[str, Any]) -> dict[str, Any]:
    """Return the stored station list of AREA."""
    key = STORAGE_KEY.format(network=hub_key(OPENSENSEMAP.id, AREA))
    return hass_storage[key]["data"]["payload"]


async def test_provider_rejects_an_unexpected_response(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    """A response that is not a list of boxes is an API error."""
    aioclient_mock.get(OPENSENSEMAP.endpoint, json={"code": "BadRequest"})
    provider = OpenSenseMapProvider(OPENSENSEMAP, AREA, async_get_clientsession(hass))
    with pytest.raises(ApiError):
        await provider.async_get_station_payload()
    sensor = ApiSensor(OPENSENSEMAP_NEAREST, "x", 0, 0, frozenset())
    with pytest.raises(ApiError):
        await provider.async_get_all_measurements([sensor])


async def _submit_location(hass: HomeAssistant, *home: float) -> ConfigFlowResult:
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    return await configure(hass, result, location(*home))


async def _add_location(hass: HomeAssistant, *home: float) -> ConfigEntry:
    result = await _submit_location(hass, *home)
    assert result["step_id"] == "network", "a crowd-sourced network is never implied"
    with pytest.raises(probatio.Invalid):
        result["data_schema"]({})  # never pre-selected, so it must be chosen
    result = await configure(hass, result, {CONF_NETWORK: OPENSENSEMAP.id})
    result = await configure(hass, result, {CONF_ENVIRONMENT: Environment.OPEN_BUILT})
    assert "Crowd-sourced network" in result["description_placeholders"]["access_note"]
    result = await configure(hass, result, {"next_step_id": "accept"})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    return result["result"]


async def test_location_with_opensensemap(
    hass: HomeAssistant,
    opensensemap: AiohttpClientMocker,
    entity_registry: er.EntityRegistry,
) -> None:
    """Set up a location: chosen on purpose, 4 boxes, the warm box dropped."""
    entry = await _add_location(hass, *OPENSENSEMAP_HOME)
    assert entry.title == "openSenseMap"
    assert entry.data[CONF_NETWORK] == OPENSENSEMAP.id
    assert entry.data[CONF_AREA] == [51.5, 7.5]
    selected = entry.options[CONF_TEMPERATURE_SENSORS]
    assert len(selected) == 4
    assert OPENSENSEMAP_WARM in selected
    assert entry.options[CONF_WIND_SENSOR] is None
    assert entry.options[CONF_SCAN_INTERVAL] == 15, "4 requests per hour"
    assert opensensemap.call_count == 2, "station list, one measurement request"

    states = {
        registry_entry.unique_id.removeprefix(f"{entry.entry_id}_"): hass.states.get(
            registry_entry.entity_id
        )
        for registry_entry in entity_registry.entities.get_entries_for_config_entry_id(
            entry.entry_id
        )
    }
    temperature = states["temperature"]
    assert float(temperature.state) == pytest.approx(9.17, abs=0.05), (
        "median of 9.3, 8.0 and 9.17"
    )
    assert temperature.attributes["dropped_outliers"] == [OPENSENSEMAP_WARM]
    assert temperature.attributes[ATTR_ATTRIBUTION] == OPENSENSEMAP.attribution
    assert float(states["pressure"].state) == pytest.approx(1022.4, abs=0.05), (
        "Rüdinghausen in Pa; the warm box is dropped"
    )

    diagnostics = await async_get_config_entry_diagnostics(hass, entry)
    assert diagnostics["entry"]["data"][CONF_AREA] == "**REDACTED**"


async def test_city_network_stays_pre_selected(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    freezer: FrozenDateTimeFactory,
    api: Any,  # noqa: ARG001
) -> None:
    """With a city network in range, it is the default and openSenseMap is marked."""
    freezer.move_to(OPENSENSEMAP_NOW)
    box = copy.deepcopy(boxes_by_id()[OPENSENSEMAP_NEAREST])
    box["currentLocation"]["coordinates"] = [HOME[1], HOME[0]]
    aioclient_mock.get(OPENSENSEMAP.endpoint, json=[box])
    with patch.dict(AREA_PROVIDERS, {OPENSENSEMAP.id: CREATE_OPENSENSEMAP}):
        result = await _submit_location(hass, *HOME)
    assert result["step_id"] == "network"
    assert result["data_schema"]({})[CONF_NETWORK] == MANNHEIM.id
    labels = [
        option["label"]
        for option in result["data_schema"].schema[CONF_NETWORK].config["options"]
    ]
    assert labels[0] == "openSenseMap · 0 m · crowd-sourced", "nearest first"
    assert labels[1].startswith(MANNHEIM.name)


async def test_reconfigure_moves_to_another_area(
    hass: HomeAssistant,
    opensensemap: AiohttpClientMocker,
) -> None:
    """Moving a location to another grid cell switches its area."""
    entry = await _add_location(hass, *OPENSENSEMAP_HOME)
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_RECONFIGURE, "entry_id": entry.entry_id}
    )
    assert result["step_id"] == "reconfigure"
    moved = (51.53, 7.43)
    result = await configure(hass, result, location(*moved))
    assert result["step_id"] == "environment"
    result = await configure(hass, result, {CONF_ENVIRONMENT: Environment.OPEN_BUILT})
    result = await configure(hass, result, {"next_step_id": "accept"})
    assert result["reason"] == "reconfigure_successful"
    assert entry.data[CONF_AREA] == Area.around(*moved).as_data() == [51.55, 7.45]
    assert (entry.data[CONF_LATITUDE], entry.data[CONF_LONGITUDE]) == moved
    assert len(network_entries(hass, OPENSENSEMAP.id, AREA)) == 0
    assert len(network_entries(hass, OPENSENSEMAP.id, Area(51.55, 7.45))) == 1
    assert opensensemap.call_count >= 3, "station list of the new area"


async def test_reconfigure_retries_an_unreachable_area(
    hass: HomeAssistant,
    opensensemap: AiohttpClientMocker,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Without the new area's station list, the form says so and can be sent again."""
    entry = await _add_location(hass, *OPENSENSEMAP_HOME)
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_RECONFIGURE, "entry_id": entry.entry_id}
    )
    moved = location(51.53, 7.43)
    opensensemap.clear_requests()
    opensensemap.get(OPENSENSEMAP.endpoint, status=HTTPStatus.INTERNAL_SERVER_ERROR)
    result = await configure(hass, result, moved)
    assert result["errors"] == {"base": "cannot_connect"}
    result = await configure(hass, result, moved)
    assert result["errors"] == {"base": "cannot_connect"}, "no KeyError on a retry"
    opensensemap.clear_requests()
    opensensemap.get(OPENSENSEMAP.endpoint, json=opensensemap_boxes())
    freezer.tick(timedelta(minutes=15))  # station list: 2 requests per 15 minutes
    result = await configure(hass, result, moved)
    assert result["step_id"] == "environment"


async def test_options_flow_of_an_opensensemap_location(
    hass: HomeAssistant,
    opensensemap: AiohttpClientMocker,  # noqa: ARG001
) -> None:
    """The options flow reads the hub of the location's area."""
    entry = await _add_location(hass, *OPENSENSEMAP_HOME)
    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["step_id"] == "init"
    assert "Crowd-sourced network" in result["description_placeholders"]["access_note"]


async def test_unreachable_opensensemap(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    api: Any,  # noqa: ARG001
) -> None:
    """Without its station list, openSenseMap is not offered and cannot be moved."""
    aioclient_mock.get(OPENSENSEMAP.endpoint, status=HTTPStatus.INTERNAL_SERVER_ERROR)
    with patch.dict(AREA_PROVIDERS, {OPENSENSEMAP.id: CREATE_OPENSENSEMAP}):
        result = await _submit_location(hass, *OPENSENSEMAP_HOME)
        assert result["errors"] == {"base": "outside_coverage"}

        entry = MockConfigEntry(
            domain=DOMAIN,
            data={
                **HOME_DATA,
                CONF_NETWORK: OPENSENSEMAP.id,
                CONF_AREA: Area.around(*HOME).as_data(),
            },
        )
        entry.add_to_hass(hass)
        result = await entry.start_reconfigure_flow(hass)
    assert result["reason"] == "cannot_connect"
    assert result["description_placeholders"] == {"host": "api.opensensemap.org"}
