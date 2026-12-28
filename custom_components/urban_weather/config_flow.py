"""Config flow: location, surroundings and station selection (menu, map or list)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

import probatio
from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlowWithReload,
)
from homeassistant.const import (
    CONF_LATITUDE,
    CONF_LOCATION,
    CONF_LONGITUDE,
    CONF_RADIUS,
    CONF_SHOW_ON_MAP,
)
from homeassistant.core import callback
from homeassistant.helpers.selector import (
    BooleanSelector,
    LocationSelector,
    LocationSelectorConfig,
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
)
from homeassistant.helpers.translation import async_get_translations

from .const import (
    CONF_ALLOW_UNLIMITED_REQUESTS,
    CONF_AREA,
    CONF_DEW_POINT_OFFSET,
    CONF_ENVIRONMENT,
    CONF_EXTRA_NETWORK,
    CONF_EXTRA_SENSORS,
    CONF_NETWORK,
    CONF_SCAN_INTERVAL,
    CONF_TEMPERATURE_SENSORS,
    CONF_WIND_SENSOR,
    DEFAULT_DEW_POINT_OFFSET_K,
    DEFAULT_SCAN_INTERVAL_MIN,
    DEFAULT_SEARCH_RADIUS_M,
    DEW_POINT_OFFSET_LIMIT_K,
    DOMAIN,
    LCZ_ENVIRONMENT,
    LOGGER,
    MAX_SEARCH_RADIUS_M,
    MIN_SEARCH_RADIUS_M,
    NETWORK_INFO_URL,
    NO_WIND_SENSOR,
    SCAN_INTERVAL_CHOICES_MIN,
    Environment,
)
from .geo import distance_m
from .hub import (
    ClimateHub,
    ExtraNetwork,
    StationListUnavailableError,
    async_get_entry_hub,
    async_get_hub,
    network_active,
)
from .map_view import (
    DATA_MAP,
    MAP_SELECTION,
    MapSessions,
    async_get_map_sessions,
    map_url,
)
from .provider import Area, required
from .providers import ACCOUNT_NETWORKS, AREA_PROVIDERS, PROVIDERS
from .providers.mannheim import MANNHEIM
from .providers.netatmo_account import AccountProblem, account_problem
from .selection import (
    METRES_PER_KM,
    StationSelection,
    async_extra_stations,
    format_distance,
)
from .stations import Station, nearest, networks_in_range

if TYPE_CHECKING:
    import asyncio
    from collections.abc import Iterable, Mapping

    from homeassistant.core import HomeAssistant

HOME_MATCH_RADIUS_M = 100
DEFAULT_ENVIRONMENT = Environment.OPEN_BUILT
SOURCE_RECONFIGURE = "reconfigure"


@dataclass(slots=True)
class Location:
    """The point to estimate values for."""

    latitude: float
    longitude: float
    radius: float
    environment: Environment = DEFAULT_ENVIRONMENT

    def as_data(self) -> dict[str, Any]:
        """Return config entry data."""
        return {
            CONF_LATITUDE: self.latitude,
            CONF_LONGITUDE: self.longitude,
            CONF_RADIUS: self.radius,
            CONF_ENVIRONMENT: self.environment.value,
        }

    def as_tuple(self) -> tuple[float, float, float, Environment]:
        """Return the values StationSelection needs."""
        return (self.latitude, self.longitude, self.radius, self.environment)

    @classmethod
    def from_data(cls, data: Mapping[str, Any]) -> Location:
        """Read config entry data."""
        return cls(
            data[CONF_LATITUDE],
            data[CONF_LONGITUDE],
            data.get(CONF_RADIUS, DEFAULT_SEARCH_RADIUS_M),
            Environment(data.get(CONF_ENVIRONMENT, DEFAULT_ENVIRONMENT)),
        )

    @property
    def unique_id(self) -> str:
        """Locations closer than ~100 m count as the same."""
        return f"{self.latitude:.3f}_{self.longitude:.3f}"


def _location_schema(default: Mapping[str, float]) -> probatio.Schema:
    return probatio.Schema(
        {
            probatio.Required(CONF_LOCATION, default=dict(default)): LocationSelector(
                LocationSelectorConfig(radius=True)
            ),
        }
    )


def _parse_location(user_input: Mapping[str, Any]) -> Location:
    location = user_input[CONF_LOCATION]
    radius = location.get(CONF_RADIUS)
    radius = DEFAULT_SEARCH_RADIUS_M if radius is None else float(radius)
    return Location(location[CONF_LATITUDE], location[CONF_LONGITUDE], radius)


def _radius_error(location: Location) -> dict[str, str]:
    """Return the form error of a search radius outside the allowed range."""
    if MIN_SEARCH_RADIUS_M <= location.radius <= MAX_SEARCH_RADIUS_M:
        return {}
    return {"base": "radius_out_of_range"}


RADIUS_PLACEHOLDERS = {
    "min_radius": str(MIN_SEARCH_RADIUS_M),
    "max_radius": str(MAX_SEARCH_RADIUS_M // METRES_PER_KM),
}


def _environment_schema(default: Environment) -> probatio.Schema:
    return probatio.Schema(
        {
            probatio.Required(CONF_ENVIRONMENT, default=default.value): SelectSelector(
                SelectSelectorConfig(
                    options=[environment.value for environment in Environment],
                    translation_key=CONF_ENVIRONMENT,
                    mode=SelectSelectorMode.LIST,
                )
            )
        }
    )


def detected_environment(hub: ClimateHub, location: Location) -> Environment:
    """Return the surroundings at a location according to the LCZ map."""
    lcz = hub.provider.lcz(location.latitude, location.longitude)
    return LCZ_ENVIRONMENT.get(lcz, DEFAULT_ENVIRONMENT) if lcz else DEFAULT_ENVIRONMENT


def _station_options(
    selected: list[str], wind: str, extra: dict[str, Any] | None
) -> dict[str, Any]:
    return {
        CONF_TEMPERATURE_SENSORS: list(selected),
        CONF_WIND_SENSOR: None if wind == NO_WIND_SENSOR else wind,
        CONF_EXTRA_NETWORK: extra,
    }


def extra_option(
    selection: StationSelection,
    extra_selected: list[str],
    current: Mapping[str, Any] | None,
) -> dict[str, Any] | None:
    """
    Return the CONF_EXTRA_NETWORK option for the chosen added stations.

    Without the area's station list nothing could be chosen, so the current added
    stations of an existing location stay as they are.
    """
    if selection.extra_listed or current is None:
        return selection.extra_option(extra_selected)
    return current.get(CONF_EXTRA_NETWORK)


def selected_options(
    selection: StationSelection,
    selected: list[str],
    wind: str,
    extra_selected: list[str] | None = None,
    current: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """
    Return the options for a station choice with the shortest fitting interval.

    `current` are the options of an existing location.
    """
    extra_selected = extra_selected or []
    interval = selection.fitting_interval(len(selected), wind, len(extra_selected))
    return {
        **_station_options(
            selected, wind, extra_option(selection, extra_selected, current)
        ),
        CONF_SCAN_INTERVAL: interval or SCAN_INTERVAL_CHOICES_MIN[-1],
    }


async def async_entry_selection(  # noqa: PLR0913
    hass: HomeAssistant,
    entry: ConfigEntry,
    hub: ClimateHub,
    stations: list[Station],
    min_interval: int,
    *,
    exclude: str | None = None,
) -> tuple[StationSelection, list[str]]:
    """
    Return the selection of a location and its added stations still listed.

    An added station with the sensor id `exclude` is left out.
    """
    location = Location.from_data(entry.data)
    extra = await async_extra_stations(
        hass, hub.provider.network.id, location.latitude, location.longitude
    )
    if extra and exclude:
        extra.stations = [
            s for s in extra.stations if s.temperature_sensor_id != exclude
        ]
    selection = StationSelection(
        hass,
        hub,
        stations,
        location.as_tuple(),
        entry.entry_id,
        min_interval,
        extra,
    )
    current = ExtraNetwork.from_options(entry.options)
    return selection, selection.known_extra(current.sensor_ids if current else ())


class UrbanWeatherConfigFlow(ConfigFlow, domain=DOMAIN):
    """Set up or move a location."""

    VERSION = 1

    def __init__(self) -> None:
        """Initialize the flow state."""
        self._hubs: dict[str, ClimateHub] = {}
        self._stations_by_network: dict[str, list[Station]] = {}
        # With the distance of the nearest station, None if it is not loaded yet.
        self._networks: list[tuple[str, float | None]] = []
        self._load_task: asyncio.Task[bool] | None = None
        self._hub: ClimateHub | None = None
        self._stations: list[Station] = []
        self._location: Location | None = None
        self._selection: StationSelection | None = None
        self._extra_selected: list[str] = []
        self._map_choice: dict[str, Any] | None = None

    @staticmethod
    @callback
    def async_get_options_flow(
        config_entry: ConfigEntry,  # noqa: ARG004
    ) -> UrbanWeatherOptionsFlow:
        """Return the options flow."""
        return UrbanWeatherOptionsFlow()

    @callback
    def async_remove(self) -> None:
        """Invalidate an open map link when the flow ends."""
        # The singleton holds a placeholder while it is still being created.
        if isinstance(sessions := self.hass.data.get(DATA_MAP), MapSessions):
            sessions.remove_flow(self.flow_id)

    async def _async_load(self, network_ids: Iterable[str]) -> None:
        """Load the available station lists for the requested city networks."""
        for network_id in network_ids:
            hub = self._hubs[network_id] = await async_get_hub(self.hass, network_id)
            try:
                self._stations_by_network[network_id] = await hub.async_get_stations()
            except StationListUnavailableError:
                LOGGER.debug("No station list from %s", hub.provider.network.host)

    @callback
    def _cannot_connect(self) -> ConfigFlowResult:
        """Report all networks tried for this location."""
        hosts = ", ".join(hub.provider.network.host for hub in self._hubs.values())
        return self.async_abort(
            reason="cannot_connect", description_placeholders={"host": hosts}
        )

    async def _async_load_area(self, network_id: str, location: Location) -> bool:
        """Load the station list of an area network around a location, if any."""
        area = Area.around(location.latitude, location.longitude)
        hub = self._hubs[network_id] = await async_get_hub(self.hass, network_id, area)
        try:
            self._stations_by_network[network_id] = await hub.async_get_stations()
        except StationListUnavailableError:
            self._stations_by_network.pop(network_id, None)
            LOGGER.debug("No station list from %s", hub.provider.network.host)
            return False
        return True

    def _use_network(self, network_id: str) -> None:
        self._hub = self._hubs[network_id]
        self._stations = self._stations_by_network[network_id]

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Pick the location on a map."""
        if not self._hubs:
            await self._async_load(PROVIDERS)
        area_networks = [
            key
            for key in AREA_PROVIDERS
            if key not in ACCOUNT_NETWORKS and network_active(self.hass, key)
        ]
        account_networks = [key for key in AREA_PROVIDERS if key in ACCOUNT_NETWORKS]
        if not self._stations_by_network and not area_networks:
            return self._cannot_connect()
        errors: dict[str, str] = {}
        default = {
            CONF_LATITUDE: self.hass.config.latitude,
            CONF_LONGITUDE: self.hass.config.longitude,
            CONF_RADIUS: DEFAULT_SEARCH_RADIUS_M,
        }
        if user_input is not None:
            location = _parse_location(user_input)
            # Shown again with an error, the form keeps what was entered.
            default = {**default, **user_input[CONF_LOCATION]}
            errors = _radius_error(location)
            if not errors:
                for network_id in area_networks:
                    await self._async_load_area(network_id, location)
                if not self._stations_by_network:
                    return self._cannot_connect()
                networks: list[tuple[str, float | None]] = [
                    *networks_in_range(
                        self._stations_by_network, location.latitude, location.longitude
                    )
                ]
                # Offered everywhere, their stations are read once one is chosen.
                networks += [(network_id, None) for network_id in account_networks]
                if networks:
                    return await self._async_use_location(location, networks)
                errors["base"] = "outside_coverage"
        return self.async_show_form(
            step_id="user",
            data_schema=_location_schema(default),
            errors=errors,
            description_placeholders=RADIUS_PLACEHOLDERS,
        )

    async def _async_use_location(
        self, location: Location, networks: list[tuple[str, float | None]]
    ) -> ConfigFlowResult:
        """Continue with the network choice, or the only network in range."""
        await self.async_set_unique_id(location.unique_id)
        self._abort_if_unique_id_configured()
        self._location = location
        self._networks = networks
        area = Area.around(location.latitude, location.longitude)
        for network_id, distance in networks:
            if distance is None:
                self._hubs[network_id] = await async_get_hub(
                    self.hass, network_id, area
                )
        crowd_sourced = any(
            self._hubs[network_id].provider.network.crowd_sourced
            for network_id, _ in networks
        )
        if len(networks) > 1 or crowd_sourced:
            return await self.async_step_network()
        self._use_network(networks[0][0])
        return await self.async_step_environment()

    async def async_step_network(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """
        Choose among the networks in range, the nearest pre-selected.

        A crowd-sourced network is marked and never pre-selected, so it is only used
        when chosen on purpose.
        """
        if user_input is not None:
            if user_input[CONF_NETWORK] in ACCOUNT_NETWORKS:
                self._hub = self._hubs[user_input[CONF_NETWORK]]
                return await self.async_step_account()
            self._use_network(user_input[CONF_NETWORK])
            return await self.async_step_environment()
        language = self.hass.config.language
        translations = await async_get_translations(
            self.hass, language, "selector", {DOMAIN}
        )
        kinds = f"component.{DOMAIN}.selector.network_kind.options"
        crowd_sourced = translations.get(f"{kinds}.crowd_sourced", "")
        experimental = translations.get(f"{kinds}.experimental", "")
        options = []
        for network_id, distance in self._networks:
            network = self._hubs[network_id].provider.network
            parts = [network.name]
            if distance is not None:
                parts.append(format_distance(distance, language))
            if network.crowd_sourced:
                parts.append(crowd_sourced)
            if network.experimental:
                parts.append(experimental)
            options.append(SelectOptionDict(value=network_id, label=" · ".join(parts)))
        default = next(
            (
                network_id
                for network_id, _ in self._networks
                if not self._hubs[network_id].provider.network.crowd_sourced
            ),
            None,
        )
        experimental_note = "".join(
            "\n\n> "
            + translations.get(
                f"component.{DOMAIN}.selector.network_access.options"
                f".experimental_{network_id}",
                "",
            ).format(url=NETWORK_INFO_URL.format(network=network_id))
            for network_id, _ in self._networks
            if self._hubs[network_id].provider.network.experimental
        )
        return self.async_show_form(
            step_id="network",
            data_schema=probatio.Schema(
                {
                    probatio.Required(
                        CONF_NETWORK,
                        **({"default": default} if default else {}),
                    ): SelectSelector(
                        SelectSelectorConfig(
                            options=options, mode=SelectSelectorMode.LIST
                        )
                    )
                }
            ),
            description_placeholders={"experimental_note": experimental_note},
        )

    async def async_step_account(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Explain how to set up the user's own account until it can be used."""
        problem = account_problem(self.hass)
        if problem is None:
            return await self.async_step_load_stations()
        # The description covers a missing account, so it is no error at first.
        show_error = user_input is not None or problem is not AccountProblem.MISSING
        network = required(self._hub).provider.network
        return self.async_show_form(
            step_id="account",
            data_schema=probatio.Schema({}),
            errors={"base": problem} if show_error else {},
            description_placeholders={
                "network": network.name,
                "map_url": "https://weathermap.netatmo.com/",
                "app_url": "https://dev.netatmo.com/apps/createanapp#form",
                "core_url": "https://www.home-assistant.io/integrations/netatmo",
                "info_url": NETWORK_INFO_URL.format(network=network.id),
            },
        )

    async def async_step_load_stations(
        self,
        user_input: dict[str, Any] | None = None,  # noqa: ARG002
    ) -> ConfigFlowResult:
        """Load the station list; its requests are spread over some time."""
        network = required(self._hub).provider.network
        if self._load_task is None:
            self._load_task = self.hass.async_create_task(
                self._async_load_area(network.id, required(self._location))
            )
        if not self._load_task.done():
            return self.async_show_progress(
                step_id="load_stations",
                progress_action="load_stations",
                description_placeholders={"network": network.name},
                progress_task=self._load_task,
            )
        return self.async_show_progress_done(next_step_id="stations_loaded")

    async def async_step_stations_loaded(
        self,
        user_input: dict[str, Any] | None = None,  # noqa: ARG002
    ) -> ConfigFlowResult:
        """Continue with the loaded station list if it covers the place."""
        network = required(self._hub).provider.network
        if not await required(self._load_task):
            return self.async_abort(
                reason="cannot_connect",
                description_placeholders={"host": network.host},
            )
        self._use_network(network.id)
        location = required(self._location)
        if not networks_in_range(
            {network.id: self._stations}, location.latitude, location.longitude
        ):
            return self.async_abort(
                reason="no_stations_in_range",
                description_placeholders={"network": network.name},
            )
        return await self.async_step_environment()

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Move an existing location within its network."""
        entry = self._get_reconfigure_entry()
        network_id = entry.data[CONF_NETWORK]
        if not network_active(self.hass, network_id):
            return self.async_abort(reason="opensensemap_turned_off")
        current = Location.from_data(entry.data)
        area_network = network_id in AREA_PROVIDERS
        if area_network:
            if network_id not in self._hubs and not await self._async_load_area(
                network_id, current
            ):
                return self.async_abort(
                    reason="cannot_connect",
                    description_placeholders={
                        "host": self._hubs[network_id].provider.network.host
                    },
                )
        elif not self._stations_by_network:
            await self._async_load([network_id])
            if not self._stations_by_network:
                return self._cannot_connect()
        self._hub = self._hubs[network_id]
        errors: dict[str, str] = {}
        default = {
            CONF_LATITUDE: current.latitude,
            CONF_LONGITUDE: current.longitude,
            CONF_RADIUS: current.radius,
        }
        if user_input is not None:
            location = _parse_location(user_input)
            taken = any(
                other.unique_id == location.unique_id
                for other in self.hass.config_entries.async_entries(DOMAIN)
                if other.entry_id != entry.entry_id
            )
            if taken:
                return self.async_abort(reason="already_configured")
            default = user_input[CONF_LOCATION]
            errors = _radius_error(location) or await self._async_move_error(
                network_id, location
            )
            if not errors:
                self._use_network(network_id)
                self._location = location
                return await self.async_step_environment()
        return self.async_show_form(
            step_id="reconfigure",
            data_schema=_location_schema(default),
            errors=errors,
            description_placeholders={
                "network": required(self._hub).provider.network.name,
                **RADIUS_PLACEHOLDERS,
            },
        )

    async def _async_move_error(
        self, network_id: str, location: Location
    ) -> dict[str, str]:
        """Return the form error if the network cannot serve the new place."""
        if network_id in AREA_PROVIDERS and not await self._async_load_area(
            network_id, location
        ):
            return {"base": "cannot_connect"}
        if not networks_in_range(
            {network_id: self._stations_by_network[network_id]},
            location.latitude,
            location.longitude,
        ):
            return {"base": "outside_network"}
        return {}

    async def async_step_environment(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Confirm the surroundings (pre-selected from the LCZ map)."""
        hub, location = required(self._hub), required(self._location)
        if user_input is not None:
            location.environment = Environment(user_input[CONF_ENVIRONMENT])
            entry_id, min_interval = None, DEFAULT_SCAN_INTERVAL_MIN
            current_extra: Iterable[str] = ()
            if self.source == SOURCE_RECONFIGURE:
                entry = self._get_reconfigure_entry()
                entry_id = entry.entry_id
                min_interval = entry.options.get(CONF_SCAN_INTERVAL, min_interval)
                if extra := ExtraNetwork.from_options(entry.options):
                    current_extra = extra.sensor_ids
            selection = self._selection = StationSelection(
                self.hass,
                hub,
                self._stations,
                location.as_tuple(),
                entry_id,
                min_interval,
                await async_extra_stations(
                    self.hass,
                    hub.provider.network.id,
                    location.latitude,
                    location.longitude,
                ),
            )
            # A moved location keeps the added stations its new area still lists.
            self._extra_selected = selection.known_extra(current_extra)
            return await self.async_step_stations()
        return self.async_show_form(
            step_id="environment",
            data_schema=_environment_schema(detected_environment(hub, location)),
        )

    async def async_step_stations(
        self,
        user_input: dict[str, Any] | None = None,  # noqa: ARG002
    ) -> ConfigFlowResult:
        """Offer the recommendation, the interactive map or the list."""
        selection = required(self._selection)
        if selection.budget_used():
            return self.async_abort(
                reason="budget_used",
                description_placeholders=selection.budget_used_placeholders(),
            )
        options = ["map", "list"]
        if selection.recommendation_fits(self._extra_selected):
            options.insert(0, "accept")
        return self.async_show_menu(
            step_id="stations",
            menu_options=options,
            description_placeholders=await selection.async_placeholders(
                *selection.fitting_choice(self._extra_selected),
                extra_selected=self._extra_selected,
            ),
        )

    async def async_step_accept(
        self,
        user_input: dict[str, Any] | None = None,  # noqa: ARG002
    ) -> ConfigFlowResult:
        """Use the recommendation as is."""
        selection = required(self._selection)
        return await self.async_step_list(
            {
                CONF_TEMPERATURE_SENSORS: selection.recommended_sensor_ids(),
                CONF_WIND_SENSOR: selection.recommended_wind_sensor_id(),
                CONF_EXTRA_SENSORS: self._extra_selected,
            }
        )

    async def async_step_map(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Open the interactive map; the map page continues the flow when saved."""
        if user_input is not None:
            self._map_choice = user_input[MAP_SELECTION]
            return self.async_external_step_done(next_step_id="map_done")
        selection = required(self._selection)
        payload = await selection.async_map_payload(
            *selection.fitting_choice(self._extra_selected), self._extra_selected
        )
        sessions = await async_get_map_sessions(self.hass)
        url = map_url(self.hass, sessions.create(self.flow_id, selection, payload))
        return self.async_external_step(
            step_id="map", url=url, description_placeholders={"url": url}
        )

    async def async_step_map_done(
        self,
        user_input: dict[str, Any] | None = None,  # noqa: ARG002
    ) -> ConfigFlowResult:
        """Create or update the entry with the stations chosen on the map."""
        # The shared limit may have changed since the external page submitted.
        return await self.async_step_list(required(self._map_choice))

    async def async_step_list(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Select the stations from a list, recommendation pre-selected."""
        selection = required(self._selection)
        selected, wind = selection.fitting_choice(self._extra_selected)
        extra_selected = self._extra_selected
        errors: dict[str, str] = {}
        if user_input is not None:
            selected = list(user_input[CONF_TEMPERATURE_SENSORS])
            wind = user_input[CONF_WIND_SENSOR]
            extra_selected = list(user_input.get(CONF_EXTRA_SENSORS, []))
            errors = selection.validate(selected, wind, extra_selected=extra_selected)
            if not errors:
                return self._async_finish(selected, wind, extra_selected)
        return self.async_show_form(
            step_id="list",
            data_schema=await selection.async_list_schema(
                selected, wind, extra_selected=extra_selected
            ),
            errors=errors,
            description_placeholders=await selection.async_placeholders(
                selected, wind, extra_selected=extra_selected
            ),
            last_step=True,
        )

    def _async_finish(
        self, selected: list[str], wind: str, extra_selected: list[str]
    ) -> ConfigFlowResult:
        location = required(self._location)
        selection = required(self._selection)
        entry = (
            self._get_reconfigure_entry() if self.source == SOURCE_RECONFIGURE else None
        )
        current = entry.options if entry is not None else None
        current_extra = (
            ExtraNetwork.from_options(current) if current is not None else None
        )
        discard_extra = (
            not selection.extra_listed
            and current_extra is not None
            and current_extra.area != Area.around(location.latitude, location.longitude)
        )
        options = selected_options(
            selection,
            selected,
            wind,
            extra_selected,
            None if discard_extra else current,
        )
        hub = required(self._hub)
        data = {**location.as_data(), CONF_NETWORK: hub.provider.network.id}
        if hub.area:
            data[CONF_AREA] = hub.area.as_data()
        if entry is not None:
            return self.async_update_reload_and_abort(
                entry,
                unique_id=location.unique_id,
                data=data,
                options={**entry.options, **options},
                reason=(
                    "reconfigure_successful_extra_removed"
                    if discard_extra
                    else "reconfigure_successful"
                ),
            )
        return self.async_create_entry(
            title=self._title(),
            data=data,
            options={**options, CONF_DEW_POINT_OFFSET: DEFAULT_DEW_POINT_OFFSET_K},
        )

    def _title(self) -> str:
        """Return an available location title, adding a number if needed."""
        name = self._place_name()
        taken = {entry.title for entry in self._async_current_entries()}
        title = name
        number = 2
        while title in taken:
            title = f"{name} ({number})"
            number += 1
        return title

    def _place_name(self) -> str:
        location = required(self._location)
        if (
            distance_m(
                location.latitude,
                location.longitude,
                self.hass.config.latitude,
                self.hass.config.longitude,
            )
            <= HOME_MATCH_RADIUS_M
        ):
            return self.hass.config.location_name
        provider = required(self._hub).provider
        district = provider.district(location.latitude, location.longitude)
        if district:
            return district
        closest = nearest(self._stations, location.latitude, location.longitude)
        return next((s.district for s in closest if s.district), provider.network.area)


class UrbanWeatherOptionsFlow(OptionsFlowWithReload):
    """Change stations (list), polling interval and humidity correction."""

    def __init__(self) -> None:
        """Initialize the flow state."""
        self._selection: StationSelection | None = None
        self._extra_selected: list[str] = []

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Show the current choice; the map is available via reconfigure."""
        entry = self.config_entry
        if not network_active(self.hass, str(entry.data.get(CONF_NETWORK))):
            return self.async_abort(reason="opensensemap_turned_off")
        hub = await async_get_entry_hub(self.hass, entry.data)
        if self._selection is None:
            try:
                stations = await hub.async_get_stations()
            except StationListUnavailableError:
                return self.async_abort(
                    reason="cannot_connect",
                    description_placeholders={"host": hub.provider.network.host},
                )
            self._selection, self._extra_selected = await async_entry_selection(
                self.hass, entry, hub, stations, min(SCAN_INTERVAL_CHOICES_MIN)
            )
        selection = self._selection
        options = entry.options
        selected = list(options.get(CONF_TEMPERATURE_SENSORS, []))
        wind = options.get(CONF_WIND_SENSOR) or NO_WIND_SENSOR
        extra_selected = self._extra_selected
        interval = int(options.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL_MIN))
        offset = float(options.get(CONF_DEW_POINT_OFFSET, DEFAULT_DEW_POINT_OFFSET_K))
        show_on_map = options.get(CONF_SHOW_ON_MAP, False)
        errors: dict[str, str] = {}
        if user_input is not None:
            show_on_map = user_input[CONF_SHOW_ON_MAP]
            selected = list(user_input[CONF_TEMPERATURE_SENSORS])
            wind = user_input[CONF_WIND_SENSOR]
            interval = int(user_input[CONF_SCAN_INTERVAL])
            offset = float(user_input[CONF_DEW_POINT_OFFSET])
            extra_selected = list(user_input.get(CONF_EXTRA_SENSORS, []))
            if hub.provider.network.id == MANNHEIM.id:
                errors = selection.preview_request_limit(
                    allow=user_input[CONF_ALLOW_UNLIMITED_REQUESTS]
                )
            errors.update(selection.validate(selected, wind, interval, extra_selected))
            if abs(offset) > DEW_POINT_OFFSET_LIMIT_K:
                errors[CONF_DEW_POINT_OFFSET] = "dew_point_offset_out_of_range"
            if not errors:
                hub.async_set_allow_unlimited_requests(
                    allow=selection.allow_unlimited_requests
                )
                extra = extra_option(selection, extra_selected, options)
                return self.async_create_entry(
                    data={
                        **_station_options(selected, wind, extra),
                        CONF_SCAN_INTERVAL: interval,
                        CONF_DEW_POINT_OFFSET: round(offset, 1),
                        CONF_SHOW_ON_MAP: show_on_map,
                    }
                )
        fields: dict[Any, Any] = {
            probatio.Required(
                CONF_SCAN_INTERVAL, default=str(interval)
            ): SelectSelector(
                SelectSelectorConfig(
                    options=[
                        SelectOptionDict(value=str(minutes), label=f"{minutes} min")
                        for minutes in SCAN_INTERVAL_CHOICES_MIN
                    ],
                    mode=SelectSelectorMode.DROPDOWN,
                )
            ),
            probatio.Required(CONF_SHOW_ON_MAP, default=show_on_map): BooleanSelector(),
            probatio.Required(CONF_DEW_POINT_OFFSET, default=offset): NumberSelector(
                # No min/max: the selector would reject a value out of range with
                # an untranslated message; the flow reports it with the range.
                NumberSelectorConfig(
                    step=0.1,
                    unit_of_measurement="K",
                    mode=NumberSelectorMode.BOX,
                )
            ),
        }
        if hub.provider.network.id == MANNHEIM.id:
            fields[
                probatio.Required(
                    CONF_ALLOW_UNLIMITED_REQUESTS,
                    default=selection.allow_unlimited_requests,
                )
            ] = BooleanSelector()
        return self.async_show_form(
            step_id="init",
            data_schema=await selection.async_list_schema(
                selected, wind, fields, extra_selected
            ),
            errors=errors,
            description_placeholders={
                **await selection.async_placeholders(
                    selected, wind, interval, extra_selected
                ),
                "dew_point_limit": f"{DEW_POINT_OFFSET_LIMIT_K:g}",
            },
        )
