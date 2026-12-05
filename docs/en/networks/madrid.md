# Estaciones meteorológicas de Madrid

| | |
|---|---|
| Operator | Ayuntamiento de Madrid, Servicio de Calidad del Aire |
| Network | Meteorological stations of the city, dataset ["Meteorología. Datos en tiempo real"](https://datos.madrid.es/dataset/300392-0-meteorologia-tiempo-real) |
| Platform | Open data portal [datos.madrid.es](https://datos.madrid.es) (CKAN); live values through its API `ciudadesabiertas.madrid.es` |
| Endpoint | `https://ciudadesabiertas.madrid.es/dynamicAPI/API/query/meteo_tiemporeal.json` |
| Station list | CSV on `datos.madrid.es` (dataset `300360-0-meteorologicos-estaciones`) |
| Access | Public, no key |
| Licence | CC BY 4.0 |
| Attribution | Ayuntamiento de Madrid, CC BY 4.0 (datos.madrid.es) |
| Map tiles | OpenStreetMap |
| Network id | `madrid` |

## Coverage

23 stations across the city, most of them at the air quality stations and district offices
(Juntas Municipales). 22 measure temperature, 20 also humidity; 10 measure wind, 8 global
irradiance.

## Station map

<div class="station-map"></div>

## Data

- The live file holds hourly values: one record per station, quantity and day, with a value
  for each hour `H01` to `H24` and a validity flag. Only values flagged `V` are used; hours
  not measured yet are `0` with the flag `N`. The integration uses the newest valid hour of
  each station.
- `Hnn` is the mean of the hour ending at nn, in local time (Europe/Madrid): `H18` is
  17:00 to 18:00. `H24` ends at midnight.
- The file is refreshed every 20 minutes; the newest hour appears 15 to 35 minutes after it
  ends, so the newest value is up to about two hours old. A measurement counts for 3 hours
  instead of the usual 40 minutes.
- The values are real-time data, not validated by the operator.
- Positions and names come from the station list of dataset
  ["Meteorología. Estaciones de control"](https://datos.madrid.es/dataset/300360-0-meteorologicos-estaciones)
  (a CSV), joined by the station code. A station belongs to the station list only with
  records in the live file: the CSV also lists stations that send nothing.
- Each station is a station on its own; its short code (for example `110`) is the station
  code, the name its site (for example `J.M.D.Centro`).
- One request of the live file returns all stations, so the number of stations costs no
  requests.
- The network has no siting data. The station recommendation works by distance only, see
  [Networks without siting data](../user/stations.md#networks-without-siting-data).

| Quantity (`MAGNITUD`) | Unit | Used as |
|---|---|---|
| 83 | °C | Temperature |
| 86 | % | Humidity |
| 81 | m/s | Wind speed |
| 82 | ° | Wind direction |
| 88 | W/m² | Global irradiance |
| 87 | hPa (station pressure) | Not used yet |
| 89 | l/m² per hour | Not used yet |

## Limits

No limits are documented. The file changes every 20 minutes and its values hourly, so the
integration applies a low cap of its own: one refresh every 15 minutes for up to 3
locations.

| Measure | Value |
|---|---|
| Station list | Refreshed at most once a day (the CSV and the live file) and stored locally |
| Measurement cache | 9 minutes, shared between all locations |
| Requests sent | At most 2 per minute and 24 per hour |
| Requests planned | At most 12 per hour for all locations together |

One request returns all stations, so the number of stations costs nothing:
[how many stations fit](../user/api-limits.md#one-request-for-all-stations-dortmund-basel-zurich-karlsruhe-dresden-munster).

## Quirks

- Values arrive as text (`"12.5"`); the integration converts them.
- The file may hold only the current day. Then no new value arrives from shortly after
  midnight until about 01:20, and the entities keep their last values in the meantime.
- The air pressure is the pressure at the station (about 950 hPa at 600 to 700 m), not
  reduced to sea level, and is not used yet.
- Two pairs of stations share one position: J.M.D.Vallecas 1 and 2 (`112`, `113`) and
  Matadero 01 and 02 (`114`, `115`).
- The portal `datos.madrid.es` sometimes shows a maintenance page instead of the station
  list. The integration then keeps its stored copy.
