<!-- source: aeaf48e9f4ebc055f43f41b5bcb66ca039aee9ed -->
# API-Limits

Jedes Messnetz hat eigene Limits und ein eigenes Abfrage-Budget, aufgeführt unter *Limits* auf
seiner [Messnetz-Seite](../networks/index.md). Standorte in verschiedenen Messnetzen
beeinflussen sich nicht. openSenseMap hat sein Budget pro Gebiet; Boxen, die
[zu einem Standort eines städtischen Messnetzes hinzugefügt](../networks/opensensemap.md#boxen-an-einem-standort-eines-stadtischen-messnetzes)
sind, zählen ebenfalls gegen das Budget ihres Gebiets.
[Netatmo](../networks/netatmo.md#limits) zählt pro Konto, zusammen mit der Netatmo-Integration
von Home Assistant.

Die Limits gelten für deine öffentliche IP-Adresse: Andere Integrationen, Skripte oder Geräte,
die dieselbe API nutzen, teilen sie sich.

Abfragen vor einem Neustart von Home Assistant zählen danach weiter. Ist keine mehr übrig,
startet ein Standort von selbst, sobald die nächste erlaubt ist. Nach mehreren Neustarts in
kurzer Zeit kann das 10 bis 15 Minuten oder länger dauern (Bern, Bonn, Wien, Innsbruck); bis dahin sind
seine Entitäten nicht verfügbar.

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
| 6 + 1 | 42 | **28** | 21 | 14 |

Die fett gedruckten Werte zeigen den Standard für einen einzelnen Mannheimer Standort.
Bei openSenseMap zählst du nur die Boxen, da es keine Windstation gibt. In den Optionen
kannst du 10 Minuten wählen, wenn das Budget es zulässt. Deaktivierte Standorte zählen
nicht. Nur in [Mannheim](../networks/mannheim.md#limits) kannst du das Stundenlimit aufheben.

<a id="eine-abfrage-fur-alle-stationen-dortmund-basel-zurich-karlsruhe-dresden-munster"></a>

### Eine Abfrage für alle Stationen (alle anderen Messnetze)

Eine Abfrage liefert alle Stationen, die Zahl der Stationen kostet also nichts:

```text
Abfragen pro Stunde = 60 / kürzestes Aktualisierungsintervall in Minuten
```

Netatmo braucht bis zu 3 Abfragen, wenn die gewählten Stationen weit auseinander liegen.

Alle Standorte des Messnetzes (bei openSenseMap und Netatmo die Standorte des Gebiets) teilen sich
diese Abfrage. Sie zählt einmal pro kürzestem Aktualisierungsintervall. Städtische Standorte
können früher aktualisieren, um einer gemeinsamen Abfrage zu folgen. Messwerte von
hinzugefügten openSenseMap-Boxen nutzen sie weiter, bis der Standort selbst aktualisieren
muss. Bei einem Ausfall teilen sich laufende Standorte die fehlgeschlagenen Versuche im
gleichen Takt. Standorte in der Einrichtung können es im Rahmen der API-Limits früher
erneut versuchen.

### Bern

Eine GeoJSON-Abfrage liefert alle Stationen. Das gemeinsame Budget beträgt vier geplante Messwertabfragen pro Stunde plus eine tägliche Stationsliste.

### Bonn

Eine Abfrage liefert alle Stationen. Alle Standorte teilen sich 4 geplante Messwertabfragen pro Stunde. Die Stationsliste wird täglich abgerufen.

### Wien

Eine Abfrage liefert alle Stationen. Alle Standorte teilen sich 6 geplante Messwertabfragen pro Stunde. Die Stationsliste wird täglich abgerufen.

### Innsbruck

Dasselbe Modell und Budget wie Wien, getrennt gezählt. Das Limit von GeoSphere gilt für beide zusammen; die beiden Budgets bleiben weit darunter.
