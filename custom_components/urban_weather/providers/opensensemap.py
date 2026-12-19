"""
openSenseMap: crowd-sourced stations (senseBoxes, sensor.community boxes and others).

Not tied to a city: a hub reads the outdoor boxes of an area around its locations.
A box is a station and its own sensor.

The station list is discovered with requests that return no sensors or only parts of
a box: boxes are listed per tile (a full tile is split, as the API returns at most
LIST_LIMIT boxes), one data query names those that sent a temperature lately, and
these are read one by one. Measurements are read per box.

Sensor titles are free text in any language, so a value is recognised by its unit
first and its title second; unknown sensors are ignored. Units are unreliable for
the pressure (Pa labelled hPa and the other way round), so its scale follows the
value. Pressure reduced to sea level is left out, the other networks deliver the
station pressure.
"""

from __future__ import annotations

import asyncio
import re
from datetime import timedelta
from typing import TYPE_CHECKING, Any

from homeassistant.util import dt as dt_util

from custom_components.urban_weather.const import (
    LOGGER,
    MAX_SELECTED_STATIONS,
    Field,
    NetworkAccess,
)
from custom_components.urban_weather.geo import distance_m
from custom_components.urban_weather.provider import (
    ApiError,
    ApiRateLimitError,
    ApiSensor,
    Measurement,
    Network,
    RequestLimits,
    SensorNotFoundError,
    SensorProvider,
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
    from collections.abc import Collection, Coroutine, Iterable, Mapping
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

# Listing: the most boxes the API returns, and the bounds of splitting full tiles.
LIST_LIMIT = 20
MAX_SPLIT_DEPTH = 4
MAX_LIST_REQUESTS = 60
# Data query: ids per request, so the URL stays short; how recent a temperature has
# to be for its box to be read; the sensor title the query is limited to (exact).
DATA_BATCH = 100
REPORTING_WINDOW = timedelta(hours=1)
DATA_TITLE = "Temperatur"
DATA_COLUMNS = "sensorId,boxName,lat,lon,createdAt,value"
# Boxes read per discovery and requests sent at the same time.
MAX_BOX_REQUESTS = 60
# One in this many box requests is kept for boxes that are new to the list.
NEW_BOX_SHARE = 4
CONCURRENT_REQUESTS = 4
# Rows of the data query name their box only by name and position (~1 m).
POSITION_DECIMALS = 5
# MongoDB ObjectIds (hex) of old boxes, cuid2 ids of boxes of the new platform.
BOX_ID_PATTERN = re.compile(r"[0-9a-z]{24}")

# No documented limit: the integration's own cap. A box is about 2 KB, one request
# per box and refresh; the burst lets one refresh of the most boxes through. Per area.
MEASUREMENT_LIMITS = ((MAX_SELECTED_STATIONS, 60), (30, 3600))
# One discovery counts as one station list request.
STATION_LIST_LIMITS = ((2, 900), (4, 3600))
PER_HOUR = 30
PLANNED_BUDGET_PER_HOUR = 24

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


def _api_time(value: datetime) -> str:
    """Return e.g. '2026-12-11T15:30:00Z'."""
    return value.strftime("%Y-%m-%dT%H:%M:%SZ")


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

    A box is listed if it is inside the area (the API also returns boxes that were
    there once) and its temperature reported within SILENT_BOX_KEPT.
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
    boxes: Iterable[Any], box_ids: Collection[str], now: datetime
) -> dict[str, list[Measurement]]:
    """
    Return the latest values of the requested boxes, one measurement each.

    The measurement has the time of the temperature; other values are added if they
    were measured within MAX_VALUE_SPREAD of it.
    """
    result: dict[str, list[Measurement]] = {}
    for box in boxes:
        if not isinstance(box, dict) or box.get(BOX_ID) not in box_ids:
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


class _NoRowsError(ApiError):
    """No sensor matches the data query (the API answers 404)."""


async def _async_all[T](requests: Iterable[Coroutine[Any, Any, T]]) -> list[T]:
    """Run the requests; the first one that raises cancels the others."""
    try:
        async with asyncio.TaskGroup() as group:
            tasks = [group.create_task(request) for request in requests]
    except BaseExceptionGroup as errors:
        raise errors.exceptions[0] from None
    return [task.result() for task in tasks]


def _quadrants(
    tile: tuple[float, float, float, float],
) -> list[tuple[float, float, float, float]]:
    west, south, east, north = tile
    middle_lon = round((west + east) / 2, 6)
    middle_lat = round((south + north) / 2, 6)
    return [
        (west, south, middle_lon, middle_lat),
        (middle_lon, south, east, middle_lat),
        (west, middle_lat, middle_lon, north),
        (middle_lon, middle_lat, east, north),
    ]


def _place(name: Any, latitude: Any, longitude: Any) -> tuple[str, float, float] | None:
    """Return what a listed box and its data rows have in common."""
    try:
        return (
            str(name),
            round(float(latitude), POSITION_DECIMALS),
            round(float(longitude), POSITION_DECIMALS),
        )
    except TypeError, ValueError:
        return None


class OpenSenseMapProvider(SensorProvider):
    """The outdoor boxes of one area."""

    # Bounds of a discovery; the health check lowers them.
    max_split_depth = MAX_SPLIT_DEPTH
    max_box_requests = MAX_BOX_REQUESTS

    def __init__(
        self, network: Network, area: Area, session: aiohttp.ClientSession
    ) -> None:
        """Keep the area and the HTTP session."""
        super().__init__(network)
        self.area = area
        self._session = session
        self._semaphore = asyncio.Semaphore(CONCURRENT_REQUESTS)
        self._known: frozenset[str] = frozenset()
        self._in_use: frozenset[str] = frozenset()
        self._failed: frozenset[str] = frozenset()

    def set_known_sensors(
        self, sensor_ids: Collection[str], in_use: Collection[str] = ()
    ) -> None:
        """Read these boxes in the next discovery, whatever the data query says."""
        self._known = frozenset(sensor_ids) | frozenset(in_use)
        self._in_use = frozenset(in_use)

    async def _async_get(
        self,
        url: str,
        label: str,
        params: Mapping[str, str] | None = None,
        not_found: type[ApiError] | None = None,
    ) -> Any:
        async with self._semaphore:
            return await async_get_json(
                self._session,
                url,
                label,
                params=params,
                headers=HEADERS,
                not_found=not_found,
            )

    async def _async_list_tile(
        self, tile: tuple[float, float, float, float]
    ) -> list[Any]:
        boxes = await self._async_get(
            self.network.endpoint,
            "openSenseMap boxes",
            params={
                "bbox": ",".join(str(edge) for edge in tile),
                "limit": str(LIST_LIMIT),
            },
        )
        if not isinstance(boxes, list):
            msg = "Unexpected openSenseMap response"
            raise ApiError(msg)
        return boxes

    async def _async_list_boxes(self) -> dict[str, tuple[str, float, float]]:
        """Return name and position of the outdoor boxes of the area by id."""
        found: dict[str, tuple[str, float, float]] = {}
        tiles = [self.area.bbox()]
        requests = 0
        for depth in range(self.max_split_depth + 1):
            tiles = tiles[: MAX_LIST_REQUESTS - requests]
            requests += len(tiles)
            pages = await _async_all(self._async_list_tile(tile) for tile in tiles)
            for box in (box for page in pages for box in page):
                if (
                    isinstance(box, dict)
                    and box.get("exposure") == "outdoor"
                    and BOX_ID_PATTERN.fullmatch(str(box.get("id")))
                    and (
                        place := _place(
                            box.get(NAME), box.get("latitude"), box.get("longitude")
                        )
                    )
                ):
                    found[box["id"]] = place
            full = [
                tile
                for tile, page in zip(tiles, pages, strict=True)
                if len(page) >= LIST_LIMIT
            ]
            if depth < self.max_split_depth:
                tiles = [part for tile in full for part in _quadrants(tile)]
            if not full or requests >= MAX_LIST_REQUESTS:
                break
        LOGGER.debug(
            "openSenseMap listed %d outdoor boxes in %d requests", len(found), requests
        )
        return found

    async def _async_data_rows(self, box_ids: list[str], now: datetime) -> list[Any]:
        try:
            rows = await self._async_get(
                f"{self.network.endpoint}/data",
                "openSenseMap data",
                params={
                    "boxid": ",".join(box_ids),
                    "phenomenon": DATA_TITLE,
                    "fromDate": _api_time(now - REPORTING_WINDOW),
                    "toDate": _api_time(now),
                    "format": "json",
                    "download": "false",
                    "columns": DATA_COLUMNS,
                },
                not_found=_NoRowsError,
            )
        except _NoRowsError:
            return []
        if not isinstance(rows, list):
            msg = "Unexpected openSenseMap response"
            raise ApiError(msg)
        return rows

    async def _async_reporting(
        self, boxes: Mapping[str, tuple[str, float, float]], now: datetime
    ) -> dict[str, datetime]:
        """Return the newest temperature time of the boxes that sent one lately."""
        ids = sorted(boxes)
        pages = await _async_all(
            self._async_data_rows(ids[start : start + DATA_BATCH], now)
            for start in range(0, len(ids), DATA_BATCH)
        )
        newest: dict[tuple[str, float, float], datetime] = {}
        for row in (row for page in pages for row in page):
            if not isinstance(row, dict):
                continue
            place = _place(row.get("boxName"), row.get("lat"), row.get("lon"))
            timestamp = parse_timestamp(row.get(CREATED_AT))
            if place and timestamp:
                newest[place] = max(timestamp, newest.get(place, timestamp))
        return {
            box_id: newest[place] for box_id, place in boxes.items() if place in newest
        }

    async def _async_get_box(self, box_id: str) -> dict[str, Any]:
        box = await self._async_get(
            f"{self.network.endpoint}/{box_id}",
            f"openSenseMap box {box_id}",
            not_found=SensorNotFoundError,
        )
        if not isinstance(box, dict) or box.get(BOX_ID) != box_id:
            msg = "Unexpected openSenseMap response"
            raise ApiError(msg)
        if box.get("exposure") != "outdoor":
            msg = f"openSenseMap box {box_id} is not outdoors"
            raise SensorNotFoundError(msg)
        return box

    async def _async_try_box(
        self, box_id: str
    ) -> tuple[str, dict[str, Any] | ApiError]:
        """Return a box or why it failed; a rate limit stops the discovery."""
        try:
            return box_id, await self._async_get_box(box_id)
        except ApiRateLimitError:
            raise
        except ApiError as err:
            return box_id, err

    async def async_get_station_payload(self) -> dict[str, Any]:
        """Return the boxes of the area that measured the temperature recently."""
        now = dt_util.utcnow()
        listed = await self._async_list_boxes()
        reporting = await self._async_reporting(listed, now)

        def distance(box_id: str) -> float:
            place = listed.get(box_id)
            if place is None:
                return 0.0
            return distance_m(self.area.latitude, self.area.longitude, *place[1:])

        def priority(box_id: str) -> tuple[bool, bool, float]:
            newest = reporting.get(box_id)
            return (
                box_id not in self._known,
                newest is None or now - newest > self.network.max_age,
                distance(box_id),
            )

        # Boxes in use first, then room for new ones nearest to the area's centre,
        # then the other known boxes and the remaining new ones.
        new = sorted(set(reporting) - self._known, key=distance)
        reserved = new[: self.max_box_requests // NEW_BOX_SHARE]
        first = [*sorted(self._in_use, key=distance), *reserved]
        rest = {*reporting, *self._known} - set(first)
        wanted = [*first, *sorted(rest, key=priority)]
        results = await _async_all(
            self._async_try_box(box_id) for box_id in wanted[: self.max_box_requests]
        )
        boxes = [box for _, box in results if not isinstance(box, ApiError)]
        errors = {
            box_id: error
            for box_id, error in results
            if isinstance(error, ApiError)
            and not isinstance(error, SensorNotFoundError)
        }
        # A box that could not be read keeps its stored entry; boxes left out by the
        # bound do not, so the list stays within the bound and silent boxes expire.
        self._failed = frozenset(errors)
        if errors:
            if not boxes:
                raise next(iter(errors.values()))
            LOGGER.debug("openSenseMap could not read %d boxes", len(errors))
        return station_payload(boxes, self.area, dt_util.utcnow())

    def merge_station_payloads(
        self, previous: dict[str, Any] | None, fresh: dict[str, Any]
    ) -> dict[str, Any]:
        """Keep the stored entry of a box that could not be read this time."""
        kept = [
            box
            for box in (previous or {}).get("boxes", [])
            if box["id"] in self._failed
        ]
        return {"boxes": [*fresh["boxes"], *kept]}

    def build_stations(self, payload: dict[str, Any]) -> list[Station]:
        """Return a station per stored box."""
        return build_stations(payload)

    async def async_get_measurements(self, sensor_id: str) -> list[Measurement]:
        """Return the latest values of a box."""
        box = await self._async_get_box(sensor_id)
        return parse_measurements([box], {sensor_id}, dt_util.utcnow()).get(
            sensor_id, []
        )
