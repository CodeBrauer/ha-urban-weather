# FMI City Weather Tampere

| | |
|---|---|
| Operator | Finnish Meteorological Institute (FMI) |
| Network | City weather monitoring, [Climate Guide](https://climateguide.fi/articles/city-weather-monitoring) |
| Platform | FMI SmartMet timeseries service (producer `tapsi_qc`), station list of FMI's map app |
| Endpoint | `https://opendata.fmi.fi/timeseries` |
| Access | Public, no key; unofficial (undocumented producer and station list) |
| Licence | CC BY 4.0 (FMI open data) |
| Attribution | Finnish Meteorological Institute (FMI), CC BY 4.0 |
| Map tiles | OpenStreetMap |
| Network id | `tampere` |

## Coverage

23 stations across Tampere; on 2026-12-26 only 16 of them sent values. The integration
offers temperature only; the network has no air pressure, irradiance or wind values.

## Station map

<div class="station-map"></div>

## Data

- The timeseries service returns rows of station id, UTC time and values, every 5 minutes
  per station. Temperature and humidity can arrive in separate rows, the other value `NULL`;
  the integration uses the newest value of each station.
- The station list is the marker file of FMI's map app
  (`tapsi-pretest.s3.eu-north-1.amazonaws.com`) with positions and names. It lists
  more stations than send values, so the integration also asks the timeseries service which
  stations measured in the last 3 hours and lists only those. A station that falls silent
  stays listed for 3 days after its last value.
- Each station is a station of its own; its `station_code` is the station code, the name is
  the Finnish one (for example `Koskipuisto`).
- No siting data: [recommendation by distance](../user/stations.md#networks-without-siting-data).

## Limits

FMI open data allows 20,000 requests per day and 600 per 5 minutes per client, shared with
[Helsinki](helsinki.md). The integration applies a far lower cap of its own to each city:
what FMI's map loads, one refresh every 5 minutes.

| Measure | Value |
|---|---|
| Station list | Refreshed at most once a day and stored locally (two requests: marker file and timeseries) |
| Measurement cache | 1 minute less than the shortest update interval of all locations, which share it |
| Requests sent | At most 2 per minute and 12 per hour |
| Requests planned | At most 6 per hour for all locations together |

One request returns all stations, so the number of stations costs nothing:
[how many stations fit](../user/api-limits.md#one-request-for-all-stations-all-other-networks).

## Quirks

- The humidity reads far below FMI's own weather stations (22 to 65 % against 88 to 100 % at
  Härmälä and Siilinkari over 24 hours) and does not follow them, so the integration does
  not offer it.
- The temperature matches these two stations: over 24 hours in December 2026 the stations
  read 0.1 to 1.0 °C lower on average.
- The integration asks for one decimal (`precision=double`); the map shows whole degrees.
- Stations are selected by id only; the service ignores a bounding box for this producer.
- The marker file also lists 3 regular FMI weather stations (producer `opendata`, id 0);
  they are left out.
- The marker file lives in a storage bucket named `tapsi-pretest` and may move. If it
  cannot be loaded, existing locations use the stored station list, but new locations
  cannot be added until the integration knows the new source.
