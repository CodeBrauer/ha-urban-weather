<!-- source: f382351a61fa7df96a17091aee052b5376663827 -->
# Estaciones meteorológicas de Madrid

| | |
|---|---|
| Betreiber | Ayuntamiento de Madrid, Servicio de Calidad del Aire |
| Messnetz | Meteorologische Stationen der Stadt, Datensatz [„Meteorología. Datos en tiempo real“](https://datos.madrid.es/dataset/300392-0-meteorologia-tiempo-real) |
| Plattform | Open-Data-Portal [datos.madrid.es](https://datos.madrid.es) (CKAN); Live-Werte über dessen API `ciudadesabiertas.madrid.es` |
| Endpunkt | `https://ciudadesabiertas.madrid.es/dynamicAPI/API/query/meteo_tiemporeal.json` |
| Stationsliste | CSV auf `datos.madrid.es` (Datensatz `300360-0-meteorologicos-estaciones`) |
| Zugriff | Öffentlich, kein Schlüssel |
| Lizenz | CC BY 4.0 |
| Quellenangabe | Ayuntamiento de Madrid, CC BY 4.0 (datos.madrid.es) |
| Kartenkacheln | OpenStreetMap |
| Messnetz-ID | `madrid` |

## Abdeckung

23 Stationen in der ganzen Stadt, die meisten an Luftmessstationen und Bezirksämtern (Juntas
Municipales). 22 messen Temperatur, 20 auch Luftfeuchte; 10 messen Wind, 10 Niederschlag,
8 Globalstrahlung.

## Stationskarte

<div class="station-map"></div>

## Daten

- Die Live-Datei enthält Stundenwerte: einen Datensatz pro Station, Messgröße und Tag, mit
  einem Wert für jede Stunde `H01` bis `H24` und einem Gültigkeitskennzeichen. Genutzt werden
  nur Werte mit dem Kennzeichen `V`; noch nicht gemessene Stunden sind `0` mit dem Kennzeichen
  `N`. Jede Station trägt ihre neueste plausible Temperatur bei. Ihr Alter zählt ab der Stunde,
  in der sie gemessen wurde. Andere Messgrößen können innerhalb einer Stunde dazukommen.
- `Hnn` ist der Mittelwert der Stunde, die um nn endet, in Ortszeit (Europe/Madrid): `H18` ist
  17:00 bis 18:00 Uhr. `H24` endet um Mitternacht. Beim Niederschlag ist es die Menge dieser
  Stunde, sie entspricht der mittleren Intensität in mm/h.
- Die Datei wird alle 20 Minuten aktualisiert; eine Stunde erscheint 15 bis 35 Minuten nach
  ihrem Ende, der neueste Wert kann also etwa zwei Stunden alt sein. Ein Messwert gilt
  3 Stunden. Der Betreiber validiert die Werte nicht.
- Positionen und Namen kommen aus der Stationsliste des Datensatzes
  [„Meteorología. Estaciones de control“](https://datos.madrid.es/dataset/300360-0-meteorologicos-estaciones)
  (eine CSV), verknüpft über den Stationscode. Eine Station gehört nur mit Datensätzen in der
  Live-Datei zur Stationsliste: Die CSV führt auch Stationen, die nichts senden.
- Jede Station ist eine eigene Station; ihr Kurzcode (zum Beispiel `110`) ist der
  Stationscode, der Name ihr Standort (zum Beispiel `J.M.D.Centro`).
- Keine Standortdaten: [Empfehlung nach Entfernung](../user/stations.md#messnetze-ohne-standortdaten).

| Messgröße (`MAGNITUD`) | Einheit | Genutzt als |
|---|---|---|
| 83 | °C | Temperatur |
| 86 | % | Luftfeuchte |
| 81 | m/s | Windgeschwindigkeit |
| 82 | ° | Windrichtung |
| 88 | W/m² | Globalstrahlung |
| 89 | l/m² pro Stunde (= mm/h) | Niederschlagsintensität |
| 87 | hPa (Stationsdruck) | Noch nicht genutzt |

## Limits

Es sind keine Limits dokumentiert. Die Datei ändert sich alle 20 Minuten und ihre Werte
stündlich, deshalb nutzt die Integration eine niedrige eigene Obergrenze.

| Maßnahme | Wert |
|---|---|
| Stationsliste | Höchstens einmal am Tag aktualisiert (die CSV und die Live-Datei) und lokal gespeichert |
| Messwert-Cache | 1 Minute kürzer als das kürzeste Aktualisierungsintervall aller Standorte, die ihn sich teilen |
| Gesendete Abfragen | Höchstens 2 pro Minute und 24 pro Stunde |
| Geplante Abfragen | Höchstens 12 pro Stunde für alle Standorte zusammen |

Eine Abfrage liefert alle Stationen, die Anzahl der Stationen kostet also nichts:
[wie viele Stationen passen](../user/api-limits.md#eine-abfrage-fur-alle-stationen-alle-anderen-messnetze).

## Besonderheiten

- Die Werte kommen als Text (`"12.5"`); die Integration wandelt sie um.
- Die Datei enthält womöglich nur den aktuellen Tag. Dann kommt von kurz nach Mitternacht
  bis etwa 01:20 Uhr kein neuer Wert, und die Entitäten behalten so lange ihre letzten Werte.
- Der Luftdruck ist der Druck an der Station (etwa 950 hPa auf 600 bis 700 m), nicht auf
  Meereshöhe reduziert, und wird noch nicht genutzt.
- Zwei Stationspaare teilen sich eine Position: J.M.D.Vallecas 1 und 2 (`112`, `113`) und
  Matadero 01 und 02 (`114`, `115`).
- Das Portal `datos.madrid.es` zeigt manchmal statt der Stationsliste eine Wartungsseite. Die
  Integration behält dann ihre gespeicherte Kopie.
