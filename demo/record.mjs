// Records the demo from the real app, running for real. Nothing is mocked: start the app first.
//
//   node demo/record.mjs video  <folder>     frames and a frame list for ffmpeg
//   node demo/record.mjs shots  <folder>     still screenshots for the README
//
// Needs Node 22 or later and Chrome. Long waits for the model are sped up, and the caption says so.
import { spawn } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";

const [mode = "shots", outDir = "demo/out/recording"] = process.argv.slice(2);
const APP = process.env.WM_URL ?? "http://localhost:8200";
const CHROME = process.env.CHROME ?? ["C:/Program Files/Google/Chrome/Application/chrome.exe", "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome", "/usr/bin/google-chrome"].find(fs.existsSync);
const W = 1440, H = 810, VIDEO = mode === "video";
fs.mkdirSync(outDir, { recursive: true });

const profile = fs.mkdtempSync(path.join(os.tmpdir(), "wm-rec-"));
const chrome = spawn(CHROME, ["--headless=new", "--remote-debugging-port=9337", `--user-data-dir=${profile}`, "--no-first-run", "--hide-scrollbars", `--window-size=${W},${H}`, "about:blank"], { stdio: "ignore" });
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
let tab;
for (let i = 0; i < 50 && !tab; i++) {
  await sleep(200);
  tab = await fetch("http://127.0.0.1:9337/json").then((r) => r.json()).then((l) => l.find((t) => t.type === "page")).catch(() => null);
}
const ws = new WebSocket(tab.webSocketDebuggerUrl);
await new Promise((r) => (ws.onopen = r));
let seq = 0, speed = 1, last = null, noted = null;
const waiting = new Map(), frames = [];
ws.onmessage = (m) => {
  const d = JSON.parse(m.data);
  if (d.id) { waiting.get(d.id)?.(d); waiting.delete(d.id); return; }
  if (d.method === "Network.loadingFailed" && !d.params.canceled) console.log("network error:", d.params.errorText, d.params.type);
  if (d.method === "Page.screencastFrame") {
    send("Page.screencastFrameAck", { sessionId: d.params.sessionId });
    const t = d.params.metadata.timestamp, file = `f${String(frames.length).padStart(5, "0")}.jpg`;
    if (last) last.hold = (t - last.t) / last.speed;
    fs.writeFileSync(path.join(outDir, file), Buffer.from(d.params.data, "base64"));
    frames.push((last = { file, t, speed, hold: 0.1 }));
  }
};
const send = (method, params = {}) => new Promise((r) => { const id = ++seq; waiting.set(id, r); ws.send(JSON.stringify({ id, method, params })); });
async function js(code) {
  const r = await send("Runtime.evaluate", { expression: `(async () => { ${code} })()`, awaitPromise: true, returnByValue: true });
  if (r.result?.exceptionDetails) throw new Error(r.result.exceptionDetails.exception?.description ?? "page error");
  return r.result?.result?.value;
}
const until = async (code, ms = 240000) => { const end = Date.now() + ms; while (Date.now() < end) { if (await js(`return !!(${code})`)) return; await sleep(200); } throw new Error(`Timed out waiting for: ${code}`); };

// The caption strip and the pointer exist only in the recording.
const DRESS = `if (!document.getElementById('rec-cap')) { const c = document.createElement('div'); c.id = 'rec-cap'; c.style.cssText = 'position:fixed;left:0;right:0;bottom:0;z-index:99;background:#14202b;color:#fff;font:500 25px/1.35 Barlow,sans-serif;padding:15px 40px;min-height:64px'; document.body.append(c); document.body.style.paddingBottom = '80px';
  const p = document.createElement('div'); p.id = 'rec-ptr'; p.style.cssText = 'position:fixed;left:700px;top:400px;width:22px;height:22px;margin:-11px;border-radius:50%;background:rgb(20 32 43/.35);border:2px solid #14202b;z-index:98;pointer-events:none;transition:left .55s,top .55s,transform .15s'; document.body.append(p); }`;
async function say(text, hold = 3500) {
  if (!VIDEO) return;
  await js(`${DRESS} document.getElementById('rec-cap').textContent = ${JSON.stringify(text)};`);
  await sleep(hold * 0.86);       // keeps the whole video under three minutes
}
async function click(sel, pause = 700) {
  await js(`const e = document.querySelector(${JSON.stringify(sel)}); if (!e) throw new Error('missing ${sel.replace(/'/g, "")}'); const r = e.getBoundingClientRect(); if (r.top < 60 || r.bottom > innerHeight - 110) e.scrollIntoView({ block: 'center', behavior: ${VIDEO ? "'smooth'" : "'instant'"} });`);
  if (VIDEO) {
    await sleep(650);
    await js(`${DRESS} const r = document.querySelector(${JSON.stringify(sel)}).getBoundingClientRect(), p = document.getElementById('rec-ptr'); p.style.left = r.left + Math.min(r.width / 2, 120) + 'px'; p.style.top = r.top + r.height / 2 + 'px';`);
    await sleep(650);
    await js(`const p = document.getElementById('rec-ptr'); p.style.transform = 'scale(.7)'; setTimeout(() => (p.style.transform = ''), 160);`);
  }
  await js(`document.querySelector(${JSON.stringify(sel)}).click();`);
  await sleep(pause);
}
const scroll = async (sel, block = "start", pause = 1200) => { await js(`document.querySelector(${JSON.stringify(sel)}).scrollIntoView({ block: '${block}', behavior: ${VIDEO ? "'smooth'" : "'instant'"} })`); await sleep(pause); };
const go = async (url) => { await send("Page.navigate", { url: APP + url }); await sleep(900); await until("document.readyState === 'complete'"); if (VIDEO) await js(DRESS); };
async function shot(name, sel) {
  if (VIDEO) return;
  const clip = sel ? await js(`const r = document.querySelector(${JSON.stringify(sel)}).getBoundingClientRect(); return { x: r.x + scrollX, y: r.y + scrollY, width: r.width, height: r.height, scale: 1 }`) : undefined;
  const r = await send("Page.captureScreenshot", { format: "png", captureBeyondViewport: !!sel, ...(clip ? { clip } : {}) });
  fs.writeFileSync(path.join(outDir, `${name}.png`), Buffer.from(r.result.data, "base64"));
  console.log("saved", name);
}
async function openSample(label) {
  await go("/check");
  await until("document.querySelectorAll('.sample').length > 4");
  await js(`[...document.querySelectorAll('.sample')].find((s) => s.querySelector('b').textContent === ${JSON.stringify(label)}).id = 'pick'`);
  await click("#pick");
}
async function read() {
  await click("#go");
  await until("document.querySelector('#timeline h2') && document.querySelector('#check')");
}

try {
  await send("Page.enable");
  await send("Runtime.enable");
  await send("Network.enable");
  await send("Emulation.setDeviceMetricsOverride", { width: W, height: H, deviceScaleFactor: VIDEO ? 1.3334 : 1.5, mobile: false });
  await go("/");
  await until("document.querySelector('#h svg')");
  if (VIDEO) await send("Page.startScreencast", { format: "jpeg", quality: 92, everyNthFrame: 1 });

  // The problem
  await say("This aircraft was never built. One laptop rendered both photos in 13 seconds.", 5500);
  await shot("landing");
  await scroll("#costs", "center");
  await say("Build photos, demo videos, CAD files and GitHub screenshots still count as proof. Every one of them can be faked.", 6000);
  await scroll("#study", "center");
  await say("People can hardly tell. In a Microsoft study, more than 12,500 people judged images as real or AI. They were right 62% of the time.", 6000);

  // The record
  await scroll("#seasons", "center");
  await say("PoE asks for the one thing nobody can make afterwards: a record that was kept while the work was being done.", 5500);
  await say("Both teams say they built from September to December. One logged as it worked. The other wrote its season in two days.", 6500);
  await shot("seasons", "#seasons");
  await go("/events/flyoff");
  await until("document.querySelector('.board')");
  await say("A competition can ask for the record from day one. The organiser sees every team, worked out from what they logged.", 6500);
  await shot("board", "#m .sheet");
  await go("/records/halcyon");
  await until("document.querySelector('.signal')");
  await scroll("#fig", "center");
  await say("One photo says in its own metadata that AI made it. One belongs to another team. The text says 84 A, and the team's own log stops at 54.", 7000);
  await shot("signs");
  await go("/records/kestrel");
  await until("document.querySelector('#logbox')");
  await click("#logbox summary", 300);
  await until("document.querySelector('.qrbox')");
  await scroll("#logbox", "center");
  await say("Teams log from a phone. The live code is made from the newest Bitcoin block, so nobody could know it earlier.", 6000);
  await shot("log", "#logbox");
  await scroll("#e18", "center");
  await say("PoE finds the code in the photo. This picture cannot be older than its block.", 4500);

  // The agent, for the organiser
  await go("/records/halcyon");
  await until("document.querySelector('#suggest')");
  await scroll("#spot", "center");
  speed = 5;
  await click("#suggest", 200);
  await say("The agent looks for the weakest places and drafts a spot check for each. Shown at 5 times speed.", 300);
  await until("document.querySelectorAll('#drafts form').length > 1");
  speed = 1;
  await scroll("#spot", "start");
  await say("It sends nothing. The organiser changes each request, or drops it.", 5000);
  await shot("spot", "#spot");

  // The agent, on a statement
  await openSample("Team Halcyon");
  await say("Now the team's own statement. Which parts are true?", 3500);
  await read();
  if (VIDEO) {
    const form = "#timeline form[data-signal]";
    if (await js(`return !!document.querySelector('${form}')`)) {
      await scroll(form, "center", 700);
      await say("Memory: when a person accepts an explanation, the agent keeps it for the next check of this record.", 200);
      await js(`const i = document.querySelector('${form} input'); i.focus(); for (const ch of 'The logger froze twice') { i.value += ch; await new Promise((r) => setTimeout(r, 35)); }`);
      noted = await js(`const f = document.querySelector('${form}'); return new Promise((done) => { const real = window.fetch; window.fetch = (u, o) => { if (String(u).endsWith('/explain')) { window.fetch = real; done({ url: String(u), signal: f.dataset.signal }); } return real(u, o); }; f.querySelector('button').click(); })`);
      await sleep(2600);
    }
    await scroll("body", "start", 700);
  }
  await click("#check");
  speed = 5;
  await say("The agent checks each claim. The model sees \"Author A\" in place of a name. Shown at 5 times speed.", 500);
  await until("document.querySelector('#sealbox h2') && document.querySelector('.verdict')");
  speed = 1;
  await sleep(600);
  await scroll("body", "start");
  await click("#annotated .mark.contradicted");
  await say("84 A is contradicted by the team's own log. Code worked that out. The model is not able to call a claim false.", 6500);
  await shot("findings");
  if (await js("return !!document.querySelector('#annotated .mark.not_found')")) {
    await click("#annotated .mark.not_found");
    await say("The agent does not accept a copied photo, or one that carries an AI label, as evidence. It says so, and suggests what to ask.", 6000);
    await shot("notfound");
  }
  await say("Nothing is signed until a person has decided on every finding.", 2500);
  const n = await js("return document.querySelectorAll('#annotated .mark').length");
  await js("document.querySelector('#annotated .mark').click()");
  for (let i = 0; i < n + 1 && await js("return /still need/.test(document.querySelector('#sealbox').textContent)"); i++) await click("#agree", VIDEO ? 350 : 200);
  await scroll("#sealbox", "center");
  await js("const r = document.querySelector('#reviewer'); r.value = 'Demo reviewer'; r.dispatchEvent(new Event('input'));");
  await click("#sf button");
  await until("document.querySelector('#sealbox .qr')");
  await sleep(700);
  await scroll("#sealbox", "center");
  await say("Signed, and its fingerprint is on its way into Bitcoin. No wallet and no fee.", 4500);
  await shot("signed", "#sealbox");
  const id = await js("return document.querySelector('#sealbox a.main').href.split('#')[1]");
  await js("document.querySelector('#tracebox details').open = true");
  await scroll("#tracebox");
  await say("Every step is a Future AGI trace: model calls, tools, and the checks.", 4500);
  await shot("trace", "#tracebox");

  // Anyone can verify
  await go(`/verify#${id}`);
  await until("document.querySelector('#out h2')");
  await say("Anyone can verify the report in their own browser.", 3500);
  await shot("verify");
  await js(`const b = await (await fetch('/api/seals/${id}')).json(); const c = b.attestation.claims.find((c) => c.verdict === 'contradicted') ?? b.attestation.claims[0]; c.verdict = 'proven'; const dt = new DataTransfer(); dt.items.add(new File([JSON.stringify(b)], 'edited.json')); const f = document.getElementById('file'); f.files = dt.files; f.dispatchEvent(new Event('change'));`);
  await until("document.querySelector('#out h2.error')");
  await say("The same file, with one verdict changed to proven. It fails at once.", 4500);

  // No record? GitHub works too
  await openSample("Dates changed afterwards");
  await say("No build record? The agent also checks GitHub.", 2500);
  await read();
  await scroll("#timeline");
  await say("Every commit here says August. Every one contains packages that npm first published in December.", 6500);
  await shot("timeline", "#timeline");

  // Does it work?
  await go("/evals.html");
  await until("document.querySelector('h1')");
  const [now, alone] = await js("const { runs } = await (await fetch('/api/evals')).json(); const add = (names, k) => names.reduce((t, n) => t + runs[n].summary[k], 0); return [['records1', 'heldout2-v4', 'recordsx', 'recordsy'], ['records1-raw', 'heldout2-raw', 'recordsx-raw', 'recordsy-raw']].map((l) => ({ correct: add(l, 'correct'), claims: add(l, 'claims'), bad: l.reduce((t, n) => t + runs[n].cases.flatMap((c) => c.claims).filter((c) => !c.ok.includes('proven') && !c.ok.includes('consistent')).length, 0), passed: add(l, 'false_clearances') }))");
  await say(`Four blind tests held ${now.bad} claims that nobody should approve. The model alone approved ${alone.passed}. PoE approved ${now.passed || "none"}. Over all ${now.claims} claims, PoE judged ${now.correct} correctly, the model alone ${alone.correct}.`, 11000);
  await shot("evals");
  await go("/");
  await say("AI can fake any photo. It cannot fake the past. Proof of Engineering (PoE).", 4000);
} finally {
  if (VIDEO) {
    // Take the demo's note out of the agent's memory again, so the next recording starts clean.
    if (noted) await fetch(new URL(noted.url, APP), { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ signal: noted.signal, note: "" }) }).catch(() => {});
    if (last) last.hold = Date.now() / 1000 - last.t;       // nothing follows the last frame, so give it its own time
    await send("Page.stopScreencast");
    const list = frames.map((f) => `file '${f.file}'\nduration ${Math.max(0.001, f.hold).toFixed(4)}`).join("\n") + "\n";
    fs.writeFileSync(path.join(outDir, "frames.txt"), list);
    console.log(`${frames.length} frames, ${frames.reduce((s, f) => s + f.hold, 0).toFixed(0)} seconds`);
  }
  ws.close();
  chrome.kill();
}
