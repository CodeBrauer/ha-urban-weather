"""Tests for the config flow, the interactive map step and the options flow."""

from __future__ import annotations

from datetime import timedelta
from http import HTTPStatus
from typing import TYPE_CHECKING, Any
from unittest.mock import patch
from urllib.parse import urlparse

import pytest
from homeassistant.config_entries import SOURCE_USER
from homeassistant.const import (
    CONF_LATITUDE,
    CONF_LOCATION,
    CONF_SHOW_ON_MAP,
)
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant.common import MockConfigEntry

from custom_components.urban_weather.const import (
    CONF_ALLOW_UNLIMITED_REQUESTS,
    CONF_DEW_POINT_OFFSET,
    CONF_ENVIRONMENT,
    CONF_EXTRA_NETWORK,
    CONF_NETWORK,
    CONF_SCAN_INTERVAL,
    CONF_TEMPERATURE_SENSORS,
    CONF_WIND_SENSOR,
    DOMAIN,
    NO_WIND_SENSOR,
    Environment,
)
from custom_components.urban_weather.hub import (
    DATA_TURNED_OFF,
    ExtraNetwork,
    async_get_hub,
)
from custom_components.urban_weather.provider import ApiConnectionError, Area
from custom_components.urban_weather.providers import AREA_PROVIDERS
from custom_components.urban_weather.providers.mannheim import MANNHEIM
from custom_components.urban_weather.providers.opensensemap import OPENSENSEMAP

from .common import (
    CATALOG_SENSOR,
    HOME,
    HOME_DATA,
    HOME_UNIQUE_ID,
    NEAREST_SENSOR,
    NEAREST_WIND_SENSOR,
    OPENSENSEMAP_HOME,
    OPENSENSEMAP_NEAREST,
    OPENSENSEMAP_NOW,
    SECOND_SENSOR,
    add_home_entry,
    add_location,
    configure,
    location,
    mock_opensensemap,
    opensensemap_boxes,
)

if TYPE_CHECKING:
    from collections.abc import Generator
    from unittest.mock import AsyncMock, MagicMock

    from freezegun.api import FrozenDateTimeFactory
    from homeassistant.config_entries import ConfigFlowResult
    from homeassistant.core import HomeAssistant
    from pytest_homeassistant.test_util.aiohttp import AiohttpClientMocker
    from pytest_homeassistant.typing import ClientSessionGenerator

pytestmark = pytest.mark.usefixtures("enable_custom_integrations", "api")

CREATE_OPENSENSEMAP = AREA_PROVIDERS[OPENSENSEMAP.id]
MUNICH = (48.137, 11.575)
DENSE_PLACE = (49.498952, 8.467278)  # 2306LH126, LCZ 2
DENSE_SENSOR = "846c0b2b-4a6f-48ed-9383-d975cae2823f"  # 2306LH126


@pytest.fixture(autouse=True)
def setup_entry() -> Generator[AsyncMock]:
    """Do not set up created or reloaded entries (see test_init)."""
    with patch(
        "custom_components.urban_weather.async_setup_entry", return_value=True
    ) as setup:
        yield setup


async def start_at_stations_menu(
    hass: HomeAssistant, place: tuple[float, float] = HOME
) -> ConfigFlowResult:
    """Run the user flow up to the station menu."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    result = await configure(hass, result, location(*place))
    result = await configure(hass, result, {CONF_ENVIRONMENT: Environment.OPEN_BUILT})
    assert result["type"] is FlowResultType.MENU
    return result


# User flow


async def test_user_flow_accepts_recommendation(hass: HomeAssistant) -> None:
    """Location, surroundings, recommendation: one station plus wind."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "user"

    result = await configure(hass, result, location(*HOME))
    assert result["step_id"] == "environment"

    result = await configure(hass, result, {CONF_ENVIRONMENT: Environment.OPEN_BUILT})
    assert result["menu_options"] == ["accept", "map", "list"]
    assert "2507LH096" in result["description_placeholders"]["recommended_list"]

    result = await configure(hass, result, {"next_step_id": "accept"})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Seckenheim"
    assert result["result"].unique_id == HOME_UNIQUE_ID
    assert result["data"] == HOME_DATA
    assert result["options"] == {
        CONF_TEMPERATURE_SENSORS: [NEAREST_SENSOR],
        CONF_WIND_SENSOR: NEAREST_WIND_SENSOR,
        CONF_EXTRA_NETWORK: None,
        CONF_SCAN_INTERVAL: 15,
        CONF_DEW_POINT_OFFSET: 0.0,
    }


async def test_title_is_home_name_at_home(hass: HomeAssistant) -> None:
    """A location at the Home Assistant home gets the home's name."""
    hass.config.latitude, hass.config.longitude = HOME
    result = await start_at_stations_menu(hass)
    result = await configure(hass, result, {"next_step_id": "accept"})
    assert result["title"] == hass.config.location_name


@pytest.mark.parametrize(
    "radius", [0, 100, 50_000], ids=["zero", "too_small", "too_large"]
)
async def test_search_radius_out_of_range(hass: HomeAssistant, radius: float) -> None:
    """The radius must be 500 m to 10 km; the form keeps the input, names the range."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    entered = location(*HOME, radius=radius)
    result = await configure(hass, result, entered)
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "radius_out_of_range"}
    assert result["description_placeholders"] == {
        "min_radius": "500",
        "max_radius": "10",
    }
    assert result["data_schema"]({})[CONF_LOCATION] == entered[CONF_LOCATION]


@pytest.mark.parametrize(
    ("place", "expected"),
    [(HOME, Environment.OPEN_BUILT), (DENSE_PLACE, Environment.DENSE)],
    ids=["open_built", "dense"],
)
async def test_environment_preselected_from_lcz_map(
    hass: HomeAssistant, place: tuple[float, float], expected: Environment
) -> None:
    """The surroundings step suggests the LCZ class of the location."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    result = await configure(hass, result, location(*place))
    assert result["data_schema"]({})[CONF_ENVIRONMENT] == expected


async def test_outside_coverage(hass: HomeAssistant) -> None:
    """Places without a station within 10 km are rejected; the form stays open."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    entered = location(*MUNICH, radius=5000)
    result = await configure(hass, result, entered)
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "outside_coverage"}
    assert result["data_schema"]({})[CONF_LOCATION] == entered[CONF_LOCATION], (
        "the form keeps the entered place and radius"
    )

    result = await configure(hass, result, location(*HOME))
    assert result["step_id"] == "environment"


async def test_location_already_configured(hass: HomeAssistant) -> None:
    """Locations within ~100 m of a configured one are rejected."""
    add_home_entry(hass)
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    result = await configure(hass, result, location(HOME[0] + 0.0002, HOME[1]))
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


@pytest.mark.parametrize("available", [True, False])
async def test_area_after_city_outage(
    hass: HomeAssistant,
    api: MagicMock,
    aioclient_mock: AiohttpClientMocker,
    freezer: FrozenDateTimeFactory,
    *,
    available: bool,
) -> None:
    """Try the area before declaring all networks unreachable."""
    freezer.move_to(OPENSENSEMAP_NOW)
    api.async_get_sensors_payload.side_effect = ApiConnectionError("timeout")
    if available:
        mock_opensensemap(aioclient_mock, opensensemap_boxes())
    else:
        aioclient_mock.get(OPENSENSEMAP.endpoint, status=HTTPStatus.SERVICE_UNAVAILABLE)

    with patch.dict(AREA_PROVIDERS, {OPENSENSEMAP.id: CREATE_OPENSENSEMAP}):
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": SOURCE_USER}
        )
        assert result["step_id"] == "user"
        result = await configure(hass, result, location(*OPENSENSEMAP_HOME))
        api.async_get_sensors_payload.assert_awaited_once()
        if not available:
            assert result["type"] is FlowResultType.ABORT
            assert result["reason"] == "cannot_connect"
            assert OPENSENSEMAP.host in result["description_placeholders"]["host"]
            return
        assert result["step_id"] == "network"
        result = await configure(hass, result, {CONF_NETWORK: OPENSENSEMAP.id})
        result = await configure(
            hass, result, {CONF_ENVIRONMENT: Environment.OPEN_BUILT}
        )
        result = await configure(hass, result, {"next_step_id": "accept"})
        assert result["type"] is FlowResultType.CREATE_ENTRY
        assert result["data"][CONF_NETWORK] == OPENSENSEMAP.id


async def test_empty_area_after_city_outage(
    hass: HomeAssistant, api: MagicMock, aioclient_mock: AiohttpClientMocker
) -> None:
    """An empty area keeps the form open; only a new flow asks the cities again."""
    api.async_get_sensors_payload.side_effect = ApiConnectionError("timeout")
    mock_opensensemap(aioclient_mock, [])
    with patch.dict(AREA_PROVIDERS, {OPENSENSEMAP.id: CREATE_OPENSENSEMAP}):
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": SOURCE_USER}
        )
        for _ in range(2):
            result = await configure(hass, result, location(*HOME))
            assert result["type"] is FlowResultType.FORM
            assert result["errors"] == {"base": "outside_coverage"}
        api.async_get_sensors_payload.assert_awaited_once()

        api.async_get_sensors_payload.side_effect = None
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": SOURCE_USER}
        )
        result = await configure(hass, result, location(*HOME))
        assert result["step_id"] == "environment"


async def test_city_outage_with_area_turned_off(
    hass: HomeAssistant, api: MagicMock
) -> None:
    """An area network turned off in YAML does not keep the flow open."""
    api.async_get_sensors_payload.side_effect = ApiConnectionError("timeout")
    hass.data[DATA_TURNED_OFF] = frozenset({OPENSENSEMAP.id})
    with patch.dict(AREA_PROVIDERS, {OPENSENSEMAP.id: CREATE_OPENSENSEMAP}):
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": SOURCE_USER}
        )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "cannot_connect"
    assert result["description_placeholders"] == {"host": "api.smartmannheim.de"}


async def test_cannot_connect(hass: HomeAssistant, api: MagicMock) -> None:
    """Without station list the flow cannot start."""
    api.async_get_sensors_payload.side_effect = ApiConnectionError("timeout")
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "cannot_connect"
    assert result["description_placeholders"] == {"host": "api.smartmannheim.de"}


async def test_menu_without_accept_when_recommendation_does_not_fit(
    hass: HomeAssistant,
) -> None:
    """
    Two locations using 25 of 28 requests leave no room for station + wind.

    The menu says why; the list starts with the part of the recommendation that fits.
    """
    add_location(hass, 6, 20)
    add_location(hass, 1, 30)
    result = await start_at_stations_menu(hass)
    assert result["menu_options"] == ["map", "list"]
    assert result["description_placeholders"]["budget_note"]
    assert result["description_placeholders"]["planned"] == "28"

    result = await configure(hass, result, {"next_step_id": "list"})
    defaults = result["data_schema"]({})
    assert defaults[CONF_TEMPERATURE_SENSORS] == [NEAREST_SENSOR]
    assert defaults[CONF_WIND_SENSOR] == NO_WIND_SENSOR

    result = await configure(hass, result, defaults)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["options"][CONF_SCAN_INTERVAL] == 20


async def test_no_budget_note_when_recommendation_fits(hass: HomeAssistant) -> None:
    """Without other locations the menu has nothing to explain."""
    result = await start_at_stations_menu(hass)
    assert result["description_placeholders"]["budget_note"] == ""


async def test_budget_used_by_other_locations(hass: HomeAssistant) -> None:
    """Another location using 42 of 28 requests leaves no room: the setup stops."""
    add_location(hass, 6, 10)
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    result = await configure(hass, result, location(*HOME))
    result = await configure(hass, result, {CONF_ENVIRONMENT: Environment.OPEN_BUILT})
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "budget_used"
    assert result["description_placeholders"] == {
        "network": MANNHEIM.name,
        "others": "42",
        "budget": "28",
    }


@pytest.mark.parametrize(
    ("existing_titles", "expected_title"),
    [
        (["Seckenheim"], "Seckenheim (2)"),
        (["Seckenheim", "Seckenheim (2)"], "Seckenheim (3)"),
    ],
)
async def test_title_of_another_location_in_the_same_place(
    hass: HomeAssistant, existing_titles: list[str], expected_title: str
) -> None:
    """Use the first available numerical suffix for a duplicate title."""
    for title in existing_titles:
        other = add_location(hass, 1, 30)
        hass.config_entries.async_update_entry(other, title=title)
    result = await start_at_stations_menu(hass)
    result = await configure(hass, result, {"next_step_id": "accept"})
    assert result["title"] == expected_title


async def test_list_step(hass: HomeAssistant) -> None:
    """The list starts with the recommendation; errors keep the form open."""
    result = await start_at_stations_menu(hass)
    result = await configure(hass, result, {"next_step_id": "list"})
    assert result["step_id"] == "list"
    defaults = result["data_schema"]({})
    assert defaults[CONF_TEMPERATURE_SENSORS] == [NEAREST_SENSOR]
    assert defaults[CONF_WIND_SENSOR] == NEAREST_WIND_SENSOR

    result = await configure(
        hass,
        result,
        {CONF_TEMPERATURE_SENSORS: [], CONF_WIND_SENSOR: NO_WIND_SENSOR},
    )
    assert result["errors"] == {CONF_TEMPERATURE_SENSORS: "no_station_selected"}

    result = await configure(
        hass,
        result,
        {
            CONF_TEMPERATURE_SENSORS: [NEAREST_SENSOR, SECOND_SENSOR],
            CONF_WIND_SENSOR: NO_WIND_SENSOR,
        },
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["options"][CONF_TEMPERATURE_SENSORS] == [
        NEAREST_SENSOR,
        SECOND_SENSOR,
    ]
    assert result["options"][CONF_WIND_SENSOR] is None


# Interactive map (external step)


async def open_map(hass: HomeAssistant) -> tuple[ConfigFlowResult, str]:
    """Run the flow to the map step; return the result and the page path."""
    hass.config.internal_url = "http://homeassistant.local:8123"
    result = await start_at_stations_menu(hass)
    result = await configure(hass, result, {"next_step_id": "map"})
    assert result["type"] is FlowResultType.EXTERNAL_STEP
    url = urlparse(result["url"])
    assert url.netloc == "homeassistant.local:8123"
    return result, url.path


async def test_map_rechecks_restored_limit(
    hass: HomeAssistant, hass_client_no_auth: ClientSessionGenerator
) -> None:
    """A pending map choice cannot bypass a restored shared Mannheim limit."""
    hub = await async_get_hub(hass, MANNHEIM.id)
    hub.async_set_allow_unlimited_requests(allow=True)
    result, path = await open_map(hass)
    client = await hass_client_no_auth()
    ids = [
        s.temperature_sensor_id
        for s in await hub.async_get_stations()
        if s.temperature_sensor
    ][:7]
    saved = await client.post(
        path,
        json={
            CONF_TEMPERATURE_SENSORS: ids,
            CONF_WIND_SENSOR: NO_WIND_SENSOR,
        },
    )
    assert saved.status == HTTPStatus.OK
    hub.async_set_allow_unlimited_requests(allow=False)
    result = await configure(hass, result)
    assert result["step_id"] == "list"
    assert result["errors"] == {CONF_TEMPERATURE_SENSORS: "too_many_stations"}
    assert result["data_schema"]({})[CONF_TEMPERATURE_SENSORS] == ids


async def test_map_selection_continues_flow(
    hass: HomeAssistant, hass_client_no_auth: ClientSessionGenerator
) -> None:
    """The map page shows the stations; saving there finishes the flow."""
    result, path = await open_map(hass)
    client = await hass_client_no_auth()

    page = await client.get(path)
    assert page.status == HTTPStatus.OK
    assert page.headers["Cache-Control"] == "no-store"
    assert NEAREST_SENSOR in await page.text()

    saved = await client.post(
        path,
        json={
            CONF_TEMPERATURE_SENSORS: [NEAREST_SENSOR, SECOND_SENSOR],
            CONF_WIND_SENSOR: NEAREST_WIND_SENSOR,
        },
    )
    assert saved.status == HTTPStatus.OK
    assert await saved.json() == {"ok": True}

    result = await configure(hass, result)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["options"][CONF_TEMPERATURE_SENSORS] == [
        NEAREST_SENSOR,
        SECOND_SENSOR,
    ]
    assert result["options"][CONF_WIND_SENSOR] == NEAREST_WIND_SENSOR
    assert (await client.get(path)).status == HTTPStatus.NOT_FOUND, "link used up"


@pytest.mark.parametrize(
    ("language", "expected"),
    [("en", "en"), ("de", "de"), ("de-CH", "en"), ("fr", "en")],
)
async def test_map_page_language(
    hass: HomeAssistant,
    hass_client_no_auth: ClientSessionGenerator,
    language: str,
    expected: str,
) -> None:
    """The page declares the language of its texts; without a translation, English."""
    hass.config.language = language
    _, path = await open_map(hass)
    client = await hass_client_no_auth()
    page = await client.get(path)
    assert f'<html lang="{expected}">' in await page.text()


@pytest.mark.parametrize(
    ("body", "error"),
    [
        ("not json", "invalid"),
        ({CONF_TEMPERATURE_SENSORS: [NEAREST_SENSOR]}, "invalid"),
        (
            {CONF_TEMPERATURE_SENSORS: ["unknown"], CONF_WIND_SENSOR: NO_WIND_SENSOR},
            "unknown_station",
        ),
        (
            {CONF_TEMPERATURE_SENSORS: [], CONF_WIND_SENSOR: NO_WIND_SENSOR},
            "no_station_selected",
        ),
    ],
    ids=["no_json", "missing_wind", "unknown_station", "empty"],
)
async def test_map_rejects_invalid_selection(
    hass: HomeAssistant,
    hass_client_no_auth: ClientSessionGenerator,
    body: Any,
    error: str,
) -> None:
    """Invalid selections are reported to the page; the flow keeps waiting."""
    result, path = await open_map(hass)
    client = await hass_client_no_auth()
    if isinstance(body, str):
        response = await client.post(path, data=body)
    else:
        response = await client.post(path, json=body)
    assert response.status == HTTPStatus.BAD_REQUEST
    assert await response.json() == {"error": error}
    flow = hass.config_entries.flow.async_get(result["flow_id"])
    assert flow["step_id"] == "map"


async def test_map_link_expires(
    hass: HomeAssistant,
    hass_client_no_auth: ClientSessionGenerator,
    freezer: FrozenDateTimeFactory,
) -> None:
    """A map link is valid for 30 minutes."""
    _, path = await open_map(hass)
    client = await hass_client_no_auth()
    freezer.tick(timedelta(minutes=29, seconds=59))
    assert (await client.get(path)).status == HTTPStatus.OK
    freezer.tick(timedelta(seconds=1))
    assert (await client.get(path)).status == HTTPStatus.NOT_FOUND
    response = await client.post(
        path,
        json={CONF_TEMPERATURE_SENSORS: [NEAREST_SENSOR], CONF_WIND_SENSOR: "none"},
    )
    assert response.status == HTTPStatus.NOT_FOUND
    assert await response.json() == {"error": "expired"}


async def test_map_link_invalid_after_flow_is_closed(
    hass: HomeAssistant, hass_client_no_auth: ClientSessionGenerator
) -> None:
    """Closing the dialog invalidates the link."""
    result, path = await open_map(hass)
    client = await hass_client_no_auth()
    hass.config_entries.flow.async_abort(result["flow_id"])
    assert (await client.get(path)).status == HTTPStatus.NOT_FOUND


async def test_map_unknown_link(
    hass: HomeAssistant, hass_client_no_auth: ClientSessionGenerator
) -> None:
    """Guessed tokens get no page."""
    _, path = await open_map(hass)
    client = await hass_client_no_auth()
    response = await client.get(path.rsplit("/", 1)[0] + "/guessed")
    assert response.status == HTTPStatus.NOT_FOUND


# Reconfigure


async def test_reconfigure_moves_location(hass: HomeAssistant) -> None:
    """A moved location gets new stations; interval, humidity offset and map stay."""
    entry = add_home_entry(hass, **{CONF_SHOW_ON_MAP: True})
    result = await entry.start_reconfigure_flow(hass)
    assert result["step_id"] == "reconfigure"
    assert result["data_schema"]({})[CONF_LOCATION][CONF_LATITUDE] == HOME[0]

    result = await configure(hass, result, location(*DENSE_PLACE))
    result = await configure(hass, result, {CONF_ENVIRONMENT: Environment.DENSE})
    result = await configure(hass, result, {"next_step_id": "accept"})
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reconfigure_successful"
    assert entry.unique_id == "49.499_8.467"
    assert entry.data[CONF_ENVIRONMENT] == Environment.DENSE
    assert entry.options[CONF_TEMPERATURE_SENSORS] == [DENSE_SENSOR]
    assert entry.options[CONF_SCAN_INTERVAL] == 30
    assert entry.options[CONF_DEW_POINT_OFFSET] == -1.3
    assert entry.options[CONF_SHOW_ON_MAP] is True


@pytest.mark.parametrize(
    ("destination", "same_area", "reason"),
    [
        ((HOME[0] + 0.001, HOME[1]), True, "reconfigure_successful"),
        (DENSE_PLACE, False, "reconfigure_successful_extra_removed"),
    ],
)
async def test_reconfigure_during_opensensemap_outage(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    destination: tuple[float, float],
    *,
    same_area: bool,
    reason: str,
) -> None:
    """Keep the saved boxes during an outage only within their area."""
    area = Area.around(*HOME)
    assert (Area.around(*destination) == area) is same_area
    extra = ExtraNetwork(OPENSENSEMAP.id, area, (OPENSENSEMAP_NEAREST,)).as_options()
    entry = add_home_entry(hass, **{CONF_EXTRA_NETWORK: extra})
    aioclient_mock.get(OPENSENSEMAP.endpoint, status=HTTPStatus.SERVICE_UNAVAILABLE)

    result = await entry.start_reconfigure_flow(hass)
    result = await configure(hass, result, location(*destination))
    result = await configure(hass, result, {CONF_ENVIRONMENT: Environment.OPEN_BUILT})
    result = await configure(hass, result, {"next_step_id": "accept"})
    assert result["type"] is FlowResultType.ABORT
    assert entry.data[CONF_LATITUDE] == destination[0]
    assert entry.options[CONF_EXTRA_NETWORK] == (extra if same_area else None)
    assert result["reason"] == reason


async def test_reconfigure_stays_in_the_network(hass: HomeAssistant) -> None:
    """A location moves only within its network; the error names the network."""
    entry = add_home_entry(hass)
    result = await entry.start_reconfigure_flow(hass)
    assert result["description_placeholders"] == {
        "network": MANNHEIM.name,
        "min_radius": "500",
        "max_radius": "10",
    }
    result = await configure(hass, result, location(*MUNICH))
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "outside_network"}
    assert result["data_schema"]({})[CONF_LOCATION][CONF_LATITUDE] == MUNICH[0]

    result = await configure(hass, result, location(*HOME, radius=100))
    assert result["errors"] == {"base": "radius_out_of_range"}


async def test_reconfigure_to_other_location_aborts(hass: HomeAssistant) -> None:
    """A location cannot be moved onto another configured one."""
    add_home_entry(hass)
    other = MockConfigEntry(
        domain=DOMAIN,
        unique_id="49.499_8.467",
        data={**HOME_DATA, CONF_LATITUDE: DENSE_PLACE[0]},
    )
    other.add_to_hass(hass)
    result = await other.start_reconfigure_flow(hass)
    result = await configure(hass, result, location(*HOME))
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


# Options


async def test_options_change_stations_and_offset(
    hass: HomeAssistant, setup_entry: AsyncMock
) -> None:
    """Stations, interval and offset are saved; the entry is reloaded."""
    entry = add_home_entry(hass)
    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["step_id"] == "init"
    defaults = result["data_schema"]({})
    assert defaults[CONF_TEMPERATURE_SENSORS] == [CATALOG_SENSOR]
    assert defaults[CONF_WIND_SENSOR] == NO_WIND_SENSOR
    assert defaults[CONF_SHOW_ON_MAP] is False

    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {
            CONF_TEMPERATURE_SENSORS: [NEAREST_SENSOR, SECOND_SENSOR],
            CONF_WIND_SENSOR: NEAREST_WIND_SENSOR,
            CONF_SCAN_INTERVAL: "10",
            CONF_DEW_POINT_OFFSET: -1.26,
            CONF_SHOW_ON_MAP: True,
        },
    )
    await hass.async_block_till_done()
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options == {
        CONF_TEMPERATURE_SENSORS: [NEAREST_SENSOR, SECOND_SENSOR],
        CONF_WIND_SENSOR: NEAREST_WIND_SENSOR,
        CONF_EXTRA_NETWORK: None,
        CONF_SCAN_INTERVAL: 10,
        CONF_DEW_POINT_OFFSET: -1.3,
        CONF_SHOW_ON_MAP: True,
    }
    assert setup_entry.await_count == 1, "reloaded"


@pytest.mark.parametrize(
    ("stations", "interval", "errors"),
    [
        (6, 15, {"base": "over_budget"}),
        (7, 30, {CONF_ALLOW_UNLIMITED_REQUESTS: "too_many_stations_elsewhere"}),
    ],
)
async def test_options_shared_request_limit(
    hass: HomeAssistant, stations: int, interval: int, errors: dict[str, str]
) -> None:
    """Restoring the limit requires all enabled Mannheim locations to fit."""
    entry = add_home_entry(hass)
    hub = await async_get_hub(hass, MANNHEIM.id)
    options = hass.config_entries.options
    result = await options.async_init(entry.entry_id)
    defaults = result["data_schema"]({})
    assert defaults[CONF_ALLOW_UNLIMITED_REQUESTS] is False

    other = add_location(hass, stations, interval)
    result = await options.async_configure(
        result["flow_id"], {**defaults, CONF_ALLOW_UNLIMITED_REQUESTS: True}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert CONF_ALLOW_UNLIMITED_REQUESTS not in entry.options
    assert hub.allow_unlimited_requests

    result = await options.async_init(entry.entry_id)
    assert result["data_schema"]({})[CONF_ALLOW_UNLIMITED_REQUESTS] is True
    assert result["description_placeholders"]["max_stations"] == "15"
    result = await options.async_configure(result["flow_id"], defaults)
    assert result["errors"] == errors
    assert hub.allow_unlimited_requests

    hass.config_entries.async_update_entry(
        other, options={**other.options, CONF_TEMPERATURE_SENSORS: [SECOND_SENSOR]}
    )
    result = await options.async_configure(result["flow_id"], defaults)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert not hub.allow_unlimited_requests


async def test_old_options_do_not_lift_a_restored_limit(hass: HomeAssistant) -> None:
    """An unrelated options edit must not re-enable a stale shared override."""
    entry = add_home_entry(hass)
    hub = await async_get_hub(hass, MANNHEIM.id)
    hub.async_set_allow_unlimited_requests(allow=True)
    options = hass.config_entries.options
    result = await options.async_init(entry.entry_id)
    defaults = result["data_schema"]({})
    hub.async_set_allow_unlimited_requests(allow=False)
    result = await options.async_configure(result["flow_id"], defaults)
    assert not hub.allow_unlimited_requests
    assert result["errors"] == {CONF_ALLOW_UNLIMITED_REQUESTS: "limit_changed"}
    assert not result["data_schema"]({})[CONF_ALLOW_UNLIMITED_REQUESTS]


async def test_options_over_budget(hass: HomeAssistant) -> None:
    """Another location's requests count: 2 stations + wind every 10 min is too much."""
    entry = add_home_entry(hass)
    add_location(hass, 4, 15)
    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {
            CONF_TEMPERATURE_SENSORS: [NEAREST_SENSOR, SECOND_SENSOR],
            CONF_WIND_SENSOR: NEAREST_WIND_SENSOR,
            CONF_SCAN_INTERVAL: "10",
            CONF_DEW_POINT_OFFSET: 0,
        },
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "over_budget"}


async def test_second_overlapping_flow_cannot_exceed_budget(
    hass: HomeAssistant,
) -> None:
    """The budget is checked again on save: another flow may have used it since."""
    add_location(hass, 6, 20)
    first = await start_at_stations_menu(hass)
    first = await configure(hass, first, {"next_step_id": "list"})
    second = await start_at_stations_menu(hass, DENSE_PLACE)
    second = await configure(hass, second, {"next_step_id": "list"})
    second_choice = second["data_schema"]({})

    result = await configure(
        hass,
        first,
        {
            CONF_TEMPERATURE_SENSORS: [NEAREST_SENSOR, SECOND_SENSOR],
            CONF_WIND_SENSOR: NEAREST_WIND_SENSOR,
        },
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["options"][CONF_SCAN_INTERVAL] == 30

    result = await configure(hass, second, second_choice)
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "over_budget"}
    assert result["data_schema"]({}) == second_choice, "choice kept"


@pytest.mark.parametrize("offset", [50, -3.1])
async def test_options_dew_point_offset_out_of_range(
    hass: HomeAssistant, offset: float
) -> None:
    """An offset beyond ±3 K is a translated form error naming the range."""
    entry = add_home_entry(hass)
    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["description_placeholders"]["dew_point_limit"] == "3"
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {
            CONF_TEMPERATURE_SENSORS: [CATALOG_SENSOR],
            CONF_WIND_SENSOR: NO_WIND_SENSOR,
            CONF_SCAN_INTERVAL: "30",
            CONF_DEW_POINT_OFFSET: offset,
        },
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {CONF_DEW_POINT_OFFSET: "dew_point_offset_out_of_range"}


async def test_options_cannot_connect(hass: HomeAssistant, api: MagicMock) -> None:
    """Without station list the options cannot be changed."""
    api.async_get_sensors_payload.side_effect = ApiConnectionError("timeout")
    entry = add_home_entry(hass)
    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "cannot_connect"
