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
    PERCENTAGE,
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
    from collections.abc import Awaitable, Callable

    from homeassistant.core import HomeAssistant, ServiceCall
    from pytest_homeassistant.test_util.aiohttp import AiohttpClientMocker

REPOSITORY = Path(__file__).parent.parent
BLUEPRINTS = "blueprints/automation/urban_weather"
SENSOR = "sensor.balcony_temperature"
INDOOR_TEMPERATURE = "sensor.bedroom_temperature"
INDOOR_HUMIDITY = "sensor.bedroom_humidity"
OUTDOOR_TEMPERATURE = "sensor.home_temperature"
OUTDOOR_HUMIDITY = "sensor.home_humidity"


@pytest.fixture
def warnings(hass: HomeAssistant) -> list[ServiceCall]:
    """Return the warnings sent by the automation."""
    return async_mock_service(hass, "notify", "phone")


async def let_automation_run() -> None:
    """Run what is due; async_block_till_done would wait for the waiting automation."""
    for _ in range(20):
        await asyncio.sleep(0)


async def set_temperature(
    hass: HomeAssistant,
    value: float | str,
    unit: str = UnitOfTemperature.CELSIUS,
    entity_id: str = SENSOR,
) -> None:
    """Set the state of a temperature sensor."""
    attributes = {ATTR_DEVICE_CLASS: "temperature", ATTR_UNIT_OF_MEASUREMENT: unit}
    hass.states.async_set(entity_id, str(value), attributes)
    await let_automation_run()


async def set_humidity(hass: HomeAssistant, entity_id: str, value: float | str) -> None:
    """Set the state of a humidity sensor."""
    attributes = {ATTR_DEVICE_CLASS: "humidity", ATTR_UNIT_OF_MEASUREMENT: PERCENTAGE}
    hass.states.async_set(entity_id, str(value), attributes)
    await let_automation_run()


async def set_up_blueprint(
    hass: HomeAssistant, config_dir: Path, name: str, inputs: dict[str, Any]
) -> None:
    """Set up an automation from a blueprint as a user would import it."""
    shutil.copytree(REPOSITORY / "blueprints", config_dir / "blueprints")
    hass.config.config_dir = str(config_dir)
    use_blueprint = {
        "path": f"urban_weather/{name}.yaml",
        "input": inputs,
    }
    assert await async_setup_component(
        hass, "automation", {"automation": {"use_blueprint": use_blueprint}}
    )
    await hass.async_block_till_done()
    automations = hass.states.async_all("automation")
    assert [state.state for state in automations] == [STATE_ON], (
        "The automation was not created from the blueprint"
    )


async def set_up_frost_warning(
    hass: HomeAssistant, config_dir: Path, **inputs: Any
) -> None:
    """Set up the frost warning."""
    defaults = {
        "temperature_sensor": SENSOR,
        "warning_actions": [{"action": "notify.phone"}],
    }
    await set_up_blueprint(hass, config_dir, "frost_warning", defaults | inputs)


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


async def set_up_ventilation_advice(
    hass: HomeAssistant, config_dir: Path, **inputs: Any
) -> None:
    """Set up the ventilation advice for a humid room and more humid outdoor air."""
    await set_temperature(hass, 22, entity_id=INDOOR_TEMPERATURE)
    await set_humidity(hass, INDOOR_HUMIDITY, 65)  # dew point 15.1 °C
    await set_temperature(hass, 20, entity_id=OUTDOOR_TEMPERATURE)
    await set_humidity(hass, OUTDOOR_HUMIDITY, 90)  # dew point 18.3 °C
    defaults = {
        "indoor_temperature_sensor": INDOOR_TEMPERATURE,
        "indoor_humidity_sensor": INDOOR_HUMIDITY,
        "outdoor_temperature_sensor": OUTDOOR_TEMPERATURE,
        "outdoor_humidity_sensor": OUTDOOR_HUMIDITY,
        "advice_actions": [{"action": "notify.phone"}],
    }
    await set_up_blueprint(hass, config_dir, "ventilation_advice", defaults | inputs)


async def test_ventilation_compares_dew_points(
    hass: HomeAssistant, tmp_path: Path, warnings: list[ServiceCall]
) -> None:
    """Cold air is drier at a high relative humidity, warm air is not at a low one."""
    await set_up_ventilation_advice(hass, tmp_path)

    await set_temperature(hass, 35, entity_id=OUTDOOR_TEMPERATURE)
    await set_humidity(hass, OUTDOOR_HUMIDITY, 40)
    assert not warnings, "35 °C and 40 % (dew point 19.4 °C) is more humid"
    await set_humidity(hass, OUTDOOR_HUMIDITY, STATE_UNAVAILABLE)
    await set_temperature(hass, 5, entity_id=OUTDOOR_TEMPERATURE)
    await set_humidity(hass, OUTDOOR_HUMIDITY, 95)
    assert len(warnings) == 1, "5 °C and 95 % (dew point 4.3 °C) is drier"


async def test_ventilation_advises_once(
    hass: HomeAssistant, tmp_path: Path, warnings: list[ServiceCall]
) -> None:
    """Values around the margin advise once, new advice follows more humid air."""
    await set_up_ventilation_advice(hass, tmp_path)

    # Dew points at 20 °C: 74 % 15.2 °C, 72 % 14.8 °C, 66 % 13.5 °C, 64 % 13.0 °C
    await set_humidity(hass, OUTDOOR_HUMIDITY, 66)
    assert not warnings, "Less than 2 °C below the indoor dew point is not enough"
    for humidity in (64, 66, 72, 64):
        await set_humidity(hass, OUTDOOR_HUMIDITY, humidity)
    assert len(warnings) == 1, "Values around the margin must advise once"

    await set_humidity(hass, OUTDOOR_HUMIDITY, 74)
    await set_humidity(hass, OUTDOOR_HUMIDITY, 64)
    assert len(warnings) == 2, "Drier air after more humid air must advise again"


async def test_ventilation_indoor_humidity(
    hass: HomeAssistant, tmp_path: Path, warnings: list[ServiceCall]
) -> None:
    """Only a humid room gets advice, and again only after it was aired."""
    await set_up_ventilation_advice(hass, tmp_path)
    await set_humidity(hass, INDOOR_HUMIDITY, 60)
    await set_temperature(hass, 5, entity_id=OUTDOOR_TEMPERATURE)
    assert not warnings, "The limit itself is not above the limit"

    for humidity in (61, 56, 61):
        await set_humidity(hass, INDOOR_HUMIDITY, humidity)
    assert len(warnings) == 1, "Less than 5 % below the limit is not aired"
    for humidity in (55, 61):
        await set_humidity(hass, INDOOR_HUMIDITY, humidity)
    assert len(warnings) == 2, "A room that gets humid again must advise again"


@pytest.mark.parametrize(("only_when_cooler", "expected"), [(False, 1), (True, 0)])
async def test_ventilation_only_when_cooler(
    hass: HomeAssistant,
    tmp_path: Path,
    warnings: list[ServiceCall],
    only_when_cooler: bool,  # noqa: FBT001
    expected: int,
) -> None:
    """Dry but warm outdoor air is advised only without the option."""
    await set_up_ventilation_advice(hass, tmp_path, only_when_cooler=only_when_cooler)
    await set_humidity(hass, OUTDOOR_HUMIDITY, STATE_UNAVAILABLE)
    await set_temperature(hass, 30, entity_id=OUTDOOR_TEMPERATURE)
    await set_humidity(hass, OUTDOOR_HUMIDITY, 20)
    assert len(warnings) == expected

    for _ in range(2):
        await set_temperature(hass, 21, entity_id=OUTDOOR_TEMPERATURE)
        await set_temperature(hass, 22, entity_id=OUTDOOR_TEMPERATURE)
    assert len(warnings) == (2 if only_when_cooler else 1), (
        "Only with the option does air as warm as the room end the advice"
    )


@pytest.mark.parametrize("entity_id", [INDOOR_HUMIDITY, OUTDOOR_HUMIDITY])
async def test_ventilation_missing_humidity(
    hass: HomeAssistant,
    tmp_path: Path,
    warnings: list[ServiceCall],
    caplog: pytest.LogCaptureFixture,
    entity_id: str,
) -> None:
    """A gap (or 0 %, a broken sensor) neither advises nor repeats the advice."""
    gaps = (STATE_UNAVAILABLE, STATE_UNKNOWN, 0)
    await set_up_ventilation_advice(hass, tmp_path)
    await set_humidity(hass, entity_id, STATE_UNAVAILABLE)
    await set_temperature(hass, 5, entity_id=OUTDOOR_TEMPERATURE)
    for missing in gaps:
        await set_humidity(hass, entity_id, missing)
    assert not warnings, "A missing value is no advice"

    for missing in gaps:
        await set_humidity(hass, entity_id, 65)
        await set_humidity(hass, entity_id, missing)
    await set_humidity(hass, entity_id, 65)
    assert len(warnings) == 1, "The same advice must not repeat after a gap"
    assert "Error" not in caplog.text


async def set_up_cooling_advice(
    hass: HomeAssistant, config_dir: Path, **inputs: Any
) -> None:
    """Set up the cooling advice for a room at 26 °C on a hot day."""
    await set_temperature(hass, 26, entity_id=INDOOR_TEMPERATURE)
    await set_temperature(hass, 32, entity_id=OUTDOOR_TEMPERATURE)
    defaults = {
        "indoor_temperature_sensor": INDOOR_TEMPERATURE,
        "outdoor_temperature_sensor": OUTDOOR_TEMPERATURE,
        "advice_actions": [{"action": "notify.phone"}],
    }
    await set_up_blueprint(hass, config_dir, "cooling_advice", defaults | inputs)


async def test_cooling_advises_once_per_evening(
    hass: HomeAssistant, tmp_path: Path, warnings: list[ServiceCall]
) -> None:
    """Values around the margin advise once, the next hot day advises again."""
    await set_up_cooling_advice(hass, tmp_path)

    await set_temperature(hass, 25.5, entity_id=OUTDOOR_TEMPERATURE)
    assert not warnings, "Less than 1 °C cooler is not enough"
    for value in (25, 25.9, 25, 18):
        await set_temperature(hass, value, entity_id=OUTDOOR_TEMPERATURE)
    for value in (22, 26):
        await set_temperature(hass, value, entity_id=INDOOR_TEMPERATURE)
    assert len(warnings) == 1, "One evening must advise once, also after airing"

    await set_temperature(hass, 26, entity_id=OUTDOOR_TEMPERATURE)
    await set_temperature(hass, 25, entity_id=OUTDOOR_TEMPERATURE)
    assert len(warnings) == 2, "The next evening must advise again"


async def test_cooling_indoor_limit(
    hass: HomeAssistant, tmp_path: Path, warnings: list[ServiceCall]
) -> None:
    """A room that is not warm gets no advice."""
    await set_up_cooling_advice(hass, tmp_path)
    await set_temperature(hass, 24, entity_id=INDOOR_TEMPERATURE)
    await set_temperature(hass, 10, entity_id=OUTDOOR_TEMPERATURE)
    assert not warnings, "The limit itself is not above the limit"
    await set_temperature(hass, 24.1, entity_id=INDOOR_TEMPERATURE)
    assert len(warnings) == 1


@pytest.mark.parametrize(
    ("entity_id", "value"), [(INDOOR_TEMPERATURE, 26), (OUTDOOR_TEMPERATURE, 20)]
)
async def test_cooling_missing_values(
    hass: HomeAssistant,
    tmp_path: Path,
    warnings: list[ServiceCall],
    entity_id: str,
    value: int,
) -> None:
    """A gap neither advises nor repeats the advice."""
    await set_up_cooling_advice(hass, tmp_path)
    await set_temperature(hass, STATE_UNAVAILABLE, entity_id=entity_id)
    if entity_id == INDOOR_TEMPERATURE:
        await set_temperature(hass, 20, entity_id=OUTDOOR_TEMPERATURE)
    assert not warnings, "A missing value is no advice"

    for state in (value, STATE_UNAVAILABLE, value, STATE_UNKNOWN, value):
        await set_temperature(hass, state, entity_id=entity_id)
    assert len(warnings) == 1, "The same advice must not repeat after a gap"


@pytest.mark.parametrize("set_up", [set_up_ventilation_advice, set_up_cooling_advice])
async def test_advice_with_fahrenheit_sensor(
    hass: HomeAssistant,
    tmp_path: Path,
    warnings: list[ServiceCall],
    set_up: Callable[..., Awaitable[None]],
) -> None:
    """Sensors in °F and °C can be mixed."""
    fahrenheit = UnitOfTemperature.FAHRENHEIT
    await set_up(hass, tmp_path)
    await set_temperature(hass, 90, fahrenheit, OUTDOOR_TEMPERATURE)
    assert not warnings

    for value in (41, 90, 41):  # 5 °C, 32.2 °C
        await set_temperature(hass, value, fahrenheit, OUTDOOR_TEMPERATURE)
    assert len(warnings) == 2


@pytest.mark.parametrize("set_up", [set_up_ventilation_advice, set_up_cooling_advice])
async def test_advice_after_failing_action_and_restart(
    hass: HomeAssistant,
    tmp_path: Path,
    warnings: list[ServiceCall],
    caplog: pytest.LogCaptureFixture,
    set_up: Callable[..., Awaitable[None]],
) -> None:
    """After a restart the next value advises once, although an action fails."""
    hass.set_state(CoreState.not_running)
    await set_up(
        hass,
        tmp_path,
        advice_actions=[{"action": "notify.phone"}, {"action": "notify.missing"}],
    )
    await set_temperature(hass, 5, entity_id=OUTDOOR_TEMPERATURE)
    await hass.async_start()
    await let_automation_run()
    assert not warnings

    for value in (4, 3):
        await set_temperature(hass, value, entity_id=OUTDOOR_TEMPERATURE)
    assert len(warnings) == 1
    assert "notify.missing" in caplog.text, "The error must be logged"


@pytest.mark.parametrize(
    "name", ["frost_warning", "ventilation_advice", "cooling_advice"]
)
async def test_import_url(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, name: str
) -> None:
    """The source URL and the import buttons in the docs point to the path on main."""
    path = f"{BLUEPRINTS}/{name}.yaml"
    raw = (REPOSITORY / path).read_text(encoding="utf-8")
    url = f"https://github.com/CodeBrauer/ha-urban-weather/blob/main/{path}"
    aioclient_mock.get(
        "https://raw.githubusercontent.com/CodeBrauer/ha-urban-weather/main/" + path,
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
