# AGENTS.md

Instructions for AI coding agents (and humans) working on this repository.

Home Assistant custom integration `urban_weather` ("Urban Weather (Stadtklima)"). It combines stations of an urban climate network (Smart City Mannheim, Klimamessnetz Dortmund, Smart Climate Luftklima Basel, Luftwerte St. Gallen, Smart Urban Heat Map Bern, Klimamessnetz Bonn, GeoSphere Austria Wien, GeoSphere Austria Innsbruck, Stadtklimamessnetz Zürich, Sensor City Karlsruhe, KLIPS Dresden, Stadt Temperatur Münster, Stadtklima Stuttgart, Smart City Bürstadt und Lampertheim, Estaciones meteorológicas de Madrid, FMI City Weather Helsinki, FMI City Weather Tampere, or the crowd-sourced openSenseMap and Netatmo Weathermap) into values for one location. The repository is public and installed by other people via HACS, so every release reaches real installations.

## Layout

| Path | Content |
|---|---|
| `custom_components/urban_weather/` | The integration |
| `provider.py` | Provider interface and network configuration (limits, attribution, map tiles, field mapping), shared types and errors |
| `providers/` | `PROVIDERS` registry; `common.py`: HTTP helpers and map tile layers shared by the providers |
| `providers/mannheim/` | Mannheim provider: HTTP client and response parsing, sensors grouped into stations, siting metadata (`data/`) |
| `providers/opendatasoft.py`, `providers/dortmund.py`, `providers/basel.py`, `providers/st_gallen.py` | Generic Opendatasoft provider (all stations in one request; a time series is read with a window per request); the Dortmund network with an extra location export and the Basel and St. Gallen networks |
| `providers/bern.py` | Smart Urban Heat Map Bern, one GeoJSON response for all stations, four measurement requests per hour and a daily station list. Fixture: `tests/fixtures/bern.json`. |
| `providers/bonn.py` | Bonn provider and network: a CSV export with one row per station, read with the GeoJSON provider's station handling |
| `providers/geosphere.py`, `providers/vienna.py`, `providers/innsbruck.py` | GeoSphere Austria provider (current values of a fixed list of stations, 6 measurement requests per hour and a daily station list per city); the Wien and Innsbruck networks as its configuration |
| `providers/geojson.py`, `providers/zurich.py`, `providers/karlsruhe.py`, `providers/dresden.py`, `providers/muenster.py`, `providers/stuttgart.py` | Generic GeoJSON provider (a file or query with a point per station, all stations in one request; optionally long format, a time window per request and parsers for times and values); the Zürich, Karlsruhe and Stuttgart (ArcGIS FeatureServer queries), Dresden (WFS, long format, time window) and Münster (WFS, values as text with quality flags) networks as its configuration |
| `providers/madrid.py` | Madrid provider: live JSON in wide format (a value and validity flag per hour of the day), positions from the station CSV of another dataset |
| `providers/buerstadt_lampertheim.py` | Bürstadt and Lampertheim provider and network: NGSI-LD `WeatherObserved` entities of the towns' map dashboard (JSON of the dashboard backend, all stations in one request) |
| `providers/fmi.py`, `providers/helsinki.py`, `providers/tampere.py` | FMI provider (SmartMet timeseries rows by station id, station list from FMI's map app, all stations in one request); the Helsinki and Tampere networks as its configuration |
| `providers/opensensemap.py` | openSenseMap provider and network: not tied to a city, read per area (`Area`, `AREA_PROVIDERS`) with one hub each; values recognised by unit and title |
| `providers/netatmo.py`, `providers/netatmo_account.py` | Netatmo Weathermap provider and network, read per area with the user's own account (`ACCOUNT_NETWORKS`); `netatmo_account.py` is the only place that reads the token of the core `netatmo` integration (never open a second OAuth session) and holds the limiter shared by all areas |
| `rate_limiter.py` | Rate limiter and its stored state (kept across a restart) |
| `hub.py` | One per network (per area for openSenseMap and Netatmo): rate limiters, measurement cache, station list (refreshed daily, stored copy as fallback) |
| `stations.py` | Stations and station recommendation |
| `aggregation.py` | Combining readings (median, outliers, dew point, apparent temperature) |
| `selection.py` | Request budget and station presentation shared by the flows and the map |
| `config_flow.py`, `map_view.py`, `www/` | Config/options flow; the station map page is an external step |
| `coordinator.py` | Polling per location, catch-up of deferred requests, repair issues |
| `sensor.py`, `weather.py`, `diagnostics.py` | Entities and diagnostics |
| `services.py`, `services.yaml` | The `get_stations` action; its response format is public interface: only add keys |
| `blueprints/` | Automation blueprints, imported by users from their path on `main`: never move or rename a published one. Not part of the release ZIP |
| `tests/` | pytest with `pytest-homeassistant` |
| `docs/`, `mkdocs*.yml` | Documentation site (Zensical, GitHub Pages): `docs/en/` source, `docs/de/` German translation |
| `config/` | Local dev instance (gitignored) |

## Commands

```bash
scripts/setup      # .venv with Home Assistant (uv, Python 3.14)
scripts/develop    # dev instance on http://localhost:8123
scripts/lint       # ruff format + check (select = ALL), mypy (strict), docs translation check
scripts/test       # pytest, arguments are passed through
scripts/docs       # docs on http://localhost:8000 (`de`: German, `build`: check + strict build)
uv run --no-project --with playwright python scripts/screenshots.py  # docs screenshots, needs scripts/develop
python3 scripts/social_preview.py preview.svg  # social preview image (rendered by CI on each release)
PYTHONPATH=. .venv/bin/python scripts/health_check.py history.json  # live check of all networks (run by CI every hour)
PYTHONPATH=. .venv/bin/python scripts/station_map.py docs/assets/stations.json  # station map of the docs (by hand, one request per network)
```

Run `scripts/lint` and `scripts/test` before every push. CI runs lint (Ruff, mypy), pytest (at least 95 % coverage), hassfest, HACS validation, the PR title check and, for docs changes, the strict docs build; all must pass.

## Language

- Code, comments, commits, issues, PRs and release notes are written in English.
- `README.md` is English (shown by GitHub and HACS), `README.de.md` is its German version. Change both together.
- UI strings: `strings.json` is the source, `translations/en.json` an identical copy, `translations/de.json` the German translation. Change all three together with identical keys.
- Docs site: `docs/en/` is the source, `docs/de/` its German translation with the same files and outline. A PR that changes documented behaviour updates both, and the READMEs where they describe it; `scripts/check_docs.py` enforces the sync of the docs. Workflow (translate only the diff): [`.claude/skills/docs-site/SKILL.md`](.claude/skills/docs-site/SKILL.md).

## Versioning

[Semantic Versioning](https://semver.org). The version lives only in `manifest.json` (`version`); releases are tagged `vX.Y.Z` with a GitHub release. HACS installs the release asset `urban_weather.zip`, which `.github/workflows/release.yml` builds and attaches when a release is published.

For users of an integration, "breaking" means they have to act after updating:

| Bump | Examples |
|---|---|
| MAJOR | Entity removed or renamed, `unique_id` changed, value changes meaning or unit, config entry data/options changed without migration, option removed |
| MINOR | New entities, options or features; config entry change with migration (`async_migrate_entry`); higher minimum Home Assistant version (`hacs.json`) |
| PATCH | Bug fixes, translations, docs, dependency updates without behaviour change |

Before 1.0.0, breaking changes bump MINOR and are listed under "Breaking changes" in the release notes. From 1.0.0 on, entity ids, unique ids and the config entry format are stable. Unofficial networks (`NetworkAccess.UNOFFICIAL`) are excluded: removing one when its source disappears or its operator asks is MINOR, listed under "Breaking changes". Experimental networks (`Network.experimental`, openSenseMap and Netatmo) are excluded too: changing or removing them is MINOR, listed under "Breaking changes".

Release steps: [`.claude/skills/release/SKILL.md`](.claude/skills/release/SKILL.md) (a Claude Code skill, readable as a runbook by any agent).

## Pull requests and tests

- Every PR that changes behaviour includes tests: new behaviour is covered, a bug fix comes with a test that fails without the fix. Docs- or CI-only PRs are exempt.
- Tests may follow manual testing of new logic, but a PR is not marked ready for review without them.
- Tests of a behaviour go where similar behaviour is already tested, usually the existing `tests/test_<module>.py`. A file that grows too large can be split by topic (for example one file per network).
- Reuse `tests/common.py` (test location `HOME`, sensor ids from the fixture, `add_home_entry`, `add_location`, `respond`, `make_station`) and the `api` fixture in `tests/conftest.py`, which replaces the `MannheimClimateApi` of the Mannheim provider.
- Gotchas:
  - Fixtures that need a running event loop (`hass`-bound objects) must be `async def`.
  - Fixtures that create an aiohttp client session must depend on `aioclient_mock`.
  - Use the `freezer` fixture for time; it also moves `time.monotonic` used by the rate limiter.
- Conventional Commits; branches `type/<issue>-short-description`; reference issues (`Refs #1`, `Fixes #1`). Open PRs as drafts first.
- Issues that mention each other are also linked with GitHub's native relations, not only in the text. Check this when creating or editing an issue, and when a comment adds a dependency:
  - `blocked by` (GraphQL `addBlockedBy`) for a real order, for example "after #1" in the `Base` line. If both can be done independently, it is not a blocker.
  - `relates to` (GraphQL `addRelatesTo`) for `Refs #1`, follow-ups, overlapping scope and topics moved to another issue. It shows on both issues, so set it once.
  - Sub-issues for the parts of an epic; they need no additional relation to it.
  - No relation for mentions that are only an example, a comparison or an entry in a list. Pull requests stay as `Refs #1` in the text.
- PRs are squash-merged with their title as the commit message, so PR titles follow Conventional Commits too (checked by `.github/workflows/pr-title.yml`). `next` reaches `main` by fast-forward, not by a PR merge, so each squashed commit stays on its own.
- AI agents: never commit, push or open PRs without explicit approval of the person you work for. Commits substantially written by an agent get a `Co-authored-by:` trailer.

## The network APIs are shared, rate-limited resources

- The limits of `api.smartmannheim.de` (Mannheim) and the daily quotas of `open-data.dortmund.de` (Dortmund) apply per public IP, shared with the maintainer's production Home Assistant. Never poll a live API in loops or scripts; a few manual requests for debugging at most. The only scheduled reader is `.github/workflows/health.yml` (2-4 requests per network every hour, up to three times that for a failing network, from GitHub's runners). `smart-urban-heat-map.ch` (Bern), `storage.udp.bonn.de` (Bonn), `stadtklima-zuerich.ch` (Zürich), `geoportal.karlsruhe.de` (Karlsruhe), `kommisdd.dresden.de` (Dresden), `geo.stadt-muenster.de` (Münster), `services-eu1.arcgis.com` (Stuttgart), `dashboard-service.dashboard.smartes-buerstadt.de` (Bürstadt and Lampertheim; ~760 KB per request), `ciudadesabiertas.madrid.es` and `datos.madrid.es` (Madrid) document no limits, but the same rule applies. The Dresden WFS returns its whole history since 2023 (~330 MB) without a time filter: never send an unfiltered request. `data.bs.ch` (Basel) reports a quota of 500,000 requests per day, `daten.stadt.sg.ch` (St. Gallen) 5,000 per day, `opendata.fmi.fi` (Helsinki and Tampere) 20,000 per day and 600 per 5 minutes, `dataset.api.hub.geosphere.at` (Vienna and Innsbruck) 5 per second and 240 per hour; `api.opensensemap.org` (openSenseMap) documents no limits; the rule is the same. `api.netatmo.com` (Netatmo) allows 2 requests per 10 seconds and 500 per hour per user, lower from March 2027; its quota belongs to the user's account.
- Tests never call a live API (`pytest-socket` blocks it). Use the trimmed real responses in `tests/fixtures/` (`sensors.json` for Mannheim, `dortmund.json` and `dortmund_locations.json` for Dortmund, `basel.json` for Basel, `st_gallen.json` for St. Gallen, `bern.json` for Bern, `bonn.csv` for Bonn, `vienna.json` for Vienna, `innsbruck.json` for Innsbruck, `zurich.json` for Zürich, `karlsruhe.json` for Karlsruhe, `dresden.json` for Dresden, `muenster.json` for Münster, `stuttgart.json` for Stuttgart, `buerstadt_lampertheim.json` for Bürstadt and Lampertheim, `madrid.json` and `madrid_stations.csv` for Madrid, `helsinki.json` for Helsinki, `tampere.json` for Tampere, `opensensemap.json` for openSenseMap). Netatmo's terms forbid redistributing its data: `tests/test_netatmo.py` uses synthetic stations only.
- The client-side limits and the planned budget are the `RequestLimits` of each network (`MANNHEIM` in `providers/mannheim/`, `DORTMUND` in `providers/dortmund.py`, `BASEL` in `providers/basel.py`, `ST_GALLEN` in `providers/st_gallen.py`, `BERN` in `providers/bern.py`, `BONN` in `providers/bonn.py`, `VIENNA` in `providers/vienna.py`, `INNSBRUCK` in `providers/innsbruck.py` (both from `providers/geosphere.py`), `ZURICH` in `providers/zurich.py`, `KARLSRUHE` in `providers/karlsruhe.py`, `DRESDEN` in `providers/dresden.py`, `MUENSTER` in `providers/muenster.py`, `STUTTGART` in `providers/stuttgart.py`, `BUERSTADT_LAMPERTHEIM` in `providers/buerstadt_lampertheim.py`, `MADRID` in `providers/madrid.py`, `HELSINKI` in `providers/helsinki.py`, `TAMPERE` in `providers/tampere.py`, `OPENSENSEMAP` in `providers/opensensemap.py`, per area, `NETATMO` in `providers/netatmo.py`, per area, with `ACCOUNT_LIMITS` for the account). Features that add requests must fit the planned budget, which `StationSelection` enforces. Discuss changes to the limits in an issue first.

## Adding a network

A new network touches code, tests, both docs languages, the READMEs and the repository's metadata. Follow the checklist in [`.claude/skills/new-network/SKILL.md`](.claude/skills/new-network/SKILL.md) (a Claude Code skill, readable as a checklist by any agent).

## Home Assistant specifics

- Minimum Home Assistant version: `hacs.json`. Dev and test version: `requirements_dev.txt`, pinned exactly together with `pytest-homeassistant`; bump both together.
- Flow schemas use `probatio` (Home Assistant 2026.9+), not `voluptuous`.
- `manifest.json`: `domain` and `name` first, other keys alphabetical (hassfest).
- Config entry format changes need a migration (`VERSION`/`MINOR_VERSION` of the config flow).

## Generated and vendored files

Do not edit these by hand:

- `custom_components/urban_weather/providers/mannheim/data/*.json`: generated by `scripts/build_reference_data.py` (see its docstring).
- `scripts/data/dach_outline.json`: simplified outline of DE, AT, CH and LI, generated once from Natural Earth (source in the file).
- `www/leaflet/`: vendored Leaflet 1.9.4, verified against the npm sha512 (`SOURCE.txt`). Update only together with a new hash check and `SOURCE.txt`.
- `tests/fixtures/sensors.json`, `tests/fixtures/dortmund.json`, `tests/fixtures/dortmund_locations.json`, `tests/fixtures/basel.json`, `tests/fixtures/st_gallen.json`, `tests/fixtures/bern.json`, `tests/fixtures/bonn.csv`, `tests/fixtures/vienna.json`, `tests/fixtures/innsbruck.json`, `tests/fixtures/zurich.json`, `tests/fixtures/karlsruhe.json`, `tests/fixtures/dresden.json`, `tests/fixtures/muenster.json`, `tests/fixtures/stuttgart.json`, `tests/fixtures/buerstadt_lampertheim.json`, `tests/fixtures/madrid.json`, `tests/fixtures/madrid_stations.csv`, `tests/fixtures/helsinki.json`, `tests/fixtures/tampere.json` and `tests/fixtures/opensensemap.json`: trimmed API responses, source and filter in `tests/common.py`.

## Dev instance

- `scripts/develop` runs Home Assistant with `config/` as configuration directory. The login of the local instance is in `config/dev-credentials.txt`; never commit or print it.
- `homeassistant.restart` crashes the dev instance on macOS with Python 3.14. Stop and start the process instead.
- Build problems on macOS: see "Development environment" in `docs/en/developer/contributing.md`.
