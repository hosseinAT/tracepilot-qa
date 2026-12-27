# Messprotokoll

Die folgenden Zahlen stammen aus dem beigefügten synthetischen Korpus. Die Versuche messen die Suche, die Zuordnung eines Falls und die Priorisierung einer Quelle getrennt. Es gibt keine Hochrechnung auf eine reale Fertigungslinie.

## Aufteilung

18 Störungen mit je vier Fundstellen ergeben 72 Einträge. Die Rolle QA sieht pro Störung genau drei positive Belege und insgesamt 54 Dokumente. Die internen Ticketnotizen sind nur für den Betrieb freigegeben. Für den [Entwicklungssatz](../benchmarks/questions.json) gibt es je eine deutsche und englische Umschreibung und eine Frage mit Kennung. Der Wortschatz und die Entscheidungsschwellen wurden an diesen Fällen entwickelt.

[Neue Fragen](../benchmarks/challenge.json) enthalten 18 weitere Umschreibungen ohne Fehlercode und sechs fachfremde Fragen. Diese Formulierungen entstanden nach Festlegung der Suche. Sie verwenden dieselben Störungsarten und stammen aus derselben Projektentwicklung. Eine unabhängige Prüfung an fremden Anlagen oder neuen Fehlerklassen bleibt offen.

## Suchverfahren

Recall@5 ist die Zahl der richtigen Quellen unter den ersten fünf Treffern geteilt durch drei, gemittelt über alle beantwortbaren Fragen. MRR mittelt den Kehrwert der ersten relevanten Rangposition. Ein fehlender Treffer trägt null bei. Die Rechnung erfolgt vor dem Nachladen der Belegkette. Der vierte Vergleichsschritt verwendet fallbezogene Merkmale samt Fachwortschatz. Alle Verfahren durchsuchen den gleichen Index.

| Methode | Recall@5 Entwicklung | Recall@5 neue Fachfragen | MRR neue Fachfragen |
| --- | ---: | ---: | ---: |
| Volltext | 0,6667 | 0,4259 | 0,6528 |
| Vektoren | 0,5556 | 0,6296 | 0,7427 |
| Reciprocal Rank Fusion | 0,7716 | 0,6481 | 0,7840 |
| Re-Ranking | 0,9506 | 0,7963 | 0,8093 |

[Alle Einzelergebnisse](../benchmarks/results.json) · [Berechnung](../tracepilot/evaluation.py)

## Fallauswahl und Gegenbeispiele

Bei den 54 Entwicklungsfragen findet die Anwendung 51 richtige Fälle und enthält sich dreimal. Bei 18 neuen Fachfragen bleiben elf richtige Zuordnungen, fünf Rückfragen oder Ablehnungen und zwei falsche Fälle. Die sechs fachfremden Fragen erhalten keine Fallzuordnung.

| Eingabe | Erwartet | Ermittelt | Beobachtung |
| --- | --- | --- | --- |
| Der Eingangspuls ist da, aber die Aufnahme kommt nie an. Was prüft man? | CAM-104 | CAM-139 | Fehlende und doppelte Aufnahme teilen viele Begriffe. Die Bedeutung der Verneinung geht verloren. |
| Was verraten die Lücken in der UDP-Sequenz über das Kamerabild? | NET-421 | CAM-104 | Der Bildbezug überwiegt gegenüber der Paketdiagnose. |

Die Prüfung der Belege verhindert keine inhaltlich falsche Fallauswahl. Vor einem Einsatz wären eine gezielte Gegenprobe für widersprüchliche Symptome und eine Kalibrierung an unabhängig beschrifteten Fragen aus mehreren Anlagen erforderlich. Die Dokumente dienen der Diagnose. Ein Bediener entscheidet über weitere Schritte.

## Zeitmessung und Modelltest

- [Simulierter Lasttest](../benchmarks/load.json). Zwölf parallele Python-Abläufe bearbeiten je 40 Aufgaben. Der gesamte Versuch dauert 13,19 Sekunden. Der Median beträgt 305,37 ms und p95 beträgt 525,39 ms. Der Timer umfasst Agenten, Embedding, Datenbank und Audit. 454 Zuordnungen stimmen, 26 bleiben offen. Die Eingaben wiederholen sich. Ohne HTTP, externes Modell und menschliche Teilnehmer ist dies ein lokaler Lasttest.
- [Sprachmodell](../benchmarks/local-model.json). Das lokale Qwen3-0.6B-Modell im Format Q8_0 bearbeitet sechs Fragen mit Kennung. Pro Frage erfolgen zwei Aufrufe. Alle sechs Werkzeugabläufe erfüllen den Vertrag. In drei Fällen priorisiert das Modell die vorab bevorzugte Quelle. Bei CAM-104 und OCR-627 steht beispielsweise das Testergebnis vor der gewünschten Anleitung. Die anderen Belege bleiben sichtbar. Die beobachtete p95-Latenz von 5,69 s entspricht bei nur sechs Stichproben dem Maximum. Der Timer endet vor dem Audit. Der Wert erlaubt keinen direkten Vergleich mit dem Lasttest.
- **Kosten.** Die Rohdaten führen die vom lokalen Modellserver gemeldeten Tokens je Frage auf. Es gibt keine abgerechneten Cloud-Aufrufe und keinen Beleg für eine Einsparung. Preis, Modell, Eingabe- und Ausgabetokens sowie ein vergleichbarer Ausgangsbetrieb wären dafür erforderlich.

Die Einzelheiten stehen in der [Anleitung](operations.md). Ergebnisse können mit CPU, Parallelität und Modellserver variieren. Die aufgezeichneten Vergleichswerte bleiben versionsgebunden. Ein neuer Lauf schreibt in `runtime/`.
