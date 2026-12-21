<!-- source: 36c0c17d5b382052d3f5b22b25caddb6c914bf6c -->
# Smart Climate Luftklima Basel

| | |
|---|---|
| Betreiber | Kanton Basel-Stadt, mit meteoblue |
| Messnetz | Smart Climate Luftklima |
| Plattform | Opendatasoft, [Datensatz 100009](https://data.bs.ch/explore/dataset/100009/) |
| Endpunkt | `https://data.bs.ch/api/explore/v2.1` |
| Zugriff | Öffentlich, kein Schlüssel |
| Lizenz | CC BY 4.0 |
| Quellenangabe | Kanton Basel-Stadt, CC BY 4.0 (data.bs.ch) |
| Kartenkacheln | osm.ch |
| Messnetz-ID | `basel` |

## Abdeckung

Etwa 70 aktive Stationen in Basel und Umgebung; einige liegen jenseits der Grenze in
Deutschland und Frankreich. Viele hängen an Straßenlaternen. Alle messen Temperatur. Das
Messnetz veröffentlicht auch Niederschlag. Werte, die Luftfeuchte voraussetzen, bleiben
nicht verfügbar. Dazu zählen Taupunkt und gefühlte Temperatur.

## Stationskarte

<div class="station-map"></div>

## Daten

- Der Datensatz ist eine Zeitreihe, kein Eintrag pro Sensor: Jeder Sensor meldet etwa einmal
  pro Stunde, mit Lücken. Die Integration nutzt den neuesten Eintrag jedes Sensors, der einen Wert hat.
- Die Niederschlagsmenge der letzten Stunde (`meta_rain_1h_val`, in mm) ergibt die mittlere
  Intensität in mm/h für diese Stunde.
- Jede Abfrage hat ein Zeitfenster, weil der ganze Datensatz Millionen Einträge enthält: Die
  Stationsliste blickt 7 Tage zurück, die Messwerte 3 Stunden. Sensoren, die tagelang
  schweigen, bleiben als Offline-Stationen in der Liste.
- Ein Messwert gilt 120 statt der üblichen 40 Minuten, damit die stündlichen Werte nicht in
  einem großen Teil jeder Stunde wegfallen. Die letzten Werte bleiben 180 Minuten erhalten.
- Stations-ID und Sensor-ID sind die des Datensatzes, ein Sensor pro Station; der Stationsname steht vor dem Code.
- Keine Standortdaten: [Empfehlung nach Entfernung](../user/stations.md#messnetze-ohne-standortdaten).

## Limits

Jede Antwort meldet ein Kontingent von 500.000 Abfragen pro Tag (etwa 20.800 pro Stunde);
weitere Limits sind nicht dokumentiert.

| Maßnahme | Wert |
|---|---|
| Stationsliste | Höchstens einmal am Tag aktualisiert und lokal gespeichert |
| Messwert-Cache | 1 Minute kürzer als das kürzeste Aktualisierungsintervall aller Standorte, die ihn sich teilen |
| Gesendete Abfragen | Höchstens 2 pro Minute und 60 pro Stunde |
| Geplante Abfragen | Höchstens 60 pro Stunde für alle Standorte zusammen |

Eine Abfrage liefert alle Stationen, die Anzahl der Stationen kostet also nichts:
[wie viele Stationen passen](../user/api-limits.md#eine-abfrage-fur-alle-stationen-alle-anderen-messnetze).

## Besonderheiten

- Die Werte sind Rohdaten, die der Betreiber nicht auf Plausibilität prüft.
