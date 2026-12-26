"""Tests for polling, catch-up refreshes and repair issues of a location."""

from __future__ import annotations

import asyncio
import logging
from dataclasses import replace
from datetime import timedelta
from typing import TYPE_CHECKING, Any
from unittest.mock import patch

import pytest
from homeassistant.config_entries import ConfigEntryState
from homeassistant.util import dt as dt_util
from pytest_homeassistant.common import MockConfigEntry, async_fire_time_changed

from custom_components.urban_weather.aggregation import Exclusion
from custom_components.urban_weather.const import (
    CATCH_UP_MARGIN_S,
    CONF_SCAN_INTERVAL,
    CONF_TEMPERATURE_SENSORS,
    CONF_WIND_SENSOR,
    DOMAIN,
    ISSUE_ENTRY_ID,
    ISSUE_SENSOR_ID,
    LOGGER,
    NEW_STATION_PERIOD,
    Field,
)
from custom_components.urban_weather.coordinator import issue_id
from custom_components.urban_weather.hub import async_get_hub
from custom_components.urban_weather.provider import (
    ApiConnectionError,
    ApiRateLimitError,
    Measurement,
    SensorNotFoundError,
)
from custom_components.urban_weather.providers import PROVIDERS
from custom_components.urban_weather.providers.geojson import GeoJsonProvider
from custom_components.urban_weather.providers.karlsruhe import KARLSRUHE
from custom_components.urban_weather.providers.mannheim import MANNHEIM

from .common import (
    CATALOG_SENSOR,
    HOME,
    KARLSRUHE_NOW,
    MEASUREMENT_AGE,
    NEAREST_SENSOR,
    NEAREST_WIND_SENSOR,
    SECOND_SENSOR,
    add_home_entry,
    add_location,
    karlsruhe_geojson,
    mannheim_provider,
    notifications,
    respond,
    sensors_payload,
    store_sensor_list,
    with_replaced_sensor,
    without_sensor,
    without_temperature,
)
from .test_geojson import add_karlsruhe_entry, karlsruhe_list_of_1_0

if TYPE_CHECKING:
    from collections.abc import Callable
    from unittest.mock import MagicMock

    from freezegun.api import FrozenDateTimeFactory
    from homeassistant.core import HomeAssistant
    from homeassistant.helpers import entity_registry as er
    from homeassistant.helpers import issue_registry as ir
    from pytest_homeassistant.test_util.aiohttp import AiohttpClientMocker

    from custom_components.urban_weather.coordinator import ClimateCoordinator

pytestmark = pytest.mark.usefixtures("enable_custom_integrations")

THIRD_SENSOR = "0004A30B010A4684"  # 2306LH075, 878 m
VALUES = {
    NEAREST_SENSOR: {Field.TEMPERATURE: 12.0},
    SECOND_SENSOR: {Field.TEMPERATURE: 13.0},
    THIRD_SENSOR: {Field.TEMPERATURE: 14.0},
    CATALOG_SENSOR: {Field.TEMPERATURE: 15.0},
    NEAREST_WIND_SENSOR: {Field.WIND_SPEED: 3.0},
}
CACHE_EXPIRED = timedelta(minutes=10)
# Taken before the autouse fixture `only_mannheim` removes it for each test.
CREATE_KARLSRUHE = PROVIDERS[KARLSRUHE.id]


async def set_up(
    hass: HomeAssistant, api: MagicMock, sensors: list[str], interval: int = 15
) -> ClimateCoordinator:
    """Set up a location with these temperature sensors and the wind sensor."""
    api.async_get_measurements.side_effect = respond(VALUES)
    entry = add_home_entry(
        hass,
        **{
            CONF_TEMPERATURE_SENSORS: sensors,
            CONF_WIND_SENSOR: NEAREST_WIND_SENSOR,
            CONF_SCAN_INTERVAL: interval,
        },
    )
    assert await hass.config_entries.async_setup(entry.entry_id)
    return entry.runtime_data


async def refresh_after(
    hass: HomeAssistant,
    coordinator: ClimateCoordinator,
    freezer: FrozenDateTimeFactory,
    delay: timedelta,
) -> None:
    """Let time pass and refresh (the measurement cache expires after 9 min)."""
    freezer.tick(delay)
    await coordinator.async_refresh()
    await hass.async_block_till_done()


async def test_values_of_all_stations_are_combined(
    hass: HomeAssistant, api: MagicMock
) -> None:
    """Median of the stations, wind from the wind sensor."""
    coordinator = await set_up(hass, api, [NEAREST_SENSOR, SECOND_SENSOR])
    assert coordinator.data.temperature == 12.5
    assert coordinator.data.wind_speed == 3.0
    assert api.async_get_measurements.await_count == 3


async def test_refresh_logs_omit_coordinates_from_legacy_title(
    hass: HomeAssistant, api: MagicMock, caplog: pytest.LogCaptureFixture
) -> None:
    """A refresh logs the entry ID even when its stored title has coordinates."""
    api.async_get_measurements.side_effect = respond(VALUES)
    entry = add_home_entry(hass)
    latitude, longitude = (f"{coordinate:.3f}" for coordinate in HOME)
    title = f"Seckenheim ({latitude}, {longitude})"
    hass.config_entries.async_update_entry(entry, title=title)
    assert await hass.config_entries.async_setup(entry.entry_id)

    with caplog.at_level(logging.DEBUG, logger=LOGGER.name):
        await entry.runtime_data.async_refresh()

    assert f"Finished fetching {DOMAIN}_{entry.entry_id} data" in caplog.text
    assert latitude not in caplog.text
    assert longitude not in caplog.text
    assert entry.title == title


async def test_deferred_sensors_are_fetched_later(
    hass: HomeAssistant, api: MagicMock, freezer: FrozenDateTimeFactory
) -> None:
    """4 requests per 2 min: the 5th sensor is fetched once the budget allows."""
    coordinator = await set_up(
        hass, api, [NEAREST_SENSOR, SECOND_SENSOR, THIRD_SENSOR, CATALOG_SENSOR]
    )
    assert coordinator.data.temperature == 13.5
    assert coordinator.data.wind_speed is None, "wind deferred"
    assert api.async_get_measurements.await_count == 4

    freezer.tick(timedelta(seconds=120 + CATCH_UP_MARGIN_S))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert api.async_get_measurements.await_count == 5, "only the deferred sensor"
    assert coordinator.data.wind_speed == 3.0


async def test_station_not_requested_yet_is_deferred(
    hass: HomeAssistant, api: MagicMock, freezer: FrozenDateTimeFactory
) -> None:
    """A station waiting for the request budget is not reported as without values."""
    hub = await async_get_hub(hass, MANNHEIM.id)
    sensors = [
        station.temperature_sensor.id
        for station in await hub.async_get_stations()
        if station.temperature_sensor
    ][:6]
    api.async_get_measurements.side_effect = respond(
        {sensor: {Field.TEMPERATURE: 12.0} for sensor in sensors}
    )
    entry = add_home_entry(hass, **{CONF_TEMPERATURE_SENSORS: sensors})
    assert await hass.config_entries.async_setup(entry.entry_id)
    coordinator = entry.runtime_data
    reasons = [reading.reason for reading in coordinator.data.rejected.values()]
    assert reasons == [Exclusion.DEFERRED] * 2

    freezer.tick(timedelta(seconds=120 + CATCH_UP_MARGIN_S))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert not coordinator.data.rejected


async def test_waiting_for_budget_without_any_values(
    hass: HomeAssistant, api: MagicMock, freezer: FrozenDateTimeFactory
) -> None:
    """Rate limited, last values too old: fail with retry hint, catch up later."""
    coordinator = await set_up(hass, api, [NEAREST_SENSOR])
    api.async_get_measurements.side_effect = ApiRateLimitError(60)
    await refresh_after(hass, coordinator, freezer, timedelta(hours=1))
    assert not coordinator.last_update_success
    error = coordinator.last_exception
    assert error.translation_key == "waiting_for_budget"
    assert error.retry_after == 60 + CATCH_UP_MARGIN_S

    api.async_get_measurements.side_effect = respond(VALUES)
    freezer.tick(timedelta(seconds=60 + CATCH_UP_MARGIN_S))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert coordinator.last_update_success


async def test_failed_requests_reported_before_budget(
    hass: HomeAssistant, api: MagicMock, freezer: FrozenDateTimeFactory
) -> None:
    """A failed request, the rest deferred: name the failure, not the budget."""
    coordinator = await set_up(hass, api, [NEAREST_SENSOR, SECOND_SENSOR])
    api.async_get_measurements.side_effect = respond(
        {
            NEAREST_SENSOR: ApiConnectionError("HTTP 503"),
            SECOND_SENSOR: ApiRateLimitError(60),
        }
    )
    await refresh_after(hass, coordinator, freezer, timedelta(hours=1))
    assert not coordinator.last_update_success
    error = coordinator.last_exception
    assert error.translation_key == "request_failed"
    assert error.translation_placeholders == {
        "host": MANNHEIM.host,
        "error": "HTTP 503",
    }
    assert error.retry_after == 60 + CATCH_UP_MARGIN_S, "catch-up still planned"


async def test_wind_does_not_decide_why_values_are_missing(
    hass: HomeAssistant, api: MagicMock, freezer: FrozenDateTimeFactory
) -> None:
    """No recent temperatures: the wind sensor is not asked, its error not shown."""
    coordinator = await set_up(hass, api, [NEAREST_SENSOR])
    wind_error = ApiConnectionError("timeout")

    async def measurements(sensor_id: str) -> list[Measurement]:
        if sensor_id == NEAREST_WIND_SENSOR:
            raise wind_error
        return []

    api.async_get_measurements.side_effect = measurements
    api.async_get_measurements.reset_mock()
    await refresh_after(hass, coordinator, freezer, timedelta(hours=2))
    assert not coordinator.last_update_success
    assert coordinator.last_exception.translation_key == "no_recent_data"
    api.async_get_measurements.assert_awaited_once_with(NEAREST_SENSOR)


async def test_last_values_kept_while_waiting_for_budget(
    hass: HomeAssistant, api: MagicMock, freezer: FrozenDateTimeFactory
) -> None:
    """Rate limited with outdated cache: keep the last values, catch up later."""
    coordinator = await set_up(hass, api, [NEAREST_SENSOR])
    api.async_get_measurements.side_effect = ApiRateLimitError(60)
    await refresh_after(hass, coordinator, freezer, timedelta(minutes=35))
    assert coordinator.last_update_success
    assert coordinator.data.temperature == 12.0

    api.async_get_measurements.side_effect = respond(
        {**VALUES, NEAREST_SENSOR: {Field.TEMPERATURE: 11.0}}
    )
    freezer.tick(timedelta(seconds=60 + CATCH_UP_MARGIN_S))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert coordinator.data.temperature == 11.0


async def test_cached_values_used_while_rate_limited(
    hass: HomeAssistant, api: MagicMock, freezer: FrozenDateTimeFactory
) -> None:
    """Values younger than 40 minutes are still good enough during a 429."""
    coordinator = await set_up(hass, api, [NEAREST_SENSOR])
    api.async_get_measurements.side_effect = ApiRateLimitError(60)
    await refresh_after(hass, coordinator, freezer, CACHE_EXPIRED)
    assert coordinator.last_update_success
    assert coordinator.data.temperature == 12.0


@pytest.mark.parametrize(
    ("interval", "kept_for"),
    [(15, timedelta(minutes=60)), (30, timedelta(minutes=90))],
)
async def test_last_values_kept_without_recent_data(
    hass: HomeAssistant,
    api: MagicMock,
    freezer: FrozenDateTimeFactory,
    interval: int,
    kept_for: timedelta,
) -> None:
    """Values stay until they are max(60 min, 3 intervals) old, then unavailable."""
    coordinator = await set_up(hass, api, [NEAREST_SENSOR], interval)
    last_measurement = coordinator.data.last_measurement
    api.async_get_measurements.side_effect = ApiConnectionError("timeout")

    await refresh_after(hass, coordinator, freezer, kept_for - MEASUREMENT_AGE)
    assert coordinator.last_update_success
    assert coordinator.data.temperature == 12.0
    assert coordinator.data.wind_speed == 3.0
    assert coordinator.data.last_measurement == last_measurement

    await refresh_after(hass, coordinator, freezer, timedelta(seconds=1))
    assert not coordinator.last_update_success
    assert coordinator.last_exception.translation_key == "request_failed"


async def test_last_values_kept_when_stations_send_no_temperature(
    hass: HomeAssistant, api: MagicMock, freezer: FrozenDateTimeFactory
) -> None:
    """Measurements without a usable temperature count as no recent data."""
    coordinator = await set_up(hass, api, [NEAREST_SENSOR])
    last_measurement = coordinator.data.last_measurement
    api.async_get_measurements.side_effect = respond(
        {**VALUES, NEAREST_SENSOR: {Field.TEMPERATURE: -999.0, Field.HUMIDITY: 50.0}}
    )

    await refresh_after(hass, coordinator, freezer, CACHE_EXPIRED)
    assert coordinator.last_update_success
    assert coordinator.data.temperature == 12.0
    assert coordinator.data.last_measurement == last_measurement

    await refresh_after(hass, coordinator, freezer, timedelta(minutes=60))
    assert not coordinator.last_update_success
    assert coordinator.last_exception.translation_key == "no_recent_data"


async def test_last_values_kept_longer_for_a_slow_network(
    hass: HomeAssistant, api: MagicMock, freezer: FrozenDateTimeFactory
) -> None:
    """A network with a maximum age of 2 h keeps values for 1.5 times that."""
    slow = replace(MANNHEIM, max_age=timedelta(hours=2))

    async def create(_hass: HomeAssistant) -> Any:
        return mannheim_provider(slow)

    with patch.dict(PROVIDERS, {MANNHEIM.id: create}):
        coordinator = await set_up(hass, api, [NEAREST_SENSOR])
        api.async_get_measurements.side_effect = ApiConnectionError("timeout")
        kept_for = timedelta(hours=3)
        await refresh_after(hass, coordinator, freezer, kept_for - MEASUREMENT_AGE)
        assert coordinator.last_update_success
        assert coordinator.data.temperature == 12.0
        await refresh_after(hass, coordinator, freezer, timedelta(seconds=1))
        assert not coordinator.last_update_success


async def test_future_measurement_does_not_extend_retention(
    hass: HomeAssistant, api: MagicMock, freezer: FrozenDateTimeFactory
) -> None:
    """A future timestamp cannot keep values available beyond the valid reading."""
    coordinator = await set_up(hass, api, [NEAREST_SENSOR])
    last = dt_util.utcnow()

    async def measurements(sensor_id: str) -> list[Measurement]:
        if sensor_id == NEAREST_SENSOR:
            return [
                Measurement(last + timedelta(days=1), {Field.TEMPERATURE: 18.0}),
                Measurement(last, {Field.TEMPERATURE: 13.0}),
            ]
        return []

    api.async_get_measurements.side_effect = measurements
    await refresh_after(hass, coordinator, freezer, CACHE_EXPIRED)
    assert coordinator.data.temperature == 13.0
    assert coordinator.data.last_measurement == last

    api.async_get_measurements.side_effect = ApiConnectionError("timeout")
    await refresh_after(hass, coordinator, freezer, timedelta(hours=1) - CACHE_EXPIRED)
    assert coordinator.last_update_success

    await refresh_after(hass, coordinator, freezer, timedelta(seconds=1))
    assert not coordinator.last_update_success


async def test_removed_station_creates_repair_issue(
    hass: HomeAssistant,
    api: MagicMock,
    freezer: FrozenDateTimeFactory,
    issue_registry: ir.IssueRegistry,
) -> None:
    """A 404 raises a repair issue; the other station is still used."""
    coordinator = await set_up(hass, api, [NEAREST_SENSOR, SECOND_SENSOR])
    issue = issue_id(
        coordinator.config_entry.entry_id, "station_removed", SECOND_SENSOR
    )

    api.async_get_measurements.side_effect = respond(
        {**VALUES, SECOND_SENSOR: SensorNotFoundError("gone")}
    )
    await refresh_after(hass, coordinator, freezer, CACHE_EXPIRED)
    assert coordinator.data.temperature == 12.0
    created = issue_registry.async_get_issue(DOMAIN, issue)
    assert created is not None
    assert created.is_fixable
    assert created.data == {
        ISSUE_ENTRY_ID: coordinator.config_entry.entry_id,
        ISSUE_SENSOR_ID: SECOND_SENSOR,
    }

    api.async_get_measurements.side_effect = respond(VALUES)
    await refresh_after(hass, coordinator, freezer, CACHE_EXPIRED)
    assert issue_registry.async_get_issue(DOMAIN, issue) is None


async def test_locations_follow_replaced_sensors(
    hass: HomeAssistant,
    api: MagicMock,
    freezer: FrozenDateTimeFactory,
    issue_registry: ir.IssueRegistry,
) -> None:
    """Each location switches once to the new temperature and wind sensor."""
    first = (await set_up(hass, api, [NEAREST_SENSOR, SECOND_SENSOR], 30)).config_entry
    second = MockConfigEntry(
        domain=DOMAIN,
        title="Second",
        data=dict(first.data),
        options={**first.options, CONF_TEMPERATURE_SENSORS: [SECOND_SENSOR]},
    )
    second.add_to_hass(hass)
    assert await hass.config_entries.async_setup(second.entry_id)
    entries = (first, second)

    replaced = {
        SECOND_SENSOR: SensorNotFoundError("gone"),
        NEAREST_WIND_SENSOR: SensorNotFoundError("gone"),
        "new": {Field.TEMPERATURE: 14.0},
        "new_wind": {Field.WIND_SPEED: 4.0},
    }
    api.async_get_measurements.side_effect = respond({**VALUES, **replaced})
    freezer.tick(timedelta(minutes=30))
    for entry in entries:
        await entry.runtime_data.async_refresh()
        issue = issue_id(entry.entry_id, "station_removed", SECOND_SENSOR)
        assert issue_registry.async_get_issue(DOMAIN, issue) is not None

    api.async_get_sensors_payload.return_value = with_replaced_sensor(
        NEAREST_WIND_SENSOR,
        "new_wind",
        payload=with_replaced_sensor(SECOND_SENSOR, "new"),
    )
    api.async_get_measurements.reset_mock()
    freezer.tick(timedelta(days=1))
    for entry in entries:
        await entry.runtime_data.async_refresh()
        await hass.async_block_till_done()

    assert first.options[CONF_TEMPERATURE_SENSORS] == [NEAREST_SENSOR, "new"]
    assert second.options[CONF_TEMPERATURE_SENSORS] == ["new"]
    for entry in entries:
        assert entry.state is ConfigEntryState.LOADED
        assert entry.options[CONF_WIND_SENSOR] == "new_wind"
        assert entry.runtime_data.data.wind_speed == 4.0
    assert not issue_registry.issues
    requested = [call.args[0] for call in api.async_get_measurements.await_args_list]
    assert sorted(requested) == sorted([NEAREST_SENSOR, "new", "new_wind"]), (
        "each listed sensor once, no replaced one"
    )
    assert api.async_get_sensors_payload.await_count == 2
    messages = notifications(hass)
    assert len(messages) == 2
    for entry, message in zip(entries, messages, strict=True):
        assert entry.title in message

    coordinators = [entry.runtime_data for entry in entries]
    for coordinator in coordinators:
        await refresh_after(hass, coordinator, freezer, timedelta(minutes=30))
    assert [entry.runtime_data for entry in entries] == coordinators, (
        "reloaded again without a replaced sensor"
    )
    assert len(notifications(hass)) == 2


async def test_only_sensor_replaced_with_outdated_values(
    hass: HomeAssistant, api: MagicMock, freezer: FrozenDateTimeFactory
) -> None:
    """The update that finds the successor fails instead of keeping old values."""
    coordinator = await set_up(hass, api, [SECOND_SENSOR])
    entry = coordinator.config_entry
    api.async_get_measurements.side_effect = respond(
        {**VALUES, "new": {Field.TEMPERATURE: 14.0}}
    )
    api.async_get_sensors_payload.return_value = with_replaced_sensor(
        SECOND_SENSOR, "new"
    )
    freezer.tick(timedelta(days=1))
    await coordinator.async_refresh()
    assert not coordinator.last_update_success, "values of yesterday shown as current"

    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.LOADED
    assert entry.runtime_data is not coordinator
    assert entry.runtime_data.data.temperature == 14.0


async def test_offline_station_creates_repair_issue_after_a_day(
    hass: HomeAssistant,
    api: MagicMock,
    freezer: FrozenDateTimeFactory,
    issue_registry: ir.IssueRegistry,
) -> None:
    """No valid values for 24 hours raise a repair issue until data is back."""
    coordinator = await set_up(hass, api, [NEAREST_SENSOR, SECOND_SENSOR])
    issue = issue_id(
        coordinator.config_entry.entry_id, "station_offline", SECOND_SENSOR
    )
    silent = respond({**VALUES, SECOND_SENSOR: {}})

    api.async_get_measurements.side_effect = silent
    await refresh_after(hass, coordinator, freezer, timedelta(hours=23, minutes=50))
    assert issue_registry.async_get_issue(DOMAIN, issue) is None
    await refresh_after(
        hass, coordinator, freezer, CACHE_EXPIRED + timedelta(seconds=1)
    )
    assert issue_registry.async_get_issue(DOMAIN, issue) is not None

    api.async_get_measurements.side_effect = respond(VALUES)
    await refresh_after(hass, coordinator, freezer, CACHE_EXPIRED)
    assert issue_registry.async_get_issue(DOMAIN, issue) is None


async def test_wind_does_not_keep_a_temperature_station_online(
    hass: HomeAssistant,
    api: MagicMock,
    freezer: FrozenDateTimeFactory,
    issue_registry: ir.IssueRegistry,
) -> None:
    """A sensor used for both roles is offline when only its wind keeps coming."""
    coordinator = await set_up(hass, api, [NEAREST_SENSOR, SECOND_SENSOR])
    second = next(
        s for s in coordinator.stations if s.temperature_sensor_id == SECOND_SENSOR
    )
    coordinator.wind_station = replace(second, wind_sensor=second.temperature_sensor)
    issue = issue_id(
        coordinator.config_entry.entry_id, "station_offline", SECOND_SENSOR
    )
    api.async_get_measurements.side_effect = respond(
        {**VALUES, SECOND_SENSOR: {Field.WIND_SPEED: 4.0}}
    )

    await refresh_after(hass, coordinator, freezer, timedelta(hours=24, minutes=1))
    assert coordinator.data.temperature == 12.0
    assert coordinator.data.wind_speed == 4.0
    assert issue_registry.async_get_issue(DOMAIN, issue) is not None, (
        "wind values must not clear the offline issue of the temperature role"
    )


async def test_unload_cancels_catch_up(
    hass: HomeAssistant, api: MagicMock, freezer: FrozenDateTimeFactory
) -> None:
    """No requests for a location that was removed in the meantime."""
    coordinator = await set_up(
        hass, api, [NEAREST_SENSOR, SECOND_SENSOR, THIRD_SENSOR, CATALOG_SENSOR]
    )
    assert await hass.config_entries.async_unload(coordinator.config_entry.entry_id)
    freezer.tick(timedelta(seconds=120 + CATCH_UP_MARGIN_S))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert api.async_get_measurements.await_count == 4


# Suggestions of new stations


async def test_new_station_in_recommendation_is_suggested_for_thirty_days(
    hass: HomeAssistant,
    api: MagicMock,
    freezer: FrozenDateTimeFactory,
    hass_storage: dict[str, Any],
    issue_registry: ir.IssueRegistry,
) -> None:
    """The recommended station was added to the list; the location uses another."""
    store_sensor_list(hass_storage, timedelta(days=3), new=NEAREST_SENSOR)
    coordinator = await set_up(hass, api, [SECOND_SENSOR])
    entry_id = coordinator.config_entry.entry_id
    issue = issue_id(entry_id, "new_stations", NEAREST_SENSOR)
    suggestion = issue_registry.async_get_issue(DOMAIN, issue)
    assert suggestion is not None
    assert suggestion.is_fixable
    assert suggestion.data == {ISSUE_ENTRY_ID: entry_id}
    assert suggestion.translation_placeholders["stations"] == "Seckenheim (2507LH096)"

    await refresh_after(hass, coordinator, freezer, NEW_STATION_PERIOD)
    assert api.async_get_sensors_payload.await_count == 2, (
        "the station list must be refreshed while running"
    )
    assert issue_registry.async_get_issue(DOMAIN, issue) is None


@pytest.mark.parametrize(
    ("new", "sensors"),
    [(None, [SECOND_SENSOR]), (NEAREST_SENSOR, [NEAREST_SENSOR, SECOND_SENSOR])],
    ids=["first_refresh_after_update", "already_selected"],
)
async def test_no_suggestion_without_new_unselected_station(  # noqa: PLR0913, PLR0917
    hass: HomeAssistant,
    api: MagicMock,
    hass_storage: dict[str, Any],
    issue_registry: ir.IssueRegistry,
    new: str | None,
    sensors: list[str],
) -> None:
    """Known stations and stations already in use are not suggested."""
    store_sensor_list(hass_storage, timedelta(days=3), new=new)
    await set_up(hass, api, sensors)
    assert not [
        issue for _, issue in issue_registry.issues if issue.startswith("new_stations")
    ]


async def test_suggestion_withdrawn_when_recommendation_no_longer_fits(
    hass: HomeAssistant,
    api: MagicMock,
    hass_storage: dict[str, Any],
    issue_registry: ir.IssueRegistry,
) -> None:
    """Two locations using 25 of 28 requests leave no room for the suggestion."""
    store_sensor_list(hass_storage, timedelta(days=3), new=NEAREST_SENSOR)
    coordinator = await set_up(hass, api, [SECOND_SENSOR])
    issue = issue_id(coordinator.config_entry.entry_id, "new_stations", NEAREST_SENSOR)
    assert issue_registry.async_get_issue(DOMAIN, issue) is not None

    add_location(hass, 6, 20)
    add_location(hass, 1, 30)
    await coordinator.async_refresh()
    assert issue_registry.async_get_issue(DOMAIN, issue) is None


def answer_karlsruhe(aioclient_mock: AiohttpClientMocker) -> None:
    """Answer the query with the fixture, its values as recent as in the export."""
    payload = karlsruhe_geojson()
    shift = dt_util.utcnow() - KARLSRUHE_NOW
    for feature in payload["features"]:
        feature["properties"]["measured_at"] += shift.total_seconds() * 1000
    aioclient_mock.clear_requests()
    aioclient_mock.get(KARLSRUHE.endpoint, json=payload)


async def test_reload_once_the_list_adds_a_value(  # noqa: PLR0913, PLR0917
    hass: HomeAssistant,
    hass_storage: dict[str, Any],
    aioclient_mock: AiohttpClientMocker,
    api: MagicMock,  # noqa: ARG001
    freezer: FrozenDateTimeFactory,
    entity_registry: er.EntityRegistry,
) -> None:
    """A list refreshed late adds the entities of new values, with one reload."""
    freezer.move_to(KARLSRUHE_NOW)
    karlsruhe_list_of_1_0(hass_storage)
    entry = add_karlsruhe_entry(hass)
    failures = [ApiConnectionError("down"), ApiConnectionError("down")]
    request_list = GeoJsonProvider.async_get_station_payload

    async def fail_first(provider: GeoJsonProvider) -> dict[str, Any]:
        if failures:
            raise failures.pop()
        return await request_list(provider)

    def has_pressure() -> bool:
        unique_id = f"{entry.entry_id}_pressure"
        return bool(entity_registry.async_get_entity_id("sensor", DOMAIN, unique_id))

    with (
        patch.dict(PROVIDERS, {KARLSRUHE.id: CREATE_KARLSRUHE}),
        patch.object(GeoJsonProvider, "async_get_station_payload", fail_first),
        patch.object(
            hass.config_entries,
            "async_schedule_reload",
            wraps=hass.config_entries.async_schedule_reload,
        ) as reload,
    ):
        answer_karlsruhe(aioclient_mock)
        await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
        assert not failures, "both list requests of the setup failed"
        assert not has_pressure()

        requests = []
        for _ in range(6):
            freezer.tick(timedelta(minutes=15))
            answer_karlsruhe(aioclient_mock)
            reloads = reload.call_count
            async_fire_time_changed(hass)
            await hass.async_block_till_done(wait_background_tasks=True)
            if reload.call_count > reloads:
                requests.append(aioclient_mock.call_count)

    assert has_pressure()
    reload.assert_called_once_with(entry.entry_id)
    assert requests == [2], "the list and one measurement request, none for the reload"


async def set_up_before_pressure(
    hass: HomeAssistant, api: MagicMock, freezer: FrozenDateTimeFactory
) -> ClimateCoordinator:
    """Set up a location whose next update gets a list with air pressure added."""
    payload = sensors_payload()
    payload["paramSets"] = [
        [name for name in names if name != "atmosphericPressure"]
        for names in payload["paramSets"]
    ]
    api.async_get_sensors_payload.return_value = payload
    coordinator = await set_up(hass, api, [NEAREST_SENSOR, SECOND_SENSOR])
    assert not coordinator.provides(Field.PRESSURE)
    api.async_get_sensors_payload.return_value = sensors_payload()
    freezer.tick(timedelta(days=1))
    return coordinator


async def test_reload_for_new_values_waits_for_all_measurements(
    hass: HomeAssistant, api: MagicMock, freezer: FrozenDateTimeFactory
) -> None:
    """A failed request is not repeated at once by the reload for a new value."""
    coordinator = await set_up_before_pressure(hass, api, freezer)
    entry = coordinator.config_entry
    api.async_get_measurements.reset_mock()
    api.async_get_measurements.side_effect = respond(
        {**VALUES, SECOND_SENSOR: ApiConnectionError("down")}
    )
    await refresh_after(hass, coordinator, freezer, timedelta())
    assert api.async_get_measurements.await_count == 3
    assert entry.runtime_data is coordinator

    api.async_get_measurements.side_effect = respond(VALUES)
    await refresh_after(hass, coordinator, freezer, timedelta(minutes=15))
    assert api.async_get_measurements.await_count == 6
    assert entry.runtime_data.provides(Field.PRESSURE)


async def test_unloaded_location_is_not_reloaded_for_new_values(
    hass: HomeAssistant, api: MagicMock, freezer: FrozenDateTimeFactory
) -> None:
    """An update that outlives its location does not start it again."""
    coordinator = await set_up_before_pressure(hass, api, freezer)
    entry = coordinator.config_entry
    values = respond(VALUES)
    requested, answered = asyncio.Event(), asyncio.Event()

    async def wait_for_answer(sensor_id: str) -> list[Measurement]:
        requested.set()
        await answered.wait()
        return await values(sensor_id)

    api.async_get_measurements.side_effect = wait_for_answer
    update = hass.async_create_task(coordinator.async_refresh())
    await requested.wait()
    assert await hass.config_entries.async_unload(entry.entry_id)
    answered.set()
    await update
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.NOT_LOADED


@pytest.mark.parametrize("incomplete_list", [without_sensor, without_temperature])
async def test_reload_for_new_values_waits_for_missing_station(
    hass: HomeAssistant,
    api: MagicMock,
    freezer: FrozenDateTimeFactory,
    incomplete_list: Callable[[str], dict[str, Any]],
) -> None:
    """A station the list lacks, or lists without temperature, keeps contributing."""
    coordinator = await set_up_before_pressure(hass, api, freezer)
    entry = coordinator.config_entry
    api.async_get_sensors_payload.return_value = incomplete_list(SECOND_SENSOR)
    await refresh_after(hass, coordinator, freezer, timedelta())
    assert entry.runtime_data is coordinator, "a reload would lose the station"

    api.async_get_sensors_payload.return_value = sensors_payload()
    await refresh_after(hass, coordinator, freezer, timedelta(days=1))
    assert entry.runtime_data.provides(Field.PRESSURE)
    assert len(entry.runtime_data.stations) == 2
