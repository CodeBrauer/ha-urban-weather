# Polling and API access

All API access goes through the `ClimateHub` of the network (`hub.py`). The `RequestLimits`
in each network's provider module mirror the API's per-IP limits; users read about them in
[API limits](../user/api-limits.md).

## Update cycle

Each `ClimateCoordinator` runs every `scan_interval` minutes and can refresh earlier to
follow the shared request of a city network.

```mermaid
sequenceDiagram
    participant Coord as ClimateCoordinator
    participant Hub as ClimateHub
    participant API as Klima API
    Coord->>Hub: async_get_stations() (new-station check)
    Coord->>Hub: async_get_stations() of the added network's area, if any
    loop each selected temperature sensor, then the wind sensor
        Coord->>Hub: async_get_measurements(sensor)
        alt cached for less than the cache lifetime
            Hub-->>Coord: cached measurements
        else budget left
            Hub->>API: GET /measurements/{id}
            alt 200
                API-->>Hub: last 60 minutes
                Hub-->>Coord: measurements (cached)
            else 429
                API-->>Hub: Retry-After
                Hub->>Hub: block the limiter
                Hub-->>Coord: RequestDeferredError
            else 404
                Hub-->>Coord: SensorNotFoundError
            end
        else no budget
            Hub-->>Coord: RequestDeferredError(wait)
        end
        Coord->>Coord: newest valid measurement, offline/removed issues
    end
    opt a request was deferred
        Coord->>Coord: schedule a catch-up refresh after wait + CATCH_UP_MARGIN_S
    end
    Coord->>Coord: estimate() or keep the last values
```

- A deferred sensor uses its cached measurements, even if they are older than the cache
  lifetime; the catch-up refresh fetches it once the budget allows it. Only one catch-up is
  pending at a time.
- The cache lifetime is `MEASUREMENT_CACHE_TTL`. In a city network with a `BulkProvider` it
  is the shortest update interval of its enabled locations minus `SHARED_RESPONSE_MARGIN`,
  so the network sends the requests of its most frequent location, however many there are.
- A location that reads an older cached response can refresh early when the next shared
  request is due (`next_response_in()`).
- During an outage, running locations share a failed response until the shortest update
  interval has elapsed. During setup, only `SHARED_FAILURE_TTL` applies. Rate-limit
  deferrals still use the API cooldown and catch-up.
- A city location following a shared request reuses the area's cached openSenseMap
  measurements until its own update interval has elapsed. The first refresh after setup or
  reload uses the area's usual cache lifetime.
- A lock per sensor prevents two locations from fetching the same sensor at once; the
  second one gets the cached result.
- With a `BulkProvider` one lock covers the network: a cache miss fetches the sensors of all
  enabled locations with one request and caches every station of the response, not only
  those in use, so the locations share one request per refresh. A sensor in use that is
  missing from the response is cached without measurements; another station keeps its last
  ones, which count until the network's `max_age`. Removed sensors show up through the
  station list instead of a `404`.

## Rate limiter

`RateLimiter` keeps the timestamps of recent requests and checks sliding windows:

| Limiter | Windows (example: Mannheim) |
|---|---|
| Measurements | 4 per 120 s, 30 per 3600 s (`MEASUREMENT_LIMITS`) |
| Station list | 2 per 900 s, 4 per 3600 s (`SENSOR_LIST_LIMITS`) |

A `429` blocks the limiter for `Retry-After` seconds (`DEFAULT_RETRY_AFTER_S` if the header
is missing). Rejected requests count at the API too, so the integration never retries
early. The first `429` of a streak is logged as a warning, the following ones at debug
level.

`RequestStore` keeps the state of all limiters across a restart in one file,
`.storage/urban_weather.requests`, with an entry per limiter (`mannheim.measurements`,
`opensensemap_51.50_7.50.stations`). An entry holds the age of each request and the
remaining wait at the time it was saved, so only `saved_at` depends on the system clock: a
clock set back counts as no time passed, one set forward as elapsed time. The file is
written `REQUESTS_SAVE_DELAY_S` after a request and on a normal stop; a crash loses the
requests of that delay. Entries without a request in their windows are left out, those of a
network or area not in use after `UNUSED_REQUESTS_MAX_AGE_S`. Unusable data is ignored.

The limiter only enforces the hard limits. Staying below them in normal operation is the job
of the planned budget (`PLANNED_BUDGET_PER_HOUR`), which `StationSelection` checks when
stations are chosen. Each location costs `requests_per_refresh()` of the provider per
refresh: one request per sensor, or one for a bulk provider, where only
`MAX_SELECTED_STATIONS` limits the number of stations. The locations of a network add up,
unless they share one bulk request: then only the most frequent one counts
(`combined_requests()`).

The Mannheim hub stores `allow_unlimited_requests` in `urban_weather.mannheim.settings`.
When enabled, selection skips the Mannheim budget and allows `CANDIDATE_STATIONS`.
The measurement limiter skips its hourly window but retains its history for when the
limit is restored. Added openSenseMap stations keep their own limits.

Netatmo's quota belongs to the account, so all areas share the limiter of `NetatmoAccount`
(`ACCOUNT_LIMITS`). A request waits its turn for up to `PACE_WINDOW_S`; a longer wait is
deferred. HTTP 500 and 503 are passing failures there and repeated up to `MAX_RETRIES` times.
The hub keeps the failure of such a provider (`retries_requests`) for a while instead of asking
again for each station.

## Station list

```mermaid
flowchart TD
    Call[async_get_stations] --> Mem{In memory and younger<br>than SENSOR_LIST_MAX_AGE?}
    Mem -- yes --> Return([stations])
    Mem -- no --> Load[Load the stored copy and build stations]
    Load --> Age{Usable and younger<br>than SENSOR_LIST_MAX_AGE?}
    Age -- yes --> Return
    Age -- no --> Fetch{Fetch within the limiter,<br>merge payloads and build stations}
    Fetch -- usable --> Save[Update first seen and save payload]
    Save --> Return
    Fetch -- failed or unusable --> Stored{Usable stored copy<br>of any age?}
    Stored -- yes --> Return
    Stored -- no --> Error([StationListUnavailableError])
```

The stored copy (`.storage/urban_weather.<network>.stations`) holds the raw payload, the
fetch time, the network's fields at the time, the time each sensor first appeared and the
successors of replaced sensors. On the first fetch without history all sensors count as
known, so only sensors added later are new. A sensor is new for `NEW_STATION_PERIOD`.
Before it is saved, the provider can merge the fresh payload with the stored one
(`merge_station_payloads()`); the FMI provider keeps stations that fell silent recently.
If a version reads other fields, the list is refreshed regardless of its age. If a sensor
in use is missing from that early refresh, or lacks its temperature or wind, the stored
list stays in use until it is a day old. Before
carrying over old readings, a GeoJSON provider requires a located station with a fresh
mapped value. FMI requires recent measurements for at least one located station of the
network. A city network needs at least one station in the merged list to count the refresh
as successful. On failure it keeps any usable stored list, including its fetch time, and
retries within the station list budget. An area network can save an empty list, which it
looks up again after `EMPTY_AREA_LIST_MAX_AGE`.

### Replaced sensors

When an operator swaps the hardware of a station, the sensor gets a new id. Each refresh of
the list compares the stored stations with the new ones: `find_successors()` returns the
new id of a missing sensor if exactly one listed sensor has the same name, its temperature
or wind role and a position within `SUCCESSOR_RADIUS_M`. The successor inherits the time
the sensor first appeared, so it is not suggested as a new station. It is forgotten once
the old id is listed again, or once it leaves the list, moves or gets another name without
a successor of its own.

Only the setup of a location changes its selection (`async_follow_replaced_sensors()`),
before it reads the options, and creates a notification. The station sensor keeps its
registry entry, which moves to the new sensor id. A running location that finds a
successor sends no measurement requests in that update and schedules its own reload.
Area networks have no successors: their stations leave the list while they are silent.

## Kept values and availability

```mermaid
stateDiagram-v2
    state "Current" as Current
    state "Kept" as Kept
    state "Unavailable" as Unavailable
    [*] --> Current
    Current --> Current: readings
    Current --> Kept: no readings, newest kept<br>measurement within the keep time
    Kept --> Current: readings
    Kept --> Unavailable: keep time exceeded
    Current --> Unavailable: no readings and<br>nothing to keep
    Unavailable --> Current: readings
```

- A reading is the newest measurement of a station within the `max_age` of the network
  (`MAX_MEASUREMENT_AGE` by default) that has a plausible temperature; implausible values
  are removed from it. A station without such a measurement has no reading.
- The keep time is `max(KEEP_VALUES_MIN_AGE, KEEP_VALUES_INTERVALS × scan_interval,
  KEEP_VALUES_AGE_FACTOR × max_age)` (`max_age` of the network),
  measured from the newest measurement of the kept estimate.
- Unavailable means the update raised `UpdateFailed`: `waiting_for_budget` (with
  `retry_after`) if requests were deferred, otherwise `no_recent_data`.

## Repair issues during updates

Every update:

- checks whether the current recommendation contains new sensors and creates, replaces or
  deletes the `new_stations` issue (not in crowd-sourced networks),
- sets `station_offline` when a sensor had no reading for the network's
  `offline_after` (counted from the coordinator start), and deletes it otherwise,
- sets `station_removed` on a 404 from the location's own network and deletes it as soon as
  measurements of the sensor arrive again, fetched or from the cache,
- uses `extra_station_offline` for added openSenseMap boxes that are still listed.
