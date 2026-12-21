# openSenseMap

!!! warning "Experimental"
    openSenseMap runs on a new platform whose API may still change. Boxes may be missing or
    stop updating for a while, and options and behaviour may change or be removed in any
    release.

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

Boxes worldwide, most of them in Germany. How many send current values varies a lot by
region, from a handful to a few dozen per 10 × 10 km. The integration reads temperature,
humidity, air pressure, illuminance and particulate matter (PM1, PM2.5 and PM10) from
boxes that measure them.

Only outdoor boxes whose temperature reported in the last 3 days are listed.

There is no station map here: the boxes change too often.

## Crowd-sourced

[How a reading is checked](../user/stations.md#how-a-reading-is-checked)

Nobody checks where the owners put their boxes: one on a sunny balcony or close to a wall
reads too warm. Many humidity sensors (DHT22, HDC1080) stick at 99.9 or 100 % after
condensation until they dry. Because of this:

- openSenseMap is never pre-selected; the setup marks it as *crowd-sourced*.
- Choose several boxes. With 4 or more, the [outlier filter](../developer/aggregation.md)
  leaves out boxes far from the median, and the median evens out the rest, including a
  stuck humidity.

## Added to a city network location

A city network location can add nearby boxes as extra stations, for example where the
network's stations are sparse. List, map and *Configure* offer them next to the network's
stations, never pre-selected.

- The network's stations are the reference: a box more than 2.5 K from their median is left
  out of temperature and humidity ([outliers](../developer/aggregation.md#outliers)).
- Wind comes from the network only.
- The boxes count against the budget of their area ([API limits](../user/api-limits.md)).
- An added box that stops sending can raise an offline repair while it is still listed.
  The repair removes that box from the selection. A box that ages out of the list stays
  selected and has no repair issue.

## Turn it off

openSenseMap can be turned off in `configuration.yaml`; restart Home Assistant afterwards.

```yaml
urban_weather:
  opensensemap: false
```

No request is sent to openSenseMap then. openSenseMap locations are not loaded, city
locations run without their added boxes. Nothing is deleted: everything comes back once
the line is removed.

## Data

- One request returns all outdoor boxes of an area with their latest values. An area is a
  square of about 15 × 15 km around a grid point, reaching at least 5 km beyond any location
  in its grid cell (`AREA_GRID_DEG`, `AREA_RADIUS_M`). Nearby locations share an area and its
  requests. Boxes further away are not read, whatever the search radius.
- The setup reads the area of every place you enter, to show whether boxes are in range.
  The request contains only the area's bounding box, not the place.
- A box is a station of its own; its `station_code` is the box id, the name the one its
  owner chose. The station list is refreshed once a day per area, an empty one after an
  hour.
- Sensor titles are free text, so a value is recognised by its unit first (°C, %, Pa,
  hPa, mbar, lx, µg/m³) and its title second (for example `Temperatur`, `Lufttemperatur`,
  `Beleuchtungsstärke`, `PM2.5`,
  `rel. Luftfeuchte`, `Humidity`, `Luftdruck`, `Barometer`). Soil, water, indoor and device
  values, dew point, minimum and maximum are left out, as are sensors the integration does
  not recognise. With several sensors for one value, a box's sensor with a standard title
  is used.
- No siting data: [recommendation by distance](../user/stations.md#networks-without-siting-data).

## Limits

openSenseMap documents no request limit. The integration applies one of its own. The
limits apply per area.

| Measure | Value |
|---|---|
| Station list | Refreshed once a day per area with one request and stored locally |
| Measurement cache | 9 minutes, shared between all locations of an area |
| Measurement requests sent | At most 1 per minute and 12 per hour |
| Measurement requests planned | At most 6 per hour for all locations of an area together; they share one request, so the shortest update interval counts |

One request returns all boxes, so the number of stations costs nothing:
[how many stations fit](../user/api-limits.md#one-request-for-all-stations-all-other-networks).

## Quirks

- The pressure unit often does not match the value (`101809` labelled hPa, `1018` labelled
  Pa), so values above 2000 are read as Pa and converted to hPa, whatever the unit says.
- Pressure reduced to sea level (titles such as `rel. Luftdruck` or `Luftdruck N.N.`) is
  left out: the other networks deliver the pressure at the station, and the two differ by
  about 12 hPa per 100 m of height.
- Values come as text, sometimes with many decimals (`4.21964836120605`).
- Low-cost particulate matter sensors can read high in humid air. Values are used as reported.
- Box names are chosen by their owners and can name a street or a person.
