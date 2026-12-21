"""Sensors for the combined values of a location."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import (
    ATTR_LATITUDE,
    ATTR_LONGITUDE,
    CONF_SHOW_ON_MAP,
    DEGREE,
    LIGHT_LUX,
    PERCENTAGE,
    EntityCategory,
    UnitOfDensity,
    UnitOfIrradiance,
    UnitOfPressure,
    UnitOfSpeed,
    UnitOfTemperature,
    UnitOfVolumetricFlux,
)
from homeassistant.helpers import entity_registry as er

from .aggregation import Exclusion
from .const import CONF_TEMPERATURE_SENSORS, Field
from .entity import UrbanWeatherEntity
from .hub import ExtraNetwork

if TYPE_CHECKING:
    from collections.abc import Callable
    from datetime import datetime

    from homeassistant.core import HomeAssistant
    from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

    from .aggregation import Estimate, StationReading
    from .coordinator import ClimateCoordinator, UrbanWeatherConfigEntry
    from .hub import ClimateHub
    from .stations import Station

PARALLEL_UPDATES = 0
UNIT_KELVIN_DIFFERENCE = "K"
STATION_KEY_PREFIX = "station"


@dataclass(frozen=True, kw_only=True)
class ClimateSensorDescription(SensorEntityDescription):
    """Describes a combined value."""

    value_fn: Callable[[Estimate], float | int | datetime | None]
    available_fn: Callable[[ClimateCoordinator], bool] = lambda _: True


def _provides(*fields: Field) -> Callable[[ClimateCoordinator], bool]:
    return lambda coordinator: all(coordinator.provides(field) for field in fields)


SENSORS: tuple[ClimateSensorDescription, ...] = (
    ClimateSensorDescription(
        key="temperature",
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        suggested_display_precision=1,
        value_fn=lambda e: e.temperature,
    ),
    ClimateSensorDescription(
        key="min_temperature",
        translation_key="min_temperature",
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        suggested_display_precision=1,
        entity_registry_enabled_default=False,
        value_fn=lambda e: e.min_temperature,
        available_fn=_provides(Field.MIN_TEMPERATURE),
    ),
    ClimateSensorDescription(
        key="max_temperature",
        translation_key="max_temperature",
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        suggested_display_precision=1,
        entity_registry_enabled_default=False,
        value_fn=lambda e: e.max_temperature,
        available_fn=_provides(Field.MAX_TEMPERATURE),
    ),
    ClimateSensorDescription(
        key="humidity",
        device_class=SensorDeviceClass.HUMIDITY,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=PERCENTAGE,
        suggested_display_precision=0,
        value_fn=lambda e: e.humidity,
        available_fn=_provides(Field.HUMIDITY),
    ),
    ClimateSensorDescription(
        key="dew_point",
        translation_key="dew_point",
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        suggested_display_precision=1,
        value_fn=lambda e: e.dew_point,
        available_fn=_provides(Field.HUMIDITY),
    ),
    ClimateSensorDescription(
        key="absolute_humidity",
        device_class=SensorDeviceClass.ABSOLUTE_HUMIDITY,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfDensity.GRAMS_PER_CUBIC_METER,
        suggested_display_precision=1,
        value_fn=lambda e: e.absolute_humidity,
        available_fn=_provides(Field.HUMIDITY),
    ),
    ClimateSensorDescription(
        key="apparent_temperature",
        translation_key="apparent_temperature",
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        suggested_display_precision=1,
        value_fn=lambda e: e.apparent_temperature,
        available_fn=_provides(Field.HUMIDITY, Field.WIND_SPEED),
    ),
    ClimateSensorDescription(
        key="pressure",
        device_class=SensorDeviceClass.ATMOSPHERIC_PRESSURE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfPressure.HPA,
        suggested_display_precision=0,
        value_fn=lambda e: e.pressure,
        available_fn=_provides(Field.PRESSURE),
    ),
    ClimateSensorDescription(
        key="precipitation",
        device_class=SensorDeviceClass.PRECIPITATION_INTENSITY,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfVolumetricFlux.MILLIMETERS_PER_HOUR,
        suggested_display_precision=2,
        value_fn=lambda e: e.precipitation,
        available_fn=_provides(Field.PRECIPITATION),
    ),
    ClimateSensorDescription(
        key="illuminance",
        device_class=SensorDeviceClass.ILLUMINANCE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=LIGHT_LUX,
        suggested_display_precision=0,
        value_fn=lambda e: e.illuminance,
        available_fn=_provides(Field.ILLUMINANCE),
    ),
    ClimateSensorDescription(
        key="pm1",
        device_class=SensorDeviceClass.PM1,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfDensity.MICROGRAMS_PER_CUBIC_METER,
        suggested_display_precision=1,
        value_fn=lambda e: e.pm1,
        available_fn=_provides(Field.PM1),
    ),
    ClimateSensorDescription(
        key="pm25",
        device_class=SensorDeviceClass.PM25,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfDensity.MICROGRAMS_PER_CUBIC_METER,
        suggested_display_precision=1,
        value_fn=lambda e: e.pm25,
        available_fn=_provides(Field.PM25),
    ),
    ClimateSensorDescription(
        key="pm10",
        device_class=SensorDeviceClass.PM10,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfDensity.MICROGRAMS_PER_CUBIC_METER,
        suggested_display_precision=1,
        value_fn=lambda e: e.pm10,
        available_fn=_provides(Field.PM10),
    ),
    ClimateSensorDescription(
        key="irradiance",
        translation_key="irradiance",
        device_class=SensorDeviceClass.IRRADIANCE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfIrradiance.WATTS_PER_SQUARE_METER,
        suggested_display_precision=0,
        value_fn=lambda e: e.irradiance,
        available_fn=_provides(Field.IRRADIANCE),
    ),
    ClimateSensorDescription(
        key="wind_speed",
        device_class=SensorDeviceClass.WIND_SPEED,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfSpeed.METERS_PER_SECOND,
        suggested_unit_of_measurement=UnitOfSpeed.KILOMETERS_PER_HOUR,
        suggested_display_precision=1,
        value_fn=lambda e: e.wind_speed,
        available_fn=_provides(Field.WIND_SPEED),
    ),
    ClimateSensorDescription(
        key="wind_gust",
        translation_key="wind_gust",
        device_class=SensorDeviceClass.WIND_SPEED,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfSpeed.METERS_PER_SECOND,
        suggested_unit_of_measurement=UnitOfSpeed.KILOMETERS_PER_HOUR,
        suggested_display_precision=1,
        value_fn=lambda e: e.wind_gust,
        available_fn=lambda coordinator: (
            coordinator.provides(Field.WIND_GUST)
            or coordinator.provides(Field.WIND_GUST_1S)
        ),
    ),
    ClimateSensorDescription(
        key="wind_direction",
        device_class=SensorDeviceClass.WIND_DIRECTION,
        state_class=SensorStateClass.MEASUREMENT_ANGLE,
        native_unit_of_measurement=DEGREE,
        suggested_display_precision=0,
        value_fn=lambda e: e.wind_direction,
        available_fn=_provides(Field.WIND_DIRECTION),
    ),
    ClimateSensorDescription(
        key="wind_gust_direction",
        translation_key="wind_gust_direction",
        device_class=SensorDeviceClass.WIND_DIRECTION,
        state_class=SensorStateClass.MEASUREMENT_ANGLE,
        native_unit_of_measurement=DEGREE,
        suggested_display_precision=0,
        entity_registry_enabled_default=False,
        value_fn=lambda e: e.wind_gust_direction,
        available_fn=_provides(Field.WIND_GUST_DIRECTION),
    ),
    ClimateSensorDescription(
        key="stations_used",
        translation_key="stations_used",
        entity_category=EntityCategory.DIAGNOSTIC,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda e: len(e.used),
    ),
    ClimateSensorDescription(
        key="temperature_spread",
        translation_key="temperature_spread",
        entity_category=EntityCategory.DIAGNOSTIC,
        state_class=SensorStateClass.MEASUREMENT,
        # No temperature device class: a difference must not be converted like °C/°F.
        native_unit_of_measurement=UNIT_KELVIN_DIFFERENCE,
        suggested_display_precision=1,
        value_fn=lambda e: e.spread,
    ),
    ClimateSensorDescription(
        key="last_measurement",
        translation_key="last_measurement",
        entity_category=EntityCategory.DIAGNOSTIC,
        device_class=SensorDeviceClass.TIMESTAMP,
        value_fn=lambda e: e.last_measurement,
    ),
)

STATION_TEMPERATURE = SensorEntityDescription(
    key="station_temperature",
    translation_key="station_temperature",
    entity_category=EntityCategory.DIAGNOSTIC,
    device_class=SensorDeviceClass.TEMPERATURE,
    state_class=SensorStateClass.MEASUREMENT,
    native_unit_of_measurement=UnitOfTemperature.CELSIUS,
    suggested_display_precision=1,
)


def station_key(network_id: str, sensor_id: str) -> str:
    """Return the key of a station's sensor by the id of its temperature sensor."""
    return f"{STATION_KEY_PREFIX}_{network_id}_{sensor_id}"


def _selected_stations(coordinator: ClimateCoordinator) -> list[tuple[str, str]]:
    """Return network and sensor ids, including those absent from the list."""
    options = coordinator.config_entry.options
    selected = [
        (coordinator.hub.provider.network.id, options.get(CONF_TEMPERATURE_SENSORS, []))
    ]
    if extra := ExtraNetwork.from_options(options):
        selected.append((extra.network_id, list(extra.sensor_ids)))
    return [
        (network_id, sensor_id)
        for network_id, sensor_ids in selected
        for sensor_id in sensor_ids
    ]


async def async_setup_entry(
    hass: HomeAssistant,
    entry: UrbanWeatherConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Create the sensors the selected stations can provide, and one per station."""
    coordinator = entry.runtime_data
    station_sensors = [
        StationTemperatureSensor(coordinator, hub, station)
        for hub, station in coordinator.temperature_stations
    ]
    _remove_deselected_stations(hass, entry)
    async_add_entities(
        [
            *(
                ClimateSensor(coordinator, description)
                for description in SENSORS
                if description.available_fn(coordinator)
            ),
            *station_sensors,
        ]
    )


def _remove_deselected_stations(
    hass: HomeAssistant, entry: UrbanWeatherConfigEntry
) -> None:
    """
    Remove the sensors of stations that are no longer selected from the registry.

    A selected station missing from the station list keeps its registry entry, so
    its sensor comes back with its customisations when the station does.
    """
    registry = er.async_get(hass)
    prefix = f"{entry.entry_id}_{STATION_KEY_PREFIX}_"
    keep = {
        f"{entry.entry_id}_{station_key(network_id, sensor_id)}"
        for network_id, sensor_id in _selected_stations(entry.runtime_data)
    }
    for entity in er.async_entries_for_config_entry(registry, entry.entry_id):
        if entity.unique_id.startswith(prefix) and entity.unique_id not in keep:
            registry.async_remove(entity.entity_id)


class ClimateSensor(UrbanWeatherEntity, SensorEntity):
    """A combined value of the selected stations."""

    _unrecorded_attributes = frozenset({"station_checks"})
    entity_description: ClimateSensorDescription

    def __init__(
        self, coordinator: ClimateCoordinator, description: ClimateSensorDescription
    ) -> None:
        """Set up the sensor."""
        super().__init__(coordinator, description.key)
        self.entity_description = description

    @property
    def native_value(self) -> float | int | datetime | None:
        """Return the combined value."""
        return self.entity_description.value_fn(self.coordinator.data)

    def _station_checks(self) -> list[dict[str, Any]]:
        """Describe this estimate without changing the historical used-only list."""
        coordinator = self.coordinator
        data = coordinator.data
        used = {(r.reference, r.code): r.measurement for r in data.used}
        # A selected sensor may only be its station's wind sensor by now.
        listed = {
            (hub.provider.network.id, sensor.id): station
            for hub, station in coordinator.temperature_stations
            for sensor in (station.temperature_sensor, station.wind_sensor)
            if sensor
        }
        checks: list[dict[str, Any]] = []
        for network, sensor_id in _selected_stations(coordinator):
            station = listed.get((network, sensor_id))
            if station is None:
                checks.append(
                    {
                        "network": network,
                        "code": sensor_id,
                        "reason": Exclusion.UNLISTED.value,
                    }
                )
                continue
            key = (network == coordinator.hub.provider.network.id, station.code)
            rejection = data.rejected.get(key)
            row = rejection.measurement if rejection else used.get(key)
            check: dict[str, Any] = {
                "network": network,
                "code": station.code,
                "name": station.district or station.name or station.code,
            }
            if rejection:
                check["reason"] = rejection.reason.value
            if row:
                check["timestamp"] = row.timestamp.isoformat()
                for field in (Field.TEMPERATURE, Field.HUMIDITY):
                    value = row.values.get(field)
                    if value is not None and math.isfinite(value):
                        check[field.value] = value
                if "temperature" in check and data.temperature is not None:
                    check["deviation_k"] = round(
                        check["temperature"] - data.temperature, 2
                    )
            checks.append(check)
        return checks

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """List the per-station values on the temperature sensor."""
        if self.entity_description.key != "temperature":
            return None
        data = self.coordinator.data
        humidity = self.coordinator.provides(Field.HUMIDITY)
        stations = {}
        for reading in data.used:
            values: dict[str, Any] = {"temperature": reading.get(Field.TEMPERATURE)}
            if humidity:
                values["humidity"] = reading.get(Field.HUMIDITY)
            stations[reading.code] = {
                **values,
                "distance_km": round(reading.distance_m / 1000, 2),
                "timestamp": reading.measurement.timestamp.isoformat(),
            }
        attributes: dict[str, Any] = {
            "stations": stations,
            "station_checks": self._station_checks(),
            "dropped_outliers": [reading.code for reading in data.dropped],
        }
        if humidity:
            attributes["humidity_uncorrected"] = data.humidity_uncorrected
        return attributes


class StationTemperatureSensor(UrbanWeatherEntity, SensorEntity):
    """The latest valid temperature of one selected station, outlier or not."""

    entity_description = STATION_TEMPERATURE

    def __init__(
        self, coordinator: ClimateCoordinator, hub: ClimateHub, station: Station
    ) -> None:
        """Set up the sensor of a station read from this hub."""
        super().__init__(
            coordinator,
            station_key(hub.provider.network.id, station.temperature_sensor_id),
        )
        self._station = station
        # Codes are unique within a network: the location's own or the added one.
        self._reference = hub is coordinator.hub
        self._attr_translation_placeholders = {"station": station.label}

    @property
    def _reading(self) -> StationReading | None:
        data = self.coordinator.data
        return next(
            (
                reading
                for reading in (*data.used, *data.dropped)
                if reading.code == self._station.code
                and reading.reference == self._reference
            ),
            None,
        )

    @property
    def native_value(self) -> float | None:
        """Return the station's temperature."""
        reading = self._reading
        return reading.temperature if reading else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Say whether the station was used and when it measured."""
        reading = self._reading
        attributes: dict[str, Any] = {
            "used": reading in self.coordinator.data.used,
            "distance_km": round(self.coordinator.distance_to(self._station) / 1000, 2),
            "timestamp": reading.measurement.timestamp.isoformat() if reading else None,
        }
        if self._station.temperature_height is not None:
            attributes["sensor_height_m"] = self._station.temperature_height
        if self.coordinator.config_entry.options.get(CONF_SHOW_ON_MAP, False):
            attributes[ATTR_LATITUDE] = self._station.latitude
            attributes[ATTR_LONGITUDE] = self._station.longitude
        sensor = self._station.temperature_sensor
        if sensor and Field.HUMIDITY in sensor.parameters:
            attributes["humidity"] = reading.get(Field.HUMIDITY) if reading else None
        return attributes
