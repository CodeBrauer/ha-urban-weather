---
hide:
  - navigation
  - toc
---
<!-- source: d9a631716e699c956f5760d025fa9603c5a0ba83 -->
# Unterstützte Messnetze

Ein Messnetz ist eine Reihe von Stationen in einer Stadt, ohne Login veröffentlicht. Ein
Standort nutzt das Messnetz mit einer Station in der Nähe. [openSenseMap](opensensemap.md) ist
an keine Stadt gebunden; seine Boxen aus dem Crowdsourcing werden nur genutzt, wenn du sie
auswählst. Alle Stationen auf einer Karte: [Stationskarte](map.md).

| Messnetz | Stationen | Werte | Standortdaten | Plattform | Endpunkt |
|---|---|---|---|---|---|
| [Smart City Mannheim](mannheim.md) | über 400 | Temperatur, Luftfeuchte, Luftdruck und Globalstrahlung; Wind an einigen Masten | Umgebung, Dach und Hochpunkt | Eigene API | `api.smartmannheim.de` |
| [Klimamessnetz Dortmund](dortmund.md) | 76 | Temperatur und Luftfeuchte; manche Stationen messen auch Luftdruck, Globalstrahlung, Wind oder Niederschlag | Installationshöhe der Sensoren | Opendatasoft | `open-data.dortmund.de` |
| [Smart Climate Luftklima Basel](basel.md) | etwa 70 | Temperatur und Niederschlag | Keine | Opendatasoft | `data.bs.ch` |
| [Smart Urban Heat Map Bern](bern.md) | etwa 40 | Temperatur und Luftfeuchte | Keine | GeoJSON-Datei | `smart-urban-heat-map.ch` |
| [Klimamessnetz Bonn](bonn.md) | 45 | Temperatur, Luftfeuchte und teilweise Luftdruck | Keine | CSV | `storage.udp.bonn.de` |
| [GeoSphere Austria Wien](vienna.md) | 7 | Temperatur, Luftfeuchte, Wind, Luftdruck und Niederschlag | Keine | GeoJSON | `dataset.api.hub.geosphere.at` |
| [Stadtklimamessnetz Zürich](zurich.md) | 100+ | Temperatur und Luftfeuchte | Keine | GeoJSON-Datei | `stadtklima-zuerich.ch` |
| [Sensor City Karlsruhe](karlsruhe.md) (inoffiziell) | Etwa 100 | Temperatur, Luftfeuchte, Luftdruck, Globalstrahlung, Wind | Keine pro Station; Temperatur meist in 4,5 m Höhe, Wind in 5 m Höhe | ArcGIS FeatureServer (GeoJSON) | `geoportal.karlsruhe.de` |
| [KLIPS Dresden](dresden.md) | etwa 120 | Temperatur und Luftfeuchte (stündlich) | Keine pro Station; Höhe für alle: meist Laternenmasten über 3 m | WFS (GeoJSON) | `kommisdd.dresden.de` |
| [Stadt Temperatur Münster](muenster.md) | etwa 35 | Temperatur und Luftfeuchte | Keine | WFS (GeoJSON) | `geo.stadt-muenster.de` |
| [Stadtklima Stuttgart](stuttgart.md) (inoffiziell) | 6 | Temperatur, Luftfeuchte, Taupunkt, Luftdruck; Wind an 3 Stationen | Keine | ArcGIS FeatureServer (GeoJSON) | `services-eu1.arcgis.com` |
| [Smart City Bürstadt und Lampertheim](buerstadt_lampertheim.md) (inoffiziell) | etwa 145 | Temperatur und Luftfeuchte; 44 auch Wind | Keine | Dashboard-Backend (NGSI-LD-JSON) | `dashboard-service.dashboard.smartes-buerstadt.de` |
| [Estaciones meteorológicas de Madrid](madrid.md) | 23 | Temperatur und Luftfeuchte (stündlich); 10 auch Wind, 8 Globalstrahlung | Keine | Open-Data-API (JSON) | `ciudadesabiertas.madrid.es` |
| [FMI City Weather Helsinki](helsinki.md) (inoffiziell) | 31 (13 senden) | Temperatur | Keine pro Station; Höhe für alle: 3 m | FMI-Timeseries-Dienst | `opendata.fmi.fi` |
| [openSenseMap](opensensemap.md) (Crowdsourcing) | Unterschiedlich, weltweit | Temperatur, Luftfeuchte, Luftdruck, Beleuchtungsstärke und PM1, PM2,5 und PM10, je nach Box | Keine | openSenseMap-API | `api.opensensemap.org` |

Lizenzen: [Datenquellen](../data-sources.md).

## Offene und inoffizielle Messnetze

Offene Messnetze veröffentlichen über eine dokumentierte Schnittstelle mit einer Lizenz, die
die Weiterverwendung erlaubt. Inoffiziellen Messnetzen fehlt eins davon; die Einrichtung sagt
das. Sie können ausfallen, wenn sich ihre Quelle ändert, und werden entfernt, wenn ihr
Betreiber darum bittet, auch in einem Minor-Release.

## Ein Messnetz vorschlagen

Geplante und untersuchte Städte und Messnetze stehen als
[Issues mit dem Titel „Network: ..."](https://github.com/CodeBrauer/ha-urban-weather/issues?q=is%3Aissue%20%22Network%3A%22%20in%3Atitle).
Ein Messnetz braucht Livewerte (mindestens stündlich), Stationen in der ganzen Stadt, Zugriff
ohne Login und einen Betreiber, der automatisierten Zugriff oder Weiterverwendung nicht
verbietet. Vorschläge über das
[Formular für Messnetz-Vorschläge](https://github.com/CodeBrauer/ha-urban-weather/issues/new?template=new_network.yml).
