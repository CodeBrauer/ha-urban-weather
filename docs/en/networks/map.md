# Station map

All stations of the supported networks on one map, to check before you install whether a
network covers your area. Hover over a station for its name; the legend links each
network's page. Which stations suit your location, and how far away they are, the
[setup](../user/setup.md) shows once you add it.

<link rel="stylesheet" href="../leaflet/leaflet.css">
<div id="network-map" data-src="../../assets/stations.json"
  data-updated="Station lists as of" data-sources="Data" data-unofficial="unofficial"
  data-failed="The map could not be loaded.">Loading…</div>
<script src="../leaflet/leaflet.js"></script>
<script src="../assets/station-map.js"></script>

The map is a preview and is not updated automatically: stations added or removed since
the date below are missing or still shown. The integration always uses the current
station list of a network.
