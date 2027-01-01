"""Tests for scripts/social_preview.py, which draws the supported networks."""

from __future__ import annotations

import importlib.util
import sys
from dataclasses import replace
from pathlib import Path
from typing import TYPE_CHECKING
from unittest.mock import patch

import pytest

from custom_components.urban_weather.providers import PROVIDERS

if TYPE_CHECKING:
    from types import ModuleType

ROOT = Path(__file__).parent.parent
SCRIPT = ROOT / "scripts" / "social_preview.py"
# Taken before the autouse fixture `only_mannheim` removes the other networks.
NETWORK_IDS = set(PROVIDERS)


def load_script(path: Path = SCRIPT) -> ModuleType:
    """Import a script (scripts/ is no package)."""
    spec = importlib.util.spec_from_file_location(path.stem, path)
    assert spec
    assert spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module  # dataclasses look up their module
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def script() -> ModuleType:
    """Return the script as module."""
    return load_script()


def test_every_network_has_a_city(script: ModuleType) -> None:
    """A new network fails here until it is drawn on the image."""
    assert set(script.CITIES) == NETWORK_IDS, (
        "add the network to CITIES in scripts/social_preview.py"
    )


def test_image_names_every_city_and_the_counts(script: ModuleType) -> None:
    """Subtitle and pills follow from the table."""
    svg = script.build_svg()
    for city in script.map_cities():
        assert f">{city.name}</text>" in svg, f"marker label of {city.name}"
    assert f">{len(NETWORK_IDS)} Messnetze<" in svg
    assert f">{script.station_count()} Stationen<" in svg
    last = list(script.CITIES.values())[-1].name
    assert script.city_list().endswith(f" und {last}"), "ends with the last city"
    for line in script.wrap(f"Klimamessnetze in {script.city_list()}"):
        assert f">{line}</text>" in svg, "the subtitle, wrapped"
    assert svg.count('<path id="') == 4, "DE, AT, CH and LI"


@pytest.mark.parametrize(
    ("stations", "expected"),
    [
        ([400, 76, 70, 100, 90, 120, 23, 13], "800+"),
        ([400, 100], "500+"),
        ([450], "400+"),
    ],
    ids=["current", "exact_hundreds", "rounded_down"],
)
def test_station_count(script: ModuleType, stations: list[int], expected: str) -> None:
    """The total is rounded down to hundreds, so the pill never overstates it."""
    cities = {
        str(index): replace(script.CITIES["basel"], stations=count)
        for index, count in enumerate(stations)
    }
    with patch.object(script, "CITIES", cities):
        assert script.station_count() == expected


def test_city_outside_the_outline_fails(script: ModuleType) -> None:
    """A city off the map is an error, not a marker outside the outline."""
    paris = replace(script.CITIES["basel"], name="Paris", longitude=2.35)
    with (
        patch.dict(script.CITIES, {"paris": paris}),
        pytest.raises(ValueError, match="Paris is outside"),
    ):
        script.build_svg()


def test_city_off_the_map_has_no_marker(script: ModuleType) -> None:
    """A city outside the outline is named and counted, but not drawn."""
    paris = replace(
        script.CITIES["basel"],
        name="Paris",
        longitude=2.35,
        latitude=48.86,
        on_map=False,
    )
    with patch.object(
        script, "CITIES", {"basel": script.CITIES["basel"], "paris": paris}
    ):
        svg = script.build_svg()
    assert " und Paris<" in svg, "named in the subtitle"
    assert ">2 Messnetze<" in svg, "counted"
    assert ">Paris</text>" not in svg, "no marker label"
    assert svg.count('r="5.5"') == 1, "one marker, for Basel"


def test_city_on_the_edge_is_pinned_to_the_outline(script: ModuleType) -> None:
    """A city marked `edge` is drawn at the nearest corner or side of the outline."""
    paris = replace(script.CITIES["basel"], name="Paris", longitude=2.35, edge=True)
    with patch.dict(script.CITIES, {"paris": paris}):
        assert ">Paris</text>" in script.build_svg()
    assert paris.position == script.project(script.LON_WEST, paris.latitude)
    helsinki = script.CITIES["helsinki"]
    assert helsinki.position == script.project(script.LON_EAST, script.LAT_NORTH)


@pytest.mark.parametrize(
    ("names", "expected"),
    [
        (["Basel"], "Basel"),
        (["Basel", "Zürich"], "Basel und Zürich"),
        (["Basel", "Zürich", "Dresden"], "Basel, Zürich und Dresden"),
    ],
    ids=["one", "two", "three"],
)
def test_city_list(script: ModuleType, names: list[str], expected: str) -> None:
    """The cities are listed the German way."""
    cities = {name: replace(script.CITIES["basel"], name=name) for name in names}
    with patch.object(script, "CITIES", cities):
        assert script.city_list() == expected


def test_wrap_keeps_lines_short(script: ModuleType) -> None:
    """Lines break at spaces before LINE_CHARACTERS."""
    lines = script.wrap("Klimamessnetze in " + ", ".join(["Mannheim"] * 8))
    assert all(len(line) <= script.LINE_CHARACTERS for line in lines)
    assert " ".join(lines) == "Klimamessnetze in " + ", ".join(["Mannheim"] * 8)


def test_main_writes_the_file(script: ModuleType, tmp_path: Path) -> None:
    """The CLI writes the SVG to the given path; without one it exits."""
    output = tmp_path / "preview.svg"
    with patch.object(sys, "argv", ["social_preview.py", str(output)]):
        script.main()
    assert output.read_text("utf-8").startswith("<svg ")
    with (
        patch.object(sys, "argv", ["social_preview.py"]),
        pytest.raises(SystemExit, match="Usage"),
    ):
        script.main()


@pytest.mark.usefixtures("script")  # network_overview imports social_preview
@pytest.mark.parametrize("language", ["en", "de"])
def test_overview_images_are_current(language: str) -> None:
    """The committed images of the READMEs match the supported networks."""
    overview = load_script(ROOT / "scripts" / "network_overview.py")
    image = ROOT / "docs" / "screenshots" / language / "networks.svg"
    assert image.read_text("utf-8") == overview.build_svg(language), (
        "run python3 scripts/network_overview.py"
    )
