<!-- source: fe0c76ca8ae20b7c01ff65087b16c70afde267ab -->
# FMI City Weather Helsinki

| | |
|---|---|
| Betreiber | Finnisches Meteorologisches Institut (FMI) |
| Messnetz | Stadtwetter-Messnetz (City weather monitoring), [Climate Guide](https://climateguide.fi/articles/city-weather-monitoring) |
| Plattform | SmartMet-Timeseries-Dienst des FMI (Producer `tapsi_qc`), Stationsliste der Karten-App des FMI |
| Endpunkt | `https://opendata.fmi.fi/timeseries` |
| Zugriff | Öffentlich, kein Schlüssel; inoffiziell (Producer und Stationsliste nicht dokumentiert) |
| Lizenz | CC BY 4.0 (FMI Open Data) |
| Quellenangabe | Finnish Meteorological Institute (FMI), CC BY 4.0 |
| Kartenkacheln | OpenStreetMap |
| Messnetz-ID | `helsinki` |

## Abdeckung

31 Stationen in ganz Helsinki, die Sensoren hängen in 3 m Höhe; am 01.12.2026 sendeten nur 13
davon Werte. Die Integration bietet nur die Temperatur an; Luftdruck, Strahlung und Wind
liefert das Messnetz nicht.

## Stationskarte

<div class="station-map"></div>

## Daten

- Der Timeseries-Dienst liefert Zeilen mit Stations-ID, UTC-Zeit und Werten, alle 5 Minuten
  pro Station. Temperatur und Luftfeuchte können in getrennten Zeilen kommen, der andere Wert
  ist dann `NULL`; die Integration nutzt pro Station jeweils den neuesten Wert.
- Die Stationsliste ist die Marker-Datei der Karten-App des FMI
  (`tapsi-pretest.s3.eu-north-1.amazonaws.com`) mit Positionen und Namen. Sie enthält
  mehr Stationen, als Werte senden. Deshalb fragt die Integration zusätzlich beim
  Timeseries-Dienst, welche Stationen in den letzten 3 Stunden gemessen haben, und listet nur
  diese. Eine Station, die verstummt, bleibt noch 3 Tage nach ihrem letzten Wert gelistet.
- Jede Station ist eine eigene Station; ihr `station_code` ist der Stationscode, der Name ist
  der finnische (zum Beispiel `Kamppi`).
- Eine Abfrage liefert die Werte aller Stationen, die die Standorte nutzen (die letzten
  30 Minuten); die Zahl der Stationen kostet also keine Abfragen.
- Die Marker-Datei enthält keine Standortdaten. Die Stationsempfehlung arbeitet allein nach
  Entfernung, siehe
  [Messnetze ohne Standortdaten](../user/stations.md#messnetze-ohne-standortdaten).

## Limits

FMI Open Data erlaubt 20.000 Abfragen pro Tag und 600 pro 5 Minuten pro Client. Die
Integration nutzt eine weit niedrigere eigene Obergrenze: so viel, wie die Karte des FMI lädt,
eine Aktualisierung alle 5 Minuten.

| Maßnahme | Wert |
|---|---|
| Stationsliste | Höchstens einmal am Tag aktualisiert und lokal gespeichert (zwei Abfragen: Marker-Datei und Timeseries) |
| Messwert-Cache | 9 Minuten, geteilt zwischen allen Standorten |
| Gesendete Abfragen | Höchstens 2 pro Minute und 12 pro Stunde |
| Geplante Abfragen | Höchstens 6 pro Stunde für alle Standorte zusammen |

Eine Abfrage liefert alle Stationen, die Anzahl der Stationen kostet also nichts:
[wie viele Stationen passen](../user/api-limits.md#eine-abfrage-fur-alle-stationen-dortmund-basel-zurich-karlsruhe-dresden-munster).

## Besonderheiten

- Die Luftfeuchte liegt weit unter der der Wetterstationen des FMI (19 bis 60 % gegenüber
  97 % in Kaisaniemi zur selben Zeit), deshalb bietet die Integration sie nicht an.
- Die Integration fragt eine Nachkommastelle ab (`precision=double`); die Karte zeigt ganze
  Grad.
- Stationen lassen sich nur per ID auswählen; einen Kartenausschnitt ignoriert der Dienst für
  diesen Producer.
- Die Marker-Datei enthält auch 3 reguläre Wetterstationen des FMI (Producer `opendata`,
  ID 0); sie bleiben außen vor.
- Die englischen und schwedischen Namen mancher Marker haben kaputte Umlaute; die Integration
  nutzt die finnischen Namen.
- Die Marker-Datei liegt in einem Speicher-Bucket namens `tapsi-pretest` und kann umziehen.
  Lässt sie sich nicht laden, nutzen bestehende Standorte die gespeicherte Stationsliste;
  neue Standorte lassen sich erst wieder hinzufügen, wenn die Integration die neue Quelle
  kennt.
