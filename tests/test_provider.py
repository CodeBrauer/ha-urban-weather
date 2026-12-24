"""Tests for the provider interface, with a fake network next to Mannheim."""

from __future__ import annotations

import asyncio
from dataclasses import replace
from datetime import timedelta
from typing import TYPE_CHECKING, Any
from unittest.mock import AsyncMock, patch

import pytest
from homeassistant.config_entries import (
    SOURCE_USER,
    ConfigEntryDisabler,
    ConfigEntryState,
)
from homeassistant.const import ATTR_ATTRIBUTION
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.util import dt as dt_util
from pytest_homeassistant.common import MockConfigEntry, async_fire_time_changed

from custom_components.urban_weather import providers
from custom_components.urban_weather.const import (
    CATCH_UP_MARGIN_S,
    CONF_ENVIRONMENT,
    CONF_EXTRA_NETWORK,
    CONF_NETWORK,
    CONF_SCAN_INTERVAL,
    CONF_TEMPERATURE_SENSORS,
    DOMAIN,
    MAX_SELECTED_STATIONS,
    NO_WIND_SENSOR,
    SCAN_INTERVAL_CHOICES_MIN,
    Environment,
    Field,
    NetworkAccess,
)
from custom_components.urban_weather.hub import (
    ExtraNetwork,
    RateLimiter,
    RequestDeferredError,
    UnknownNetworkError,
    async_get_hub,
)
from custom_components.urban_weather.provider import (
    ApiConnectionError,
    ApiRateLimitError,
    ApiSensor,
    Area,
    BulkProvider,
    Measurement,
    Network,
    RequestLimits,
    TileLayer,
    required,
)
from custom_components.urban_weather.providers import AREA_PROVIDERS, PROVIDERS
from custom_components.urban_weather.providers.bern import BERN
from custom_components.urban_weather.providers.bonn import BONN
from custom_components.urban_weather.providers.buerstadt_lampertheim import (
    BUERSTADT_LAMPERTHEIM,
)
from custom_components.urban_weather.providers.karlsruhe import KARLSRUHE
from custom_components.urban_weather.providers.mannheim import MANNHEIM
from custom_components.urban_weather.providers.opensensemap import OPENSENSEMAP
from custom_components.urban_weather.providers.vienna import VIENNA
from custom_components.urban_weather.selection import StationSelection

from .common import (
    CATALOG_SENSOR,
    HOME,
    HOME_DATA,
    MEASUREMENT_AGE,
    NEAREST_SENSOR,
    add_home_entry,
    add_location,
    configure,
    location,
    make_station,
    respond,
    restart,
)

if TYPE_CHECKING:
    from collections.abc import Collection, Generator
    from unittest.mock import MagicMock

    from freezegun.api import FrozenDateTimeFactory
    from homeassistant.core import HomeAssistant
    from homeassistant.helpers import device_registry as dr
    from homeassistant.helpers import entity_registry as er

    from custom_components.urban_weather.stations import Station

pytestmark = pytest.mark.usefixtures("enable_custom_integrations")

FAKE_NETWORK = Network(
    id="fake",
    name="Fake network",
    operator="Fake operator",
    area="Fakeville",
    endpoint="https://fake.example/api",
    fields={"t": Field.TEMPERATURE, "rh": Field.HUMIDITY},
    attribution="Fake data (CC0)",
    access=NetworkAccess.OPEN,
    limits=RequestLimits(
        measurements=((1, 60),),
        station_list=((1, 3600),),
        per_hour=60,
        planned_per_hour=48,
    ),
    tiles=TileLayer(url="https://tiles.example/{z}/{x}/{y}.png", attribution="Fake"),
)
PAYLOAD = {"stations": ["fake1", "fake2"]}
CREATE_MANNHEIM = PROVIDERS[MANNHEIM.id]
FAKE_SENSOR = "fake1-t"


class FakeProvider(BulkProvider):
    """Stations north of HOME without siting data; all sensors in one request."""

    def __init__(self, distance_m: float = 400) -> None:
        """Place the nearest station distance_m from HOME; record the requests."""
        super().__init__(FAKE_NETWORK)
        self.distance_m = distance_m
        self.requests: list[set[str]] = []

    async def async_get_station_payload(self) -> dict[str, Any]:
        """Return a payload only this provider understands."""
        return PAYLOAD

    def build_stations(self, payload: dict[str, Any]) -> list[Station]:
        """Return one station per payload entry, without LCZ and mount zone."""
        return [
            make_station(
                code,
                self.distance_m + index * 200,
                lcz=None,
                zone=None,
                height_above_ground=None,
            )
            for index, code in enumerate(payload["stations"])
        ]

    async def async_get_all_measurements(
        self, sensors: Collection[ApiSensor]
    ) -> dict[str, list[Measurement]]:
        """Return one recent measurement for each requested sensor."""
        self.requests.append({sensor.id for sensor in sensors})
        measurement = Measurement(
            dt_util.utcnow() - MEASUREMENT_AGE,
            {Field.TEMPERATURE: 21.0, Field.HUMIDITY: 50.0},
        )
        return {sensor.id: [measurement] for sensor in sensors}


@pytest.fixture
def provider() -> Generator[FakeProvider]:
    """Make the fake network the only one."""
    fake = FakeProvider()
    with patch.dict(
        PROVIDERS, {FAKE_NETWORK.id: AsyncMock(return_value=fake)}, clear=True
    ):
        yield fake


@pytest.fixture
def two_networks(
    api: MagicMock,  # noqa: ARG001
    provider: FakeProvider,
) -> Generator[FakeProvider]:
    """Offer the fake network next to Mannheim (API client per `api`)."""
    with patch.dict(PROVIDERS, {MANNHEIM.id: CREATE_MANNHEIM}):
        yield provider


def test_network_measurements_come_from_the_field_mapping() -> None:
    """A network measures what its field mapping names."""
    assert FAKE_NETWORK.measurements == {Field.TEMPERATURE, Field.HUMIDITY}
    assert MANNHEIM.measurements == set(Field) - {
        Field.PRECIPITATION,
        Field.PM1,
        Field.PM25,
        Field.PM10,
        Field.ILLUMINANCE,
    }


def test_required_returns_a_set_value_and_rejects_a_missing_one() -> None:
    """A falsy value is still set; only None is missing."""
    assert required(0) == 0
    with pytest.raises(RuntimeError, match="missing"):
        required(None)


def test_provider_defaults_without_reference_data() -> None:
    """Without reference data there is no LCZ and no district."""
    provider = FakeProvider()
    assert provider.lcz(*HOME) is None
    assert provider.district(*HOME) is None


async def test_hub_stores_the_raw_station_list(
    hass: HomeAssistant, hass_storage: dict[str, Any], provider: FakeProvider
) -> None:
    """The hub stores the provider's payload as is and indexes its stations."""
    hub = await async_get_hub(hass, FAKE_NETWORK.id)
    stations = await hub.async_get_stations()
    assert [station.code for station in stations] == PAYLOAD["stations"]
    assert hub.station_for_sensor(FAKE_SENSOR).code == "fake1"
    assert hass_storage["urban_weather.fake.stations"]["data"]["payload"] == PAYLOAD
    assert hub.provider is provider


def add_entry(
    hass: HomeAssistant,
    sensors: list[str],
    network: str = FAKE_NETWORK.id,
    **kwargs: Any,
) -> MockConfigEntry:
    """Add a location of a network (default: fake) polling these sensors."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={CONF_NETWORK: network},
        options={CONF_TEMPERATURE_SENSORS: sensors},
        **kwargs,
    )
    entry.add_to_hass(hass)
    return entry


async def pass_minutes(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, minutes: int, step: int = 60
) -> None:
    """Let time pass in steps of seconds, running the updates that are due."""
    for _ in range(minutes * 60 // step):
        freezer.tick(step)
        async_fire_time_changed(hass)
        await hass.async_block_till_done(wait_background_tasks=True)


async def test_locations_share_one_bulk_request(
    hass: HomeAssistant, provider: FakeProvider, freezer: FrozenDateTimeFactory
) -> None:
    """One request fetches the sensors of the network's enabled locations."""
    add_entry(hass, [FAKE_SENSOR])
    add_entry(hass, ["fake2-t", "gone-t"])
    add_entry(hass, ["fake2-w"], disabled_by=ConfigEntryDisabler.USER)
    add_entry(hass, ["fake1-w"], network=MANNHEIM.id)
    hub = await async_get_hub(hass, FAKE_NETWORK.id)
    await hub.async_get_stations()
    assert await hub.async_get_measurements(FAKE_SENSOR)
    assert await hub.async_get_measurements("fake2-t")
    assert provider.requests == [{FAKE_SENSOR, "fake2-t"}], "known sensors in use"
    assert await hub.async_get_measurements("gone-t") == [], "missing in the response"
    assert len(provider.requests) == 1
    freezer.tick(timedelta(minutes=13, seconds=59))
    await hub.async_get_measurements("fake2-t")
    assert len(provider.requests) == 1, "kept until shortly before the next refresh"
    freezer.tick(timedelta(seconds=1))
    await hub.async_get_measurements("fake2-t")
    assert len(provider.requests) == 2


async def set_up_location(
    hass: HomeAssistant, name: str, interval: int, *, extra: ExtraNetwork | None = None
) -> MockConfigEntry:
    """Set up one more location of the fake network."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id=name,
        data={**HOME_DATA, CONF_NETWORK: FAKE_NETWORK.id},
        options={
            CONF_TEMPERATURE_SENSORS: [FAKE_SENSOR],
            CONF_SCAN_INTERVAL: interval,
            **({CONF_EXTRA_NETWORK: extra.as_options()} if extra else {}),
        },
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


@pytest.mark.parametrize(
    ("network", "intervals", "delay"),
    [
        (BERN, (15, 15), 7),
        (BERN, (15, 15), 10),
        (BERN, (15, 20), 7),
        (FAKE_NETWORK, (20, 20), 10),
        (BUERSTADT_LAMPERTHEIM, (30, 30), 15),
    ],
    ids=["cached", "limited", "mixed", "loose_limit", "low_budget"],
)
async def test_locations_of_a_bulk_network_refresh_together(  # noqa: PLR0913, PLR0917
    hass: HomeAssistant,
    provider: FakeProvider,
    freezer: FrozenDateTimeFactory,
    network: Network,
    intervals: tuple[int, int],
    delay: int,
) -> None:
    """Together they send the requests of the most frequent one, with fresh values."""
    provider.network = replace(FAKE_NETWORK, limits=network.limits)
    first = await set_up_location(hass, "first", intervals[0])
    await pass_minutes(hass, freezer, delay)
    second = await set_up_location(hass, "second", intervals[1])
    await pass_minutes(hass, freezer, 60)

    before = len(provider.requests)
    for _ in range(120):
        await pass_minutes(hass, freezer, 1)
        for entry, interval in ((first, intervals[0]), (second, intervals[1])):
            age = dt_util.utcnow() - entry.runtime_data.data.last_measurement
            assert age - MEASUREMENT_AGE <= timedelta(minutes=interval + 1)
    per_hour = (len(provider.requests) - before) / 2
    assert per_hour <= 60 / min(intervals) <= network.limits.planned_per_hour


@pytest.mark.parametrize(
    ("network", "interval"),
    [(BERN, 15), (BONN, 15), (VIENNA, 10)],
    ids=lambda value: value.id if isinstance(value, Network) else None,
)
async def test_restart_with_a_full_planned_budget(
    hass: HomeAssistant,
    provider: FakeProvider,
    freezer: FrozenDateTimeFactory,
    network: Network,
    interval: int,
) -> None:
    """One restart requests at once, a restart loop stays within the limits."""
    limits = network.limits
    provider.network = replace(FAKE_NETWORK, limits=limits)
    entry = await set_up_location(hass, "home", interval)

    async def restart_home_assistant() -> None:
        assert await hass.config_entries.async_unload(entry.entry_id)
        await restart(hass)
        await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

    await pass_minutes(hass, freezer, 90)
    before = len(provider.requests)
    await pass_minutes(hass, freezer, 60)
    assert len(provider.requests) - before == limits.planned_per_hour

    before = len(provider.requests)
    await restart_home_assistant()
    assert entry.state is ConfigEntryState.LOADED
    assert len(provider.requests) == before + 1

    # The hour before the loop holds the planned requests and the one of the restart.
    before = len(provider.requests)
    for _ in range(4):
        await restart_home_assistant()
    assert entry.state is ConfigEntryState.SETUP_RETRY
    allowed = limits.per_hour - limits.planned_per_hour - 1
    assert len(provider.requests) - before <= allowed

    await pass_minutes(hass, freezer, interval + 1)
    assert entry.state is ConfigEntryState.LOADED, "starts by itself"


async def test_mixed_intervals_share_failed_bulk_requests(
    hass: HomeAssistant, provider: FakeProvider, freezer: FrozenDateTimeFactory
) -> None:
    """The slow location leaves the same gap between attempts during an outage."""
    provider.network = replace(FAKE_NETWORK, limits=KARLSRUHE.limits)
    entries = [
        await set_up_location(hass, "fast", 15),
        await set_up_location(hass, "slow", 20),
    ]
    fetch = AsyncMock(side_effect=ApiConnectionError("down"))
    with patch.object(provider, "async_get_all_measurements", fetch):
        await pass_minutes(hass, freezer, 60, step=10)
    assert fetch.await_count == 4, "the failed attempts count towards the shared budget"

    outage_end = dt_util.utcnow()
    await pass_minutes(hass, freezer, 16, step=10)
    for entry in entries:
        assert entry.runtime_data.data.last_measurement > outage_end - MEASUREMENT_AGE


async def test_first_refresh_only_shares_a_recent_failure(
    hass: HomeAssistant, provider: FakeProvider, freezer: FrozenDateTimeFactory
) -> None:
    """A location in setup can retry before the shared interval ends."""
    fetch = AsyncMock(side_effect=ApiConnectionError("down"))
    entries = [
        MockConfigEntry(
            domain=DOMAIN,
            unique_id=str(number),
            data={**HOME_DATA, CONF_NETWORK: FAKE_NETWORK.id},
            options={CONF_TEMPERATURE_SENSORS: [FAKE_SENSOR]},
        )
        for number in range(2)
    ]
    with patch.object(provider, "async_get_all_measurements", fetch):
        for entry in entries:
            entry.add_to_hass(hass)
            assert not await hass.config_entries.async_setup(entry.entry_id)
            assert entry.state is ConfigEntryState.SETUP_RETRY
        assert fetch.await_count == 1, "setup shares the short failure cache"

    await pass_minutes(hass, freezer, 3, step=5)
    assert all(entry.state is ConfigEntryState.LOADED for entry in entries)
    assert len(provider.requests) == 1


async def test_shared_city_refresh_keeps_the_extra_network_interval(
    hass: HomeAssistant, provider: FakeProvider, freezer: FrozenDateTimeFactory
) -> None:
    """Following the city response leaves the extra area's budget intact."""
    provider.network = replace(FAKE_NETWORK, limits=KARLSRUHE.limits)
    area_provider = FakeProvider()
    area_provider.network = replace(OPENSENSEMAP, fields=FAKE_NETWORK.fields)
    extra = ExtraNetwork(OPENSENSEMAP.id, Area.around(*HOME), ("fake2-t",))
    with patch.dict(
        AREA_PROVIDERS, {OPENSENSEMAP.id: AsyncMock(return_value=area_provider)}
    ):
        await set_up_location(hass, "fast", 15)
        slow = await set_up_location(hass, "slow", 20, extra=extra)
        assert len(slow.runtime_data.data.used) == 2, (
            "the first refresh includes the box"
        )
        await pass_minutes(hass, freezer, 31, step=10)
        assert len(slow.runtime_data.data.used) == 2, "early refreshes keep the box"
        await pass_minutes(hass, freezer, 89, step=10)
        assert len(provider.requests) == 1 + 8, "one city request every 15 minutes"
        assert len(area_provider.requests) == 1 + 6, "one area request every 20 minutes"
        assert await hass.config_entries.async_reload(slow.entry_id)
        assert len(slow.runtime_data.data.used) == 2, "reload includes the box"


async def test_shared_city_refresh_does_not_restore_box_after_failure(
    hass: HomeAssistant, provider: FakeProvider, freezer: FrozenDateTimeFactory
) -> None:
    """An early city refresh cannot bring back a box whose last request failed."""
    provider.network = replace(FAKE_NETWORK, limits=KARLSRUHE.limits)
    area_provider = FakeProvider()
    area_provider.network = replace(OPENSENSEMAP, fields=FAKE_NETWORK.fields)
    extra = ExtraNetwork(OPENSENSEMAP.id, Area.around(*HOME), ("fake2-t",))
    box = Measurement(dt_util.utcnow(), {Field.TEMPERATURE: 21.0})
    with (
        patch.dict(
            AREA_PROVIDERS, {OPENSENSEMAP.id: AsyncMock(return_value=area_provider)}
        ),
        patch.object(
            area_provider, "async_get_all_measurements", return_value={"fake2-t": [box]}
        ),
    ):
        await set_up_location(hass, "fast", 15)
        slow = await set_up_location(hass, "slow", 20, extra=extra)
    assert len(slow.runtime_data.data.used) == 2

    with patch.object(
        area_provider,
        "async_get_all_measurements",
        side_effect=ApiConnectionError("down"),
    ) as fetch:
        await pass_minutes(hass, freezer, 21, step=10)
        assert len(slow.runtime_data.data.used) == 1, "the box request failed"
        await pass_minutes(hass, freezer, 10, step=10)
        assert fetch.await_count == 1, "the early city refresh only reads cache"
        assert len(slow.runtime_data.data.used) == 1, "the failed box stays excluded"

    await pass_minutes(hass, freezer, 10, step=10)
    assert len(area_provider.requests) == 1
    assert len(slow.runtime_data.data.used) == 2, "the next area request recovered"


@pytest.mark.parametrize("offset", [0, 4, 10])
@pytest.mark.parametrize(
    ("network", "interval", "count"),
    [(BUERSTADT_LAMPERTHEIM, 30, 2), (KARLSRUHE, 15, 5)],
    ids=["low_budget", "loose_limit"],
)
async def test_locations_share_a_failed_bulk_request(  # noqa: PLR0913, PLR0917
    hass: HomeAssistant,
    provider: FakeProvider,
    freezer: FrozenDateTimeFactory,
    network: Network,
    interval: int,
    count: int,
    offset: int,
) -> None:
    """An outage sends no more requests than normal operation, and all recover."""
    provider.network = replace(FAKE_NETWORK, limits=network.limits)
    # The locations refresh CATCH_UP_MARGIN_S apart, too close for steps of a minute.
    step = 10
    entries = []
    for number in range(count):
        entries.append(await set_up_location(hass, str(number), interval))
        await pass_minutes(hass, freezer, offset, step)
    fetch = AsyncMock(side_effect=ApiConnectionError("down"))
    with patch.object(provider, "async_get_all_measurements", fetch):
        await pass_minutes(hass, freezer, 120, step)
    assert fetch.await_count <= 2 * 60 / interval

    outage_end = dt_util.utcnow()
    await pass_minutes(hass, freezer, interval + 1, step)
    for entry in entries:
        assert entry.runtime_data.data.last_measurement > outage_end - MEASUREMENT_AGE


async def test_longer_interval_is_kept_next_to_a_shorter_one(
    hass: HomeAssistant, provider: FakeProvider, freezer: FrozenDateTimeFactory
) -> None:
    """A location refreshes early only after it read an older response."""
    await set_up_location(hass, "fast", 15)
    freezer.tick(timedelta(minutes=7))
    slow = (await set_up_location(hass, "slow", 30)).runtime_data
    assert len(provider.requests) == 1
    assert slow.update_interval == timedelta(minutes=8, seconds=CATCH_UP_MARGIN_S)

    freezer.tick(slow.update_interval)
    await slow.async_refresh()
    assert len(provider.requests) == 2
    assert slow.update_interval == timedelta(minutes=30)


async def test_bulk_locations_plan_one_request_together(
    hass: HomeAssistant,
    provider: FakeProvider,  # noqa: ARG001
) -> None:
    """The most frequent location counts, not the sum."""
    add_location(hass, 6, 20, network=FAKE_NETWORK.id)
    add_location(hass, 1, 15, network=FAKE_NETWORK.id)
    hub = await async_get_hub(hass, FAKE_NETWORK.id)
    selection = StationSelection(
        hass,
        hub,
        await hub.async_get_stations(),
        (*HOME, 3000.0, Environment.OPEN_BUILT),
    )
    assert selection.others == 4
    assert selection.planned_requests(1, NO_WIND_SENSOR, 30) == 4
    assert selection.planned_requests(1, NO_WIND_SENSOR, 10) == 6
    payload = await selection.async_map_payload(["fake1-t"], NO_WIND_SENSOR)
    assert payload["budget"]["shared"] is True


@pytest.mark.parametrize("after_failure", [False, True])
async def test_bulk_request_uses_the_network_limits(
    hass: HomeAssistant,
    provider: FakeProvider,
    freezer: FrozenDateTimeFactory,
    *,
    after_failure: bool,
) -> None:
    """A rate-limited bulk request defers all sensors without a second request."""
    fetch = AsyncMock(side_effect=ApiRateLimitError(60))
    hub = await async_get_hub(hass, FAKE_NETWORK.id)
    await hub.async_get_stations()
    add_entry(hass, [FAKE_SENSOR])
    if after_failure:
        with (
            patch.object(
                provider,
                "async_get_all_measurements",
                side_effect=ApiConnectionError("down"),
            ),
            pytest.raises(ApiConnectionError),
        ):
            await hub.async_get_measurements(FAKE_SENSOR)
        freezer.tick(timedelta(minutes=3))
    provider.async_get_all_measurements = fetch
    with pytest.raises(RequestDeferredError):
        # A first refresh can retry after the short failure cache has expired.
        await hub.async_get_measurements(FAKE_SENSOR)
    for sensor_id in (FAKE_SENSOR, "fake2-t"):
        with pytest.raises(RequestDeferredError) as deferred:
            await hub.async_get_measurements(sensor_id, follow_shared_interval=True)
        assert deferred.value.wait == pytest.approx(60)
    assert fetch.await_count == 1
    fetch.side_effect = None
    fetch.return_value = {}
    freezer.tick(60)
    assert (
        await hub.async_get_measurements(FAKE_SENSOR, follow_shared_interval=True) == []
    )
    assert fetch.await_count == 2


@pytest.mark.parametrize("interval", SCAN_INTERVAL_CHOICES_MIN)
async def test_bulk_network_allows_the_most_stations_at_every_interval(
    hass: HomeAssistant,
    provider: FakeProvider,  # noqa: ARG001
    interval: int,
) -> None:
    """The station count costs no requests: one per refresh and location."""
    hub = await async_get_hub(hass, FAKE_NETWORK.id)
    selection = StationSelection(
        hass,
        hub,
        await hub.async_get_stations(),
        (*HOME, 3000.0, Environment.OPEN_BUILT),
        min_interval=interval,
    )
    assert selection.max_stations("fake1-w", interval) == MAX_SELECTED_STATIONS
    assert selection.fitting_interval(MAX_SELECTED_STATIONS, "fake1-w") == interval
    assert selection.planned_requests(MAX_SELECTED_STATIONS, "fake1-w", interval) == (
        60 // interval
    )


async def test_selection_uses_the_network_budget_cost_and_tiles(
    hass: HomeAssistant, provider: FakeProvider
) -> None:
    """Budget, cost per refresh and map tiles come from the provider."""
    hub = await async_get_hub(hass, FAKE_NETWORK.id)
    selection = StationSelection(
        hass,
        hub,
        await hub.async_get_stations(),
        (*HOME, 3000.0, Environment.OPEN_BUILT),
    )
    assert selection.planned_requests(2, NO_WIND_SENSOR, 15) == 4, "one per refresh"
    placeholders = await selection.async_placeholders(["fake1-t"], NO_WIND_SENSOR)
    assert placeholders["budget"] == "48"
    assert placeholders["api_limit"] == "60"
    payload = await selection.async_map_payload(["fake1-t"], NO_WIND_SENSOR)
    assert payload["budget"]["per_hour"] == 48
    assert payload["budget"]["requests"] == [0, 1, 1, 1, 1, 1, 1, 1]
    assert payload["tiles"] == {
        "url": provider.network.tiles.url,
        "attribution": "Fake",
    }


async def test_selection_notes_an_unofficial_network(
    hass: HomeAssistant, provider: FakeProvider
) -> None:
    """Only an unofficial network gets a note below the station recommendation."""
    hub = await async_get_hub(hass, FAKE_NETWORK.id)
    selection = StationSelection(
        hass,
        hub,
        await hub.async_get_stations(),
        (*HOME, 3000.0, Environment.OPEN_BUILT),
    )
    placeholders = await selection.async_placeholders(["fake1-t"], NO_WIND_SENSOR)
    assert placeholders["access_note"] == "", "an open network needs no note"

    provider.network = replace(FAKE_NETWORK, access=NetworkAccess.UNOFFICIAL)
    placeholders = await selection.async_placeholders(["fake1-t"], NO_WIND_SENSOR)
    assert placeholders["access_note"].startswith("\n\n**Unofficial source:**")


async def test_flow_without_reference_data_uses_defaults(
    hass: HomeAssistant,
    provider: FakeProvider,  # noqa: ARG001
) -> None:
    """Without LCZ map and districts: default surroundings, network area as title."""
    with patch("custom_components.urban_weather.async_setup_entry", return_value=True):
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": SOURCE_USER}
        )
        result = await configure(hass, result, location(*HOME))
        assert result["data_schema"]({})[CONF_ENVIRONMENT] == Environment.OPEN_BUILT
        result = await configure(
            hass, result, {CONF_ENVIRONMENT: Environment.OPEN_BUILT}
        )
        result = await configure(hass, result, {"next_step_id": "accept"})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Fakeville"


async def test_entities_name_the_network(
    hass: HomeAssistant,
    provider: FakeProvider,  # noqa: ARG001
    entity_registry: er.EntityRegistry,
    device_registry: dr.DeviceRegistry,
) -> None:
    """Attribution and device info come from the network of the location."""
    entry = add_home_entry(
        hass, network=FAKE_NETWORK.id, **{CONF_TEMPERATURE_SENSORS: [FAKE_SENSOR]}
    )
    assert await hass.config_entries.async_setup(entry.entry_id)
    temperature = entity_registry.async_get_entity_id(
        "sensor", DOMAIN, f"{entry.entry_id}_temperature"
    )
    state = hass.states.get(temperature)
    assert state.state == "21.0"
    assert state.attributes[ATTR_ATTRIBUTION] == "Fake data (CC0)"
    device = device_registry.async_get(entity_registry.async_get(temperature).device_id)
    assert (device.manufacturer, device.model) == ("Fake operator", "Fake network")


async def test_errors_name_the_host_of_the_network(
    hass: HomeAssistant, provider: FakeProvider
) -> None:
    """Without a station list, flow and setup name the host of the network."""
    provider.async_get_station_payload = AsyncMock(
        side_effect=ApiConnectionError("down")
    )
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["description_placeholders"] == {"host": "fake.example"}
    entry = add_home_entry(
        hass, network=FAKE_NETWORK.id, **{CONF_TEMPERATURE_SENSORS: [FAKE_SENSOR]}
    )
    assert not await hass.config_entries.async_setup(entry.entry_id)
    assert entry.state is ConfigEntryState.SETUP_RETRY
    assert entry.reason == "The station list could not be loaded from fake.example"


# Several networks


async def test_flow_suggests_the_network_with_the_nearest_station(
    hass: HomeAssistant,
    two_networks: FakeProvider,  # noqa: ARG001
) -> None:
    """Both networks are in range: the nearest is pre-selected, both can be chosen."""
    with patch("custom_components.urban_weather.async_setup_entry", return_value=True):
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": SOURCE_USER}
        )
        result = await configure(hass, result, location(*HOME))
        assert result["step_id"] == "network"
        schema = result["data_schema"]
        assert schema({})[CONF_NETWORK] == FAKE_NETWORK.id, "fake station at 400 m"
        labels = [
            option["label"] for option in schema.schema[CONF_NETWORK].config["options"]
        ]
        assert labels == ["Fake network · 400 m", "Klimamessnetz Mannheim · 444 m"]

        result = await configure(hass, result, {CONF_NETWORK: MANNHEIM.id})
        result = await configure(
            hass, result, {CONF_ENVIRONMENT: Environment.OPEN_BUILT}
        )
        result = await configure(hass, result, {"next_step_id": "accept"})
    assert result["data"][CONF_NETWORK] == MANNHEIM.id
    assert result["options"][CONF_TEMPERATURE_SENSORS] == [NEAREST_SENSOR]


@pytest.mark.parametrize("unavailable", [False, True], ids=["far", "unavailable"])
async def test_flow_skips_the_choice_with_one_network_in_range(
    hass: HomeAssistant, two_networks: FakeProvider, *, unavailable: bool
) -> None:
    """A network out of range or without station list is not offered."""
    two_networks.distance_m = 20_000
    if unavailable:
        two_networks.distance_m = 400
        two_networks.async_get_station_payload = AsyncMock(
            side_effect=ApiConnectionError("down")
        )
    with patch("custom_components.urban_weather.async_setup_entry", return_value=True):
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": SOURCE_USER}
        )
        result = await configure(hass, result, location(*HOME))
        assert result["step_id"] == "environment"
        result = await configure(
            hass, result, {CONF_ENVIRONMENT: Environment.OPEN_BUILT}
        )
        result = await configure(hass, result, {"next_step_id": "accept"})
    assert result["data"][CONF_NETWORK] == MANNHEIM.id


async def test_two_locations_in_different_networks(
    hass: HomeAssistant,
    hass_storage: dict[str, Any],
    api: MagicMock,
    two_networks: FakeProvider,
    entity_registry: er.EntityRegistry,
) -> None:
    """Each location uses the hub, station list and attribution of its network."""
    api.async_get_measurements.side_effect = respond(
        {CATALOG_SENSOR: {Field.TEMPERATURE: 12.3}}
    )
    mannheim = add_home_entry(hass)
    fake = MockConfigEntry(
        domain=DOMAIN,
        data={**HOME_DATA, CONF_NETWORK: FAKE_NETWORK.id},
        options={CONF_TEMPERATURE_SENSORS: [FAKE_SENSOR]},
    )
    fake.add_to_hass(hass)
    # Setting up the integration sets up all its locations.
    assert await hass.config_entries.async_setup(mannheim.entry_id)
    await hass.async_block_till_done()
    assert fake.state is ConfigEntryState.LOADED

    assert mannheim.runtime_data.hub is await async_get_hub(hass, MANNHEIM.id)
    assert fake.runtime_data.hub is await async_get_hub(hass, FAKE_NETWORK.id)
    assert mannheim.runtime_data.hub is not fake.runtime_data.hub
    assert {"urban_weather.mannheim.stations", "urban_weather.fake.stations"} <= set(
        hass_storage
    )
    assert two_networks.requests == [{FAKE_SENSOR}]
    attributions = {
        entry.entry_id: hass.states.get(
            entity_registry.async_get_entity_id(
                "sensor", DOMAIN, f"{entry.entry_id}_temperature"
            )
        ).attributes[ATTR_ATTRIBUTION]
        for entry in (mannheim, fake)
    }
    assert attributions == {
        mannheim.entry_id: MANNHEIM.attribution,
        fake.entry_id: FAKE_NETWORK.attribution,
    }


async def test_budget_counts_only_locations_of_the_network(
    hass: HomeAssistant,
    two_networks: FakeProvider,  # noqa: ARG001
) -> None:
    """Each network has its own budget, used by its own locations only."""
    add_location(hass, 2, 10)
    add_location(hass, 6, 15, network=FAKE_NETWORK.id)
    location_tuple = (*HOME, 3000.0, Environment.OPEN_BUILT)
    selections = {}
    for network_id in (MANNHEIM.id, FAKE_NETWORK.id):
        hub = await async_get_hub(hass, network_id)
        selections[network_id] = StationSelection(
            hass, hub, await hub.async_get_stations(), location_tuple
        )
    assert selections[MANNHEIM.id].others == 18, "3 sensors every 10 min"
    assert selections[FAKE_NETWORK.id].others == 4, "1 bulk request every 15 min"


async def test_hub_is_created_once_per_network(
    hass: HomeAssistant,
    provider: FakeProvider,  # noqa: ARG001
) -> None:
    """Concurrent first calls share one hub; an unknown network has none."""
    first, second = await asyncio.gather(
        async_get_hub(hass, FAKE_NETWORK.id), async_get_hub(hass, FAKE_NETWORK.id)
    )
    assert first is second
    PROVIDERS[FAKE_NETWORK.id].assert_awaited_once()
    with pytest.raises(UnknownNetworkError):
        await async_get_hub(hass, MANNHEIM.id)


async def test_location_of_an_unknown_network_fails(
    hass: HomeAssistant,
    provider: FakeProvider,  # noqa: ARG001
) -> None:
    """A location naming a network this version does not know is not set up."""
    entry = add_home_entry(hass, network="unknown")
    assert not await hass.config_entries.async_setup(entry.entry_id)
    assert entry.state is ConfigEntryState.SETUP_ERROR
    assert entry.reason == (
        'This location uses the network "unknown", which this version of the '
        "integration does not know. Update the integration or add the location again"
    )


@pytest.mark.parametrize(
    "network",
    [value for value in vars(providers).values() if isinstance(value, Network)],
    ids=lambda network: network.id,
)
def test_station_list_can_be_retried(
    network: Network, freezer: FrozenDateTimeFactory
) -> None:
    """A failed station list request does not block the next one for long."""
    limiter = RateLimiter(network.limits.station_list)
    limiter.acquire()
    freezer.tick(timedelta(minutes=15))
    assert limiter.wait_time() == 0
