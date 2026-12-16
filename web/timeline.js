// The caliper chart. One row per commit: the dot is the date written on it, the bar is the window
// that outside witnesses allow. A dot outside its window is a date that cannot be true.
const BLUE = "#2b45b8", RED = "#b92c1a", WINDOW = "#a9b5e6", LINE = "#ccd4d9";
const DAY = 864e5;
const fmt = (t) => new Date(t).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric", timeZone: "UTC" });

export function drawTimeline(fig, legend, table, o, esc) {
  const rows = o.commits.map((c) => ({ ...c, T: +new Date(c.t), B: c.nb ? +new Date(c.nb) : null, A: c.na ? +new Date(c.na) : null }));
  const W = Math.max(320, fig.clientWidth), small = W < 600, n = rows.length;
  const gap = n > 120 ? Math.max(1, 300 / n) : n > 40 ? 6 : 11, top = 34, H = top + n * gap + 34;
  const xs = rows.flatMap((r) => [r.T, r.B, r.A]).filter((v) => v != null);
  let lo = Math.min(...xs), hi = Math.max(...xs);
  const pad = Math.max((hi - lo) * 0.04, DAY / 2);
  lo -= pad;
  hi += pad;
  const L = 8, R = W - 8, x = (t) => L + ((t - lo) / (hi - lo)) * (R - L), y = (i) => top + i * gap + gap / 2;
  const thin = gap < 4, r = thin ? 1.8 : 4, bar = Math.max(1, Math.min(4, gap * 0.45));
  const line = (x1, x2, y1, y2, rest) => `<line x1="${x1}" x2="${x2}" y1="${y1}" y2="${y2}" ${rest}/>`;

  let s = "";
  for (const t of ticks(lo, hi, small ? 3 : 6)) s += line(x(t.t), x(t.t), top - 8, H - 26, `stroke="${LINE}"`) + `<text x="${Math.min(Math.max(x(t.t), 24), W - 24)}" y="${H - 8}" text-anchor="middle">${t.label}</text>`;
  rows.forEach((c, i) => {
    const a = c.B != null ? x(c.B) : L, b = c.A != null ? x(c.A) : R, Y = y(i);
    if (c.B != null || c.A != null) {
      s += line(a, Math.max(b, a + 1), Y, Y, `stroke="${WINDOW}" stroke-width="${bar}"`);
      if (!thin) for (const [v, px] of [[c.B, a], [c.A, b]]) if (v != null) s += line(px, px, Y - gap / 2, Y + gap / 2, `stroke="${BLUE}" stroke-width="2"`);
    }
    if (c.bad) s += line(x(c.T), c.T < (c.B ?? -Infinity) ? a : b, Y, Y, `stroke="${RED}" stroke-width="${thin ? 0.6 : 1}" stroke-dasharray="3 4" opacity=".55"`);
  });
  rows.forEach((c, i) => { s += `<circle cx="${x(c.T)}" cy="${y(i)}" r="${r}" fill="${c.bad ? RED : BLUE}" stroke="#fbfcfc" stroke-width="${thin ? 0 : 1.5}"/>`; });

  const it = o.things === "entries" ? "entry" : o.things === "commits and entries" ? "commit or entry" : "commit";
  const worst = rows.filter((c) => c.bad && c.B && c.T < c.B).sort((p, q) => q.B - q.T - (p.B - p.T))[0];
  if (worst) {
    const days = Math.round((worst.B - worst.T) / DAY);
    s += `<text class="note" x="${W / 2}" y="16" text-anchor="middle">${small ? `${days} days too early` : `Dated ${fmt(worst.T)}, yet it contains packages first published ${days} days later`}</text>`;
  }
  fig.innerHTML = `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="Date written on each ${it}, against the window outside evidence allows">${s}<rect x="0" y="${top}" width="${W}" height="${n * gap}" fill="transparent"/></svg><div class="tip" hidden></div>`;

  const svg = fig.firstChild, tip = fig.lastChild;
  svg.onpointermove = (e) => {
    const box = svg.getBoundingClientRect(), c = rows[Math.floor(((e.clientY - box.top) * (H / box.height) - top) / gap)];
    tip.hidden = !c;
    if (!c) return;
    const window = c.B && c.A ? `Could only be made between ${fmt(c.B)} and ${fmt(c.A)}` : c.B ? `Could not exist before ${fmt(c.B)}` : c.A ? `Existed by ${fmt(c.A)}` : "No outside evidence", told = c.late && c.logged ? `<br>Written down on ${fmt(c.logged)}` : "";
    tip.innerHTML = `<b>${esc(c.id)}</b> ${esc(c.msg)}<br>Dated ${fmt(c.T)}<br>${window}${told}`;
    tip.style.left = `${Math.min(Math.max(0, e.clientX - box.left + 16), box.width - tip.offsetWidth)}px`;
    tip.style.top = `${e.clientY - box.top + 16}px`;
  };
  svg.onpointerleave = () => (tip.hidden = true);

  const dot = (fill) => `<svg width="12" height="12"><circle cx="6" cy="6" r="4" fill="${fill}"/></svg>`;
  legend.innerHTML = `${rows.some((c) => !c.bad) ? `<span>${dot(BLUE)}Date on the ${it}</span>` : ""}${worst || rows.some((c) => c.bad) ? `<span>${dot(RED)}Date on the ${it}, impossible</span>` : ""}<span><svg width="34" height="12"><path d="M1 1v10M33 1v10" stroke="${BLUE}" stroke-width="2"/><path d="M1 6h32" stroke="${WINDOW}" stroke-width="4"/></svg>When it could really have been made</span>`;
  table.innerHTML = `<table><tr><th>${it[0].toUpperCase() + it.slice(1)}</th><th>${it === "entry" ? "Text" : "Message"}</th><th>Date on it</th><th>Not before</th><th>Not after</th></tr>${rows.slice(0, 200).map((c) => `<tr><td>${esc(c.id)}</td><td>${esc(c.msg)}</td><td${c.bad ? ' class="error"' : ""}>${fmt(c.T)}</td><td>${c.B ? fmt(c.B) : "unknown"}</td><td>${c.A ? fmt(c.A) : "unknown"}</td></tr>`).join("")}</table>`;
}

function ticks(lo, hi, want) {
  const days = (hi - lo) / DAY, out = [];
  const label = (t, f) => new Date(t).toLocaleDateString("en-GB", { ...f, timeZone: "UTC" });
  if (days > 75) {
    const step = [1, 2, 3, 6, 12, 24, 60].find((m) => days / 30.4 / m <= want) || 120, d = new Date(lo);
    for (let m = Math.ceil((d.getUTCFullYear() * 12 + d.getUTCMonth() + 1) / step) * step; ; m += step) {
      const t = Date.UTC(Math.floor(m / 12), m % 12, 1);
      if (t > hi) break;
      out.push({ t, label: step >= 12 ? String(Math.floor(m / 12)) : label(t, days > 300 ? { month: "short", year: "numeric" } : { day: "numeric", month: "short" }) });
    }
  } else {
    const step = [1, 2, 5, 7, 14, 30].find((k) => days / k <= want) || 30;
    for (let t = Math.ceil(lo / DAY) * DAY; t < hi; t += step * DAY) out.push({ t, label: label(t, { day: "numeric", month: "short" }) });
  }
  return out;
}
