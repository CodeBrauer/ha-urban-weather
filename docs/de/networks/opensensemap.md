<!-- source: f39fb35084350b003230799f345ada8f6f92664e -->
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

Boxen weltweit, die meisten in Deutschland. Wie viele aktuelle Werte senden, schwankt je
nach Region stark, von einer Handvoll bis zu einigen Dutzend pro 10 × 10 km. Gelistet werden
nur Boxen, deren Temperatur sich in den letzten 3 Tagen gemeldet hat. Die Integration liest
Temperatur, Luftfeuchte und Luftdruck; Feinstaub, Beleuchtungsstärke oder UV werden noch
nicht angeboten.

Eine Stationskarte gibt es hier nicht: Die Boxen ändern sich zu oft.

## Crowdsourcing

Wo die Besitzer ihre Boxen aufstellen, prüft niemand: Eine Box auf einem sonnigen Balkon oder
dicht an einer Wand misst zu warm. Viele Feuchtesensoren (DHT22, HDC1080) bleiben nach
Kondensation bei 99,9 oder 100 % hängen, bis sie trocken sind. Deshalb:

- openSenseMap ist nie vorausgewählt; die Einrichtung kennzeichnet es als *Crowdsourcing*.
- Wähle mehrere Boxen. Ab 4 lässt der [Ausreißerfilter](../developer/aggregation.md) Boxen
  weit weg vom Median weg, und der Median gleicht den Rest aus, auch eine hängende
  Luftfeuchte.

## Boxen an einem Standort eines städtischen Messnetzes

Ein Standort eines städtischen Messnetzes kann Boxen in der Nähe als zusätzliche Stationen
hinzunehmen, etwa wo die Stationen des Messnetzes dünn gesät sind. Liste, Karte und
*Konfigurieren* bieten sie neben den Stationen des Messnetzes an, nie vorausgewählt.

- Die Stationen des Messnetzes sind die Referenz: Eine Box mehr als 2,5 K von ihrem Median
  entfernt wird weggelassen ([Ausreißer](../developer/aggregation.md#ausreisser)).
- Wind kommt nur vom Messnetz.
- Die Boxen zählen gegen das Budget ihres Gebiets ([API-Limits](../user/api-limits.md)).
- Eine Box, die nichts mehr sendet, löst dieselben Reparaturhinweise aus wie eine Station des
  Messnetzes.

## Daten

- Eine Abfrage liefert alle Outdoor-Boxen eines Gebiets mit ihren neuesten Werten. Ein
  Gebiet ist ein Quadrat von etwa 15 × 15 km um einen Rasterpunkt und reicht mindestens 5 km
  über jeden Standort seiner Rasterzelle hinaus (`AREA_GRID_DEG`, `AREA_RADIUS_M`). Nahe
  Standorte teilen sich ein Gebiet und seine Abfragen. Weiter entfernte Boxen werden nicht
  gelesen, egal wie groß der Suchradius ist.
- Die Einrichtung liest das Gebiet jedes eingegebenen Orts, um zu zeigen, ob Boxen in
  Reichweite sind. Die Abfrage enthält nur den Rahmen des Gebiets, nicht den Ort.
- Jede Box ist eine eigene Station; ihr `station_code` ist die Box-Id, der Name der, den ihr
  Besitzer gewählt hat. Die Stationsliste wird einmal am Tag pro Gebiet aktualisiert.
- Sensortitel sind Freitext. Ein Wert wird deshalb zuerst an seiner Einheit erkannt (°C, %,
  Pa, hPa, mbar) und dann am Titel (zum Beispiel `Temperatur`, `Lufttemperatur`,
  `rel. Luftfeuchte`, `Humidity`, `Luftdruck`, `Barometer`). Boden-, Wasser-, Innen- und
  Gerätewerte, Taupunkt, Minimum und Maximum fallen weg, ebenso Sensoren, die die Integration
  nicht erkennt. Hat eine Box mehrere Sensoren für einen Wert, wird der mit einem
  Standardtitel genutzt.
- Keine Standortdaten: [Empfehlung nach Entfernung](../user/stations.md#messnetze-ohne-standortdaten).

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
[wie viele Stationen passen](../user/api-limits.md#eine-abfrage-fur-alle-stationen-alle-anderen-messnetze).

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
