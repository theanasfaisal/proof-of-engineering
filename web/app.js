import { drawTimeline } from "/timeline.js";
import { $, esc, api, plural } from "/common.js";

const LABEL = { proven: "Proven", consistent: "Consistent, not proven", contradicted: "Contradicted", not_found: "Not found", out_of_scope: "Cannot be checked here" };
const MEANS = { proven: "An outside party confirms it", consistent: "The record agrees, but only they vouch for it", contradicted: "The evidence rules it out", not_found: "The evidence should show it and does not", out_of_scope: "Ask for the issuer's own record" };
const GLYPH = {
  proven: '<path d="M3 3v20M23 3v20" stroke="currentColor" stroke-width="3"/><circle cx="13" cy="13" r="5" fill="currentColor"/>',
  consistent: '<circle cx="13" cy="13" r="8" fill="none" stroke="currentColor" stroke-width="3" stroke-dasharray="5 3.4"/>',
  contradicted: '<path d="M5 5l16 16M21 5L5 21" stroke="currentColor" stroke-width="3.6"/>',
  not_found: '<circle cx="11" cy="11" r="7" fill="none" stroke="currentColor" stroke-width="3"/><path d="M16 16l7 7" stroke="currentColor" stroke-width="3"/>',
  out_of_scope: '<path d="M4 13h18" stroke="currentColor" stroke-width="3"/>',
};
const TOOL = { search_record: "Searched the build record", read_entry: "Read an entry", timeline: "Measured the timeline", authorship: "Counted who wrote what", search_code: "Searched the code", search_commits: "Searched commit messages", read_commit: "Read a commit", search_files: "Searched chat, CAD and telemetry", warning_signs: "Looked for warning signs" };
const S = { id: null, statement: "", overview: null, claims: [], findings: {}, sel: null, seen: 0, running: false, log: [], unchecked: [], trace: null, reviewer: "", sealed: null };

// A dropped connection is retried. Every call is safe to repeat except signing, which would make a second report.
async function post(path, body, tries = path.endsWith("/seal") ? 1 : 3) {
  try {
    return await api(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
  } catch (err) {
    if (!(err instanceof TypeError)) throw err;         // the server answered, so this is its real reply
    if (tries <= 1) throw new Error("Lost the connection to the app. Check that it is still running, then try again.");
    await new Promise((r) => setTimeout(r, 600));
    return post(path, body, tries - 1);
  }
}

api("/api/health").then((h) => {
  $("status").textContent = h.ok ? `${h.model}${h.local ? ", running on this machine" : ""}. Future AGI traces: ${h.futureagi ? "dashboard" : "local"}` : `Model ${h.model} is not reachable. Start Ollama, or set WM_BASE_URL in .env.`;
  $("status").classList.toggle("bad", !h.ok);
}).catch(() => {});

const records = api("/api/records").then(async (d) => {
  $("record").innerHTML += d.records.filter((r) => r.entries).map((r) => `<option value="${esc(r.id)}">${esc(r.team)}${r.sample ? " (sample)" : ""}, ${plural(r.entries, "entry", "entries")}</option>`).join("");
  const asked = new URLSearchParams(location.search).get("record");
  if (asked && !d.records.some((r) => r.id === asked)) {       // a private record, opened with its key
    const r = await api(`/api/records/${encodeURIComponent(asked)}`).catch(() => null);
    if (r) $("record").innerHTML += `<option value="${esc(r.id)}">${esc(r.team)}, ${plural(r.entries.length, "entry", "entries")}</option>`;
    else $("formerr").textContent = "That build record could not be opened. Use the private link of the record.";
  }
  if ([...$("record").options].some((x) => x.value === asked)) $("record").value = asked;
}).catch(() => {});

api("/api/samples").then((list) => {
  const group = (title, pick) => { const b = list.map((s, i) => (pick(s) ? `<button type="button" class="sample" data-i="${i}"><b>${esc(s.label)}</b><span>${esc(s.hint)}</span></button>` : "")).join(""); return b && `<h3 style="margin-top:6px">${title}</h3>${b}`; };
  $("samples").innerHTML = group("Build records kept in PoE", (s) => s.record) + group("GitHub and git repositories", (s) => !s.record);
  const asked = new URLSearchParams(location.search).get("record"), same = list.find((s) => s.record && s.record === asked);
  if (same && !$("statement").value) $("statement").value = same.statement;
  $("samples").onclick = (e) => {
    const b = e.target.closest("[data-i]");
    if (!b) return;
    const s = list[b.dataset.i];
    $("statement").value = s.statement;
    $("source").value = s.source || "";
    records.then(() => ($("record").value = s.record || ""));
    $("files").value = "";
    $("go").focus();
  };
});

$("form").onsubmit = async (e) => {
  e.preventDefault();
  $("formerr").textContent = "";
  if (!$("record").value && !$("source").value.trim()) return ($("formerr").textContent = "Choose a build record, or give a repository.");
  $("go").disabled = true;
  const body = new FormData();
  body.append("record", $("record").value);
  body.append("source", $("source").value.trim());
  body.append("statement", $("statement").value.trim());
  for (const f of $("files").files) body.append("files", f);
  try {
    const { id } = await api("/api/audits", { method: "POST", body });
    Object.assign(S, { id, statement: $("statement").value.trim(), running: true });
    $("start").hidden = true;
    $("work").hidden = false;
    window.scrollTo(0, 0);
    annotate();
    side();
    listen();
  } catch (err) {
    $("formerr").textContent = err.message;
    $("go").disabled = false;
  }
};

function listen() {
  const es = new EventSource(`/api/audits/${S.id}/events?after=${S.seen}`);
  es.onmessage = (m) => {
    S.seen = +m.lastEventId;
    const e = JSON.parse(m.data);
    if (e.type === "idle") {
      es.close();
      S.running = false;
      side();
    } else handle(e);
  };
  es.onerror = () => {
    es.close();
    if (S.running) setTimeout(listen, 1000);
  };
}

function handle(e) {
  if (e.type === "progress") S.log.push({ html: esc(e.text) });
  if (e.type === "error") S.log.push({ cls: "rej", html: esc(e.text) });
  if (e.type === "ready" || e.type === "evidence") { S.overview = e.overview; timeline(); }
  if (e.type === "plan") { S.claims = e.claims; S.unchecked = e.unchecked; S.log.push({ html: `Split the statement into ${e.claims.length} claims` }); annotate(); }
  if (e.type === "tool") {
    const args = Object.values(e.args || {}).filter(Boolean).join(", ");
    S.log.push({ cls: "tool", html: `<b>Claim ${e.claim + 1}.</b> ${TOOL[e.tool] || esc(e.tool)}${args ? ` for <code>${esc(args)}</code>` : ""}` });
  }
  if (e.type === "reject") S.log.push({ cls: "rej", html: `<b>${e.claim == null ? "Plan" : `Claim ${e.claim + 1}`} sent back by the checker.</b> ${esc(e.problems[0])}` });
  if (e.type === "finding") {
    S.findings[e.finding.n] = e.finding;
    S.log.push({ html: `<b>Claim ${e.finding.n + 1}.</b> ${LABEL[e.finding.verdict]}` });
    annotate();
  }
  if (e.type === "done") {
    S.trace = e.trace;
    const order = ["contradicted", "not_found", "consistent", "proven", "out_of_scope"];
    S.sel = Object.values(S.findings).sort((a, b) => order.indexOf(a.verdict) - order.indexOf(b.verdict) || a.n - b.n)[0]?.n ?? null;
    annotate();
    sealbox();
    tracebox();
  }
  side();
}

/* ---- the statement, marked up ---- */
function annotate() {
  const text = S.statement, flat = text.toLowerCase().replace(/\s/g, " "), spots = [];
  S.claims.forEach((c, n) => {
    const i = flat.indexOf(c.quote.toLowerCase());
    if (i >= 0) spots.push({ i, j: i + c.quote.length, n });
  });
  spots.sort((a, b) => a.i - b.i || b.j - a.j);
  let html = "", at = 0;
  for (const s of spots) {
    if (/[.,;]/.test(text[s.j] ?? "")) s.j++;       // so that a full stop never starts a line
    if (s.i < at) continue;                      // shares words with the claim before it; gets a chip there
    html += esc(text.slice(at, s.i)) + mark(s.n, esc(text.slice(s.i, s.j)));
    for (const o of spots) if (o !== s && o.i >= s.i && o.i < s.j) html += ` ${mark(o.n, esc(chip(S.claims[o.n])))}`;
    at = s.j;
  }
  $("annotated").innerHTML = html + esc(text.slice(at));
  const used = Object.keys(LABEL).filter((v) => Object.values(S.findings).some((f) => (f.decision?.verdict || f.verdict) === v));
  $("key").hidden = !used.length;
  $("key").innerHTML = used.map((v) => `<div><span class="mark ${v}">${LABEL[v]}</span>: ${MEANS[v].toLowerCase()}</div>`).join("");
  $("unchecked").innerHTML = S.unchecked.length ? `<p class="small muted" style="margin-top:12px"><b>Not checked:</b> ${S.unchecked.map(esc).join(" ")}</p>` : "";
}
const chip = (c) => ({ date: "(the dates)", duration: "(how long it took)", share: "(who did it)", count: "(how many)" })[c.kind] || `(${c.quote})`;
function mark(n, inner) {
  const f = S.findings[n];
  return `<button type="button" class="mark ${f ? f.decision?.verdict || f.verdict : ""} ${S.sel === n ? "on" : ""}" data-n="${n}" ${f ? `title="${LABEL[f.decision?.verdict || f.verdict]}"` : "disabled"}>${inner}<span class="tick">${n + 1}</span></button>`;
}
$("annotated").onclick = (e) => {
  const b = e.target.closest("[data-n]");
  if (!b || S.running) return;
  S.sel = +b.dataset.n;
  annotate();
  side();
  if (innerWidth < 900) $("side").scrollIntoView({ behavior: "smooth" });
};

/* ---- right-hand panel ---- */
function side() {
  const box = $("side");
  if (!S.running && S.sel != null && S.findings[S.sel]) return finding(box, S.findings[S.sel]);
  const log = `<div class="log">${S.log.map((l) => `<div class="${l.cls || ""}">${l.html}</div>`).join("")}</div>`;
  if (S.running) {
    box.innerHTML = `<h2 class="row">${S.claims.length ? "Checking the claims" : S.overview ? "Reading the statement" : "Reading the evidence"} <span class="working" aria-hidden="true"></span></h2>${log}`;
    const l = box.querySelector(".log");
    l.scrollTop = l.scrollHeight;
  } else if (S.overview && !S.claims.length && !S.log.some((l) => l.cls === "rej")) who(box);
  else box.innerHTML = `<h2>The check stopped</h2>${log}<a class="btn" href="/check" style="justify-self:start">Start again</a>`;
}

const thing = () => S.overview.things || "commits";
const count = (n) => `${n} ${n === 1 ? { entries: "entry", commits: "commit", "commits and entries": "step" }[thing()] : thing() === "commits and entries" ? "steps" : thing()}`;

function who(box) {
  const p = S.overview.people, me = /\b(i|my|myself|me)\b/i.test(S.statement) || !/\b(we|our|us)\b/i.test(S.statement);
  box.innerHTML = `<h2>Who made this statement?</h2><p class="muted">The agent only ever sees "Author A", never the name.</p>
    <div class="people">${p.map((x, i) => `<label class="person"><input type="radio" name="who" value="${esc(x.key)}" ${i === 0 && me ? "checked" : ""}><span>${esc(x.name)}</span><span>${count(x.commits)}</span></label>`).join("")}
    <label class="person"><input type="radio" name="who" value="" ${me && p.length ? "" : "checked"}><span>The whole team, or someone else</span><span></span></label></div>
    <button class="btn main" id="check" style="justify-self:start">Check the claims</button>`;
  $("check").onclick = async () => {
    const key = box.querySelector("[name=who]:checked").value;
    S.running = true;
    try {
      await post(`/api/audits/${S.id}/check`, { candidate: key || null });
      side();
      listen();
    } catch (err) {
      S.running = false;
      S.log.push({ cls: "rej", html: esc(err.message) });
      side();
    }
  };
}

function finding(box, f) {
  const cited = f.facts.filter((x) => f.citations.includes(x.id)), rest = f.facts.filter((x) => !f.citations.includes(x.id));
  const fact = (x) => `<li>${esc(x.text)} ${x.evidence.slice(0, 5).map((e) => `<button type="button" class="ev" data-ev="${esc(e)}">${esc(e)}</button>`).join(" ")}</li>`;
  const d = f.decision, total = Object.keys(S.findings).length;
  box.innerHTML = `
    <div><p class="verdict ${f.verdict}"><svg viewBox="0 0 26 26" aria-hidden="true">${GLYPH[f.verdict]}</svg>${LABEL[f.verdict]}</p><p class="quote">Claim ${f.n + 1} of ${total}: ${esc(f.quote)}${({ date: " (the dates)", duration: " (how long it took)" })[f.kind] ?? ""}</p></div>
    <p class="said">${esc(f.explanation)}</p>
    ${cited.length ? `<div><h3 style="margin-bottom:8px">Sources</h3><ul class="facts">${cited.map(fact).join("")}</ul></div>` : ""}
    ${f.question ? `<div><h3>Ask them</h3><p class="ask">${esc(f.question)}</p></div>` : ""}
    ${f.rejected.length ? `<details><summary>The checker sent back ${f.rejected.length} draft${f.rejected.length > 1 ? "s" : ""}</summary>${f.rejected.map((r) => `<div class="sent"><s>${esc(r.draft)}</s><ul>${r.problems.map((p) => `<li>${esc(p)}</li>`).join("")}</ul></div>`).join("")}</details>` : ""}
    ${rest.length ? `<details><summary>${rest.length} other fact${rest.length > 1 ? "s" : ""} it looked at</summary><ul class="facts" style="margin-top:8px">${rest.map(fact).join("")}</ul></details>` : ""}
    <p class="small muted">${f.written_by === "model" ? "Written by the model and passed by the checker" : "Worked out and written by code, not by the model"}${f.faithfulness ? `. Future AGI faithfulness score: ${f.faithfulness}` : ""}</p>
    <div class="decide"><h3>Your decision</h3>
      ${d ? `<p class="done-note">${d.verdict === f.verdict ? "You agreed" : `You changed this to "${LABEL[d.verdict]}"`}${d.note ? `: ${esc(d.note)}` : ""}</p>` : ""}
      <div class="row"><button class="btn ${d ? "" : "main"}" id="agree">Agree</button>
        <select id="change" aria-label="Change the verdict" style="width:auto;flex:1"><option value="">Change the verdict</option>${Object.entries(LABEL).filter(([v]) => v !== f.verdict).map(([v, l]) => `<option value="${v}">${l}</option>`).join("")}</select></div>
      <form id="why" class="row" hidden><input type="text" id="note" aria-label="Reason" placeholder="Why? This is sealed with the report." style="flex:1;width:auto" required maxlength="500"><button class="btn main">Save</button></form>
      <p class="error" id="derr" role="alert"></p></div>`;
  const save = async (verdict, note) => {
    try {
      f.decision = await post(`/api/audits/${S.id}/decide`, { n: f.n, verdict, note });
      const next = Object.values(S.findings).sort((a, b) => a.n - b.n).find((x) => !x.decision);
      if (next) S.sel = next.n;
      annotate();
      side();
      sealbox();
    } catch (err) {
      $("derr").textContent = err.message;
    }
  };
  $("agree").onclick = () => save(f.verdict, "");
  $("change").onchange = (e) => {
    $("why").hidden = !e.target.value;
    if (e.target.value) $("note").focus();
  };
  $("why").onsubmit = (e) => {
    e.preventDefault();
    save($("change").value, $("note").value);
  };
}

document.addEventListener("click", async (e) => {
  const b = e.target.closest("[data-ev]");
  if (!b) return;
  const it = await api(`/api/audits/${S.id}/evidence/${b.dataset.ev}`);
  const rows = [["Time", it.time], ["Source", it.source], ...Object.entries(it.data).filter(([, v]) => v !== null && typeof v !== "object")];
  const cell = (v) => (/^https:\/\//.test(v) ? `<a href="${esc(v)}" target="_blank" rel="noopener noreferrer">${esc(v)}</a>` : esc(v));
  $("dlg").innerHTML = `<div class="stack"><h2>${esc(it.id)}</h2><p>${esc(it.summary)}</p><table>${rows.filter(([, v]) => v).map(([k, v]) => `<tr><th>${esc(k.replace(/_/g, " "))}</th><td>${cell(v)}</td></tr>`).join("")}</table><form method="dialog"><button class="btn">Close</button></form></div>`;
  $("dlg").showModal();
});

/* ---- timeline and warning signs ---- */
function timeline() {
  const o = S.overview, box = $("timeline"), c = o.counts;
  box.hidden = false;
  const head = o.impossible ? `${o.impossible === o.total ? `All ${o.total}` : `${o.impossible} of ${o.total}`} ${thing()} carry dates that cannot be right`
    : o.commits.filter((x) => x.late).length > o.total * 0.3 ? `${o.commits.filter((x) => x.late).length} of ${o.total} entries were written down after the work`
    : o.bracketed > o.total * 0.6 ? "Outside witnesses back up this history" : "Nothing contradicts these dates, but little confirms them";
  const ev = (s) => s.evidence.slice(0, 4).map((e) => `<button type="button" class="ev" data-ev="${esc(e)}">${esc(e)}</button>`).join(" ");
  const read = new Intl.ListFormat("en").format([[c.entry, "entries in the build record", 1], [c.commit, "commit"], [c.package, "package release date"], [c.github, "GitHub server record"], [c.receipt, "arrival time on this server", 0], [c.bitcoin, "Bitcoin mark"],
    [c.message, "chat message"], [c.cad, "CAD file"], [c.telemetry, "telemetry log"]].filter(([n]) => n).map(([n, what, as]) => (as ? `${n} ${n === 1 ? "entry" : "entries"} in the build record` : `${n} ${what.startsWith("arrival") && n !== 1 ? "arrival times on this server" : what + (n === 1 ? "" : "s")}`)));
  const why = !o.record ? "Anyone can type any date into git. They cannot choose when npm published a package they used, or when GitHub received their push. Those set the earliest and latest time each commit could have been made."
    : "Each entry holds the newest Bitcoin block of its moment, so it is no older than that. This server signed it on arrival, so it is no younger. An entry about earlier work gets only the second limit, because nobody saw the work when it happened.";
  box.innerHTML = `<h2>${head}</h2>
    <p class="muted" style="max-width:78ch;margin-top:6px">${why}${o.record?.sample ? " <b>Sample data: the team and its arrival times are made up.</b>" : ""}</p>
    <div class="figure" id="fig"></div><div class="legend" id="legend"></div>
    <p class="small muted" style="margin-top:12px">Read ${read}.</p>
    <details style="margin-top:10px"><summary>Show as a table</summary><div class="scroll" id="tbl"></div></details>
    <div class="signals">${o.signals.map((s) => `<div class="signal ${s.hard ? "hard" : ""}"><h3>${esc(s.title)}</h3><p>${esc(s.detail)}. ${ev(s)}</p>
      <p class="muted">${s.explained ? `Explanation accepted${s.remembered === false ? " for this check" : " and remembered"}: ${esc(s.explained)}` : `Ordinary explanation: ${esc(s.innocent)}`}</p>
      ${s.hard ? "" : `<form data-signal="${esc(s.signal)}"><input type="text" aria-label="Accepted explanation" placeholder="${s.explained ? "Replace the explanation" : "Did they explain it? Note it for next time"}" required maxlength="300"><button class="btn">Remember</button></form>`}</div>`).join("")}</div>`;
  drawTimeline($("fig"), $("legend"), $("tbl"), o, esc);
  for (const f of box.querySelectorAll("form[data-signal]")) f.onsubmit = async (e) => {
    e.preventDefault();
    const note = f.querySelector("input").value;
    const { remembered } = await post(`/api/audits/${S.id}/explain`, { signal: f.dataset.signal, note, reviewer: S.reviewer });
    Object.assign(o.signals.find((s) => s.signal === f.dataset.signal), { explained: note, remembered });
    timeline();
  };
}
let rt;
addEventListener("resize", () => {
  clearTimeout(rt);
  rt = setTimeout(() => S.overview && drawTimeline($("fig"), $("legend"), $("tbl"), S.overview, esc), 150);
});

/* ---- seal ---- */
function sealbox() {
  if (S.sealed) return;
  const box = $("sealbox"), left = Object.values(S.findings).filter((f) => !f.decision).length;
  box.hidden = false;
  box.innerHTML = `<h2>Sign the report</h2><p class="muted" style="margin:6px 0 16px;max-width:78ch">Signing seals your decisions, the cited evidence and a fingerprint of everything else. The fingerprint is anchored in Bitcoin, so nobody can change the report later, including you.</p>
    <form class="row" id="sf"><input type="text" id="reviewer" aria-label="Your name" placeholder="Your name" value="${esc(S.reviewer)}" style="width:260px" required maxlength="80"><button class="btn main" ${left ? "disabled" : ""}>Sign and anchor</button>
    <span class="muted">${left ? `${left} finding${left > 1 ? "s" : ""} still need${left > 1 ? "" : "s"} your decision` : "Every finding has your decision"}</span></form><p class="error" id="serr" role="alert"></p>`;
  $("reviewer").oninput = (e) => (S.reviewer = e.target.value);
  $("sf").onsubmit = async (e) => {
    e.preventDefault();
    const b = e.target.querySelector("button");
    b.disabled = true;
    try {
      const r = (S.sealed = await post(`/api/audits/${S.id}/seal`, { reviewer: S.reviewer }));
      box.innerHTML = `<div class="seal"><div class="stack"><h2>Signed</h2><p>${r.anchored ? "The public timestamp calendars accepted the fingerprint. It reaches the Bitcoin chain within a few hours, and the report updates itself when it does." : "The report is signed. The timestamp calendars did not answer, so it will be anchored the next time it is opened."}</p><p class="hash">${esc(r.digest)}</p>
        <div class="row"><a class="btn main" href="/verify#${r.id}" target="_blank">Open the report</a><a class="btn" href="/api/seals/${r.id}" download="proof-of-engineering-${r.id}.json">Download it</a></div></div><img class="qr" alt="QR code linking to the report" src="/api/seals/${r.id}/qr.svg"></div>`;
    } catch (err) {
      $("serr").textContent = err.message;
      b.disabled = false;
    }
  };
}

/* ---- trace ---- */
async function tracebox() {
  const spans = await api(`/api/traces/${S.trace}`), box = $("tracebox");
  if (!spans.length) return;
  const t0 = Math.min(...spans.map((s) => s.start)), t1 = Math.max(...spans.map((s) => s.start + s.ms)), by = Object.fromEntries(spans.map((s) => [s.id, s])), kids = {};
  for (const s of spans) (kids[by[s.parent] ? s.parent : "root"] ??= []).push(s);
  const flat = [], walk = (id, d) => (kids[id] || []).sort((a, b) => a.start - b.start).forEach((s) => { flat.push([s, d]); walk(s.id, d + 1); });
  walk("root", 0);
  const kind = (s) => s.attributes["gen_ai.span.kind"] || s.attributes["fi.span.kind"] || "";
  const pct = (v) => (100 * v) / (t1 - t0);
  box.hidden = false;
  box.innerHTML = `<details><summary>Every step the agent took: ${spans.length} spans in ${((t1 - t0) / 1000).toFixed(1)} seconds</summary><p class="small muted" style="margin-top:8px">Recorded with Future AGI traceAI. Red bars are the checks that guard the output.</p>
    <div class="trace">${flat.map(([s, d]) => `<div title="${esc(String(s.attributes["output.value"] || "").slice(0, 400))}"><b style="padding-left:${d * 16}px">${esc(s.name)}</b><span class="muted">${esc(kind(s).toLowerCase())}</span><span class="muted" style="text-align:right">${s.ms < 1000 ? s.ms + " ms" : (s.ms / 1000).toFixed(1) + " s"}</span><i class="${/GUARD|EVAL/.test(kind(s)) ? "g" : ""}" style="margin-left:${Math.min(99, pct(s.start - t0))}%;width:${Math.max(0.5, pct(s.ms))}%"></i></div>`).join("")}</div></details>`;
}
