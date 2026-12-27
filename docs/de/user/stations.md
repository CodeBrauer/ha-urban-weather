<!-- source: 769698cc1468f756419cacb191de8a11a9add3cd -->
# Stationsempfehlung

Dichte Netze wie [das Mannheimer](../networks/mannheim.md) mit über 400 Stationen haben viele davon in
Straßenschluchten, auf Dächern oder in Parks, oft nur wenige hundert Meter voneinander
entfernt. Ihre Werte unterscheiden sich, deshalb
ist die nächste Station nicht immer die beste für deinen Ort.

## Stationen

Eine Station ist ein Ort mit einem oder mehreren Sensoren. In einem Messnetz mit
Standortdaten hat jede Station:

| Eigenschaft | Quelle |
|---|---|
| Code | Stations- oder Sensornamen der API |
| Stadtteil | OpenStreetMap |
| Umgebung | Lokale Klimazone aus dem Metadatenkatalog der Stadt, sonst aus der globalen LCZ-Karte |
| Dach oder Hochpunkt | Montagezone und Höhe über Grund aus dem Metadatenkatalog |

Details: [Stationen und Referenzdaten](../developer/reference-data.md).

## So entsteht die Empfehlung

```mermaid
flowchart LR
    All[Temperaturstationen<br>nach Entfernung] --> Street[Dächer und Hochpunkte<br>weglassen]
    Street --> Near{Nächste im Umkreis von 1 km,<br>gleiche Umgebung?}
    Near -- ja --> Single[Allein verwenden]
    Near -- nein --> Combine[Bis zu 4 kombinieren,<br>gleiche Umgebung zuerst]
```

- Stationen auf Dächern oder Hochpunkten messen anders als im Straßenraum und werden für die
  Temperatur nicht empfohlen. Wählen kannst du sie trotzdem (gekennzeichnet mit
  *Dach/Hochpunkt*).
- Kombinierte Stationen kommen aus dem Suchradius, oder es sind die 4 nächsten, wenn dort
  keine liegt.
- Die Windstation ist die nächste Station mit Windsensor.
- Die Einrichtung zeigt die Begründung: Die nächste Station passt, ist zu weit weg oder hat
  eine andere Umgebung.
- Passt die Empfehlung nicht ins [API-Budget](api-limits.md), sagt die Einrichtung das, und
  Karte und Liste starten mit dem Teil, der noch passt.

## Messnetze ohne Standortdaten

Die meisten Messnetze veröffentlichen keine Standortdaten pro Station (Umgebung, Dach, Höhe);
welche, zeigt die [Messnetz-Tabelle](../networks/index.md). Dort entscheidet allein die
Entfernung: Die nächste Station im Umkreis von 1 km wird allein verwendet, sonst werden bis zu
4 Stationen im Suchradius kombiniert. Die Umgebung, die du bestätigst, wird gespeichert,
ändert die Empfehlung aber nicht.

Die Boxen von [openSenseMap](../networks/opensensemap.md) sind private Stationen, deren
Standort niemand prüft; wähle mehrere davon. Bei [Netatmo](../networks/netatmo.md#crowdsourcing)
werden immer die 4 nächsten Stationen empfohlen.

## Selbst wählen

- Eine Station liefert genau ihre Werte, einschließlich kurzer lokaler Effekte.
- Mehrere Stationen liefern ihren Median, der ruhiger ist. Ab 4 werden Ausreißer verworfen.
- Je nach API-Budget bis zu 6 Stationen pro Standort. In
  [Mannheim](../networks/mannheim.md#limits) kannst du das Stundenlimit aufheben und bis zu 15 wählen.
- Bis zu 6 [openSenseMap-Boxen](../networks/opensensemap.md#boxen-an-einem-standort-eines-stadtischen-messnetzes)
  lassen sich zu einem Standort eines städtischen Messnetzes hinzufügen.

## So wird ein Messwert geprüft

Im Attribut `station_checks` des Temperatursensors findest du für jede gewählte Station
das Messnetz und den Code. Fehlt die Station in der Liste (`unlisted`), bleibt nur die
Sensor-ID als Code. Sonst siehst du auch den Namen oder ersatzweise den Code.

Das Messnetz bestimmt, welche Felder eine Station liefert. Bei openSenseMap zählen Titel
und Einheit. Die Integration kombiniert dort nur Werte, die höchstens 15 Minuten von der
Temperaturmessung entfernt sind. Sie sucht die neueste plausible Temperatur innerhalb
der [Alters- und Wertebereiche](../developer/aggregation.md). Gibt es keine, erklärt
`reason` den Ausschluss mit `missing` (keine Temperatur verfügbar), `too_old` (zu alt),
`future` (mehr als zwei Minuten in der Zukunft), `implausible` (außerhalb des Bereichs) oder
`deferred` (noch nicht abgefragt, weil das Abfrage-Budget gerade aufgebraucht ist; die
Abfrage folgt kurz darauf).

Ab vier eigenen Stationen prüft die Integration schrittweise, welche Temperatur mehr als
2,5 K vom Median abweicht. Sie verwirft dabei immer weniger als die Hälfte. Zusätzliche
Boxen vergleicht sie schon ab einer nutzbaren eigenen Station mit dem Median der eigenen
Stationen. Ohne eigene Werte prüft sie die Boxen untereinander. Ausreißer tragen den
Grund `outlier`: Ihre Temperatur und Luftfeuchte fallen weg, ihre anderen Werte zählen
weiter. Eine Station mit einem anderen Grund trägt keine Werte zur Aggregation bei.
Wind wird separat ausgewertet und kommt von der gewählten Windstation.

Soweit verfügbar siehst du Temperatur, Luftfeuchte und Messzeit. `deviation_k` ist die
Temperatur der Station minus dem endgültigen Median in Kelvin. Dieser kann sich vom
Median im jeweiligen Prüfschritt unterscheiden. Die Temperatur-Spannweite zeigt den
Unterschied zwischen der wärmsten und kältesten verwendeten Station.

## Neue Stationen

Wird eine Station, die in den letzten 30 Tagen hinzukam, Teil der Empfehlung eines Standorts,
schlägt ein Reparaturhinweis die neue Empfehlung vor. Deine Auswahl ändert sich nur, wenn du
ihn übernimmst, weil andere Stationen die Werte und das API-Budget verschieben. Behältst du
deine Stationen, kommt derselbe Vorschlag nicht wieder.

In den Crowdsourcing-Netzen openSenseMap und Netatmo gibt es diese Vorschläge nicht: Ihre
Stationen verstummen oft und kommen zurück, eine neu aufgetauchte Station ist also selten
wirklich neu.

Siehe [Reparaturen und Fehlersuche](troubleshooting.md#neue-stationen-in-der-nahe).
