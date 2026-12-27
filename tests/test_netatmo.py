"""
Netatmo Weathermap: account access, retries, station list, measurements and setup.

All stations are synthetic: the terms do not allow redistributing real responses.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from http import HTTPStatus
from importlib.util import find_spec
from pathlib import Path
from types import SimpleNamespace
from typing import TYPE_CHECKING, Any
from unittest.mock import AsyncMock, patch

import aiohttp
import pytest
from homeassistant.config_entries import SOURCE_USER, ConfigEntryState
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import issue_registry as ir
from homeassistant.setup import async_setup_component
from homeassistant.util import dt as dt_util
from pytest_homeassistant.common import (
    MockConfigEntry,
    MockModule,
    mock_integration,
)
from pytest_homeassistant.test_util.aiohttp import AiohttpClientMockResponse

from custom_components.urban_weather.const import (
    CONF_AREA,
    CONF_ENVIRONMENT,
    CONF_NETWORK,
    CONF_SCAN_INTERVAL,
    CONF_TEMPERATURE_SENSORS,
    CONF_WIND_SENSOR,
    CROWD_STATION_OFFLINE_AFTER,
    DOMAIN,
    Environment,
    Field,
)
from custom_components.urban_weather.coordinator import issue_id
from custom_components.urban_weather.hub import async_get_hub
from custom_components.urban_weather.provider import (
    ApiConnectionError,
    ApiError,
    ApiRateLimitError,
    ApiSensor,
    Area,
)
from custom_components.urban_weather.providers import AREA_PROVIDERS
from custom_components.urban_weather.providers.netatmo import (
    MAX_BOX_M,
    MAX_BOXES,
    NETATMO,
    SILENT_STATION_KEPT,
    NetatmoProvider,
    list_boxes,
    measurement_boxes,
    parse_station,
    station_payload,
)
from custom_components.urban_weather.providers.netatmo_account import (
    MAX_RETRIES,
    PACE_WINDOW_S,
    PUBLIC_DATA_URL,
    REPAIR_ISSUES,
    REQUESTS_PER_HOUR,
    RETRY_DELAY_S,
    AccountError,
    AccountProblem,
    account_problem,
    async_get_account,
)
from custom_components.urban_weather.rate_limiter import RequestDeferredError
from custom_components.urban_weather.selection import async_extra_stations

from .common import HOME, HOME_DATA, configure, forget_hubs, location, offset, restart
from .test_repairs import start_fix

if TYPE_CHECKING:
    from collections.abc import Generator
    from unittest.mock import MagicMock

    from freezegun.api import FrozenDateTimeFactory
    from homeassistant.core import HomeAssistant
    from pytest_homeassistant.test_util.aiohttp import AiohttpClientMocker
    from pytest_homeassistant.typing import ClientSessionGenerator

CREATE_NETATMO = AREA_PROVIDERS[NETATMO.id]
NOW = datetime(2026, 12, 24, 12, 0, tzinfo=UTC)
AREA = Area.around(*HOME)
TOKEN = "synthetic-token"  # noqa: S105
# Distance from HOME in metres -> temperature; the nearest station is indoors.
TEMPERATURES = {200: 20.5, 400: 5.0, 600: 5.4, 800: 4.8, 1000: 5.2}
UNAVAILABLE = {"error": {"code": 27, "message": "Service temporarily unavailable"}}


def station_id(number: int) -> str:
    """Return a made-up station id."""
    return f"70:ee:50:00:00:{number:02x}"


def make_raw(
    number: int,
    distance_m: float,
    temperature: Any = 5.0,
    *,
    age: timedelta = timedelta(minutes=5),
    bearing_deg: float = 0.0,
) -> dict[str, Any]:
    """Return a station as getpublicdata sends it."""
    latitude, longitude = offset(distance_m, bearing_deg)
    epoch = str(int((NOW - age).timestamp()))
    return {
        "_id": station_id(number),
        "place": {
            "location": [longitude, latitude],
            "altitude": 100,
            "city": "Mannheim",
        },
        "mark": 10,
        "measures": {
            f"02:00:00:00:00:{number:02x}": {
                "res": {epoch: [temperature, 80]},
                "type": ["temperature", "humidity"],
            },
            station_id(number): {"res": {epoch: [1013.2]}, "type": ["pressure"]},
            f"05:00:00:00:00:{number:02x}": {
                "rain_60min": 0.1,
                "rain_live": 0,
                "rain_timeutc": int(epoch),
            },
        },
    }


def stations() -> list[dict[str, Any]]:
    """Return a station for each of TEMPERATURES."""
    return [
        make_raw(number, distance, temperature)
        for number, (distance, temperature) in enumerate(TEMPERATURES.items(), 1)
    ]


def sensor(distance_m: float, bearing_deg: float = 0.0) -> ApiSensor:
    """Return a sensor at a distance from HOME."""
    name = f"{distance_m}-{bearing_deg}"
    return ApiSensor(name, name, *offset(distance_m, bearing_deg), frozenset())


def add_account(
    hass: HomeAssistant,
    *,
    implementation: str = "own_app",
    state: ConfigEntryState = ConfigEntryState.LOADED,
    runtime_data: Any = None,
) -> MockConfigEntry:
    """Add an entry of the core integration as this integration sees it."""
    # The real one needs its own requirements to be unloaded after the test.
    mock_integration(
        hass, MockModule("netatmo", async_unload_entry=AsyncMock(return_value=True))
    )
    entry = MockConfigEntry(
        domain="netatmo", data={"auth_implementation": implementation}, state=state
    )
    entry.runtime_data = runtime_data or SimpleNamespace(
        auth=SimpleNamespace(async_get_access_token=AsyncMock(return_value=TOKEN))
    )
    entry.add_to_hass(hass)
    return entry


def add_netatmo_location(hass: HomeAssistant, *numbers: int) -> MockConfigEntry:
    """Add a location at HOME with these stations."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Home",
        data={**HOME_DATA, CONF_NETWORK: NETATMO.id, CONF_AREA: AREA.as_data()},
        options={
            CONF_TEMPERATURE_SENSORS: [station_id(number) for number in numbers],
            CONF_WIND_SENSOR: None,
            CONF_SCAN_INTERVAL: 15,
        },
    )
    entry.add_to_hass(hass)
    return entry


def answer(aioclient_mock: AiohttpClientMocker, *responses: dict[str, Any]) -> None:
    """Answer the requests one after the other; the last response repeats."""
    queue = list(responses)

    async def respond(method: str, url: Any, _data: Any) -> AiohttpClientMockResponse:
        response = queue.pop(0) if len(queue) > 1 else queue[0]
        return AiohttpClientMockResponse(method, url, **response)

    aioclient_mock.clear_requests()
    aioclient_mock.get(PUBLIC_DATA_URL, side_effect=respond)


def issues(hass: HomeAssistant) -> set[str]:
    """Return the account issues shown."""
    registry = ir.async_get(hass)
    return {i for i in REPAIR_ISSUES if registry.async_get_issue(DOMAIN, i)}


@pytest.fixture(autouse=True)
def netatmo_only(freezer: FrozenDateTimeFactory) -> Generator[None]:
    """Offer Netatmo as area network at a fixed time."""
    freezer.move_to(NOW)
    with patch.dict(AREA_PROVIDERS, {NETATMO.id: CREATE_NETATMO}):
        yield


@pytest.fixture(autouse=True)
def sleep(freezer: FrozenDateTimeFactory) -> Generator[AsyncMock]:
    """Let waiting between requests pass at once."""

    async def pass_time(seconds: float) -> None:
        freezer.tick(seconds)

    mock = AsyncMock(side_effect=pass_time)
    # The module's reference only: Home Assistant needs the real asyncio.sleep.
    with patch(
        "custom_components.urban_weather.providers.netatmo_account.asyncio",
        SimpleNamespace(sleep=mock),
    ):
        yield mock


# Account


@pytest.mark.parametrize(
    ("account", "problem"),
    [
        (None, AccountProblem.MISSING),
        ({"implementation": "cloud"}, AccountProblem.CLOUD),
        ({"state": ConfigEntryState.SETUP_RETRY}, AccountProblem.NOT_LOADED),
        ({"runtime_data": SimpleNamespace()}, AccountProblem.INCOMPATIBLE),
        (
            {"runtime_data": SimpleNamespace(auth=SimpleNamespace())},
            AccountProblem.INCOMPATIBLE,
        ),
    ],
)
async def test_unusable_account(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    account: dict[str, Any] | None,
    problem: AccountProblem,
) -> None:
    """No request is sent, and only problems the user can solve become an issue."""
    if account is not None:
        add_account(hass, **account)
    assert account_problem(hass) is problem
    with pytest.raises(AccountError) as error:
        await (await async_get_account(hass)).async_get_public_data({})
    assert error.value.problem is problem
    assert issues(hass) == {problem} & set(REPAIR_ISSUES)
    assert aioclient_mock.call_count == 0


@pytest.mark.parametrize("getter", [AsyncMock(return_value=None), lambda: TOKEN])
async def test_changed_token_method(hass: HomeAssistant, getter: Any) -> None:
    """A method that no longer returns a token as expected is reported as such."""
    auth = SimpleNamespace(async_get_access_token=getter)
    add_account(hass, runtime_data=SimpleNamespace(auth=auth))
    with pytest.raises(AccountError):
        await (await async_get_account(hass)).async_get_public_data({})
    assert issues(hass) == {AccountProblem.INCOMPATIBLE}


def test_core_integration_still_offers_the_token() -> None:
    """
    Fail when an update of Home Assistant moves what the account access relies on.

    Reads the source: importing the core integration needs its own requirements.
    """
    spec = find_spec("homeassistant.components")
    assert spec
    assert spec.submodule_search_locations
    core = Path(spec.submodule_search_locations[0]) / "netatmo"
    for file, code in (
        ("__init__.py", "entry.runtime_data = data_handler"),
        ("coordinator.py", "self.auth = auth"),
        ("api.py", "async def async_get_access_token(self) -> str:"),
    ):
        assert code in (core / file).read_text("utf-8"), f"{file} lacks {code!r}"


async def test_issue_is_solved_by_the_next_request(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    """The issue disappears once the account works; the token is sent as a header."""
    account = await async_get_account(hass)
    with pytest.raises(AccountError):
        await account.async_get_public_data({})
    assert issues(hass) == {AccountProblem.MISSING}

    add_account(hass)
    answer(aioclient_mock, {"json": {"body": []}})
    await account.async_get_public_data({"lat_ne": "1"})
    assert not issues(hass)
    [(_, url, _, headers)] = aioclient_mock.mock_calls
    assert headers["Authorization"] == f"Bearer {TOKEN}"
    assert TOKEN not in str(url)


async def test_failed_token_refresh_is_temporary(hass: HomeAssistant) -> None:
    """A refresh that fails is no reason for a repair issue."""
    entry = add_account(hass)
    getter = entry.runtime_data.auth.async_get_access_token
    getter.side_effect = aiohttp.ClientError(f"refresh of {TOKEN}")
    with pytest.raises(ApiConnectionError) as error:
        await (await async_get_account(hass)).async_get_public_data({})
    assert TOKEN not in str(error.value)
    assert not issues(hass)


# Failures and limits


@pytest.mark.parametrize(
    ("failure", "delay"),
    [
        ({"status": 503, "json": UNAVAILABLE, "headers": {"Retry-After": "5"}}, 5),
        ({"status": 503, "json": UNAVAILABLE, "headers": {"Retry-After": "900"}}, 30),
        ({"status": 500, "json": {"error": {"code": 11}}}, RETRY_DELAY_S),
        ({"status": 500, "text": "no JSON"}, RETRY_DELAY_S),
    ],
)
async def test_retry_after_a_passing_failure(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    sleep: AsyncMock,
    failure: dict[str, Any],
    delay: float,
) -> None:
    """The request is repeated after Retry-After, or after a fixed delay."""
    add_account(hass)
    answer(aioclient_mock, failure, {"json": {"body": []}})
    account = await async_get_account(hass)
    assert await account.async_get_public_data({}) == {"body": []}
    assert aioclient_mock.call_count == 2
    assert sleep.await_args_list[0].args == (delay,)


async def test_retries_end(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    """After MAX_RETRIES the request fails."""
    add_account(hass)
    answer(aioclient_mock, {"status": 503, "headers": {"Retry-After": "5"}})
    with pytest.raises(ApiConnectionError, match="HTTP 503"):
        await (await async_get_account(hass)).async_get_public_data({})
    assert aioclient_mock.call_count == 1 + MAX_RETRIES


async def test_other_errors_are_not_repeated(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    """A rejected request and a timeout are not sent again."""
    add_account(hass)
    account = await async_get_account(hass)
    answer(aioclient_mock, {"status": 403, "json": {"error": {"code": 3}}})
    with pytest.raises(ApiError, match=r"HTTP 403 \(code 3\)"):
        await account.async_get_public_data({})
    assert aioclient_mock.call_count == 1
    aioclient_mock.clear_requests()
    aioclient_mock.get(PUBLIC_DATA_URL, exc=TimeoutError())
    with pytest.raises(ApiConnectionError, match="TimeoutError"):
        await account.async_get_public_data({})
    assert aioclient_mock.call_count == 1


@pytest.mark.parametrize(
    "response",
    [
        {"status": 429, "headers": {"Retry-After": "60"}},
        {
            "status": 403,
            "json": {"error": {"code": 26}},
            "headers": {"Retry-After": "60"},
        },
    ],
)
async def test_used_up_quota_pauses_all_areas(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, response: dict[str, Any]
) -> None:
    """The quota belongs to the account: no area asks again before Retry-After."""
    add_account(hass)
    account = await async_get_account(hass)
    answer(aioclient_mock, response)
    with pytest.raises(ApiRateLimitError):
        await account.async_get_public_data({})
    assert await async_get_account(hass) is account
    with pytest.raises(RequestDeferredError):
        await account.async_get_public_data({})
    assert aioclient_mock.call_count == 1


async def test_account_limits(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    freezer: FrozenDateTimeFactory,
    sleep: AsyncMock,
) -> None:
    """At most 2 requests per 10 s; a used up hour defers, also after a restart."""
    add_account(hass)
    answer(aioclient_mock, {"json": {"body": []}})
    account = await async_get_account(hass)
    for _ in range(3):
        await account.async_get_public_data({})
    assert sum(call.args[0] for call in sleep.await_args_list) == pytest.approx(
        PACE_WINDOW_S
    )
    for _ in range(REQUESTS_PER_HOUR - 3):
        await account.async_get_public_data({})
    with pytest.raises(RequestDeferredError):
        await account.async_get_public_data({})

    await restart(hass)
    hass.data.pop("urban_weather_netatmo_account")
    account = await async_get_account(hass)
    with pytest.raises(RequestDeferredError):
        await account.async_get_public_data({})
    assert aioclient_mock.call_count == REQUESTS_PER_HOUR
    freezer.tick(timedelta(hours=1))
    await account.async_get_public_data({})


# Boxes


def test_list_boxes_cover_the_area() -> None:
    """Four small boxes meet at the centre of the area, the fifth covers all of it."""
    *inner, outer = list_boxes(AREA)
    assert len(inner) == 4
    assert outer == AREA.bbox()
    assert all(3500 < box.extent_m < 4500 for box in inner)
    for box in inner:
        assert box.west <= AREA.longitude <= box.east
        assert box.south <= AREA.latitude <= box.north


@pytest.mark.parametrize(
    ("sensors", "boxes"),
    [
        ([], 0),
        ([sensor(500)], 1),
        ([sensor(500, bearing) for bearing in range(0, 360, 60)], 1),
        ([sensor(200), sensor(6000)], 2),
        # Four corners far apart: two of them have to share a box.
        ([sensor(7000, bearing) for bearing in (45, 135, 225, 315)], MAX_BOXES),
    ],
)
def test_measurement_boxes(sensors: list[ApiSensor], boxes: int) -> None:
    """Stations close together share a box, and every station is inside of one."""
    result = measurement_boxes(sensors)
    assert len(result) == boxes
    for item in sensors:
        assert any(
            box.west < item.longitude < box.east
            and box.south < item.latitude < box.north
            for box in result
        )
    if 0 < boxes < MAX_BOXES:
        assert all(box.extent_m < MAX_BOX_M + 500 for box in result)


# Parsing


def test_parse_station() -> None:
    """Temperature and humidity are read; pressure, rain and wind are not."""
    measurement = parse_station(make_raw(1, 100, 5.5), NOW)
    assert measurement
    assert measurement.timestamp == NOW - timedelta(minutes=5)
    assert measurement.values == {Field.TEMPERATURE: 5.5, Field.HUMIDITY: 80}


@pytest.mark.parametrize(
    "measures",
    [
        None,
        [],
        {"02": None},
        {"02": {"type": ["temperature"], "res": []}},
        {"02": {"type": ["temperature"], "res": {"soon": [5]}}},
        {"02": {"type": ["temperature"], "res": {"1798113600": 5}}},
        {"02": {"type": ["temperature"], "res": {"1798113600": [None]}}},
        {"02": {"type": ["temperature"], "res": {"9" * 30: [5]}}},
        {"02": {"type": ["pressure"], "res": {"1798113600": [1013]}}},
    ],
)
def test_parse_station_without_usable_temperature(measures: Any) -> None:
    """Broken modules are ignored."""
    assert parse_station({"_id": "x", "measures": measures}, NOW) is None


def test_future_values_are_skipped() -> None:
    """A module dated ahead does not count."""
    assert parse_station(make_raw(1, 100, age=timedelta(minutes=-10)), NOW) is None


def test_station_payload_lists_recent_stations_of_the_area() -> None:
    """Stations outside, silent or without position are left out, repeats merged."""
    outside = make_raw(2, 30_000)
    silent = make_raw(3, 100, age=SILENT_STATION_KEPT + timedelta(minutes=1))
    lost = make_raw(4, 100) | {"place": {}}
    near = make_raw(1, 100)
    payload = station_payload([near, outside, silent, lost, near], AREA, NOW)
    [listed] = payload["stations"]
    assert listed["id"] == station_id(1)
    assert listed["name"] == "Mannheim"
    assert listed["fields"] == ["humidity", "temperature"]


async def test_station_missing_for_a_while_stays_listed(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    """A station that drops out for hours is kept, one gone for days is not."""
    provider = NetatmoProvider(NETATMO, AREA, await async_get_account(hass))
    previous = station_payload([make_raw(1, 100), make_raw(2, 200)], AREA, NOW)
    fresh = station_payload([make_raw(1, 100)], AREA, NOW)
    merged = provider.merge_station_payloads(previous, fresh)
    assert [s.code for s in provider.build_stations(merged)] == [
        station_id(1),
        station_id(2),
    ]
    freezer.tick(SILENT_STATION_KEPT)
    assert provider.merge_station_payloads(previous, fresh) == fresh
    assert provider.merge_station_payloads(None, fresh) == fresh


# Provider


async def test_station_list_requests(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    """The list takes one request per box; a failing box does not spoil the others."""
    add_account(hass)
    provider = NetatmoProvider(NETATMO, AREA, await async_get_account(hass))
    failure = {"status": 503, "headers": {"Retry-After": "5"}}
    answer(
        aioclient_mock,
        *[failure] * (1 + MAX_RETRIES),
        {"json": {"body": stations()}},
    )
    payload = await provider.async_get_station_payload()
    assert len(payload["stations"]) == len(TEMPERATURES)
    assert aioclient_mock.call_count == 1 + MAX_RETRIES + 4
    query = aioclient_mock.mock_calls[-1][1].query
    assert set(query) == {"lat_ne", "lon_ne", "lat_sw", "lon_sw"}
    assert float(query["lat_sw"]) < HOME[0] < float(query["lat_ne"])


@pytest.mark.parametrize(
    "body", [None, [], {}, {"body": {}}, {"body": [{"_id": "x"}]}, {"body": ["x"]}]
)
async def test_unexpected_response(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, body: Any
) -> None:
    """A changed format is an error, not an area without stations."""
    add_account(hass)
    answer(aioclient_mock, {"json": body})
    provider = NetatmoProvider(NETATMO, AREA, await async_get_account(hass))
    with pytest.raises(ApiError):
        await provider.async_get_station_payload()


def test_planned_requests() -> None:
    """All six stations fit the budget at 10 minutes in the worst case."""
    assert NETATMO.limits.planned_per_hour >= MAX_BOXES * 6
    assert NETATMO.limits.planned_per_hour < REQUESTS_PER_HOUR


async def test_netatmo_is_not_offered_as_extra(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    """A city network location neither offers nor requests Netatmo stations."""
    add_account(hass)
    assert await async_extra_stations(hass, "mannheim", *HOME) is None
    assert aioclient_mock.call_count == 0


# Location


async def test_location(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    freezer: FrozenDateTimeFactory,
) -> None:
    """The indoor station is left out of the median; one request serves all."""
    add_account(hass)
    answer(aioclient_mock, {"json": {"body": stations()}})
    entry = add_netatmo_location(hass, 1, 2, 3, 4)
    freezer.move_to(NOW)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.LOADED
    assert aioclient_mock.call_count == len(list_boxes(AREA)) + 1
    result = entry.runtime_data.data
    assert result.temperature == pytest.approx(5.0)
    assert [r.code for r in result.dropped] == [station_id(1)]
    assert result.pressure is None


async def test_station_back_in_the_list_is_no_suggestion(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Netatmo sends other stations every day, so a nearer one is not new."""
    add_account(hass)
    answer(aioclient_mock, {"json": {"body": stations()[1:]}})
    entry = add_netatmo_location(hass, 2, 3, 4, 5)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    answer(aioclient_mock, {"json": {"body": stations()}})
    freezer.tick(timedelta(days=1))
    coordinator = entry.runtime_data
    await coordinator.async_refresh()
    assert coordinator.hub.is_new(station_id(1)), "the list was refreshed"
    assert not [
        issue
        for _, issue in ir.async_get(hass).issues
        if issue.startswith("new_stations")
    ]


async def test_silent_station_is_reported_after_two_days(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    freezer: FrozenDateTimeFactory,
    hass_client: ClientSessionGenerator,
) -> None:
    """Private stations often come back after a day, so the issue waits longer."""
    add_account(hass)
    answer(aioclient_mock, {"json": {"body": stations()}})
    entry = add_netatmo_location(hass, 2, 3, 4)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    issue = issue_id(entry.entry_id, "station_offline", station_id(2))
    registry = ir.async_get(hass)

    answer(aioclient_mock, {"json": {"body": []}})
    freezer.tick(timedelta(days=1, minutes=1))
    await entry.runtime_data.async_refresh()
    assert registry.async_get_issue(DOMAIN, issue) is None, "silent for one day"
    freezer.tick(CROWD_STATION_OFFLINE_AFTER - timedelta(days=1))
    await entry.runtime_data.async_refresh()
    assert registry.async_get_issue(DOMAIN, issue), "silent for two days"

    freezer.move_to(NOW)  # Keep the repairs API token valid.
    assert await async_setup_component(hass, "repairs", {})
    result = await start_fix(await hass_client(), issue)
    assert result["description_placeholders"]["hours"] == "48"


async def test_failed_refresh_waits_for_the_next_update(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    freezer: FrozenDateTimeFactory,
) -> None:
    """A failure is asked once, not again per station, and the values stay."""
    add_account(hass)
    answer(aioclient_mock, {"json": {"body": stations()}})
    entry = add_netatmo_location(hass, 2, 3, 4)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    answer(aioclient_mock, {"status": 503, "headers": {"Retry-After": "5"}})
    freezer.tick(timedelta(minutes=15))
    coordinator = entry.runtime_data
    await coordinator.async_refresh()
    assert aioclient_mock.call_count == 1 + MAX_RETRIES
    assert coordinator.data.temperature == pytest.approx(5.0)
    assert coordinator._catch_up_unsub is None  # noqa: SLF001


async def test_location_without_account(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    """A location waits for the account; removing it removes the issue."""
    entry = add_netatmo_location(hass, 1)
    assert not await hass.config_entries.async_setup(entry.entry_id)
    assert entry.state is ConfigEntryState.SETUP_RETRY
    assert issues(hass) == {AccountProblem.MISSING}
    assert aioclient_mock.call_count == 0
    await hass.config_entries.async_remove(entry.entry_id)
    assert not issues(hass)


async def test_attempts_without_account_are_free(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    freezer: FrozenDateTimeFactory,
) -> None:
    """A long time without account does not use up the hour: no request was sent."""
    entry = add_netatmo_location(hass, 2, 3, 4)
    await hass.config_entries.async_setup(entry.entry_id)
    for _ in range(15):
        freezer.tick(timedelta(seconds=61))
        await hass.config_entries.async_reload(entry.entry_id)
    assert entry.state is ConfigEntryState.SETUP_RETRY
    assert aioclient_mock.call_count == 0

    add_account(hass)
    answer(aioclient_mock, {"json": {"body": stations()}})
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.LOADED, "starts with the first attempt"
    assert not issues(hass)


async def test_areas_have_their_own_hub(hass: HomeAssistant) -> None:
    """Two areas share the account, not the station list."""
    first = await async_get_hub(hass, NETATMO.id, AREA)
    second = await async_get_hub(hass, NETATMO.id, Area.around(52.52, 13.4))
    assert first is not second
    forget_hubs(hass)


# Setup


async def start_with_netatmo(hass: HomeAssistant) -> Any:
    """Return the result of choosing Netatmo at HOME."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    result = await configure(hass, result, location(*HOME))
    assert result["step_id"] == "network"
    return await configure(hass, result, {CONF_NETWORK: NETATMO.id})


async def test_setup(
    hass: HomeAssistant, api: MagicMock, aioclient_mock: AiohttpClientMocker
) -> None:
    """Nothing is requested before Netatmo is chosen; four stations are suggested."""
    api.async_get_measurements.return_value = []
    add_account(hass)
    answer(aioclient_mock, {"json": {"body": stations()}})
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    result = await configure(hass, result, location(*HOME))
    assert result["step_id"] == "network"
    assert aioclient_mock.call_count == 0
    assert result["data_schema"]({})[CONF_NETWORK] == "mannheim"
    note = result["description_placeholders"]["experimental_note"]
    assert note.startswith("\n\n> **Experimental:** Netatmo"), "shown as a quote"
    assert "networks/netatmo/" in note

    result = await configure(hass, result, {CONF_NETWORK: NETATMO.id})
    if result["type"] is FlowResultType.SHOW_PROGRESS:
        assert result["progress_action"] == "load_stations"
        await hass.async_block_till_done()
        result = await configure(hass, result)
    assert result["step_id"] == "environment"
    result = await configure(hass, result, {CONF_ENVIRONMENT: Environment.OPEN_BUILT})
    assert "own account" in result["description_placeholders"]["access_note"]
    result = await configure(hass, result, {"next_step_id": "accept"})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"][CONF_NETWORK] == NETATMO.id
    assert result["data"][CONF_AREA] == AREA.as_data()
    assert result["options"][CONF_TEMPERATURE_SENSORS] == [
        station_id(number) for number in range(1, 5)
    ]


@pytest.mark.usefixtures("api")
async def test_setup_explains_the_account(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    """Without account the steps are shown until the core integration is ready."""
    answer(aioclient_mock, {"json": {"body": stations()}})
    result = await start_with_netatmo(hass)
    assert result["step_id"] == "account"
    assert result["errors"] == {}
    result = await configure(hass, result, {})
    assert result["errors"] == {"base": AccountProblem.MISSING}
    assert not issues(hass)
    assert aioclient_mock.call_count == 0

    add_account(hass)
    result = await configure(hass, result, {})
    if result["type"] is FlowResultType.SHOW_PROGRESS:
        await hass.async_block_till_done()
        result = await configure(hass, result)
    assert result["step_id"] == "environment"


@pytest.mark.usefixtures("api")
async def test_setup_refuses_a_cloud_account(hass: HomeAssistant) -> None:
    """The reason is shown at once: the user has set up the core integration."""
    add_account(hass, implementation="cloud")
    result = await start_with_netatmo(hass)
    assert result["step_id"] == "account"
    assert result["errors"] == {"base": AccountProblem.CLOUD}


@pytest.mark.usefixtures("api")
@pytest.mark.parametrize(
    ("response", "reason"),
    [
        ({"json": {"body": []}}, "no_stations_in_range"),
        ({"status": HTTPStatus.BAD_REQUEST}, "cannot_connect"),
    ],
)
async def test_setup_without_stations(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    response: dict[str, Any],
    reason: str,
) -> None:
    """An area without stations and a failed request end the setup with the reason."""
    add_account(hass)
    answer(aioclient_mock, response)
    result = await start_with_netatmo(hass)
    if result["type"] is FlowResultType.SHOW_PROGRESS:
        await hass.async_block_till_done()
        result = await configure(hass, result)
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == reason
    assert dt_util.utcnow() >= NOW
