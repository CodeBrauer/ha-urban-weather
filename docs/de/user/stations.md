<!-- source: 1f939365162eb664d119276994ef155825acf036 -->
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
Standort niemand prüft; wähle mehrere davon.

## Selbst wählen

- Eine Station liefert genau ihre Werte, einschließlich kurzer lokaler Effekte.
- Mehrere Stationen liefern ihren Median, der ruhiger ist. Ab 4 werden Ausreißer verworfen.
- Je nach API-Budget bis zu 6 Stationen pro Standort. In
  [Mannheim](../networks/mannheim.md#limits) kannst du das Stundenlimit aufheben und bis zu 15 wählen.
- Bis zu 6 [openSenseMap-Boxen](../networks/opensensemap.md#boxen-an-einem-standort-eines-stadtischen-messnetzes)
  lassen sich zu einem Standort eines städtischen Messnetzes hinzufügen.

## Neue Stationen

Wird eine Station, die in den letzten 30 Tagen hinzukam, Teil der Empfehlung eines Standorts,
schlägt ein Reparaturhinweis die neue Empfehlung vor. Deine Auswahl ändert sich nur, wenn du
ihn übernimmst, weil andere Stationen die Werte und das API-Budget verschieben. Behältst du
deine Stationen, kommt derselbe Vorschlag nicht wieder.

Siehe [Reparaturen und Fehlersuche](troubleshooting.md#neue-stationen-in-der-nahe).
