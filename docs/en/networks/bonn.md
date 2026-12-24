# Klimamessnetz Bonn

| | |
|---|---|
| Operator | Bundesstadt Bonn |
| Network | Klimamessnetz Bonn |
| Platform | CSV file of the Bonn Urban Data Platform |
| Endpoint | `https://storage.udp.bonn.de/public/klimasensoren/downloads/klimasensoren-15min.csv` |
| Access | Public, no key |
| Licence | dl-de/by-2-0 |
| Attribution | Datengrundlage: Bundesstadt Bonn, www.bonn.de |
| Map tiles | basemap.de |
| Network id | `bonn` |

## Coverage

45 stations in Bonn, of the sensor types SMC30 and SHT35. All of them measure temperature
and humidity; SHT35 stations have no air pressure.

## Station map

<div class="station-map"></div>

## Data

- The export holds one row per station with its newest values, position and time.
- A measurement counts for 60 minutes instead of the usual 40.
- The station id and name are the sensor name of the export, one sensor per station.
- No siting data: [recommendation by distance](../user/stations.md#networks-without-siting-data).

## Limits

No limits are documented.

| Measure | Value |
|---|---|
| Station list | Refreshed at most once a day and stored locally |
| Measurement cache | 1 minute less than the shortest update interval of all locations, which share it |
| Requests sent | At most 2 per 15 minutes and 6 per hour; the room above the plan is for restarts |
| Requests planned | At most 4 per hour for all locations together |

One request returns all stations, so the number of stations costs nothing:
[how many stations fit](../user/api-limits.md#one-request-for-all-stations-all-other-networks).

## Quirks

- The export can leave out silent stations. A station stays in the list for 3 days after
  its last measurement.
