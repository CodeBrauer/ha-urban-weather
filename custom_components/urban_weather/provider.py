"""Interface between the integration and the climate networks it reads."""

from __future__ import annotations

import math
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any
from urllib.parse import urlsplit

from .const import (
    AREA_GRID_DEG,
    AREA_RADIUS_M,
    CROWD_STATION_OFFLINE_AFTER,
    MAX_MEASUREMENT_AGE,
    STATION_OFFLINE_AFTER,
    Field,
)
from .geo import EARTH_RADIUS_M

if TYPE_CHECKING:
    from collections.abc import Collection, Mapping
    from datetime import datetime, timedelta

    from .const import NetworkAccess
    from .stations import Station


class ApiError(Exception):
    """Unexpected API response."""


class ApiConnectionError(ApiError):
    """The API could not be reached."""


class ApiRateLimitError(ApiError):
    """The API rejected the request because of its rate limit."""

    def __init__(self, retry_after: float) -> None:
        """Store how long the API asks us to wait."""
        super().__init__(f"Rate limited, retry after {retry_after:.0f} s")
        self.retry_after = retry_after
        # A follow-up metadata request may be limited after the list succeeded.
        self.station_payload: dict[str, Any] | None = None


class SensorNotFoundError(ApiError):
    """The sensor does not exist (any more)."""


def required[T](value: T | None) -> T:
    """
    Return a value that the caller's state guarantees to be set.

    Narrows the type for the type checker; a missing value is a bug, not bad input.
    """
    if value is None:
        msg = "Required value is missing"
        raise RuntimeError(msg)
    return value


@dataclass(frozen=True, slots=True)
class ApiSensor:
    """A sensor as listed by the API."""

    id: str
    name: str
    latitude: float
    longitude: float
    parameters: frozenset[str]


@dataclass(frozen=True, slots=True)
class Area:
    """
    The part of an area network (e.g. openSenseMap) that one hub reads.

    A location's area is centred on the nearest point of a grid, so locations close
    to each other share a hub and its requests. Its bounding box reaches
    AREA_RADIUS_M beyond any location of the grid cell.
    """

    latitude: float
    longitude: float

    @classmethod
    def around(cls, latitude: float, longitude: float) -> Area:
        """Return the area of a location."""
        return cls(_snap(latitude), _snap(longitude))

    @classmethod
    def from_data(cls, data: Any) -> Area | None:
        """Return the area stored in a config entry ([latitude, longitude]), if any."""
        if not isinstance(data, list | tuple) or len(data) != AREA_DATA_LENGTH:
            return None
        return cls(*(float(value) for value in data))

    def as_data(self) -> list[float]:
        """Return the area for the config entry data."""
        return [self.latitude, self.longitude]

    @property
    def key(self) -> str:
        """Return e.g. '51.50_7.45', part of the hub's storage key."""
        return f"{self.latitude:.2f}_{self.longitude:.2f}"

    def bbox(self) -> tuple[float, float, float, float]:
        """Return (west, south, east, north) in degrees."""
        half_cell = AREA_GRID_DEG / 2
        # A degree of longitude is shortest at the cell edge towards the pole.
        poleward = math.radians(abs(self.latitude) + half_cell)
        half_lat = AREA_RADIUS_M / METRES_PER_DEGREE + half_cell
        half_lon = AREA_RADIUS_M / (METRES_PER_DEGREE * math.cos(poleward)) + half_cell
        return (
            round(self.longitude - half_lon, 4),
            round(self.latitude - half_lat, 4),
            round(self.longitude + half_lon, 4),
            round(self.latitude + half_lat, 4),
        )

    def contains(self, latitude: float, longitude: float) -> bool:
        """Return True for a coordinate inside the bounding box."""
        west, south, east, north = self.bbox()
        return south <= latitude <= north and west <= longitude <= east


METRES_PER_DEGREE = math.radians(EARTH_RADIUS_M)
AREA_DATA_LENGTH = 2  # [latitude, longitude]


def _snap(degrees: float) -> float:
    return round(round(degrees / AREA_GRID_DEG) * AREA_GRID_DEG, 2)


PLAUSIBLE_RANGES: dict[str, tuple[float, float]] = {
    Field.TEMPERATURE: (-45.0, 55.0),
    Field.MIN_TEMPERATURE: (-45.0, 55.0),
    Field.MAX_TEMPERATURE: (-45.0, 55.0),
    Field.HUMIDITY: (1.0, 100.0),
    Field.PRESSURE: (850.0, 1100.0),
    Field.PRECIPITATION: (0.0, 150.0),
    Field.ILLUMINANCE: (0.0, 200_000.0),
    Field.PM1: (0.0, 1_000.0),
    Field.PM25: (0.0, 1_000.0),
    Field.PM10: (0.0, 1_000.0),
    Field.IRRADIANCE: (0.0, 1500.0),
    Field.WIND_SPEED: (0.0, 60.0),
    Field.WIND_GUST: (0.0, 80.0),
    Field.WIND_GUST_1S: (0.0, 80.0),
    Field.WIND_DIRECTION: (0.0, 360.0),
    Field.WIND_GUST_DIRECTION: (0.0, 360.0),
}


def is_plausible(key: str, value: float) -> bool:
    """Return whether the value lies in the plausible range of its field."""
    if key not in PLAUSIBLE_RANGES:
        return True
    low, high = PLAUSIBLE_RANGES[key]
    return low <= value <= high


@dataclass(frozen=True, slots=True)
class Measurement:
    """One timestamped set of values of a sensor."""

    timestamp: datetime
    values: Mapping[str, float]
    # Set only when this row carries a temperature from an earlier observation.
    temperature_time: datetime | None = None


@dataclass(frozen=True, slots=True)
class RequestLimits:
    """Client-side mirror of a network's request limits."""

    # (max requests, window in seconds); every window must have room for a request.
    measurements: tuple[tuple[int, float], ...]
    station_list: tuple[tuple[int, float], ...]
    # Measurement requests per hour shown to the user: the documented limit, or the
    # integration's own cap without one.
    per_hour: int
    # What the station selection plans with, below the documented limit.
    planned_per_hour: int


@dataclass(frozen=True, slots=True)
class TileLayer:
    """Background map of the station map page."""

    url: str
    attribution: str


@dataclass(frozen=True, slots=True)
class Network:
    """Everything about a network that is configuration, not code."""

    # Stable key, stored in the config entry of each location.
    id: str
    # Device model and manufacturer of the entities.
    name: str
    operator: str
    # Title of a location without a known district.
    area: str
    endpoint: str
    # Field name of the network -> Field.
    fields: Mapping[str, Field]
    attribution: str
    access: NetworkAccess
    limits: RequestLimits
    tiles: TileLayer
    # Older measurements are not used; a network that reports less often sets more.
    max_age: timedelta = MAX_MEASUREMENT_AGE
    # Stations of private persons with uncontrolled siting; never pre-selected.
    crowd_sourced: bool = False
    # The source or its API is new and may still change; so may its support here.
    experimental: bool = False
    # Recommend several stations even with one close by: a single one can be far off.
    recommend_several: bool = False

    @property
    def measurements(self) -> frozenset[Field]:
        """Return the values the network can measure."""
        return frozenset(self.fields.values())

    @property
    def offline_after(self) -> timedelta:
        """Return how long a station is silent before a repair issue reports it."""
        if self.crowd_sourced:
            return CROWD_STATION_OFFLINE_AFTER
        return STATION_OFFLINE_AFTER

    @property
    def host(self) -> str:
        """Return the host of the endpoint, as named in messages to the user."""
        return urlsplit(self.endpoint).hostname or self.endpoint


class Provider(ABC):
    """
    Access to one network; one subclass per platform (type of API).

    A provider declares its request model by its base class: SensorProvider (one
    request per sensor) or BulkProvider (one request for all sensors).
    """

    def __init__(self, network: Network) -> None:
        """Keep the network configuration."""
        self.network = network

    def check_access(self) -> None:  # noqa: B027
        """Raise ApiError if no request can be sent, so that none is counted."""

    @abstractmethod
    async def async_get_station_payload(self) -> dict[str, Any]:
        """Return the raw station list, which the hub stores as is."""

    @abstractmethod
    def build_stations(self, payload: dict[str, Any]) -> list[Station]:
        """Return the stations of a raw station list (fresh or stored)."""

    def merge_station_payloads(
        self,
        previous: dict[str, Any] | None,  # noqa: ARG002
        fresh: dict[str, Any],
    ) -> dict[str, Any]:
        """Return the raw station list to use after a refresh: the fresh one."""
        return fresh

    @abstractmethod
    def requests_per_refresh(self, sensors: int) -> int:
        """Return the measurement requests one refresh of these sensors costs."""

    def lcz(self, latitude: float, longitude: float) -> int | None:  # noqa: ARG002
        """Return the Local Climate Zone at a coordinate, if the network has a map."""
        return None

    def district(self, latitude: float, longitude: float) -> str | None:  # noqa: ARG002
        """Return the district name at a coordinate, if the network knows it."""
        return None


class SensorProvider(Provider):
    """A network that returns the measurements of one sensor per request."""

    @abstractmethod
    async def async_get_measurements(self, sensor_id: str) -> list[Measurement]:
        """
        Return the recent measurements of a sensor, newest first.

        Raises ApiRateLimitError, SensorNotFoundError, ApiConnectionError or
        ApiError.
        """

    def requests_per_refresh(self, sensors: int) -> int:
        """Return one request per sensor."""
        return sensors


class BulkProvider(Provider):
    """A network that returns the measurements of all sensors in one request."""

    # True if the provider repeats a failed request itself: the hub then waits for the
    # next update instead of asking again for each station.
    retries_requests = False

    @abstractmethod
    async def async_get_all_measurements(
        self, sensors: Collection[ApiSensor]
    ) -> dict[str, list[Measurement]]:
        """
        Return recent measurements by sensor id, newest first.

        `sensors` are the sensors the locations use; the provider may restrict its
        request to them (e.g. a geo filter around them) or return more. Raises
        ApiRateLimitError, ApiConnectionError or ApiError.
        """

    def requests_per_refresh(self, sensors: int) -> int:
        """Return one request for any number of sensors."""
        return min(sensors, 1)
