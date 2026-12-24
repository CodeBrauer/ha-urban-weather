# Use cases

Measured values from your own part of town make automations work where a regional forecast
is too coarse. The examples use a location named *Home*; adjust the entity ids and the
notification service to your installation.

| Use case | Entities | Idea |
|---|---|---|
| Heating, heat pump | Temperature | Outdoor sensor for the heating curve, without a sensor of your own on the north wall |
| Frost warning for plants | Temperature, dew point | Bring the pots in when frost or hoarfrost is coming |
| Ventilating, mould | Absolute humidity | Open the windows only when the outdoor air is drier than the indoor air |
| Cooling at night | Temperature | Open the windows instead of running the air conditioning when outside is cooler |
| Awning, blinds | Global irradiance, wind gust | Shade in the sun, retract the awning in gusts |
| Heat protection | Apparent temperature, temperature | Warn on hot days and tropical nights, for example for older relatives |
| Watering | Temperature, global irradiance | Water more after a hot, sunny day |
| Car, bike | Temperature, dew point | Warn of frost on the windscreen or slippery roads in the morning |

## Frost warning for plants

Frost forms on leaves already above 0 °C on clear nights; a dew point below 0 °C means
hoarfrost.

[![Import the blueprint](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2FCodeBrauer%2Fha-urban-weather%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Furban_weather%2Ffrost_warning.yaml)

The blueprint works with any outdoor temperature sensor. Choose the sensor, the limit (2 °C by
default) and what to do, for example send a notification. It warns once, and again only after
the temperature has been at least 1 °C above the limit in between. If Home Assistant restarts
during a frost, it warns once more.

To include the dew point and warn only from the afternoon on, use this automation instead:

```yaml
alias: "Frost warning for plants"
triggers:
  - trigger: numeric_state
    entity_id: sensor.home_temperature
    below: 2
  - trigger: numeric_state
    entity_id: sensor.home_dew_point
    below: 0
conditions:
  - condition: time
    after: "16:00:00"
actions:
  - action: notify.mobile_app_my_phone
    data:
      message: "Frost tonight: bring the plants in ({{ states('sensor.home_temperature') }} °C)."
mode: single
```

## Ventilate by absolute humidity

Relative humidity is misleading across temperatures: cold, damp-looking air often holds less
water than warm indoor air. Compare the absolute humidity with an indoor sensor that provides
it (or a template sensor).

```yaml
alias: "Ventilate: outdoor air is drier"
triggers:
  - trigger: template
    value_template: >
      {{ states('sensor.home_absolute_humidity') | float(99)
         < states('sensor.living_room_absolute_humidity') | float(0) - 1 }}
    for:
      minutes: 15
actions:
  - action: notify.mobile_app_my_phone
    data:
      message: "Good time to ventilate: the outdoor air is drier."
```

## Retract the awning in gusts

```yaml
alias: "Awning: retract in gusts"
triggers:
  - trigger: numeric_state
    entity_id: sensor.home_wind_gust
    above: 40
actions:
  - action: cover.close_cover
    target:
      entity_id: cover.awning
```

Wind and gusts need a wind station in the location, see
[Change stations and settings](setup.md#change-stations-and-settings).

## Tropical night warning

City centres cool down less at night than the outskirts. A night that stays above 20 °C is a
tropical night.

```yaml
alias: "Tropical night ahead"
triggers:
  - trigger: time
    at: "22:00:00"
conditions:
  - condition: numeric_state
    entity_id: sensor.home_temperature
    above: 24
actions:
  - action: notify.mobile_app_my_phone
    data:
      message: "Warm night ahead: close the windows on the sunny side in the morning."
```
