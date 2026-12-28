"""Tests for the GeoJSON provider with the Zürich and Karlsruhe networks."""

from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING, Any
from unittest.mock import patch

import aiohttp
import pytest
from homeassistant.config_entries import SOURCE_USER, ConfigEntryState
from homeassistant.const import ATTR_ATTRIBUTION, CONF_LATITUDE, CONF_LONGITUDE
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.util import dt as dt_util
from pytest_homeassistant.common import MockConfigEntry

from custom_components.urban_weather.aggregation import latest_valid
from custom_components.urban_weather.const import (
    CONF_ENVIRONMENT,
    CONF_NETWORK,
    CONF_SCAN_INTERVAL,
    CONF_TEMPERATURE_SENSORS,
    CONF_WIND_SENSOR,
    DOMAIN,
    STORAGE_KEY,
    STORAGE_VERSION,
    Environment,
    Field,
)
from custom_components.urban_weather.provider import (
    ApiConnectionError,
    ApiError,
    ApiRateLimitError,
    ApiSensor,
)
from custom_components.urban_weather.providers import PROVIDERS, async_create_provider
from custom_components.urban_weather.providers.bern import BERN
from custom_components.urban_weather.providers.bern import FEED as BERN_FEED
from custom_components.urban_weather.providers.common import parse_epoch_ms
from custom_components.urban_weather.providers.dresden import (
    DRESDEN,
)
from custom_components.urban_weather.providers.geojson import (
    GeoJsonProvider,
    build_stations,
    parse_measurements,
)
from custom_components.urban_weather.providers.geosphere import GeoSphereProvider
from custom_components.urban_weather.providers.innsbruck import INNSBRUCK
from custom_components.urban_weather.providers.innsbruck import (
    STATIONS as INNSBRUCK_STATIONS,
)
from custom_components.urban_weather.providers.karlsruhe import (
    FEED as KARLSRUHE_FEED,
)
from custom_components.urban_weather.providers.karlsruhe import KARLSRUHE
from custom_components.urban_weather.providers.vienna import STATIONS as VIENNA_STATIONS
from custom_components.urban_weather.providers.vienna import VIENNA
from custom_components.urban_weather.providers.zurich import FEED, ZURICH
from custom_components.urban_weather.stations import RecommendationReason, recommend

from .common import (
    INNSBRUCK_HOME,
    INNSBRUCK_NOW,
    KARLSRUHE_HOME,
    KARLSRUHE_NEAREST,
    KARLSRUHE_NOW,
    KARLSRUHE_WIND,
    VIENNA_HOME,
    VIENNA_NEAREST,
    VIENNA_NOW,
    ZURICH_HOME,
    ZURICH_NEAREST,
    ZURICH_NOW,
    add_home_entry,
    add_location,
    bern_geojson,
    configure,
    innsbruck_geojson,
    karlsruhe_geojson,
    location,
    vienna_geojson,
    zurich_geojson,
)

if TYPE_CHECKING:
    from collections.abc import Generator

    from freezegun.api import FrozenDateTimeFactory
    from homeassistant.core import HomeAssistant
    from homeassistant.helpers import entity_registry as er
    from pytest_homeassistant.test_util.aiohttp import AiohttpClientMocker

    from custom_components.urban_weather.provider import Network

pytestmark = pytest.mark.usefixtures("enable_custom_integrations")

FIELDS = ZURICH.fields
ALL_FIELDS = frozenset(FIELDS.values())
# bern.json was exported at 2026-12-18 18:46 UTC; its current station.
BERN_HOME = (46.95171, 7.43714)
BERN_NOW = datetime(2026, 12, 18, 18, 46, tzinfo=UTC)
# Taken before the autouse fixture `only_mannheim` removes it for each test.
CREATE_BERN = PROVIDERS[BERN.id]
CREATE_ZURICH = PROVIDERS[ZURICH.id]
CREATE_KARLSRUHE = PROVIDERS[KARLSRUHE.id]
CREATE_DRESDEN = PROVIDERS[DRESDEN.id]
CREATE_VIENNA = PROVIDERS[VIENNA.id]
CREATE_INNSBRUCK = PROVIDERS[INNSBRUCK.id]


@pytest.fixture
def zurich(
    aioclient_mock: AiohttpClientMocker, freezer: FrozenDateTimeFactory
) -> Generator[AiohttpClientMocker]:
    """Offer Zürich (file answered from the fixture) at the time of the export."""
    freezer.move_to(ZURICH_NOW)
    aioclient_mock.get(ZURICH.endpoint, json=zurich_geojson())
    with patch.dict(PROVIDERS, {ZURICH.id: CREATE_ZURICH}):
        yield aioclient_mock


@pytest.fixture
async def provider(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,  # noqa: ARG001
    freezer: FrozenDateTimeFactory,
) -> GeoJsonProvider:
    """Return the Zürich provider using the mocked aiohttp session."""
    freezer.move_to(ZURICH_NOW)
    return GeoJsonProvider(ZURICH, FEED, async_get_clientsession(hass))


def features() -> list[dict[str, Any]]:
    """Return the features of the fixture."""
    return zurich_geojson()["features"]


def feature(**changes: Any) -> dict[str, Any]:
    """Return the nearest feature with changed properties or `geometry`."""
    nearest = features()[0]
    geometry = changes.pop("geometry", nearest["geometry"])
    properties = {**nearest["properties"], **changes}
    return {**nearest, "geometry": geometry, "properties": properties}


def sensor(sensor_id: str) -> ApiSensor:
    """Return a sensor as the hub passes it to the provider."""
    return ApiSensor(sensor_id, "Station", *ZURICH_HOME, ALL_FIELDS)


# Requests


async def test_station_list_is_the_file(
    provider: GeoJsonProvider, aioclient_mock: AiohttpClientMocker
) -> None:
    """The station list is one request of the file; the features are stored."""
    aioclient_mock.get(ZURICH.endpoint, json=zurich_geojson())
    assert await provider.async_get_station_payload() == {"features": features()}
    assert aioclient_mock.call_count == 1


async def test_measurements_are_one_request_of_the_file(
    provider: GeoJsonProvider, aioclient_mock: AiohttpClientMocker
) -> None:
    """All stations in one request, whichever sensors are in use."""
    aioclient_mock.get(ZURICH.endpoint, json=zurich_geojson())
    measurements = await provider.async_get_all_measurements([sensor(ZURICH_NEAREST)])
    assert aioclient_mock.call_count == 1
    assert len(measurements) == len(features())
    [nearest] = measurements[ZURICH_NEAREST]
    assert nearest.timestamp.isoformat() == "2026-11-22T23:37:04+00:00"
    assert nearest.values == {Field.TEMPERATURE: 4.3, Field.HUMIDITY: 91.4}


async def test_future_feature_does_not_hide_a_recent_observation(
    provider: GeoJsonProvider,
    aioclient_mock: AiohttpClientMocker,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Skip a future observation before reducing repeated station IDs."""
    current = feature(timestamp="2026-11-22T23:40:00Z", temperature_c=12.0)
    future = feature(timestamp="2026-11-23T00:40:00Z", temperature_c=45.0)
    aioclient_mock.get(
        ZURICH.endpoint,
        json={"type": "FeatureCollection", "features": [future, future, current]},
    )
    with caplog.at_level(logging.DEBUG):
        payload = await provider.async_get_station_payload()
        measurements = await provider.async_get_all_measurements(
            [sensor(ZURICH_NEAREST)]
        )
    assert caplog.messages.count("zurich skipped 2 future-dated features") == 2
    assert payload == {"features": [current]}
    [reading] = measurements[ZURICH_NEAREST]
    assert reading.timestamp.isoformat() == "2026-11-22T23:40:00+00:00"
    assert reading.values[Field.TEMPERATURE] == 12.0


async def test_no_request_without_sensors(
    provider: GeoJsonProvider, aioclient_mock: AiohttpClientMocker
) -> None:
    """Without sensors in use there is nothing to ask for."""
    assert await provider.async_get_all_measurements([]) == {}
    assert aioclient_mock.call_count == 0


@pytest.mark.parametrize(
    ("response", "error", "message"),
    [
        ({"status": 404}, ApiError, "HTTP 404"),
        ({"status": 500}, ApiError, "HTTP 500"),
        ({"json": {"type": "Error"}}, ApiError, "Unexpected GeoJSON"),
        ({"json": {"type": "FeatureCollection"}}, ApiError, "Unexpected GeoJSON"),
        ({"json": []}, ApiError, "Unexpected GeoJSON"),
        ({"text": "<html>Bad Gateway</html>"}, ApiError, "Invalid JSON"),
        ({"exc": aiohttp.ClientConnectionError()}, ApiConnectionError, "Error"),
        ({"status": 429}, ApiRateLimitError, "Rate limited"),
    ],
    ids=[
        "not_found",
        "server_error",
        "error_object",
        "no_features",
        "list",
        "invalid_json",
        "connection",
        "429",
    ],
)
async def test_request_errors(
    provider: GeoJsonProvider,
    aioclient_mock: AiohttpClientMocker,
    response: dict[str, Any],
    error: type[ApiError],
    message: str,
) -> None:
    """Errors map to the integration's exceptions; a 404 is no missing sensor."""
    aioclient_mock.get(ZURICH.endpoint, **response)
    with pytest.raises(error, match=message) as raised:
        await provider.async_get_all_measurements([sensor(ZURICH_NEAREST)])
    assert type(raised.value) is error, "no more specific error than expected"


# Parsing


def test_one_station_per_feature() -> None:
    """The station is its own sensor; id and name from the properties, no wind."""
    stations = {s.code: s for s in build_stations(features(), FEED, FIELDS)}
    assert sorted(stations) == ["117", "133", "163", "167", "172", "206", "96"]
    nearest = stations[ZURICH_NEAREST]
    assert (nearest.latitude, nearest.longitude) == (47.36565, 8.54193), "lat, lon"
    assert nearest.temperature_sensor.id == ZURICH_NEAREST
    assert nearest.temperature_sensor.name == "Bootsanleger Bürkliplatz"
    assert nearest.temperature_sensor.parameters == ALL_FIELDS
    assert nearest.wind_sensor is None
    assert nearest.label == f"Bootsanleger Bürkliplatz ({ZURICH_NEAREST})"
    assert all(
        s.lcz is None and s.district is None and s.zone is None
        for s in stations.values()
    ), "no siting data"


@pytest.mark.parametrize(
    "change",
    [
        {"location_id": None},
        {"location_id": ""},
        {"geometry": None},
        {"geometry": {"type": "Polygon", "coordinates": [[8.5, 47.3]]}},
        {"geometry": {"type": "Point", "coordinates": ["8.5", "47.3"]}},
        {"geometry": {"type": "Point", "coordinates": [8.5]}},
        {"temperature_c": None, "humidity_relative_percent": None},
    ],
    ids=[
        "no_id",
        "empty_id",
        "no_geometry",
        "not_a_point",
        "string_position",
        "short_position",
        "no_values",
    ],
)
def test_unusable_features_give_no_station(change: dict[str, Any]) -> None:
    """Features without id, Point position or temperature are left out."""
    assert build_stations([feature(**change)], FEED, FIELDS) == []


def test_station_without_a_name_uses_its_id() -> None:
    """The id stands in for a missing name."""
    [station] = build_stations([feature(location_name=None)], FEED, FIELDS)
    assert station.temperature_sensor.name == ZURICH_NEAREST
    assert station.name is None
    assert station.label == ZURICH_NEAREST, "no name, no repeated id"


def test_name_equal_to_the_id_is_no_name() -> None:
    """A name that only repeats the id is not shown twice."""
    [station] = build_stations(
        [feature(location_name=f" {ZURICH_NEAREST} ")], FEED, FIELDS
    )
    assert station.label == ZURICH_NEAREST


def test_newest_feature_wins_on_a_repeated_id() -> None:
    """A repeated id is one station, described and measured by its newest feature."""
    old = feature(
        timestamp="2026-11-22T10:00:00Z", location_name="Old", temperature_c=1
    )
    new = feature(
        timestamp="2026-11-22T11:00:00Z",
        location_name="New",
        temperature_c=2,
        humidity_relative_percent=None,
    )
    for ordered in ([old, new], [new, old]):
        [station] = build_stations(ordered, FEED, FIELDS)
        assert station.temperature_sensor.name == "New"
        assert Field.HUMIDITY not in station.temperature_sensor.parameters, (
            "only the newest feature says what the station measures"
        )
        measurement = parse_measurements(ordered, FEED, FIELDS)[ZURICH_NEAREST][0]
        assert measurement.values[Field.TEMPERATURE] == 2.0, "not the older value"


def test_temperature_in_an_older_feature_keeps_its_time() -> None:
    """A later humidity-only feature does not hide a recent temperature."""
    earlier = feature(timestamp="2026-11-22T10:45:00Z", temperature_c=1.0)
    later = feature(timestamp="2026-11-22T11:00:00Z", temperature_c=None)
    features = [earlier, later]
    [station] = build_stations(features, FEED, FIELDS)
    assert station.temperature_sensor is not None
    rows = parse_measurements(features, FEED, FIELDS)[station.code]
    latest = latest_valid(
        rows, rows[0].timestamp, ZURICH.max_age, needs=Field.TEMPERATURE
    )
    assert latest is not None
    assert latest.timestamp == rows[1].timestamp
    assert latest.values[Field.TEMPERATURE] == 1.0


def test_parse_measurements_skips_missing_values_and_times() -> None:
    """Null values are left out; features without a time give no measurement."""
    collection = [
        feature(location_id=1, timestamp="2026-11-22T11:00:00", temperature_c=5),
        feature(location_id=2, timestamp=None, temperature_c=6.0),
        feature(location_id=3, timestamp="now", temperature_c=7.0),
        feature(
            location_id=4,
            timestamp="2026-11-22T12:00:00+01:00",
            temperature_c=None,
            humidity_relative_percent=None,
        ),
        feature(location_id=5, humidity_relative_percent="wet"),
        feature(location_id=None),
    ]
    measurements = parse_measurements(collection, FEED, FIELDS)
    assert set(measurements) == {"1", "4", "5"}
    [first] = measurements["1"]
    assert first.timestamp == ZURICH_NOW.replace(hour=11, minute=0), "naive time is UTC"
    assert first.values == {Field.TEMPERATURE: 5.0, Field.HUMIDITY: 91.4}
    [offset] = measurements["4"]
    assert offset.timestamp.isoformat() == "2026-11-22T12:00:00+01:00"
    assert offset.values == {}
    assert measurements["5"][0].values == {Field.TEMPERATURE: 4.3}, "text is no value"


def test_recommendation_by_distance() -> None:
    """Without siting data, the nearest station within 1 km is used alone."""
    recommendation = recommend(
        build_stations(features(), FEED, FIELDS),
        *ZURICH_HOME,
        Environment.OPEN_BUILT,
        3000,
    )
    assert recommendation.reason is RecommendationReason.NEAREST_CLOSE
    assert [s.code for s in recommendation.stations] == [ZURICH_NEAREST]
    assert recommendation.wind_station is None


# Integration


async def test_registered_as_network(hass: HomeAssistant) -> None:
    """Zürich is a network of its own with a GeoJSON provider."""
    with patch.dict(PROVIDERS, {ZURICH.id: CREATE_ZURICH}):
        provider = await async_create_provider(hass, ZURICH.id)
    assert isinstance(provider, GeoJsonProvider)
    assert provider.network is ZURICH
    assert provider.requests_per_refresh(7) == 1


async def test_location_in_zurich(
    hass: HomeAssistant,
    zurich: AiohttpClientMocker,
    api: Any,  # noqa: ARG001
    entity_registry: er.EntityRegistry,
) -> None:
    """Set up a location: nearest station, one request per refresh, its entities."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    result = await configure(hass, result, location(*ZURICH_HOME))
    assert result["step_id"] == "environment", "Mannheim is out of range"
    result = await configure(hass, result, {CONF_ENVIRONMENT: Environment.OPEN_BUILT})
    assert "accept" in result["menu_options"]
    result = await configure(hass, result, {"next_step_id": "accept"})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Zürich"
    entry = result["result"]
    assert entry.data[CONF_NETWORK] == ZURICH.id
    assert entry.options[CONF_TEMPERATURE_SENSORS] == [ZURICH_NEAREST]
    assert entry.options[CONF_WIND_SENSOR] is None, "Zürich measures no wind"
    assert entry.options[CONF_SCAN_INTERVAL] == 15
    await hass.async_block_till_done()
    assert zurich.call_count == 2, "station list and one measurement request"

    states = {
        registry_entry.unique_id.removeprefix(f"{entry.entry_id}_"): hass.states.get(
            registry_entry.entity_id
        )
        for registry_entry in entity_registry.entities.get_entries_for_config_entry_id(
            entry.entry_id
        )
    }
    assert states["temperature"].state == "4.3"
    assert states["humidity"].state == "91.4"
    assert states["temperature"].attributes[ATTR_ATTRIBUTION] == ZURICH.attribution
    assert "wind_speed" not in states, "Zürich has no wind"
    assert "pressure" not in states, "Zürich has no pressure"


# Karlsruhe: ArcGIS query with parameters, times in milliseconds since the epoch


@pytest.fixture
def karlsruhe(
    aioclient_mock: AiohttpClientMocker, freezer: FrozenDateTimeFactory
) -> Generator[AiohttpClientMocker]:
    """Offer Karlsruhe (query answered from the fixture) shortly after the export."""
    freezer.move_to(KARLSRUHE_NOW)
    aioclient_mock.get(KARLSRUHE.endpoint, json=karlsruhe_geojson())
    with patch.dict(PROVIDERS, {KARLSRUHE.id: CREATE_KARLSRUHE}):
        yield aioclient_mock


@pytest.fixture
async def karlsruhe_provider(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,  # noqa: ARG001
) -> GeoJsonProvider:
    """Return the Karlsruhe provider using the mocked aiohttp session."""
    return GeoJsonProvider(KARLSRUHE, KARLSRUHE_FEED, async_get_clientsession(hass))


def karlsruhe_features() -> list[dict[str, Any]]:
    """Return the features of the Karlsruhe fixture."""
    return karlsruhe_geojson()["features"]


async def test_karlsruhe_query_selects_temperature_and_wind(
    karlsruhe_provider: GeoJsonProvider, aioclient_mock: AiohttpClientMocker
) -> None:
    """One query selects the air temperature and wind sensors as GeoJSON."""
    aioclient_mock.get(KARLSRUHE.endpoint, json=karlsruhe_geojson())
    await karlsruhe_provider.async_get_station_payload()
    [(_, url, _, _)] = aioclient_mock.mock_calls
    assert url.query["where"] == "beschreibung IN ('Temperatur-Sensor','Wind-Sensor')"
    assert url.query["f"] == "geojson"
    assert set(url.query["outFields"].split(",")) == {
        "device_id",
        "name",
        "measured_at",
        "temp",
        "luftfeuchte",
        "press",
        "sonnenstrahlung",
        "wind_average_kmh",
        "windgust_3s_kmh",
        "windgust_1s_kmh",
        "wind_direction_degree",
    }, "only the properties the integration reads"


async def test_karlsruhe_measurements(
    karlsruhe_provider: GeoJsonProvider, aioclient_mock: AiohttpClientMocker
) -> None:
    """The provider reads UTC timestamps and converts pressure and wind speeds."""
    aioclient_mock.get(KARLSRUHE.endpoint, json=karlsruhe_geojson())
    sensors = [ApiSensor(KARLSRUHE_NEAREST, "Station", *KARLSRUHE_HOME, frozenset())]
    measurements = await karlsruhe_provider.async_get_all_measurements(sensors)
    assert len(measurements) == len(karlsruhe_features())
    [nearest] = measurements[KARLSRUHE_NEAREST]
    assert nearest.timestamp.isoformat() == "2026-12-18T18:38:54.468000+00:00"
    assert nearest.values == {
        Field.TEMPERATURE: 5.7,
        Field.HUMIDITY: 92.6,
        Field.PRESSURE: 989.9,
        Field.IRRADIANCE: 0.0,
    }
    [wind] = measurements["8ef62305-604c-4c8a-a867-ea37deb7d949"]
    assert wind.values == {
        Field.WIND_SPEED: 1.02,
        Field.WIND_GUST: 2.03,
        Field.WIND_GUST_1S: 2.22,
        Field.WIND_DIRECTION: 321.0,
    }
    assert karlsruhe_provider.requests_per_refresh(len(measurements)) == 1


def test_karlsruhe_stations() -> None:
    """Each sensor is a station of its own, named by the label of the city."""
    stations = build_stations(karlsruhe_features(), KARLSRUHE_FEED, KARLSRUHE.fields)
    assert len(stations) == 9
    nearest = next(s for s in stations if s.code == KARLSRUHE_NEAREST)
    assert (nearest.latitude, nearest.longitude) == pytest.approx(
        (49.011285, 8.406802)
    ), "lat, lon"
    assert (
        nearest.temperature_sensor.name
        == "173 - Schlossplatz 3 (Kreuzung Kronenstraße)"
    )
    assert nearest.temperature_sensor.parameters == frozenset(
        {Field.TEMPERATURE, Field.HUMIDITY, Field.PRESSURE, Field.IRRADIANCE}
    )
    assert nearest.wind_sensor is None
    assert nearest.label == (
        f"173 - Schlossplatz 3 (Kreuzung Kronenstraße) ({KARLSRUHE_NEAREST})"
    )
    wind = next(s for s in stations if s.code == KARLSRUHE_WIND)
    assert wind.temperature_sensor is None
    assert wind.wind_sensor.parameters == frozenset(
        {Field.WIND_SPEED, Field.WIND_GUST, Field.WIND_GUST_1S, Field.WIND_DIRECTION}
    )


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (1795450748012, "2026-11-23T16:19:08.012000+00:00"),
        (0, "1970-01-01T00:00:00+00:00"),
        (1795450748012.0, "2026-11-23T16:19:08.012000+00:00"),
        (None, None),
        ("1795450748012", None),
        (True, None),
        (float("nan"), None),
        (10**30, None),
    ],
    ids=["ms", "epoch", "float", "none", "text", "bool", "nan", "out_of_range"],
)
def test_parse_epoch_ms(value: Any, expected: str | None) -> None:
    """A number is a time in milliseconds; anything else gives no time."""
    parsed = parse_epoch_ms(value)
    assert (parsed.isoformat() if parsed else None) == expected


def test_karlsruhe_iso_time_is_no_time() -> None:
    """A feed with epoch times gives no measurement for a text time."""
    feature = karlsruhe_features()[0]
    feature["properties"]["measured_at"] = "2026-11-23T16:19:08Z"
    assert parse_measurements([feature], KARLSRUHE_FEED, KARLSRUHE.fields) == {}


def test_karlsruhe_recommendation_by_distance() -> None:
    """Without siting data, the nearest station within 1 km is used alone."""
    recommendation = recommend(
        build_stations(karlsruhe_features(), KARLSRUHE_FEED, KARLSRUHE.fields),
        *KARLSRUHE_HOME,
        Environment.OPEN_BUILT,
        3000,
    )
    assert recommendation.reason is RecommendationReason.NEAREST_CLOSE
    assert [s.code for s in recommendation.stations] == [KARLSRUHE_NEAREST]
    assert recommendation.wind_station.code == KARLSRUHE_WIND


async def test_location_in_karlsruhe(
    hass: HomeAssistant,
    karlsruhe: AiohttpClientMocker,
    api: Any,  # noqa: ARG001
    entity_registry: er.EntityRegistry,
) -> None:
    """Set up a location: nearest station, one request per refresh, its entities."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    result = await configure(hass, result, location(*KARLSRUHE_HOME))
    result = await configure(hass, result, {CONF_ENVIRONMENT: Environment.OPEN_BUILT})
    result = await configure(hass, result, {"next_step_id": "accept"})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Karlsruhe"
    entry = result["result"]
    assert entry.data[CONF_NETWORK] == KARLSRUHE.id
    assert entry.options[CONF_TEMPERATURE_SENSORS] == [KARLSRUHE_NEAREST]
    assert entry.options[CONF_WIND_SENSOR] == KARLSRUHE_WIND
    await hass.async_block_till_done()
    assert karlsruhe.call_count == 2, "station list and one measurement request"

    states = {
        registry_entry.unique_id.removeprefix(f"{entry.entry_id}_"): hass.states.get(
            registry_entry.entity_id
        )
        for registry_entry in entity_registry.entities.get_entries_for_config_entry_id(
            entry.entry_id
        )
    }
    assert states["temperature"].state == "5.7"
    assert states["humidity"].state == "92.6"
    assert states["temperature"].attributes[ATTR_ATTRIBUTION] == KARLSRUHE.attribution
    assert states["pressure"].state == "989.9"
    assert states["irradiance"].state == "0.0"
    assert states["wind_speed"].state == "1.44", "0.4 m/s shown in km/h"
    assert states["wind_direction"].state == "73.0"
    assert states["apparent_temperature"].state != "unknown"


def karlsruhe_list_of_1_0(hass_storage: dict[str, Any]) -> None:
    """Store an hour-old Karlsruhe list as version 1.0.2 saved it."""
    old = karlsruhe_geojson()
    old["features"] = [
        feature
        for feature in old["features"]
        if feature["properties"]["device_id"] != KARLSRUHE_WIND
    ]
    for feature in old["features"]:
        properties = feature["properties"]
        for name in list(properties):
            if name in {"press", "sonnenstrahlung"} or name.startswith("wind"):
                del properties[name]
    key = STORAGE_KEY.format(network=KARLSRUHE.id)
    hass_storage[key] = {
        "version": STORAGE_VERSION,
        "minor_version": 1,
        "key": key,
        "data": {
            "fetched_at": (dt_util.utcnow() - timedelta(hours=1)).isoformat(),
            "payload": old,
        },
    }


def add_karlsruhe_entry(hass: HomeAssistant) -> MockConfigEntry:
    """Add a location at KARLSRUHE_HOME with its nearest station."""
    entry = add_home_entry(
        hass, network=KARLSRUHE.id, temperature_sensors=[KARLSRUHE_NEAREST]
    )
    latitude, longitude = KARLSRUHE_HOME
    hass.config_entries.async_update_entry(
        entry,
        data={**entry.data, CONF_LATITUDE: latitude, CONF_LONGITUDE: longitude},
    )
    return entry


async def test_karlsruhe_update_adds_the_new_values(
    hass: HomeAssistant,
    hass_storage: dict[str, Any],
    karlsruhe: AiohttpClientMocker,  # noqa: ARG001
    entity_registry: er.EntityRegistry,
) -> None:
    """Right after an update the location has the entities of the new fields."""
    karlsruhe_list_of_1_0(hass_storage)
    entry = add_karlsruhe_entry(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    for key in ("pressure", "irradiance"):
        assert entity_registry.async_get_entity_id(
            "sensor", DOMAIN, f"{entry.entry_id}_{key}"
        ), key


async def test_karlsruhe_daytime_weather_condition(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    api: Any,  # noqa: ARG001
    freezer: FrozenDateTimeFactory,
    entity_registry: er.EntityRegistry,
) -> None:
    """Selecting three temperature sensors lets irradiance drive the condition."""
    freezer.move_to(KARLSRUHE_NOW.replace(hour=12))
    payload = karlsruhe_geojson()
    selected = []
    for feature in payload["features"]:
        properties = feature["properties"]
        properties["measured_at"] -= 6 * 60 * 60 * 1000
        if properties["temp"] is not None and len(selected) < 3:
            properties["sonnenstrahlung"] = 182
            selected.append(properties["device_id"])
    aioclient_mock.get(KARLSRUHE.endpoint, json=payload)
    with patch.dict(PROVIDERS, {KARLSRUHE.id: CREATE_KARLSRUHE}):
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": SOURCE_USER}
        )
        result = await configure(hass, result, location(*KARLSRUHE_HOME))
        result = await configure(
            hass, result, {CONF_ENVIRONMENT: Environment.OPEN_BUILT}
        )
        result = await configure(hass, result, {"next_step_id": "list"})
        result = await configure(
            hass,
            result,
            {CONF_TEMPERATURE_SENSORS: selected, CONF_WIND_SENSOR: KARLSRUHE_WIND},
        )
        assert result["type"] is FlowResultType.CREATE_ENTRY
        await hass.async_block_till_done()

    entry = result["result"]
    weather = entity_registry.async_get_entity_id(
        "weather", DOMAIN, f"{entry.entry_id}_weather"
    )
    assert hass.states.get(weather).state == "sunny"


def test_bern_uses_only_current_plausible_values() -> None:
    """Outdated and implausible observations supply no values."""
    features = bern_geojson()["features"]
    station_id = features[0]["properties"]["stationId"]
    [station] = build_stations(features, BERN_FEED, BERN.fields)
    assert station.code == station_id, "the outdated station is not offered"
    assert (station.latitude, station.longitude) == (46.95171, 7.43714)

    measurements = parse_measurements(features, BERN_FEED, BERN.fields)
    [current] = measurements[station_id]
    assert current.timestamp == datetime(2026, 12, 18, 18, 43, 30, tzinfo=UTC)
    assert current.values == {
        Field.TEMPERATURE: 3.917754,
        Field.HUMIDITY: 94.700005,
    }
    [outdated] = measurements[features[1]["properties"]["stationId"]]
    assert not outdated.values


@pytest.mark.parametrize("quality", [False, None])
def test_bern_keeps_a_temporarily_implausible_station(*, quality: bool | None) -> None:
    """A failed plausibility check drops the values, not the station."""
    features = bern_geojson()["features"]
    properties = features[0]["properties"]
    properties["measurementsPlausible"] = quality
    [station] = build_stations(features, BERN_FEED, BERN.fields)
    assert station.code == properties["stationId"]
    [measurement] = parse_measurements(features, BERN_FEED, BERN.fields)[station.code]
    assert not measurement.values


# Vienna


@pytest.fixture
def vienna(
    aioclient_mock: AiohttpClientMocker, freezer: FrozenDateTimeFactory
) -> Generator[AiohttpClientMocker]:
    """Offer Vienna (every request answered from the fixture) after the export."""
    freezer.move_to(VIENNA_NOW)
    aioclient_mock.get(VIENNA.endpoint, json=vienna_geojson())
    with patch.dict(PROVIDERS, {VIENNA.id: CREATE_VIENNA}):
        yield aioclient_mock


@pytest.fixture
async def vienna_provider(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,  # noqa: ARG001
    freezer: FrozenDateTimeFactory,
) -> GeoSphereProvider:
    """Return the Vienna provider using the mocked aiohttp session."""
    freezer.move_to(VIENNA_NOW)
    return GeoSphereProvider(VIENNA, VIENNA_STATIONS, async_get_clientsession(hass))


async def test_two_locations_in_bern_at_15_minutes(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    api: Any,  # noqa: ARG001
    freezer: FrozenDateTimeFactory,
) -> None:
    """A second location gets the default interval: both plan one request."""
    freezer.move_to(BERN_NOW)
    aioclient_mock.get(BERN.endpoint, json=bern_geojson())
    add_location(hass, 1, 15, network=BERN.id)
    with patch.dict(PROVIDERS, {BERN.id: CREATE_BERN}):
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": SOURCE_USER}
        )
        result = await configure(hass, result, location(*BERN_HOME))
        result = await configure(
            hass, result, {CONF_ENVIRONMENT: Environment.OPEN_BUILT}
        )
        assert result["description_placeholders"]["request_count"] == "4/4"
        result = await configure(hass, result, {"next_step_id": "accept"})
        await hass.async_block_till_done()
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["options"][CONF_SCAN_INTERVAL] == 15


async def test_vienna_bulk_station_and_measurement_feed(
    vienna_provider: GeoSphereProvider, aioclient_mock: AiohttpClientMocker
) -> None:
    """One request supplies positions and fresh readings for all stations."""
    payload = vienna_geojson()
    payload["features"][0]["properties"]["parameters"]["RR"]["data"] = [0.2]
    payload["features"][1]["properties"]["parameters"]["RF"] = {"data": [None]}
    aioclient_mock.get(VIENNA.endpoint, json=payload)
    stations = vienna_provider.build_stations(
        await vienna_provider.async_get_station_payload()
    )
    assert len(stations) == 2
    assert aioclient_mock.call_count == 1
    measurements = await vienna_provider.async_get_all_measurements(
        [
            station.temperature_sensor
            for station in stations
            if station.temperature_sensor
        ]
    )
    assert aioclient_mock.call_count == 2
    assert vienna_provider.requests_per_refresh(7) == 1
    reading = measurements[VIENNA_NEAREST]
    assert reading[0].values[Field.PRECIPITATION] == pytest.approx(1.2)
    assert reading[0].values[Field.WIND_SPEED] == 7.1
    assert Field.HUMIDITY not in measurements["11035"][0].values


@pytest.mark.parametrize(
    ("age", "used"),
    [(timedelta(minutes=52), True), (timedelta(minutes=61), False)],
    ids=["late", "too_old"],
)
async def test_geosphere_station_delivering_late(
    vienna_provider: GeoSphereProvider,
    aioclient_mock: AiohttpClientMocker,
    age: timedelta,
    used: bool,  # noqa: FBT001
) -> None:
    """A station behind the others keeps its last value for an hour."""
    payload = vienna_geojson()
    payload["timestamps"].insert(0, (VIENNA_NOW - age).isoformat())
    late, *others = payload["features"]
    for parameter in late["properties"]["parameters"].values():
        parameter["data"].append(None)
    for feature in others:
        for parameter in feature["properties"]["parameters"].values():
            parameter["data"].insert(0, None)
    aioclient_mock.get(VIENNA.endpoint, json=payload)
    measurements = await vienna_provider.async_get_all_measurements(
        [ApiSensor(VIENNA_NEAREST, "Station", *VIENNA_HOME, frozenset())]
    )
    latest = latest_valid(
        measurements[VIENNA_NEAREST],
        VIENNA_NOW,
        VIENNA.max_age,
        needs=Field.TEMPERATURE,
    )
    assert (latest is not None) is used


async def test_vienna_timestamps_and_arrays(
    vienna_provider: GeoSphereProvider, aioclient_mock: AiohttpClientMocker
) -> None:
    """Values are aligned with their time; short arrays and the future are skipped."""
    payload = vienna_geojson()
    payload["timestamps"] = [
        "2026-12-18T18:30+00:00",
        "2026-12-18T18:40+00:00",
        "2026-12-18T19:00+00:00",
    ]
    parameters = payload["features"][0]["properties"]["parameters"]
    parameters["TL"]["data"] = [11.0, 11.4, 12.0]
    parameters["RF"]["data"] = [68.0]
    aioclient_mock.get(VIENNA.endpoint, json=payload)
    measurements = await vienna_provider.async_get_all_measurements(
        [ApiSensor(VIENNA_NEAREST, "Station", *VIENNA_HOME, frozenset())]
    )
    newest, older = measurements[VIENNA_NEAREST]
    assert newest.timestamp.isoformat() == "2026-12-18T18:40:00+00:00"
    assert newest.values[Field.TEMPERATURE] == 11.4
    assert Field.HUMIDITY not in newest.values, "the array ends before this time"
    assert older.values[Field.HUMIDITY] == 68.0


@pytest.mark.parametrize(
    "payload",
    [
        [],
        {"type": "Feature"},
        {"type": "FeatureCollection", "features": []},
        {"type": "FeatureCollection", "timestamps": [], "features": {}},
        {"type": "FeatureCollection", "timestamps": [], "features": [None, {}]},
    ],
)
async def test_vienna_malformed_response(
    vienna_provider: GeoSphereProvider,
    aioclient_mock: AiohttpClientMocker,
    payload: Any,
) -> None:
    """An unusable response is an ApiError, not an empty station list."""
    aioclient_mock.get(VIENNA.endpoint, json=payload)
    with pytest.raises(ApiError):
        await vienna_provider.async_get_station_payload()


async def test_vienna_station_stays_listed_while_it_reports_nothing(
    vienna_provider: GeoSphereProvider, aioclient_mock: AiohttpClientMocker
) -> None:
    """One empty report at the daily refresh does not remove a station."""
    aioclient_mock.get(VIENNA.endpoint, json=vienna_geojson())
    stored = await vienna_provider.async_get_station_payload()

    silent = vienna_geojson()
    for parameter in silent["features"][1]["properties"]["parameters"].values():
        parameter["data"] = [None]
    aioclient_mock.clear_requests()
    aioclient_mock.get(VIENNA.endpoint, json=silent)
    merged = vienna_provider.merge_station_payloads(
        stored, await vienna_provider.async_get_station_payload()
    )
    stations = {s.code: s for s in vienna_provider.build_stations(merged)}
    assert "11035" in stations
    assert stations["11035"].temperature_sensor, "it keeps its temperature"


def test_vienna_budget_fits_one_location() -> None:
    """One location at 10 minutes fits the planned budget, below GeoSphere's limit."""
    assert VIENNA.limits.planned_per_hour >= 60 // 10
    assert VIENNA.limits.per_hour <= 240


async def test_location_in_vienna_recovers_from_a_failed_station_list(
    hass: HomeAssistant,
    vienna: AiohttpClientMocker,
    api: Any,  # noqa: ARG001
    freezer: FrozenDateTimeFactory,
) -> None:
    """A station list request that failed is sent again a little later."""
    entry = add_home_entry(
        hass, network=VIENNA.id, temperature_sensors=[VIENNA_NEAREST]
    )
    vienna.clear_requests()
    vienna.get(VIENNA.endpoint, exc=aiohttp.ClientError())
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.SETUP_RETRY

    freezer.tick(timedelta(minutes=15))
    vienna.clear_requests()
    vienna.get(VIENNA.endpoint, json=vienna_geojson())
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.LOADED


async def test_second_location_in_vienna_reads_the_cached_response(
    hass: HomeAssistant,
    vienna: AiohttpClientMocker,
    api: Any,  # noqa: ARG001
    freezer: FrozenDateTimeFactory,
) -> None:
    """A station no location used yet needs no request of its own."""
    first = add_home_entry(
        hass, network=VIENNA.id, temperature_sensors=[VIENNA_NEAREST]
    )
    await hass.config_entries.async_setup(first.entry_id)
    await hass.async_block_till_done()
    requests = vienna.call_count

    freezer.tick(timedelta(minutes=2))
    second = MockConfigEntry(
        domain=DOMAIN,
        unique_id="second",
        data=first.data,
        options={**first.options, CONF_TEMPERATURE_SENSORS: ["11035"]},
    )
    second.add_to_hass(hass)
    await hass.config_entries.async_setup(second.entry_id)
    await hass.async_block_till_done()

    assert second.state is ConfigEntryState.LOADED
    assert vienna.call_count == requests


async def test_location_in_vienna(
    hass: HomeAssistant,
    vienna: AiohttpClientMocker,
    api: Any,  # noqa: ARG001
    entity_registry: er.EntityRegistry,
) -> None:
    """Set up a location: nearest station, one request per refresh, its entities."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    result = await configure(hass, result, location(*VIENNA_HOME))
    result = await configure(hass, result, {CONF_ENVIRONMENT: Environment.OPEN_BUILT})
    result = await configure(hass, result, {"next_step_id": "accept"})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Wien"
    entry = result["result"]
    assert entry.data[CONF_NETWORK] == VIENNA.id
    assert entry.options[CONF_TEMPERATURE_SENSORS] == [VIENNA_NEAREST]
    await hass.async_block_till_done()
    assert vienna.call_count == 2, "station list and one measurement request"

    states = {
        registry_entry.unique_id.removeprefix(f"{entry.entry_id}_"): hass.states.get(
            registry_entry.entity_id
        )
        for registry_entry in entity_registry.entities.get_entries_for_config_entry_id(
            entry.entry_id
        )
    }
    assert states["temperature"].state == "11.4"
    assert states["pressure"].state == "985.4"
    assert states["temperature"].attributes[ATTR_ATTRIBUTION] == VIENNA.attribution


# Innsbruck


@pytest.fixture
def innsbruck(
    aioclient_mock: AiohttpClientMocker, freezer: FrozenDateTimeFactory
) -> Generator[AiohttpClientMocker]:
    """Offer Innsbruck (every request answered from the fixture) after the export."""
    freezer.move_to(INNSBRUCK_NOW)
    aioclient_mock.get(INNSBRUCK.endpoint, json=innsbruck_geojson())
    with patch.dict(PROVIDERS, {INNSBRUCK.id: CREATE_INNSBRUCK}):
        yield aioclient_mock


@pytest.mark.parametrize(
    ("network", "stations"),
    [(VIENNA, VIENNA_STATIONS), (INNSBRUCK, INNSBRUCK_STATIONS)],
    ids=["vienna", "innsbruck"],
)
async def test_geosphere_city_requests_its_own_stations(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    freezer: FrozenDateTimeFactory,
    network: Network,
    stations: dict[str, str],
) -> None:
    """Each city asks only for its stations and ignores others in the response."""
    freezer.move_to(INNSBRUCK_NOW)
    payload = innsbruck_geojson()
    payload["features"] += vienna_geojson()["features"]
    aioclient_mock.get(network.endpoint, json=payload)
    provider = GeoSphereProvider(network, stations, async_get_clientsession(hass))
    built = provider.build_stations(await provider.async_get_station_payload())
    [(_, url, _, _)] = aioclient_mock.mock_calls
    assert url.query["station_ids"].split(",") == list(stations)
    assert built, "stations of the city are found"
    assert {station.code: station.name for station in built}.items() <= stations.items()


async def test_innsbruck_values_depend_on_the_station(
    hass: HomeAssistant, innsbruck: AiohttpClientMocker
) -> None:
    """All 6 stations measure temperature and humidity; the others vary."""
    provider = await CREATE_INNSBRUCK(hass)
    payload = await provider.async_get_station_payload()
    stations = {s.name: s for s in provider.build_stations(payload)}
    assert set(stations) == set(INNSBRUCK_STATIONS.values())
    assert {name for name, s in stations.items() if s.wind_sensor} == {
        "Universität",
        "Flughafen",
        "Hauptbahnhof",
        "Olympisches Dorf",
    }
    parameters = {name: s.temperature_sensor.parameters for name, s in stations.items()}
    assert all({Field.TEMPERATURE, Field.HUMIDITY} <= p for p in parameters.values())
    assert {name for name, p in parameters.items() if Field.PRESSURE in p} == {
        "Universität",
        "Flughafen",
    }
    assert innsbruck.call_count == 1


async def test_location_in_innsbruck(
    hass: HomeAssistant,
    innsbruck: AiohttpClientMocker,
    api: Any,  # noqa: ARG001
    entity_registry: er.EntityRegistry,
) -> None:
    """No station within 1 km of the centre: the closest ones are combined."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    result = await configure(hass, result, location(*INNSBRUCK_HOME))
    result = await configure(hass, result, {CONF_ENVIRONMENT: Environment.OPEN_BUILT})
    result = await configure(hass, result, {"next_step_id": "accept"})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Innsbruck"
    entry = result["result"]
    assert entry.data[CONF_NETWORK] == INNSBRUCK.id
    names = [INNSBRUCK_STATIONS[s] for s in entry.options[CONF_TEMPERATURE_SENSORS]]
    assert names == ["Universität", "Hauptbahnhof", "Alpenzoo", "Hungerburg"]
    await hass.async_block_till_done()
    assert innsbruck.call_count == 2, "station list and one measurement request"
    entity_id = entity_registry.async_get_entity_id(
        "sensor", DOMAIN, f"{entry.entry_id}_temperature"
    )
    assert hass.states.get(entity_id).attributes[ATTR_ATTRIBUTION] == (
        INNSBRUCK.attribution
    )
