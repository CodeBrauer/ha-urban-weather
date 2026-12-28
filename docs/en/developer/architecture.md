# Architecture

The integration lives in `custom_components/urban_weather/`. Conventions for working on
it (commands, tests, commits, versioning) are in
[`AGENTS.md`](https://github.com/CodeBrauer/ha-urban-weather/blob/main/AGENTS.md).

## Components

```mermaid
flowchart TB
    subgraph External
        API[(API of the network)]
        Tiles[(Map tiles)]
    end
    subgraph HA[Home Assistant]
        subgraph HubBox[ClimateHub, one per network]
            Limiter[RateLimiter<br>measurements + station list]
            Cache[Measurement cache]
            List[Station list<br>Store + first seen]
        end
        subgraph ProviderBox[Provider, one per API type]
            Client[HTTP client + parsing]
            Ref[ReferenceData<br>optional siting data]
        end
        Store[(.storage/<br>urban_weather.network.stations<br>urban_weather.requests)]
        subgraph Entry[Per config entry]
            Coord[ClimateCoordinator]
            Sensors[Sensor entities]
            Weather[Weather entity]
        end
        Flows[Config, options and repair flows]
        Selection[StationSelection<br>recommendation + budget]
        MapView[MapView<br>HTTP page, no login]
    end
    Browser[Browser]
    Limiter --> ProviderBox
    Client <--> API
    List <--> Store
    Limiter <--> Store
    Coord --> HubBox
    Coord --> Sensors
    Coord --> Weather
    Flows --> Selection --> HubBox
    Flows --> MapView
    Browser <--> MapView
    Browser --> Tiles
```

Providers, one per type of API:

| Module | Responsibility |
|---|---|
| `provider.py` | `Provider` interface, `Network` configuration, shared types (`ApiSensor`, `Measurement`, `Area`) and error types (`ApiRateLimitError`, `SensorNotFoundError`, ...) |
| `providers/` | `PROVIDERS` (network id → provider factory), `AREA_PROVIDERS` (networks not tied to a city: network id → provider factory for an area), `async_create_provider()`, one package per network |
| `providers/mannheim/` | `MANNHEIM` network and `MannheimProvider`: HTTP client for `/sensors` and `/measurements/{id}` (`api.py`), grouping sensors into stations (`stations.py`), bundled metadata catalogue, LCZ grid and district names (`reference.py`, `data/`) |
| `providers/opendatasoft.py`, `providers/geojson.py` | Generic providers for a platform: `OpendatasoftProvider` (Dortmund, Basel, St. Gallen) and `GeoJsonProvider` (Bern, Zürich, Karlsruhe, Dresden, Münster, Stuttgart: files, ArcGIS FeatureServer queries and WFS). A network on them is configuration with a `Network` in `providers/<city>.py` |
| `providers/bonn.py` | `BONN` network and `BonnProvider`: a `GeoJsonProvider` that reads a CSV export with one row per station |
| `providers/geosphere.py` | `GeoSphereProvider` for Vienna and Innsbruck: GeoSphere's current values as GeoJSON with one array per parameter, flattened into the features the `GeoJsonProvider` reads; a city is a list of stations with a `Network` (`providers/vienna.py`, `providers/innsbruck.py`) |
| `providers/madrid.py` | `MadridProvider` for Madrid: a JSON file in wide format (a value and validity flag per hour of the day), positions from a CSV station list |
| `providers/buerstadt_lampertheim.py` | `BUERSTADT_LAMPERTHEIM` network and `BuerstadtLampertheimProvider`: the NGSI-LD `WeatherObserved` entities of a dashboard (JSON of the dashboard backend), each with the newest value per quantity |
| `providers/fmi.py` | `FmiProvider` for FMI's SmartMet timeseries service: values of a city weather monitoring producer by station id, station list from FMI's map app; Helsinki and Tampere are each an `FmiCity` with a `Network` (`providers/helsinki.py`, `providers/tampere.py`) |
| `providers/opensensemap.py` | `OPENSENSEMAP` network and `OpenSenseMapProvider`: the outdoor boxes of an area with their latest values in one request (experimental); values recognised by unit and title (`classify()`) |
| `providers/netatmo.py`, `providers/netatmo_account.py` | `NETATMO` network and `NetatmoProvider`: several boxes per station list and refresh (experimental). `NetatmoAccount` is the only place that reads the token of the core `netatmo` integration; one instance with one limiter for all areas, with retries and repair issues |

Core, independent of the network:

| Module | Responsibility |
|---|---|
| `hub.py` | `ClimateHub`, one per network, or per area of a network in `AREA_PROVIDERS` (`async_get_hub()`, `async_get_entry_hub()`): rate limiters, measurement cache, station list with stored copy and first-seen times |
| `rate_limiter.py` | `RateLimiter`, `RequestStore` (keeps the limiters across a restart), `RequestDeferredError` |
| `stations.py` | `Station`, `recommend()`, `networks_in_range()` |
| `selection.py` | `StationSelection`: recommendation, request budget and labels, shared by all flows and the map |

Flows and entities:

| Module | Responsibility |
|---|---|
| `config_flow.py` | Config flow (location, network, surroundings, stations), reconfigure, options flow |
| `map_view.py`, `www/` | Map page served as external step of the config flow |
| `coordinator.py` | `ClimateCoordinator`: polling, catch-up, kept values, repair issues |
| `aggregation.py` | Plausibility, outliers, medians and derived values |
| `sensor.py`, `weather.py` | Entities; the weather condition estimate |
| `services.py` | The `get_stations` action; its response is public interface |
| `repairs.py` | Fix flows for the repair issues |
| `diagnostics.py` | Diagnostics with redacted coordinates |
| `geo.py` | Distance, bearing and clustering without Home Assistant imports (also used by the build script) |
| `const.py` | Intervals and thresholds shared by all networks; the limits of a network are in its provider |

## Providers

Hub, station selection, flows and entities only use the `Provider` interface. A provider
class implements one type of API; a network on that API is configuration (`Network`):

| `Network` | Used for |
|---|---|
| `endpoint`, `fields` | Base URL and field mapping: field names of the network to `Field` |
| `limits` | `RequestLimits`: rate limiter windows, documented and planned requests per hour |
| `attribution`, `name`, `operator` | Attribution and device info of the entities |
| `access` | `NetworkAccess`: open, unofficial (undocumented interface or no stated licence) or own credentials (the user's account); the last two get a note in the station step |
| `crowd_sourced` | Private stations with unchecked siting: marked and never pre-selected in the network step, a note in the station step |
| `recommend_several` | Recommend the nearest stations combined, never one alone |
| `area` | Title of a location without a known district |
| `tiles` | Background map of the station map page: `BASEMAP_DE` (Germany), `OSM_CH` (Switzerland) or `OPENSTREETMAP` as fallback, from `providers/common.py` |

The provider returns the raw station list (the hub stores it as is) and builds the stations
from it. Its base class declares the request model for measurements:

| Base class | Measurements | Requests per refresh |
|---|---|---|
| `SensorProvider` | `async_get_measurements(sensor_id)`: one sensor per request (Mannheim) | One per sensor |
| `BulkProvider` | `async_get_all_measurements(sensors)`: all sensors in one request; the provider may filter it to the given sensors, e.g. by area | One, whatever the number of stations |

Station selection and map page plan with `requests_per_refresh()`, the hub fetches by the
base class ([Polling and API access](data-flow.md)).

### Networks read per area

A network not tied to a city (openSenseMap, Netatmo) is read per `Area`: the area around the nearest
point of a grid of `AREA_GRID_DEG`, reaching `AREA_RADIUS_M` beyond any location of its grid
cell.

- Each area has its own hub: limits, budget, cache and stored station list
  (`urban_weather.<network>_<latitude>_<longitude>.stations`) are shared only by the
  locations of one grid cell.
- A city network location can add stations of an area network (`extra_network` option). The
  coordinator then reads that area's hub next to its own, and the hub's bulk request and
  budget include them (`hub_entries()`).
- `urban_weather: opensensemap: false` in `configuration.yaml` turns the network off
  (`network_active()`): no hub of it is created.
- Networks in `ACCOUNT_NETWORKS` (Netatmo) are read with the user's account: the config flow
  requests nothing before the user chooses them, they are not offered as extra stations, and
  health check and station map leave them out.

!!! note "Reference data is optional"
    Without it, `lcz()` and `district()` return `None` and the flow falls back to
    `DEFAULT_ENVIRONMENT` and the network's `area`.

## Setting up a location

```mermaid
sequenceDiagram
    participant HA as Home Assistant
    participant Init as async_setup_entry
    participant Hub as ClimateHub
    participant Coord as ClimateCoordinator
    HA->>Init: config entry
    Init->>Hub: async_get_hub(network) (created on first use)
    alt unknown network
        Init-->>HA: ConfigEntryError
    end
    Init->>Hub: async_get_stations()
    alt no list from API and none stored
        Hub-->>Init: StationListUnavailableError
        Init-->>HA: ConfigEntryNotReady (retried)
    end
    Init->>Init: map selected sensor ids to stations
    alt none of them exists
        Init->>Init: sync repair issues with the selection
        Init-->>HA: ConfigEntryError (area network: ConfigEntryNotReady, no repair issues)
    end
    Init->>Coord: create, first refresh
    Coord->>Coord: _async_setup: sync repair issues with the selection
    Coord->>Hub: measurements of all selected sensors
    Init->>HA: forward sensor and weather platforms
```

Sensors are created only for values a selected sensor measures (`parameters` of the API
sensor). Option changes reload the entry (`OptionsFlowWithReload`).

## Station map page

The map is an external step of the config flow, served by Home Assistant itself:

```mermaid
sequenceDiagram
    participant Flow as Config flow
    participant Map as MapView
    participant Browser
    Flow->>Map: MapSessions.create(flow, selection, payload)
    Flow-->>Browser: external step with /api/urban_weather/map/{token}
    Browser->>Map: GET page (payload embedded)
    Browser->>Browser: Leaflet map, tiles of the network
    Browser->>Map: POST stations and wind station
    Map->>Map: StationSelection.validate()
    Map->>Flow: async_configure(map_selection)
    Flow->>Flow: external step done, create or update the entry
```

- The page needs no Home Assistant login, so the link is an unguessable token that is bound
  to the flow and expires after `MAP_SESSION_TTL`. Responses are not cached.
- The server validates the selection again; the page only helps to stay within the budget.
- `www/map.js` repeats the budget rules of `StationSelection` to show the interval live.
  The cost per refresh comes with the payload (`budget.requests`), so the page follows the
  request model of the provider. Change both together.
- Texts come from the `map_page` selector in `strings.json`, in the system language.
- Leaflet is vendored in `www/leaflet/`; static files are served under `STATIC_URL` with a
  content hash as cache buster.

## Config entry

`VERSION = 1`, no migrations yet. Changes to this format need a migration (see
[`AGENTS.md`](https://github.com/CodeBrauer/ha-urban-weather/blob/main/AGENTS.md#home-assistant-specifics)).

| Part | Key | Content |
|---|---|---|
| `unique_id` | | `"{latitude:.3f}_{longitude:.3f}"`, so locations closer than about 100 m are duplicates |
| `data` | `latitude`, `longitude` | Location |
| | `radius` | Search radius in metres (`DEFAULT_SEARCH_RADIUS_M`, `MIN_SEARCH_RADIUS_M` to `MAX_SEARCH_RADIUS_M`) |
| | `environment` | `dense`, `open_built`, `industrial` or `green` (`Environment`) |
| | `network` | Network id (`Network.id`, key of `PROVIDERS` or `AREA_PROVIDERS`), fixed for the life of the entry |
| | `area` | Only for a network in `AREA_PROVIDERS`: centre of the location's area as `[latitude, longitude]`; changes when reconfigure moves the location to another grid cell |
| `options` | `temperature_sensors` | API sensor ids of the temperature stations |
| | `wind_sensor` | API sensor id of the wind station or `null` |
| | `scan_interval` | Update interval in minutes (`SCAN_INTERVAL_CHOICES_MIN`) |
| | `dew_point_offset` | Dew point correction in K |
| | `extra_network` | Only for a city network, optional: stations added from an area network as `{"network", "area", "temperature_sensors"}` (`ExtraNetwork`), or `null` |

Entities have the unique id `{entry_id}_{key}` (`key` of the entity description, `weather`
for the weather entity) and belong to one service device per entry. From 1.0.0 on, entity
ids, unique ids and this format are stable.

## Repair issues

| Issue id | Data | Created by |
|---|---|---|
| `station_offline_{entry_id}_{sensor_id}` | `entry_id`, `sensor_id` | Coordinator, no valid data for the network's `offline_after` |
| `extra_station_offline_{entry_id}_{sensor_id}` | `entry_id`, `sensor_id` | Coordinator, a listed extra box with no valid data for the network's `offline_after` |
| `station_removed_{entry_id}_{sensor_id}` | `entry_id`, `sensor_id` | Coordinator, 404 from the API; setup, sensor missing from the station list |
| `new_stations_{entry_id}_{sensor ids joined by -}` | `entry_id` | Coordinator, new sensors in a recommendation that fits the budget |

All issues are fixable and handled by `StationRepairFlow`. The id of a suggestion contains
its sensors, so an ignored suggestion stays ignored while a different one is raised anew.
Issues of sensors that are no longer selected are deleted on setup, also after it switched
to the [successor of a replaced sensor](data-flow.md#replaced-sensors), all issues of an
entry when it is removed.
