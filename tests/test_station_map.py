"""Tests for scripts/station_map.py, which writes the stations for the docs map."""

from __future__ import annotations

import importlib.util
import json
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING
from unittest.mock import AsyncMock, patch

import pytest

from custom_components.urban_weather.providers import PROVIDERS
from custom_components.urban_weather.providers.common import OPENSTREETMAP
from custom_components.urban_weather.providers.karlsruhe import KARLSRUHE
from custom_components.urban_weather.providers.mannheim import MANNHEIM

from .common import make_station

if TYPE_CHECKING:
    from types import ModuleType

ROOT = Path(__file__).parent.parent
SCRIPT = ROOT / "scripts" / "station_map.py"
MAP_FILE = ROOT / "docs" / "assets" / "stations.json"
# Taken before the autouse fixture `only_mannheim` removes the other networks.
NETWORK_IDS = set(PROVIDERS)
NOW = datetime(2026, 12, 1, 23, 30, tzinfo=UTC)


@pytest.fixture
def script() -> ModuleType:
    """Return the script as module (scripts/ is no package)."""
    spec = importlib.util.spec_from_file_location("station_map", SCRIPT)
    assert spec
    assert spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_map_file_has_every_network() -> None:
    """A new network fails here until the map file is written again."""
    networks = json.loads(MAP_FILE.read_text("utf-8"))["networks"]
    assert {network["id"] for network in networks} == NETWORK_IDS, (
        "run scripts/station_map.py (see its docstring)"
    )


def test_network_entry(script: ModuleType) -> None:
    """Stations are sorted by code, with rounded coordinates and their label."""
    far, near = make_station("B", 2000), make_station("A", 100)
    entry = script.network_entry(MANNHEIM, [far, near])
    assert entry["id"] == MANNHEIM.id
    assert entry["attribution"] == MANNHEIM.attribution
    assert entry["unofficial"] is False
    assert [station[2] for station in entry["stations"]] == [near.label, far.label]
    latitude, longitude, _ = entry["stations"][0]
    assert latitude == round(near.latitude, script.COORDINATE_DECIMALS)
    assert longitude == round(near.longitude, script.COORDINATE_DECIMALS)


def test_unofficial_network_is_marked(script: ModuleType) -> None:
    """The legend marks networks with NetworkAccess.UNOFFICIAL."""
    assert script.network_entry(KARLSRUHE, [])["unofficial"] is True


def test_map_data(script: ModuleType) -> None:
    """The file has the date of the run, the tiles and the networks in order."""
    data = script.map_data([(MANNHEIM, []), (KARLSRUHE, [])], NOW)
    assert data["updated"] == "2026-12-01"
    assert data["tiles"] == {
        "url": OPENSTREETMAP.url,
        "attribution": OPENSTREETMAP.attribution,
    }
    assert [network["id"] for network in data["networks"]] == [
        MANNHEIM.id,
        KARLSRUHE.id,
    ]


def test_main_writes_the_file(script: ModuleType, tmp_path: Path) -> None:
    """The CLI writes the loaded networks to the given path; without one it exits."""
    output = tmp_path / "stations.json"
    loaded = [(MANNHEIM, [make_station("A", 100)])]
    with (
        patch.object(script, "async_load_all", AsyncMock(return_value=loaded)),
        patch.object(sys, "argv", ["station_map.py", str(output)]),
    ):
        script.main()
    networks = json.loads(output.read_text("utf-8"))["networks"]
    assert [len(network["stations"]) for network in networks] == [1]
    with (
        patch.object(sys, "argv", ["station_map.py"]),
        pytest.raises(SystemExit, match="Usage"),
    ):
        script.main()
