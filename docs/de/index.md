<!-- source: a00834ff7f7d34e1f06700686a5b7daca30bda97 -->
# Urban Weather (Stadtklima)

Home-Assistant-Integration für dichte Stadtklima-Messnetze, zunächst
[Mannheim, Dortmund, Basel, Zürich, Karlsruhe, Dresden, Münster, Stuttgart, Madrid und Helsinki](networks/index.md),
dazu das Crowdsourcing-Messnetz [openSenseMap](networks/opensensemap.md). Sie liefert Klimawerte für einen Ort deiner
Wahl: Temperatur, Luftfeuchte, Taupunkt, absolute Feuchte, gefühlte Temperatur, Luftdruck,
Globalstrahlung und Wind.

Die Integration wählt die Station, die deinen Ort am besten abbildet. Passt die nächste
nicht (zu weit weg, andere Umgebung, auf einem Dach montiert), kombiniert sie stattdessen
mehrere Stationen um dich herum.

![Interaktive Stationskarte](screenshots/04-map.jpg)

!!! note "Inoffizielles Projekt"
    Nicht verbunden mit den Betreibern der Messnetze oder den Städten.

## Warum diese Integration

Die Idee entstand aus einem einfachen Wunsch: eine gute Außentemperatur in Home Assistant,
die vor Ort gemessen und nicht über die globale Anbindung eines Wetterdienstes aus
Wettermodellen geschätzt wird. Die üblichen Alternativen überzeugen dafür kaum:

- **Zigbee- und Tuya-Klimasensoren** taugen draußen meist wenig: keine aktive Belüftung,
  der Montagepunkt oder Untergrund heizt sich auf, die Sensoren sind teils ungenau, und
  die Batterien müssen oft gewechselt werden.
- **Eine eigene Wetterstation** ist vergleichsweise teuer und muss zusätzlich
  Smart-Home-fähig sein.

Immer mehr Städte betreiben eigene Stadtklima-Messnetze. Diese Integration macht sie in
Home Assistant nutzbar.

## Unterstützte Messnetze

| Messnetz | Stationen | Werte | Standortdaten |
|---|---|---|---|
| [Smart City Mannheim](networks/mannheim.md) | über 400 | Alle Werte; Wind an einigen Masten | Umgebung, Dach und Hochpunkt |
| [Klimamessnetz Dortmund](networks/dortmund.md) | 76 | Temperatur und Luftfeuchte; etwa ein Drittel auch Luftdruck, Globalstrahlung und Wind | Keine: [Empfehlung nach Entfernung](user/stations.md#messnetze-ohne-standortdaten) |
| [Smart Climate Luftklima Basel](networks/basel.md) | etwa 70 | Temperatur | Keine: [Empfehlung nach Entfernung](user/stations.md#messnetze-ohne-standortdaten) |
| [Stadtklimamessnetz Zürich](networks/zurich.md) | 100+ | Temperatur und Luftfeuchte | Keine: [Empfehlung nach Entfernung](user/stations.md#messnetze-ohne-standortdaten) |
| [Sensor City Karlsruhe](networks/karlsruhe.md) | 90+ | Temperatur und Luftfeuchte | Keine pro Station (Höhe für alle: meist 4,5 m): [Empfehlung nach Entfernung](user/stations.md#messnetze-ohne-standortdaten) |
| [KLIPS Dresden](networks/dresden.md) | etwa 120 | Temperatur und Luftfeuchte (stündlich) | Keine pro Station (Höhe für alle: meist Laternenmasten über 3 m): [Empfehlung nach Entfernung](user/stations.md#messnetze-ohne-standortdaten) |
| [Stadt Temperatur Münster](networks/muenster.md) | etwa 35 | Temperatur und Luftfeuchte | Keine: [Empfehlung nach Entfernung](user/stations.md#messnetze-ohne-standortdaten) |
| [Stadtklima Stuttgart](networks/stuttgart.md) | 6 | Temperatur, Luftfeuchte, Taupunkt, Luftdruck; Wind an 3 Stationen | Keine: [Empfehlung nach Entfernung](user/stations.md#messnetze-ohne-standortdaten) |
| [Estaciones meteorológicas de Madrid](networks/madrid.md) | 23 | Temperatur und Luftfeuchte (stündlich); 10 auch Wind, 8 Globalstrahlung | Keine: [Empfehlung nach Entfernung](user/stations.md#messnetze-ohne-standortdaten) |
| [FMI City Weather Helsinki](networks/helsinki.md) | 31 (13 senden) | Temperatur | Keine pro Station (Höhe für alle: 3 m): [Empfehlung nach Entfernung](user/stations.md#messnetze-ohne-standortdaten) |
| [openSenseMap](networks/opensensemap.md) (Crowdsourcing) | Unterschiedlich, weltweit | Temperatur, Luftfeuchte, Luftdruck (was die jeweilige Box misst) | Keine: [Empfehlung nach Entfernung](user/stations.md#messnetze-ohne-standortdaten) |

Beim Hinzufügen eines Standorts nutzt die Integration das Messnetz mit einer Station in der
Nähe. Details je Messnetz: [Unterstützte Messnetze](networks/index.md). Datenquellen und
Lizenzen: [Datenquellen](data-sources.md).

## Funktionen

- **Standort auf der Karte**, vorbelegt mit deinem Zuhause aus Home Assistant.
- **Stationsempfehlung** nach Entfernung, Umgebung (lokale Klimazonen) und Montagehöhe,
  mit einem Klick übernehmen oder selbst wählen.
- **Interaktive Stationskarte**, die nur so viele Stationen zulässt, wie ins API-Budget
  passen, und das resultierende Aktualisierungsintervall live anzeigt.
- **Eine Station oder eine Kombination**: Median mehrerer Stationen ohne Ausreißer.
- **Sensoren und eine Wetter-Entität** mit allen aktuellen Werten, dazu Diagnose-Sensoren.
- **Hält die API-Limits ein** mit gemeinsamem Abfrage-Budget und Cache für alle Standorte.
- **Mehrere Standorte** (Zuhause, Arbeit, …), jeder als eigenes Gerät.
- **Reparaturhinweise**, wenn eine gewählte Station keine Daten mehr liefert oder
  verschwindet, und **Vorschläge**, wenn neue Stationen in der Nähe hinzukommen.
- Deutsch und Englisch.

## So funktioniert es

```mermaid
flowchart LR
    API[(API des Messnetzes)]
    Hub[Hub<br>Abfrage-Budget, Cache,<br>Stationsliste]
    C1[Standort 1<br>Stationen + Kombination]
    C2[Standort 2<br>Stationen + Kombination]
    E1[Sensoren und<br>Wetter-Entität]
    E2[Sensoren und<br>Wetter-Entität]
    API -->|Stationsliste, täglich| Hub
    API -->|Messwerte| Hub
    Hub --> C1 --> E1
    Hub --> C2 --> E2
```

Alle Standorte eines Messnetzes teilen sich einen Hub, der mit dessen API spricht. Eine Station, die zwei
Standorte nutzen, wird deshalb nur einmal abgefragt, und die Abfragen aller Standorte
zusammen bleiben im API-Limit. Jeder Standort fragt seine Stationen ab und kombiniert ihre
letzten Werte zu einem Satz Entitäten.

## Wie geht es weiter

| Ich möchte | Seite |
|---|---|
| Die Integration installieren | [Installation](user/installation.md) |
| Einen Standort hinzufügen und Stationen wählen | [Einrichtung](user/setup.md) |
| Wissen, was jede Entität bedeutet | [Entitäten](user/entities.md) |
| Verstehen, welche Stationen empfohlen werden | [Stationsempfehlung](user/stations.md) |
| Ein Messnetz, seine Abdeckung und Besonderheiten kennenlernen | [Unterstützte Messnetze](networks/index.md) |
| Wissen, wie viele Stationen passen und warum | [API-Limits](user/api-limits.md) |
| Fehlende Werte oder einen Reparaturhinweis beheben | [Reparaturen und Fehlersuche](user/troubleshooting.md) |
| Am Code arbeiten | [Architektur](developer/architecture.md) |
