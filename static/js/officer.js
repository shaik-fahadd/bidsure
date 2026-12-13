nav("officer");
let TS = [], T = null, EV = null, VIEW = "overview", TID = null;
const VIEWS = [["overview", "Overview", "grid"], ["bids", "Ranked bids", "list"], ["matrix", "Compliance matrix", "table"], ["risk", "Risk & forensics", "shield"],
  ["whatif", "What-if thresholds", "sliders"], ["rules", "Tender rules", "book"], ["ask", "Ask the tender", "chat"], ["audit", "Audit trail", "clock"]];

function rail() {
  const nf = EV ? EV.bids.reduce((a, b) => a + b.findings.length, 0) + EV.flags.length : 0;
  $("#rail").innerHTML = `
    <div class="tsel"><label class="hint" for="tsel">Tender</label>
      <select id="tsel">${TS.map(t => `<option value="${t.id}" ${t.id === TID ? "selected" : ""}>${esc(t.title)}</option>`).join("")}</select></div>
    <div class="lbl">Evaluate</div>
    ${VIEWS.map(([k, l, ic]) => `<button data-v="${k}" class="${VIEW === k ? "on" : ""}">${icon(ic)}${l}${k === "bids" && EV ? `<span class="n">${EV.bids.length}</span>` : ""}${k === "risk" && nf ? `<span class="n red">${nf}</span>` : ""}${k === "rules" && T ? `<span class="n">${T.criteria.length}</span>` : ""}</button>`).join("")}
    <div class="lbl">Act</div>
    <a href="/report/${TID}" target="_blank" rel="noopener">${icon("print")}Evaluation report</a>
    <a href="/api/tenders/${TID}/export.csv">${icon("download")}Export CSV</a>
    <a href="/#live">${icon("play")}Watch a live run</a>
    <button data-v="add" class="${VIEW === "add" ? "on" : ""}">${icon("plus")}Add a tender</button>
    <div class="sp" style="margin-top:auto;padding:12px;font-size:12px;color:var(--dim)">Press <span class="kbd">Ctrl</span> <span class="kbd">K</span> to jump anywhere</div>`;
  $("#tsel").onchange = e => go(`t${e.target.value}`);
  $$("#rail [data-v]").forEach(b => b.onclick = () => go(`t${TID}/${b.dataset.v}`));
}
function go(h) { if (location.hash !== "#" + h) location.hash = h; else route(); }

async function load(tid) {
  TID = tid;
  EV = await api(`/api/tenders/${tid}/evaluation`);
  T = EV.tender;
}

function head(extra = "") {
  const i = T.info;
  return `<div class="topline"><div style="min-width:0;flex:1"><div class="hint">${esc(i.issuer || "")}</div><h1>${esc(T.title)}</h1>
    <div class="facts"><div><span>Tender</span><b class="id">${esc(i.tender_no || "–")}</b></div><div><span>Estimate</span><b>${money(i.estimated_cost)}</b></div><div><span>EMD</span><b>${money(i.emd)}</b></div><div><span>Bids due</span><b>${dmy(i.due_date)}</b></div><div><span>Validity</span><b>${i.validity_days || "–"} days</b></div></div></div>
    <div class="acts">${extra}${T.document ? `<a class="btn sm ghost" href="/api/documents/${T.document.id}/file" target="_blank" rel="noopener">${icon("file")}Tender PDF</a>` : ""}<a class="btn sm primary" href="/report/${TID}" target="_blank" rel="noopener">${icon("print")}Evaluation report</a></div></div>`;
}

const bidCard = b => `<div class="bidcard reveal" data-b="${b.id}" tabindex="0" role="button" aria-label="Open ${esc(b.name)}">
  <div class="rk">${b.rank}</div>${gauge(b.score)}
  <div style="min-width:0"><div class="nm">${esc(b.name)}</div>
    <div class="meta"><span>${b.passed}/${b.total} rules met</span>${riskBadge(b.risk)}<span>${b.docs.length} documents</span>${b.findings.length ? `<span style="color:var(--fail)">${b.findings.length} forensic finding${b.findings.length > 1 ? "s" : ""}</span>` : ""}</div>
    <div class="segs">${b.results.map(r => `<span class="${r.status}" title="${esc(r.clause + " " + r.label + ": " + WORD[r.status])}"></span>`).join("")}</div></div>
  <div>${stamp(b.verdict)}</div></div>`;
function wireCards(root) { $$("[data-b]", root).forEach(c => { c.onclick = () => go(`t${TID}/b${c.dataset.b}`); c.onkeydown = e => e.key === "Enter" && c.click(); }); animateGauges(root); reveals(); }

// ---------------------------------------------------------------- views
const V = {};
V.overview = () => {
  const s = EV.stats;
  const k = [["Bids received", s.bids, `${EV.bids.filter(b => b.status === "submitted").length} submitted`], ["Qualified", s.qualified, `of ${s.bids} bids`], ["Average compliance", s.avg_score + "%", `${s.checks} rule checks`],
    ["Documents read", s.documents, `${s.ocr_docs} by OCR · ${s.pages} pages`], ["Forensic findings", s.findings + EV.flags.length, `${EV.flags.length} cross-bid flag${EV.flags.length === 1 ? "" : "s"}`], ["Read time per document", s.avg_ms + " ms", "text layer + OCR"]];
  const max = s.bids || 1;
  return head() + `<div class="kpis">${k.map((x, i) => `<div class="kpi reveal" data-d="${i}"><span>${x[0]}</span><b data-n="${typeof x[1] === "number" ? x[1] : ""}">${x[1]}</b><small>${x[2]}</small></div>`).join("")}</div>
  <div class="grid2">
    <div><h3 style="font-size:20px;margin:6px 0 12px">Ranking</h3><div class="bids">${EV.bids.map(bidCard).join("") || `<div class="panel empty">No bids yet. Vendors submit from the vendor desk.</div>`}</div></div>
    <div style="display:grid;gap:16px;align-content:start">
      <div class="panel reveal"><h3>Where bids fall short</h3><div class="bars">${s.per_rule.map(r => `<div class="row"><span class="lab" title="${esc(r.label)}"><b>${r.clause}</b>${esc(r.label)}</span><span class="track">${["pass", "review", "fail"].map(st => r[st] ? `<i style="width:${r[st] / max * 100}%;background:var(--${st})" title="${r[st]} ${WORD[st].toLowerCase()}"></i>` : "").join("")}</span><span class="v">${r.fail ? r.fail + " ✕" : ""}</span></div>`).join("")}</div>
        <div class="legend"><span><i style="background:var(--pass)"></i>Meets</span><span><i style="background:var(--review)"></i>Needs review</span><span><i style="background:var(--fail)"></i>Does not meet</span></div></div>
      <div class="panel reveal"><h3>Risk signals</h3>${EV.bids.filter(b => b.risk.score).map(b => `<div style="padding:10px 0;border-bottom:1px solid var(--inlay)"><div style="display:flex;justify-content:space-between;gap:10px"><b>${esc(b.name)}</b>${riskBadge(b.risk)}</div>${b.risk.reasons.map(r => `<div class="hint" style="display:flex;justify-content:space-between"><span>${esc(r.reason)}</span><span class="mono">+${r.points}</span></div>`).join("")}</div>`).join("") || `<p class="hint">No risk signals.</p>`}
        <button class="btn sm ghost" style="margin-top:12px" data-goto="risk">Open risk & forensics</button></div>
    </div></div>`;
};
V.overview.after = root => { wireCards(root); $$("[data-goto]", root).forEach(b => b.onclick = () => go(`t${TID}/${b.dataset.goto}`)); $$(".kpi b[data-n]", root).forEach(b => b.dataset.n && countUp(b, +b.dataset.n, 900)); };

V.bids = () => head() + `<div class="bids">${EV.bids.map(bidCard).join("") || `<div class="panel empty">No bids yet.</div>`}</div>`;
V.bids.after = wireCards;

V.matrix = () => head() + `<div class="matrix"><table><thead><tr><th>Bidder</th>${T.criteria.map(c => `<th><small>${esc(c.clause)}</small>${esc(c.label.replace(/^(Valid |Minimum )/, ""))}</th>`).join("")}<th>Result</th></tr></thead>
  <tbody>${EV.bids.map(b => `<tr><td><b>${b.rank}. ${esc(b.name)}</b><div class="hint">${riskBadge(b.risk)}</div></td>${b.results.map(r => `<td><button class="cell ${r.status} ${r.auto_status ? "ov" : ""}" data-b="${b.id}" data-c="${r.id}" aria-label="${esc(b.name)}, ${esc(r.label)}: ${WORD[r.status]}" title="${esc(r.detail)}">${ICON[r.status]}</button></td>`).join("")}<td>${stamp(b.verdict)}</td></tr>`).join("")}</tbody></table></div>
  <div class="legend"><span><i style="background:var(--pass)"></i>Meets</span><span><i style="background:var(--fail)"></i>Does not meet</span><span><i style="background:var(--review)"></i>Needs review</span><span><i style="box-shadow:0 0 0 2px var(--silver)"></i>Decided by officer</span><span>Select a cell to open the evidence.</span></div>`;
V.matrix.after = root => $$(".cell", root).forEach(c => c.onclick = () => go(`t${TID}/b${c.dataset.b}/${c.dataset.c}`));

V.risk = () => {
  const all = EV.bids.flatMap(b => b.findings.map(f => ({ ...f, bid: b })));
  return head() + `<div class="grid2">
    <div class="panel"><h3>Connections between bidders</h3><p class="hint" style="margin-top:-6px">Bidders are linked when they share a phone, e-mail, PAN, GSTIN, EMD reference or an identical file.</p>${netSvg()}</div>
    <div style="display:grid;gap:16px;align-content:start">
      <div class="panel"><h3>Cross-bid flags</h3>${EV.flags.map(f => `<div class="finding warn"><div class="ic">!</div><div><b>Same ${esc(f.kind)}: <span class="id">${esc(f.value)}</span></b><p>${esc(f.names.join(" and "))}. The tender allows these bids to be examined together for collusion.</p></div></div>`).join("") || `<p class="hint">No shared details between bidders.</p>`}</div>
      <div class="panel"><h3>Document forensics</h3>${all.map((f, k) => `<div class="finding ${f.level === "alert" ? "" : f.level}" style="cursor:pointer" data-fb="${f.bid.id}" data-fd="${f.doc_id}"><div class="ic">!</div><div><b>${esc(f.title)}</b><p>${esc(f.bid.name)} · ${esc(f.doc)}</p><p>${esc(f.detail)}</p>
        ${f.bbox ? `<div class="crop" style="height:90px;margin-top:10px" data-crop="${f.doc_id}|${f.page}|${f.bbox.join(",")}"></div>` : ""}</div></div>`).join("") || `<p class="hint">No signs of edited documents.</p>`}</div>
    </div></div>`;
};
V.risk.after = root => {
  $$("[data-fb]", root).forEach(x => x.onclick = () => go(`t${TID}/b${x.dataset.fb}/doc${x.dataset.fd}`));
  $$("[data-crop]", root).forEach(c => {
    const [d, p, bb] = c.dataset.crop.split("|"); const b = bb.split(",").map(Number);
    const cw = c.clientWidth || 360, ch = 90, iw = cw / Math.min(1, (b[2] - b[0]) + .5), ih = iw * 1.414;
    c.innerHTML = `<img src="/api/documents/${d}/page/${p}.png" style="position:absolute;width:${iw}px;max-width:none;left:${-(b[0] - .2) * iw}px;top:${-(b[1] * ih) + ch / 2 - (b[3] - b[1]) * ih / 2}px" alt="">
      <div class="hl" style="left:${.2 * iw - 4}px;top:${ch / 2 - (b[3] - b[1]) * ih / 2 - 4}px;width:${(b[2] - b[0]) * iw + 8}px;height:${(b[3] - b[1]) * ih + 8}px"></div>`;
  });
};
function netSvg() {
  const W = 560, H = 420, cx = W / 2, cy = H / 2, R = 150, n = EV.bids.length || 1;
  const P = {}; EV.bids.forEach((b, i) => { const a = -Math.PI / 2 + i * 2 * Math.PI / n; P[b.id] = [cx + R * Math.cos(a), cy + R * Math.sin(a)]; });
  let edges = "", nodes = "";
  EV.flags.forEach((f, k) => {
    const ps = f.bids.map(id => P[id]).filter(Boolean); if (!ps.length) return;
    const mx = ps.reduce((a, p) => a + p[0], 0) / ps.length, my = ps.reduce((a, p) => a + p[1], 0) / ps.length + k * 26;
    ps.forEach(p => edges += `<line x1="${p[0]}" y1="${p[1]}" x2="${mx}" y2="${my}" stroke="var(--review)" stroke-width="2" stroke-dasharray="6 5"><animate attributeName="stroke-dashoffset" from="22" to="0" dur="1.2s" repeatCount="indefinite"/></line>`);
    nodes += `<g><rect x="${mx - 78}" y="${my - 16}" width="156" height="32" rx="16" fill="#2A2618" stroke="var(--review)"/><text x="${mx}" y="${my - 1}" text-anchor="middle" class="lab2" style="fill:var(--review)">${esc(f.kind)}</text><text x="${mx}" y="${my + 11}" text-anchor="middle" class="lab2" style="fill:var(--review);font-size:10px">${esc(String(f.value).slice(0, 22))}</text></g>`;
  });
  EV.bids.forEach(b => { const [x, y] = P[b.id], c = b.risk.level === "High" ? "var(--fail)" : b.risk.level === "Medium" ? "var(--review)" : "var(--pass)";
    nodes += `<g style="cursor:pointer" data-b="${b.id}"><circle cx="${x}" cy="${y}" r="38" fill="var(--panel-3)" stroke="${c}" stroke-width="2.5"/><text x="${x}" y="${y - 2}" text-anchor="middle">${esc(b.name.split(" ")[0])}</text><text x="${x}" y="${y + 14}" text-anchor="middle" class="lab2">risk ${b.risk.score}</text></g>`; });
  return `<svg class="net" viewBox="0 0 ${W} ${H}" role="img" aria-label="Network of bidders and the details they share">${edges}${nodes}</svg>`;
}

V.whatif = () => {
  const S = [];
  T.criteria.forEach(c => {
    if (c.kind === "turnover") S.push({ c: c.id, k: "min_avg", label: `Minimum average turnover (${c.clause})`, min: 5e6, max: 3e7, step: 1e5, v: c.params.min_avg, fmt: money });
    if (c.kind === "experience") S.push({ c: c.id, k: "min_value", label: `Minimum value of similar work (${c.clause})`, min: 3e6, max: 1.5e7, step: 1e5, v: c.params.min_value, fmt: money });
    if (c.kind === "local") S.push({ c: c.id, k: "min_pct", label: `Minimum local content (${c.clause})`, min: 20, max: 80, step: 1, v: c.params.min_pct, fmt: v => v + "%" });
  });
  V.whatif.S = S;
  return head() + `<div class="sim"><div class="panel"><h3>Change a threshold</h3><p class="hint" style="margin-top:-6px">See how the result would change before you amend a tender or answer a pre-bid query. Nothing is saved.</p>
    ${S.map((s, i) => `<div class="slider"><label for="sl${i}">${esc(s.label)}<b id="slv${i}">${s.fmt(s.v)}</b></label><input type="range" id="sl${i}" min="${s.min}" max="${s.max}" step="${s.step}" value="${s.v}"><div class="hint">In the tender: ${s.fmt(s.v)}</div></div>`).join("")}
    <button class="btn sm ghost" id="simreset">Back to the tender's values</button></div>
    <div class="panel"><h3 id="simh">Result with these thresholds</h3><div id="simout"></div></div></div>`;
};
V.whatif.after = root => {
  const S = V.whatif.S; let tm;
  const runSim = async () => {
    const params = {}; S.forEach((s, i) => { const v = +$("#sl" + i).value; $("#slv" + i).textContent = s.fmt(v); (params[s.c] ||= {})[s.k] = v; });
    const r = await post(`/api/tenders/${TID}/simulate`, { params });
    const out = $("#simout"); const before = {}; $$(".simrow", out).forEach(e => before[e.dataset.id] = e.getBoundingClientRect().top);
    $("#simh").textContent = `${r.qualified} of ${r.bids.length} would qualify`;
    out.innerHTML = r.bids.map(b => `<div class="simrow" data-id="${b.id}"><b style="font:700 24px var(--display);color:var(--dim)">${b.rank}</b><div><b>${esc(b.name)}</b><div class="hint">${b.score}% of rules met${b.score !== b.was_score ? ` <span class="delta ${b.score > b.was_score ? "up" : "down"}">${b.score > b.was_score ? "▲" : "▼"} from ${b.was_score}%</span>` : ""}${b.rank !== b.was_rank ? ` · <span class="delta ${b.rank < b.was_rank ? "up" : "down"}">${b.rank < b.was_rank ? "▲" : "▼"} was ${b.was_rank}</span>` : ""}${b.verdict !== b.was_verdict ? ` · <span class="delta ${VK(b.verdict) === "pass" ? "up" : "down"}">was ${esc(b.was_verdict)}</span>` : ""}</div>
      <div class="segs" style="margin-top:8px">${b.results.map(x => `<span class="${x.status}" title="${esc(x.detail)}"></span>`).join("")}</div></div><span></span>${stamp(b.verdict, b.verdict !== b.was_verdict)}</div>`).join("");
    $$(".simrow", out).forEach(e => { const t0 = before[e.dataset.id]; if (t0 != null && !REDUCE) { const d = t0 - e.getBoundingClientRect().top; if (d) e.animate([{ transform: `translateY(${d}px)` }, { transform: "none" }], { duration: 500, easing: "cubic-bezier(.2,.8,.2,1)" }); } });
  };
  S.forEach((s, i) => $("#sl" + i).oninput = () => { clearTimeout(tm); tm = setTimeout(runSim, 120); });
  $("#simreset").onclick = () => { S.forEach((s, i) => $("#sl" + i).value = s.v); runSim(); };
  runSim();
};

V.rules = () => {
  const P = { min_avg: ["Minimum average", "money"], min_value: ["Minimum value", "money"], amount: ["Amount", "money"], min_pct: ["Minimum %", "num"], years: ["Years", "list"] };
  return head() + `<div class="panel" style="padding:6px"><p class="hint" style="padding:12px 16px 0;margin:0">Read from the tender PDF. Each rule keeps the clause and page it came from. Correct a threshold if the reading is wrong; the change is logged and every bid is re-checked.</p>
  ${T.criteria.map(c => `<div class="rule"><div class="cl">${esc(c.clause)}</div><div><b>${esc(c.label)}</b><q>${esc(c.quote)}</q>
    <div class="params">${Object.entries(c.params).filter(([k]) => P[k]).map(([k, v]) => `<span class="param">${P[k][0]}${P[k][1] === "list" ? ` <b class="id">${esc(Array.isArray(v) ? v.join(", ") : "last " + v)}</b>` : `<input data-c="${c.id}" data-k="${k}" value="${esc(v)}" inputmode="numeric" aria-label="${P[k][0]} for clause ${esc(c.clause)}">${P[k][1] === "money" ? `<span class="hint">${money(v)}</span>` : ""}`}</span>`).join("")}</div></div>
    <span class="hint mono">p.${c.page}</span></div>`).join("")}</div>`;
};
V.rules.after = root => $$("input[data-c]", root).forEach(inp => inp.onchange = async () => {
  const v = Number(inp.value.replace(/[^\d.]/g, "")); if (!v) { toast("Enter a number."); return; }
  await api(`/api/tenders/${TID}/criteria/${inp.dataset.c}`, { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ params: { [inp.dataset.k]: v } }) });
  toast("Rule updated. Every bid was re-checked."); await load(TID); render();
});

V.ask = () => head() + `<div class="panel"><form id="askf" style="display:flex;gap:8px"><input class="input" id="askq" placeholder="Ask about the tender, e.g. Is EMD exempt for MSEs?" aria-label="Question about the tender"><button class="btn primary">${icon("search")}Find</button></form>
  <div style="display:flex;gap:6px;flex-wrap:wrap;margin-top:12px">${["What turnover is required?", "Is EMD exempt for MSEs?", "What is the bid validity?", "What if bidders share contact details?", "Which ISO certificate is needed?"].map(q => `<button class="btn xs ghost" data-q="${q}">${q}</button>`).join("")}</div><div id="answers"></div></div>`;
V.ask.after = root => {
  const go2 = async q => {
    $("#askq").value = q; const r = await api(`/api/tenders/${TID}/ask?q=${encodeURIComponent(q)}`);
    const words = q.toLowerCase().match(/[a-z0-9]{4,}/g) || [];
    $("#answers").innerHTML = r.answers.length ? r.answers.map(a => { let t = esc(a.text); words.forEach(w => t = t.replace(new RegExp(`(${w}\\w*)`, "gi"), "<mark>$1</mark>")); return `<div class="answer"><small>Tender page ${a.page}</small>${t}</div>`; }).join("") : `<p class="hint">Nothing in the tender matches that question.</p>`;
  };
  $("#askf").onsubmit = e => { e.preventDefault(); $("#askq").value.trim() && go2($("#askq").value); };
  $$("[data-q]", root).forEach(b => b.onclick = () => go2(b.dataset.q));
};

V.audit = () => head() + `<div class="panel"><h3>Audit trail</h3><div class="timeline" id="tl"><div class="skel" style="height:60px"></div></div></div>`;
V.audit.after = async () => {
  const rows = await api(`/api/audit?tender_id=${TID}`);
  $("#tl").innerHTML = rows.map(r => `<div class="${r.actor}"><time>${when(r.ts)} · ${esc(r.actor)}</time><b>${esc(r.action)}${r.bid_id ? ` · bid ${r.bid_id}` : ""}</b><span>${esc(r.detail)}</span></div>`).join("");
};

V.add = () => `<div class="topline"><div><h1>Add a tender</h1><p class="hint">Upload the tender PDF. The numbered eligibility clauses are read into rules you can check and correct.</p></div></div>
  <div class="grid2"><div class="panel"><label class="drop" id="tdrop" tabindex="0"><input type="file" accept="application/pdf" class="sr" id="tfile">${icon("upload", "icon")}<br><b>Drop the tender PDF here</b><br><span class="hint">or click to choose a file</span></label>
    <p class="hint" style="margin-top:12px">Need a tender to try? <a href="/samples/tender.zip">Download the sample tender</a>.</p></div>
    <div class="panel"><h3>Or start from the sample</h3><p class="hint">Loads the fictional LED street-lighting tender with three bids (26 documents) and evaluates them.</p><button class="btn ai" id="loadSample">${icon("play")}Load the sample tender</button></div></div>`;
V.add.after = root => {
  const tdrop = $("#tdrop");
  ["dragover", "dragenter"].forEach(ev => tdrop.addEventListener(ev, e => { e.preventDefault(); tdrop.classList.add("over"); }));
  ["dragleave", "drop"].forEach(ev => tdrop.addEventListener(ev, () => tdrop.classList.remove("over")));
  tdrop.addEventListener("drop", e => { e.preventDefault(); e.dataTransfer.files[0] && up(e.dataTransfer.files[0]); });
  $("#tfile").onchange = e => e.target.files[0] && up(e.target.files[0]);
  async function up(f) { const fd = new FormData(); fd.append("file", f); toast("Reading the tender…", 9000);
    try { const r = await api("/api/tenders", { method: "POST", body: fd }); TS = await api("/api/tenders"); go(`t${r.id}/rules`); toast("Rules extracted. Check them."); } catch (e) { toast(e.message, 5000); } }
  $("#loadSample").onclick = async e => { e.target.disabled = true; e.target.innerHTML = `<span class="spin"></span> Reading 26 documents…`;
    try { const r = await post("/api/tenders/sample", {}); TS = await api("/api/tenders"); go(`t${r.id}/overview`); } finally { e.target.disabled = false; } };
};

// ---------------------------------------------------------------- bid workspace
let VW = null;
async function bidView(bid, focus) {
  const { bid: b } = await api(`/api/bids/${bid}`);
  const idl = b.identity;
  $("#view").innerHTML = `<div class="topline"><div style="flex:1;min-width:0"><button class="btn xs ghost" id="back">← All bids</button>
      <div style="display:flex;gap:18px;align-items:center;margin-top:14px;flex-wrap:wrap">${gauge(b.score, 78)}<div class="bidhead"><div class="hint">Rank ${b.rank} of ${EV.bids.length} · ${esc(b.contact || "")}</div><h1>${esc(b.name)}</h1>
      <div class="facts"><div><span>GSTIN</span><b class="id">${esc(idl.gstin || "–")}</b></div><div><span>PAN</span><b class="id">${esc(idl.pan || "–")}</b></div>${idl.udyam ? `<div><span>Udyam</span><b class="id">${esc(idl.udyam)}</b></div>` : ""}<div>${riskBadge(b.risk)}</div></div></div></div></div>
    <div class="acts" style="align-items:center">${stamp(b.verdict, true)}<a class="btn sm ghost" href="/letter/${b.id}" target="_blank" rel="noopener">${icon("mail")}Clarification letter</a></div></div>
    ${b.flags.map(f => `<div class="finding warn"><div class="ic">!</div><div><b>Shared ${esc(f.kind)} with another bidder</b><p>${esc(f.message)}</p></div></div>`).join("")}
    ${b.findings.map(f => `<div class="finding ${f.level === "alert" ? "" : f.level}" data-fdoc="${f.doc_id}" data-fp="${f.page || 1}" style="cursor:pointer"><div class="ic">!</div><div><b>${esc(f.title)} · ${esc(f.doc)}</b><p>${esc(f.detail)}</p></div></div>`).join("")}
    <div class="work" style="margin-top:14px"><div class="panel" style="padding:8px"><div style="display:flex;justify-content:space-between;align-items:center;padding:10px 10px 4px"><h3 style="margin:0">Rule by rule</h3><span class="hint">Select a result to see the evidence</span></div>
      ${b.results.map(r => resultHtml(r, { decide: true })).join("")}</div>
      <div class="viewer" id="viewer"></div></div>`;
  animateGauges($("#view"));
  $("#back").onclick = () => go(`t${TID}/bids`);
  VW = Viewer($("#viewer")); VW.setDocs(b.docs);
  wireResults($("#view"), VW);
  $$("[data-fdoc]").forEach(x => x.onclick = () => { VW.show(+x.dataset.fdoc, +x.dataset.fp); $("#viewer").scrollIntoView({ behavior: "smooth", block: "start" }); });
  $$("[data-ovr]").forEach(o => o.onclick = () => { const d = o.nextElementSibling; d.classList.toggle("on"); d.classList.contains("on") && $("input", d).focus(); });
  $$(".decide").forEach(dv => $$("button", dv).forEach(btn => btn.onclick = async () => {
    try { await post(`/api/bids/${bid}/decision`, { criterion: dv.dataset.c, status: btn.dataset.s, note: $("input", dv).value });
      toast(btn.dataset.s === "auto" ? "Returned to the automatic result." : "Decision recorded in the audit trail.");
      await load(TID); rail(); bidView(bid, dv.dataset.c);
    } catch (e) { toast(e.message); $("input", dv).focus(); }
  }));
  let first;
  if (focus && focus.startsWith("doc")) VW.show(+focus.slice(3), (b.findings.find(f => f.doc_id == focus.slice(3)) || {}).page || 1);
  else { first = focus ? $(`.res[data-rid="${focus}"]`) : ($(".res[data-st=fail]") || $(".res[data-st=review]") || $(".res")); first && first.click(); focus && first && first.scrollIntoView({ block: "center" }); }
}

// ---------------------------------------------------------------- router
async function render() {
  rail();
  const v = $("#view");
  v.innerHTML = (V[VIEW] || V.overview)();
  (V[VIEW] || V.overview).after?.(v);
  window.scrollTo({ top: 0 });
}
async function route() {
  TS = await api("/api/tenders");
  const m = location.hash.match(/^#t(\d+)(?:\/(\w+))?(?:\/(\w+))?/);
  if (!TS.length) { VIEW = "add"; TID = null; T = { criteria: [], info: {} }; EV = null; rail(); $("#view").innerHTML = V.add(); V.add.after($("#view")); return; }
  const tid = m ? +m[1] : TS[TS.length - 1].id;
  if (tid !== TID || !EV) await load(tid);
  const part = m && m[2];
  if (part && /^b\d+$/.test(part)) { VIEW = "bids"; rail(); bidView(+part.slice(1), m[3]); return; }
  VIEW = part && (V[part]) ? part : "overview";
  render();
}
window.addEventListener("hashchange", route);
palette(() => [
  ...VIEWS.map(([k, l, ic]) => ({ label: l, hint: "View", icon: ic, run: () => go(`t${TID}/${k}`) })),
  ...(EV ? EV.bids.map(b => ({ label: b.name, hint: `${b.verdict} · rank ${b.rank}`, icon: "file", run: () => go(`t${TID}/b${b.id}`) })) : []),
  { label: "Print the evaluation report", hint: "Action", icon: "print", run: () => open(`/report/${TID}`) },
  { label: "Export the evaluation as CSV", hint: "Action", icon: "download", run: () => location.href = `/api/tenders/${TID}/export.csv` },
  { label: "Add a tender", hint: "Action", icon: "plus", run: () => go(`t${TID}/add`) },
  { label: "Watch a live run", hint: "Home", icon: "play", run: () => location.href = "/#live" },
  { label: "Inspect a document", hint: "How it works", icon: "scan", run: () => location.href = "/how" },
]);
route();
