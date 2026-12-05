<!-- source: 48f417f4a6fc837f9e38d28a961dcfa722e2a6b6 -->
# API-Limits

Jedes Messnetz hat eigene Limits und ein eigenes Abfrage-Budget; Standorte in einem Messnetz
nehmen Standorten in einem anderen keine Stationen weg. Die dokumentierten Limits und was die
Integration sendet, stehen auf der Seite des jeweiligen Messnetzes:
[Smart City Mannheim](../networks/mannheim.md#limits),
[Klimamessnetz Dortmund](../networks/dortmund.md#limits),
[Smart Climate Luftklima Basel](../networks/basel.md#limits),
[Stadtklimamessnetz Zürich](../networks/zurich.md#limits),
[Sensor City Karlsruhe](../networks/karlsruhe.md#limits),
[KLIPS Dresden](../networks/dresden.md#limits),
[Stadt Temperatur Münster](../networks/muenster.md#limits),
[Stadtklima Stuttgart](../networks/stuttgart.md#limits),
[Estaciones meteorológicas de Madrid](../networks/madrid.md#limits),
[FMI City Weather Helsinki](../networks/helsinki.md#limits) und
[openSenseMap](../networks/opensensemap.md#limits). Diese Seite erklärt, wie das
Budget die Zahl der Stationen begrenzt. openSenseMap hat seine Limits und sein Budget pro
Gebiet: Standorte in verschiedenen Gebieten teilen sie nicht. Boxen, die
[zu einem Standort eines städtischen Messnetzes hinzugefügt](../networks/opensensemap.md#boxen-an-einem-standort-eines-stadtischen-messnetzes) sind,
zählen ebenfalls gegen das Budget ihres Gebiets; das Aktualisierungsintervall des Standorts
muss in beide Budgets passen.

Die Limits gelten für alles hinter deinem Internetanschluss (öffentliche IP-Adresse): Andere
Integrationen in Home Assistant, Skripte oder Geräte, die dieselbe API nutzen, teilen sie sich.

## Wie viele Stationen passen

Die Summe der Abfragen aller aktivierten Standorte eines Messnetzes darf höchstens die
geplanten Abfragen pro Stunde betragen (24 in Mannheim, Karlsruhe und Münster, 60 in Dortmund, Basel und Zürich, 12 in Dresden, Stuttgart und Madrid, 6 in Helsinki und pro openSenseMap-Gebiet). Wie viele Abfragen
ein Standort braucht, hängt davon ab, wie das Messnetz seine Werte liefert.

### Eine Abfrage pro Station (Mannheim)

Jeder Standort braucht pro gewählter Station und Aktualisierung eine Abfrage, die
Windstation zählt als Station:

```text
Abfragen pro Stunde = (Stationen + Windstation) × 60 / Aktualisierungsintervall in Minuten
```

| Stationen + Wind | 10 min | 15 min | 20 min | 30 min |
|---|---|---|---|---|
| 1 + 1 | 12 | **8** | 6 | 4 |
| 2 + 1 | 18 | **12** | 9 | 6 |
| 4 + 1 | 30 | **20** | 15 | 10 |
| 6 + 1 | 42 | 28 | **21** | 14 |

Fett: das Intervall, das für einen einzelnen Standort automatisch gewählt wird (das kürzeste
von 15, 20 und 30 Minuten, das passt). 10 Minuten lassen sich in den Optionen wählen, wenn
das Budget es zulässt.

- Einrichtung, Karte und Optionen lassen nur Auswahlen zu, die passen. Die Karte zeigt, wie
  viele Stationen passen und welches Intervall sich ergibt.
- Deaktivierte Standorte zählen nicht.
- Bei mehreren Standorten lässt jeder den anderen weniger Stationen oder ein längeres
  Intervall.

### Eine Abfrage für alle Stationen (Dortmund, Basel, Zürich, Karlsruhe, Dresden, Münster, Stuttgart, Madrid, Helsinki, openSenseMap) { #eine-abfrage-fur-alle-stationen-dortmund-basel-zurich-karlsruhe-dresden-munster }

Eine Abfrage liefert die Werte aller Stationen, die die Standorte nutzen. Die Anzahl der
Stationen kostet also keine Abfragen. [Karlsruhe](../networks/karlsruhe.md), [Dresden](../networks/dresden.md), [Münster](../networks/muenster.md), [Stuttgart](../networks/stuttgart.md), [Madrid](../networks/madrid.md), [Helsinki](../networks/helsinki.md) und [openSenseMap](../networks/opensensemap.md) funktionieren genauso:

```text
Abfragen pro Stunde = 60 / Aktualisierungsintervall in Minuten   (pro Standort)
```
