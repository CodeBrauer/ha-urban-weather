"""Tests for the automation blueprints, run by Home Assistant's own blueprint code."""

from __future__ import annotations

import asyncio
import shutil
from pathlib import Path
from typing import TYPE_CHECKING, Any
from urllib.parse import quote

import pytest
from homeassistant.components.blueprint.importer import fetch_blueprint_from_github_url
from homeassistant.const import (
    ATTR_DEVICE_CLASS,
    ATTR_UNIT_OF_MEASUREMENT,
    STATE_ON,
    STATE_UNAVAILABLE,
    STATE_UNKNOWN,
    UnitOfTemperature,
)
from homeassistant.core import CoreState
from homeassistant.exceptions import HomeAssistantError
from homeassistant.setup import async_setup_component
from pytest_homeassistant.common import async_mock_service

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant, ServiceCall
    from pytest_homeassistant.test_util.aiohttp import AiohttpClientMocker

REPOSITORY = Path(__file__).parent.parent
FROST_WARNING = "blueprints/automation/urban_weather/frost_warning.yaml"
SENSOR = "sensor.balcony_temperature"


@pytest.fixture
def warnings(hass: HomeAssistant) -> list[ServiceCall]:
    """Return the warnings sent by the automation."""
    return async_mock_service(hass, "notify", "phone")


async def let_automation_run() -> None:
    """Run what is due; async_block_till_done would wait for the waiting automation."""
    for _ in range(20):
        await asyncio.sleep(0)


async def set_temperature(
    hass: HomeAssistant, value: float | str, unit: str = UnitOfTemperature.CELSIUS
) -> None:
    """Set the state of the temperature sensor."""
    attributes = {ATTR_DEVICE_CLASS: "temperature", ATTR_UNIT_OF_MEASUREMENT: unit}
    hass.states.async_set(SENSOR, str(value), attributes)
    await let_automation_run()


async def set_up_frost_warning(
    hass: HomeAssistant, config_dir: Path, **inputs: Any
) -> None:
    """Set up an automation from the blueprint as a user would import it."""
    shutil.copytree(REPOSITORY / "blueprints", config_dir / "blueprints")
    hass.config.config_dir = str(config_dir)
    use_blueprint = {
        "path": "urban_weather/frost_warning.yaml",
        "input": {
            "temperature_sensor": SENSOR,
            "warning_actions": [{"action": "notify.phone"}],
            **inputs,
        },
    }
    assert await async_setup_component(
        hass, "automation", {"automation": {"use_blueprint": use_blueprint}}
    )
    await hass.async_block_till_done()
    automations = hass.states.async_all("automation")
    assert [state.state for state in automations] == [STATE_ON], (
        "The automation was not created from the blueprint"
    )


async def test_warns_once_per_frost(
    hass: HomeAssistant, tmp_path: Path, warnings: list[ServiceCall]
) -> None:
    """Values around the limit warn once, a new frost after recovering warns again."""
    await set_temperature(hass, 5)
    await set_up_frost_warning(hass, tmp_path)

    await set_temperature(hass, 2)
    assert not warnings, "The limit itself is not below the limit"
    for value in (1.9, 0, 2.1, 1.9, 2.9, -3):
        await set_temperature(hass, value)
    assert len(warnings) == 1, "One frost must warn once"

    await set_temperature(hass, 3)
    assert len(warnings) == 1, "Recovering must not warn"
    await set_temperature(hass, 1.9)
    assert len(warnings) == 2, "A new frost must warn again"


@pytest.mark.parametrize("missing", [STATE_UNAVAILABLE, STATE_UNKNOWN])
async def test_missing_values(
    hass: HomeAssistant,
    tmp_path: Path,
    warnings: list[ServiceCall],
    caplog: pytest.LogCaptureFixture,
    missing: str,
) -> None:
    """A gap neither warns nor ends a frost, and a frost that begins in it warns."""
    await set_temperature(hass, 5)
    await set_up_frost_warning(hass, tmp_path)

    await set_temperature(hass, missing)
    assert not warnings, "A missing value is no frost"
    await set_temperature(hass, 1)
    assert len(warnings) == 1, "A frost that began during the gap must warn"

    await set_temperature(hass, missing)
    await set_temperature(hass, 1)
    assert len(warnings) == 1, "The same frost must not warn again after a gap"
    assert "Error" not in caplog.text


@pytest.mark.parametrize(
    "broken", ["notify.tablet", "notify.missing"], ids=["fails", "does_not_exist"]
)
async def test_failing_action(
    hass: HomeAssistant,
    tmp_path: Path,
    warnings: list[ServiceCall],
    caplog: pytest.LogCaptureFixture,
    broken: str,
) -> None:
    """A failing action is logged and does not make the others repeat."""
    async_mock_service(
        hass, "notify", "tablet", raise_exception=HomeAssistantError("Tablet offline")
    )
    await set_temperature(hass, 5)
    await set_up_frost_warning(
        hass,
        tmp_path,
        warning_actions=[{"action": "notify.phone"}, {"action": broken}],
    )

    await set_temperature(hass, 1.9)
    expected = "Tablet offline" if broken == "notify.tablet" else broken
    assert expected in caplog.text, "The error must be logged right away"
    for value in (1.5, 1, 0.5):
        await set_temperature(hass, value)
    assert len(warnings) == 1, "One frost must warn once although an action fails"

    await set_temperature(hass, 3)
    await set_temperature(hass, 1.9)
    assert len(warnings) == 2, "A new frost must warn again"


async def test_fahrenheit_sensor(
    hass: HomeAssistant, tmp_path: Path, warnings: list[ServiceCall]
) -> None:
    """The limit in °C also applies to a sensor in °F (2 °C = 35.6 °F)."""
    fahrenheit = UnitOfTemperature.FAHRENHEIT
    await set_temperature(hass, 36, fahrenheit)
    await set_up_frost_warning(hass, tmp_path)

    await set_temperature(hass, STATE_UNAVAILABLE, fahrenheit)
    assert not warnings, "A missing value is no frost"
    await set_temperature(hass, 35, fahrenheit)
    assert len(warnings) == 1

    await set_temperature(hass, 37, fahrenheit)
    await set_temperature(hass, 35, fahrenheit)
    assert len(warnings) == 1, "37 °F is less than 1 °C above the limit"
    await set_temperature(hass, 38, fahrenheit)
    await set_temperature(hass, 35, fahrenheit)
    assert len(warnings) == 2


async def test_own_limit(
    hass: HomeAssistant, tmp_path: Path, warnings: list[ServiceCall]
) -> None:
    """The limit of the user replaces the default."""
    await set_temperature(hass, 5)
    await set_up_frost_warning(hass, tmp_path, threshold=-1.5)

    await set_temperature(hass, -1)
    assert not warnings
    await set_temperature(hass, -2)
    assert len(warnings) == 1


async def test_set_up_during_frost(
    hass: HomeAssistant, tmp_path: Path, warnings: list[ServiceCall]
) -> None:
    """A frost that is already there warns with the next value."""
    await set_temperature(hass, 1)
    await set_up_frost_warning(hass, tmp_path)

    for value in (0.9, 0.5):
        await set_temperature(hass, value)
    assert len(warnings) == 1


@pytest.mark.parametrize("at_start", [1, 5, STATE_UNAVAILABLE, None])
async def test_restart(
    hass: HomeAssistant,
    tmp_path: Path,
    warnings: list[ServiceCall],
    at_start: float | str | None,
) -> None:
    """After a restart a frost warns once, whenever the sensor gets its value."""
    hass.set_state(CoreState.not_running)
    if at_start is not None:
        await set_temperature(hass, at_start)
    await set_up_frost_warning(hass, tmp_path)
    await hass.async_start()
    await let_automation_run()
    assert not warnings

    for value in (1.5, 0.5):
        await set_temperature(hass, value)
    assert len(warnings) == 1


async def test_import_url(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    """The source URL and the import buttons in the docs point to the path on main."""
    raw = (REPOSITORY / FROST_WARNING).read_text(encoding="utf-8")
    url = f"https://github.com/CodeBrauer/ha-urban-weather/blob/main/{FROST_WARNING}"
    aioclient_mock.get(
        "https://raw.githubusercontent.com/CodeBrauer/ha-urban-weather/main/"
        + FROST_WARNING,
        text=raw,
    )

    imported = await fetch_blueprint_from_github_url(hass, url)

    assert imported.blueprint.metadata["source_url"] == url
    assert imported.blueprint.validate() is None
    for language in ("en", "de"):
        page = REPOSITORY / "docs" / language / "user" / "use-cases.md"
        assert f"blueprint_url={quote(url, safe='')})" in page.read_text(
            encoding="utf-8"
        ), f"The import button in {page} has another URL"
