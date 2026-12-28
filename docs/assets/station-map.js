/* Station maps, data written by scripts/station_map.py next to this script. Loaded on
   every page; draws the element <div class="station-map"></div> where a page has one:
   on a network page (networks/<id>/) the stations of that network, on any other page
   all networks with a legend. Leaflet comes from the integration's www/leaflet/ and is
   loaded only on pages with a map. */
/* global L */
(() => {
  "use strict";

  const container = document.querySelector(".station-map");
  if (!container) return;

  const asset = (path) => new URL(path, document.currentScript.src).href;

  // One colour per network, in the order of stations.json (the order of PROVIDERS).
  // Neighbouring networks get colours that stay apart with colour vision deficiency
  // too: Mannheim, Karlsruhe and Stuttgart; Basel and Zürich; Dortmund and Münster.
  // A new network needs a colour here, until then it is grey.
  const COLORS = [
    "#257de0", // Mannheim
    "#ec4647", // Dortmund
    "#6a4ce2", // Basel
    "#2f7d32", // St. Gallen (next to Zürich's yellow)
    "#008899", // Bern
    "#78603d", // Bonn
    "#465db6", // Vienna
    "#a8456b", // Innsbruck
    "#f2a600", // Zürich
    "#f47230", // Karlsruhe
    "#ee7fac", // Dresden
    "#008a17", // Münster
    "#00b894", // Stuttgart
    "#9c6b30", // Madrid
    "#4b6584", // Helsinki
    "#c2410c", // Tampere
    "#b33771", // Bürstadt/Lampertheim (next to Mannheim's blue)
  ];
  const FALLBACK_COLOR = "#757575";
  // A network page shows one network: one dark colour that stands out from streets,
  // green spaces and water of the map tiles.
  const NETWORK_PAGE_COLOR = "#0f2f5c";
  // The map of all networks shows one circle per network below this zoom level (about
  // the size of a city), the single stations from it on.
  const STATION_ZOOM = 9;
  // Network circles closer than this on screen merge into one circle.
  const MERGE_DISTANCE_PX = 36;
  const LABELS = {
    en: {
      loading: "Loading…",
      updated: "Station lists as of",
      sources: "Data",
      unofficial: "unofficial",
      failed: "The map could not be loaded.",
    },
    de: {
      loading: "Wird geladen…",
      updated: "Stand der Stationslisten",
      sources: "Daten",
      unofficial: "inoffiziell",
      failed: "Die Karte konnte nicht geladen werden.",
    },
  };
  const language = document.documentElement.lang;
  const text = LABELS[language] ?? LABELS.en;
  const networkId = location.pathname.match(/\/networks\/([^/]+)\/?$/)?.[1];

  const element = (tag, className, content) => {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (content !== undefined) node.textContent = content;
    return node;
  };

  const escape = (value) => value.replace(/&/g, "&amp;").replace(/</g, "&lt;");

  const load = (tag, attributes) =>
    new Promise((resolve, reject) => {
      const node = Object.assign(document.createElement(tag), attributes);
      node.onload = resolve;
      node.onerror = reject;
      document.head.append(node);
    });

  const colorOf = (data, network) => COLORS[data.networks.indexOf(network)] ?? FALLBACK_COLOR;

  // White or dark text on a colour, whichever contrasts more (WCAG relative luminance).
  const textColorOn = (hex) => {
    const [r, g, b] = [1, 3, 5].map((start) => {
      const channel = parseInt(hex.slice(start, start + 2), 16) / 255;
      return channel <= 0.03928 ? channel / 12.92 : ((channel + 0.055) / 1.055) ** 2.4;
    });
    const luminance = 0.2126 * r + 0.7152 * g + 0.0722 * b;
    return 1.05 / (luminance + 0.05) >= (luminance + 0.05) / 0.06 ? "#fff" : "#1a1a1a";
  };

  // Circles of networks close together on screen, merged into one circle per group.
  const drawNetworkCircles = (map, layer, items) => {
    layer.clearLayers();
    const group = (members) => {
      const bounds = L.latLngBounds([]);
      for (const member of members) bounds.extend(member.bounds);
      return { members, bounds, point: map.latLngToLayerPoint(bounds.getCenter()) };
    };
    // Merge the closest pair until no two circles touch; a handful of networks.
    const groups = items.map((item) => group([item]));
    for (;;) {
      let closest = null;
      for (const [i, a] of groups.entries()) {
        for (const b of groups.slice(i + 1)) {
          const distance = a.point.distanceTo(b.point);
          if (distance < MERGE_DISTANCE_PX && (!closest || distance < closest.distance)) {
            closest = { a, b, distance };
          }
        }
      }
      if (!closest) break;
      groups.splice(groups.indexOf(closest.a), 1);
      groups.splice(groups.indexOf(closest.b), 1);
      groups.push(group([...closest.a.members, ...closest.b.members]));
    }
    for (const { members, bounds } of groups) {
      const color = members.length === 1 ? members[0].color : NETWORK_PAGE_COLOR;
      const count = members.reduce((sum, member) => sum + member.network.stations.length, 0);
      const label = element("span", null, String(count));
      label.style.background = color;
      label.style.color = textColorOn(color);
      const tooltip = element("div");
      for (const member of members) tooltip.append(element("div", null, member.network.name));
      // The label is set as text once the empty icon element exists, so no markup is built.
      const marker = L.marker(bounds.getCenter(), {
        icon: L.divIcon({ className: "station-map-network", iconSize: null }),
      });
      marker
        .on("add", () => marker.getElement().replaceChildren(label))
        .bindTooltip(tooltip)
        .on("click", () => map.fitBounds(bounds, { padding: [20, 20] }))
        .addTo(layer);
    }
  };

  const legend = (data) => {
    const control = L.control({ position: "bottomright" });
    control.onAdd = () => {
      const list = element("ul", "station-map-legend");
      for (const network of data.networks) {
        const item = element("li");
        const swatch = element("span", "station-map-swatch");
        swatch.style.background = colorOf(data, network);
        const link = element("a", null, network.name);
        link.href = `../${network.id}/`;
        item.append(swatch, link, ` · ${network.stations.length}`);
        if (network.unofficial) item.append(` (${text.unofficial})`);
        list.append(item);
      }
      return list;
    };
    return control;
  };

  const draw = (data) => {
    const own = data.networks.filter((network) => network.id === networkId);
    const networks = own.length ? own : data.networks;
    container.textContent = "";
    const map = L.map(container, { preferCanvas: true, scrollWheelZoom: false });
    L.tileLayer(data.tiles.url, {
      maxZoom: 18,
      attribution: escape(data.tiles.attribution),
    }).addTo(map);

    const bounds = [];
    const items = [];
    const stationLayer = L.layerGroup().addTo(map);
    const networkLayer = L.layerGroup();
    for (const network of networks) {
      const color = own.length ? NETWORK_PAGE_COLOR : colorOf(data, network);
      items.push({
        network,
        color,
        bounds: L.latLngBounds(network.stations.map(([latitude, longitude]) => [latitude, longitude])),
      });
      // Stations at the same position share one marker that names all of them.
      const positions = new Map();
      for (const [latitude, longitude, name] of network.stations) {
        const key = `${latitude},${longitude}`;
        if (!positions.has(key)) positions.set(key, { latitude, longitude, names: [] });
        positions.get(key).names.push(name);
      }
      for (const { latitude, longitude, names } of positions.values()) {
        const tooltip = element("div", null, network.name);
        for (const name of names) tooltip.append(element("div", null, name));
        L.circleMarker([latitude, longitude], {
          radius: 5,
          color: "#fff",
          weight: 1,
          fillColor: color,
          fillOpacity: 0.9,
        })
          .bindTooltip(tooltip)
          .addTo(stationLayer);
        bounds.push([latitude, longitude]);
      }
    }
    map.fitBounds(bounds, { padding: [20, 20] });
    if (!own.length) {
      const showLayer = () => {
        const stations = map.getZoom() >= STATION_ZOOM;
        if (!stations) drawNetworkCircles(map, networkLayer, items);
        map.removeLayer(stations ? networkLayer : stationLayer);
        map.addLayer(stations ? stationLayer : networkLayer);
      };
      map.on("zoomend", showLayer);
      showLayer();
      legend(data).addTo(map);
    }
    // The attributions of the networks would cover the map, so they go below it.
    const updated = new Date(data.updated).toLocaleDateString(language, {
      dateStyle: "long",
      timeZone: "UTC",
    });
    const sources = element("div", "station-map-sources");
    const list = element("ul");
    for (const network of networks) list.append(element("li", null, network.attribution));
    sources.append(element("p", null, `${text.updated}: ${updated}. ${text.sources}:`), list);
    container.after(sources);
  };

  container.textContent = text.loading;
  Promise.all([
    fetch(asset("stations.json")).then((response) => {
      if (!response.ok) throw new Error(response.statusText);
      return response.json();
    }),
    load("link", { rel: "stylesheet", href: asset("../leaflet/leaflet.css") }),
    load("script", { src: asset("../leaflet/leaflet.js") }),
  ])
    .then(([data]) => draw(data))
    .catch(() => {
      container.textContent = text.failed;
    });
})();
