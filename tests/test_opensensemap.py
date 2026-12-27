"""Tests for the openSenseMap provider: value recognition, areas, flow and entities."""

from __future__ import annotations

import copy
import json
import logging
from collections import defaultdict
from dataclasses import replace
from datetime import timedelta
from http import HTTPStatus
from typing import TYPE_CHECKING, Any
from unittest.mock import patch
from urllib.parse import urlparse

import probatio
import pytest
from homeassistant.config_entries import (
    SOURCE_RECONFIGURE,
    SOURCE_USER,
    ConfigEntryState,
)
from homeassistant.const import ATTR_ATTRIBUTION, CONF_LATITUDE, CONF_LONGITUDE
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.setup import async_setup_component
from pytest_homeassistant.common import MockConfigEntry

from custom_components.urban_weather.config_flow import (
    async_entry_selection,
    extra_option,
)
from custom_components.urban_weather.const import (
    AREA_RADIUS_M,
    CONF_ALLOW_UNLIMITED_REQUESTS,
    CONF_AREA,
    CONF_DEW_POINT_OFFSET,
    CONF_ENVIRONMENT,
    CONF_EXTRA_NETWORK,
    CONF_EXTRA_SENSORS,
    CONF_NETWORK,
    CONF_OPENSENSEMAP,
    CONF_SCAN_INTERVAL,
    CONF_TEMPERATURE_SENSORS,
    CONF_WIND_SENSOR,
    CROWD_STATION_OFFLINE_AFTER,
    DOMAIN,
    EXPERIMENTAL_INFO_URL,
    ISSUE_ENTRY_ID,
    ISSUE_SENSOR_ID,
    MAX_SELECTED_STATIONS,
    NO_WIND_SENSOR,
    REQUESTS_KEY,
    STORAGE_KEY,
    STORAGE_VERSION,
    Environment,
    Field,
)
from custom_components.urban_weather.coordinator import issue_id
from custom_components.urban_weather.diagnostics import (
    async_get_config_entry_diagnostics,
)
from custom_components.urban_weather.geo import distance_m
from custom_components.urban_weather.hub import (
    ExtraNetwork,
    RequestDeferredError,
    StationListUnavailableError,
    UnknownNetworkError,
    async_get_entry_hub,
    async_get_hub,
    hub_entries,
    hub_key,
    network_entries,
)
from custom_components.urban_weather.provider import (
    ApiError,
    ApiSensor,
    Area,
    required,
)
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
from custom_components.urban_weather.selection import StationSelection

from .common import (
    CATALOG_SENSOR,
    HOME,
    HOME_DATA,
    NEAREST_SENSOR,
    NEAREST_WIND_SENSOR,
    OPENSENSEMAP_HOME,
    OPENSENSEMAP_NEAREST,
    OPENSENSEMAP_NOW,
    OPENSENSEMAP_WARM,
    SECOND_SENSOR,
    add_home_entry,
    configure,
    location,
    mock_opensensemap,
    offset,
    opensensemap_boxes,
    respond,
    restart,
    without_sensor,
)
from .test_repairs import fix_step, start_fix
from .test_services import get_stations

if TYPE_CHECKING:
    from collections.abc import Generator
    from unittest.mock import MagicMock

    from freezegun.api import FrozenDateTimeFactory
    from homeassistant.config_entries import ConfigEntry, ConfigFlowResult
    from homeassistant.core import HomeAssistant
    from homeassistant.helpers import entity_registry as er
    from pytest_homeassistant.test_util.aiohttp import AiohttpClientMocker
    from pytest_homeassistant.typing import ClientSessionGenerator

pytestmark = pytest.mark.usefixtures("enable_custom_integrations")

# Taken before the autouse fixture `only_mannheim` removes it for each test.
CREATE_OPENSENSEMAP = AREA_PROVIDERS[OPENSENSEMAP.id]
AREA = Area.around(*OPENSENSEMAP_HOME)
SILENT = "5c0c02f31c28f9001a07d9e9"  # Energiewende2, silent since 2026-10-30
ECOWITT = "6a5dc1d74a30c9000766b31f"  # Wetterstation Ickern, outside the area
NO_TEMPERATURE = "68f1286f2270440008008201"  # des, noise sensors only
NEVER_SENT = "6079ad3416aef4001b9a77db"  # TUDo_CNI_SCS_2, lastMeasurement null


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
    Offer openSenseMap (requests answered from the fixture) after the fetch.

    Mannheim, which every flow loads, answers from its fixture through `api`.
    """
    freezer.move_to(OPENSENSEMAP_NOW)
    mock_opensensemap(aioclient_mock, opensensemap_boxes())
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
        ("PM01", "ug/m3", Field.PM1),
        ("PM 1", "µg/m³", Field.PM1),
        ("Feinstaub PM2.5", "μg/m³", Field.PM25),
        ("pm2_5", "ug/m³", Field.PM25),
        ("PM 10", "µg/m³", Field.PM10),
        ("PM1.0", "µg/m³", Field.PM1),
        ("PM10.0", "µg/m³", Field.PM10),
        ("Beleuchtungsstärke", "lux", Field.ILLUMINANCE),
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
        ("PM2.5", "#/cm³"),
        ("PM1.5", "µg/m³"),
        ("PM0.5", "µg/m³"),
        ("PM4", "µg/m³"),
        ("PM100", "µg/m³"),
        ("PM10 indoor", "µg/m³"),
        (None, "°C"),
    ],
)
def test_classify_ignores_other_values(title: str | None, unit: str | None) -> None:
    """Soil, water, indoor, sea level and unknown values are not used."""
    assert classify(title, unit) is None


def test_box_sensors_prefers_a_standard_title_with_a_measurement() -> None:
    """Of two temperature sensors, the one with a value and a standard title wins."""
    reading = {"createdAt": "2026-12-18T18:30:00Z", "value": "8.1"}
    box = {
        "sensors": [
            {"title": "Temperatur DHT22", "unit": "°C", "lastMeasurement": reading},
            {"title": "Temperatur", "unit": "°C", "lastMeasurement": None},
            {"title": "Lufttemperatur", "unit": "°C", "lastMeasurement": reading},
            "not a sensor",
        ]
    }
    assert (
        box_sensors(box, OPENSENSEMAP_NOW)[Field.TEMPERATURE]["title"]
        == "Lufttemperatur"
    )
    assert box_sensors({"sensors": None}, OPENSENSEMAP_NOW) == {}


def test_box_sensors_prefers_a_current_number_to_a_standard_title() -> None:
    """A replaced or broken sensor with a standard title does not hide the other."""
    current = {"createdAt": "2026-12-18T18:30:00Z", "value": "8.1"}
    replaced = {"createdAt": "2021-03-01T12:00:00Z", "value": "4.2"}
    broken = {"createdAt": "2026-12-18T18:30:00Z", "value": "nan?"}
    for standard in (replaced, broken):
        box = {
            "sensors": [
                {"title": "Temperatur", "unit": "°C", "lastMeasurement": standard},
                {"title": "Temp BME280", "unit": "°C", "lastMeasurement": current},
            ]
        }
        assert (
            box_sensors(box, OPENSENSEMAP_NOW)[Field.TEMPERATURE]["title"]
            == "Temp BME280"
        ), standard


def test_station_payload_lists_fresh_boxes_of_the_area() -> None:
    """Silent, never sending, temperature-less and outside boxes are left out."""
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
        "pm10",
        "pm25",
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
        {"_id": "x", "currentLocation": {"coordinates": [7.48, 51.51]}},
        {"_id": "x", "currentLocation": {"coordinates": [7.48, 51.51]}, "sensors": []},
    ],
    ids=[
        "not_a_dict",
        "no_id",
        "no_location",
        "short",
        "not_numbers",
        "sensors_missing",
        "no_sensors",
    ],
)
def test_station_payload_skips_broken_boxes(box: Any) -> None:
    """A box without id, position or sensors is ignored."""
    assert station_payload([box], AREA, OPENSENSEMAP_NOW) == {"boxes": []}


def test_future_sensor_does_not_hide_recent_temperature(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """A bad clock cannot displace another temperature sensor in the same box."""
    box = copy.deepcopy(boxes_by_id()[OPENSENSEMAP_WARM])
    future_sensor = {
        "title": "Lufttemperatur",
        "unit": "°C",
        "lastMeasurement": {
            "createdAt": (OPENSENSEMAP_NOW + timedelta(minutes=3)).isoformat(),
            "value": "42",
        },
    }
    box["sensors"][:0] = [future_sensor, future_sensor]
    with caplog.at_level(logging.DEBUG):
        measurements = parse_measurements([box], OPENSENSEMAP_NOW)
    assert (
        caplog.messages.count("openSenseMap skipped 2 future-dated readings in a box")
        == 1
    )
    [reading] = measurements[OPENSENSEMAP_WARM]
    assert reading.timestamp <= OPENSENSEMAP_NOW
    assert reading.values[Field.TEMPERATURE] == 26.98

    box["sensors"] = [future_sensor]
    assert parse_measurements([box], OPENSENSEMAP_NOW) == {}
    assert station_payload([box], AREA, OPENSENSEMAP_NOW) == {"boxes": []}


def test_parse_measurements_normalises_the_pressure() -> None:
    """Pa labelled hPa is converted; sea level pressure and dew point are not used."""
    measurements = parse_measurements(opensensemap_boxes(), OPENSENSEMAP_NOW)
    assert {SILENT, ECOWITT} <= set(measurements)
    assert not {NO_TEMPERATURE, NEVER_SENT} & set(measurements), (
        "no temperature, no measurement"
    )
    silent = measurements[SILENT][0]
    assert silent.values[Field.PRESSURE] == pytest.approx(1020.78, abs=0.01)
    assert silent.timestamp.isoformat() == "2026-10-30T15:31:32.755000+00:00"
    assert measurements[ECOWITT][0].values == {
        Field.TEMPERATURE: 4.1,
        Field.HUMIDITY: 93.0,
        Field.ILLUMINANCE: 1958.0,
    }, "rel. Luftdruck, Taupunkt and wind (km/h) left out"


def test_parse_measurements_combines_values_measured_together() -> None:
    """A value far from the temperature's time or not a number is left out."""
    box = copy.deepcopy(boxes_by_id()[OPENSENSEMAP_WARM])
    for sensor in box["sensors"]:
        if sensor["title"] == "rel. Luftfeuchte":
            sensor["lastMeasurement"]["createdAt"] = "2026-12-18T17:30:00Z"
        if sensor["title"] == "Luftdruck":
            sensor["lastMeasurement"]["value"] = "n/a"
    values = parse_measurements([box], OPENSENSEMAP_NOW)[OPENSENSEMAP_WARM][0]
    assert values.values == {
        Field.TEMPERATURE: 26.98,
        Field.PM10: 3.23,
        Field.PM25: 1.9,
    }
    for sensor in box["sensors"]:
        if sensor["title"] == "Temperatur":
            sensor["lastMeasurement"]["value"] = None
    assert parse_measurements([box], OPENSENSEMAP_NOW) == {}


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
    assert opensensemap.call_count == 1, "listed once for both"
    assert dict(opensensemap.mock_calls[0][1].query) == {
        "bbox": "7.4027,51.43,7.5973,51.57",
        "exposure": "outdoor",
        "full": "true",
    }, "no limit: the API would return at most 20 boxes"
    with pytest.raises(UnknownNetworkError):
        await async_get_hub(hass, OPENSENSEMAP.id)
    with pytest.raises(UnknownNetworkError):
        await async_get_hub(hass, MANNHEIM.id, AREA)


async def test_restart_keeps_the_request_window_per_area(
    hass: HomeAssistant,
    hass_storage: dict[str, Any],
    opensensemap: AiohttpClientMocker,
) -> None:
    """The requests of one area do not delay another one after a restart."""
    hub = await async_get_hub(hass, OPENSENSEMAP.id, AREA)
    await hub.async_get_stations()
    await hub.async_get_measurements(OPENSENSEMAP_NEAREST)
    await restart(hass)
    assert set(hass_storage[REQUESTS_KEY]["data"]) == {
        "opensensemap_51.50_7.50.measurements",
        "opensensemap_51.50_7.50.stations",
    }
    opensensemap.mock_calls.clear()

    hub = await async_get_hub(hass, OPENSENSEMAP.id, AREA)
    other = await async_get_hub(hass, OPENSENSEMAP.id, Area(51.55, 7.5))
    with pytest.raises(RequestDeferredError):
        await hub.async_get_measurements(OPENSENSEMAP_NEAREST)
    assert opensensemap.call_count == 0, "no request sent"
    await other.async_get_measurements(OPENSENSEMAP_NEAREST)


def hass_storage_payload(hass_storage: dict[str, Any]) -> dict[str, Any]:
    """Return the stored station list of AREA."""
    key = STORAGE_KEY.format(network=hub_key(OPENSENSEMAP.id, AREA))
    return hass_storage[key]["data"]["payload"]


def _provider(hass: HomeAssistant) -> OpenSenseMapProvider:
    return OpenSenseMapProvider(OPENSENSEMAP, AREA, async_get_clientsession(hass))


def _sensor(box_id: str) -> ApiSensor:
    return ApiSensor(box_id, "x", 0, 0, frozenset())


async def test_provider_rejects_an_unexpected_response(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    """A response that is not a list of boxes is an API error, never an empty area."""
    aioclient_mock.get(OPENSENSEMAP.endpoint, json={"code": "BadRequest"})
    provider = _provider(hass)
    with pytest.raises(ApiError):
        await provider.async_get_station_payload()
    with pytest.raises(ApiError):
        await provider.async_get_all_measurements([_sensor(OPENSENSEMAP_NEAREST)])


async def test_boxes_without_sensors_keep_the_stored_list(
    hass: HomeAssistant,
    boxes_at_home: AiohttpClientMocker,
    freezer: FrozenDateTimeFactory,
) -> None:
    """A response without sensors, as of 2026-12-09, is no area without stations."""
    hub = await async_get_hub(hass, OPENSENSEMAP.id, HOME_AREA)
    listed = {station.code for station in await hub.async_get_stations()}
    assert listed
    boxes_at_home.clear_requests()
    bare = [{"id": box_id, "exposure": "outdoor"} for box_id in sorted(listed)]
    mock_opensensemap(boxes_at_home, bare)
    freezer.tick(timedelta(days=1, seconds=1))
    assert {station.code for station in await hub.async_get_stations()} == listed
    with pytest.raises(ApiError):
        await hub.async_get_measurements(BOX_COOL)


async def test_box_back_after_it_left_the_list(
    hass: HomeAssistant,
    boxes_at_home: AiohttpClientMocker,
    freezer: FrozenDateTimeFactory,
) -> None:
    """A box in use is read again at once, not only after the next list refresh."""
    add_home_entry(hass, **with_boxes(BOX_COOL, BOX_PRESSURE))
    hub = await async_get_hub(hass, OPENSENSEMAP.id, HOME_AREA)
    await hub.async_get_stations()
    boxes_at_home.clear_requests()
    others = [box for box in boxes_near_home() if box["_id"] != BOX_COOL]
    mock_opensensemap(boxes_at_home, others)
    freezer.tick(timedelta(days=1, seconds=1))
    await hub.async_get_stations()
    assert hub.station_for_sensor(BOX_COOL) is None
    assert await hub.async_get_measurements(BOX_COOL) == []
    boxes_at_home.clear_requests()
    mock_opensensemap(boxes_at_home, boxes_near_home())
    freezer.tick(timedelta(minutes=15))
    assert await hub.async_get_measurements(BOX_COOL)


async def test_replaced_box_is_not_followed(
    hass: HomeAssistant,
    boxes_at_home: AiohttpClientMocker,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Boxes leave the list while silent, so one next to it is no successor."""
    hub = await async_get_hub(hass, OPENSENSEMAP.id, HOME_AREA)
    await hub.async_get_stations()
    boxes = boxes_near_home()
    [box] = [box for box in boxes if box["_id"] == BOX_COOL]
    box["_id"] = "new"
    boxes_at_home.clear_requests()
    mock_opensensemap(boxes_at_home, boxes)
    freezer.tick(timedelta(days=1, seconds=1))
    await hub.async_get_stations()
    assert hub.station_for_sensor("new") is not None
    assert hub.station_for_sensor(BOX_COOL) is None
    assert hub.successor(BOX_COOL) is None


async def test_ids_of_old_and_new_boxes(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Old boxes have hex ids, those of the new platform lowercase alphanumeric ones."""
    freezer.move_to(OPENSENSEMAP_NOW)
    old = boxes_by_id()[OPENSENSEMAP_NEAREST]
    new = {**old, "_id": "c1t9x0wq2k8m5n3p7r4s6v2y"}
    mock_opensensemap(aioclient_mock, [old, new])
    provider = _provider(hass)
    stations = provider.build_stations(await provider.async_get_station_payload())
    ids = [station.code for station in stations]
    assert ids == [old["_id"], new["_id"]]
    measurements = await provider.async_get_all_measurements(
        [_sensor(box_id) for box_id in ids]
    )
    assert list(measurements) == ids


async def test_indoor_box_is_not_used(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    freezer: FrozenDateTimeFactory,
) -> None:
    """A box that is not outdoors is dropped, even if the API returns it."""
    freezer.move_to(OPENSENSEMAP_NOW)
    indoor = {**boxes_by_id()[OPENSENSEMAP_NEAREST], "exposure": "indoor"}
    mock_opensensemap(aioclient_mock, [indoor, "not a box"])
    provider = _provider(hass)
    assert await provider.async_get_station_payload() == {"boxes": []}
    sensors = [_sensor(OPENSENSEMAP_NEAREST)]
    assert await provider.async_get_all_measurements(sensors) == {}


async def test_one_request_per_refresh(
    hass: HomeAssistant,
    boxes_at_home: AiohttpClientMocker,
    freezer: FrozenDateTimeFactory,
) -> None:
    """One request refreshes all boxes in use; the next one waits for a minute."""
    add_home_entry(hass, **with_boxes(BOX_COOL, BOX_PRESSURE))
    hub = await async_get_hub(hass, OPENSENSEMAP.id, HOME_AREA)
    await hub.async_get_stations()
    assert boxes_at_home.call_count == 1, "station list"
    for box_id in (BOX_COOL, BOX_PRESSURE):
        assert await hub.async_get_measurements(box_id)
    assert boxes_at_home.call_count == 2, "both boxes in one request"
    assert await hub.async_get_measurements(OPENSENSEMAP_WARM)  # not in use, cached
    assert boxes_at_home.call_count == 2
    with pytest.raises(RequestDeferredError):
        await hub.async_get_measurements("unlisted")  # not in the response
    freezer.tick(timedelta(minutes=1, seconds=1))
    assert await hub.async_get_measurements("unlisted") == []
    assert boxes_at_home.call_count == 3


async def test_update_adds_the_new_values(
    hass: HomeAssistant,
    hass_storage: dict[str, Any],
    opensensemap: AiohttpClientMocker,  # noqa: ARG001
    entity_registry: er.EntityRegistry,
) -> None:
    """Right after an update a location has the particulate matter of its boxes."""
    payload = station_payload(opensensemap_boxes(), AREA, OPENSENSEMAP_NOW)
    particles = {Field.PM1, Field.PM25, Field.PM10}
    measuring = [box["id"] for box in payload["boxes"] if particles & {*box["fields"]}]
    for box in payload["boxes"]:
        box["fields"] = [
            field
            for field in box["fields"]
            if field not in particles | {Field.ILLUMINANCE}
        ]
    key = STORAGE_KEY.format(network=hub_key(OPENSENSEMAP.id, AREA))
    hass_storage[key] = {
        "version": STORAGE_VERSION,
        "minor_version": 1,
        "key": key,
        "data": {
            "fetched_at": (OPENSENSEMAP_NOW - timedelta(hours=1)).isoformat(),
            "payload": payload,
        },
    }
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={
            **HOME_DATA,
            CONF_LATITUDE: OPENSENSEMAP_HOME[0],
            CONF_LONGITUDE: OPENSENSEMAP_HOME[1],
            CONF_NETWORK: OPENSENSEMAP.id,
            CONF_AREA: AREA.as_data(),
        },
        options={CONF_TEMPERATURE_SENSORS: measuring},
    )
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    for key in ("pm10", "pm25"):
        assert entity_registry.async_get_entity_id(
            "sensor", DOMAIN, f"{entry.entry_id}_{key}"
        ), key


async def test_rate_limited_station_list_pauses_polling(
    hass: HomeAssistant,
    opensensemap: AiohttpClientMocker,
) -> None:
    """A 429 of the station list also defers the measurement requests."""
    opensensemap.clear_requests()
    opensensemap.get(
        OPENSENSEMAP.endpoint,
        status=HTTPStatus.TOO_MANY_REQUESTS,
        headers={"Retry-After": "120"},
    )
    hub = await async_get_hub(hass, OPENSENSEMAP.id, AREA)
    with pytest.raises(StationListUnavailableError):
        await hub.async_get_stations()
    with pytest.raises(RequestDeferredError):
        await hub.async_get_measurements(OPENSENSEMAP_WARM)
    assert opensensemap.call_count == 1, "no request during Retry-After"


async def test_turned_off_in_yaml(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    api: MagicMock,
    issue_registry: ir.IssueRegistry,
) -> None:
    """Off means no request at all; nothing configured is changed or reported."""
    api.async_get_measurements.side_effect = respond(
        defaultdict(lambda: {Field.TEMPERATURE: CITY_TEMPERATURE})
    )
    options = with_boxes(BOX_COOL)
    city = add_home_entry(hass, **options)
    own = MockConfigEntry(
        domain=DOMAIN,
        data={**HOME_DATA, CONF_NETWORK: OPENSENSEMAP.id, CONF_AREA: [49.45, 8.55]},
        options={CONF_TEMPERATURE_SENSORS: [BOX_COOL]},
    )
    own.add_to_hass(hass)
    old_issue = issue_id(own.entry_id, "station_offline", BOX_COOL)
    ir.async_create_issue(
        hass,
        DOMAIN,
        old_issue,
        is_fixable=True,
        severity=ir.IssueSeverity.WARNING,
        translation_key="station_offline",
    )
    with patch.dict(AREA_PROVIDERS, {OPENSENSEMAP.id: CREATE_OPENSENSEMAP}):
        assert await async_setup_component(
            hass, DOMAIN, {DOMAIN: {CONF_OPENSENSEMAP: False}}
        )
        await hass.async_block_till_done()
        assert city.state is ConfigEntryState.LOADED
        assert city.runtime_data.extra_stations == []
        assert city.options[CONF_EXTRA_NETWORK] == options[CONF_EXTRA_NETWORK]
        assert own.state is ConfigEntryState.SETUP_ERROR
        assert own.reason is not None
        assert "turned off" in own.reason
        assert issue_registry.async_get_issue(DOMAIN, old_issue) is None
        assert not [i for _, i in issue_registry.issues if "station_removed" in i]

        result = await hass.config_entries.options.async_init(city.entry_id)
        assert CONF_EXTRA_SENSORS not in result["data_schema"].schema
        result = await hass.config_entries.options.async_init(own.entry_id)
        assert result["reason"] == "opensensemap_turned_off"
        result = await own.start_reconfigure_flow(hass)
        assert result["reason"] == "opensensemap_turned_off"

        for moved, reason, kept in (
            ((49.46, 8.56), "reconfigure_successful", True),
            ((49.5, 8.6), "reconfigure_successful_extra_removed", False),
        ):
            result = await city.start_reconfigure_flow(hass)
            result = await configure(hass, result, location(*moved))
            result = await configure(
                hass, result, {CONF_ENVIRONMENT: Environment.OPEN_BUILT}
            )
            result = await configure(hass, result, {"next_step_id": "accept"})
            assert result["reason"] == reason
            assert (
                city.options[CONF_EXTRA_NETWORK] == options[CONF_EXTRA_NETWORK]
            ) is kept
    assert aioclient_mock.call_count == 0


async def test_new_location_while_turned_off(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    api: MagicMock,  # noqa: ARG001
) -> None:
    """The setup does not read or offer openSenseMap."""
    assert await async_setup_component(
        hass, DOMAIN, {DOMAIN: {CONF_OPENSENSEMAP: False}}
    )
    with patch.dict(AREA_PROVIDERS, {OPENSENSEMAP.id: CREATE_OPENSENSEMAP}):
        result = await _submit_location(hass, *HOME)
    assert result["step_id"] == "environment"
    assert aioclient_mock.call_count == 0


async def test_location_without_boxes_is_retried(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    freezer: FrozenDateTimeFactory,
    issue_registry: ir.IssueRegistry,
    api: Any,  # noqa: ARG001
) -> None:
    """An empty area is looked up again after an hour and the location recovers."""
    freezer.move_to(OPENSENSEMAP_NOW)
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={
            **HOME_DATA,
            CONF_NETWORK: OPENSENSEMAP.id,
            CONF_AREA: HOME_AREA.as_data(),
        },
        options={CONF_TEMPERATURE_SENSORS: [BOX_COOL]},
    )
    entry.add_to_hass(hass)
    mock_opensensemap(aioclient_mock, [])
    with patch.dict(AREA_PROVIDERS, {OPENSENSEMAP.id: CREATE_OPENSENSEMAP}):
        assert not await hass.config_entries.async_setup(entry.entry_id)
        assert entry.state is ConfigEntryState.SETUP_RETRY
        assert not [i for _, i in issue_registry.issues if "station_removed" in i], (
            "boxes can be missing for a while only"
        )
        freezer.tick(timedelta(hours=1))
        boxes = boxes_near_home()
        for sensor in (sensor for box in boxes for sensor in box["sensors"]):
            if reading := sensor.get("lastMeasurement"):
                reading["createdAt"] = (
                    OPENSENSEMAP_NOW + timedelta(hours=1)
                ).isoformat()
        aioclient_mock.clear_requests()
        mock_opensensemap(aioclient_mock, boxes)
        await hass.config_entries.async_reload(entry.entry_id)
        await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.LOADED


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
    note = result["description_placeholders"]["access_note"]
    assert "Crowd-sourced network" in note
    assert "**Experimental:**" in note
    assert EXPERIMENTAL_INFO_URL in note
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
    assert float(temperature.state) == pytest.approx(9.59, abs=0.05), (
        "median of 10.7, 9.2 and 9.59"
    )
    assert temperature.attributes["dropped_outliers"] == [OPENSENSEMAP_WARM]
    checks = {r["code"]: r for r in temperature.attributes["station_checks"]}
    assert len(checks) == 4
    assert checks[OPENSENSEMAP_WARM]["reason"] == "outlier"
    assert checks[OPENSENSEMAP_WARM]["deviation_k"] == 17.39  # 26.98 - 9.59
    assert checks[OPENSENSEMAP_NEAREST]["name"] == "Wessel Garten"
    assert "reason" not in checks[OPENSENSEMAP_NEAREST]
    assert temperature.attributes[ATTR_ATTRIBUTION] == OPENSENSEMAP.attribution
    assert float(states["pm25"].state) == pytest.approx(2.44), (
        "median of 3.8, 1.98, 2.9 and 1.9"
    )
    assert float(states["pm10"].state) == pytest.approx(3.715), (
        "median of 4.2, 2.78, 5.28 and 3.23"
    )
    assert "pm1" not in states
    assert float(states["pressure"].state) == pytest.approx(984.86, abs=0.05), (
        "Rüdinghausen in Pa and the warm box"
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
    mock_opensensemap(aioclient_mock, [box])
    with patch.dict(AREA_PROVIDERS, {OPENSENSEMAP.id: CREATE_OPENSENSEMAP}):
        result = await _submit_location(hass, *HOME)
    assert result["step_id"] == "network"
    assert result["data_schema"]({})[CONF_NETWORK] == MANNHEIM.id
    labels = [
        option["label"]
        for option in result["data_schema"].schema[CONF_NETWORK].config["options"]
    ]
    assert labels[0] == "openSenseMap · 0 m · crowd-sourced · experimental"
    assert labels[1].startswith(MANNHEIM.name)
    assert (
        EXPERIMENTAL_INFO_URL in result["description_placeholders"]["experimental_note"]
    )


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
    mock_opensensemap(opensensemap, opensensemap_boxes())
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


# Boxes added to a city network location

BOX_COOL = "5fc4d0a4c949b9001b01b72d"  # Gartenbahner, 9.2 °C
BOX_PRESSURE = "669cea8be3b7f10008135d5f"  # Rüdinghausen, 9.59 °C, 984 hPa
HOME_AREA = Area.around(*HOME)
FOUR_BOXES = [OPENSENSEMAP_NEAREST, BOX_COOL, OPENSENSEMAP_WARM, BOX_PRESSURE]
CITY_TEMPERATURE = 9.0


def boxes_near_home() -> list[dict[str, Any]]:
    """Return the four fresh boxes and the silent one, moved 600-1000 m from HOME."""
    boxes = boxes_by_id()
    moved = []
    for distance, box_id in zip(
        (600, 700, 800, 900, 1000),
        (OPENSENSEMAP_NEAREST, BOX_COOL, OPENSENSEMAP_WARM, BOX_PRESSURE, SILENT),
        strict=True,
    ):
        box = copy.deepcopy(boxes[box_id])
        latitude, longitude = offset(distance, 90)
        box["currentLocation"]["coordinates"] = [longitude, latitude]
        moved.append(box)
    return moved


@pytest.mark.parametrize(
    "value",
    [
        None,
        [],
        {CONF_NETWORK: OPENSENSEMAP.id, CONF_TEMPERATURE_SENSORS: [BOX_COOL]},
        {CONF_NETWORK: OPENSENSEMAP.id, CONF_AREA: [49.45, 8.55]},
        {
            CONF_NETWORK: OPENSENSEMAP.id,
            CONF_AREA: [49.45, 8.55],
            CONF_TEMPERATURE_SENSORS: [],
        },
    ],
    ids=["none", "not_a_dict", "no_area", "no_sensors", "empty"],
)
def test_no_boxes_without_area_and_sensors(value: Any) -> None:
    """An option without area or boxes adds nothing."""
    assert ExtraNetwork.from_options({CONF_EXTRA_NETWORK: value}) is None
    assert ExtraNetwork.from_options({}) is None


def with_boxes(*box_ids: str) -> dict[str, Any]:
    """Return the options of a location at HOME with these boxes added."""
    return {
        CONF_EXTRA_NETWORK: ExtraNetwork(
            OPENSENSEMAP.id, HOME_AREA, box_ids
        ).as_options()
    }


@pytest.fixture
def boxes_at_home(
    aioclient_mock: AiohttpClientMocker,
    freezer: FrozenDateTimeFactory,
    api: MagicMock,
) -> Generator[AiohttpClientMocker]:
    """Offer openSenseMap boxes near HOME; every Mannheim station reads 9.0 °C."""
    freezer.move_to(OPENSENSEMAP_NOW)
    api.async_get_measurements.side_effect = respond(
        defaultdict(lambda: {Field.TEMPERATURE: CITY_TEMPERATURE})
    )
    mock_opensensemap(aioclient_mock, boxes_near_home())
    with patch.dict(AREA_PROVIDERS, {OPENSENSEMAP.id: CREATE_OPENSENSEMAP}):
        yield aioclient_mock


def entity_states(
    hass: HomeAssistant, entity_registry: er.EntityRegistry, entry: ConfigEntry
) -> dict[str, Any]:
    """Return the states of a location's entities by key."""
    return {
        registry_entry.unique_id.removeprefix(f"{entry.entry_id}_"): hass.states.get(
            registry_entry.entity_id
        )
        for registry_entry in entity_registry.entities.get_entries_for_config_entry_id(
            entry.entry_id
        )
    }


async def test_city_location_adds_boxes_in_the_options(
    hass: HomeAssistant,
    boxes_at_home: AiohttpClientMocker,
    entity_registry: er.EntityRegistry,
    device_registry: dr.DeviceRegistry,
) -> None:
    """Boxes added in the options are combined with the city stations as reference."""
    entry = add_home_entry(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert boxes_at_home.call_count == 0, "without boxes openSenseMap is never read"
    temperature = entity_states(hass, entity_registry, entry)["temperature"]
    assert temperature.attributes[ATTR_ATTRIBUTION] == MANNHEIM.attribution

    result = await hass.config_entries.options.async_init(entry.entry_id)
    offered = result["data_schema"].schema[CONF_EXTRA_SENSORS].config["options"]
    assert [option["value"] for option in offered] == [
        OPENSENSEMAP_NEAREST,
        BOX_COOL,
        OPENSENSEMAP_WARM,
        BOX_PRESSURE,
    ], "nearest first, the silent box left out"
    assert offered[-1]["label"].endswith(" · humidity,\xa0pressure,\xa0PM2.5,\xa0PM10")
    assert result["data_schema"]({})[CONF_EXTRA_SENSORS] == [], "never pre-selected"
    placeholders = result["description_placeholders"]
    assert placeholders["extra_network"] == "openSenseMap"
    assert "openSenseMap: 0 of at most 6 API requests" in placeholders["extra_budget"]
    assert EXPERIMENTAL_INFO_URL in placeholders["extra_budget"]

    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {
            CONF_TEMPERATURE_SENSORS: [CATALOG_SENSOR],
            CONF_WIND_SENSOR: NO_WIND_SENSOR,
            CONF_SCAN_INTERVAL: "30",
            CONF_DEW_POINT_OFFSET: 0,
            CONF_EXTRA_SENSORS: [BOX_PRESSURE, OPENSENSEMAP_WARM],
        },
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    assert entry.options[CONF_EXTRA_NETWORK] == {
        CONF_NETWORK: OPENSENSEMAP.id,
        CONF_AREA: [49.45, 8.55],
        CONF_TEMPERATURE_SENSORS: [BOX_PRESSURE, OPENSENSEMAP_WARM],
    }
    assert boxes_at_home.call_count == 2, "station list, one measurement request"

    states = entity_states(hass, entity_registry, entry)
    temperature = states["temperature"]
    assert float(temperature.state) == pytest.approx(9.295), "median of 9.0 and 9.59"
    assert temperature.attributes["dropped_outliers"] == [OPENSENSEMAP_WARM], (
        "the warm box is checked against the city station"
    )
    assert temperature.attributes[ATTR_ATTRIBUTION] == (
        f"{MANNHEIM.attribution}; {OPENSENSEMAP.attribution}"
    )
    warm = states[f"station_{OPENSENSEMAP.id}_{OPENSENSEMAP_WARM}"]
    assert float(warm.state) == pytest.approx(26.98), "an outlier keeps its value"
    assert warm.attributes["used"] is False
    assert states[f"station_{OPENSENSEMAP.id}_{BOX_PRESSURE}"].attributes["used"]
    assert states[f"station_{MANNHEIM.id}_{CATALOG_SENSOR}"].attributes["used"]
    assert f"station_{MANNHEIM.id}_{NEAREST_SENSOR}" not in states, "deselected"
    assert float(states["pressure"].state) == pytest.approx(984.86, abs=0.01), (
        "the warm box keeps its pressure"
    )
    stations = {s["code"]: s for s in await get_stations(hass, entry.entry_id)}
    assert len(stations) == 3
    assert stations[BOX_PRESSURE]["network"] == OPENSENSEMAP.id
    assert stations[BOX_PRESSURE]["used"] is True
    assert stations[BOX_PRESSURE]["local_climate_zone"] is None
    assert stations[OPENSENSEMAP_WARM]["reason"] == "outlier"
    assert stations[OPENSENSEMAP_WARM]["temperature"] == pytest.approx(26.98), (
        "the action keeps the value of an outlier"
    )
    assert boxes_at_home.call_count == 2, "the action sends no request"
    [device] = dr.async_entries_for_config_entry(device_registry, entry.entry_id)
    assert device.model == f"{MANNHEIM.name} + openSenseMap"
    assert device.manufacturer == MANNHEIM.operator

    diagnostics = await async_get_config_entry_diagnostics(hass, entry)
    assert diagnostics["entry"]["options"][CONF_EXTRA_NETWORK][CONF_AREA] == (
        "**REDACTED**"
    )
    added = diagnostics["extra_network"]
    assert added["id"] == OPENSENSEMAP.id
    assert [station["code"] for station in added["stations"]] == [
        BOX_PRESSURE,
        OPENSENSEMAP_WARM,
    ]


def add_area_entry(hass: HomeAssistant, interval: int) -> MockConfigEntry:
    """Add an openSenseMap location of HOME_AREA."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={**HOME_DATA, CONF_NETWORK: OPENSENSEMAP.id, CONF_AREA: [49.45, 8.55]},
        options={
            CONF_TEMPERATURE_SENSORS: FOUR_BOXES,
            CONF_WIND_SENSOR: None,
            CONF_SCAN_INTERVAL: interval,
        },
    )
    entry.add_to_hass(hass)
    return entry


async def set_planned_budget(hass: HomeAssistant, per_hour: int) -> None:
    """Change the planned budget of HOME_AREA."""
    hub = await async_get_hub(hass, OPENSENSEMAP.id, HOME_AREA)
    limits = replace(OPENSENSEMAP.limits, planned_per_hour=per_hour)
    hub.provider.network = replace(OPENSENSEMAP, limits=limits)


@pytest.mark.parametrize("city", [False, True], ids=["area", "city_with_boxes"])
async def test_locations_of_an_area_share_its_request(
    hass: HomeAssistant,
    boxes_at_home: AiohttpClientMocker,  # noqa: ARG001
    city: bool,  # noqa: FBT001
) -> None:
    """Locations with different intervals plan one request and can all be changed."""
    if city:
        entries = [
            add_home_entry(hass, **with_boxes(BOX_COOL), **{CONF_SCAN_INTERVAL: 10}),
            add_home_entry(hass, **with_boxes(BOX_COOL), **{CONF_SCAN_INTERVAL: 15}),
        ]
        stations = {
            CONF_TEMPERATURE_SENSORS: [CATALOG_SENSOR],
            CONF_EXTRA_SENSORS: [BOX_COOL],
        }
    else:
        entries = [add_area_entry(hass, 10), add_area_entry(hass, 15)]
        stations = {CONF_TEMPERATURE_SENSORS: FOUR_BOXES}
    for entry in entries:
        result = await hass.config_entries.options.async_init(entry.entry_id)
        placeholders = result["description_placeholders"]
        if city:
            assert "openSenseMap: 6 of at most 6" in placeholders["extra_budget"]
        else:
            assert placeholders["planned"] == "6", "the shortest interval counts"
        result = await hass.config_entries.options.async_configure(
            result["flow_id"],
            {
                **stations,
                CONF_WIND_SENSOR: NO_WIND_SENSOR,
                CONF_SCAN_INTERVAL: str(entry.options[CONF_SCAN_INTERVAL]),
                CONF_DEW_POINT_OFFSET: 0.5,
            },
        )
        assert result["type"] is FlowResultType.CREATE_ENTRY, result["errors"]
        await hass.async_block_till_done()


async def test_new_location_in_a_used_area(
    hass: HomeAssistant,
    boxes_at_home: AiohttpClientMocker,  # noqa: ARG001
) -> None:
    """Other locations of an area leave room for the default interval."""
    add_area_entry(hass, 10)
    add_area_entry(hass, 15)
    hub = await async_get_hub(hass, OPENSENSEMAP.id, HOME_AREA)
    selection = StationSelection(
        hass,
        hub,
        await hub.async_get_stations(),
        (*HOME, 3000.0, Environment.OPEN_BUILT),
    )
    assert selection.others == 6
    assert not selection.budget_used()
    assert selection.recommendation_fits()
    assert selection.fitting_interval(4, NO_WIND_SENSOR) == 15
    budget = (await selection.async_map_payload(FOUR_BOXES, NO_WIND_SENSOR))["budget"]
    assert (budget["others"], budget["shared"]) == (6, True)


async def test_polling_of_many_locations_stays_within_the_limits(
    hass: HomeAssistant,
    boxes_at_home: AiohttpClientMocker,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Polled every minute, the cache lets at most 7 requests an hour through."""
    add_home_entry(hass, **with_boxes(BOX_COOL))
    hub = await async_get_hub(hass, OPENSENSEMAP.id, HOME_AREA)
    await hub.async_get_stations()
    requests = []
    for minute in range(180):
        before = boxes_at_home.call_count
        await hub.async_get_measurements(BOX_COOL)  # raises if deferred
        if boxes_at_home.call_count > before:
            requests.append(minute)
        freezer.tick(timedelta(minutes=1))
    per_hour = [sum(0 <= r - start < 60 for r in requests) for start in requests]
    assert max(per_hour) == 7
    assert max(per_hour) <= OPENSENSEMAP.limits.per_hour


async def test_new_box_value_keeps_a_location_without_listed_stations(
    hass: HomeAssistant,
    boxes_at_home: AiohttpClientMocker,
    api: MagicMock,
    freezer: FrozenDateTimeFactory,
) -> None:
    """A new value of a box does not stop a location its city list lacks for a day."""
    old = boxes_near_home()
    for box in old:
        box["sensors"] = [s for s in box["sensors"] if s["unit"] not in {"Pa", "hPa"}]
    boxes_at_home.clear_requests()
    mock_opensensemap(boxes_at_home, old)
    entry = add_home_entry(hass, **with_boxes(BOX_PRESSURE))
    assert await hass.config_entries.async_setup(entry.entry_id)
    coordinator = entry.runtime_data

    freezer.tick(timedelta(days=1))
    today = json.dumps(boxes_near_home()).replace("2026-12-18T", "2026-12-19T")
    boxes_at_home.clear_requests()
    mock_opensensemap(boxes_at_home, json.loads(today))
    api.async_get_sensors_payload.return_value = without_sensor(CATALOG_SENSOR)
    await coordinator.async_refresh()
    await hass.async_block_till_done()
    box = coordinator.extra.hub.listed_sensor(BOX_PRESSURE)
    assert Field.PRESSURE in box.parameters, "the box has a new value"
    assert entry.state is ConfigEntryState.LOADED
    assert coordinator.data.temperature is not None


async def test_box_back_in_the_list_is_no_suggestion(
    hass: HomeAssistant,
    boxes_at_home: AiohttpClientMocker,
    freezer: FrozenDateTimeFactory,
    issue_registry: ir.IssueRegistry,
) -> None:
    """Boxes leave the list while silent, so a nearer one is not new."""
    boxes_at_home.clear_requests()
    mock_opensensemap(boxes_at_home, boxes_near_home()[1:])
    entry = add_area_entry(hass, 30)
    hass.config_entries.async_update_entry(
        entry, options={**entry.options, CONF_TEMPERATURE_SENSORS: [BOX_PRESSURE]}
    )
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    boxes_at_home.clear_requests()
    mock_opensensemap(boxes_at_home, boxes_near_home())
    freezer.tick(timedelta(days=1))
    coordinator = entry.runtime_data
    await coordinator.async_refresh()
    assert coordinator.hub.is_new(OPENSENSEMAP_NEAREST), "the list was refreshed"
    assert not [
        issue for _, issue in issue_registry.issues if issue.startswith("new_stations")
    ]


async def test_boxes_share_the_budget_of_their_area(
    hass: HomeAssistant,
    boxes_at_home: AiohttpClientMocker,  # noqa: ARG001
) -> None:
    """Boxes of a city location count against the area's budget, like its locations."""
    await set_planned_budget(hass, 5)
    other = add_area_entry(hass, 10)  # 6 requests per hour, over the budget
    entry = add_home_entry(hass, **with_boxes(BOX_PRESSURE))
    assert hub_entries(hass, OPENSENSEMAP.id, HOME_AREA) == [
        (other, FOUR_BOXES),
        (entry, [BOX_PRESSURE]),
    ], "the area's hub fetches the boxes of both"
    assert hub_entries(hass, MANNHEIM.id) == [(entry, [CATALOG_SENSOR])]

    result = await hass.config_entries.options.async_init(entry.entry_id)
    user_input = {
        CONF_TEMPERATURE_SENSORS: [CATALOG_SENSOR],
        CONF_WIND_SENSOR: NO_WIND_SENSOR,
        CONF_SCAN_INTERVAL: "30",
        CONF_DEW_POINT_OFFSET: 0,
    }
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {
            **user_input,
            CONF_EXTRA_SENSORS: [BOX_PRESSURE],
            CONF_ALLOW_UNLIMITED_REQUESTS: True,
        },
    )
    assert result["errors"] == {"base": "over_budget"}
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {**user_input, CONF_EXTRA_SENSORS: []}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    assert entry.options[CONF_EXTRA_NETWORK] is None


async def test_moved_location_offers_no_recommendation_over_the_area_budget(
    hass: HomeAssistant,
    boxes_at_home: AiohttpClientMocker,  # noqa: ARG001
) -> None:
    """The recommendation is not offered if the kept boxes exceed the area budget."""
    await set_planned_budget(hass, 5)
    add_area_entry(hass, 10)  # 6 requests per hour, over the budget
    entry = add_home_entry(hass, **with_boxes(BOX_PRESSURE))
    result = await entry.start_reconfigure_flow(hass)
    result = await configure(hass, result, location(*HOME))
    result = await configure(hass, result, {CONF_ENVIRONMENT: Environment.OPEN_BUILT})
    assert result["menu_options"] == ["map", "list"]


async def test_more_boxes_than_allowed(
    hass: HomeAssistant,
    boxes_at_home: AiohttpClientMocker,
) -> None:
    """At most MAX_SELECTED_STATIONS boxes can be added."""
    boxes = boxes_near_home()
    for number in range(MAX_SELECTED_STATIONS):
        box = copy.deepcopy(boxes[1])
        box["_id"] = f"{number:024x}"
        boxes.append(box)
    boxes_at_home.clear_requests()
    mock_opensensemap(boxes_at_home, boxes)
    result = await _city_location_at_stations_menu(hass)
    result = await configure(hass, result, {"next_step_id": "list"})
    result = await configure(
        hass,
        result,
        {
            CONF_TEMPERATURE_SENSORS: [NEAREST_SENSOR],
            CONF_WIND_SENSOR: NO_WIND_SENSOR,
            CONF_EXTRA_SENSORS: [BOX_COOL, *(box["_id"] for box in boxes[-6:])],
        },
    )
    assert result["errors"] == {CONF_EXTRA_SENSORS: "too_many_stations"}


async def _city_location_at_stations_menu(hass: HomeAssistant) -> ConfigFlowResult:
    result = await _submit_location(hass, *HOME)
    result = await configure(hass, result, {CONF_NETWORK: MANNHEIM.id})
    result = await configure(hass, result, {CONF_ENVIRONMENT: Environment.OPEN_BUILT})
    assert result["step_id"] == "stations"
    assert (
        "openSenseMap stations nearby"
        in (result["description_placeholders"]["extra_budget"])
    )
    return result


async def test_new_city_location_with_boxes_from_the_list(
    hass: HomeAssistant,
    boxes_at_home: AiohttpClientMocker,  # noqa: ARG001
) -> None:
    """Setup offers the boxes in the list; the recommendation has none."""
    result = await _city_location_at_stations_menu(hass)
    result = await configure(hass, result, {"next_step_id": "list"})
    assert result["data_schema"]({})[CONF_EXTRA_SENSORS] == []
    result = await configure(
        hass,
        result,
        {
            CONF_TEMPERATURE_SENSORS: [NEAREST_SENSOR],
            CONF_WIND_SENSOR: NO_WIND_SENSOR,
            CONF_EXTRA_SENSORS: [BOX_COOL],
        },
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"][CONF_NETWORK] == MANNHEIM.id
    assert CONF_AREA not in result["data"]
    assert result["options"][CONF_EXTRA_NETWORK] == {
        CONF_NETWORK: OPENSENSEMAP.id,
        CONF_AREA: [49.45, 8.55],
        CONF_TEMPERATURE_SENSORS: [BOX_COOL],
    }


async def test_new_city_location_with_boxes_from_the_map(
    hass: HomeAssistant,
    boxes_at_home: AiohttpClientMocker,  # noqa: ARG001
    hass_client_no_auth: ClientSessionGenerator,
) -> None:
    """The map shows the boxes apart from the city stations and saves them."""
    hass.config.internal_url = "http://homeassistant.local:8123"
    result = await _city_location_at_stations_menu(hass)
    result = await configure(hass, result, {"next_step_id": "map"})
    path = urlparse(result["url"]).path
    client = await hass_client_no_auth()

    page = await (await client.get(path)).text()
    config = json.loads(page.split('id="config">', 1)[1].split("</script>", 1)[0])
    boxes = [station for station in config["stations"] if station["extra"]]
    assert [box["id"] for box in boxes][:2] == [OPENSENSEMAP_NEAREST, BOX_COOL]
    assert boxes[0]["number"] > max(
        station["number"] for station in config["stations"] if not station["extra"]
    ), "boxes are numbered after the city stations"
    assert config["extra_selected"] == []
    assert config["budget"]["extra"]["name"] == "openSenseMap"
    assert config["budget"]["extra"]["requests"][:3] == [0, 1, 1]
    assert config["budget"]["extra"]["shared"] is True
    assert config["budget"]["shared"] is False, "city locations add up"
    assert "{network}" in config["text"]["legend_extra"]

    body = {CONF_TEMPERATURE_SENSORS: [NEAREST_SENSOR], CONF_WIND_SENSOR: "none"}
    rejected = await client.post(path, json={**body, CONF_EXTRA_SENSORS: [SILENT]})
    assert await rejected.json() == {"error": "unknown_station"}
    saved = await client.post(path, json={**body, CONF_EXTRA_SENSORS: [BOX_COOL]})
    assert await saved.json() == {"ok": True}
    result = await configure(hass, result)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["options"][CONF_EXTRA_NETWORK][CONF_TEMPERATURE_SENSORS] == [BOX_COOL]


async def test_reconfigure_keeps_the_boxes_still_listed(
    hass: HomeAssistant,
    boxes_at_home: AiohttpClientMocker,  # noqa: ARG001
) -> None:
    """Moving a location keeps the boxes its area still lists, also on accept."""
    entry = add_home_entry(hass, **with_boxes(BOX_COOL, SILENT))
    result = await entry.start_reconfigure_flow(hass)
    result = await configure(hass, result, location(*HOME))
    result = await configure(hass, result, {CONF_ENVIRONMENT: Environment.OPEN_BUILT})
    result = await configure(hass, result, {"next_step_id": "accept"})
    assert result["reason"] == "reconfigure_successful"
    assert entry.options[CONF_EXTRA_NETWORK][CONF_TEMPERATURE_SENSORS] == [BOX_COOL]


async def test_silent_added_box_has_no_repair(
    hass: HomeAssistant,
    boxes_at_home: AiohttpClientMocker,  # noqa: ARG001
    issue_registry: ir.IssueRegistry,
) -> None:
    """Setup clears old repairs for a box that aged out of the list."""
    entry = add_home_entry(hass, **with_boxes(BOX_COOL, SILENT))
    for kind in ("station_removed", "station_offline", "extra_station_offline"):
        ir.async_create_issue(
            hass,
            DOMAIN,
            issue_id(entry.entry_id, kind, SILENT),
            is_fixable=True,
            data={ISSUE_ENTRY_ID: entry.entry_id, ISSUE_SENSOR_ID: SILENT},
            severity=ir.IssueSeverity.WARNING,
            translation_key=kind,
        )
    assert await hass.config_entries.async_setup(entry.entry_id)
    for kind in ("station_removed", "station_offline", "extra_station_offline"):
        assert (
            issue_registry.async_get_issue(
                DOMAIN, issue_id(entry.entry_id, kind, SILENT)
            )
            is None
        ), f"silent box must have no {kind} repair"
    assert entry.runtime_data.extra_stations[0].code == BOX_COOL
    assert (
        entry.options[CONF_EXTRA_NETWORK]
        == with_boxes(BOX_COOL, SILENT)[CONF_EXTRA_NETWORK]
    )


@pytest.mark.parametrize(
    "kind", ["extra_station_offline", "station_offline", "station_removed"]
)
async def test_added_box_repair_keeps_city_stations(  # noqa: PLR0913, PLR0917
    hass: HomeAssistant,
    boxes_at_home: AiohttpClientMocker,  # noqa: ARG001
    freezer: FrozenDateTimeFactory,
    hass_client: ClientSessionGenerator,
    issue_registry: ir.IssueRegistry,
    kind: str,
) -> None:
    """Repair touches only the selected box, including for a legacy issue."""
    box = BOX_COOL if kind == "extra_station_offline" else SILENT
    other_boxes = (BOX_PRESSURE,) if kind != "station_removed" else ()
    city_options = {
        CONF_TEMPERATURE_SENSORS: [NEAREST_SENSOR, SECOND_SENSOR],
        CONF_WIND_SENSOR: NEAREST_WIND_SENSOR,
    }
    entry = add_home_entry(hass, **city_options, **with_boxes(box, *other_boxes))
    assert await hass.config_entries.async_setup(entry.entry_id)
    issue = issue_id(entry.entry_id, kind, box)
    if kind == "extra_station_offline":
        freezer.tick(CROWD_STATION_OFFLINE_AFTER + timedelta(seconds=1))
        await entry.runtime_data.async_refresh()
        created = issue_registry.async_get_issue(DOMAIN, issue)
        assert created is not None, "a listed box that goes offline needs a repair"
        assert created.translation_placeholders["network"] == "openSenseMap"
        assert created.translation_placeholders["station"] == "Gartenbahner"
        freezer.move_to(OPENSENSEMAP_NOW)  # Keep the repairs API token valid.
    else:
        ir.async_create_issue(
            hass,
            DOMAIN,
            issue,
            is_fixable=True,
            data={ISSUE_ENTRY_ID: entry.entry_id, ISSUE_SENSOR_ID: box},
            severity=ir.IssueSeverity.WARNING,
            translation_key=kind,
            translation_placeholders={"entry": entry.title, "station": box},
        )
    assert await async_setup_component(hass, "repairs", {})
    client = await hass_client()
    result = await start_fix(client, issue)
    assert result["step_id"] == "remove_box"
    result = await fix_step(client, result, {})
    assert result["type"] == "create_entry"
    await hass.async_block_till_done()
    assert all(entry.options[key] == value for key, value in city_options.items())
    assert ExtraNetwork.from_options(entry.options) == (
        ExtraNetwork(OPENSENSEMAP.id, HOME_AREA, other_boxes) if other_boxes else None
    )
    assert entry.state is ConfigEntryState.LOADED
    assert issue_registry.async_get_issue(DOMAIN, issue) is None


async def test_added_box_gone_while_running_has_no_repair(
    hass: HomeAssistant,
    boxes_at_home: AiohttpClientMocker,
    freezer: FrozenDateTimeFactory,
    issue_registry: ir.IssueRegistry,
) -> None:
    """A box that leaves the area's list raises no repair."""
    entry = add_home_entry(hass, **with_boxes(BOX_COOL, BOX_PRESSURE))
    assert await hass.config_entries.async_setup(entry.entry_id)
    coordinator = entry.runtime_data
    boxes_at_home.clear_requests()
    mock_opensensemap(
        boxes_at_home,
        [box for box in boxes_near_home() if box["_id"] != BOX_COOL],
    )
    freezer.tick(timedelta(days=1, seconds=1))
    # Another location of the area refreshes the shared list.
    await required(coordinator.extra).hub.async_get_stations()
    await coordinator.async_refresh()
    for kind in ("station_removed", "station_offline", "extra_station_offline"):
        assert (
            issue_registry.async_get_issue(
                DOMAIN, issue_id(entry.entry_id, kind, BOX_COOL)
            )
            is None
        ), f"a box gone from the list must have no {kind} repair"
    assert entry.state is ConfigEntryState.LOADED


async def test_offline_repair_of_an_added_box_expires_with_its_listing(
    hass: HomeAssistant,
    boxes_at_home: AiohttpClientMocker,  # noqa: ARG001
    freezer: FrozenDateTimeFactory,
    issue_registry: ir.IssueRegistry,
) -> None:
    """The update refreshes the area's list, so a long silent box loses its repair."""
    entry = add_home_entry(hass, **with_boxes(BOX_COOL))
    assert await hass.config_entries.async_setup(entry.entry_id)
    coordinator = entry.runtime_data
    issue = issue_id(entry.entry_id, "extra_station_offline", BOX_COOL)
    freezer.tick(CROWD_STATION_OFFLINE_AFTER + timedelta(seconds=1))
    await coordinator.async_refresh()
    assert issue_registry.async_get_issue(DOMAIN, issue), "silent for two days"
    freezer.tick(timedelta(days=3))
    await coordinator.async_refresh()
    assert issue_registry.async_get_issue(DOMAIN, issue) is None, (
        "a box silent for longer than SILENT_BOX_KEPT has no repair"
    )


async def test_repair_of_a_deselected_sensor_closes(
    hass: HomeAssistant,
    boxes_at_home: AiohttpClientMocker,  # noqa: ARG001
    hass_client: ClientSessionGenerator,
) -> None:
    """A leftover repair for a sensor no longer selected changes nothing."""
    entry = add_home_entry(hass, **with_boxes(BOX_COOL))
    assert await hass.config_entries.async_setup(entry.entry_id)
    options = dict(entry.options)
    issue = issue_id(entry.entry_id, "station_offline", SILENT)
    ir.async_create_issue(
        hass,
        DOMAIN,
        issue,
        is_fixable=True,
        data={ISSUE_ENTRY_ID: entry.entry_id, ISSUE_SENSOR_ID: SILENT},
        severity=ir.IssueSeverity.WARNING,
        translation_key="station_offline",
        translation_placeholders={"entry": entry.title, "station": SILENT},
    )
    assert await async_setup_component(hass, "repairs", {})
    client = await hass_client()
    result = await start_fix(client, issue)
    assert result["type"] == "create_entry"
    assert entry.options == options


async def test_repair_removes_the_last_box(
    hass: HomeAssistant,
    boxes_at_home: AiohttpClientMocker,
) -> None:
    """Fixing the only box the area lists removes it instead of keeping it."""
    boxes_at_home.clear_requests()
    mock_opensensemap(boxes_at_home, boxes_near_home()[1:2])
    entry = add_home_entry(hass, **with_boxes(BOX_COOL))
    hub = await async_get_entry_hub(hass, entry.data)
    selection, extra_selected = await async_entry_selection(
        hass, entry, hub, await hub.async_get_stations(), 15, exclude=BOX_COOL
    )
    assert extra_selected == []
    assert extra_option(selection, extra_selected, entry.options) is None


async def test_boxes_without_their_station_list(
    hass: HomeAssistant,
    boxes_at_home: AiohttpClientMocker,
) -> None:
    """Without the area's station list setup waits; the options keep the boxes."""
    boxes_at_home.clear_requests()
    boxes_at_home.get(OPENSENSEMAP.endpoint, status=HTTPStatus.INTERNAL_SERVER_ERROR)
    entry = add_home_entry(hass, **with_boxes(BOX_COOL))
    assert not await hass.config_entries.async_setup(entry.entry_id)
    assert entry.state is ConfigEntryState.SETUP_RETRY

    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert CONF_EXTRA_SENSORS not in result["data_schema"].schema
    assert result["description_placeholders"]["extra_budget"] == ""
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {
            CONF_TEMPERATURE_SENSORS: [CATALOG_SENSOR],
            CONF_WIND_SENSOR: NO_WIND_SENSOR,
            CONF_SCAN_INTERVAL: "30",
            CONF_DEW_POINT_OFFSET: 0,
        },
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options[CONF_EXTRA_NETWORK] == with_boxes(BOX_COOL)[CONF_EXTRA_NETWORK]
