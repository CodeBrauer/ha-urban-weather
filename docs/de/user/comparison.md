---
hide:
  - toc
---
<!-- source: d003c1677c51d3a47d5a95a18ddf16d4ad692763 -->

# Vergleich mit anderen Integrationen

Urban Weather macht aus den Stationen um dich herum einen Satz Werte für deinen Standort. Die
meisten anderen Integrationen für dieselben Messnetze liefern dir einzelne Stationen, eine
Vorhersage oder Luftqualität. Stand 31. Dezember 2026, laut Dokumentation der Projekte.

| Integration | 🗺️ Gebiet | 📡 Quelle | 🧮 Kombiniert Stationen | 🌤️ Wetter-Entität | 📅 Vorhersage | 🌫️ Luftqualität | ➕ Extras |
|---|---|---|---|---|---|---|---|
| **Urban Weather** | [17 städtische Messnetze](../networks/index.md); openSenseMap und Netatmo Weathermap weltweit | Stationen | ✅ Median | ✅ | ❌ | ✅ Feinstaub, nur openSenseMap | Stationsempfehlung, Karte |
| [Smart City Mannheim](https://github.com/smartmannheim/smartmannheim) | Mannheim | Stationen | ❌ | ❌ | ❌ | ❌ | Pollen, DWD-Station |
| [Karlsruhe SensorCity](https://github.com/Chr1s70ph/home-assistant-karlsruhe-sensorcity) | Karlsruhe | Stationen | ❌ | ❌ | ❌ | ❌ | Boden, Wasserstand |
| [Wiener Luft](https://github.com/alexostleitner/homeassistant-wiener-luft) | Wien | Stationen | ❌ | ❌ | ❌ | ✅ Feinstaub, NO₂, NOₓ, O₃, SO₂, CO | – |
| [Austria Weather (GeoSphere)](https://github.com/slettmayer/ha-geosphere-next) | Österreich | Raster, 1 km | ❌ | ✅ | ✅ Stündlich, 60 h | ✅ Modelliert, 3 km | Niederschlagsart, Schneefallgrenze |
| [GeoSphere Austria](https://www.home-assistant.io/integrations/zamg/) 🏠 | Österreich | Eine Station | ❌ | ✅ | 🔜 2027.2 | ❌ | – |
| [openSenseMap](https://www.home-assistant.io/integrations/opensensemap/) 🏠 | Weltweit | Eine Box | ❌ | ❌ | ❌ | ✅ Feinstaub | – |
| [openSenseMap Advanced](https://github.com/nichu42/opensensemap-advanced) | Weltweit | Eine Box, alle Sensoren | ❌ | ❌ | ❌ | ✅ Feinstaub, Index | Eigene Werte hochladen |
| [Netatmo](https://www.home-assistant.io/integrations/netatmo/) 🏠 | Weltweit | Eigene Geräte, öffentliche Stationen | ✅ Mittelwert oder Maximum | ❌ | ❌ | CO₂ der eigenen Station | Thermostate, Kameras und mehr |
| [Netatmo Weather Station](https://github.com/somansch/netatmo_weather) | Weltweit | Eigene Station, öffentliche Stationen | ✅ | ❌ | ❌ | CO₂ der eigenen Station | Verlauf, Dashboard-Karte |

✅ ja · ❌ nein · 🔜 für diese Home-Assistant-Version angekündigt · 🏠 in Home Assistant eingebaut

## Welche passt

| Du willst | Nimm |
|---|---|
| Eine verlässliche Außentemperatur für dein Zuhause, auch wenn eine Station ausfällt | Urban Weather |
| Standorte in mehreren Städten mit denselben Entitäten | Urban Weather |
| Die Werte einer bestimmten Station oder alle ihre Sensoren | Die Integration dieses Messnetzes |
| Eine Vorhersage | Einen Wetterdienst; in Österreich Austria Weather (GeoSphere) |
| Schadstoffe wie NO₂ oder Ozon in Wien | Wiener Luft |
| Deine eigene Netatmo-Station oder eigene Werte auf openSenseMap | Netatmo oder Netatmo Weather Station; openSenseMap Advanced |

Die Integrationen können nebeneinander laufen. In Mannheim teilen sie sich dann das
[Abfrage-Limit](api-limits.md) deines Internetanschlusses, sodass beide seltener aktualisieren
oder Werte fehlen.

## Projektdaten

| Integration | 📦 Installation | 🏷️ Letztes Release | 🚀 Releases in 90 Tagen | 🔨 Letzter Commit | 📈 Commits in 90 Tagen |
|---|---|---|---:|---|---:|
| **[Urban Weather](https://github.com/CodeBrauer/ha-urban-weather)** | HACS | v1.1.0, vor 8 Tagen | 8 | heute | 179 |
| [Smart City Mannheim](https://github.com/smartmannheim/smartmannheim) | HACS | v0.4.1, vor 10 Tagen | 7 | vor 10 Tagen | 18 |
| [Karlsruhe SensorCity](https://github.com/Chr1s70ph/home-assistant-karlsruhe-sensorcity) | HACS, benutzerdefiniertes Repository | – | 0 | vor 3 Monaten | 0 |
| [Wiener Luft](https://github.com/alexostleitner/homeassistant-wiener-luft) | HACS | v0.6.1, vor 5 Tagen | 2 | vor 5 Tagen | 11 |
| [Austria Weather (GeoSphere)](https://github.com/slettmayer/ha-geosphere-next) | HACS | v0.16.7, vor 2 Tagen | 11 | vor 2 Tagen | 24 |
| [openSenseMap Advanced](https://github.com/nichu42/opensensemap-advanced) | HACS | v1.1.0, vor 4 Tagen | 7 | vor 4 Tagen | 27 |
| [Netatmo Weather Station](https://github.com/somansch/netatmo_weather) | HACS | v1.0.4, vor 2 Wochen | 5 | vor 10 Tagen | 17 |

Die mit 🏠 markierten Integrationen gehören zu Home Assistant und brauchen keine Installation.

Vorabversionen zählen nicht mit. Zeitangaben gelten zum Stand der Aktualisierung.

Aktualisiert: 2026-12-31
