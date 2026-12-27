<!-- source: e300771571ba3ad71df3904ba0e56b0da8404b41 -->
# Felder

Ein Netz ordnet seine eigenen Feldnamen den `Field`-Werten der Integration (`const.py`) zu,
in den `fields` seines `Network`. Einheiten, Entitäten und Kombinationsregeln unten gelten
für jedes Netz, damit alle einen Wert gleich abbilden.

## Regeln

- Der Provider liefert die Einheit der Tabelle und rechnet um, wenn das Netz eine andere
  nutzt (z. B. kPa oder Pa in hPa).
- Ein Sensor wird nur angelegt, wenn eine der gewählten Stationen seinen Wert misst.
- Ein geplanter Wert bekommt sein `Field`-Mitglied, seinen Plausibilitätsbereich und seinen
  Sensor mit dem ersten Netz, das ihn liefert, nach dieser Seite.
- Ein Feld bekommt einen Namen für die Karte (`station_value` in `strings.json`) und einen
  kurzen für die Stationsliste (`station_value_short`) oder gehört zu `UNNAMED_FIELDS`. Die
  Seitenleiste der Karte zeigt den Namen, sofern `VALUE_ICONS` in `map.js` kein Symbol hat.
- Werte ohne Home-Assistant-Geräteklasse für ihre Einheit (z. B. NOx, UV-Intensität) sind
  nicht geplant.

## Aktuelle Felder

| `Field` | Einheit | Entität (Geräteklasse) | Kombiniert |
|---|---|---|---|
| `TEMPERATURE` | °C | Temperatur (`temperature`) | Median |
| `MIN_TEMPERATURE`, `MAX_TEMPERATURE` | °C | Temperatur Minimum, Maximum (`temperature`) | Median |
| `HUMIDITY` | % | Luftfeuchtigkeit (`humidity`) | Über den Taupunkt |
| `DEW_POINT` | °C | Keine, der Taupunkt wird aus Temperatur und Luftfeuchtigkeit berechnet | Nicht genutzt |
| `PRESSURE` | hPa | Luftdruck (`atmospheric_pressure`) | Median |
| `IRRADIANCE` | W/m² | Globalstrahlung (`irradiance`) | Maximum |
| `PRECIPITATION` | mm/h | Niederschlagsintensität (`precipitation_intensity`) | Median |
| `ILLUMINANCE` | lx | Beleuchtungsstärke (`illuminance`) | Maximum |
| `PM1` | µg/m³ | PM1 (`pm1`) | Median |
| `PM25` | µg/m³ | PM2,5 (`pm25`) | Median |
| `PM10` | µg/m³ | PM10 (`pm10`) | Median |
| `WIND_SPEED` | m/s | Windgeschwindigkeit (`wind_speed`) | Windstation |
| `WIND_GUST`, `WIND_GUST_1S` | m/s | Windböe (`wind_speed`) | Windstation |
| `WIND_DIRECTION`, `WIND_GUST_DIRECTION` | ° | Windrichtung, Böenrichtung (`wind_direction`) | Windstation |

Kombination, Plausibilitätsbereiche und berechnete Werte: [Aggregation](aggregation.md).

## Geplante Felder

| `Field` | Einheit | Entität (Geräteklasse) | Kombiniert | Geplant mit |
|---|---|---|---|---|
| `NITROGEN_DIOXIDE` | µg/m³ | Stickstoffdioxid (`nitrogen_dioxide`) | Median | Wien (MA 22) |
| `OZONE` | µg/m³ | Ozon (`ozone`), auch an der Wetter-Entität | Median | Wien (MA 22) |
| `SULPHUR_DIOXIDE` | µg/m³ | Schwefeldioxid (`sulphur_dioxide`) | Median | Wien (MA 22) |
| `CARBON_MONOXIDE` | mg/m³ | Kohlenmonoxid (`carbon_monoxide`) | Median | Wien (MA 22) |

- **Gasförmige Schadstoffe** liefert noch kein Netzwerk. GeoSphere Austria, die Quelle für
  Wien, misst nur Wetterwerte; das Luftmessnetz der Stadt Wien (MA 22) wäre eine zweite
  Quelle.
- **Niederschlag** ist eine Intensität, keine Menge pro Intervall, weil Netze über
  verschiedene Intervalle melden: Der Niederschlag der letzten Stunde in mm ist die mittlere
  Intensität in mm/h, eine Menge pro 5 Minuten wird mit 12 multipliziert.
- **Beleuchtungsstärke** nutzt wie die Globalstrahlung das Maximum, weil Sensoren oft
  verschattet sind.
- **Luftschadstoffe** nutzen den Median der gewählten Stationen, die den Wert messen. Die
  Werte an Verkehrsstationen und im Hintergrund unterscheiden sich stark; die Stationen
  werden nicht nach Lage gefiltert, du wählst sie aus.
- **Günstige Feinstaubsensoren** messen bei hoher Luftfeuchtigkeit zu hoch. Eine Korrektur
  gibt es noch nicht.
- Ein Luftqualitätsindex wird nicht berechnet.
