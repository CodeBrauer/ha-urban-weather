<!-- source: 262acbd065b246767230445533259831c13dbf8c -->
# Sensor City Karlsruhe

| | |
|---|---|
| Betreiber | Stadt Karlsruhe (Sensor City / CityCLIM) |
| Messnetz | Sensor City, Lufttemperatur- und Windsensoren |
| Plattform | ArcGIS FeatureServer `Sensordaten_NodeRED`, [geoportal.karlsruhe.de](https://geoportal.karlsruhe.de/sensorcity/Dashboard/) |
| Endpunkt | `https://geoportal.karlsruhe.de/ags04/rest/services/Hosted/Sensordaten_NodeRED/FeatureServer/1/query` |
| Zugriff | Öffentlich, kein Schlüssel; inoffiziell (Schnittstelle des Dashboards, von der Stadt bis zu einer offiziellen Schnittstelle geduldet) |
| Lizenz | dl-de/by-2-0 |
| Quellenangabe | Datensatz „Klimasensoren“, Stadt Karlsruhe (https://geoportal.karlsruhe.de/sensorcity/Dashboard), dl-de/by-2-0 |
| Kartenkacheln | basemap.de |
| Messnetz-ID | `karlsruhe` |

## Abdeckung

Etwa 100 Stationen in ganz Karlsruhe messen Temperatur, Luftfeuchte, Luftdruck und
Globalstrahlung. Separate Stationen messen Windgeschwindigkeit, Böen und Windrichtung.
Wähle mindestens drei Temperaturstationen, damit die Integration aus ihrer Globalstrahlung
den Wetterzustand am Tag schätzen kann.

## Stationskarte

<div class="station-map"></div>

## Daten

- Ebene 1 enthält die letzten Temperatur- und Windmessungen als GeoJSON, ein Feature pro
  Sensor. Die Integration rechnet den Luftdruck von Pa in hPa und Windgeschwindigkeiten
  von km/h in m/s um. Die Stadt gibt die Globalstrahlung in W/m² an. [Hinweise zur Datennutzung](https://www.karlsruhe.de/fileadmin/user_upload/03_Umwelt_Klima/031_Klimaschutz_und_Klimawandel/Klimaanpassung/Klimasensoren_Hinweise_zur_Datennutzung.pdf)
- Jeder Sensor ist eine eigene Station; seine `device_id` ist der Stationscode, der Name ist
  die Bezeichnung der Stadt (zum Beispiel `173 - Schlossplatz 3 (Kreuzung Kronenstraße)`).
- Die Sensoren melden in der Regel alle zehn Minuten. Der Zeitpunkt einer Messung ist in Millisekunden seit
  der Epoche (UTC) angegeben.
- Keine Standortdaten: [Empfehlung nach Entfernung](../user/stations.md#messnetze-ohne-standortdaten).

## Limits

Es sind keine Limits dokumentiert; die Stadt duldet die Schnittstelle bei moderater
Abfragefrequenz, ohne Gewähr für Verfügbarkeit oder gleichbleibende Struktur. Die Integration nutzt eine eigene Obergrenze, die unter
denen der anderen Messnetze liegt, die alle Stationen in einer Abfrage liefern.

| Maßnahme | Wert |
|---|---|
| Stationsliste | Höchstens einmal am Tag aktualisiert und lokal gespeichert |
| Messwert-Cache | 1 Minute kürzer als das kürzeste Aktualisierungsintervall aller Standorte, die ihn sich teilen |
| Gesendete Abfragen | Höchstens 2 pro Minute und 30 pro Stunde |
| Geplante Abfragen | Höchstens 24 pro Stunde für alle Standorte zusammen |

Eine Abfrage liefert alle Stationen, die Anzahl der Stationen kostet also nichts:
[wie viele Stationen passen](../user/api-limits.md#eine-abfrage-fur-alle-stationen-alle-anderen-messnetze).

## Besonderheiten

- Die Ebene enthält auch Boden-, Pegel- und Regensensoren. Die Abfrage wählt `Temperatur-Sensor`
  und `Wind-Sensor`.
- Temperatursensoren hängen meist 4,5 m über dem Boden, Windsensoren 5 m. Gebäude und andere
  Hindernisse in der Nähe können die Windgeschwindigkeit und -richtung beeinflussen. Die Stadt
  kalibriert die Sensoren nicht und prüft die Rohwerte nicht auf Plausibilität.
