"""Tests for the Opendatasoft provider with Dortmund, Basel and St. Gallen."""

from __future__ import annotations

from datetime import timedelta
from typing import TYPE_CHECKING, Any
from unittest.mock import patch
from urllib.parse import parse_qs

import aiohttp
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
    MAX_MEASUREMENT_AGE,
    STORAGE_KEY,
    STORAGE_VERSION,
    Environment,
    Field,
)
from custom_components.urban_weather.hub import RequestDeferredError, async_get_hub
from custom_components.urban_weather.provider import (
    ApiConnectionError,
    ApiError,
    ApiRateLimitError,
    ApiSensor,
)
from custom_components.urban_weather.providers import PROVIDERS, async_create_provider
from custom_components.urban_weather.providers.basel import BASEL
from custom_components.urban_weather.providers.basel import DATASET as BASEL_DATASET
from custom_components.urban_weather.providers.common import parse_timestamp
from custom_components.urban_weather.providers.dortmund import (
    DATASET,
    DORTMUND,
    DortmundProvider,
)
from custom_components.urban_weather.providers.opendatasoft import (
    OpendatasoftProvider,
    build_stations,
    parse_measurements,
)
from custom_components.urban_weather.providers.st_gallen import (
    DATASET as ST_GALLEN_DATASET,
)
from custom_components.urban_weather.providers.st_gallen import (
    INDOOR_SENSOR,
    ST_GALLEN,
)
from custom_components.urban_weather.stations import RecommendationReason, recommend

from .common import (
    BASEL_HOME,
    BASEL_NEAREST,
    BASEL_NOW,
    DORTMUND_HOME,
    DORTMUND_NEAREST,
    DORTMUND_NOW,
    ST_GALLEN_HOME,
    ST_GALLEN_NEAREST,
    ST_GALLEN_NOW,
    basel_records,
    configure,
    dortmund_locations,
    dortmund_records,
    location,
    st_gallen_records,
)

if TYPE_CHECKING:
    from collections.abc import Generator

    from freezegun.api import FrozenDateTimeFactory
    from homeassistant.core import HomeAssistant
    from homeassistant.helpers import entity_registry as er
    from pytest_homeassistant.test_util.aiohttp import AiohttpClientMocker

pytestmark = pytest.mark.usefixtures("enable_custom_integrations")

EXPORT_URL = (
    f"{DORTMUND.endpoint}/catalog/datasets/klimasensoren-aktuelle-messungen"
    "/exports/json"
)
LOCATION_URL = (
    f"{DORTMUND.endpoint}/catalog/datasets/klimasensoren-standorte/exports/json"
)
FIELDS = DORTMUND.fields
ALL_FIELDS = frozenset(FIELDS.values())
STALE_SENSOR = "fc70122c-3c93-478a-96a6-9fdff796d16f"  # DOBDKP, last value in May
CURRENT_SENSOR = "cbdfeec3-ca72-4141-ac07-7f0ec93edc84"  # DOBDKP, its successor
SHT35_SENSOR = "3f7964d9-a03c-4756-942a-a65093951555"  # DOTKLS
# Taken before the autouse fixture `only_mannheim` removes it for each test.
CREATE_DORTMUND = PROVIDERS[DORTMUND.id]
CREATE_BASEL = PROVIDERS[BASEL.id]
CREATE_ST_GALLEN = PROVIDERS[ST_GALLEN.id]


@pytest.fixture
def dortmund(
    aioclient_mock: AiohttpClientMocker, freezer: FrozenDateTimeFactory
) -> Generator[AiohttpClientMocker]:
    """Offer Dortmund (export answered from the fixture) at the time of the export."""
    freezer.move_to(DORTMUND_NOW)
    aioclient_mock.get(EXPORT_URL, json=dortmund_records())
    aioclient_mock.get(LOCATION_URL, json=dortmund_locations())
    with patch.dict(PROVIDERS, {DORTMUND.id: CREATE_DORTMUND}):
        yield aioclient_mock


@pytest.fixture
async def provider(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,  # noqa: ARG001
) -> DortmundProvider:
    """Return the Dortmund provider using the mocked aiohttp session."""
    return DortmundProvider(DORTMUND, DATASET, async_get_clientsession(hass))


def query(aioclient_mock: AiohttpClientMocker, call: int = -1) -> dict[str, str]:
    """Return the query parameters of a recorded request."""
    url = aioclient_mock.mock_calls[call][1]
    return {key: value for key, [value] in parse_qs(url.query_string).items()}


def sensor(sensor_id: str) -> ApiSensor:
    """Return a sensor as the hub passes it to the provider."""
    return ApiSensor(sensor_id, "ATM41", *DORTMUND_HOME, ALL_FIELDS)


# Requests


async def test_measurements_are_one_export_of_the_sensors_in_use(
    provider: OpendatasoftProvider, aioclient_mock: AiohttpClientMocker
) -> None:
    """All sensors in one request, selected by id; pressure is converted to hPa."""
    aioclient_mock.get(EXPORT_URL, json=dortmund_records())
    measurements = await provider.async_get_all_measurements(
        [sensor(DORTMUND_NEAREST), sensor(SHT35_SENSOR)]
    )
    assert aioclient_mock.call_count == 1
    assert query(aioclient_mock) == {
        "select": "device_id,measured_at," + ",".join(FIELDS),
        "where": f'(device_id="{DORTMUND_NEAREST}" OR device_id="{SHT35_SENSOR}") '
        'AND (sensormodell != "Blackglobe")',
    }
    [nearest] = measurements[DORTMUND_NEAREST]
    assert nearest.timestamp.isoformat() == "2026-11-21T11:07:33+00:00"
    assert nearest.values[Field.PRESSURE] == 1008.4, "100.84 kPa"
    assert nearest.values[Field.TEMPERATURE] == 6.7


async def test_dortmund_station_list_includes_locations(
    hass: HomeAssistant, dortmund: AiohttpClientMocker
) -> None:
    """The daily list stores both exports and joins by station and selected sensor."""
    provider = await async_create_provider(hass, DORTMUND.id)
    payload = await provider.async_get_station_payload()
    assert dortmund.call_count == 2
    assert query(dortmund, 0) == {
        "select": "device_id,data_station_id,sensormodell,standort,measured_at,"
        + ",".join(FIELDS),
        "where": 'sensormodell != "Blackglobe"',
    }
    assert query(dortmund, 1)["where"] == 'sensorstatus = "aktiv"'
    stations = {station.code: station for station in provider.build_stations(payload)}
    assert len(stations) == 6
    assert stations["DOBDKP"].label == "Uhlandstraße 195 (DOBDKP)"
    assert stations["DOBHAP"].label == "Hansaplatz (DOBHAP)"
    assert stations["DOBHAP"].temperature_height == 3.3
    assert not stations["DOBHAP"].is_elevated
    assert stations["DODFRP"].label == "DODFRP"


@pytest.mark.parametrize(
    "response", [{"status": 500}, {"json": []}, {"json": [{"body_item_id": []}]}]
)
async def test_dortmund_locations_failure_falls_back_to_cached_metadata(
    provider: DortmundProvider,
    aioclient_mock: AiohttpClientMocker,
    response: dict[str, Any],
) -> None:
    """Keep refreshing sensors even when the optional locations endpoint fails."""
    aioclient_mock.get(EXPORT_URL, json=dortmund_records())
    aioclient_mock.get(LOCATION_URL, **response)
    payload = await provider.async_get_station_payload()
    assert "locations" not in payload
    assert all(station.name is None for station in provider.build_stations(payload))
    merged = provider.merge_station_payloads(
        {"locations": dortmund_locations()}, payload
    )
    station = next(s for s in provider.build_stations(merged) if s.code == "DOBHAP")
    assert station.label == "Hansaplatz (DOBHAP)"


async def test_dortmund_locations_rate_limit_reaches_the_hub(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    """Rate limiting the locations export also affects measurements on the portal."""
    aioclient_mock.get(EXPORT_URL, json=dortmund_records())
    aioclient_mock.get(LOCATION_URL, status=429)
    with patch.dict(PROVIDERS, {DORTMUND.id: CREATE_DORTMUND}):
        hub = await async_get_hub(hass, DORTMUND.id)
        assert len(await hub.async_get_stations()) == 6
        with pytest.raises(RequestDeferredError):
            await hub.async_get_measurements(DORTMUND_NEAREST)
    assert aioclient_mock.call_count == 2


async def test_no_request_without_sensors(
    provider: OpendatasoftProvider, aioclient_mock: AiohttpClientMocker
) -> None:
    """Without sensors in use there is nothing to ask for."""
    assert await provider.async_get_all_measurements([]) == {}
    assert aioclient_mock.call_count == 0


@pytest.mark.parametrize(
    ("response", "error", "message"),
    [
        ({"status": 404}, ApiError, "HTTP 404"),
        ({"status": 500}, ApiError, "HTTP 500"),
        ({"json": {"error_code": "ODSQLError"}}, ApiError, "Unexpected export"),
        ({"text": "<html>Bad Gateway</html>"}, ApiError, "Invalid JSON"),
        ({"exc": aiohttp.ClientConnectionError()}, ApiConnectionError, "Error"),
        ({"status": 429}, ApiRateLimitError, "Rate limited"),
    ],
    ids=[
        "not_found",
        "server_error",
        "error_object",
        "invalid_json",
        "connection",
        "429",
    ],
)
async def test_request_errors(
    provider: OpendatasoftProvider,
    aioclient_mock: AiohttpClientMocker,
    response: dict[str, Any],
    error: type[ApiError],
    message: str,
) -> None:
    """Errors map to the integration's exceptions; a 404 is no missing sensor."""
    aioclient_mock.get(EXPORT_URL, **response)
    with pytest.raises(error, match=message) as raised:
        await provider.async_get_all_measurements([sensor(DORTMUND_NEAREST)])
    assert type(raised.value) is error, "no more specific error than expected"


# Parsing


def test_stations_are_grouped_by_station_id() -> None:
    """Six stations; the sensor with the most fields measures, the newest on a tie."""
    stations = {s.code: s for s in build_stations(dortmund_records(), DATASET, FIELDS)}
    assert sorted(stations) == [
        "DOBBRS",
        "DOBDKP",
        "DOBHAP",
        "DOBHBF",
        "DODFRP",
        "DOTKLS",
    ]
    frp = stations["DODFRP"]
    assert frp.temperature_sensor.name == "ATM41", "ATM41 over SHT35"
    assert frp.wind_sensor is frp.temperature_sensor
    assert frp.temperature_sensor.parameters == ALL_FIELDS
    kls = stations["DOTKLS"]
    assert kls.temperature_sensor.parameters == {Field.TEMPERATURE, Field.HUMIDITY}
    assert kls.wind_sensor is None
    assert stations["DOBDKP"].temperature_sensor.id == CURRENT_SENSOR, "not the stale"
    assert all(
        s.lcz is None and s.district is None and s.zone is None
        for s in stations.values()
    ), "no siting data"


@pytest.mark.parametrize("missing", ["data_maximum_wind_speed", "air_temperature"])
def test_silent_sensor_does_not_win_with_more_fields(missing: str) -> None:
    """A sensor silent for a day is left out if its station has a current one."""
    records = [
        {**record, missing: None} if record["device_id"] == CURRENT_SENSOR else record
        for record in dortmund_records()
    ]
    stations = {s.code: s for s in build_stations(records, DATASET, FIELDS)}
    station = stations["DOBDKP"]
    assert station.wind_sensor.id == CURRENT_SENSOR, "not the sensor silent since May"
    expected = None if missing == "air_temperature" else CURRENT_SENSOR
    assert getattr(station.temperature_sensor, "id", None) == expected


def test_station_with_only_silent_sensors_stays() -> None:
    """Without a current sensor the station stays; the offline repair handles it."""
    stale = next(r for r in dortmund_records() if r["device_id"] == STALE_SENSOR)
    [station] = build_stations([stale], DATASET, FIELDS)
    assert station.temperature_sensor.id == STALE_SENSOR


@pytest.mark.parametrize(
    "change",
    [
        {"device_id": None},
        {"data_station_id": ""},
        {"standort": None},
        {"standort": {"lat": "51.5", "lon": 7.4}},
        {"air_temperature": None, "data_wind_speed": None},
    ],
    ids=["no_id", "no_station", "no_position", "string_position", "no_values"],
)
def test_unusable_records_give_no_station(change: dict[str, Any]) -> None:
    """Records without ids, numeric position or temperature/wind are left out."""
    record = {**dortmund_records()[0], **change}
    assert build_stations([record], DATASET, FIELDS) == []


def test_parse_measurements_skips_missing_values_and_times() -> None:
    """Null values are left out; records without a time give no measurement."""
    records = [
        {"device_id": "a", "measured_at": "2026-11-21T11:00:00", "air_temperature": 5},
        {"device_id": "b", "measured_at": None, "air_temperature": 6.0},
        {"device_id": "c", "measured_at": "now", "air_temperature": 7.0},
        {"device_id": "d", "measured_at": "2026-11-21T11:00:00+00:00"},
    ]
    measurements = parse_measurements(records, DATASET, FIELDS)
    assert set(measurements) == {"a", "d"}
    [first] = measurements["a"]
    assert first.timestamp == DORTMUND_NOW.replace(minute=0), "naive time is UTC"
    assert first.values == {Field.TEMPERATURE: 5.0}
    assert measurements["d"][0].values == {}


def test_recommendation_by_distance() -> None:
    """Without siting data, the nearest station within 1 km is used alone."""
    recommendation = recommend(
        build_stations(dortmund_records(), DATASET, FIELDS),
        *DORTMUND_HOME,
        Environment.OPEN_BUILT,
        3000,
    )
    assert recommendation.reason is RecommendationReason.NEAREST_CLOSE
    assert [s.code for s in recommendation.stations] == ["DOBHAP"]
    assert recommendation.wind_station.code == "DOBHAP"


# Integration


async def test_registered_as_network(hass: HomeAssistant) -> None:
    """Dortmund is a network of its own with an Opendatasoft provider."""
    with patch.dict(PROVIDERS, {DORTMUND.id: CREATE_DORTMUND}):
        provider = await async_create_provider(hass, DORTMUND.id)
    assert isinstance(provider, OpendatasoftProvider)
    assert provider.network is DORTMUND
    assert provider.requests_per_refresh(7) == 1


async def test_location_in_dortmund(
    hass: HomeAssistant,
    dortmund: AiohttpClientMocker,
    api: Any,  # noqa: ARG001
    entity_registry: er.EntityRegistry,
) -> None:
    """Set up a location: nearest station, one request per refresh, its entities."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    result = await configure(hass, result, location(*DORTMUND_HOME))
    assert result["step_id"] == "environment", "Mannheim is out of range"
    result = await configure(hass, result, {CONF_ENVIRONMENT: Environment.OPEN_BUILT})
    recommended = result["description_placeholders"]["recommended_list"]
    assert "Hansaplatz (DOBHAP)" in recommended
    assert "accept" in result["menu_options"]
    result = await configure(hass, result, {"next_step_id": "accept"})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Dortmund"
    entry = result["result"]
    assert entry.data[CONF_NETWORK] == DORTMUND.id
    assert entry.options[CONF_TEMPERATURE_SENSORS] == [DORTMUND_NEAREST]
    assert entry.options[CONF_WIND_SENSOR] == DORTMUND_NEAREST, "ATM41 measures wind"
    assert entry.options[CONF_SCAN_INTERVAL] == 15
    await hass.async_block_till_done()
    assert dortmund.call_count == 3, "two station exports and one measurement request"

    states = {
        registry_entry.unique_id.removeprefix(f"{entry.entry_id}_"): hass.states.get(
            registry_entry.entity_id
        )
        for registry_entry in entity_registry.entities.get_entries_for_config_entry_id(
            entry.entry_id
        )
    }
    assert states["temperature"].state == "6.7"
    assert states["pressure"].state == "1008.4"
    station = states[f"station_{DORTMUND.id}_{DORTMUND_NEAREST}"]
    assert station.attributes["sensor_height_m"] == 3.3
    assert float(states["precipitation"].state) == 0
    precipitation = entity_registry.async_get(states["precipitation"].entity_id)
    assert precipitation.options["sensor"]["suggested_display_precision"] == 2
    assert states["wind_speed"].state == "3.78", "1.05 m/s in km/h"
    assert states["temperature"].attributes[ATTR_ATTRIBUTION] == DORTMUND.attribution
    assert "min_temperature" not in states, "Dortmund has no min/max values"


@pytest.mark.parametrize(
    ("sensor_id", "amount", "expected"),
    [
        (CURRENT_SENSOR, 0.017, 0.017),
        (DORTMUND_NEAREST, 0.017, 0.204),
        (CURRENT_SENSOR, 32.767, None),
        (DORTMUND_NEAREST, 17.9, None),
    ],
)
def test_gauge_intervals(sensor_id: str, amount: float, expected: float | None) -> None:
    """An hourly gauge, a five-minute gauge and two observed faults."""
    row = next(r for r in dortmund_records() if r["device_id"] == sensor_id)
    row["data_precipitation"] = amount
    series = parse_measurements([row], DATASET, FIELDS)[sensor_id]
    latest = latest_valid(series, series[0].timestamp, DORTMUND.max_age)
    assert latest is not None
    assert latest.values.get(Field.PRECIPITATION) == expected


@pytest.mark.parametrize("refresh_fails", [False, True])
async def test_stored_list_without_a_new_field_is_refreshed(
    hass: HomeAssistant,
    hass_storage: dict[str, Any],
    dortmund: AiohttpClientMocker,
    *,
    refresh_fails: bool,
) -> None:
    """A fresh list of a version without precipitation is requested again."""
    key = STORAGE_KEY.format(network=DORTMUND.id)
    records = dortmund_records()
    for record in records:
        del record["data_precipitation"]
    hass_storage[key] = {
        "version": STORAGE_VERSION,
        "minor_version": 1,
        "key": key,
        "data": {
            "fetched_at": DORTMUND_NOW.isoformat(),
            "payload": {"records": records},
        },
    }
    if refresh_fails:
        dortmund.clear_requests()
        dortmund.get(EXPORT_URL, status=500)
    hub = await async_get_hub(hass, DORTMUND.id)
    await hub.async_get_stations()
    station = hub.station_for_sensor(DORTMUND_NEAREST)
    assert station is not None, "the stored list stays the fallback"
    parameters = station.temperature_sensor.parameters
    assert (Field.PRECIPITATION in parameters) is not refresh_fails


# Time series (Basel)

BASEL_EXPORT_URL = f"{BASEL.endpoint}/catalog/datasets/100009/exports/json"
BASEL_FIELDS = BASEL.fields


@pytest.fixture
def basel(
    aioclient_mock: AiohttpClientMocker, freezer: FrozenDateTimeFactory
) -> Generator[AiohttpClientMocker]:
    """Offer Basel (export answered from the fixture) at the time of the export."""
    freezer.move_to(BASEL_NOW)
    aioclient_mock.get(BASEL_EXPORT_URL, json=basel_records())
    with patch.dict(PROVIDERS, {BASEL.id: CREATE_BASEL}):
        yield aioclient_mock


async def test_time_series_requests_have_a_window_each(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    """The station list looks back 24 h, the measurements 3 h; neither is unbounded."""
    provider = OpendatasoftProvider(BASEL, BASEL_DATASET, async_get_clientsession(hass))
    aioclient_mock.get(BASEL_EXPORT_URL, json=basel_records())
    await provider.async_get_station_payload()
    assert query(aioclient_mock)["where"] == "dates_max_date >= now(minutes=-10080)"
    await provider.async_get_all_measurements(
        [
            ApiSensor(
                BASEL_NEAREST, "Leonhard", *BASEL_HOME, frozenset({Field.TEMPERATURE})
            )
        ]
    )
    assert query(aioclient_mock)["where"] == (
        f'(name_original="{BASEL_NEAREST}") AND (dates_max_date >= now(minutes=-180))'
    )


def test_time_series_gives_one_station_per_sensor() -> None:
    """Many records of a sensor give one station, positioned and named by the sensor."""
    stations = build_stations(basel_records(), BASEL_DATASET, BASEL_FIELDS)
    assert len(stations) == 6, "36 records"
    nearest = next(s for s in stations if s.code == BASEL_NEAREST)
    assert nearest.temperature_sensor.name == "Schulhaus Leonhard 2"
    assert nearest.wind_sensor is None, "no wind in Basel"


def test_station_survives_a_newest_record_without_value() -> None:
    """A null newest record does not drop the station; the previous record counts."""
    records = basel_records()
    newest = max(
        (r for r in records if r["name_original"] == BASEL_NEAREST),
        key=lambda r: r["dates_max_date"],
    )
    newest["meta_airtemp"] = None
    stations = build_stations(records, BASEL_DATASET, BASEL_FIELDS)
    assert len(stations) == 6
    nearest = next(s for s in stations if s.code == BASEL_NEAREST)
    assert nearest.temperature_sensor is not None


def test_station_is_labelled_with_its_name() -> None:
    """The readable name stands before the code; without one the code stays."""
    nearest = next(
        s
        for s in build_stations(basel_records(), BASEL_DATASET, BASEL_FIELDS)
        if s.code == BASEL_NEAREST
    )
    assert nearest.label == f"Schulhaus Leonhard 2 ({BASEL_NEAREST})"
    [dortmund] = build_stations(dortmund_records()[:1], DATASET, FIELDS)
    assert dortmund.label == dortmund.code


async def test_stored_station_list_has_one_record_per_sensor(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    """The time series is reduced to the newest record with a value of each sensor."""
    records = basel_records()
    newest = max(
        (r for r in records if r["name_original"] == BASEL_NEAREST),
        key=lambda r: r["dates_max_date"],
    )
    newest["meta_airtemp"] = None
    aioclient_mock.get(BASEL_EXPORT_URL, json=records)
    provider = OpendatasoftProvider(BASEL, BASEL_DATASET, async_get_clientsession(hass))
    payload = await provider.async_get_station_payload()
    assert len(payload["records"]) == 6
    stored = next(r for r in payload["records"] if r["name_original"] == BASEL_NEAREST)
    assert stored["meta_airtemp"] is not None
    assert stored["dates_max_date"] < newest["dates_max_date"], "previous record"
    assert "name_custom" in query(aioclient_mock)["select"]


@pytest.mark.parametrize("newest_first", [True, False], ids=["desc", "asc"])
def test_measurements_of_a_sensor_are_newest_first(newest_first: bool) -> None:  # noqa: FBT001
    """All records of a sensor are kept, newest first, in any response order."""
    records = sorted(
        basel_records(), key=lambda r: r["dates_max_date"], reverse=newest_first
    )
    measurements = parse_measurements(records, BASEL_DATASET, BASEL_FIELDS)
    assert len(measurements) == 6
    assert measurements["034001A7"][0].values[Field.PRECIPITATION] == 0.4
    series = measurements[BASEL_NEAREST]
    assert len(series) == 6
    assert series[0].timestamp.isoformat() == "2026-11-23T15:58:22+00:00"
    assert [m.timestamp for m in series] == sorted(
        (m.timestamp for m in series), reverse=True
    )


def test_missing_newest_value_falls_back_to_the_previous_record() -> None:
    """A newest record without temperature leaves the previous hour's value in use."""
    records = basel_records()
    newest = max(
        (r for r in records if r["name_original"] == BASEL_NEAREST),
        key=lambda r: r["dates_max_date"],
    )
    newest["meta_airtemp"] = None
    series = parse_measurements(records, BASEL_DATASET, BASEL_FIELDS)[BASEL_NEAREST]
    latest = latest_valid(
        series,
        BASEL_NOW + timedelta(minutes=30),
        BASEL.max_age,
        needs=Field.TEMPERATURE,
    )
    assert latest is not None
    assert latest.timestamp < parse_timestamp(newest["dates_max_date"])
    assert Field.TEMPERATURE in latest.values


def test_hourly_networks_keep_measurements_longer() -> None:
    """Only Basel, reporting hourly, widens the maximum age; the default stays."""
    assert BASEL.max_age > MAX_MEASUREMENT_AGE
    assert DORTMUND.max_age == MAX_MEASUREMENT_AGE


async def test_location_in_basel_uses_hourly_values(
    hass: HomeAssistant,
    basel: AiohttpClientMocker,  # noqa: ARG001
    freezer: FrozenDateTimeFactory,
    api: Any,  # noqa: ARG001
) -> None:
    """A value over an hour old, too old for other networks, is still used."""
    freezer.move_to(BASEL_NOW + timedelta(minutes=64))
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    result = await configure(hass, result, location(*BASEL_HOME))
    result = await configure(hass, result, {CONF_ENVIRONMENT: Environment.OPEN_BUILT})
    result = await configure(hass, result, {"next_step_id": "accept"})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    entry = result["result"]
    assert entry.data[CONF_NETWORK] == BASEL.id
    assert BASEL_NEAREST in entry.options[CONF_TEMPERATURE_SENSORS]
    await hass.async_block_till_done()
    state = hass.states.get("sensor.basel_temperature")
    assert state is not None
    assert state.state not in {"unknown", "unavailable"}
    assert state.attributes[ATTR_ATTRIBUTION] == BASEL.attribution


# St. Gallen

ST_GALLEN_EXPORT_URL = (
    f"{ST_GALLEN.endpoint}/catalog/datasets/luftwerte-stadt-stgallen/exports/json"
)


@pytest.fixture
def st_gallen(
    aioclient_mock: AiohttpClientMocker, freezer: FrozenDateTimeFactory
) -> Generator[AiohttpClientMocker]:
    """Offer St. Gallen (every request answered from the fixture) after the export."""
    freezer.move_to(ST_GALLEN_NOW)
    aioclient_mock.get(ST_GALLEN_EXPORT_URL, json=st_gallen_records())
    with patch.dict(PROVIDERS, {ST_GALLEN.id: CREATE_ST_GALLEN}):
        yield aioclient_mock


async def test_st_gallen_requests_leave_out_the_indoor_sensor(
    hass: HomeAssistant, st_gallen: AiohttpClientMocker
) -> None:
    """Both requests have a window and exclude the sensor that hangs indoors."""
    provider = await async_create_provider(hass, ST_GALLEN.id)
    await provider.async_get_station_payload()
    await provider.async_get_all_measurements([sensor(ST_GALLEN_NEAREST)])
    excluded = f'(device_id != "{INDOOR_SENSOR}")'
    assert query(st_gallen, 0)["where"] == (
        f"{excluded} AND (measured_at_new >= now(minutes=-4320))"
    )
    assert query(st_gallen, 1) == {
        "select": "device_id,measured_at_new,data_temperature",
        "where": f'(device_id="{ST_GALLEN_NEAREST}") AND {excluded} '
        "AND (measured_at_new >= now(minutes=-180))",
    }


def test_st_gallen_stations_are_the_sensors() -> None:
    """Each sensor is a station named like in the dataset, with its temperature."""
    stations = build_stations(st_gallen_records(), ST_GALLEN_DATASET, ST_GALLEN.fields)
    assert {station.label for station in stations} == {
        "Decentlab | SHT35 | 2856",
        "Decentlab | SHT35 | 2857",
        "Decentlab | SHT35 | 2858",
        "Sonnenhalde(1009)",
    }
    assert ST_GALLEN.measurements == frozenset({Field.TEMPERATURE}), "no humidity"


async def test_location_in_st_gallen_uses_hourly_values(
    hass: HomeAssistant,
    st_gallen: AiohttpClientMocker,
    freezer: FrozenDateTimeFactory,
    api: Any,  # noqa: ARG001
) -> None:
    """The nearest sensor is used, also shortly before the next hourly value."""
    freezer.move_to(ST_GALLEN_NOW + timedelta(minutes=64))
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    result = await configure(hass, result, location(*ST_GALLEN_HOME))
    result = await configure(hass, result, {CONF_ENVIRONMENT: Environment.OPEN_BUILT})
    result = await configure(hass, result, {"next_step_id": "accept"})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    entry = result["result"]
    assert entry.data[CONF_NETWORK] == ST_GALLEN.id
    assert entry.options[CONF_TEMPERATURE_SENSORS] == [ST_GALLEN_NEAREST]
    await hass.async_block_till_done()
    assert st_gallen.call_count == 2, "station list and one measurement request"
    state = hass.states.get("sensor.st_gallen_temperature")
    assert state is not None
    assert float(state.state) == pytest.approx(1.6, abs=0.05)
    assert state.attributes[ATTR_ATTRIBUTION] == ST_GALLEN.attribution
