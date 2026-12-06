<!-- source: d04aadc52551d6abf09ee7427a977ee7c8b85660 -->
# Anwendungsbeispiele

Messwerte aus deinem eigenen Stadtteil lassen Automationen dort funktionieren, wo eine
regionale Vorhersage zu grob ist. Die Beispiele nutzen einen Standort namens *Home*; passe
Entitäts-IDs und Benachrichtigungsdienst an deine Installation an.

| Anwendung | Entitäten | Idee |
|---|---|---|
| Heizung, Wärmepumpe | Temperatur | Außenfühler für die Heizkurve, ohne eigenen Sensor an der Nordwand |
| Frostwarnung für Pflanzen | Temperatur, Taupunkt | Kübel reinholen, wenn Frost oder Reif kommt |
| Lüften, Schimmel | Absolute Luftfeuchtigkeit | Fenster nur öffnen, wenn die Außenluft trockener ist als die Raumluft |
| Nachts kühlen | Temperatur | Fenster öffnen statt Klimaanlage, wenn es draußen kühler ist |
| Markise, Rollläden | Globalstrahlung, Windböe | Bei Sonne beschatten, bei Böen die Markise einfahren |
| Hitzeschutz | Gefühlte Temperatur, Temperatur | Warnung an heißen Tagen und in Tropennächten, zum Beispiel für ältere Angehörige |
| Gießen | Temperatur, Globalstrahlung | Nach einem heißen, sonnigen Tag mehr gießen |
| Auto, Fahrrad | Temperatur, Taupunkt | Morgens vor gefrorener Scheibe oder Glätte warnen |

## Frostwarnung für Pflanzen

In klaren Nächten bildet sich Frost auf Blättern schon über 0 °C; ein Taupunkt unter 0 °C
bedeutet Reif.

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

## Lüften nach absoluter Feuchte

Die relative Luftfeuchte täuscht bei unterschiedlichen Temperaturen: Kalte, feucht wirkende
Luft enthält oft weniger Wasser als warme Raumluft. Vergleiche die absolute Feuchte mit einem
Innensensor, der sie liefert (oder einem Template-Sensor).

```yaml
alias: "Lüften: Außenluft ist trockener"
triggers:
  - trigger: template
    value_template: >
      {{ states('sensor.home_absolute_luftfeuchtigkeit') | float(99)
         < states('sensor.wohnzimmer_absolute_luftfeuchtigkeit') | float(0) - 1 }}
    for:
      minutes: 15
actions:
  - action: notify.mobile_app_mein_handy
    data:
      message: "Gute Zeit zum Lüften: Die Außenluft ist trockener."
```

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
