# GeoSphere Austria Innsbruck

| | |
|---|---|
| Operator | GeoSphere Austria |
| Network | TAWES, the automatic weather stations of the Austrian weather service |
| Platform | GeoSphere Data Hub (dataset `tawes-v1-10min`), [dataset page](https://data.hub.geosphere.at/de/dataset/tawes-v1-10min) |
| Endpoint | `https://dataset.api.hub.geosphere.at/v1/station/current/tawes-v1-10min` |
| Access | Public, no key |
| Licence | CC BY 4.0 |
| Attribution | GeoSphere Austria, CC BY 4.0 |
| Map tiles | OpenStreetMap |
| Network id | `innsbruck` |

## Coverage

6 stations: Universität, Flughafen, Hauptbahnhof, Olympisches Dorf, Alpenzoo and Hungerburg.
All measure air temperature and humidity, all but Alpenzoo and Hungerburg also wind.
Universität and Flughafen add air pressure and precipitation.

## Station map

<div class="station-map"></div>

## Data

- Values cover 10 minutes. A station can deliver later than the others, so a measurement
  counts for 60 minutes instead of the usual 40.
- The integration reads a fixed list of the stations within Innsbruck. Höttinger Alm and
  Rastlboden report no temperature; Patscherkofel and Rinn lie outside the city.
- No siting data: [recommendation by distance](../user/stations.md#networks-without-siting-data).

## Limits

GeoSphere [documents](https://dataset.api.hub.geosphere.at/v1/docs/user-guide/request-limit.html)
5 requests per second and 240 per hour, shared with [Wien](vienna.md). The integration stays
far below that:

| Measure | Value |
|---|---|
| Station list | Refreshed at most once a day and stored locally |
| Measurement cache | 1 minute less than the shortest update interval of all locations, which share it |
| Requests sent | At most 2 per 10 minutes and 8 per hour, plus the daily station list; the room above the plan is for restarts |
| Requests planned | At most 6 per hour for all locations together |

One request returns all stations, so the number of stations costs nothing:
[how many stations fit](../user/api-limits.md#one-request-for-all-stations-all-other-networks).

## Quirks

- Hungerburg lies at 920 m, about 340 m above the city centre. It is usually colder, during an
  inversion warmer. For a location in the valley, leave it out of a combination.
- The temperature matches the weather reports of Innsbruck airport: over one week in December
  2026 the five stations in the valley and at Alpenzoo differed by -0.1 to +0.5 °C on average,
  Hungerburg by -1.2 °C.
- Air pressure is measured at the station and not reduced to sea level. The stations lie at
  different altitudes, so their values differ.
- Precipitation is published as the amount of the last 10 minutes and shown as mm/h.
- A value a station has not delivered is left out of that update. A station that reports
  nothing stays in the station list for 3 days.
