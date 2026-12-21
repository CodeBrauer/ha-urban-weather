<!-- source: 6f0a09de083b6997da0c43a657efd851bc1018cf -->
# openSenseMap

!!! warning "Experimentell"
    openSenseMap läuft auf einer neuen Plattform, deren Schnittstelle sich noch ändern kann.
    Boxen können zeitweise fehlen oder keine neuen Werte liefern, und Optionen und Verhalten
    können sich in jeder Version ändern oder wegfallen.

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

Gelistet werden nur Outdoor-Boxen, deren Temperatur sich in den letzten 3 Tagen gemeldet hat.

Eine Stationskarte gibt es hier nicht: Die Boxen ändern sich zu oft.

## Crowdsourcing

[So wird ein Messwert geprüft](../user/stations.md#so-wird-ein-messwert-gepruft)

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
  entfernt fehlt bei Temperatur und Luftfeuchte ([Ausreißer](../developer/aggregation.md#ausreisser)).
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

- Eine Abfrage liefert alle Outdoor-Boxen eines Gebiets mit ihren neuesten Werten. Ein
  Gebiet ist ein Quadrat von etwa 15 × 15 km um einen Rasterpunkt und reicht mindestens 5 km
  über jeden Standort seiner Rasterzelle hinaus (`AREA_GRID_DEG`, `AREA_RADIUS_M`). Nahe
  Standorte teilen sich ein Gebiet und seine Abfragen. Weiter entfernte Boxen werden nicht
  gelesen, egal wie groß der Suchradius ist.
- Die Einrichtung liest das Gebiet jedes eingegebenen Orts, um zu zeigen, ob Boxen in
  Reichweite sind. Die Abfrage enthält nur den Rahmen des Gebiets, nicht den Ort.
- Jede Box ist eine eigene Station; ihr `station_code` ist die Box-Id, der Name der, den ihr
  Besitzer gewählt hat. Die Stationsliste wird einmal am Tag pro Gebiet aktualisiert,
  eine leere nach einer Stunde.
- Sensortitel sind Freitext. Ein Wert wird deshalb zuerst an seiner Einheit erkannt (°C, %,
  Pa, hPa, mbar, lx, µg/m³) und dann am Titel (zum Beispiel `Temperatur`, `Lufttemperatur`,
  `Beleuchtungsstärke`, `PM2.5`,
  `rel. Luftfeuchte`, `Humidity`, `Luftdruck`, `Barometer`). Boden-, Wasser-, Innen- und
  Gerätewerte, Taupunkt, Minimum und Maximum fallen weg, ebenso Sensoren, die die Integration
  nicht erkennt. Hat eine Box mehrere Sensoren für einen Wert, wird der mit einem
  Standardtitel genutzt.
- Keine Standortdaten: [Empfehlung nach Entfernung](../user/stations.md#messnetze-ohne-standortdaten).

## Limits

openSenseMap dokumentiert kein Abfragelimit. Die Integration wendet ein eigenes an. Die
Limits gelten pro Gebiet.

| Maßnahme | Wert |
|---|---|
| Stationsliste | Einmal am Tag pro Gebiet mit einer Abfrage aktualisiert und lokal gespeichert |
| Messwert-Cache | 9 Minuten, gemeinsam für alle Standorte eines Gebiets |
| Gesendete Messwert-Abfragen | Höchstens 1 pro Minute und 12 pro Stunde |
| Geplante Messwert-Abfragen | Höchstens 6 pro Stunde für alle Standorte eines Gebiets zusammen; sie teilen sich eine Abfrage, deshalb zählt das kürzeste Aktualisierungsintervall |

Eine Abfrage liefert alle Boxen, die Anzahl der Stationen kostet also nichts:
[wie viele Stationen passen](../user/api-limits.md#eine-abfrage-fur-alle-stationen-alle-anderen-messnetze).

## Besonderheiten

- Die Einheit des Luftdrucks passt oft nicht zum Wert (`101809` als hPa, `1018` als Pa).
  Werte über 2000 gelten deshalb als Pa und werden in hPa umgerechnet, egal, was die Einheit
  sagt.
- Auf Meereshöhe umgerechneter Luftdruck (Titel wie `rel. Luftdruck` oder `Luftdruck N.N.`)
  fällt weg: Die anderen Messnetze liefern den Luftdruck an der Station, und beide
  unterscheiden sich um etwa 12 hPa pro 100 m Höhe.
- Werte kommen als Text, manchmal mit vielen Nachkommastellen (`4.21964836120605`).
- Günstige Feinstaubsensoren können bei hoher Luftfeuchte zu viel anzeigen. Die Integration
  übernimmt die gemeldeten Werte.
- Box-Namen wählen ihre Besitzer; sie können eine Straße oder eine Person nennen.
