"""
Write the stations of all networks for the station map of the docs site.

    PYTHONPATH=. .venv/bin/python scripts/station_map.py docs/assets/stations.json

Loads the station list of every network in PROVIDERS once (one request per network)
with the integration's own provider code and writes the positions and names as JSON,
which docs/assets/station-map.js draws on the page networks/map.md. Run by hand when
a network is added or its stations change noticeably; the map is a preview, not live.
Writes nothing if a network fails, so the file never loses a network.
"""

from __future__ import annotations

import asyncio
import json
import sys
import tempfile
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any
from unittest.mock import patch

import aiohttp
from homeassistant.core import HomeAssistant

from custom_components.urban_weather import providers
from custom_components.urban_weather.const import NetworkAccess
from custom_components.urban_weather.providers import PROVIDERS
from custom_components.urban_weather.providers.common import OPENSTREETMAP

if TYPE_CHECKING:
    from collections.abc import Sequence

    from custom_components.urban_weather.provider import Network
    from custom_components.urban_weather.stations import Station

# About 1 m; enough for a map, keeps the file small.
COORDINATE_DECIMALS = 5
TIMEOUT = aiohttp.ClientTimeout(total=60)


def network_entry(network: Network, stations: Sequence[Station]) -> dict[str, Any]:
    """Return one network of the map file; stations as [latitude, longitude, name]."""
    return {
        "id": network.id,
        "name": network.name,
        "attribution": network.attribution,
        "unofficial": network.access is NetworkAccess.UNOFFICIAL,
        "stations": [
            [
                round(station.latitude, COORDINATE_DECIMALS),
                round(station.longitude, COORDINATE_DECIMALS),
                station.label,
            ]
            for station in sorted(stations, key=lambda station: station.code)
        ],
    }


def map_data(
    networks: Sequence[tuple[Network, Sequence[Station]]], now: datetime
) -> dict[str, Any]:
    """Return the content of the map file."""
    return {
        "updated": now.date().isoformat(),
        # The only tile layer that covers every network (Germany and Switzerland).
        "tiles": {"url": OPENSTREETMAP.url, "attribution": OPENSTREETMAP.attribution},
        "networks": [
            network_entry(network, stations) for network, stations in networks
        ],
    }


async def async_load_all() -> list[tuple[Network, list[Station]]]:
    """Return every network with its current station list."""
    networks = []
    with tempfile.TemporaryDirectory() as config_dir:
        hass = HomeAssistant(config_dir)
        async with aiohttp.ClientSession(timeout=TIMEOUT) as session:
            # Home Assistant's shared session needs its network and zeroconf setup; a
            # plain session is enough outside a running instance.
            with patch.object(
                providers, "async_get_clientsession", return_value=session
            ):
                for create in PROVIDERS.values():
                    provider = await create(hass)
                    payload = await provider.async_get_station_payload()
                    stations = provider.build_stations(payload)
                    print(f"{provider.network.id}: {len(stations)} stations")
                    networks.append((provider.network, stations))
        await hass.async_stop(force=True)
    return networks


def main() -> None:
    """Load all networks and write the map file."""
    if len(sys.argv) != 2:  # noqa: PLR2004
        sys.exit(f"Usage: {sys.argv[0]} <stations.json>")
    networks = asyncio.run(async_load_all())
    Path(sys.argv[1]).write_text(
        json.dumps(map_data(networks, datetime.now(UTC)), ensure_ascii=False) + "\n",
        "utf-8",
    )


if __name__ == "__main__":
    main()
