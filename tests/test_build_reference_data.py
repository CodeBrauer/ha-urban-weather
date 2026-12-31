"""Tests for scripts/build_reference_data.py, which writes the Mannheim data files."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path
from typing import TYPE_CHECKING, Any
from unittest.mock import MagicMock
from urllib.error import URLError

import pytest

if TYPE_CHECKING:
    from types import ModuleType

SCRIPT = Path(__file__).parent.parent / "scripts" / "build_reference_data.py"
KNOWN = {"lat": 49.49318, "lon": 8.52132, "name": "Feudenheim"}
GONE = {"lat": 49.48906, "lon": 8.46373, "name": "Innenstadt"}
NEW = (49.45, 8.5)
OTHER_NEW = (49.46, 8.5)
FEW_METRES = 0.00005  # about 5 m


@pytest.fixture
def script(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> ModuleType:
    """Return the script as module, with its own data directory and no pauses."""
    spec = importlib.util.spec_from_file_location("build_reference_data", SCRIPT)
    assert spec
    assert spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    monkeypatch.setattr(module, "ROOT", tmp_path)
    monkeypatch.setattr(module, "DATA_DIR", tmp_path)
    monkeypatch.setattr(module.time, "sleep", MagicMock())
    (tmp_path / "districts.json").write_text(
        json.dumps({"source": {"generated": "2026-10-20"}, "districts": [KNOWN, GONE]})
    )
    return module


@pytest.fixture
def http_get(script: ModuleType, monkeypatch: pytest.MonkeyPatch) -> MagicMock:
    """Replace the requests to Nominatim."""
    mock = MagicMock(return_value=b'{"address": {"suburb": "Rheinau"}}')
    monkeypatch.setattr(script, "_http_get", mock)
    return mock


def sensors_file(tmp_path: Path, *points: tuple[float, float]) -> Path:
    """Write a /sensors response with sensors at (latitude, longitude)."""
    path = tmp_path / "sensors.json"
    path.write_text(
        json.dumps({"sensors": [{"position": [lon, lat]} for lat, lon in points]})
    )
    return path


def districts(tmp_path: Path) -> dict[str, Any]:
    """Return the written file."""
    data: dict[str, Any] = json.loads((tmp_path / "districts.json").read_text())
    return data


@pytest.mark.parametrize(
    "points",
    [
        pytest.param([(KNOWN["lat"], KNOWN["lon"])], id="same position"),
        pytest.param([(KNOWN["lat"] + FEW_METRES, KNOWN["lon"])], id="few metres off"),
        pytest.param([(KNOWN["lon"], KNOWN["lat"])], id="swapped coordinates"),
        pytest.param([], id="empty sensor list"),
    ],
)
def test_nothing_new_keeps_the_file(
    script: ModuleType,
    http_get: MagicMock,
    tmp_path: Path,
    points: list[tuple[float, float]],
) -> None:
    """Without a new location there is no request and no changed date."""
    before = (tmp_path / "districts.json").read_bytes()
    script.build_districts(sensors_file(tmp_path, *points))
    http_get.assert_not_called()
    assert (tmp_path / "districts.json").read_bytes() == before


def test_new_location_is_appended(
    script: ModuleType, http_get: MagicMock, tmp_path: Path
) -> None:
    """Sensors at one spot need one request; entries of gone stations stay."""
    neighbour = (NEW[0] + FEW_METRES, NEW[1])
    script.build_districts(sensors_file(tmp_path, NEW, neighbour))
    http_get.assert_called_once()
    data = districts(tmp_path)
    assert data["districts"] == [
        KNOWN,
        GONE,
        {"lat": NEW[0], "lon": NEW[1], "name": "Rheinau"},
    ]
    assert data["source"]["generated"] != "2026-10-20"


def test_location_without_name_is_skipped(
    script: ModuleType, http_get: MagicMock, tmp_path: Path
) -> None:
    """Nominatim answers 200 with an error for places it does not know."""
    http_get.return_value = b'{"error": "Unable to geocode"}'
    before = (tmp_path / "districts.json").read_bytes()
    script.build_districts(sensors_file(tmp_path, NEW))
    assert (tmp_path / "districts.json").read_bytes() == before


def test_failed_request_keeps_the_file(
    script: ModuleType, http_get: MagicMock, tmp_path: Path
) -> None:
    """A failure halfway writes nothing."""
    http_get.side_effect = [http_get.return_value, URLError("down")]
    before = (tmp_path / "districts.json").read_bytes()
    with pytest.raises(URLError):
        script.build_districts(sensors_file(tmp_path, NEW, OTHER_NEW))
    assert (tmp_path / "districts.json").read_bytes() == before
