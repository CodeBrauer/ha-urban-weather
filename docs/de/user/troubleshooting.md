<!-- source: a19d71100563f91643ca63a88a859b8e6b95d06f -->
# Reparaturen und Fehlersuche

## Reparaturhinweise

Probleme, die du beheben kannst, erscheinen unter *Einstellungen → System → Reparaturen*,
jeweils mit einem Button *Beheben*. Die Netatmo-Hinweise haben keinen: Sie verlinken
stattdessen die [Schritte zum Einrichten](../networks/netatmo.md#einrichten).

| Hinweis | Wann | Lösung |
|---|---|---|
| Station *X* sendet keine Daten | Eine gewählte Station hat 24 Stunden lang keine aktuellen Daten geliefert (48 Stunden in einem [Crowdsourcing-Netz](../networks/index.md)) | Empfehlung ohne diese Station übernehmen oder aus einer Liste auswählen |
| Station *X* gibt es nicht mehr | Die API kennt eine gewählte Station nicht mehr | Empfehlung ohne diese Station übernehmen oder aus einer Liste auswählen |
| openSenseMap-Box *X* liefert keine Daten | Eine gelistete Zusatzbox eines städtischen Standorts hat 48 Stunden lang keine aktuellen Daten geliefert | Box aus der Auswahl entfernen |
| Neue Stationen bei *Standort* | Neue Stationen gehören zur Empfehlung, 30 Tage lang nach ihrem Erscheinen (nicht in Crowdsourcing-Netzen) | Empfehlung übernehmen oder bisherige Stationen behalten |
| Netatmo-Konto fehlt | Die Netatmo-Integration ist nicht eingerichtet oder deaktiviert | Mit einer eigenen App einrichten |
| Netatmo ist über Home Assistant Cloud verknüpft | So lässt sich das Konto nicht nutzen | Netatmo-Integration mit einer eigenen App neu einrichten |
| Kein Zugriff auf das Netatmo-Konto | Die Netatmo-Integration von Home Assistant hat sich geändert | Urban Weather aktualisieren oder [das Problem melden](https://github.com/CodeBrauer/ha-urban-weather/issues) |

Solange werden die übrigen gewählten Stationen weiter verwendet. Der Hinweis verschwindet von
selbst, wenn die Station wieder Daten liefert oder du sie nicht mehr verwendest.

Hat der Betreiber nur die Messtechnik einer Station ausgetauscht, wechselt der Standort von
selbst zum neuen Sensor und eine Benachrichtigung informiert dich. Das geschieht mit der
täglichen Aktualisierung der Stationsliste, der Hinweis kann also bis zu einen Tag lang
erscheinen. Entitäten und Verlauf bleiben erhalten.

```mermaid
stateDiagram-v2
    state "Liefert Daten" as Delivering
    state "Stumm" as Silent
    state "Ausgefallen" as Offline
    state "Entfernt" as Removed
    state "Ersetzt" as Replaced
    [*] --> Delivering
    Delivering --> Silent: keine aktuellen Daten
    Silent --> Delivering: wieder Daten
    Silent --> Offline: 24 Stunden ohne Daten<br>(Crowdsourcing: 48 Stunden)
    Offline --> Delivering: wieder Daten, Hinweis gelöscht
    Delivering --> Removed: API antwortet 404 oder Station<br>fehlt in der Stationsliste
    Removed --> Delivering: Station wieder da, Hinweis gelöscht
    Offline --> Replaced: Beheben
    Removed --> Replaced: Beheben
    Removed --> Replaced: neuer Sensor mit gleichem Namen<br>am selben Ort
    Replaced --> [*]: Standort lädt mit neuen Stationen neu
```

### Neue Stationen in der Nähe

```mermaid
stateDiagram-v2
    state "Vorgeschlagen" as Suggested
    state "Übernommen" as Applied
    state "Ignoriert" as Ignored
    [*] --> Suggested: neue Stationen in der Empfehlung
    Suggested --> Applied: Empfehlung übernehmen
    Suggested --> Ignored: Bisherige Stationen behalten
    Suggested --> [*]: Empfehlung ändert sich oder<br>Stationen nicht mehr neu
    Ignored --> Suggested: ein anderer Vorschlag
    Applied --> [*]
```

Behältst du deine Stationen, wandert der Hinweis zu den ignorierten Reparaturen.

## API-Ausfall oder Rate-Limit

Dafür gibt es keinen Reparaturhinweis, weil es nichts zu beheben gibt. Übersprungene
Stationen werden kurz danach erneut abgefragt; die Entitäten behalten ihre letzten Werte,
bis die neueste Messung mindestens 60 Minuten alt ist, und sind danach nicht verfügbar, bis
wieder Daten kommen ([Details](entities.md#wenn-werte-fehlen)).

Ein Rate-Limit wird einmal als Warnung protokolliert. Passiert das oft, nutzt wahrscheinlich
noch etwas anderes an deinem Internetanschluss die API; wähle weniger Stationen oder ein
längeres Intervall. Ausfälle eines Messnetzes selbst zeigt die Seite
[Status der Messnetze](../networks/status.md).

Eine Automation kann dich bei einem Ausfall benachrichtigen:

```yaml
alias: "Urban Weather: keine Temperatur"
triggers:
  - trigger: state
    entity_id: sensor.home_temperatur
    to: unavailable
    for:
      minutes: 30
actions:
  - action: notify.mobile_app_mein_handy
    data:
      message: Seit 30 Minuten keine Außentemperatur.
```

## Meldungen

| Meldung | Bedeutung |
|---|---|
| Im Umkreis von 10 km gibt es keine Station. | Wähle einen Ort in oder bei einem [unterstützten Messnetz](../index.md#unterstutzte-messnetze). |
| Im Umkreis von 10 km gibt es keine Station von … | Ein verschobener Standort bleibt in seinem Messnetz. Für ein anderes Messnetz füge den Ort als neuen Standort hinzu. |
| Dieser Standort nutzt das Messnetz …, das diese Version der Integration nicht kennt. | Der Standort wurde mit einer neueren Version eingerichtet. Aktualisiere die Integration oder füge den Standort neu hinzu. |
| Die Stationsliste konnte nicht von … geladen werden. | Die API ist nicht erreichbar und es gibt noch keine gespeicherte Stationsliste. Beim Hinzufügen eines Standorts versuch es später erneut; beim Start wiederholt Home Assistant es von selbst. |
| Zu viele API-Abfragen pro Stunde. | Die Auswahl passt nicht ins Budget. Wähle weniger Stationen, keine Windstation oder ein längeres Intervall. |
| Keine der gewählten Stationen existiert mehr. | Alle Stationen des Standorts sind weg. Wähle neue mit *Beheben* unter *Reparaturen*, bei einem openSenseMap-Standort unter *Konfigurieren*. |
| Abfragen an … sind fehlgeschlagen: …. | Die API des Messnetzes antwortet mit einem Fehler oder gar nicht. Der Standort versucht es von selbst erneut; die [Statusseite](../networks/status.md) zeigt, ob das Messnetz ausgefallen ist. |
| Das Abfrage-Budget der API ist gerade aufgebraucht. | Der Standort versucht es nach der angegebenen Zeit von selbst erneut. [Nach mehreren Neustarts](api-limits.md) in kurzer Zeit ist das normal. |
| Keine der gewählten Stationen hat zuletzt aktuelle Daten geliefert. | Die Entitäten sind nicht verfügbar, bis wieder Daten kommen. |

## Diagnose und Logs

- *Diagnose herunterladen* am Integrationseintrag: Stationen, Messungen, warum eine Station
  weggelassen wurde, kombinierte Werte und Abfrage-Budget, ohne die Koordinaten des Standorts.
- *Debug-Protokollierung aktivieren* am Integrationseintrag, oder dauerhaft in der
  `configuration.yaml`:

```yaml
logger:
  logs:
    custom_components.urban_weather: debug
```

Wenn du [ein Problem meldest](https://github.com/CodeBrauer/ha-urban-weather/issues),
häng die Diagnose und das Debug-Log an.
