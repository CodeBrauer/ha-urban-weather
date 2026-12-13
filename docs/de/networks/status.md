<!-- source: f2e3418db4ad6e196d4a24634b52e43b53c79311 -->
# Status der Messnetze

Jede Stunde startet ein externer Zeitplaner einen [Workflow](https://github.com/CodeBrauer/ha-urban-weather/actions/workflows/health.yml),
der die Stationsliste jedes Messnetzes und eine Stichprobe von Messwerten liest. Karlsruhe
wird über einen Proxy des Maintainers gelesen, weil sein Server den Runnern von GitHub nicht
antwortet; ein Monitor alarmiert den Maintainer, wenn keine Prüfung durchläuft. Jeder Balken
umfasst 6 Stunden und zeigt seine schlechteste Prüfung; fahr mit der Maus über einen Balken
oder tippe ihn an, um die Prüfungen dahinter zu sehen. Der Prozentwert ist der Anteil der
Prüfungen ohne Störung im gezeigten Zeitraum.

<div id="status-history"
  data-history="https://raw.githubusercontent.com/CodeBrauer/ha-urban-weather/status-data/history.json"
  data-ok="In Betrieb" data-degraded="Veraltete Daten" data-down="Ausfall" data-none="Keine Prüfung" data-outdated="Keine aktuelle Prüfung"
  data-fresh="geprüfte Stationen aktuell" data-updated="Letzte Prüfung"
  data-checks="{ok} von {total} Prüfungen in Betrieb" data-start="vor {days} Tagen" data-end="Jetzt"
  data-uptime="{percent} % in Betrieb"
  data-failed="Der Status konnte nicht geladen werden.">Wird geladen…</div>

| Status | Bedeutung |
|---|---|
| In Betrieb | Die Stationsliste lädt, und mindestens die Hälfte der geprüften Stationen hat einen aktuellen Messwert. |
| Veraltete Daten | Das Messnetz antwortet, aber die meisten geprüften Stationen haben keinen aktuellen Messwert. |
| Ausfall | Die Anfrage schlägt fehl, oder die Integration kann die Antwort nicht mehr lesen, und zwar bei drei Prüfungen im Abstand von einer Minute. |
| Keine aktuelle Prüfung | Die letzte Prüfung ist älter als 2 Stunden: Die Prüfung selbst lief nicht, der Zustand des Messnetzes ist also unbekannt. |

Ein Ausfall hier ist ein Problem der Quelle, nicht deiner Installation:
[was die Integration in der Zwischenzeit tut](../user/troubleshooting.md#api-ausfall-oder-rate-limit).
