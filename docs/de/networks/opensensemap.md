<!-- source: b99a12f7dbcdb3ca1220f9a60bc3b012331d743d -->
# openSenseMap

!!! warning "Experimentell"
    openSenseMap hat seine Schnittstelle geändert: Die Abfrage, die alle Boxen eines Gebiets
    mit ihren Werten geliefert hat, tut das nicht mehr
    ([#210](https://github.com/CodeBrauer/ha-urban-weather/issues/210)). Die Integration
    findet und liest die Boxen stattdessen einzeln. Dabei können Boxen fehlen, und Optionen
    und Verhalten können sich in jeder Version ändern oder wegfallen.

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
nach Region stark, von einer Handvoll bis zu einigen Dutzend pro 10 × 10 km. Die Integration liest
Temperatur, Luftfeuchte, Luftdruck, Beleuchtungsstärke und Feinstaub (PM1, PM2,5 und PM10)
von Boxen, die diese Werte messen.

Gefunden wird eine Box, wenn sie im Freien steht und ein Sensor mit dem Titel `Temperatur`
(Standardtitel der senseBox) beim Aktualisieren der Stationsliste in der letzten Stunde
einen Wert gesendet hat. Boxen mit anderen Titeln werden nicht gefunden. Eine gelistete Box
bleibt, solange sich ihre Temperatur in den letzten 3 Tagen gemeldet hat. In sehr dichten
Gebieten werden nur die 60 Boxen gelesen, die der Mitte des Gebiets am nächsten liegen.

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
- Eine zusätzliche Box, die nichts mehr sendet, kann einen Offline-Hinweis auslösen,
  solange sie noch in der Liste steht. Die Reparatur entfernt diese Box aus der Auswahl.
  Fällt eine Box aus der Liste, bleibt sie ausgewählt und hat keinen Reparaturhinweis.

## Abschalten

openSenseMap lässt sich in der `configuration.yaml` abschalten; danach Home Assistant neu
starten.

```yaml
urban_weather:
  opensensemap: false
```

Dann geht keine Abfrage an openSenseMap. openSenseMap-Standorte werden nicht geladen,
städtische Standorte laufen ohne ihre hinzugefügten Boxen. Nichts wird gelöscht: Ohne die
Zeile ist alles wieder da.

## Daten

- Ein Gebiet ist ein Quadrat von etwa 15 × 15 km um einen Rasterpunkt und reicht mindestens
  5 km über jeden Standort seiner Rasterzelle hinaus (`AREA_GRID_DEG`, `AREA_RADIUS_M`). Nahe
  Standorte teilen sich ein Gebiet und seine Abfragen. Weiter entfernte Boxen werden nicht
  gelesen, egal wie groß der Suchradius ist.
- Die Stationsliste braucht mehrere Abfragen:
    1. `/boxes` listet die Boxen des Gebiets. Die Antwort enthält höchstens 20 Boxen und keine
       Sensoren, ein volles Quadrat wird deshalb geviertelt und erneut gelistet.
    2. `/boxes/data` nennt die Outdoor-Boxen, die in der letzten Stunde eine Temperatur
       gesendet haben.
    3. `/boxes/{id}` liest jede dieser Boxen und jede bereits gelistete oder genutzte Box.
- Jede Messung ist eine `/boxes/{id}`-Abfrage pro Box.
- Die Einrichtung liest das Gebiet jedes eingegebenen Orts, um zu zeigen, ob Boxen in
  Reichweite sind. Die Abfragen enthalten nur Teile des Gebietsrahmens und Box-Ids, nicht den
  Ort.
- Jede Box ist eine eigene Station; ihr `station_code` ist die Box-Id, der Name der, den ihr
  Besitzer gewählt hat. Die Stationsliste wird einmal am Tag pro Gebiet aktualisiert,
  eine leere nach einer Stunde. Eine Box, die sich dabei nicht lesen lässt, behält ihren
  Eintrag.
- Sensortitel sind Freitext. Ein Wert wird deshalb zuerst an seiner Einheit erkannt (°C, %,
  Pa, hPa, mbar, lx, µg/m³) und dann am Titel (zum Beispiel `Temperatur`, `Lufttemperatur`,
  `Beleuchtungsstärke`, `PM2.5`,
  `rel. Luftfeuchte`, `Humidity`, `Luftdruck`, `Barometer`). Boden-, Wasser-, Innen- und
  Gerätewerte, Taupunkt, Minimum und Maximum fallen weg, ebenso Sensoren, die die Integration
  nicht erkennt. Hat eine Box mehrere Sensoren für einen Wert, wird der mit einem
  Standardtitel genutzt.
- Keine Standortdaten: [Empfehlung nach Entfernung](../user/stations.md#messnetze-ohne-standortdaten).

## Limits

openSenseMap dokumentiert kein Abfragelimit. Die Integration wendet ein eigenes an; eine Box
ist etwa 2 KB groß. Die Limits gelten pro Gebiet.

| Maßnahme | Wert |
|---|---|
| Stationsliste | Einmal am Tag pro Gebiet aktualisiert und lokal gespeichert; bis zu etwa 130 Abfragen, meist weit weniger |
| Messwert-Cache | 9 Minuten, gemeinsam für alle Standorte eines Gebiets |
| Gesendete Messwert-Abfragen | Höchstens 6 pro Minute und 30 pro Stunde |
| Geplante Messwert-Abfragen | Höchstens 24 pro Stunde für alle Standorte eines Gebiets zusammen |

Jede Box kostet eine Abfrage pro Aktualisierung:
[wie viele Stationen passen](../user/api-limits.md#eine-abfrage-pro-station-mannheim).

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
- Günstige Feinstaubsensoren können bei hoher Luftfeuchte zu viel anzeigen. Die Integration
  übernimmt die gemeldeten Werte.
- Box-Namen wählen ihre Besitzer; sie können eine Straße oder eine Person nennen.
