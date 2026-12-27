"""Tests for the shared request budget and measurement cache."""

from __future__ import annotations

import asyncio
import logging
from dataclasses import replace
from datetime import timedelta
from typing import TYPE_CHECKING
from unittest.mock import MagicMock, patch

import pytest
from homeassistant.util import dt as dt_util
from pytest_homeassistant.common import async_fire_time_changed

from custom_components.urban_weather.const import (
    CONF_ALLOW_UNLIMITED_REQUESTS,
    NEW_STATION_PERIOD,
    REQUESTS_KEY,
    REQUESTS_SAVE_DELAY_S,
    SETTINGS_KEY,
    STORAGE_KEY,
    STORAGE_VERSION,
    UNUSED_REQUESTS_MAX_AGE_S,
)
from custom_components.urban_weather.hub import (
    DATA_HUBS,
    ClimateHub,
    RateLimiter,
    RequestDeferredError,
    StationListUnavailableError,
    async_get_hub,
    find_successors,
    hub_key,
    track_first_seen,
)
from custom_components.urban_weather.provider import (
    ApiConnectionError,
    ApiRateLimitError,
    Area,
    Measurement,
    Provider,
)
from custom_components.urban_weather.providers import AREA_PROVIDERS
from custom_components.urban_weather.providers.mannheim import (
    MANNHEIM,
    MEASUREMENT_LIMITS,
    SENSOR_LIST_LIMITS,
)
from custom_components.urban_weather.providers.opensensemap import OPENSENSEMAP
from custom_components.urban_weather.rate_limiter import RequestStore

from .common import (
    MANNHEIM_STORAGE_KEY,
    MEASURED_AT,
    MEASUREMENTS,
    NEAREST_SENSOR,
    NEAREST_WIND_SENSOR,
    SECOND_SENSOR,
    add_home_entry,
    forget_hubs,
    make_station,
    mannheim_provider,
    restart,
    sensors_payload,
    store_sensor_list,
    with_replaced_sensor,
    without_sensor,
    without_temperature,
)

if TYPE_CHECKING:
    from typing import Any

    from freezegun.api import FrozenDateTimeFactory
    from homeassistant.core import HomeAssistant
    from pytest_homeassistant.test_util.aiohttp import AiohttpClientMocker

    from custom_components.urban_weather.stations import Station

CREATE_OPENSENSEMAP = AREA_PROVIDERS[OPENSENSEMAP.id]
RATE_LIMIT_WARNING = "rate limit was hit"
STATIONS_IN_FIXTURE = 27
NOW = MEASURED_AT


# RateLimiter (4 requests per 2 minutes, 30 per hour)


def test_rate_limiter_allows_four_requests_per_two_minutes(
    freezer: FrozenDateTimeFactory,
) -> None:
    """The 5th request has to wait until the oldest one leaves the window."""
    limiter = RateLimiter(MEASUREMENT_LIMITS)
    for _ in range(4):
        assert limiter.wait_time() == 0
        limiter.acquire()
        freezer.tick(10)
    # Requests at 0, 10, 20, 30 s; now 40 s: the first one expires at 120 s.
    assert limiter.wait_time() == pytest.approx(80)
    freezer.tick(80)
    assert limiter.wait_time() == 0


def test_rate_limiter_allows_thirty_requests_per_hour(
    freezer: FrozenDateTimeFactory,
) -> None:
    """Spread-out requests are limited by the hourly window."""
    limiter = RateLimiter(MEASUREMENT_LIMITS)
    for _ in range(30):
        assert limiter.wait_time() == 0, "40 s apart never hits the 2-minute limit"
        limiter.acquire()
        freezer.tick(40)
    # 30 requests from 0 to 1160 s; now 1200 s: the first one expires at 3600 s.
    assert limiter.wait_time() == pytest.approx(2400)
    freezer.tick(2400)
    assert limiter.wait_time() == 0


def test_rate_limiter_blocks_after_rate_limit(freezer: FrozenDateTimeFactory) -> None:
    """After a 429 the limiter waits for Retry-After, even with budget left."""
    limiter = RateLimiter(MEASUREMENT_LIMITS)
    limiter.block_for(60)
    assert limiter.blocked
    assert limiter.wait_time() == pytest.approx(60)
    freezer.tick(60)
    assert not limiter.blocked
    assert limiter.wait_time() == 0


@pytest.mark.parametrize("uptime", [5.0, 1e9], ids=["device_restarted", "same_device"])
def test_rate_limiter_restores_in_another_process(
    freezer: FrozenDateTimeFactory, monkeypatch: pytest.MonkeyPatch, uptime: float
) -> None:
    """The monotonic clock starts anywhere after a restart; the waits stay."""
    limiter = RateLimiter(MEASUREMENT_LIMITS)
    for _ in range(4):
        limiter.acquire()
    freezer.tick(30)
    stored = limiter.as_stored()
    freezer.tick(20)
    monkeypatch.setattr(
        "custom_components.urban_weather.rate_limiter.time.monotonic", lambda: uptime
    )
    restored = RateLimiter(MEASUREMENT_LIMITS)
    restored.restore(stored)
    assert restored.wait_time() == pytest.approx(70)
    assert not restored.blocked


# ClimateHub


@pytest.fixture
async def hub(api: MagicMock) -> ClimateHub:  # noqa: ARG001
    """Return a hub using the mocked API (reference data and store are unused)."""
    return ClimateHub(MagicMock(), mannheim_provider(), MagicMock())


async def test_lift_hourly_limit(
    hass: HomeAssistant, api: MagicMock, freezer: FrozenDateTimeFactory
) -> None:
    """The override survives a restart and preserves the short window and 429s."""
    hub = await async_get_hub(hass, MANNHEIM.id)
    hub.async_set_allow_unlimited_requests(allow=True)
    await hass.async_block_till_done()
    hass.data.pop(DATA_HUBS)
    hub = await async_get_hub(hass, MANNHEIM.id)
    assert hub.allow_unlimited_requests
    for i in range(30):
        await hub.async_get_measurements(str(i))
        freezer.tick(40)
    freezer.tick(120)
    for i in range(30, 34):
        await hub.async_get_measurements(str(i))
    with pytest.raises(RequestDeferredError) as deferred:
        await hub.async_get_measurements("another")
    assert deferred.value.wait == pytest.approx(120)

    freezer.tick(120)
    api.async_get_measurements.side_effect = ApiRateLimitError(60)
    with pytest.raises(RequestDeferredError):
        await hub.async_get_measurements("another")
    hub.async_set_allow_unlimited_requests(allow=False)
    assert hub.diagnostics()["seconds_until_next_request"] > 60, "kept hourly history"
    hub.async_set_allow_unlimited_requests(allow=True)
    assert hub.diagnostics()["seconds_until_next_request"] == 60, "kept Retry-After"


@pytest.mark.parametrize(
    ("version", "data"),
    [
        (STORAGE_VERSION, None),
        (STORAGE_VERSION, [CONF_ALLOW_UNLIMITED_REQUESTS]),
        (STORAGE_VERSION, {CONF_ALLOW_UNLIMITED_REQUESTS: "yes"}),
        (STORAGE_VERSION + 1, {CONF_ALLOW_UNLIMITED_REQUESTS: True}),
    ],
)
async def test_unusable_settings_keep_the_hourly_limit(
    hass: HomeAssistant,
    hass_storage: dict[str, Any],
    api: MagicMock,  # noqa: ARG001
    version: int,
    data: Any,
) -> None:
    """Settings that cannot be read must not stop the hub or lift the limit."""
    key = SETTINGS_KEY.format(network=MANNHEIM.id)
    hass_storage[key] = {
        "version": version,
        "minor_version": 1,
        "key": key,
        "data": data,
    }
    hub = await async_get_hub(hass, MANNHEIM.id)
    assert not hub.allow_unlimited_requests
    hub.async_set_allow_unlimited_requests(allow=True)
    await hass.async_block_till_done()
    assert hass_storage[key]["data"] == {CONF_ALLOW_UNLIMITED_REQUESTS: True}


async def test_measurements_are_cached_for_nine_minutes(
    hub: ClimateHub, api: MagicMock, freezer: FrozenDateTimeFactory
) -> None:
    """Locations sharing a station and repeated refreshes reuse the response."""
    assert await hub.async_get_measurements("s1") == MEASUREMENTS
    freezer.tick(timedelta(minutes=8, seconds=59))
    assert await hub.async_get_measurements("s1") == MEASUREMENTS
    assert api.async_get_measurements.await_count == 1
    freezer.tick(timedelta(seconds=1))
    await hub.async_get_measurements("s1")
    assert api.async_get_measurements.await_count == 2


async def test_provider_without_request_model_is_rejected() -> None:
    """A provider that is neither a SensorProvider nor a BulkProvider is a bug."""
    provider = MagicMock(spec=Provider, network=MANNHEIM)
    hub = ClimateHub(MagicMock(), provider, MagicMock())
    with pytest.raises(TypeError, match="Unsupported provider"):
        await hub.async_get_measurements("s1")


async def test_request_deferred_when_budget_is_used(
    hub: ClimateHub, api: MagicMock, freezer: FrozenDateTimeFactory
) -> None:
    """The 5th sensor within 2 minutes is deferred without calling the API."""
    for sensor in ("s1", "s2", "s3", "s4"):
        await hub.async_get_measurements(sensor)
    with pytest.raises(RequestDeferredError) as deferred:
        await hub.async_get_measurements("s5")
    assert deferred.value.wait == pytest.approx(120)
    assert api.async_get_measurements.await_count == 4
    freezer.tick(120)
    assert await hub.async_get_measurements("s5") == MEASUREMENTS


async def test_rate_limit_defers_and_blocks_requests(
    hub: ClimateHub, api: MagicMock, freezer: FrozenDateTimeFactory
) -> None:
    """A 429 defers the request and pauses all requests for Retry-After."""
    api.async_get_measurements.side_effect = ApiRateLimitError(60)
    with pytest.raises(RequestDeferredError) as deferred:
        await hub.async_get_measurements("s1")
    assert deferred.value.wait == 60
    assert hub.diagnostics()["rate_limited"]

    with pytest.raises(RequestDeferredError):
        await hub.async_get_measurements("s2")
    assert api.async_get_measurements.await_count == 1, "blocked: no request sent"

    freezer.tick(60)
    assert not hub.diagnostics()["rate_limited"]


async def test_rate_limit_warning_once_per_streak(
    hub: ClimateHub,
    api: MagicMock,
    freezer: FrozenDateTimeFactory,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Repeated 429s warn once; a success in between starts a new streak."""
    api.async_get_measurements.side_effect = [
        ApiRateLimitError(60),
        ApiRateLimitError(60),
        MEASUREMENTS,
        ApiRateLimitError(60),
    ]

    def warnings() -> int:
        return sum(
            record.levelno == logging.WARNING
            and RATE_LIMIT_WARNING in record.getMessage()
            for record in caplog.records
        )

    for sensor in ("s1", "s2"):
        with pytest.raises(RequestDeferredError):
            await hub.async_get_measurements(sensor)
        freezer.tick(60)
    assert warnings() == 1

    await hub.async_get_measurements("s3")
    freezer.tick(60)
    with pytest.raises(RequestDeferredError):
        await hub.async_get_measurements("s4")
    assert warnings() == 2


async def test_concurrent_requests_for_one_sensor_share_the_response(
    hub: ClimateHub, api: MagicMock
) -> None:
    """Two locations refreshing at once cause only one API request."""

    async def slow_response(_sensor_id: str) -> list[Measurement]:
        await asyncio.sleep(0)
        return MEASUREMENTS

    api.async_get_measurements.side_effect = slow_response
    results = await asyncio.gather(
        hub.async_get_measurements("s1"), hub.async_get_measurements("s1")
    )
    assert results == [MEASUREMENTS, MEASUREMENTS]
    assert api.async_get_measurements.await_count == 1


# Requests kept across a restart


async def use_short_window(hass: HomeAssistant) -> ClimateHub:
    """Send as many requests as the short window allows."""
    hub = await async_get_hub(hass, MANNHEIM.id)
    for sensor in ("s1", "s2", "s3", "s4"):
        await hub.async_get_measurements(sensor)
    return hub


def stored_requests(data: Any, version: int = STORAGE_VERSION) -> dict[str, Any]:
    """Return the storage envelope of the recent requests."""
    return {
        "version": version,
        "minor_version": 1,
        "key": REQUESTS_KEY,
        "data": data,
    }


async def test_restart_keeps_the_request_window(
    hass: HomeAssistant, api: MagicMock, freezer: FrozenDateTimeFactory
) -> None:
    """Requests from before a restart count until they leave the window."""
    await use_short_window(hass)
    freezer.tick(30)
    await restart(hass)
    hub = await async_get_hub(hass, MANNHEIM.id)
    with pytest.raises(RequestDeferredError) as deferred:
        await hub.async_get_measurements("s1")
    assert deferred.value.wait == pytest.approx(90)
    assert api.async_get_measurements.await_count == 4, "no request sent"

    freezer.tick(90)
    assert await hub.async_get_measurements("s1") == MEASUREMENTS


async def test_restart_after_the_window_does_not_wait(
    hass: HomeAssistant,
    api: MagicMock,  # noqa: ARG001
    freezer: FrozenDateTimeFactory,
) -> None:
    """A long downtime leaves nothing to wait for."""
    await use_short_window(hass)
    freezer.tick(120)
    await restart(hass)
    hub = await async_get_hub(hass, MANNHEIM.id)
    assert await hub.async_get_measurements("s1") == MEASUREMENTS


async def test_restart_keeps_retry_after(
    hass: HomeAssistant, api: MagicMock, freezer: FrozenDateTimeFactory
) -> None:
    """The pause of a 429 goes on for measurements and the station list."""
    api.async_get_measurements.side_effect = ApiRateLimitError(900)
    hub = await async_get_hub(hass, MANNHEIM.id)
    with pytest.raises(RequestDeferredError):
        await hub.async_get_measurements("s1")
    freezer.tick(300)
    await restart(hass)
    hub = await async_get_hub(hass, MANNHEIM.id)
    assert hub.diagnostics()["rate_limited"]
    with pytest.raises(RequestDeferredError) as deferred:
        await hub.async_get_measurements("s1")
    assert deferred.value.wait == pytest.approx(600)
    with pytest.raises(StationListUnavailableError):
        await hub.async_get_stations()
    api.async_get_sensors_payload.assert_not_awaited()

    api.async_get_measurements.side_effect = None
    freezer.tick(600)
    assert await hub.async_get_measurements("s1") == MEASUREMENTS
    assert len(await hub.async_get_stations()) == STATIONS_IN_FIXTURE


async def test_restart_keeps_the_station_list_window(
    hass: HomeAssistant, api: MagicMock, freezer: FrozenDateTimeFactory
) -> None:
    """Restarting repeatedly does not repeat a failing station list request."""
    api.async_get_sensors_payload.side_effect = ApiConnectionError("timeout")
    max_requests, window = SENSOR_LIST_LIMITS[0]
    hub = await async_get_hub(hass, MANNHEIM.id)
    for _ in range(max_requests + 2):
        with pytest.raises(StationListUnavailableError):
            await hub.async_get_stations()
        await restart(hass)
    hub = await async_get_hub(hass, MANNHEIM.id)
    assert api.async_get_sensors_payload.await_count == max_requests

    api.async_get_sensors_payload.side_effect = None
    freezer.tick(window)
    assert len(await hub.async_get_stations()) == STATIONS_IN_FIXTURE


async def test_requests_are_saved_before_a_crash(
    hass: HomeAssistant,
    api: MagicMock,  # noqa: ARG001
    freezer: FrozenDateTimeFactory,
) -> None:
    """Without a normal stop, requests older than the save delay are kept."""
    await use_short_window(hass)
    freezer.tick(REQUESTS_SAVE_DELAY_S)
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    forget_hubs(hass)
    hub = await async_get_hub(hass, MANNHEIM.id)
    assert hub.diagnostics()["seconds_until_next_request"] == 119


@pytest.mark.parametrize(
    ("clock_change", "wait"),
    [
        (timedelta(days=-400), 120),
        (timedelta(seconds=-30), 120),
        (timedelta(days=400), 0),
    ],
    ids=["set_back", "set_back_a_little", "set_forward"],
)
async def test_moved_clock_never_blocks_longer_than_the_window(
    hass: HomeAssistant,
    hass_storage: dict[str, Any],
    api: MagicMock,  # noqa: ARG001
    clock_change: timedelta,
    wait: int,
) -> None:
    """A clock set back counts as no time passed, one set forward as elapsed."""
    await use_short_window(hass)
    await restart(hass)
    for state in hass_storage[REQUESTS_KEY]["data"].values():
        state["saved_at"] -= clock_change.total_seconds()
    forget_hubs(hass)
    hub = await async_get_hub(hass, MANNHEIM.id)
    assert hub.diagnostics()["seconds_until_next_request"] == wait


async def test_moved_clock_keeps_the_retry_after(
    hass: HomeAssistant, hass_storage: dict[str, Any], api: MagicMock
) -> None:
    """A clock set back does not extend a pause."""
    api.async_get_measurements.side_effect = ApiRateLimitError(900)
    hub = await async_get_hub(hass, MANNHEIM.id)
    with pytest.raises(RequestDeferredError):
        await hub.async_get_measurements("s1")
    await restart(hass)
    for state in hass_storage[REQUESTS_KEY]["data"].values():
        state["saved_at"] += timedelta(days=400).total_seconds()
    forget_hubs(hass)
    hub = await async_get_hub(hass, MANNHEIM.id)
    assert hub.diagnostics()["seconds_until_next_request"] == 900


USED_WINDOW = {"saved_at": 0, "request_ages": [0] * 4, "wait": 0}


@pytest.mark.parametrize(
    "stored",
    [
        stored_requests(None),
        stored_requests(["mannheim.measurements"]),
        stored_requests({"mannheim.measurements": None}),
        stored_requests({"mannheim.measurements": USED_WINDOW | {"saved_at": None}}),
        stored_requests({"mannheim.measurements": USED_WINDOW | {"wait": "long"}}),
        stored_requests({"mannheim.measurements": USED_WINDOW | {"request_ages": 4}}),
        stored_requests(
            {"mannheim.measurements": USED_WINDOW | {"request_ages": [-9]}}
        ),
        stored_requests({"mannheim.measurements": USED_WINDOW}, STORAGE_VERSION + 1),
        stored_requests({"mannheim.measurements": USED_WINDOW}, None),
    ],
)
async def test_unusable_stored_requests_are_ignored(
    hass: HomeAssistant,
    hass_storage: dict[str, Any],
    api: MagicMock,  # noqa: ARG001
    stored: dict[str, Any],
) -> None:
    """Data that cannot be read must not stop the hub, and is replaced."""
    hass_storage[REQUESTS_KEY] = stored
    hub = await use_short_window(hass)
    assert hub.diagnostics()["seconds_until_next_request"] == 120
    await restart(hass)
    hub = await async_get_hub(hass, MANNHEIM.id)
    assert hub.diagnostics()["seconds_until_next_request"] == 120


async def test_cancelled_setup_does_not_stop_other_networks(
    hass: HomeAssistant,
    api: MagicMock,  # noqa: ARG001
) -> None:
    """All hubs wait for the same load of the recent requests."""
    started, finish = asyncio.Event(), asyncio.Event()

    async def slow_load(_store: RequestStore) -> None:
        started.set()
        await finish.wait()

    with patch.object(RequestStore, "async_load", slow_load):
        setup = hass.async_create_task(async_get_hub(hass, MANNHEIM.id))
        await started.wait()
        setup.cancel()
        with pytest.raises(asyncio.CancelledError):
            await setup
        finish.set()
        # A new hub stands for the one of another network.
        del hass.data[DATA_HUBS]
        assert await async_get_hub(hass, MANNHEIM.id)


async def test_requests_of_unused_networks_are_kept_for_a_day(
    hass: HomeAssistant,
    hass_storage: dict[str, Any],
    api: MagicMock,  # noqa: ARG001
    freezer: FrozenDateTimeFactory,
) -> None:
    """A network or area not set up yet keeps its state, a removed one leaves none."""
    unused = USED_WINDOW | {"saved_at": dt_util.utcnow().timestamp()}
    hass_storage[REQUESTS_KEY] = stored_requests({"other.measurements": unused})
    await use_short_window(hass)
    await restart(hass)
    assert set(hass_storage[REQUESTS_KEY]["data"]) == {
        "other.measurements",
        "mannheim.measurements",
    }

    freezer.tick(UNUSED_REQUESTS_MAX_AGE_S)
    ahead = dt_util.utcnow().timestamp() + 2 * UNUSED_REQUESTS_MAX_AGE_S
    hass_storage[REQUESTS_KEY]["data"]["ahead.stations"] = USED_WINDOW | {
        "saved_at": ahead
    }
    await use_short_window(hass)
    await restart(hass)
    assert set(hass_storage[REQUESTS_KEY]["data"]) == {"mannheim.measurements"}


# Station list (refreshed once a day, stored copy as fallback)


async def test_station_list_fetched_once_a_day(
    hass: HomeAssistant,
    hass_storage: dict[str, Any],
    api: MagicMock,
    freezer: FrozenDateTimeFactory,
) -> None:
    """The list is fetched, stored and kept for 24 hours."""
    hub = await async_get_hub(hass, MANNHEIM.id)
    stations = await hub.async_get_stations()
    assert len(stations) == STATIONS_IN_FIXTURE
    assert hub.station_for_sensor(NEAREST_WIND_SENSOR).code == "2507LH096"
    assert hass_storage[MANNHEIM_STORAGE_KEY]["data"]["payload"] == sensors_payload()

    freezer.tick(timedelta(hours=23, minutes=59))
    assert await hub.async_get_stations() is stations
    assert api.async_get_sensors_payload.await_count == 1
    freezer.tick(timedelta(minutes=1))
    await hub.async_get_stations()
    assert api.async_get_sensors_payload.await_count == 2


async def test_fresh_stored_station_list_used_without_request(
    hass: HomeAssistant, hass_storage: dict[str, Any], api: MagicMock
) -> None:
    """After a restart, a list stored less than a day ago is used as is."""
    store_sensor_list(hass_storage, timedelta(hours=23))
    hub = await async_get_hub(hass, MANNHEIM.id)
    assert len(await hub.async_get_stations()) == STATIONS_IN_FIXTURE
    api.async_get_sensors_payload.assert_not_awaited()


async def test_stored_list_of_other_fields_is_requested_once(
    hass: HomeAssistant, hass_storage: dict[str, Any], api: MagicMock
) -> None:
    """A list without the fields it was read with is refreshed, but only once."""
    payload = sensors_payload()
    payload["paramSets"] = [
        [name for name in names if name != "atmosphericPressure"]
        for names in payload["paramSets"]
    ]
    api.async_get_sensors_payload.return_value = payload
    store_sensor_list(hass_storage, timedelta(hours=1))
    del hass_storage[MANNHEIM_STORAGE_KEY]["data"]["fields"]
    hub = await async_get_hub(hass, MANNHEIM.id)
    await hub.async_get_stations()
    api.async_get_sensors_payload.assert_awaited_once()

    del hass.data[DATA_HUBS]  # as after a restart
    hub = await async_get_hub(hass, MANNHEIM.id)
    await hub.async_get_stations()
    api.async_get_sensors_payload.assert_awaited_once()


@pytest.mark.parametrize(
    ("selected", "kept"),
    [(NEAREST_SENSOR, True), (SECOND_SENSOR, False)],
    ids=["station_in_use", "unused_station"],
)
async def test_early_refresh_keeps_stations_in_use(  # noqa: PLR0913, PLR0917
    hass: HomeAssistant,
    hass_storage: dict[str, Any],
    api: MagicMock,
    freezer: FrozenDateTimeFactory,
    selected: str,
    kept: bool,  # noqa: FBT001
) -> None:
    """A station missing right after an update is dropped a day after the last list."""
    store_sensor_list(hass_storage, timedelta(hours=1))
    del hass_storage[MANNHEIM_STORAGE_KEY]["data"]["fields"]
    api.async_get_sensors_payload.return_value = without_sensor(NEAREST_SENSOR)
    add_home_entry(hass, temperature_sensors=[selected])
    hub = await async_get_hub(hass, MANNHEIM.id)

    for _ in range(2):
        await hub.async_get_stations()
        assert (hub.station_for_sensor(NEAREST_SENSOR) is not None) is kept
    assert api.async_get_sensors_payload.await_count == 1

    freezer.tick(timedelta(hours=23))
    await hub.async_get_stations()
    assert hub.station_for_sensor(NEAREST_SENSOR) is None


async def test_early_refresh_keeps_a_station_without_temperature(
    hass: HomeAssistant,
    hass_storage: dict[str, Any],
    api: MagicMock,
) -> None:
    """A station in use that only sends wind for a moment keeps its temperature."""
    store_sensor_list(hass_storage, timedelta(hours=1))
    del hass_storage[MANNHEIM_STORAGE_KEY]["data"]["fields"]
    api.async_get_sensors_payload.return_value = without_temperature(SECOND_SENSOR)
    add_home_entry(hass, temperature_sensors=[SECOND_SENSOR])
    hub = await async_get_hub(hass, MANNHEIM.id)
    await hub.async_get_stations()
    api.async_get_sensors_payload.assert_awaited_once()
    assert hub.station_for_sensor(SECOND_SENSOR).temperature_sensor is not None


async def test_old_stored_station_list_used_when_api_fails(
    hass: HomeAssistant,
    hass_storage: dict[str, Any],
    api: MagicMock,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """An outdated stored list is better than none."""
    store_sensor_list(hass_storage, timedelta(days=3))
    api.async_get_sensors_payload.side_effect = ApiConnectionError("timeout")
    hub = await async_get_hub(hass, MANNHEIM.id)
    assert len(await hub.async_get_stations()) == STATIONS_IN_FIXTURE
    assert "Could not refresh the station list" in caplog.text


async def test_empty_city_station_list_keeps_stored_copy(
    hass: HomeAssistant,
    hass_storage: dict[str, Any],
    api: MagicMock,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Keep the saved payload and history until a retry returns stations."""
    store_sensor_list(hass_storage, timedelta(days=3), new=NEAREST_WIND_SENSOR)
    stored = hass_storage[MANNHEIM_STORAGE_KEY]["data"].copy()
    api.async_get_sensors_payload.return_value = {"sensors": []}
    hub = await async_get_hub(hass, MANNHEIM.id)

    max_requests, window = SENSOR_LIST_LIMITS[0]
    for _ in range(max_requests + 1):
        assert len(await hub.async_get_stations()) == STATIONS_IN_FIXTURE
    assert api.async_get_sensors_payload.await_count == max_requests
    assert hass_storage[MANNHEIM_STORAGE_KEY]["data"] == stored
    assert hub.station_for_sensor(NEAREST_WIND_SENSOR) is not None

    freezer.tick(window)
    api.async_get_sensors_payload.return_value = sensors_payload()
    assert len(await hub.async_get_stations()) == STATIONS_IN_FIXTURE
    assert api.async_get_sensors_payload.await_count == max_requests + 1
    assert hass_storage[MANNHEIM_STORAGE_KEY]["data"]["fetched_at"] == (
        dt_util.utcnow().isoformat()
    )
    assert hub.is_new(NEAREST_WIND_SENSOR)


@pytest.mark.parametrize("has_stored_empty_list", [False, True])
async def test_empty_city_station_list_is_unavailable_without_usable_copy(
    hass: HomeAssistant,
    hass_storage: dict[str, Any],
    api: MagicMock,
    *,
    has_stored_empty_list: bool,
) -> None:
    """Retry even if a previous version saved a recent empty list."""
    if has_stored_empty_list:
        store_sensor_list(hass_storage, timedelta(hours=1))
        hass_storage[MANNHEIM_STORAGE_KEY]["data"]["payload"] = {"sensors": []}
    api.async_get_sensors_payload.return_value = {"sensors": []}
    hub = await async_get_hub(hass, MANNHEIM.id)

    with pytest.raises(StationListUnavailableError):
        await hub.async_get_stations()
    api.async_get_sensors_payload.assert_awaited_once()


async def test_empty_area_station_list_is_cached(
    hass: HomeAssistant,
    hass_storage: dict[str, Any],
    aioclient_mock: AiohttpClientMocker,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An area can have no stations and its empty payload is cached."""
    monkeypatch.setitem(AREA_PROVIDERS, OPENSENSEMAP.id, CREATE_OPENSENSEMAP)
    aioclient_mock.get(OPENSENSEMAP.endpoint, json=[])
    area = Area(51.5, 7.5)
    hub = await async_get_hub(hass, OPENSENSEMAP.id, area)
    assert await hub.async_get_stations() == []
    assert await hub.async_get_stations() == []
    assert aioclient_mock.call_count == 1
    key = STORAGE_KEY.format(network=hub_key(OPENSENSEMAP.id, area))
    assert hass_storage[key]["data"]["payload"] == {"boxes": []}


async def test_station_list_unavailable_without_api_and_store(
    hass: HomeAssistant, api: MagicMock
) -> None:
    """Without a stored copy an API failure makes the list unavailable."""
    api.async_get_sensors_payload.side_effect = ApiConnectionError("timeout")
    hub = await async_get_hub(hass, MANNHEIM.id)
    with pytest.raises(StationListUnavailableError):
        await hub.async_get_stations()


async def test_station_list_rate_limit_blocks_further_requests(
    hass: HomeAssistant,
    hass_storage: dict[str, Any],
    api: MagicMock,
    freezer: FrozenDateTimeFactory,
) -> None:
    """After a 429 the stored copy is used until Retry-After has passed."""
    store_sensor_list(hass_storage, timedelta(days=3))
    api.async_get_sensors_payload.side_effect = ApiRateLimitError(900)
    hub = await async_get_hub(hass, MANNHEIM.id)
    await hub.async_get_stations()
    freezer.tick(timedelta(minutes=14))
    await hub.async_get_stations()
    assert api.async_get_sensors_payload.await_count == 1, "blocked: no request sent"

    api.async_get_sensors_payload.side_effect = None
    freezer.tick(timedelta(minutes=1))
    await hub.async_get_stations()
    assert api.async_get_sensors_payload.await_count == 2
    assert hass_storage[MANNHEIM_STORAGE_KEY]["data"]["fetched_at"] == (
        dt_util.utcnow().isoformat()
    )


# Replaced sensors (same name and place, new id)


@pytest.mark.parametrize(
    ("north_m", "followed"),
    [(0, True), (10, True), (20, False), (84, False)],
)
async def test_successor_stands_at_the_same_place(
    hass: HomeAssistant,
    hass_storage: dict[str, Any],
    api: MagicMock,
    north_m: float,
    followed: bool,  # noqa: FBT001
) -> None:
    """The stored list, here of an earlier version, is compared with the new one."""
    store_sensor_list(hass_storage, timedelta(days=3))
    assert "successors" not in hass_storage[MANNHEIM_STORAGE_KEY]["data"]
    api.async_get_sensors_payload.return_value = with_replaced_sensor(
        SECOND_SENSOR, "new", north_m=north_m
    )
    expected = "new" if followed else None
    # The successor must also be known after a restart, without another request.
    for _ in range(2):
        hub = await async_get_hub(hass, MANNHEIM.id)
        await hub.async_get_stations()
        assert hub.successor(SECOND_SENSOR) == expected
        assert hub.successor(NEAREST_SENSOR) is None
        await restart(hass)
    api.async_get_sensors_payload.assert_awaited_once()


def replaced_station(sensor_id: str, *, name: str = "s", **station: Any) -> Station:
    """Return a station whose temperature or wind sensor has this id and name."""
    built = make_station("s", 500, **station)
    role = "temperature_sensor" if built.temperature_sensor else "wind_sensor"
    sensor = replace(getattr(built, role), id=sensor_id, name=name)
    return replace(built, **{role: sensor})


@pytest.mark.parametrize(
    ("listed", "expected"),
    [
        ([replaced_station("new")], {"old": "new"}),
        ([replaced_station("new", name="other")], {}),
        ([replaced_station("new", temperature=False, wind=True)], {}),
        ([replaced_station("new"), replaced_station("new2")], {}),
        ([], {}),
    ],
    ids=["match", "other_name", "other_role", "two_candidates", "removed"],
)
def test_find_successors(listed: list[Station], expected: dict[str, str]) -> None:
    """Exactly one sensor with the same name and role is a successor."""
    assert find_successors([replaced_station("old")], listed, {}) == expected


async def test_successor_of_a_sensor_replaced_twice(
    hass: HomeAssistant, api: MagicMock, freezer: FrozenDateTimeFactory
) -> None:
    """Each earlier id leads to the listed sensor, also when the first one is back."""
    hub = await async_get_hub(hass, MANNHEIM.id)
    await hub.async_get_stations()
    for payload, successors in (
        (with_replaced_sensor(SECOND_SENSOR, "new"), {SECOND_SENSOR: "new"}),
        (
            with_replaced_sensor(SECOND_SENSOR, "newer"),
            {SECOND_SENSOR: "newer", "new": "newer"},
        ),
        (
            sensors_payload(),
            {SECOND_SENSOR: None, "new": SECOND_SENSOR, "newer": SECOND_SENSOR},
        ),
    ):
        api.async_get_sensors_payload.return_value = payload
        freezer.tick(timedelta(days=1))
        await hub.async_get_stations()
        assert {old: hub.successor(old) for old in successors} == successors


async def test_successor_forgotten_when_it_moves(
    hass: HomeAssistant, api: MagicMock, freezer: FrozenDateTimeFactory
) -> None:
    """Hardware set up elsewhere later no longer stands for the old sensor."""
    hub = await async_get_hub(hass, MANNHEIM.id)
    for north_m, expected in ((None, None), (0, "new"), (500, None), (500, None)):
        if north_m is not None:
            api.async_get_sensors_payload.return_value = with_replaced_sensor(
                SECOND_SENSOR, "new", north_m=north_m
            )
        await hub.async_get_stations()
        assert hub.successor(SECOND_SENSOR) == expected
        freezer.tick(timedelta(days=1))


async def test_successor_forgotten_when_the_old_sensor_is_reused(
    hass: HomeAssistant, api: MagicMock, freezer: FrozenDateTimeFactory
) -> None:
    """Old hardware back at another station does not lead to its first place."""
    hub = await async_get_hub(hass, MANNHEIM.id)
    swapped = with_replaced_sensor(SECOND_SENSOR, "new")
    reused = with_replaced_sensor(
        NEAREST_SENSOR,
        SECOND_SENSOR,
        payload=with_replaced_sensor(SECOND_SENSOR, "new"),
    )
    for payload in (sensors_payload(), swapped, reused):
        api.async_get_sensors_payload.return_value = payload
        await hub.async_get_stations()
        freezer.tick(timedelta(days=1))
    assert hub.successor(NEAREST_SENSOR) == SECOND_SENSOR

    reused["sensors"] = [s for s in reused["sensors"] if s["id"] != SECOND_SENSOR]
    await hub.async_get_stations()
    assert hub.station_for_sensor("new") is not None
    assert hub.successor(SECOND_SENSOR) is None
    assert hub.successor(NEAREST_SENSOR) is None


# New sensors (first seen in the station list)


@pytest.mark.parametrize(
    ("history", "expected"),
    [
        (None, {"a": None, "b": None, "c": None}),
        (
            {"a": None, "b": "2026-10-01T00:00:00+00:00", "gone": None},
            {"a": None, "b": "2026-10-01T00:00:00+00:00", "c": NOW.isoformat()},
        ),
    ],
    ids=["no_history", "history"],
)
def test_track_first_seen(
    history: dict[str, str | None] | None, expected: dict[str, str | None]
) -> None:
    """Without history all sensors are known; later only added ones get a time."""
    assert track_first_seen(history, ["a", "b", "c"], NOW) == expected


async def test_added_sensor_is_new_for_thirty_days(
    hass: HomeAssistant,
    hass_storage: dict[str, Any],
    api: MagicMock,  # noqa: ARG001
    freezer: FrozenDateTimeFactory,
) -> None:
    """A sensor missing from the stored history is new from the next refresh on."""
    store_sensor_list(hass_storage, timedelta(days=3), new=NEAREST_WIND_SENSOR)
    hub = await async_get_hub(hass, MANNHEIM.id)
    await hub.async_get_stations()
    assert hub.is_new(NEAREST_WIND_SENSOR)
    assert not hub.is_new(NEAREST_SENSOR)
    first_seen = hass_storage[MANNHEIM_STORAGE_KEY]["data"]["first_seen"]
    assert first_seen[NEAREST_WIND_SENSOR] == dt_util.utcnow().isoformat()

    freezer.tick(NEW_STATION_PERIOD - timedelta(seconds=1))
    assert hub.is_new(NEAREST_WIND_SENSOR)
    freezer.tick(timedelta(seconds=1))
    assert not hub.is_new(NEAREST_WIND_SENSOR)


async def test_first_refresh_after_update_knows_all_sensors(
    hass: HomeAssistant,
    hass_storage: dict[str, Any],
    api: MagicMock,  # noqa: ARG001
) -> None:
    """A stored list without history must not make every sensor new."""
    store_sensor_list(hass_storage, timedelta(days=3))
    hub = await async_get_hub(hass, MANNHEIM.id)
    await hub.async_get_stations()
    assert not hub.is_new(NEAREST_WIND_SENSOR)
    assert set(hass_storage[MANNHEIM_STORAGE_KEY]["data"]["first_seen"].values()) == {
        None
    }


async def test_successor_of_a_known_sensor_is_not_new(
    hass: HomeAssistant, hass_storage: dict[str, Any], api: MagicMock
) -> None:
    """Replaced hardware must not suggest the station to locations around it."""
    store_sensor_list(hass_storage, timedelta(days=3), new="unknown")
    api.async_get_sensors_payload.return_value = with_replaced_sensor(
        SECOND_SENSOR,
        "new",
        payload=with_replaced_sensor(NEAREST_SENSOR, "elsewhere", north_m=84),
    )
    hub = await async_get_hub(hass, MANNHEIM.id)
    await hub.async_get_stations()
    assert not hub.is_new("new")
    assert hub.is_new("elsewhere")
