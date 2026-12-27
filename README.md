# TracePilot QA

[![TracePilot QA](https://github.com/hosseinAT/tracepilot-qa/actions/workflows/tracepilot.yml/badge.svg)](https://github.com/hosseinAT/tracepilot-qa/actions/workflows/tracepilot.yml)

**Ein Assistent für die Fehlersuche an industriellen Prüfstationen.** Eine Lichtschranke meldet ein Bauteil. Die Kamera liefert kein Bild. Die Frage „Was soll ich bei CAM-104 prüfen?“ führt zum passenden Log, zur fehlgeschlagenen JUnit-Prüfung und zur Arbeitsanweisung für genau diesen Fall.

*An industrial QA assistant for logs, failed tests and runbooks. Hybrid retrieval, a three-agent review process and optional LLM tool calling produce a traceable, extractive answer. All included records are synthetic.*

[Vorführung](#vorführung) · [Daten und Modelle](docs/architecture.md) · [Messergebnisse](docs/evaluation.md) · [Betrieb und Datenschutz](docs/operations.md) · [API-Vertrag](docs/openapi.json)

![Die Analyse verbindet CAM-104 mit RUN-740, drei Originalstellen und fünf Suchtreffern](docs/overview.png)

## Vorführung

**Ohne Installation.** [Interaktive Demo herunterladen](https://github.com/hosseinAT/tracepilot-qa/raw/refs/heads/main/docs/TracePilot-Demo.html) und lokal im Browser öffnen. Die Datei enthält acht gespeicherte Analysen. Im Reiter **Suchqualität** lassen sich die Ergebnisse neuer Fragen mit dem Entwicklungssatz vergleichen.

**Eigene Fragen.** Auf Linux x86-64 mit Docker Compose v2 oder unter Windows mit Docker Desktop und Linux-Containern im Projektverzeichnis ausführen. Beim ersten Start werden Python-Pakete und die geprüften MiniLM-Gewichte geladen.

```bash
docker compose build api
docker compose up --no-build --wait --wait-timeout 240
```

Die [Oberfläche](http://127.0.0.1:8062) und [Swagger UI](http://127.0.0.1:8062/docs) öffnen. Zum Beenden `docker compose down` ausführen. Die Demodatenbank liegt im Arbeitsspeicher. Unter Windows erledigt `Start-Demo.cmd` den Start.

| Beispiel | Was sich prüfen lässt |
| --- | --- |
| Warum fehlt nach dem Trigger das Kamerabild? | Drei Belege zum Lauf RUN-740 und die Wartezeit von 80 ms |
| Was meldet das Log bei NET-421? | Ein unvollständiges Bild durch fehlende Datenpakete |
| Welche Prüfung betrifft CAM-104 und PLC-307? | Rückfrage bei widersprüchlichen Kennungen |
| Wie hoch sind die Stromkosten im Januar? | Ablehnung bei fehlender Grundlage |

## Ablauf

```mermaid
flowchart TD
    Files["JSONL, JUnit XML und Markdown"] --> Clean["Bereinigung und Quellenverweise"]
    Ext["Jira und Confluence · optional"] --> Clean
    Clean --> Store["PostgreSQL · pgvector und Volltextindex"]
    API["FastAPI · OIDC oder lokale Demo"] --> Team["AutoGen · festes Team pro Anfrage"]
    MCP["MCP · lokale QA-Rolle"] --> Team
    Team --> Search["LangChain · Suche und Re-Ranking"]
    Store --> Search
    Search --> Choice{"Eindeutiger Fall?"}
    Choice -->|Nein| Stop["Rückfrage oder keine Antwort"]
    Choice -->|Ja| Analyse["Analyse · read_case"]
    Model["Optionales Sprachmodell"] --> Analyse
    Analyse --> Review["Prüfung der Laufkennung und Belege"]
    Review --> Result["Quellenansicht · Audit und Trace-ID"]
```

Der Standardbetrieb verwendet das mehrsprachige MiniLM-Modell für Embeddings und eine regelbasierte Quellenauswahl. Der optionale Sprachmodellpfad nutzt **Tool Calling und Structured Outputs**. Das Modell priorisiert eine Quelle oder enthält sich. Die Anwendung übernimmt die belegten Aussagen direkt aus den sichtbaren Dokumenten. Ein fehlerhafter Tool-Aufruf kann keine beliebige SQL-Abfrage oder Schreibaktion veranlassen.

| Einstieg in den Code | Funktion |
| --- | --- |
| [Import](tracepilot/ingest.py) und [Konnektoren](tracepilot/connectors.py) | Ereignisse, Assertions, Anleitungen, Ticket- und Seitenauszüge |
| [Datenzugriff](tracepilot/store.py) und [Suche](tracepilot/search.py) | Rollenfilter vor dem Ranking, Kosinusähnlichkeit, Volltextsuche, RRF und fallbezogene Neusortierung |
| [Agenten](tracepilot/agents.py) und [Modellanbindung](tracepilot/llm.py) | Drei AutoGen-Agenten, lokales Modell und Adapter für OpenAI und Azure OpenAI |
| [MCP-Server](tracepilot/mcp_server.py) und [FastAPI](tracepilot/api.py) | Eingeschränkte Werkzeuge, API und Browseransicht |
| [Identitäten](tracepilot/auth.py) und [Telemetrie](tracepilot/telemetry.py) | OIDC-Zugriffstoken, Rollen, Audit und OpenTelemetry |
| [Terraform](infra/azure/main.tf), [Helm](deploy/tracepilot) und [GitLab CI](.gitlab-ci.yml) | Bereitstellungsvorlagen für Azure und Kubernetes einschließlich EKS |

## Messergebnisse

| Versuch mit synthetischen Daten | Ergebnis dieses Laufs |
| --- | --- |
| 54 Entwicklungsfragen | Recall@5 von 0,951 nach Re-Ranking |
| 18 neue Fachfragen | Volltext 0,426 · Vektorsuche 0,630 · hybride Suche 0,648 · Re-Ranking 0,796 |
| Fallauswahl bei den 18 neuen Fragen | 11 richtige Fälle, 5 Rückfragen oder Ablehnungen, 2 falsche Zuordnungen |
| 6 fachfremde Fragen | 6 Antworten zurückgehalten |
| 480 Aufrufe in 12 parallelen Abläufen | p95 von 525 ms im Python-Prozess ohne LLM und HTTP |
| 6 lokale Modelltests | 6 gültige Werkzeugabläufe, 3-mal die bevorzugte Quelle an erster Stelle |

Das [Messprotokoll](docs/evaluation.md) zeigt auch die Fehlfälle. **Belege können aus einem falsch ausgewählten Fall stammen.** Vor einer Entscheidung deshalb immer die Kennung und den Testlauf kontrollieren. Die Anwendung hat keinen Zugriff auf Maschinenfunktionen.

## Nachvollziehen

Für das lokale Sprachmodell, den MCP-Client, den Datenimport, die Cloud-Konfiguration und die Testbefehle gibt es eine [technische Anleitung](docs/operations.md). Die automatisierte Prüfung läuft über [GitHub Actions](https://github.com/hosseinAT/tracepilot-qa/actions). Der Quellcode enthält keine produktiven Zugangsdaten, Kundendokumente oder realen Fertigungsaufnahmen. Die angegebenen Werte beziehen sich ausschließlich auf diesen Demonstrator.
