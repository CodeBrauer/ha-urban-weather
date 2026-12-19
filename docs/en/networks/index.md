---
hide:
  - navigation
  - toc
---
# Supported networks

A network is a set of stations across a city, published without a login. A location uses
the network with a station nearby. [openSenseMap](opensensemap.md) is not tied to a city;
its crowd-sourced boxes are used only when you choose them. All stations on one map:
[Station map](map.md).

| Network | Stations | Values | Siting data | Platform | Endpoint |
|---|---|---|---|---|---|
| [Smart City Mannheim](mannheim.md) | 400+ | Temperature, humidity, air pressure and global irradiance; wind on some masts | Surroundings, roof and high point | Own API | `api.smartmannheim.de` |
| [Klimamessnetz Dortmund](dortmund.md) | 76 | Temperature and humidity; some stations also measure air pressure, global irradiance, wind or precipitation | Sensor installation height | Opendatasoft | `open-data.dortmund.de` |
| [Smart Climate Luftklima Basel](basel.md) | about 70 | Temperature and precipitation | None | Opendatasoft | `data.bs.ch` |
| [Smart Urban Heat Map Bern](bern.md) | about 40 | Temperature and humidity | None | GeoJSON file | `smart-urban-heat-map.ch` |
| [Klimamessnetz Bonn](bonn.md) | 45 | Temperature, humidity and pressure at equipped stations | None | CSV | `storage.udp.bonn.de` |
| [GeoSphere Austria Wien](vienna.md) | 7 | Temperature, humidity, wind, pressure and precipitation | None | GeoJSON | `dataset.api.hub.geosphere.at` |
| [Stadtklimamessnetz Zürich](zurich.md) | 100+ | Temperature and humidity | None | GeoJSON file | `stadtklima-zuerich.ch` |
| [Sensor City Karlsruhe](karlsruhe.md) (unofficial) | About 100 | Temperature, humidity, pressure, irradiance, wind | None per station; temperature typically at 4.5 m, wind at 5 m | ArcGIS FeatureServer (GeoJSON) | `geoportal.karlsruhe.de` |
| [KLIPS Dresden](dresden.md) | about 120 | Temperature and humidity (hourly) | None per station; height for all: mostly lamp posts above 3 m | WFS (GeoJSON) | `kommisdd.dresden.de` |
| [Stadt Temperatur Münster](muenster.md) | about 35 | Temperature and humidity | None | WFS (GeoJSON) | `geo.stadt-muenster.de` |
| [Stadtklima Stuttgart](stuttgart.md) (unofficial) | 6 | Temperature, humidity, dew point, air pressure; wind on 3 stations | None | ArcGIS FeatureServer (GeoJSON) | `services-eu1.arcgis.com` |
| [Smart City Bürstadt und Lampertheim](buerstadt_lampertheim.md) (unofficial) | about 145 | Temperature and humidity; 44 also wind | None | Dashboard backend (NGSI-LD JSON) | `dashboard-service.dashboard.smartes-buerstadt.de` |
| [Estaciones meteorológicas de Madrid](madrid.md) | 23 | Temperature and humidity (hourly); 10 also wind, 8 global irradiance | None | Open data API (JSON) | `ciudadesabiertas.madrid.es` |
| [FMI City Weather Helsinki](helsinki.md) (unofficial) | 31 (13 sending) | Temperature | None per station; height for all: 3 m | FMI timeseries service | `opendata.fmi.fi` |
| [openSenseMap](opensensemap.md) (crowd-sourced) | Varies, worldwide | Temperature, humidity, air pressure, illuminance and PM1, PM2.5 and PM10, depending on the box | None | openSenseMap API | `api.opensensemap.org` |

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
