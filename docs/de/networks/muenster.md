<!-- source: 5d5ea7bfe18434f0df2a7f6464a1f3df300b522c -->
# Stadt Temperatur Münster

| | |
|---|---|
| Betreiber | Stadt Münster |
| Messnetz | Stadt Temperatur, das Temperaturmessnetz der Stadt |
| Plattform | WFS des städtischen GIS (Feature-Typ `ms:wetterstationen_aktuell`), [Projektseite](https://www.stadt-muenster.de/smartcity/projekte/stadt-temperatur) |
| Endpunkt | `https://geo.stadt-muenster.de/mapserv/wetterstationen_serv` |
| Zugriff | Öffentlich, kein Schlüssel |
| Lizenz | dl-de/by-2-0 |
| Quellenangabe | Stadt Münster, dl-de/by-2-0 |
| Kartenkacheln | basemap.de |
| Messnetz-ID | `muenster` |

## Abdeckung

Etwa 35 Stationen in ganz Münster, am dichtesten in der Altstadt. Sie messen Lufttemperatur und
Luftfeuchte, außerdem Globetemperatur und eine Hitzewarnstufe, die die Integration nicht nutzt.
Luftdruck, Strahlung und Wind liefert das Messnetz nicht.

## Stationskarte

<div class="station-map"></div>

## Daten

- Neue Werte kommen alle 10 Minuten; alle Stationen haben dieselbe Messzeit.
- Jede Station ist eine eigene Station; ihre `device_id` ist der Stationscode, der Name ist
  ihre Nummer und ihr Ort (zum Beispiel `1008 Pferdegasse`).
- Stationsliste und Messwerte kommen aus demselben Feature-Typ und kosten je eine Abfrage; die
  Zahl der Stationen kostet also keine Abfragen.
- Der Dienst enthält keine Standortdaten. Die Stationsempfehlung arbeitet allein nach
  Entfernung, siehe
  [Messnetze ohne Standortdaten](../user/stations.md#messnetze-ohne-standortdaten).

## Limits

Es sind keine Limits dokumentiert. Die Werte kommen alle 10 Minuten, deshalb nutzt die
Integration eine eigene Obergrenze: eine Aktualisierung alle 10 Minuten für bis zu 4 Standorte.

| Maßnahme | Wert |
|---|---|
| Stationsliste | Höchstens einmal am Tag aktualisiert und lokal gespeichert |
| Messwert-Cache | 9 Minuten, geteilt zwischen allen Standorten |
| Gesendete Abfragen | Höchstens 2 pro Minute und 30 pro Stunde |
| Geplante Abfragen | Höchstens 24 pro Stunde für alle Standorte zusammen |

Eine Abfrage liefert alle Stationen, die Anzahl der Stationen kostet also nichts:
[wie viele Stationen passen](../user/api-limits.md#eine-abfrage-fur-alle-stationen-dortmund-basel-zurich-karlsruhe-dresden-munster).

## Besonderheiten

- Die Werte kommen als Text, jeder mit einem Qualitäts-Flag. Ein Wert, dessen Flag eine
  fehlgeschlagene Prüfung anzeigt, bleibt außen vor (zum Beispiel eine Luftfeuchte von 6553,5 %).
- Die Zeiten sind Ortszeit in Münster ohne Zeitzone, mit Sommerzeit.
- Jeder Stationsname beginnt mit `Stadt Temperatur`; die Integration lässt das weg.
- Stationen ohne Temperaturwert bleiben außen vor, etwa die am Flughafen (FMO).
