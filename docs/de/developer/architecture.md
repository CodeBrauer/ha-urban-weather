<!-- source: fb65403e89398e9fea5aaa8afb48a677d9f66657 -->
# Architektur

Die Integration liegt in `custom_components/urban_weather/`. Die Konventionen für die
Arbeit daran (Befehle, Tests, Commits, Versionierung) stehen in
[`AGENTS.md`](https://github.com/CodeBrauer/ha-urban-weather/blob/main/AGENTS.md).

## Komponenten

```mermaid
flowchart TB
    subgraph External[Extern]
        API[(API des Messnetzes)]
        Tiles[(Kartenkacheln)]
    end
    subgraph HA[Home Assistant]
        subgraph HubBox[ClimateHub, einer pro Messnetz]
            Limiter[RateLimiter<br>Messwerte + Stationsliste]
            Cache[Messwert-Cache]
            List[Stationsliste<br>Store + erstes Auftauchen]
        end
        subgraph ProviderBox[Provider, einer pro API-Typ]
            Client[HTTP-Client + Parsing]
            Ref[ReferenceData<br>optionale Standortdaten]
        end
        Store[(.storage/<br>urban_weather.network.stations<br>urban_weather.requests)]
        subgraph Entry[Pro Config Entry]
            Coord[ClimateCoordinator]
            Sensors[Sensor-Entitäten]
            Weather[Wetter-Entität]
        end
        Flows[Config-, Options- und Repair-Flows]
        Selection[StationSelection<br>Empfehlung + Budget]
        MapView[MapView<br>HTTP-Seite ohne Login]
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

Provider, einer pro API-Typ:

| Modul | Aufgabe |
|---|---|
| `provider.py` | Interface `Provider`, Konfiguration `Network`, gemeinsame Typen (`ApiSensor`, `Measurement`, `Area`) und Fehlertypen (`ApiRateLimitError`, `SensorNotFoundError`, …) |
| `providers/` | `PROVIDERS` (Messnetz-Id → Provider-Factory), `AREA_PROVIDERS` (Messnetze ohne feste Stadt: Messnetz-Id → Provider-Factory für ein Gebiet), `async_create_provider()`, ein Paket pro Messnetz |
| `providers/mannheim/` | Messnetz `MANNHEIM` und `MannheimProvider`: HTTP-Client für `/sensors` und `/measurements/{id}` (`api.py`), Gruppieren der Sensoren zu Stationen (`stations.py`), mitgelieferter Metadatenkatalog, LCZ-Raster und Stadtteilnamen (`reference.py`, `data/`) |
| `providers/opendatasoft.py`, `providers/geojson.py` | Generische Provider für eine Plattform: `OpendatasoftProvider` (Dortmund, Basel, St. Gallen) und `GeoJsonProvider` (Bern, Zürich, Karlsruhe, Dresden, Münster, Stuttgart: Dateien, Abfragen eines ArcGIS FeatureServer und WFS). Ein Messnetz darauf ist Konfiguration mit einem `Network` in `providers/<city>.py` |
| `providers/bonn.py` | Messnetz `BONN` und `BonnProvider`: ein `GeoJsonProvider`, der einen CSV-Export mit einer Zeile pro Station liest |
| `providers/geosphere.py` | `GeoSphereProvider` für Wien und Innsbruck: die aktuellen Werte von GeoSphere als GeoJSON mit einem Array pro Parameter, umgeformt in die Features, die der `GeoJsonProvider` liest; eine Stadt ist eine Stationsliste mit einem `Network` (`providers/vienna.py`, `providers/innsbruck.py`) |
| `providers/madrid.py` | `MadridProvider` für Madrid: eine JSON-Datei im Breitformat (ein Wert und ein Gültigkeitskennzeichen pro Stunde des Tages), Positionen aus einer Stationsliste als CSV |
| `providers/buerstadt_lampertheim.py` | Messnetz `BUERSTADT_LAMPERTHEIM` und `BuerstadtLampertheimProvider`: die NGSI-LD-Entitäten `WeatherObserved` eines Dashboards (JSON des Dashboard-Backends), jede mit dem neuesten Wert pro Größe |
| `providers/fmi.py` | `FmiProvider` für den SmartMet-Timeseries-Dienst des FMI: Werte eines Stadtwetter-Producers nach Stations-ID, Stationsliste aus der Karten-App des FMI; Helsinki und Tampere sind je eine `FmiCity` mit einem `Network` (`providers/helsinki.py`, `providers/tampere.py`) |
| `providers/opensensemap.py` | Messnetz `OPENSENSEMAP` und `OpenSenseMapProvider`: die Outdoor-Boxen eines Gebiets mit ihren neuesten Werten in einer Abfrage (experimentell); Werte erkannt an Einheit und Titel (`classify()`) |
| `providers/netatmo.py`, `providers/netatmo_account.py` | Messnetz `NETATMO` und `NetatmoProvider`: mehrere Felder pro Stationsliste und Aktualisierung (experimentell). `NetatmoAccount` ist die einzige Stelle, die das Token der Core-Integration `netatmo` liest; eine Instanz mit einem Limiter für alle Gebiete, mit Wiederholungen und Reparaturhinweisen |

Kern, unabhängig vom Messnetz:

| Modul | Aufgabe |
|---|---|
| `hub.py` | `ClimateHub`, einer pro Messnetz oder pro Gebiet eines Messnetzes in `AREA_PROVIDERS` (`async_get_hub()`, `async_get_entry_hub()`): Rate-Limiter, Messwert-Cache, Stationsliste mit gespeicherter Kopie und Zeitpunkt des ersten Auftauchens |
| `rate_limiter.py` | `RateLimiter`, `RequestStore` (erhält die Limiter über einen Neustart), `RequestDeferredError` |
| `stations.py` | `Station`, `recommend()`, `networks_in_range()` |
| `selection.py` | `StationSelection`: Empfehlung, Abfrage-Budget und Beschriftungen, gemeinsam für alle Flows und die Karte |

Flows und Entitäten:

| Modul | Aufgabe |
|---|---|
| `config_flow.py` | Config Flow (Standort, Messnetz, Umgebung, Stationen), Reconfigure, Options Flow |
| `map_view.py`, `www/` | Kartenseite als externer Schritt des Config Flows |
| `coordinator.py` | `ClimateCoordinator`: Abfragen, Nachholen, gehaltene Werte, Reparaturhinweise |
| `aggregation.py` | Plausibilität, Ausreißer, Mediane und abgeleitete Werte |
| `sensor.py`, `weather.py` | Entitäten; Schätzung des Wetterzustands |
| `services.py` | Die Aktion `get_stations`; ihre Antwort ist öffentliche Schnittstelle |
| `repairs.py` | Fix-Flows für die Reparaturhinweise |
| `diagnostics.py` | Diagnose mit entfernten Koordinaten |
| `geo.py` | Entfernung, Richtung und Clustering ohne Home-Assistant-Imports (auch vom Build-Skript genutzt) |
| `const.py` | Intervalle und Schwellen, die für alle Messnetze gelten; die Limits eines Messnetzes stehen in seinem Provider |

## Provider

Hub, Stationsauswahl, Flows und Entitäten nutzen nur das Interface `Provider`. Eine
Provider-Klasse setzt eine Art von API um; ein Messnetz auf dieser API ist Konfiguration
(`Network`):

| `Network` | Wofür |
|---|---|
| `endpoint`, `fields` | Basis-URL und Feld-Zuordnung: Feldnamen des Messnetzes zu `Field` |
| `limits` | `RequestLimits`: Fenster der Rate-Limiter, dokumentierte und geplante Abfragen pro Stunde |
| `attribution`, `name`, `operator` | Quellenangabe und Geräteinfo der Entitäten |
| `access` | `NetworkAccess`: offen, inoffiziell (undokumentierte Schnittstelle oder keine angegebene Lizenz) oder eigene Zugangsdaten (das Konto des Nutzers); die letzten beiden bekommen einen Hinweis im Schritt „Stationen" |
| `crowd_sourced` | Private Stationen mit ungeprüftem Standort: im Schritt „Messnetz" gekennzeichnet und nie vorausgewählt, ein Hinweis im Schritt „Stationen" |
| `recommend_several` | Die nächsten Stationen kombiniert empfehlen, nie eine allein |
| `area` | Titel eines Standorts ohne bekannten Stadtteil |
| `tiles` | Hintergrundkarte der Stationskarte: `BASEMAP_DE` (Deutschland), `OSM_CH` (Schweiz) oder `OPENSTREETMAP` als Fallback, aus `providers/common.py` |

Der Provider liefert die rohe Stationsliste (der Hub speichert sie unverändert) und baut
daraus die Stationen. Seine Basisklasse legt das Abfragemodell für Messwerte fest:

| Basisklasse | Messwerte | Abfragen pro Aktualisierung |
|---|---|---|
| `SensorProvider` | `async_get_measurements(sensor_id)`: ein Sensor pro Abfrage (Mannheim) | Eine pro Sensor |
| `BulkProvider` | `async_get_all_measurements(sensors)`: alle Sensoren in einer Abfrage; der Provider darf sie auf die übergebenen Sensoren filtern, z. B. nach Gebiet | Eine, egal wie viele Stationen |

Stationsauswahl und Kartenseite planen mit `requests_per_refresh()`, der Hub fragt je nach
Basisklasse ab ([Abfragen und API-Zugriff](data-flow.md)).

### Messnetze pro Gebiet

Ein Messnetz ohne feste Stadt (openSenseMap, Netatmo) wird pro `Area` gelesen: das Gebiet um den
nächsten Punkt eines Rasters von `AREA_GRID_DEG`, das `AREA_RADIUS_M` über jeden Standort
seiner Rasterzelle hinausreicht.

- Jedes Gebiet hat einen eigenen Hub: Limits, Budget, Cache und gespeicherte Stationsliste
  (`urban_weather.<network>_<latitude>_<longitude>.stations`) teilen sich nur die Standorte
  einer Rasterzelle.
- Ein Standort eines städtischen Messnetzes kann Stationen eines Gebiets-Messnetzes
  hinzunehmen (Option `extra_network`). Der Coordinator liest dann neben seinem eigenen Hub
  auch den Hub dieses Gebiets, und dessen Sammelabfrage und Budget berücksichtigen sie
  (`hub_entries()`).
- `urban_weather: opensensemap: false` in der `configuration.yaml` schaltet das Messnetz ab
  (`network_active()`): Es wird kein Hub dafür angelegt.
- Messnetze in `ACCOUNT_NETWORKS` (Netatmo) werden mit dem Konto des Nutzers gelesen: Der
  Config Flow fragt nichts ab, bevor der Nutzer sie auswählt, sie werden nicht als
  zusätzliche Stationen angeboten, und Health-Check und Stationskarte lassen sie aus.

!!! note "Referenzdaten sind optional"
    Ohne sie geben `lcz()` und `district()` `None` zurück, und der Flow nimmt
    `DEFAULT_ENVIRONMENT` und den `area` des Messnetzes.

## Einrichten eines Standorts

```mermaid
sequenceDiagram
    participant HA as Home Assistant
    participant Init as async_setup_entry
    participant Hub as ClimateHub
    participant Coord as ClimateCoordinator
    HA->>Init: Config Entry
    Init->>Hub: async_get_hub(network) (beim ersten Aufruf angelegt)
    alt unbekanntes Messnetz
        Init-->>HA: ConfigEntryError
    end
    Init->>Hub: async_get_stations()
    alt keine Liste von der API und keine gespeichert
        Hub-->>Init: StationListUnavailableError
        Init-->>HA: ConfigEntryNotReady (wird wiederholt)
    end
    Init->>Init: gewählte Sensor-IDs den Stationen zuordnen
    alt keine davon existiert
        Init->>Init: Reparaturhinweise mit der Auswahl abgleichen
        Init-->>HA: ConfigEntryError (Gebiets-Messnetz: ConfigEntryNotReady, keine Reparaturhinweise)
    end
    Init->>Coord: anlegen, erster Refresh
    Coord->>Coord: _async_setup: Reparaturhinweise mit der Auswahl abgleichen
    Coord->>Hub: Messwerte aller gewählten Sensoren
    Init->>HA: Sensor- und Wetter-Plattform laden
```

Sensoren werden nur für Werte angelegt, die ein gewählter Sensor misst (`parameters` des
API-Sensors). Änderungen an den Optionen laden den Eintrag neu (`OptionsFlowWithReload`).

## Kartenseite

Die Karte ist ein externer Schritt des Config Flows, ausgeliefert von Home Assistant selbst:

```mermaid
sequenceDiagram
    participant Flow as Config Flow
    participant Map as MapView
    participant Browser
    Flow->>Map: MapSessions.create(flow, selection, payload)
    Flow-->>Browser: externer Schritt mit /api/urban_weather/map/{token}
    Browser->>Map: GET Seite (Payload eingebettet)
    Browser->>Browser: Leaflet-Karte, Kacheln des Messnetzes
    Browser->>Map: POST Stationen und Windstation
    Map->>Map: StationSelection.validate()
    Map->>Flow: async_configure(map_selection)
    Flow->>Flow: externer Schritt fertig, Eintrag anlegen oder aktualisieren
```

- Die Seite braucht kein Home-Assistant-Login, deshalb ist der Link ein nicht erratbares
  Token, das an den Flow gebunden ist und nach `MAP_SESSION_TTL` abläuft. Antworten werden
  nicht gecacht.
- Der Server prüft die Auswahl erneut; die Seite hilft nur, im Budget zu bleiben.
- `www/map.js` wiederholt die Budget-Regeln von `StationSelection`, um das Intervall live
  anzuzeigen. Die Kosten pro Aktualisierung kommen mit dem Payload (`budget.requests`), so
  folgt die Seite dem Abfragemodell des Providers. Ändere beide zusammen.
- Die Texte kommen aus dem Selector `map_page` in `strings.json`, in der Systemsprache.
- Leaflet liegt mitgeliefert in `www/leaflet/`; die statischen Dateien werden unter
  `STATIC_URL` mit einem Inhalts-Hash als Cache-Buster ausgeliefert.

## Config Entry

`VERSION = 1`, bisher ohne Migrationen. Änderungen an diesem Format brauchen eine Migration
(siehe [`AGENTS.md`](https://github.com/CodeBrauer/ha-urban-weather/blob/main/AGENTS.md#home-assistant-specifics)).

| Teil | Schlüssel | Inhalt |
|---|---|---|
| `unique_id` | | `"{latitude:.3f}_{longitude:.3f}"`, Standorte unter etwa 100 m Abstand sind also Duplikate |
| `data` | `latitude`, `longitude` | Standort |
| | `radius` | Suchradius in Metern (`DEFAULT_SEARCH_RADIUS_M`, `MIN_SEARCH_RADIUS_M` bis `MAX_SEARCH_RADIUS_M`) |
| | `environment` | `dense`, `open_built`, `industrial` oder `green` (`Environment`) |
| | `network` | Messnetz-Id (`Network.id`, Schlüssel von `PROVIDERS` oder `AREA_PROVIDERS`), bleibt für die Lebensdauer des Eintrags fest |
| | `area` | Nur für ein Messnetz in `AREA_PROVIDERS`: Mittelpunkt des Gebiets des Standorts als `[latitude, longitude]`; ändert sich, wenn „Neu konfigurieren" den Standort in eine andere Rasterzelle verschiebt |
| `options` | `temperature_sensors` | API-Sensor-IDs der Temperaturstationen |
| | `wind_sensor` | API-Sensor-ID der Windstation oder `null` |
| | `scan_interval` | Aktualisierungsintervall in Minuten (`SCAN_INTERVAL_CHOICES_MIN`) |
| | `dew_point_offset` | Taupunkt-Korrektur in K |
| | `extra_network` | Nur bei einem städtischen Messnetz, optional: hinzugefügte Stationen eines Gebiets-Messnetzes als `{"network", "area", "temperature_sensors"}` (`ExtraNetwork`), oder `null` |

Entitäten haben die Unique ID `{entry_id}_{key}` (`key` der Entity Description, `weather`
für die Wetter-Entität) und gehören zu einem Dienst-Gerät pro Eintrag. Ab 1.0.0 sind
Entitäts-IDs, Unique IDs und dieses Format stabil.

## Reparaturhinweise

| Issue-ID | Daten | Angelegt von |
|---|---|---|
| `station_offline_{entry_id}_{sensor_id}` | `entry_id`, `sensor_id` | Coordinator, keine gültigen Daten für `offline_after` des Netzes |
| `extra_station_offline_{entry_id}_{sensor_id}` | `entry_id`, `sensor_id` | Coordinator, gelistete Zusatzbox ohne gültige Daten für `offline_after` des Netzes |
| `station_removed_{entry_id}_{sensor_id}` | `entry_id`, `sensor_id` | Coordinator, 404 von der API; Setup, Sensor fehlt in der Stationsliste |
| `new_stations_{entry_id}_{Sensor-IDs mit - verbunden}` | `entry_id` | Coordinator, neue Sensoren in einer Empfehlung, die ins Budget passt |

Alle Hinweise sind behebbar und laufen über `StationRepairFlow`. Die ID eines Vorschlags
enthält seine Sensoren, ein ignorierter Vorschlag bleibt deshalb ignoriert, während ein
anderer neu erscheint. Hinweise zu Sensoren, die nicht mehr gewählt sind, werden beim Setup
gelöscht, auch nach dem Wechsel zum
[Nachfolger eines ausgetauschten Sensors](data-flow.md#ausgetauschte-sensoren), alle
Hinweise eines Eintrags, wenn er entfernt wird.
