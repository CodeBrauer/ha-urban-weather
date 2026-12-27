"""Polls the selected stations and combines their values."""

from __future__ import annotations

import contextlib
from dataclasses import dataclass
from datetime import timedelta
from typing import TYPE_CHECKING

from homeassistant.components import persistent_notification
from homeassistant.config_entries import ConfigEntry, ConfigEntryState
from homeassistant.const import CONF_LATITUDE, CONF_LONGITUDE
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.event import async_call_later
from homeassistant.helpers.translation import async_get_translations
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .aggregation import (
    Estimate,
    Exclusion,
    RejectedReading,
    StationReading,
    estimate,
    latest_valid,
    rejected_temperature,
)
from .config_flow import Location
from .const import (
    CATCH_UP_MARGIN_S,
    CONF_DEW_POINT_OFFSET,
    CONF_SCAN_INTERVAL,
    CONF_TEMPERATURE_SENSORS,
    CONF_WIND_SENSOR,
    DEFAULT_DEW_POINT_OFFSET_K,
    DEFAULT_SCAN_INTERVAL_MIN,
    DOMAIN,
    ISSUE_ENTRY_ID,
    ISSUE_SENSOR_ID,
    KEEP_VALUES_AGE_FACTOR,
    KEEP_VALUES_INTERVALS,
    KEEP_VALUES_MIN_AGE,
    LOGGER,
    WIND_FIELDS,
    Field,
)
from .hub import (
    ExtraNetwork,
    StationListUnavailableError,
    loses_role,
    selected_sensor_ids,
)
from .provider import ApiError, BulkProvider, SensorNotFoundError, required
from .rate_limiter import RequestDeferredError
from .selection import StationSelection

if TYPE_CHECKING:
    from datetime import datetime

    from homeassistant.core import CALLBACK_TYPE, HomeAssistant

    from .hub import ClimateHub
    from .provider import ApiSensor, Measurement, Network
    from .selection import ExtraStations
    from .stations import Station

type UrbanWeatherConfigEntry = ConfigEntry[ClimateCoordinator]


@dataclass(frozen=True, slots=True)
class SelectedStation:
    """A selected temperature station and its part in the current estimate."""

    network_id: str
    sensor_id: str
    # None if the station list lacks the station.
    station: Station | None
    # Why the temperature is not used, None if it is.
    exclusion: Exclusion | None
    # The used or rejected reading, if there is one.
    measurement: Measurement | None

    @property
    def code(self) -> str:
        """Station code; the sensor id stands in for an unlisted station."""
        return self.station.code if self.station else self.sensor_id

    @property
    def name(self) -> str:
        """Readable name, falling back to the code."""
        if self.station is None:
            return self.code
        return self.station.district or self.station.name or self.code


def issue_id(entry_id: str, kind: str, sensor_id: str) -> str:
    """Return the repair issue id for a sensor of a config entry."""
    return f"{kind}_{entry_id}_{sensor_id}"


def set_issue(  # noqa: PLR0913
    hass: HomeAssistant,
    entry: UrbanWeatherConfigEntry,
    kind: str,
    sensor_id: str,
    label: str,
    *,
    active: bool,
    network: str = "",
) -> None:
    """Create or delete a fixable repair issue for a sensor of a config entry."""
    issue = issue_id(entry.entry_id, kind, sensor_id)
    if not active:
        ir.async_delete_issue(hass, DOMAIN, issue)
        return
    ir.async_create_issue(
        hass,
        DOMAIN,
        issue,
        is_fixable=True,
        data={ISSUE_ENTRY_ID: entry.entry_id, ISSUE_SENSOR_ID: sensor_id},
        severity=ir.IssueSeverity.WARNING,
        translation_key=kind,
        translation_placeholders={
            "station": label,
            "entry": entry.title,
            **({"network": network} if network else {}),
        },
    )


def sync_issues(
    hass: HomeAssistant, entry: UrbanWeatherConfigEntry, hub: ClimateHub
) -> None:
    """Sync the repair issues with the selection and the station list."""
    own = selected_sensor_ids(entry.options)
    extra = ExtraNetwork.from_options(entry.options)
    all_selected = {*own, *(extra.sensor_ids if extra else ()), None}
    for issue in list(ir.async_get(hass).issues.values()):
        data = issue.data or {}
        if (
            issue.domain == DOMAIN
            and data.get(ISSUE_ENTRY_ID) == entry.entry_id
            and data.get(ISSUE_SENSOR_ID) not in all_selected
        ):
            ir.async_delete_issue(hass, DOMAIN, issue.issue_id)
    for sensor_id in own:
        if hub.station_for_sensor(sensor_id) is None:
            # The old station name is gone with the list, only the id is left.
            set_issue(hass, entry, "station_removed", sensor_id, sensor_id, active=True)


async def async_follow_replaced_sensors(
    hass: HomeAssistant, entry: UrbanWeatherConfigEntry, hub: ClimateHub
) -> None:
    """Select the successors of replaced sensors and tell the user."""
    successors = {
        sensor_id: new
        for sensor_id in selected_sensor_ids(entry.options)
        if (new := hub.successor(sensor_id))
    }
    if not successors:
        return
    options = dict(entry.options)
    options[CONF_TEMPERATURE_SENSORS] = list(
        dict.fromkeys(
            successors.get(sensor_id, sensor_id)
            for sensor_id in options.get(CONF_TEMPERATURE_SENSORS, [])
        )
    )
    if (wind := options.get(CONF_WIND_SENSOR)) in successors:
        options[CONF_WIND_SENSOR] = successors[wind]
    hass.config_entries.async_update_entry(entry, options=options)
    LOGGER.info("Sensors replaced by their successors: %s", successors)
    translations = await async_get_translations(
        hass, hass.config.language, "selector", {DOMAIN}
    )
    texts = f"component.{DOMAIN}.selector.sensor_replaced.options"
    labels = dict.fromkeys(
        required(hub.station_for_sensor(new)).label for new in successors.values()
    )
    persistent_notification.async_create(
        hass,
        translations[f"{texts}.message"].format(
            entry=entry.title, stations=", ".join(labels)
        ),
        translations[f"{texts}.title"],
    )


class ClimateCoordinator(DataUpdateCoordinator[Estimate]):
    """Fetch the latest values of all selected stations of one config entry."""

    config_entry: UrbanWeatherConfigEntry

    def __init__(  # noqa: PLR0913, PLR0917
        self,
        hass: HomeAssistant,
        entry: UrbanWeatherConfigEntry,
        hub: ClimateHub,
        stations: list[Station],
        wind_station: Station | None,
        extra: ExtraStations | None = None,
    ) -> None:
        """
        Remember the stations; offline detection starts counting now.

        `extra` are the stations added from an area network, read from its hub.
        """
        interval = timedelta(
            minutes=entry.options.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL_MIN)
        )
        super().__init__(
            hass,
            LOGGER,
            config_entry=entry,
            name=f"{DOMAIN}_{entry.entry_id}",
            update_interval=interval,
        )
        self._keep_values_for = max(
            KEEP_VALUES_MIN_AGE,
            KEEP_VALUES_INTERVALS * interval,
            KEEP_VALUES_AGE_FACTOR * hub.provider.network.max_age,
        )
        self.hub = hub
        self.stations = stations
        self.wind_station = wind_station
        self.extra = extra
        self._latitude = entry.data[CONF_LATITUDE]
        self._longitude = entry.data[CONF_LONGITUDE]
        self._dew_point_offset = entry.options.get(
            CONF_DEW_POINT_OFFSET, DEFAULT_DEW_POINT_OFFSET_K
        )
        started = dt_util.utcnow()
        self._last_seen: dict[str, datetime] = {
            sensor.id: started for sensor in self.sensors
        }
        self._interval = interval
        self._next_extra_refresh: datetime | None = None
        self._failed_sensor_requests: set[tuple[ClimateHub, str]] = set()
        self._deferred_wait = 0.0
        self._request_error: tuple[ClimateHub, ApiError] | None = None
        self._catch_up_unsub: CALLBACK_TYPE | None = None

    @property
    def networks(self) -> list[Network]:
        """The network of the location, then the network of its added stations."""
        hubs = [self.hub, *([self.extra.hub] if self.extra else [])]
        return [hub.provider.network for hub in hubs]

    @property
    def extra_stations(self) -> list[Station]:
        """The stations added from an area network."""
        return self.extra.stations if self.extra else []

    @property
    def temperature_stations(self) -> list[tuple[ClimateHub, Station]]:
        """The temperature stations, each with the hub it is read from."""
        stations = [(self.hub, station) for station in self.stations]
        if self.extra:
            stations += [(self.extra.hub, station) for station in self.extra.stations]
        return stations

    @property
    def sensors(self) -> list[ApiSensor]:
        """All API sensors this entry polls."""
        sensors = [
            s.temperature_sensor
            for s in (*self.stations, *self.extra_stations)
            if s.temperature_sensor
        ]
        if self.wind_station and self.wind_station.wind_sensor:
            sensors.append(self.wind_station.wind_sensor)
        return sensors

    @property
    def selected_sensors(self) -> list[tuple[str, str]]:
        """Network and sensor ids of the selection, also those absent from the list."""
        options = self.config_entry.options
        selected = [
            (self.hub.provider.network.id, options.get(CONF_TEMPERATURE_SENSORS, []))
        ]
        if extra := ExtraNetwork.from_options(options):
            selected.append((extra.network_id, list(extra.sensor_ids)))
        return [
            (network_id, sensor_id)
            for network_id, sensor_ids in selected
            for sensor_id in sensor_ids
        ]

    def selected_stations(self) -> list[SelectedStation]:
        """Match the selected stations with their readings of the last update."""
        used = {(r.reference, r.code): r.measurement for r in self.data.used}
        # A selected sensor may only be its station's wind sensor by now.
        listed = {
            (hub.provider.network.id, sensor.id): station
            for hub, station in self.temperature_stations
            for sensor in (station.temperature_sensor, station.wind_sensor)
            if sensor
        }
        selected = []
        for network_id, sensor_id in self.selected_sensors:
            station = listed.get((network_id, sensor_id))
            if station is None:
                selected.append(
                    SelectedStation(
                        network_id, sensor_id, None, Exclusion.UNLISTED, None
                    )
                )
                continue
            key = (network_id == self.hub.provider.network.id, station.code)
            rejection = self.data.rejected.get(key)
            selected.append(
                SelectedStation(
                    network_id,
                    sensor_id,
                    station,
                    rejection.reason if rejection else None,
                    rejection.measurement if rejection else used.get(key),
                )
            )
        return selected

    def provides(self, field: Field) -> bool:
        """Return True if a sensor the field is read from measures it."""
        if field in WIND_FIELDS:
            wind = self.wind_station.wind_sensor if self.wind_station else None
            return wind is not None and field in wind.parameters
        return any(
            station.temperature_sensor
            and field in station.temperature_sensor.parameters
            for _, station in self.temperature_stations
        )

    def distance_to(self, station: Station) -> float:
        """Distance from the configured location to a station in metres."""
        return station.distance_to(self._latitude, self._longitude)

    async def _async_setup(self) -> None:
        """Sync the repair issues, also those of the added stations."""
        sync_issues(self.hass, self.config_entry, self.hub)
        options = self.config_entry.options
        own = selected_sensor_ids(options)
        extra = ExtraNetwork.from_options(options)
        for sensor_id in extra.sensor_ids if extra else ():
            if sensor_id not in own:
                self._set_issue("station_removed", sensor_id, sensor_id, active=False)
                self._set_issue("station_offline", sensor_id, sensor_id, active=False)
            # A box can age out of discovery even though it still exists.
            if not self.extra or self.extra.hub.station_for_sensor(sensor_id) is None:
                self._set_issue(
                    "extra_station_offline", sensor_id, sensor_id, active=False
                )

    async def _async_suggest_new_stations(self) -> None:
        """Suggest the recommendation if it contains recently added stations."""
        try:
            stations = await self.hub.async_get_stations()
        except StationListUnavailableError:
            return
        if self.hub.provider.network.crowd_sourced:
            # Private stations leave the list while silent, so many are not new.
            return
        entry = self.config_entry
        selection = StationSelection(
            self.hass,
            self.hub,
            stations,
            Location.from_data(entry.data).as_tuple(),
            entry.entry_id,
            entry.options.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL_MIN),
        )
        selected = {
            *entry.options.get(CONF_TEMPERATURE_SENSORS, []),
            entry.options.get(CONF_WIND_SENSOR),
        }
        recommended = [
            *selection.recommended_sensor_ids(),
            selection.recommended_wind_sensor_id(),
        ]
        new = sorted(
            sensor_id
            for sensor_id in recommended
            if sensor_id not in selected and self.hub.is_new(sensor_id)
        )
        if not selection.recommendation_fits():
            new = []
        # The id names the proposal, so ignoring the issue ignores this proposal only.
        current = issue_id(entry.entry_id, "new_stations", "-".join(new))
        prefix = issue_id(entry.entry_id, "new_stations", "")
        for domain, issue in list(ir.async_get(self.hass).issues):
            if domain == DOMAIN and issue.startswith(prefix) and issue != current:
                ir.async_delete_issue(self.hass, DOMAIN, issue)
        if not new:
            return
        labels = dict.fromkeys(
            required(self.hub.station_for_sensor(s)).label for s in new
        )
        ir.async_create_issue(
            self.hass,
            DOMAIN,
            current,
            is_fixable=True,
            data={ISSUE_ENTRY_ID: entry.entry_id},
            severity=ir.IssueSeverity.WARNING,
            translation_key="new_stations",
            translation_placeholders={
                "stations": ", ".join(labels),
                "entry": entry.title,
            },
        )

    async def _async_refresh_extra_stations(self) -> None:
        """Keep the area's list current, so long silent boxes age out of it."""
        if not self.extra:
            return
        with contextlib.suppress(StationListUnavailableError):
            await self.extra.hub.async_get_stations()

    async def _async_update_data(self) -> Estimate:
        await self._async_suggest_new_stations()
        await self._async_refresh_extra_stations()
        now = dt_util.utcnow()
        extra_cache_only = False
        if self.extra and isinstance(self.hub.provider, BulkProvider):
            extra_cache_only = (
                self._next_extra_refresh is not None and now < self._next_extra_refresh
            )
            if not extra_cache_only:
                self._next_extra_refresh = now + self._interval
        self._deferred_wait = 0.0
        self._request_error = None
        if self._reload_for_replaced_sensors():
            # A request for a replaced sensor would only raise its repair issue.
            return self._without_readings(now)
        readings: list[StationReading] = []
        rejected = {}
        stations = self.temperature_stations
        for hub, station in stations:
            sensor = required(station.temperature_sensor)
            latest, series = await self._async_latest(
                hub,
                station,
                sensor,
                now,
                needs=Field.TEMPERATURE,
                cache_only=extra_cache_only and hub is not self.hub,
            )
            if latest is None:
                rejected[hub is self.hub, station.code] = (
                    RejectedReading(Exclusion.DEFERRED)
                    if series is None
                    else rejected_temperature(series, now, hub.provider.network.max_age)
                )
                continue
            readings.append(
                StationReading(
                    station.code,
                    self.distance_to(station),
                    latest,
                    reference=hub is self.hub,
                )
            )

        if not readings:
            self._follow_shared_response(now)
            return self._without_readings(now)

        # Wind is not combined, it comes from the location's own network only.
        wind = None
        if self.wind_station and self.wind_station.wind_sensor:
            wind_sensor = self.wind_station.wind_sensor
            # A sensor serving both roles is judged by its temperature only.
            judged = {station.temperature_sensor_id for _, station in stations}
            wind, _ = await self._async_latest(
                self.hub,
                self.wind_station,
                wind_sensor,
                now,
                track_availability=wind_sensor.id not in judged,
            )
        if self._deferred_wait:
            self._schedule_catch_up(self._deferred_wait)
        self._follow_shared_response(now)
        if rejected:
            LOGGER.debug(
                "%s of %s stations without recent data", len(rejected), len(stations)
            )
        self._reload_for_new_fields()
        result = estimate(readings, wind, self._dew_point_offset)
        result.rejected.update(rejected)
        return result

    def _follow_shared_response(self, now: datetime) -> None:
        """Follow the next shared request without missing an extra network update."""
        renewal = self.hub.next_response_in(self.sensors[0].id)
        interval = self._interval
        if renewal is not None:
            # The margin lets the location that sends the request go first.
            interval = min(interval, renewal + timedelta(seconds=CATCH_UP_MARGIN_S))
        if self._next_extra_refresh is not None:
            interval = min(interval, self._next_extra_refresh - now)
        self.update_interval = interval

    def _is_loaded(self) -> bool:
        """Return False once unloaded: a reload would start the location again."""
        entry = self.config_entry
        return entry.state is ConfigEntryState.LOADED and entry.runtime_data is self

    def _reload_for_replaced_sensors(self) -> bool:
        """Reload the location if a selected sensor was replaced, setup follows it."""
        entry = self.config_entry
        if not self._is_loaded() or not any(
            self.hub.successor(sensor_id)
            for sensor_id in selected_sensor_ids(entry.options)
        ):
            return False
        self.hass.config_entries.async_schedule_reload(entry.entry_id)
        return True

    def _reload_for_new_fields(self) -> None:
        """Reload the location if the refreshed list adds a value to a station."""
        if self._deferred_wait or self._request_error:
            # Wait until all measurements are cached, so the reload costs no request.
            return
        if not self._is_loaded():
            return
        polled = [
            (hub, station.temperature_sensor)
            for hub, station in self.temperature_stations
        ]
        if self.wind_station:
            polled.append((self.hub, self.wind_station.wind_sensor))
        if any(
            hub is self.hub
            and sensor
            and loses_role(sensor, hub.listed_sensor(sensor.id))
            for hub, sensor in polled
        ):
            # A reload would drop a station that may be missing for a moment only.
            return
        for hub, sensor in polled:
            listed = hub.listed_sensor(sensor.id) if sensor else None
            if sensor and listed and not listed.parameters <= sensor.parameters:
                self.hass.config_entries.async_schedule_reload(
                    self.config_entry.entry_id
                )
                return

    def _without_readings(self, now: datetime) -> Estimate:
        """Keep the last values while recent, otherwise fail with the cause."""
        if self._deferred_wait:
            self._schedule_catch_up(self._deferred_wait)
        if self._last_values_recent(now):
            LOGGER.debug(
                "No recent data, keeping the values of %s", self.data.last_measurement
            )
            return self.data
        retry_after = (
            self._deferred_wait + CATCH_UP_MARGIN_S if self._deferred_wait else None
        )
        if self._request_error:
            # The failure is the cause; deferred requests only follow from it.
            hub, error = self._request_error
            raise UpdateFailed(
                translation_domain=DOMAIN,
                translation_key="request_failed",
                translation_placeholders={
                    "host": hub.provider.network.host,
                    "error": str(error),
                },
                retry_after=retry_after,
            )
        if self._deferred_wait:
            raise UpdateFailed(
                translation_domain=DOMAIN,
                translation_key="waiting_for_budget",
                translation_placeholders={"seconds": f"{self._deferred_wait:.0f}"},
                retry_after=retry_after,
            )
        raise UpdateFailed(translation_domain=DOMAIN, translation_key="no_recent_data")

    def _last_values_recent(self, now: datetime) -> bool:
        """Return True while the last estimate may stand in for missing data."""
        last = self.data.last_measurement if self.data else None
        return last is not None and now - last <= self._keep_values_for

    async def _async_latest(  # noqa: PLR0913
        self,
        hub: ClimateHub,
        station: Station,
        sensor: ApiSensor,
        now: datetime,
        *,
        needs: Field | None = None,
        track_availability: bool = True,
        cache_only: bool = False,
    ) -> tuple[Measurement | None, list[Measurement] | None]:
        is_extra = hub is not self.hub
        label = (
            (station.name or station.code)
            if is_extra
            else f"{station.label} / {sensor.name}"
        )
        if is_extra and hub.station_for_sensor(sensor.id) is None:
            self._set_issue("extra_station_offline", sensor.id, label, active=False)
            track_availability = False
        sensor_key = (hub, sensor.id)
        measurements: list[Measurement] | None
        try:
            if cache_only:
                # Keep the last request's failure through cache-only refreshes.
                measurements = (
                    []
                    if sensor_key in self._failed_sensor_requests
                    else hub.cached_measurements(sensor.id)
                )
            else:
                running = self.config_entry.state is ConfigEntryState.LOADED
                measurements = await hub.async_get_measurements(
                    sensor.id, follow_shared_interval=running
                )
                self._failed_sensor_requests.discard(sensor_key)
        except RequestDeferredError as err:
            # Use what we have now, fetch the rest once the budget allows it.
            self._deferred_wait = max(self._deferred_wait, err.wait)
            if is_extra:
                self._next_extra_refresh = None
            measurements = hub.cached_measurements(sensor.id)
        except SensorNotFoundError:
            if not is_extra:
                self._set_issue("station_removed", sensor.id, label, active=True)
                return None, []
            self._failed_sensor_requests.add(sensor_key)
            measurements = []
        except ApiError as err:
            LOGGER.debug("Fetching %s failed: %s", sensor.name, err)
            self._request_error = (hub, err)
            self._failed_sensor_requests.add(sensor_key)
            return None, []
        latest = latest_valid(
            measurements or [], now, hub.provider.network.max_age, needs=needs
        )
        if not track_availability:
            return latest, measurements
        if latest:
            self._last_seen[sensor.id] = now
        silent = now - self._last_seen[sensor.id]
        offline = silent > hub.provider.network.offline_after
        if is_extra:
            self._set_issue(
                "extra_station_offline",
                sensor.id,
                label,
                active=offline,
                network=hub.provider.network.name,
            )
        else:
            self._set_issue("station_offline", sensor.id, label, active=offline)
            self._set_issue("station_removed", sensor.id, label, active=False)
        return latest, measurements

    def _schedule_catch_up(self, wait: float) -> None:
        if self._catch_up_unsub:
            return
        LOGGER.debug("Fetching skipped stations in %.0f s", wait)

        async def _catch_up(_now: datetime) -> None:
            self._catch_up_unsub = None
            await self.async_request_refresh()

        self._catch_up_unsub = async_call_later(
            self.hass, wait + CATCH_UP_MARGIN_S, _catch_up
        )

    async def async_shutdown(self) -> None:
        """Cancel a pending catch-up refresh."""
        if self._catch_up_unsub:
            self._catch_up_unsub()
            self._catch_up_unsub = None
        await super().async_shutdown()

    def _set_issue(
        self, kind: str, sensor_id: str, label: str, *, active: bool, network: str = ""
    ) -> None:
        set_issue(
            self.hass,
            self.config_entry,
            kind,
            sensor_id,
            label,
            active=active,
            network=network,
        )
