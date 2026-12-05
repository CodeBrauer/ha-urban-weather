# Network status

Every six hours an external scheduler starts a [GitHub Actions workflow](https://github.com/CodeBrauer/ha-urban-weather/actions/workflows/health.yml)
that reads each network with the integration's own code: the station list and the latest
measurements of a sample of stations. Karlsruhe is read through a proxy run by the
maintainer, because its server does not answer GitHub's runners. A monitor run by the
maintainer alerts when no check completes. Each bar is one day
and shows the worst check of that day; hover over a bar for the checks. The percentage
is the share of checks of the last 30 days that were operational.

<div id="status-history"
  data-history="https://raw.githubusercontent.com/CodeBrauer/ha-urban-weather/status-data/history.json"
  data-ok="Operational" data-degraded="Stale data" data-down="Outage" data-none="No check" data-outdated="No recent check"
  data-fresh="sampled stations current" data-updated="Last check"
  data-failed="The status could not be loaded.">Loading…</div>

| Status | Meaning |
|---|---|
| Operational | The station list loads and at least half of the sampled stations have a current measurement. |
| Stale data | The network responds, but most sampled stations have no current measurement. |
| Outage | The request fails, or the response can no longer be read by the integration, in three checks a minute apart. |
| No recent check | The last check is more than 12 hours old: the check itself did not run, so the state of the network is unknown. |

An outage here is a problem of the source, not of your installation. What the integration
does meanwhile is described under [API outage or rate limit](../user/troubleshooting.md#api-outage-or-rate-limit).
