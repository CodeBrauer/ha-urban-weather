<!-- source: 5848608ca7c015ada74cb8c5238166722de55690 -->
# Sensor City Karlsruhe

| | |
|---|---|
| Betreiber | Stadt Karlsruhe (Sensor City / CityCLIM) |
| Messnetz | Sensor City, Lufttemperatursensoren |
| Plattform | ArcGIS FeatureServer `Sensordaten_NodeRED`, [geoportal.karlsruhe.de](https://geoportal.karlsruhe.de/sensorcity/Dashboard/) |
| Endpunkt | `https://geoportal.karlsruhe.de/ags04/rest/services/Hosted/Sensordaten_NodeRED/FeatureServer/1/query` |
| Zugriff | Öffentlich, kein Schlüssel; inoffiziell (Schnittstelle des Dashboards, von der Stadt bis zu einer offiziellen Schnittstelle geduldet) |
| Lizenz | dl-de/by-2-0 |
| Quellenangabe | Datensatz „Klimasensoren“, Stadt Karlsruhe (https://geoportal.karlsruhe.de/sensorcity/Dashboard), dl-de/by-2-0 |
| Kartenkacheln | basemap.de |
| Messnetz-ID | `karlsruhe` |

## Abdeckung

Etwa 90 Stationen in ganz Karlsruhe. Alle messen Temperatur und Luftfeuchte; Wind liefert das
Messnetz nicht. Die Ebene enthält auch Luftdruck und Strahlung, die die Integration nicht
liest.

## Stationskarte

<div class="station-map"></div>

## Daten

- Ebene 1 des Dienstes enthält die letzten Werte jedes Sensors, ein Feature pro Sensor. Die
  Integration fragt sie für die Lufttemperatursensoren ab und erhält sie als GeoJSON.
- Jeder Sensor ist eine eigene Station; seine `device_id` ist der Stationscode, der Name ist
  die Bezeichnung der Stadt (zum Beispiel `173 - Schlossplatz 3 (Kreuzung Kronenstraße)`).
- Die Sensoren melden alle paar Minuten. Der Zeitpunkt einer Messung ist in Millisekunden seit
  der Epoche (UTC) angegeben.
- Keine Standortdaten: [Empfehlung nach Entfernung](../user/stations.md#messnetze-ohne-standortdaten).

## Limits

Es sind keine Limits dokumentiert; die Stadt duldet die Schnittstelle bei moderater
Abfragefrequenz, ohne Gewähr für Verfügbarkeit oder gleichbleibende Struktur. Die Integration nutzt eine eigene Obergrenze, die unter
denen der anderen Messnetze liegt, die alle Stationen in einer Abfrage liefern.

| Maßnahme | Wert |
|---|---|
| Stationsliste | Höchstens einmal am Tag aktualisiert und lokal gespeichert |
| Messwert-Cache | 9 Minuten, geteilt zwischen allen Standorten |
| Gesendete Abfragen | Höchstens 2 pro Minute und 30 pro Stunde |
| Geplante Abfragen | Höchstens 24 pro Stunde für alle Standorte zusammen |

Eine Abfrage liefert alle Stationen, die Anzahl der Stationen kostet also nichts:
[wie viele Stationen passen](../user/api-limits.md#eine-abfrage-fur-alle-stationen-alle-anderen-messnetze).

## Besonderheiten

- Die Ebene enthält auch Boden-, Pegel- und Regensensoren; die Abfrage wählt die
  Lufttemperatursensoren (`beschreibung = 'Temperatur-Sensor'`).
- Stationen ohne Temperaturwert bleiben außen vor.
- Die meisten Sensoren hängen 4,5 m über dem Boden statt in den üblichen 2 m. Die Stadt
  kalibriert sie nicht und prüft die Rohwerte nicht auf Plausibilität.

Die Temperatursensoren messen auch Luftdruck in Pa und Globalstrahlung in W/m². Die Integration rechnet den Druck in hPa um. Wähle mindestens drei Stationen für den Wetterzustand am Tag. [Stadt Karlsruhe](https://www.karlsruhe.de/fileadmin/user_upload/03_Umwelt_Klima/031_Klimaschutz_und_Klimawandel/Klimaanpassung/Klimasensoren_Hinweise_zur_Datennutzung.pdf)
