"""The climate networks the integration can read."""

from __future__ import annotations

from typing import TYPE_CHECKING

from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .basel import BASEL
from .basel import DATASET as BASEL_DATASET
from .bern import BERN
from .bern import FEED as BERN_FEED
from .bonn import BONN, BonnProvider
from .bonn import FEED as BONN_FEED
from .buerstadt_lampertheim import BUERSTADT_LAMPERTHEIM, BuerstadtLampertheimProvider
from .dortmund import DATASET as DORTMUND_DATASET
from .dortmund import DORTMUND, DortmundProvider
from .dresden import DRESDEN
from .dresden import FEED as DRESDEN_FEED
from .fmi import FmiProvider
from .geojson import GeoJsonProvider
from .geosphere import GeoSphereProvider
from .helsinki import CITY as HELSINKI_CITY
from .helsinki import HELSINKI
from .innsbruck import INNSBRUCK
from .innsbruck import STATIONS as INNSBRUCK_STATIONS
from .karlsruhe import FEED as KARLSRUHE_FEED
from .karlsruhe import KARLSRUHE
from .madrid import MADRID, MadridProvider
from .mannheim import MANNHEIM, MannheimProvider
from .mannheim.reference import load_reference_data
from .muenster import FEED as MUENSTER_FEED
from .muenster import MUENSTER
from .netatmo import NETATMO, NetatmoProvider
from .netatmo_account import async_get_account
from .opendatasoft import OpendatasoftProvider
from .opensensemap import OPENSENSEMAP, OpenSenseMapProvider
from .st_gallen import DATASET as ST_GALLEN_DATASET
from .st_gallen import ST_GALLEN
from .stuttgart import FEED as STUTTGART_FEED
from .stuttgart import STUTTGART
from .tampere import CITY as TAMPERE_CITY
from .tampere import TAMPERE
from .vienna import STATIONS as VIENNA_STATIONS
from .vienna import VIENNA
from .zurich import FEED as ZURICH_FEED
from .zurich import ZURICH

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable

    from homeassistant.core import HomeAssistant

    from custom_components.urban_weather.provider import Area, Provider


async def _async_create_mannheim(hass: HomeAssistant) -> Provider:
    reference = await hass.async_add_executor_job(load_reference_data)
    return MannheimProvider(MANNHEIM, async_get_clientsession(hass), reference)


async def _async_create_basel(hass: HomeAssistant) -> Provider:
    return OpendatasoftProvider(BASEL, BASEL_DATASET, async_get_clientsession(hass))


async def _async_create_st_gallen(hass: HomeAssistant) -> Provider:
    return OpendatasoftProvider(
        ST_GALLEN, ST_GALLEN_DATASET, async_get_clientsession(hass)
    )


async def _async_create_dortmund(hass: HomeAssistant) -> Provider:
    return DortmundProvider(DORTMUND, DORTMUND_DATASET, async_get_clientsession(hass))


async def _async_create_bern(hass: HomeAssistant) -> Provider:
    return GeoJsonProvider(BERN, BERN_FEED, async_get_clientsession(hass))


async def _async_create_bonn(hass: HomeAssistant) -> Provider:
    return BonnProvider(BONN, BONN_FEED, async_get_clientsession(hass))


async def _async_create_vienna(hass: HomeAssistant) -> Provider:
    return GeoSphereProvider(VIENNA, VIENNA_STATIONS, async_get_clientsession(hass))


async def _async_create_innsbruck(hass: HomeAssistant) -> Provider:
    return GeoSphereProvider(
        INNSBRUCK, INNSBRUCK_STATIONS, async_get_clientsession(hass)
    )


async def _async_create_zurich(hass: HomeAssistant) -> Provider:
    return GeoJsonProvider(ZURICH, ZURICH_FEED, async_get_clientsession(hass))


async def _async_create_karlsruhe(hass: HomeAssistant) -> Provider:
    return GeoJsonProvider(KARLSRUHE, KARLSRUHE_FEED, async_get_clientsession(hass))


async def _async_create_dresden(hass: HomeAssistant) -> Provider:
    return GeoJsonProvider(DRESDEN, DRESDEN_FEED, async_get_clientsession(hass))


async def _async_create_muenster(hass: HomeAssistant) -> Provider:
    return GeoJsonProvider(MUENSTER, MUENSTER_FEED, async_get_clientsession(hass))


async def _async_create_stuttgart(hass: HomeAssistant) -> Provider:
    return GeoJsonProvider(STUTTGART, STUTTGART_FEED, async_get_clientsession(hass))


async def _async_create_madrid(hass: HomeAssistant) -> Provider:
    return MadridProvider(MADRID, async_get_clientsession(hass))


async def _async_create_helsinki(hass: HomeAssistant) -> Provider:
    return FmiProvider(HELSINKI, HELSINKI_CITY, async_get_clientsession(hass))


async def _async_create_tampere(hass: HomeAssistant) -> Provider:
    return FmiProvider(TAMPERE, TAMPERE_CITY, async_get_clientsession(hass))


async def _async_create_buerstadt_lampertheim(hass: HomeAssistant) -> Provider:
    return BuerstadtLampertheimProvider(
        BUERSTADT_LAMPERTHEIM, async_get_clientsession(hass)
    )


# Network id -> provider factory.
PROVIDERS: dict[str, Callable[[HomeAssistant], Awaitable[Provider]]] = {
    MANNHEIM.id: _async_create_mannheim,
    DORTMUND.id: _async_create_dortmund,
    BASEL.id: _async_create_basel,
    ST_GALLEN.id: _async_create_st_gallen,
    BERN.id: _async_create_bern,
    BONN.id: _async_create_bonn,
    VIENNA.id: _async_create_vienna,
    INNSBRUCK.id: _async_create_innsbruck,
    ZURICH.id: _async_create_zurich,
    KARLSRUHE.id: _async_create_karlsruhe,
    DRESDEN.id: _async_create_dresden,
    MUENSTER.id: _async_create_muenster,
    STUTTGART.id: _async_create_stuttgart,
    MADRID.id: _async_create_madrid,
    HELSINKI.id: _async_create_helsinki,
    TAMPERE.id: _async_create_tampere,
    BUERSTADT_LAMPERTHEIM.id: _async_create_buerstadt_lampertheim,
}


async def _async_create_opensensemap(hass: HomeAssistant, area: Area) -> Provider:
    return OpenSenseMapProvider(OPENSENSEMAP, area, async_get_clientsession(hass))


async def _async_create_netatmo(hass: HomeAssistant, area: Area) -> Provider:
    return NetatmoProvider(NETATMO, area, await async_get_account(hass))


# Networks not tied to a city: network id -> provider factory for one area.
AREA_PROVIDERS: dict[str, Callable[[HomeAssistant, Area], Awaitable[Provider]]] = {
    OPENSENSEMAP.id: _async_create_opensensemap,
    NETATMO.id: _async_create_netatmo,
}
# Area networks read with the user's own account: no request is sent before the user
# chooses one, and a city network location cannot add their stations.
ACCOUNT_NETWORKS = frozenset({NETATMO.id})


async def async_create_provider(
    hass: HomeAssistant, network_id: str, area: Area | None = None
) -> Provider:
    """Return the provider of a network or of an area (KeyError for an unknown id)."""
    if area is not None:
        return await AREA_PROVIDERS[network_id](hass, area)
    return await PROVIDERS[network_id](hass)
