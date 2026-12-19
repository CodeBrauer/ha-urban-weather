# Sensor City Karlsruhe

| | |
|---|---|
| Operator | Stadt Karlsruhe (Sensor City / CityCLIM) |
| Network | Sensor City, air temperature sensors |
| Platform | ArcGIS FeatureServer `Sensordaten_NodeRED`, [geoportal.karlsruhe.de](https://geoportal.karlsruhe.de/sensorcity/Dashboard/) |
| Endpoint | `https://geoportal.karlsruhe.de/ags04/rest/services/Hosted/Sensordaten_NodeRED/FeatureServer/1/query` |
| Access | Public, no key; unofficial (interface of the dashboard, tolerated by the city until an official interface is available) |
| Licence | dl-de/by-2-0 |
| Attribution | Datensatz „Klimasensoren“, Stadt Karlsruhe (https://geoportal.karlsruhe.de/sensorcity/Dashboard), dl-de/by-2-0 |
| Map tiles | basemap.de |
| Network id | `karlsruhe` |

## Coverage

About 90 stations across Karlsruhe. All of them measure temperature and humidity; the network
has no wind values. The layer also holds air pressure and irradiance, which the integration
does not read.

## Station map

<div class="station-map"></div>

## Data

- Layer 1 of the service holds the latest values of each sensor, one feature per sensor. The
  integration queries it for the air temperature sensors and receives them as GeoJSON.
- Each sensor is a station on its own; its `device_id` is the station code, the name is the
  label of the city (for example `173 - Schlossplatz 3 (Kreuzung Kronenstraße)`).
- Sensors report every few minutes. The time of a measurement is given in milliseconds since
  the epoch (UTC).
- No siting data: [recommendation by distance](../user/stations.md#networks-without-siting-data).

## Limits

No limits are documented; the city tolerates the interface at a moderate request rate,
without a guarantee of availability or a stable structure. The integration applies a cap of its own, below the caps of the
other networks that deliver all stations in one request.

| Measure | Value |
|---|---|
| Station list | Refreshed at most once a day and stored locally |
| Measurement cache | 9 minutes, shared between all locations |
| Requests sent | At most 2 per minute and 30 per hour |
| Requests planned | At most 24 per hour for all locations together |

One request returns all stations, so the number of stations costs nothing:
[how many stations fit](../user/api-limits.md#one-request-for-all-stations-all-other-networks).

## Quirks

- The layer also holds soil, water level and rain sensors; the query selects the air
  temperature sensors (`beschreibung = 'Temperatur-Sensor'`).
- Stations without a temperature value are left out.
- Most sensors are mounted 4.5 m above ground, not at the usual 2 m. The city does not
  calibrate them or check the raw values for plausibility.

The temperature sensors also measure pressure in Pa and global irradiance in W/m². The integration converts pressure to hPa. Select at least three stations for a daytime weather condition. [Stadt Karlsruhe](https://www.karlsruhe.de/fileadmin/user_upload/03_Umwelt_Klima/031_Klimaschutz_und_Klimawandel/Klimaanpassung/Klimasensoren_Hinweise_zur_Datennutzung.pdf)
