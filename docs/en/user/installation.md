# Installation

## Requirements

| | |
|---|---|
| Home Assistant | 2026.9 or newer |
| HACS | 2.0.5 or newer (only for installation via HACS) |
| Internet | Access to the API of your network from Home Assistant, see the endpoint on the [network page](../networks/index.md) |
| Browser | Access to `sgx.geodatenzentrum.de` (basemap.de, Germany), `tile.osm.ch` (osm.ch, Switzerland) or `tile.openstreetmap.org` (other countries) for the map tiles of the station map |

The APIs are public and need no account or key.

## HACS

[![Open in HACS](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=CodeBrauer&repository=ha-urban-weather&category=integration)

Or search for *Urban Weather (Stadtklima)* in HACS (called *Marketplace* from Home
Assistant 2026.11 on), install it and restart Home Assistant.

HACS installs the ZIP file attached to each GitHub release and shows new versions as updates.
The release notes list breaking changes and what you have to do after updating.

## Manual

Copy `custom_components/urban_weather` into your `config/custom_components/` folder and
restart Home Assistant. Updates work the same way: replace the folder and restart.

## Next step

[Add your first location](setup.md).

## Uninstall

1. *Settings → Devices & services → Urban Weather (Stadtklima)*: delete every location. Their
   repair issues are removed with them.
2. Remove the integration in HACS (or delete the folder) and restart Home Assistant.

The cached station lists stay in `.storage/urban_weather.<network>.stations` (for example
`urban_weather.dortmund.stations`) and the recent requests in
`.storage/urban_weather.requests`; you can delete the files.
