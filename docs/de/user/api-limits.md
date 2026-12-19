<!-- source: 1bc2af5e838ed021abcb1202a0ad76ec9f6e4376 -->
# API-Limits

Jedes Messnetz hat eigene Limits und ein eigenes Abfrage-Budget, aufgeführt unter *Limits* auf
seiner [Messnetz-Seite](../networks/index.md). Standorte in verschiedenen Messnetzen
beeinflussen sich nicht. openSenseMap hat sein Budget pro Gebiet; Boxen, die
[zu einem Standort eines städtischen Messnetzes hinzugefügt](../networks/opensensemap.md#boxen-an-einem-standort-eines-stadtischen-messnetzes)
sind, zählen ebenfalls gegen das Budget ihres Gebiets.

Die Limits gelten für deine öffentliche IP-Adresse: Andere Integrationen, Skripte oder Geräte,
die dieselbe API nutzen, teilen sie sich.

## Wie viele Stationen passen

Die Abfragen aller aktivierten Standorte eines Messnetzes müssen in seine geplanten Abfragen
pro Stunde passen (*Limits* auf der Messnetz-Seite). Wie viele ein Standort braucht, hängt vom
Messnetz ab.

### Eine Abfrage pro Station (Mannheim)

Jeder Standort braucht pro Station und Aktualisierung eine Abfrage; die Windstation zählt mit:

```text
Abfragen pro Stunde = (Stationen + Windstation) × 60 / Aktualisierungsintervall in Minuten
```

| Stationen + Wind | 10 min | 15 min | 20 min | 30 min |
|---|---|---|---|---|
| 1 + 1 | 12 | **8** | 6 | 4 |
| 2 + 1 | 18 | **12** | 9 | 6 |
| 4 + 1 | 30 | **20** | 15 | 10 |
| 6 + 1 | 42 | 28 | **21** | 14 |

Fett: das Intervall, das für einen einzelnen Standort automatisch gewählt wird. 10 Minuten
lassen sich in den Optionen wählen, wenn das Budget es zulässt. Einrichtung, Karte und
Optionen lassen nur Auswahlen zu, die passen; deaktivierte Standorte zählen nicht.

<a id="eine-abfrage-fur-alle-stationen-dortmund-basel-zurich-karlsruhe-dresden-munster"></a>

### Eine Abfrage für alle Stationen (alle anderen Messnetze)

Eine Abfrage liefert alle Stationen, die Zahl der Stationen kostet also nichts:

```text
Abfragen pro Stunde = 60 / Aktualisierungsintervall in Minuten   (pro Standort)
```

Standorte eines openSenseMap-Gebiets teilen sich diese Abfrage. Sie zählt deshalb nur einmal,
mit dem kürzesten ihrer Aktualisierungsintervalle.

### Bern

Eine GeoJSON-Abfrage liefert alle Stationen. Das gemeinsame Budget beträgt vier Messwertabfragen pro Stunde plus eine tägliche Stationsliste.

### Bonn

Eine Abfrage liefert alle Stationen. Alle Standorte teilen sich 4 Messwertabfragen pro Stunde. Die Stationsliste wird täglich abgerufen.

### Wien

Eine Abfrage liefert alle Stationen. Alle Standorte teilen sich 6 Messwertabfragen pro Stunde. Die Stationsliste wird täglich abgerufen.
