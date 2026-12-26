"""Shared API access: request budget, measurement cache and station list."""

from __future__ import annotations

import asyncio
import time
from collections import deque
from dataclasses import dataclass
from datetime import timedelta
from typing import TYPE_CHECKING, Any

import probatio
from homeassistant.core import callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util
from homeassistant.util.hass_dict import HassKey

from .const import (
    CONF_ALLOW_UNLIMITED_REQUESTS,
    CONF_AREA,
    CONF_EXTRA_NETWORK,
    CONF_NETWORK,
    CONF_SCAN_INTERVAL,
    CONF_TEMPERATURE_SENSORS,
    CONF_WIND_SENSOR,
    DEFAULT_SCAN_INTERVAL_MIN,
    DOMAIN,
    EMPTY_AREA_LIST_MAX_AGE,
    LOGGER,
    MEASUREMENT_CACHE_TTL,
    NEW_STATION_PERIOD,
    REQUESTS_KEY,
    REQUESTS_SAVE_DELAY_S,
    SENSOR_LIST_MAX_AGE,
    SETTINGS_KEY,
    SHARED_FAILURE_TTL,
    SHARED_RESPONSE_MARGIN,
    STORAGE_KEY,
    STORAGE_VERSION,
    UNUSED_REQUESTS_MAX_AGE_S,
    Field,
)
from .geo import distance_m
from .provider import (
    ApiError,
    ApiRateLimitError,
    Area,
    BulkProvider,
    SensorProvider,
    required,
)
from .providers import AREA_PROVIDERS, PROVIDERS, async_create_provider
from .providers.mannheim import MANNHEIM

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable, Mapping
    from datetime import datetime

    from homeassistant.config_entries import ConfigEntry
    from homeassistant.core import HomeAssistant

    from .provider import ApiSensor, Measurement, Provider
    from .stations import Station

DATA_HUBS: HassKey[dict[str, asyncio.Task[ClimateHub]]] = HassKey(DOMAIN)
DATA_REQUESTS: HassKey[asyncio.Task[RequestStore]] = HassKey(f"{DOMAIN}_requests")
# Networks turned off in the YAML configuration: no request is sent to them.
DATA_TURNED_OFF: HassKey[frozenset[str]] = HassKey(f"{DOMAIN}_turned_off")
MINUTES_PER_HOUR = 60
SECONDS_PER_HOUR = 3600
# A sensor is used for temperature or wind only while its station list names them.
ROLE_FIELDS = frozenset({Field.TEMPERATURE, Field.WIND_SPEED})
# State of a rate limiter in the storage. Ages instead of times: only `saved_at`
# depends on a clock that may have been changed when it is read again.
STORED_LIMITER_SCHEMA = probatio.Schema(
    {
        probatio.Required("saved_at"): cv.positive_float,
        probatio.Required("request_ages"): [cv.positive_float],
        probatio.Required("wait"): cv.positive_float,
    }
)


def network_active(hass: HomeAssistant, network_id: str) -> bool:
    """Return False for a network the YAML configuration turned off."""
    return network_id not in hass.data.get(DATA_TURNED_OFF, ())


class StationListUnavailableError(ApiError):
    """Neither the API nor the local cache can provide the station list."""


class UnknownNetworkError(Exception):
    """A config entry names a network this version does not know."""


class RequestDeferredError(ApiError):
    """No request budget left right now; try again after `wait` seconds."""

    def __init__(self, wait: float) -> None:
        """Store how long to wait."""
        super().__init__(f"Request deferred for {wait:.0f} s")
        self.wait = wait


class RateLimiter:
    """Sliding-window limits mirroring the API's per-IP limits."""

    def __init__(self, windows: tuple[tuple[int, float], ...]) -> None:
        """Take (max requests, window seconds) pairs."""
        self.enforce_hourly_limit = True
        self._windows = windows
        self._longest = max(seconds for _, seconds in windows)
        self._history: deque[float] = deque()
        self._blocked_until = 0.0
        # Called after each request and each pause.
        self.on_change: Callable[[], None] | None = None

    def wait_time(self) -> float:
        """Return seconds until the next request is allowed (0 = now)."""
        now = time.monotonic()
        while self._history and self._history[0] <= now - self._longest:
            self._history.popleft()
        wait = max(0.0, self._blocked_until - now)
        for limit, seconds in self._windows:
            # Keep the history so restoring the limit takes effect immediately.
            if seconds == SECONDS_PER_HOUR and not self.enforce_hourly_limit:
                continue
            recent = [t for t in self._history if t > now - seconds]
            if len(recent) >= limit:
                wait = max(wait, recent[-limit] + seconds - now)
        return wait

    def acquire(self) -> None:
        """Record a request (call only when wait_time() is 0)."""
        self._history.append(time.monotonic())
        if self.on_change:
            self.on_change()

    def block_for(self, seconds: float) -> None:
        """Pause after the API answered 429 (other clients share our IP)."""
        self._blocked_until = time.monotonic() + seconds
        if self.on_change:
            self.on_change()

    def as_stored(self) -> dict[str, Any] | None:
        """Return the state for `restore()`, None if nothing limits a request."""
        now = time.monotonic()
        ages = [now - t for t in self._history if t > now - self._longest]
        wait = max(0.0, self._blocked_until - now)
        if not ages and not wait:
            return None
        return {"saved_at": time.time(), "request_ages": ages, "wait": wait}

    def restore(self, stored: Mapping[str, Any]) -> None:
        """Continue with the state of `as_stored()` from before a restart."""
        # A clock set back since then counts as no time passed.
        saved = time.monotonic() - max(0.0, time.time() - stored["saved_at"])
        self._history.extend(sorted(saved - age for age in stored["request_ages"]))
        self._blocked_until = saved + stored["wait"]

    @property
    def blocked(self) -> bool:
        """Return True while the API told us to back off."""
        return time.monotonic() < self._blocked_until


class RequestStore:
    """Keeps the state of all rate limiters across a restart, in one file."""

    def __init__(self, hass: HomeAssistant) -> None:
        """Set up the file; it is written atomically because it changes often."""
        self._store: Store[dict[str, Any]] = Store(
            hass, STORAGE_VERSION, REQUESTS_KEY, atomic_writes=True
        )
        self._limiters: dict[str, RateLimiter] = {}
        # From before the restart, of limiters not in use (yet).
        self._unused: dict[str, dict[str, Any]] = {}

    async def async_load(self) -> None:
        """Read the stored states; without usable ones the limiters start empty."""
        try:
            stored = await self._store.async_load()
        except (HomeAssistantError, KeyError, TypeError) as err:
            LOGGER.warning("Could not read the recent requests: %r", err)
            return
        if not isinstance(stored, dict):
            return
        for key, state in stored.items():
            try:
                self._unused[key] = STORED_LIMITER_SCHEMA(state)
            except probatio.Invalid as err:
                LOGGER.warning("Ignoring the recent requests of %s: %s", key, err)

    @callback
    def async_track(self, key: str, limiter: RateLimiter) -> None:
        """Restore a limiter and save its changes from now on."""
        if stored := self._unused.pop(key, None):
            limiter.restore(stored)
        self._limiters[key] = limiter
        limiter.on_change = self._async_schedule_save

    @callback
    def _async_schedule_save(self) -> None:
        self._store.async_delay_save(self._as_stored, REQUESTS_SAVE_DELAY_S)

    @callback
    def _as_stored(self) -> dict[str, Any]:
        now = time.time()
        states = {key: lim.as_stored() for key, lim in self._limiters.items()}
        return {
            key: state
            for key, state in (self._unused | states).items()
            # A clock that was ahead must not keep an unused entry.
            if state and abs(now - state["saved_at"]) < UNUSED_REQUESTS_MAX_AGE_S
        }


@dataclass(slots=True)
class _CachedMeasurements:
    fetched_at: datetime
    measurements: list[Measurement]


def requests_per_hour(requests_per_refresh: int, interval_minutes: int) -> int:
    """Return the planned measurement requests per hour of one config entry."""
    return round(requests_per_refresh * MINUTES_PER_HOUR / interval_minutes)


def selected_sensor_ids(options: Mapping[str, Any]) -> list[str]:
    """Return the temperature sensors and the wind sensor a location polls."""
    wind = options.get(CONF_WIND_SENSOR)
    return [*options.get(CONF_TEMPERATURE_SENSORS, []), *([wind] if wind else [])]


@dataclass(frozen=True, slots=True)
class ExtraNetwork:
    """Stations of an area network (e.g. openSenseMap) added to a city location."""

    network_id: str
    area: Area
    sensor_ids: tuple[str, ...]

    @classmethod
    def from_options(cls, options: Mapping[str, Any]) -> ExtraNetwork | None:
        """Return the extra stations of a location's options, None without any."""
        extra = options.get(CONF_EXTRA_NETWORK)
        if not isinstance(extra, dict):
            return None
        area = Area.from_data(extra.get(CONF_AREA))
        sensor_ids = tuple(extra.get(CONF_TEMPERATURE_SENSORS) or ())
        if area is None or not sensor_ids:
            return None
        return cls(str(extra.get(CONF_NETWORK)), area, sensor_ids)

    def as_options(self) -> dict[str, Any]:
        """Return the value of CONF_EXTRA_NETWORK."""
        return {
            CONF_NETWORK: self.network_id,
            CONF_AREA: self.area.as_data(),
            CONF_TEMPERATURE_SENSORS: list(self.sensor_ids),
        }


def track_first_seen(
    first_seen: dict[str, str | None] | None,
    sensor_ids: Iterable[str],
    now: datetime,
) -> dict[str, str | None]:
    """
    Remember when each sensor of the station list first appeared (ISO time).

    Without a history (first refresh after install or update) all sensors count as
    known (None), so only sensors added later are new.
    """
    if first_seen is None:
        return dict.fromkeys(sensor_ids)
    return {
        sensor_id: first_seen[sensor_id] if sensor_id in first_seen else now.isoformat()
        for sensor_id in sensor_ids
    }


def _sensors_by_id(stations: Iterable[Station]) -> dict[str, ApiSensor]:
    """Return the sensors of stations by their id."""
    return {
        sensor.id: sensor
        for station in stations
        for sensor in (station.temperature_sensor, station.wind_sensor)
        if sensor
    }


def loses_role(sensor: ApiSensor, listed: ApiSensor | None) -> bool:
    """Return True if a newer list lacks the sensor, or its temperature or wind."""
    return listed is None or not sensor.parameters & ROLE_FIELDS <= listed.parameters


# Swapped hardware keeps the position, but other stations can be under 30 m away.
SUCCESSOR_RADIUS_M = 15


def _is_successor(sensor: ApiSensor, listed: ApiSensor) -> bool:
    """Return True if a listed sensor has the name, role and place of a sensor."""
    return (
        listed.name == sensor.name
        and not loses_role(sensor, listed)
        and distance_m(
            sensor.latitude, sensor.longitude, listed.latitude, listed.longitude
        )
        <= SUCCESSOR_RADIUS_M
    )


def find_successors(
    old: Iterable[Station], new: Iterable[Station], known: Mapping[str, str]
) -> dict[str, str]:
    """
    Return the new ids of sensors that a newer station list has under another id.

    Names are reused elsewhere, so anything but exactly one match is no successor.
    `known` are the successors found before. Hardware is reused as well: they are
    dropped once the old id is listed again or the successor is no longer the same.
    """
    before, after = _sensors_by_id(old), _sensors_by_id(new)
    found = {}
    for sensor_id in before.keys() - after.keys():
        matches = [
            listed.id
            for listed in after.values()
            if _is_successor(before[sensor_id], listed)
        ]
        if len(matches) == 1:
            found[sensor_id] = matches[0]
    unchanged = {
        sensor_id: sensor_id
        for sensor_id in before.keys() & after.keys()
        if _is_successor(before[sensor_id], after[sensor_id])
    }
    current = unchanged | found
    return found | {
        sensor_id: current[successor]
        for sensor_id, successor in known.items()
        if sensor_id not in after and successor in current
    }


class ClimateHub:
    """
    One instance per network, shared by the config entries of that network.

    A network not tied to a city has one per area instead.
    """

    def __init__(
        self,
        hass: HomeAssistant,
        provider: Provider,
        store: Store[dict[str, Any]],
        area: Area | None = None,
    ) -> None:
        """Set up limiters with the network's limits, and the caches."""
        self._hass = hass
        self.provider = provider
        self.area = area
        self._store = store
        self._settings: Store[dict[str, bool]] | None = None
        limits = provider.network.limits
        self._measurement_limiter = RateLimiter(limits.measurements)
        self._sensor_limiter = RateLimiter(limits.station_list)
        self._measurements: dict[str, _CachedMeasurements] = {}
        self._sensor_locks: dict[str, asyncio.Lock] = {}
        self._bulk_lock = asyncio.Lock()
        self._shared_failure: tuple[datetime, ApiError] | None = None
        self._stations: list[Station] | None = None
        self._stations_fetched_at: datetime | None = None
        self._stations_lock = asyncio.Lock()
        self._sensor_index: dict[str, Station] = {}
        self._sensors: dict[str, ApiSensor] = {}
        self._first_seen: dict[str, str | None] = {}
        self._successors: dict[str, str] = {}
        self._rate_limit_logged = False

    async def async_load_settings(self) -> None:
        """Load the optional hourly limit override shared by all Mannheim locations."""
        if self.provider.network.id == MANNHEIM.id:
            self._settings = Store(
                self._hass, STORAGE_VERSION, SETTINGS_KEY.format(network=MANNHEIM.id)
            )
            try:
                settings = await self._settings.async_load()
            except HomeAssistantError as err:
                LOGGER.warning(
                    "Could not read the request limit setting, the limit stays on: %s",
                    err,
                )
                return
            self._measurement_limiter.enforce_hourly_limit = not (
                isinstance(settings, dict)
                and settings.get(CONF_ALLOW_UNLIMITED_REQUESTS) is True
            )

    async def async_restore_requests(self) -> None:
        """Take over the request windows and pauses from before a restart."""
        requests = await _async_get_request_store(self._hass)
        key = hub_key(self.provider.network.id, self.area)
        requests.async_track(f"{key}.measurements", self._measurement_limiter)
        requests.async_track(f"{key}.stations", self._sensor_limiter)

    @property
    def allow_unlimited_requests(self) -> bool:
        """Return whether the hourly measurement limit has been lifted."""
        return not self._measurement_limiter.enforce_hourly_limit

    @callback
    def async_set_allow_unlimited_requests(self, *, allow: bool) -> None:
        """Change only the hourly measurement limit, preserving Retry-After."""
        if self._settings is not None and allow != self.allow_unlimited_requests:
            # Do not yield between validation and saving the entry options.
            self._measurement_limiter.enforce_hourly_limit = not allow
            self._hass.async_create_task(
                self._settings.async_save({CONF_ALLOW_UNLIMITED_REQUESTS: allow})
            )

    async def async_get_stations(self) -> list[Station]:
        """Return all stations, refreshing the list a day after the last success."""
        async with self._stations_lock:
            now = dt_util.utcnow()
            if (
                self._stations is not None
                and self._stations_fetched_at
                and now - self._stations_fetched_at < self._list_max_age(self._stations)
            ):
                return self._stations
            stored = await self._store.async_load()
            fetched_at = (
                dt_util.parse_datetime(stored["fetched_at"]) if stored else None
            )
            payload = stored["payload"] if stored else None
            first_seen = stored.get("first_seen") if stored else None
            successors = stored.get("successors", {}) if stored else {}
            stations = (
                self.provider.build_stations(payload) if payload is not None else []
            )
            if not stations and self.area is None:
                # A previous version may have saved an empty city list.
                fetched_at = None
            fields = sorted(self.provider.network.fields)
            stored_at = fetched_at
            if stored and stored.get("fields") != fields:
                # Saved by a version that read other fields: refresh it now, or the
                # sensors of a new field would be missing.
                fetched_at = None
            fresh = None
            if fetched_at is None or now - fetched_at >= self._list_max_age(stations):
                fresh = await self._async_fetch_sensor_list()
                if fresh is not None:
                    fresh = self.provider.merge_station_payloads(payload, fresh)
                    refreshed = self.provider.build_stations(fresh)
                    if (
                        stored_at
                        and now - stored_at < self._list_max_age(stations)
                        and self._drops_used_sensor(stations, refreshed)
                    ):
                        # Early refresh: a station may be missing for a moment only,
                        # and a location without its stations does not start.
                        fetched_at, fresh = stored_at, None
                    elif refreshed or self.area is not None:
                        if self.area is None:
                            # Boxes of an area fall silent and come back instead.
                            successors = find_successors(
                                stations, refreshed, successors
                            )
                        stations, payload, fetched_at = refreshed, fresh, now
                    else:
                        LOGGER.warning(
                            "Could not refresh the station list: no stations"
                        )
                        fresh = None
            if payload is None or (not stations and self.area is None):
                msg = "Station list not available"
                raise StationListUnavailableError(msg)
            self._set_stations(stations, fetched_at)
            self._successors = successors
            if fresh is not None:
                if first_seen is not None:
                    # New hardware does not make a known station new.
                    first_seen = {
                        new: first_seen[old]
                        for old, new in successors.items()
                        if old in first_seen
                    } | first_seen
                first_seen = track_first_seen(first_seen, self._sensor_index, now)
                await self._store.async_save(
                    {
                        "fetched_at": now.isoformat(),
                        "payload": payload,
                        "first_seen": first_seen,
                        "successors": successors,
                        "fields": fields,
                    }
                )
            self._first_seen = first_seen or {}
            return required(self._stations)

    def _drops_used_sensor(self, old: list[Station], new: list[Station]) -> bool:
        """Return True if only the old station list serves all sensors in use."""
        before, after = _sensors_by_id(old), _sensors_by_id(new)
        return any(
            sensor_id in before and loses_role(before[sensor_id], after.get(sensor_id))
            for sensor_id in self._sensor_ids_in_use()
        )

    def _block(self, seconds: float) -> None:
        """Pause both limiters: the API's cooldown applies to all its requests."""
        self._sensor_limiter.block_for(seconds)
        self._measurement_limiter.block_for(seconds)

    def _list_max_age(self, stations: list[Station]) -> timedelta:
        if self.area is not None and not stations:
            return EMPTY_AREA_LIST_MAX_AGE
        return SENSOR_LIST_MAX_AGE

    async def _async_fetch_sensor_list(self) -> dict[str, Any] | None:
        if self._sensor_limiter.wait_time():
            LOGGER.debug("Sensor list budget exhausted, using stored copy")
            return None
        self._sensor_limiter.acquire()
        try:
            return await self.provider.async_get_station_payload()
        except ApiRateLimitError as err:
            self._block(err.retry_after)
            LOGGER.debug("Station list request rate limited")
            return err.station_payload
        except ApiError as err:
            LOGGER.warning("Could not refresh the station list: %s", err)
        return None

    def _set_stations(
        self, stations: list[Station], fetched_at: datetime | None
    ) -> None:
        self._stations = stations
        self._stations_fetched_at = fetched_at
        self._sensors = _sensors_by_id(stations)
        self._sensor_index = {
            sensor.id: station
            for station in stations
            for sensor in (station.temperature_sensor, station.wind_sensor)
            if sensor
        }

    def station_for_sensor(self, sensor_id: str) -> Station | None:
        """Return the station a sensor belongs to (after async_get_stations)."""
        return self._sensor_index.get(sensor_id)

    def listed_sensor(self, sensor_id: str) -> ApiSensor | None:
        """Return a sensor as in the current station list."""
        return self._sensors.get(sensor_id)

    def successor(self, sensor_id: str) -> str | None:
        """Return the listed sensor that replaced one the station list lacks."""
        new = self._successors.get(sensor_id)
        if sensor_id in self._sensors or new not in self._sensors:
            return None
        return new

    def is_new(self, sensor_id: str) -> bool:
        """Return True if the sensor was added to the station list recently."""
        first_seen = self._first_seen.get(sensor_id)
        seen = dt_util.parse_datetime(first_seen) if first_seen else None
        return seen is not None and dt_util.utcnow() - seen < NEW_STATION_PERIOD

    def cached_measurements(self, sensor_id: str) -> list[Measurement] | None:
        """Return the last fetched measurements (possibly stale), None if never."""
        cached = self._measurements.get(sensor_id)
        return cached.measurements if cached else None

    def _shared_interval(self) -> timedelta | None:
        """Return the shortest update interval if all locations share a response."""
        if self.area is not None or not isinstance(self.provider, BulkProvider):
            return None
        intervals = [
            entry.options.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL_MIN)
            for entry, _ in hub_entries(self._hass, self.provider.network.id)
        ]
        return timedelta(minutes=min(intervals)) if intervals else None

    def _cache_ttl(self) -> timedelta:
        """Return how long measurements are used without a new request."""
        interval = self._shared_interval()
        return interval - SHARED_RESPONSE_MARGIN if interval else MEASUREMENT_CACHE_TTL

    def next_response_in(self, sensor_id: str) -> timedelta | None:
        """Return the delay if the location should follow the next shared request."""
        interval = self._shared_interval()
        if interval is None:
            return None
        now = dt_util.utcnow()
        if self._shared_failure:
            remaining = interval - (now - self._shared_failure[0])
            return remaining if remaining > timedelta(0) else None
        cached = self._measurements.get(sensor_id)
        if cached is None:
            return None
        age = now - cached.fetched_at
        return interval - age if SHARED_RESPONSE_MARGIN < age < interval else None

    async def async_get_measurements(
        self, sensor_id: str, *, follow_shared_interval: bool = False
    ) -> list[Measurement]:
        """
        Return recent measurements of a sensor, from cache if fresh enough.

        Raises RequestDeferredError when the request budget is used up or the API
        asked us to back off, SensorNotFoundError and ApiConnectionError otherwise.
        Set follow_shared_interval for a running location to share failures for the
        full interval. During setup, only the short failure cache applies.
        """
        lock = (
            self._sensor_locks.setdefault(sensor_id, asyncio.Lock())
            if isinstance(self.provider, SensorProvider)
            else self._bulk_lock
        )
        async with lock:
            cached = self._measurements.get(sensor_id)
            now = dt_util.utcnow()
            if cached and now - cached.fetched_at < self._cache_ttl():
                return cached.measurements
            if self._shared_failure:
                failure_ttl = SHARED_FAILURE_TTL
                if follow_shared_interval and (interval := self._shared_interval()):
                    failure_ttl = max(failure_ttl, interval)
                failed_at, error = self._shared_failure
                if now - failed_at < failure_ttl:
                    raise error
            if wait := self._measurement_limiter.wait_time():
                raise RequestDeferredError(wait)
            self._measurement_limiter.acquire()
            try:
                fetched = await self._async_fetch_measurements(sensor_id)
            except ApiRateLimitError as err:
                # The API cooldown supersedes any failure cached before this attempt.
                self._shared_failure = None
                self._block(err.retry_after)
                self._log_rate_limit(err.retry_after)
                raise RequestDeferredError(err.retry_after) from err
            except ApiError as err:
                if self._shared_interval():
                    self._shared_failure = (dt_util.utcnow(), err)
                raise
            self._shared_failure = None
            self._rate_limit_logged = False
            for fetched_id, measurements in fetched.items():
                self._measurements[fetched_id] = _CachedMeasurements(now, measurements)
            return fetched[sensor_id]

    async def _async_fetch_measurements(
        self, sensor_id: str
    ) -> dict[str, list[Measurement]]:
        """Fetch one sensor, or all sensors in use with one bulk request."""
        provider = self.provider
        if isinstance(provider, SensorProvider):
            return {sensor_id: await provider.async_get_measurements(sensor_id)}
        if not isinstance(provider, BulkProvider):
            msg = f"Unsupported provider {type(provider).__name__}"
            raise TypeError(msg)
        sensor_ids = self._sensor_ids_in_use() | {sensor_id}
        fetched = await provider.async_get_all_measurements(
            [self._sensors[s] for s in sensor_ids if s in self._sensors]
        )
        # A sensor missing from the response has no recent measurements. Keep the other
        # stations too: a location may select one before the next request is allowed.
        return {s: [] for s in sensor_ids} | fetched

    def _sensor_ids_in_use(self) -> set[str]:
        """Return the sensors all enabled locations poll from the hub, set up or not."""
        return {
            sensor_id
            for _, sensor_ids in hub_entries(
                self._hass, self.provider.network.id, self.area
            )
            for sensor_id in sensor_ids
        }

    def _log_rate_limit(self, retry_after: float) -> None:
        # Warn once per streak; other clients on the same IP may cause this.
        if self._rate_limit_logged:
            LOGGER.debug("Still rate limited, retry after %.0f s", retry_after)
            return
        self._rate_limit_logged = True
        LOGGER.warning(
            "The climate API rate limit was hit (retry after %.0f s). Missing "
            "values are fetched afterwards. Other devices or scripts using "
            "%s from the same internet connection share the limit",
            retry_after,
            self.provider.network.host,
        )

    def diagnostics(self) -> dict[str, Any]:
        """Return hub state for diagnostics."""
        return {
            "stations": len(self._stations or []),
            "stations_fetched_at": self._stations_fetched_at,
            "new_sensors": sorted(s for s in self._first_seen if self.is_new(s)),
            "cached_sensors": len(self._measurements),
            "rate_limited": self._measurement_limiter.blocked,
            "allow_unlimited_requests": self.allow_unlimited_requests,
            "seconds_until_next_request": round(self._measurement_limiter.wait_time()),
        }


def network_entries(
    hass: HomeAssistant, network_id: str, area: Area | None = None
) -> list[ConfigEntry]:
    """Return the enabled config entries (locations) of a network or an area."""
    return [
        entry
        for entry in hass.config_entries.async_entries(DOMAIN)
        if not entry.disabled_by
        and entry.data.get(CONF_NETWORK) == network_id
        and Area.from_data(entry.data.get(CONF_AREA)) == area
    ]


def hub_entries(
    hass: HomeAssistant, network_id: str, area: Area | None = None
) -> list[tuple[ConfigEntry, list[str]]]:
    """
    Return the enabled locations that poll a hub, with the sensors they poll.

    These are the locations of the network or area, and for an area also the city
    network locations that added stations of it.
    """
    result = [
        (entry, selected_sensor_ids(entry.options))
        for entry in network_entries(hass, network_id, area)
    ]
    if area is None:
        return result
    for entry in hass.config_entries.async_entries(DOMAIN):
        extra = ExtraNetwork.from_options(entry.options)
        if (
            not entry.disabled_by
            and extra
            and extra.network_id == network_id
            and extra.area == area
        ):
            result.append((entry, list(extra.sensor_ids)))
    return result


def hub_key(network_id: str, area: Area | None) -> str:
    """Return the key of a hub and its stored station list."""
    return f"{network_id}_{area.key}" if area else network_id


async def _async_load_request_store(hass: HomeAssistant) -> RequestStore:
    requests = RequestStore(hass)
    await requests.async_load()
    return requests


async def _async_get_request_store(hass: HomeAssistant) -> RequestStore:
    # A task, so hubs created at the same time wait for one load.
    task = hass.data.get(DATA_REQUESTS)
    if task is None:
        task = hass.async_create_task(_async_load_request_store(hass))
        hass.data[DATA_REQUESTS] = task
    # All networks share the task: a cancelled setup must not cancel it.
    return await asyncio.shield(task)


async def _async_create_hub(
    hass: HomeAssistant, network_id: str, area: Area | None
) -> ClimateHub:
    provider = await async_create_provider(hass, network_id, area)
    store = Store[dict[str, Any]](
        hass, STORAGE_VERSION, STORAGE_KEY.format(network=hub_key(network_id, area))
    )
    hub = ClimateHub(hass, provider, store, area)
    await hub.async_load_settings()
    await hub.async_restore_requests()
    return hub


async def async_get_hub(
    hass: HomeAssistant, network_id: str, area: Area | None = None
) -> ClimateHub:
    """
    Return the hub of a network, or of an area of an area network, on first use.

    Raises UnknownNetworkError for a network id without provider, and for an area
    network without area.
    """
    providers = PROVIDERS if area is None else AREA_PROVIDERS
    if network_id not in providers:
        msg = f"Unknown network {network_id!r} (area {area})"
        raise UnknownNetworkError(msg)
    hubs = hass.data.setdefault(DATA_HUBS, {})
    key = hub_key(network_id, area)
    # A task, so concurrent first calls share one hub.
    if key not in hubs:
        hubs[key] = hass.async_create_task(_async_create_hub(hass, network_id, area))
    return await hubs[key]


async def async_get_entry_hub(
    hass: HomeAssistant, data: Mapping[str, Any]
) -> ClimateHub:
    """Return the hub of a config entry's data (UnknownNetworkError as above)."""
    return await async_get_hub(
        hass, str(data.get(CONF_NETWORK)), Area.from_data(data.get(CONF_AREA))
    )
