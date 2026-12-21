# Aggregation

`aggregation.py` turns the latest readings of the selected stations into one `Estimate`.

```mermaid
flowchart TD
    M[Measurements of the last 60 minutes<br>per temperature station] --> V[Newest measurement within the maximum age<br>with a plausible temperature]
    V --> O{4 or more stations?}
    O -- yes --> D[Drop stations more than 2.5 K<br>from the median temperature]
    O -- no --> U
    D --> U[Stations used]
    U --> T[Temperature, min, max: median]
    U --> DP[Dew point per station from T and RH,<br>median, plus correction]
    V --> P[Pressure, precipitation, PM: median<br>Irradiance, illuminance: maximum]
    DP --> H[Humidity and absolute humidity<br>from median T and dew point]
    W[Wind station: newest valid measurement] --> Wind[Speed, gust, directions]
    H --> A[Apparent temperature]
    Wind --> A
```

## Plausibility

A measurement is used if it is at most `MAX_MEASUREMENT_AGE` old. Values outside these
ranges are dropped; if nothing is left, the next older measurement is tried.

| Field | Range |
|---|---|
| Temperature, minimum, maximum | −45 to 55 °C |
| Humidity | 1 to 100 % |
| Pressure | 850 to 1100 hPa |
| Irradiance | 0 to 1500 W/m² |
| Precipitation intensity | 0 to 150 mm/h |
| Illuminance | 0 to 200,000 lx |
| PM1, PM2.5, PM10 | 0 to 1000 µg/m³ |
| Wind speed | 0 to 60 m/s |
| Gusts (3 s, 1 s) | 0 to 80 m/s |
| Directions | 0 to 360° |

## Outliers

With at least `OUTLIER_MIN_STATIONS` stations, stations whose temperature differs from the
median by more than `OUTLIER_MAX_DEVIATION_K` are left out of the temperature, its minimum
and maximum, and everything derived from temperature and humidity. They are listed in the
`dropped_outliers` attribute.

Sun and stored heat distort temperature and humidity at the sensor, but not the other values
of a station. Pressure, precipitation, irradiance, illuminance and particulate matter
therefore combine all stations with a current, plausible temperature. Apart from the ranges
above they have no check of their own.

The filter drops one station at a time: the station furthest from the median is left out
and the median is computed again, until all remaining stations are within
`OUTLIER_MAX_DEVIATION_K`. So a station far off cannot shift the median that decides about
the others.

- Stations equally far from the median are left out together.
- Fewer than half of the stations are ever left out: a step that would leave out half or
  more is not taken, and `temperature_spread` shows the disagreement.

!!! example "Why one at a time"
    Five boxes at 4.10, 4.41, 7.50, 8.21 and 17.78 °C have a median of 7.50 °C, pulled up by
    the 17.78 °C box; judged against it, the two cool boxes would be left out as well. One at
    a time, only the 17.78 °C box is left out, and the four others give 5.96 °C.

Stations added from another network
([openSenseMap boxes of a city location](../networks/opensensemap.md#added-to-a-city-network-location))
are checked against the location's own stations instead:

- From one own station on, an added station further than `OUTLIER_MAX_DEVIATION_K` from the
  median of the own stations is left out. The own stations are filtered among themselves as
  above, so added stations never outvote them.
- Without own readings, the added stations are filtered among themselves.
- The stations that pass count alike.

!!! note "Why not count them alike from the start"
    Two city stations at 10 °C and two boxes at 13 °C would give 11.5 °C without any
    outlier.

## Humidity

Averaging relative humidity across stations with different temperatures is physically
wrong, so the integration works with the dew point:

1. Dew point per station from its temperature and humidity.
2. Median of these dew points, plus the dew point correction, at most the median temperature.
3. Relative humidity from the median temperature and that dew point, at most 100 %.
4. `humidity_uncorrected` is the same without the correction.

Magnus formula over water (Sonntag 1990), `a = 17.62`, `b = 243.12 °C`, `E0 = 6.112 hPa`,
`T` in °C, `RH` in %:

```text
γ   = ln(RH / 100) + a·T / (b + T)
Td  = b·γ / (a − γ)                                  dew point
RH  = 100 · exp(a·Td / (b + Td) − a·T / (b + T))     humidity from dew point
e   = RH / 100 · E0 · exp(a·T / (b + T))             vapour pressure in hPa
AH  = 216.7 · e / (273.15 + T)                       absolute humidity in g/m³
```

## Apparent temperature

Steadman (1994), as used by the Australian Bureau of Meteorology, with the wind speed `v`
in m/s of the wind station:

```text
AT = T + 0.33·e − 0.70·v − 4.00
```

It needs humidity and wind; without a wind station there is no apparent temperature.

## Irradiance and wind

- Irradiance uses the maximum of the stations, because street-level sensors are often
  shaded. The number of stations with irradiance is kept for the weather condition.
- Illuminance also uses the maximum of the stations that report it.
- PM1, PM2.5 and PM10 each use the median of the stations that report the field. Zero and
  near-zero readings count.
- Wind is never averaged: speed, direction and gust come from the one wind station of the
  location's own network. The gust is the 3-second gust, or the 1-second gust if a station
  only has that.

## Weather condition

`weather.py` compares the irradiance with the clear-sky irradiance after Haurwitz (1945),
with `z` the solar zenith angle at the location:

```text
clear sky = 1098 · cos z · exp(−0.057 / cos z)      W/m²
index     = irradiance / clear sky
```

| Index | Condition |
|---|---|
| ≥ `SUNNY_MIN_CLEAR_SKY_INDEX` (0.55) | sunny |
| ≥ `PARTLY_CLOUDY_MIN_CLEAR_SKY_INDEX` (0.25) | partly cloudy |
| below | cloudy |

The condition stays unknown below `MIN_SUN_ELEVATION_DEG` (10°) and with fewer than
`MIN_IRRADIANCE_STATIONS` (3) stations. The thresholds were calibrated against the DWD
sunshine duration in Mannheim (10 days in 2026, 10-minute values) using the maximum of 4
street-level stations.
