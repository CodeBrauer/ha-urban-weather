/* Map of all stations, data written by scripts/station_map.py. */
/* global L -- Leaflet, loaded by networks/map.md from the integration's www/leaflet/ */
(() => {
  "use strict";

  const container = document.getElementById("network-map");
  if (!container) return;

  // One colour per network, in the order of the file (colour-blind safe, Okabe-Ito).
  const COLORS = ["#0072b2", "#e69f00", "#009e73", "#cc79a7", "#d55e00", "#56b4e9"];
  const text = container.dataset;

  const element = (tag, className, content) => {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (content !== undefined) node.textContent = content;
    return node;
  };

  const escape = (value) => value.replace(/&/g, "&amp;").replace(/</g, "&lt;");

  const legend = (networks) => {
    const control = L.control({ position: "bottomright" });
    control.onAdd = () => {
      const list = element("ul", "station-map-legend");
      networks.forEach((network, index) => {
        const item = element("li");
        const swatch = element("span", "station-map-swatch");
        swatch.style.background = COLORS[index % COLORS.length];
        const link = element("a", null, network.name);
        link.href = `../${network.id}/`;
        item.append(swatch, link, ` · ${network.stations.length}`);
        if (network.unofficial) item.append(` (${text.unofficial})`);
        list.append(item);
      });
      return list;
    };
    return control;
  };

  const draw = (data) => {
    container.textContent = "";
    const map = L.map(container, { preferCanvas: true, scrollWheelZoom: false });
    L.tileLayer(data.tiles.url, {
      maxZoom: 18,
      attribution: escape(data.tiles.attribution),
    }).addTo(map);

    const bounds = [];
    data.networks.forEach((network, index) => {
      const color = COLORS[index % COLORS.length];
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
          .addTo(map);
        bounds.push([latitude, longitude]);
      }
    });
    map.fitBounds(bounds, { padding: [20, 20] });
    legend(data.networks).addTo(map);
    // The attributions of the networks would cover the map, so they go below it.
    const sources = data.networks.map((network) => network.attribution).join(" · ");
    container.after(
      element("p", "station-map-sources", `${text.updated}: ${data.updated}. ${text.sources}: ${sources}`),
    );
  };

  fetch(text.src)
    .then((response) => {
      if (!response.ok) throw new Error(response.statusText);
      return response.json();
    })
    .then(draw)
    .catch(() => {
      container.textContent = text.failed;
    });
})();
