# Netatmo Weathermap

!!! warning "Experimental"
    Netatmo has announced lower request limits from March 2027. Stations may be missing for a
    while, and options and behaviour may change or be removed in any release.

| | |
|---|---|
| Operator | [Netatmo](https://www.netatmo.com). The stations belong to private persons |
| Network | [Netatmo Weathermap](https://weathermap.netatmo.com/), crowd-sourced, not tied to a city |
| Platform | Netatmo Connect API ([documentation](https://dev.netatmo.com/apidocumentation/weather)) |
| Endpoint | `https://api.netatmo.com/api/getpublicdata` |
| Access | Own credentials: a free Netatmo account with an app of your own |
| Licence | [Netatmo's API terms](https://dev.netatmo.com/legal): private, non-commercial use, no redistribution of the data |
| Attribution | Netatmo Weathermap (weathermap.netatmo.com) |
| Map tiles | OpenStreetMap |
| Network id | `netatmo` |

## Coverage

Private weather stations worldwide whose owners share them on the Weathermap. Check there
whether stations are near your place. The integration reads temperature and humidity.

There is no station map here: the terms do not allow passing on the data.

## Set it up

The integration reads the Weathermap with the account of Home Assistant's own
[Netatmo integration](https://www.home-assistant.io/integrations/netatmo/). You need no
Netatmo device.

1. Create an app at [dev.netatmo.com](https://dev.netatmo.com/apps/createanapp#form) with your
   Netatmo account. Client ID and client secret are shown after saving.
2. Set up the Netatmo integration in Home Assistant with these credentials. A link through
   Home Assistant Cloud does not work.
3. Add a location in Urban Weather and choose *Netatmo Weathermap* as the network. Loading
   the stations takes about half a minute.

The network step always offers Netatmo, without a distance: its stations are only requested
once you choose it.

If the account is missing later, a [repair issue](../user/troubleshooting.md#repair-issues)
says what to do. The locations continue by themselves afterwards.

## Crowd-sourced

[How a reading is checked](../user/stations.md#how-a-reading-is-checked)

Nobody checks where the owners put their modules: one in the sun or indoors can read more than
10 °C too warm. Because of this:

- Netatmo is never pre-selected; the setup marks it as *crowd-sourced*.
- The recommendation is always the 4 nearest stations, even if one is very close. With 4 or
  more, the [outlier filter](../developer/aggregation.md) leaves out stations far from the
  median.
- Choose 4 or more stations if you can, better a few extra: stations fall silent for hours, and
  with fewer than 4 readings the filter does not work.

Netatmo stations cannot be added to a city network location.

## Data

- Nearby locations share an area of about 15 × 15 km, as with
  [openSenseMap](opensensemap.md#data).
- Netatmo thins out its answer for a large area. The station list therefore takes 5 requests:
  four boxes of about 4 km around the centre of the area, and one for all of it. Further out,
  not every station is found.
- Measurements come from one box around the chosen stations of the area. If they are more than
  about 4 km apart, there are up to 3 boxes (`MAX_BOXES`).
- The requests contain only these boxes, not your place.
- A station's `station_code` is its Netatmo id, the name the town Netatmo gives.
- Stations drop out of the answer for hours. The list keeps them for 3 days.
- No siting data: [recommendation by distance](../user/stations.md#networks-without-siting-data).

## Limits

Netatmo allows an app with one user 2 requests per 10 seconds and 500 per hour
([guideline](https://dev.netatmo.com/guideline)). The Netatmo integration of Home Assistant
uses the same quota.

| Measure | Value |
|---|---|
| Requests sent | At most 2 per 10 seconds and 40 per hour for the whole account, whatever the number of locations |
| Station list | Refreshed once a day per area with 5 requests and stored locally |
| Measurement cache | 9 minutes, shared between all locations of an area |
| Measurement requests planned | At most 18 per hour for all locations of an area together: up to 3 per update, at the shortest update interval |

!!! note "Lower limits from March 2027"
    Netatmo has announced lower limits from 1 March 2027 without naming a number; about 100
    requests per hour are being discussed. With several Netatmo devices, the Netatmo
    integration alone may need that much.

## Quirks

- Requests fail now and then (HTTP 503 or 500). The integration repeats them up to 3 times,
  then keeps the last values and waits for the next update.
- Air pressure is left out: Netatmo reduces it to sea level, the other networks deliver the
  pressure at the station.
- Wind and rain are not read.
