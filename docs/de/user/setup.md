<!-- source: 7b99c8a1c037f7421719b37887c862d68a50c033 -->
# Einrichtung

*Einstellungen → Geräte & Dienste → Integration hinzufügen → Urban Weather (Stadtklima)*

Jeder Standort, den du hinzufügst, wird ein eigenes Gerät mit eigenen Entitäten.

```mermaid
flowchart LR
    Location[1. Standort] --> Several{Mehrere Messnetze<br>in Reichweite?}
    Several -- ja --> Network[Messnetz wählen] --> Env
    Several -- nein --> Env[2. Umgebung]
    Env --> Stations[3. Stationen]
    Stations -->|Empfehlung| Done([Gerät])
    Stations -->|Karte| Done
    Stations -->|Liste| Done
```

<div class="screenshots" markdown>

![1. Standort](../screenshots/01-location.jpg)

![2. Umgebung](../screenshots/02-environment.png)

![3. Stationen](../screenshots/03-menu.png)

![Aus einer Liste auswählen](../screenshots/05-list.png)

</div>

## 1. Standort

Verschiebe den Pin an den Ort, für den du Werte möchtest; er startet bei deinem Zuhause. Der
Kreis ist der Suchradius für die Empfehlung: standardmäßig 3 km, 500 m bis 10 km.

- Im Umkreis von 10 km muss eine Temperaturstation liegen.
- Standorte, die weniger als etwa 100 m auseinander liegen, gelten als derselbe.
- Sind mehrere Messnetze in Reichweite, fragt der nächste Schritt, welches der Standort
  nutzt; das nächstgelegene ist vorausgewählt. [openSenseMap](../networks/opensensemap.md)
  aus dem Crowdsourcing ist nie vorausgewählt und wird immer abgefragt.
- [Netatmo Weathermap](../networks/netatmo.md#einrichten) steht immer zur Wahl, ohne
  Entfernung. Sie braucht dein eigenes Netatmo-Konto; die Einrichtung zeigt die Schritte.

## 2. Umgebung

Wie ist die Gegend um den Standort bebaut? Danach richtet sich, welche Stationen ihn am
besten abbilden (siehe [Stationsempfehlung](stations.md)).

| Option | Lokale Klimazonen |
|---|---|
| Dicht bebaut (geschlossene Innenstadt-Blöcke) | 1–3 |
| Locker bebaut (Einzel-, Reihenhäuser, Blöcke mit Grün) | 4–6, 9 |
| Industrie oder große Gewerbebauten | 7, 8, 10 |
| Grün oder offen (Park, Wald, Felder, Wasser) | 11–17 |

Vorausgewählt ist sie laut Karte der lokalen Klimazonen. Ändere sie, wenn deine direkte
Umgebung anders ist, zum Beispiel bei einem Haus neben einem großen Park.

## 3. Stationen

| Auswahl | Was passiert |
|---|---|
| **Empfehlung übernehmen** | Übernimmt die empfohlenen Stationen und die Windstation. Nur angeboten, wenn die Empfehlung ins [API-Budget](api-limits.md) passt. |
| **Auf der interaktiven Karte auswählen** | Öffnet die Karte in einem neuen Fenster. Klicke Stationen an, um sie aus- oder abzuwählen, und wähle eine Windstation. Nach *Speichern* geht die Einrichtung von selbst weiter. |
| **Aus einer Liste auswählen** | Zeigt die 15 nächsten Stationen, die Empfehlung vorausgewählt, und eine Liste der Windstationen. |

An einem Standort eines städtischen Messnetzes bieten Liste und Karte auch openSenseMap-Boxen
an, nie vorausgewählt ([Details](../networks/opensensemap.md#boxen-an-einem-standort-eines-stadtischen-messnetzes)).
Die openSenseMap-Anbindung ist experimentell und lässt sich
[abschalten](../networks/opensensemap.md#abschalten).

Beschriftungen wie `290 m ↓ · DODFRP · empfohlen · Feuchte, Druck` zeigen Entfernung
und Richtung von deinem Standort aus, die Station, Kennzeichen (*Dach/Hochpunkt*,
*empfohlen*) und was die Station außer der Temperatur misst. Messnetze mit Standortdaten
zeigen auch Stadtteil und Umgebung.

Ein Standort bekommt nur dann einen [Sensor](entities.md) für einen Wert, wenn eine seiner
Stationen ihn misst. Wind steht nicht in der Beschriftung, weil er nur von der Windstation
kommt.

### Interaktive Karte

- Zeigt bis zu 60 Stationen, nach Entfernung nummeriert; openSenseMap-Boxen sind eckig.
- Nennt, was eine Station misst, wenn du auf sie zeigst. Gewählte Stationen zeigen es als
  Symbole, die Legende erklärt sie. Werte, die keine gewählte Station misst, sind dort blass.
- Lässt nur so viele Stationen zu, wie ins API-Budget passen, und zeigt das
  Aktualisierungsintervall live an.
- Der Link gilt 30 Minuten und nur für diese Einrichtung.

![Interaktive Stationskarte](../screenshots/04-map.jpg)

## Das Gerät

Das Gerät heißt wie dein Zuhause, wenn der Pin höchstens 100 m davon entfernt ist, sonst wie
der Stadtteil. Die Entitäts-IDs folgen dem Namen, zum Beispiel `sensor.home_temperatur`.

Das Aktualisierungsintervall ist das kürzeste von 15, 20 und 30 Minuten, das ins API-Budget
passt.

![Gerät mit allen Sensoren](../screenshots/06-device.png)

## Stationen und Einstellungen ändern

*Konfigurieren* am Integrationseintrag:

| Option | Bedeutung |
|---|---|
| Stationen für Temperatur und weitere Werte | Standardmäßig bis zu 6 Stationen, abhängig vom API-Budget beim gewählten Intervall. |
| Station für Wind | Eine Station oder keine. Wind wird nicht gemittelt. |
| Hinzugefügte openSenseMap-Stationen | Nur bei einem städtischen Messnetz mit Boxen in der Nähe: bis zu 6 Boxen, kombiniert mit den Stationen des Messnetzes als Referenz ([Details](../networks/opensensemap.md#boxen-an-einem-standort-eines-stadtischen-messnetzes)). |
| Aktualisierungsintervall | 10, 15, 20 oder 30 Minuten, soweit das API-Budget es zulässt. |
| Stationssensoren auf der Karte anzeigen | Fügt den Temperatursensoren der Stationen Koordinaten für die [Karte](entities.md#stationssensoren) hinzu. Standardmäßig aus. |
| Taupunkt-Korrektur | −3,0 bis +3,0 K auf den Taupunkt, für Stationen, die zu feucht oder zu trocken messen. Bekannte Fälle stehen unter *Besonderheiten* auf den [Messnetz-Seiten](../networks/index.md). |
| Abfragelimit aufheben | [Nur in Mannheim](../networks/mannheim.md#limits). Hebt das Stundenlimit für alle Mannheimer Standorte auf und erlaubt bis zu 15 Stationen je Standort. Die API kann weiterhin alle Standorte pausieren. |

Entitäten, die die neue Auswahl nicht mehr liefert, werden nicht verfügbar und lassen sich
löschen.

!!! tip "Nach eigenem Zeitplan aktualisieren"
    Um zum Beispiel nachts seltener zu aktualisieren, schalte in den *Systemoptionen* des
    Eintrags *Abfrage von Änderungen aktivieren* aus und rufe `homeassistant.update_entity` in
    einer Automation auf
    ([Anleitung von Home Assistant, englisch](https://www.home-assistant.io/common-tasks/general/#defining-a-custom-polling-interval)).
    Eine Entität pro Standort genügt, sie aktualisiert alle. Rufe die Aktion nicht öfter auf,
    als das hier eingestellte Aktualisierungsintervall vorgibt: Das API-Budget ist für dieses
    Intervall geplant, und dazwischen werden die Messwerte wiederverwendet.

<div class="screenshots" markdown>

![Konfigurieren](../screenshots/08-options.png)

</div>

## Standort verschieben

*Neu konfigurieren* fragt erneut nach Standort, Umgebung und Stationen. Das ist auch der Weg
zur interaktiven Karte für einen bestehenden Standort. Die übrigen Optionen bleiben.

Ist die openSenseMap-Stationsliste nicht verfügbar, bleiben die hinzugefügten Boxen bei
einem Umzug innerhalb desselben Gebiets erhalten. Bei einem Umzug in ein anderes Gebiet
werden die hinzugefügten Boxen entfernt. Beim Abschluss erscheint ein Hinweis.

Ein Standort bleibt in seinem Messnetz; für ein anderes Messnetz füge einen neuen Standort
hinzu.

## Mehrere Standorte

Füge die Integration für jeden Ort erneut hinzu. In Mannheim teilen sich die Standorte das
API-Budget: Jeder lässt den anderen weniger Stationen oder ein längeres Intervall. Lassen sie
keinen Platz für eine einzige Station, bricht die Einrichtung mit einem Hinweis ab. In allen
anderen Messnetzen (bei openSenseMap und Netatmo: im selben Gebiet) teilen sich die Standorte
[eine Abfrage](api-limits.md#eine-abfrage-fur-alle-stationen-alle-anderen-messnetze) und
schränken sich nicht gegenseitig ein.
