"""
openSenseMap: crowd-sourced stations (senseBoxes, sensor.community boxes and others).

Not tied to a city: a hub reads the outdoor boxes of an area around its locations,
with their latest values, in one request. A box is a station and its own sensor.

Sensor titles are free text in any language, so a value is recognised by its unit
first and its title second; unknown sensors are ignored. Units are unreliable for
the pressure (Pa labelled hPa and the other way round), so its scale follows the
value. Pressure reduced to sea level is left out, the other networks deliver the
station pressure.
"""

from __future__ import annotations

import re
from datetime import timedelta
from typing import TYPE_CHECKING, Any

from homeassistant.util import dt as dt_util

from custom_components.urban_weather.const import LOGGER, Field, NetworkAccess
from custom_components.urban_weather.provider import (
    ApiError,
    ApiSensor,
    BulkProvider,
    Measurement,
    Network,
    RequestLimits,
)
from custom_components.urban_weather.stations import Station

from .common import (
    HEADERS,
    OPENSTREETMAP,
    async_get_json,
    latest_observation_time,
    parse_timestamp,
)

if TYPE_CHECKING:
    from collections.abc import Collection, Iterable, Mapping
    from datetime import datetime

    import aiohttp

    from custom_components.urban_weather.provider import Area

FIELDS: dict[str, Field] = {
    field.value: field
    for field in (
        Field.TEMPERATURE,
        Field.HUMIDITY,
        Field.PRESSURE,
        Field.ILLUMINANCE,
        Field.PM1,
        Field.PM25,
        Field.PM10,
    )
}

# Normalised unit (casefolded, without spaces) -> the value it can measure.
UNITS: dict[str, Field] = {
    "°c": Field.TEMPERATURE,
    "c": Field.TEMPERATURE,
    "celsius": Field.TEMPERATURE,
    "%": Field.HUMIDITY,
    "%rh": Field.HUMIDITY,
    "%rf": Field.HUMIDITY,
    "rh": Field.HUMIDITY,
    "pa": Field.PRESSURE,
    "hpa": Field.PRESSURE,
    "mbar": Field.PRESSURE,
    "pascal": Field.PRESSURE,
    "lx": Field.ILLUMINANCE,
    "lux": Field.ILLUMINANCE,
}
# A title names its value with one of these parts of a word (German or English).
KEYWORDS: dict[Field, tuple[str, ...]] = {
    Field.TEMPERATURE: ("temp",),
    Field.HUMIDITY: ("feucht", "humid"),
    Field.PRESSURE: ("druck", "press", "baro"),
}
# Titles containing one of these parts of a word measure something else: indoor,
# device, soil or water values, extremes and differences.
EXCLUDED_PARTS_ALL = (
    "innen", "indoor", "inside", "inbox", "intern", "room", "raum", "living",
    "gehäuse", "gerät", "device", "board", "system", "prozessor", "cpu", "chip",
    "akku", "batter", "lipo", "boden", "soil", "ground", "erde", "wasser", "water",
    "kompost", "compost", "hochbeet", "maxim", "minim", "differen", "test",
    "random",
)  # fmt: skip
EXCLUDED_PARTS: dict[Field, tuple[str, ...]] = {
    Field.TEMPERATURE: (
        "objekt",
        "object",
        "infra",
        "mlx",
        "surface",
        "oberfläche",
        "taupunkt",
        "dew",
        "gefühlt",
        "feels",
        "heat",
        "hitze",
        "chill",
        "kühlgrenz",
        "wet bulb",
        "fassade",
        "facade",
        "roof",
        "shingle",
        "floor",
        "pool",
        "teich",
        "pond",
        "kern",
        "grünland",
        "himmel",
        "sky",
        "solar",
        "color",
        "akust",
        "vorlauf",
        "refrigerant",
        "condenser",
        "pipe",
        "sensortemp",
        "schwarz",
        "black",
        "truebner",
        "smt",
    ),
    Field.HUMIDITY: ("blatt", "leaf", "absolut"),
    # Sea level (also "N.N." and Italian "mare"), barometric altitude, sound.
    Field.PRESSURE: (
        "meeres",
        "sea",
        "mare",
        "n.n.",
        "reduz",
        "reduced",
        "normalis",
        "relativ",
        "höhe",
        "altitude",
        "schall",
        "sound",
    ),
}
# Whole words with the same meaning; "rel." before a pressure means sea level.
EXCLUDED_WORDS_ALL = frozenset({"min", "max", "case", "box", "raw", "sol"})
EXCLUDED_WORDS: dict[Field, frozenset[str]] = {
    Field.TEMPERATURE: frozenset(),
    Field.HUMIDITY: frozenset(),
    Field.PRESSURE: frozenset({"rel", "nn", "qff", "qnh", "msl", "slm"}),
}
# Titles of the standard senseBox sensors and common English ones, preferred when a
# box has several sensors for a value.
STANDARD_TITLES = frozenset(
    {
        "temperatur",
        "lufttemperatur",
        "temperature",
        "air temperature",
        "rel. luftfeuchte",
        "luftfeuchte",
        "luftfeuchtigkeit",
        "rel. luftfeuchtigkeit",
        "humidity",
        "relative humidity",
        "luftdruck",
        "atm. luftdruck",
        "pressure",
        "air pressure",
    }
)
PARTICLE_SIZE = re.compile(r"\bpm\s*(0?1|2[.,_]5|10)(?:[.,]0)?(?!\w|[.,]\d)")
PARTICLE_FIELDS = {
    "01": Field.PM1,
    "1": Field.PM1,
    "2.5": Field.PM25,
    "2_5": Field.PM25,
    "2,5": Field.PM25,
    "10": Field.PM10,
}
LEADING_NON_LETTERS = re.compile(r"^[^a-zäöüß]+")
WORD = re.compile(r"[a-zäöüß0-9]+")
# Pressures above this are in Pa, whatever the unit says.
PASCAL_ABOVE = 2000
PASCAL_PER_HPA = 100

# The list keeps the boxes whose temperature reported within this window.
SILENT_BOX_KEPT = timedelta(days=3)
# Values of a box measured this much apart from its temperature are not combined.
MAX_VALUE_SPREAD = timedelta(minutes=15)

BOX_ID = "_id"
NAME = "name"
SENSORS = "sensors"
TITLE = "title"
UNIT = "unit"
LAST_MEASUREMENT = "lastMeasurement"
CREATED_AT = "createdAt"
VALUE = "value"
# GeoJSON-style positions are [longitude, latitude, (height)].
POSITION_LENGTH = 2

# No documented limit: the integration's own cap, enough for one refresh per
# MEASUREMENT_CACHE_TTL (one request, whatever the number of boxes). Per area.
MEASUREMENT_LIMITS = ((1, 60), (12, 3600))
STATION_LIST_LIMITS = ((2, 900), (4, 3600))
PER_HOUR = 12
PLANNED_BUDGET_PER_HOUR = 6

OPENSENSEMAP = Network(
    id="opensensemap",
    name="openSenseMap",
    operator="openSenseLab gGmbH",
    area="openSenseMap",
    endpoint="https://api.opensensemap.org/boxes",
    fields=FIELDS,
    attribution="openSenseMap (opensensemap.org), PDDL 1.0",
    access=NetworkAccess.OPEN,
    limits=RequestLimits(
        measurements=MEASUREMENT_LIMITS,
        station_list=STATION_LIST_LIMITS,
        per_hour=PER_HOUR,
        planned_per_hour=PLANNED_BUDGET_PER_HOUR,
    ),
    tiles=OPENSTREETMAP,
    crowd_sourced=True,
    experimental=True,
)


def normalise_title(title: str) -> str:
    """Return the title casefolded, without leading numbers, symbols and emojis."""
    return LEADING_NON_LETTERS.sub("", title.casefold()).strip()


def classify(title: Any, unit: Any) -> Field | None:
    """Return the value a sensor measures by its unit and title, None if unknown."""
    if not isinstance(title, str) or not isinstance(unit, str):
        return None
    unit = unit.casefold().replace(" ", "").replace("º", "°")
    name = normalise_title(title)
    if unit.replace("μ", "u").replace("³", "3") == "ug/m3":
        sizes = PARTICLE_SIZE.findall(name)
        field = PARTICLE_FIELDS[sizes[0]] if len(sizes) == 1 else None
    else:
        field = UNITS.get(unit)
    if field is None:
        return None
    if field in KEYWORDS and not any(keyword in name for keyword in KEYWORDS[field]):
        return None
    if any(
        part in name for part in (*EXCLUDED_PARTS_ALL, *EXCLUDED_PARTS.get(field, ()))
    ):
        return None
    if (EXCLUDED_WORDS_ALL | EXCLUDED_WORDS.get(field, frozenset())) & set(
        WORD.findall(name)
    ):
        return None
    return field


def _value(field: Field, raw: Any) -> float | None:
    try:
        value = float(raw)
    except TypeError, ValueError:
        return None
    if field is Field.PRESSURE and value > PASCAL_ABOVE:
        return value / PASCAL_PER_HPA
    return value


def _reading(sensor: Mapping[str, Any]) -> tuple[datetime, Any] | None:
    last = sensor.get(LAST_MEASUREMENT)
    if not isinstance(last, dict):
        return None
    timestamp = parse_timestamp(last.get(CREATED_AT))
    return (timestamp, last.get(VALUE)) if timestamp else None


def _measured_at(field: Field, sensor: Mapping[str, Any]) -> datetime | None:
    """Return the time of the sensor's last value, if that value is a number."""
    reading = _reading(sensor)
    if reading is None or _value(field, reading[1]) is None:
        return None
    return reading[0]


def _best_sensor(field: Field, sensors: list[Mapping[str, Any]]) -> Mapping[str, Any]:
    """
    Return the sensor to use of several for one value.

    A numeric value wins, then one measured with the box's newest (a replaced
    sensor keeps its old value), then a standard title, otherwise the first.
    """
    newest = max(filter(None, (_measured_at(field, s) for s in sensors)), default=None)

    def rank(sensor: Mapping[str, Any]) -> tuple[bool, bool, bool]:
        measured = _measured_at(field, sensor)
        return (
            measured is None,
            newest is not None
            and measured is not None
            and newest - measured > MAX_VALUE_SPREAD,
            normalise_title(sensor[TITLE]) not in STANDARD_TITLES,
        )

    return min(sensors, key=rank)


def box_sensors(
    box: Mapping[str, Any], now: datetime
) -> dict[Field, Mapping[str, Any]]:
    """Return the sensor for each field, skipping sensors dated too far ahead."""
    latest = latest_observation_time(now)
    candidates: dict[Field, list[Mapping[str, Any]]] = {}
    sensors = box.get(SENSORS)
    skipped = 0
    for sensor in sensors if isinstance(sensors, list) else []:
        if isinstance(sensor, dict) and (
            field := classify(sensor.get(TITLE), sensor.get(UNIT))
        ):
            reading = _reading(sensor)
            if reading is not None and reading[0] > latest:
                skipped += 1
                continue
            candidates.setdefault(field, []).append(sensor)
    if skipped:
        LOGGER.debug("openSenseMap skipped %d future-dated readings in a box", skipped)
    return {
        field: _best_sensor(field, sensors) for field, sensors in candidates.items()
    }


def _position(box: Mapping[str, Any]) -> tuple[float, float] | None:
    location = box.get("currentLocation")
    coordinates = location.get("coordinates") if isinstance(location, dict) else None
    if not isinstance(coordinates, list) or len(coordinates) < POSITION_LENGTH:
        return None
    try:
        return float(coordinates[1]), float(coordinates[0])
    except TypeError, ValueError:
        return None


def station_payload(
    boxes: Iterable[Any], area: Area, now: datetime
) -> dict[str, list[dict[str, Any]]]:
    """
    Return the boxes to store as station list.

    A box is listed if it is inside the area and its temperature reported within
    SILENT_BOX_KEPT.
    """
    listed = []
    for box in boxes:
        if not isinstance(box, dict) or not isinstance(box.get(BOX_ID), str):
            continue
        position = _position(box)
        sensors = box_sensors(box, now)
        temperature = sensors.get(Field.TEMPERATURE)
        reading = _reading(temperature) if temperature else None
        if (
            position is None
            or not area.contains(*position)
            or reading is None
            or now - reading[0] > SILENT_BOX_KEPT
        ):
            continue
        listed.append(
            {
                "id": box[BOX_ID],
                "name": str(box.get(NAME) or box[BOX_ID]).strip(),
                "latitude": position[0],
                "longitude": position[1],
                "fields": sorted(sensors),
            }
        )
    return {"boxes": listed}


def build_stations(payload: Mapping[str, Any]) -> list[Station]:
    """Return a station per stored box."""
    stations = []
    for box in payload.get("boxes", []):
        sensor = ApiSensor(
            id=box["id"],
            name=box["name"],
            latitude=box["latitude"],
            longitude=box["longitude"],
            parameters=frozenset(Field(field) for field in box["fields"]),
        )
        stations.append(
            Station(
                code=box["id"],
                latitude=box["latitude"],
                longitude=box["longitude"],
                temperature_sensor=sensor,
                wind_sensor=None,
                district=None,
                lcz=None,
                lcz_source=None,
                zone=None,
                height_above_ground=None,
                temperature_height=None,
                name=box["name"],
            )
        )
    return stations


def parse_measurements(
    boxes: Iterable[Any], now: datetime
) -> dict[str, list[Measurement]]:
    """
    Return the latest values by box id, one measurement each.

    The measurement has the time of the temperature; other values are added if they
    were measured within MAX_VALUE_SPREAD of it.
    """
    result: dict[str, list[Measurement]] = {}
    for box in boxes:
        if not isinstance(box, dict) or not isinstance(box.get(BOX_ID), str):
            continue
        readings = {
            field: reading
            for field, sensor in box_sensors(box, now).items()
            if (reading := _reading(sensor))
        }
        if Field.TEMPERATURE not in readings:
            continue
        timestamp = readings[Field.TEMPERATURE][0]
        values: dict[str, float] = {
            field: value
            for field, (measured_at, raw) in readings.items()
            if abs(measured_at - timestamp) <= MAX_VALUE_SPREAD
            and (value := _value(field, raw)) is not None
        }
        if Field.TEMPERATURE in values:
            result[box[BOX_ID]] = [Measurement(timestamp, values)]
    return result


class OpenSenseMapProvider(BulkProvider):
    """The outdoor boxes of one area, with their latest values."""

    def __init__(
        self, network: Network, area: Area, session: aiohttp.ClientSession
    ) -> None:
        """Keep the area and the HTTP session."""
        super().__init__(network)
        self.area = area
        self._session = session

    async def _async_get_boxes(self) -> list[dict[str, Any]]:
        """Return the outdoor boxes of the area with their sensors."""
        west, south, east, north = self.area.bbox()
        boxes = await async_get_json(
            self._session,
            self.network.endpoint,
            "openSenseMap boxes",
            # Never send `limit`: the API returns all boxes without it, at most 20 with.
            params={
                "bbox": f"{west},{south},{east},{north}",
                "exposure": "outdoor",
                "full": "true",
            },
            headers=HEADERS,
        )
        if not isinstance(boxes, list):
            msg = "Unexpected openSenseMap response"
            raise ApiError(msg)
        outdoor = [
            box
            for box in boxes
            if isinstance(box, dict) and box.get("exposure") == "outdoor"
        ]
        # Without this, a changed format would look like an area without stations.
        if outdoor and not any(BOX_ID in box and SENSORS in box for box in outdoor):
            msg = "openSenseMap boxes without ids or sensors"
            raise ApiError(msg)
        return outdoor

    async def async_get_station_payload(self) -> dict[str, Any]:
        """Return the boxes of the area that measured the temperature recently."""
        return station_payload(
            await self._async_get_boxes(), self.area, dt_util.utcnow()
        )

    def build_stations(self, payload: dict[str, Any]) -> list[Station]:
        """Return a station per stored box."""
        return build_stations(payload)

    async def async_get_all_measurements(
        self,
        sensors: Collection[ApiSensor],  # noqa: ARG002
    ) -> dict[str, list[Measurement]]:
        """
        Return the latest values of all boxes.

        `sensors` lacks a box in use that fell off the station list; returning all
        boxes brings it back as soon as it sends again.
        """
        return parse_measurements(await self._async_get_boxes(), dt_util.utcnow())
