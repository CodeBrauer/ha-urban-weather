# API limits

Each network has its own limits and request budget, listed under *Limits* on its
[network page](../networks/index.md). Locations in different networks do not affect each
other. openSenseMap has its budget per area; boxes
[added to a city network location](../networks/opensensemap.md#added-to-a-city-network-location)
count against their area's budget too.
[Netatmo](../networks/netatmo.md#limits) counts per account, together with Home Assistant's own
Netatmo integration.

The limits apply to your public IP address: other integrations, scripts or devices that use
the same API share them.

Requests sent before a restart of Home Assistant still count afterwards. If none is left, a
location starts by itself as soon as the next one is allowed. After several restarts in a
short time this can take 10 to 15 minutes or longer (Bern, Bonn, Wien, Innsbruck); until then its
entities are unavailable.

## How many stations fit

The requests of all enabled locations of a network must stay within its planned requests per
hour (*Limits* on the network page). How many a location needs depends on the network.

### One request per station (Mannheim)

Each location needs one request per station and update; the wind station counts too:

```text
requests per hour = (stations + wind station) × 60 / update interval in minutes
```

| Stations + wind | 10 min | 15 min | 20 min | 30 min |
|---|---|---|---|---|
| 1 + 1 | 12 | **8** | 6 | 4 |
| 2 + 1 | 18 | **12** | 9 | 6 |
| 4 + 1 | 30 | **20** | 15 | 10 |
| 6 + 1 | 42 | **28** | 21 | 14 |

Bold values show the default for one Mannheim location. For openSenseMap, count only
the boxes because there is no wind station. You can choose 10 minutes in the options
if the budget allows it. Disabled locations do not count. Only
[Mannheim](../networks/mannheim.md#limits) lets you lift the hourly limit.

<a id="one-request-for-all-stations-dortmund-basel-zurich-karlsruhe-dresden-munster"></a>

### One request for all stations (all other networks)

One request returns all stations, so the number of stations costs nothing:

```text
requests per hour = 60 / shortest update interval in minutes
```

Netatmo needs up to 3 requests if the chosen stations are far apart.

All locations of the network (for openSenseMap and Netatmo: of the area) share this request, so more
locations cost nothing either: it counts once, at the shortest of their update intervals.
City locations can refresh early to follow a shared request. They reuse measurements from
added openSenseMap boxes until the location's own update is due. During an outage, running
city locations share failed attempts on the same schedule. Locations that are still setting
up can retry sooner, within the API's limits.

### Bern

One GeoJSON request returns every station. Locations share four planned measurement requests per hour plus one daily station list refresh.

### Bonn

One request returns every station. Locations share 4 planned measurement requests per hour and a daily station list refresh.

### Wien

One request returns every station. Locations share 6 planned measurement requests per hour and a daily station list refresh.

### Innsbruck

The same model and budget as Wien, counted separately. GeoSphere's own limit applies to both together; the two budgets stay far below it.
