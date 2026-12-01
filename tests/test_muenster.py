"""Tests for the Münster network: WFS, values as text with quality flags, local time."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any
from unittest.mock import patch

import pytest
from homeassistant.config_entries import SOURCE_USER
from homeassistant.const import ATTR_ATTRIBUTION
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers.aiohttp_client import async_get_clientsession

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
from custom_components.urban_weather.provider import ApiSensor
from custom_components.urban_weather.providers import PROVIDERS
from custom_components.urban_weather.providers.geojson import (
    GeoJsonProvider,
    build_stations,
    parse_measurements,
)
from custom_components.urban_weather.providers.muenster import (
    FEED,
    MUENSTER,
    clean_name,
    parse_time,
    parse_value,
    passed_checks,
)
from custom_components.urban_weather.stations import RecommendationReason, recommend

from .common import (
    MUENSTER_HOME,
    MUENSTER_NEAREST,
    MUENSTER_NOW,
    configure,
    location,
    muenster_geojson,
)

if TYPE_CHECKING:
    from collections.abc import Generator

    from freezegun.api import FrozenDateTimeFactory
    from homeassistant.core import HomeAssistant
    from homeassistant.helpers import entity_registry as er
    from pytest_homeassistant.test_util.aiohttp import AiohttpClientMocker

pytestmark = pytest.mark.usefixtures("enable_custom_integrations")

# Taken before the autouse fixture `only_mannheim` removes it for each test.
CREATE_MUENSTER = PROVIDERS[MUENSTER.id]
FAILED_HUMIDITY = "50639"  # 1027 Dyckburgstraße, humidity 6553.5 with flag 10-0
NO_VALUES = "61591"  # FMO


@pytest.fixture
def muenster(
    aioclient_mock: AiohttpClientMocker, freezer: FrozenDateTimeFactory
) -> Generator[AiohttpClientMocker]:
    """Offer Münster (every request answered from the fixture) after the export."""
    freezer.move_to(MUENSTER_NOW)
    aioclient_mock.get(MUENSTER.endpoint, json=muenster_geojson())
    with patch.dict(PROVIDERS, {MUENSTER.id: CREATE_MUENSTER}):
        yield aioclient_mock


@pytest.fixture
async def muenster_provider(
    hass: HomeAssistant,
    muenster: AiohttpClientMocker,  # noqa: ARG001
) -> GeoJsonProvider:
    """Return the Münster provider using the mocked aiohttp session."""
    return GeoJsonProvider(MUENSTER, FEED, async_get_clientsession(hass))


def muenster_features() -> list[dict[str, Any]]:
    """Return the features of the Münster fixture."""
    return muenster_geojson()["features"]


async def test_muenster_requests_the_current_values(
    muenster_provider: GeoJsonProvider, muenster: AiohttpClientMocker
) -> None:
    """Station list and measurements are the same GetFeature as GeoJSON in WGS 84."""
    await muenster_provider.async_get_station_payload()
    measurements = await muenster_provider.async_get_all_measurements(
        [ApiSensor(MUENSTER_NEAREST, "Station", *MUENSTER_HOME, frozenset())]
    )
    [(_, station_url, _, _), (_, measurement_url, _, _)] = muenster.mock_calls
    for url in (station_url, measurement_url):
        assert url.query["REQUEST"] == "GetFeature"
        assert url.query["TYPENAMES"] == "ms:wetterstationen_aktuell"
        assert url.query["OUTPUTFORMAT"] == "application/geo+json"
        assert url.query["SRSNAME"] == "EPSG:4326", "lon, lat"
    assert muenster_provider.requests_per_refresh(7) == 1
    [measurement] = measurements[MUENSTER_NEAREST]
    # 19:10 local time is 18:10 UTC in winter.
    assert measurement.timestamp.isoformat() == "2026-12-01T19:10:00+01:00"
    assert measurement.timestamp.utcoffset() is not None
    assert measurement.values == {Field.TEMPERATURE: 4.9, Field.HUMIDITY: 76.7}


def test_muenster_stations_from_the_file() -> None:
    """Every station with a temperature, named without the network's prefix."""
    stations = {
        station.code: station
        for station in build_stations(muenster_features(), FEED, MUENSTER.fields)
    }
    assert NO_VALUES not in stations, "FMO sends no values"
    assert len(stations) == 9
    nearest = stations[MUENSTER_NEAREST]
    assert nearest.name == "1008 Pferdegasse"
    assert nearest.temperature_sensor is not None
    assert nearest.temperature_sensor.parameters == {Field.TEMPERATURE, Field.HUMIDITY}
    failed = stations[FAILED_HUMIDITY].temperature_sensor
    assert failed is not None
    assert failed.parameters == {Field.TEMPERATURE, Field.HUMIDITY}, (
        "a failed check does not change what the station measures"
    )


def test_muenster_station_stays_listed_while_its_values_fail() -> None:
    """A station whose temperature fails its check is still offered."""
    features = muenster_features()
    first = features[0]
    features[0] = {
        **first,
        "properties": {**first["properties"], "flag_temperature": "10000"},
    }
    code = first["properties"]["device_id"]
    assert code in {s.code for s in build_stations(features, FEED, MUENSTER.fields)}
    [measurement] = parse_measurements(features, FEED, MUENSTER.fields)[code]
    assert Field.TEMPERATURE not in measurement.values, "but its value is not used"


def test_muenster_failed_value_is_left_out() -> None:
    """The humidity with a failed flag is dropped, the temperature is kept."""
    measurements = parse_measurements(muenster_features(), FEED, MUENSTER.fields)
    [measurement] = measurements[FAILED_HUMIDITY]
    assert measurement.values == {Field.TEMPERATURE: -0.1}
    [empty] = measurements[NO_VALUES]
    assert empty.values == {}


@pytest.mark.parametrize(
    ("properties", "expected"),
    [
        ({"temperature": "4.9"}, 4.9),
        ({"temperature": "-0.1"}, -0.1),
        ({"temperature": "4"}, 4.0),
        ({"temperature": " 4.2 "}, 4.2),
        ({"temperature": 4.9}, 4.9),
        ({"temperature": ""}, None),
        ({"temperature": "nan"}, None),
        ({"temperature": "warm"}, None),
        ({"temperature": None}, None),
        ({}, None),
    ],
    ids=[
        "text",
        "negative",
        "integer_text",
        "spaces",
        "json_number",
        "missing",
        "not_finite",
        "not_a_number",
        "null",
        "no_value",
    ],
)
def test_muenster_parse_value(
    properties: dict[str, Any], expected: float | None
) -> None:
    """Values are sent as text."""
    assert parse_value(properties, "temperature") == expected


@pytest.mark.parametrize(
    ("flag", "expected"),
    [
        ("00000", True),
        ("00-0", True),
        ("-----", True),
        (None, True),
        ("10-0", False),
        ("00200", False),
    ],
    ids=["passed", "unchecked_part", "unchecked", "no_flag", "failed", "other_failed"],
)
def test_muenster_passed_checks(flag: str | None, expected: bool) -> None:  # noqa: FBT001
    """A flag with a digit other than 0 marks a failed check."""
    properties = {} if flag is None else {"flag_temperature": flag}
    assert passed_checks(properties, "temperature") is expected


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("2026-12-01 19:10:00", "2026-12-01T18:10:00+00:00"),
        ("2026-07-01 19:10:00", "2026-07-01T17:10:00+00:00"),
        ("2026-12-01T19:10:00+00:00", "2026-12-01T19:10:00+00:00"),
        ("01.12.2026 19:10", None),
        ("", None),
        (None, None),
    ],
    ids=["winter", "summer", "with_offset", "other_format", "empty", "none"],
)
def test_muenster_parse_time(value: Any, expected: str | None) -> None:
    """Times are local time in Münster, with daylight saving time."""
    parsed = parse_time(value)
    assert (
        parsed.astimezone(MUENSTER_NOW.tzinfo).isoformat() if parsed else None
    ) == expected


@pytest.mark.parametrize(
    ("now", "expected"),
    [
        # The clocks go back on 2026-10-25 at 03:00 CEST: 02:30 occurs twice.
        ("2026-10-25T00:45:00+00:00", "2026-10-25T00:30:00+00:00"),
        ("2026-10-25T01:45:00+00:00", "2026-10-25T01:30:00+00:00"),
        ("2026-10-25T05:00:00+00:00", "2026-10-25T01:30:00+00:00"),
    ],
    ids=["first_occurrence", "second_occurrence", "hours_later"],
)
def test_muenster_repeated_local_time(
    freezer: FrozenDateTimeFactory, now: str, expected: str
) -> None:
    """02:30 when the clocks go back is the occurrence that is not ahead."""
    freezer.move_to(now)
    parsed = parse_time("2026-10-25 02:30:00")
    assert parsed is not None
    assert parsed.astimezone(MUENSTER_NOW.tzinfo).isoformat() == expected


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("Stadt Temperatur 1036 Am Sternbusch", "1036 Am Sternbusch"),
        (" Stadt Temperatur FMO ", "FMO"),
        ("Stadt Temperatur", ""),
        ("Domplatz", "Domplatz"),
    ],
    ids=["number_and_place", "spaces", "prefix_only", "without_prefix"],
)
def test_muenster_clean_name(value: str, expected: str) -> None:
    """The prefix every station name starts with is left out."""
    assert clean_name(value) == expected


def test_muenster_budget_fits_four_locations() -> None:
    """Four locations at 10 minutes fit the planned budget and the sent limits."""
    requests = 4 * 60 // 10
    assert MUENSTER.limits.planned_per_hour >= requests
    assert MUENSTER.limits.per_hour >= MUENSTER.limits.planned_per_hour
    assert all(
        count >= requests * window / 3600
        for count, window in MUENSTER.limits.measurements
        if window >= 3600
    ), "the hourly limit lets the planned requests through"


def test_muenster_recommendation_by_distance() -> None:
    """Without siting data, the nearest station within 1 km is used alone."""
    recommendation = recommend(
        build_stations(muenster_features(), FEED, MUENSTER.fields),
        *MUENSTER_HOME,
        Environment.OPEN_BUILT,
        3000,
    )
    assert recommendation.reason is RecommendationReason.NEAREST_CLOSE
    assert [s.code for s in recommendation.stations] == [MUENSTER_NEAREST]
    assert recommendation.wind_station is None


async def test_location_in_muenster(
    hass: HomeAssistant,
    muenster: AiohttpClientMocker,
    api: Any,  # noqa: ARG001
    entity_registry: er.EntityRegistry,
) -> None:
    """Set up a location: nearest station, one request per refresh, its entities."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    result = await configure(hass, result, location(*MUENSTER_HOME))
    result = await configure(hass, result, {CONF_ENVIRONMENT: Environment.OPEN_BUILT})
    result = await configure(hass, result, {"next_step_id": "accept"})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Münster"
    entry = result["result"]
    assert entry.data[CONF_NETWORK] == MUENSTER.id
    assert entry.options[CONF_TEMPERATURE_SENSORS] == [MUENSTER_NEAREST]
    assert entry.options[CONF_WIND_SENSOR] is None, "Münster measures no wind"
    assert entry.options[CONF_SCAN_INTERVAL] == 15, "4 requests per hour"
    await hass.async_block_till_done()
    assert muenster.call_count == 2, "station list and one measurement request"

    states = {
        registry_entry.unique_id.removeprefix(f"{entry.entry_id}_"): hass.states.get(
            registry_entry.entity_id
        )
        for registry_entry in entity_registry.entities.get_entries_for_config_entry_id(
            entry.entry_id
        )
    }
    assert states["temperature"].state == "4.9"
    assert states["humidity"].state == "76.7"
    assert states["temperature"].attributes[ATTR_ATTRIBUTION] == MUENSTER.attribution
