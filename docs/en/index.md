# Urban Weather (Stadtklima)

Home Assistant integration for dense urban climate networks, starting with
[Mannheim, Dortmund, Basel, St. Gallen, Bern, Bonn, Wien, Innsbruck, Zürich, Karlsruhe, Dresden, Münster, Stuttgart, Bürstadt/Lampertheim, Madrid, Helsinki and Tampere](networks/index.md),
and the crowd-sourced [openSenseMap](networks/opensensemap.md) and
[Netatmo Weathermap](networks/netatmo.md). It provides climate values for a location of
your choice: temperature, humidity, dew point, absolute humidity, apparent temperature, air
pressure, global irradiance, wind, precipitation, illuminance and particulate matter,
depending on the stations.

The integration picks the station that represents your place best. If the nearest one does
not fit (too far away, different surroundings, mounted on a roof), it combines several
stations around you instead.

[![Open in HACS](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=CodeBrauer&repository=ha-urban-weather&category=integration)

![Interactive station map](screenshots/04-map.jpg)

!!! note "Unofficial project"
    Not affiliated with the operators of the networks or the cities.

## Why this integration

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

## Supported networks

### Worldwide networks

Crowd-sourced stations, not tied to a city.

| Network | Stations | Values | Siting data |
|---|---|---|---|
| [openSenseMap](networks/opensensemap.md) (crowd-sourced) | Varies, worldwide | Temperature, humidity, air pressure, illuminance and PM1, PM2.5 and PM10, depending on the box | None |
| [Netatmo Weathermap](networks/netatmo.md) (crowd-sourced, needs your own account) | Varies, worldwide | Temperature and humidity | None |

### City networks

Station counts as of 22 December 2026, as on the [station map](networks/map.md); they vary from day to
day.

| Network | Stations | Values | Siting data |
|---|---|---|---|
| [Smart City Mannheim](networks/mannheim.md) | 425 | Temperature, humidity, air pressure and global irradiance; wind on some masts | Surroundings, roof and high point |
| [Klimamessnetz Dortmund](networks/dortmund.md) | 76 | Temperature and humidity; some stations also measure air pressure, global irradiance, wind or precipitation | Sensor installation height |
| [Smart Climate Luftklima Basel](networks/basel.md) | 68 | Temperature and precipitation | None |
| [Luftwerte St. Gallen](networks/st_gallen.md) | 14 | Temperature (hourly) | None |
| [Smart Urban Heat Map Bern](networks/bern.md) | 38 | Temperature and humidity | None |
| [Klimamessnetz Bonn](networks/bonn.md) | 46 | Temperature, humidity and pressure at equipped stations | None |
| [GeoSphere Austria Wien](networks/vienna.md) | 7 | Temperature, humidity, wind, pressure and precipitation | None |
| [GeoSphere Austria Innsbruck](networks/innsbruck.md) | 6 | Temperature and humidity; 4 also wind, 2 pressure and precipitation | None |
| [Stadtklimamessnetz Zürich](networks/zurich.md) | 108 | Temperature and humidity | None |
| [Sensor City Karlsruhe](networks/karlsruhe.md) | 105 | Temperature, humidity, pressure, irradiance, wind | None (temperature typically at 4.5 m, wind at 5 m) |
| [KLIPS Dresden](networks/dresden.md) | 149 | Temperature and humidity (hourly) | None (mostly lamp posts above 3 m) |
| [Stadt Temperatur Münster](networks/muenster.md) | 35 | Temperature and humidity | None |
| [Stadtklima Stuttgart](networks/stuttgart.md) | 5 | Temperature, humidity, dew point, air pressure; wind and precipitation on 3 stations each | None |
| [Smart City Bürstadt und Lampertheim](networks/buerstadt_lampertheim.md) | 143 | Temperature and humidity; 44 also wind | None |
| [Estaciones meteorológicas de Madrid](networks/madrid.md) | 24 | Temperature and humidity (hourly); 10 also wind, 10 precipitation, 8 global irradiance | None |
| [FMI City Weather Helsinki](networks/helsinki.md) | 12 | Temperature | None (3 m high) |
| [FMI City Weather Tampere](networks/tampere.md) | 16 | Temperature | None |

Without siting data, stations are [recommended by distance](user/stations.md#networks-without-siting-data).
A location uses the network with a station nearby. Details: [Supported networks](networks/index.md),
licences: [Data sources](data-sources.md).

## Features

- **Location on a map**, pre-filled with your Home Assistant home location.
- **Station recommendation** based on distance, surroundings (Local Climate Zones) and
  mounting height; accept it with one click or choose yourself.
- **Interactive station map** that only allows as many stations as fit the API budget and
  shows the resulting update interval live.
- **One station or a combination**: the median of several stations, outliers removed.
- **Sensors and a weather entity** with all current values, plus diagnostic sensors.
- **Respects the API limits** with a shared request budget and cache for all locations.
- **Several locations** (home, work, ...), each as its own device.
- **Repairs** when a selected station stops delivering data or disappears, and
  **suggestions** when new stations are added nearby.
- English and German.

## How it works

```mermaid
flowchart LR
    API[(API of the network)]
    Hub[Hub<br>request budget, cache,<br>station list]
    C1[Location 1<br>stations + combination]
    C2[Location 2<br>stations + combination]
    E1[Sensors and<br>weather entity]
    E2[Sensors and<br>weather entity]
    API -->|station list, daily| Hub
    API -->|measurements| Hub
    Hub --> C1 --> E1
    Hub --> C2 --> E2
```

All locations of a network share one hub: a station used by two locations is fetched once,
and all requests together stay within the API limit. Each location combines the latest values
of its stations into one set of entities.

## Where to go next

| I want to | Page |
|---|---|
| Install the integration | [Installation](user/installation.md) |
| Add a location and choose stations | [Setup](user/setup.md) |
| Know what each entity means | [Entities](user/entities.md) |
| Get ideas for automations | [Use cases](user/use-cases.md) |
| Understand which stations are recommended | [Station recommendation](user/stations.md) |
| Learn about a network, its coverage and quirks | [Supported networks](networks/index.md) |
| Know how many stations fit and why | [API limits](user/api-limits.md) |
| Fix missing values or a repair issue | [Repairs and troubleshooting](user/troubleshooting.md) |
| Work on the code | [Architecture](developer/architecture.md) |
