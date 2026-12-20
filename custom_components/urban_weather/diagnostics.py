"""Diagnostics for the Urban Weather integration."""

from __future__ import annotations

from dataclasses import asdict
from typing import TYPE_CHECKING, Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.const import CONF_LATITUDE, CONF_LONGITUDE

from .const import CONF_AREA
from .provider import required

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant

    from .coordinator import UrbanWeatherConfigEntry
    from .stations import Station

# The area centre is within a few kilometres of the location.
TO_REDACT = {CONF_LATITUDE, CONF_LONGITUDE, CONF_AREA}


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant,  # noqa: ARG001
    entry: UrbanWeatherConfigEntry,
) -> dict[str, Any]:
    """Return diagnostics without the configured coordinates."""
    coordinator = entry.runtime_data
    data = coordinator.data
    network = coordinator.hub.provider.network
    extra = coordinator.extra
    return {
        "network": {"id": network.id, "access": network.access},
        "entry": {
            "data": async_redact_data(entry.data, TO_REDACT),
            # The area of added stations is redacted like the location's own.
            "options": async_redact_data(entry.options, TO_REDACT),
        },
        "stations": [_station(station) for station in coordinator.stations],
        "extra_network": {
            "id": extra.hub.provider.network.id,
            "stations": [_station(station) for station in extra.stations],
            "hub": extra.hub.diagnostics(),
        }
        if extra
        else None,
        "wind_station": coordinator.wind_station.code
        if coordinator.wind_station
        else None,
        "estimate": {
            key: value
            for key, value in asdict(data).items()
            if key not in ("used", "dropped", "rejected")
        }
        if data
        else None,
        "readings": [
            {
                "code": reading.code,
                "timestamp": reading.measurement.timestamp,
                "values": dict(reading.measurement.values),
            }
            for reading in (data.used + data.dropped if data else [])
        ],
        "rejected": [
            {
                "code": code,
                "reference": reference,
                "reason": rejected.reason,
                "timestamp": rejected.measurement.timestamp
                if rejected.measurement
                else None,
            }
            for (reference, code), rejected in (data.rejected.items() if data else [])
        ],
        "hub": coordinator.hub.diagnostics(),
    }


def _station(station: Station) -> dict[str, Any]:
    sensor = required(station.temperature_sensor)
    return {
        "code": station.code,
        "name": station.name,
        "district": station.district,
        "lcz": station.lcz,
        "lcz_source": station.lcz_source,
        "zone": station.zone,
        "height_above_ground": station.height_above_ground,
        "temperature_height": station.temperature_height,
        "temperature_sensor": sensor.name,
        "parameters": sorted(sensor.parameters),
    }
