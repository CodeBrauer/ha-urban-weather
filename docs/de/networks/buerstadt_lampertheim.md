<!-- source: c94ee0ddaff056f327b80563e512a1b524bee5e9 -->
# Smart City Bürstadt und Lampertheim

| | |
|---|---|
| Betreiber | Städte Bürstadt und Lampertheim |
| Messnetz | Sensoren der „Interkommunalen Smart City Strategie“, [Dashboard](https://dashboard.smartes-buerstadt.de/buerstadt/dashboard_uebersicht) |
| Plattform | Dashboard-Backend über einer FIWARE-NGSI-LD-Plattform: das Karten-Dashboard als JSON |
| Endpunkt | `https://dashboard-service.dashboard.smartes-buerstadt.de/dashboards/…` |
| Zugriff | Öffentlich, kein Schlüssel; inoffiziell (Schnittstelle nicht dokumentiert, keine Lizenz angegeben) |
| Lizenz | Nicht angegeben |
| Quellenangabe | Städte Bürstadt und Lampertheim (dashboard.smartes-buerstadt.de) |
| Kartenkacheln | basemap.de |
| Messnetz-ID | `buerstadt_lampertheim` |

## Abdeckung

Etwa 145 Stationen in Bürstadt und Lampertheim mit ihren Ortsteilen (Bobstadt, Riedrode,
Hüttenfeld, Neuschloß, Hofheim, Rosengarten), Stand 06.12.2026:

| Gruppe | Stationen | Werte | Meldungen |
|---|---|---|---|
| Klimasensoren (Milesight EM320) | 82 | Temperatur, Luftfeuchte | Alle 10 bis 20 Minuten |
| Glatteissensoren | 18 | Temperatur, Luftfeuchte | Stündlich |
| Wetterstationen (Milesight) | 44 | Temperatur, Luftfeuchte, Wind | Im Winter nachts still |

## Stationskarte

<div class="station-map"></div>

## Daten

- Das Karten-Dashboard enthält die neueste NGSI-LD-Entität `WeatherObserved` jedes Sensors,
  auf den Kartenebenen „Klimastationen“ und „Wetterstationen“. Jeder Wert hat seine eigene
  Zeit (`observedAt`, UTC); die Integration kombiniert die Werte, die innerhalb von
  15 Minuten um die Temperatur gemessen wurden.
- Nur die eigenen Sensoren der Städte (`IoT-Plan-*`) werden genutzt: Die Karte zeigt auch
  Entitäten anderer Quellen (`wettermanufaktur-*`).
- Jeder Sensor ist eine eigene Station; ihr Code ist die ID ohne das Präfix (zum Beispiel
  `Milesight-lub-em320-31`). Die Wetterstationen der zweiten Lieferung tragen ihre
  Geräte-ID als Namen.
- Eine Station steht in der Liste, solange ihre Temperatur in den letzten 3 Tagen gemeldet
  wurde; ein Sensor ohne Position bleibt außen vor.
- Keine Standortdaten: [Empfehlung nach Entfernung](../user/stations.md#messnetze-ohne-standortdaten).

## Limits

Es sind keine Limits dokumentiert. Eine Antwort enthält das ganze Karten-Dashboard (etwa
760 KB, nicht komprimiert), daher nutzt die Integration eine niedrige eigene Obergrenze: eine
Aktualisierung alle 30 Minuten.

| Maßnahme | Wert |
|---|---|
| Stationsliste | Höchstens einmal am Tag aktualisiert und lokal gespeichert (dieselbe Abfrage wie die Werte) |
| Messwert-Cache | 1 Minute kürzer als das kürzeste Aktualisierungsintervall aller Standorte, die ihn sich teilen |
| Gesendete Abfragen | Höchstens 2 pro Minute und 4 pro Stunde |
| Geplante Abfragen | Höchstens 2 pro Stunde für alle Standorte zusammen |

Eine Abfrage liefert alle Stationen, die Anzahl der Stationen kostet also nichts:
[wie viele Stationen passen](../user/api-limits.md#eine-abfrage-fur-alle-stationen-alle-anderen-messnetze).
Jeder Standort dieses Messnetzes bekommt das Aktualisierungsintervall von 30 Minuten.

## Besonderheiten

- Die Temperatur der Glatteissensoren ist die Lufttemperatur; ihre Fahrbahntemperatur wird
  nicht genutzt.
- Die Wetterstationen verstummen im Winter abends (vermutlich solarbetrieben). Ein Wert gilt
  90 Minuten nach der Messung, daher fehlt der Wind, solange sie still sind.
- Den Niederschlag der Wetterstationen gibt es, er wird aber nicht genutzt: Einheit und
  Intervall sind nicht bekannt. Das Dashboard nennt `ml/h`, und Stationen melden noch
  Stunden nach dem Regen eine Menge.
- Kleinere Abfragen (eine einzelne Kartenebene, der CSV-Export) enthalten die Werte nicht,
  daher lädt jede Aktualisierung das ganze Karten-Dashboard.
