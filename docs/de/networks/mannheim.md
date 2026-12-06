<!-- source: b97e8bb58ac620d114e1801ae55300ffea2d15d9 -->
# Smart City Mannheim

| | |
|---|---|
| Betreiber | Smart City Mannheim GmbH |
| Messnetz | Stadtklima-Messnetz Mannheim |
| Plattform | Eigene REST-API, [Dokumentation](https://api.smartmannheim.de/doc) |
| Endpunkt | `https://api.smartmannheim.de/climate` |
| Zugriff | Öffentlich, kein Schlüssel |
| Lizenz | dl-de/by-2-0 |
| Quellenangabe | Smart City Mannheim GmbH, dl-de/by-2-0 (opendata.smartmannheim.de) |
| Kartenkacheln | basemap.de |
| Messnetz-ID | `mannheim` |

## Abdeckung

Über 400 Stationen in ganz Mannheim, viele in Straßenschluchten, auf Dächern oder in Parks,
wenige hundert Meter voneinander entfernt. Neben Temperatur und Luftfeuchte: Luftdruck und
Globalstrahlung (neuere Hardware), Wind an einigen Masten, minimale und maximale Temperatur
und Böen. Welche Werte eine Station liefert, ist unterschiedlich.

## Stationskarte

<div class="station-map"></div>

## Daten

- Die API listet Sensormodule; Module im Abstand von höchstens 15 m bilden eine Station.
- Eine Abfrage pro Modul liefert seine letzten 60 Minuten; genutzt wird der neueste gültige
  Wert.
- Standortdaten (Montagezone, Höhe, Local Climate Zone, Stadtteil) liegen der Integration
  bei: [Stationen und Referenzdaten](../developer/reference-data.md).
- Der Stationscode sind die ersten 8 Zeichen des Sensornamens (`0101-046` aus
  `0101-046-21`).

## Limits

Die [Klima-API](https://api.smartmannheim.de/doc) dokumentiert **30 Messwert-Abfragen pro
Stunde und öffentlicher IP-Adresse**. Zusätzlich begrenzt sie kurze Bursts (etwa 5 Abfragen
pro 2 Minuten) und antwortet mit `429` und einem `Retry-After`-Header.

| Maßnahme | Wert |
|---|---|
| Stationsliste | Höchstens einmal am Tag geladen und lokal gespeichert; ist die API nicht erreichbar, wird die gespeicherte Kopie verwendet |
| Messwert-Cache | 9 Minuten, geteilt zwischen allen Standorten |
| Gesendete Abfragen | Höchstens 4 pro 2 Minuten und 30 pro Stunde; übersprungene Stationen werden kurz danach nachgeholt |
| Geplante Abfragen | Höchstens 24 pro Stunde für alle Standorte zusammen, 6 bleiben also für andere Clients frei |
| Nach einer `429` | Keine Abfragen, bis `Retry-After` abgelaufen ist |

Jede Station kostet bei jeder Aktualisierung eine Abfrage: [wie viele Stationen passen](../user/api-limits.md#eine-abfrage-pro-station-mannheim).

## Verwandte Integration

[Smart City Mannheim](https://github.com/smartmannheim/smartmannheim) (Domain
`smartmannheim_klima`) nutzt dieselbe API. Beide laufen parallel, teilen sich aber das
Limit; halte die Zahl der Stationen deshalb in beiden klein.

| | Urban Weather (Stadtklima) | Smart City Mannheim |
|---|---|---|
| Ansatz | Ein Standort, Werte, die ihn am besten abbilden: passende Station oder Kombination mehrerer | Einzelne Sensoren wählen, Werte pro Station |
| Stationswahl | Empfehlung nach Entfernung, Umgebung und Montagehöhe; interaktive Karte | Suche nach Sensorcode oder Straße, Liste nach Entfernung |
| Zusätzliche Werte | Absolute Feuchte, gefühlte Temperatur, Wetter-Entität | Pollenflug, Luftqualität, DWD-Station Mannheim |

## Besonderheiten

- Manche Sensoren melden vertauschte Koordinaten; die Integration tauscht sie zurück (in
  Deutschland ist der Breitengrad größer als der Längengrad).
- Sensoren ohne brauchbare Position werden übersprungen.
- Das Messnetz misst tendenziell zu feucht. Eine
  [Taupunkt-Korrektur](../user/setup.md#stationen-und-einstellungen-andern) von −1,3 K passte
  in einem 31-Tage-Vergleich zur DWD-Station Mannheim.
