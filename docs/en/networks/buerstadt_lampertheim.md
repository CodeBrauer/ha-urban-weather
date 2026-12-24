# Smart City Bürstadt und Lampertheim

| | |
|---|---|
| Operator | Towns of Bürstadt and Lampertheim |
| Network | Sensors of the "Interkommunale Smart City Strategie", [dashboard](https://dashboard.smartes-buerstadt.de/buerstadt/dashboard_uebersicht) |
| Platform | Dashboard backend over a FIWARE NGSI-LD platform: the map dashboard as JSON |
| Endpoint | `https://dashboard-service.dashboard.smartes-buerstadt.de/dashboards/…` |
| Access | Public, no key; unofficial (undocumented interface, no licence stated) |
| Licence | Not stated |
| Attribution | Städte Bürstadt und Lampertheim (dashboard.smartes-buerstadt.de) |
| Map tiles | basemap.de |
| Network id | `buerstadt_lampertheim` |

## Coverage

About 145 stations across Bürstadt and Lampertheim with their districts (Bobstadt,
Riedrode, Hüttenfeld, Neuschloß, Hofheim, Rosengarten), on 2026-12-06:

| Group | Stations | Values | Reports |
|---|---|---|---|
| Climate sensors (Milesight EM320) | 82 | Temperature, humidity | Every 10 to 20 minutes |
| Road ice sensors | 18 | Temperature, humidity | Hourly |
| Weather stations (Milesight) | 44 | Temperature, humidity, wind | Silent at night in winter |

## Station map

<div class="station-map"></div>

## Data

- The map dashboard holds the newest NGSI-LD `WeatherObserved` entity of each sensor, on
  the map layers "Klimastationen" and "Wetterstationen". Each value has its own time
  (`observedAt`, UTC); the integration combines the values measured within 15 minutes of
  the temperature.
- Only the towns' own sensors (`IoT-Plan-*`) are used: the map also shows entities of other
  sources (`wettermanufaktur-*`).
- Each sensor is a station of its own; its code is the id without the prefix (for example
  `Milesight-lub-em320-31`). The weather stations of the second batch carry their device
  id as name.
- A station is listed while its temperature reported within the last 3 days; a sensor
  without a position is left out.
- No siting data: [recommendation by distance](../user/stations.md#networks-without-siting-data).

## Limits

No limits are documented. One response holds the whole map dashboard (about 760 KB, not
compressed), so the integration caps itself low: one refresh every 30 minutes.

| Measure | Value |
|---|---|
| Station list | Refreshed at most once a day and stored locally (same request as the values) |
| Measurement cache | 1 minute less than the shortest update interval of all locations, which share it |
| Requests sent | At most 2 per minute and 4 per hour |
| Requests planned | At most 2 per hour for all locations together |

One request returns all stations, so the number of stations costs nothing:
[how many stations fit](../user/api-limits.md#one-request-for-all-stations-all-other-networks).
Every location of this network gets the update interval of 30 minutes.

## Quirks

- The road ice sensors' temperature is the air temperature; their road surface temperature
  is not used.
- The weather stations fall silent in the evening in winter (presumably solar powered). A
  value counts for 90 minutes after it was measured, so wind is missing while they are
  silent.
- Precipitation of the weather stations is published, but not used: its unit and interval
  are not known. The dashboard labels it `ml/h`, and stations still report an amount hours
  after the rain has stopped.
- Smaller requests (a single map layer, the CSV export) do not carry the values, so every
  refresh loads the whole map dashboard.
