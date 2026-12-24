# Smart Urban Heat Map Bern

| | |
|---|---|
| Operator | Meteotest / Universität Bern |
| Network | Smart Urban Heat Map of Bern and region, latest measurements |
| Platform | GeoJSON, [smart-urban-heat-map.ch](https://smart-urban-heat-map.ch/api/v2/latest) |
| Endpoint | `https://smart-urban-heat-map.ch/api/v2/latest` |
| Access | Public, no key |
| Licence | CC BY 4.0 |
| Attribution | Meteotest / Universität Bern, CC BY 4.0 |
| Map tiles | osm.ch (OpenStreetMap, Swiss style) |
| Network id | `bern` |

## Coverage

On 18 December 2026, 38 of the 60 stations in the feed reported current observations. All of
them measure temperature and humidity; the integration reads no other values.

## Station map

<div class="station-map"></div>

## Data

- One GeoJSON point per station with its latest observation.
- Stations the operator marks as outdated are left out of the station list.
- Observations marked implausible are not used; the station stays in the list.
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
