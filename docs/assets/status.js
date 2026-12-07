// Draws the network status page from history.json (written by scripts/health_check.py
// on the status-data branch). The page holds the element #status-history with the URL
// of the history and the translated labels as data attributes.
(() => {
  const DAYS = 30;
  const SEVERITY = { ok: 0, degraded: 1, down: 2 };
  // The schedule of .github/workflows/health.yml; scheduled runs may be delayed or
  // skipped, so the last result counts as outdated only after two intervals.
  const CHECK_INTERVAL_HOURS = 1;
  const OUTDATED_AFTER_MS = 2 * CHECK_INTERVAL_HOURS * 60 * 60 * 1000;

  const element = (tag, className, text) => {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined) node.textContent = text;
    return node;
  };

  const dayKey = (date) => date.toISOString().slice(0, 10);

  const worst = (checks) =>
    checks.reduce((a, b) => (SEVERITY[b.status] > SEVERITY[a.status] ? b : a));

  const describe = (check, labels) => {
    const parts = [labels[check.status]];
    if (check.sampled) parts.push(`${check.fresh}/${check.sampled} ${labels.fresh}`);
    if (check.error) parts.push(check.error);
    return parts.join(" · ");
  };

  const renderNetwork = (network, labels, today) => {
    const byDay = new Map();
    for (const check of network.checks) {
      const key = check.time.slice(0, 10);
      byDay.set(key, [...(byDay.get(key) || []), check]);
    }
    const days = [];
    for (let offset = DAYS - 1; offset >= 0; offset -= 1) {
      const date = new Date(today);
      date.setUTCDate(date.getUTCDate() - offset);
      days.push([dayKey(date), byDay.get(dayKey(date)) || []]);
    }
    const recent = days.flatMap(([, checks]) => checks);
    const latest = network.checks[network.checks.length - 1];

    const row = element("div", "status-network");
    const head = element("div", "status-head");
    head.append(element("strong", "", network.name));
    if (recent.length) {
      const ok = recent.filter((c) => c.status === "ok").length;
      head.append(element("span", "status-uptime", `${Math.round((ok / recent.length) * 1000) / 10} %`));
    }
    if (latest && today - new Date(latest.time) > OUTDATED_AFTER_MS) {
      head.append(element("span", "status-badge status-none", labels.outdated));
    } else if (latest) {
      head.append(element("span", `status-badge status-${latest.status}`, labels[latest.status]));
    }
    row.append(head);

    const bars = element("div", "status-bars");
    for (const [key, checks] of days) {
      const status = checks.length ? worst(checks).status : "none";
      const bar = element("span", `status-bar status-${status}`);
      const lines = checks.length
        ? checks.map((c) => `${c.time.slice(11, 16)} UTC: ${describe(c, labels)}`)
        : [labels.none];
      bar.title = `${key}\n${lines.join("\n")}`;
      bars.append(bar);
    }
    row.append(bars);
    return row;
  };

  const render = async (container) => {
    const labels = container.dataset;
    try {
      const response = await fetch(labels.history, { cache: "no-cache" });
      if (!response.ok) throw new Error(response.status);
      const history = await response.json();
      const today = new Date();
      container.replaceChildren(
        ...Object.values(history.networks).map((n) => renderNetwork(n, labels, today)),
        element("p", "status-updated", `${labels.updated}: ${new Date(history.updated).toLocaleString(document.documentElement.lang)}`),
      );
    } catch {
      container.replaceChildren(element("p", "", labels.failed));
    }
  };

  const container = document.getElementById("status-history");
  if (container) render(container);
})();
