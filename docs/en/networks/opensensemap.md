# openSenseMap

!!! warning "Experimental"
    openSenseMap changed its API, and the request that returned all boxes of an area with
    their values no longer does ([#210](https://github.com/CodeBrauer/ha-urban-weather/issues/210)).
    The integration finds and reads the boxes one by one instead. It may miss boxes, and
    options and behaviour may change or be removed in any release.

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

A box is found if it is outdoors and a sensor titled exactly `Temperatur` (the standard
senseBox title) sent a value in the last hour when the station list is refreshed. Boxes
that only use other titles are not found. A listed box stays while its temperature
reported in the last 3 days. In very dense areas only the 60 boxes nearest to the area's
centre are read.

There is no station map here: the boxes change too often.

## Crowd-sourced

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
  out ([outliers](../developer/aggregation.md#outliers)).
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

- An area is a square of about 15 × 15 km around a grid point, reaching at least 5 km
  beyond any location in its grid cell (`AREA_GRID_DEG`, `AREA_RADIUS_M`). Nearby locations
  share an area and its requests. Boxes further away are not read, whatever the search
  radius.
- The station list takes several requests:
    1. `/boxes` lists the boxes of the area. It returns at most 20 and no sensors, so a
       full square is split into four and listed again.
    2. `/boxes/data` names the outdoor boxes that sent a temperature in the last hour.
    3. `/boxes/{id}` reads each of these boxes, and each box already listed or in use.
- Each measurement is one `/boxes/{id}` request per box.
- The setup reads the area of every place you enter, to show whether boxes are in range.
  The requests contain only parts of the area's bounding box and box ids, not the place.
- A box is a station of its own; its `station_code` is the box id, the name the one its
  owner chose. The station list is refreshed once a day per area, an empty one after an
  hour. A box that cannot be read during a refresh keeps its entry.
- Sensor titles are free text, so a value is recognised by its unit first (°C, %, Pa,
  hPa, mbar, lx, µg/m³) and its title second (for example `Temperatur`, `Lufttemperatur`,
  `Beleuchtungsstärke`, `PM2.5`,
  `rel. Luftfeuchte`, `Humidity`, `Luftdruck`, `Barometer`). Soil, water, indoor and device
  values, dew point, minimum and maximum are left out, as are sensors the integration does
  not recognise. With several sensors for one value, a box's sensor with a standard title
  is used.
- No siting data: [recommendation by distance](../user/stations.md#networks-without-siting-data).

## Limits

openSenseMap documents no request limit. The integration applies one of its own; a box is
about 2 KB. The limits apply per area.

| Measure | Value |
|---|---|
| Station list | Refreshed once a day per area and stored locally; up to about 130 requests, usually far fewer |
| Measurement cache | 9 minutes, shared between all locations of an area |
| Measurement requests sent | At most 6 per minute and 30 per hour |
| Measurement requests planned | At most 24 per hour for all locations of an area together |

Each box costs a request per update:
[how many stations fit](../user/api-limits.md#one-request-per-station-mannheim).

## Quirks

- The pressure unit often does not match the value (`101809` labelled hPa, `1018` labelled
  Pa), so values above 2000 are read as Pa and converted to hPa, whatever the unit says.
- Pressure reduced to sea level (titles such as `rel. Luftdruck` or `Luftdruck N.N.`) is
  left out: the other networks deliver the pressure at the station, and the two differ by
  about 12 hPa per 100 m of height.
- The API also returns boxes that were inside the area once and have moved since; the
  integration uses the current position.
- Values come as text, sometimes with many decimals (`4.21964836120605`).
- Low-cost particulate matter sensors can read high in humid air. Values are used as reported.
- Box names are chosen by their owners and can name a street or a person.
