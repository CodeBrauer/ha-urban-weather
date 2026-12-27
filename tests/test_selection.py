"""Tests for the request budget of a station selection."""

from __future__ import annotations

import json
from pathlib import Path
from typing import TYPE_CHECKING
from unittest.mock import MagicMock

import pytest
from homeassistant.config_entries import ConfigEntryDisabler

from custom_components.urban_weather import selection as selection_module
from custom_components.urban_weather.const import (
    CONF_TEMPERATURE_SENSORS,
    NO_WIND_SENSOR,
    UNNAMED_FIELDS,
    Environment,
    Field,
)
from custom_components.urban_weather.hub import requests_per_hour
from custom_components.urban_weather.selection import (
    MAX_UNBROKEN_CHARS,
    NO_BREAK_SPACE,
    StationSelection,
    keep_together,
)

from .common import (
    HOME,
    WIND_PARAMETERS,
    add_location,
    make_station,
    mannheim_provider,
)

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant

INTEGRATION_DIR = Path(selection_module.__file__).parent
WIND = "s0-w"
STATIONS = [make_station(f"s{i}", 400 + i * 100, wind=i == 0) for i in range(7)]


def sensor_ids(count: int) -> list[str]:
    """Return the temperature sensor ids of the nearest stations."""
    return [f"s{i}-t" for i in range(count)]


def make_selection(
    hass: HomeAssistant,
    stations: list | None = None,
    *,
    entry_id: str | None = None,
    min_interval: int = 15,
) -> StationSelection:
    """Return the selection for HOME (the hub is only needed for wind options)."""
    return StationSelection(
        hass,
        MagicMock(
            provider=mannheim_provider(), area=None, allow_unlimited_requests=False
        ),
        STATIONS if stations is None else stations,
        (*HOME, 3000.0, Environment.OPEN_BUILT),
        entry_id=entry_id,
        min_interval=min_interval,
    )


@pytest.mark.parametrize(
    ("sensors", "interval", "expected"), [(7, 20, 21), (5, 15, 20), (1, 30, 2)]
)
def test_requests_per_hour(sensors: int, interval: int, expected: int) -> None:
    """Each sensor is requested once per interval."""
    assert requests_per_hour(sensors, interval) == expected


async def test_planned_requests_count_wind_sensor(hass: HomeAssistant) -> None:
    """The wind sensor costs requests like a temperature sensor."""
    selection = make_selection(hass)
    assert selection.planned_requests(4, WIND, 15) == 20
    assert selection.planned_requests(4, NO_WIND_SENSOR, 15) == 16


async def test_planned_requests_include_other_locations(hass: HomeAssistant) -> None:
    """Other enabled locations share the budget; disabled ones do not."""
    add_location(hass, 4, 15)
    add_location(hass, 6, 10, disabled_by=ConfigEntryDisabler.USER)
    selection = make_selection(hass)
    assert selection.others == 20
    assert selection.planned_requests(1, NO_WIND_SENSOR, 30) == 22


async def test_planned_requests_exclude_reconfigured_location(
    hass: HomeAssistant,
) -> None:
    """When editing a location, its current options are not counted twice."""
    own = add_location(hass, 4, 15)
    assert make_selection(hass, entry_id=own.entry_id).others == 0


@pytest.mark.parametrize(
    ("count", "wind", "min_interval", "expected"),
    [
        (4, WIND, 15, 15),  # 5 sensors: 20/h
        (6, WIND, 15, 15),  # 7 sensors: 28/h
        (1, NO_WIND_SENSOR, 15, 15),  # 10 min would fit but is below the minimum
        (1, NO_WIND_SENSOR, 10, 10),
    ],
)
async def test_fitting_interval(
    hass: HomeAssistant, count: int, wind: str, min_interval: int, expected: int
) -> None:
    """The shortest allowed interval within 28 requests per hour is used."""
    selection = make_selection(hass, min_interval=min_interval)
    assert selection.fitting_interval(count, wind) == expected


async def test_no_fitting_interval_when_others_use_the_budget(
    hass: HomeAssistant,
) -> None:
    """Two locations using 25 of 28 requests leave room for one sensor only."""
    add_location(hass, 6, 20)
    add_location(hass, 1, 30)
    selection = make_selection(hass)
    assert selection.fitting_interval(1, NO_WIND_SENSOR) == 20
    assert selection.fitting_interval(1, WIND) is None
    assert selection.max_stations(NO_WIND_SENSOR) == 1
    assert selection.max_stations(WIND) == 0


@pytest.mark.parametrize(
    ("interval", "expected"),
    [(None, 6), (15, 6), (10, 3)],
)
async def test_max_stations(
    hass: HomeAssistant, interval: int | None, expected: int
) -> None:
    """Stations that fit with wind: any interval (capped at 6) or a fixed one."""
    assert make_selection(hass).max_stations(WIND, interval) == expected


async def test_selection_without_hourly_limit(hass: HomeAssistant) -> None:
    """Even with the usual budget spent, setup keeps 15 min and caps stations at 15."""
    add_location(hass, 6, 15)
    stations = [make_station(f"s{i}", 400 + i * 100, wind=i == 0) for i in range(16)]
    selection = make_selection(hass, stations)
    selection.preview_request_limit(allow=True)
    assert selection.validate(sensor_ids(15), WIND) == {}
    assert selection.validate(sensor_ids(16), WIND) == {
        CONF_TEMPERATURE_SENSORS: "too_many_unlimited_stations"
    }
    placeholders = await selection.async_placeholders(sensor_ids(15), WIND)
    assert placeholders["interval"] == "15"
    assert placeholders["request_count"] == "92"
    payload = await selection.async_map_payload(sensor_ids(15), WIND)
    assert payload["budget"]["per_hour"] is None
    assert payload["budget"]["max_stations"] == 15
    assert payload["budget"]["requests"] == list(range(17))


@pytest.mark.parametrize(
    ("language", "short", "values"),
    [
        ("en", "humidity, rain, PM2.5", "humidity, precipitation, PM2.5"),
        ("de", "Feuchte, Regen, PM2,5", "Luftfeuchte, Niederschlag, PM2,5"),
    ],
)
async def test_measured_values_in_list_and_map(
    hass: HomeAssistant, language: str, short: str, values: str
) -> None:
    """Wind has its own choice; parameters without a sensor are left out."""
    hass.config.language = language
    more = frozenset(
        {
            *(Field.PM25, Field.PRECIPITATION, Field.HUMIDITY, Field.TEMPERATURE),
            *(Field.MAX_TEMPERATURE, Field.DEW_POINT, "batteryVoltage"),
            *WIND_PARAMETERS,
        }
    )
    stations = [
        make_station("more", 400, parameters=more),
        make_station("plain", 500, parameters=frozenset({Field.TEMPERATURE})),
    ]
    selection = make_selection(hass, stations)

    schema = await selection.async_list_schema(["more-t"], NO_WIND_SENSOR)
    options = schema.schema[CONF_TEMPERATURE_SENSORS].config["options"]
    more_label, plain_label = [option["label"] for option in options]
    short = short.replace(" ", NO_BREAK_SPACE)
    assert more_label.endswith(f" · {short}")
    assert plain_label.endswith(selection.translate("environment_short", "open_built"))
    assert short in selection.recommendation_list()

    payload = await selection.async_map_payload(["more-t"], NO_WIND_SENSOR)
    more_values, plain_values = [station["values"] for station in payload["stations"]]
    assert ", ".join(payload["value_names"][value] for value in more_values) == values
    assert plain_values == []


@pytest.mark.parametrize(
    "file", ["strings.json", "translations/en.json", "translations/de.json"]
)
def test_every_measured_value_has_a_name(file: str) -> None:
    """A new field needs a name for the station list and the map."""
    texts = json.loads((INTEGRATION_DIR / file).read_text("utf-8"))
    for selector in ("station_value", "station_value_short"):
        names = texts["selector"][selector]["options"]
        assert set(names) == set(Field) - UNNAMED_FIELDS, selector


def test_long_text_can_wrap() -> None:
    """A text wider than a phone would run out of the dialog without line breaks."""
    longest = "a " * (MAX_UNBROKEN_CHARS // 2)
    assert " " not in keep_together(longest)
    assert keep_together(f"{longest}a") == f"{longest}a"


async def test_request_count_with_hourly_limit(hass: HomeAssistant) -> None:
    """Digits only, so the text around them decides the language."""
    placeholders = await make_selection(hass).async_placeholders(sensor_ids(2), WIND)
    assert placeholders["request_count"] == "12/28"


async def test_map_counts_one_request_per_sensor(hass: HomeAssistant) -> None:
    """The map page gets the cost per refresh of up to 6 stations and wind."""
    payload = await make_selection(hass).async_map_payload(sensor_ids(1), WIND)
    assert payload["budget"]["requests"] == list(range(8))


@pytest.mark.parametrize(
    ("selected", "wind", "interval", "expected"),
    [
        ([], WIND, None, {CONF_TEMPERATURE_SENSORS: "no_station_selected"}),
        (["unknown-t"], WIND, None, {"base": "unknown_station"}),
        (sensor_ids(2), "unknown-w", None, {"base": "unknown_station"}),
        (
            sensor_ids(7),
            NO_WIND_SENSOR,
            None,
            {CONF_TEMPERATURE_SENSORS: "too_many_stations"},
        ),
        (sensor_ids(6), WIND, 10, {"base": "over_budget"}),
        (sensor_ids(4), WIND, None, {}),
        (sensor_ids(6), NO_WIND_SENSOR, 15, {}),
    ],
    ids=[
        "empty",
        "unknown_temperature_sensor",
        "unknown_wind_sensor",
        "too_many",
        "over_budget",
        "valid_auto_interval",
        "valid_fixed_interval",
    ],
)
async def test_validate(
    hass: HomeAssistant,
    selected: list[str],
    wind: str,
    interval: int | None,
    expected: dict[str, str],
) -> None:
    """Form errors of a selection."""
    assert make_selection(hass).validate(selected, wind, interval) == expected


async def test_recommendation_fits_budget(hass: HomeAssistant) -> None:
    """The recommended station and wind sensor fit an otherwise empty budget."""
    selection = make_selection(hass)
    assert selection.recommended_sensor_ids() == ["s0-t"]
    assert selection.recommended_wind_sensor_id() == WIND
    assert selection.recommendation_fits()


async def test_recommendation_does_not_fit_used_budget(hass: HomeAssistant) -> None:
    """Station + wind need 4 requests per hour at least, only 3 are left."""
    add_location(hass, 6, 20)
    add_location(hass, 1, 30)
    assert not make_selection(hass).recommendation_fits()


async def test_fitting_choice_is_the_recommendation_if_it_fits(
    hass: HomeAssistant,
) -> None:
    """With the budget free the recommendation is taken as is."""
    selection = make_selection(hass)
    assert selection.fitting_choice() == (["s0-t"], WIND)
    assert not selection.budget_used()


async def test_fitting_choice_drops_wind_first(hass: HomeAssistant) -> None:
    """3 requests left: the station fits, the wind station does not."""
    add_location(hass, 6, 20)
    add_location(hass, 1, 30)
    selection = make_selection(hass)
    assert selection.fitting_choice() == (["s0-t"], NO_WIND_SENSOR)
    assert not selection.budget_used()


async def test_fitting_choice_cuts_stations(hass: HomeAssistant) -> None:
    """4 requests left: 1 of 4 recommended stations and wind fit at 30 min."""
    add_location(hass, 5, 15)  # 6 sensors every 15 min: 24 of 28
    far = [make_station(f"s{i}", 1500 + i * 100, wind=i == 0) for i in range(5)]
    selection = make_selection(hass, far)
    assert len(selection.recommended_sensor_ids()) == 4
    assert selection.fitting_choice() == (["s0-t"], WIND)


async def test_budget_used(hass: HomeAssistant) -> None:
    """Another location using 42 of 28 requests leaves no room for one station."""
    add_location(hass, 6, 10)
    selection = make_selection(hass)
    assert selection.budget_used()
    assert selection.fitting_choice() == ([], NO_WIND_SENSOR)
    assert selection.budget_used_placeholders() == {
        "network": mannheim_provider().network.name,
        "others": "42",
        "budget": "28",
    }


async def test_no_recommendation_without_stations(hass: HomeAssistant) -> None:
    """Without stations there is nothing to recommend or fit."""
    selection = make_selection(hass, [])
    assert selection.recommended_sensor_ids() == []
    assert selection.recommended_wind_sensor_id() == NO_WIND_SENSOR
    assert not selection.recommendation_fits()
