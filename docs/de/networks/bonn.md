<!-- source: 09f76776aa23790c94f4a23455597d18f31a941c -->
# Klimamessnetz Bonn

| | |
|---|---|
| Betreiber | Bundesstadt Bonn |
| Messnetz | Klimamessnetz Bonn |
| Plattform | CSV-Datei der Urban Data Platform Bonn |
| Endpunkt | `https://storage.udp.bonn.de/public/klimasensoren/downloads/klimasensoren-15min.csv` |
| Zugriff | Öffentlich, kein Schlüssel |
| Lizenz | dl-de/by-2-0 |
| Quellenangabe | Datengrundlage: Bundesstadt Bonn, www.bonn.de |
| Kartenkacheln | basemap.de |
| Messnetz-ID | `bonn` |

## Abdeckung

45 Stationen in Bonn, mit den Sensortypen SMC30 und SHT35. Alle messen Temperatur und
Luftfeuchte; SHT35-Stationen haben keinen Luftdruck.

## Stationskarte

<div class="station-map"></div>

## Daten

- Der Export enthält eine Zeile pro Station mit den neuesten Werten, Position und Zeit.
- Ein Messwert gilt 60 statt der üblichen 40 Minuten.
- Stations-ID und Name sind der Sensorname aus dem Export, ein Sensor pro Station.
- Keine Standortdaten: [Empfehlung nach Entfernung](../user/stations.md#messnetze-ohne-standortdaten).

## Limits

Es sind keine Limits dokumentiert.

| Maßnahme | Wert |
|---|---|
| Stationsliste | Höchstens einmal am Tag aktualisiert und lokal gespeichert |
| Messwert-Cache | 1 Minute kürzer als das kürzeste Aktualisierungsintervall aller Standorte, die ihn sich teilen |
| Gesendete Abfragen | Höchstens 2 pro 15 Minuten und 6 pro Stunde; der Spielraum über dem Plan ist für Neustarts |
| Geplante Abfragen | Höchstens 4 pro Stunde für alle Standorte zusammen |

Eine Abfrage liefert alle Stationen, die Anzahl der Stationen kostet also nichts:
[wie viele Stationen passen](../user/api-limits.md#eine-abfrage-fur-alle-stationen-alle-anderen-messnetze).

## Besonderheiten

- Der Export kann verstummte Stationen auslassen. Eine Station bleibt nach ihrer letzten
  Messung 3 Tage in der Liste.
