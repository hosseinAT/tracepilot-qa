"use strict";
const $ = (id) => document.getElementById(id);
const make = (tag, text, cls) => {
  const x = document.createElement(tag);
  if (text != null) x.textContent = text;
  if (cls) x.className = cls;
  return x;
};
const show = (id, text) => {
  $(id).textContent = text;
};
const labels = {
  log: "Ereignisprotokoll",
  test: "JUnit-Test",
  guide: "Prüfanleitung",
  ticket: "Jira",
  page: "Confluence",
};
const kinds = {
  log: "Beobachtung",
  test: "Prüfergebnis",
  guide: "Nächster Prüfschritt",
  ticket: "Ticket",
  page: "Dokumentation",
};
const offline = !!window.SNAPSHOT;
let data,
  answer,
  active = -1,
  ticket = 0;
function selectSource(src) {
  show("sourceTitle", src.title);
  show("loc", src.locator);
  show("quote", src.text);
  for (const el of document.querySelectorAll("[data-id]")) {
    el.classList.toggle("active", el.dataset.id === src.key);
    el.setAttribute("aria-pressed", String(el.dataset.id === src.key));
  }
}
function sourceButton(doc, css) {
  const button = make("button", null, css);
  button.dataset.id = doc.key;
  button.onclick = () => selectSource(doc);
  return button;
}
function render(result) {
  answer = result;
  $("answer").hidden = false;
  $("export").disabled = false;
  const ok = result.state === "grounded";
  show(
    "state",
    ok
      ? "Belege verknüpft"
      : result.state === "ambiguous"
        ? "Rückfrage nötig"
        : "Kein Beleg",
  );
  $("state").classList.toggle("warn", !ok);
  show("title", result.headline);
  show("code", result.case || "");
  show("run", result.citations.find((d) => d.run)?.run || "");
  show(
    "help",
    ok
      ? ""
      : result.hits.length
        ? "Die Suchtreffer reichen für eine eindeutige Antwort nicht aus."
        : "Prüfe die Kennung oder wähle einen anderen Fall.",
  );
  $("evidence").replaceChildren();
  result.citations.forEach((doc, i) => {
    const b = sourceButton(doc, "snippet"),
      t = make("span");
    t.append(make("b", kinds[doc.kind]), make("em", doc.text));
    b.append(make("span", "0" + (i + 1)), t, make("span", "›"));
    $("evidence").append(b);
  });
  const engines = {
    extractive: "Lokale Quellenauswahl",
    local: "Lokales Sprachmodell",
    openai: "OpenAI",
    azure: "Azure OpenAI",
    fallback: "Lokale Ausweichlogik",
  };
  show(
    "engine",
    engines[result.engine] + " · " + result.citations.length + " Belege",
  );
  show(
    "latency",
    Math.round(result.latency_ms) + " ms" + (offline ? " im Testlauf" : ""),
  );
  $("ranking").replaceChildren();
  result.hits.forEach((hit, i) => {
    const d = hit.source,
      r = sourceButton(d, "rank");
    r.append(
      make("span", String(i + 1).padStart(2, "0")),
      make("span", labels[d.kind] + " · " + d.case),
      make("small", hit.score.toFixed(3).replace(".", ",")),
    );
    $("ranking").append(r);
  });
  const focus = result.citations[0] || result.hits[0]?.source;
  if (focus) selectSource(focus);
  else {
    show("sourceTitle", "Keine Quelle");
    show("loc", "");
    show("quote", "Keine passenden Daten gefunden.");
  }
  show(
    "hint",
    result.hits.length
      ? "Rangwerte dienen dem Vergleich. Sie sind keine Wahrscheinlichkeiten."
      : "",
  );
  $("actions").replaceChildren(...result.actions.map((x) => make("li", x)));
  show("trace", result.trace_id);
}
async function run(index = -1) {
  const token = ++ticket;
  if (index >= 0) $("q").value = data.questions[index][1];
  else if (offline)
    index = data.questions.findIndex(([, s]) => s === $("q").value);
  if (offline && index < 0) return;
  active = index;
  [...$("cases").children].forEach((el, i) =>
    el.classList.toggle("picked", i === index),
  );
  $("go").disabled = true;
  $("export").disabled = true;
  $("answer").hidden = true;
  show("status", "Quellen werden geprüft …");
  try {
    let result;
    if (offline) {
      result = data.answers[index];
    } else {
      const response = await fetch("/v1/investigate", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ question: $("q").value }),
      });
      if (!response.ok) throw Error(String(response.status));
      result = await response.json();
    }
    if (token !== ticket) return;
    show(
      "status",
      offline
        ? "Gespeicherte Auswertung · Wähle einen Beispielfall. Eigene Fragen sind in der Serverversion möglich."
        : "Freie Eingabe · Ausschließlich synthetische Testdaten verwenden.",
    );
    render(result);
  } catch (e) {
    if (token === ticket)
      show(
        "status",
        e.message === "401"
          ? "Anmeldung über das OIDC-Gateway erforderlich."
          : e.message === "422"
            ? "Diese Eingabe kann nicht verarbeitet werden."
            : "Die Analyse ist momentan nicht verfügbar.",
      );
  } finally {
    if (token === ticket) $("go").disabled = false;
  }
}
function stat(id, label, val) {
  const row = make("div", null, "stat");
  row.append(make("span", label), make("b", val));
  $(id).append(row);
}
function metrics() {
  const m = data[$("group").value];
  show(
    "definition",
    "Anteil der gesuchten Belege unter den ersten fünf Treffern, gemittelt über " +
      m.positive +
      " Fachfragen.",
  );
  $("bars").replaceChildren();
  for (const [key, name] of Object.entries({
    fts: "Volltext",
    vector: "Vektoren",
    rrf: "Hybrid · RRF",
    rerank: "Re-Ranking",
  })) {
    const row = make("div", null, "metric"),
      bar = make("progress"),
      label = make("label", name);
    bar.id = "bar-" + key;
    bar.max = 1;
    bar.value = m.metrics[key].recall_at_5;
    label.htmlFor = bar.id;
    row.append(
      label,
      bar,
      make("b", (bar.value * 100).toFixed(1).replace(".", ",") + " %"),
    );
    $("bars").append(row);
  }
  $("outcomes").replaceChildren();
  $("misses").replaceChildren();
  stat("outcomes", "Richtiger Fall", m.correct + " / " + m.positive);
  stat("outcomes", "Antwort zurückgehalten", m.abstain_positive);
  stat(
    "outcomes",
    "Falscher Fall",
    m.positive - m.abstain_positive - m.correct,
  );
  if (m.out_of_scope)
    stat(
      "outcomes",
      "Fachfremde Fragen abgewiesen",
      m.out_of_scope - m.false_match + " / " + m.out_of_scope,
    );
  m.misses.forEach((d) =>
    stat(
      "misses",
      d.question,
      (d.expected || "–") + " → " + (d.predicted || "offen"),
    ),
  );
  show(
    "load",
    data.load.latency.count +
      " Anfragen in " +
      data.load.concurrent_coroutines +
      " parallelen Abläufen. Die p95-Latenz lag bei " +
      Math.round(data.load.latency.p95_ms) +
      " ms. Gemessen im Python-Prozess ohne Sprachmodell und Netzwerk.",
  );
  show(
    "model",
    data.llm.first_choice_correct +
      " von " +
      data.llm.results.length +
      " Fragen erhielten die bevorzugte Quelle an erster Stelle. Das lokale Modell bestimmt die Reihenfolge. Der Wortlaut bleibt an die Originalstellen gebunden.",
  );
}
function tab(stats) {
  $("investigation").hidden = stats;
  $("comparison").hidden = !stats;
  $("analysis").classList.toggle("selected", !stats);
  $("stats").classList.toggle("selected", stats);
}
async function boot() {
  if (offline) data = window.SNAPSHOT;
  else data = await (await fetch("/v1/examples")).json();
  show("mode", offline ? "Offline-Demo" : "Servermodus");
  $("q").readOnly = offline;
  if (offline) show("go", "Nächster Fall →");
  data.questions.forEach(([name], index) => {
    const b = make("button", name);
    b.onclick = () => run(index);
    $("cases").append(b);
  });
  $("form").onsubmit = (e) => {
    e.preventDefault();
    run(offline ? (active + 1) % data.questions.length : -1);
  };
  $("analysis").onclick = () => tab(false);
  $("stats").onclick = () => tab(true);
  $("group").onchange = metrics;
  $("export").onclick = () => {
    const report = [
      "TracePilot QA · Diagnose",
      answer.headline,
      answer.case || "",
      ...answer.citations.map(
        (d) => labels[d.kind] + " · " + d.locator + "\n" + d.text,
      ),
      "Trace-ID " + answer.trace_id,
    ].join("\n\n");
    const a = make("a");
    a.href = URL.createObjectURL(
      new Blob([report], { type: "text/plain;charset=utf-8" }),
    );
    a.download = "Diagnose-" + (answer.case || "offen") + ".txt";
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 1000);
  };
  metrics();
  await run(0);
}
boot().catch(() =>
  show("status", "Die Beispieldaten konnten nicht geladen werden."),
);
