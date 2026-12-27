# Vom Prüflauf zur Antwort

## Ein konkreter Fall

Im [Ereignisprotokoll](../examples/station.jsonl) meldet die Bildaufnahme um 07:10:12, dass innerhalb von 80 ms kein Frame ankam. Der [JUnit-Bericht](../examples/acceptance.xml) erwartet ein Bild. Die [Anleitung](../examples/runbooks.md) empfiehlt, Triggerflanke und Zeitstempel im gespeicherten Signal zu vergleichen. Alle drei Einträge tragen CAM-104. Ereignis und Test gehören zu RUN-740.

Der Befund belegt eine fehlende Aufnahme. Die tatsächliche Ursache bleibt offen. Ein Hinweis im internen Ticket ist der Rolle `ops` vorbehalten. Der QA-Zugang darf ihn weder in der Trefferliste noch in einem Modellkontext sehen.

## Datenmodell und Suchverfahren

1. **Import.** Pro Fall entstehen einzelne, zitierbare Einheiten für Log, fehlgeschlagene Assertion, Anleitung und Ticket. Relevante Metadaten sind Kennung, Typ, Testlauf, genaue Fundstelle und Zugriffsgruppe. Bei abweichenden Laufkennungen bricht der lokale Import ab. Ein Upsert ist pro Mandant und Quellenschlüssel eindeutig.
2. **Embeddings.** [Multilingual MiniLM](https://huggingface.co/sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2) läuft lokal mit ONNX Runtime. Bis zu 128 Tokens gehen in das maskierte Mean Pooling ein. Die 384-dimensionalen Vektoren werden L2-normalisiert. Die [Prüfsummen](../tracepilot/encoder.py) gehören zu einer festen Modellrevision. Die Gewichte sind kein Bestandteil des Repositorys.
3. **Zwei Suchwege.** PostgreSQL berechnet die Kosinusähnlichkeit mit [pgvector](https://github.com/pgvector/pgvector) und bewertet lexikalische Treffer im deutschen und einfachen Volltextindex. Beide Abfragen grenzen Mandant und Berechtigungen vor der Rangbildung ein. Eine gemeinsame Lesetransaktion verwendet `REPEATABLE READ`. Für diesen kleinen Korpus genügen zwei Listen mit je höchstens 32 Kandidaten und eine exakte Vektorsuche.
4. **Rangfusion.** Jede vorhandene Rangposition r steuert 1 / (24 + r) bei. Die Positionen beginnen bei 1. Ein Dokument außerhalb einer Liste erhält aus ihr keinen Beitrag.
5. **Re-Ranking.** Der Einzelwert gewichtet Kosinusähnlichkeit, Rangfusion und Wortüberschneidung mit 0,69, 3,1 und 0,17. Je Fall werden das beste Dokument, der Mittelwert der drei besten und die Treffer im [Fachwortschatz](../tracepilot/vocabulary.json) kombiniert. Exakte Kennungen erhalten Vorrang. Der endgültige Wert besteht zu 43 Prozent aus dem Dokumentwert und zu 57 Prozent aus dem Fallwert. Die Gewichte sind Heuristiken. Der Fachwortschatz gilt nur für den synthetischen Trainingsmandanten.
6. **Entscheidung.** Eine unbekannte Kennung verhindert die Antwort. Mehrere verschiedene Fallkennungen führen zur Rückfrage. Ohne Kennung wirken Ähnlichkeit, lexikalische Unterstützung und der Abstand zum nächstbesten anderen Fall als Schranken. [Grenzen und Code](../tracepilot/search.py).
7. **Nachladen.** Die Fallabfrage lädt höchstens 16 freigegebene Einträge. Der Prüfer fordert die gefundene Originalstelle, einen Log- und einen Testbeleg zum selben Lauf sowie die zugehörige Anleitung. Die Kennung schützt vor einer Vermischung von Fällen. Auch eine vollständige Belegkette kann inhaltlich zur falschen Frage gehören.

## Zusammenarbeit der Agenten

[LangChain](https://docs.langchain.com/oss/python/langchain/retrieval) verbindet Bereinigung, Datenbankabfrage und Ranking. [AutoGen](https://microsoft.github.io/autogen/stable/user-guide/agentchat-user-guide/custom-agents.html) steuert drei spezialisierte Agenten in fester Reihenfolge. Eine Sitzung gehört genau einer Anfrage. Die Agentennachrichten enthalten die Übergabeentscheidung, die freigegebenen Objekte liegen im Sitzungskontext. Die Rolle des Vorgängers wird geprüft. Ein Lauf endet nach höchstens drei Agentenzügen.

Der erste optionale Modellaufruf akzeptiert ausschließlich `read_case` für genau eine bereits ermittelte Kennung. Der Server prüft Name, Argumente und Anzahl vor der Ausführung. Beim zweiten Modellaufruf sind `log`, `test`, `guide` und `insufficient` gültige Entscheidungen. Der Text der Antwort bleibt extraktiv. Das Verfahren ist für Priorisierung und nachvollziehbare Triage gedacht. Es generiert keine freien Reparaturvorschläge.

Bei ungültigem Modellformat oder einem Fehler des Modellclients zeigt die Anwendung die lokale Quellenauswahl mit Kennzeichnung `fallback`. Eine explizite Modellentscheidung `insufficient` bleibt dagegen eine Ablehnung. Bei einem Fehler in der Grundkonfiguration oder Datenbank gibt die API einen Fehler zurück.

## Datenfluss prüfen

Die drei Methoden des lokalen [MCP-Servers](https://github.com/modelcontextprotocol/python-sdk) können auch getrennt eingesetzt werden. `search_evidence` liefert Treffer, `read_case` lädt die zugänglichen Fundstellen, `investigate_failure` startet das Agententeam. Der vom Modell aufgerufene Vertrag `read_case` und das MCP-Werkzeug verwenden dieselbe autorisierte Datenbankabfrage. Das Agententeam arbeitet im eigenen Prozess. Die Stdio-Verbindung dient externen MCP-Clients.
