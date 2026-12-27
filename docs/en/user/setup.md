# Setup

*Settings → Devices & services → Add integration → Urban Weather (Stadtklima)*

Each location you add becomes its own device with its own entities.

```mermaid
flowchart LR
    Location[1. Location] --> Several{Several networks<br>in range?}
    Several -- yes --> Network[Choose network] --> Env
    Several -- no --> Env[2. Surroundings]
    Env --> Stations[3. Stations]
    Stations -->|Recommendation| Done([Device])
    Stations -->|Map| Done
    Stations -->|List| Done
```

<div class="screenshots" markdown>

![1. Location](../screenshots/01-location.jpg)

![2. Surroundings](../screenshots/02-environment.png)

![3. Stations](../screenshots/03-menu.png)

![Choose from a list](../screenshots/05-list.png)

</div>

## 1. Location

Move the pin to the place you want values for; it starts at your home location. The circle
is the search radius for the recommendation: 3 km by default, 500 m to 10 km.

- A temperature station must be within 10 km.
- Locations less than about 100 m apart count as the same.
- With several networks in range, the next step asks which one to use; the nearest is
  pre-selected. The crowd-sourced [openSenseMap](../networks/opensensemap.md) is never
  pre-selected and always asked for.
- [Netatmo Weathermap](../networks/netatmo.md#set-it-up) is always offered, without a
  distance. It needs your own Netatmo account; the setup shows the steps.

## 2. Surroundings

How is the area around the location built up? The answer decides which stations represent
it best (see [Station recommendation](stations.md)).

| Option | Local Climate Zones |
|---|---|
| Densely built (compact city blocks) | 1–3 |
| Open built-up area (detached or row houses, blocks with green space) | 4–6, 9 |
| Industrial or large commercial buildings | 7, 8, 10 |
| Green or open land (park, forest, fields, water) | 11–17 |

It is pre-selected from the Local Climate Zone map. Change it if your direct surroundings
differ, for example a house next to a large park.

## 3. Stations

| Choice | What happens |
|---|---|
| **Use the recommendation** | Takes the recommended stations and wind station. Only offered if the recommendation fits the [API budget](api-limits.md). |
| **Choose on the interactive map** | Opens the map in a new window. Click stations to select or deselect them and pick a wind station. After *Save* the setup continues by itself. |
| **Choose from a list** | Shows the 15 nearest stations, the recommendation pre-selected, and a list of wind stations. |

Near a city network location, list and map also offer openSenseMap boxes, never
pre-selected ([details](../networks/opensensemap.md#added-to-a-city-network-location)).
openSenseMap support is experimental and can be
[turned off](../networks/opensensemap.md#turn-it-off).

Labels such as `290 m ↓ · DODFRP · recommended · humidity, pressure` show distance and
direction from your location, the station, flags (*roof/high point*, *recommended*) and what
the station measures besides temperature. Networks with siting data also show the district
and the surroundings.

A location only gets a [sensor](entities.md) for a value if one of its stations measures it.
Wind is not part of the label, because it comes from the wind station only.

### Interactive map

- Shows up to 60 stations, numbered by distance; openSenseMap boxes are square.
- Names what a station measures when you point at it. Selected stations show it as icons,
  explained in the legend. Values that no selected station measures are faded there.
- Allows only as many stations as fit the API budget and shows the update interval live.
- The link is valid for 30 minutes and only for this setup.

![Interactive station map](../screenshots/04-map.jpg)

## The device

The device is named after your home location if the pin is within 100 m of it, otherwise
after the district. Entity ids follow the name, for example `sensor.home_temperature`.

The update interval is the shortest of 15, 20 and 30 minutes that fits the API budget.

![Device with all sensors](../screenshots/06-device.png)

## Change stations and settings

*Configure* on the integration entry:

| Option | Meaning |
|---|---|
| Stations for temperature and other values | By default up to 6 stations, depending on the API budget at the chosen interval. |
| Station for wind | One station or none. Wind is not averaged. |
| Added openSenseMap stations | Only for a city network with boxes nearby: up to 6 boxes, combined with the network's stations as reference ([details](../networks/opensensemap.md#added-to-a-city-network-location)). |
| Update interval | 10, 15, 20 or 30 minutes, as long as the API budget allows it. |
| Show station sensors on the map | Adds coordinates to the station temperature sensors for the [map](entities.md#station-sensors). Off by default. |
| Dew point correction | −3.0 to +3.0 K added to the dew point, for stations that read too humid or too dry. Known cases are under *Quirks* on the [network pages](../networks/index.md). |
| Lift the request limit | [Mannheim only](../networks/mannheim.md#limits). Lifts the hourly limit for all Mannheim locations and allows up to 15 stations per location. The API may still pause all of them. |

Entities the new selection no longer provides become unavailable and can be deleted.

!!! tip "Update on your own schedule"
    To update less often at night, for example, turn off *Enable polling for changes* in the
    entry's *System options* and call `homeassistant.update_entity` in an automation
    ([Home Assistant guide](https://www.home-assistant.io/common-tasks/general/#defining-a-custom-polling-interval)).
    One entity per location is enough, it updates all of them. Do not call it more often than
    the update interval set here: the API budget is planned for that interval, and readings
    are reused in between.

<div class="screenshots" markdown>

![Configure](../screenshots/08-options.png)

</div>

## Move a location

*Reconfigure* asks for the new location, surroundings and stations again. It is also the way
to the interactive map for an existing location. Other options stay.

If the openSenseMap station list is unavailable, moving within the same area keeps your
added boxes. A move to another area removes the added boxes and shows a notice when
you finish.

A location stays in its network; for another network, add a new location.

## Several locations

Add the integration again for each place. In Mannheim, the locations share the API budget:
each one leaves fewer stations or a longer interval for the others. If they leave no room
for even one station, the setup stops and says so. In all other networks (for openSenseMap
and Netatmo: in the same area) the locations share
[one request](api-limits.md#one-request-for-all-stations-all-other-networks) and do not limit
each other.
