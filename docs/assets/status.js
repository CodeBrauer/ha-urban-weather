// Draws the network status page from history.json (written by scripts/health_check.py
// on the status-data branch). The page holds the element #status-history with the URL
// of the history and the translated labels as data attributes; labels with {name}
// placeholders are filled in here.
(() => {
  // The history covers HISTORY_DAYS of scripts/health_check.py; narrow screens show
  // fewer days so that a bar stays wide enough to tap.
  const DAYS = 30;
  const DAYS_NARROW = 15;
  const NARROW = window.matchMedia("(max-width: 40em)");
  const BUCKET_HOURS = 6;
  const HOUR_MS = 60 * 60 * 1000;
  const BUCKET_MS = BUCKET_HOURS * HOUR_MS;
  const SEVERITY = { ok: 0, degraded: 1, down: 2 };
  // The schedule of .github/workflows/health.yml; runs may be delayed or skipped, so
  // the last result counts as outdated only after two intervals.
  const CHECK_INTERVAL_HOURS = 1;
  const OUTDATED_AFTER_MS = 2 * CHECK_INTERVAL_HOURS * HOUR_MS;
  // Distance of the popover from its bar and from the edges of the viewport.
  const GAP_PX = 8;
  // Time to move the pointer from a bar across the gap into its popover.
  const HIDE_DELAY_MS = 200;
  const POPOVER_ID = "status-popover";

  const element = (tag, className, text) => {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined) node.textContent = text;
    return node;
  };

  const fill = (template, values) =>
    template.replace(/\{(\w+)\}/g, (_, key) => values[key]);

  const worst = (checks) =>
    checks.reduce((a, b) => (SEVERITY[b.status] > SEVERITY[a.status] ? b : a));

  const lang = document.documentElement.lang;
  const dateTime = new Intl.DateTimeFormat(lang, { dateStyle: "medium", timeStyle: "short" });
  const time = new Intl.DateTimeFormat(lang, { timeStyle: "short" });
  const percent = new Intl.NumberFormat(lang, { maximumFractionDigits: 1 });

  // Buckets of BUCKET_HOURS aligned to UTC midnight, oldest first; the last one holds now.
  const bucketsOf = (checks, now, days) => {
    const last = Math.floor(now / BUCKET_MS) * BUCKET_MS;
    const count = (days * 24) / BUCKET_HOURS;
    const buckets = Array.from({ length: count }, (_, i) => ({
      start: new Date(last - (count - 1 - i) * BUCKET_MS),
      checks: [],
    }));
    const first = buckets[0].start.getTime();
    for (const check of checks) {
      const index = Math.floor((new Date(check.time) - first) / BUCKET_MS);
      if (index >= 0 && index < count) buckets[index].checks.push(check);
    }
    return buckets;
  };

  const describe = (check, labels) => {
    const parts = [labels[check.status]];
    if (check.sampled) parts.push(`${check.fresh}/${check.sampled} ${labels.fresh}`);
    if (check.error) parts.push(check.error);
    return parts.join(" · ");
  };

  // One popover for the page, filled with the bucket of the bar it points at. The bar
  // names it as its description, so screen readers announce the details on focus.
  const createPopover = (labels) => {
    const popover = element("div", "status-popover");
    popover.id = POPOVER_ID;
    popover.popover = "auto";
    let pinned = false;
    let active = null;
    let hideTimer;
    popover.addEventListener("toggle", (event) => {
      if (event.newState !== "closed") return;
      pinned = false;
      active?.removeAttribute("aria-describedby");
      active = null;
    });

    const show = (bar, bucket) => {
      clearTimeout(hideTimer);
      active?.removeAttribute("aria-describedby");
      active = bar;
      const end = new Date(bucket.start.getTime() + BUCKET_MS);
      const content = [element("strong", "", `${dateTime.format(bucket.start)} – ${time.format(end)}`)];
      if (bucket.checks.length) {
        const status = worst(bucket.checks).status;
        const ok = bucket.checks.filter((c) => c.status === "ok").length;
        content.push(
          element("span", `status-badge status-${status}`, labels[status]),
          element("p", "", fill(labels.checks, { ok, total: bucket.checks.length })),
        );
        const problems = bucket.checks.filter((c) => c.status !== "ok");
        if (problems.length) {
          const list = element("ul");
          for (const check of problems) {
            list.append(element("li", "", `${time.format(new Date(check.time))}: ${describe(check, labels)}`));
          }
          content.push(list);
        }
      } else {
        content.push(element("p", "", labels.none));
      }
      popover.replaceChildren(...content);
      bar.setAttribute("aria-describedby", POPOVER_ID);
      if (!popover.matches(":popover-open")) popover.showPopover();
      const rect = bar.getBoundingClientRect();
      const width = popover.offsetWidth;
      const left = Math.min(
        Math.max(GAP_PX, rect.left + rect.width / 2 - width / 2),
        document.documentElement.clientWidth - width - GAP_PX,
      );
      popover.style.left = `${left}px`;
      const below = rect.bottom + GAP_PX;
      const fits = below + popover.offsetHeight <= window.innerHeight;
      popover.style.top = `${fits ? below : Math.max(GAP_PX, rect.top - GAP_PX - popover.offsetHeight)}px`;
    };

    const hide = () => {
      if (!pinned && popover.matches(":popover-open")) popover.hidePopover();
    };

    const hideLater = (event) => {
      if (event.pointerType !== "mouse") return;
      clearTimeout(hideTimer);
      hideTimer = setTimeout(hide, HIDE_DELAY_MS);
    };

    // The pointer may move into the popover, for example to read it with a magnifier.
    popover.addEventListener("pointerenter", () => clearTimeout(hideTimer));
    popover.addEventListener("pointerleave", hideLater);

    const attach = (bar, bucket) => {
      bar.addEventListener("pointerenter", (event) => {
        if (event.pointerType === "mouse" && !pinned) show(bar, bucket);
      });
      bar.addEventListener("pointerleave", hideLater);
      bar.addEventListener("focus", () => show(bar, bucket));
      bar.addEventListener("blur", hide);
      bar.addEventListener("click", () => {
        show(bar, bucket);
        pinned = true;
      });
    };

    // Fixed to the viewport: close on scroll instead of drifting away from the bar.
    window.addEventListener("scroll", () => {
      pinned = false;
      hide();
    }, { passive: true });

    return { popover, attach };
  };

  const KEY_STEPS = { ArrowLeft: -1, ArrowRight: 1 };

  const moveFocus = (event) => {
    const bars = [...event.currentTarget.children];
    const current = bars.indexOf(event.target);
    let next;
    if (event.key in KEY_STEPS) next = current + KEY_STEPS[event.key];
    else if (event.key === "Home") next = 0;
    else if (event.key === "End") next = bars.length - 1;
    if (next === undefined || !bars[next]) return;
    event.preventDefault();
    bars[next].focus();
  };

  // The focused bar, by keyboard or click, becomes the row's only Tab stop.
  const keepTabStop = (event) => {
    for (const bar of event.currentTarget.children) bar.tabIndex = bar === event.target ? 0 : -1;
  };

  const renderNetwork = (network, labels, now, days, popover) => {
    const buckets = bucketsOf(network.checks, now, days);
    const recent = buckets.flatMap((b) => b.checks);
    const latest = network.checks[network.checks.length - 1];

    const row = element("div", "status-network");
    const head = element("div", "status-head");
    head.append(element("strong", "", network.name));
    if (latest && now - new Date(latest.time) > OUTDATED_AFTER_MS) {
      head.append(element("span", "status-badge status-none", labels.outdated));
    } else if (latest) {
      head.append(element("span", `status-badge status-${latest.status}`, labels[latest.status]));
    }
    row.append(head);

    // One Tab stop per network, on its latest bar; the arrow keys move between bars.
    const bars = element("div", "status-bars");
    bars.addEventListener("keydown", moveFocus);
    bars.addEventListener("focusin", keepTabStop);
    for (const bucket of buckets) {
      const status = bucket.checks.length ? worst(bucket.checks).status : "none";
      const bar = element("button", `status-bar status-${status}`);
      bar.type = "button";
      bar.tabIndex = bucket === buckets[buckets.length - 1] ? 0 : -1;
      bar.setAttribute("aria-label", `${dateTime.format(bucket.start)}: ${labels[status]}`);
      popover.attach(bar, bucket);
      bars.append(bar);
    }
    row.append(bars);

    const scale = element("div", "status-scale");
    scale.append(element("span", "", fill(labels.start, { days })));
    if (recent.length) {
      const ok = recent.filter((c) => c.status === "ok").length;
      scale.append(element("span", "status-uptime", fill(labels.uptime, { percent: percent.format((ok / recent.length) * 100) })));
    }
    scale.append(element("span", "", labels.end));
    row.append(scale);
    return row;
  };

  const render = (container, history, popover) => {
    const labels = container.dataset;
    const now = Date.now();
    const days = NARROW.matches ? DAYS_NARROW : DAYS;
    container.replaceChildren(
      ...Object.values(history.networks).map((n) => renderNetwork(n, labels, now, days, popover)),
      element("p", "status-updated", `${labels.updated}: ${new Date(history.updated).toLocaleString(lang)}`),
      popover.popover,
    );
  };

  const load = async (container) => {
    const labels = container.dataset;
    let history;
    try {
      const response = await fetch(labels.history, { cache: "no-cache" });
      if (!response.ok) throw new Error(response.status);
      history = await response.json();
    } catch {
      container.replaceChildren(element("p", "", labels.failed));
      return;
    }
    const popover = createPopover(labels);
    render(container, history, popover);
    NARROW.addEventListener("change", () => render(container, history, popover));
  };

  const container = document.getElementById("status-history");
  if (container) load(container);
})();
