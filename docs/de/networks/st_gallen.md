<!-- source: 6a27da980c754c00f1f811cc6a7278ab9fc43ab9 -->
# Luftwerte St. Gallen

| | |
|---|---|
| Betreiber | St.Galler Stadtwerke (sgsw), Stadt St. Gallen |
| Messnetz | Luftwerte in der Stadt St.Gallen |
| Plattform | Opendatasoft, [Datensatz luftwerte-stadt-stgallen](https://daten.stadt.sg.ch/explore/dataset/luftwerte-stadt-stgallen/) |
| Endpunkt | `https://daten.stadt.sg.ch/api/explore/v2.1` |
| Zugriff | Öffentlich, kein Schlüssel |
| Lizenz | CC BY 4.0 |
| Quellenangabe | St.Galler Stadtwerke (sgsw), CC BY 4.0 (daten.stadt.sg.ch) |
| Kartenkacheln | osm.ch |
| Messnetz-ID | `st_gallen` |

## Abdeckung

14 Stationen in St. Gallen: 7 Quartierstationen und 7 Decentlab-Sensoren, diese meist im
Zentrum. Die Integration bietet nur die Temperatur an.

## Stationskarte

<div class="station-map"></div>

## Daten

- Der Datensatz ist eine Zeitreihe mit einem Mittelwert pro Sensor und Stunde, veröffentlicht
  kurz nach der vollen Stunde. Die Integration nutzt den neuesten.
- Jede Abfrage hat ein Zeitfenster: Die Stationsliste blickt 3 Tage zurück, die Messwerte 3
  Stunden.
- Ein Messwert gilt 120 statt der üblichen 40 Minuten, damit die stündlichen Werte nicht
  wegfallen. Die letzten Werte bleiben 180 Minuten erhalten.
- Ein Sensor pro Station; der Stationscode ist der Name des Sensors im Datensatz, zum Beispiel
  `Sonnenhalde(1009)` oder `Decentlab | SHT35 | 2858`.
- Keine Standortdaten: [Empfehlung nach Entfernung](../user/stations.md#messnetze-ohne-standortdaten).

## Limits

Jede Antwort meldet ein Kontingent von 5.000 Abfragen pro Tag (etwa 208 pro Stunde); weitere
Limits sind nicht dokumentiert.

| Maßnahme | Wert |
|---|---|
| Stationsliste | Höchstens einmal am Tag aktualisiert und lokal gespeichert |
| Messwert-Cache | 1 Minute kürzer als das kürzeste Aktualisierungsintervall aller Standorte, die ihn sich teilen |
| Gesendete Abfragen | Höchstens 2 pro Minute und 12 pro Stunde |
| Geplante Abfragen | Höchstens 6 pro Stunde für alle Standorte zusammen |

Eine Abfrage liefert alle Stationen, die Anzahl der Stationen kostet also nichts:
[wie viele Stationen passen](../user/api-limits.md#eine-abfrage-fur-alle-stationen-alle-anderen-messnetze).

## Besonderheiten

- Der Sensor `Decentlab | SHT35 | 2862` misst im Dezember konstant 22 °C, hängt also in einem
  Innenraum. Die Integration lässt ihn weg.
- Die Luftfeuchte wird nicht angeboten: Die Decentlab-Sensoren melden bis zu 119 %, die
  Quartierstationen liegen in Stunden mit ähnlicher Temperatur 5 bis 13 Prozentpunkte über der
  MeteoSchweiz-Station St. Gallen.
- Die Temperatur passt zu dieser MeteoSchweiz-Station: Über zwei Wochen im Dezember 2026 wichen
  die 14 Stationen im Mittel um -1,4 bis +0,3 °C ab. Sie liegt am Hang auf 776 m; bei einer
  Inversion sind die Stationen im Tal mehrere Grad kälter.
