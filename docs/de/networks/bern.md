<!-- source: 9ad79a70670e6db93b66ddec896a3f8c44568715 -->
# Smart Urban Heat Map Bern

| | |
|---|---|
| Betreiber | Meteotest / Universität Bern |
| Messnetz | Smart Urban Heat Map Bern und Region, aktuelle Messungen |
| Plattform | GeoJSON, [smart-urban-heat-map.ch](https://smart-urban-heat-map.ch/api/v2/latest) |
| Endpunkt | `https://smart-urban-heat-map.ch/api/v2/latest` |
| Zugriff | Öffentlich, kein Schlüssel |
| Lizenz | CC BY 4.0 |
| Quellenangabe | Meteotest / Universität Bern, CC BY 4.0 |
| Kartenkacheln | osm.ch (OpenStreetMap, Swiss Style) |
| Messnetz-ID | `bern` |

## Abdeckung

Am 18. Dezember 2026 meldeten 38 der 60 Stationen im Feed aktuelle Werte. Alle messen
Temperatur und Luftfeuchte; weitere Größen liest die Integration nicht.

## Stationskarte

<div class="station-map"></div>

## Daten

- Ein GeoJSON-Punkt pro Station mit ihrer letzten Messung.
- Vom Betreiber als veraltet markierte Stationen fehlen in der Stationsliste.
- Als unplausibel markierte Messungen werden nicht genutzt; die Station bleibt in der Liste.
- Keine Standortdaten: [Empfehlung nach Entfernung](../user/stations.md#messnetze-ohne-standortdaten).

## Limits

Es sind keine Limits dokumentiert.

| Maßnahme | Wert |
|---|---|
| Stationsliste | Höchstens einmal am Tag aktualisiert und lokal gespeichert |
| Messwert-Cache | 1 Minute kürzer als das kürzeste Aktualisierungsintervall aller Standorte, die ihn sich teilen |
| Gesendete Abfragen | Höchstens 2 pro 15 Minuten und 6 pro Stunde; der Spielraum über dem Plan ist für Neustarts |
| Geplante Abfragen | Höchstens 4 pro Stunde für alle Standorte zusammen |

Eine Abfrage liefert alle Stationen, die Anzahl der Stationen kostet also nichts:
[wie viele Stationen passen](../user/api-limits.md#eine-abfrage-fur-alle-stationen-alle-anderen-messnetze).
