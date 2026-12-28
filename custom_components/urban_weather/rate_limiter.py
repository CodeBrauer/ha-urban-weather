"""Client-side request limits, kept across a restart."""

from __future__ import annotations

import asyncio
import time
from collections import deque
from typing import TYPE_CHECKING, Any

import probatio
from homeassistant.core import callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.storage import Store
from homeassistant.util.hass_dict import HassKey

from .const import (
    DOMAIN,
    LOGGER,
    REQUESTS_KEY,
    REQUESTS_SAVE_DELAY_S,
    STORAGE_VERSION,
    UNUSED_REQUESTS_MAX_AGE_S,
)
from .provider import ApiError

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping

    from homeassistant.core import HomeAssistant

DATA_REQUESTS: HassKey[asyncio.Task[RequestStore]] = HassKey(f"{DOMAIN}_requests")
SECONDS_PER_HOUR = 3600
# State of a rate limiter in the storage. Ages instead of times: only `saved_at`
# depends on a clock that may have been changed when it is read again.
STORED_LIMITER_SCHEMA = probatio.Schema(
    {
        probatio.Required("saved_at"): cv.positive_float,
        probatio.Required("request_ages"): [cv.positive_float],
        probatio.Required("wait"): cv.positive_float,
    }
)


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


async def _async_load_request_store(hass: HomeAssistant) -> RequestStore:
    requests = RequestStore(hass)
    await requests.async_load()
    return requests


async def async_get_request_store(hass: HomeAssistant) -> RequestStore:
    """Return the stored request windows, loaded on first use."""
    # A task, so hubs created at the same time wait for one load.
    task = hass.data.get(DATA_REQUESTS)
    if task is None:
        task = hass.async_create_task(_async_load_request_store(hass))
        hass.data[DATA_REQUESTS] = task
    # All networks share the task: a cancelled setup must not cancel it.
    return await asyncio.shield(task)
