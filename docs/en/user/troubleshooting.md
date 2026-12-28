# Repairs and troubleshooting

## Repair issues

Problems you can fix appear under *Settings → System → Repairs*, each with a *Fix* button. The Netatmo issues have none: they link to
the [setup steps](../networks/netatmo.md#set-it-up) instead.

| Issue | When | Fix |
|---|---|---|
| Station *X* sends no data | A selected station delivered no current data for 24 hours (48 hours in a [crowd-sourced network](../networks/index.md)) | Use the recommendation without this station, or choose from a list |
| Station *X* no longer exists | The API no longer knows a selected station | Use the recommendation without this station, or choose from a list |
| openSenseMap box *X* sends no data | A listed box added to a city network location delivered no current data for 48 hours | Remove the box from the selection |
| New stations near *location* | New stations are part of the recommendation, for 30 days after they appeared (not in crowd-sourced networks) | Use the recommendation, or keep your stations |
| Netatmo account is missing | The Netatmo integration is not set up or is disabled | Set it up with an app of your own |
| Netatmo is linked through Home Assistant Cloud | The account cannot be used that way | Set up the Netatmo integration again with an app of your own |
| No access to the Netatmo account | Home Assistant's Netatmo integration has changed | Update Urban Weather, or [report the problem](https://github.com/CodeBrauer/ha-urban-weather/issues) |

Meanwhile the other selected stations are still used. The issue disappears by itself when
the station delivers data again or you no longer use it.

If the operator only replaced the hardware of a station, the location switches to the new
sensor by itself and a notification tells you. This happens with the daily refresh of the
station list, so the issue can show for up to a day. Entities and their history stay.

```mermaid
stateDiagram-v2
    state "Delivering" as Delivering
    state "Silent" as Silent
    state "Offline" as Offline
    state "Removed" as Removed
    state "Replaced" as Replaced
    [*] --> Delivering
    Delivering --> Silent: no current data
    Silent --> Delivering: data again
    Silent --> Offline: 24 hours without data<br>(crowd-sourced: 48 hours)
    Offline --> Delivering: data again, issue deleted
    Delivering --> Removed: API answers 404 or station<br>missing from the station list
    Removed --> Delivering: station back, issue deleted
    Offline --> Replaced: Fix
    Removed --> Replaced: Fix
    Removed --> Replaced: new sensor with the same name<br>at the same place
    Replaced --> [*]: location reloads with new stations
```

### New stations nearby

```mermaid
stateDiagram-v2
    state "Suggested" as Suggested
    state "Applied" as Applied
    state "Ignored" as Ignored
    [*] --> Suggested: new stations in the recommendation
    Suggested --> Applied: Use the recommendation
    Suggested --> Ignored: Keep my current stations
    Suggested --> [*]: recommendation changes or<br>stations no longer new
    Ignored --> Suggested: a different suggestion
    Applied --> [*]
```

Keeping your stations moves the issue to the ignored repairs.

## API outage or rate limit

There is no repair issue for this, as there is nothing to fix. Skipped stations are fetched
again shortly after; the entities keep their last values until the newest measurement is at
least 60 minutes old, then become unavailable until data arrives
([details](entities.md#when-values-are-missing)).

A rate limit is logged once as a warning. If it happens often, something else on your
internet connection probably uses the API too; select fewer stations or a longer interval.
Outages of a network itself show on the [network status](../networks/status.md) page.

An automation can notify you of an outage:

```yaml
alias: "Urban Weather: no temperature"
triggers:
  - trigger: state
    entity_id: sensor.home_temperature
    to: unavailable
    for:
      minutes: 30
actions:
  - action: notify.mobile_app_my_phone
    data:
      message: No outdoor temperature for 30 minutes.
```

## Messages

| Message | Meaning |
|---|---|
| There is no station within 10 km of this place. | Pick a place in or near a [supported network](../index.md#supported-networks). |
| There is no station of … within 10 km of this place. | A moved location stays in its network. For another network, add the place as a new location. |
| This location uses the network …, which this version of the integration does not know. | The location was set up with a newer version. Update the integration or add the location again. |
| The station list could not be loaded from …. | The API is unreachable and there is no stored station list yet. When adding a location, try again later; at startup Home Assistant retries by itself. |
| Too many API requests per hour. | The selection does not fit the budget. Select fewer stations, no wind station or a longer interval. |
| None of the selected stations exists any more. | All stations of the location are gone. Choose new ones with *Fix* under *Repairs*, for an openSenseMap location under *Configure*. |
| Requests to … failed: …. | The network's API answers with an error or not at all. The location retries by itself; the [status page](../networks/status.md) shows whether the network is down. |
| The API request budget is used up for the moment. | The location retries by itself after the given time. This is normal [after several restarts](api-limits.md) in a short time. |
| None of the selected stations delivered recent data. | The entities are unavailable until data arrives. |

## Diagnostics and logs

- *Download diagnostics* on the integration entry: stations, readings, why a station
  was left out, combined values and request budget, without the location's coordinates.
- *Enable debug logging* on the integration entry, or permanently in `configuration.yaml`:

```yaml
logger:
  logs:
    custom_components.urban_weather: debug
```

When you [report a problem](https://github.com/CodeBrauer/ha-urban-weather/issues),
attach the diagnostics and the debug log.
