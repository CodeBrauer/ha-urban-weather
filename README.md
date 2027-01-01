<img src="custom_components/urban_weather/brand/icon@2x.png" alt="" width="64" align="right">

# Urban Weather (Stadtklima) for Home Assistant

**English** · [Deutsch](README.de.md) · [Documentation](https://codebrauer.github.io/ha-urban-weather/)

[![HACS Default](https://img.shields.io/badge/HACS-Default-41BDF5.svg)](https://hacs.xyz)
[![Codacy coverage](https://app.codacy.com/project/badge/Coverage/07138bad942d41b39ab46b6f3760580e)](https://app.codacy.com/gh/CodeBrauer/ha-urban-weather/coverage)
[![Codacy Badge](https://app.codacy.com/project/badge/Grade/07138bad942d41b39ab46b6f3760580e)](https://app.codacy.com/gh/CodeBrauer/ha-urban-weather/dashboard?utm_source=gh&utm_medium=referral&utm_content=&utm_campaign=Badge_grade)

The weather at your location, measured by stations near you instead of taken from a weather
model: worldwide through the crowd networks openSenseMap and Netatmo Weathermap, and from dense
local networks in Germany, Switzerland, Austria, Finland and Spain.

[![Open in HACS](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=CodeBrauer&repository=ha-urban-weather&category=integration)

<p align="center"><img src="docs/screenshots/en/networks.svg" alt="Local networks in five countries and worldwide crowd networks" width="800"></p>

| Area | Networks (stations) |
|---|---|
| 🌍&nbsp;Worldwide | [openSenseMap](https://codebrauer.github.io/ha-urban-weather/networks/opensensemap/) (boxes of private persons, schools and projects; also as an addition to a local network), [Netatmo Weathermap](https://codebrauer.github.io/ha-urban-weather/networks/netatmo/) (private weather stations; needs your own free Netatmo account, private use only). Both are crowd-sourced and experimental. |
| 🇩🇪&nbsp;Germany | [Bonn](https://codebrauer.github.io/ha-urban-weather/networks/bonn/) (45), [Bürstadt/Lampertheim](https://codebrauer.github.io/ha-urban-weather/networks/buerstadt_lampertheim/) (145)\*, [Dortmund](https://codebrauer.github.io/ha-urban-weather/networks/dortmund/) (76), [Dresden](https://codebrauer.github.io/ha-urban-weather/networks/dresden/) (150), [Karlsruhe](https://codebrauer.github.io/ha-urban-weather/networks/karlsruhe/) (100)\*, [Mannheim](https://codebrauer.github.io/ha-urban-weather/networks/mannheim/) (400+), [Münster](https://codebrauer.github.io/ha-urban-weather/networks/muenster/) (35), [Stuttgart](https://codebrauer.github.io/ha-urban-weather/networks/stuttgart/) (6)\* |
| 🇨🇭&nbsp;Switzerland | [Basel](https://codebrauer.github.io/ha-urban-weather/networks/basel/) (70), [Bern](https://codebrauer.github.io/ha-urban-weather/networks/bern/) (40), [St. Gallen](https://codebrauer.github.io/ha-urban-weather/networks/st_gallen/) (14), [Zürich](https://codebrauer.github.io/ha-urban-weather/networks/zurich/) (100+) |
| 🇦🇹&nbsp;Austria | [Innsbruck](https://codebrauer.github.io/ha-urban-weather/networks/innsbruck/) (6), [Wien](https://codebrauer.github.io/ha-urban-weather/networks/vienna/) (7) |
| 🇫🇮&nbsp;Finland | [Helsinki](https://codebrauer.github.io/ha-urban-weather/networks/helsinki/) (13)\*, [Tampere](https://codebrauer.github.io/ha-urban-weather/networks/tampere/) (16)\* |
| 🇪🇸&nbsp;Spain | [Madrid](https://codebrauer.github.io/ha-urban-weather/networks/madrid/) (23) |

\* [Unofficial](https://codebrauer.github.io/ha-urban-weather/networks/#open-and-unofficial-networks): no documented interface or no stated licence, so it can stop working.

Depending on the stations you get temperature, humidity, dew point, absolute humidity, apparent
temperature, air pressure, global irradiance, wind, precipitation, illuminance and particulate
matter.

The integration picks the station that represents your place best. If the nearest one does
not fit (too far away, different surroundings, mounted on a roof), it combines several
stations around you instead.

> Unofficial project. Not affiliated with the operators of the networks or the cities.

<p align="center"><img src="docs/screenshots/en/04-map.jpg" alt="Interactive station map" width="800"></p>

## Why?

It started with a simple wish: a good outdoor temperature in Home Assistant that is
measured on site, not estimated from weather models by a global weather service. The usual
alternatives fall short:

- **Zigbee and Tuya climate sensors** are mostly a poor fit outdoors: no active
  ventilation, the mounting point or surface heats up, some sensors are imprecise, and the
  batteries need frequent changes.
- **A weather station of your own** is comparatively expensive and also has to work with
  your smart home.
- **Weather services** model a grid cell of several kilometres, not your street. City
  centres stay several degrees warmer than the outskirts, especially on calm, clear nights.

Measured by the networks this integration reads:

| City | When | Warm spot | Cool spot | Difference |
|---|---|---|---|---:|
| Mannheim | 27 Jun 2026, 4 am | 30.3 °C, centre | 24.3 °C, Gartenstadt | 6.0 °C |
| Zürich | 13 Aug 2025, 10 pm | 28.4 °C, Turbinenplatz | 19.6 °C, Affoltern | 8.8 °C |
| Dresden | 13 Aug 2025, 11 pm | 24.1 °C, Postplatz | 15.5 °C, Forstcamp Bühlau | 8.6 °C |
| Mannheim | 3 Feb 2025, 7 am | −0.3 °C, centre | −5.6 °C, Gartenstadt | 5.3 °C |

More and more cities run their own urban climate networks. This integration makes them
usable in Home Assistant.

## Features

- **Location on a map**, pre-filled with your Home Assistant home location.
- **Station recommendation** based on distance, surroundings (Local Climate Zones) and
  mounting height; accept it with one click or choose yourself.
- **Interactive station map**: zoom, click stations, pick a wind station. The map only allows
  as many stations as fit the API budget and shows the resulting update interval live.
- **One station or a combination**: the median of several stations, outliers removed;
  humidity is derived from the median dew point. A location of a city network can add
  openSenseMap boxes nearby; the network's stations serve as their reference.
- **Sensors**: temperature, humidity, dew point, absolute humidity, apparent temperature,
  air pressure, global irradiance, wind speed, gust and direction, illuminance and PM1, PM2.5 and PM10 (openSenseMap), depending on the
  selected stations. Diagnostic sensors show stations used, temperature spread, last
  measurement and the temperature of each station. Disabled by default: minimum and maximum
  temperature of the last 10-minute interval and the gust direction.
- **Precipitation intensity** from Basel, Dortmund, Innsbruck, Madrid, Stuttgart and Wien when the selected stations measure it.
- **Weather entity** with all current values. The condition (sunny / partly cloudy /
  cloudy) is estimated from irradiance during the day when at least 3 stations deliver it.
  Measured precipitation above 0 °C shows rainy, also at night; otherwise the condition is
  unknown at night.
- **Respects the API limits by default** (shared request budget and cache across all locations).
- **Several locations** (home, work, ...), each as its own device.
- **Repairs** when a selected station stops delivering data or disappears, with a
  replacement you can apply directly, and **suggestions** when new stations are added
  nearby.
- **Reconfigure** to move a location, **options** to change stations, update interval,
  dew point correction and whether the station sensors show on the Home Assistant map.
- **Action** `urban_weather.get_stations` returns a location's stations with their values for
  scripts, templates and dashboard cards.
- **Diagnostics** download (coordinates redacted).
- English and German.

## Use cases

- **Heating and heat pumps**: an outdoor sensor for the heating curve.
- **Frost warning for plants** from temperature and dew point.
- **Ventilating** when the outdoor air holds less water (dew point), **cooling at
  night** instead of air conditioning.
- **Awning and blinds** by irradiance and gusts, **heat warnings** on tropical nights.

Example automations: [Use cases](https://codebrauer.github.io/ha-urban-weather/user/use-cases/).

## Related integrations

Other integrations read some of the same networks, mostly as single stations:

- Mannheim: [Smart City Mannheim](https://github.com/smartmannheim/smartmannheim) (shares the
  request limit with this integration)
- Karlsruhe: [Karlsruhe SensorCity](https://github.com/Chr1s70ph/home-assistant-karlsruhe-sensorcity)
- Austria: [Austria Weather (GeoSphere)](https://github.com/slettmayer/ha-geosphere-next) with a
  forecast, [Wiener Luft](https://github.com/alexostleitner/homeassistant-wiener-luft) with air quality
- openSenseMap: [openSenseMap Advanced](https://github.com/nichu42/opensensemap-advanced)
- Netatmo: [Netatmo Weather Station](https://github.com/somansch/netatmo_weather)

Differences and when to use which: [Comparison with other integrations](https://codebrauer.github.io/ha-urban-weather/user/comparison/).

## Installation

### HACS

[![Open in HACS](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=CodeBrauer&repository=ha-urban-weather&category=integration)

Or search for *Urban Weather (Stadtklima)* in HACS (called *Marketplace* from Home
Assistant 2026.11 on), install it and restart Home Assistant.

Upgrading from *Klimamessnetz Mannheim* 0.2.x: updating in HACS does not work, see
[Upgrade from 0.2.x](https://codebrauer.github.io/ha-urban-weather/user/upgrade/).

### Manual

Copy `custom_components/urban_weather` into your `config/custom_components/` folder and
restart Home Assistant.

## Setup

*Settings → Devices & services → Add integration → Urban Weather (Stadtklima)*

1. **Location**: move the pin, the circle is the search radius.
2. **Surroundings**: how the area around the location is built up. Pre-selected from the
   Local Climate Zone map.
3. **Stations**: the recommendation is shown with its reason. Accept it, choose on the
   interactive map (opens in a new window; after saving, setup continues automatically) or
   choose from a list.

| Location | Stations | Device with sensors | Dashboard |
|---|---|---|---|
| ![Choose the location](docs/screenshots/en/01-location.jpg) | ![Recommendation and ways to choose](docs/screenshots/en/03-menu.png) | ![Device with all sensors](docs/screenshots/en/06-device.png) | ![Values on a dashboard](docs/screenshots/en/07-dashboard.png) |

Later you change stations, update interval and dew point correction under *Configure*. The
interactive map is available via *Reconfigure* (Home Assistant does not reliably show
external windows in options dialogs). Under *Configure* you can also
[show the station sensors on the Home Assistant map](https://codebrauer.github.io/ha-urban-weather/user/entities/#station-sensors)
(off by default).

### How the recommendation works

- Stations on roofs or high points are not recommended for temperature.
- If the nearest street-level station is at most 1 km away and has the same surroundings,
  it is used on its own.
- Otherwise up to 4 stations within the search radius are combined, stations with the same
  surroundings first.

Surroundings are grouped from Local Climate Zones: densely built (LCZ 1–3), open built-up
(4–6, 9), industrial (7, 8, 10) and green/open (11–17). The zone of a station comes from the
city's metadata catalogue where available, otherwise from the global LCZ map.

When new stations are added that are part of the recommendation for a configured location,
a repair issue suggests them for 30 days. The selection only changes if you apply it:
other stations change the values (jumps in long-term statistics) and the API budget. If you
keep your stations, it only comes back for a different suggestion. The crowd-sourced networks
make no such suggestions, as their stations often fall silent and come back.

## API limits

The APIs are public and need no key. Each network has its own limits.

- station lists are refreshed daily and stored on disk. A city network keeps its last
  usable list when a refresh returns no stations, and retries within its request limits,
- measurements are cached and shared between locations,
- every network has a planned request budget for all its locations together, and the update
  interval follows from it (default 15 minutes),
- during a rate limit or an outage the last values stay until the newest measurement used
  is at least 60 minutes old (longer for long update intervals or hourly networks), then
  the entities become unavailable. A timestamp too far in the future is ignored.

Other scripts or devices on the same internet connection share the
[API limits](https://codebrauer.github.io/ha-urban-weather/user/api-limits/).
In [Mannheim](https://codebrauer.github.io/ha-urban-weather/networks/mannheim/#limits),
you can lift the integration's hourly limit for all Mannheim locations under *Configure*.
The API still enforces its own limits.

## When data stops

- If a station in the location's network delivers no data for 24 hours (48 hours in a
  crowd-sourced network) or the API no longer knows it, a repair issue appears. *Fix* lets you apply the recommendation or choose from a
  list. For an added openSenseMap box, the offline repair removes only that box. If only the
  hardware of a station was replaced, the location switches to the new sensor by itself.
- During an API outage the last values stay (see above), then the entities become
  unavailable. There is no repair issue for this, because there is nothing you can fix.

An automation can notify you of an outage:

```yaml
alias: "Urban Weather: no temperature"
triggers:
  - trigger: state
    entity_id: sensor.home_temperature
    to: unavailable
    for:
      minutes: 30
actions:
  - action: notify.mobile_app_my_phone
    data:
      message: No outdoor temperature for 30 minutes.
```

## Data sources and licences

| Data | Source | Licence |
|---|---|---|
| Measurements, station list (Mannheim) | [Smart City Mannheim Klima API](https://opendata.smartmannheim.de/dataset/klimadaten-echtzeit-api) | dl-de/by-2-0 |
| Measurements, station list (Dortmund) | [Stadt Dortmund, Klimasensoren - Aktuelle Messung](https://open-data.dortmund.de/explore/dataset/klimasensoren-aktuelle-messungen/), network of the project Data2Resilience | dl-de/zero-2-0 |
| Station addresses and sensor heights (Dortmund) | [Stadt Dortmund, Klimasensoren - Standorte](https://open-data.dortmund.de/explore/dataset/klimasensoren-standorte/) | dl-de/zero-2-0 |
| Measurements, station list (Basel) | [Kanton Basel-Stadt, Smart Climate Luftklima](https://data.bs.ch/explore/dataset/100009/) | CC BY 4.0 |
| Measurements, station list (St. Gallen) | [St.Galler Stadtwerke (sgsw), Luftwerte in der Stadt St.Gallen](https://daten.stadt.sg.ch/explore/dataset/luftwerte-stadt-stgallen/) | CC BY 4.0 |
| Measurements, station list (Bern) | [Meteotest / Universität Bern](https://smart-urban-heat-map.ch/api/v2/latest) | CC BY 4.0 |
| Measurements, station list (Bonn) | [Datengrundlage: Bundesstadt Bonn, www.bonn.de](https://storage.udp.bonn.de/public/klimasensoren/downloads/klimasensoren-15min.csv) | dl-de/by-2-0 |
| Measurements, station list (Wien, Innsbruck) | [GeoSphere Austria](https://data.hub.geosphere.at/de/dataset/tawes-v1-10min) | CC BY 4.0 |
| Measurements, station list (Zürich) | [Stadt Zürich, Stadtklima Zürich](https://stadtklima-zuerich.ch/), Umwelt- und Gesundheitsschutz (UGZ) | CC0 |
| Measurements, station list (Karlsruhe) | [Stadt Karlsruhe, Datensatz „Klimasensoren“](https://geoportal.karlsruhe.de/sensorcity/Dashboard/) | dl-de/by-2-0 |
| Measurements, station list (Dresden) | [Landeshauptstadt Dresden, KLIPS temperature sensors](https://stadtplan.dresden.de/?TH=UW_KLIPS_TEMPERATUR_MESS), Umweltamt | dl-de/by-2-0 |
| Measurements, station list (Münster) | [Stadt Münster, Stadt Temperatur](https://www.stadt-muenster.de/smartcity/projekte/stadt-temperatur) | dl-de/by-2-0 |
| Measurements, station list (Stuttgart) | [Landeshauptstadt Stuttgart, Stadtklima](https://www.stadtklima-stuttgart.de/index.php?klima_messdaten_station_afu), Amt für Umweltschutz | Not stated |
| Measurements, station list (Bürstadt and Lampertheim) | [Städte Bürstadt und Lampertheim, Smart City dashboard](https://dashboard.smartes-buerstadt.de/buerstadt/dashboard_uebersicht) | Not stated |
| Measurements, station list (Madrid) | [Ayuntamiento de Madrid, Meteorología. Datos en tiempo real](https://datos.madrid.es/dataset/300392-0-meteorologia-tiempo-real) and [Estaciones de control](https://datos.madrid.es/dataset/300360-0-meteorologicos-estaciones) | CC BY 4.0 |
| Measurements, station list (Helsinki, Tampere) | [Finnish Meteorological Institute, city weather monitoring](https://climateguide.fi/articles/city-weather-monitoring), FMI open data | CC BY 4.0 |
| Measurements, station list (openSenseMap) | [openSenseMap](https://opensensemap.org), openSenseLab gGmbH | PDDL 1.0 |
| Measurements, station list (Netatmo Weathermap) | [Netatmo Weathermap](https://weathermap.netatmo.com/), read with your own account | [Netatmo's API terms](https://dev.netatmo.com/legal): private, non-commercial use |
| Station siting metadata (Mannheim) | [Metadatenkatalog Stadtklimamessnetze Mannheim](https://opendata.smartmannheim.de/dataset/metadaten-stadtklimamessnetze-mannheim) | dl-de/by-2-0 |
| Local Climate Zones | Demuzere et al. (2022), [Global map of LCZ](https://doi.org/10.5281/zenodo.6364594) | CC BY 4.0 |
| District names | © OpenStreetMap contributors via Nominatim | ODbL 1.0 |
| Map tiles of the station map (Germany) | [basemap.de](https://basemap.de/) / BKG | CC BY 4.0 |
| Map tiles of the station map (Switzerland) | [osm.ch](https://osm.ch/), © OpenStreetMap contributors | ODbL 1.0 |
| Map tiles of the station map (other countries) | [OpenStreetMap](https://www.openstreetmap.org/copyright), © OpenStreetMap contributors | ODbL 1.0 |
| Map library (bundled) | [Leaflet 1.9.4](https://leafletjs.com/) | BSD-2-Clause |
| Icons of the station map (bundled) | [Material Design Icons](https://pictogrammers.com/library/mdi/) | Apache 2.0 |

The static reference files in `custom_components/urban_weather/providers/mannheim/data/`
are generated by `scripts/build_reference_data.py` (source and date in each file's `source`
header).

## Development

Contributions are welcome: see [CONTRIBUTING](.github/CONTRIBUTING.md), the
[Code of Conduct](.github/CODE_OF_CONDUCT.md), the [security policy](.github/SECURITY.md)
and the [accessibility statement](.github/ACCESSIBILITY.md).

```bash
scripts/setup      # creates .venv with Home Assistant (uv)
scripts/develop    # starts Home Assistant on http://localhost:8123 with this integration
scripts/lint       # ruff format + check, mypy
scripts/test       # pytest (arguments are passed on, e.g. -k recommend)
```

On macOS some Home Assistant core dependencies (`pymicro-vad`, `pyspeex-noise`) have no
wheels for Python 3.14 and fail to compile. Build them once with the SDK path:

```bash
SDK=$(xcrun --show-sdk-path) SDKROOT="$SDK" CXXFLAGS="-isysroot $SDK -I$SDK/usr/include/c++/v1" uv pip install --python .venv/bin/python pymicro-vad pyspeex-noise
```

Regenerate the reference data (rarely needed, e.g. after a new metadata catalogue):

```bash
uv run --no-project --with openpyxl --with rasterio python scripts/build_reference_data.py
```

## Support

If you like the integration, you can buy me a beer:

[![Buy me a beer](https://img.buymeacoffee.com/button-api/?text=Buy%20me%20a%20beer&emoji=%F0%9F%8D%BA&slug=codebrauer&button_colour=ffe500&font_colour=000000&font_family=Poppins&outline_colour=000000&coffee_colour=FFDD00)](https://buymeacoffee.com/codebrauer)

## License

MIT, see [LICENSE](LICENSE).
