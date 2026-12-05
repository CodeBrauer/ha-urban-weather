<!-- source: a70ad5ae8230139add0d509d5edb5e5a5735ff32 -->
# Status der Messnetze

Alle sechs Stunden startet ein externer Zeitplaner einen [GitHub-Actions-Workflow](https://github.com/CodeBrauer/ha-urban-weather/actions/workflows/health.yml),
der jedes Messnetz mit dem Code der Integration liest: die Stationsliste und die neuesten
Messwerte einer Stichprobe von Stationen. Karlsruhe wird über einen Proxy des Maintainers
gelesen, weil sein Server den Runnern von GitHub nicht antwortet. Ein Monitor des
Maintainers schlägt Alarm, wenn keine Prüfung durchläuft. Jeder Balken ist ein
Tag und zeigt die schlechteste Prüfung dieses Tages; mit der Maus über einem Balken
siehst du die einzelnen Prüfungen. Der Prozentwert ist der Anteil der Prüfungen der
letzten 30 Tage ohne Störung.

<div id="status-history"
  data-history="https://raw.githubusercontent.com/CodeBrauer/ha-urban-weather/status-data/history.json"
  data-ok="In Betrieb" data-degraded="Veraltete Daten" data-down="Ausfall" data-none="Keine Prüfung" data-outdated="Keine aktuelle Prüfung"
  data-fresh="geprüfte Stationen aktuell" data-updated="Letzte Prüfung"
  data-failed="Der Status konnte nicht geladen werden.">Wird geladen…</div>

| Status | Bedeutung |
|---|---|
| In Betrieb | Die Stationsliste lädt, und mindestens die Hälfte der geprüften Stationen hat einen aktuellen Messwert. |
| Veraltete Daten | Das Messnetz antwortet, aber die meisten geprüften Stationen haben keinen aktuellen Messwert. |
| Ausfall | Die Anfrage schlägt fehl, oder die Integration kann die Antwort nicht mehr lesen, und zwar bei drei Prüfungen im Abstand von einer Minute. |
| Keine aktuelle Prüfung | Die letzte Prüfung ist älter als 12 Stunden: Die Prüfung selbst lief nicht, der Zustand des Messnetzes ist also unbekannt. |

Ein Ausfall hier ist ein Problem der Quelle, nicht deiner Installation. Was die Integration
in der Zwischenzeit tut, steht unter [API-Ausfall oder Rate-Limit](../user/troubleshooting.md#api-ausfall-oder-rate-limit).
