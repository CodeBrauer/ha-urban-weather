---
hide:
  - toc
---

# Comparison with other integrations

Urban Weather turns the stations around you into one set of values for your location. Most
other integrations for the same networks give you the individual stations, a forecast or air
quality. As of 31 December 2026, according to the documentation of each project.

| Integration | 🗺️ Area | 📡 Source | 🧮 Combines stations | 🌤️ Weather entity | 📅 Forecast | 🌫️ Air quality | ➕ Extras |
|---|---|---|---|---|---|---|---|
| **Urban Weather** | [17 city networks](../networks/index.md); openSenseMap and Netatmo Weathermap worldwide | Stations | ✅ Median | ✅ | ❌ | ✅ Particulate matter, openSenseMap only | Station recommendation, map |
| [Smart City Mannheim](https://github.com/smartmannheim/smartmannheim) | Mannheim | Stations | ❌ | ❌ | ❌ | ❌ | Pollen, DWD station |
| [Karlsruhe SensorCity](https://github.com/Chr1s70ph/home-assistant-karlsruhe-sensorcity) | Karlsruhe | Stations | ❌ | ❌ | ❌ | ❌ | Soil, water level |
| [Wiener Luft](https://github.com/alexostleitner/homeassistant-wiener-luft) | Wien | Stations | ❌ | ❌ | ❌ | ✅ PM, NO₂, NOₓ, O₃, SO₂, CO | – |
| [Austria Weather (GeoSphere)](https://github.com/slettmayer/ha-geosphere-next) | Austria | Grid, 1 km | ❌ | ✅ | ✅ Hourly, 60 h | ✅ Modelled, 3 km | Precipitation type, snow line |
| [GeoSphere Austria](https://www.home-assistant.io/integrations/zamg/) 🏠 | Austria | One station | ❌ | ✅ | 🔜 2027.2 | ❌ | – |
| [openSenseMap](https://www.home-assistant.io/integrations/opensensemap/) 🏠 | Worldwide | One box | ❌ | ❌ | ❌ | ✅ Particulate matter | – |
| [openSenseMap Advanced](https://github.com/nichu42/opensensemap-advanced) | Worldwide | One box, all sensors | ❌ | ❌ | ❌ | ✅ Particulate matter, index | Upload your own values |
| [Netatmo](https://www.home-assistant.io/integrations/netatmo/) 🏠 | Worldwide | Own devices, public stations | ✅ Average or maximum | ❌ | ❌ | CO₂ of your own station | Thermostats, cameras and more |
| [Netatmo Weather Station](https://github.com/somansch/netatmo_weather) | Worldwide | Own station, public stations | ✅ | ❌ | ❌ | CO₂ of your own station | History, dashboard card |

✅ yes · ❌ no · 🔜 announced for this Home Assistant version · 🏠 built into Home Assistant

## Which one fits

| You want | Use |
|---|---|
| One reliable outdoor temperature for your home, even if a station fails | Urban Weather |
| Locations in several cities with the same entities | Urban Weather |
| The values of one particular station, or all of its sensors | The integration of that network |
| A forecast | A weather service; in Austria, Austria Weather (GeoSphere) |
| Pollutants such as NO₂ or ozone in Wien | Wiener Luft |
| Your own Netatmo station, or your own values on openSenseMap | Netatmo or Netatmo Weather Station; openSenseMap Advanced |

The integrations can run side by side. In Mannheim they then share the
[request limit](api-limits.md) of your internet connection, so both update less often or miss
values.

## Project data

| Integration | 📦 Installation | 🏷️ Latest release | 🚀 Releases in 90 days | 🔨 Last commit | 📈 Commits in 90 days |
|---|---|---|---:|---|---:|
| **[Urban Weather](https://github.com/CodeBrauer/ha-urban-weather)** | HACS | v1.1.0, 8 days ago | 8 | today | 179 |
| [Smart City Mannheim](https://github.com/smartmannheim/smartmannheim) | HACS | v0.4.1, 10 days ago | 7 | 10 days ago | 18 |
| [Karlsruhe SensorCity](https://github.com/Chr1s70ph/home-assistant-karlsruhe-sensorcity) | HACS, custom repository | – | 0 | 3 months ago | 0 |
| [Wiener Luft](https://github.com/alexostleitner/homeassistant-wiener-luft) | HACS | v0.6.1, 5 days ago | 2 | 5 days ago | 11 |
| [Austria Weather (GeoSphere)](https://github.com/slettmayer/ha-geosphere-next) | HACS | v0.16.7, 2 days ago | 11 | 2 days ago | 24 |
| [openSenseMap Advanced](https://github.com/nichu42/opensensemap-advanced) | HACS | v1.1.0, 4 days ago | 7 | 4 days ago | 27 |
| [Netatmo Weather Station](https://github.com/somansch/netatmo_weather) | HACS | v1.0.4, 2 weeks ago | 5 | 10 days ago | 17 |

The integrations marked 🏠 come with Home Assistant and need no installation.

Pre-releases are not counted. Ages as of the update.

Updated: 2026-12-31
