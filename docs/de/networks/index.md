---
hide:
  - toc
---
<!-- source: ae3b6f36641331efb53b42d1cef47639b91b86e8 -->
# Unterstützte Messnetze

Ein Messnetz ist eine Reihe von Stationen in einer Stadt, ohne Login veröffentlicht. Ein
Standort nutzt das Messnetz mit einer Station in der Nähe. [openSenseMap](opensensemap.md) und
[Netatmo Weathermap](netatmo.md) sind an keine Stadt gebunden; ihre Stationen aus dem
Crowdsourcing werden nur genutzt, wenn du sie auswählst. Netatmo braucht dein eigenes Konto. Alle städtischen Stationen auf einer Karte: [Stationskarte](map.md).

## Weltweite Messnetze

Stationen aus dem Crowdsourcing, an keine Stadt gebunden.

| Messnetz | Stationen | Werte | Standortdaten | Plattform |
|---|---|---|---|---|
| [openSenseMap](opensensemap.md) (Crowdsourcing) | Unterschiedlich, weltweit | Temperatur, Luftfeuchte, Luftdruck, Beleuchtungsstärke und PM1, PM2,5 und PM10, je nach Box | Keine | <span class="platform platform-own">Eigene API</span> |
| [Netatmo Weathermap](netatmo.md) (Crowdsourcing, eigenes Konto nötig) | Unterschiedlich, weltweit | Temperatur und Luftfeuchte | Keine | <span class="platform platform-own">Eigene API</span> |

## Städtische Messnetze

Stationszahlen vom 22. Dezember 2026, wie auf der [Stationskarte](map.md); sie schwanken von
Tag zu Tag.

| Messnetz | Stationen | Werte | Standortdaten | Plattform |
|---|---|---|---|---|
| [Smart City Mannheim](mannheim.md) | 425 | Temperatur, Luftfeuchte, Luftdruck und Globalstrahlung; Wind an einigen Masten | Umgebung, Dach und Hochpunkt | <span class="platform platform-own">Eigene API</span> |
| [Klimamessnetz Dortmund](dortmund.md) | 76 | Temperatur und Luftfeuchte; manche Stationen messen auch Luftdruck, Globalstrahlung, Wind oder Niederschlag | Installationshöhe der Sensoren | <span class="platform platform-opendatasoft">Opendatasoft</span> |
| [Smart Climate Luftklima Basel](basel.md) | 68 | Temperatur und Niederschlag | Keine | <span class="platform platform-opendatasoft">Opendatasoft</span> |
| [Luftwerte St. Gallen](st_gallen.md) | 14 | Temperatur (stündlich) | Keine | <span class="platform platform-opendatasoft">Opendatasoft</span> |
| [Smart Urban Heat Map Bern](bern.md) | 38 | Temperatur und Luftfeuchte | Keine | <span class="platform platform-geojson">GeoJSON</span> |
| [Klimamessnetz Bonn](bonn.md) | 46 | Temperatur, Luftfeuchte und teilweise Luftdruck | Keine | <span class="platform platform-csv">CSV</span> |
| [GeoSphere Austria Wien](vienna.md) | 7 | Temperatur, Luftfeuchte, Wind, Luftdruck und Niederschlag | Keine | <span class="platform platform-geojson">GeoJSON</span> |
| [GeoSphere Austria Innsbruck](innsbruck.md) | 6 | Temperatur und Luftfeuchte; 4 auch Wind, 2 Luftdruck und Niederschlag | Keine | <span class="platform platform-geojson">GeoJSON</span> |
| [Stadtklimamessnetz Zürich](zurich.md) | 108 | Temperatur und Luftfeuchte | Keine | <span class="platform platform-geojson">GeoJSON</span> |
| [Sensor City Karlsruhe](karlsruhe.md) (inoffiziell) | 105 | Temperatur, Luftfeuchte, Luftdruck, Globalstrahlung, Wind | Keine pro Station; Temperatur meist in 4,5 m Höhe, Wind in 5 m Höhe | <span class="platform platform-arcgis">ArcGIS</span> |
| [KLIPS Dresden](dresden.md) | 149 | Temperatur und Luftfeuchte (stündlich) | Keine pro Station; Höhe für alle: meist Laternenmasten über 3 m | <span class="platform platform-wfs">WFS</span> |
| [Stadt Temperatur Münster](muenster.md) | 35 | Temperatur und Luftfeuchte | Keine | <span class="platform platform-wfs">WFS</span> |
| [Stadtklima Stuttgart](stuttgart.md) (inoffiziell) | 5 | Temperatur, Luftfeuchte, Taupunkt, Luftdruck; Wind und Niederschlag an je 3 Stationen | Keine | <span class="platform platform-arcgis">ArcGIS</span> |
| [Smart City Bürstadt und Lampertheim](buerstadt_lampertheim.md) (inoffiziell) | 143 | Temperatur und Luftfeuchte; 44 auch Wind | Keine | <span class="platform platform-ngsi-ld">NGSI-LD</span> |
| [Estaciones meteorológicas de Madrid](madrid.md) | 24 | Temperatur und Luftfeuchte (stündlich); 10 auch Wind, 10 Niederschlag, 8 Globalstrahlung | Keine | <span class="platform platform-own">Eigene API</span> |
| [FMI City Weather Helsinki](helsinki.md) (inoffiziell) | 12 | Temperatur | Keine pro Station; Höhe für alle: 3 m | <span class="platform platform-smartmet">SmartMet</span> |
| [FMI City Weather Tampere](tampere.md) (inoffiziell) | 16 | Temperatur | Keine | <span class="platform platform-smartmet">SmartMet</span> |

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
