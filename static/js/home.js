nav("home");
let EV = null, T = null;
const byName = s => EV.bids.find(b => b.name.toLowerCase().includes(s));
const docOf = (b, type) => b && b.docs.find(d => d.doc_type === type);
const resOf = (b, kind) => b && b.results.find(r => r.kind === kind);
const png = (id, p = 1) => `/api/documents/${id}/page/${p}.png`;

// headline entrance
if (window.gsap && !REDUCE) {
  gsap.from(".hero h1 .l span", { yPercent: 110, duration: 1, ease: "power4.out", stagger: .09 });
  gsap.from(".hero .lede, .hero .ctas, .counters, .hero .eyebrow", { opacity: 0, y: 16, duration: .8, delay: .35, stagger: .08, ease: "power2.out" });
  gsap.from("#engine", { opacity: 0, x: 40, duration: 1.2, delay: .2, ease: "power3.out" });
}

async function boot() {
  let ts = await api("/api/tenders");
  for (let i = 0; i < 40 && !(ts.length && ts[ts.length - 1].bids >= 3); i++) { await new Promise(r => setTimeout(r, 1500)); ts = await api("/api/tenders"); }
  if (!ts.length) return;
  T = ts[ts.length - 1];
  EV = await api(`/api/tenders/${T.id}/evaluation`);
  T = await api(`/api/tenders/${T.id}`);
  const st = await api("/api/stats");
  const vals = { documents: st.documents, checks: EV.stats.checks, findings: st.findings, ocr: st.ocr };
  $$("#counters b").forEach(b => countUp(b, vals[b.dataset.k] || 0, 1400));
  hero(); story(); bento();
}

// ---------------------------------------------------------------- hero engine
async function hero() {
  const S = byName("sunrise"), D = byName("deccan"), B = byName("brightway");
  if (!S || !D || !B) return;
  const gst = docOf(B, "gst"), alert = (gst.findings || []).find(f => f.level === "alert");
  const scenes = [
    { doc: docOf(S, "turnover"), r: resOf(S, "turnover"), v: S.verdict, chips: [["Average turnover · CA certificate (scan)", "₹1.87 crore", "pass", "Meets clause 2.3"], ["Read by", "OCR · Tesseract", "ai", "Scanned image"]] },
    { doc: docOf(D, "iso"), r: resOf(D, "iso"), v: D.verdict, chips: [["ISO 9001 valid until", "31-10-2026", "fail", "Lapses before bid due date"], ["Bid due date", "20-12-2026", "ai", "From tender clause 2.5"]] },
    { doc: gst, box: alert && alert.bbox, v: B.verdict, chips: [["GSTIN", "29AARFB2209Q1ZX", "fail", "Check digit wrong"], ["Font on this value", "Courier vs Helvetica", "fail", "Possible edit"]] },
  ];
  const back = [docOf(S, "work"), docOf(D, "emd"), docOf(B, "pan"), docOf(S, "gst"), docOf(D, "turnover"), docOf(B, "iso")].filter(Boolean);
  let i = 0;
  const run = async () => {
    const s = scenes[i % 3];
    $("#sh0").src = png(back[(i * 2) % back.length].id); $("#sh1").src = png(back[(i * 2 + 1) % back.length].id);
    $("#sh2").src = png(s.doc.id);
    ["#fc1", "#fc2"].forEach(x => $(x).classList.remove("on")); $("#ebox").classList.remove("on"); $("#ever").innerHTML = "";
    const beam = $("#top-sheet .beam"); beam.style.animation = "none"; beam.offsetHeight; beam.style.animation = "";
    const bb = s.box || (s.r && s.r.evidence[0] && s.r.evidence[0].bbox);
    if (bb) { Object.assign($("#ebox").style, Object.fromEntries(pos(bb, .01).split(";").map(x => x.split(":")))); $("#ebox").classList.toggle("bad", s.chips[0][2] === "fail"); }
    await sleep(1500);
    $("#ebox").classList.add("on");
    s.chips.forEach((c, k) => { $(k ? "#fc2" : "#fc1").innerHTML = `<small>${esc(c[0])}</small><b>${esc(c[1])}</b><br>${chip(c[2], c[3])}`; });
    await sleep(300); $("#fc1").classList.add("on"); await sleep(450); $("#fc2").classList.add("on");
    await sleep(700); $("#ever").innerHTML = stamp(s.v, true);
    i++; if (!REDUCE) setTimeout(run, 3600);
  };
  run();
  const eng = $("#engine"), stack = $("#stack");
  if (!REDUCE) eng.parentElement.addEventListener("mousemove", e => {
    const r = eng.getBoundingClientRect(), x = (e.clientX - r.left) / r.width - .5, y = (e.clientY - r.top) / r.height - .5;
    stack.style.transform = `rotateY(${-22 + x * 14}deg) rotateX(${12 - y * 10}deg) rotateZ(2deg)`;
  });
}

// ---------------------------------------------------------------- scroll story
async function story() {
  const S = byName("sunrise"), D = byName("deccan"), B = byName("brightway");
  // L0: tender page with clause lines boxed + rule chips
  const td = T.document ? await api(`/api/inspect/${T.document.id}`) : null;
  const p2 = td && td.layout[1] ? td.layout[1].filter(l => /^2\.\d/.test(l.text)) : [];
  $("#L0").innerHTML = `<div style="position:absolute;left:5%;top:6%;width:46%;aspect-ratio:1/1.414;border-radius:6px;overflow:hidden;box-shadow:0 30px 60px rgba(0,0,0,.5);transform:rotate(-2deg)">
      <div class="pg" style="position:relative">${td ? `<img src="${png(T.document.id, 2)}" style="width:100%;display:block" alt="Tender eligibility page">` : ""}
      ${p2.map((l, k) => `<div class="box ln sb" style="position:absolute;${pos(l.bbox, .006)};border:1.5px solid var(--ai);background:rgba(56,211,189,.12);border-radius:3px;opacity:0;transition:opacity .4s ${k * .18}s"></div>`).join("")}</div></div>
    <div style="position:absolute;right:5%;top:8%;width:40%;display:grid;gap:8px">${T.criteria.slice(0, 9).map((c, k) => `<div class="sb" style="opacity:0;transform:translateX(30px);transition:all .5s ${.25 + k * .09}s var(--ease);background:var(--panel-2);border:1px solid var(--inlay-2);border-radius:10px;padding:8px 12px;font-size:13px;display:flex;gap:10px;align-items:center"><b class="mono" style="color:var(--ai)">${c.clause}</b>${esc(c.label)}</div>`).join("")}</div>`;
  // L1: three documents being read
  const ds = [docOf(S, "turnover"), docOf(D, "work"), docOf(B, "gst")];
  const ex = [["Turnover (OCR)", "1.62 · 1.88 · 2.10 cr"], ["Value of work", "₹1,05,00,000"], ["GSTIN", "29AARFB2209Q1ZX"]];
  $("#L1").innerHTML = ds.map((d, k) => `<div style="position:absolute;left:${6 + k * 30}%;top:${10 + (k % 2) * 6}%;width:28%;aspect-ratio:1/1.414;border-radius:6px;overflow:hidden;box-shadow:0 24px 50px rgba(0,0,0,.5);transform:rotate(${(k - 1) * 3}deg)"><img src="${png(d.id)}" style="width:100%;height:100%;object-fit:cover" alt=""><div class="beam sb" style="position:absolute;left:0;right:0;height:50px;top:-50px;background:linear-gradient(180deg,transparent,rgba(56,211,189,.6) 50%,transparent)"></div></div>
     <div class="fchip sb2" style="left:${6 + k * 30}%;top:${70 + (k % 2) * 4}%;transition-delay:${.8 + k * .3}s"><small>${ex[k][0]}</small><b>${ex[k][1]}</b></div>`).join("");
  // L2: matrix filling in
  $("#L2").innerHTML = `<div style="position:absolute;inset:8% 6%;display:grid;align-content:center;gap:10px">
    <div style="display:grid;grid-template-columns:150px repeat(${T.criteria.length},1fr);gap:6px;font:600 11.5px var(--mono);color:var(--ai)"><span></span>${T.criteria.map(c => `<span style="text-align:center">${c.clause}</span>`).join("")}</div>
    ${EV.bids.map((b, bi) => `<div style="display:grid;grid-template-columns:150px repeat(${T.criteria.length},1fr);gap:6px;align-items:center"><span style="font-size:13px;font-weight:600">${esc(b.name.split(" ")[0])}</span>${b.results.map((r, k) => `<span class="sb cell ${r.status}" style="width:100%;height:38px;opacity:0;transform:scale(.4);transition:all .35s ${(bi * T.criteria.length + k) * .035}s cubic-bezier(.2,1.5,.4,1)">${ICON[r.status]}</span>`).join("")}</div>`).join("")}
    <div class="sb" style="opacity:0;transition:opacity .5s 1.4s;margin-top:14px;display:grid;gap:8px">${EV.flags.map(f => `<div class="finding warn"><div class="ic">!</div><div><b>Shared ${esc(f.kind)}</b><p>${esc(f.names.join(" and "))}</p></div></div>`).join("")}</div></div>`;
  // L3: ranking
  $("#L3").innerHTML = `<div style="position:absolute;inset:10% 8%;display:grid;align-content:center;gap:12px">${EV.bids.map((b, k) => `<div class="sb" style="opacity:0;transform:translateY(24px);transition:all .6s ${k * .18}s var(--ease);display:grid;grid-template-columns:40px 64px 1fr auto;gap:16px;align-items:center;background:var(--panel-2);border:1px solid var(--inlay-2);border-radius:16px;padding:16px 20px">
      <b style="font:700 30px var(--display);color:var(--dim)">${b.rank}</b>${gauge(b.score)}<div><b style="font-size:17px">${esc(b.name)}</b><div class="hint">${b.passed}/${b.total} rules · ${riskBadge(b.risk)}</div></div>${stamp(b.verdict)}</div>`).join("")}</div>`;

  const layers = $$(".stage .layer"), sts = $$("#ssteps .st"), bars = $$("#sprog i");
  let cur = -1;
  const setStep = (k) => {
    if (k === cur) return; cur = k;
    layers.forEach((l, j) => l.classList.toggle("on", j === k)); sts.forEach((l, j) => l.classList.toggle("on", j === k));
    layers.forEach((l, j) => $$(".sb,.sb2", l).forEach(x => {
      if (j === k) { requestAnimationFrame(() => { x.style.opacity = 1; x.style.transform = "none"; if (x.classList.contains("beam")) x.animate([{ top: "-50px" }, { top: "100%" }], { duration: 1600, easing: "ease-in-out", iterations: 2 }); if (x.classList.contains("sb2")) x.classList.add("on"); }); }
      else { x.style.opacity = 0; x.style.transform = x.classList.contains("cell") ? "scale(.4)" : x.style.transform; x.classList.remove("on"); }
    }));
    if (k === 3) animateGauges($("#L3"));
  };
  setStep(0);
  if (window.ScrollTrigger && innerWidth > 900) {
    gsap.registerPlugin(ScrollTrigger);
    ScrollTrigger.create({ trigger: ".story", start: "top top", end: "bottom bottom", onUpdate: s => {
      const p = s.progress * 4; setStep(Math.min(3, Math.floor(p)));
      bars.forEach((b, j) => b.style.width = Math.max(0, Math.min(1, p - j)) * 100 + "%");
    } });
  }
}

// ---------------------------------------------------------------- bento
async function bento() {
  const B = byName("brightway"); if (!B) return;
  const gst = docOf(B, "gst"); const a = (gst.findings || []).find(f => f.level === "alert");
  $("#crop1").innerHTML = `<img src="${png(gst.id)}" style="width:150%;margin:-2% 0 0 -8%" alt="Brightway GST certificate, top part"><div class="hl" style="${a ? `left:${a.bbox[0] * 150 - 8 - 1}%;top:${a.bbox[1] * 150 * 1.414 / 1.414 - 0}%;` : ""}"></div>`;
  // position the highlight in the scaled image precisely once the image has loaded
  const img = $("#crop1 img");
  img.onload = () => { if (!a) return; const w = img.clientWidth, h = img.clientHeight, ox = img.offsetLeft, oy = img.offsetTop, b = a.bbox;
    Object.assign($("#crop1 .hl").style, { left: ox + b[0] * w - 6 + "px", top: oy + b[1] * h - 5 + "px", width: (b[2] - b[0]) * w + 12 + "px", height: (b[3] - b[1]) * h + 10 + "px" }); };
  const ins = await api(`/api/inspect/${gst.id}`);
  const g = ins.ids.find(x => x.kind === "GSTIN");
  if (g && g.explain) {
    $("#ck").innerHTML = g.value.split("").map((c, k) => `<span class="${k < 2 ? "s" : k < 12 ? "p" : k === 14 ? "x" : ""}">${c}</span>`).join("") +
      `<span style="grid-column:span 15;background:transparent;justify-content:start;font-size:12.5px;color:var(--muted);display:block;aspect-ratio:auto;margin-top:6px">Weighted sum ${g.explain.total} → expected check character <b style="color:var(--pass)">${g.explain.expected}</b>, found <b style="color:var(--fail)">${g.explain.given}</b></span>`;
  }
}

// ---------------------------------------------------------------- live run
$("#runbtn").onclick = () => {
  if (!T) return;
  const btn = $("#runbtn"); btn.disabled = true; btn.innerHTML = `<span class="spin"></span> Running…`;
  const log = $("#log"); log.innerHTML = ""; $("#rank").innerHTML = "";
  const t0 = performance.now(); const clk = setInterval(() => $("#clock").textContent = ((performance.now() - t0) / 1000).toFixed(1) + " s", 100);
  const line = (h, cls = "") => { const d = document.createElement("div"); d.className = "l " + cls; d.innerHTML = h; log.append(d); log.scrollTop = log.scrollHeight; };
  const q = []; let total = 1, done = false, busy = false, got = false;
  const es = new EventSource(`/api/tenders/${T.id}/run`);
  es.onmessage = e => { const o = JSON.parse(e.data); if (o.type === "done") got = true; q.push(o); pump(); };
  // the server closes the stream after the last event; that is only an error if "done" never arrived
  es.onerror = () => { es.close(); if (!got) { line("The connection to the server was lost. Press the button to try again.", "no"); finish(); } };
  async function pump() {
    if (busy) return; busy = true;
    while (q.length) {
      const o = q.shift();
      if (o.type === "start") { total = o.documents; line(`<span class="ai">▸</span> Tender <b>${esc(o.tender)}</b> · ${o.rules} rules · ${o.bids} bids · ${o.documents} documents`); await sleep(400); }
      else if (o.type === "rule") { line(`  <span class="t">rule</span> <span class="ai">${o.clause}</span> ${esc(o.label)}`, "t"); await sleep(60); }
      else if (o.type === "bid") { line(`<span class="ai">▸</span> Reading the bid of <b>${esc(o.name)}</b>`); await sleep(250); }
      else if (o.type === "doc") {
        const ms = o.steps.reduce((a, s) => a + s.ms, 0);
        const f = Object.entries(o.fields).slice(0, 2).map(([k, v]) => `${k}=${Array.isArray(v) ? v.join(",") : typeof v === "object" ? Object.values(v).map(x => (x / 1e7).toFixed(2)).join("/") + " cr" : v}`).join("  ");
        line(`  ${o.method !== "text" ? '<span class="ai">OCR </span>' : '<span class="t">text</span>'} ${esc(o.file)} <span class="t">→</span> ${esc(o.label)} <span class="t">${Math.round(o.conf * 100)}% · ${ms.toFixed(0)} ms</span>${f ? `\n        <span class="t">${esc(f)}</span>` : ""}${o.findings.length ? `\n        <span class="no">⚠ ${esc(o.findings.join("; "))}</span>` : ""}`);
        $("#ringv").style.strokeDashoffset = 402 * (1 - o.n / total); $("#ringn").textContent = o.n;
        await sleep(o.method !== "text" ? 500 : 170);
      }
      else if (o.type === "flag") { line(`<span class="rv">⚑ ${esc(o.message)}</span>`); await sleep(500); }
      else if (o.type === "check") { line(`  <span class="${o.status === "pass" ? "ok" : o.status === "fail" ? "no" : "rv"}">${ICON[o.status]}</span> ${esc(o.name.split(" ")[0])} <span class="ai">${o.clause}</span> ${esc(o.detail)}`, ""); await sleep(55); }
      else if (o.type === "done") {
        done = true; es.close();
        line(`<span class="ok">■</span> Done: ${o.documents} documents read and ${o.ranking.length} bids ranked in <b>${(o.ms / 1000).toFixed(2)} s</b> of server time.`);
        $("#ringl").textContent = "documents read";
        $("#rank").innerHTML = o.ranking.map((b, k) => `<div class="rankrow"><span class="rk">${k + 1}</span><div><b>${esc(b.name)}</b><div class="hint">${b.score}% of rules · ${riskBadge(b.risk)}</div></div>${stamp(b.verdict, true)}</div>`).join("");
        finish();
      }
    }
    busy = false;
  }
  function finish() { clearInterval(clk); btn.disabled = false; btn.innerHTML = "Run it again"; }
};

reveals();
boot();
