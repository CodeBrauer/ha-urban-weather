"""Station selection shared by the config flow, the options flow and the map page."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import TYPE_CHECKING, Any

import probatio
from homeassistant.helpers.selector import (
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
)
from homeassistant.helpers.translation import async_get_translations

from .const import (
    CANDIDATE_STATIONS,
    CONF_ALLOW_UNLIMITED_REQUESTS,
    CONF_EXTRA_SENSORS,
    CONF_SCAN_INTERVAL,
    CONF_TEMPERATURE_SENSORS,
    CONF_WIND_SENSOR,
    DEFAULT_SCAN_INTERVAL_MIN,
    DOMAIN,
    EXPERIMENTAL_INFO_URL,
    LOGGER,
    MAP_CANDIDATE_STATIONS,
    MAX_SELECTED_STATIONS,
    NETWORK_INFO_URL,
    NO_WIND_SENSOR,
    SCAN_INTERVAL_CHOICES_MIN,
    UNNAMED_FIELDS,
    WIND_CANDIDATE_STATIONS,
    Environment,
    Field,
    NetworkAccess,
)
from .geo import bearing_deg, direction_arrow
from .hub import (
    ExtraNetwork,
    StationListUnavailableError,
    async_get_hub,
    hub_entries,
    network_active,
    network_entries,
    requests_per_hour,
)
from .provider import Area, BulkProvider, required
from .providers import ACCOUNT_NETWORKS, AREA_PROVIDERS
from .stations import Recommendation, Station, nearest, recommend

if TYPE_CHECKING:
    from collections.abc import Iterable

    from homeassistant.core import HomeAssistant

    from .hub import ClimateHub

METRES_PER_KM = 1000
NO_BREAK_SPACE = "\u00a0"
# About one line of the station list at phone width.
MAX_UNBROKEN_CHARS = 40


def shares_requests(hub: ClimateHub) -> bool:
    """
    Return True if the hub's locations plan one request together.

    A bulk response contains all stations, so the locations read it from the cache.
    """
    return isinstance(hub.provider, BulkProvider)


def combined_requests(hub: ClimateHub, per_location: Iterable[int]) -> int:
    """Return the planned requests per hour of locations of the hub together."""
    if shares_requests(hub):
        return max(per_location, default=0)
    return sum(per_location)


def planned_requests_of_others(
    hass: HomeAssistant, hub: ClimateHub, exclude_entry_id: str | None
) -> int:
    """Return planned requests per hour of the other enabled entries of the hub."""
    provider = hub.provider
    return combined_requests(
        hub,
        [
            requests_per_hour(
                provider.requests_per_refresh(len(sensor_ids)),
                entry.options.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL_MIN),
            )
            for entry, sensor_ids in hub_entries(hass, provider.network.id, hub.area)
            if entry.entry_id != exclude_entry_id
        ],
    )


@dataclass(slots=True)
class ExtraStations:
    """The stations of an area network a city network location can add."""

    hub: ClimateHub
    stations: list[Station]


async def async_extra_stations(
    hass: HomeAssistant, network_id: str, latitude: float, longitude: float
) -> ExtraStations | None:
    """
    Return the area network stations a city network location can add, if any.

    Networks read with the user's own account are not offered.
    """
    if network_id in AREA_PROVIDERS:
        return None
    area = Area.around(latitude, longitude)
    for area_network_id in AREA_PROVIDERS:
        if area_network_id in ACCOUNT_NETWORKS or not network_active(
            hass, area_network_id
        ):
            continue
        hub = await async_get_hub(hass, area_network_id, area)
        try:
            return ExtraStations(hub, await hub.async_get_stations())
        except StationListUnavailableError:
            LOGGER.debug("No station list from %s", hub.provider.network.host)
    return None


def keep_together(text: str) -> str:
    """Let a text move to the next line as a whole, unless it is too long for one."""
    if len(text) > MAX_UNBROKEN_CHARS:
        return text
    return text.replace(" ", NO_BREAK_SPACE)


def format_distance(distance: float, language: str) -> str:
    """Return e.g. '444 m' or '1,2 km' (decimal comma in German)."""
    if distance < METRES_PER_KM:
        return f"{distance:.0f} m"
    text = f"{distance / METRES_PER_KM:.1f} km"
    return text.replace(".", ",") if language.startswith("de") else text


class StationSelection:
    """Recommendation, budget and presentation of the stations around a location."""

    def __init__(  # noqa: PLR0913, PLR0917
        self,
        hass: HomeAssistant,
        hub: ClimateHub,
        stations: list[Station],
        location: tuple[float, float, float, Environment],
        entry_id: str | None = None,
        min_interval: int = DEFAULT_SCAN_INTERVAL_MIN,
        extra: ExtraStations | None = None,
    ) -> None:
        """Compute the recommendation and initial usage of the shared budgets."""
        self._hass = hass
        self._entry_id = entry_id
        self._hub = hub
        self._budget = hub.provider.network.limits.planned_per_hour
        self._initial_override = hub.allow_unlimited_requests
        self._allow_unlimited_requests: bool | None = None
        self._stations = stations
        self.latitude, self.longitude, self.radius, environment = location
        self.min_interval = min_interval
        self.others = planned_requests_of_others(hass, hub, entry_id)
        # False if the area's station list could not be loaded (unlike an empty list).
        self.extra_listed = extra is not None
        # Offered only if the area has stations; never part of the recommendation.
        self.extra = extra if extra and extra.stations else None
        self.extra_others = (
            planned_requests_of_others(hass, self.extra.hub, entry_id)
            if self.extra
            else 0
        )
        self.recommendation: Recommendation | None = recommend(
            stations,
            self.latitude,
            self.longitude,
            environment,
            self.radius,
            several=hub.provider.network.recommend_several,
        )
        self._translations: dict[str, str] | None = None

    # Budget

    @property
    def allow_unlimited_requests(self) -> bool:
        """Use the proposed value in the options form and the shared value elsewhere."""
        if self._allow_unlimited_requests is not None:
            return self._allow_unlimited_requests
        return self._hub.allow_unlimited_requests

    def preview_request_limit(self, *, allow: bool) -> dict[str, str]:
        """Check a proposed setting against the other locations as of submission."""
        if self._initial_override != self._hub.allow_unlimited_requests:
            self._initial_override = self._hub.allow_unlimited_requests
            self._allow_unlimited_requests = None
            return {CONF_ALLOW_UNLIMITED_REQUESTS: "limit_changed"}
        self._allow_unlimited_requests = allow
        if (
            self._hub.allow_unlimited_requests
            and not allow
            and any(
                len(other.options.get(CONF_TEMPERATURE_SENSORS, []))
                > MAX_SELECTED_STATIONS
                for other in network_entries(self._hass, self._hub.provider.network.id)
                if other.entry_id != self._entry_id
            )
        ):
            return {CONF_ALLOW_UNLIMITED_REQUESTS: "too_many_stations_elsewhere"}
        return {}

    @property
    def _station_limit(self) -> int:
        return (
            CANDIDATE_STATIONS
            if self.allow_unlimited_requests
            else MAX_SELECTED_STATIONS
        )

    def planned_requests(self, count: int, wind: str, interval: int) -> int:
        """Return planned requests per hour of all entries with this selection."""
        sensors = count + (wind != NO_WIND_SENSOR)
        requests = self._hub.provider.requests_per_refresh(sensors)
        return combined_requests(
            self._hub, (requests_per_hour(requests, interval), self.others)
        )

    def extra_planned_requests(self, count: int, interval: int) -> int:
        """Return planned requests per hour of the added network's hub."""
        hub = required(self.extra).hub
        requests = hub.provider.requests_per_refresh(count)
        return combined_requests(
            hub, (requests_per_hour(requests, interval), self.extra_others)
        )

    def _fits(self, count: int, wind: str, interval: int, extra_count: int) -> bool:
        """Return True if the selection keeps every network it uses in budget."""
        if (
            not self.allow_unlimited_requests
            and self.planned_requests(count, wind, interval) > self._budget
        ):
            return False
        return (
            not extra_count
            or self.extra_planned_requests(extra_count, interval)
            <= required(self.extra).hub.provider.network.limits.planned_per_hour
        )

    def fitting_interval(
        self, count: int, wind: str, extra_count: int = 0
    ) -> int | None:
        """Return the shortest allowed interval that keeps all entries in budget."""
        for interval in SCAN_INTERVAL_CHOICES_MIN:
            if interval < self.min_interval:
                continue
            if self._fits(count, wind, interval, extra_count):
                return interval
        return None

    def max_stations(
        self, wind: str, interval: int | None = None, extra_count: int = 0
    ) -> int:
        """Return how many stations fit the budget (at a fixed or any interval)."""
        best = 0
        for count in range(1, self._station_limit + 1):
            fits = (
                self.fitting_interval(count, wind, extra_count) is not None
                if interval is None
                else self._fits(count, wind, interval, extra_count)
            )
            if fits:
                best = count
        return best

    def validate(
        self,
        selected: list[str],
        wind: str,
        interval: int | None = None,
        extra_selected: list[str] | None = None,
    ) -> dict[str, str]:
        """Return form errors for a selection (interval None = pick automatically)."""
        # A second location can change the shared budget while a dialog is open.
        self.others = planned_requests_of_others(self._hass, self._hub, self._entry_id)
        if self.extra:
            self.extra_others = planned_requests_of_others(
                self._hass, self.extra.hub, self._entry_id
            )
        extra_selected = extra_selected or []
        if not selected:
            return {CONF_TEMPERATURE_SENSORS: "no_station_selected"}
        extra_known = {
            s.temperature_sensor_id
            for s in (self.extra.stations if self.extra else [])
            if s.temperature_sensor
        }
        if (
            not set(selected) <= self.temperature_sensor_ids
            or wind not in (self.wind_sensor_ids | {NO_WIND_SENSOR})
            or not set(extra_selected) <= extra_known
        ):
            return {"base": "unknown_station"}
        if len(selected) > self._station_limit:
            error = (
                "too_many_unlimited_stations"
                if self.allow_unlimited_requests
                else "too_many_stations"
            )
            return {CONF_TEMPERATURE_SENSORS: error}
        if len(extra_selected) > MAX_SELECTED_STATIONS:
            return {CONF_EXTRA_SENSORS: "too_many_stations"}
        fits = (
            self.fitting_interval(len(selected), wind, len(extra_selected)) is not None
            if interval is None
            else self._fits(len(selected), wind, interval, len(extra_selected))
        )
        return {} if fits else {"base": "over_budget"}

    @property
    def temperature_sensor_ids(self) -> set[str]:
        """The sensors that can be selected for temperature."""
        return {s.temperature_sensor.id for s in self._stations if s.temperature_sensor}

    @property
    def wind_sensor_ids(self) -> set[str]:
        """The sensors that can be selected for wind."""
        return {s.wind_sensor.id for s in self._stations if s.wind_sensor}

    def known_extra(self, sensor_ids: Iterable[str]) -> list[str]:
        """Return the added stations that are still listed, in the given order."""
        known = (
            {s.temperature_sensor_id for s in self.extra.stations}
            if self.extra
            else set()
        )
        return [sensor_id for sensor_id in sensor_ids if sensor_id in known]

    def extra_option(self, extra_selected: list[str]) -> dict[str, Any] | None:
        """Return the CONF_EXTRA_NETWORK option for the added stations, if any."""
        if not self.extra or not extra_selected:
            return None
        hub = self.extra.hub
        return ExtraNetwork(
            hub.provider.network.id, required(hub.area), tuple(extra_selected)
        ).as_options()

    # Recommendation

    def recommended_sensor_ids(self) -> list[str]:
        """Return the temperature sensors of the recommended stations."""
        if not self.recommendation:
            return []
        return [s.temperature_sensor_id for s in self.recommendation.stations]

    def recommended_wind_sensor_id(self) -> str:
        """Return the recommended wind sensor or the 'none' option."""
        station = self.recommendation.wind_station if self.recommendation else None
        return station.wind_sensor_id if station else NO_WIND_SENSOR

    def recommendation_fits(self, extra_selected: list[str] | None = None) -> bool:
        """Return True if the recommendation (with these added stations) fits."""
        return bool(self.recommendation) and not self.validate(
            self.recommended_sensor_ids(),
            self.recommended_wind_sensor_id(),
            extra_selected=extra_selected,
        )

    def fitting_choice(
        self, extra_selected: list[str] | None = None
    ) -> tuple[list[str], str]:
        """
        Return the recommendation, cut down to what the budget still allows.

        Stations are dropped from the end; the wind station only if not even one
        station fits with it.
        """
        selected = self.recommended_sensor_ids()
        wind = self.recommended_wind_sensor_id()
        extra_count = len(extra_selected or [])
        if not self.max_stations(wind, extra_count=extra_count):
            wind = NO_WIND_SENSOR
        return selected[: self.max_stations(wind, extra_count=extra_count)], wind

    def budget_used(self) -> bool:
        """Return True if other locations leave no room for even one station."""
        return not self.max_stations(NO_WIND_SENSOR)

    def budget_used_placeholders(self) -> dict[str, str]:
        """Return the placeholders that explain a used up budget."""
        return {
            "network": self._hub.provider.network.name,
            "others": str(self.others),
            "budget": str(self._budget),
        }

    # Presentation

    async def async_translations(self) -> dict[str, str]:
        """Return the integration's selector translations in the system language."""
        if self._translations is None:
            self._translations = await async_get_translations(
                self._hass, self._hass.config.language, "selector", {DOMAIN}
            )
        return self._translations

    def translate(self, selector: str, option: str) -> str:
        """Translate a selector option (call async_translations first)."""
        key = f"component.{DOMAIN}.selector.{selector}.options.{option}"
        return (self._translations or {}).get(key, str(option))

    def access_note(self) -> str:
        """Return the notes on how reliable a network is, set apart."""
        network = self._hub.provider.network
        notes = []
        if network.access is not NetworkAccess.OPEN:
            notes.append(self.translate("network_access", network.access))
        if network.crowd_sourced:
            notes.append(self.translate("network_access", "crowd_sourced"))
        if network.experimental:
            note = self.translate("network_access", f"experimental_{network.id}")
            notes.append(note.format(url=NETWORK_INFO_URL.format(network=network.id)))
        return "".join(f"\n\n{note}" for note in notes)

    def distance_text(self, station: Station) -> str:
        """Return e.g. '1,2 km ↗' (direction seen from the location)."""
        distance = station.distance_to(self.latitude, self.longitude)
        arrow = direction_arrow(
            bearing_deg(
                self.latitude, self.longitude, station.latitude, station.longitude
            )
        )
        return f"{format_distance(distance, self._hass.config.language)} {arrow}"

    def station_label(self, station: Station, *, recommended: bool) -> str:
        """Return e.g. '444 m ↙ · Seckenheim (2507LH096) · open built-up · humidity'."""
        parts = [self.distance_text(station), station.label]
        if station.environment:
            parts.append(self.translate("environment_short", station.environment))
        if station.is_elevated:
            parts.append(self.translate("station_flag", "elevated"))
        if recommended:
            parts.append(self.translate("station_flag", "recommended"))
        if fields := station.additional_fields:
            parts.append(
                keep_together(
                    ", ".join(
                        self.translate("station_value_short", field) for field in fields
                    )
                )
            )
        return " · ".join(parts)

    def recommendation_text(self) -> str:
        """Explain the recommendation in one sentence."""
        if not self.recommendation:
            return ""
        closest = self.recommendation.nearest
        environment = (
            self.translate("environment_short", closest.environment)
            if closest.environment
            else "?"
        )
        return self.translate("recommendation", self.recommendation.reason).format(
            station=closest.label,
            distance=self.distance_text(closest),
            environment=environment,
            count=len(self.recommendation.stations),
        )

    def recommendation_list(self) -> str:
        """Return the recommended stations as markdown list."""
        if not self.recommendation:
            return ""
        lines = [
            f"- {self.station_label(station, recommended=False)}"
            for station in self.recommendation.stations
        ]
        if wind := self.recommendation.wind_station:
            label = self.translate("station_flag", "wind")
            lines.append(f"- {label}: {self.distance_text(wind)} · {wind.label}")
        return "\n".join(lines)

    def _temperature_stations(self, selected: list[str], count: int) -> list[Station]:
        by_distance = nearest(
            [s for s in self._stations if s.temperature_sensor],
            self.latitude,
            self.longitude,
        )
        return by_distance[:count] + [
            s for s in by_distance[count:] if s.temperature_sensor_id in selected
        ]

    def _extra_stations(self, extra_selected: list[str], count: int) -> list[Station]:
        if not self.extra:
            return []
        by_distance = nearest(self.extra.stations, self.latitude, self.longitude)
        return by_distance[:count] + [
            s for s in by_distance[count:] if s.temperature_sensor_id in extra_selected
        ]

    def _wind_stations(self, wind: str) -> list[Station]:
        stations = nearest(
            [s for s in self._stations if s.wind_sensor], self.latitude, self.longitude
        )[:WIND_CANDIDATE_STATIONS]
        if wind != NO_WIND_SENSOR and wind not in (s.wind_sensor_id for s in stations):
            current = self._hub.station_for_sensor(wind)
            if current and current.wind_sensor:
                stations.append(current)
        return stations

    def wind_options(self, wind: str) -> list[SelectOptionDict]:
        """Return the wind station choices, 'none' first."""
        options = [
            SelectOptionDict(
                value=NO_WIND_SENSOR, label=self.translate("station_flag", "no_wind")
            )
        ]
        options += [
            SelectOptionDict(
                value=station.wind_sensor_id,
                label=f"{self.distance_text(station)} · {station.label}",
            )
            for station in self._wind_stations(wind)
        ]
        return options

    async def async_list_schema(
        self,
        selected: list[str],
        wind: str,
        fields: dict[Any, Any] | None = None,
        extra_selected: list[str] | None = None,
    ) -> probatio.Schema:
        """Return the list form schema (stations, wind, added stations, fields)."""
        await self.async_translations()
        extra_fields: dict[Any, Any] = {}
        if self.extra:
            extra_selected = extra_selected or []
            extra_fields[
                probatio.Optional(CONF_EXTRA_SENSORS, default=extra_selected)
            ] = SelectSelector(
                SelectSelectorConfig(
                    options=[
                        SelectOptionDict(
                            value=station.temperature_sensor_id,
                            label=self.station_label(station, recommended=False),
                        )
                        for station in self._extra_stations(
                            extra_selected, CANDIDATE_STATIONS
                        )
                    ],
                    multiple=True,
                    mode=SelectSelectorMode.LIST,
                )
            )
        recommended = set(self.recommended_sensor_ids())
        options = [
            SelectOptionDict(
                value=station.temperature_sensor_id,
                label=self.station_label(
                    station, recommended=station.temperature_sensor_id in recommended
                ),
            )
            for station in self._temperature_stations(selected, CANDIDATE_STATIONS)
        ]
        return probatio.Schema(
            {
                probatio.Required(
                    CONF_TEMPERATURE_SENSORS, default=selected
                ): SelectSelector(
                    SelectSelectorConfig(
                        options=options, multiple=True, mode=SelectSelectorMode.LIST
                    )
                ),
                probatio.Required(CONF_WIND_SENSOR, default=wind): SelectSelector(
                    SelectSelectorConfig(
                        options=self.wind_options(wind),
                        mode=SelectSelectorMode.DROPDOWN,
                    )
                ),
                **extra_fields,
                **(fields or {}),
            }
        )

    def extra_budget_text(self, extra_count: int, interval: int) -> str:
        """Return the budget of the added network as paragraph, if it is offered."""
        if not self.extra:
            return ""
        network = self.extra.hub.provider.network
        text = self.translate("budget", "extra").format(
            network=network.name,
            planned=self.extra_planned_requests(extra_count, interval),
            budget=network.limits.planned_per_hour,
        )
        if network.experimental:
            note = self.translate("budget", "extra_experimental")
            text += " " + note.format(url=EXPERIMENTAL_INFO_URL)
        return f"\n\n{text}"

    async def async_placeholders(
        self,
        selected: list[str],
        wind: str,
        interval: int | None = None,
        extra_selected: list[str] | None = None,
    ) -> dict[str, str]:
        """Return description placeholders for menu, list and options steps."""
        await self.async_translations()
        extra_count = len(extra_selected or [])
        used_interval = interval or self.fitting_interval(
            len(selected), wind, extra_count
        )
        shown_interval = used_interval or SCAN_INTERVAL_CHOICES_MIN[-1]
        budget_note = ""
        if (
            not self.allow_unlimited_requests
            and self.others
            and self.recommendation
            and not self.recommendation_fits(extra_selected)
        ):
            budget_note = "\n\n" + self.translate("budget", "others").format(
                **self.budget_used_placeholders()
            )
        planned = self.planned_requests(len(selected), wind, shown_interval)
        return {
            # Digits only: the text around them is shown in the user's language.
            "request_count": str(planned)
            if self.allow_unlimited_requests
            else f"{planned}/{self._budget}",
            "unlimited_stations": str(CANDIDATE_STATIONS),
            "recommendation": self.recommendation_text(),
            "budget_note": budget_note,
            "recommended_list": self.recommendation_list(),
            "max_stations": str(self.max_stations(wind, interval, extra_count)),
            "interval": str(shown_interval),
            "planned": str(planned),
            "budget": str(self._budget),
            "api_limit": str(self._hub.provider.network.limits.per_hour),
            "access_note": self.access_note(),
            "extra_budget": self.extra_budget_text(extra_count, shown_interval),
            "extra_network": self.extra.hub.provider.network.name if self.extra else "",
        }

    def _map_station(
        self, station: Station, number: int, *, recommended: bool, extra: bool
    ) -> dict[str, Any]:
        return {
            "id": station.temperature_sensor_id,
            "number": number,
            "label": station.label,
            "lat": station.latitude,
            "lon": station.longitude,
            "distance": self.distance_text(station),
            "environment": self.translate("environment_short", station.environment)
            if station.environment
            else None,
            "elevated": station.is_elevated,
            "values": station.additional_fields,
            "recommended": recommended,
            "extra": extra,
        }

    def _extra_map_budget(self) -> dict[str, Any] | None:
        if not self.extra:
            return None
        provider = self.extra.hub.provider
        return {
            "name": provider.network.name,
            "per_hour": provider.network.limits.planned_per_hour,
            "others": self.extra_others,
            "shared": shares_requests(self.extra.hub),
            "max_stations": MAX_SELECTED_STATIONS,
            # Requests per refresh by number of added stations.
            "requests": [
                provider.requests_per_refresh(count)
                for count in range(MAX_SELECTED_STATIONS + 1)
            ],
        }

    async def async_map_payload(
        self, selected: list[str], wind: str, extra_selected: list[str] | None = None
    ) -> dict[str, Any]:
        """Return everything the interactive map page needs."""
        translations = await self.async_translations()
        prefix = f"component.{DOMAIN}.selector.map_page.options."
        recommended = set(self.recommended_sensor_ids())
        extra_selected = extra_selected or []
        stations = [
            self._map_station(
                station,
                number,
                recommended=station.temperature_sensor_id in recommended,
                extra=False,
            )
            for number, station in enumerate(
                self._temperature_stations(selected, MAP_CANDIDATE_STATIONS), start=1
            )
        ]
        # Added stations are numbered after the network's own.
        stations += [
            self._map_station(station, number, recommended=False, extra=True)
            for number, station in enumerate(
                self._extra_stations(extra_selected, MAP_CANDIDATE_STATIONS),
                start=len(stations) + 1,
            )
        ]
        return {
            "home": [self.latitude, self.longitude],
            "radius": self.radius,
            "stations": stations,
            "value_names": {
                field: self.translate("station_value", field)
                for field in Field
                if field not in UNNAMED_FIELDS
            },
            "selected": selected,
            "extra_selected": extra_selected,
            "wind": wind,
            "wind_options": self.wind_options(wind),
            "budget": {
                "per_hour": None if self.allow_unlimited_requests else self._budget,
                "others": self.others,
                # True: locations plan one request together instead of adding up.
                "shared": shares_requests(self._hub),
                "intervals": list(SCAN_INTERVAL_CHOICES_MIN),
                "min_interval": self.min_interval,
                "max_stations": self._station_limit,
                # Requests per refresh by number of sensors (stations + wind).
                "requests": [
                    self._hub.provider.requests_per_refresh(sensors)
                    for sensors in range(self._station_limit + 2)
                ],
                "no_wind": NO_WIND_SENSOR,
                "name": self._hub.provider.network.name,
                "extra": self._extra_map_budget(),
            },
            "tiles": asdict(self._hub.provider.network.tiles),
            "recommendation": self.recommendation_text().replace("**", ""),
            "text": {
                key.removeprefix(prefix): value
                for key, value in translations.items()
                if key.startswith(prefix)
            },
        }
