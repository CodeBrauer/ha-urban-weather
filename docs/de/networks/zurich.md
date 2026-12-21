<!-- source: 7c59f0c21968016430799926f38d141d40a7228f -->
# Stadtklimamessnetz Zürich

| | |
|---|---|
| Betreiber | Stadt Zürich, Umwelt- und Gesundheitsschutz (UGZ) |
| Messnetz | Stadtklima Zürich, aktuelle Messungen |
| Plattform | GeoJSON-Datei, [stadtklima-zuerich.ch](https://stadtklima-zuerich.ch/) |
| Endpunkt | `https://stadtklima-zuerich.ch/ogd/v1/measurements/latest.geojson` |
| Zugriff | Öffentlich, kein Schlüssel |
| Lizenz | CC0 |
| Quellenangabe | Stadt Zürich (UGZ), CC0 (stadtklima-zuerich.ch) |
| Kartenkacheln | osm.ch (OpenStreetMap, Swiss Style) |
| Messnetz-ID | `zurich` |

## Abdeckung

Mehr als 100 Stationen in ganz Zürich. Alle messen Temperatur und Luftfeuchte; Luftdruck,
Globalstrahlung und Wind liefert das Messnetz nicht.

## Stationskarte

<div class="station-map"></div>

## Daten

- Die Datei ist eine GeoJSON-FeatureCollection mit einem Punkt pro Messpunkt und dessen
  letzten Werten.
- Jeder Messpunkt ist eine eigene Station; seine `location_id` ist der Stationscode.
- Keine Standortdaten: [Empfehlung nach Entfernung](../user/stations.md#messnetze-ohne-standortdaten).

## Limits

Es sind keine Limits dokumentiert. Der Server hält die Datei 60 Sekunden im Cache; die
Integration nutzt dieselbe Obergrenze wie für Dortmund.

| Maßnahme | Wert |
|---|---|
| Stationsliste | Höchstens einmal am Tag aktualisiert und lokal gespeichert |
| Messwert-Cache | 1 Minute kürzer als das kürzeste Aktualisierungsintervall aller Standorte, die ihn sich teilen |
| Gesendete Abfragen | Höchstens 2 pro Minute und 60 pro Stunde |
| Geplante Abfragen | Höchstens 60 pro Stunde für alle Standorte zusammen |

Eine Abfrage liefert alle Stationen, die Anzahl der Stationen kostet also nichts:
[wie viele Stationen passen](../user/api-limits.md#eine-abfrage-fur-alle-stationen-alle-anderen-messnetze).

## Besonderheiten

- Stationen ohne Temperaturwert bleiben außen vor.
- Die IDs der Messpunkte sind Zahlen; die Integration nutzt sie als Text.
