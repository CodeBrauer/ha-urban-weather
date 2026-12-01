"""Tests for the FMI provider and the Helsinki network: timeseries rows, map markers."""

from __future__ import annotations

from dataclasses import replace
from typing import TYPE_CHECKING, Any
from unittest.mock import patch

import pytest
from homeassistant.config_entries import SOURCE_USER
from homeassistant.const import ATTR_ATTRIBUTION
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from custom_components.urban_weather.aggregation import latest_valid
from custom_components.urban_weather.const import (
    CONF_ENVIRONMENT,
    CONF_NETWORK,
    CONF_SCAN_INTERVAL,
    CONF_TEMPERATURE_SENSORS,
    CONF_WIND_SENSOR,
    DOMAIN,
    Environment,
    Field,
)
from custom_components.urban_weather.provider import ApiError, ApiSensor
from custom_components.urban_weather.providers import PROVIDERS
from custom_components.urban_weather.providers.fmi import (
    FmiProvider,
    build_stations,
    measured_fields,
    parse_measurements,
)
from custom_components.urban_weather.providers.helsinki import CITY, HELSINKI
from custom_components.urban_weather.stations import RecommendationReason, recommend

from .common import (
    HELSINKI_HOME,
    HELSINKI_NEAREST,
    HELSINKI_NOW,
    configure,
    helsinki_responses,
    location,
)

if TYPE_CHECKING:
    from collections.abc import Generator

    from freezegun.api import FrozenDateTimeFactory
    from homeassistant.core import HomeAssistant
    from homeassistant.helpers import entity_registry as er
    from pytest_homeassistant.test_util.aiohttp import AiohttpClientMocker

pytestmark = pytest.mark.usefixtures("enable_custom_integrations")

# Taken before the autouse fixture `only_mannheim` removes it for each test.
CREATE_HELSINKI = PROVIDERS[HELSINKI.id]
# A network offering the humidity too, for the values in separate rows.
WITH_HUMIDITY = {"temperature": Field.TEMPERATURE, "relativehumidity": Field.HUMIDITY}
KAMPPI_ROW = {"station_id": int(HELSINKI_NEAREST), "temperature": 5.9}


@pytest.fixture
def helsinki(
    aioclient_mock: AiohttpClientMocker, freezer: FrozenDateTimeFactory
) -> Generator[AiohttpClientMocker]:
    """Offer Helsinki (every request answered from the fixture) after the export."""
    freezer.move_to(HELSINKI_NOW)
    responses = helsinki_responses()
    aioclient_mock.get(CITY.markers, json=responses["markers"])
    aioclient_mock.get(HELSINKI.endpoint, json=responses["timeseries"])
    with patch.dict(PROVIDERS, {HELSINKI.id: CREATE_HELSINKI}):
        yield aioclient_mock


@pytest.fixture
async def helsinki_provider(
    hass: HomeAssistant,
    helsinki: AiohttpClientMocker,  # noqa: ARG001
) -> FmiProvider:
    """Return the Helsinki provider using the mocked aiohttp session."""
    return FmiProvider(HELSINKI, CITY, async_get_clientsession(hass))


def helsinki_payload() -> dict[str, Any]:
    """Return the station payload built from the fixture."""
    responses = helsinki_responses()
    return {
        "markers": responses["markers"],
        "measured": measured_fields(responses["timeseries"], HELSINKI.fields),
    }


def helsinki_stations() -> dict[str, Any]:
    """Return the stations of the fixture by code."""
    return {
        s.code: s for s in build_stations(helsinki_payload(), CITY, HELSINKI.fields)
    }


def row(utctime: str, **values: Any) -> dict[str, Any]:
    """Return a timeseries row of Kamppi; values default to NULL."""
    return {
        **KAMPPI_ROW,
        "temperature": "NULL",
        "relativehumidity": "NULL",
        "utctime": utctime,
        **values,
    }


async def test_helsinki_requests_select_stations_and_a_window(
    helsinki_provider: FmiProvider, helsinki: AiohttpClientMocker
) -> None:
    """The station list asks 3 h for all stations, measurements 30 min for the used."""
    payload = await helsinki_provider.async_get_station_payload()
    await helsinki_provider.async_get_all_measurements(
        [ApiSensor(HELSINKI_NEAREST, "Kamppi", *HELSINKI_HOME, frozenset())]
    )
    [(_, markers_url, _, _), (_, station_url, _, _), (_, measurement_url, _, _)] = (
        helsinki.mock_calls
    )
    assert str(markers_url) == CITY.markers
    for url in (station_url, measurement_url):
        assert url.query["producer"] == "tapsi_qc"
        assert url.query["precision"] == "double", "decimals, not whole degrees"
        assert url.query["tz"] == "UTC"
        assert url.query["param"] == "station_id,utctime,TA as temperature"
    assert station_url.query["starttime"] == "-180m"
    assert station_url.query["station_id"] == ",".join(
        sorted(str(m["station_id"]) for m in payload["markers"] if m["station_id"])
    ), "the stations of the producer, not the opendata entry"
    assert measurement_url.query["starttime"] == "-30m"
    assert measurement_url.query["station_id"] == HELSINKI_NEAREST
    assert helsinki_provider.requests_per_refresh(7) == 1


async def test_helsinki_no_request_without_sensors(
    helsinki_provider: FmiProvider, helsinki: AiohttpClientMocker
) -> None:
    """Without used stations there is nothing to request."""
    assert await helsinki_provider.async_get_all_measurements([]) == {}
    assert helsinki.call_count == 0


def test_helsinki_stations_are_markers_that_measured() -> None:
    """Markers of the producer with recent values; silent and opendata ones are out."""
    stations = helsinki_stations()
    assert sorted(stations) == ["9112", "9115", "9119", "9122"], (
        "Töölönlahti and Hietaniemi are silent, Kaisaniemi is another producer"
    )
    nearest = stations["9119"]
    assert (nearest.latitude, nearest.longitude) == (60.1675, 24.9323), "lat, lon"
    assert nearest.temperature_sensor.id == HELSINKI_NEAREST
    assert nearest.temperature_sensor.parameters == frozenset({Field.TEMPERATURE})
    assert nearest.wind_sensor is None
    assert nearest.label == "Kamppi (9119)"


def test_helsinki_station_names_are_finnish() -> None:
    """The Finnish name is used, as some English names have broken umlauts."""
    marker = {
        "producer": "tapsi_qc",
        "station_id": 1402089106,
        "station_code": "9106",
        "coordinates": [24.86, 60.22],
        "name_fi": "Pitäjänmäki",
        "name_en": "Pit�j�nm�ki",
    }
    [station] = build_stations(
        {"markers": [marker], "measured": {"1402089106": ["temperature"]}},
        CITY,
        HELSINKI.fields,
    )
    assert station.name == "Pitäjänmäki"
    [unnamed] = build_stations(
        {
            "markers": [{**marker, "name_fi": " ", "name_en": None}],
            "measured": {"1402089106": ["temperature"]},
        },
        CITY,
        HELSINKI.fields,
    )
    assert unnamed.name is None
    assert unnamed.label == "9106"


@pytest.mark.parametrize(
    "changes",
    [
        {"producer": "opendata"},
        {"station_id": 0},
        {"station_id": "1402089089"},
        {"coordinates": [24.93]},
        {"coordinates": None},
    ],
    ids=["other_producer", "id_zero", "text_id", "short_position", "no_position"],
)
def test_helsinki_unusable_markers_are_skipped(changes: dict[str, Any]) -> None:
    """Markers of other producers, without a numeric id or a position are left out."""
    payload = helsinki_payload()
    kamppi = next(m for m in payload["markers"] if m["station_code"] == "9119")
    stations = build_stations(
        {**payload, "markers": [{**kamppi, **changes}]}, CITY, HELSINKI.fields
    )
    assert stations == []


def test_helsinki_station_without_temperature_is_skipped() -> None:
    """A station that sent only humidity has no temperature sensor and is left out."""
    payload = {
        **helsinki_payload(),
        "measured": {HELSINKI_NEAREST: ["relativehumidity"]},
    }
    assert build_stations(payload, CITY, WITH_HUMIDITY) == []


@pytest.mark.parametrize(
    "payload",
    [{"markers": {}, "measured": {}}, {"markers": []}],
    ids=["markers_not_a_list", "no_measured"],
)
def test_helsinki_unexpected_station_payload(payload: dict[str, Any]) -> None:
    """A stored or fresh payload of another shape is an API error."""
    with pytest.raises(ApiError):
        build_stations(payload, CITY, HELSINKI.fields)


@pytest.mark.parametrize("response", [{"error": "x"}, None], ids=["object", "null"])
async def test_helsinki_unexpected_responses(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, response: Any
) -> None:
    """A station list or timeseries response that is not a list is an API error."""
    aioclient_mock.get(CITY.markers, json=response)
    aioclient_mock.get(HELSINKI.endpoint, json=response)
    provider = FmiProvider(HELSINKI, CITY, async_get_clientsession(hass))
    with pytest.raises(ApiError):
        await provider.async_get_station_payload()
    with pytest.raises(ApiError):
        await provider.async_get_all_measurements(
            [ApiSensor(HELSINKI_NEAREST, "Kamppi", *HELSINKI_HOME, frozenset())]
        )


async def test_helsinki_no_timeseries_request_without_producer_markers(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    """A marker file without stations of the producer needs no timeseries request."""
    aioclient_mock.get(CITY.markers, json=[{"producer": "opendata", "station_id": 0}])
    provider = FmiProvider(HELSINKI, CITY, async_get_clientsession(hass))
    payload = await provider.async_get_station_payload()
    assert payload["measured"] == {}
    assert provider.build_stations(payload) == []
    assert aioclient_mock.call_count == 1


def test_helsinki_measurements_are_the_newest_rows() -> None:
    """The newest row per station, the time read as UTC."""
    measurements = parse_measurements(
        helsinki_responses()["timeseries"], HELSINKI.fields
    )
    assert sorted(measurements) == [
        "1402089087",
        "1402089088",
        "1402089089",
        "1402089099",
    ]
    [nearest] = measurements[HELSINKI_NEAREST]
    assert nearest.timestamp.isoformat() == "2026-12-01T18:07:51+00:00"
    assert nearest.values == {Field.TEMPERATURE: 6.0}
    assert latest_valid([nearest], HELSINKI_NOW, HELSINKI.max_age) is not None


def test_helsinki_values_in_separate_rows_are_combined() -> None:
    """Each value is the newest non-NULL one; the time is that of the newest value."""
    rows = [
        row("2026-12-01 18:00:00", temperature=5.5, relativehumidity=90.0),
        row("2026-12-01 18:05:00", temperature=5.8),
        row("2026-12-01 18:10:00", relativehumidity=88.5),
        row("2026-12-01 18:11:00"),
    ]
    [measurement] = parse_measurements(rows, WITH_HUMIDITY)[HELSINKI_NEAREST]
    assert measurement.values == {Field.TEMPERATURE: 5.8, Field.HUMIDITY: 88.5}
    assert measurement.timestamp.isoformat() == "2026-12-01T18:10:00+00:00", (
        "a row of NULLs does not count as a measurement"
    )
    assert measured_fields(rows, WITH_HUMIDITY) == {
        HELSINKI_NEAREST: ["relativehumidity", "temperature"]
    }


@pytest.mark.parametrize(
    "changes",
    [
        {"temperature": "NULL"},
        {"temperature": None},
        {"temperature": "5.9"},
        {"utctime": "yesterday"},
        {"utctime": None},
        {"station_id": None},
        {"station_id": 0},
    ],
    ids=["null", "none", "text", "bad_time", "no_time", "no_id", "id_zero"],
)
def test_helsinki_unusable_rows_are_skipped(changes: dict[str, Any]) -> None:
    """Rows without a value, a time or a station id are left out."""
    rows = [{**row("2026-12-01 18:00:00", temperature=5.9), **changes}]
    assert parse_measurements(rows, HELSINKI.fields) == {}


def test_helsinki_stale_rows_are_not_used() -> None:
    """A station whose newest value is older than max_age is stale."""
    [measurement] = parse_measurements(
        [row("2026-12-01 17:30:00", temperature=5.9)], HELSINKI.fields
    )[HELSINKI_NEAREST]
    assert latest_valid([measurement], HELSINKI_NOW, HELSINKI.max_age) is None


def test_helsinki_humidity_is_not_offered() -> None:
    """The network's humidity reads implausibly low, so only temperature is mapped."""
    assert HELSINKI.measurements == frozenset({Field.TEMPERATURE})
    network = replace(HELSINKI, fields=WITH_HUMIDITY)
    assert network.measurements == frozenset({Field.TEMPERATURE, Field.HUMIDITY})


def test_helsinki_budget_fits_one_location() -> None:
    """One location at 10 minutes fits the planned budget and the sent limits."""
    requests = 60 // 10
    assert HELSINKI.limits.planned_per_hour >= requests
    assert HELSINKI.limits.per_hour >= HELSINKI.limits.planned_per_hour
    assert all(
        count >= requests * window / 3600
        for count, window in HELSINKI.limits.measurements
        if window >= 3600
    ), "the hourly limit lets the planned requests through"


def test_helsinki_recommendation_by_distance() -> None:
    """Without siting data, the nearest station within 1 km is used alone."""
    recommendation = recommend(
        list(helsinki_stations().values()),
        *HELSINKI_HOME,
        Environment.OPEN_BUILT,
        3000,
    )
    assert recommendation.reason is RecommendationReason.NEAREST_CLOSE
    assert [s.temperature_sensor_id for s in recommendation.stations] == [
        HELSINKI_NEAREST
    ]
    assert recommendation.wind_station is None


async def test_location_in_helsinki(
    hass: HomeAssistant,
    helsinki: AiohttpClientMocker,
    api: Any,  # noqa: ARG001
    entity_registry: er.EntityRegistry,
) -> None:
    """Set up a location: nearest station, one request per refresh, its entities."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    result = await configure(hass, result, location(*HELSINKI_HOME))
    result = await configure(hass, result, {CONF_ENVIRONMENT: Environment.OPEN_BUILT})
    result = await configure(hass, result, {"next_step_id": "accept"})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Helsinki"
    entry = result["result"]
    assert entry.data[CONF_NETWORK] == HELSINKI.id
    assert entry.options[CONF_TEMPERATURE_SENSORS] == [HELSINKI_NEAREST]
    assert entry.options[CONF_WIND_SENSOR] is None, "Helsinki measures no wind"
    assert entry.options[CONF_SCAN_INTERVAL] == 15, "4 requests per hour"
    await hass.async_block_till_done()
    assert helsinki.call_count == 3, "markers, station values, one measurement request"

    states = {
        registry_entry.unique_id.removeprefix(f"{entry.entry_id}_"): hass.states.get(
            registry_entry.entity_id
        )
        for registry_entry in entity_registry.entities.get_entries_for_config_entry_id(
            entry.entry_id
        )
    }
    assert states["temperature"].state == "6.0"
    assert "humidity" not in states
    assert states["temperature"].attributes[ATTR_ATTRIBUTION] == HELSINKI.attribution
