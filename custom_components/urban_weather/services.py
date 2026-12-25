"""Actions of the Urban Weather integration."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, cast

import probatio
from homeassistant.const import ATTR_CONFIG_ENTRY_ID
from homeassistant.core import (
    HomeAssistant,
    ServiceCall,
    ServiceResponse,
    SupportsResponse,
    callback,
)
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import service

from .aggregation import Exclusion
from .const import DOMAIN, Field

if TYPE_CHECKING:
    from .coordinator import (
        ClimateCoordinator,
        SelectedStation,
        UrbanWeatherConfigEntry,
    )

SERVICE_GET_STATIONS = "get_stations"
GET_STATIONS_SCHEMA = probatio.Schema(
    {probatio.Required(ATTR_CONFIG_ENTRY_ID): cv.string}
)


@callback
def async_setup_services(hass: HomeAssistant) -> None:
    """Register the actions."""
    hass.services.async_register(
        DOMAIN,
        SERVICE_GET_STATIONS,
        _async_get_stations,
        schema=GET_STATIONS_SCHEMA,
        supports_response=SupportsResponse.ONLY,
    )


@callback
def _async_get_stations(call: ServiceCall) -> ServiceResponse:
    """Return the selected stations as of the last update, without any request."""
    entry: UrbanWeatherConfigEntry = service.async_get_config_entry(
        call.hass, DOMAIN, call.data[ATTR_CONFIG_ENTRY_ID]
    )
    coordinator = entry.runtime_data
    if not coordinator.last_update_success:
        raise HomeAssistantError(
            translation_domain=DOMAIN, translation_key="no_recent_data"
        )
    stations = [
        _station(coordinator, selected) for selected in coordinator.selected_stations()
    ]
    # Unlisted stations have no distance and come last.
    stations.sort(key=lambda s: (s["distance_km"] is None, s["distance_km"]))
    return cast("ServiceResponse", {"stations": stations})


def _station(
    coordinator: ClimateCoordinator, selected: SelectedStation
) -> dict[str, Any]:
    """Describe a station. Public interface: only add keys, and always set all."""
    station = selected.station
    reading = selected.measurement
    # The value of an outlier is valid; any other rejected reading is not.
    values = (
        reading.values
        if reading and selected.exclusion in (None, Exclusion.OUTLIER)
        else {}
    )
    return {
        "network": selected.network_id,
        "code": selected.code,
        "name": selected.name,
        "distance_km": round(coordinator.distance_to(station) / 1000, 2)
        if station
        else None,
        "local_climate_zone": station.lcz if station else None,
        "used": selected.exclusion is None,
        "reason": selected.exclusion.value if selected.exclusion else None,
        "timestamp": reading.timestamp.isoformat() if reading else None,
        "temperature": values.get(Field.TEMPERATURE),
        "humidity": values.get(Field.HUMIDITY),
    }
