/* Interactive station selection for the Urban Weather config flow. */
/* global L -- Leaflet, loaded by map.html from www/leaflet/ */
(() => {
  "use strict";

  const INITIAL_VIEW_STATIONS = 12;
  const SVG_NAMESPACE = "http://www.w3.org/2000/svg";
  // Material Design Icons (pictogrammers.com, Apache 2.0) by measured value. A value
  // without an icon is shown by its name, e.g. PM10.
  const VALUE_ICONS = {
    // water-percent
    humidity:
      "M12,3.25C12,3.25 6,10 6,14C6,17.32 8.69,20 12,20A6,6 0 0,0 18,14C18,10 12,3.25 12,3.25M14.47,9.97L15.53,11.03L9.53,17.03L8.47,15.97M9.75,10A1.25,1.25 0 0,1 11,11.25A1.25,1.25 0 0,1 9.75,12.5A1.25,1.25 0 0,1 8.5,11.25A1.25,1.25 0 0,1 9.75,10M14.25,14.5A1.25,1.25 0 0,1 15.5,15.75A1.25,1.25 0 0,1 14.25,17A1.25,1.25 0 0,1 13,15.75A1.25,1.25 0 0,1 14.25,14.5Z",
    // gauge
    pressure:
      "M12,2A10,10 0 0,0 2,12A10,10 0 0,0 12,22A10,10 0 0,0 22,12A10,10 0 0,0 12,2M12,4A8,8 0 0,1 20,12C20,14.4 19,16.5 17.3,18C15.9,16.7 14,16 12,16C10,16 8.2,16.7 6.7,18C5,16.5 4,14.4 4,12A8,8 0 0,1 12,4M14,5.89C13.62,5.9 13.26,6.15 13.1,6.54L11.81,9.77L11.71,10C11,10.13 10.41,10.6 10.14,11.26C9.73,12.29 10.23,13.45 11.26,13.86C12.29,14.27 13.45,13.77 13.86,12.74C14.12,12.08 14,11.32 13.57,10.76L13.67,10.5L14.96,7.29L14.97,7.26C15.17,6.75 14.92,6.17 14.41,5.96C14.28,5.91 14.15,5.89 14,5.89M10,6A1,1 0 0,0 9,7A1,1 0 0,0 10,8A1,1 0 0,0 11,7A1,1 0 0,0 10,6M7,9A1,1 0 0,0 6,10A1,1 0 0,0 7,11A1,1 0 0,0 8,10A1,1 0 0,0 7,9M17,9A1,1 0 0,0 16,10A1,1 0 0,0 17,11A1,1 0 0,0 18,10A1,1 0 0,0 17,9Z",
    // weather-pouring
    precipitation:
      "M9,12C9.53,12.14 9.85,12.69 9.71,13.22L8.41,18.05C8.27,18.59 7.72,18.9 7.19,18.76C6.65,18.62 6.34,18.07 6.5,17.54L7.78,12.71C7.92,12.17 8.47,11.86 9,12M13,12C13.53,12.14 13.85,12.69 13.71,13.22L11.64,20.95C11.5,21.5 10.95,21.8 10.41,21.66C9.88,21.5 9.56,20.97 9.7,20.43L11.78,12.71C11.92,12.17 12.47,11.86 13,12M17,12C17.53,12.14 17.85,12.69 17.71,13.22L16.41,18.05C16.27,18.59 15.72,18.9 15.19,18.76C14.65,18.62 14.34,18.07 14.5,17.54L15.78,12.71C15.92,12.17 16.47,11.86 17,12M17,10V9A5,5 0 0,0 12,4C9.5,4 7.45,5.82 7.06,8.19C6.73,8.07 6.37,8 6,8A3,3 0 0,0 3,11C3,12.11 3.6,13.08 4.5,13.6V13.59C5,13.87 5.14,14.5 4.87,14.96C4.59,15.43 4,15.6 3.5,15.32V15.33C2,14.47 1,12.85 1,11A5,5 0 0,1 6,6C7,3.65 9.3,2 12,2C15.43,2 18.24,4.66 18.5,8.03L19,8A4,4 0 0,1 23,12C23,13.5 22.2,14.77 21,15.46V15.46C20.5,15.73 19.91,15.57 19.63,15.09C19.36,14.61 19.5,14 20,13.72V13.73C20.6,13.39 21,12.74 21,12A2,2 0 0,0 19,10H17Z",
    // brightness-5
    illuminance:
      "M12,18A6,6 0 0,1 6,12A6,6 0 0,1 12,6A6,6 0 0,1 18,12A6,6 0 0,1 12,18M20,15.31L23.31,12L20,8.69V4H15.31L12,0.69L8.69,4H4V8.69L0.69,12L4,15.31V20H8.69L12,23.31L15.31,20H20V15.31Z",
    // white-balance-sunny
    irradiance:
      "M3.55 19.09L4.96 20.5L6.76 18.71L5.34 17.29M12 6C8.69 6 6 8.69 6 12S8.69 18 12 18 18 15.31 18 12C18 8.68 15.31 6 12 6M20 13H23V11H20M17.24 18.71L19.04 20.5L20.45 19.09L18.66 17.29M20.45 5L19.04 3.6L17.24 5.39L18.66 6.81M13 1H11V4H13M6.76 5.39L4.96 3.6L3.55 5L5.34 6.81L6.76 5.39M1 13H4V11H1M13 20H11V23H13",
  };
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
  const valueItems = new Map();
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

  const valueNames = (station) =>
    station.values.map((value) => config.value_names[value]).join(", ");

  const valueSymbol = (value) => {
    const name = config.value_names[value];
    if (!VALUE_ICONS[value]) return element("span", null, name);
    const icon = document.createElementNS(SVG_NAMESPACE, "svg");
    icon.setAttribute("viewBox", "0 0 24 24");
    icon.setAttribute("role", "img");
    const title = document.createElementNS(SVG_NAMESPACE, "title");
    title.textContent = name;
    const path = document.createElementNS(SVG_NAMESPACE, "path");
    path.setAttribute("d", VALUE_ICONS[value]);
    icon.append(title, path);
    return icon;
  };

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
    if (station.values.length) node.append(element("div", null, valueNames(station)));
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
        if (station.values.length) {
          const values = element("div", "muted values");
          values.append(...station.values.map(valueSymbol));
          body.append(values);
        }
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
    renderValueLegend();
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

  const buildValueLegend = () => {
    const values = Object.keys(config.value_names).filter((value) =>
      config.stations.some((station) => station.values.includes(value)),
    );
    values.forEach((value) => {
      const item = element("li", "values");
      item.append(valueSymbol(value));
      if (VALUE_ICONS[value]) item.append(element("span", null, config.value_names[value]));
      item.append(element("span", "visually-hidden"));
      $("value-legend-list").append(item);
      valueItems.set(value, item);
    });
    $("value-legend-title").textContent = text("legend_values");
    $("value-legend").hidden = !values.length;
  };

  // One selected station is enough for the location to get a value.
  const renderValueLegend = () => {
    const measured = new Set([...selected].flatMap((k) => stations.get(k).values));
    valueItems.forEach((item, value) => {
      const missing = !measured.has(value);
      item.classList.toggle("missing", missing);
      item.title = missing ? text("value_missing") : "";
      item.lastChild.textContent = item.title;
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
  buildValueLegend();
  buildMap();
  render();
})();
