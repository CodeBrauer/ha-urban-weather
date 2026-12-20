<!-- source: ee64d37a91232daac4bc396b966d2ec260b7c47b -->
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
| Gesendete Abfragen | Höchstens 4 pro 2 Minuten und standardmäßig 30 pro Stunde. Übersprungene Stationen werden kurz danach nachgeholt. |
| Geplante Abfragen | Standardmäßig 28 pro Stunde für alle Standorte zusammen, 2 bleiben für andere Clients frei |
| Nach einer `429` | Keine Abfragen, bis `Retry-After` abgelaufen ist |

Ein Standort mit mehr als 4 Sensoren (Stationen plus Wind) wird in Schritten im Abstand von
2 Minuten abgefragt. Das Intervall beginnt nach dem letzten Schritt neu, mit 5 bis 8
Sensoren kommen neue Werte also etwa alle 17 statt 15 Minuten.

Jede Station kostet bei jeder Aktualisierung eine Abfrage: [wie viele Stationen passen](../user/api-limits.md#eine-abfrage-pro-station-mannheim).

Unter *Konfigurieren* kannst du mit **Abfragelimit aufheben** das Stundenbudget für
alle Mannheimer Standorte überschreiten und je Standort bis zu 15 Stationen wählen.
Neue Standorte starten weiterhin mit 15 Minuten. Das Kurzzeitlimit und die Pause nach
einem `429` bleiben bestehen. Das API-Limit überschreitest du auf eigene Verantwortung.
Um das Limit wieder einzuschalten, wähle pro aktiviertem Standort höchstens 6 Stationen
und plane für alle zusammen höchstens 28 Abfragen pro Stunde.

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
