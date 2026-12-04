# Stadt Temperatur Münster

| | |
|---|---|
| Operator | Stadt Münster |
| Network | Stadt Temperatur, the city's temperature measuring network |
| Platform | WFS of the city's GIS (feature type `ms:wetterstationen_aktuell`), [project page](https://www.stadt-muenster.de/smartcity/projekte/stadt-temperatur) |
| Endpoint | `https://geo.stadt-muenster.de/mapserv/wetterstationen_serv` |
| Access | Public, no key |
| Licence | dl-de/by-2-0 |
| Attribution | Stadt Münster, dl-de/by-2-0 |
| Map tiles | basemap.de |
| Network id | `muenster` |

## Coverage

About 35 stations across Münster, densest in the old town. They measure air temperature and
humidity, and globe temperature and a heat warning level, which the integration does not use.
The network has no air pressure, irradiance or wind values.

## Station map

<div class="station-map"></div>

## Data

- New values arrive every 10 minutes; all stations share the same measurement time.
- Each station is a station on its own; its `device_id` is the station code, the name is its
  number and place (for example `1008 Pferdegasse`).
- The station list and the measurements come from the same feature type, so each costs one
  request and the number of stations costs no requests.
- The service has no siting data. The station recommendation works by distance only, see
  [Networks without siting data](../user/stations.md#networks-without-siting-data).

## Limits

No limits are documented. The values arrive every 10 minutes, so the integration applies a
cap of its own: one refresh every 10 minutes for up to 4 locations.

| Measure | Value |
|---|---|
| Station list | Refreshed at most once a day and stored locally |
| Measurement cache | 9 minutes, shared between all locations |
| Requests sent | At most 2 per minute and 30 per hour |
| Requests planned | At most 24 per hour for all locations together |

One request returns all stations, so the number of stations costs nothing:
[how many stations fit](../user/api-limits.md#one-request-for-all-stations-dortmund-basel-zurich-karlsruhe-dresden-munster).

## Quirks

- Values are sent as text, each with a quality flag. A value whose flag marks a failed check is
  left out (for example a humidity of 6553.5 %).
- Times are local time in Münster without a time zone, with daylight saving time.
- Every station name starts with `Stadt Temperatur`; the integration leaves it out.
- Stations without a temperature value are left out, such as the one at the airport (FMO).
