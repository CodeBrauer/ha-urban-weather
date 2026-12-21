# Smart Climate Luftklima Basel

| | |
|---|---|
| Operator | Canton of Basel-Stadt, with meteoblue |
| Network | Smart Climate Luftklima |
| Platform | Opendatasoft, [dataset 100009](https://data.bs.ch/explore/dataset/100009/) |
| Endpoint | `https://data.bs.ch/api/explore/v2.1` |
| Access | Public, no key |
| Licence | CC BY 4.0 |
| Attribution | Kanton Basel-Stadt, CC BY 4.0 (data.bs.ch) |
| Map tiles | osm.ch |
| Network id | `basel` |

## Coverage

About 70 active stations in Basel and its surroundings; a few are across the border in
Germany and France. Many are mounted on street lamps. All of them measure temperature, and
the network also publishes precipitation. Humidity-based values such as dew point and
apparent temperature are unavailable.

## Station map

<div class="station-map"></div>

## Data

- The dataset is a time series, not one record per sensor: each sensor reports about once an
  hour, with gaps. The integration uses the newest record of each sensor that has a value.
- The precipitation amount in the last hour (`meta_rain_1h_val`, in mm) gives the mean
  intensity in mm/h over that hour.
- Every request has a time window, because the whole dataset holds millions of records: the
  station list looks back 7 days, the measurements 3 hours. Sensors that fall silent for
  days stay in the list as offline stations.
- A measurement counts for 120 minutes instead of the usual 40, so the hourly values do not
  drop out for much of each hour. The last values are kept for 180 minutes.
- The station id and the sensor id are the ones of the dataset, one sensor per station; the
  station name is shown before the code.
- No siting data: [recommendation by distance](../user/stations.md#networks-without-siting-data).

## Limits

Every response reports a quota of 500,000 requests per day (about 20,800 per hour); no other
limits are documented.

| Measure | Value |
|---|---|
| Station list | Refreshed at most once a day and stored locally |
| Measurement cache | 1 minute less than the shortest update interval of all locations, which share it |
| Requests sent | At most 2 per minute and 60 per hour |
| Requests planned | At most 60 per hour for all locations together |

One request returns all stations, so the number of stations costs nothing:
[how many stations fit](../user/api-limits.md#one-request-for-all-stations-all-other-networks).

## Quirks

- The values are raw data that the operator does not check for plausibility.
