# Urban Weather (Stadtklima)

Home Assistant integration for dense urban climate networks, starting with
[Mannheim, Dortmund, Basel, Zürich, Karlsruhe, Dresden, Münster, Stuttgart, Madrid and Helsinki](networks/index.md),
and the crowd-sourced [openSenseMap](networks/opensensemap.md). It provides climate values for a location of
your choice: temperature, humidity, dew point, absolute humidity, apparent temperature, air
pressure, global irradiance and wind.

The integration picks the station that represents your place best. If the nearest one does
not fit (too far away, different surroundings, mounted on a roof), it combines several
stations around you instead.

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

More and more cities run their own urban climate networks. This integration makes them
usable in Home Assistant.

## Supported networks

| Network | Stations | Values | Siting data |
|---|---|---|---|
| [Smart City Mannheim](networks/mannheim.md) | 400+ | All values; wind on some masts | Surroundings, roof and high point |
| [Klimamessnetz Dortmund](networks/dortmund.md) | 76 | Temperature and humidity; about a third also air pressure, global irradiance and wind | None: [recommendation by distance](user/stations.md#networks-without-siting-data) |
| [Smart Climate Luftklima Basel](networks/basel.md) | about 70 | Temperature | None: [recommendation by distance](user/stations.md#networks-without-siting-data) |
| [Stadtklimamessnetz Zürich](networks/zurich.md) | 100+ | Temperature and humidity | None: [recommendation by distance](user/stations.md#networks-without-siting-data) |
| [Sensor City Karlsruhe](networks/karlsruhe.md) | 90+ | Temperature and humidity | None per station (height for all: mostly 4.5 m): [recommendation by distance](user/stations.md#networks-without-siting-data) |
| [KLIPS Dresden](networks/dresden.md) | about 120 | Temperature and humidity (hourly) | None per station (height for all: mostly lamp posts above 3 m): [recommendation by distance](user/stations.md#networks-without-siting-data) |
| [Stadt Temperatur Münster](networks/muenster.md) | about 35 | Temperature and humidity | None: [recommendation by distance](user/stations.md#networks-without-siting-data) |
| [Stadtklima Stuttgart](networks/stuttgart.md) | 6 | Temperature, humidity, dew point, air pressure; wind on 3 stations | None: [recommendation by distance](user/stations.md#networks-without-siting-data) |
| [Estaciones meteorológicas de Madrid](networks/madrid.md) | 23 | Temperature and humidity (hourly); 10 also wind, 8 global irradiance | None: [recommendation by distance](user/stations.md#networks-without-siting-data) |
| [FMI City Weather Helsinki](networks/helsinki.md) | 31 (13 sending) | Temperature | None per station (height for all: 3 m): [recommendation by distance](user/stations.md#networks-without-siting-data) |
| [openSenseMap](networks/opensensemap.md) (crowd-sourced) | Varies, worldwide | Temperature, humidity, air pressure (what each box measures) | None: [recommendation by distance](user/stations.md#networks-without-siting-data) |

When you add a location, the integration uses the network with a station nearby. Details per
network: [Supported networks](networks/index.md). Data sources and licences:
[Data sources](data-sources.md).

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

All locations of a network share one hub that talks to its API, so a station used by two
locations is fetched once and the requests of all locations together stay within the API
limit. Each
location polls its stations and combines their latest values into one set of entities.

## Where to go next

| I want to | Page |
|---|---|
| Install the integration | [Installation](user/installation.md) |
| Add a location and choose stations | [Setup](user/setup.md) |
| Know what each entity means | [Entities](user/entities.md) |
| Understand which stations are recommended | [Station recommendation](user/stations.md) |
| Learn about a network, its coverage and quirks | [Supported networks](networks/index.md) |
| Know how many stations fit and why | [API limits](user/api-limits.md) |
| Fix missing values or a repair issue | [Repairs and troubleshooting](user/troubleshooting.md) |
| Work on the code | [Architecture](developer/architecture.md) |
