<!-- source: f39e768e3bb9e07ab9cb6e3f0aaef3152da77d0c -->
# Netatmo Weathermap

!!! warning "Experimentell"
    Netatmo hat niedrigere Abfragelimits ab März 2027 angekündigt. Stationen können zeitweise
    fehlen, und Optionen und Verhalten können sich in jeder Version ändern oder wegfallen.

| | |
|---|---|
| Betreiber | [Netatmo](https://www.netatmo.com). Die Stationen gehören Privatpersonen |
| Messnetz | [Netatmo Weathermap](https://weathermap.netatmo.com/), Crowdsourcing, an keine Stadt gebunden |
| Plattform | Netatmo-Connect-API ([Dokumentation](https://dev.netatmo.com/apidocumentation/weather)) |
| Endpunkt | `https://api.netatmo.com/api/getpublicdata` |
| Zugriff | Eigene Zugangsdaten: ein kostenloses Netatmo-Konto mit eigener App |
| Lizenz | [API-Bedingungen von Netatmo](https://dev.netatmo.com/legal): private, nicht kommerzielle Nutzung, keine Weitergabe der Daten |
| Quellenangabe | Netatmo Weathermap (weathermap.netatmo.com) |
| Kartenkacheln | OpenStreetMap |
| Messnetz-ID | `netatmo` |

## Abdeckung

Private Wetterstationen weltweit, deren Besitzer sie auf der Weathermap teilen. Prüfe dort, ob
Stationen in deiner Nähe liegen. Die Integration liest Temperatur und Luftfeuchte.

Eine Stationskarte gibt es hier nicht: Die Bedingungen erlauben keine Weitergabe der Daten.

## Einrichten

Die Integration liest die Weathermap mit dem Konto der
[Netatmo-Integration](https://www.home-assistant.io/integrations/netatmo/) von Home Assistant.
Ein Netatmo-Gerät brauchst du nicht.

1. Lege auf [dev.netatmo.com](https://dev.netatmo.com/apps/createanapp#form) mit deinem
   Netatmo-Konto eine App an. Client-ID und Client-Secret werden nach dem Speichern angezeigt.
2. Richte die Netatmo-Integration in Home Assistant mit diesen Zugangsdaten ein. Eine
   Verknüpfung über Home Assistant Cloud funktioniert nicht.
3. Füge in Urban Weather einen Standort hinzu und wähle *Netatmo Weathermap* als Messnetz. Das
   Laden der Stationen dauert etwa eine halbe Minute.

Der Schritt „Messnetz“ bietet Netatmo immer an, ohne Entfernung: Seine Stationen werden erst
abgefragt, wenn du es auswählst.

Fehlt das Konto später, sagt ein [Reparaturhinweis](../user/troubleshooting.md#reparaturhinweise),
was zu tun ist. Die Standorte laufen danach von selbst weiter.

## Crowdsourcing

[So wird ein Messwert geprüft](../user/stations.md#so-wird-ein-messwert-gepruft)

Wo die Besitzer ihre Module aufstellen, prüft niemand: Eines in der Sonne oder im Haus kann
mehr als 10 °C zu warm messen. Deshalb:

- Netatmo ist nie vorausgewählt; die Einrichtung kennzeichnet es als *Crowdsourcing*.
- Empfohlen werden immer die 4 nächsten Stationen, auch wenn eine sehr nah liegt. Ab 4 lässt
  der [Ausreißerfilter](../developer/aggregation.md) Stationen weit weg vom Median weg.
- Wähle möglichst 4 oder mehr Stationen, am besten ein paar zusätzlich: Stationen verstummen
  manchmal stundenlang, und mit weniger als 4 Messwerten greift der Filter nicht.

Netatmo-Stationen lassen sich nicht zu einem Standort eines städtischen Messnetzes hinzufügen.

## Daten

- Standorte in der Nähe teilen sich ein Gebiet von etwa 15 × 15 km, wie bei
  [openSenseMap](opensensemap.md#daten).
- Für ein großes Gebiet dünnt Netatmo seine Antwort aus. Die Stationsliste braucht deshalb
  5 Abfragen: vier Felder von etwa 4 km um die Mitte des Gebiets und eine für das ganze
  Gebiet. Weiter außen wird nicht jede Station gefunden.
- Messwerte kommen aus einem Feld um die gewählten Stationen des Gebiets. Liegen sie mehr als
  etwa 4 km auseinander, sind es bis zu 3 Felder (`MAX_BOXES`).
- Die Abfragen enthalten nur diese Felder, nicht deinen Ort.
- Der `station_code` einer Station ist ihre Netatmo-ID, der Name der Ort, den Netatmo angibt.
- Stationen fehlen in der Antwort manchmal stundenlang. Die Liste behält sie 3 Tage.
- Keine Standortdaten: [Empfehlung nach Entfernung](../user/stations.md#messnetze-ohne-standortdaten).

## Limits

Netatmo erlaubt einer App mit einem Nutzer 2 Abfragen pro 10 Sekunden und 500 pro Stunde
([Richtlinie](https://dev.netatmo.com/guideline)). Die Netatmo-Integration von Home Assistant
nutzt dasselbe Kontingent.

| Maßnahme | Wert |
|---|---|
| Gesendete Abfragen | Höchstens 2 pro 10 Sekunden und 40 pro Stunde für das ganze Konto, egal wie viele Standorte |
| Stationsliste | Einmal am Tag pro Gebiet mit 5 Abfragen aktualisiert und lokal gespeichert |
| Messwert-Cache | 9 Minuten, gemeinsam für alle Standorte eines Gebiets |
| Geplante Messwert-Abfragen | Höchstens 18 pro Stunde für alle Standorte eines Gebiets zusammen: bis zu 3 pro Aktualisierung, im kürzesten Aktualisierungsintervall |

!!! note "Niedrigere Limits ab März 2027"
    Netatmo hat ab dem 1. März 2027 niedrigere Limits angekündigt, ohne eine Zahl zu nennen;
    im Gespräch sind etwa 100 Abfragen pro Stunde. Mit mehreren Netatmo-Geräten braucht die
    Netatmo-Integration allein womöglich schon so viele.

## Besonderheiten

- Abfragen schlagen ab und zu fehl (HTTP 503 oder 500). Die Integration wiederholt sie bis zu
  3-mal, behält dann die letzten Werte und wartet auf die nächste Aktualisierung.
- Der Luftdruck fällt weg: Netatmo rechnet ihn auf Meereshöhe um, die anderen Messnetze
  liefern den Luftdruck an der Station.
- Wind und Regen werden nicht gelesen.
