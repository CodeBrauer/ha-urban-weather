"""Tests for the entities a location gets from what its network measures."""

from __future__ import annotations

import json
from dataclasses import replace
from datetime import timedelta
from typing import TYPE_CHECKING, Any
from unittest.mock import AsyncMock, patch

import pytest
from homeassistant.const import (
    ATTR_LATITUDE,
    ATTR_LONGITUDE,
    CONF_SHOW_ON_MAP,
    STATE_UNKNOWN,
    EntityCategory,
)
from homeassistant.helpers import entity_registry as er

from custom_components.urban_weather.const import (
    CONF_TEMPERATURE_SENSORS,
    CONF_WIND_SENSOR,
    DOMAIN,
    Field,
)
from custom_components.urban_weather.hub import async_get_hub
from custom_components.urban_weather.provider import Measurement, SensorProvider
from custom_components.urban_weather.providers import PROVIDERS
from custom_components.urban_weather.providers.mannheim import MANNHEIM
from custom_components.urban_weather.sensor import SENSORS

from .common import (
    MEASURED_AT,
    NEAREST_SENSOR,
    NEAREST_WIND_SENSOR,
    SECOND_SENSOR,
    add_home_entry,
    make_station,
    respond,
    with_replaced_sensor,
)
from .test_provider import FAKE_NETWORK

if TYPE_CHECKING:
    from collections.abc import Mapping
    from unittest.mock import MagicMock

    from freezegun.api import FrozenDateTimeFactory
    from homeassistant.core import HomeAssistant

    from custom_components.urban_weather.stations import Station

pytestmark = pytest.mark.usefixtures("enable_custom_integrations")

TEMPERATURE = {Field.TEMPERATURE: 20.0}
TEMPERATURE_HUMIDITY = {**TEMPERATURE, Field.HUMIDITY: 50.0}
HUMIDITY_SENSORS = {"humidity", "dew_point", "absolute_humidity"}
WIND_SENSORS = {"wind_speed", "wind_gust", "wind_direction"}
WEATHER_FROM_HUMIDITY = {"humidity", "dew_point"}
# A sensor of the fake network without a wind sensor of its own.
TEMPERATURE_SENSOR = "fake-t"
FAKE_STATION = f"station_{FAKE_NETWORK.id}_{TEMPERATURE_SENSOR}"
# The diagnostic sensors of a location with its only station.
DIAGNOSTIC = {"stations_used", "temperature_spread", "last_measurement", FAKE_STATION}
WIND_SENSOR = "fake-w"
FULL_TEMPERATURE_VALUES = {
    Field.TEMPERATURE: 20.0,
    Field.MIN_TEMPERATURE: 18.0,
    Field.MAX_TEMPERATURE: 22.0,
    Field.HUMIDITY: 50.0,
    Field.DEW_POINT: 9.0,
    Field.PRESSURE: 1013.0,
    Field.IRRADIANCE: 500.0,
}
FULL_WIND_VALUES = {
    Field.WIND_SPEED: 3.0,
    Field.WIND_GUST: 5.0,
    Field.WIND_GUST_1S: 6.0,
    Field.WIND_DIRECTION: 90.0,
    Field.WIND_GUST_DIRECTION: 100.0,
}


class ValuesProvider(SensorProvider):
    """One station of the fake network measuring exactly the given values."""

    def __init__(
        self, temperature: Mapping[str, float], wind: Mapping[str, float]
    ) -> None:
        """Set the values of the temperature and the wind sensor."""
        super().__init__(FAKE_NETWORK)
        self.values = {TEMPERATURE_SENSOR: temperature, WIND_SENSOR: wind}

    async def async_get_station_payload(self) -> dict[str, Any]:
        """Return an empty payload."""
        return {}

    def build_stations(self, payload: dict[str, Any]) -> list[Station]:  # noqa: ARG002
        """Return the station with sensors that measure what the values name."""
        station = make_station("fake", 500, wind=True)
        return [
            replace(
                station,
                temperature_sensor=replace(
                    station.temperature_sensor,
                    parameters=frozenset(self.values[TEMPERATURE_SENSOR]),
                ),
                wind_sensor=replace(
                    station.wind_sensor, parameters=frozenset(self.values[WIND_SENSOR])
                ),
            )
        ]

    async def async_get_measurements(self, sensor_id: str) -> list[Measurement]:
        """Return the values of the sensor."""
        return await respond(self.values)(sensor_id)


async def set_up_fake(
    hass: HomeAssistant,
    temperature: Mapping[str, float],
    wind: Mapping[str, float] | None = None,
) -> str:
    """Set up a location on the fake network and return its entry id."""
    provider = ValuesProvider(temperature, wind or {})
    entry = add_home_entry(
        hass,
        network=FAKE_NETWORK.id,
        **{
            CONF_TEMPERATURE_SENSORS: [TEMPERATURE_SENSOR],
            CONF_WIND_SENSOR: WIND_SENSOR if wind else None,
        },
    )
    with patch.dict(PROVIDERS, {FAKE_NETWORK.id: AsyncMock(return_value=provider)}):
        assert await hass.config_entries.async_setup(entry.entry_id)
    return entry.entry_id


def sensor_keys(entity_registry: er.EntityRegistry, entry_id: str) -> set[str]:
    """Return the keys of the sensors of a location."""
    prefix = f"{entry_id}_"
    return {
        entity.unique_id.removeprefix(prefix)
        for entity in er.async_entries_for_config_entry(entity_registry, entry_id)
        if entity.domain == "sensor"
    }


def weather_attributes(
    hass: HomeAssistant, entity_registry: er.EntityRegistry, entry_id: str
) -> dict[str, Any]:
    """Return the attributes of the weather entity of a location."""
    entity_id = entity_registry.async_get_entity_id(
        "weather", DOMAIN, f"{entry_id}_weather"
    )
    return dict(hass.states.get(entity_id).attributes)


async def test_temperature_only(
    hass: HomeAssistant, entity_registry: er.EntityRegistry
) -> None:
    """A network that only measures temperature gets no derived values."""
    entry_id = await set_up_fake(hass, TEMPERATURE)
    assert sensor_keys(entity_registry, entry_id) == {"temperature", *DIAGNOSTIC}
    attributes = weather_attributes(hass, entity_registry, entry_id)
    assert attributes["temperature"] == 20.0
    assert not {"humidity", "dew_point", "apparent_temperature"} & attributes.keys()


async def test_temperature_and_humidity(
    hass: HomeAssistant,
    entity_registry: er.EntityRegistry,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Humidity brings dew point and absolute humidity, nothing else is derived."""
    freezer.move_to(MEASURED_AT)
    entry_id = await set_up_fake(hass, TEMPERATURE_HUMIDITY)
    assert sensor_keys(entity_registry, entry_id) == {
        "temperature",
        *HUMIDITY_SENSORS,
        *DIAGNOSTIC,
    }
    attributes = weather_attributes(hass, entity_registry, entry_id)
    assert attributes.keys() >= WEATHER_FROM_HUMIDITY
    assert "apparent_temperature" not in attributes, "needs wind"
    entity_id = entity_registry.async_get_entity_id(
        "weather", DOMAIN, f"{entry_id}_weather"
    )
    assert hass.states.get(entity_id).state == STATE_UNKNOWN, "no irradiance, no sun"


async def test_wind_alone_does_not_create_apparent_temperature(
    hass: HomeAssistant, entity_registry: er.EntityRegistry
) -> None:
    """Apparent temperature needs humidity as well as wind speed."""
    entry_id = await set_up_fake(hass, TEMPERATURE, {Field.WIND_SPEED: 3.0})
    assert "apparent_temperature" not in sensor_keys(entity_registry, entry_id)


@pytest.mark.parametrize(
    ("wind", "gust"),
    [
        ({Field.WIND_SPEED: 3.0}, False),
        ({Field.WIND_SPEED: 3.0, Field.WIND_GUST: 5.0}, True),
        ({Field.WIND_SPEED: 3.0, Field.WIND_GUST_1S: 6.0}, True),
    ],
)
async def test_wind_gust_needs_a_gust_field(
    hass: HomeAssistant,
    entity_registry: er.EntityRegistry,
    wind: dict[str, float],
    *,
    gust: bool,
) -> None:
    """Wind speed alone does not create the gust sensor."""
    entry_id = await set_up_fake(hass, TEMPERATURE_HUMIDITY, wind)
    keys = sensor_keys(entity_registry, entry_id)
    assert ("wind_gust" in keys) is gust
    assert "apparent_temperature" in keys
    assert not {"wind_direction", "wind_gust_direction"} & keys


async def test_wind_of_a_temperature_station_creates_no_wind_sensors(
    hass: HomeAssistant, entity_registry: er.EntityRegistry
) -> None:
    """Wind is only read from the wind station, so only it creates wind sensors."""
    entry_id = await set_up_fake(hass, {**TEMPERATURE_HUMIDITY, **FULL_WIND_VALUES})
    keys = sensor_keys(entity_registry, entry_id)
    assert not {*WIND_SENSORS, "wind_gust_direction"} & keys, "no wind station"
    assert "apparent_temperature" not in keys, "needs the wind station's speed"
    assert keys >= {"temperature", *HUMIDITY_SENSORS}


async def test_gust_of_a_temperature_station_creates_no_gust_sensor(
    hass: HomeAssistant, entity_registry: er.EntityRegistry
) -> None:
    """A wind station without gusts gets no gust sensor from a temperature station."""
    entry_id = await set_up_fake(
        hass, {**TEMPERATURE_HUMIDITY, Field.WIND_GUST: 5.0}, {Field.WIND_SPEED: 3.0}
    )
    keys = sensor_keys(entity_registry, entry_id)
    assert {"wind_speed", "apparent_temperature"} <= keys
    assert "wind_gust" not in keys


async def test_humidity_of_the_wind_station_creates_no_humidity_sensors(
    hass: HomeAssistant, entity_registry: er.EntityRegistry
) -> None:
    """Humidity is only combined from the temperature stations."""
    entry_id = await set_up_fake(
        hass, TEMPERATURE, {Field.WIND_SPEED: 3.0, Field.HUMIDITY: 50.0}
    )
    keys = sensor_keys(entity_registry, entry_id)
    assert not {*HUMIDITY_SENSORS, "apparent_temperature"} & keys
    assert "wind_speed" in keys


@pytest.mark.parametrize(
    ("values", "humidity"), [(TEMPERATURE, False), (TEMPERATURE_HUMIDITY, True)]
)
async def test_attributes_name_only_what_is_measured(
    hass: HomeAssistant,
    entity_registry: er.EntityRegistry,
    values: dict[str, float],
    *,
    humidity: bool,
) -> None:
    """The temperature sensor lists humidity only if the network measures it."""
    entry_id = await set_up_fake(hass, values)
    entity_id = entity_registry.async_get_entity_id(
        "sensor", DOMAIN, f"{entry_id}_temperature"
    )
    attributes = hass.states.get(entity_id).attributes
    assert set(attributes["stations"]["fake"]) == {
        "temperature",
        "distance_km",
        "timestamp",
        *(["humidity"] if humidity else []),
    }
    assert ("humidity_uncorrected" in attributes) is humidity
    station = entity_registry.async_get_entity_id(
        "sensor", DOMAIN, f"{entry_id}_{FAKE_STATION}"
    )
    assert ("humidity" in hass.states.get(station).attributes) is humidity
    assert "sensor_height_m" not in hass.states.get(station).attributes


@pytest.mark.parametrize(
    ("temperature", "rain", "condition"),
    [
        (1, 0.2, "rainy"),
        (0, 0.2, STATE_UNKNOWN),
        (-1, 0.2, STATE_UNKNOWN),
        (2, 0, STATE_UNKNOWN),
    ],
)
async def test_measured_rain_at_night(
    hass: HomeAssistant,
    entity_registry: er.EntityRegistry,
    temperature: float,
    rain: float,
    condition: str,
) -> None:
    """Only precipitation above freezing overrides unknown cloudiness."""
    with patch("custom_components.urban_weather.weather.elevation", return_value=-10):
        entry_id = await set_up_fake(
            hass, {Field.TEMPERATURE: temperature, Field.PRECIPITATION: rain}
        )
        weather = entity_registry.async_get_entity_id(
            "weather", DOMAIN, f"{entry_id}_weather"
        )
        assert hass.states.get(weather).state == condition


async def test_full_mannheim_set(
    hass: HomeAssistant, api: MagicMock, entity_registry: er.EntityRegistry
) -> None:
    """Mannheim creates only sensors supported by its stations."""
    api.async_get_measurements.side_effect = respond(
        {NEAREST_SENSOR: FULL_TEMPERATURE_VALUES, NEAREST_WIND_SENSOR: FULL_WIND_VALUES}
    )
    entry = add_home_entry(
        hass,
        **{
            CONF_TEMPERATURE_SENSORS: [NEAREST_SENSOR],
            CONF_WIND_SENSOR: NEAREST_WIND_SENSOR,
        },
    )
    assert await hass.config_entries.async_setup(entry.entry_id)
    assert sensor_keys(entity_registry, entry.entry_id) == {
        *(
            s.key
            for s in SENSORS
            if s.key not in {"precipitation", "pm1", "pm25", "pm10", "illuminance"}
        ),
        f"station_{MANNHEIM.id}_{NEAREST_SENSOR}",
    }, "a station sensor for the temperature station, none for the wind station"
    attributes = weather_attributes(hass, entity_registry, entry.entry_id)
    assert {
        "apparent_temperature",
        "dew_point",
        "humidity",
        "pressure",
        "wind_speed",
        "wind_gust_speed",
        "wind_bearing",
    } <= attributes.keys()


async def test_station_sensors_follow_the_selection(
    hass: HomeAssistant, api: MagicMock, entity_registry: er.EntityRegistry
) -> None:
    """Each selected station gets a diagnostic sensor; deselected ones are removed."""
    api.async_get_measurements.side_effect = respond(
        {
            NEAREST_SENSOR: {Field.TEMPERATURE: 12.0, Field.HUMIDITY: 60.0},
            SECOND_SENSOR: {Field.TEMPERATURE: 13.0},
        }
    )
    entry = add_home_entry(
        hass, **{CONF_TEMPERATURE_SENSORS: [NEAREST_SENSOR, SECOND_SENSOR]}
    )
    assert await hass.config_entries.async_setup(entry.entry_id)
    nearest = f"{entry.entry_id}_station_{MANNHEIM.id}_{NEAREST_SENSOR}"
    second = f"{entry.entry_id}_station_{MANNHEIM.id}_{SECOND_SENSOR}"
    entity_id = entity_registry.async_get_entity_id("sensor", DOMAIN, nearest)
    registry_entry = entity_registry.async_get(entity_id)
    assert registry_entry.entity_category is EntityCategory.DIAGNOSTIC
    assert registry_entry.disabled_by is None, "enabled by default"
    state = hass.states.get(entity_id)
    assert float(state.state) == 12.0
    assert "Temperature" in state.name
    assert "2507LH096" in state.name, "named after the station"
    assert state.attributes["used"] is True
    assert state.attributes["humidity"] == 60.0
    assert state.attributes["distance_km"] == 0.44
    assert not {ATTR_LATITUDE, ATTR_LONGITUDE} & state.attributes.keys()
    assert entity_registry.async_get_entity_id("sensor", DOMAIN, second)

    hass.config_entries.async_update_entry(
        entry,
        options={
            **entry.options,
            CONF_TEMPERATURE_SENSORS: [NEAREST_SENSOR],
            CONF_SHOW_ON_MAP: True,
        },
    )
    assert await hass.config_entries.async_reload(entry.entry_id)
    assert entity_registry.async_get_entity_id("sensor", DOMAIN, nearest)
    station = entry.runtime_data.stations[0]
    attributes = hass.states.get(entity_id).attributes
    assert attributes[ATTR_LATITUDE] == station.latitude
    assert attributes[ATTR_LONGITUDE] == station.longitude
    assert entity_registry.async_get_entity_id("sensor", DOMAIN, second) is None, (
        "the sensor of a deselected station is removed from the registry"
    )

    hass.config_entries.async_update_entry(
        entry, options={**entry.options, CONF_SHOW_ON_MAP: False}
    )
    assert await hass.config_entries.async_reload(entry.entry_id)
    attributes = hass.states.get(entity_id).attributes
    assert not {ATTR_LATITUDE, ATTR_LONGITUDE} & attributes.keys()


async def test_station_sensor_kept_when_the_hardware_is_replaced(
    hass: HomeAssistant,
    api: MagicMock,
    freezer: FrozenDateTimeFactory,
    entity_registry: er.EntityRegistry,
) -> None:
    """The entity of the station keeps its id and customisations."""
    api.async_get_measurements.side_effect = respond(
        {
            SECOND_SENSOR: {Field.TEMPERATURE: 13.0},
            "new": {Field.TEMPERATURE: 14.0},
        }
    )
    entry = add_home_entry(hass, **{CONF_TEMPERATURE_SENSORS: [SECOND_SENSOR]})
    assert await hass.config_entries.async_setup(entry.entry_id)
    prefix = f"{entry.entry_id}_station_{MANNHEIM.id}_"
    entity_id = entity_registry.async_get_entity_id(
        "sensor", DOMAIN, f"{prefix}{SECOND_SENSOR}"
    )
    entity_registry.async_update_entity(
        entity_id, new_entity_id="sensor.balcony", name="Balcony"
    )

    api.async_get_sensors_payload.return_value = with_replaced_sensor(
        SECOND_SENSOR, "new"
    )
    freezer.tick(timedelta(days=1))
    assert await hass.config_entries.async_reload(entry.entry_id)
    registry_entry = entity_registry.async_get("sensor.balcony")
    assert registry_entry is not None, "the entity was removed with the old sensor"
    assert registry_entry.unique_id == f"{prefix}new"
    assert registry_entry.name == "Balcony"
    assert float(hass.states.get("sensor.balcony").state) == 14.0


async def test_six_station_checks_fit_state_attributes(
    hass: HomeAssistant, api: MagicMock, entity_registry: er.EntityRegistry
) -> None:
    """A partial refresh explains all six selections without a large state."""
    hub = await async_get_hub(hass, MANNHEIM.id)
    ids = [
        s.temperature_sensor_id
        for s in await hub.async_get_stations()
        if s.temperature_sensor
    ][:6]
    values = dict.fromkeys(ids, FULL_TEMPERATURE_VALUES)
    values[ids[0]] = {Field.TEMPERATURE: 120.0}
    api.async_get_measurements.side_effect = respond(values)
    entry = add_home_entry(hass, **{CONF_TEMPERATURE_SENSORS: ids})
    assert await hass.config_entries.async_setup(entry.entry_id)
    combined = entity_registry.async_get_entity_id(
        "sensor", DOMAIN, f"{entry.entry_id}_temperature"
    )
    state = hass.states.get(combined)
    assert "station_checks" in state.state_info["unrecorded_attributes"]
    attributes = dict(state.attributes)
    checks = attributes["station_checks"]
    assert len(checks) == 6
    assert checks[0]["reason"] == "implausible"
    assert type(checks[0]["reason"]) is str, "templates would show an enum's repr"
    assert checks[0]["temperature"] == 120
    assert len(json.dumps(attributes).encode()) < 4096


async def test_station_check_after_a_change_of_the_temperature_sensor(
    hass: HomeAssistant, api: MagicMock, entity_registry: er.EntityRegistry
) -> None:
    """A selected sensor that is only its station's wind sensor now is not unlisted."""
    api.async_get_measurements.side_effect = respond({NEAREST_SENSOR: TEMPERATURE})
    entry = add_home_entry(hass, **{CONF_TEMPERATURE_SENSORS: [NEAREST_WIND_SENSOR]})
    assert await hass.config_entries.async_setup(entry.entry_id)
    combined = entity_registry.async_get_entity_id(
        "sensor", DOMAIN, f"{entry.entry_id}_temperature"
    )
    attributes = hass.states.get(combined).attributes
    [check] = attributes["station_checks"]
    assert [check["code"]] == list(attributes["stations"])
    assert "reason" not in check, "the station is used"
    assert check["temperature"] == 20.0


async def test_station_sensor_without_a_reading(
    hass: HomeAssistant, api: MagicMock, entity_registry: er.EntityRegistry
) -> None:
    """A station without a current reading is unknown and not used."""
    api.async_get_measurements.side_effect = respond(
        {NEAREST_SENSOR: {Field.TEMPERATURE: 12.0}, SECOND_SENSOR: {}}
    )
    entry = add_home_entry(
        hass, **{CONF_TEMPERATURE_SENSORS: [NEAREST_SENSOR, SECOND_SENSOR]}
    )
    assert await hass.config_entries.async_setup(entry.entry_id)
    entity_id = entity_registry.async_get_entity_id(
        "sensor", DOMAIN, f"{entry.entry_id}_station_{MANNHEIM.id}_{SECOND_SENSOR}"
    )
    state = hass.states.get(entity_id)
    assert state.state == STATE_UNKNOWN
    assert state.attributes["used"] is False
    assert state.attributes["timestamp"] is None
    combined = entity_registry.async_get_entity_id(
        "sensor", DOMAIN, f"{entry.entry_id}_temperature"
    )
    checks = hass.states.get(combined).attributes["station_checks"]
    assert checks[0]["deviation_k"] == 0
    assert checks[0]["name"] == "Seckenheim"
    assert checks[1]["reason"] == "missing"
    assert "temperature" not in checks[1]


async def test_station_missing_from_the_list_keeps_its_sensor(
    hass: HomeAssistant, api: MagicMock, entity_registry: er.EntityRegistry
) -> None:
    """A selected station the station list lacks right now keeps its registry entry."""
    api.async_get_measurements.side_effect = respond({NEAREST_SENSOR: TEMPERATURE})
    entry = add_home_entry(
        hass, **{CONF_TEMPERATURE_SENSORS: [NEAREST_SENSOR, "unlisted"]}
    )
    unlisted, deselected = (
        entity_registry.async_get_or_create(
            "sensor",
            DOMAIN,
            f"{entry.entry_id}_station_{MANNHEIM.id}_{sensor_id}",
            config_entry=entry,
        )
        for sensor_id in ("unlisted", SECOND_SENSOR)
    )
    assert await hass.config_entries.async_setup(entry.entry_id)
    assert entity_registry.async_get(unlisted.entity_id), (
        "the sensor of a selected station must survive while the list lacks it"
    )
    assert entity_registry.async_get(deselected.entity_id) is None
    combined = entity_registry.async_get_entity_id(
        "sensor", DOMAIN, f"{entry.entry_id}_temperature"
    )
    checks = hass.states.get(combined).attributes["station_checks"]
    assert checks[-1]["reason"] == "unlisted"
    assert type(checks[-1]["reason"]) is str, "templates would show an enum's repr"
    assert checks[-1]["code"] == "unlisted"
