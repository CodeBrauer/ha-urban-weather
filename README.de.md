<img src="custom_components/urban_weather/brand/icon@2x.png" alt="" width="64" align="right">

# Urban Weather (Stadtklima) für Home Assistant

[English](README.md) · **Deutsch** · [Dokumentation](https://codebrauer.github.io/ha-urban-weather/de/)

[![HACS Default](https://img.shields.io/badge/HACS-Default-41BDF5.svg)](https://hacs.xyz)
[![Codacy coverage](https://app.codacy.com/project/badge/Coverage/07138bad942d41b39ab46b6f3760580e)](https://app.codacy.com/gh/CodeBrauer/ha-urban-weather/coverage)
[![Codacy Badge](https://app.codacy.com/project/badge/Grade/07138bad942d41b39ab46b6f3760580e)](https://app.codacy.com/gh/CodeBrauer/ha-urban-weather/dashboard?utm_source=gh&utm_medium=referral&utm_content=&utm_campaign=Badge_grade)

Das Wetter an deinem Standort, gemessen von Stationen in deiner Nähe statt aus einem
Wettermodell: weltweit über die Crowd-Messnetze openSenseMap und Netatmo Weathermap, dazu aus
dichten lokalen Messnetzen in Deutschland, der Schweiz, Österreich, Finnland und Spanien.

[![In HACS öffnen](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=CodeBrauer&repository=ha-urban-weather&category=integration)

<p align="center"><img src="docs/screenshots/de/networks.svg" alt="Lokale Messnetze in fünf Ländern und weltweite Crowd-Messnetze" width="800"></p>

| Gebiet | Messnetze (Stationen) |
|---|---|
| 🌍&nbsp;Weltweit | [openSenseMap](https://codebrauer.github.io/ha-urban-weather/de/networks/opensensemap/) (Boxen von Privatpersonen, Schulen und Projekten; auch als Ergänzung zu einem lokalen Messnetz), [Netatmo Weathermap](https://codebrauer.github.io/ha-urban-weather/de/networks/netatmo/) (private Wetterstationen; braucht dein eigenes kostenloses Netatmo-Konto, nur private Nutzung). Beide sind Crowd-Messnetze und experimentell. |
| 🇩🇪&nbsp;Deutschland | [Bonn](https://codebrauer.github.io/ha-urban-weather/de/networks/bonn/) (45), [Bürstadt/Lampertheim](https://codebrauer.github.io/ha-urban-weather/de/networks/buerstadt_lampertheim/) (145)\*, [Dortmund](https://codebrauer.github.io/ha-urban-weather/de/networks/dortmund/) (76), [Dresden](https://codebrauer.github.io/ha-urban-weather/de/networks/dresden/) (150), [Karlsruhe](https://codebrauer.github.io/ha-urban-weather/de/networks/karlsruhe/) (100)\*, [Mannheim](https://codebrauer.github.io/ha-urban-weather/de/networks/mannheim/) (400+), [Münster](https://codebrauer.github.io/ha-urban-weather/de/networks/muenster/) (35), [Stuttgart](https://codebrauer.github.io/ha-urban-weather/de/networks/stuttgart/) (6)\* |
| 🇨🇭&nbsp;Schweiz | [Basel](https://codebrauer.github.io/ha-urban-weather/de/networks/basel/) (70), [Bern](https://codebrauer.github.io/ha-urban-weather/de/networks/bern/) (40), [St. Gallen](https://codebrauer.github.io/ha-urban-weather/de/networks/st_gallen/) (14), [Zürich](https://codebrauer.github.io/ha-urban-weather/de/networks/zurich/) (100+) |
| 🇦🇹&nbsp;Österreich | [Innsbruck](https://codebrauer.github.io/ha-urban-weather/de/networks/innsbruck/) (6), [Wien](https://codebrauer.github.io/ha-urban-weather/de/networks/vienna/) (7) |
| 🇫🇮&nbsp;Finnland | [Helsinki](https://codebrauer.github.io/ha-urban-weather/de/networks/helsinki/) (13)\*, [Tampere](https://codebrauer.github.io/ha-urban-weather/de/networks/tampere/) (16)\* |
| 🇪🇸&nbsp;Spanien | [Madrid](https://codebrauer.github.io/ha-urban-weather/de/networks/madrid/) (23) |

\* [Inoffiziell](https://codebrauer.github.io/ha-urban-weather/de/networks/#offene-und-inoffizielle-messnetze): keine dokumentierte Schnittstelle oder keine genannte Lizenz, kann also ausfallen.

Je nach Station bekommst du Temperatur, Luftfeuchte, Taupunkt, absolute Feuchte, gefühlte
Temperatur, Luftdruck, Globalstrahlung, Wind, Niederschlag, Beleuchtungsstärke und Feinstaub.

Die Integration wählt die Station, die deinen Ort am besten abbildet. Passt die nächste
nicht (zu weit weg, andere Umgebung, auf einem Dach montiert), kombiniert sie stattdessen
mehrere Stationen um dich herum.

> Inoffizielles Projekt, nicht verbunden mit den Betreibern der Messnetze oder den Städten.

<p align="center"><img src="docs/screenshots/de/04-map.jpg" alt="Interaktive Stationskarte" width="800"></p>

## Warum?

Die Idee entstand aus einem einfachen Wunsch: eine gute Außentemperatur in Home Assistant,
die vor Ort gemessen und nicht über die globale Anbindung eines Wetterdienstes aus
Wettermodellen geschätzt wird. Die üblichen Alternativen überzeugen dafür kaum:

- **Zigbee- und Tuya-Klimasensoren** taugen draußen meist wenig: keine aktive Belüftung,
  der Montagepunkt oder Untergrund heizt sich auf, die Sensoren sind teils ungenau, und
  die Batterien müssen oft gewechselt werden.
- **Eine eigene Wetterstation** ist vergleichsweise teuer und muss zusätzlich
  Smart-Home-fähig sein.
- **Wetterdienste** rechnen mit Rasterzellen von mehreren Kilometern, nicht mit deiner
  Straße. Innenstädte bleiben mehrere Grad wärmer als der Stadtrand, besonders in klaren,
  windstillen Nächten.

Gemessen von den Netzen, die diese Integration liest:

| Stadt | Wann | Warm | Kühl | Unterschied |
|---|---|---|---|---:|
| Mannheim | 27.06.2026, 4 Uhr | 30,3 °C, Innenstadt | 24,3 °C, Gartenstadt | 6,0 °C |
| Zürich | 13.08.2025, 22 Uhr | 28,4 °C, Turbinenplatz | 19,6 °C, Affoltern | 8,8 °C |
| Dresden | 13.08.2025, 23 Uhr | 24,1 °C, Postplatz | 15,5 °C, Forstcamp Bühlau | 8,6 °C |
| Mannheim | 03.02.2025, 7 Uhr | −0,3 °C, Innenstadt | −5,6 °C, Gartenstadt | 5,3 °C |

Immer mehr Städte betreiben eigene Stadtklima-Messnetze. Diese Integration macht sie in
Home Assistant nutzbar.

## Funktionen

- **Standort auf der Karte**, vorbelegt mit deinem Zuhause aus Home Assistant.
- **Stationsempfehlung** nach Entfernung, Umgebung (lokale Klimazonen) und Montagehöhe,
  mit einem Klick übernehmen oder selbst wählen.
- **Interaktive Stationskarte**: zoomen, Stationen anklicken, Windstation wählen. Die Karte
  lässt nur so viele Stationen zu, wie ins API-Budget passen, und zeigt das resultierende
  Aktualisierungsintervall live an.
- **Eine Station oder eine Kombination**: Median mehrerer Stationen ohne Ausreißer; die
  Luftfeuchte wird über den Median-Taupunkt berechnet. Ein Standort eines städtischen
  Messnetzes kann openSenseMap-Boxen in der Nähe hinzunehmen; die Stationen des Messnetzes
  dienen ihnen als Referenz.
- **Sensoren**: Temperatur, Luftfeuchte, Taupunkt, absolute Feuchte, gefühlte Temperatur,
  Luftdruck, Globalstrahlung, Windgeschwindigkeit, Böe und Windrichtung,
  Beleuchtungsstärke und PM1, PM2,5 und PM10
  (openSenseMap), je nach gewählten Stationen. Diagnose-Sensoren zeigen verwendete Stationen,
  Temperatur-Spannweite, letzte Messung und die Temperatur jeder Station. Standardmäßig
  deaktiviert: Minimum und Maximum der Temperatur im letzten 10-Minuten-Intervall und die
  Böenrichtung.
- **Niederschlagsintensität** aus Basel, Dortmund, Innsbruck, Madrid, Stuttgart und Wien, falls die gewählten Stationen sie messen.
- **Wetter-Entität** mit allen aktuellen Werten. Der Zustand (sonnig / teilweise bewölkt /
  bewölkt) wird tagsüber aus der Globalstrahlung geschätzt, wenn mindestens 3 Stationen sie
  liefern. Gemessener Niederschlag über 0 °C ergibt Regen, auch nachts; sonst ist der
  Zustand nachts unbekannt.
- **Hält standardmäßig die API-Limits ein** (gemeinsames Abfrage-Budget und Cache für alle Standorte).
- **Mehrere Standorte** (Zuhause, Arbeit, …), jeder als eigenes Gerät.
- **Reparaturhinweise**, wenn eine gewählte Station keine Daten mehr liefert oder
  verschwindet, mit Ersatzvorschlag zum direkten Übernehmen, und **Vorschläge**, wenn neue
  Stationen in der Nähe hinzukommen.
- **Neu konfigurieren**, um einen Standort zu verschieben, **Optionen** für Stationen,
  Aktualisierungsintervall, Taupunkt-Korrektur und die Anzeige der Stationssensoren auf der
  Home-Assistant-Karte.
- **Aktion** `urban_weather.get_stations` liefert die Stationen eines Standorts mit ihren
  Werten für Skripte, Templates und Dashboard-Karten.
- **Diagnose-Download** (Koordinaten geschwärzt).
- Deutsch und Englisch.

## Anwendungsbeispiele

- **Heizung und Wärmepumpe**: ein Außenfühler für die Heizkurve.
- **Frostwarnung für Pflanzen** aus Temperatur und Taupunkt.
- **Lüften**, wenn die Außenluft weniger Wasser enthält (Taupunkt), **nachts kühlen**
  statt Klimaanlage.
- **Markise und Rollläden** nach Strahlung und Böen, **Hitzewarnung** bei Tropennächten.

Beispiel-Automationen: [Anwendungsbeispiele](https://codebrauer.github.io/ha-urban-weather/de/user/use-cases/).

## Verwandte Integrationen

Andere Integrationen lesen zum Teil dieselben Messnetze, meist als einzelne Stationen:

- Mannheim: [Smart City Mannheim](https://github.com/smartmannheim/smartmannheim) (teilt sich das
  Abfrage-Limit mit dieser Integration)
- Karlsruhe: [Karlsruhe SensorCity](https://github.com/Chr1s70ph/home-assistant-karlsruhe-sensorcity)
- Österreich: [Austria Weather (GeoSphere)](https://github.com/slettmayer/ha-geosphere-next) mit
  Vorhersage, [Wiener Luft](https://github.com/alexostleitner/homeassistant-wiener-luft) mit Luftqualität
- openSenseMap: [openSenseMap Advanced](https://github.com/nichu42/opensensemap-advanced)
- Netatmo: [Netatmo Weather Station](https://github.com/somansch/netatmo_weather)

Unterschiede und wann welche passt: [Vergleich mit anderen Integrationen](https://codebrauer.github.io/ha-urban-weather/de/user/comparison/).

## Installation

### HACS

[![In HACS öffnen](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=CodeBrauer&repository=ha-urban-weather&category=integration)

Oder in HACS (ab Home Assistant 2026.11 *Marketplace*) nach *Urban Weather (Stadtklima)*
suchen, installieren und Home Assistant neu starten.

Upgrade von *Klimamessnetz Mannheim* 0.2.x: Das Update in HACS funktioniert nicht, siehe
[Upgrade von 0.2.x](https://codebrauer.github.io/ha-urban-weather/de/user/upgrade/).

### Manuell

`custom_components/urban_weather` in deinen Ordner `config/custom_components/`
kopieren und Home Assistant neu starten.

## Einrichtung

*Einstellungen → Geräte & Dienste → Integration hinzufügen → Urban Weather (Stadtklima)*

1. **Standort**: Pin verschieben, der Kreis ist der Suchradius.
2. **Umgebung**: Wie ist die Gegend um den Standort bebaut? Vorausgewählt aus der Karte
   der lokalen Klimazonen.
3. **Stationen**: Die Empfehlung wird begründet angezeigt. Du kannst sie übernehmen, auf
   der interaktiven Karte selbst wählen (öffnet sich in einem neuen Fenster, nach dem
   Speichern geht die Einrichtung automatisch weiter) oder aus einer Liste wählen.

| Standort | Stationen | Gerät mit Sensoren | Dashboard |
|---|---|---|---|
| ![Standort wählen](docs/screenshots/de/01-location.jpg) | ![Empfehlung und Auswahlwege](docs/screenshots/de/03-menu.png) | ![Gerät mit allen Sensoren](docs/screenshots/de/06-device.png) | ![Werte im Dashboard](docs/screenshots/de/07-dashboard.png) |

Später änderst du Stationen, Intervall und Taupunkt-Korrektur unter *Konfigurieren*. Die
interaktive Karte erreichst du dort über *Neu konfigurieren* (Home Assistant zeigt externe
Fenster in Options-Dialogen nicht zuverlässig an). Unter *Konfigurieren* kannst du auch
[die Stationssensoren auf der Home-Assistant-Karte anzeigen](https://codebrauer.github.io/ha-urban-weather/de/user/entities/#stationssensoren)
(standardmäßig aus).

### So entsteht die Empfehlung

- Stationen auf Dächern oder Hochpunkten werden für die Temperatur nicht empfohlen.
- Ist die nächste Station im Straßenraum höchstens 1 km entfernt und hat dieselbe
  Umgebung, wird sie allein verwendet.
- Sonst werden bis zu 4 Stationen im Suchradius kombiniert, Stationen mit gleicher
  Umgebung zuerst.

Die Umgebung wird aus lokalen Klimazonen (LCZ) gruppiert: dicht bebaut (LCZ 1–3), locker
bebaut (4–6, 9), Industrie/Gewerbe (7, 8, 10) und grün/offen (11–17). Die Zone einer
Station stammt, wo vorhanden, aus dem Metadatenkatalog der Stadt, sonst aus der globalen
LCZ-Karte.

Kommen neue Stationen hinzu, die zur Empfehlung für einen eingerichteten Standort gehören,
erscheint 30 Tage lang ein Reparaturhinweis mit dem Vorschlag. Die Auswahl ändert sich nur,
wenn du ihn übernimmst: Andere Stationen verändern die Werte (Sprünge in
Langzeitstatistiken) und das API-Budget. Behältst du deine Stationen, kommt der Hinweis
erst bei einem anderen Vorschlag wieder. In den Crowdsourcing-Netzen gibt es diese Vorschläge
nicht, weil ihre Stationen oft verstummen und zurückkommen.

## API-Limits

Die APIs sind öffentlich und brauchen keinen Schlüssel. Jedes Messnetz hat eigene Limits.

- Stationslisten werden täglich geladen und lokal gespeichert. Liefert ein städtisches
  Messnetz keine Stationen, bleibt die letzte nutzbare Liste erhalten. Der nächste
  Versuch richtet sich nach den Abfrage-Limits,
- Messwerte werden zwischengespeichert und zwischen Standorten geteilt,
- jedes Messnetz hat ein geplantes Abfrage-Budget für alle seine Standorte zusammen, daraus
  ergibt sich das Aktualisierungsintervall (Standard 15 Minuten),
- bei einem Rate-Limit oder Ausfall bleiben die letzten Werte stehen, bis die neueste
  verwendete Messung mindestens 60 Minuten alt ist (länger bei langem
  Aktualisierungsintervall oder stündlichen Messnetzen). Danach werden die Entitäten nicht
  verfügbar. Zeitstempel, die zu weit in der Zukunft liegen, werden ignoriert.

Andere Skripte oder Geräte am selben Internetanschluss teilen sich die
[API-Limits](https://codebrauer.github.io/ha-urban-weather/de/user/api-limits/).
In [Mannheim](https://codebrauer.github.io/ha-urban-weather/de/networks/mannheim/#limits)
kannst du unter *Konfigurieren* das Stundenlimit der Integration für alle Mannheimer
Standorte aufheben. Die API setzt ihre eigenen Limits weiterhin durch.

## Wenn keine Daten mehr kommen

- Liefert eine Station im Messnetz des Standorts 24 Stunden lang keine Daten (48 Stunden in
  einem Crowdsourcing-Netz) oder kennt die API sie nicht mehr, erscheint ein Reparaturhinweis. Über *Beheben* übernimmst du die
  Empfehlung oder wählst aus einer Liste. Bei einer zusätzlichen openSenseMap-Box entfernt
  die Reparatur nur diese Box. Wurde nur die Messtechnik einer Station ausgetauscht,
  wechselt der Standort von selbst zum neuen Sensor.
- Fällt die API aus, bleiben die letzten Werte stehen (siehe oben), danach werden die
  Entitäten nicht verfügbar. Dafür gibt es keinen Reparaturhinweis, weil du nichts beheben
  kannst.

Eine Automation kann dich bei einem Ausfall benachrichtigen:

```yaml
alias: "Urban Weather: keine Temperatur"
triggers:
  - trigger: state
    entity_id: sensor.home_temperatur
    to: unavailable
    for:
      minutes: 30
actions:
  - action: notify.mobile_app_mein_handy
    data:
      message: Seit 30 Minuten keine Außentemperatur.
```

## Datenquellen und Lizenzen

| Daten | Quelle | Lizenz |
|---|---|---|
| Messwerte, Stationsliste (Mannheim) | [Klima-API Smart City Mannheim](https://opendata.smartmannheim.de/dataset/klimadaten-echtzeit-api) | dl-de/by-2-0 |
| Messwerte, Stationsliste (Dortmund) | [Stadt Dortmund, Klimasensoren - Aktuelle Messung](https://open-data.dortmund.de/explore/dataset/klimasensoren-aktuelle-messungen/), Messnetz des Projekts Data2Resilience | dl-de/zero-2-0 |
| Stationsadressen und Sensorhöhen (Dortmund) | [Stadt Dortmund, Klimasensoren - Standorte](https://open-data.dortmund.de/explore/dataset/klimasensoren-standorte/) | dl-de/zero-2-0 |
| Messwerte, Stationsliste (Basel) | [Kanton Basel-Stadt, Smart Climate Luftklima](https://data.bs.ch/explore/dataset/100009/) | CC BY 4.0 |
| Messwerte, Stationsliste (St. Gallen) | [St.Galler Stadtwerke (sgsw), Luftwerte in der Stadt St.Gallen](https://daten.stadt.sg.ch/explore/dataset/luftwerte-stadt-stgallen/) | CC BY 4.0 |
| Messwerte, Stationsliste (Bern) | [Meteotest / Universität Bern](https://smart-urban-heat-map.ch/api/v2/latest) | CC BY 4.0 |
| Messwerte, Stationsliste (Bonn) | [Datengrundlage: Bundesstadt Bonn, www.bonn.de](https://storage.udp.bonn.de/public/klimasensoren/downloads/klimasensoren-15min.csv) | dl-de/by-2-0 |
| Messwerte, Stationsliste (Wien, Innsbruck) | [GeoSphere Austria](https://data.hub.geosphere.at/de/dataset/tawes-v1-10min) | CC BY 4.0 |
| Messwerte, Stationsliste (Zürich) | [Stadt Zürich, Stadtklima Zürich](https://stadtklima-zuerich.ch/), Umwelt- und Gesundheitsschutz (UGZ) | CC0 |
| Messwerte, Stationsliste (Karlsruhe) | [Stadt Karlsruhe, Datensatz „Klimasensoren“](https://geoportal.karlsruhe.de/sensorcity/Dashboard/) | dl-de/by-2-0 |
| Messwerte, Stationsliste (Dresden) | [Landeshauptstadt Dresden, KLIPS-Temperatursensoren](https://stadtplan.dresden.de/?TH=UW_KLIPS_TEMPERATUR_MESS), Umweltamt | dl-de/by-2-0 |
| Messwerte, Stationsliste (Münster) | [Stadt Münster, Stadt Temperatur](https://www.stadt-muenster.de/smartcity/projekte/stadt-temperatur) | dl-de/by-2-0 |
| Messwerte, Stationsliste (Stuttgart) | [Landeshauptstadt Stuttgart, Stadtklima](https://www.stadtklima-stuttgart.de/index.php?klima_messdaten_station_afu), Amt für Umweltschutz | Nicht angegeben |
| Messwerte, Stationsliste (Bürstadt und Lampertheim) | [Städte Bürstadt und Lampertheim, Smart-City-Dashboard](https://dashboard.smartes-buerstadt.de/buerstadt/dashboard_uebersicht) | Nicht angegeben |
| Messwerte, Stationsliste (Madrid) | [Ayuntamiento de Madrid, Meteorología. Datos en tiempo real](https://datos.madrid.es/dataset/300392-0-meteorologia-tiempo-real) und [Estaciones de control](https://datos.madrid.es/dataset/300360-0-meteorologicos-estaciones) | CC BY 4.0 |
| Messwerte, Stationsliste (Helsinki, Tampere) | [Finnisches Meteorologisches Institut, Stadtwetter-Messnetz](https://climateguide.fi/articles/city-weather-monitoring), FMI Open Data | CC BY 4.0 |
| Messwerte, Stationsliste (openSenseMap) | [openSenseMap](https://opensensemap.org), openSenseLab gGmbH | PDDL 1.0 |
| Messwerte, Stationsliste (Netatmo Weathermap) | [Netatmo Weathermap](https://weathermap.netatmo.com/), gelesen mit deinem eigenen Konto | [API-Bedingungen von Netatmo](https://dev.netatmo.com/legal): private, nicht kommerzielle Nutzung |
| Standort-Metadaten der Stationen (Mannheim) | [Metadatenkatalog Stadtklimamessnetze Mannheim](https://opendata.smartmannheim.de/dataset/metadaten-stadtklimamessnetze-mannheim) | dl-de/by-2-0 |
| Lokale Klimazonen | Demuzere et al. (2022), [Global map of LCZ](https://doi.org/10.5281/zenodo.6364594) | CC BY 4.0 |
| Stadtteilnamen | © OpenStreetMap-Mitwirkende über Nominatim | ODbL 1.0 |
| Kartenkacheln der Stationskarte (Deutschland) | [basemap.de](https://basemap.de/) / BKG | CC BY 4.0 |
| Kartenkacheln der Stationskarte (Schweiz) | [osm.ch](https://osm.ch/), © OpenStreetMap-Mitwirkende | ODbL 1.0 |
| Kartenkacheln der Stationskarte (andere Länder) | [OpenStreetMap](https://www.openstreetmap.org/copyright), © OpenStreetMap-Mitwirkende | ODbL 1.0 |
| Kartenbibliothek (mitgeliefert) | [Leaflet 1.9.4](https://leafletjs.com/) | BSD-2-Clause |
| Symbole der Stationskarte (mitgeliefert) | [Material Design Icons](https://pictogrammers.com/library/mdi/) | Apache 2.0 |

Die statischen Referenzdateien in `custom_components/urban_weather/providers/mannheim/data/`
erzeugt `scripts/build_reference_data.py` (Quelle und Datum stehen jeweils im Feld `source`).

## Entwicklung

Beiträge sind willkommen: siehe [CONTRIBUTING](.github/CONTRIBUTING.md), den
[Code of Conduct](.github/CODE_OF_CONDUCT.md), die [Sicherheitsrichtlinie](.github/SECURITY.md)
und die [Erklärung zur Barrierefreiheit](.github/ACCESSIBILITY.md) (alle auf Englisch).

```bash
scripts/setup      # legt .venv mit Home Assistant an (uv)
scripts/develop    # startet Home Assistant auf http://localhost:8123 mit dieser Integration
scripts/lint       # ruff format + check, mypy
scripts/test       # pytest (Argumente werden durchgereicht, z. B. -k recommend)
```

Auf macOS gibt es für einige Abhängigkeiten von Home Assistant (`pymicro-vad`,
`pyspeex-noise`) keine Wheels für Python 3.14, und der Build scheitert. Einmal mit
SDK-Pfad bauen:

```bash
SDK=$(xcrun --show-sdk-path) SDKROOT="$SDK" CXXFLAGS="-isysroot $SDK -I$SDK/usr/include/c++/v1" uv pip install --python .venv/bin/python pymicro-vad pyspeex-noise
```

Referenzdaten neu erzeugen (selten nötig, z. B. nach einem neuen Metadatenkatalog):

```bash
uv run --no-project --with openpyxl --with rasterio python scripts/build_reference_data.py
```

## Unterstützen

Wenn dir die Integration gefällt, kannst du mir ein Bier ausgeben:

[![Buy me a beer](https://img.buymeacoffee.com/button-api/?text=Buy%20me%20a%20beer&emoji=%F0%9F%8D%BA&slug=codebrauer&button_colour=ffe500&font_colour=000000&font_family=Poppins&outline_colour=000000&coffee_colour=FFDD00)](https://buymeacoffee.com/codebrauer)

## Lizenz

MIT, siehe [LICENSE](LICENSE).
