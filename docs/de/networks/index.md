<!-- source: 6cf4c011ae6fda2f4ce2d057c24daa881b0ec917 -->
# Unterstützte Messnetze

Die Integration liest Stadtklima-Messnetze von Städten. Ein Messnetz ist eine Reihe von
Stationen in einer Stadt, die Temperatur und mehr messen, ohne Login veröffentlicht. Beim Hinzufügen eines Standorts nutzt die Integration das Messnetz mit einer
Station in der Nähe.
[openSenseMap](opensensemap.md) ist an keine Stadt gebunden: Seine Boxen aus dem Crowdsourcing
werden nur genutzt, wenn du sie auswählst.
Wo die Stationen aller Messnetze liegen: [Stationskarte](map.md).

| Messnetz | Stationen | Werte | Standortdaten | Plattform | Endpunkt |
|---|---|---|---|---|---|
| [Smart City Mannheim](mannheim.md) | über 400 | Alle Werte; Wind an einigen Masten | Umgebung, Dach und Hochpunkt | Eigene API | `api.smartmannheim.de` |
| [Klimamessnetz Dortmund](dortmund.md) | 76 | Temperatur und Luftfeuchte; etwa ein Drittel auch Luftdruck, Globalstrahlung und Wind | Keine | Opendatasoft | `open-data.dortmund.de` |
| [Smart Climate Luftklima Basel](basel.md) | etwa 70 | Temperatur | Keine | Opendatasoft | `data.bs.ch` |
| [Stadtklimamessnetz Zürich](zurich.md) | 100+ | Temperatur und Luftfeuchte | Keine | GeoJSON-Datei | `stadtklima-zuerich.ch` |
| [Sensor City Karlsruhe](karlsruhe.md) (inoffiziell) | 90+ | Temperatur und Luftfeuchte | Keine pro Station; Höhe für alle: meist 4,5 m | ArcGIS FeatureServer (GeoJSON) | `geoportal.karlsruhe.de` |
| [KLIPS Dresden](dresden.md) | etwa 120 | Temperatur und Luftfeuchte (stündlich) | Keine pro Station; Höhe für alle: meist Laternenmasten über 3 m | WFS (GeoJSON) | `kommisdd.dresden.de` |
| [Stadt Temperatur Münster](muenster.md) | etwa 35 | Temperatur und Luftfeuchte | Keine | WFS (GeoJSON) | `geo.stadt-muenster.de` |
| [Stadtklima Stuttgart](stuttgart.md) (inoffiziell) | 6 | Temperatur, Luftfeuchte, Taupunkt, Luftdruck; Wind an 3 Stationen | Keine | ArcGIS FeatureServer (GeoJSON) | `services-eu1.arcgis.com` |
| [Estaciones meteorológicas de Madrid](madrid.md) | 23 | Temperatur und Luftfeuchte (stündlich); 10 auch Wind, 8 Globalstrahlung | Keine | Open-Data-API (JSON) | `ciudadesabiertas.madrid.es` |
| [FMI City Weather Helsinki](helsinki.md) (inoffiziell) | 31 (13 senden) | Temperatur | Keine pro Station; Höhe für alle: 3 m | FMI-Timeseries-Dienst | `opendata.fmi.fi` |
| [openSenseMap](opensensemap.md) (Crowdsourcing) | Unterschiedlich, weltweit | Temperatur, Luftfeuchte, Luftdruck (was die jeweilige Box misst) | Keine | openSenseMap-API | `api.opensensemap.org` |

Jedes Messnetz hat eigene [API-Limits](../user/api-limits.md) und ein eigenes Abfrage-Budget.
Datenquellen und Lizenzen: [Datenquellen](../data-sources.md).

## Offene und inoffizielle Messnetze

Offene Messnetze veröffentlichen ihre Werte über eine dokumentierte Schnittstelle mit einer
Lizenz, die die Weiterverwendung erlaubt. Inoffiziellen Messnetzen fehlt eins davon: Die
Integration liest sie über die Schnittstelle hinter der Seite des Betreibers, oder der
Betreiber gibt keine Lizenz an. Wenn du einen Standort in einem inoffiziellen Messnetz
hinzufügst, steht das im Schritt „Stationen". Ein inoffizielles Messnetz kann ausfallen,
wenn sich seine Quelle ändert, und wird entfernt, wenn sein Betreiber darum bittet; anders
als andere Entfernungen kann das in einem Minor-Release passieren.

## Was eine Messnetz-Seite enthält

| Abschnitt | Inhalt |
|---|---|
| Überblick | Betreiber, Plattform, Endpunkt, Lizenz und Quellenangabe |
| Abdeckung | Wo die Stationen stehen und was sie messen |
| Daten | Wie oft neue Werte kommen, wie Stationen gebildet werden, Einheiten |
| Limits | Abfrage-Limits und Budget |
| Besonderheiten | Ungewöhnliche Daten, mit denen die Integration umgeht |

## Ein Messnetz vorschlagen

Geplante und untersuchte Städte und Messnetze stehen als
[Issues mit dem Titel „Network: ..."](https://github.com/CodeBrauer/ha-urban-weather/issues?q=is%3Aissue%20%22Network%3A%22%20in%3Atitle).
Ein Messnetz lässt sich unterstützen, wenn es Livewerte (mindestens stündlich aktualisiert),
Stationen in der ganzen Stadt und Zugriff ohne Login bietet und sein Betreiber automatisierten
Zugriff oder Weiterverwendung nicht verbietet. Pro Aktualisierung lädt die Integration
höchstens so viel wie die Seite des Betreibers bei einem Neuladen, und nicht öfter. Für einen Vorschlag gibt es das
[Formular für Messnetz-Vorschläge](https://github.com/CodeBrauer/ha-urban-weather/issues/new?template=new_network.yml).
