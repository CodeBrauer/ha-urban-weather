# FMI City Weather Helsinki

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
| Network id | `helsinki` |

## Coverage

31 stations across Helsinki with sensors at 3 m height; on 2026-12-01 only 13 of them sent
values. The integration offers temperature only; the network has no air pressure,
irradiance or wind values.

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
  the Finnish one (for example `Kamppi`).
- One request returns the values of all stations the locations use (the last 30 minutes),
  so the number of stations costs no requests.
- The marker file has no siting data. The station recommendation works by distance only, see
  [Networks without siting data](../user/stations.md#networks-without-siting-data).

## Limits

FMI open data allows 20,000 requests per day and 600 per 5 minutes per client. The
integration applies a far lower cap of its own: what FMI's map loads, one refresh every
5 minutes.

| Measure | Value |
|---|---|
| Station list | Refreshed at most once a day and stored locally (two requests: marker file and timeseries) |
| Measurement cache | 9 minutes, shared between all locations |
| Requests sent | At most 2 per minute and 12 per hour |
| Requests planned | At most 6 per hour for all locations together |

One request returns all stations, so the number of stations costs nothing:
[how many stations fit](../user/api-limits.md#one-request-for-all-stations-dortmund-basel-zurich-karlsruhe-dresden-munster).

## Quirks

- The humidity reads far below FMI's own weather stations (19 to 60 % against 97 % at
  Kaisaniemi at the same time), so the integration does not offer it.
- The integration asks for one decimal (`precision=double`); the map shows whole degrees.
- Stations are selected by id only; the service ignores a bounding box for this producer.
- The marker file also lists 3 regular FMI weather stations (producer `opendata`, id 0);
  they are left out.
- The English and Swedish names of some markers have broken umlauts; the Finnish names are
  used.
- The marker file lives in a storage bucket named `tapsi-pretest` and may move. If it
  cannot be loaded, existing locations use the stored station list, but new locations
  cannot be added until the integration knows the new source.
