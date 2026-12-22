# Network status

Every hour an external scheduler starts a [workflow](https://github.com/CodeBrauer/ha-urban-weather/actions/workflows/health.yml)
that reads each network's station list and a sample of measurements. Bonn and
Karlsruhe are read through a proxy run by the maintainer, because their servers do not
reliably answer GitHub's runners; a monitor alerts the maintainer when no check completes. Each bar covers 6 hours and shows
its worst check; hover or tap a bar for the checks behind it. The percentage is the share
of operational checks in the period shown.

<div id="status-history"
  data-history="https://raw.githubusercontent.com/CodeBrauer/ha-urban-weather/status-data/history.json"
  data-ok="Operational" data-degraded="Stale data" data-down="Outage" data-none="No check" data-outdated="No recent check"
  data-fresh="sampled stations current" data-updated="Last check"
  data-checks="{ok} of {total} checks operational" data-start="{days} days ago" data-end="Now"
  data-uptime="{percent} % operational"
  data-failed="The status could not be loaded.">Loading…</div>

| Status | Meaning |
|---|---|
| Operational | The station list loads and at least half of the sampled stations have a current measurement. |
| Stale data | The network responds, but most sampled stations have no current measurement. |
| Outage | The request fails, or the response can no longer be read by the integration, in three checks a minute apart. |
| No recent check | The last check is more than 2 hours old: the check itself did not run, so the state of the network is unknown. |

An outage here is a problem of the source, not of your installation:
[what the integration does meanwhile](../user/troubleshooting.md#api-outage-or-rate-limit).
