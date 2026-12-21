# Sensor City Karlsruhe

| | |
|---|---|
| Operator | Stadt Karlsruhe (Sensor City / CityCLIM) |
| Network | Sensor City, air temperature and wind sensors |
| Platform | ArcGIS FeatureServer `Sensordaten_NodeRED`, [geoportal.karlsruhe.de](https://geoportal.karlsruhe.de/sensorcity/Dashboard/) |
| Endpoint | `https://geoportal.karlsruhe.de/ags04/rest/services/Hosted/Sensordaten_NodeRED/FeatureServer/1/query` |
| Access | Public, no key; unofficial (interface of the dashboard, tolerated by the city until an official interface is available) |
| Licence | dl-de/by-2-0 |
| Attribution | Datensatz „Klimasensoren“, Stadt Karlsruhe (https://geoportal.karlsruhe.de/sensorcity/Dashboard), dl-de/by-2-0 |
| Map tiles | basemap.de |
| Network id | `karlsruhe` |

## Coverage

About 100 stations across Karlsruhe measure temperature, humidity, air pressure and global
irradiance. Separate stations measure wind speed, gusts and direction. Select at least three
temperature stations to estimate the daytime weather condition from their irradiance.

## Station map

<div class="station-map"></div>

## Data

- Layer 1 holds the latest temperature and wind observations as GeoJSON, one feature per
  sensor. The integration converts pressure from Pa to hPa and wind speeds from km/h to m/s.
  The city documents global irradiance in W/m². [Data use notes (German)](https://www.karlsruhe.de/fileadmin/user_upload/03_Umwelt_Klima/031_Klimaschutz_und_Klimawandel/Klimaanpassung/Klimasensoren_Hinweise_zur_Datennutzung.pdf)
- Each sensor is a station on its own; its `device_id` is the station code, the name is the
  label of the city (for example `173 - Schlossplatz 3 (Kreuzung Kronenstraße)`).
- Sensors typically report every ten minutes. The time of a measurement is given in milliseconds since
  the epoch (UTC).
- No siting data: [recommendation by distance](../user/stations.md#networks-without-siting-data).

## Limits

No limits are documented; the city tolerates the interface at a moderate request rate,
without a guarantee of availability or a stable structure. The integration applies a cap of its own, below the caps of the
other networks that deliver all stations in one request.

| Measure | Value |
|---|---|
| Station list | Refreshed at most once a day and stored locally |
| Measurement cache | 1 minute less than the shortest update interval of all locations, which share it |
| Requests sent | At most 2 per minute and 30 per hour |
| Requests planned | At most 24 per hour for all locations together |

One request returns all stations, so the number of stations costs nothing:
[how many stations fit](../user/api-limits.md#one-request-for-all-stations-all-other-networks).

## Quirks

- The layer also holds soil, water level and rain sensors. The query selects `Temperatur-Sensor`
  and `Wind-Sensor`.
- Temperature sensors are usually mounted 4.5 m above ground and wind sensors at 5 m.
  Buildings and other nearby obstacles can affect wind speed and direction. The city does
  not calibrate the sensors or check the raw values for plausibility.
