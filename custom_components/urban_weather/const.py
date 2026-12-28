"""Constants for the Urban Weather integration."""

from __future__ import annotations

from datetime import timedelta
from enum import StrEnum
from logging import Logger, getLogger

LOGGER: Logger = getLogger(__package__)

DOMAIN = "urban_weather"
REPOSITORY_URL = "https://github.com/CodeBrauer/ha-urban-weather"
# Documentation page of a network.
NETWORK_INFO_URL = "https://codebrauer.github.io/ha-urban-weather/networks/{network}/"
# Why openSenseMap is experimental and what is limited.
EXPERIMENTAL_INFO_URL = NETWORK_INFO_URL.format(network="opensensemap")

REQUEST_TIMEOUT_S = 15
DEFAULT_RETRY_AFTER_S = 120
CATCH_UP_MARGIN_S = 2

SENSOR_LIST_MAX_AGE = timedelta(hours=24)
# An area without stations is looked up again sooner: it may be a passing outage.
EMPTY_AREA_LIST_MAX_AGE = timedelta(hours=1)
# How long a station added to the list is suggested for existing locations.
NEW_STATION_PERIOD = timedelta(days=30)
MEASUREMENT_CACHE_TTL = timedelta(minutes=9)
# A response shared by all locations of a network is renewed this long before the
# shortest update interval among them ends.
SHARED_RESPONSE_MARGIN = timedelta(minutes=1)
# The short failure cache covers setup retries. Running locations share a failure
# for the full update interval of the network.
SHARED_FAILURE_TTL = 2 * SHARED_RESPONSE_MARGIN
STORAGE_VERSION = 1
# Stored station list, one per network id.
STORAGE_KEY = f"{DOMAIN}.{{network}}.stations"

# Shared settings of a network, independent of individual config entries.
SETTINGS_KEY = f"{DOMAIN}.{{network}}.settings"
CONF_ALLOW_UNLIMITED_REQUESTS = "allow_unlimited_requests"

# Recent requests of all networks and areas. One file, so a removed area leaves none.
REQUESTS_KEY = f"{DOMAIN}.requests"
# Combines the requests of a burst into one write.
REQUESTS_SAVE_DELAY_S = 1
# Requests of a network or area that is not in use are forgotten after this time.
UNUSED_REQUESTS_MAX_AGE_S = 86_400

# YAML option: `urban_weather: opensensemap: false` turns openSenseMap off.
CONF_OPENSENSEMAP = "opensensemap"

# Config entry data
CONF_NETWORK = "network"
CONF_ENVIRONMENT = "environment"
# Area of an area network (e.g. openSenseMap) as [latitude, longitude].
CONF_AREA = "area"
# Config entry options
CONF_TEMPERATURE_SENSORS = "temperature_sensors"
CONF_WIND_SENSOR = "wind_sensor"
CONF_SCAN_INTERVAL = "scan_interval"
CONF_DEW_POINT_OFFSET = "dew_point_offset"
# Stations of an area network added to a city network's location, as
# {CONF_NETWORK: id, CONF_AREA: [latitude, longitude], CONF_TEMPERATURE_SENSORS: [...]}.
CONF_EXTRA_NETWORK = "extra_network"
# Form field of these stations in the station forms and on the map page.
CONF_EXTRA_SENSORS = "extra_sensors"

NO_WIND_SENSOR = "none"
SCAN_INTERVAL_CHOICES_MIN = (10, 15, 20, 30)
DEFAULT_SCAN_INTERVAL_MIN = 15
DEFAULT_DEW_POINT_OFFSET_K = 0.0
DEW_POINT_OFFSET_LIMIT_K = 3.0
MIN_SEARCH_RADIUS_M = 500
DEFAULT_SEARCH_RADIUS_M = 3000
MAX_SEARCH_RADIUS_M = 10_000

# Station selection
SINGLE_STATION_MAX_DISTANCE_M = 1000
MAX_SELECTED_STATIONS = 6
RECOMMENDED_STATIONS = 4
CANDIDATE_STATIONS = 15
MAP_CANDIDATE_STATIONS = 60
WIND_CANDIDATE_STATIONS = 8
MAX_COVERAGE_DISTANCE_M = 10_000

# Areas of area networks: grid of the area centres, reach beyond the grid cell.
AREA_GRID_DEG = 0.05
AREA_RADIUS_M = 5000

# Interactive station map (external step of the config flow)
MAP_SESSION_TTL = timedelta(minutes=30)
MAP_URL = f"/api/{DOMAIN}/map/{{token}}"
STATIC_URL = f"/{DOMAIN}_static"

# Aggregation
MAX_MEASUREMENT_AGE = timedelta(minutes=40)
MAX_MEASUREMENT_CLOCK_SKEW = timedelta(minutes=2)
# Without fresh data the last estimate stays until its newest measurement is
# max(KEEP_VALUES_MIN_AGE, KEEP_VALUES_INTERVALS x update interval, ...) old.
KEEP_VALUES_MIN_AGE = timedelta(minutes=60)
KEEP_VALUES_INTERVALS = 3
# ... KEEP_VALUES_AGE_FACTOR x the maximum measurement age of the network.
KEEP_VALUES_AGE_FACTOR = 1.5
OUTLIER_MIN_STATIONS = 4
OUTLIER_MAX_DEVIATION_K = 2.5
STATION_OFFLINE_AFTER = timedelta(hours=24)
# Private stations often fall silent for hours and come back on their own.
CROWD_STATION_OFFLINE_AFTER = timedelta(hours=48)

# Data of the fixable repair issues
ISSUE_ENTRY_ID = "entry_id"
ISSUE_SENSOR_ID = "sensor_id"


class Environment(StrEnum):
    """Surroundings of a location, grouped from Local Climate Zones."""

    DENSE = "dense"
    OPEN_BUILT = "open_built"
    INDUSTRIAL = "industrial"
    GREEN = "green"


# Local Climate Zones (Stewart & Oke) 1-10 built types, 11-17 land cover types.
LCZ_ENVIRONMENT: dict[int, Environment] = {
    1: Environment.DENSE,
    2: Environment.DENSE,
    3: Environment.DENSE,
    4: Environment.OPEN_BUILT,
    5: Environment.OPEN_BUILT,
    6: Environment.OPEN_BUILT,
    7: Environment.INDUSTRIAL,
    8: Environment.INDUSTRIAL,
    9: Environment.OPEN_BUILT,
    10: Environment.INDUSTRIAL,
    **dict.fromkeys(range(11, 18), Environment.GREEN),
}


class MountZone(StrEnum):
    """Vertical zone of a station."""

    STREET = "street"
    ROOF = "roof"
    HIGH_POINT = "high_point"


class NetworkAccess(StrEnum):
    """How a network publishes its data; unofficial networks are marked in the UI."""

    # Documented interface and a licence that allows reuse.
    OPEN = "open"
    # Undocumented interface or no stated licence; may break or be removed.
    UNOFFICIAL = "unofficial"
    # Documented interface that each user reads with an own, free account.
    OWN_CREDENTIALS = "own_credentials"


class Field(StrEnum):
    """Measured values the integration uses; providers map their fields to these."""

    TEMPERATURE = "temperature"
    MIN_TEMPERATURE = "min_temperature"
    MAX_TEMPERATURE = "max_temperature"
    HUMIDITY = "humidity"
    DEW_POINT = "dew_point"
    PRESSURE = "pressure"
    PRECIPITATION = "precipitation"
    ILLUMINANCE = "illuminance"
    PM1 = "pm1"
    PM25 = "pm25"
    PM10 = "pm10"
    IRRADIANCE = "irradiance"
    WIND_SPEED = "wind_speed"
    WIND_GUST = "wind_gust"
    WIND_GUST_1S = "wind_gust_1s"
    WIND_DIRECTION = "wind_direction"
    WIND_GUST_DIRECTION = "wind_gust_direction"


# Read from the wind station only; all other fields from the temperature stations.
WIND_FIELDS = frozenset(
    {
        Field.WIND_SPEED,
        Field.WIND_GUST,
        Field.WIND_GUST_1S,
        Field.WIND_DIRECTION,
        Field.WIND_GUST_DIRECTION,
    }
)
# Not named in the station selection: every station there measures temperature, wind
# has its own choice, and the measured dew point has no sensor.
UNNAMED_FIELDS = WIND_FIELDS | {
    Field.TEMPERATURE,
    Field.MIN_TEMPERATURE,
    Field.MAX_TEMPERATURE,
    Field.DEW_POINT,
}
