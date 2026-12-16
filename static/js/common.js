// Shared helpers for every BidSure page.
const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const ICON = { pass: "✓", fail: "✕", review: "!" };
const WORD = { pass: "Meets", fail: "Does not meet", review: "Needs review" };
const VK = v => v === "Qualified" ? "pass" : v === "Not qualified" ? "fail" : "review";
const REDUCE = matchMedia("(prefers-reduced-motion: reduce)").matches;
const sleep = ms => new Promise(r => setTimeout(r, REDUCE ? 0 : ms));

// Lucide-style line icons (stroke, 24 grid)
const I = {
  grid: '<rect x="3" y="3" width="7" height="7" rx="1.5"/><rect x="14" y="3" width="7" height="7" rx="1.5"/><rect x="3" y="14" width="7" height="7" rx="1.5"/><rect x="14" y="14" width="7" height="7" rx="1.5"/>',
  list: '<path d="M8 6h13M8 12h13M8 18h13M3 6h.01M3 12h.01M3 18h.01"/>',
  table: '<rect x="3" y="3" width="18" height="18" rx="2"/><path d="M3 9h18M3 15h18M9 3v18M15 3v18"/>',
  shield: '<path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/><path d="M12 8v4M12 16h.01"/>',
  sliders: '<path d="M4 21v-7M4 10V3M12 21v-9M12 8V3M20 21v-5M20 12V3M1 14h6M9 8h6M17 16h6"/>',
  book: '<path d="M4 19.5A2.5 2.5 0 0 1 6.5 17H20V3H6.5A2.5 2.5 0 0 0 4 5.5z"/><path d="M4 19.5V21h16"/>',
  chat: '<path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/>',
  clock: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
  play: '<path d="M6 4l14 8-14 8z"/>',
  file: '<path d="M14 3H6a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V9z"/><path d="M14 3v6h6"/>',
  download: '<path d="M12 3v12M7 10l5 5 5-5M5 21h14"/>',
  upload: '<path d="M12 21V9M7 14l5-5 5 5M5 3h14"/>',
  search: '<circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/>',
  print: '<path d="M6 9V3h12v6M6 18H4a2 2 0 0 1-2-2v-5a2 2 0 0 1 2-2h16a2 2 0 0 1 2 2v5a2 2 0 0 1-2 2h-2"/><rect x="6" y="14" width="12" height="7"/>',
  mail: '<rect x="3" y="5" width="18" height="14" rx="2"/><path d="m3 7 9 6 9-6"/>',
  scan: '<path d="M3 7V5a2 2 0 0 1 2-2h2M17 3h2a2 2 0 0 1 2 2v2M21 17v2a2 2 0 0 1-2 2h-2M7 21H5a2 2 0 0 1-2-2v-2M3 12h18"/>',
  plus: '<path d="M12 5v14M5 12h14"/>',
  net: '<circle cx="5" cy="6" r="2.5"/><circle cx="19" cy="6" r="2.5"/><circle cx="12" cy="19" r="2.5"/><path d="M7 7.5l3.5 9.5M17 7.5l-3.5 9.5M7.5 6h9"/>',
  arrow: '<path d="M5 12h14M13 6l6 6-6 6"/>',
  check: '<path d="m5 12 5 5 9-10"/>',
  cmd: '<path d="M9 6a3 3 0 1 0-3 3h12a3 3 0 1 0-3-3v12a3 3 0 1 0 3-3H6a3 3 0 1 0 3 3z"/>',
};
const icon = (n, cls = "icon") => `<svg class="${cls}" viewBox="0 0 24 24" aria-hidden="true">${I[n] || ""}</svg>`;

async function api(url, opts = {}) {
  const r = await fetch(url, opts);
  const ct = r.headers.get("content-type") || "";
  const body = ct.includes("json") ? await r.json() : await r.text();
  if (!r.ok) throw new Error(body.error || body.detail || "Something went wrong. Try again.");
  return body;
}
const post = (url, data) => api(url, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(data) });
function money(v) {
  if (v == null) return "–";
  if (v >= 1e7) return "₹" + (v / 1e7).toFixed(2) + " cr";
  if (v >= 1e5) return "₹" + (v / 1e5).toFixed(2) + " lakh";
  return "₹" + Number(v).toLocaleString("en-IN");
}
function dmy(iso) { if (!iso) return "–"; const [y, m, d] = iso.slice(0, 10).split("-"); return `${d}-${m}-${y}`; }
function when(ts) { const d = new Date(ts * 1000); return d.toLocaleDateString("en-IN", { day: "2-digit", month: "short" }) + ", " + d.toLocaleTimeString("en-IN", { hour: "2-digit", minute: "2-digit" }); }
const chip = (s, txt) => `<span class="chip ${s}"><i>${ICON[s] || "•"}</i>${txt || WORD[s]}</span>`;
const stamp = (v, land) => `<span class="stamp ${VK(v)} ${land ? "land" : ""}">${esc(v)}</span>`;
const riskBadge = r => `<span class="risk ${r.level}" title="${esc(r.reasons.map(x => x.reason + " (+" + x.points + ")").join("; ") || "No risk signals")}"><span class="m"><span></span><span></span><span></span></span>${r.level} risk</span>`;
function gauge(pct, size = 64) {
  const r = 26, c = 2 * Math.PI * r, col = pct >= 100 ? "var(--pass)" : pct >= 70 ? "var(--review)" : "var(--fail)";
  return `<div class="gauge" style="width:${size}px;height:${size}px" role="img" aria-label="${pct}% of rules met"><svg viewBox="0 0 64 64"><circle class="tr" cx="32" cy="32" r="${r}"/><circle class="v" cx="32" cy="32" r="${r}" stroke="${col}" stroke-dasharray="${c}" stroke-dashoffset="${c}" data-off="${c * (1 - pct / 100)}"/></svg><b>${pct}</b></div>`;
}
function animateGauges(root = document) { requestAnimationFrame(() => setTimeout(() => $$(".gauge .v", root).forEach(v => v.style.strokeDashoffset = v.dataset.off), 30)); }
function countUp(el, to, ms = 1200) {
  if (REDUCE) { el.textContent = to.toLocaleString("en-IN"); return; }
  const t0 = performance.now();
  const f = t => { const p = Math.min(1, (t - t0) / ms), e = 1 - Math.pow(1 - p, 3); el.textContent = Math.round(to * e).toLocaleString("en-IN"); if (p < 1) requestAnimationFrame(f); };
  requestAnimationFrame(f);
}
function toast(msg, ms = 2800) {
  let t = $(".toast");
  if (!t) { t = document.createElement("div"); t.className = "toast"; t.setAttribute("role", "status"); document.body.append(t); }
  t.textContent = msg; t.classList.add("on");
  clearTimeout(t._h); t._h = setTimeout(() => t.classList.remove("on"), ms);
}

function nav(active) {
  const el = document.createElement("header");
  el.className = "nav";
  el.innerHTML = `
    <a class="brand" href="/" aria-label="BidSure home">
      <svg width="30" height="30" viewBox="0 0 34 34" aria-hidden="true"><rect x="4" y="3" width="21" height="27" rx="3.5" fill="#D9DFE7"/><path d="M9 11h11M9 16h11M9 21h6" stroke="#0D1015" stroke-width="2" stroke-linecap="round"/><circle cx="24" cy="24" r="8" fill="#38D3BD" stroke="#0D1015" stroke-width="2.5"/><path d="m20.5 24 2.4 2.4 4.6-4.8" fill="none" stroke="#04211C" stroke-width="2.3" stroke-linecap="round" stroke-linejoin="round"/></svg>
      <b>BidSure</b></a>
    <img class="college" src="/static/img/gndec-logo.png" alt="Guru Nanak Dev Engineering College, Bidar logo" width="42" height="46">
    <div class="team"><b>Team ClearBid: Shaik Fahad · Shaik Adnan · Shivsharan Reddy</b><br>Guide: Mr. Guruprasad · Computer Science & Engineering · Guru Nanak Dev Engineering College, Bidar</div>
    <nav class="links" aria-label="Main">
      <a href="/" class="${active === "home" ? "on" : ""}">Home</a>
      <a href="/how" class="${active === "how" ? "on" : ""}">How it works</a>
      <a href="/officer" class="${active === "officer" ? "on" : ""}">Officer</a>
      <a href="/vendor" class="${active === "vendor" ? "on" : ""}">Vendor</a>
    </nav>`;
  document.body.prepend(el);
}

// ---------- evidence viewer: the real page, with a box around the line a result is based on
function Viewer(root) {
  const self = { docs: [], cur: null, page: 1 };
  root.innerHTML = `<div class="vt">${icon("file")}<b id="vname">Select a result to see its evidence</b><span class="sp"></span>
      <button class="btn xs ghost" id="vprev" aria-label="Previous page">‹</button><span class="hint" id="vpg"></span><button class="btn xs ghost" id="vnext" aria-label="Next page">›</button>
      <a class="btn xs ghost" id="vorig" target="_blank" rel="noopener">Original</a></div>
    <div class="paper" id="vpaper"><div class="pg" id="vpgwrap"><div class="empty" style="padding:120px 20px;color:#556">The document page appears here</div></div></div>
    <div class="doctabs" id="vtabs"></div>`;
  self.setDocs = docs => {
    self.docs = docs;
    $("#vtabs", root).innerHTML = docs.map(d => `<button data-d="${d.id}" class="${(d.findings || []).some(f => f.level === "alert") ? "warn" : ""}" title="${esc(d.label)}">${esc(d.filename.replace(/^\d+_/, "").replace(/\.(pdf|png|jpe?g)$/i, "").replace(/_/g, " "))}</button>`).join("");
    $$("#vtabs button", root).forEach(b => b.onclick = () => self.show(+b.dataset.d, 1));
  };
  self.show = (docId, page = 1, box = null, status = "pass") => {
    const d = self.docs.find(x => x.id === docId) || { id: docId, filename: "Document", pages: 1, findings: [] };
    self.cur = d; self.page = page;
    $("#vname", root).textContent = d.filename;
    $("#vpg", root).textContent = `${page} / ${d.pages || 1}`;
    $("#vorig", root).href = `/api/documents/${docId}/file`;
    $("#vprev", root).onclick = () => page > 1 && self.show(docId, page - 1);
    $("#vnext", root).onclick = () => page < (d.pages || 1) && self.show(docId, page + 1);
    $$("#vtabs button", root).forEach(b => b.classList.toggle("on", +b.dataset.d === docId));
    const fx = (d.findings || []).filter(f => f.bbox && f.page === page);
    const w = $("#vpgwrap", root);
    w.innerHTML = `<img src="/api/documents/${docId}/page/${page}.png" alt="Page ${page} of ${esc(d.filename)}"><div class="scan"></div>` +
      fx.map(f => `<div class="box fx" style="${pos(f.bbox, .006)}" title="${esc(f.title)}"></div>`).join("") +
      (box ? `<div class="box ev ${status}" style="${pos(box, .008)}"></div>` : "");
    const img = $("img", w);
    img.onload = () => { const b = $(".box.ev", w) || $(".box.fx", w), pp = $("#vpaper", root); if (b && pp) pp.scrollTo({ top: Math.max(0, b.offsetTop - pp.clientHeight / 3), behavior: REDUCE ? "auto" : "smooth" }); };
  };
  return self;
}
function pos(b, pad = 0) { return `left:${(b[0] - pad) * 100}%;top:${(b[1] - pad) * 100}%;width:${(b[2] - b[0] + 2 * pad) * 100}%;height:${(b[3] - b[1] + 2 * pad) * 100}%`; }

function resultHtml(r, opts = {}) {
  const e = (r.evidence || [])[0];
  const dec = opts.decide ? `<button class="ovr" data-ovr>${r.auto_status ? "Change the officer decision" : "Override this result"}</button><div class="decide" data-c="${r.id}">
      <input placeholder="Reason for your decision (goes into the audit trail)" aria-label="Reason for decision on clause ${esc(r.clause)}" value="${esc(r.officer_note || "")}">
      <button class="btn xs ghost" data-s="pass">Accept</button><button class="btn xs ghost" data-s="review">Hold</button><button class="btn xs ghost" data-s="fail">Reject</button>
      ${r.auto_status ? `<button class="btn xs ghost" data-s="auto">Undo</button>` : ""}</div>` : "";
  return `<div class="res" data-rid="${r.id}" ${e ? `data-doc="${e.doc_id}" data-page="${e.page}" data-box="${e.bbox ? e.bbox.join(",") : ""}"` : ""} data-st="${r.status}" tabindex="0">
    <div class="dot ${r.status}" aria-label="${WORD[r.status]}">${ICON[r.status]}</div><div>
    <b>${esc(r.label)}</b><span class="cl">${esc(r.clause)}</span>
    <p>${esc(r.detail)}</p>
    ${r.auto_status ? `<div class="onote">Officer changed this from “${WORD[r.auto_status]}”: ${esc(r.officer_note)}</div>` : ""}
    ${r.fix && r.status !== "pass" ? `<div class="fix">${esc(r.fix)}</div>` : ""}
    ${e ? `<div class="hint" style="margin-top:6px">${icon("file", "icon")} <span style="vertical-align:3px">${esc(e.doc)} · page ${e.page}</span></div>` : ""}${dec}</div></div>`;
}
function wireResults(root, viewer) {
  $$(".res", root).forEach(el => {
    const go = () => {
      $$(".res", root).forEach(x => x.classList.remove("sel")); el.classList.add("sel");
      if (el.dataset.doc) viewer.show(+el.dataset.doc, +el.dataset.page || 1, el.dataset.box ? el.dataset.box.split(",").map(Number) : null, el.dataset.st);
    };
    el.addEventListener("click", e => { if (!e.target.closest(".decide,.ovr")) go(); });
    el.addEventListener("keydown", e => { if (e.key === "Enter" && e.target === el) go(); });
  });
}

// ---------- command palette (Ctrl/⌘ K)
function palette(items) {
  let el = $(".palette");
  if (!el) {
    document.body.insertAdjacentHTML("beforeend", `<div class="scrim" id="pscrim"></div><div class="palette" role="dialog" aria-label="Command palette"><input placeholder="Jump to a bidder, view or action…" aria-label="Search commands"><div class="list"></div></div>`);
    el = $(".palette");
    $("#pscrim").onclick = () => close();
    $("input", el).oninput = () => draw();
    $("input", el).onkeydown = e => {
      const its = $$(".it", el); let i = its.findIndex(x => x.classList.contains("on"));
      if (e.key === "ArrowDown") { i = Math.min(its.length - 1, i + 1); e.preventDefault(); }
      else if (e.key === "ArrowUp") { i = Math.max(0, i - 1); e.preventDefault(); }
      else if (e.key === "Enter") { its[i]?.click(); return; }
      else if (e.key === "Escape") { close(); return; } else return;
      its.forEach((x, k) => x.classList.toggle("on", k === i)); its[i]?.scrollIntoView({ block: "nearest" });
    };
  }
  const st = { items };
  function draw() {
    const q = $("input", el).value.toLowerCase();
    const list = st.items().filter(x => !q || x.label.toLowerCase().includes(q) || (x.hint || "").toLowerCase().includes(q)).slice(0, 30);
    $(".list", el).innerHTML = list.map((x, k) => `<div class="it ${k ? "" : "on"}" data-k="${k}">${icon(x.icon || "arrow")}${esc(x.label)}<small>${esc(x.hint || "")}</small></div>`).join("") || `<div class="empty">No match</div>`;
    $$(".it", el).forEach((d, k) => d.onclick = () => { close(); list[k].run(); });
  }
  function open() { $("#pscrim").classList.add("on"); el.classList.add("on"); $("input", el).value = ""; draw(); setTimeout(() => $("input", el).focus(), 20); }
  function close() { $("#pscrim").classList.remove("on"); el.classList.remove("on"); }
  document.addEventListener("keydown", e => { if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") { e.preventDefault(); el.classList.contains("on") ? close() : open(); } });
  return { open, close };
}

// reveal-on-scroll for elements with .reveal
function reveals() {
  if (REDUCE || !("IntersectionObserver" in window)) { $$(".reveal").forEach(e => e.classList.remove("reveal")); return; }
  const io = new IntersectionObserver(es => es.forEach(e => { if (e.isIntersecting) { e.target.animate([{ opacity: 0, transform: "translateY(18px)" }, { opacity: 1, transform: "none" }], { duration: 600, easing: "cubic-bezier(.2,.8,.2,1)", fill: "forwards", delay: (+e.target.dataset.d || 0) * 80 }); io.unobserve(e.target); } }), { threshold: .15 });
  $$(".reveal").forEach(e => io.observe(e));
}
