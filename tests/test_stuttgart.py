"""Tests for the Stuttgart network: ArcGIS query, local times as a string."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING, Any
from unittest.mock import patch

import pytest
from homeassistant.config_entries import SOURCE_USER
from homeassistant.const import ATTR_ATTRIBUTION
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.util import dt as dt_util

from custom_components.urban_weather.aggregation import latest_valid
from custom_components.urban_weather.const import (
    CONF_ENVIRONMENT,
    CONF_NETWORK,
    CONF_TEMPERATURE_SENSORS,
    DOMAIN,
    SENSOR_LIST_MAX_AGE,
    STORAGE_KEY,
    Environment,
    Field,
    NetworkAccess,
)
from custom_components.urban_weather.hub import async_get_hub
from custom_components.urban_weather.provider import ApiSensor
from custom_components.urban_weather.providers import PROVIDERS
from custom_components.urban_weather.providers.geojson import (
    GeoJsonProvider,
    build_stations,
    parse_measurements,
)
from custom_components.urban_weather.providers.stuttgart import (
    FEED as STUTTGART_FEED,
)
from custom_components.urban_weather.providers.stuttgart import (
    STUTTGART,
    parse_time,
)
from custom_components.urban_weather.stations import RecommendationReason, recommend

from .common import (
    STUTTGART_HOME,
    STUTTGART_NEAREST,
    STUTTGART_NOW,
    add_home_entry,
    configure,
    location,
    stuttgart_geojson,
)

if TYPE_CHECKING:
    from collections.abc import Generator

    from freezegun.api import FrozenDateTimeFactory
    from homeassistant.core import HomeAssistant
    from homeassistant.helpers import entity_registry as er
    from pytest_homeassistant.test_util.aiohttp import AiohttpClientMocker

pytestmark = pytest.mark.usefixtures("enable_custom_integrations")


# Taken before the autouse fixture `only_mannheim` removes it for each test.
CREATE_STUTTGART = PROVIDERS[STUTTGART.id]
AFU = "AfU"  # the only station besides GSG and FWBC with wind
VAIHINGEN = "VAI"  # sends only null values


@pytest.fixture
def stuttgart(
    aioclient_mock: AiohttpClientMocker, freezer: FrozenDateTimeFactory
) -> Generator[AiohttpClientMocker]:
    """Offer Stuttgart (query answered from the fixture) shortly after the export."""
    freezer.move_to(STUTTGART_NOW)
    aioclient_mock.get(STUTTGART.endpoint, json=stuttgart_geojson())
    with patch.dict(PROVIDERS, {STUTTGART.id: CREATE_STUTTGART}):
        yield aioclient_mock


@pytest.fixture
async def provider(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,  # noqa: ARG001
) -> GeoJsonProvider:
    """Return the Stuttgart provider using the mocked aiohttp session."""
    return GeoJsonProvider(STUTTGART, STUTTGART_FEED, async_get_clientsession(hass))


def features() -> list[dict[str, Any]]:
    """Return the features of the fixture."""
    return stuttgart_geojson()["features"]


def test_network_is_unofficial() -> None:
    """The service states no licence and is not documented."""
    assert STUTTGART.access is NetworkAccess.UNOFFICIAL


async def test_query_reads_all_stations(
    provider: GeoJsonProvider, aioclient_mock: AiohttpClientMocker
) -> None:
    """The request is a GET query of all stations as GeoJSON for the fields read."""
    aioclient_mock.get(STUTTGART.endpoint, json=stuttgart_geojson())
    await provider.async_get_station_payload()
    [(method, url, _, _)] = aioclient_mock.mock_calls
    assert method == "GET", "the service allows edits, the integration only queries"
    assert url.query["where"] == "1=1"
    assert url.query["f"] == "geojson"
    assert set(url.query["outFields"].split(",")) == {
        "Abk",
        "NAME",
        "Zeit",
        *STUTTGART.fields,
    }


async def test_measurements(
    provider: GeoJsonProvider, aioclient_mock: AiohttpClientMocker
) -> None:
    """Local times become UTC; values map, nulls are left out."""
    aioclient_mock.get(STUTTGART.endpoint, json=stuttgart_geojson())
    sensors = [ApiSensor(AFU, "Station", *STUTTGART_HOME, frozenset())]
    measurements = await provider.async_get_all_measurements(sensors)
    assert len(measurements) == len(features())
    [afu] = measurements[AFU]
    assert afu.timestamp.astimezone(UTC).isoformat() == "2026-12-01T18:50:00+00:00", (
        "19:50 CET"
    )
    assert afu.values == {
        Field.TEMPERATURE: 4.7,
        Field.DEW_POINT: 2.0,
        Field.HUMIDITY: 82.7,
        Field.PRESSURE: 996.1,
        Field.PRECIPITATION: 0.0,
        Field.WIND_SPEED: 1.1,
        Field.WIND_GUST: 1.2,
        Field.WIND_DIRECTION: 170.9,
    }
    [schwabenzentrum] = measurements[STUTTGART_NEAREST]
    assert Field.WIND_SPEED not in schwabenzentrum.values, "no wind sensor: null"
    [vaihingen] = measurements[VAIHINGEN]
    assert vaihingen.values == {}, "only null values"
    assert provider.requests_per_refresh(6) == 1


@pytest.mark.parametrize(
    ("amount", "expected"),
    [(0.1, 0.6), (0.3, 1.8), (0, 0.0), (None, None), (-999, None), (30, None)],
    ids=["one_tip", "wet", "dry", "null", "error_value", "implausible"],
)
def test_precipitation_is_an_amount_per_10_minutes(
    amount: float | None, expected: float | None
) -> None:
    """Mm per 10 minutes become mm/h; null and implausible values are left out."""
    feature = features()[0]
    feature["properties"]["Regen"] = amount
    [series] = parse_measurements([feature], STUTTGART_FEED, STUTTGART.fields).values()
    latest = latest_valid(series, series[0].timestamp, STUTTGART.max_age)
    assert latest is not None
    assert latest.values.get(Field.PRECIPITATION) == expected
    assert latest.values[Field.TEMPERATURE] == 5.0, "the other values stay"


def test_stations() -> None:
    """Each station is its own sensor; one without any value is left out."""
    stations = build_stations(features(), STUTTGART_FEED, STUTTGART.fields)
    assert len(stations) == len(features()) - 1
    assert VAIHINGEN not in {s.code for s in stations}
    nearest = next(s for s in stations if s.code == STUTTGART_NEAREST)
    assert (nearest.latitude, nearest.longitude) == pytest.approx(
        (48.77279, 9.17820), abs=1e-5
    ), "lat, lon"
    assert nearest.temperature_sensor.name == "Schwabenzentrum"
    assert nearest.wind_sensor is None
    afu = next(s for s in stations if s.code == AFU)
    assert afu.wind_sensor is not None
    assert {
        s.code
        for s in stations
        if Field.PRECIPITATION in s.temperature_sensor.parameters
    } == {STUTTGART_NEAREST, AFU, "GSG"}, "the other rain values are null"


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("20261201195000", "2026-12-01T18:50:00+00:00"),
        ("20260701120000", "2026-07-01T10:00:00+00:00"),
        ("20261025013000", "2026-10-24T23:30:00+00:00"),
        (20261201195000, "2026-12-01T18:50:00+00:00"),
        (None, None),
        ("", None),
        ("2026-12-01T19:50:00", None),
        ("20261301195000", None),
    ],
    ids=[
        "winter",
        "summer",
        "autumn_night",
        "number",
        "none",
        "empty",
        "iso",
        "month",
    ],
)
def test_parse_time(
    value: Any, expected: str | None, freezer: FrozenDateTimeFactory
) -> None:
    """A local time is converted by Berlin's offset."""
    freezer.move_to(STUTTGART_NOW)
    parsed = parse_time(value)
    assert (parsed.astimezone(UTC).isoformat() if parsed else None) == expected


@pytest.mark.parametrize(
    "now",
    [
        datetime(2026, 10, 25, 0, 45, tzinfo=UTC),
        datetime(2026, 10, 25, 1, 45, tzinfo=UTC),
        datetime(2026, 10, 25, 3, 0, tzinfo=UTC),
    ],
    ids=["first_hour", "second_hour", "after"],
)
def test_parse_time_repeated_hour(
    now: datetime, freezer: FrozenDateTimeFactory
) -> None:
    """02:30 occurs twice when the clocks go back: always read as the earlier one."""
    freezer.move_to(now)
    parsed = parse_time("20261025023000")
    assert parsed is not None
    assert parsed.astimezone(UTC).isoformat() == "2026-10-25T00:30:00+00:00", (
        "the reading does not change as time passes"
    )


def test_network_limits() -> None:
    """Hourly uploads: 2 h max age, at most 24 requests per hour, 12 planned."""
    assert STUTTGART.max_age == timedelta(hours=2)
    assert STUTTGART.limits.per_hour == 24
    assert STUTTGART.limits.planned_per_hour == 12
    assert STUTTGART.limits.planned_per_hour <= STUTTGART.limits.per_hour


def test_feature_without_time_is_skipped() -> None:
    """A station without a readable time gives no measurement."""
    feature = features()[0]
    feature["properties"]["Zeit"] = None
    assert parse_measurements([feature], STUTTGART_FEED, STUTTGART.fields) == {}


def test_recommendation_by_distance() -> None:
    """Without siting data, the nearest station within 1 km is used alone."""
    recommendation = recommend(
        build_stations(features(), STUTTGART_FEED, STUTTGART.fields),
        *STUTTGART_HOME,
        Environment.OPEN_BUILT,
        3000,
    )
    assert recommendation.reason is RecommendationReason.NEAREST_CLOSE
    assert [s.code for s in recommendation.stations] == [STUTTGART_NEAREST]


async def test_location_in_stuttgart(
    hass: HomeAssistant,
    stuttgart: AiohttpClientMocker,
    api: Any,  # noqa: ARG001
    entity_registry: er.EntityRegistry,
) -> None:
    """Set up a location: nearest station, one request per refresh, its entities."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    result = await configure(hass, result, location(*STUTTGART_HOME))
    result = await configure(hass, result, {CONF_ENVIRONMENT: Environment.OPEN_BUILT})
    result = await configure(hass, result, {"next_step_id": "accept"})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Stuttgart"
    entry = result["result"]
    assert entry.data[CONF_NETWORK] == STUTTGART.id
    assert entry.options[CONF_TEMPERATURE_SENSORS] == [STUTTGART_NEAREST]
    await hass.async_block_till_done()
    assert stuttgart.call_count == 2, "station list and one measurement request"

    states = {
        registry_entry.unique_id.removeprefix(f"{entry.entry_id}_"): hass.states.get(
            registry_entry.entity_id
        )
        for registry_entry in entity_registry.entities.get_entries_for_config_entry_id(
            entry.entry_id
        )
    }
    assert states["temperature"].state == "5.0"
    assert states["humidity"].state == "78.3"
    assert states["pressure"].state == "998.0"
    assert float(states["precipitation"].state) == 0
    assert states["temperature"].attributes[ATTR_ATTRIBUTION] == STUTTGART.attribution


async def test_rain_in_stuttgart(
    hass: HomeAssistant,
    stuttgart: AiohttpClientMocker,
    entity_registry: er.EntityRegistry,
) -> None:
    """Rain at a selected station gives the intensity and the rainy condition."""
    payload = stuttgart_geojson()
    feature_values(payload, STUTTGART_NEAREST)["Regen"] = 0.2
    stuttgart.clear_requests()
    stuttgart.get(STUTTGART.endpoint, json=payload)
    entry = add_home_entry(
        hass, network=STUTTGART.id, **{CONF_TEMPERATURE_SENSORS: [STUTTGART_NEAREST]}
    )
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    def state(platform: str, key: str) -> str:
        entity_id = entity_registry.async_get_entity_id(
            platform, DOMAIN, f"{entry.entry_id}_{key}"
        )
        return hass.states.get(entity_id).state

    assert float(state("sensor", "precipitation")) == 1.2
    assert state("weather", "weather") == "rainy"


def feature_values(payload: dict[str, Any], code: str) -> dict[str, Any]:
    """Return the properties of a station of a payload."""
    return next(
        f["properties"] for f in payload["features"] if f["properties"]["Abk"] == code
    )


def test_merge_keeps_values_a_sensor_stopped_reporting(
    provider: GeoJsonProvider, freezer: FrozenDateTimeFactory
) -> None:
    """A null in the fresh list keeps the previous value; stations stay listed."""
    freezer.move_to(STUTTGART_NOW)
    previous = stuttgart_geojson()
    fresh = stuttgart_geojson()
    afu = feature_values(fresh, AFU)
    afu.update({"Windge": None, "Windboe": None, "Windrich": None, "Temperatur": None})
    fresh["features"] = [
        f for f in fresh["features"] if f["properties"]["Abk"] != "GSG"
    ]

    merged = provider.merge_station_payloads(previous, fresh)

    assert feature_values(merged, AFU)["Windge"] == 1.1
    assert feature_values(merged, AFU)["Temperatur"] == 4.7
    assert feature_values(merged, AFU)["Zeit"] == afu["Zeit"], "the fresh time stays"
    assert "GSG" in {f["properties"]["Abk"] for f in merged["features"]}
    stations = {s.code: s for s in provider.build_stations(merged)}
    assert stations[AFU].wind_sensor is not None, "the wind station stays"
    assert "GSG" in stations, "a station missing from the feed stays"


def test_merge_takes_fresh_values_and_new_stations(
    provider: GeoJsonProvider,
) -> None:
    """Values that are reported use the fresh ones; Vaihingen appears with values."""
    previous = stuttgart_geojson()
    fresh = stuttgart_geojson()
    feature_values(fresh, AFU)["Temperatur"] = 6.0
    feature_values(fresh, VAIHINGEN)["Temperatur"] = 3.0

    merged = provider.merge_station_payloads(previous, fresh)

    assert feature_values(merged, AFU)["Temperatur"] == 6.0
    assert VAIHINGEN in {s.code for s in provider.build_stations(merged)}


def silent_wind(day: int) -> dict[str, Any]:
    """Return the list of a day of December: AfU without wind, GSG missing."""
    payload = stuttgart_geojson()
    for feature in payload["features"]:
        feature["properties"]["Zeit"] = f"202612{day:02d}195000"
    feature_values(payload, AFU).update(
        {"Windge": None, "Windboe": None, "Windrich": None}
    )
    payload["features"] = [
        f for f in payload["features"] if f["properties"]["Abk"] != "GSG"
    ]
    return payload


def test_merge_forgets_after_three_days(
    provider: GeoJsonProvider, freezer: FrozenDateTimeFactory
) -> None:
    """Daily refreshes keep a silent sensor and station for 3 days, not longer."""
    stored = stuttgart_geojson()
    for day in (2, 3, 4):
        freezer.move_to(datetime(2026, 12, day, 18, 50, tzinfo=UTC))
        stored = provider.merge_station_payloads(stored, silent_wind(day))
        stations = {s.code: s for s in provider.build_stations(stored)}
        assert stations[AFU].wind_sensor is not None, f"wind kept on day {day}"
        assert "GSG" in stations, f"station kept on day {day}"

    freezer.move_to(datetime(2026, 12, 5, 18, 55, tzinfo=UTC))
    stored = provider.merge_station_payloads(stored, silent_wind(5))

    stations = {s.code: s for s in provider.build_stations(stored)}
    assert stations[AFU].wind_sensor is None, "a sensor silent for over 3 days"
    assert "GSG" not in stations, "a station missing for over 3 days"


def test_merge_forgets_old_values_of_a_missing_station(
    provider: GeoJsonProvider, freezer: FrozenDateTimeFactory
) -> None:
    """A carried value ages on after its station disappears from the feed."""
    freezer.move_to(datetime(2026, 12, 4, 18, 50, tzinfo=UTC))
    stored = provider.merge_station_payloads(stuttgart_geojson(), silent_wind(4))
    fresh = silent_wind(5)
    fresh["features"] = [f for f in fresh["features"] if f["properties"]["Abk"] != AFU]

    freezer.move_to(datetime(2026, 12, 5, 18, 55, tzinfo=UTC))
    stored = provider.merge_station_payloads(stored, fresh)

    stations = {s.code: s for s in provider.build_stations(stored)}
    assert stations[AFU].wind_sensor is None, "its wind was last seen 4 days ago"


def test_merge_without_stored_list_is_the_fresh_one(
    provider: GeoJsonProvider,
) -> None:
    """The first fetch has nothing to merge."""
    fresh = stuttgart_geojson()
    assert provider.merge_station_payloads(None, fresh) == fresh


async def test_station_list_recovers_after_null_refresh(
    hass: HomeAssistant,
    hass_storage: dict[str, Any],  # noqa: ARG001
    stuttgart: AiohttpClientMocker,
    freezer: FrozenDateTimeFactory,
) -> None:
    """The daily refresh keeps the wind station although its sensor sends null."""
    hub = await async_get_hub(hass, STUTTGART.id)
    assert await hub.async_get_stations()
    assert hub.station_for_sensor(AFU).wind_sensor is not None

    fresh = stuttgart_geojson()
    afu = feature_values(fresh, AFU)
    afu.update({"Windge": None, "Windboe": None, "Windrich": None})
    stuttgart.clear_requests()
    stuttgart.get(STUTTGART.endpoint, json=fresh)
    freezer.tick(timedelta(hours=25))

    await hub.async_get_stations()
    assert hub.station_for_sensor(AFU).wind_sensor is not None


@pytest.mark.parametrize("includes_null_station", [False, True])
async def test_empty_station_refresh_keeps_stuttgart_list_stale(
    hass: HomeAssistant,
    hass_storage: dict[str, Any],
    stuttgart: AiohttpClientMocker,
    freezer: FrozenDateTimeFactory,
    *,
    includes_null_station: bool,
) -> None:
    """Retained features cannot renew the list after an empty response."""
    hub = await async_get_hub(hass, STUTTGART.id)
    stations = await hub.async_get_stations()
    key = STORAGE_KEY.format(network=STUTTGART.id)
    stored = hass_storage[key]["data"].copy()

    stuttgart.clear_requests()
    null_features = (
        [f for f in features() if f["properties"]["Abk"] == VAIHINGEN]
        if includes_null_station
        else []
    )
    stuttgart.get(
        STUTTGART.endpoint,
        json={"type": "FeatureCollection", "features": null_features},
    )
    freezer.tick(SENSOR_LIST_MAX_AGE - timedelta(seconds=1))
    assert await hub.async_get_stations() is stations
    assert stuttgart.call_count == 0

    freezer.tick(1)
    max_requests, window = STUTTGART.limits.station_list[0]
    for _ in range(max_requests + 1):
        assert await hub.async_get_stations() == stations
    assert hass_storage[key]["data"] == stored
    assert hub.diagnostics()["stations_fetched_at"] == STUTTGART_NOW
    assert stuttgart.call_count == max_requests

    # A partial response with humidity can still refresh the list and keep sensors.
    fresh = silent_wind(2)
    afu = feature_values(fresh, AFU)
    afu["Temperatur"] = None
    fresh["features"] = [f for f in fresh["features"] if f["properties"]["Abk"] == AFU]
    stuttgart.clear_requests()
    stuttgart.get(STUTTGART.endpoint, json=fresh)
    freezer.tick(window)

    await hub.async_get_stations()
    assert stuttgart.call_count == 1
    assert hass_storage[key]["data"]["fetched_at"] == dt_util.utcnow().isoformat()
    station = hub.station_for_sensor(AFU)
    assert station is not None
    assert station.temperature_sensor is not None
    assert station.wind_sensor is not None
