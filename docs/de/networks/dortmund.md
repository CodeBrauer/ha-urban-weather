<!-- source: 43a0d5cf252231e7a0baa7fe56ae9a926df0ce57 -->
# Klimamessnetz Dortmund

| | |
|---|---|
| Betreiber | Stadt Dortmund; aufgebaut im Projekt Data2Resilience mit der Ruhr-Universität Bochum |
| Messnetz | Klimasensoren - Aktuelle Messung |
| Plattform | Opendatasoft, [Datensatz](https://open-data.dortmund.de/explore/dataset/klimasensoren-aktuelle-messungen/) |
| Endpunkt | `https://open-data.dortmund.de/api/explore/v2.1` |
| Zugriff | Öffentlich, kein Schlüssel |
| Lizenz | dl-de/zero-2-0 |
| Quellenangabe | Stadt Dortmund, dl-de/zero-2-0 (open-data.dortmund.de) |
| Kartenkacheln | basemap.de |
| Messnetz-ID | `dortmund` |

## Abdeckung

76 Stationen in ganz Dortmund. Alle messen Temperatur und Luftfeuchte; etwa ein Drittel
misst zusätzlich Luftdruck, Globalstrahlung und Wind (Geschwindigkeit, Böe und Richtung).
Das Messnetz meldet auch Niederschlag.

## Stationskarte

<div class="station-map"></div>

## Daten

- Der Datensatz enthält pro Sensor einen Eintrag mit der letzten Messung. Neue Werte kommen
  alle 5 Minuten.
- Sensoren werden über die Stations-ID des Datensatzes zu Stationen gruppiert; sie ist auch
  der Stationscode (z. B. `DOBHAP`). Innerhalb einer Station wird der Sensor mit den meisten
  Werten genutzt.
- Der [Standortdatensatz](https://open-data.dortmund.de/explore/dataset/klimasensoren-standorte/)
  liefert die Adresse und die Höhe des Temperatursensors. Teilen sich mehrere Geräte
  einen Stationscode, verwendet die Integration die Adresse des ausgewählten Geräts.
- Die Sensoren sind [an Laternenmasten montiert](https://dashboard.data2resilience.de/de/stations).
  Der Standortdatensatz enthält keine lokalen Klimazonen. Die Stationen werden deshalb
  [nach Entfernung empfohlen](../user/stations.md#messnetze-ohne-standortdaten).

## Limits

Jede Antwort meldet ein Kontingent von 50.000 Abfragen pro Tag (etwa 2.083 pro Stunde);
weitere Limits sind nicht dokumentiert.

| Maßnahme | Wert |
|---|---|
| Stationsliste | Zwei Exporte höchstens einmal am Tag (Sensorliste und Standorte), lokal gespeichert |
| Messwert-Cache | 1 Minute kürzer als das kürzeste Aktualisierungsintervall aller Standorte, die ihn sich teilen |
| Gesendete Abfragen | Höchstens 2 pro Minute und 60 pro Stunde |
| Geplante Abfragen | Höchstens 60 pro Stunde für alle Standorte zusammen |

Eine Messwertabfrage liefert alle Stationen, die Anzahl der Stationen kostet also nichts:
[wie viele Stationen passen](../user/api-limits.md#eine-abfrage-fur-alle-stationen-alle-anderen-messnetze).

## Besonderheiten

- Black-Globe-Sensoren bleiben außen vor: Sie melden eine Strahlungstemperatur als
  Lufttemperatur, die in der Sonne mehrere Kelvin über der Lufttemperatur liegt.
- Der Luftdruck kommt in kPa und wird in hPa umgerechnet.
- Die Integration multipliziert die Fünf-Minuten-Mengen in `data_precipitation` mit 12
  und erhält so mm/h. Das aktuelle ATM41-Gerät an `DOBDKP` meldet Stundenmengen, die bereits
  der mittleren Intensität in mm/h entsprechen. Der Rohwert `32.767` kennzeichnet einen
  Gerätefehler und wird verworfen.
- Ein Sensor, der 24 Stunden still war, wird aus seiner Station herausgenommen, wenn die
  Station einen aktuellen Sensor hat. So verdeckt ein Sensor, der nicht mehr sendet, nicht
  seinen Ersatz.
