<!-- source: 798874259ce2e38eac262c444444bb542b395ce6 -->
# Stationskarte

Alle Stationen der unterstützten Messnetze auf einer Karte, damit du vor der Installation
prüfen kannst, ob ein Messnetz deine Gegend abdeckt. Fahr mit der Maus über eine Station
für ihren Namen; die Legende verlinkt die Seite jedes Messnetzes. Welche Stationen zu
deinem Standort passen und wie weit sie entfernt sind, zeigt die
[Einrichtung](../user/setup.md), sobald du ihn hinzufügst.

<link rel="stylesheet" href="../leaflet/leaflet.css">
<div id="network-map" data-src="../../assets/stations.json"
  data-updated="Stand der Stationslisten" data-sources="Daten" data-unofficial="inoffiziell"
  data-failed="Die Karte konnte nicht geladen werden.">Wird geladen…</div>
<script src="../leaflet/leaflet.js"></script>
<script src="../assets/station-map.js"></script>

Die Karte ist eine Vorschau und wird nicht automatisch aktualisiert: Stationen, die seit
dem Datum unten hinzugekommen oder weggefallen sind, fehlen oder werden noch angezeigt.
Die Integration nutzt immer die aktuelle Stationsliste eines Messnetzes.
