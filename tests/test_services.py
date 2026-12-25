"""Tests for the actions."""

from __future__ import annotations

from datetime import timedelta
from typing import TYPE_CHECKING, Any

import probatio
import pytest
from homeassistant.const import ATTR_CONFIG_ENTRY_ID
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.setup import async_setup_component
from homeassistant.util import dt as dt_util

from custom_components.urban_weather.const import (
    CONF_TEMPERATURE_SENSORS,
    DOMAIN,
    Field,
)
from custom_components.urban_weather.provider import ApiConnectionError
from custom_components.urban_weather.providers.mannheim import MANNHEIM
from custom_components.urban_weather.services import SERVICE_GET_STATIONS

from .common import (
    CATALOG_SENSOR,
    MEASUREMENT_AGE,
    NEAREST_SENSOR,
    SECOND_SENSOR,
    add_home_entry,
    respond,
)

if TYPE_CHECKING:
    from unittest.mock import MagicMock

    from freezegun.api import FrozenDateTimeFactory
    from homeassistant.core import HomeAssistant

pytestmark = pytest.mark.usefixtures("enable_custom_integrations")


async def get_stations(hass: HomeAssistant, entry_id: str) -> list[dict[str, Any]]:
    """Call the action and return the stations of its response."""
    response = await hass.services.async_call(
        DOMAIN,
        SERVICE_GET_STATIONS,
        {ATTR_CONFIG_ENTRY_ID: entry_id},
        blocking=True,
        return_response=True,
    )
    assert list(response) == ["stations"]
    return response["stations"]


async def test_get_stations(
    hass: HomeAssistant, api: MagicMock, freezer: FrozenDateTimeFactory
) -> None:
    """All selected stations, nearest first, with every key set."""
    api.async_get_measurements.side_effect = respond(
        {
            CATALOG_SENSOR: {Field.TEMPERATURE: 120.0, Field.HUMIDITY: 50.0},
            SECOND_SENSOR: {},
            NEAREST_SENSOR: {Field.TEMPERATURE: 12.0, Field.HUMIDITY: 60.0},
        }
    )
    entry = add_home_entry(
        hass,
        **{
            CONF_TEMPERATURE_SENSORS: [
                "unlisted",
                CATALOG_SENSOR,
                SECOND_SENSOR,
                NEAREST_SENSOR,
            ]
        },
    )
    assert await hass.config_entries.async_setup(entry.entry_id)
    measured = entry.runtime_data.data.used[0].measurement.timestamp.isoformat()
    requests = api.async_get_measurements.await_count

    # Even with an expired cache the action only reads the last update.
    freezer.tick(timedelta(hours=1))
    nearest, second, implausible, unlisted = await get_stations(hass, entry.entry_id)
    assert api.async_get_measurements.await_count == requests
    assert api.async_get_sensors_payload.await_count == 1

    assert nearest == {
        "network": MANNHEIM.id,
        "code": "2507LH096",
        "name": "Seckenheim",
        "distance_km": 0.44,
        "local_climate_zone": entry.runtime_data.stations[-1].lcz,
        "used": True,
        "reason": None,
        "timestamp": measured,
        "temperature": 12.0,
        "humidity": 60.0,
    }
    assert nearest["local_climate_zone"] is not None
    assert dt_util.parse_datetime(measured) == (
        dt_util.utcnow() - timedelta(hours=1) - MEASUREMENT_AGE
    )

    assert second["reason"] == "missing"
    assert second["used"] is False
    assert second["distance_km"] == 0.57
    assert second["timestamp"] is None
    assert second["temperature"] is None

    assert implausible["reason"] == "implausible"
    assert type(implausible["reason"]) is str, "templates would show an enum's repr"
    assert implausible["timestamp"] == measured, "says when the station last measured"
    assert implausible["temperature"] is None, "a rejected value is not a value"
    assert implausible["humidity"] is None

    assert unlisted == {
        **dict.fromkeys(nearest),
        "network": MANNHEIM.id,
        "code": "unlisted",
        "name": "unlisted",
        "used": False,
        "reason": "unlisted",
    }


async def test_get_stations_without_recent_data(
    hass: HomeAssistant, api: MagicMock, freezer: FrozenDateTimeFactory
) -> None:
    """After a failed update the action fails like the entities, without a request."""
    api.async_get_measurements.side_effect = respond(
        {CATALOG_SENSOR: {Field.TEMPERATURE: 12.0}}
    )
    entry = add_home_entry(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    api.async_get_measurements.side_effect = ApiConnectionError("HTTP 503")
    freezer.tick(timedelta(hours=2))
    await entry.runtime_data.async_refresh()
    requests = api.async_get_measurements.await_count
    with pytest.raises(HomeAssistantError) as error:
        await get_stations(hass, entry.entry_id)
    assert error.value.translation_key == "no_recent_data"
    assert api.async_get_measurements.await_count == requests


async def test_get_stations_of_an_unavailable_location(
    hass: HomeAssistant,
    api: MagicMock,  # noqa: ARG001
) -> None:
    """The action exists without a loaded location and names the problem."""
    assert await async_setup_component(hass, DOMAIN, {})
    with pytest.raises(ServiceValidationError) as error:
        await get_stations(hass, "unknown")
    assert error.value.translation_key == "service_config_entry_not_found"

    entry = add_home_entry(hass)
    with pytest.raises(ServiceValidationError) as error:
        await get_stations(hass, entry.entry_id)
    assert error.value.translation_key == "service_config_entry_not_loaded"

    with pytest.raises(probatio.Invalid):
        await hass.services.async_call(
            DOMAIN, SERVICE_GET_STATIONS, {}, blocking=True, return_response=True
        )
