<!-- source: ec6b85f27e031ef75c8161e7116795cd9db34d38 -->
# GeoSphere Austria Innsbruck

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
| Messnetz-ID | `innsbruck` |

## Abdeckung

6 Stationen: Universität, Flughafen, Hauptbahnhof, Olympisches Dorf, Alpenzoo und Hungerburg.
Alle messen Lufttemperatur und Luftfeuchte, alle außer Alpenzoo und Hungerburg auch Wind.
Universität und Flughafen messen zusätzlich Luftdruck und Niederschlag.

## Stationskarte

<div class="station-map"></div>

## Daten

- Die Werte umfassen 10 Minuten. Eine Station kann später liefern als die anderen, daher
  gilt ein Messwert 60 statt der üblichen 40 Minuten.
- Die Integration liest eine feste Liste der Stationen in Innsbruck. Höttinger Alm und
  Rastlboden melden keine Temperatur; Patscherkofel und Rinn liegen außerhalb der Stadt.
- Keine Standortdaten: [Empfehlung nach Entfernung](../user/stations.md#messnetze-ohne-standortdaten).

## Limits

GeoSphere [dokumentiert](https://dataset.api.hub.geosphere.at/v1/docs/user-guide/request-limit.html)
5 Abfragen pro Sekunde und 240 pro Stunde, gemeinsam mit [Wien](vienna.md). Die Integration
bleibt weit darunter:

| Maßnahme | Wert |
|---|---|
| Stationsliste | Höchstens einmal täglich abgerufen und lokal gespeichert |
| Messwert-Cache | 1 Minute kürzer als das kürzeste Aktualisierungsintervall aller Standorte, die ihn sich teilen |
| Gesendete Abfragen | Höchstens 2 pro 10 Minuten und 8 pro Stunde, dazu die tägliche Stationsliste; der Spielraum über dem Plan ist für Neustarts |
| Geplante Abfragen | Höchstens 6 pro Stunde für alle Standorte zusammen |

Eine Abfrage liefert alle Stationen, die Anzahl der Stationen kostet also nichts:
[wie viele Stationen passen](../user/api-limits.md#eine-abfrage-fur-alle-stationen-alle-anderen-messnetze).

## Besonderheiten

- Hungerburg liegt auf 920 m, etwa 340 m über der Innenstadt. Dort ist es meist kälter, bei
  einer Inversion wärmer. Für einen Standort im Tal lässt du sie in einer Kombination weg.
- Die Temperatur passt zu den Wettermeldungen des Flughafens Innsbruck: Über eine Woche im
  Dezember 2026 wichen die fünf Stationen im Tal und am Alpenzoo im Mittel um -0,1 bis
  +0,5 °C ab, Hungerburg um -1,2 °C.
- Der Luftdruck wird an der Station gemessen und nicht auf Meereshöhe umgerechnet. Die
  Stationen liegen unterschiedlich hoch, ihre Werte weichen daher voneinander ab.
- Der Niederschlag wird als Menge der letzten 10 Minuten veröffentlicht und als mm/h angezeigt.
- Ein Wert, den eine Station nicht geliefert hat, fehlt in dieser Aktualisierung. Eine Station,
  die nichts meldet, bleibt 3 Tage in der Stationsliste.
