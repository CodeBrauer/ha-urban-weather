"""The Urban Weather integration."""

from __future__ import annotations

from typing import TYPE_CHECKING

import probatio
from homeassistant.const import Platform
from homeassistant.exceptions import ConfigEntryError, ConfigEntryNotReady
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import issue_registry as ir

from .const import (
    CONF_AREA,
    CONF_NETWORK,
    CONF_OPENSENSEMAP,
    CONF_TEMPERATURE_SENSORS,
    CONF_WIND_SENSOR,
    DOMAIN,
)
from .coordinator import (
    ClimateCoordinator,
    UrbanWeatherConfigEntry,
    async_follow_replaced_sensors,
    sync_issues,
)
from .hub import (
    DATA_TURNED_OFF,
    ClimateHub,
    ExtraNetwork,
    StationListUnavailableError,
    UnknownNetworkError,
    async_get_hub,
    network_active,
)
from .provider import Area
from .providers.netatmo import NETATMO
from .providers.netatmo_account import async_update_issues
from .providers.opensensemap import OPENSENSEMAP
from .selection import ExtraStations
from .services import async_setup_services

if TYPE_CHECKING:
    from collections.abc import Iterable

    from homeassistant.core import HomeAssistant
    from homeassistant.helpers.typing import ConfigType

    from .stations import Station

PLATFORMS: list[Platform] = [Platform.SENSOR, Platform.WEATHER]

CONFIG_SCHEMA = probatio.Schema(
    {
        probatio.Optional(DOMAIN): probatio.Schema(
            {probatio.Optional(CONF_OPENSENSEMAP, default=True): cv.boolean}
        )
    },
    extra=probatio.ALLOW_EXTRA,
)


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Read the YAML configuration and register the actions."""
    if not config.get(DOMAIN, {}).get(CONF_OPENSENSEMAP, True):
        hass.data[DATA_TURNED_OFF] = frozenset({OPENSENSEMAP.id})
    async_setup_services(hass)
    return True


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
    network_id = str(entry.data.get(CONF_NETWORK))
    if not network_active(hass, network_id):
        # Their repair flows would need the network; they come back with it.
        _remove_issues(hass, entry)
        raise ConfigEntryError(
            translation_domain=DOMAIN, translation_key="opensensemap_turned_off"
        )
    hub = await _async_ready_hub(
        hass, network_id, Area.from_data(entry.data.get(CONF_AREA))
    )
    await async_follow_replaced_sensors(hass, entry, hub)
    stations = _temperature_stations(
        hub, entry.options.get(CONF_TEMPERATURE_SENSORS, [])
    )
    if not stations:
        # The boxes of an area can be missing for a while only, so try again.
        error = ConfigEntryNotReady if hub.area else ConfigEntryError
        if not hub.area:
            # Without a coordinator, the repair flow is the way to a new selection.
            sync_issues(hass, entry, hub)
        raise error(translation_domain=DOMAIN, translation_key="no_stations_available")
    wind_sensor_id = entry.options.get(CONF_WIND_SENSOR)
    wind_station = hub.station_for_sensor(wind_sensor_id) if wind_sensor_id else None
    extra = None
    added = ExtraNetwork.from_options(entry.options)
    if added and network_active(hass, added.network_id):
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
    _remove_issues(hass, entry)
    if not any(
        other.data.get(CONF_NETWORK) == NETATMO.id
        for other in hass.config_entries.async_entries(DOMAIN)
    ):
        async_update_issues(hass, None)


def _remove_issues(hass: HomeAssistant, entry: UrbanWeatherConfigEntry) -> None:
    registry = ir.async_get(hass)
    for domain, issue in list(registry.issues):
        if domain == DOMAIN and entry.entry_id in issue:
            ir.async_delete_issue(hass, DOMAIN, issue)
