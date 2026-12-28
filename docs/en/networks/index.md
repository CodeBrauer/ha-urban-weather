---
hide:
  - toc
---
# Supported networks

A network is a set of stations across a city, published without a login. A location uses
the network with a station nearby. [openSenseMap](opensensemap.md) and
[Netatmo Weathermap](netatmo.md) are not tied to a city; their crowd-sourced stations are used
only when you choose them. Netatmo needs your own account. All city stations on
one map: [Station map](map.md).

## Worldwide networks

Crowd-sourced stations, not tied to a city.

| Network | Stations | Values | Siting data | Platform |
|---|---|---|---|---|
| [openSenseMap](opensensemap.md) (crowd-sourced) | Varies, worldwide | Temperature, humidity, air pressure, illuminance and PM1, PM2.5 and PM10, depending on the box | None | <span class="platform platform-own">Own API</span> |
| [Netatmo Weathermap](netatmo.md) (crowd-sourced, needs your own account) | Varies, worldwide | Temperature and humidity | None | <span class="platform platform-own">Own API</span> |

## City networks

Station counts as of 22 December 2026, as on the [station map](map.md); they vary from day to
day.

| Network | Stations | Values | Siting data | Platform |
|---|---|---|---|---|
| [Smart City Mannheim](mannheim.md) | 425 | Temperature, humidity, air pressure and global irradiance; wind on some masts | Surroundings, roof and high point | <span class="platform platform-own">Own API</span> |
| [Klimamessnetz Dortmund](dortmund.md) | 76 | Temperature and humidity; some stations also measure air pressure, global irradiance, wind or precipitation | Sensor installation height | <span class="platform platform-opendatasoft">Opendatasoft</span> |
| [Smart Climate Luftklima Basel](basel.md) | 68 | Temperature and precipitation | None | <span class="platform platform-opendatasoft">Opendatasoft</span> |
| [Luftwerte St. Gallen](st_gallen.md) | 14 | Temperature (hourly) | None | <span class="platform platform-opendatasoft">Opendatasoft</span> |
| [Smart Urban Heat Map Bern](bern.md) | 38 | Temperature and humidity | None | <span class="platform platform-geojson">GeoJSON</span> |
| [Klimamessnetz Bonn](bonn.md) | 46 | Temperature, humidity and pressure at equipped stations | None | <span class="platform platform-csv">CSV</span> |
| [GeoSphere Austria Wien](vienna.md) | 7 | Temperature, humidity, wind, pressure and precipitation | None | <span class="platform platform-geojson">GeoJSON</span> |
| [GeoSphere Austria Innsbruck](innsbruck.md) | 6 | Temperature and humidity; 4 also wind, 2 pressure and precipitation | None | <span class="platform platform-geojson">GeoJSON</span> |
| [Stadtklimamessnetz Zürich](zurich.md) | 108 | Temperature and humidity | None | <span class="platform platform-geojson">GeoJSON</span> |
| [Sensor City Karlsruhe](karlsruhe.md) (unofficial) | 105 | Temperature, humidity, pressure, irradiance, wind | None per station; temperature typically at 4.5 m, wind at 5 m | <span class="platform platform-arcgis">ArcGIS</span> |
| [KLIPS Dresden](dresden.md) | 149 | Temperature and humidity (hourly) | None per station; height for all: mostly lamp posts above 3 m | <span class="platform platform-wfs">WFS</span> |
| [Stadt Temperatur Münster](muenster.md) | 35 | Temperature and humidity | None | <span class="platform platform-wfs">WFS</span> |
| [Stadtklima Stuttgart](stuttgart.md) (unofficial) | 5 | Temperature, humidity, dew point, air pressure; wind and precipitation on 3 stations each | None | <span class="platform platform-arcgis">ArcGIS</span> |
| [Smart City Bürstadt und Lampertheim](buerstadt_lampertheim.md) (unofficial) | 143 | Temperature and humidity; 44 also wind | None | <span class="platform platform-ngsi-ld">NGSI-LD</span> |
| [Estaciones meteorológicas de Madrid](madrid.md) | 24 | Temperature and humidity (hourly); 10 also wind, 10 precipitation, 8 global irradiance | None | <span class="platform platform-own">Own API</span> |
| [FMI City Weather Helsinki](helsinki.md) (unofficial) | 12 | Temperature | None per station; height for all: 3 m | <span class="platform platform-smartmet">SmartMet</span> |
| [FMI City Weather Tampere](tampere.md) (unofficial) | 16 | Temperature | None | <span class="platform platform-smartmet">SmartMet</span> |

Licences: [Data sources](../data-sources.md).

## Open and unofficial networks

Open networks publish through a documented interface under a licence that allows reuse.
Unofficial networks lack one of the two; the setup says so. They can stop working when their
source changes and are removed when their operator asks, also in a minor release.

## Request a network

Cities and networks that are planned or researched are tracked as
[issues titled "Network: ..."](https://github.com/CodeBrauer/ha-urban-weather/issues?q=is%3Aissue%20%22Network%3A%22%20in%3Atitle).
A network needs live values (at least hourly), stations across the city, access without a
login, and an operator who does not forbid automated access or reuse. Propose one with the
[network proposal form](https://github.com/CodeBrauer/ha-urban-weather/issues/new?template=new_network.yml).
