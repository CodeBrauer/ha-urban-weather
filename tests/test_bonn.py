"""Tests for the Bonn provider: a CSV export with one row per station."""

from __future__ import annotations

from datetime import timedelta
from typing import TYPE_CHECKING, Any
from unittest.mock import patch

import pytest
from homeassistant.config_entries import SOURCE_USER, ConfigEntryState
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from custom_components.urban_weather.const import (
    CONF_ENVIRONMENT,
    CONF_TEMPERATURE_SENSORS,
    DOMAIN,
    Environment,
    Field,
)
from custom_components.urban_weather.provider import ApiError
from custom_components.urban_weather.providers import PROVIDERS
from custom_components.urban_weather.providers.bonn import BONN, FEED, BonnProvider

from .common import (
    BONN_HOME,
    BONN_NEAREST,
    BONN_NOW,
    add_home_entry,
    bonn_csv,
    configure,
    location,
)

if TYPE_CHECKING:
    from freezegun.api import FrozenDateTimeFactory
    from homeassistant.core import HomeAssistant
    from homeassistant.helpers import entity_registry as er
    from pytest_homeassistant.test_util.aiohttp import AiohttpClientMocker

pytestmark = pytest.mark.usefixtures("enable_custom_integrations")

HEADER = (
    "timestamp,sensor_name,temperature [°C],humidity [%],pressure [hPa],"
    "longitude,latitude"
)
# Taken before the autouse fixture `only_mannheim` removes it for each test.
CREATE_BONN = PROVIDERS[BONN.id]


@pytest.fixture
async def provider(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,  # noqa: ARG001
    freezer: FrozenDateTimeFactory,
) -> BonnProvider:
    """Return the Bonn provider at the time of the export."""
    freezer.move_to(BONN_NOW)
    return BonnProvider(BONN, FEED, async_get_clientsession(hass))


def answer(aioclient_mock: AiohttpClientMocker, text: str) -> None:
    """Answer the next request with this body."""
    aioclient_mock.clear_requests()
    aioclient_mock.get(BONN.endpoint, text=text)


def codes(provider: BonnProvider, payload: dict[str, Any]) -> list[str]:
    """Return the station codes of a payload."""
    return sorted(station.code for station in provider.build_stations(payload))


async def test_one_request_for_stations_and_measurements(
    provider: BonnProvider, aioclient_mock: AiohttpClientMocker
) -> None:
    """One request supplies positions and fresh readings for all stations."""
    answer(aioclient_mock, "\ufeff" + bonn_csv())
    stations = provider.build_stations(await provider.async_get_station_payload())
    assert len(stations) == 2
    measurements = await provider.async_get_all_measurements(
        [s.temperature_sensor for s in stations if s.temperature_sensor]
    )
    assert aioclient_mock.call_count == 2
    assert measurements["BN-SMC30-018"][0].values[Field.PRESSURE] == 983
    assert Field.PRESSURE not in measurements[BONN_NEAREST][0].values


async def test_bad_rows_are_skipped_one_by_one(
    provider: BonnProvider, aioclient_mock: AiohttpClientMocker
) -> None:
    """An unusable row does not cost the other stations; columns may move."""
    rows = [
        (
            "latitude,longitude,sensor_name,timestamp,temperature [°C],humidity [%],"
            "pressure [hPa]"
        ),
        '50.7,7.1," good ",2026-12-19T14:00:00Z,"9.5",80,',
        "50.7,7.1,,2026-12-19T14:00:00Z,9,80,",
        "50.7,7.1,no-time,,9,80,",
        "50.7,7.1,future,2026-12-19T15:00:00Z,9,80,",
        '"50,7",7.1,decimal-comma,2026-12-19T14:00:00Z,9,80,',
        "91,7.1,off-globe,2026-12-19T14:00:00Z,9,80,",
        "50.7",
    ]
    answer(aioclient_mock, "\n".join(rows))
    payload = await provider.async_get_station_payload()
    assert codes(provider, payload) == ["good"]


@pytest.mark.parametrize(
    "body",
    [
        "",
        "<!DOCTYPE html>\n<html><body>Wartung</body></html>",
        "<html>" + "x" * 200_000,
        "<html>\r<body>\rWartung",
        HEADER.replace(",", ";"),
        HEADER.replace(",pressure [hPa]", ""),
        HEADER,
    ],
    ids=["empty", "html", "minified", "bare_cr", "delimiter", "column", "no_rows"],
)
async def test_unusable_body_is_an_api_error(
    provider: BonnProvider, aioclient_mock: AiohttpClientMocker, body: str
) -> None:
    """Anything but the expected CSV ends in ApiError."""
    answer(aioclient_mock, body)
    with pytest.raises(ApiError):
        await provider.async_get_station_payload()


async def test_missing_station_is_kept_for_three_days(
    provider: BonnProvider,
    aioclient_mock: AiohttpClientMocker,
    freezer: FrozenDateTimeFactory,
) -> None:
    """A station left out of the export stays in the stored list for a while."""
    answer(aioclient_mock, bonn_csv())
    stored = await provider.async_get_station_payload()
    only_one = "\n".join(
        line for line in bonn_csv().splitlines() if BONN_NEAREST not in line
    )
    answer(aioclient_mock, only_one)
    fresh = await provider.async_get_station_payload()

    freezer.tick(timedelta(days=2))
    kept = provider.merge_station_payloads(stored, fresh)
    assert codes(provider, kept) == ["BN-SHT35-017", "BN-SMC30-018"]

    freezer.tick(timedelta(days=2))
    dropped = provider.merge_station_payloads(kept, fresh)
    assert codes(provider, dropped) == ["BN-SMC30-018"]


@pytest.mark.parametrize(
    ("age", "expected"),
    [(timedelta(), "9.6"), (timedelta(hours=1), None)],
    ids=["current", "stale"],
)
async def test_location_in_bonn(  # noqa: PLR0913, PLR0917
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    freezer: FrozenDateTimeFactory,
    api: Any,  # noqa: ARG001
    entity_registry: er.EntityRegistry,
    age: timedelta,
    expected: str | None,
) -> None:
    """Set up a location: nearest station, values up to an hour old."""
    freezer.move_to(BONN_NOW + age)
    answer(aioclient_mock, bonn_csv())
    with patch.dict(PROVIDERS, {BONN.id: CREATE_BONN}):
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": SOURCE_USER}
        )
        result = await configure(hass, result, location(*BONN_HOME))
        result = await configure(
            hass, result, {CONF_ENVIRONMENT: Environment.OPEN_BUILT}
        )
        result = await configure(hass, result, {"next_step_id": "accept"})
        assert result["type"] is FlowResultType.CREATE_ENTRY
        await hass.async_block_till_done()
    entry = result["result"]
    assert entry.options[CONF_TEMPERATURE_SENSORS] == [BONN_NEAREST]
    assert aioclient_mock.call_count == 2, "station list and one measurement request"
    if expected is None:
        assert entry.state is ConfigEntryState.SETUP_RETRY, "reading over an hour old"
        return
    states = {
        item.unique_id.removeprefix(f"{entry.entry_id}_"): hass.states.get(
            item.entity_id
        )
        for item in entity_registry.entities.get_entries_for_config_entry_id(
            entry.entry_id
        )
    }
    assert states["temperature"].state == expected


async def test_station_change_reads_the_cached_response(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    freezer: FrozenDateTimeFactory,
    api: Any,  # noqa: ARG001
) -> None:
    """A newly selected station has its values before the next request is allowed."""
    freezer.move_to(BONN_NOW)
    answer(aioclient_mock, bonn_csv())
    entry = add_home_entry(hass, network=BONN.id, temperature_sensors=[BONN_NEAREST])
    with patch.dict(PROVIDERS, {BONN.id: CREATE_BONN}):
        await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
        requests = aioclient_mock.call_count

        freezer.tick(timedelta(minutes=12))
        hass.config_entries.async_update_entry(
            entry,
            options={**entry.options, CONF_TEMPERATURE_SENSORS: ["BN-SMC30-018"]},
        )
        await hass.config_entries.async_reload(entry.entry_id)
        await hass.async_block_till_done()

    assert entry.state is ConfigEntryState.LOADED
    assert aioclient_mock.call_count == requests
