<!-- source: 56e29c87ae087e80e56bd162433e4585b1aed86b -->
# openSenseMap

| | |
|---|---|
| Betreiber | openSenseLab gGmbH, Münster ([Impressum](https://opensensemap.org/imprint)); openSenseMap ist im Projekt senseBox der Universität Münster entstanden. Die Stationen gehören Privatpersonen, Schulen und Projekten |
| Messnetz | [openSenseMap](https://opensensemap.org), Crowdsourcing, an keine Stadt gebunden |
| Plattform | openSenseMap-API |
| Endpunkt | `https://api.opensensemap.org/boxes` |
| Zugriff | Öffentlich, kein Schlüssel |
| Lizenz | PDDL 1.0 (Public-Domain-Widmung), [angegeben vom Projekt senseBox](https://sensebox.de/en/opensensemap) |
| Quellenangabe | openSenseMap (opensensemap.org), PDDL 1.0 |
| Kartenkacheln | OpenStreetMap |
| Messnetz-ID | `opensensemap` |

## Abdeckung

Boxen weltweit, die meisten in Deutschland. Wie viele aktuelle Werte liefern, schwankt stark:
In einer Stichprobe vom November 2026 hatten rund um Mannheim 2 Outdoor-Boxen eine
Temperatur aus der letzten Stunde, rund um Münster 11, rund um Dortmund 19 und rund um Köln
23 (jeweils etwa 10 × 10 km). Viele Boxen hören auf zu senden, ohne entfernt zu werden; die
Integration listet nur Boxen, deren Temperatur sich in den letzten 3 Tagen gemeldet hat.

Die Integration liest Temperatur, Luftfeuchte und Luftdruck. Viele Boxen messen auch
Feinstaub (PM2.5, PM10), Beleuchtungsstärke oder UV; diese Werte werden noch nicht angeboten.

Für openSenseMap gibt es auf dieser Seite keine Stationskarte: Seine Boxen sind an keine
Stadt gebunden und ändern sich oft.

## Crowdsourcing

Die Boxen stellen ihre Besitzer auf, ihr Standort wird nicht geprüft: Eine Box auf einem
sonnigen Balkon, in einem Gehäuse ohne Strahlungsschutz oder dicht an einer Wand misst zu
warm. Viele Feuchtesensoren (DHT22, HDC1080) bleiben nach Kondensation bei 99,9 oder 100 %
hängen, bis sie getrocknet sind. Deshalb:

- openSenseMap ist nie vorausgewählt. Beim Hinzufügen eines Standorts steht es im Schritt
  „Messnetz" mit dem Zusatz *Crowdsourcing* und wird nur genutzt, wenn du es auswählst; der
  Schritt „Stationen" zeigt einen Hinweis zur Datenqualität.
- Wähle mehrere Boxen. Ab 4 Boxen lässt der Ausreißerfilter Boxen weit weg vom Median der
  Temperatur weg, und der Median der übrigen gleicht den Rest aus, siehe
  [Aggregation](../developer/aggregation.md). Eine bei 100 % hängende Luftfeuchte geht
  trotzdem in den Taupunkt ihrer Box ein; mit mehreren Boxen hält der Median ihren Einfluss
  klein.

## Boxen an einem Standort eines städtischen Messnetzes

Ein Standort eines städtischen Messnetzes kann Boxen in seiner Nähe als zusätzliche
Stationen hinzunehmen, zum Beispiel kombiniert ein Standort in Ilvesheim die Mannheimer
Stationen mit Boxen in Ilvesheim. Die Boxen werden neben den Stationen des Messnetzes in der
Liste und auf der Karte (bei der Einrichtung und mit *Neu konfigurieren*) und unter
*Konfigurieren* angeboten. Sie werden nie vorausgewählt, und *Empfehlung übernehmen* fügt
keine hinzu.

- Die Stationen des Messnetzes sind die Referenz: Eine Box, deren Temperatur um mehr als
  2,5 K von ihrem Median abweicht, wird weggelassen, unabhängig von der Zahl der Stationen.
  Boxen, die die Prüfung bestehen, zählen wie die Stationen des Messnetzes, siehe
  [Aggregation](../developer/aggregation.md#ausreisser).
- Wind kommt nur vom Messnetz.
- Die Boxen kommen wie bei einem openSenseMap-Standort aus dem Gebiet des Standorts und
  zählen gegen das Budget dieses Gebiets, siehe [API-Limits](../user/api-limits.md).
- Quellenangabe und Gerätemodell nennen beide Messnetze.
- Eine Box, die nichts mehr sendet oder aus der Stationsliste verschwindet, löst dieselben
  Reparaturhinweise aus wie eine Station des Messnetzes.

## Daten

- Eine Abfrage liefert alle Outdoor-Boxen eines Gebiets (`exposure=outdoor`) mit dem
  neuesten Wert jedes Sensors. Das Gebiet ist ein Quadrat von etwa 15 × 15 km um einen
  Rasterpunkt (alle 0,05°) und reicht damit mindestens 5 km über jeden Standort seiner
  Rasterzelle hinaus (`AREA_GRID_DEG`, `AREA_RADIUS_M`). Nahe beieinander liegende Standorte
  teilen sich das Gebiet, seine Stationsliste und seine Abfragen. Weiter entfernte Boxen
  werden auch bei einem größeren Suchradius nicht gelesen: Ein größeres Gebiet würde jede
  Abfrage in dichten Gegenden deutlich größer machen.
- Damit die Einrichtung zeigen kann, ob Boxen in Reichweite sind, liest sie das Gebiet jedes
  eingegebenen Orts, bevor du ein Messnetz wählst; *Konfigurieren* eines Standorts eines
  städtischen Messnetzes liest sein Gebiet ebenfalls. Die Abfrage enthält nur den Rahmen des
  Gebiets, nicht den Ort selbst.
- Jede Box ist eine eigene Station; ihr `station_code` ist die Box-Id, der Name der, den ihr
  Besitzer gewählt hat. Die Stationsliste wird einmal am Tag pro Gebiet aktualisiert.
- Sensortitel sind Freitext. Ein Wert wird deshalb zuerst an seiner Einheit erkannt (°C, %,
  Pa, hPa, mbar) und dann am Titel (zum Beispiel `Temperatur`, `Lufttemperatur`,
  `rel. Luftfeuchte`, `Humidity`, `Luftdruck`, `Barometer`). Boden-, Wasser-, Innen- und
  Gerätewerte, Taupunkt, Minimum und Maximum fallen weg, ebenso Sensoren, die die Integration
  nicht erkennt. Hat eine Box mehrere Sensoren für einen Wert, wird der mit einem
  Standardtitel genutzt.
- Boxen haben keine Standortdaten. Die Stationsempfehlung arbeitet nur nach Entfernung, siehe
  [Messnetze ohne Standortdaten](../user/stations.md#messnetze-ohne-standortdaten).

## Limits

openSenseMap dokumentiert kein Abfragelimit. Die Integration wendet ein eigenes an, ausgehend
vom Cache des Servers von 5 Minuten (häufigeres Abfragen liefert dieselben Daten). Die Limits
gelten pro Gebiet.

| Maßnahme | Wert |
|---|---|
| Stationsliste | Höchstens einmal am Tag pro Gebiet aktualisiert und lokal gespeichert |
| Messwert-Cache | 9 Minuten, gemeinsam für alle Standorte eines Gebiets |
| Gesendete Abfragen | Höchstens 1 pro Minute und 12 pro Stunde |
| Geplante Abfragen | Höchstens 6 pro Stunde für alle Standorte eines Gebiets zusammen |

Eine Abfrage liefert alle Boxen, die Anzahl der Stationen kostet also nichts:
[wie viele Stationen passen](../user/api-limits.md#eine-abfrage-fur-alle-stationen-dortmund-basel-zurich-karlsruhe-dresden-munster).

## Besonderheiten

- Die Einheit des Luftdrucks passt oft nicht zum Wert (`101809` als hPa, `1018` als Pa).
  Werte über 2000 gelten deshalb als Pa und werden in hPa umgerechnet, egal, was die Einheit
  sagt.
- Auf Meereshöhe umgerechneter Luftdruck (Titel wie `rel. Luftdruck` oder `Luftdruck N.N.`)
  fällt weg: Die anderen Messnetze liefern den Luftdruck an der Station, und beide
  unterscheiden sich um etwa 12 hPa pro 100 m Höhe.
- Die API liefert auch Boxen, die einmal im Gebiet standen und inzwischen umgezogen sind; die
  Integration nutzt die aktuelle Position.
- Werte kommen als Text, manchmal mit vielen Nachkommastellen (`4.21964836120605`).
- Box-Namen wählen ihre Besitzer; sie können eine Straße oder eine Person nennen.
