"""Builders shared by the tests."""

from __future__ import annotations

import json
import math
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import TYPE_CHECKING, Any
from unittest.mock import MagicMock

from homeassistant.components import persistent_notification
from homeassistant.const import (
    CONF_LATITUDE,
    CONF_LOCATION,
    CONF_LONGITUDE,
    CONF_RADIUS,
    EVENT_HOMEASSISTANT_FINAL_WRITE,
)
from homeassistant.util import dt as dt_util
from pytest_homeassistant.common import MockConfigEntry

from custom_components.urban_weather.const import (
    CONF_DEW_POINT_OFFSET,
    CONF_ENVIRONMENT,
    CONF_NETWORK,
    CONF_SCAN_INTERVAL,
    CONF_TEMPERATURE_SENSORS,
    CONF_WIND_SENSOR,
    DOMAIN,
    STORAGE_KEY,
    STORAGE_VERSION,
    Environment,
    Field,
    MountZone,
)
from custom_components.urban_weather.hub import DATA_HUBS
from custom_components.urban_weather.provider import ApiSensor, Measurement
from custom_components.urban_weather.providers.mannheim import (
    MANNHEIM,
    MannheimProvider,
)
from custom_components.urban_weather.providers.opensensemap import OPENSENSEMAP
from custom_components.urban_weather.rate_limiter import DATA_REQUESTS
from custom_components.urban_weather.stations import LczSource, Station

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable, Mapping

    from homeassistant.config_entries import ConfigEntryDisabler, ConfigFlowResult
    from homeassistant.core import HomeAssistant
    from pytest_homeassistant.test_util.aiohttp import AiohttpClientMocker

    from custom_components.urban_weather.provider import Network

FIXTURES = Path(__file__).parent / "fixtures"
HOME = (49.472, 8.565)
HOME_UNIQUE_ID = "49.472_8.565"
HOME_DATA = {
    CONF_LATITUDE: HOME[0],
    CONF_LONGITUDE: HOME[1],
    CONF_RADIUS: 3000,
    CONF_ENVIRONMENT: Environment.OPEN_BUILT,
    CONF_NETWORK: MANNHEIM.id,
}
MANNHEIM_STORAGE_KEY = STORAGE_KEY.format(network=MANNHEIM.id)
METRES_PER_DEGREE_LATITUDE = 111_320
LCZ_OPEN_BUILT = 6

TEMPERATURE_PARAMETERS = frozenset({Field.TEMPERATURE, Field.HUMIDITY})
WIND_PARAMETERS = frozenset({Field.WIND_SPEED, Field.WIND_GUST, Field.WIND_DIRECTION})

MEASURED_AT = datetime(2026, 10, 26, 12, 0, tzinfo=UTC)
MEASUREMENTS = [Measurement(MEASURED_AT, {Field.TEMPERATURE: 12.3})]

# Sensors in sensors.json; recommended for HOME: 2507LH096 alone, wind from 2507LW182.
NEAREST_SENSOR = "e7c188f7-6f3e-490d-8c67-a2e132870e17"  # 2507LH096, 444 m
NEAREST_WIND_SENSOR = "b825a7c5-4509-4a45-aced-51e94831aad3"  # 2507LW182, 444 m
SECOND_SENSOR = "1ec2c428-9677-425b-85bb-46fb6391aac7"  # 2507LH051, 575 m
CATALOG_SENSOR = "0004A30B01082C6E"  # 0101-046-21, 958 m
MEASUREMENT_AGE = timedelta(minutes=10)

# Dortmund city centre; dortmund.json was exported at DORTMUND_NOW.
DORTMUND_HOME = (51.5136, 7.4653)
DORTMUND_NOW = datetime(2026, 11, 21, 11, 20, tzinfo=UTC)
DORTMUND_NEAREST = "6da26775-2b8e-4396-ade6-282e659fdfcb"  # DOBHAP ATM41, 103 m

# Basel, Marktplatz; basel.json was exported at BASEL_NOW.
BASEL_HOME = (47.5584, 7.5886)
BASEL_NOW = datetime(2026, 11, 23, 16, 10, tzinfo=UTC)
BASEL_NEAREST = "0340AD71"  # Schulhaus Leonhard 2, 455 m

# St. Gallen, Marktplatz; st_gallen.json was exported at 2026-12-27 00:00 UTC.
ST_GALLEN_HOME = (47.4245, 9.3767)
ST_GALLEN_NOW = datetime(2026, 12, 27, 0, 1, tzinfo=UTC)
ST_GALLEN_NEAREST = "55a38172-8606-4095-ba5e-9357fd1891c1"  # Decentlab 2858, 57 m

# Zürich, Bürkliplatz; zurich.json was exported at 2026-11-22 23:44 UTC.
ZURICH_HOME = (47.3662, 8.5410)
ZURICH_NOW = datetime(2026, 11, 22, 23, 45, tzinfo=UTC)
ZURICH_NEAREST = "96"  # Bootsanleger Bürkliplatz, 93 m

# Karlsruhe, Marktplatz; karlsruhe.json was exported at 2026-12-18 18:45 UTC.
KARLSRUHE_HOME = (49.0093, 8.4037)
KARLSRUHE_NOW = datetime(2026, 12, 18, 18, 46, tzinfo=UTC)
KARLSRUHE_NEAREST = (
    "836952e2-1e16-4f5c-864f-471e0c6995f9"  # 173 - Schlossplatz 3, 316 m
)
KARLSRUHE_WIND = "936d857c-5c6f-4fdc-aed3-39bd48ab33ea"  # 108 - Durlacher Tor

# Dresden, Altmarkt; dresden.json was exported at 2026-11-26 22:30 UTC.
DRESDEN_HOME = (51.0505, 13.7383)
DRESDEN_NOW = datetime(2026, 11, 26, 22, 35, tzinfo=UTC)
DRESDEN_NEAREST = "492"  # Postplatz (DVB), 299 m

# Münster, Prinzipalmarkt; muenster.json was exported at 2026-12-01 18:16 UTC.
MUENSTER_HOME = (51.9625, 7.6256)
MUENSTER_NOW = datetime(2026, 12, 1, 18, 20, tzinfo=UTC)
MUENSTER_NEAREST = "50620"  # 1008 Pferdegasse, 140 m

# Stuttgart, Schlossplatz; stuttgart.json was exported at 2026-12-01 18:55 UTC.
STUTTGART_HOME = (48.7784, 9.1800)
STUTTGART_NOW = datetime(2026, 12, 1, 18, 55, tzinfo=UTC)
STUTTGART_NEAREST = "SZ"  # Schwabenzentrum, 600 m

# Madrid, Puerta del Sol; madrid.json was exported at 2026-12-01 19:16 CET.
MADRID_HOME = (40.4169, -3.7035)
MADRID_NOW = datetime(2026, 12, 1, 18, 20, tzinfo=UTC)
MADRID_NEAREST = "110"  # J.M.D.Centro, 634 m

# Vienna, Stephansplatz; vienna.json holds the values of 2026-12-18 18:40 UTC.
VIENNA_HOME = (48.2082, 16.3738)
VIENNA_NOW = datetime(2026, 12, 18, 18, 47, tzinfo=UTC)
VIENNA_NEAREST = "11034"  # Innere Stadt, 1.2 km

# Innsbruck, Goldenes Dachl; innsbruck.json holds the values of 2026-12-26 23:50 UTC.
INNSBRUCK_HOME = (47.2687, 11.3933)
INNSBRUCK_NOW = datetime(2026, 12, 26, 23, 54, tzinfo=UTC)

# Helsinki, Kamppi; helsinki.json was exported at 2026-12-01 18:15 UTC.
HELSINKI_HOME = (60.1690, 24.9320)
HELSINKI_NOW = datetime(2026, 12, 1, 18, 15, tzinfo=UTC)
HELSINKI_NEAREST = "1402089089"  # Kamppi (9119), 167 m

# Tampere, Keskustori; tampere.json was fetched at 2026-12-26 23:56 UTC.
TAMPERE_HOME = (61.4981, 23.7610)
TAMPERE_NOW = datetime(2026, 12, 26, 23, 56, tzinfo=UTC)
TAMPERE_NEAREST = "1402088968"  # Koskipuisto (83706), 263 m

# Bürstadt, Mainstraße; buerstadt_lampertheim.json was fetched at 2026-12-06 10:05 UTC.
BUERSTADT_HOME = (49.6425, 8.4560)
BUERSTADT_NOW = datetime(2026, 12, 6, 10, 5, tzinfo=UTC)
BUERSTADT_NEAREST = "Milesight-lub-em320-31"  # Gabionenwand bei Dreyß, 150 m

# Dortmund, east of the centre; opensensemap.json was fetched at 2026-12-18 18:40 UTC.
OPENSENSEMAP_HOME = (51.5136, 7.48)
OPENSENSEMAP_NOW = datetime(2026, 12, 18, 18, 41, tzinfo=UTC)
OPENSENSEMAP_NEAREST = "591216ec51d3460011ec8174"  # Wessel Garten, 4.7 km
OPENSENSEMAP_WARM = "5fc61bc54ad906001b14daeb"  # Feinstaub, 26.98 °C, 5.2 km


# Bonn, Münsterplatz area; bonn.csv was exported at BONN_NOW.
BONN_HOME = (50.735, 7.101)
BONN_NOW = datetime(2026, 12, 19, 14, 1, 24, tzinfo=UTC)
BONN_NEAREST = "BN-SHT35-017"  # 2.5 km


def sensors_payload() -> dict[str, Any]:
    """
    Return a real /sensors response of 2026-10-20.

    Trimmed to the 52 sensors within 3 km of HOME plus 2303LH085 (no position) and
    2306LH126 (swapped coordinates).
    """
    return json.loads((FIXTURES / "sensors.json").read_text("utf-8"))


def without_temperature(sensor_id: str) -> dict[str, Any]:
    """Return the /sensors response with a sensor that sends wind, no temperature."""
    payload = sensors_payload()
    names = {name for param_set in payload["paramSets"] for name in param_set}
    [sensor] = [s for s in payload["sensors"] if s["id"] == sensor_id]
    sensor["paramSet"] = len(payload["paramSets"])
    payload["paramSets"].append(sorted(names - {"temperature"}))
    return payload


def without_sensor(sensor_id: str) -> dict[str, Any]:
    """Return the /sensors response without a sensor."""
    payload = sensors_payload()
    payload["sensors"] = [s for s in payload["sensors"] if s["id"] != sensor_id]
    return payload


def with_replaced_sensor(
    old: str, new: str, *, north_m: float = 0.0, payload: dict[str, Any] | None = None
) -> dict[str, Any]:
    """
    Return the /sensors response with the hardware of a sensor replaced.

    The sensor `old` has the id `new` and stands `north_m` further north. Pass a
    `payload` to replace another sensor in it.
    """
    payload = payload or sensors_payload()
    [sensor] = [s for s in payload["sensors"] if s["id"] == old]
    sensor["id"] = new
    sensor["position"][1] += north_m / METRES_PER_DEGREE_LATITUDE
    return payload


def notifications(hass: HomeAssistant) -> list[str]:
    """Return the messages of the persistent notifications."""
    return [
        notification["message"]
        for notification in hass.data.get(persistent_notification.DOMAIN, {}).values()
    ]


def dortmund_records() -> list[dict[str, Any]]:
    """
    Return a real export of the Dortmund dataset of 2026-11-21 (station list query).

    Trimmed to the 8 sensors of the 6 stations within 1.1 km of DORTMUND_HOME; DOBDKP
    has a sensor that stopped in May next to its successor. Join data_precipitation
    from klimasensoren-historie by device_id and measured_at (2026-12-18).
    """
    return json.loads((FIXTURES / "dortmund.json").read_text("utf-8"))


def dortmund_locations() -> list[dict[str, Any]]:
    """
    Return an export of klimasensoren-standorte from 2026-12-18.

    Trimmed to the location fields of DOBDKP, DOBHAP, DOBHBF and DOTKLS.
    """
    return json.loads((FIXTURES / "dortmund_locations.json").read_text("utf-8"))


def basel_records() -> list[dict[str, Any]]:
    """
    Return a real export of dataset 100009 of Basel of 2026-11-23 (station list query).

    A time series: trimmed to the 6 newest records (about hourly, over 6 h) of each of
    the 6 sensors within 940 m of BASEL_HOME, in the order of the export.
    Join meta_rain_1h_val by name_original and dates_max_date (2026-12-18).
    """
    return json.loads((FIXTURES / "basel.json").read_text("utf-8"))


def st_gallen_records() -> list[dict[str, Any]]:
    """
    Return a real export of St. Gallen of 2026-12-27 (station list query).

    Trimmed to the 4 newest hours of 4 of 14 sensors (Decentlab 2856, 2857 and 2858,
    Sonnenhalde), in the order of the export.
    """
    return json.loads((FIXTURES / "st_gallen.json").read_text("utf-8"))


def bern_geojson() -> dict[str, Any]:
    """
    Return a real response of /api/v2/latest of Bern of 2026-12-18.

    Trimmed to one current and one outdated feature.
    """
    return json.loads((FIXTURES / "bern.json").read_text("utf-8"))


def bonn_csv() -> str:
    """
    Return the real 15 minute CSV export of Bonn of 2026-12-19.

    Trimmed to 2 of 45 stations, one SMC30 (with pressure) and one SHT35 (without).
    """
    return (FIXTURES / "bonn.csv").read_text("utf-8")


def zurich_geojson() -> dict[str, Any]:
    """
    Return the real latest.geojson of Zürich of 2026-11-22 (gzip decoded).

    Trimmed to the 7 of 107 stations within 1.4 km of the Bootsanleger Bürkliplatz;
    `feature_count` is adjusted.
    """
    return json.loads((FIXTURES / "zurich.json").read_text("utf-8"))


def karlsruhe_geojson() -> dict[str, Any]:
    """
    Return the real query response of layer 1 of Karlsruhe of 2026-12-18.

    The request of `providers/karlsruhe.py`, trimmed to 7 temperature stations
    within 1 km and 2 wind stations within 1.2 km of KARLSRUHE_HOME.
    """
    return json.loads((FIXTURES / "karlsruhe.json").read_text("utf-8"))


def stuttgart_geojson() -> dict[str, Any]:
    """
    Return the real query response of layer 0 of Stuttgart of 2026-12-01.

    The request of `providers/stuttgart.py` with all fields (`outFields=*`), untrimmed:
    the 6 stations of the layer. Vaihingen (VAI) sends only null values.
    """
    return json.loads((FIXTURES / "stuttgart.json").read_text("utf-8"))


def dresden_geojson() -> dict[str, Any]:
    """
    Return the real WFS response of the KLIPS layer of Dresden of 2026-11-26.

    The request of `providers/dresden.py` with the station list window (values after
    2026-11-25 23:30 CET), trimmed to the two newest hours of 9 of 168 stations: the 6
    within 600 m of DRESDEN_HOME (491 and 223 with `status: U`, 223 two hours behind),
    167 (silent since 06:00), 280 (humidity 0.0) and 550 (no geometry).
    """
    return json.loads((FIXTURES / "dresden.json").read_text("utf-8"))


def vienna_geojson() -> dict[str, Any]:
    """
    Return the real `tawes-v1-10min` current response of GeoSphere of 2026-12-18.

    The request of `providers/vienna.py`, trimmed to 2 of 7 stations: 11034 (Innere
    Stadt) and 11035 (Hohe Warte).
    """
    return json.loads((FIXTURES / "vienna.json").read_text("utf-8"))


def innsbruck_geojson() -> dict[str, Any]:
    """
    Return the real `tawes-v1-10min` current response of GeoSphere of 2026-12-26.

    The request of `providers/geosphere.py` for the 6 stations of Innsbruck, untrimmed.
    """
    return json.loads((FIXTURES / "innsbruck.json").read_text("utf-8"))


def muenster_geojson() -> dict[str, Any]:
    """
    Return the real WFS response of `wetterstationen_aktuell` of Münster of 2026-12-01.

    The request of `providers/muenster.py`, trimmed to 10 of 37 stations: the 8
    within 1 km of MUENSTER_HOME, 50639 (humidity 6553.5 with a failed flag) and
    61591 (FMO, no values); only the properties the provider reads, `numberMatched`
    adjusted.
    """
    return json.loads((FIXTURES / "muenster.json").read_text("utf-8"))


def madrid_live() -> dict[str, Any]:
    """
    Return the real live file of Madrid of 2026-12-01 19:16 CET.

    `meteo_tiemporeal.json?pageSize=5000`, trimmed to the 20 records of 8 of 25
    stations: the 4 within 2 km of MADRID_HOME with records (4, 8, 109, 110), 24 (all
    quantities), 104 (wind only), 112 (an hour behind) and 113 (silent since 11:00);
    `contentMD5` is dropped and the record counts are adjusted.
    """
    return json.loads((FIXTURES / "madrid.json").read_text("utf-8"))


def madrid_station_csv() -> str:
    """
    Return the real station CSV of Madrid of 2026-12-01 (dataset 300360).

    Trimmed to the stations of madrid.json plus 35 (Plaza del Carmen, 258 m from
    MADRID_HOME), which has no record in the live file; CRLF line ends as served.
    """
    return (FIXTURES / "madrid_stations.csv").read_bytes().decode("utf-8")


def helsinki_responses() -> dict[str, Any]:
    """
    Return the real station list and timeseries response of Helsinki of 2026-12-01.

    `markers`: city4-markers.json of the FMI map app, trimmed to the 7 entries within
    2.6 km of HELSINKI_HOME (Kaisaniemi of producer `opendata` with id 0, Töölönlahti
    and Hietaniemi silent). `timeseries`: the measurement request of
    `providers/fmi.py` (`precision=double`, 60 minutes, all 31 stations) trimmed to
    the rows of these stations from 17:40 on.
    """
    return json.loads((FIXTURES / "helsinki.json").read_text("utf-8"))


def tampere_responses() -> dict[str, Any]:
    """
    Return the real station list and timeseries response of Tampere of 2026-12-26.

    `markers`: city3-markers.json of the FMI map app, trimmed to the 5 entries of the
    producer within 1.1 km of TAMPERE_HOME (Keskustori, Kyttälä and Tullikamari
    silent) and the 3 of producer `opendata` with id 0. `timeseries`: the station list
    request of `providers/fmi.py` (180 minutes, all 23 stations) trimmed to the rows of
    these stations from 23:20 on.
    """
    return json.loads((FIXTURES / "tampere.json").read_text("utf-8"))


def buerstadt_lampertheim_dashboard() -> dict[str, Any]:
    """
    Return the real map dashboard of Bürstadt and Lampertheim of 2026-12-06 10:05 UTC.

    The request of `providers/buerstadt_lampertheim.py`, trimmed to the path of the
    entities and 12 of 302: of "Wetterstationen" the weather stations Marktplatz (no
    precipitation), Rathaus and lub2-weather-28 (named by its device id), all silent
    since the evening before, lub-weather-4 (silent for 4 days), the ice sensor Lidl
    Kreisel and wettermanufaktur-106790 (a third-party source); of "Klimastationen"
    the 4 within 400 m of BUERSTADT_HOME and lub-em320-7-2 (no position); of
    "Personenaufkommen" one entity of another type. Only the attributes the provider
    reads, plus precipitation and the pedestrian count.
    """
    return json.loads((FIXTURES / "buerstadt_lampertheim.json").read_text("utf-8"))


def opensensemap_boxes() -> list[dict[str, Any]]:
    """
    Return a real /boxes response of openSenseMap of 2026-12-18.

    The request of `providers/opensensemap.py` for the bbox `7.30,51.43,7.65,51.60`
    (`exposure=outdoor&full=true`), trimmed to 12 of 63 boxes. Inside the area of
    OPENSENSEMAP_HOME: 4 with values of the last minutes (OPENSENSEMAP_WARM reads
    16 K above the others), one silent since October (Pa labelled hPa), one without
    temperature and one that never sent a value (`lastMeasurement` null). Outside: 4
    with fresh values and an Ecowitt station, silent for 11 days, with sea level
    pressure, dew point and wind in km/h. `description`, `image` and `link` removed.
    """
    return json.loads((FIXTURES / "opensensemap.json").read_text("utf-8"))


def mock_opensensemap(
    aioclient_mock: AiohttpClientMocker, boxes: list[dict[str, Any]]
) -> None:
    """Answer every openSenseMap request with these boxes."""
    aioclient_mock.get(OPENSENSEMAP.endpoint, json=boxes)


def mannheim_provider(network: Network = MANNHEIM) -> MannheimProvider:
    """Return the Mannheim provider without reference data (API client per `api`)."""
    return MannheimProvider(network, MagicMock(), MagicMock())


def store_sensor_list(
    hass_storage: dict[str, Any], age: timedelta, *, new: str | None = None
) -> None:
    """
    Put a sensor list fetched `age` ago into the mocked storage.

    Without `new` the list has no history yet, as after an update. With `new` all
    other sensors are known, so `new` counts as added with the next refresh.
    """
    payload = sensors_payload()
    data: dict[str, Any] = {
        "fetched_at": (dt_util.utcnow() - age).isoformat(),
        "payload": payload,
        "fields": sorted(MANNHEIM.fields),
    }
    if new:
        data["first_seen"] = {
            sensor["id"]: None for sensor in payload["sensors"] if sensor["id"] != new
        }
    hass_storage[MANNHEIM_STORAGE_KEY] = {
        "version": STORAGE_VERSION,
        "minor_version": 1,
        "key": MANNHEIM_STORAGE_KEY,
        "data": data,
    }


def forget_hubs(hass: HomeAssistant) -> None:
    """Drop the hubs and their request windows from memory, as after a crash."""
    hass.data.pop(DATA_HUBS, None)
    hass.data.pop(DATA_REQUESTS, None)


async def restart(hass: HomeAssistant) -> None:
    """Write pending data like a normal stop and drop the hubs from memory."""
    hass.bus.async_fire(EVENT_HOMEASSISTANT_FINAL_WRITE)
    await hass.async_block_till_done()
    forget_hubs(hass)


def offset(distance_m: float, bearing_deg: float) -> tuple[float, float]:
    """Return the coordinate distance_m away from HOME (good enough for a few km)."""
    latitude, longitude = HOME
    bearing = math.radians(bearing_deg)
    metres_per_degree_longitude = METRES_PER_DEGREE_LATITUDE * math.cos(
        math.radians(latitude)
    )
    return (
        latitude + distance_m * math.cos(bearing) / METRES_PER_DEGREE_LATITUDE,
        longitude + distance_m * math.sin(bearing) / metres_per_degree_longitude,
    )


def make_station(  # noqa: PLR0913
    code: str,
    distance_m: float,
    *,
    bearing_deg: float = 0.0,
    lcz: int | None = LCZ_OPEN_BUILT,
    zone: MountZone | None = MountZone.STREET,
    height_above_ground: int | None = 0,
    temperature: bool = True,
    wind: bool = False,
    parameters: frozenset[str] = TEMPERATURE_PARAMETERS,
) -> Station:
    """
    Return a station distance_m away from HOME.

    Sensor ids are "<code>-t" (temperature) and "<code>-w" (wind).
    """
    latitude, longitude = offset(distance_m, bearing_deg)

    def sensor(suffix: str, parameters: frozenset[str]) -> ApiSensor:
        return ApiSensor(
            id=f"{code}-{suffix}",
            name=code,
            latitude=latitude,
            longitude=longitude,
            parameters=parameters,
        )

    return Station(
        code=code,
        latitude=latitude,
        longitude=longitude,
        temperature_sensor=sensor("t", parameters) if temperature else None,
        wind_sensor=sensor("w", WIND_PARAMETERS) if wind else None,
        district=None,
        lcz=lcz,
        lcz_source=LczSource.CATALOG if lcz else None,
        zone=zone,
        height_above_ground=height_above_ground,
        temperature_height=None,
    )


def add_location(
    hass: HomeAssistant,
    stations: int,
    interval: int,
    *,
    disabled_by: ConfigEntryDisabler | None = None,
    network: str = MANNHEIM.id,
) -> MockConfigEntry:
    """Add another configured location using stations + 1 wind sensor."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={CONF_NETWORK: network},
        options={
            CONF_TEMPERATURE_SENSORS: [f"other{i}-t" for i in range(stations)],
            CONF_WIND_SENSOR: "other-w",
            CONF_SCAN_INTERVAL: interval,
        },
        disabled_by=disabled_by,
    )
    entry.add_to_hass(hass)
    return entry


def add_home_entry(
    hass: HomeAssistant, *, network: str = MANNHEIM.id, **options: Any
) -> MockConfigEntry:
    """Add a location at HOME (catalogue station, 30 min, offset -1.3 K by default)."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Seckenheim",
        unique_id=HOME_UNIQUE_ID,
        data={**HOME_DATA, CONF_NETWORK: network},
        options={
            CONF_TEMPERATURE_SENSORS: [CATALOG_SENSOR],
            CONF_WIND_SENSOR: None,
            CONF_SCAN_INTERVAL: 30,
            CONF_DEW_POINT_OFFSET: -1.3,
            **options,
        },
    )
    entry.add_to_hass(hass)
    return entry


def location(latitude: float, longitude: float, radius: float = 3000) -> dict:
    """Return the input of the location step."""
    return {
        CONF_LOCATION: {
            CONF_LATITUDE: latitude,
            CONF_LONGITUDE: longitude,
            CONF_RADIUS: radius,
        }
    }


async def configure(
    hass: HomeAssistant, result: ConfigFlowResult, user_input: dict | None = None
) -> ConfigFlowResult:
    """Submit a step of a running config flow."""
    return await hass.config_entries.flow.async_configure(result["flow_id"], user_input)


def respond(
    values: Mapping[str, Mapping[str, float] | Exception],
) -> Callable[[str], Awaitable[list[Measurement]]]:
    """Return an API side effect: one recent measurement or an error per sensor."""

    async def measurements(sensor_id: str) -> list[Measurement]:
        value = values[sensor_id]
        if isinstance(value, Exception):
            raise value
        return [Measurement(dt_util.utcnow() - MEASUREMENT_AGE, value)]

    return measurements
