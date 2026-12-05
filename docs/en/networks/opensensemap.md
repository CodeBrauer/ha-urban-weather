# openSenseMap

| | |
|---|---|
| Operator | openSenseLab gGmbH, Münster ([imprint](https://opensensemap.org/imprint)); openSenseMap originated in the senseBox project of the University of Münster. The stations belong to private persons, schools and projects |
| Network | [openSenseMap](https://opensensemap.org), crowd-sourced, not tied to a city |
| Platform | openSenseMap API |
| Endpoint | `https://api.opensensemap.org/boxes` |
| Access | Public, no key |
| Licence | PDDL 1.0 (public domain dedication), [stated by the senseBox project](https://sensebox.de/en/opensensemap) |
| Attribution | openSenseMap (opensensemap.org), PDDL 1.0 |
| Map tiles | OpenStreetMap |
| Network id | `opensensemap` |

## Coverage

Boxes worldwide, most of them in Germany. How many deliver current values varies a lot: in
a sample of November 2026, 2 outdoor boxes with a temperature of the last hour around
Mannheim, 11 around Münster, 19 around Dortmund and 23 around Köln (about 10 × 10 km
each). Many boxes stop sending without being removed; the integration lists only boxes whose
temperature reported in the last 3 days.

The integration reads temperature, humidity and air pressure. Many boxes also measure fine
dust (PM2.5, PM10), illuminance or UV; these values are not offered yet.

openSenseMap has no station map on this site: its boxes are not tied to a city and change
often.

## Crowd-sourced

The boxes are set up by their owners, and their siting is not checked: a box on a sunny
balcony, in a housing without radiation shield or close to a wall reads too warm. Many
humidity sensors (DHT22, HDC1080) get stuck at 99.9 or 100 % after condensation and stay
there until they dry. Because of this:

- openSenseMap is never pre-selected. When you add a location, it is listed with
  *crowd-sourced* in the network step and only used when you choose it; the station step
  shows a note on the data quality.
- Choose several boxes. With 4 or more, the outlier filter leaves out boxes far from the
  median temperature, and the median of the others evens out the rest, see
  [Aggregation](../developer/aggregation.md). A humidity stuck at 100 % still enters the
  dew point of its box; with several boxes the median keeps its effect small.

## Added to a city network location

A location of a city network can add boxes near it as extra stations, for example a location
in Ilvesheim combines the Mannheim stations with boxes in Ilvesheim. The boxes are offered
next to the network's stations in the list and on the map (during setup and with
*Reconfigure*) and in *Configure*. They are never pre-selected, and *Use the recommendation*
adds none.

- The network's stations are the reference: a box whose temperature differs from their
  median by more than 2.5 K is left out, whatever the number of stations. Boxes that pass
  count like the network's stations, see [Aggregation](../developer/aggregation.md#outliers).
- Wind comes from the network only.
- The boxes come from the location's area like for an openSenseMap location and count
  against the budget of that area, see [API limits](../user/api-limits.md).
- Attribution and device model name both networks.
- A box that stops sending or leaves the station list raises the same repair issues as a
  station of the network.

## Data

- One request returns all outdoor boxes of an area (`exposure=outdoor`) with the latest
  value of each sensor. The area is a square of about 15 × 15 km around a grid point (every
  0.05°), so it reaches at least 5 km beyond any location of its grid cell
  (`AREA_GRID_DEG`, `AREA_RADIUS_M`). Locations close to each other share the area, its
  station list and its requests. Boxes further away are not read, even with a larger
  search radius: a larger area would make each request much bigger in dense regions.
- To show whether boxes are in range, the setup reads the area of every place you enter,
  before you choose a network; *Configure* of a city network location reads its area too.
  The request contains only the area's bounding box, not the place itself.
- A box is a station of its own; its `station_code` is the box id, the name the one its
  owner chose. The station list is refreshed once a day per area.
- Sensor titles are free text, so a value is recognised by its unit first (°C, %, Pa,
  hPa, mbar) and its title second (for example `Temperatur`, `Lufttemperatur`,
  `rel. Luftfeuchte`, `Humidity`, `Luftdruck`, `Barometer`). Soil, water, indoor and device
  values, dew point, minimum and maximum are left out, as are sensors the integration does
  not recognise. With several sensors for one value, a box's sensor with a standard title
  is used.
- Boxes have no siting data. The station recommendation works by distance only, see
  [Networks without siting data](../user/stations.md#networks-without-siting-data).

## Limits

openSenseMap documents no request limit. The integration applies one of its own, based on
the server's cache of 5 minutes (a faster poll returns the same data). The limits apply per
area.

| Measure | Value |
|---|---|
| Station list | Refreshed at most once a day per area and stored locally |
| Measurement cache | 9 minutes, shared between all locations of an area |
| Requests sent | At most 1 per minute and 12 per hour |
| Requests planned | At most 6 per hour for all locations of an area together |

One request returns all boxes, so the number of stations costs nothing:
[how many stations fit](../user/api-limits.md#one-request-for-all-stations-dortmund-basel-zurich-karlsruhe-dresden-munster).

## Quirks

- The pressure unit often does not match the value (`101809` labelled hPa, `1018` labelled
  Pa), so values above 2000 are read as Pa and converted to hPa, whatever the unit says.
- Pressure reduced to sea level (titles such as `rel. Luftdruck` or `Luftdruck N.N.`) is
  left out: the other networks deliver the pressure at the station, and the two differ by
  about 12 hPa per 100 m of height.
- The API also returns boxes that were inside the area once and have moved since; the
  integration uses the current position.
- Values come as text, sometimes with many decimals (`4.21964836120605`).
- Box names are chosen by their owners and can name a street or a person.
