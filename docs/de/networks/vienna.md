<!-- source: a2164266ffb070054a174a83026890010c57148b -->
# GeoSphere Austria Wien

| | |
|---|---|
| Betreiber | GeoSphere Austria |
| Messnetz | TAWES, die automatischen Wetterstationen des österreichischen Wetterdienstes |
| Plattform | GeoSphere Data Hub (Datensatz `tawes-v1-10min`), [Datensatzseite](https://data.hub.geosphere.at/de/dataset/tawes-v1-10min) |
| Endpunkt | `https://dataset.api.hub.geosphere.at/v1/station/current/tawes-v1-10min` |
| Zugriff | Öffentlich, kein Schlüssel |
| Lizenz | CC BY 4.0 |
| Quellenangabe | GeoSphere Austria, CC BY 4.0 |
| Kartenkacheln | OpenStreetMap |
| Messnetz-ID | `vienna` |

## Abdeckung

7 Stationen in Wien, mit größerem Abstand als bei einem dichten städtischen Netz. Sie messen
Lufttemperatur, Luftfeuchte, Wind, Luftdruck und Niederschlag.

## Stationskarte

<div class="station-map"></div>

## Daten

- Die Werte umfassen 10 Minuten. Eine Station kann später liefern als die anderen, daher
  gilt ein Messwert 60 statt der üblichen 40 Minuten.
- Die Integration liest eine feste Liste der Stationen in Wien.
- Keine Standortdaten: [Empfehlung nach Entfernung](../user/stations.md#messnetze-ohne-standortdaten).

## Limits

GeoSphere [dokumentiert](https://dataset.api.hub.geosphere.at/v1/docs/user-guide/request-limit.html)
5 Abfragen pro Sekunde und 240 pro Stunde. Die Integration bleibt weit darunter:

| Maßnahme | Wert |
|---|---|
| Stationsliste | Höchstens einmal täglich abgerufen und lokal gespeichert |
| Messwert-Cache | 1 Minute kürzer als das kürzeste Aktualisierungsintervall aller Standorte, die ihn sich teilen |
| Gesendete Abfragen | Höchstens 2 pro 10 Minuten und 8 pro Stunde, dazu die tägliche Stationsliste; der Spielraum über dem Plan ist für Neustarts |
| Geplante Abfragen | Höchstens 6 pro Stunde für alle Standorte zusammen |

Eine Abfrage liefert alle Stationen, die Anzahl der Stationen kostet also nichts:
[wie viele Stationen passen](../user/api-limits.md#eine-abfrage-fur-alle-stationen-alle-anderen-messnetze).

## Besonderheiten

- Der Luftdruck wird an der Station gemessen und nicht auf Meereshöhe umgerechnet. Die
  Stationen liegen unterschiedlich hoch, ihre Werte weichen daher voneinander ab.
- Der Niederschlag wird als Menge der letzten 10 Minuten veröffentlicht und als mm/h angezeigt.
- Ein Wert, den eine Station nicht geliefert hat, fehlt in dieser Aktualisierung. Eine Station,
  die nichts meldet, bleibt 3 Tage in der Stationsliste.
