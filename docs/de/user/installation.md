<!-- source: 06ab3954bdfa2c192639b4ea2a7fba3f282c3c50 -->
# Installation

## Voraussetzungen

| | |
|---|---|
| Home Assistant | 2026.9 oder neuer |
| HACS | 2.0.5 oder neuer (nur für die Installation über HACS) |
| Internet | Zugriff auf die API deines Messnetzes aus Home Assistant, den Endpunkt nennt die [Messnetz-Seite](../networks/index.md) |
| Browser | Zugriff auf `sgx.geodatenzentrum.de` (basemap.de, Deutschland), `tile.osm.ch` (osm.ch, Schweiz) oder `tile.openstreetmap.org` (andere Länder) für die Kartenkacheln der Stationskarte |

Die APIs sind öffentlich und brauchen weder Konto noch Schlüssel.

## HACS

[![In HACS öffnen](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=CodeBrauer&repository=ha-urban-weather&category=integration)

Oder in HACS (ab Home Assistant 2026.11 *Marketplace*) nach *Urban Weather (Stadtklima)*
suchen, installieren und Home Assistant neu starten.

HACS installiert die ZIP-Datei, die an jedem GitHub-Release hängt, und zeigt neue Versionen
als Updates an. Die Release Notes nennen Breaking Changes und was du nach dem Update tun
musst.

## Manuell

`custom_components/urban_weather` in deinen Ordner `config/custom_components/` kopieren
und Home Assistant neu starten. Updates funktionieren genauso: Ordner ersetzen und neu
starten.

## Nächster Schritt

[Richte deinen ersten Standort ein](setup.md).

## Deinstallieren

1. *Einstellungen → Geräte & Dienste → Urban Weather (Stadtklima)*: alle Standorte löschen.
   Ihre Reparaturhinweise werden mit entfernt.
2. Die Integration in HACS entfernen (oder den Ordner löschen) und Home Assistant neu
   starten.

Die zwischengespeicherten Stationslisten bleiben in `.storage/urban_weather.<network>.stations`
(zum Beispiel `urban_weather.dortmund.stations`); die Dateien kannst du löschen.

Für Wien muss `dataset.api.hub.geosphere.at` erreichbar sein.
