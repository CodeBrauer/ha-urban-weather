<!-- source: a7a0e98b8cad926c4845fa4e0ccda0d8de3f28b8 -->
# Anwendungsbeispiele

Messwerte aus deinem eigenen Stadtteil lassen Automationen dort funktionieren, wo eine
regionale Vorhersage zu grob ist. Die Beispiele nutzen einen Standort namens *Home*; passe
Entitäts-IDs und Benachrichtigungsdienst an deine Installation an.

| Anwendung | Entitäten | Idee |
|---|---|---|
| Heizung, Wärmepumpe | Temperatur | Außentemperatur für Thermostate und die Heizkurve |
| Frostwarnung für Pflanzen | Temperatur, Taupunkt | Kübel reinholen, wenn Frost oder Reif kommt |
| Lüften, Schimmel | Temperatur, Luftfeuchtigkeit | Fenster nur öffnen, wenn die Außenluft trockener ist als die Raumluft |
| Nachts kühlen | Temperatur | Fenster öffnen statt Klimaanlage, wenn es draußen kühler ist |
| Markise, Rollläden | Globalstrahlung, Windböe | Bei Sonne beschatten, bei Böen die Markise einfahren |
| Hitzeschutz | Gefühlte Temperatur, Temperatur | Warnung an heißen Tagen und in Tropennächten, zum Beispiel für ältere Angehörige |
| Gießen | Temperatur, Globalstrahlung | Nach einem heißen, sonnigen Tag mehr gießen |
| Auto, Fahrrad | Temperatur, Taupunkt | Morgens vor gefrorener Scheibe oder Glätte warnen |

## Heizung und Thermostate

Thermostat-Integrationen mit Eingang für einen Außenfühler können den Temperatursensor des
Standorts statt eines Sensors an deiner Hauswand nutzen:

- [Versatile Thermostat](https://www.versatile-thermostat.org/en/docs/base-attributes/#choosing-basic-attributes):
  als *Außentemperatursensor* wählen. Sein
  [TPI-Algorithmus](https://www.versatile-thermostat.org/en/docs/algorithms/#the-tpi-algorithm)
  heizt umso mehr, je kälter es draußen ist.
- [Better Thermostat](https://better-thermostat.org/deep-explanations/summer-mode/): als
  *Außentemperatursensor* wählen. Die Heizung bleibt aus, sobald die Außentemperatur, über
  etwa einen Tag gemittelt, die eingestellte Schwelle erreicht.

Hat der Standort [keinen aktuellen Wert](entities.md#wenn-werte-fehlen), wird der Sensor nicht
verfügbar. Better Thermostat macht mit dem zuletzt Bekannten weiter und heizt, wenn nichts
bekannt ist. Versatile Thermostat behält ebenfalls den letzten Wert, aber standardmäßig geht
ein `over_switch`- oder `over_valve`-Thermostat, das mit 50 % oder mehr heizt, nach
60 Minuten ohne neuen Wert in den Sicherheitsmodus. Du kannst
[den Außensensor von dieser Prüfung ausnehmen](https://www.versatile-thermostat.org/en/docs/feature-advanced/#global-advanced-configuration).

Auch eine Wärmepumpe oder ein Heizkessel mit witterungsgeführter Heizkurve kann den Wert
nutzen, wenn eine externe Außentemperatur angenommen wird, zum Beispiel über die jeweilige
Integration, ESPHome oder Modbus. Sende ihn aus einem Template-Sensor, der auf eine
Wetter-Entität einer anderen Integration ausweicht, damit es eine Zahl gibt, solange eine der
beiden Quellen funktioniert:

```yaml
template:
  - sensor:
      - name: "Außentemperatur Heizung"
        unique_id: aussentemperatur_heizung
        device_class: temperature
        unit_of_measurement: "°C"
        state: >
          {{ states('sensor.home_temperatur')
             if has_value('sensor.home_temperatur')
             else state_attr('weather.forecast_home', 'temperature') }}
        availability: >
          {{ has_value('sensor.home_temperatur')
             or state_attr('weather.forecast_home', 'temperature') is not none }}
```

!!! warning "Kein Ersatz für einen Sicherheitsfühler"
    Der Wert beschreibt deinen Stadtteil, nicht dein Haus. Braucht deine Heizung für den
    sicheren Betrieb einen eigenen Außenfühler, etwa für den Frostschutz, lass ihn
    angeschlossen.

## Frostwarnung für Pflanzen

In klaren Nächten bildet sich Frost auf Blättern schon über 0 °C; ein Taupunkt unter 0 °C
bedeutet Reif.

[![Blueprint importieren](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2FCodeBrauer%2Fha-urban-weather%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Furban_weather%2Ffrost_warning.yaml)

Der Blueprint funktioniert mit jedem Außentemperatursensor. Wähle den Sensor, die Grenze
(Standard: 2 °C) und was passieren soll, zum Beispiel eine Benachrichtigung. Er warnt einmal
und erst dann wieder, wenn die Temperatur zwischendurch mindestens 1 °C über der Grenze lag.
Startet Home Assistant während des Frosts neu, warnt er noch einmal.

Um den Taupunkt einzubeziehen und erst ab dem Nachmittag zu warnen, nimm stattdessen diese
Automation:

```yaml
alias: "Frostwarnung für Pflanzen"
triggers:
  - trigger: numeric_state
    entity_id: sensor.home_temperatur
    below: 2
  - trigger: numeric_state
    entity_id: sensor.home_taupunkt
    below: 0
conditions:
  - condition: time
    after: "16:00:00"
actions:
  - action: notify.mobile_app_mein_handy
    data:
      message: "Heute Nacht Frost: Pflanzen reinholen ({{ states('sensor.home_temperatur') }} °C)."
mode: single
```

## Lüften, wenn die Außenluft trockener ist

Die relative Luftfeuchte täuscht bei unterschiedlichen Temperaturen: Kalte, feucht wirkende
Luft enthält oft weniger Wasser als warme Raumluft. Der Taupunkt zeigt, wie viel Wasser die
Luft wirklich enthält.

[![Blueprint importieren](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2FCodeBrauer%2Fha-urban-weather%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Furban_weather%2Fventilation_advice.yaml)

Der Blueprint funktioniert mit beliebigen Temperatur- und Feuchtesensoren, einem Paar für den
Raum und einem für draußen, und berechnet die Taupunkte selbst. Er meldet sich einmal, wenn
die Luftfeuchtigkeit im Raum über der Grenze liegt (Standard: 60 %) und der Taupunkt draußen
mindestens 2 °C niedriger ist. Auf Wunsch meldet er sich nur, wenn es draußen auch kühler ist.
Er meldet sich erst dann wieder, wenn die Luftfeuchtigkeit im Raum zwischendurch mindestens
5 % unter der Grenze lag oder die Außenluft nicht mehr trockener war (oder, mit der Option,
nicht mehr kühler). Startet Home Assistant zwischendurch neu, meldet er sich eventuell noch
einmal.

## Mit Außenluft kühlen

An heißen Tagen bleiben die Räume noch lange warm, wenn es draußen schon abgekühlt ist.

[![Blueprint importieren](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2FCodeBrauer%2Fha-urban-weather%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Furban_weather%2Fcooling_advice.yaml)

Der Blueprint funktioniert mit jedem Innen- und Außentemperatursensor. Er meldet sich einmal,
wenn der Raum über der Grenze liegt (Standard: 24 °C) und es draußen mindestens 1 °C kühler
ist, und erst dann wieder, wenn es draußen zwischendurch mindestens so warm war wie drinnen.
Startet Home Assistant neu, während es draußen kühler ist, meldet er sich eventuell noch
einmal.

## Markise bei Böen einfahren

```yaml
alias: "Markise: bei Böen einfahren"
triggers:
  - trigger: numeric_state
    entity_id: sensor.home_windboe
    above: 40
actions:
  - action: cover.close_cover
    target:
      entity_id: cover.markise
```

Wind und Böen brauchen eine Windstation am Standort, siehe
[Stationen und Einstellungen ändern](setup.md#stationen-und-einstellungen-andern).

## Warnung vor einer Tropennacht

Innenstädte kühlen nachts weniger ab als der Stadtrand. Eine Nacht, die über 20 °C bleibt,
ist eine Tropennacht.

```yaml
alias: "Tropennacht steht an"
triggers:
  - trigger: time
    at: "22:00:00"
conditions:
  - condition: numeric_state
    entity_id: sensor.home_temperatur
    above: 24
actions:
  - action: notify.mobile_app_mein_handy
    data:
      message: "Warme Nacht: Morgens die Fenster auf der Sonnenseite schließen."
```
