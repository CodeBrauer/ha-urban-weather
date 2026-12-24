<!-- source: 29a7d77c07071325011f1084de2817893a12c15d -->
# Stadtklima Stuttgart

| | |
|---|---|
| Betreiber | Landeshauptstadt Stuttgart, Amt für Umweltschutz (Stadtklimatologie) |
| Messnetz | Meteorologische Stationen des Amts für Umweltschutz, [stadtklima-stuttgart.de](https://www.stadtklima-stuttgart.de/index.php?klima_messdaten_station_afu) |
| Plattform | ArcGIS Online FeatureServer `UploadMessungen` hinter dem [Klima-Dashboard](https://lhs-stuttgart.maps.arcgis.com/apps/dashboards/10a2e08533ba4574900bc435f4895511) der Stadt, nicht dokumentiert |
| Endpunkt | `https://services-eu1.arcgis.com/dNGo5dqwfogaqfOW/arcgis/rest/services/UploadMessungen/FeatureServer/0/query` |
| Zugriff | Öffentlich, kein Schlüssel; inoffiziell (keine Lizenz angegeben, Schnittstelle nicht dokumentiert) |
| Lizenz | Nicht angegeben |
| Quellenangabe | © Landeshauptstadt Stuttgart, Amt für Umweltschutz |
| Kartenkacheln | basemap.de |
| Messnetz-ID | `stuttgart` |

## Abdeckung

Sechs Stationen mit Position, von Vaihingen bis Mühlhausen: Amt für Umweltschutz und
Schwabenzentrum (beide in der Mitte, etwa 700 m auseinander), Feuerwache Bad Cannstatt,
Sillenbuch, HKW Mühlhausen und Uni Vaihingen. Die Website führt zwei weitere Stationen
(Polizeipräsidium Bad Cannstatt, Feuerbach), die der Dienst nicht enthält.

Nicht jede Station hat jeden Sensor:

| Wert | Stationen |
|---|---|
| Temperatur, Luftfeuchte, Taupunkt, Luftdruck | Alle außer Uni Vaihingen |
| Windgeschwindigkeit, Böe und Richtung | Amt für Umweltschutz, Feuerwache Bad Cannstatt, Sillenbuch |
| Niederschlag | Amt für Umweltschutz, Schwabenzentrum, Sillenbuch |

Uni Vaihingen liefert zurzeit keine Werte und bleibt außen vor, bis sie wieder welche
liefert. Sonnenscheindauer, UV und Globalstrahlung stehen in der Ebene, werden aber noch
nicht gelesen.

## Stationskarte

<div class="station-map"></div>

## Daten

- Ebene 0 des Dienstes enthält die letzten Werte jeder Station, ein Feature pro Station. Die
  Integration fragt sie für alle Stationen ab und erhält sie als GeoJSON.
- Jede Station ist eine eigene Station; ihre Abkürzung (zum Beispiel `AfU`) ist der
  Stationscode, der Name ist der der Stadt.
- Die Stationen messen alle 10 Minuten, die Werte werden stündlich hochgeladen. Der Zeitpunkt
  einer Messung ist ein Text wie `20261201195000` in Ortszeit.
- Der Niederschlag (`Regen`) ist die Menge der letzten 10 Minuten in mm; die Integration
  multipliziert sie mit 6 und erhält mm/h.
- Keine Standortdaten: [Empfehlung nach Entfernung](../user/stations.md#messnetze-ohne-standortdaten).

## Limits

Es sind keine Limits dokumentiert. Die Werte werden stündlich hochgeladen, daher nutzt die
Integration eine niedrige eigene Obergrenze.

| Maßnahme | Wert |
|---|---|
| Stationsliste | Höchstens einmal am Tag aktualisiert und lokal gespeichert |
| Messwert-Cache | 1 Minute kürzer als das kürzeste Aktualisierungsintervall aller Standorte, die ihn sich teilen |
| Gesendete Abfragen | Höchstens 2 pro Minute und 24 pro Stunde |
| Geplante Abfragen | Höchstens 12 pro Stunde für alle Standorte zusammen |

Eine Abfrage liefert alle Stationen, die Anzahl der Stationen kostet also nichts:
[wie viele Stationen passen](../user/api-limits.md#eine-abfrage-fur-alle-stationen-alle-anderen-messnetze).

## Besonderheiten

- Die Zeit ist Ortszeit (Europe/Berlin). Die Stunde am Ende der Sommerzeit gibt es doppelt;
  verwendet wird die erste.
- Eine Messung gilt 2 Stunden statt der üblichen 40 Minuten, da die Werte stündlich
  hochgeladen werden.
- Der Luftdruck ist der Druck an der Station, nicht auf Meereshöhe umgerechnet. Stuttgart
  liegt auf etwa 250 bis 300 m, daher liegt er etwa 30 hPa unter dem Druck eines
  Wetterdienstes.
- Eine Station oder ein Sensor, der nichts mehr sendet, bleibt nach dem letzten Wert noch
  3 Tage in der Stationsliste.
- Windgeschwindigkeit und Böe sind in m/s angegeben (die Website zeigt km/h).
- Der Dienst erlaubt Änderungen. Die Integration sendet nur Abfragen (GET-Anfragen).
