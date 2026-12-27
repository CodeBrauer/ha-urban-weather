<!-- source: 15dfe7b3d25b2ca31325094408eaa43674ce9fd8 -->
# Abfragen und API-Zugriff

Jeder API-Zugriff läuft über den `ClimateHub` des Messnetzes (`hub.py`). Die `RequestLimits`
im Provider-Modul jedes Messnetzes bilden die Limits der API pro IP nach; für Nutzer stehen
sie unter [API-Limits](../user/api-limits.md).

## Aktualisierungszyklus

Jeder `ClimateCoordinator` läuft alle `scan_interval` Minuten. Er kann früher
aktualisieren, um der gemeinsamen Abfrage eines städtischen Messnetzes zu folgen.

```mermaid
sequenceDiagram
    participant Coord as ClimateCoordinator
    participant Hub as ClimateHub
    participant API as Klima-API
    Coord->>Hub: async_get_stations() (Prüfung auf neue Stationen)
    Coord->>Hub: async_get_stations() des Gebiets der Zusatzboxen, falls vorhanden
    loop jeder gewählte Temperatursensor, dann der Windsensor
        Coord->>Hub: async_get_measurements(sensor)
        alt kürzer als die Cache-Dauer im Cache
            Hub-->>Coord: Messwerte aus dem Cache
        else Budget frei
            Hub->>API: GET /measurements/{id}
            alt 200
                API-->>Hub: letzte 60 Minuten
                Hub-->>Coord: Messwerte (zwischengespeichert)
            else 429
                API-->>Hub: Retry-After
                Hub->>Hub: Limiter sperren
                Hub-->>Coord: RequestDeferredError
            else 404
                Hub-->>Coord: SensorNotFoundError
            end
        else kein Budget
            Hub-->>Coord: RequestDeferredError(wait)
        end
        Coord->>Coord: neueste gültige Messung, Hinweise offline/entfernt
    end
    opt eine Abfrage wurde verschoben
        Coord->>Coord: Nachhol-Refresh nach wait + CATCH_UP_MARGIN_S planen
    end
    Coord->>Coord: estimate() oder letzte Werte behalten
```

- Ein verschobener Sensor nutzt seine Messwerte aus dem Cache, auch wenn sie älter als die
  Cache-Dauer sind; der Nachhol-Refresh fragt ihn ab, sobald das Budget es zulässt. Es ist
  immer nur ein Nachholen gleichzeitig geplant.
- Die Cache-Dauer ist `MEASUREMENT_CACHE_TTL`. In einem städtischen Messnetz mit einem
  `BulkProvider` ist sie das kürzeste Aktualisierungsintervall der aktivierten Standorte
  minus `SHARED_RESPONSE_MARGIN`. Das Messnetz sendet so die Abfragen seines häufigsten
  Standorts, egal wie viele es gibt.
- Ein Standort, der eine ältere Antwort aus dem Cache liest, kann früher aktualisieren,
  sobald die nächste gemeinsame Abfrage fällig ist (`next_response_in()`).
- Bei einem Ausfall teilen sich laufende Standorte eine fehlgeschlagene Antwort bis zum
  Ende des kürzesten Aktualisierungsintervalls. Bei der Einrichtung gilt nur
  `SHARED_FAILURE_TTL`. Bei einem Rate-Limit gelten weiterhin die Wartezeit der API
  und das Nachholen der Abfrage.
- Folgt ein städtischer Standort einer gemeinsamen Abfrage, verwendet er Messwerte des
  openSenseMap-Gebiets aus dem Cache, bis sein eigenes Aktualisierungsintervall abgelaufen
  ist. Bei der ersten Aktualisierung nach Einrichtung oder Neuladen gilt die übliche
  Cache-Dauer des Gebiets.
- Ein Lock pro Sensor verhindert, dass zwei Standorte denselben Sensor gleichzeitig
  abfragen; der zweite bekommt das Ergebnis aus dem Cache.
- Bei einem `BulkProvider` gilt ein Lock für das ganze Messnetz: Fehlt ein Wert im Cache,
  holt eine Abfrage die Sensoren aller aktivierten Standorte und cacht jede Station der
  Antwort, nicht nur die genutzten. So teilen sich die Standorte eine Abfrage pro
  Aktualisierung. Ein genutzter Sensor, der in der Antwort fehlt, wird ohne Messwerte
  gecacht; andere Stationen behalten ihre letzten, die bis zum `max_age` des Messnetzes
  gelten. Entfernte Sensoren zeigt die Stationsliste statt eines `404`.

## Rate-Limiter

`RateLimiter` merkt sich die Zeitpunkte der letzten Abfragen und prüft gleitende Fenster:

| Limiter | Fenster (Beispiel: Mannheim) |
|---|---|
| Messwerte | 4 pro 120 s, 30 pro 3600 s (`MEASUREMENT_LIMITS`) |
| Stationsliste | 2 pro 900 s, 4 pro 3600 s (`SENSOR_LIST_LIMITS`) |

Eine `429` sperrt den Limiter für `Retry-After` Sekunden (`DEFAULT_RETRY_AFTER_S`, wenn der
Header fehlt). Abgelehnte Abfragen zählen bei der API mit, deshalb versucht es die
Integration nie früher erneut. Die erste `429` einer Serie wird als Warnung protokolliert,
die folgenden auf Debug-Level.

`RequestStore` erhält den Zustand aller Limiter über einen Neustart in einer Datei,
`.storage/urban_weather.requests`, mit einem Eintrag pro Limiter (`mannheim.measurements`,
`opensensemap_51.50_7.50.stations`). Ein Eintrag enthält das Alter jeder Abfrage und die
restliche Wartezeit beim Speichern, nur `saved_at` hängt also von der Systemuhr ab: Eine
zurückgestellte Uhr zählt, als wäre keine Zeit vergangen, eine vorgestellte als vergangene
Zeit. Geschrieben wird die Datei `REQUESTS_SAVE_DELAY_S` nach einer Abfrage und beim
normalen Beenden; ein Absturz verliert die Abfragen aus dieser Zeit. Einträge ohne Abfrage
in ihren Fenstern entfallen, die eines nicht genutzten Messnetzes oder Gebiets nach
`UNUSED_REQUESTS_MAX_AGE_S`. Unbrauchbare Daten werden ignoriert.

Der Limiter setzt nur die harten Limits durch. Im normalen Betrieb darunter zu bleiben, ist
Aufgabe des geplanten Budgets (`PLANNED_BUDGET_PER_HOUR`), das `StationSelection` bei der
Stationswahl prüft. Jeder Standort kostet pro Aktualisierung `requests_per_refresh()` des
Providers: eine Abfrage pro Sensor, oder eine bei einem Bulk-Provider, wo nur
`MAX_SELECTED_STATIONS` die Zahl der Stationen begrenzt. Die Standorte eines Messnetzes
summieren sich, außer sie teilen sich eine Sammelabfrage: Dann zählt nur der häufigste
(`combined_requests()`).

Der Mannheimer Hub speichert `allow_unlimited_requests` in `urban_weather.mannheim.settings`.
Bei aktivierter Option überspringt die Auswahl die Mannheimer Budgetprüfung und erlaubt
`CANDIDATE_STATIONS`. Der Limiter für Messwerte überspringt das Stundenfenster, behält
aber den Verlauf für das Wiedereinschalten des Limits. Hinzugefügte openSenseMap-Stationen
behalten ihre eigenen Limits.

Das Kontingent von Netatmo gehört zum Konto, deshalb teilen sich alle Gebiete den Limiter von
`NetatmoAccount` (`ACCOUNT_LIMITS`). Eine Abfrage wartet bis zu `PACE_WINDOW_S`, bis sie an der
Reihe ist; dauert es länger, wird sie verschoben. HTTP 500 und 503 sind dort vorübergehende
Fehler und werden bis zu `MAX_RETRIES`-mal wiederholt. Den Fehler eines solchen Providers
(`retries_requests`) merkt sich der Hub eine Weile, statt für jede Station neu zu fragen.

## Stationsliste

```mermaid
flowchart TD
    Call[async_get_stations] --> Mem{Im Speicher und jünger<br>als SENSOR_LIST_MAX_AGE?}
    Mem -- ja --> Return([Stationen])
    Mem -- nein --> Load[Gespeicherte Kopie laden und Stationsliste erstellen]
    Load --> Age{Nutzbar und jünger<br>als SENSOR_LIST_MAX_AGE?}
    Age -- ja --> Return
    Age -- nein --> Fetch{Im Rahmen des Limiters abfragen,<br>Payloads zusammenführen und Stationsliste erstellen}
    Fetch -- nutzbar --> Save[Erstes Auftauchen aktualisieren und Payload speichern]
    Save --> Return
    Fetch -- fehlgeschlagen oder unbrauchbar --> Stored{Nutzbare gespeicherte Kopie<br>beliebigen Alters?}
    Stored -- ja --> Return
    Stored -- nein --> Error([StationListUnavailableError])
```

Die gespeicherte Kopie (`.storage/urban_weather.<network>.stations`) enthält den rohen
Payload, den Abrufzeitpunkt, die damaligen Felder des Messnetzes, für jeden Sensor, wann
er zum ersten Mal auftauchte, und die Nachfolger ausgetauschter Sensoren. Beim ersten
Abruf ohne Historie gelten alle Sensoren als bekannt, neu sind also nur später
hinzugekommene. Ein Sensor gilt `NEW_STATION_PERIOD` lang als neu. Vor dem Speichern kann der Provider den frischen Payload mit dem
gespeicherten zusammenführen (`merge_station_payloads()`); der FMI-Provider behält so
Stationen, die erst kürzlich verstummt sind. Liest eine Version andere Felder, wird die
Liste unabhängig von ihrem Alter aktualisiert. Fehlt dabei ein genutzter Sensor, seine
Temperatur oder sein Wind, gilt die gespeicherte Liste weiter, bis sie einen Tag alt ist.
Ein GeoJSON-Provider übernimmt alte Messwerte nur, wenn die Antwort mindestens eine
Station mit Position und einem erkannten Messwert enthält. FMI braucht aktuelle Messwerte
für mindestens eine Station des Messnetzes mit Position. Bei einem städtischen Messnetz
gilt der Abruf als erfolgreich, wenn die zusammengeführte Liste mindestens eine Station
enthält. Scheitert der Abruf, behält die Integration eine nutzbare gespeicherte Liste samt
Abrufzeitpunkt und versucht es im Rahmen des Abfrage-Budgets erneut. Bei einem
gebietsbezogenen Messnetz kann sie eine leere Liste speichern, die er nach
`EMPTY_AREA_LIST_MAX_AGE` erneut abfragt.

### Ausgetauschte Sensoren

Tauscht ein Betreiber die Messtechnik einer Station aus, bekommt der Sensor eine neue ID.
Jede Aktualisierung der Liste vergleicht die gespeicherten Stationen mit den neuen:
`find_successors()` liefert die neue ID eines fehlenden Sensors, wenn genau ein gelisteter
Sensor denselben Namen, dessen Temperatur- oder Windrolle und eine Position innerhalb von
`SUCCESSOR_RADIUS_M` hat. Der Nachfolger übernimmt den Zeitpunkt, zu dem der Sensor zum
ersten Mal auftauchte, und wird daher nicht als neue Station vorgeschlagen. Ein Nachfolger
wird vergessen, sobald die alte ID wieder in der Liste steht oder er selbst ohne eigenen
Nachfolger aus der Liste verschwindet, den Ort wechselt oder einen anderen Namen bekommt.

Nur das Setup eines Standorts ändert dessen Auswahl (`async_follow_replaced_sensors()`),
bevor es die Optionen liest, und erstellt eine Benachrichtigung. Der Stationssensor behält
seinen Registry-Eintrag, der auf die neue Sensor-ID umzieht. Ein laufender Standort,
der einen Nachfolger findet, fragt bei dieser Aktualisierung keine Messwerte ab und plant
sein eigenes Neuladen. In gebietsbezogenen Messnetzen gibt es keine Nachfolger: Deren
Stationen verschwinden aus der Liste, solange sie stumm sind.

## Gehaltene Werte und Verfügbarkeit

```mermaid
stateDiagram-v2
    state "Aktuell" as Current
    state "Gehalten" as Kept
    state "Nicht verfügbar" as Unavailable
    [*] --> Current
    Current --> Current: Messungen
    Current --> Kept: keine Messungen, neueste gehaltene<br>Messung innerhalb der Haltezeit
    Kept --> Current: Messungen
    Kept --> Unavailable: Haltezeit überschritten
    Current --> Unavailable: keine Messungen und<br>nichts zu halten
    Unavailable --> Current: Messungen
```

- Eine Messung zählt, wenn sie die neueste einer Station innerhalb von
  `max_age` des Messnetzes (standardmäßig `MAX_MEASUREMENT_AGE`) mit plausibler Temperatur
  ist; unplausible Werte werden aus ihr entfernt. Eine Station ohne eine solche Messung
  liefert keine.
- Die Haltezeit ist `max(KEEP_VALUES_MIN_AGE, KEEP_VALUES_INTERVALS × scan_interval,
  KEEP_VALUES_AGE_FACTOR × max_age)` (`max_age` des Messnetzes),
  gerechnet ab der neuesten Messung der gehaltenen Schätzung.
- Nicht verfügbar heißt, die Aktualisierung hat `UpdateFailed` ausgelöst:
  `waiting_for_budget` (mit `retry_after`), wenn Abfragen verschoben wurden, sonst
  `no_recent_data`.

## Reparaturhinweise bei der Aktualisierung

Jede Aktualisierung

- prüft, ob die aktuelle Empfehlung neue Sensoren enthält, und legt den Hinweis
  `new_stations` an, ersetzt oder löscht ihn (nicht in Crowdsourcing-Netzen),
- setzt `station_offline`, wenn ein Sensor so lange keine Messung hatte wie `offline_after` des Netzes
  (gezählt ab dem Start des Coordinators), und löscht ihn sonst,
- setzt `station_removed` bei einer 404 vom eigenen Messnetz des Standorts und löscht ihn,
  sobald wieder Messwerte des Sensors ankommen, abgerufen oder aus dem Cache,
- verwendet `extra_station_offline` für zusätzliche openSenseMap-Boxen, die noch in der Liste stehen.
