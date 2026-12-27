"""Tests for setting up, unloading and removing a location."""

from __future__ import annotations

from datetime import timedelta
from typing import TYPE_CHECKING, Any

import pytest
from homeassistant.config_entries import ConfigEntryState
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import issue_registry as ir
from pytest_homeassistant.common import async_fire_time_changed

from custom_components.urban_weather.const import (
    CATCH_UP_MARGIN_S,
    CONF_TEMPERATURE_SENSORS,
    CONF_WIND_SENSOR,
    DOMAIN,
    ISSUE_ENTRY_ID,
    ISSUE_SENSOR_ID,
    Field,
)
from custom_components.urban_weather.coordinator import issue_id
from custom_components.urban_weather.hub import (
    RequestDeferredError,
    async_get_hub,
)
from custom_components.urban_weather.provider import (
    ApiConnectionError,
    ApiRateLimitError,
)
from custom_components.urban_weather.providers.mannheim import MANNHEIM

from .common import (
    NEAREST_SENSOR,
    NEAREST_WIND_SENSOR,
    SECOND_SENSOR,
    add_home_entry,
    notifications,
    respond,
    restart,
    store_sensor_list,
    with_replaced_sensor,
)

if TYPE_CHECKING:
    from unittest.mock import MagicMock

    from freezegun.api import FrozenDateTimeFactory
    from homeassistant.core import HomeAssistant
    from pytest_homeassistant.common import MockConfigEntry

pytestmark = pytest.mark.usefixtures("enable_custom_integrations")

VALUES = {
    NEAREST_SENSOR: {
        Field.TEMPERATURE: 12.0,
        Field.MIN_TEMPERATURE: 11.0,
        Field.MAX_TEMPERATURE: 12.5,
    },
    SECOND_SENSOR: {
        Field.TEMPERATURE: 13.0,
        Field.MIN_TEMPERATURE: 12.0,
        Field.MAX_TEMPERATURE: 13.5,
    },
    NEAREST_WIND_SENSOR: {Field.WIND_SPEED: 3.0, Field.WIND_GUST_DIRECTION: 250.0},
}
OPTIONAL_SENSORS = {
    "min_temperature": "11.5",
    "max_temperature": "13.0",
    "wind_gust_direction": "250.0",
}


@pytest.fixture
def entry(hass: HomeAssistant, api: MagicMock) -> MockConfigEntry:
    """Return a location using two stations and a wind sensor."""
    api.async_get_measurements.side_effect = respond(VALUES)
    return add_home_entry(
        hass,
        **{
            CONF_TEMPERATURE_SENSORS: [NEAREST_SENSOR, SECOND_SENSOR],
            CONF_WIND_SENSOR: NEAREST_WIND_SENSOR,
        },
    )


async def test_setup_and_unload(
    hass: HomeAssistant, entry: MockConfigEntry, entity_registry: er.EntityRegistry
) -> None:
    """Setup fetches all sensors and creates the entities with values."""
    assert await hass.config_entries.async_setup(entry.entry_id)
    assert entry.state is ConfigEntryState.LOADED

    temperature = entity_registry.async_get_entity_id(
        "sensor", DOMAIN, f"{entry.entry_id}_temperature"
    )
    assert hass.states.get(temperature).state == "12.5"
    assert hass.states.get("weather.seckenheim") is not None

    assert await hass.config_entries.async_unload(entry.entry_id)
    assert entry.state is ConfigEntryState.NOT_LOADED


async def test_optional_sensors_disabled_by_default(
    hass: HomeAssistant, entry: MockConfigEntry, entity_registry: er.EntityRegistry
) -> None:
    """Minimum, maximum and gust direction are created, but disabled."""
    assert await hass.config_entries.async_setup(entry.entry_id)
    for key in OPTIONAL_SENSORS:
        entity_id = entity_registry.async_get_entity_id(
            "sensor", DOMAIN, f"{entry.entry_id}_{key}"
        )
        assert entity_id is not None, f"{key} sensor not created"
        registered = entity_registry.async_get(entity_id)
        assert registered.disabled_by is er.RegistryEntryDisabler.INTEGRATION
        assert hass.states.get(entity_id) is None


async def test_optional_sensor_values(
    hass: HomeAssistant, entry: MockConfigEntry, entity_registry: er.EntityRegistry
) -> None:
    """Enabled, they show the median minimum/maximum and the wind station's value."""
    enabled = {
        key: entity_registry.async_get_or_create(
            "sensor", DOMAIN, f"{entry.entry_id}_{key}", config_entry=entry
        ).entity_id
        for key in OPTIONAL_SENSORS
    }
    assert await hass.config_entries.async_setup(entry.entry_id)
    for key, expected in OPTIONAL_SENSORS.items():
        assert hass.states.get(enabled[key]).state == expected, key


async def test_setup_retried_without_station_list(
    hass: HomeAssistant, entry: MockConfigEntry, api: MagicMock
) -> None:
    """No station list (and no stored copy): try again later."""
    api.async_get_sensors_payload.side_effect = ApiConnectionError("timeout")
    await hass.config_entries.async_setup(entry.entry_id)
    assert entry.state is ConfigEntryState.SETUP_RETRY


async def test_setup_waits_for_the_requests_before_a_restart(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    api: MagicMock,
    freezer: FrozenDateTimeFactory,
) -> None:
    """A location starts on its own once Retry-After from before has passed."""
    hub = await async_get_hub(hass, MANNHEIM.id)
    await hub.async_get_stations()
    api.async_get_measurements.side_effect = ApiRateLimitError(600)
    with pytest.raises(RequestDeferredError):
        await hub.async_get_measurements(NEAREST_SENSOR)
    await restart(hass)
    api.async_get_measurements.reset_mock()
    api.async_get_measurements.side_effect = respond(VALUES)

    await hass.config_entries.async_setup(entry.entry_id)
    assert entry.state is ConfigEntryState.SETUP_RETRY
    api.async_get_measurements.assert_not_awaited()

    freezer.tick(600 + CATCH_UP_MARGIN_S + 1)
    async_fire_time_changed(hass)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert entry.state is ConfigEntryState.LOADED
    assert hass.states.get("weather.seckenheim").state != "unavailable"


async def test_setup_fails_when_no_selected_station_exists(
    hass: HomeAssistant, api: MagicMock, issue_registry: ir.IssueRegistry
) -> None:
    """Stations removed from the API need a new selection, retrying won't help."""
    entry = add_home_entry(
        hass,
        **{CONF_TEMPERATURE_SENSORS: ["removed"], CONF_WIND_SENSOR: "removed_wind"},
    )
    await hass.config_entries.async_setup(entry.entry_id)
    assert entry.state is ConfigEntryState.SETUP_ERROR
    api.async_get_measurements.assert_not_awaited()
    for sensor_id in ("removed", "removed_wind"):
        issue = issue_registry.async_get_issue(
            DOMAIN, issue_id(entry.entry_id, "station_removed", sensor_id)
        )
        assert issue is not None, f"no repair issue for {sensor_id}"
        assert issue.is_fixable


@pytest.mark.parametrize(
    "options",
    [
        {CONF_TEMPERATURE_SENSORS: [NEAREST_SENSOR, "removed"]},
        {CONF_TEMPERATURE_SENSORS: [NEAREST_SENSOR], CONF_WIND_SENSOR: "removed"},
    ],
    ids=["temperature", "wind"],
)
async def test_setup_reports_sensor_missing_from_station_list(
    hass: HomeAssistant,
    api: MagicMock,
    issue_registry: ir.IssueRegistry,
    options: dict[str, Any],
) -> None:
    """A selected sensor the station list no longer has raises a fixable issue."""
    api.async_get_measurements.side_effect = respond(VALUES)
    entry = add_home_entry(hass, **options)
    assert await hass.config_entries.async_setup(entry.entry_id)
    assert entry.state is ConfigEntryState.LOADED
    issue = issue_registry.async_get_issue(
        DOMAIN, issue_id(entry.entry_id, "station_removed", "removed")
    )
    assert issue is not None, "removed sensor dropped without a repair issue"
    assert issue.is_fixable


@pytest.mark.parametrize(
    ("selected", "expected"),
    [
        ([SECOND_SENSOR], ["new"]),
        ([SECOND_SENSOR, NEAREST_SENSOR, "new"], ["new", NEAREST_SENSOR]),
    ],
    ids=["replaced", "successor_already_selected"],
)
async def test_setup_follows_a_sensor_replaced_while_stopped(  # noqa: PLR0913, PLR0917
    hass: HomeAssistant,
    hass_storage: dict[str, Any],
    api: MagicMock,
    issue_registry: ir.IssueRegistry,
    selected: list[str],
    expected: list[str],
) -> None:
    """The successor is selected before the first request, without an issue."""
    store_sensor_list(hass_storage, timedelta(days=3))
    api.async_get_sensors_payload.return_value = with_replaced_sensor(
        SECOND_SENSOR, "new"
    )
    api.async_get_measurements.side_effect = respond(
        {**VALUES, "new": VALUES[SECOND_SENSOR]}
    )
    entry = add_home_entry(hass, **{CONF_TEMPERATURE_SENSORS: selected})
    before = dict(entry.options)
    assert await hass.config_entries.async_setup(entry.entry_id)
    assert entry.options == {**before, CONF_TEMPERATURE_SENSORS: expected}
    assert entry.options[CONF_WIND_SENSOR] is None
    requested = [call.args[0] for call in api.async_get_measurements.await_args_list]
    assert requested == expected
    assert not issue_registry.issues
    [message] = notifications(hass)
    assert "2507LH051" in message
    assert entry.title in message

    await restart(hass)
    assert await hass.config_entries.async_reload(entry.entry_id)
    assert len(notifications(hass)) == 1, "a replacement is only reported once"


async def test_setup_deletes_issues_of_deselected_sensors(
    hass: HomeAssistant, api: MagicMock, issue_registry: ir.IssueRegistry
) -> None:
    """After a new selection, issues of sensors no longer selected go away."""
    api.async_get_measurements.side_effect = respond(VALUES)
    entry = add_home_entry(hass, **{CONF_TEMPERATURE_SENSORS: [NEAREST_SENSOR]})
    own = issue_id(entry.entry_id, "station_offline", SECOND_SENSOR)
    other = issue_id("other_entry", "station_offline", SECOND_SENSOR)
    for entry_id, issue in ((entry.entry_id, own), ("other_entry", other)):
        ir.async_create_issue(
            hass,
            DOMAIN,
            issue,
            is_fixable=True,
            data={ISSUE_ENTRY_ID: entry_id, ISSUE_SENSOR_ID: SECOND_SENSOR},
            severity=ir.IssueSeverity.WARNING,
            translation_key="station_offline",
        )
    assert await hass.config_entries.async_setup(entry.entry_id)
    assert issue_registry.async_get_issue(DOMAIN, own) is None, (
        "issue of a deselected sensor must not stay"
    )
    assert issue_registry.async_get_issue(DOMAIN, other) is not None


async def test_setup_retried_without_recent_data(
    hass: HomeAssistant, entry: MockConfigEntry, api: MagicMock
) -> None:
    """The first refresh must deliver values."""
    api.async_get_measurements.side_effect = ApiConnectionError("timeout")
    await hass.config_entries.async_setup(entry.entry_id)
    assert entry.state is ConfigEntryState.SETUP_RETRY


async def test_remove_deletes_repair_issues(
    hass: HomeAssistant, entry: MockConfigEntry, issue_registry: ir.IssueRegistry
) -> None:
    """Repair issues of a removed location go away; others stay."""
    own = issue_id(entry.entry_id, "station_offline", NEAREST_SENSOR)
    other = issue_id("other_entry", "station_offline", NEAREST_SENSOR)
    for issue in (own, other):
        ir.async_create_issue(
            hass,
            DOMAIN,
            issue,
            is_fixable=False,
            severity=ir.IssueSeverity.WARNING,
            translation_key="station_offline",
        )
    await hass.config_entries.async_remove(entry.entry_id)
    assert issue_registry.async_get_issue(DOMAIN, own) is None
    assert issue_registry.async_get_issue(DOMAIN, other) is not None
