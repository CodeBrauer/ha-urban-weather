"""Tests for the Madrid network: wide format, validity flags, local hours."""

from __future__ import annotations

import logging
from datetime import datetime, timedelta
from typing import TYPE_CHECKING, Any
from unittest.mock import patch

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
from custom_components.urban_weather.providers.madrid import (
    MADRID,
    MADRID_TIME,
    STATIONS_URL,
    MadridProvider,
    _records,
    build_stations,
    parse_measurements,
    parse_station_csv,
    parse_value,
    quantities,
    station_code,
)
from custom_components.urban_weather.stations import RecommendationReason, recommend

from .common import (
    MADRID_HOME,
    MADRID_NEAREST,
    MADRID_NOW,
    add_home_entry,
    configure,
    location,
    madrid_live,
    madrid_station_csv,
)

if TYPE_CHECKING:
    from collections.abc import Generator

    from freezegun.api import FrozenDateTimeFactory
    from homeassistant.core import HomeAssistant
    from homeassistant.helpers import entity_registry as er
    from pytest_homeassistant.test_util.aiohttp import AiohttpClientMocker

pytestmark = pytest.mark.usefixtures("enable_custom_integrations")

FIELDS = MADRID.fields
# Taken before the autouse fixture `only_mannheim` removes it for each test.
CREATE_MADRID = PROVIDERS[MADRID.id]
# The hour ending 18:00 of the export day, local time.
NEWEST_HOUR = datetime(2026, 12, 1, 18, tzinfo=MADRID_TIME)


@pytest.fixture
def madrid(
    aioclient_mock: AiohttpClientMocker, freezer: FrozenDateTimeFactory
) -> Generator[AiohttpClientMocker]:
    """Offer Madrid (live file and station CSV from the fixtures) after the export."""
    freezer.move_to(MADRID_NOW)
    aioclient_mock.get(MADRID.endpoint, json=madrid_live())
    aioclient_mock.get(STATIONS_URL, text=madrid_station_csv())
    with patch.dict(PROVIDERS, {MADRID.id: CREATE_MADRID}):
        yield aioclient_mock


@pytest.fixture
async def provider(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,  # noqa: ARG001
    freezer: FrozenDateTimeFactory,
) -> MadridProvider:
    """Return the Madrid provider using the mocked aiohttp session."""
    freezer.move_to(MADRID_NOW)
    return MadridProvider(MADRID, async_get_clientsession(hass))


def records() -> list[dict[str, Any]]:
    """Return the records of the live fixture."""
    return madrid_live()["records"]


def stations() -> dict[str, Any]:
    """Return the stations of the fixtures by code."""
    built = build_stations(
        parse_station_csv(madrid_station_csv()), quantities(records()), FIELDS
    )
    return {station.code: station for station in built}


def record(**changes: str) -> dict[str, str]:
    """Return a temperature record of station 1 on 2026-12-01 with no valid hour."""
    hours = {f"H{hour:02d}": "0" for hour in range(1, 25)}
    flags = {f"V{hour:02d}": "N" for hour in range(1, 25)}
    base = {"ESTACION": "1", "MAGNITUD": "83", "ANO": "2026", "MES": "12", "DIA": "01"}
    return {**base, **hours, **flags, **changes}


def sensor(code: str) -> ApiSensor:
    """Return a sensor as the hub passes it to the provider."""
    return ApiSensor(code, "Station", *MADRID_HOME, frozenset(FIELDS.values()))


# Requests


async def test_measurements_are_one_request_of_the_live_file(
    provider: MadridProvider, aioclient_mock: AiohttpClientMocker
) -> None:
    """All stations in one request on one page, whichever sensors are in use."""
    aioclient_mock.get(MADRID.endpoint, json=madrid_live())
    measurements = await provider.async_get_all_measurements([sensor(MADRID_NEAREST)])
    [(_, url, _, _)] = aioclient_mock.mock_calls
    assert url.query["pageSize"] == "4500"
    assert sorted(measurements) == ["104", "109", "110", "112", "113", "24", "4", "8"]
    nearest = measurements[MADRID_NEAREST][0]
    assert nearest.timestamp == NEWEST_HOUR
    assert nearest.values == {Field.TEMPERATURE: 12.5, Field.HUMIDITY: 70.0}


async def test_future_hour_does_not_hide_recent_measurements(
    provider: MadridProvider,
    aioclient_mock: AiohttpClientMocker,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """A future hour flagged as valid cannot supply temperature or fill-in values."""
    aioclient_mock.get(
        MADRID.endpoint,
        json={
            "records": [
                record(H19="9.5", V19="V", H20="41.0", V20="V"),
                record(MAGNITUD="86", H20="50", V20="V"),
            ]
        },
    )
    with caplog.at_level(logging.DEBUG):
        measurements = await provider.async_get_all_measurements([sensor("1")])
    assert caplog.messages.count("Madrid skipped 2 future-dated hourly values") == 1
    [reading] = measurements["1"]
    assert reading.timestamp == datetime(2026, 12, 1, 19, tzinfo=MADRID_TIME)
    assert reading.values == {Field.TEMPERATURE: 9.5}


async def test_no_request_without_sensors(
    provider: MadridProvider, aioclient_mock: AiohttpClientMocker
) -> None:
    """Without sensors in use there is nothing to ask for."""
    assert await provider.async_get_all_measurements([]) == {}
    assert aioclient_mock.call_count == 0


async def test_station_payload_is_the_csv_and_the_quantities_of_the_live_file(
    provider: MadridProvider, aioclient_mock: AiohttpClientMocker
) -> None:
    """The station list costs two requests; the hub stores rows and quantities."""
    aioclient_mock.get(MADRID.endpoint, json=madrid_live())
    aioclient_mock.get(STATIONS_URL, text=madrid_station_csv())
    payload = await provider.async_get_station_payload()
    assert aioclient_mock.call_count == 2
    assert len(payload["stations"]) == 9
    assert payload["stations"][0]["ESTACION"] == "Plaza España"
    assert payload["quantities"]["24"] == ["81", "82", "83", "86", "87", "88", "89"]
    assert "35" not in payload["quantities"], "35 has no record"
    assert {s.code for s in provider.build_stations(payload)} == set(stations())


@pytest.mark.parametrize(
    ("response", "error", "message"),
    [
        ({"status": 500}, ApiError, "HTTP 500"),
        ({"json": {"records": None}}, ApiError, "Unexpected measurement format"),
        ({"json": []}, ApiError, "Unexpected measurement format"),
        ({"text": "<html>Mantenimiento</html>"}, ApiError, "Invalid JSON"),
        ({"exc": aiohttp.ClientConnectionError()}, ApiConnectionError, "Error"),
        ({"status": 429}, ApiRateLimitError, "Rate limited"),
    ],
    ids=["server_error", "no_records", "list", "html", "connection", "429"],
)
async def test_measurement_request_errors(
    provider: MadridProvider,
    aioclient_mock: AiohttpClientMocker,
    response: dict[str, Any],
    error: type[ApiError],
    message: str,
) -> None:
    """Errors map to the integration's exceptions."""
    aioclient_mock.get(MADRID.endpoint, **response)
    with pytest.raises(error, match=message) as raised:
        await provider.async_get_all_measurements([sensor(MADRID_NEAREST)])
    assert type(raised.value) is error, "no more specific error than expected"


@pytest.mark.parametrize(
    ("live", "csv"),
    [
        ({"records": []}, None),
        ({"records": [{"ESTACION": "999", "MAGNITUD": "83"}]}, None),
        (None, "CÓDIGO;CÓDIGO_CORTO;ESTACION;LONGITUD;LATITUD\r\n"),
    ],
    ids=["no_records", "unknown_stations", "no_rows"],
)
async def test_station_list_without_usable_stations_is_an_error(
    provider: MadridProvider,
    aioclient_mock: AiohttpClientMocker,
    live: dict[str, Any] | None,
    csv: str | None,
) -> None:
    """An empty refresh fails, so the hub keeps its stored list instead."""
    aioclient_mock.get(MADRID.endpoint, json=live or madrid_live())
    aioclient_mock.get(STATIONS_URL, text=csv or madrid_station_csv())
    with pytest.raises(ApiError, match="No usable station"):
        await provider.async_get_station_payload()


@pytest.mark.parametrize(
    ("response", "error", "message"),
    [
        ({"text": "<html>Portal en mantenimiento</html>"}, ApiError, "Unexpected"),
        ({"content": b"\xff\xfe;"}, ApiError, "Invalid utf-8 text"),
        ({"exc": aiohttp.ClientConnectionError()}, ApiConnectionError, "Error"),
    ],
    ids=["maintenance_page", "not_utf8", "connection"],
)
async def test_station_list_errors(
    provider: MadridProvider,
    aioclient_mock: AiohttpClientMocker,
    response: dict[str, Any],
    error: type[ApiError],
    message: str,
) -> None:
    """A maintenance page or broken CSV fails, so the hub keeps its stored copy."""
    aioclient_mock.get(STATIONS_URL, **response)
    with pytest.raises(error, match=message) as raised:
        await provider.async_get_station_payload()
    assert type(raised.value) is error, "no more specific error than expected"


@pytest.mark.parametrize(
    "payload",
    [{}, {"stations": [], "quantities": None}, {"stations": None, "quantities": {}}],
    ids=["empty", "no_quantities", "no_stations"],
)
def test_stored_payload_of_another_format(
    provider: MadridProvider, payload: dict[str, Any]
) -> None:
    """A stored copy of another format is an error, not an empty network."""
    with pytest.raises(ApiError, match="Unexpected station list format"):
        provider.build_stations(payload)


# Stations


def test_stations_from_the_csv_with_the_quantities_of_the_live_file() -> None:
    """Position and name from the CSV, the sensors from the live records."""
    built = stations()
    assert sorted(built) == ["104", "109", "110", "112", "113", "24", "4", "8"]
    nearest = built[MADRID_NEAREST]
    assert (nearest.latitude, nearest.longitude) == (40.4156, -3.710792), "lat, lon"
    assert nearest.temperature_sensor.id == MADRID_NEAREST
    assert nearest.temperature_sensor.parameters == {Field.TEMPERATURE, Field.HUMIDITY}
    assert nearest.wind_sensor is None
    assert nearest.label == f"J.M.D.Centro ({MADRID_NEAREST})"
    assert built["4"].temperature_sensor.parameters == {Field.TEMPERATURE}
    casa_de_campo = built["24"]
    assert casa_de_campo.wind_sensor is casa_de_campo.temperature_sensor
    assert casa_de_campo.temperature_sensor.parameters == set(FIELDS.values()), (
        "all but the pressure, which is not mapped"
    )
    assert built["104"].temperature_sensor is None, "La China measures wind only"
    assert built["104"].wind_sensor.parameters == {
        Field.WIND_SPEED,
        Field.WIND_DIRECTION,
    }


def test_station_without_records_is_not_listed() -> None:
    """Plaza del Carmen is marked for temperature in the CSV but sends nothing."""
    rows = parse_station_csv(madrid_station_csv())
    assert any(row["CÓDIGO_CORTO"] == "35" and row["T (83)"] == "X" for row in rows)
    assert "35" not in stations()


@pytest.mark.parametrize(
    "changes",
    [
        {"CÓDIGO_CORTO": ""},
        {"LATITUD": ""},
        {"LONGITUD": "3°42'38.85\"O"},
        {"CÓDIGO_CORTO": "999"},
    ],
    ids=["no_code", "no_latitude", "sexagesimal", "no_records"],
)
def test_unusable_rows_give_no_station(changes: dict[str, str]) -> None:
    """Rows without code, decimal position or records are skipped."""
    row = {**parse_station_csv(madrid_station_csv())[0], **changes}
    assert build_stations([row], quantities(records()), FIELDS) == []


def test_repeated_code_keeps_the_first_row() -> None:
    """A code listed twice (with leading zeros or not) is one station."""
    rows = parse_station_csv(madrid_station_csv())
    plaza_espana = rows[0]
    repeated = {**plaza_espana, "CÓDIGO_CORTO": "004", "ESTACION": "Repeated"}
    [station] = build_stations([plaza_espana, repeated], {"4": ["83"]}, FIELDS)
    assert station.name == "Plaza España"


def test_station_without_a_name_uses_its_code() -> None:
    """The label falls back to the code."""
    row = {**parse_station_csv(madrid_station_csv())[0], "ESTACION": " "}
    [station] = build_stations([row], {"4": ["83"]}, FIELDS)
    assert station.label == "4"
    assert station.temperature_sensor.name == "4"


def test_csv_with_byte_order_mark() -> None:
    """A UTF-8 byte order mark does not hide the first column."""
    rows = parse_station_csv("﻿" + madrid_station_csv())
    assert rows[0]["CÓDIGO"] == "28079004"


@pytest.mark.parametrize(
    ("value", "expected"),
    [("004", "4"), (" 110 ", "110"), (24, "24"), ("A1", "A1"), (None, "")],
)
def test_station_code(value: Any, expected: str) -> None:
    """Codes compare without leading zeros."""
    assert station_code(value) == expected


def test_quantities_skip_unusable_records() -> None:
    """Records without a station or quantity, and non-objects, are left out."""
    assert quantities(
        [record(), record(ESTACION=""), record(MAGNITUD=""), "text", None]
    ) == {"1": ["83"]}


def test_recommendation_by_distance() -> None:
    """The nearest station sending values, not the silent one 258 m away."""
    recommendation = recommend(
        list(stations().values()), *MADRID_HOME, Environment.OPEN_BUILT, 3000
    )
    assert recommendation.reason is RecommendationReason.NEAREST_CLOSE
    assert [s.code for s in recommendation.stations] == [MADRID_NEAREST]


# Measurements


def test_measurement_is_the_newest_valid_hour() -> None:
    """Values flagged N (not measured yet) are skipped; the hour ends at its time."""
    measurements = parse_measurements(records(), FIELDS)
    casa_de_campo = measurements["24"][0]
    assert casa_de_campo.timestamp == NEWEST_HOUR
    assert casa_de_campo.timestamp.isoformat() == "2026-12-01T17:00:00+00:00", (
        "18:00 CET, in UTC"
    )
    assert casa_de_campo.values == {
        Field.TEMPERATURE: 11.8,
        Field.HUMIDITY: 73.0,
        Field.WIND_SPEED: 0.7,
        Field.WIND_DIRECTION: 168.0,
        Field.IRRADIANCE: 20.0,
        Field.PRECIPITATION: 0.0,
    }


@pytest.mark.parametrize(
    ("amount", "flag", "expected"),
    [("4.3", "V", 4.3), ("0", "V", 0.0), ("0", "N", 1.9), ("-999", "V", 1.9)],
    ids=["wet", "dry", "not_measured", "implausible"],
)
def test_precipitation_is_the_amount_of_the_hour(
    amount: str, flag: str, expected: float
) -> None:
    """The l/m² of an hour are its mm/h; an unusable hour is filled like the others."""
    temperature = record(H18="9.5", V18="V")
    rain = record(MAGNITUD="89", H17="1.9", V17="V", H18=amount, V18=flag)
    measurement = parse_measurements([temperature, rain], FIELDS)["1"][0]
    assert measurement.timestamp == NEWEST_HOUR
    assert measurement.values == {
        Field.TEMPERATURE: 9.5,
        Field.PRECIPITATION: expected,
    }


@pytest.mark.parametrize(
    ("station", "hour", "current"),
    [("110", 18, True), ("112", 17, True), ("113", 11, False)],
)
def test_late_and_silent_stations(station: str, hour: int, current: bool) -> None:  # noqa: FBT001
    """A station an hour behind is still current; one silent since 11:00 is stale."""
    measurement = parse_measurements(records(), FIELDS)[station][0]
    assert measurement.timestamp == NEWEST_HOUR.replace(hour=hour)
    assert (latest_valid([measurement], MADRID_NOW, MADRID.max_age) is not None) is (
        current
    )


def test_last_hour_of_the_day_ends_at_midnight() -> None:
    """H24 is the hour ending at midnight; the next day's H01 is newer."""
    today = record(H24="5.5", V24="V")
    tomorrow = record(DIA="02", H01="4.5", V01="V")
    measurement = parse_measurements([today], FIELDS)["1"][0]
    assert measurement.timestamp == datetime(2026, 12, 2, 0, tzinfo=MADRID_TIME)
    assert measurement.values == {Field.TEMPERATURE: 5.5}
    measurement = parse_measurements([tomorrow, today], FIELDS)["1"][0]
    assert measurement.timestamp == datetime(2026, 12, 2, 1, tzinfo=MADRID_TIME)
    assert measurement.values == {Field.TEMPERATURE: 4.5}


def test_new_day_without_valid_hours_keeps_yesterday() -> None:
    """Right after midnight the new day's record has no valid hour yet."""
    yesterday = record(H24="5.5", V24="V")
    measurement = parse_measurements([record(DIA="02"), yesterday], FIELDS)["1"][0]
    assert measurement.values == {Field.TEMPERATURE: 5.5}


def test_hours_are_local_time_with_summer_time() -> None:
    """In summer the hours are CEST (UTC+2)."""
    [measurement] = parse_measurements([record(MES="07", H14="30.1", V14="V")], FIELDS)[
        "1"
    ]
    assert measurement.timestamp.isoformat() == "2026-07-01T12:00:00+00:00"


def test_fill_window_counts_real_time_when_the_clocks_change() -> None:
    """On 29 March 02:00 becomes 03:00: H02 ends an hour, not two, before H04."""
    temperature = record(MES="03", DIA="29", H04="12.0", V04="V")
    humidity = record(MAGNITUD="86", MES="03", DIA="29", H02="70", V02="V")
    measurement = parse_measurements([temperature, humidity], FIELDS)["1"][0]
    assert measurement.timestamp.isoformat() == "2026-03-29T02:00:00+00:00"
    assert measurement.values == {Field.TEMPERATURE: 12.0, Field.HUMIDITY: 70.0}


def test_truncated_page_is_logged(caplog: pytest.LogCaptureFixture) -> None:
    """A page with fewer records than the total is used, with a warning."""
    measurements = parse_measurements(
        _records({"records": records(), "totalRecords": 5000}), FIELDS
    )
    assert MADRID_NEAREST in measurements
    assert "returned 20 of 5000 records" in caplog.text


def test_quantity_missing_in_the_newest_hour_comes_from_the_hour_before() -> None:
    """A value an hour older fills the gap; the measurement keeps the newest time."""
    temperature = record(H17="10.0", V17="V", H18="9.5", V18="V")
    humidity = record(MAGNITUD="86", H16="85", V16="V", H17="80", V17="V")
    measurement = parse_measurements([temperature, humidity], FIELDS)["1"][0]
    assert measurement.timestamp == NEWEST_HOUR
    assert measurement.values == {Field.TEMPERATURE: 9.5, Field.HUMIDITY: 80.0}


def test_implausible_value_in_the_newest_hour_is_filled_from_the_hour_before() -> None:
    """-999 °C counts as missing, so the temperature an hour older is used."""
    temperature = record(H17="18.0", V17="V", H18="-999", V18="V")
    humidity = record(MAGNITUD="86", H18="50", V18="V")
    measurement = parse_measurements([temperature, humidity], FIELDS)["1"][0]
    assert measurement.timestamp == NEWEST_HOUR, "the time of the newest hour"
    assert measurement.values == {Field.TEMPERATURE: 18.0, Field.HUMIDITY: 50.0}
    latest = latest_valid(
        [measurement], MADRID_NOW, MADRID.max_age, needs=Field.TEMPERATURE
    )
    assert latest is not None
    assert latest.values[Field.TEMPERATURE] == 18.0


@pytest.mark.parametrize("hour", [16, 17])
def test_temperature_expires_from_its_own_hour(hour: int) -> None:
    """A later wind row neither hides nor renews the last temperature."""
    temperature = record(**{f"H{hour}": "18.0", f"V{hour}": "V"})
    wind = record(MAGNITUD="81", H18="4", V18="V")
    rows = parse_measurements([temperature, wind], FIELDS)["1"]
    observed = NEWEST_HOUR.replace(hour=hour)
    expires = observed + MADRID.max_age
    latest = latest_valid(rows, expires, MADRID.max_age, needs=Field.TEMPERATURE)
    assert latest is not None
    assert latest.timestamp == observed
    assert latest.values[Field.TEMPERATURE] == 18.0
    assert (Field.WIND_SPEED in latest.values) is (hour == 17)
    after = expires + timedelta(seconds=1)
    assert latest_valid(rows, after, MADRID.max_age, needs=Field.TEMPERATURE) is None
    latest_wind = latest_valid(rows, after, MADRID.max_age)
    assert latest_wind is not None
    assert latest_wind.timestamp == NEWEST_HOUR
    assert latest_wind.values[Field.WIND_SPEED] == 4.0


def test_quantity_older_than_an_hour_is_left_out() -> None:
    """Values two hours older than the newest hour are not mixed in."""
    temperature = record(H18="9.5", V18="V")
    humidity = record(MAGNITUD="86", H16="85", V16="V")
    measurement = parse_measurements([temperature, humidity], FIELDS)["1"][0]
    assert measurement.values == {Field.TEMPERATURE: 9.5}


@pytest.mark.parametrize(
    "changes",
    [
        {"MAGNITUD": "87", "H18": "949", "V18": "V"},
        {"ESTACION": "", "H18": "9.5", "V18": "V"},
        {"MES": "13", "H18": "9.5", "V18": "V"},
        {"ANO": None, "H18": "9.5", "V18": "V"},
        {"H18": "", "V18": "V"},
        {"H18": "nan", "V18": "V"},
        {"H18": "9.5", "V18": "T"},
    ],
    ids=[
        "pressure",
        "no_station",
        "bad_month",
        "no_year",
        "empty_value",
        "nan",
        "other_flag",
    ],
)
def test_unusable_records_give_no_measurement(changes: dict[str, Any]) -> None:
    """Unmapped quantities, broken dates and values without V are skipped."""
    assert parse_measurements([record(**changes), "text"], FIELDS) == {}


@pytest.mark.parametrize(
    ("value", "expected"),
    [("12.3", 12.3), ("0", 0.0), (7, 7.0), ("", None), ("inf", None), (None, None)],
)
def test_parse_value(value: Any, expected: float | None) -> None:
    """Values arrive as text."""
    assert parse_value(value) == expected


# Integration


def test_budget_fits_three_locations() -> None:
    """Three locations at 15 minutes fit the planned budget and the sent limits."""
    requests = 3 * 60 // 15
    assert MADRID.limits.planned_per_hour >= requests
    assert MADRID.limits.per_hour >= MADRID.limits.planned_per_hour
    assert all(
        count >= requests * window / 3600
        for count, window in MADRID.limits.measurements
        if window >= 3600
    ), "the hourly limit lets the planned requests through"


async def test_registered_as_network(hass: HomeAssistant) -> None:
    """Madrid is a network of its own with one request per refresh."""
    with patch.dict(PROVIDERS, {MADRID.id: CREATE_MADRID}):
        provider = await async_create_provider(hass, MADRID.id)
    assert isinstance(provider, MadridProvider)
    assert provider.network is MADRID
    assert provider.requests_per_refresh(5) == 1
    assert provider.requests_per_refresh(0) == 0


async def test_location_in_madrid(
    hass: HomeAssistant,
    madrid: AiohttpClientMocker,
    api: Any,  # noqa: ARG001
    entity_registry: er.EntityRegistry,
) -> None:
    """Set up a location: nearest station, one request per refresh, its entities."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    result = await configure(hass, result, location(*MADRID_HOME))
    result = await configure(hass, result, {CONF_ENVIRONMENT: Environment.OPEN_BUILT})
    result = await configure(hass, result, {"next_step_id": "accept"})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Madrid"
    entry = result["result"]
    assert entry.data[CONF_NETWORK] == MADRID.id
    assert entry.options[CONF_TEMPERATURE_SENSORS] == [MADRID_NEAREST]
    assert entry.options[CONF_WIND_SENSOR] == "24", "Casa de Campo, 3.7 km"
    assert entry.options[CONF_SCAN_INTERVAL] == 15, "4 requests per hour"
    await hass.async_block_till_done()
    assert madrid.call_count == 3, "station list (CSV, live file), one refresh"

    states = {
        registry_entry.unique_id.removeprefix(f"{entry.entry_id}_"): hass.states.get(
            registry_entry.entity_id
        )
        for registry_entry in entity_registry.entities.get_entries_for_config_entry_id(
            entry.entry_id
        )
    }
    assert states["temperature"].state == "12.5"
    assert states["humidity"].state == "70.0"
    assert states["wind_speed"].state == "2.52", "0.7 m/s shown in km/h"
    assert "pressure" not in states, "station pressure is not mapped"
    assert "precipitation" not in states, "J.M.D.Centro has no rain gauge"
    assert states["temperature"].attributes[ATTR_ATTRIBUTION] == MADRID.attribution


async def test_rain_in_madrid(
    hass: HomeAssistant,
    madrid: AiohttpClientMocker,
    entity_registry: er.EntityRegistry,
) -> None:
    """Rain at a selected station gives the intensity and the rainy condition."""
    live = madrid_live()
    [rain] = [r for r in live["records"] if r["MAGNITUD"] == "89"]
    rain["H18"] = "1.2"
    madrid.clear_requests()
    madrid.get(MADRID.endpoint, json=live)
    madrid.get(STATIONS_URL, text=madrid_station_csv())
    entry = add_home_entry(
        hass, network=MADRID.id, **{CONF_TEMPERATURE_SENSORS: [rain["ESTACION"]]}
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
