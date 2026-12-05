"""The Urban Weather integration."""

from __future__ import annotations

from typing import TYPE_CHECKING

from homeassistant.const import Platform
from homeassistant.exceptions import ConfigEntryError, ConfigEntryNotReady
from homeassistant.helpers import issue_registry as ir

from .const import (
    CONF_AREA,
    CONF_NETWORK,
    CONF_TEMPERATURE_SENSORS,
    CONF_WIND_SENSOR,
    DOMAIN,
)
from .coordinator import ClimateCoordinator, UrbanWeatherConfigEntry
from .hub import (
    ClimateHub,
    ExtraNetwork,
    StationListUnavailableError,
    UnknownNetworkError,
    async_get_hub,
)
from .provider import Area
from .selection import ExtraStations

if TYPE_CHECKING:
    from collections.abc import Iterable

    from homeassistant.core import HomeAssistant

    from .stations import Station

PLATFORMS: list[Platform] = [Platform.SENSOR, Platform.WEATHER]


async def _async_ready_hub(
    hass: HomeAssistant, network_id: str, area: Area | None
) -> ClimateHub:
    """Return a hub with its station list loaded."""
    try:
        hub = await async_get_hub(hass, network_id, area)
    except UnknownNetworkError as err:
        raise ConfigEntryError(
            translation_domain=DOMAIN,
            translation_key="unknown_network",
            translation_placeholders={"network": network_id},
        ) from err
    try:
        await hub.async_get_stations()
    except StationListUnavailableError as err:
        raise ConfigEntryNotReady(
            translation_domain=DOMAIN,
            translation_key="station_list_unavailable",
            translation_placeholders={"host": hub.provider.network.host},
        ) from err
    return hub


def _temperature_stations(hub: ClimateHub, sensor_ids: Iterable[str]) -> list[Station]:
    """Return the listed stations of temperature sensors."""
    return [
        station
        for sensor_id in sensor_ids
        if (station := hub.station_for_sensor(sensor_id)) and station.temperature_sensor
    ]


async def async_setup_entry(
    hass: HomeAssistant, entry: UrbanWeatherConfigEntry
) -> bool:
    """Set up a location from a config entry."""
    hub = await _async_ready_hub(
        hass,
        str(entry.data.get(CONF_NETWORK)),
        Area.from_data(entry.data.get(CONF_AREA)),
    )
    stations = _temperature_stations(
        hub, entry.options.get(CONF_TEMPERATURE_SENSORS, [])
    )
    if not stations:
        raise ConfigEntryError(
            translation_domain=DOMAIN, translation_key="no_stations_available"
        )
    wind_sensor_id = entry.options.get(CONF_WIND_SENSOR)
    wind_station = hub.station_for_sensor(wind_sensor_id) if wind_sensor_id else None
    extra = None
    if added := ExtraNetwork.from_options(entry.options):
        extra_hub = await _async_ready_hub(hass, added.network_id, added.area)
        extra = ExtraStations(
            extra_hub, _temperature_stations(extra_hub, added.sensor_ids)
        )

    coordinator = ClimateCoordinator(hass, entry, hub, stations, wind_station, extra)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(
    hass: HomeAssistant, entry: UrbanWeatherConfigEntry
) -> bool:
    """Unload a config entry."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def async_remove_entry(
    hass: HomeAssistant, entry: UrbanWeatherConfigEntry
) -> None:
    """Remove the repair issues of a deleted config entry."""
    registry = ir.async_get(hass)
    for domain, issue in list(registry.issues):
        if domain == DOMAIN and entry.entry_id in issue:
            ir.async_delete_issue(hass, DOMAIN, issue)
