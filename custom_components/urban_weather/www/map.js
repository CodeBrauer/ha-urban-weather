/* Interactive station selection for the Urban Weather config flow. */
/* global L -- Leaflet, loaded by map.html from www/leaflet/ */
(() => {
  "use strict";

  const INITIAL_VIEW_STATIONS = 12;
  const config = JSON.parse(document.getElementById("config").textContent);
  const budget = config.budget;
  // Stations added from another network (e.g. openSenseMap boxes) have their own
  // budget and limit; keys keep their ids apart from the network's own.
  const extraBudget = budget.extra;
  const key = (station) => `${station.extra ? "extra" : "own"}:${station.id}`;
  const stations = new Map(config.stations.map((station) => [key(station), station]));
  const selected = new Set(
    [
      ...config.selected.map((id) => `own:${id}`),
      ...config.extra_selected.map((id) => `extra:${id}`),
    ].filter((k) => stations.has(k)),
  );
  const markers = new Map();
  let wind = config.wind;
  let saved = false;

  const $ = (id) => document.getElementById(id);
  const text = (key, values = {}) =>
    (config.text[key] || key).replace(/\{(\w+)\}/g, (match, name) =>
      name in values ? String(values[name]) : match,
    );

  const selectedOf = (extra) =>
    [...selected].map((k) => stations.get(k)).filter((station) => station.extra === extra);
  const ownCount = () => selectedOf(false).length;
  const extraCount = () => selectedOf(true).length;

  // Same budget rules as StationSelection in selection.py; the cost per refresh
  // comes from the provider (budget.requests), indexed by the number of sensors.
  const perHour = (requests, interval) => Math.round(((requests ?? Infinity) * 60) / interval);
  // What this location adds to the others: where they share a request, only the part
  // above the most frequent one.
  const addedPerHour = (network, sensors, interval) => {
    const own = perHour(network.requests[sensors], interval);
    return network.shared ? Math.max(own - network.others, 0) : own;
  };
  const requestsPerHour = (count, interval) =>
    addedPerHour(budget, count + (wind === budget.no_wind ? 0 : 1), interval);
  const extraRequestsPerHour = (count, interval) =>
    addedPerHour(extraBudget, count, interval) + extraBudget.others;
  const fits = (count, extra, interval) =>
    (budget.per_hour === null || requestsPerHour(count, interval) + budget.others <= budget.per_hour) &&
    (extra === 0 || extraRequestsPerHour(extra, interval) <= extraBudget.per_hour);
  const fittingInterval = (count, extra = extraCount()) =>
    budget.intervals.find(
      (interval) => interval >= budget.min_interval && fits(count, extra, interval),
    ) ?? null;
  const maxStations = () => {
    let best = 0;
    for (let count = 1; count <= budget.max_stations; count += 1) {
      if (fittingInterval(count) !== null) best = count;
    }
    return best;
  };
  const maxExtra = () => {
    let best = 0;
    for (let count = 1; extraBudget && count <= extraBudget.max_stations; count += 1) {
      if (fittingInterval(Math.max(ownCount(), 1), count) !== null) best = count;
    }
    return best;
  };
  const limitOf = (station) => (station.extra ? maxExtra() : maxStations());

  const element = (tag, className, content) => {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (content !== undefined) node.textContent = content;
    return node;
  };

  const details = (station) =>
    [
      station.distance,
      station.environment,
      station.extra ? text("extra_station", { network: extraBudget.name }) : null,
      station.elevated ? text("elevated") : null,
      station.recommended ? text("legend_recommended") : null,
    ]
      .filter(Boolean)
      .join(" · ");

  const stationIcon = (station) => {
    const classes = ["station"];
    if (station.extra) classes.push("extra");
    if (selected.has(key(station))) classes.push("selected");
    else if (selectedOf(station.extra).length >= limitOf(station)) classes.push("locked");
    if (station.recommended) classes.push("recommended");
    if (station.elevated) classes.push("elevated");
    return L.divIcon({
      className: classes.join(" "),
      iconSize: [30, 30],
      html: `<span>${station.number}</span>`,
    });
  };

  const tooltip = (station) => {
    const node = element("div");
    node.append(element("div", "tip-title", `${station.number} · ${station.label}`));
    node.append(element("div", null, details(station)));
    return node;
  };

  const showStatus = (message, isError = false) => {
    const status = $("status");
    status.textContent = message;
    status.classList.toggle("error", isError);
  };

  const toggle = (k) => {
    if (saved) return;
    const station = stations.get(k);
    if (selected.has(k)) {
      selected.delete(k);
    } else if (selectedOf(station.extra).length >= limitOf(station)) {
      showStatus(text("limit_reached", { max: limitOf(station) }), true);
      return;
    } else {
      selected.add(k);
    }
    showStatus("");
    render();
  };

  const renderList = () => {
    const list = $("selected");
    list.replaceChildren();
    [...selected]
      .map((k) => stations.get(k))
      .sort((a, b) => a.number - b.number)
      .forEach((station) => {
        const item = element("li");
        item.append(
          element("span", station.extra ? "number extra" : "number", String(station.number)),
        );
        const body = element("div", "text");
        body.append(element("div", null, station.label));
        body.append(element("div", "muted", details(station)));
        item.append(body);
        const remove = element("button", null, "×");
        remove.type = "button";
        remove.title = text("remove");
        remove.addEventListener("click", () => toggle(key(station)));
        item.append(remove);
        list.append(item);
      });
  };

  const render = () => {
    markers.forEach((marker, k) => {
      marker.setIcon(stationIcon(stations.get(k)));
      marker.setZIndexOffset(selected.has(k) ? 1000 : 0);
    });
    const own = ownCount();
    const extra = extraCount();
    const max = maxStations();
    const interval = fittingInterval(own);
    const counters = [text("counter", { count: own, max })];
    if (extraBudget) {
      counters.push(
        text("extra_counter", { count: extra, max: maxExtra(), network: extraBudget.name }),
      );
    }
    $("counter").textContent = counters.join(" · ");
    renderList();
    const overBudget = own > max || interval === null;
    if (overBudget) {
      $("budget").textContent = text("over_budget");
    } else if (own) {
      const parts = [
        text(budget.per_hour === null ? "unlimited" : "budget", {
          interval,
          requests: requestsPerHour(own, interval) + budget.others,
          budget: budget.per_hour,
        }),
      ];
      if (extra) {
        parts.push(
          text("extra_budget", {
            network: extraBudget.name,
            requests: extraRequestsPerHour(extra, interval),
            budget: extraBudget.per_hour,
          }),
        );
      }
      $("budget").textContent = parts.join(" · ");
    } else {
      $("budget").textContent = text("none_selected");
    }
    $("submit").disabled = saved || own === 0 || overBudget;
  };

  const submit = async () => {
    $("submit").disabled = true;
    showStatus(text("saving"));
    try {
      const response = await fetch(window.location.pathname, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          temperature_sensors: selectedOf(false).map((station) => station.id),
          wind_sensor: wind,
          extra_sensors: selectedOf(true).map((station) => station.id),
        }),
      });
      const result = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(result.error || response.status);
      saved = true;
      render();
      showStatus(text("done"));
      window.setTimeout(() => window.close(), 1500);
    } catch (error) {
      showStatus(text("error", { error: error.message }), true);
      $("submit").disabled = false;
    }
  };

  const buildLegend = () => {
    const entries = [
      ["station selected", "legend_selected"],
      ["station recommended", "legend_recommended"],
      ["station", "legend_other"],
      ["station elevated", "legend_elevated"],
      ...(extraBudget ? [["station extra", "legend_extra"]] : []),
      ["home", "legend_home"],
    ];
    const legend = $("legend");
    entries.forEach(([className, textKey]) => {
      const item = element("li");
      item.append(element("span", className));
      item.append(element("span", null, text(textKey, { network: extraBudget?.name })));
      legend.append(item);
    });
  };

  const buildWindSelect = () => {
    const select = $("wind");
    config.wind_options.forEach((option) => {
      const node = element("option", null, option.label);
      node.value = option.value;
      node.selected = option.value === wind;
      select.append(node);
    });
    select.addEventListener("change", () => {
      wind = select.value;
      render();
    });
  };

  const buildMap = () => {
    const map = L.map("map");
    L.tileLayer(config.tiles.url, {
      attribution: config.tiles.attribution,
      maxNativeZoom: 18,
      maxZoom: 19,
      // The page sends no referrer (its URL holds the session token); tile servers
      // such as OpenStreetMap's block requests without one, so tiles send the origin.
      referrerPolicy: "origin",
    }).addTo(map);
    L.circle(config.home, {
      radius: config.radius,
      color: "#db3236",
      weight: 2,
      dashArray: "6 6",
      fill: false,
      interactive: false,
    }).addTo(map);
    L.marker(config.home, {
      // Leaflet positions markers via transform, so rotate an inner element.
      icon: L.divIcon({
        className: "home-marker",
        iconSize: [20, 20],
        html: '<div class="home"></div>',
      }),
      title: text("legend_home"),
      zIndexOffset: -1000,
    }).addTo(map);
    config.stations.forEach((station) => {
      const marker = L.marker([station.lat, station.lon], {
        icon: stationIcon(station),
        title: `${station.number} · ${station.label}`,
        riseOnHover: true,
      });
      marker.bindTooltip(tooltip(station), { direction: "top", offset: [0, -14] });
      marker.on("click", () => toggle(key(station)));
      marker.addTo(map);
      markers.set(key(station), marker);
    });
    // Start close enough to tell nearby markers apart; the radius may be cut off.
    const bounds = L.latLngBounds([config.home, config.home]);
    config.stations
      .filter(
        (station) => station.number <= INITIAL_VIEW_STATIONS || selected.has(key(station)),
      )
      .forEach((station) => bounds.extend([station.lat, station.lon]));
    map.fitBounds(bounds, { padding: [40, 40] });
  };

  document.title = text("title");
  $("title").textContent = text("title");
  $("recommendation").textContent = config.recommendation;
  $("hint").textContent = text("hint");
  $("wind-label").textContent = text("wind");
  $("submit").textContent = text("submit");
  $("submit").addEventListener("click", submit);
  buildWindSelect();
  buildLegend();
  buildMap();
  render();
})();
