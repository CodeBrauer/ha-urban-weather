# Supported networks

The integration reads urban climate networks of cities. A network is a set of stations
across a city that measure temperature and more, published without a login. When you add a location, the integration uses the network with a station nearby.
[openSenseMap](opensensemap.md) is not tied to a city: its crowd-sourced boxes are used
only when you choose them.
Where the stations of all networks are: [Station map](map.md).

| Network | Stations | Values | Siting data | Platform | Endpoint |
|---|---|---|---|---|---|
| [Smart City Mannheim](mannheim.md) | 400+ | All values; wind on some masts | Surroundings, roof and high point | Own API | `api.smartmannheim.de` |
| [Klimamessnetz Dortmund](dortmund.md) | 76 | Temperature and humidity; about a third also air pressure, global irradiance and wind | None | Opendatasoft | `open-data.dortmund.de` |
| [Smart Climate Luftklima Basel](basel.md) | about 70 | Temperature | None | Opendatasoft | `data.bs.ch` |
| [Stadtklimamessnetz Zürich](zurich.md) | 100+ | Temperature and humidity | None | GeoJSON file | `stadtklima-zuerich.ch` |
| [Sensor City Karlsruhe](karlsruhe.md) (unofficial) | 90+ | Temperature and humidity | None per station; height for all: mostly 4.5 m | ArcGIS FeatureServer (GeoJSON) | `geoportal.karlsruhe.de` |
| [KLIPS Dresden](dresden.md) | about 120 | Temperature and humidity (hourly) | None per station; height for all: mostly lamp posts above 3 m | WFS (GeoJSON) | `kommisdd.dresden.de` |
| [Stadt Temperatur Münster](muenster.md) | about 35 | Temperature and humidity | None | WFS (GeoJSON) | `geo.stadt-muenster.de` |
| [Stadtklima Stuttgart](stuttgart.md) (unofficial) | 6 | Temperature, humidity, dew point, air pressure; wind on 3 stations | None | ArcGIS FeatureServer (GeoJSON) | `services-eu1.arcgis.com` |
| [Estaciones meteorológicas de Madrid](madrid.md) | 23 | Temperature and humidity (hourly); 10 also wind, 8 global irradiance | None | Open data API (JSON) | `ciudadesabiertas.madrid.es` |
| [FMI City Weather Helsinki](helsinki.md) (unofficial) | 31 (13 sending) | Temperature | None per station; height for all: 3 m | FMI timeseries service | `opendata.fmi.fi` |
| [openSenseMap](opensensemap.md) (crowd-sourced) | Varies, worldwide | Temperature, humidity, air pressure (what each box measures) | None | openSenseMap API | `api.opensensemap.org` |

Each network has its own [API limits](../user/api-limits.md) and request budget. Data
sources and licences: [Data sources](../data-sources.md).

## Open and unofficial networks

Open networks publish their values through a documented interface under a licence that
allows reuse. Unofficial networks lack one of the two: they are read through the interface
behind the operator's own page, or the operator states no licence. When you add a location
in an unofficial network, the station step says so. An unofficial network can stop working
when its source changes and is removed when its operator asks; unlike other removals, this
can happen in a minor release.

## What a network page covers

| Section | Content |
|---|---|
| Overview | Operator, platform, endpoint, licence and attribution |
| Coverage | Where the stations are and what they measure |
| Data | How often new values arrive, how stations are formed, units |
| Limits | Request limits and budget |
| Quirks | Unusual data the integration handles |

## Request a network

Cities and networks that are planned or researched are tracked as
[issues titled "Network: ..."](https://github.com/CodeBrauer/ha-urban-weather/issues?q=is%3Aissue%20%22Network%3A%22%20in%3Atitle).
A network can be supported when it has live values (updated at least hourly), stations across
the city and access without a login, and its operator does not forbid automated access or
reuse. Per update, the integration loads at most what the operator's own page loads for one
refresh, and no more often. To propose one, use the
[network proposal form](https://github.com/CodeBrauer/ha-urban-weather/issues/new?template=new_network.yml).
