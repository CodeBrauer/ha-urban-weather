<!-- source: a3391c7faf813665c3579b6f6e5fa00f91f22114 -->
# Urban Weather (Stadtklima)

Home-Assistant-Integration für dichte Stadtklima-Messnetze, zunächst
[Mannheim, Dortmund, Basel, St. Gallen, Bern, Bonn, Wien, Innsbruck, Zürich, Karlsruhe, Dresden, Münster, Stuttgart, Bürstadt/Lampertheim, Madrid, Helsinki und Tampere](networks/index.md),
dazu die Crowdsourcing-Messnetze [openSenseMap](networks/opensensemap.md) und
[Netatmo Weathermap](networks/netatmo.md). Sie liefert Klimawerte für einen Ort deiner
Wahl: Temperatur, Luftfeuchte, Taupunkt, absolute Feuchte, gefühlte Temperatur, Luftdruck,
Globalstrahlung, Wind, Niederschlag, Beleuchtungsstärke und Feinstaub,
je nach Station.

Die Integration wählt die Station, die deinen Ort am besten abbildet. Passt die nächste
nicht (zu weit weg, andere Umgebung, auf einem Dach montiert), kombiniert sie stattdessen
mehrere Stationen um dich herum.

[![In HACS öffnen](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=CodeBrauer&repository=ha-urban-weather&category=integration)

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
- **Wetterdienste** rechnen mit Rasterzellen von mehreren Kilometern, nicht mit deiner
  Straße. Innenstädte bleiben mehrere Grad wärmer als der Stadtrand, besonders in klaren,
  windstillen Nächten.

Gemessen von den Netzen, die diese Integration liest:

| Stadt | Wann | Warm | Kühl | Unterschied |
|---|---|---|---|---:|
| Mannheim | 27.06.2026, 4 Uhr | 30,3 °C, Innenstadt | 24,3 °C, Gartenstadt | 6,0 °C |
| Zürich | 13.08.2025, 22 Uhr | 28,4 °C, Turbinenplatz | 19,6 °C, Affoltern | 8,8 °C |
| Dresden | 13.08.2025, 23 Uhr | 24,1 °C, Postplatz | 15,5 °C, Forstcamp Bühlau | 8,6 °C |
| Mannheim | 03.02.2025, 7 Uhr | −0,3 °C, Innenstadt | −5,6 °C, Gartenstadt | 5,3 °C |

Immer mehr Städte betreiben eigene Stadtklima-Messnetze. Diese Integration macht sie in
Home Assistant nutzbar.

## Unterstützte Messnetze

### Weltweite Messnetze

Stationen aus dem Crowdsourcing, an keine Stadt gebunden.

| Messnetz | Stationen | Werte | Standortdaten |
|---|---|---|---|
| [openSenseMap](networks/opensensemap.md) (Crowdsourcing) | Unterschiedlich, weltweit | Temperatur, Luftfeuchte, Luftdruck, Beleuchtungsstärke und PM1, PM2,5 und PM10, je nach Box | Keine |
| [Netatmo Weathermap](networks/netatmo.md) (Crowdsourcing, eigenes Konto nötig) | Unterschiedlich, weltweit | Temperatur und Luftfeuchte | Keine |

### Städtische Messnetze

Stationszahlen vom 22. Dezember 2026, wie auf der [Stationskarte](networks/map.md); sie schwanken von
Tag zu Tag.

| Messnetz | Stationen | Werte | Standortdaten |
|---|---|---|---|
| [Smart City Mannheim](networks/mannheim.md) | 425 | Temperatur, Luftfeuchte, Luftdruck und Globalstrahlung; Wind an einigen Masten | Umgebung, Dach und Hochpunkt |
| [Klimamessnetz Dortmund](networks/dortmund.md) | 76 | Temperatur und Luftfeuchte; manche Stationen messen auch Luftdruck, Globalstrahlung, Wind oder Niederschlag | Installationshöhe der Sensoren |
| [Smart Climate Luftklima Basel](networks/basel.md) | 68 | Temperatur und Niederschlag | Keine |
| [Luftwerte St. Gallen](networks/st_gallen.md) | 14 | Temperatur (stündlich) | Keine |
| [Smart Urban Heat Map Bern](networks/bern.md) | 38 | Temperatur und Luftfeuchte | Keine |
| [Klimamessnetz Bonn](networks/bonn.md) | 46 | Temperatur, Luftfeuchte und teilweise Luftdruck | Keine |
| [GeoSphere Austria Wien](networks/vienna.md) | 7 | Temperatur, Luftfeuchte, Wind, Luftdruck und Niederschlag | Keine |
| [GeoSphere Austria Innsbruck](networks/innsbruck.md) | 6 | Temperatur und Luftfeuchte; 4 auch Wind, 2 Luftdruck und Niederschlag | Keine |
| [Stadtklimamessnetz Zürich](networks/zurich.md) | 108 | Temperatur und Luftfeuchte | Keine |
| [Sensor City Karlsruhe](networks/karlsruhe.md) | 105 | Temperatur, Luftfeuchte, Luftdruck, Globalstrahlung, Wind | Keine (Temperatur meist in 4,5 m Höhe, Wind in 5 m Höhe) |
| [KLIPS Dresden](networks/dresden.md) | 149 | Temperatur und Luftfeuchte (stündlich) | Keine (meist Laternenmasten über 3 m) |
| [Stadt Temperatur Münster](networks/muenster.md) | 35 | Temperatur und Luftfeuchte | Keine |
| [Stadtklima Stuttgart](networks/stuttgart.md) | 5 | Temperatur, Luftfeuchte, Taupunkt, Luftdruck; Wind und Niederschlag an je 3 Stationen | Keine |
| [Smart City Bürstadt und Lampertheim](networks/buerstadt_lampertheim.md) | 143 | Temperatur und Luftfeuchte; 44 auch Wind | Keine |
| [Estaciones meteorológicas de Madrid](networks/madrid.md) | 24 | Temperatur und Luftfeuchte (stündlich); 10 auch Wind, 10 Niederschlag, 8 Globalstrahlung | Keine |
| [FMI City Weather Helsinki](networks/helsinki.md) | 12 | Temperatur | Keine (3 m hoch) |
| [FMI City Weather Tampere](networks/tampere.md) | 16 | Temperatur | Keine |

Ohne Standortdaten werden Stationen [nach Entfernung empfohlen](user/stations.md#messnetze-ohne-standortdaten).
Ein Standort nutzt das Messnetz mit einer Station in der Nähe. Details:
[Unterstützte Messnetze](networks/index.md), Lizenzen: [Datenquellen](data-sources.md).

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

Alle Standorte eines Messnetzes teilen sich einen Hub: Eine Station, die zwei Standorte
nutzen, wird nur einmal abgefragt, und alle Abfragen zusammen bleiben im API-Limit. Jeder
Standort kombiniert die letzten Werte seiner Stationen zu einem Satz Entitäten.

## Wie geht es weiter

| Ich möchte | Seite |
|---|---|
| Die Integration installieren | [Installation](user/installation.md) |
| Einen Standort hinzufügen und Stationen wählen | [Einrichtung](user/setup.md) |
| Wissen, was jede Entität bedeutet | [Entitäten](user/entities.md) |
| Ideen für Automationen finden | [Anwendungsbeispiele](user/use-cases.md) |
| Verstehen, welche Stationen empfohlen werden | [Stationsempfehlung](user/stations.md) |
| Ein Messnetz, seine Abdeckung und Besonderheiten kennenlernen | [Unterstützte Messnetze](networks/index.md) |
| Wissen, wie viele Stationen passen und warum | [API-Limits](user/api-limits.md) |
| Fehlende Werte oder einen Reparaturhinweis beheben | [Reparaturen und Fehlersuche](user/troubleshooting.md) |
| Am Code arbeiten | [Architektur](developer/architecture.md) |
