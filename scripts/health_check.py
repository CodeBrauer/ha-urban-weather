"""
Check that each network delivers fresh data and append the result to the status history.

    PYTHONPATH=. .venv/bin/python scripts/health_check.py status/history.json

Reads every network in PROVIDERS once with the integration's own provider code: the
station list and the measurements of a few sensors. Networks not tied to a city
(AREA_PROVIDERS) are read in CHECKED_AREA. A network is

- ok: stations parsed and most sampled sensors have a measurement within max_age;
- degraded: reachable, but the data is stale (or there is nothing to sample);
- down: the request fails or the response cannot be parsed, in each of CHECK_ATTEMPTS
  checks RETRY_DELAY_S apart (a single failure can be a blip of the source).

The history (JSON, the last HISTORY_DAYS days per network) feeds the status page of the
docs site; older checks, and all checks of networks that no longer exist, move to one
archive file per month (ARCHIVE_DIR next to the history, e.g. archive/2026-11.json, in
the same format). .github/workflows/health.yml runs this script and stores the files
on the status-data branch. A network that is down gets a warning on the run.

A network can be read through another URL, for example a proxy, when its server does
not answer the machine running the check: HEALTH_CHECK_ENDPOINT_<NETWORK ID> (e.g.
HEALTH_CHECK_ENDPOINT_KARLSRUHE) replaces its endpoint. Errors are stored and printed
with the real endpoint, so the replacement never appears in the history. Only providers
that read the endpoint per request support it, not Mannheim's API client.
"""

from __future__ import annotations

import asyncio
import json
import os
import sys
import tempfile
from dataclasses import asdict, dataclass, replace
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from pathlib import Path
from typing import TYPE_CHECKING, Any
from unittest.mock import patch
from urllib.parse import urlsplit

import aiohttp
from homeassistant.core import HomeAssistant

from custom_components.urban_weather import providers
from custom_components.urban_weather.provider import (
    ApiSensor,
    Area,
    BulkProvider,
    Measurement,
    Provider,
    SensorNotFoundError,
    SensorProvider,
)
from custom_components.urban_weather.providers import AREA_PROVIDERS, PROVIDERS
from custom_components.urban_weather.providers.opensensemap import (
    OpenSenseMapProvider,
)

if TYPE_CHECKING:
    from collections.abc import Collection, Mapping, Sequence

    from custom_components.urban_weather.provider import Network
    from custom_components.urban_weather.stations import Station

HISTORY_DAYS = 30
ARCHIVE_DIR = "archive"
# Sensors read per check: one request each for per-sensor networks (Mannheim), one
# request for all of them for bulk networks.
SENSOR_SAMPLE = 3
BULK_SAMPLE = 20
# Share of sampled sensors with fresh data below which a network counts as degraded.
MIN_FRESH_SHARE = 0.5
ERROR_LENGTH = 200
# Münster: many boxes of area networks with fresh values.
CHECKED_AREA = Area.around(51.96, 7.63)
# openSenseMap discovers its boxes with many requests; the check lists one tile and
# reads one box, which is then sampled: 4 requests like the other networks.
CHECKED_SPLIT_DEPTH = 0
CHECKED_BOXES = 1
TIMEOUT = aiohttp.ClientTimeout(total=60)
ENDPOINT_OVERRIDE_PREFIX = "HEALTH_CHECK_ENDPOINT_"
CHECK_ATTEMPTS = 3
RETRY_DELAY_S = 60


class Status(StrEnum):
    """Health of a network at one check."""

    OK = "ok"
    DEGRADED = "degraded"
    DOWN = "down"


@dataclass(frozen=True)
class Result:
    """Outcome of checking one network."""

    status: Status
    stations: int = 0
    sampled: int = 0
    fresh: int = 0
    newest_age: int | None = None  # minutes
    error: str | None = None


def endpoint_override(network_id: str) -> str | None:
    """Return the URL to read a network from instead of its endpoint, if set."""
    return (
        os.environ.get(ENDPOINT_OVERRIDE_PREFIX + network_id.upper(), "").strip()
        or None
    )


def redact(result: Result, network: Network, override: str) -> Result:
    """Replace the override, and its host, with the real endpoint in the error."""
    if not result.error:
        return result
    error = result.error.replace(override, network.endpoint)
    if host := urlsplit(override).hostname:
        error = error.replace(host, network.host)
    return replace(result, error=error)


def sample(stations: Sequence[Station], count: int) -> list[ApiSensor]:
    """Return up to `count` sensors spread evenly over the station list."""
    sensors = [
        sensor
        for station in stations
        if (sensor := station.temperature_sensor or station.wind_sensor)
    ]
    if len(sensors) <= count:
        return sensors
    return [sensors[index * len(sensors) // count] for index in range(count)]


def rate(
    stations: int,
    measurements: Mapping[str, list[Measurement]],
    sampled: int,
    now: datetime,
    max_age: timedelta,
) -> Result:
    """Rate a network from its station count and the measurements of its sample."""
    if not stations:
        return Result(Status.DOWN, error="No stations in the station list")
    if not sampled:
        return Result(Status.DEGRADED, stations, error="No sensors to sample")
    newest = [
        max(m.timestamp for m in readings)
        for readings in measurements.values()
        if readings
    ]
    fresh = sum(now - timestamp <= max_age for timestamp in newest)
    newest_age = int((now - max(newest)).total_seconds() // 60) if newest else None
    status = Status.OK if fresh / sampled >= MIN_FRESH_SHARE else Status.DEGRADED
    return Result(status, stations, sampled, fresh, newest_age)


async def async_measurements(
    provider: Provider, sensors: list[ApiSensor]
) -> dict[str, list[Measurement]]:
    """Read the sensors the way the integration does, only those of the sample."""
    if isinstance(provider, BulkProvider):
        # Some networks return every station, whatever the request names.
        readings = await provider.async_get_all_measurements(sensors)
        return {sensor.id: readings.get(sensor.id, []) for sensor in sensors}
    if not isinstance(provider, SensorProvider):
        msg = f"Unknown provider type {type(provider).__name__}"
        raise TypeError(msg)
    readings = {}
    for sensor in sensors:
        try:
            readings[sensor.id] = await provider.async_get_measurements(sensor.id)
        except SensorNotFoundError:
            readings[sensor.id] = []
    return readings


async def async_check(provider: Provider, now: datetime) -> Result:
    """Check one network; any failure, including a changed format, means down."""
    if isinstance(provider, OpenSenseMapProvider):
        provider.max_split_depth = CHECKED_SPLIT_DEPTH
        provider.max_box_requests = CHECKED_BOXES
    try:
        stations = provider.build_stations(await provider.async_get_station_payload())
        count = BULK_SAMPLE if isinstance(provider, BulkProvider) else SENSOR_SAMPLE
        sensors = sample(stations, count)
        measurements = await async_measurements(provider, sensors)
    except Exception as err:  # noqa: BLE001 - every failure is an outage of the source
        return Result(Status.DOWN, error=f"{type(err).__name__}: {err}"[:ERROR_LENGTH])
    return rate(
        len(stations), measurements, len(sensors), now, provider.network.max_age
    )


async def async_check_with_retry(provider: Provider, now: datetime) -> Result:
    """Check one network; repeat the check while it is down, up to CHECK_ATTEMPTS."""
    result = await async_check(provider, now)
    for attempt in range(2, CHECK_ATTEMPTS + 1):
        if result.status is not Status.DOWN:
            break
        # Without the error: it may contain an endpoint override.
        print(
            f"{provider.network.id}: down, attempt {attempt} of {CHECK_ATTEMPTS} "
            f"in {RETRY_DELAY_S} s"
        )
        await asyncio.sleep(RETRY_DELAY_S)
        # Rated at its own time: data read minutes after `now` would look younger.
        result = await async_check(provider, datetime.now(UTC))
    return result


async def async_check_all(now: datetime) -> dict[str, tuple[str, Result]]:
    """Return the name and result of every network."""
    results = {}
    with tempfile.TemporaryDirectory() as config_dir:
        hass = HomeAssistant(config_dir)
        async with aiohttp.ClientSession(timeout=TIMEOUT) as session:
            # Home Assistant's shared session needs its network and zeroconf setup; a
            # plain session is enough outside a running instance.
            with patch.object(
                providers, "async_get_clientsession", return_value=session
            ):
                created = [await create(hass) for create in PROVIDERS.values()]
                created += [
                    await create_area(hass, CHECKED_AREA)
                    for create_area in AREA_PROVIDERS.values()
                ]
                for provider in created:
                    network = provider.network
                    if override := endpoint_override(network.id):
                        provider.network = replace(network, endpoint=override)
                    result = await async_check_with_retry(provider, now)
                    if override:
                        result = redact(result, network, override)
                    results[network.id] = (network.name, result)
        await hass.async_stop(force=True)
    return results


def update_history(
    history: Mapping[str, Any],
    results: Mapping[str, tuple[str, Result]],
    now: datetime,
) -> dict[str, Any]:
    """Append the results; drop checks older than HISTORY_DAYS and removed networks."""
    cutoff = now - timedelta(days=HISTORY_DAYS)
    networks = {}
    for network_id, (name, result) in results.items():
        previous = history.get("networks", {}).get(network_id, {}).get("checks", [])
        checks = [c for c in previous if datetime.fromisoformat(c["time"]) >= cutoff]
        checks.append({"time": now.isoformat(timespec="seconds"), **asdict(result)})
        networks[network_id] = {"name": name, "checks": checks}
    return {"updated": now.isoformat(timespec="seconds"), "networks": networks}


def expired(
    history: Mapping[str, Any], current: Collection[str], now: datetime
) -> dict[str, dict[str, Any]]:
    """
    Return the checks that leave the history, by month (YYYY-MM) and network.

    These are the checks older than HISTORY_DAYS and all checks of networks that are
    not current (removed from PROVIDERS).
    """
    cutoff = now - timedelta(days=HISTORY_DAYS)
    months: dict[str, dict[str, Any]] = {}
    for network_id, network in history.get("networks", {}).items():
        for check in network["checks"]:
            if (
                network_id in current
                and datetime.fromisoformat(check["time"]) >= cutoff
            ):
                continue
            month = months.setdefault(check["time"][:7], {})
            month.setdefault(network_id, {"name": network["name"], "checks": []})
            month[network_id]["checks"].append(check)
    return months


def archive(directory: Path, months: Mapping[str, Mapping[str, Any]]) -> None:
    """
    Append the checks to the archive file of their month.

    A check already archived (same network and time) is skipped, so a run that wrote
    the archive but not the history can be repeated.
    """
    for month, networks in months.items():
        path = directory / f"{month}.json"
        stored = read_json(path).get("networks", {})
        for network_id, network in networks.items():
            checks = stored.get(network_id, {}).get("checks", [])
            archived = {check["time"] for check in checks}
            stored[network_id] = {
                "name": network["name"],
                "checks": checks
                + [c for c in network["checks"] if c["time"] not in archived],
            }
        write_json(path, {"networks": stored})


def read_json(path: Path) -> dict[str, Any]:
    """Return the content of a JSON file, empty if it does not exist."""
    return json.loads(path.read_text("utf-8")) if path.exists() else {}


def write_json(path: Path, content: Mapping[str, Any]) -> None:
    """Write a JSON file, creating its directory."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(content, ensure_ascii=False) + "\n", "utf-8")


def main() -> None:
    """
    Check all networks, update the history file, warn about networks that are down.

    A network that is down is an outage of its source, shown on the status page: it
    gets a warning on the run instead of failing it.
    """
    if len(sys.argv) != 2:  # noqa: PLR2004
        sys.exit(f"Usage: {sys.argv[0]} <history.json>")
    path = Path(sys.argv[1])
    history = read_json(path)
    now = datetime.now(UTC)
    results = asyncio.run(async_check_all(now))
    archive(path.parent / ARCHIVE_DIR, expired(history, results.keys(), now))
    write_json(path, update_history(history, results, now))
    for network_id, (_, result) in results.items():
        print(f"{network_id}: {result}")
    for name, result in results.values():
        if result.status is Status.DOWN:
            print(f"::warning title=Network down::{name}: {result.error}")


if __name__ == "__main__":
    main()
