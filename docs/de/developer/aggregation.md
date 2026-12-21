<!-- source: c770be5ebbbca3ed26c9164693abaca985febcf2 -->
# Aggregation

`aggregation.py` macht aus den letzten Messungen der gewählten Stationen eine `Estimate`.

```mermaid
flowchart TD
    M[Messwerte der letzten 60 Minuten<br>pro Temperaturstation] --> V[Neueste Messung innerhalb des Höchstalters<br>mit plausibler Temperatur]
    V --> O{4 oder mehr Stationen?}
    O -- ja --> D[Stationen verwerfen, die mehr als 2,5 K<br>vom Median der Temperatur abweichen]
    O -- nein --> U
    D --> U[Verwendete Stationen]
    U --> T[Temperatur, Min, Max: Median]
    U --> DP[Taupunkt pro Station aus T und RH,<br>Median, plus Korrektur]
    V --> P[Luftdruck, Niederschlag, Feinstaub: Median<br>Strahlung, Beleuchtungsstärke: Maximum]
    DP --> H[Luftfeuchte und absolute Feuchte<br>aus Median-T und Taupunkt]
    W[Windstation: neueste gültige Messung] --> Wind[Geschwindigkeit, Böe, Richtungen]
    H --> A[Gefühlte Temperatur]
    Wind --> A
```

## Plausibilität

Eine Messung wird verwendet, wenn sie höchstens `MAX_MEASUREMENT_AGE` alt ist. Werte
außerhalb dieser Bereiche werden verworfen; bleibt nichts übrig, wird die nächstältere
Messung versucht.

| Feld | Bereich |
|---|---|
| Temperatur, Minimum, Maximum | −45 bis 55 °C |
| Luftfeuchte | 1 bis 100 % |
| Luftdruck | 850 bis 1100 hPa |
| Strahlung | 0 bis 1500 W/m² |
| Niederschlagsintensität | 0 bis 150 mm/h |
| Beleuchtungsstärke | 0 bis 200.000 lx |
| PM1, PM2,5, PM10 | 0 bis 1000 µg/m³ |
| Windgeschwindigkeit | 0 bis 60 m/s |
| Böen (3 s, 1 s) | 0 bis 80 m/s |
| Richtungen | 0 bis 360° |

## Ausreißer { #ausreisser }

Ab `OUTLIER_MIN_STATIONS` Stationen werden Stationen, deren Temperatur um mehr als
`OUTLIER_MAX_DEVIATION_K` vom Median abweicht, bei der Temperatur, ihrem Minimum und Maximum
und allem weggelassen, was aus Temperatur und Luftfeuchte berechnet wird. Sie stehen im
Attribut `dropped_outliers`.

Sonne und gespeicherte Wärme verfälschen Temperatur und Luftfeuchte am Sensor, nicht aber die
anderen Werte einer Station. Luftdruck, Niederschlag, Strahlung, Beleuchtungsstärke und
Feinstaub kombinieren deshalb alle Stationen mit aktueller, plausibler Temperatur. Außer den
Wertebereichen oben haben sie keine eigene Prüfung.

Der Filter lässt eine Station nach der anderen weg: Die Station, die am weitesten vom Median
entfernt ist, wird weggelassen und der Median neu berechnet, bis alle verbleibenden Stationen
innerhalb von `OUTLIER_MAX_DEVIATION_K` liegen. Eine weit abweichende Station kann so nicht
den Median verschieben, an dem die anderen gemessen werden.

- Gleich weit entfernte Stationen werden zusammen weggelassen.
- Es wird nie die Hälfte der Stationen oder mehr weggelassen: Ein Schritt, der die Hälfte
  oder mehr weglassen würde, unterbleibt, und `temperature_spread` zeigt die Uneinigkeit.

!!! example "Warum eine nach der anderen"
    Fünf Boxen mit 4,10, 4,41, 7,50, 8,21 und 17,78 °C haben einen Median von 7,50 °C, nach
    oben gezogen von der Box mit 17,78 °C; an ihm gemessen würden auch die beiden kühlen Boxen
    weggelassen. Eine nach der anderen wird nur die Box mit 17,78 °C weggelassen, und die vier
    anderen ergeben 5,96 °C.

Stationen aus einem anderen Messnetz
([openSenseMap-Boxen eines Stadt-Standorts](../networks/opensensemap.md#boxen-an-einem-standort-eines-stadtischen-messnetzes))
werden stattdessen an den eigenen Stationen des Standorts geprüft:

- Ab einer eigenen Station wird eine hinzugefügte Station weggelassen, die mehr als
  `OUTLIER_MAX_DEVIATION_K` vom Median der eigenen Stationen abweicht. Die eigenen Stationen
  werden wie oben untereinander gefiltert, hinzugefügte Stationen können sie also nie
  überstimmen.
- Ohne eigene Messungen werden die hinzugefügten Stationen untereinander gefiltert.
- Die Stationen, die die Prüfung bestehen, zählen gleich.

!!! note "Warum nicht von Anfang an gleich zählen"
    Zwei Stadtstationen mit 10 °C und zwei Boxen mit 13 °C ergäben 11,5 °C ohne einen
    einzigen Ausreißer.

## Luftfeuchte

Relative Feuchte über Stationen mit unterschiedlichen Temperaturen zu mitteln, ist
physikalisch falsch, deshalb rechnet die Integration über den Taupunkt:

1. Taupunkt pro Station aus ihrer Temperatur und Luftfeuchte.
2. Median dieser Taupunkte plus Taupunkt-Korrektur, höchstens die Median-Temperatur.
3. Relative Feuchte aus Median-Temperatur und diesem Taupunkt, höchstens 100 %.
4. `humidity_uncorrected` ist dasselbe ohne Korrektur.

Magnus-Formel über Wasser (Sonntag 1990), `a = 17.62`, `b = 243.12 °C`, `E0 = 6.112 hPa`,
`T` in °C, `RH` in %:

```text
γ   = ln(RH / 100) + a·T / (b + T)
Td  = b·γ / (a − γ)                                  Taupunkt
RH  = 100 · exp(a·Td / (b + Td) − a·T / (b + T))     Luftfeuchte aus Taupunkt
e   = RH / 100 · E0 · exp(a·T / (b + T))             Dampfdruck in hPa
AH  = 216.7 · e / (273.15 + T)                       absolute Feuchte in g/m³
```

## Gefühlte Temperatur

Steadman (1994), wie vom Australian Bureau of Meteorology verwendet, mit der
Windgeschwindigkeit `v` der Windstation in m/s:

```text
AT = T + 0.33·e − 0.70·v − 4.00
```

Sie braucht Luftfeuchte und Wind; ohne Windstation gibt es keine gefühlte Temperatur.

## Strahlung und Wind

- Für die Strahlung zählt das Maximum der Stationen, weil Sensoren im Straßenraum oft
  verschattet sind. Die Zahl der Stationen mit Strahlung wird für den Wetterzustand
  mitgeführt.
- Bei der Beleuchtungsstärke zählt ebenfalls das Maximum der Stationen, die sie melden.
- PM1, PM2,5 und PM10 verwenden jeweils den Median der Stationen, die den Wert melden. Null
  und Werte nahe null fließen ein.
- Wind wird nie gemittelt: Geschwindigkeit, Richtung und Böe kommen von der einen
  Windstation aus dem eigenen Messnetz des Standorts. Die Böe ist die 3-Sekunden-Böe, oder
  die 1-Sekunden-Böe, wenn eine Station nur diese hat.

## Wetterzustand

`weather.py` vergleicht die Strahlung mit der Strahlung bei wolkenlosem Himmel nach
Haurwitz (1945), mit `z` als Sonnenzenitwinkel am Standort:

```text
clear sky = 1098 · cos z · exp(−0.057 / cos z)      W/m²
index     = irradiance / clear sky
```

| Index | Zustand |
|---|---|
| ≥ `SUNNY_MIN_CLEAR_SKY_INDEX` (0,55) | sonnig |
| ≥ `PARTLY_CLOUDY_MIN_CLEAR_SKY_INDEX` (0,25) | teilweise bewölkt |
| darunter | bewölkt |

Unter `MIN_SUN_ELEVATION_DEG` (10°) und mit weniger als `MIN_IRRADIANCE_STATIONS` (3)
Stationen bleibt der Zustand unbekannt. Die Schwellen wurden an der DWD-Sonnenscheindauer in
Mannheim kalibriert (10 Tage in 2026, 10-Minuten-Werte), mit dem Maximum von 4 Stationen im
Straßenraum.
