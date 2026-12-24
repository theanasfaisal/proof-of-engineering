import { $, esc, api, send, fmt, clock, plural, season, withKey, carry } from "/common.js";

const id = location.pathname.split("/")[2], m = $("m");
const VERB = { design: "Designed", build: "Built", test: "Tested", decision: "Decided", setback: "Went wrong", request: "Spot check", confirm: "Seen in person" };
const HINT = { design: "What did you draw, size or change?", build: "What did you make, and with what?", test: "What did you test, and what did you measure?", decision: "What did you decide, and why?", setback: "What broke or failed? Failures are good evidence, so write them down." };
let r, answering = null;

const img = (f, small = 1) => withKey(`/api/records/${id}/files/${encodeURIComponent(f.sha256)}${small ? "?small=1" : ""}`);
const today = () => { const d = new Date(); return new Date(d - d.getTimezoneOffset() * 6e4).toISOString().slice(0, 10); };      // the day where the team is
const UNIT = { a: " A", v: " V", w: " W", ms: " m/s", s: " s", m: " m", pct: "%", c: " °C" };
const reading = ([k, v]) => { const m = /^(.+)_([a-z]+)$/.exec(k.toLowerCase()); return m && UNIT[m[2]] ? `${esc(m[1].replace(/_/g, " "))} ${esc(v)}${UNIT[m[2]]}` : `${esc(k.replace(/_/g, " "))} ${esc(v)}`; };
const list = (a) => new Intl.ListFormat("en").format(a);

function proof(f, n) {
  const s = f.says, out = [], l = s.live, twin = r.copies.find((c) => c.n === n && c.name === f.name);
  if (twin) out.push(twin.sure ? `<span class="bad">${esc(twin.team)} logged this picture before</span>, on ${fmt(twin.at)}` : `<b>Looks much like a picture that ${esc(twin.team)} logged</b> on ${fmt(twin.at)}`);
  if (s.unread) out.push(`<span class="bad">${{ log: "PoE could not read this as a test log.</span> It needs a column for the time and at least nine rows of readings", photo: "PoE could not open this picture.</span> Nothing in it was checked", video: "This is not a video that PoE can read</span>", cad: "This is not a CAD file that PoE can read</span>" }[f.type] ?? "PoE could not read this file</span>"}`);
  if (s.edited) out.push(`Saved with ${esc(s.edited)}`);
  if (s.ai) out.push(`<span class="bad">Made by AI:</span> ${esc(s.ai)}`);
  if (l?.after && l.read_by === "machine") out.push(`<span class="live">Shows live code ${esc(l.code)}</span>, which nobody could know before ${fmt(l.after)}, ${clock(l.after)}`);
  if (l?.after && l.read_by !== "machine") out.push(`The team says it shows code ${esc(l.code)}. PoE could not read it, so check by eye`);
  if (l?.foreign) out.push(`<span class="bad">Shows code ${esc(l.code)}</span>, which this record never issued`);
  if (s.points) out.push(`${+s.points} points${s.kept ? `, ${+s.kept.percent}% kept from the version in entry ${+s.kept.entry}` : ", first version"}`);
  if (s.samples) out.push(`${+s.samples} readings over ${+s.minutes} min. Highest: ${list(Object.entries(s.peaks || {}).map(reading)) || "none"}`);
  if (s.repeats) out.push(`<span class="bad">${+s.repeats} blocks of readings repeat exactly</span>`);
  if (f.type === "photo" && !l && !s.ai && !twin && !s.unread) out.push("No live code in the picture");
  return out.join(". ");
}

function entry(e) {
  const org = e.kind in r.organiser_kinds, late = e.work_date ? Math.round((+new Date(e.at) - +new Date(`${e.work_date}T12:00:00Z`)) / 864e5) : 0;
  const shots = e.files.map((f) => `<div class="shot">${f.type === "photo" ? `<a href="${img(f, 0)}" target="_blank"><img src="${img(f)}" alt="Photo logged with: ${esc(e.text.slice(0, 120))}" loading="lazy"></a>` : `<a href="${img(f, 0)}">${esc(f.name)}</a>`}<p>${proof(f, e.n)}</p></div>`).join("");
  const ms = r.event?.milestones.find((x) => x.key === e.milestone);
  const open = e.kind === "request" && !r.entries.some((x) => x.answers === e.n);
  return `<article class="entry ${org ? "org" : ""}" id="e${e.n}"><div class="when"><b>${VERB[e.kind]}</b>Entry ${e.n}<br>${fmt(e.at)}, ${clock(e.at)}</div>
    <div class="body"><p>${esc(e.text)}</p>${shots ? `<div class="shots">${shots}</div>` : ""}
    <p class="small muted">${org ? esc(e.by) : esc(list(e.who))}${ms ? `. Milestone: ${esc(ms.title)}` : ""}${e.due ? `. Answer by ${fmt(e.due)}` : ""}${e.answers ? `. Answers the spot check in <a href="#e${+e.answers}">entry ${+e.answers}</a>` : ""}${e.about ? `. About <a href="#e${+e.about}">entry ${+e.about}</a>` : ""}${late > 1 ? `. <span class="${late > 7 ? "bad" : ""}">Work of ${fmt(e.work_date)}, logged ${late} days later</span>` : ""}</p>
    <div class="row">${open && r.may.write ? `<button class="btn" data-answer="${e.n}">Answer this</button>` : ""}${!org && r.may.organise && r.event ? `<button class="btn" data-saw="${e.n}" style="padding:6px 12px;font-size:14px">I saw this in person</button>` : ""}
    <details class="small"><summary>Why this date holds</summary><ul class="facts" style="margin-top:6px"><li>Not before: holds Bitcoin block ${e.block ? `<a href="https://blockstream.info/block/${esc(e.block.hash)}" target="_blank" rel="noopener noreferrer">${+e.block.height}</a>, mined ${fmt(e.block.mined)}, ${clock(e.block.mined)}` : "none, the server was offline"}</li>
      <li>Not after: ${r.imported ? "received by another PoE server, which counts for nothing here" : `signed by this server on ${fmt(e.at)}, ${clock(e.at)}${r.sample ? " (a sample time)" : ""}`}${e.bitcoin ? `, and anchored in Bitcoin block <a href="https://blockstream.info/block-height/${e.bitcoin}" target="_blank" rel="noopener noreferrer">${e.bitcoin}</a> of ${fmt(e.anchored_at)}` : r.sample ? "" : e.stamped ? ". The timestamp calendars have it, and Bitcoin follows within hours" : ". Not yet with the timestamp calendars"}</li>
      <li>Not changed: <span class="hash">${esc(e.hash)}</span></li></ul></details></div></div></article>`;
}

function draw() {
  const work = r.entries.filter((e) => e.kind in r.kinds), log = r.may.write;
  m.innerHTML = `
    <div><h1>${esc(r.name)}</h1><p class="lead">${esc(r.team)}: ${esc(list(r.members))}${r.event ? `. In <a href="/events/${esc(r.event.id)}">${esc(r.event.name)}</a>, set up by ${esc(r.event.organiser || "an unnamed organiser")}` : ""}</p>
      <div class="row" style="margin-top:14px"><a class="btn" href="/check?record=${esc(id)}${esc(carry)}">Check a statement against this record</a><a class="btn" href="${withKey(`/api/records/${id}/export`)}" download>Download the record</a>${r.keys && !r.sample ? `<button class="btn" data-share="write">Copy the link for your team</button><button class="btn" data-share="read">Copy a read-only link</button>` : ""}</div></div>
    ${r.sample ? `<p class="note">Sample data. The team, its people, its photos and its arrival times are made up. The Bitcoin blocks are real.</p>` : ""}
    ${r.imported ? `<p class="note">This record was brought in from another server. Its entries fit together. Only Bitcoin vouches for its dates here.</p>` : ""}
    ${log ? `<details class="sheet" id="logbox" ${r.sample ? "" : "open"}><summary><span style="font:600 22px/1.2 var(--head)">Log today's work</span></summary><div class="two" style="margin-top:18px" id="logger"></div></details>` : ""}
    ${work.length ? `<div class="two even"><div class="stack" style="gap:24px"><div class="sheet"><h2>${plural(work.length, "entry", "entries")}, by the day each was logged</h2><div id="fig" style="margin-top:14px"></div></div>
      ${r.may.organise && work.length ? `<div class="sheet stack" id="spot"><h2>Ask for a spot check</h2><p class="muted" style="max-width:78ch">The agent looks for the places where this record is weakest and drafts a request for each. You change or drop them. The team gets only what you send.</p><div id="drafts" class="stack"></div><div class="row"><button class="btn main" id="suggest">Suggest what to ask for</button><button class="btn" id="blank">Write my own</button><span class="error" id="sperr" role="alert"></span></div></div>` : ""}</div>
      <div class="sheet"><h2>${r.signs.length ? plural(r.signs.length, "warning sign") : "No warning signs"}</h2>${r.signs.length ? `<div class="signals">${r.signs.map((s) => `<div class="signal ${s.hard ? "hard" : ""}"><h3>${esc(s.title)}</h3><p>${esc(s.detail)}. ${s.entries.slice(0, 4).map((n) => `<a href="#e${n}">Entry ${n}</a>`).join(", ")}</p><p class="muted">Ordinary explanation: ${esc(s.innocent)}</p></div>`).join("")}</div>` : `<p class="muted" style="margin-top:8px">PoE compared photos, CAD versions, test logs and dates, and found no reason for a question.</p>`}</div></div>` : ""}
    <div class="sheet"><h2>The record</h2>${r.entries.length ? r.entries.slice().reverse().map(entry).join("") : `<p class="muted" style="margin-top:8px">No entries yet. The first one can be a single sentence about what you decided to build.</p>`}</div>`;
  if (work.length) season($("fig"), r.entries, { from: r.sample ? "2026-09-12T00:00:00Z" : null });
  if (log) logger();
  for (const b of m.querySelectorAll("[data-share]")) b.onclick = async () => { await navigator.clipboard.writeText(`${location.origin}/records/${id}#key=${r.keys[b.dataset.share]}`); b.textContent = b.dataset.share === "write" ? "Copied. Anyone with it can log" : "Copied. It can only read"; };
  if ($("suggest")) spot();
}

/* ---- the team's side ---- */
function logger() {
  const open = r.entries.filter((e) => e.kind === "request" && !r.entries.some((x) => x.answers === e.n)), ms = r.event?.milestones || [];
  $("logger").innerHTML = `<form class="stack" id="lf">
      ${open.length ? `<div><label for="answers">Does this answer a spot check?</label><select id="answers"><option value="">No, this is our own work</option>${open.map((e) => `<option value="${e.n}" ${answering === e.n ? "selected" : ""}>${esc(e.text.slice(0, 90))}</option>`).join("")}</select></div>` : ""}
      <fieldset class="pick"><legend>What kind of work?</legend>${Object.entries(r.kinds).map(([k, v], i) => `<label><input type="radio" name="kind" value="${k}" ${(answering ? k === "build" : !i) ? "checked" : ""}>${esc(v)}</label>`).join("")}</fieldset>
      <div><label for="text">What happened?</label><textarea class="short" id="text" required maxlength="2000" placeholder="${HINT.design}"></textarea></div>
      <fieldset class="pick"><legend>Who did it?</legend>${r.members.map((n, i) => `<label><input type="checkbox" name="who" value="${esc(n)}" ${i ? "" : "checked"}>${esc(n)}</label>`).join("")}</fieldset>
      <div><label for="files">Photos, CAD files, test logs</label><input type="file" id="files" multiple accept="image/*,video/mp4,video/quicktime,.step,.stp,.stl,.3mf,.dxf,.f3d,.sldprt,.sldasm,.csv,.log,.pdf"></div>
      <div class="fields"><div><label for="day">When was it done?</label><input type="date" id="day" max="${today()}" value="${today()}"></div>
      ${ms.length ? `<div><label for="ms">Milestone</label><select id="ms"><option value="">None</option>${ms.map((x) => `<option value="${x.key}">${esc(x.title)}</option>`).join("")}</select></div>` : "<div></div>"}</div>
      <div class="row"><button class="btn main">Log it</button><span class="muted small">An entry can never be changed. Fix a mistake with a new one.</span></div><p class="error" id="lerr" role="alert"></p></form>
    <div class="stack"><h3>Live code</h3><div id="code"><p class="muted">Reading the newest Bitcoin block</p></div></div>`;
  for (const k of document.querySelectorAll("[name=kind]")) k.onchange = () => ($("text").placeholder = HINT[k.value]);
  $("lf").onsubmit = async (e) => {
    e.preventDefault();
    const b = e.target.querySelector(".btn.main"), who = [...document.querySelectorAll("[name=who]:checked")].map((x) => x.value), now = today();
    if (!who.length) return ($("lerr").textContent = "Choose who did the work.");
    b.disabled = true;
    b.textContent = "Logging";
    const f = new FormData();
    for (const [k, v] of Object.entries({ kind: document.querySelector("[name=kind]:checked").value, text: $("text").value, by: who[0], who: JSON.stringify(who), milestone: $("ms")?.value || "", work_date: $("day").value < now ? $("day").value : "", code: $("typed")?.value || "", answers: $("answers")?.value || "" })) f.append(k, v);
    for (const x of $("files").files) f.append("files", x);
    try {
      const d = await api(`/api/records/${id}/entries`, { method: "POST", body: f });
      answering = null;
      r = await api(`/api/records/${id}`);
      draw();
      $(`e${d.n}`).scrollIntoView({ behavior: "smooth", block: "center" });
    } catch (x) { $("lerr").textContent = x.message; b.disabled = false; b.textContent = "Log it"; }
  };
  const show = () => api(`/api/records/${id}/code`).then((c) => {
    $("code").innerHTML = `<div class="code"><div class="qrbox">${c.svg}</div><div class="stack" style="gap:8px"><p class="six">${esc(c.code)}</p><p class="small muted">Made from Bitcoin block ${c.height}, mined ${fmt(c.mined)} at ${clock(c.mined)}. It changes about every ten minutes, and nobody can work out the next one.</p></div></div>
      <p style="margin-top:14px">Put this in your photo: hold up a phone that shows the square, close enough to be sharp. PoE reads it by itself. A picture that shows it cannot be older than ${clock(c.mined)}.</p>
      <div style="margin-top:12px"><label for="typed">Wrote the six characters on tape, or filmed them? Type them here</label><p class="small muted">Code that you type in is shown to the judges, but only a square that PoE can read counts for a milestone.</p><input type="text" id="typed" maxlength="8" autocomplete="off" style="max-width:180px"></div>`;
  }).catch((x) => ($("code").innerHTML = `<p class="error">${esc(x.message)}</p>`));
  if ($("logbox").open) show();
  $("logbox").addEventListener("toggle", () => $("logbox").open && !document.querySelector(".qrbox") && show());
}

/* ---- the organiser's side ---- */
const inDays = (n) => new Date(Date.now() + n * 864e5).toISOString().slice(0, 10);
function draft(text = "", why = "", by = "") {
  const el = document.createElement("form");
  el.className = "note stack";
  el.innerHTML = `${why ? `<p class="small"><b>Why here:</b> ${esc(why)}. <span class="muted">${by === "model" ? "Worded by the model, read by the checker." : "Worded by code."}</span></p>` : ""}<textarea class="short" aria-label="Request to the team" required maxlength="600">${esc(text)}</textarea>
    <div class="row"><label style="margin:0">Answer by <input type="date" value="${inDays(4)}" min="${inDays(0)}" style="width:auto;margin-left:6px" required></label><button class="btn main">Send to the team</button><button type="button" class="btn">Drop it</button></div>`;
  el.querySelector("[type=button]").onclick = () => el.remove();
  el.onsubmit = async (e) => {
    e.preventDefault();
    try {
      const d = await send(`/api/records/${id}/requests`, { text: el.querySelector("textarea").value, due: el.querySelector("input").value });
      el.innerHTML = `<p class="done-note">Sent. It is <a href="#e${d.n}">entry ${d.n}</a> of the team's record now, and their answer will be linked to it.</p>`;
      r = await api(`/api/records/${id}`);
      $("m").lastElementChild.querySelector("h2").insertAdjacentHTML("afterend", entry(r.entries.at(-1)));
    } catch (x) { $("sperr").textContent = x.message; }
  };
  $("drafts").append(el);
}
function spot() {
  $("blank").onclick = () => draft();
  $("suggest").onclick = async () => {
    const b = $("suggest");
    b.disabled = true;
    b.textContent = "Looking for weak places";
    try {
      const d = await send(`/api/records/${id}/suggest`, {});
      for (const s of d.suggestions) draft(s.text, s.why, s.written_by);
      if (!d.suggestions.length) draft();
    } catch (x) { $("sperr").textContent = x.message; }
    b.disabled = false;
    b.textContent = "Suggest again";
  };
}
m.addEventListener("click", async (e) => {
  const a = e.target.closest("[data-answer]"), s = e.target.closest("[data-saw]");
  if (a) {
    answering = +a.dataset.answer;
    $("logbox").open = true;
    logger();
    $("logbox").scrollIntoView({ behavior: "smooth" });
  }
  if (s) {
    const n = +s.dataset.saw;
    s.outerHTML = `<form class="row" data-confirm="${n}"><input type="text" aria-label="What you saw" placeholder="What did you see, and where?" required maxlength="400" style="width:300px"><button class="btn main" style="padding:8px 14px">Confirm</button></form>`;
    const f = m.querySelector(`[data-confirm="${n}"]`);
    f.querySelector("input").focus();
    f.onsubmit = async (x) => {
      x.preventDefault();
      try { await send(`/api/records/${id}/confirm`, { about: n, text: f.querySelector("input").value }); r = await api(`/api/records/${id}`); draw(); } catch (y) { alert(y.message); }
    };
  }
});

try {
  r = await api(`/api/records/${id}`);
  document.title = `${r.name}, build record in PoE`;
  draw();
  if (/^#e\d+$/.test(location.hash)) $(location.hash.slice(1))?.scrollIntoView();
  if (!r.sample && r.entries.some((e) => !e.bitcoin)) send(`/api/records/${id}/refresh`, {}).catch(() => {});
} catch (x) { m.innerHTML = `<h1>This record could not be opened</h1><p class="lead">${esc(x.message)}</p><p style="margin-top:18px"><a class="btn" href="/records">See all records</a></p>`; }
let wait;
addEventListener("resize", () => { clearTimeout(wait); wait = setTimeout(() => $("fig") && season($("fig"), r.entries, { from: r.sample ? "2026-09-12T00:00:00Z" : null }), 150); });
