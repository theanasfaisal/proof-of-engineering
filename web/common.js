// What every page needs: escaping, calls to the server with the right key, dates.
export const $ = (id) => document.getElementById(id);
export const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
export const fmt = (t, o = {}) => new Date(t).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric", timeZone: "UTC", ...o }).replace("Sept", "Sep");
export const clock = (t) => new Date(t).toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit", timeZone: "UTC" }) + " UTC";
export const plural = (n, what, many = `${what}s`) => `${n} ${n === 1 ? what : many}`;
export const DAY = 864e5;

// A private link carries its key after the #, which browsers never send to a server by themselves.
// An organiser who opens a team's record from the board brings the event's key, which is not kept for the record.
const hash = new URLSearchParams(location.hash.slice(1)), given = hash.get("key"), guest = hash.get("organiser");
const asked = new URLSearchParams(location.search).get("record");
const place = asked ? `records/${asked}` : location.pathname.split("/").slice(1, 3).join("/");
export const keyOf = (where = place) => { try { return localStorage.getItem(`poe:${where}`) || ""; } catch { return ""; } };
export const keepKey = (where, key) => { try { localStorage.setItem(`poe:${where}`, key); } catch { /* private window: the link still works */ } };
if (given) keepKey(place, given);
const key = guest || given || keyOf();
export const carry = guest ? `#organiser=${encodeURIComponent(guest)}` : key ? `#key=${encodeURIComponent(key)}` : "";
export const known = (kind) => { try { return Object.keys(localStorage).filter((k) => k.startsWith(`poe:${kind}/`)).map((k) => [k.slice(5 + kind.length), localStorage.getItem(k)]); } catch { return []; } };

export async function api(path, opts = {}) {
  const r = await fetch(path, { ...opts, headers: { ...(key ? { "X-PoE-Key": key } : {}), ...opts.headers } });
  const d = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(typeof d.detail === "string" ? d.detail : `The server answered ${r.status}.`);
  return d;
}
export const send = (path, body) => api(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
export const withKey = (url) => (key ? `${url}${url.includes("?") ? "&" : "?"}key=${encodeURIComponent(key)}` : url);

// One season, one line per entry. The dot is the moment the entry was logged. A bar runs back to the day
// the work is said to have happened, so a season that was written up at the end shows as a fan of bars.
export function season(box, entries, { from, to, row = 11, label = true } = {}) {
  const BLUE = "#2b45b8", RED = "#b92c1a", LINE = "#ccd4d9";
  const rows = entries.filter((e) => e.kind !== "request" && e.kind !== "confirm").map((e) => ({ n: e.n, text: e.text, at: +new Date(e.at), work: e.work_date ? +new Date(`${e.work_date}T12:00:00Z`) : null }));
  const lo = from ? +new Date(from) : Math.min(...rows.map((r) => r.work ?? r.at)) - 3 * DAY, hi = to ? +new Date(to) : Math.max(...rows.map((r) => r.at)) + 3 * DAY;
  const W = Math.max(280, box.clientWidth), H = rows.length * row + 34, x = (t) => 8 + ((t - lo) / (hi - lo)) * (W - 16), y = (i) => 6 + i * row + row / 2;
  let s = "";
  for (let d = new Date(lo), m = Date.UTC(d.getUTCFullYear(), d.getUTCMonth() + 1, 1); m < hi; m = Date.UTC(new Date(m).getUTCFullYear(), new Date(m).getUTCMonth() + 1, 1))
    s += `<line x1="${x(m)}" x2="${x(m)}" y1="0" y2="${H - 24}" stroke="${LINE}"/><text x="${Math.min(x(m), W - 24)}" y="${H - 6}" text-anchor="middle">${new Date(m).toLocaleDateString("en-GB", { month: "short", timeZone: "UTC" })}</text>`;
  rows.forEach((r, i) => {
    const late = r.work && r.at - r.work > 7.5 * DAY;
    if (r.work) s += `<line x1="${x(r.work)}" x2="${x(r.at)}" y1="${y(i)}" y2="${y(i)}" stroke="${late ? RED : BLUE}" stroke-width="${late ? 2 : 1.5}" opacity="${late ? 0.45 : 0.4}"/><circle cx="${x(r.work)}" cy="${y(i)}" r="2.6" fill="#fbfcfc" stroke="${late ? RED : BLUE}" stroke-width="1.5"/>`;
    s += `<circle cx="${x(r.at)}" cy="${y(i)}" r="4" fill="${late ? RED : BLUE}" stroke="#fbfcfc" stroke-width="1.5"/>`;
  });
  const lates = rows.filter((r) => r.work && r.at - r.work > 7.5 * DAY).length;
  box.classList.add("figure");
  box.innerHTML = `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="${rows.length} entries, ${lates} of them written more than a week after the work">${s}<rect width="${W}" height="${H - 24}" fill="transparent"/></svg><div class="tip" hidden></div>${label ? `<div class="legend" style="margin-top:8px"><span><svg width="12" height="12"><circle cx="6" cy="6" r="4" fill="${BLUE}"/></svg>Logged at the time</span>${lates ? `<span><svg width="40" height="12"><path d="M4 6h30" stroke="${RED}" stroke-width="2" opacity=".45"/><circle cx="4" cy="6" r="2.6" fill="#fbfcfc" stroke="${RED}" stroke-width="1.5"/><circle cx="34" cy="6" r="4" fill="${RED}"/></svg>Day the work is said to have happened, and day it was logged</span>` : ""}</div>` : ""}`;
  const svg = box.firstChild, tip = svg.nextSibling;
  svg.onpointermove = (e) => {
    const b = svg.getBoundingClientRect(), r = rows[Math.floor(((e.clientY - b.top) * (H / b.height) - 6) / row)];
    tip.hidden = !r;
    if (!r) return;
    tip.innerHTML = `<b>Entry ${r.n}</b> ${esc(r.text.slice(0, 90))}<br>Logged ${fmt(r.at)}${r.work ? `<br>Work said to be from ${fmt(r.work)}` : ""}`;
    tip.style.left = `${Math.min(Math.max(0, e.clientX - b.left + 16), b.width - tip.offsetWidth)}px`;
    tip.style.top = `${e.clientY - b.top + 16}px`;
  };
  svg.onpointerleave = () => (tip.hidden = true);
}
