# Installation, Betrieb und Grenzen

## Lokaler Einstieg

Für den schnellsten Einstieg die [Demo](TracePilot-Demo.html) herunterladen und im Browser öffnen. Die HTML-Datei enthält gespeicherte QA-Ansichten ohne Live-Zugriff. Die Docker-Anleitung im [README](../README.md) startet eine vollständige Suche für eigene Fragen. Als Demomodus sind die HTTP-Schnittstelle an Loopback und die Datenbank an ein separates internes Compose-Netz gebunden. Die flüchtige PostgreSQL-Instanz vertraut diesem Netz. Keine weiteren Container daran anschließen. Für einen geteilten Dienst ist eine separate geschützte Datenbank erforderlich.

Für Entwicklung und Tests empfiehlt sich Python 3.12 auf Linux x86-64 mit AVX2, PostgreSQL 17 und verfügbarer Erweiterung `vector`. Modell und Python-Abhängigkeiten werden beim ersten Setup heruntergeladen. Nur eine leere Testdatenbank verwenden. Der Import ersetzt die Beispieldaten des Mandanten `training`.

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-dev.txt
export TRACE_AUTH=demo
export TRACE_DB='postgresql://localhost/tracepilot_test'
export OPENBLAS_NUM_THREADS=1
python -m tracepilot fetch
python -m tracepilot migrate
python -m tracepilot seed
python -m tracepilot ask "Was zeigt RUN-740?"
python -m tracepilot serve
```

Die Beispiel-URI setzt einen lokal berechtigten Datenbankbenutzer voraus. `migrate` legt die Erweiterung und die Tabellen idempotent an. Bei zentral verwalteten Datenbanken aktiviert das Betriebsteam die Erweiterung vorher. Die Rolle für den API-Prozess braucht nur Leserechte auf `tp_source` und Schreibrechte für `tp_audit` einschließlich der zugehörigen Sequenz. Import und Schemaänderungen erfolgen separat.

```bash
curl -sS -H 'Content-Type: application/json' \
  -d '{"question":"Welche Prüfung betrifft CAM-104?"}' \
  http://127.0.0.1:8062/v1/investigate
```

`grounded` kennzeichnet einen Fall mit geprüfter Belegkette. `ambiguous` fordert eine eindeutige Kennung an. `insufficient` meldet fehlende Grundlagen. Die Antwort enthält Quellen, fünf oder weniger Suchtreffer, Bearbeitungsschritte, Trace-ID, Latenz und gegebenenfalls Tokenzahlen. Bei abgewiesenen Eingaben liefert der Dienst eine neutrale Fehlermeldung. Die HTTP-API begrenzt parallele Analysen auf sechs je Prozess.

## Modellpfade

Der Standard `TRACE_PROVIDER=extractive` verarbeitet Fragen ohne Schlüssel für einen Textgenerator. Im lokal getesteten Modellpfad läuft [llama.cpp](https://github.com/ggml-org/llama.cpp) als separater Prozess. Die Datei [Qwen3-0.6B-Q8_0.gguf](https://huggingface.co/Qwen/Qwen3-0.6B-GGUF) aus der offiziellen Modellverteilung separat beziehen. Im Versuch kamen Build b13729 und folgende Prüfsumme zum Einsatz.

```bash
echo "9465e63a22add5354d9bb4b99e90117043c7124007664907259bd16d043bb031  Qwen3-0.6B-Q8_0.gguf" | sha256sum --check
llama-server --host 127.0.0.1 --port 18777 --model Qwen3-0.6B-Q8_0.gguf \
  --alias qwen3 --parallel 1 --ctx-size 4096 --threads 4 --reasoning off --jinja --no-webui --no-warmup
```

Im zweiten Terminal dieselbe virtuelle Umgebung sowie die Einstellungen der Testdatenbank aktivieren und im Projektverzeichnis ausführen.

```bash
export TRACE_PROVIDER=local TRACE_MODEL=qwen3
python -m tracepilot ask "Wie lange wartet die Station bei PLC-307?"
mkdir -p runtime
python -m tracepilot llm-test > runtime/local-model.json
```

Der Modellserver muss für den Python-Prozess unter Loopback erreichbar sein. Die Compose-Demo betreibt keinen zusätzlichen Modellserver. Große Kontexte können beim kleinen Modell zu einem Vertragsfehler führen. Der Quellennachweis bleibt im lokalen Ausweichmodus erhalten.

| Optionaler Provider | Voraussetzungen |
| --- | --- |
| `openai` | `TRACE_ALLOW_EGRESS=yes`, `TRACE_MODEL`, `OPENAI_API_KEY` aus dem Secret Store |
| `azure` | `TRACE_ALLOW_EGRESS=yes`, `TRACE_MODEL` als Deploymentname, `TRACE_AZURE_RESOURCE` als Ressourcenname, berechtigte Entra-Identität |

Für beide Provider `TRACE_PROVIDER` passend setzen. Das Deployment muss Chat Completions mit erzwungenem [Tool Calling](https://developers.openai.com/api/docs/guides/function-calling), deaktivierten parallelen Tools, Temperatur 0 und [Structured Outputs](https://developers.openai.com/api/docs/guides/structured-outputs) unterstützen. Der Azure-Adapter nutzt den [v1-Endpunkt](https://learn.microsoft.com/en-us/azure/ai-foundry/openai/api-version-lifecycle). Endpunktaufbau, Schemata und Verarbeitung wurden mit lokalen Tests und simulierten HTTP-Antworten geprüft. Ein produktiver Modellaufruf in der Cloud steht aus.

## MCP, Import und Quellsysteme

Ein MCP-Client startet den Interpreter der virtuellen Umgebung im Projektordner mit den Argumenten `-m tracepilot mcp`. Die Datenbank-URI und optional `TRACE_ENCODER` sicher an den Prozess übergeben. Stdio verwendet ausschließlich die QA-Rolle für `training`. `python scripts/check_mcp.py` prüft mit einem echten Client alle drei Werkzeuge. Kein offener Netzwerkport ist erforderlich.

`python -m tracepilot index werk-a pfad/zum/export` importiert ein freigegebenes Verzeichnis im Format der [Beispiele](../examples). Erforderlich sind `station.jsonl`, `acceptance.xml`, `runbooks.md` und `issues.json`. Die Fallkennung ist innerhalb des Mandanten eindeutig. Jede Fallkennung hat genau einen aktuellen Ereignis- und Teststand. Historie muss vorab in getrennte Kennungen überführt werden. Der Import aktualisiert vorhandene Schlüssel. Entfernte Quelldateien löschen bestehende Datensätze nicht automatisch.

Die zwei folgenden Aufrufe lesen genau einen genehmigten Eintrag. Sie setzen `ATLASSIAN_SITE` als Hostnamen unter `atlassian.net`, `ATLASSIAN_USER` und `ATLASSIAN_TOKEN` mit minimalen Leserechten voraus. Zugangsdaten über die Prozessumgebung eines geschützten Importjobs zuführen.

```bash
python -m tracepilot sync ticket werk-a CAM-104 QA-420
python -m tracepilot sync page werk-a CAM-104 123456
```

Die Adapter verwenden [Jira REST v3](https://developer.atlassian.com/cloud/jira/platform/rest/v3/api-group-issues/) und [Confluence REST v2](https://developer.atlassian.com/cloud/confluence/rest/v2/api-group-page/). Der Import begrenzt den Text auf 1.400 Zeichen und markiert externe Quellen als `ops`. Die Adapter übernehmen keine individuellen Rechte aus dem Quellsystem. Ein Import verlangt daher vorab die Freigabe für diese Zielgruppe. Geprüft wurden synthetische Antworten mit HTTP-Transporttests.

## Identität, Datenschutz und Nachvollziehbarkeit

- Beim Serverstart gilt standardmäßig `TRACE_AUTH=oidc`. Konfigurieren müssen Betreiber `OIDC_ISSUER`, `OIDC_AUDIENCE`, `OIDC_JWKS` und `AUDIT_KEY` mit wenigstens 32 zufälligen Bytes. Der API-Dienst prüft signierte RS256-Access-Tokens mit den Claims `iss`, `aud`, `iat`, `exp`, `sub`, `org` und `roles`. Die Anmeldung findet bei einem vorgeschalteten SSO-Gateway statt. Der Browser speichert keine Tokens. Für API-Clients gilt `Authorization: Bearer …`.
- `org` stammt aus dem signierten Token. `trace.qa` darf Log, Test und Anleitung sehen. `trace.ops` umfasst zusätzlich interne Quellen. Die Anwendung filtert vor dem Ranking. PostgreSQL Row Level Security ist nicht eingerichtet. Ein direkter Datenbankzugang muss separat abgesichert sein.
- Die [Redaktion](../tracepilot/privacy.py) maskiert definierte E-Mail-, IPv4-, Rufnummern-, Kennungs- und Tokenmuster vor dem Indexieren und vor Modellaufrufen. Freitextnamen und unbekannte Formate können unerkannt bleiben. In die Demo gehören nur synthetische Inhalte. An externe Sprachmodelle gelangen bei Aktivierung die bereinigte Frage, die technische Kennung und höchstens drei kurze Belege. Interne Ticket- und Seitentexte sind vom Modellkontext ausgeschlossen.
- Der Audit-Eintrag nennt Mandant, pseudonymen Akteur, Rolle, Entscheidung, technische Quellenschlüssel, Laufzeit und Trace-ID. `python -m tracepilot prune` entfernt Audit-Einträge älter als 30 Tage. Der Befehl muss für einen regelmäßigen Betrieb separat geplant werden. Importdaten, Sicherungen und Trace-Speicher brauchen ein eigenes Löschkonzept.
- [OpenTelemetry](https://opentelemetry.io/docs/languages/python/instrumentation/) erzeugt einen übergeordneten Span und je einen Span pro Agent. Ein OTLP-HTTP-Collector ist über `OTEL_EXPORTER_OTLP_ENDPOINT` optional. Ohne Endpunkt gibt es keinen Export durch die Anwendung. Kein Frageninhalt wird als Span-Attribut gesetzt. Den Exporter vor einem realen Einsatz mit den verwendeten SDKs prüfen.
- Musterfilter und Rollen allein belegen keine DSGVO-Konformität. Vor realer Nutzung müssen unter anderem Zweck, Rechtsgrundlage, Datenminimierung, Auftragsverarbeitung, Empfänger, Speicherfristen und Rechte der Betroffenen geprüft werden. Keine automatische Anlagensteuerung oder Freigabeentscheidung.

## Bereitstellung

[Terraform](../infra/azure) erwartet eine vorhandene Ressourcengruppe, eine konfigurierte Azure-Subscription und vorregistrierte Ressourcenanbieter. `scripts/infra.sh` führt statische Prüfungen aus. Der erste genehmigte Rollout ohne `release_digest` erstellt Container Registry, dedizierten Key Vault, Managed Identity und Container-Apps-Umgebung. Vor der zweiten Stufe das Image veröffentlichen, die Secrets `database-url` und `audit-key` außerhalb des Terraform-States anlegen, die Datenbank migrieren und indexieren. Erst mit dem Image-Digest entsteht die interne App. Der Vault ist ausschließlich für diesen Dienst vorgesehen. Der aktivierte Löschschutz kann die Wiederverwendung des Namens verzögern. Das optionale Azure-OpenAI-Deployment und dessen Rollenzuweisung liegen außerhalb der Vorlage.

Das [Helm-Chart](../deploy/tracepilot) ist für ein vorhandenes Kubernetes-Cluster einschließlich [EKS](https://docs.aws.amazon.com/eks/latest/userguide/helm.html) ausgelegt. Ein bestehendes Secret mit den beiden genannten Schlüsseln, ein abrufbares Image mit Digest, die OIDC-Werte, PostgreSQL mit pgvector und ein internes Gateway werden vorausgesetzt. Die Beispielwerte unter `deploy/ci-values.yaml` sind ausschließlich für `helm lint` und `helm template` bestimmt. Die Vorlage enthält keinen öffentlichen Ingress.

## Reproduzieren

```bash
bash scripts/verify.sh
python -m playwright install --with-deps --only-shell chromium
python scripts/browser.py
python -m tracepilot load >runtime/load.json
bash scripts/infra.sh
```

GitHub Actions prüft bei Änderungen den Python-Code, das API-Schema, Prompt-Regressionen, PostgreSQL, MCP, Browser, Docker, Helm und Terraform. Die GitLab-Vorlage setzt einen isolierten Runner mit Service-Containern und Unterstützung für Rootless BuildKit voraus. Sie erzeugt im Hauptzweig ein OCI-Archiv. Es gibt keine automatische Veröffentlichung von Images oder Ressourcen in einem Cloud-Konto. Die GitLab-Vorlage wurde lokal als YAML eingelesen. Ein GitLab-Runner, Live-SSO, Azure-Ressourcen, EKS und externe Kundensysteme waren nicht Teil des Testaufbaus.
