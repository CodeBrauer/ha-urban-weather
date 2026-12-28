"""Tests for scripts/health_check.py, which rates the networks for the status page."""

from __future__ import annotations

import importlib.util
import json
import sys
from datetime import timedelta
from pathlib import Path
from typing import TYPE_CHECKING
from unittest.mock import AsyncMock, MagicMock, call, patch

import pytest
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from custom_components.urban_weather.provider import (
    ApiConnectionError,
    Area,
    Measurement,
    Provider,
    SensorNotFoundError,
)
from custom_components.urban_weather.providers import AREA_PROVIDERS, PROVIDERS
from custom_components.urban_weather.providers.geojson import GeoJsonProvider
from custom_components.urban_weather.providers.mannheim import MANNHEIM
from custom_components.urban_weather.providers.netatmo import NETATMO
from custom_components.urban_weather.providers.opensensemap import (
    OPENSENSEMAP,
    OpenSenseMapProvider,
)
from custom_components.urban_weather.providers.zurich import FEED, ZURICH

from .common import (
    MEASURED_AT,
    OPENSENSEMAP_HOME,
    OPENSENSEMAP_NOW,
    ZURICH_NOW,
    make_station,
    mannheim_provider,
    mock_opensensemap,
    opensensemap_boxes,
    zurich_geojson,
)

if TYPE_CHECKING:
    from types import ModuleType

    from freezegun.api import FrozenDateTimeFactory
    from homeassistant.core import HomeAssistant
    from pytest_homeassistant.test_util.aiohttp import AiohttpClientMocker

SCRIPT = Path(__file__).parent.parent / "scripts" / "health_check.py"
MAX_AGE = timedelta(minutes=40)
# Taken before the autouse fixture `only_mannheim` removes them for each test.
CREATE_OPENSENSEMAP = AREA_PROVIDERS[OPENSENSEMAP.id]
CREATE_NETATMO = AREA_PROVIDERS[NETATMO.id]
CREATE_ZURICH = PROVIDERS[ZURICH.id]


@pytest.fixture(scope="module")
def script() -> ModuleType:
    """Import the script (scripts/ is no package)."""
    spec = importlib.util.spec_from_file_location("health_check", SCRIPT)
    assert spec
    assert spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module  # dataclasses look up their module
    spec.loader.exec_module(module)
    return module


def readings(age: timedelta) -> list[Measurement]:
    """Return one measurement taken `age` before MEASURED_AT."""
    return [Measurement(MEASURED_AT - age, {})]


@pytest.mark.parametrize(
    ("stations", "measurements", "sampled", "expected"),
    [
        (0, {}, 0, ("down", None)),
        (5, {}, 0, ("degraded", None)),
        (5, {"a": readings(timedelta(minutes=10)), "b": []}, 2, ("ok", 10)),
        (
            5,
            {"a": readings(timedelta(hours=2)), "b": readings(timedelta(hours=3))},
            2,
            ("degraded", 120),
        ),
        (5, {"a": [], "b": []}, 2, ("degraded", None)),
    ],
    ids=["no_stations", "no_sensors", "half_fresh", "stale", "no_readings"],
)
def test_rate(
    script: ModuleType,
    stations: int,
    measurements: dict[str, list[Measurement]],
    sampled: int,
    expected: tuple[str, int | None],
) -> None:
    """Half of the sample fresh is enough; stale or missing data degrades."""
    result = script.rate(stations, measurements, sampled, MEASURED_AT, MAX_AGE)
    assert (result.status, result.newest_age) == expected


def test_sample_spreads_over_the_stations(script: ModuleType) -> None:
    """Spread over the list; wind-only stations count, stations without sensors not."""
    stations = [make_station(f"S{i}", 100) for i in range(10)]
    stations.append(make_station("W", 100, temperature=False, wind=True))
    stations.append(make_station("N", 100, temperature=False))
    assert [s.id for s in script.sample(stations, 3)] == ["S0-t", "S3-t", "S7-t"]
    assert len(script.sample(stations[-2:], 3)) == 1


def test_sample_reaches_the_end_of_the_list(script: ModuleType) -> None:
    """Just under twice the sample size, the sample still spans the whole list."""
    stations = [make_station(f"S{i}", 100) for i in range(39)]
    ids = [s.id for s in script.sample(stations, 20)]
    assert len(set(ids)) == 20
    assert ids[-1] == "S37-t", "the last sensor comes from the end of the list"


@pytest.mark.usefixtures("api")
async def test_sensor_network(script: ModuleType, api: MagicMock) -> None:
    """Mannheim: one request per sampled sensor; a missing sensor counts as stale."""
    api.async_get_measurements.side_effect = [
        [Measurement(MEASURED_AT, {})],
        SensorNotFoundError("gone"),
        [Measurement(MEASURED_AT, {})],
    ]
    now = MEASURED_AT + timedelta(minutes=5)
    result = await script.async_check(mannheim_provider(), now)
    assert result.status == "ok"
    assert (result.sampled, result.fresh, result.newest_age) == (3, 2, 5)
    assert api.async_get_measurements.call_count == script.SENSOR_SAMPLE


async def test_bulk_network_counts_only_the_sample(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, script: ModuleType
) -> None:
    """Zürich returns every station; only the sampled ones are rated."""
    aioclient_mock.get(ZURICH.endpoint, json=zurich_geojson())
    provider = GeoJsonProvider(ZURICH, FEED, async_get_clientsession(hass))
    with patch.object(script, "BULK_SAMPLE", 2):
        result = await script.async_check(provider, ZURICH_NOW)
    assert result.status == "ok"
    assert (result.sampled, result.fresh) == (2, 2)
    assert result.stations > result.sampled


@pytest.mark.usefixtures("api")
@pytest.mark.parametrize(
    "error",
    [ApiConnectionError("timeout"), KeyError("temperature")],
    ids=["connection", "changed_format"],
)
async def test_failure_is_down(
    script: ModuleType, api: MagicMock, error: Exception
) -> None:
    """A failed request and a response that no longer parses both mean down."""
    api.async_get_sensors_payload.side_effect = error
    result = await script.async_check(mannheim_provider(), MEASURED_AT)
    assert result.status == "down"
    assert result.error.startswith(type(error).__name__)


async def test_unknown_provider_type_is_down(script: ModuleType) -> None:
    """A provider that is neither per-sensor nor bulk cannot be read."""
    provider = MagicMock(spec=Provider)
    provider.async_get_station_payload = AsyncMock(return_value={})
    provider.build_stations.return_value = [make_station("S", 100)]
    result = await script.async_check(provider, MEASURED_AT)
    assert result.status == "down"
    assert result.error.startswith("TypeError")


@pytest.mark.parametrize(
    ("statuses", "expected"),
    [
        (["down", "ok"], "ok"),
        (["down", "down", "down"], "down"),
        (["degraded"], "degraded"),
    ],
    ids=["recovers", "stays_down", "degraded_not_repeated"],
)
async def test_down_check_is_repeated(
    script: ModuleType,
    freezer: FrozenDateTimeFactory,
    capsys: pytest.CaptureFixture[str],
    statuses: list[str],
    expected: str,
) -> None:
    """Only a down check is repeated, up to CHECK_ATTEMPTS; the last result counts."""
    results = [script.Result(script.Status(s), error="secret") for s in statuses]
    check = AsyncMock(side_effect=results)
    sleep = AsyncMock()
    later = MEASURED_AT + timedelta(minutes=2)
    freezer.move_to(later)
    with (
        patch.object(script, "async_check", check),
        patch.object(script.asyncio, "sleep", sleep),
    ):
        result = await script.async_check_with_retry(mannheim_provider(), MEASURED_AT)
    assert result.status == expected
    retries = len(statuses) - 1
    nows = [c.args[1] for c in check.call_args_list]
    assert nows == [MEASURED_AT] + [later] * retries, "a retry rates at its own time"
    assert sleep.await_args_list == [call(script.RETRY_DELAY_S)] * retries
    output = capsys.readouterr().out
    assert output.count(MANNHEIM.id) == retries
    assert "secret" not in output, "the log never shows the error"


def test_update_history(script: ModuleType) -> None:
    """Checks older than HISTORY_DAYS and removed networks are dropped."""
    old = MEASURED_AT - timedelta(days=script.HISTORY_DAYS + 1)
    recent = MEASURED_AT - timedelta(days=1)
    history = {
        "networks": {
            MANNHEIM.id: {
                "name": "Mannheim",
                "checks": [
                    {"time": old.isoformat(), "status": "ok"},
                    {"time": recent.isoformat(), "status": "down"},
                ],
            },
            "removed": {"name": "Removed", "checks": []},
        }
    }
    result = script.Result(script.Status.OK, 10, 3, 3, 5)
    updated = script.update_history(
        history, {MANNHEIM.id: ("Mannheim", result)}, MEASURED_AT
    )
    assert list(updated["networks"]) == [MANNHEIM.id]
    checks = updated["networks"][MANNHEIM.id]["checks"]
    assert [c["status"] for c in checks] == ["down", "ok"]
    assert checks[-1]["time"] == MEASURED_AT.isoformat()


def test_expired_checks_are_archived_by_month(
    script: ModuleType, tmp_path: Path
) -> None:
    """Old checks and all checks of removed networks go to the file of their month."""
    old = MEASURED_AT - timedelta(days=script.HISTORY_DAYS + 1)
    recent = MEASURED_AT - timedelta(days=1)
    history = {
        "networks": {
            MANNHEIM.id: {
                "name": "Mannheim",
                "checks": [
                    {"time": old.isoformat(), "status": "ok"},
                    {"time": recent.isoformat(), "status": "down"},
                ],
            },
            "removed": {
                "name": "Removed",
                "checks": [{"time": recent.isoformat(), "status": "ok"}],
            },
        }
    }
    months = script.expired(history, [MANNHEIM.id], MEASURED_AT)
    assert {
        month: {n: [c["time"] for c in v["checks"]] for n, v in networks.items()}
        for month, networks in months.items()
    } == {
        old.strftime("%Y-%m"): {MANNHEIM.id: [old.isoformat()]},
        recent.strftime("%Y-%m"): {"removed": [recent.isoformat()]},
    }, "only checks older than HISTORY_DAYS, but every check of a removed network"

    script.archive(tmp_path, months)
    script.archive(tmp_path, months)
    later = old + timedelta(hours=1)
    month = {MANNHEIM.id: {"name": "Mannheim", "checks": [{"time": later.isoformat()}]}}
    script.archive(tmp_path, {f"{old:%Y-%m}": month})
    stored = json.loads((tmp_path / f"{old:%Y-%m}.json").read_text("utf-8"))
    assert stored["networks"][MANNHEIM.id]["name"] == "Mannheim"
    assert [c["time"] for c in stored["networks"][MANNHEIM.id]["checks"]] == [
        old.isoformat(),
        later.isoformat(),
    ], "a later run appends to the month, a repeated one does not archive twice"


async def test_check_all_builds_every_provider(script: ModuleType) -> None:
    """Each network is checked with its name, except those needing an account."""
    result = script.Result(script.Status.OK)
    check = AsyncMock(return_value=result)
    with (
        patch.object(script, "async_check", check),
        patch.dict(
            AREA_PROVIDERS,
            {OPENSENSEMAP.id: CREATE_OPENSENSEMAP, NETATMO.id: CREATE_NETATMO},
        ),
    ):
        results = await script.async_check_all(MEASURED_AT)
    assert results == {
        MANNHEIM.id: (MANNHEIM.name, result),
        OPENSENSEMAP.id: (OPENSENSEMAP.name, result),
    }
    area_provider = check.call_args_list[-1].args[0]
    assert area_provider.area == script.CHECKED_AREA


async def test_check_all_reads_the_override(
    script: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The override is read instead of the endpoint and is redacted in errors."""
    override = "https://proxy.example/secret/query"
    monkeypatch.setenv("HEALTH_CHECK_ENDPOINT_ZURICH", override)
    endpoints = []

    async def check(provider: Provider, _now: object) -> object:
        endpoints.append(provider.network.endpoint)
        return script.Result(
            script.Status.DOWN,
            error=f"ApiConnectionError: Error fetching {override}?f=json: "
            "Cannot connect to host proxy.example:443",
        )

    with (
        patch.dict(PROVIDERS, {ZURICH.id: CREATE_ZURICH}),
        patch.object(script, "async_check_with_retry", check),
    ):
        results = await script.async_check_all(MEASURED_AT)
    assert endpoints == [MANNHEIM.endpoint, override]
    name, result = results[ZURICH.id]
    assert name == ZURICH.name
    assert result.error == (
        f"ApiConnectionError: Error fetching {ZURICH.endpoint}?f=json: "
        f"Cannot connect to host {ZURICH.host}:443"
    )
    assert "secret" not in result.error
    assert results[MANNHEIM.id][1].error.startswith(
        f"ApiConnectionError: Error fetching {override}"
    ), "a network without an override keeps its error unchanged"


@pytest.mark.parametrize("value", ["", "  "], ids=["empty", "blank"])
def test_empty_override_is_ignored(
    script: ModuleType, monkeypatch: pytest.MonkeyPatch, value: str
) -> None:
    """An unset repository secret arrives as an empty variable."""
    monkeypatch.setenv("HEALTH_CHECK_ENDPOINT_KARLSRUHE", value)
    assert script.endpoint_override("karlsruhe") is None


def test_redact_keeps_a_result_without_error(script: ModuleType) -> None:
    """Only an error is rewritten."""
    result = script.Result(script.Status.OK, 10)
    assert script.redact(result, ZURICH, "https://proxy.example/x") is result


@pytest.mark.parametrize(
    ("status", "warned"), [("ok", False), ("degraded", False), ("down", True)]
)
def test_main(
    script: ModuleType,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    status: str,
    warned: bool,  # noqa: FBT001
) -> None:
    """The history is written, and only a network that is down gets a warning."""
    path = tmp_path / "status" / "history.json"
    result = script.Result(script.Status(status), error="HTTP 503")
    results = {MANNHEIM.id: (MANNHEIM.name, result)}
    with (
        patch.object(sys, "argv", ["health_check.py", str(path)]),
        patch.object(script, "async_check_all", AsyncMock(return_value=results)),
    ):
        script.main()
        script.main()
    warning = f"::warning title=Network down::{MANNHEIM.name}: HTTP 503"
    assert (warning in capsys.readouterr().out) is warned
    checks = json.loads(path.read_text("utf-8"))["networks"][MANNHEIM.id]["checks"]
    assert [c["status"] for c in checks] == [status, status], (
        "a second run appends to the file"
    )
    assert not (path.parent / script.ARCHIVE_DIR).exists(), "nothing expired yet"


def test_main_without_path_exits(script: ModuleType) -> None:
    """Without a path the script prints its usage."""
    with (
        patch.object(sys, "argv", ["health_check.py"]),
        pytest.raises(SystemExit, match="Usage"),
    ):
        script.main()


async def test_check_of_opensensemap(
    hass: HomeAssistant,
    script: ModuleType,
    aioclient_mock: AiohttpClientMocker,
    freezer: FrozenDateTimeFactory,
) -> None:
    """One request for the station list and one for all sampled boxes."""
    freezer.move_to(OPENSENSEMAP_NOW)
    mock_opensensemap(aioclient_mock, opensensemap_boxes())
    provider = OpenSenseMapProvider(
        OPENSENSEMAP,
        Area.around(*OPENSENSEMAP_HOME),
        async_get_clientsession(hass),
    )
    result = await script.async_check(provider, OPENSENSEMAP_NOW)
    assert (result.status, result.stations, result.fresh) == (script.Status.OK, 4, 4)
    assert aioclient_mock.call_count == 2
