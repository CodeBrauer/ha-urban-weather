# Station recommendation

Dense networks like [Mannheim's](../networks/mannheim.md), with more than 400 stations, have many of them in street
canyons, on roofs or in parks only a few hundred metres apart. Their values differ, so the closest station is not always
the best one for your place.

## Stations

A station is a place with one or more sensors. In a network with siting data, each station
has:

| Property | Source |
|---|---|
| Code | Station or sensor names of the API |
| District | OpenStreetMap |
| Surroundings | Local Climate Zone from the city's metadata catalogue, otherwise from the global LCZ map |
| Roof or high point | Mounting zone and height above ground from the metadata catalogue |

Details: [Stations and reference data](../developer/reference-data.md).

## How the recommendation works

```mermaid
flowchart LR
    All[Temperature stations<br>by distance] --> Street[Leave out roofs<br>and high points]
    Street --> Near{Nearest within 1 km,<br>same surroundings?}
    Near -- yes --> Single[Use it alone]
    Near -- no --> Combine[Combine up to 4,<br>same surroundings first]
```

- Stations on roofs or high points read differently from street level and are not
  recommended for temperature. You can still select them (marked *roof/high point*).
- Combined stations come from the search radius, or are the 4 nearest if none is in it.
- The wind station is the nearest station with a wind sensor.
- The setup shows the reason: the nearest station fits, is too far away or has other
  surroundings.
- If the recommendation does not fit the [API budget](api-limits.md), the setup says so, and
  the map and the list start with the part that still fits.

## Networks without siting data

Most networks publish no siting data per station (surroundings, roof, height); the
[network table](../networks/index.md) shows which. There, distance alone decides: the nearest
station within 1 km is used on its own, otherwise up to 4 stations within the search radius
are combined. The surroundings you confirm are kept but do not change the recommendation.

[openSenseMap](../networks/opensensemap.md) boxes are private stations whose siting nobody
checks; choose several of them. For [Netatmo](../networks/netatmo.md#crowd-sourced) the
recommendation is always the 4 nearest stations.

## Choosing yourself

- One station gives exactly its values, including short local effects.
- Several stations give their median, which is steadier. With 4 or more, outliers are left
  out.
- Up to 6 stations per location, depending on the API budget. In
  [Mannheim](../networks/mannheim.md#limits) you can lift the hourly limit for up to 15.
- Up to 6 [openSenseMap boxes](../networks/opensensemap.md#added-to-a-city-network-location)
  can be added to a city network location.

## How a reading is checked

The temperature sensor's `station_checks` attribute lists the network and code of each
selected station. If a station is absent from the list (`unlisted`), its sensor ID stands
in for the code. Otherwise you also see its name, falling back to the code.

The network defines what each station measures. For openSenseMap the title and unit
identify the value, and only values within 15 minutes of the temperature are combined.
The integration looks for the newest plausible temperature within the
[age and value limits](../developer/aggregation.md). If none qualifies, `reason` explains
why with `missing` (no temperature available), `too_old`, `future` (more than two minutes
ahead), `implausible` (outside the range) or `deferred` (not requested yet because the
request budget is used up for the moment; it follows shortly).

With at least four stations of its own, the location checks in rounds for temperatures
more than 2.5 K from the median. It always drops fewer than half. Added boxes are checked
against the median of the location's own stations as soon as one is usable. Without own
readings the boxes are checked among themselves. Outliers have the reason `outlier`:
their temperature and humidity are left out, their other values still count. A station
with any other reason contributes no values to the aggregation.
Wind is evaluated separately and comes from the selected wind station.

Where available, you see temperature, humidity and measurement time. `deviation_k` is the
station temperature minus the final median in kelvin. That median can differ from the
one used in a filtering round. Temperature spread is the difference between the warmest
and coldest stations used.

## New stations

When a station added in the last 30 days becomes part of a location's recommendation, a
repair issue suggests the new recommendation. Your selection changes only if you apply it,
since other stations shift the values and the API budget. If you keep your stations, the same
suggestion does not come back.

The crowd-sourced networks openSenseMap and Netatmo make no such suggestions: their stations
often fall silent and come back, so a station that appears is rarely a new one.

See [Repairs and troubleshooting](troubleshooting.md#new-stations-nearby).
