# Entities

Every location provides sensors and a weather entity. Most networks measure every 10 minutes
and deliver with 10–20 minutes delay. Measurements older than 40 minutes are not used (longer
for networks that report less often or late, see the [network pages](../networks/index.md)).

## Sensors

A sensor is only created if one of the selected stations measures its value.

| Sensor | Unit | Created when | Value |
|---|---|---|---|
| Temperature | °C | always | Median of the stations |
| Temperature (minimum) | °C | stations measure it | Median of the stations' minimum in the last 10-minute interval. Disabled by default. |
| Temperature (maximum) | °C | stations measure it | Median of the stations' maximum in the last 10-minute interval. Disabled by default. |
| Humidity | % | stations measure humidity | Calculated from the dew point and the temperature |
| Dew point | °C | stations measure humidity | Median dew point of the stations, plus the dew point correction |
| Absolute humidity | g/m³ | stations measure humidity | Calculated from temperature and humidity |
| Apparent temperature | °C | humidity and a wind station | Temperature as felt, including humidity and wind |
| Atmospheric pressure | hPa | stations measure it | Median of the stations |
| Global irradiance | W/m² | stations measure it | Maximum of the stations, because street-level sensors are often shaded |
| Precipitation intensity | mm/h | stations measure it (Basel, Dortmund, Innsbruck, Madrid, Stuttgart, Wien) | Median of the stations reporting it |
| Illuminance | lx | openSenseMap boxes measure it | Maximum of the boxes reporting it |
| PM1, PM2.5, PM10 | µg/m³ | openSenseMap boxes measure the respective particle size | Median of the boxes reporting that size |
| Wind speed | km/h | wind station | Mean wind speed (the API delivers m/s) |
| Wind gust | km/h | wind station measures a gust | 3-second gust, else 1-second gust |
| Wind direction | ° | wind station measures it | Mean wind direction |
| Wind gust direction | ° | wind station measures it | Direction of the gust. Disabled by default. |
| Stations used | | always | Diagnostic: stations that delivered current data, without outliers |
| Temperature spread | K | always | Diagnostic: difference between the warmest and the coldest station used |
| Last measurement | | always | Diagnostic: time of the newest temperature used |
| Temperature *station* | °C | per selected station | Diagnostic: latest valid temperature of this station, also when it was left out as an outlier |

A station left out as a temperature outlier is left out of the temperature, its minimum and
maximum, and the humidity, dew point and apparent temperature. Its other values still count:
air pressure, irradiance, precipitation, illuminance and particulate matter. Wind is not
affected.

How stations are combined: [Aggregation](../developer/aggregation.md).

### Attributes of the temperature sensor

| Attribute | Content |
|---|---|
| `stations` | Per station code (box id for added openSenseMap boxes): `temperature`, `humidity` (only if stations measure it), `distance_km` and `timestamp` of the reading used |
| `station_checks` | [Checks for each selected station](stations.md#how-a-reading-is-checked) with name, readings, deviation and any exclusion reason. Only available in the current state, without history. |
| `dropped_outliers` | Codes of stations whose temperature and humidity were left out as outliers |
| `humidity_uncorrected` | Humidity without the dew point correction (only if stations measure humidity) |

### Station sensors

Every selected temperature station has its own diagnostic sensor. Its history shows which
station causes a large temperature spread, for example one in the sun.

| Attribute | Content |
|---|---|
| `used` | `true` if the station's temperature went into the combined temperature, `false` if it was left out as an outlier or the station has no current reading |
| `distance_km` | Distance from the location |
| `timestamp` | Time of the station's reading |
| `humidity` | Humidity of the station (only if it measures humidity) |
| `sensor_height_m` | Height of the temperature sensor in metres (only if the network publishes it: Dortmund, Mannheim) |

Turn on *Show station sensors on the map* under *Configure* to add `latitude` and
`longitude` to the station sensors. This can also put private boxes on the Home Assistant
map. Coordinates are off by default. In this [map card](https://www.home-assistant.io/dashboards/map/),
replace the example ID with your station sensor's ID to show its temperature on the marker.

```yaml
type: map
entities:
  - entity: sensor.home_temperature_station
    label_mode: state
```

## Weather entity

The weather entity shows current temperature, apparent temperature, dew point, humidity,
air pressure and wind where available. It has no forecast.

If the precipitation intensity is above 0 mm/h and the temperature is above 0 °C, the
condition is rainy, including at night. Otherwise the condition is estimated from global
irradiance.

| Condition | Measured irradiance compared to a clear sky |
|---|---|
| Sunny | at least 55 % |
| Partly cloudy | at least 25 % |
| Cloudy | less than 25 % |
| Unknown | at night, with the sun lower than 10° or with fewer than 3 stations measuring irradiance |

![Weather entity details](../screenshots/09-weather.png){ width="480" }

![Values on a dashboard](../screenshots/07-dashboard.png)

## Action: get stations

`urban_weather.get_stations` returns the selected temperature stations of a location, nearest
first, for scripts, templates and dashboard cards. The values come from the last update; the
action sends no request to the network. Try it under *Settings → Tools → Actions*, where you
choose the location by name.

```yaml
action: urban_weather.get_stations
data:
  config_entry_id: 01JEXAMPLE0000000000000000
response_variable: result
```

```yaml
stations:
  - network: mannheim
    code: 2507LH096
    name: Seckenheim
    distance_km: 0.44
    local_climate_zone: 6
    used: true
    reason: null
    timestamp: "2026-12-24T09:50:00+00:00"
    temperature: 4.2
    humidity: 81.0
```

| Field | Content |
|---|---|
| `network` | Network of the station, `opensensemap` for added boxes |
| `code`, `name` | Station code (box id for openSenseMap) and name; without a name the code. The code identifies a station: in Mannheim the name is the district, which stations can share. |
| `distance_km` | Distance from the location in kilometres |
| `local_climate_zone` | Local Climate Zone from 1 to 17 (Mannheim only) |
| `used` | `true` if the temperature is part of the combined temperature |
| `reason` | Why the station is not used, see [How a reading is checked](stations.md#how-a-reading-is-checked) |
| `timestamp` | Time of the station's last reading |
| `temperature` | Temperature in °C |
| `humidity` | Relative humidity in % |

Every field is always there, a missing value is `null`. Units do not follow the unit system
of Home Assistant. Outliers keep their values; any other unused station has no temperature
and humidity. A station missing from the network's station list has the sensor ID as code and
name.

The action fails if the location is not loaded or its entities are unavailable.

This template finds the warmest station in the response:

```jinja
{{ (result.stations | rejectattr('temperature', 'none') | max(attribute='temperature')).name }}
```

## When values are missing

The integration skips measurements dated more than two minutes in the future. If the
station supplies an older reading that is still recent enough, the integration can use it.

If the API is unreachable or rate limited, the entities keep their last values until the
newest measurement used is 60 minutes old, then become unavailable. The time is longer if
three update intervals or 1.5 times the maximum age of the network (hourly networks) are
longer. See [Repairs and troubleshooting](troubleshooting.md).
