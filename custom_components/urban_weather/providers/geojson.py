"""
Networks published as a GeoJSON file with the latest values of each station.

The file is a FeatureCollection with one Point feature per station; the properties
hold the station's id and name, the time of its latest measurement and the values.
Both the station list and the measurements come from this one file, so a station is
its own sensor.

The request can carry query parameters (an ArcGIS FeatureServer `query` or a WFS
GetFeature URL), and a feed with times that are not ISO 8601 brings its own parser. So
does a feed with values that are not JSON numbers, in wide format only: the long format
reads JSON numbers.

A feed in long format has one feature per station, value and time: a property names
the value (a key of the network's fields), another holds it. A feed that holds a time
series selects a window for each request, as it returns its whole history otherwise.

A feed can leave out stations that fell silent: those whose newest value is older than
`current_within` before the newest value of the payload. The cut is relative to the
payload, not to now, as the hub also builds stations from a stored copy.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from homeassistant.util import dt as dt_util

from custom_components.urban_weather.const import LOGGER, MAX_MEASUREMENT_AGE, Field
from custom_components.urban_weather.provider import (
    ApiError,
    ApiSensor,
    BulkProvider,
    Measurement,
)
from custom_components.urban_weather.stations import Station, pick_sensor

from .common import (
    OLDEST,
    async_get_json,
    convert_value,
    fill_hourly_values,
    is_number,
    latest_observation_time,
    parse_timestamp,
)

if TYPE_CHECKING:
    from collections.abc import Callable, Collection, Mapping
    from datetime import datetime, timedelta

    import aiohttp

    from custom_components.urban_weather.provider import Network

# Key of a stored feature: value name -> time at which the feed last reported it, for
# the values carried over from an earlier station list.
CARRIED = "carried"

# GeoJSON positions are [longitude, latitude].
POSITION_LENGTH = 2


@dataclass(frozen=True, slots=True)
class TimeWindow:
    """How far back the requests of a feed holding a time series look."""

    # Query parameters selecting the features measured after a time.
    params: Callable[[datetime], Mapping[str, str]]
    # The station list wants a long window (stations fall silent for hours), the
    # measurements a short one, as they are requested often.
    station_list: timedelta
    measurements: timedelta


def number(properties: Mapping[str, Any], name: str) -> float | None:
    """Return the property as float if it is a JSON number, else None."""
    value = properties.get(name)
    return float(value) if is_number(value) else None


def accept_all(properties: Mapping[str, Any], name: str) -> bool:  # noqa: ARG001
    """Return True: every value of a feature is used."""
    return True


@dataclass(frozen=True, slots=True)
class GeoJsonFeed:
    """How to read a feed: its request, and the properties of a station and its time."""

    station_id: str
    station_name: str
    timestamp: str
    # Query parameters and extra headers of the request.
    params: Mapping[str, str] | None = None
    headers: Mapping[str, str] | None = None
    # Turns the value of the timestamp property into an aware datetime, else None.
    parse_time: Callable[[Any], datetime | None] = parse_timestamp
    # Turns the value of the name property (as text) into the name shown.
    parse_name: Callable[[str], str] = str.strip
    # Wide format only: returns the value of a property (a key of the network's
    # fields), else None.
    parse_value: Callable[[Mapping[str, Any], str], float | None] = number
    # Whether a value may be used as a measurement (False for a failed quality check).
    # The stations a feed offers do not depend on it, so a value that fails for a while
    # does not take the station out of the stored list.
    accept_value: Callable[[Mapping[str, Any], str], bool] = accept_all
    # Long format only: the properties holding the name of a value (a key of the
    # network's fields) and the value itself.
    parameter: str | None = None
    value: str | None = None
    # Time series only: the window of each request.
    window: TimeWindow | None = None
    # Stations whose newest value is older than this before the newest value of the
    # payload are left out of the station list; None keeps every station.
    current_within: timedelta | None = None
    # How long the stored list remembers: a value a station stopped reporting, and a
    # station missing from the feed, stay until they were last seen this long ago.
    # None takes the fresh list as it is.
    keep_known_for: timedelta | None = None
    # Long format only: a value missing at a station's newest time is taken from an
    # older time up to this much earlier; None fills nothing.
    fill_within: timedelta | None = None
    # Field name -> factor to the unit of the integration.
    factors: Mapping[str, float] = field(default_factory=dict)


def _features(features: Any) -> list[dict[str, Any]]:
    if not isinstance(features, list):
        msg = "Unexpected GeoJSON format"
        raise ApiError(msg)
    return [feature for feature in features if isinstance(feature, dict)]


def _collection_features(payload: Any) -> list[dict[str, Any]]:
    if not isinstance(payload, dict) or payload.get("type") != "FeatureCollection":
        msg = "Unexpected GeoJSON format"
        raise ApiError(msg)
    return _features(payload.get("features"))


def _properties(feature: Mapping[str, Any]) -> Mapping[str, Any]:
    properties = feature.get("properties")
    return properties if isinstance(properties, dict) else {}


def _position(feature: Mapping[str, Any]) -> tuple[float, float] | None:
    geometry = feature.get("geometry")
    if not isinstance(geometry, dict) or geometry.get("type") != "Point":
        return None
    coordinates = geometry.get("coordinates")
    if (
        not isinstance(coordinates, list)
        or len(coordinates) < POSITION_LENGTH
        or not all(is_number(value) for value in coordinates[:POSITION_LENGTH])
    ):
        return None
    longitude, latitude = coordinates[:POSITION_LENGTH]
    return float(latitude), float(longitude)


def _station_id(properties: Mapping[str, Any], feed: GeoJsonFeed) -> str:
    return str(properties.get(feed.station_id) or "").strip()


def _time(feature: Mapping[str, Any], feed: GeoJsonFeed) -> datetime:
    return feed.parse_time(_properties(feature).get(feed.timestamp)) or OLDEST


def _seen(feature: Mapping[str, Any], feed: GeoJsonFeed, name: str) -> Any:
    """Return the time (as sent) at which the feed last reported a value."""
    carried = feature.get(CARRIED)
    if isinstance(carried, dict) and name in carried:
        return carried[name]
    return _properties(feature).get(feed.timestamp)


def _seen_since(value: Any, feed: GeoJsonFeed, oldest: datetime) -> bool:
    time = feed.parse_time(value)
    return time is not None and time >= oldest


def _carry(
    feature: Mapping[str, Any],
    old: Mapping[str, Any],
    feed: GeoJsonFeed,
    fields: Mapping[str, Field],
    oldest: datetime,
) -> dict[str, Any]:
    """Return a feature with the recent values of the old one that it lacks."""
    properties = dict(_properties(feature))
    carried: dict[str, Any] = {}
    for name in fields:
        reported = feed.parse_value(properties, name) is not None
        if reported or feed.parse_value(_properties(old), name) is None:
            continue
        value = _properties(old)[name]
        seen = _seen(old, feed, name)
        if _seen_since(seen, feed, oldest):
            properties[name] = value
            carried[name] = seen
    merged = {**feature, "properties": properties}
    merged.pop(CARRIED, None)
    if carried:
        merged[CARRIED] = carried
    return merged


def _merge_known(
    previous: list[dict[str, Any]],
    fresh: list[dict[str, Any]],
    feed: GeoJsonFeed,
    fields: Mapping[str, Field],
    oldest: datetime,
) -> list[dict[str, Any]]:
    """
    Return the fresh features with what the previous ones knew since `oldest`.

    A value a feature lacks is taken from the previous one, noting when it was seen.
    A previous station missing from the fresh features stays if it was seen since.
    """
    known = {_station_id(_properties(f), feed): f for f in previous}
    merged = [
        _carry(
            f, known.pop(_station_id(_properties(f), feed), {}), feed, fields, oldest
        )
        for f in fresh
    ]
    for old in known.values():
        if not _seen_since(_properties(old).get(feed.timestamp), feed, oldest):
            continue
        # Its own values are as old as the station; carried ones may be older.
        own = {
            name: value
            for name, value in _properties(old).items()
            if name not in old.get(CARRIED, {})
        }
        merged.append(_carry({**old, "properties": own}, old, feed, fields, oldest))
    return merged


def _newest_first(
    features: list[dict[str, Any]], feed: GeoJsonFeed
) -> list[dict[str, Any]]:
    return sorted(features, key=lambda item: _time(item, feed), reverse=True)


def _fills(feed: GeoJsonFeed, newer: datetime, older: datetime) -> bool:
    """Return whether values of `older` fill in those missing at `newer`."""
    return feed.fill_within is not None and newer - older <= feed.fill_within


def _merge_long_format(
    features: list[dict[str, Any]],
    feed: GeoJsonFeed,
    fields: Mapping[str, Field],
) -> list[dict[str, Any]]:
    """Return one feature per station and time with the values as properties."""
    if feed.parameter is None:
        return features
    merged: dict[tuple[str, str], dict[str, Any]] = {}
    for feature in features:
        properties = _properties(feature)
        name = properties.get(feed.parameter)
        value = properties.get(feed.value) if feed.value else None
        if not isinstance(name, str) or name not in fields or not is_number(value):
            continue
        key = (_station_id(properties, feed), str(properties.get(feed.timestamp)))
        if key not in merged:
            merged[key] = {
                **feature,
                "properties": {
                    feed.station_id: properties.get(feed.station_id),
                    feed.station_name: properties.get(feed.station_name),
                    feed.timestamp: properties.get(feed.timestamp),
                },
            }
        merged[key]["properties"][name] = value
    return list(merged.values())


def _newest_features(
    features: list[dict[str, Any]], feed: GeoJsonFeed
) -> list[dict[str, Any]]:
    """Return the newest feature of each station (and value in long format)."""
    newest: dict[tuple[str, str], dict[str, Any]] = {}
    for feature in _newest_first(features, feed):
        properties = _properties(feature)
        if feed.value and not is_number(properties.get(feed.value)):
            continue
        parameter = properties.get(feed.parameter) if feed.parameter else None
        newest.setdefault((_station_id(properties, feed), str(parameter)), feature)
    return list(newest.values())


def _has_station_data(
    features: list[dict[str, Any]], feed: GeoJsonFeed, fields: Mapping[str, Field]
) -> bool:
    """Check for a located station with a mapped value, including partial reports."""
    for feature in _merge_long_format(features, feed, fields):
        properties = _properties(feature)
        if (
            _station_id(properties, feed)
            and _position(feature) is not None
            and any(feed.parse_value(properties, name) is not None for name in fields)
        ):
            return True
    return False


def build_stations(
    features: list[dict[str, Any]],
    feed: GeoJsonFeed,
    fields: Mapping[str, Field],
    max_age: timedelta = MAX_MEASUREMENT_AGE,
) -> list[Station]:
    """
    Return one station for each feature that has an id, a position and a value.

    The newest feature supplies the position and name. Include fields that can
    fill the latest observation and temperatures still within the network's age limit.
    """
    stations: dict[str, Station] = {}
    ordered = _newest_first(_merge_long_format(features, feed, fields), feed)
    newest = _time(ordered[0], feed) if ordered else OLDEST
    station_times: dict[str, datetime] = {}
    measured: dict[str, set[Field]] = {}
    temperature_age = feed.current_within or max_age
    for feature in ordered:
        properties = _properties(feature)
        station_id = _station_id(properties, feed)
        time = _time(feature, feed)
        station_time = station_times.setdefault(station_id, time)
        parameters = measured.setdefault(station_id, set())
        if time == station_time or _fills(feed, station_time, time):
            parameters.update(
                mapped
                for name, mapped in fields.items()
                if feed.parse_value(properties, name) is not None
            )
        else:
            reference_time = newest if feed.current_within is not None else station_time
            if reference_time - time <= temperature_age and any(
                mapped == Field.TEMPERATURE
                and feed.parse_value(properties, name) is not None
                for name, mapped in fields.items()
            ):
                parameters.add(Field.TEMPERATURE)
    for feature in ordered:
        properties = _properties(feature)
        station_id = _station_id(properties, feed)
        position = _position(feature)
        if not station_id or position is None:
            LOGGER.debug("Skipping feature without id or position: %s", feature)
            continue
        if station_id in stations:
            continue
        if feed.current_within and newest - _time(feature, feed) > feed.current_within:
            # Newest first: the station's newest value is already too old.
            continue
        name = feed.parse_name(str(properties.get(feed.station_name) or ""))
        sensor = ApiSensor(
            id=station_id,
            name=name or station_id,
            latitude=position[0],
            longitude=position[1],
            parameters=frozenset(measured[station_id]),
        )
        temperature = pick_sensor([sensor], Field.TEMPERATURE)
        wind = pick_sensor([sensor], Field.WIND_SPEED)
        if temperature is None and wind is None:
            continue
        stations[station_id] = Station(
            code=station_id,
            latitude=position[0],
            longitude=position[1],
            temperature_sensor=temperature,
            wind_sensor=wind,
            district=None,
            lcz=None,
            lcz_source=None,
            zone=None,
            height_above_ground=None,
            temperature_height=None,
            name=name if name not in ("", station_id) else None,
        )
    return list(stations.values())


def parse_measurements(
    features: list[dict[str, Any]],
    feed: GeoJsonFeed,
    fields: Mapping[str, Field],
) -> dict[str, list[Measurement]]:
    """Return each station's dated observations, newest first."""
    measurements: dict[str, list[Measurement]] = {}
    for feature in _newest_first(_merge_long_format(features, feed, fields), feed):
        properties = _properties(feature)
        station_id = _station_id(properties, feed)
        timestamp = feed.parse_time(properties.get(feed.timestamp))
        if not station_id or timestamp is None:
            continue
        values: dict[str, float] = {
            mapped: convert_value(value, feed.factors.get(name))
            for name, mapped in fields.items()
            if (value := feed.parse_value(properties, name)) is not None
            and feed.accept_value(properties, name)
        }
        measurements.setdefault(station_id, []).append(Measurement(timestamp, values))
    if feed.fill_within is not None:
        return {
            station: fill_hourly_values(rows, feed.fill_within)
            for station, rows in measurements.items()
        }
    return measurements


class GeoJsonProvider(BulkProvider):
    """
    One request for the measurements of all stations.

    The file holds every station, so the request is the same for the station list
    and the measurements (apart from the window of a time series); the hub keeps the
    stations the locations use.
    """

    def __init__(
        self,
        network: Network,
        feed: GeoJsonFeed,
        session: aiohttp.ClientSession,
    ) -> None:
        """Use the shared client session; `network.endpoint` is the file's URL."""
        super().__init__(network)
        self.feed = feed
        self._session = session

    async def async_get_station_payload(self) -> dict[str, Any]:
        """Return the features (the hub stores a dict)."""
        window = self.feed.window
        features = await self._async_features(window.station_list if window else None)
        if window is not None:
            # A time series is long; the stored list keeps what the stations need.
            features = _newest_features(features, self.feed)
        if not features or (
            self.feed.keep_known_for is not None
            and not _has_station_data(features, self.feed, self.network.fields)
        ):
            msg = "No fresh station data in the GeoJSON response"
            raise ApiError(msg)
        return {"features": features}

    def merge_station_payloads(
        self, previous: dict[str, Any] | None, fresh: dict[str, Any]
    ) -> dict[str, Any]:
        """Add what the stored list knows to the fresh one, if the feed asks for it."""
        keep_for = self.feed.keep_known_for
        if keep_for is None or previous is None:
            return fresh
        return {
            "features": _merge_known(
                _features(previous.get("features")),
                _features(fresh.get("features")),
                self.feed,
                self.network.fields,
                dt_util.utcnow() - keep_for,
            )
        }

    def build_stations(self, payload: dict[str, Any]) -> list[Station]:
        """Turn the stored features into stations."""
        return build_stations(
            _features(payload.get("features")),
            self.feed,
            self.network.fields,
            self.network.max_age,
        )

    async def async_get_all_measurements(
        self, sensors: Collection[ApiSensor]
    ) -> dict[str, list[Measurement]]:
        """Return the latest measurement of all stations (none without sensors)."""
        if not sensors:
            return {}
        window = self.feed.window
        return parse_measurements(
            await self._async_features(window.measurements if window else None),
            self.feed,
            self.network.fields,
        )

    async def _async_features(
        self, look_back: timedelta | None
    ) -> list[dict[str, Any]]:
        """Request the features, of the last `look_back` for a time series."""
        params = dict(self.feed.params or {})
        if self.feed.window and look_back:
            params.update(self.feed.window.params(dt_util.utcnow() - look_back))
        url = self.network.endpoint
        features = _collection_features(
            await async_get_json(
                self._session,
                url,
                url,
                params=params or None,
                headers=self.feed.headers,
            )
        )
        latest = latest_observation_time()
        eligible = [
            feature for feature in features if _time(feature, self.feed) <= latest
        ]
        skipped = len(features) - len(eligible)
        if skipped:
            LOGGER.debug(
                "%s skipped %d future-dated features", self.network.id, skipped
            )
        return eligible
