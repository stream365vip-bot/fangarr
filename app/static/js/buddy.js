// Guide › Buddy (3.16.0–3.17.0, etape 1a–1b): Status (titelkataloget og natjobbet), Titler og Katalog. AI kommer i 1c.
let BU = null, BU_TAB = "status", BU_LIBS = null, BU_FORD = null, BU_LIST = null, BU_T = null, BU_Q = "", BU_VIS = "", BU_TIMER = null;
const BU_TABS = [["status", "Status"], ["titler", "Titler"], ["ai", "AI"], ["katalog", "Katalog"]];
const BU_KILDE = {tmdb: "TMDB", ai: "AI", "tmdb+ai": "TMDB + AI"};
const BU_ROLLE = {S: "Smag", F: "Format", O: "Opdagelse", G: "Grænse"};
const BU_SENERE = {
  ai: ["Kommer i næste trin (1c)", "Her kommer valgt model, forbrug i kroner, lofter og knappen, der slår AI helt fra. Der bruges ingen AI endnu."],
};
const BU_STATUS = {ok: "I orden", fejl: "Fejlet", "kører": "Kører …", afbrudt: "Afbrudt"};
const BU_TILSTAND = {ai: "afventer AI", ved_ikke: "ved ikke", mangler: "mangler fakta"};

async function buLoad() {
  clearTimeout(BU_TIMER);
  try { BU = await api("/api/buddy"); } catch (e) { $("buBody").innerHTML = `<div class="warn">${esc(e.message)}</div>`; return; }
  buRender();
  if (BU_TAB === "status") { buHentStatus(); if (BU.koerer) BU_TIMER = setTimeout(() => { if (TAB === "guide" && SUB.guide === "buddy" && BU_TAB === "status") buLoad(); }, 5000); }
  if (BU_TAB === "titler" && !BU_LIST) buSoeg();
}
async function buHentStatus() {
  try { BU_FORD = await api("/api/buddy/fordeling"); } catch (e) { BU_FORD = null; }
  try { BU_LIBS = (await api("/api/buddy/biblioteker")).biblioteker; } catch (e) { BU_LIBS = {fejl: e.message}; }
  if (BU_TAB === "status") buRender();
}
function buGo(t) { BU_TAB = t; BU_T = null; buLoad(); }
function buTal(v) { return v === null ? "ved ikke" : String(v).replace(".", ","); }
function buTid(t) { return t ? esc(String(t).replace("T", " kl. ").slice(0, 20)) : "–"; }
function buRender() {
  const tabs = `<div class="row" style="gap:6px;margin-bottom:12px" role="tablist">${BU_TABS.map(([k, n]) =>
    `<button class="b sm${k === BU_TAB ? " pri" : ""}" role="tab" aria-selected="${k === BU_TAB}" onclick="buGo('${k}')">${n}</button>`).join("")}</div>`;
  const top = `<div class="card" style="margin-bottom:12px"><b>Buddy er under opbygning (etape ${esc(BU.etape)}).</b>
    <div class="small" style="margin-top:4px">Kunderne ser ingenting, guiden er uændret, og der bruges ingen AI endnu. Fangarr samler et katalog over titlerne i Plex
    med fakta fra TMDB og regner de punkter ud, den selv kan. Resten mærker AI'en i næste trin.</div></div>`;
  const body = BU_TAB === "katalog" ? buKatalog() : BU_TAB === "status" ? buStatus() : BU_TAB === "titler" ? buTitler() : buSenere(BU_TAB);
  $("buBody").innerHTML = top + tabs + body;
}
function buUdb(u) {
  if (!u) return "";
  const pct = (n, x) => { const i = x.kendt + x.mellem + x.overset + x.uden; return i ? ` <span class="small">· ${Math.round(100 * n / i)} %</span>` : ""; };
  const r = (navn, x, g) => `<tr><td><b>${navn}</b><div class="small">kendt fra ${g.kendt} stemmer · overset under ${g.overset}</div></td>
    <td>${x.kendt}${pct(x.kendt, x)}</td><td>${x.mellem}${pct(x.mellem, x)}</td><td>${x.overset}${pct(x.overset, x)}</td><td>${x.uden}${pct(x.uden, x)}</td></tr>`;
  return `<h3 style="margin:18px 0 6px">Kendt eller overset?</h3>
    <p class="small" style="margin:0 0 8px">Ikke et smagspunkt. Det bliver én indstilling pr. profil, som kun bruges på titler med brugbare tal hos TMDB. Grænserne er faste (version ${u.version}) og regnes ikke om af sig selv.
      "Ingen brugbare tal" er nordiske titler, titler uden stemmetal og nye titler med få stemmer – dem rører indstillingen ikke.</p>
    <div class="card" style="padding:0;overflow-x:auto"><table><thead><tr><th></th><th>Kendt</th><th>Midt imellem</th><th>Overset</th><th>Ingen brugbare tal</th></tr></thead>
      <tbody>${r("Film", u.film, u.graenser.movie)}${r("Serier", u.serier, u.graenser.tv)}</tbody></table></div>`;
}
function buStatus() {
  const s = BU.status, i = BU.indst;
  const tal = (n, t) => `<div style="min-width:110px"><div style="font-size:22px;font-weight:700">${n}</div><div class="small">${t}</div></div>`;
  const libs = !BU_LIBS ? '<span class="small">Henter bibliotekerne …</span>' : BU_LIBS.fejl ? `<span class="small" style="color:var(--bad)">${esc(BU_LIBS.fejl)}</span>`
    : BU_LIBS.map(l => `<label style="display:inline-flex;gap:6px;align-items:center;margin-right:14px"><input type="checkbox" ${l.valgt ? "checked" : ""} onchange="buLib()" data-bulib="${esc(l.key)}"> ${esc(l.title)} <span class="small">(${l.type === "movie" ? "film" : "serier"})</span></label>`).join("");
  const runs = BU.koersler.length ? BU.koersler.map(r => `<tr><td class="small" style="white-space:nowrap">${buTid(r.start)}</td><td class="small hs" style="white-space:nowrap">${buTid(r.slut)}</td>
      <td style="white-space:nowrap${r.status === "fejl" ? ";color:var(--bad)" : ""}">${BU_STATUS[r.status] || esc(r.status)}</td><td class="small">${esc(r.fejl || "")}</td></tr>`).join("")
    : '<tr><td colspan="4" class="empty">Ingen kørsler endnu. Tryk Kør nu, eller vent til i nat.</td></tr>';
  const ford = !BU_FORD || !(BU_FORD.film + BU_FORD.serier) ? "" : `
    <h3 style="margin:18px 0 6px">Hvor mange titler rammer hvert punkt?</h3>
    <p class="small" style="margin:0 0 8px">Kun de punkter, Fangarr selv regner ud. Ud af ${BU_FORD.film} film og ${BU_FORD.serier} serier med fakta. Brug tallene til at vurdere, om grænserne i kataloget er rigtige – fx om "Kort spilletid" rammer for mange eller for få.</p>
    <div class="card" style="padding:0;overflow-x:auto"><table><thead><tr><th>#</th><th>Punkt</th><th>Film</th><th>Serier</th><th class="hs">Ved ikke</th><th class="hs">Afventer AI</th></tr></thead>
      <tbody>${BU_FORD.punkter.map(p => `<tr><td class="small">${p.nr}</td><td><b>${esc(p.navn)}</b></td>
        <td>${p.film}${BU_FORD.film ? ` <span class="small">· ${Math.round(100 * p.film / BU_FORD.film)} %</span>` : ""}</td>
        <td>${p.serier}${BU_FORD.serier ? ` <span class="small">· ${Math.round(100 * p.serier / BU_FORD.serier)} %</span>` : ""}</td>
        <td class="small hs">${p.ved_ikke || ""}</td><td class="small hs">${p.ai || ""}</td></tr>`).join("")}</tbody></table></div>` + buUdb(BU_FORD.udbredelse);
  return `<div class="card"><div class="row" style="gap:18px;flex-wrap:wrap;align-items:flex-end">
      ${tal(s.i_plex, `titler i Plex<br>${s.film} film · ${s.serier} serier`)}${tal(s.fakta, "har fakta fra TMDB")}${tal(s.mangler, "mangler fakta")}${tal(s.til_side, "sat til side")}
      <div style="margin-left:auto">${BU.koerer ? '<button class="b" onclick="buStop()">Stop kørslen</button>' : '<button class="b pri" onclick="buKoer()">Kør nu</button>'}</div></div>
      ${BU.koerer ? '<div class="small" style="margin-top:8px">En kørsel er i gang. Siden opdaterer sig selv hvert 5. sekund. Første kørsel tager ca. en time (to opslag i sekundet hos TMDB).</div>' : ""}
      ${s.til_side ? `<div class="small" style="margin-top:8px">Titler, TMDB ikke kender, sættes til side efter tre kørsler. <a href="#" onclick="BU_VIS='til_side';BU_LIST=null;buGo('titler');return false">Se dem</a></div>` : ""}</div>
    <div class="card" style="margin-top:12px"><label style="display:inline-flex;gap:8px;align-items:center"><input type="checkbox" id="buJob" ${i.job ? "checked" : ""} onchange="buJob()"> <b>Kør af sig selv hver nat kl. ${BU.job_time}</b></label>
      <div class="small" style="margin:4px 0 10px">Jobbet læser kun: titlerne fra Plex og fakta fra TMDB (gennem Seerr). Det påvirker ikke streaming. Fejler det to nætter i træk, får du besked i Stream365 Drift.</div>
      <b>Biblioteker, Buddy bruger</b><div style="margin-top:6px">${libs}</div></div>
    <h3 style="margin:18px 0 6px">Seneste kørsler</h3>
    <div class="card" style="padding:0;overflow-x:auto"><table><thead><tr><th>Start</th><th class="hs">Slut</th><th>Status</th><th>Resultat</th></tr></thead><tbody>${runs}</tbody></table></div>` + ford;
}
async function buKoer() {
  try { await api("/api/buddy/koer", {method: "POST"}); toast("Kørslen er startet"); setTimeout(buLoad, 800); } catch (e) { toast(e.message, true); }
}
async function buStop() {
  try { await api("/api/buddy/stop", {method: "POST"}); toast("Kørslen stopper efter den titel, den er i gang med"); setTimeout(buLoad, 1500); } catch (e) { toast(e.message, true); }
}
async function buJob() {
  try { await api("/api/buddy/indstillinger", {method: "POST", body: JSON.stringify({job: $("buJob").checked})}); toast("Gemt"); } catch (e) { toast(e.message, true); }
}
async function buLib() {
  const libs = [...document.querySelectorAll("[data-bulib]")].filter(x => x.checked).map(x => x.dataset.bulib);
  try { await api("/api/buddy/indstillinger", {method: "POST", body: JSON.stringify({libs})}); toast("Gemt – gælder fra næste kørsel"); } catch (e) { toast(e.message, true); }
}
function buTitler() {
  if (BU_T) return buTitel();
  const vis = [["", "I Plex"], ["mangler", "Mangler fakta"], ["til_side", "Sat til side"], ["ude", "Ikke længere i Plex"]];
  const L = BU_LIST || [];
  return `<div class="card"><div class="row" style="gap:8px;flex-wrap:wrap">
      <input id="buQ" type="search" placeholder="Søg en titel …" value="${esc(BU_Q)}" style="flex:1;min-width:180px" onkeydown="if(event.key==='Enter')buSoeg()">
      <select id="buVis" onchange="buSoeg()">${vis.map(([k, n]) => `<option value="${k}"${k === BU_VIS ? " selected" : ""}>${n}</option>`).join("")}</select>
      <button class="b pri" onclick="buSoeg()">Søg</button></div>
      <div class="small" style="margin-top:6px">Viser højst 60 titler ad gangen. Tryk på en titel for at se, hvordan Buddy opfatter den.</div></div>
    <div class="card" style="padding:0;overflow-x:auto;margin-top:12px"><table><thead><tr><th>Titel</th><th>Type</th><th class="hs">Bibliotek</th><th>Status</th></tr></thead>
      <tbody>${L.length ? L.map(t => `<tr style="cursor:pointer" onclick="buVis('${t.kind}',${t.tmdb})"><td><b>${esc(t.title)}</b>${t.year ? ` <span class="small">(${t.year})</span>` : ""}</td>
        <td class="small">${t.kind === "movie" ? "Film" : "Serie"}</td><td class="small hs">${esc(t.bibliotek || "")}</td>
        <td class="small">${t.status === "sat_til_side" ? "Sat til side" : t.har_fakta ? "Har fakta" : "Mangler fakta"}</td></tr>`).join("")
        : `<tr><td colspan="4" class="empty">${BU_LIST ? "Ingen titler. Er kataloget tomt, så tryk Kør nu under Status." : "Henter …"}</td></tr>`}</tbody></table></div>`;
}
async function buSoeg() {
  if ($("buQ")) { BU_Q = $("buQ").value; BU_VIS = $("buVis").value; }
  try { BU_LIST = (await api(`/api/buddy/titler?q=${encodeURIComponent(BU_Q)}&vis=${encodeURIComponent(BU_VIS)}`)).titler; } catch (e) { toast(e.message, true); BU_LIST = []; }
  if (BU_TAB === "titler") buRender();
}
async function buVis(kind, tmdb) {
  try { BU_T = await api(`/api/buddy/titel/${kind}/${tmdb}`); buRender(); window.scrollTo(0, 0); } catch (e) { toast(e.message, true); }
}
async function buIgen() {
  try { BU_T = await api(`/api/buddy/titel/${BU_T.kind}/${BU_T.tmdb}/igen`, {method: "POST"}); toast("Fakta hentet igen"); BU_LIST = null; buRender(); } catch (e) { toast(e.message, true); }
}
function buTitel() {
  const t = BU_T, f = t.fakta;
  const fakta = !f ? `<div class="small" style="margin-top:8px">${t.status === "sat_til_side" ? "Sat til side: " + esc(t.fejl_tekst) : "Fakta er ikke hentet endnu."}</div>` : `
    <div class="small" style="margin-top:8px">${[f.dato && "Udkom " + esc(f.dato), f.sprog && "sprog " + esc(f.sprog), (f.lande || []).length && "lande " + esc(f.lande.join(", ")),
      f.spilletid && f.spilletid + " min", t.kind === "tv" && f.saesoner != null && `${f.saesoner} sæsoner · ${f.afsnit ?? "?"} afsnit · ${esc(f.serie_status || "")}`,
      f.stemmer != null && `${f.stemmer} stemmer · ${f.bedoemmelse != null ? String(f.bedoemmelse.toFixed(1)).replace(".", ",") : "?"}`,
      Object.keys(f.alder || {}).length && "aldersmærke " + esc(Object.entries(f.alder).map(([k, v]) => `${k} ${v}`).join(" · "))].filter(Boolean).join(" · ")}</div>
    <div class="small" style="margin-top:6px"><b>Genrer hos TMDB:</b> ${esc((f.genre_navne || []).join(", ") || "ingen")}</div>
    ${(f.noegleord || []).length ? `<div class="small" style="margin-top:4px"><b>Nøgleord:</b> ${esc(f.noegleord.join(", "))}</div>` : ""}
    <div class="small" style="margin-top:6px">${esc(f.tekst_da || f.tekst_en || "TMDB har ingen beskrivelse.")}</div>`;
  const grupper = t.grupper.map(g => {
    const P = t.punkter.filter(p => p.gruppe === g.key);
    return `<h3 style="margin:16px 0 6px">${esc(g.navn)}</h3><div class="card" style="padding:10px 14px"><div style="display:flex;flex-wrap:wrap;gap:6px 18px">${P.map(p =>
      `<div style="min-width:210px"><span${p.v > 0 ? ' style="font-weight:700"' : ""}>${esc(p.navn)}</span> <span class="small"${p.v > 0 ? ' style="color:var(--acc,#58D9AE)"' : ""}>${p.tilstand === "tmdb" ? buTal(p.v) : BU_TILSTAND[p.tilstand]}</span></div>`).join("")}</div></div>`;
  }).join("");
  return `<div class="row" style="margin-bottom:10px"><button class="b sm" onclick="BU_T=null;buRender()">← Tilbage til listen</button></div>
    <div class="card"><div class="row" style="justify-content:space-between;gap:10px;flex-wrap:wrap"><div><b style="font-size:18px">${esc(t.title)}</b>${t.year ? ` <span class="small">(${t.year})</span>` : ""}
      <div class="small">${t.kind === "movie" ? "Film" : "Serie"} · ${esc(t.bibliotek || "")}${t.i_plex ? "" : " · ikke længere i Plex"} · TMDB ${t.tmdb}${t.facts_at ? " · fakta hentet " + buTid(t.facts_at) : ""}</div></div>
      <button class="b sm" onclick="buIgen()">Hent fakta igen</button></div>${fakta}</div>
    <p class="small" style="margin:12px 0 0">Tallene er på skalaen 0 · 0,3 · 0,6 · 1. "Afventer AI" betyder, at punktet først bliver mærket i næste trin (1c).</p>` + grupper;
}
function buSenere(t) {
  const [h, p] = BU_SENERE[t];
  return `<div class="card empty"><b>${esc(h)}</b><div class="small" style="margin-top:6px">${esc(p)}</div></div>`;
}
function buKatalog() {
  const skala = BU.skala.map(x => `<b>${buTal(x.v)}</b> = ${esc(x.t)}`).join(" · ");
  const grupper = BU.grupper.map(g => `
    <h3 style="margin:18px 0 6px">${esc(g.navn)} <span class="small">· ${g.punkter.length} punkter</span></h3>
    ${g.note ? `<p class="small" style="margin:0 0 8px">${esc(g.note)}</p>` : ""}
    <div class="card" style="padding:0;overflow-x:auto"><table>
      <thead><tr><th>#</th><th>Punkt og regel</th><th>Kilde</th><th class="hs">Rolle</th></tr></thead>
      <tbody>${g.punkter.map(p => `<tr><td class="small" style="vertical-align:top">${p.nr}</td>
        <td><b>${esc(p.navn)}</b><div class="small" style="margin-top:3px">${esc(p.regel)}</div></td>
        <td class="small" style="white-space:nowrap;vertical-align:top">${BU_KILDE[p.kilde] || esc(p.kilde)}${p.serie_ai ? "<br>serier: AI" : ""}</td>
        <td class="small hs" style="vertical-align:top">${BU_ROLLE[p.rolle] || esc(p.rolle)}</td></tr>`).join("")}</tbody></table></div>`).join("");
  const adv = `
    <h3 style="margin:18px 0 6px">Indholdsadvarsler <span class="small">· et lag for sig, ikke en del af de ${BU.antal} punkter</span></h3>
    <p class="small" style="margin:0 0 8px">Påvirker ikke smagen og vises ikke for kunderne endnu. ${esc(BU.advarsel_note)}</p>
    <div class="card" style="padding:0;overflow-x:auto"><table><thead><tr><th>Advarsel</th><th>Dækker</th></tr></thead>
      <tbody>${BU.advarsler.map(a => `<tr><td><b>${esc(a.navn)}</b></td><td class="small">${esc(a.regel)}</td></tr>`).join("")}</tbody></table></div>`;
  const ekstra = `
    <h3 style="margin:18px 0 6px">Mærker for sig <span class="small">· ikke en del af de ${BU.antal} punkter</span></h3>
    <p class="small" style="margin:0 0 8px">AI'en sætter dem sammen med de andre mærker, men de tæller ikke i smagsprofilen. ${esc(BU.ekstra_note)}</p>
    <div class="card" style="padding:0;overflow-x:auto"><table><thead><tr><th>Mærke og regel</th><th>Bruges til</th></tr></thead>
      <tbody>${BU.ekstra.map(a => `<tr><td><b>${esc(a.navn)}</b><div class="small" style="margin-top:3px">${esc(a.regel)}</div></td><td class="small" style="vertical-align:top">${esc(a.brug)}</td></tr>`).join("")}</tbody></table></div>`;
  const regler = `
    <h3 style="margin:18px 0 6px">Faste regler til AI'en</h3>
    <div class="card"><ol class="small" style="margin:0;padding-left:20px">${BU.regler.map(r => `<li>${esc(r)}</li>`).join("")}</ol></div>`;
  return `<div class="card"><b>Katalogversion ${BU.katalog_version}</b> · ${BU.antal} punkter
      <div class="small" style="margin-top:6px">Kilde <b>TMDB</b>: Fangarr regner selv værdien ud fra fakta, uden AI. Kilde <b>AI</b>: AI'en giver en værdi efter definitionen.
      AI'en skal mærke ${BU.ai_film} punkter på en film og op til ${BU.ai_serie} på en serie.</div>
      <div class="small" style="margin-top:6px">Skalaen: ${skala}</div>
      <div class="small" style="margin-top:6px">Kataloget kan kun læses her. Det rettes i koden, og så tælles katalogversionen op.</div></div>`
    + grupper + ekstra + adv + regler;
}
