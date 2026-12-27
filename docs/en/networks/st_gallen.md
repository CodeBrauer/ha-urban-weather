# Luftwerte St. Gallen

| | |
|---|---|
| Operator | St.Galler Stadtwerke (sgsw), City of St. Gallen |
| Network | Luftwerte in der Stadt St.Gallen |
| Platform | Opendatasoft, [dataset luftwerte-stadt-stgallen](https://daten.stadt.sg.ch/explore/dataset/luftwerte-stadt-stgallen/) |
| Endpoint | `https://daten.stadt.sg.ch/api/explore/v2.1` |
| Access | Public, no key |
| Licence | CC BY 4.0 |
| Attribution | St.Galler Stadtwerke (sgsw), CC BY 4.0 (daten.stadt.sg.ch) |
| Map tiles | osm.ch |
| Network id | `st_gallen` |

## Coverage

14 stations in St. Gallen: 7 district stations and 7 Decentlab sensors, most of these in the
centre. The integration offers temperature only.

## Station map

<div class="station-map"></div>

## Data

- The dataset is a time series with one mean per sensor and hour, published right after the
  full hour. The integration uses the newest one.
- Every request has a time window: the station list looks back 3 days, the measurements 3
  hours.
- A measurement counts for 120 minutes instead of the usual 40, so the hourly values do not
  drop out. The last values are kept for 180 minutes.
- One sensor per station; the station code is the sensor's name in the dataset, for example
  `Sonnenhalde(1009)` or `Decentlab | SHT35 | 2858`.
- No siting data: [recommendation by distance](../user/stations.md#networks-without-siting-data).

## Limits

Every response reports a quota of 5,000 requests per day (about 208 per hour); no other limits
are documented.

| Measure | Value |
|---|---|
| Station list | Refreshed at most once a day and stored locally |
| Measurement cache | 1 minute less than the shortest update interval of all locations, which share it |
| Requests sent | At most 2 per minute and 12 per hour |
| Requests planned | At most 6 per hour for all locations together |

One request returns all stations, so the number of stations costs nothing:
[how many stations fit](../user/api-limits.md#one-request-for-all-stations-all-other-networks).

## Quirks

- The sensor `Decentlab | SHT35 | 2862` reads a constant 22 °C in December, so it hangs
  indoors. The integration leaves it out.
- The humidity is not offered: the Decentlab sensors read up to 119 %, and the district
  stations 5 to 13 percentage points above the MeteoSwiss station St. Gallen in hours with a
  similar temperature.
- The temperature matches that MeteoSwiss station: over two weeks in December 2026 the 14
  stations differed by -1.4 to +0.3 °C on average. It lies on the slope at 776 m; during an
  inversion the stations in the valley are several degrees colder.
