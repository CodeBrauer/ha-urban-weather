# Use cases

Measured values from your own part of town make automations work where a regional forecast
is too coarse. The examples use a location named *Home*; adjust the entity ids and the
notification service to your installation.

| Use case | Entities | Idea |
|---|---|---|
| Heating, heat pump | Temperature | Outdoor temperature for thermostats and the heating curve |
| Frost warning for plants | Temperature, dew point | Bring the pots in when frost or hoarfrost is coming |
| Ventilating, mould | Temperature, humidity | Open the windows only when the outdoor air is drier than the indoor air |
| Cooling at night | Temperature | Open the windows instead of running the air conditioning when outside is cooler |
| Awning, blinds | Global irradiance, wind gust | Shade in the sun, retract the awning in gusts |
| Heat protection | Apparent temperature, temperature | Warn on hot days and tropical nights, for example for older relatives |
| Watering | Temperature, global irradiance | Water more after a hot, sunny day |
| Car, bike | Temperature, dew point | Warn of frost on the windscreen or slippery roads in the morning |

## Heating and thermostats

Thermostat integrations with an outdoor sensor input can use the location's temperature
sensor instead of one on your house wall:

- [Versatile Thermostat](https://www.versatile-thermostat.org/en/docs/base-attributes/#choosing-basic-attributes):
  select it as *Outdoor temperature sensor entity id*. Its
  [TPI algorithm](https://www.versatile-thermostat.org/en/docs/algorithms/#the-tpi-algorithm)
  heats more the colder it is outside.
- [Better Thermostat](https://better-thermostat.org/deep-explanations/summer-mode/): select it
  as *Outdoor temperature sensor*. The heating stays off once the outdoor temperature,
  averaged over about a day, reaches the threshold you set.

When the location has [no recent value](entities.md#when-values-are-missing), the sensor
becomes unavailable. Better Thermostat goes on with what it last knew, and heats if it knows
nothing. Versatile Thermostat keeps the last value too, but by default an `over_switch` or
`over_valve` thermostat heating at 50 % or more goes into safety mode after 60 minutes
without a new one. You can
[leave the outdoor sensor out of that check](https://www.versatile-thermostat.org/en/docs/feature-advanced/#global-advanced-configuration).

A heat pump or boiler with a weather-compensated heating curve can use the value too, if it
accepts an external outdoor temperature, for example through its integration, ESPHome or
Modbus. Send it from a template sensor that falls back to a weather entity of another
integration, so there is a number as long as either source works:

```yaml
template:
  - sensor:
      - name: "Heating outdoor temperature"
        unique_id: heating_outdoor_temperature
        device_class: temperature
        unit_of_measurement: "°C"
        state: >
          {{ states('sensor.home_temperature')
             if has_value('sensor.home_temperature')
             else state_attr('weather.forecast_home', 'temperature') }}
        availability: >
          {{ has_value('sensor.home_temperature')
             or state_attr('weather.forecast_home', 'temperature') is not none }}
```

!!! warning "Not a replacement for a safety sensor"
    The value describes your part of town, not your house. If your heating system needs its
    own outdoor sensor for safe operation, such as frost protection, keep it connected.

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

## Ventilate when the outdoor air is drier

Relative humidity is misleading across temperatures: cold, damp-looking air often holds less
water than warm indoor air. The dew point shows how much water the air really holds.

[![Import the blueprint](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2FCodeBrauer%2Fha-urban-weather%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Furban_weather%2Fventilation_advice.yaml)

The blueprint works with any temperature and humidity sensors, one pair for the room and one
for outside, and calculates the dew points itself. It tells you once when the indoor humidity
is above the limit (60 % by default) and the outdoor dew point is at least 2 °C lower. As an
option, it does so only when it is also cooler outside. It tells you again only after the
indoor humidity has been at least 5 % below the limit, or the outdoor air was no longer drier
(or, with the option, no longer cooler). If Home Assistant restarts in the meantime, it may
tell you once more.

## Cool with outdoor air

On a hot day the rooms stay warm long after it has cooled down outside.

[![Import the blueprint](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2FCodeBrauer%2Fha-urban-weather%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Furban_weather%2Fcooling_advice.yaml)

The blueprint works with any indoor and outdoor temperature sensor. It tells you once when the
room is above the limit (24 °C by default) and it is at least 1 °C cooler outside, and again
only after it has been at least as warm outside as inside in between. If Home Assistant
restarts while it is cooler outside, it may tell you once more.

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
