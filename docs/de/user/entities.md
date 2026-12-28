<!-- source: 1c9c3e98a928941c9418a346933b67bc60a8c371 -->
# Entitäten

Jeder Standort liefert Sensoren und eine Wetter-Entität. Die meisten Messnetze messen alle
10 Minuten und liefern mit 10–20 Minuten Verzögerung. Messungen, die älter als 40 Minuten
sind, werden nicht verwendet (länger bei Messnetzen, die seltener oder verspätet melden,
siehe die [Messnetz-Seiten](../networks/index.md)).

## Sensoren

Ein Sensor wird nur angelegt, wenn eine der gewählten Stationen seinen Wert misst.

| Sensor | Einheit | Angelegt, wenn | Wert |
|---|---|---|---|
| Temperatur | °C | immer | Median der Stationen |
| Temperatur (Minimum) | °C | die Stationen sie messen | Median der Minima der Stationen im letzten 10-Minuten-Intervall. Standardmäßig deaktiviert. |
| Temperatur (Maximum) | °C | die Stationen sie messen | Median der Maxima der Stationen im letzten 10-Minuten-Intervall. Standardmäßig deaktiviert. |
| Luftfeuchtigkeit | % | die Stationen Luftfeuchte messen | Berechnet aus Taupunkt und Temperatur |
| Taupunkt | °C | die Stationen Luftfeuchte messen | Median-Taupunkt der Stationen plus Taupunkt-Korrektur |
| Absolute Luftfeuchtigkeit | g/m³ | die Stationen Luftfeuchte messen | Berechnet aus Temperatur und Luftfeuchte |
| Gefühlte Temperatur | °C | Luftfeuchte und eine Windstation | Temperatur, wie sie sich anfühlt, mit Luftfeuchte und Wind |
| Luftdruck | hPa | die Stationen ihn messen | Median der Stationen |
| Globalstrahlung | W/m² | die Stationen sie messen | Maximum der Stationen, weil Sensoren im Straßenraum oft verschattet sind |
| Niederschlagsintensität | mm/h | die Stationen sie messen (Basel, Dortmund, Innsbruck, Madrid, Stuttgart, Wien) | Median der Stationen, die sie melden |
| Beleuchtungsstärke | lx | openSenseMap-Boxen sie messen | Maximum der Boxen, die sie melden |
| PM1, PM2,5, PM10 | µg/m³ | openSenseMap-Boxen die jeweilige Partikelgröße messen | Median der Boxen, die diese Größe melden |
| Windgeschwindigkeit | km/h | Windstation | Mittlere Windgeschwindigkeit (die API liefert m/s) |
| Windböe | km/h | die Windstation eine Böe misst | 3-Sekunden-Böe, sonst 1-Sekunden-Böe |
| Windrichtung | ° | die Windstation sie misst | Mittlere Windrichtung |
| Böenrichtung | ° | die Windstation sie misst | Richtung der Böe. Standardmäßig deaktiviert. |
| Verwendete Stationen | | immer | Diagnose: Stationen mit aktuellen Daten, ohne Ausreißer |
| Temperatur-Spannweite | K | immer | Diagnose: Unterschied zwischen der wärmsten und der kältesten verwendeten Station |
| Letzte Messung | | immer | Diagnose: Zeitpunkt der neuesten verwendeten Temperatur |
| Temperatur *Station* | °C | pro gewählter Station | Diagnose: letzte gültige Temperatur dieser Station, auch wenn sie als Ausreißer weggelassen wurde |

Eine Station, die als Temperatur-Ausreißer wegfällt, fehlt bei Temperatur, Minimum und
Maximum, Luftfeuchte, Taupunkt und gefühlter Temperatur. Ihre anderen Werte zählen weiter:
Luftdruck, Strahlung, Niederschlag, Beleuchtungsstärke und Feinstaub. Der Wind ist nicht
betroffen.

Wie Stationen kombiniert werden: [Aggregation](../developer/aggregation.md).

### Attribute des Temperatursensors

| Attribut | Inhalt |
|---|---|
| `stations` | Pro Stationscode (Box-Id bei hinzugefügten openSenseMap-Boxen): `temperature`, `humidity` (nur wenn die Stationen sie messen), `distance_km` und `timestamp` der verwendeten Messung |
| `station_checks` | [Prüfung jeder gewählten Station](stations.md#so-wird-ein-messwert-gepruft) mit Name, Messwerten, Abweichung und gegebenenfalls Ausschlussgrund. Nur im aktuellen Zustand, ohne Verlauf. |
| `dropped_outliers` | Codes der Stationen, deren Temperatur und Luftfeuchte als Ausreißer verworfen wurden |
| `humidity_uncorrected` | Luftfeuchte ohne Taupunkt-Korrektur (nur wenn die Stationen Luftfeuchte messen) |

### Stationssensoren

Jede gewählte Temperaturstation hat einen eigenen Diagnose-Sensor. Sein Verlauf zeigt, welche
Station eine große Temperatur-Spannweite verursacht, zum Beispiel eine in der Sonne.

| Attribut | Inhalt |
|---|---|
| `used` | `true`, wenn die Temperatur der Station in die kombinierte Temperatur eingeflossen ist, `false`, wenn sie als Ausreißer weggelassen wurde oder die Station keinen aktuellen Messwert hat |
| `distance_km` | Entfernung vom Standort |
| `timestamp` | Zeitpunkt des Messwerts der Station |
| `humidity` | Luftfeuchte der Station (nur wenn sie Luftfeuchte misst) |
| `sensor_height_m` | Höhe des Temperatursensors in Metern (nur wenn das Messnetz sie veröffentlicht: Dortmund, Mannheim) |

Aktiviere unter *Konfigurieren* die Option *Stationssensoren auf der Karte anzeigen*.
Dann erhalten die Stationssensoren `latitude` und `longitude`. Die Home-Assistant-Karte
kann so auch private Boxen anzeigen. Standardmäßig bleiben die Koordinaten aus.
Ersetze in diesem [Kartenbeispiel](https://www.home-assistant.io/dashboards/map/) die
Beispiel-ID durch die deines Stationssensors. Die Markierung zeigt seine Temperatur.

```yaml
type: map
entities:
  - entity: sensor.zuhause_temperatur_station
    label_mode: state
```

## Wetter-Entität

Die Wetter-Entität zeigt Temperatur, gefühlte Temperatur, Taupunkt, Luftfeuchte, Luftdruck
und Wind, soweit verfügbar. Eine Vorhersage hat sie nicht.

Liegt die Niederschlagsintensität über 0 mm/h und die Temperatur über 0 °C, zeigt die
Entität auch nachts Regen. Sonst wird der Zustand aus der Globalstrahlung geschätzt.

| Zustand | Gemessene Strahlung im Vergleich zu wolkenlosem Himmel |
|---|---|
| Sonnig | mindestens 55 % |
| Teilweise bewölkt | mindestens 25 % |
| Bewölkt | weniger als 25 % |
| Unbekannt | nachts, bei Sonnenstand unter 10° oder wenn weniger als 3 Stationen Strahlung messen |

![Details der Wetter-Entität](../screenshots/09-weather.png){ width="480" }

![Werte im Dashboard](../screenshots/07-dashboard.png)

## Aktion: Stationen abrufen

`urban_weather.get_stations` gibt die gewählten Temperaturstationen eines Standorts zurück,
die nächste zuerst, für Skripte, Templates und Dashboard-Karten. Die Werte stammen aus der
letzten Aktualisierung; die Aktion sendet keine Abfrage an das Messnetz. Probiere sie unter
*Einstellungen → Werkzeuge → Aktionen* aus, dort wählst du den Standort nach Namen.

```yaml
action: urban_weather.get_stations
data:
  config_entry_id: 01JEXAMPLE0000000000000000
response_variable: result
```

```yaml
stations:
  - network: mannheim
    code: 2507LH096
    name: Seckenheim
    distance_km: 0.44
    local_climate_zone: 6
    used: true
    reason: null
    timestamp: "2026-12-24T09:50:00+00:00"
    temperature: 4.2
    humidity: 81.0
```

| Feld | Inhalt |
|---|---|
| `network` | Messnetz der Station, `opensensemap` bei hinzugefügten Boxen |
| `code`, `name` | Code der Station (bei openSenseMap die Box-ID) und Name; ohne Namen der Code. Eindeutig ist der Code: In Mannheim ist der Name der Stadtteil, den sich Stationen teilen können. |
| `distance_km` | Entfernung vom Standort in Kilometern |
| `local_climate_zone` | Lokale Klimazone von 1 bis 17 (nur Mannheim) |
| `used` | `true`, wenn die Temperatur in die kombinierte Temperatur eingeht |
| `reason` | Warum die Station nicht verwendet wird, siehe [So wird ein Messwert geprüft](stations.md#so-wird-ein-messwert-gepruft) |
| `timestamp` | Zeitpunkt des letzten Messwerts der Station |
| `temperature` | Temperatur in °C |
| `humidity` | Relative Luftfeuchte in % |

Alle Felder sind immer da, ein fehlender Wert ist `null`. Die Einheiten richten sich nicht
nach dem Einheitensystem von Home Assistant. Ausreißer behalten ihre Werte; jede andere nicht
verwendete Station hat keine Temperatur und Luftfeuchte. Fehlt eine Station in der
Stationsliste des Messnetzes, steht die Sensor-ID als Code und Name da.

Die Aktion schlägt fehl, wenn der Standort nicht geladen ist oder seine Entitäten nicht
verfügbar sind.

Dieses Template findet die wärmste Station in der Antwort:

```jinja
{{ (result.stations | rejectattr('temperature', 'none') | max(attribute='temperature')).name }}
```

## Wenn Werte fehlen

Die Integration überspringt Messungen, die mehr als zwei Minuten in der Zukunft liegen.
Liefert die Station einen älteren Messwert, der noch aktuell genug ist, kann die
Integration ihn verwenden.

Ist die API nicht erreichbar oder greift ihr Rate-Limit, behalten die Entitäten ihre letzten
Werte, bis die neueste verwendete Messung 60 Minuten alt ist, danach werden sie nicht
verfügbar. Länger ist es, wenn drei Aktualisierungsintervalle oder das 1,5-Fache des
Höchstalters des Messnetzes (stündliche Messnetze) länger sind. Siehe
[Reparaturen und Fehlersuche](troubleshooting.md).
