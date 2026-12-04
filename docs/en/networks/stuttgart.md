# Stadtklima Stuttgart

| | |
|---|---|
| Operator | Landeshauptstadt Stuttgart, Amt für Umweltschutz (Stadtklimatologie) |
| Network | Meteorological stations of the Amt für Umweltschutz, [stadtklima-stuttgart.de](https://www.stadtklima-stuttgart.de/index.php?klima_messdaten_station_afu) |
| Platform | ArcGIS Online FeatureServer `UploadMessungen` behind the city's [Klima-Dashboard](https://lhs-stuttgart.maps.arcgis.com/apps/dashboards/10a2e08533ba4574900bc435f4895511), not documented |
| Endpoint | `https://services-eu1.arcgis.com/dNGo5dqwfogaqfOW/arcgis/rest/services/UploadMessungen/FeatureServer/0/query` |
| Access | Public, no key; unofficial (no licence stated, interface not documented) |
| Licence | Not stated |
| Attribution | © Landeshauptstadt Stuttgart, Amt für Umweltschutz |
| Map tiles | basemap.de |
| Network id | `stuttgart` |

## Coverage

Six stations with a position, from Vaihingen to Mühlhausen: Amt für Umweltschutz and
Schwabenzentrum (both in the centre, about 700 m apart), Feuerwache Bad Cannstatt,
Sillenbuch, HKW Mühlhausen and Uni Vaihingen. The website lists two more stations
(Polizeipräsidium Bad Cannstatt, Feuerbach) that the service does not hold.

Not every station has every sensor:

| Value | Stations |
|---|---|
| Temperature, humidity, dew point, air pressure | All except Uni Vaihingen |
| Wind speed, gust and direction | Amt für Umweltschutz, Feuerwache Bad Cannstatt, Sillenbuch |

Uni Vaihingen sends no values at the moment; the integration leaves it out until it does. The
layer also holds precipitation, sunshine duration, UV and global radiation, which the
integration does not read. The air quality values of the Amt für Umweltschutz station are not
in the layer.

## Station map

<div class="station-map"></div>

## Data

- Layer 0 of the service holds the latest values of each station, one feature per station.
  The integration queries it for all stations and receives them as GeoJSON.
- Each station is a station on its own; its abbreviation (for example `AfU`) is the station
  code, the name is the one of the city.
- The stations measure every 10 minutes, the values are uploaded hourly. The time of a
  measurement is a text like `20261201195000` in local time.
- The station list and the measurements come from the same query, so each costs one request
  and the number of stations costs no requests.
- The layer has no siting data. The station recommendation works by distance only, see
  [Networks without siting data](../user/stations.md#networks-without-siting-data).

## Limits

No limits are documented. The values are uploaded hourly, so the integration applies a low
cap of its own: one refresh every 15 minutes for up to 3 locations.

| Measure | Value |
|---|---|
| Station list | Refreshed at most once a day and stored locally |
| Measurement cache | 9 minutes, shared between all locations |
| Requests sent | At most 2 per minute and 24 per hour |
| Requests planned | At most 12 per hour for all locations together |

One request returns all stations, so the number of stations costs nothing:
[how many stations fit](../user/api-limits.md#one-request-for-all-stations-dortmund-basel-zurich-karlsruhe-dresden-munster).

## Quirks

- The time is local time (Europe/Berlin). The hour at the end of daylight saving time occurs
  twice; the first one is used.
- A measurement counts for 2 hours instead of the usual 40 minutes, as the values are
  uploaded hourly.
- The air pressure is the pressure at the station, not reduced to sea level. Stuttgart lies
  at about 250 to 300 m, so it reads about 30 hPa lower than the pressure of a weather
  service.
- A station or sensor that stops sending stays in the station list for 3 days after it was
  last seen.
- The wind speed and gust are in m/s (the website shows km/h).
- The service allows edits. The integration only sends queries (GET requests).
