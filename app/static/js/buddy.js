// Guide › Buddy (3.16.0–3.19.0, etape 1a–1c og trin A): Status (titelkataloget og natjobbet), Titler, AI (model, lofter, modeltest, log) og Katalog.
let BU = null, BU_TAB = "status", BU_LIBS = null, BU_FORD = null, BU_LIST = null, BU_ANTAL = null, BU_T = null, BU_Q = "", BU_VIS = "", BU_LIGN = null, BU_MOTOR = null, BU_LV = null, BU_TIMER = null, BU_AI = null, BU_TEST = null, BU_TEST_AABEN = {}, BU_ORD = null, BU_ORD_F = {kat: "", q: "", mindst: 2};
const BU_TABS = [["status", "Status"], ["titler", "Titler"], ["ai", "AI"], ["ord", "Nøgleord"], ["guiden", "I guiden"], ["smag", "Smag"], ["maaling", "Måling"], ["katalog", "Katalog"]];
const BU_KILDE = {tmdb: "TMDB", ai: "AI", "tmdb+ai": "TMDB + AI"};
const BU_ROLLE = {S: "Smag", F: "Format", O: "Opdagelse", G: "Grænse"};
const BU_STATUS = {ok: "I orden", fejl: "Fejlet", "kører": "Kører …", afbrudt: "Afbrudt"};
const BU_JOB = {titler: "Titelkatalog", ai: "AI-mærkning", test: "Modeltest"};
const BU_TILSTAND = {ai: "afventer AI", ved_ikke: "ved ikke", ai_ved_ikke: "ved ikke", mangler: "mangler fakta"};

async function buLoad() {
  clearTimeout(BU_TIMER);
  try { BU = await api("/api/buddy"); } catch (e) { $("buBody").innerHTML = `<div class="warn">${esc(e.message)}</div>`; return; }
  buRender();
  if (BU_TAB === "status") { buHentStatus(); if (BU.koerer) BU_TIMER = setTimeout(() => { if (TAB === "guide" && SUB.guide === "buddy" && BU_TAB === "status") buLoad(); }, 5000); }
  if (BU_TAB === "titler" && !BU_LIST) buSoeg();
  if (BU_TAB === "ai") { await buHentAi(); if (BU.koerer) BU_TIMER = setTimeout(() => { if (TAB === "guide" && SUB.guide === "buddy" && BU_TAB === "ai") buLoad(); }, 5000); }
  if (BU_TAB === "guiden") { try { BU_GUIDE = await api("/api/buddy/guide"); } catch (e) { BU_GUIDE = {fejl: e.message}; } buRender();
    if (BU_GUIDE.reality && BU_GUIDE.reality.koerer) BU_TIMER = setTimeout(() => { if (TAB === "guide" && SUB.guide === "buddy" && BU_TAB === "guiden") buLoad(); }, 5000); }
  if (BU_TAB === "smag" && !BU_SMAG) buSmagHent("", "");
  if (BU_TAB === "maaling") { try { BU_MAAL = await api("/api/buddy/maaling?dage=" + BU_MAAL_DAGE); } catch (e) { BU_MAAL = {fejl: e.message}; } buRender(); }
  if (BU_TAB === "ord") { await buHentOrd(); if (BU_ORD && BU_ORD.koerer) BU_TIMER = setTimeout(() => { if (TAB === "guide" && SUB.guide === "buddy" && BU_TAB === "ord") buLoad(); }, 5000); }
}
// 3.21.0 – Nøgleord: AI'en lægger hvert af TMDB's nøgleord i en fast kategori én gang, og kun fire af kategorierne kan give tillæg i ligheden.
async function buHentOrd() {
  const f = BU_ORD_F;
  try { BU_ORD = await api(`/api/buddy/ord?kat=${encodeURIComponent(f.kat)}&q=${encodeURIComponent(f.q)}&mindst=${f.mindst}`); } catch (e) { BU_ORD = {fejl: e.message}; }
  if (BU_TAB === "ord") buRender();
}
function buOrdFilter(k, v) { BU_ORD_F[k] = k === "mindst" ? (parseInt(v, 10) || 1) : v; buHentOrd(); }
async function buOrdSorter() {
  const o = BU_ORD;
  if (!confirm(`Sortér ${o.mangler} nøgleord med ${o.model_navn}?\n\nSkøn: ca. ${String(o.skoen_kr).replace(".", ",")} kr. Den rigtige pris står i AI-loggen bagefter.\nTil AI'en sendes kun selve ordene – ingen titler og intet om kunder.`)) return;
  try { await api("/api/buddy/ord/sorter", {method: "POST"}); toast("Sorteringen er sat i gang"); setTimeout(buLoad, 1500); } catch (e) { toast(e.message, true); }
}
async function buOrdRet(i, kat) {
  const x = BU_ORD.liste.ord[i];
  try { await api("/api/buddy/ord/ret", {method: "POST", body: JSON.stringify({ord: x.ord, kategori: kat})}); toast(`"${x.ord}" er flyttet`); buHentOrd(); } catch (e) { toast(e.message, true); }
}
function buOrd() {
  const o = BU_ORD, f = BU_ORD_F;
  if (!o) return '<div class="card empty">Henter …</div>';
  if (o.fejl) return `<div class="warn">${esc(o.fejl)}</div>`;
  const kr = o.skoen_kr == null ? "" : ` · skøn ca. ${String(o.skoen_kr).replace(".", ",")} kr.`;
  let ud = `<div class="card"><b>Hvad er det her?</b><div class="small" style="margin-top:4px">TMDB sætter nøgleord på film og serier, fx "world war ii" eller "prison". Nogle siger, hvad historien handler om – andre er stemning, genre eller teknik ("based on novel or book").
    Her bliver hvert ord lagt i én kategori. Kun ord i de fire øverste kategorier kan give tillæg, når Buddy finder titler, der ligner hinanden. Du kan flytte et ord, hvis det ligger forkert – dit valg bliver aldrig overskrevet af AI'en. Kunderne ser aldrig nøgleordene.</div>
    <div class="row" style="gap:10px;flex-wrap:wrap;align-items:center;margin-top:10px"><span><b>${o.i_alt - o.mangler}</b> af <b>${o.i_alt}</b> ord er sorteret${o.mangler ? ` · <b>${o.mangler}</b> mangler${kr}` : ""}${o.enlige ? ` <span class="small">· ${o.enlige} ord står kun på én titel og sorteres ikke, for de kan aldrig være fælles for to</span>` : ""}</span>
      ${o.koerer ? '<span class="small">En kørsel er i gang … siden opdaterer selv.</span>' : o.mangler ? `<button class="b pri" id="buOrdSorter" ${o.klar ? "disabled" : ""} onclick="buOrdSorter()">Sortér de ${o.mangler} ord</button>${o.klar ? `<span class="small" style="color:var(--warn)">${esc(o.klar)}</span>` : ""}` : '<span class="small" style="color:var(--ok)">Alle ord er sorteret. Nye ord sorteres af natjobbet.</span>'}</div></div>`;
  ud += `<div class="card" style="padding:0;overflow-x:auto;margin-top:8px"><table><thead><tr><th>Kategori</th><th>Tæller i ligheden</th><th>Ord</th><th class="hs">Gange på en titel</th><th class="hs">Rettet af dig</th></tr></thead><tbody>
    ${o.kategorier.map(k => `<tr style="cursor:pointer" onclick="buOrdFilter('kat','${k.key}')"><td><b>${esc(k.navn)}</b></td><td>${k.taeller ? `<span style="color:var(--ok)">Ja</span> <span class="small">· ${String(k.point).replace(".", ",")} point pr. ord, højst ${String(k.loft).replace(".", ",")}${k.kraever_andet ? " · kun sammen med et andet fælles ord" : ""}</span>` : '<span class="small">Nej</span>'}</td><td>${k.ord}</td><td class="hs">${k.brug}</td><td class="hs">${k.rettet || ""}</td></tr>`).join("")}</tbody></table></div>`;
  ud += `<div class="row" style="gap:8px;flex-wrap:wrap;align-items:center;margin:14px 0 8px"><select id="buOrdKat" onchange="buOrdFilter('kat',this.value)"><option value="">Alle kategorier</option><option value="mangler" ${f.kat === "mangler" ? "selected" : ""}>Ikke sorteret endnu</option>
      ${o.valg.map(v => `<option value="${v.key}" ${f.kat === v.key ? "selected" : ""}>${esc(v.navn)}</option>`).join("")}</select>
    <input type="text" id="buOrdQ" placeholder="Søg efter et ord" value="${esc(f.q)}" onchange="buOrdFilter('q',this.value)" style="min-width:180px">
    <label class="small">På mindst <input type="text" inputmode="numeric" value="${f.mindst}" style="width:52px" onchange="buOrdFilter('mindst',this.value)"> titler</label>
    <span class="small">${o.liste.antal} ord${o.liste.antal > o.liste.ord.length ? ` · viser de ${o.liste.ord.length} mest brugte` : ""}</span></div>`;
  ud += `<div class="card" style="padding:0;overflow-x:auto"><table><thead><tr><th>Ord</th><th>Titler</th><th>Kategori</th></tr></thead><tbody>
    ${o.liste.ord.length ? o.liste.ord.map((x, i) => `<tr><td><b>${esc(x.ord)}</b>${x.kilde === "jesper" ? ' <span class="small">· rettet af dig</span>' : ""}</td><td>${x.antal}</td>
      <td><select onchange="buOrdRet(${i},this.value)">${x.kategori ? "" : '<option value="" selected>Ikke sorteret</option>'}${o.valg.map(v => `<option value="${v.key}" ${x.kategori === v.key ? "selected" : ""}>${esc(v.navn)}${v.taeller ? " ✓" : ""}</option>`).join("")}</select></td></tr>`).join("") : '<tr><td colspan="3" class="empty">Ingen ord passer.</td></tr>'}</tbody></table></div>
    <div class="small" style="margin-top:6px">✓ = kategorien tæller i ligheden. Ændringer virker med det samme under Titler › Ligner.</div>`;
  return ud;
}
async function buHentAi() {
  try { BU_AI = await api("/api/buddy/ai"); } catch (e) { BU_AI = {fejl: e.message}; }
  if (BU_AI.har_test) { try { BU_TEST = await api("/api/buddy/ai/test"); } catch (e) { BU_TEST = null; } } else BU_TEST = null;
  if (BU_TAB === "ai") buRender();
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
    <div class="small" style="margin-top:4px">Kunderne ser ingenting, og guiden er uændret. Fangarr samler et katalog over titlerne i Plex
    med fakta fra TMDB og regner de punkter ud, den selv kan. Resten mærker AI'en, når du har valgt en model under AI. Til AI'en sendes kun oplysninger om titler, aldrig om kunder.</div></div>`;
  const body = BU_TAB === "katalog" ? buKatalog() : BU_TAB === "status" ? buStatus() : BU_TAB === "titler" ? buTitler() : BU_TAB === "ord" ? buOrd() : BU_TAB === "guiden" ? buGuiden() : BU_TAB === "smag" ? buSmag() : BU_TAB === "maaling" ? buMaaling() : buAi();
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
      <td style="white-space:nowrap${r.status === "fejl" ? ";color:var(--bad)" : ""}">${BU_STATUS[r.status] || esc(r.status)}<div class="small">${BU_JOB[r.type] || ""}</div></td><td class="small">${esc(r.fejl || "")}</td></tr>`).join("")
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
      ${tal(s.i_plex, `titler i Plex<br>${s.film} film · ${s.serier} serier`)}${tal(s.fakta, "har fakta fra TMDB")}${tal(s.maerket, "mærket af AI")}${tal(s.mangler, "mangler fakta")}${tal(s.til_side, "sat til side")}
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
  const vis = [["", "I Plex"], ["maerket", "Mærket af AI (seneste først)"], ["lavt", "Mærket med lavt kendskab"], ["ikke_maerket", "Ikke mærket af AI endnu"], ["ai_fejl", "Afvist af AI"],
    ["mangler", "Mangler fakta"], ["til_side", "Sat til side"], ["ude", "Ikke længere i Plex"]];
  const L = BU_LIST || [];
  return `<div class="card"><div class="row" style="gap:8px;flex-wrap:wrap">
      <input id="buQ" type="search" placeholder="Søg en titel …" value="${esc(BU_Q)}" style="flex:1;min-width:180px" onkeydown="if(event.key==='Enter')buSoeg()">
      <select id="buVis" onchange="buSoeg()">${vis.map(([k, n]) => `<option value="${k}"${k === BU_VIS ? " selected" : ""}>${n}</option>`).join("")}</select>
      <button class="b pri" onclick="buSoeg()">Søg</button></div>
      <div class="small" style="margin-top:6px">${BU_ANTAL != null ? `<b>${BU_ANTAL}</b> titler i denne visning. ` : ""}Viser højst 60 ad gangen. Tryk på en titel for at se, hvordan Buddy opfatter den.</div></div>
    <div class="card" style="padding:0;overflow-x:auto;margin-top:12px"><table><thead><tr><th>Titel</th><th>Type</th><th class="hs">Bibliotek</th><th>Status</th></tr></thead>
      <tbody>${L.length ? L.map(t => `<tr style="cursor:pointer" onclick="buVis('${t.kind}',${t.tmdb})"><td><b>${esc(t.title)}</b>${t.year ? ` <span class="small">(${t.year})</span>` : ""}</td>
        <td class="small">${t.kind === "movie" ? "Film" : "Serie"}</td><td class="small hs">${esc(t.bibliotek || "")}</td>
        <td class="small">${t.status === "sat_til_side" ? "Sat til side" : t.maerket ? `Mærket · kendskab ${buKr(t.kendskab)}${t.kendskab < 0.4 ? ' <span style="color:var(--warn)">lavt</span>' : ""}<div class="hs">${buTid(t.marked_at)}</div>`
          : t.ai_fejl ? `<span style="color:var(--warn)">Afvist af AI ${t.ai_fejl} gange</span>` : t.har_fakta ? "Har fakta" : "Mangler fakta"}</td></tr>`).join("")
        : `<tr><td colspan="4" class="empty">${BU_LIST ? "Ingen titler. Er kataloget tomt, så tryk Kør nu under Status." : "Henter …"}</td></tr>`}</tbody></table></div>`;
}
async function buSoeg() {
  if ($("buQ")) { BU_Q = $("buQ").value; BU_VIS = $("buVis").value; }
  try { const r = await api(`/api/buddy/titler?q=${encodeURIComponent(BU_Q)}&vis=${encodeURIComponent(BU_VIS)}`); BU_LIST = r.titler; BU_ANTAL = r.antal; } catch (e) { toast(e.message, true); BU_LIST = []; BU_ANTAL = null; }
  if (BU_TAB === "titler") buRender();
}
async function buVis(kind, tmdb) {
  try { BU_T = await api(`/api/buddy/titel/${kind}/${tmdb}`); BU_LIGN = null; buRender(); window.scrollTo(0, 0); buLigner(); } catch (e) { toast(e.message, true); }
}
// 3.19.0 – "Ligner": motorens bud på de titler, der ligner mest. Kun til Jesper, så metode og vægte kan vælges på rigtige titler.
async function buLigner() {
  if (!BU_T || !BU_T.fakta) return;
  try {
    if (!BU_MOTOR) BU_MOTOR = await api("/api/buddy/motor");
    if (!BU_LV) BU_LV = {metode: BU_MOTOR.standard.metode, vaegte: {...BU_MOTOR.standard.vaegte}, lag: {...BU_MOTOR.standard.lag}, begge: false, lavt: false};
    const id = BU_T.kind + BU_T.tmdb;
    const r = await api(`/api/buddy/ligner/${BU_T.kind}/${BU_T.tmdb}`, {method: "POST", body: JSON.stringify(BU_LV)});
    if (BU_T && BU_T.kind + BU_T.tmdb === id) { BU_LIGN = r; buRender(); }
    if (BU_SAML && BU_SAML.id === id) buSammenlign(true);
  } catch (e) { BU_LIGN = {fejl: e.message}; buRender(); }
}
// 3.20.0 – motorversion 2: lagene B, C og D kan slås til og fra, udgaverne kan ses side om side, og en testrapport kan kopieres.
// 3.21.0 – motorversion 3: lag D bruger de sorterede nøgleord (faste point pr. kategori), og lag E giver højst én fra samme serie.
let BU_SAML = null, BU_RAP = null;
function buLag(k, v) {
  const L = BU_LV.lag; L[k] = v;
  if (k === "b" && !v) { L.c = false; L.d = false; }
  if ((k === "c" || k === "d") && v) L.b = true;
  buLigner();
}
function buLagTillaeg(v) { const x = parseFloat(String(v).replace(",", ".")); if (isNaN(x) || x < 0 || x > BU_MOTOR.tillaeg_max) return toast("Skriv et tal fra 0 til " + BU_MOTOR.tillaeg_max, true); BU_LV.lag.tillaeg = x; buLigner(); }
async function buSammenlign(igen) {
  if (!BU_T) return;
  const id = BU_T.kind + BU_T.tmdb;
  if (!igen && BU_SAML && BU_SAML.id === id) { BU_SAML = null; return buRender(); }
  if (!igen) { BU_SAML = {id}; buRender(); }
  try { const r = await api(`/api/buddy/sammenlign/${BU_T.kind}/${BU_T.tmdb}`, {method: "POST", body: JSON.stringify(BU_LV)}); if (BU_SAML && BU_SAML.id === id) { BU_SAML = {id, r}; buRender(); } }
  catch (e) { BU_SAML = {id, fejl: e.message}; buRender(); }
}
function buSamlKort() {
  const S = BU_SAML;
  if (!S || !BU_T || S.id !== BU_T.kind + BU_T.tmdb) return "";
  if (S.fejl) return `<div class="warn" style="margin-top:8px">${esc(S.fejl)}</div>`;
  if (!S.r) return '<div class="card empty" style="margin-top:8px">Regner udgaverne …</div>';
  const flyt = f => f == null ? "" : f === "ny" ? ' <span style="color:var(--ok)">ny</span>' : f > 0 ? ` <span style="color:var(--ok)">↑${f}</span>` : f < 0 ? ` <span style="color:var(--warn)">↓${-f}</span>` : "";
  return `<div class="card" style="margin-top:8px;overflow-x:auto"><div class="small" style="margin-bottom:8px">Samme titel, samme vægte og samme kandidater i de fem udgaver. Pilene viser, hvor meget en titel er rykket i forhold til udgaven til venstre. Nøgleordstillæg: højst ${String(S.r.tillaeg).replace(".", ",")} point.</div>
    <div style="display:grid;grid-template-columns:repeat(5,minmax(200px,1fr));gap:14px">${S.r.udgaver.map(u => `<div><b>${esc(u.navn)}</b><ol style="margin:6px 0 0;padding-left:20px">${u.titler.map(t =>
      `<li style="margin-bottom:5px;cursor:pointer" onclick="buVis('${t.kind}',${t.tmdb})">${esc(t.title)} <span class="small">${t.year ? "(" + t.year + ")" : ""} · ${t.score}${flyt(t.flyt)}</span>${buOrdLinje(t) ? `<div class="small">${buOrdLinje(t)}</div>` : ""}</li>`).join("")}</ol></div>`).join("")}</div></div>`;
}
async function buRapport() {
  const ekstra = $("buRapEkstra") ? $("buRapEkstra").value : "";
  BU_RAP = {venter: true, ekstra}; buRender();
  try { const r = await api("/api/buddy/motor/rapport", {method: "POST", body: JSON.stringify({ekstra, vaegte: BU_LV ? BU_LV.vaegte : null})}); BU_RAP = {...r, ekstra}; } catch (e) { BU_RAP = {fejl: e.message, ekstra}; }
  buRender();
}
function buRapKopi() { navigator.clipboard.writeText(BU_RAP.tekst).then(() => toast("Rapporten er kopieret"), () => toast("Kunne ikke kopiere – markér teksten og kopiér selv", true)); }
function buRapHent() {
  const a = document.createElement("a"); a.href = URL.createObjectURL(new Blob([BU_RAP.tekst], {type: "text/plain;charset=utf-8"})); a.download = "buddy-testrapport.txt"; a.click(); URL.revokeObjectURL(a.href);
}
function buRapKort() {
  const R = BU_RAP || {};
  return `<div class="card" style="margin-top:8px"><b>Testrapport</b><div class="small" style="margin:4px 0 8px">Kører et bredt, fast testsæt af kendte titler (de to mest kendte film i hver genre, kendte serier og nordiske titler med og uden nøgleord) gennem alle udgaver. Teksten kan kopieres eller hentes som fil og vises til andre.</div>
    <label for="buRapEkstra" class="small">Flere titler, én pr. linje – skrevet præcis som under Titler (valgfrit)</label>
    <textarea id="buRapEkstra" rows="3" style="width:100%;margin:4px 0 8px">${esc(R.ekstra || "")}</textarea>
    <div class="row" style="gap:8px;flex-wrap:wrap"><button class="b pri" ${R.venter ? "disabled" : ""} onclick="buRapport()">${R.venter ? "Regner …" : "Lav testrapport"}</button>
      ${R.tekst ? `<button class="b" onclick="buRapKopi()">Kopiér</button><button class="b" onclick="buRapHent()">Hent som fil</button><span class="small">${R.titler} titler</span>` : ""}</div>
    ${R.fejl ? `<div class="warn" style="margin-top:8px">${esc(R.fejl)}</div>` : ""}
    ${R.tekst ? `<pre style="margin-top:10px;max-height:420px;overflow:auto;white-space:pre-wrap;font-size:12px">${esc(R.tekst)}</pre>` : ""}</div>`;
}
function buOrdLinje(t) {     // de nøgleord, der gav tillæg: ordet, kategorien og de point, det gav
  return (t.ord || []).map(o => `${esc(o.ord)} <span style="color:var(--mut,#a3aba8)">(${esc(o.navn.toLowerCase())} +${String(o.point).replace(".", ",")})</span>`).join(" · ");
}
function buLignSaet(k, v) { BU_LV[k] = v; buLigner(); }
function buLignVaegt(g, v) { const x = parseFloat(String(v).replace(",", ".")); if (isNaN(x) || x < 0 || x > 100) return toast("Skriv et tal fra 0 til 100", true); BU_LV.vaegte[g] = x; buLigner(); }
function buLignStart() { BU_LV.metode = BU_MOTOR.start.metode; BU_LV.vaegte = {...BU_MOTOR.start.vaegte}; BU_LV.lag = {...BU_MOTOR.start.lag}; buLigner(); }
async function buLignGem() {
  const m = BU_MOTOR.metoder.find(x => x.key === BU_LV.metode);
  if (!confirm(`Gem ${BU_LV.lag.b ? "de valgte lag" : `"${m.navn}"`} og de viste vægte som standard for Buddys motor?`)) return;
  try { BU_MOTOR.standard = await api("/api/buddy/motor", {method: "POST", body: JSON.stringify(BU_LV)}); toast("Gemt som standard"); buRender(); } catch (e) { toast(e.message, true); }
}
function buLignKort() {
  if (!BU_T || !BU_T.fakta) return "";
  const M = BU_MOTOR, V = BU_LV, r = BU_LIGN;
  let ud = `<h3 style="margin:22px 0 6px">Ligner <span class="small">· motorens bud, kun til dig</span></h3>`;
  if (!M || !V) return ud + '<div class="card empty">Henter …</div>';
  const L = V.lag, sl = std0 => ["b", "c", "d", "e"].every(k => !!std0.lag[k] === !!L[k]) && Number(std0.lag.tillaeg) === Number(L.tillaeg);
  const std = M.standard, ens = std.metode === V.metode && M.grupper.every(g => Number(std.vaegte[g.key]) === Number(V.vaegte[g.key])) && sl(std);
  ud += `<div class="card"><div class="small" style="margin-bottom:8px">Prøv metoderne på titler, du kender godt, og se, hvilken der giver den liste, du selv ville have lavet. Grænserne (fx Grafisk vold) tæller ikke med i ligheden.</div>
    <div style="border:1px solid var(--line,#2b3037);border-radius:10px;padding:10px 12px;margin-bottom:10px"><b>Motorversion 3</b> <span class="small">· fire lag, der kan slås til hver for sig</span>
      <div style="display:flex;flex-direction:column;gap:6px;margin-top:6px">
        <label style="display:flex;gap:8px;align-items:flex-start"><input type="checkbox" id="buLagB" ${L.b ? "checked" : ""} onchange="buLag('b',this.checked)"><span><b>B · Lighed pr. gruppe</b><div class="small">Stemning, tempo, genrer, miljø og form regnes hver for sig og lægges sammen med vægtene nedenfor. Så betyder 20 for genrer faktisk 20.</div></span></label>
        <label style="display:flex;gap:8px;align-items:flex-start"><input type="checkbox" id="buLagC" ${L.c ? "checked" : ""} onchange="buLag('c',this.checked)"><span><b>C · Sjældne træk vejer mere</b><div class="small">Kun i Genrer og Miljø og tid: at to titler begge er krigsfilm, siger mere, end at begge er dramaer.</div></span></label>
        <label style="display:flex;gap:8px;align-items:flex-start"><input type="checkbox" id="buLagD" ${L.d ? "checked" : ""} onchange="buLag('d',this.checked)"><span><b>D · Tillæg for fælles nøgleord</b> <span class="small">· højst <input type="text" inputmode="decimal" id="buLagTillaeg" value="${String(L.tillaeg).replace(".", ",")}" style="width:52px" onchange="buLagTillaeg(this.value)"> point</span>
          <div class="small">Kun nøgleord, der siger, hvad historien handler om, hvor og hvornår (fx "world war ii", "prison"), tæller – med faste point pr. kategori. Et bart årti ("1940s") giver 1 point og kun sammen med et andet fælles ord. Ordene sorterer de 100 bedste om og kan kun hæve. Se og ret ordene under fanen Nøgleord. Nøgleord vises kun her, aldrig for kunderne.${r && !r.fejl && r.ord_sorteret === false ? ' <b style="color:var(--warn)">Ordene er ikke sorteret endnu, så laget giver 0 point.</b>' : ""}</div></span></label>
        <label style="display:flex;gap:8px;align-items:flex-start"><input type="checkbox" id="buLagE" ${L.e ? "checked" : ""} onchange="buLag('e',this.checked)"><span><b>E · Højst én fra samme serie</b><div class="small">Toy Story 2, 3 og 4 fylder ikke hele listen: kun den, der ligner mest, kommer med. Film samles efter TMDB's filmserier, serier efter titlen.</div></span></label></div></div>
    <div class="small" style="margin-bottom:6px">${L.b ? "Med lag B slået til bruges metoderne herunder ikke." : "Uden lag B bruges den valgte metode herunder (som i 3.19.0)."}</div>
    <div style="display:flex;flex-direction:column;gap:6px${L.b ? ";opacity:.5" : ""}">${M.metoder.map(m => `<label style="display:flex;gap:8px;align-items:flex-start"><input type="radio" name="buMetode" ${V.metode === m.key ? "checked" : ""} ${L.b ? "disabled" : ""} onchange="buLignSaet('metode','${m.key}')">
      <span><b>${esc(m.navn)}</b>${std.valgt && std.metode === m.key ? ' <span class="small" style="color:var(--ok)">· din standard</span>' : ""}<div class="small">${esc(m.tekst)}</div></span></label>`).join("")}</div>
    <div class="row" style="gap:12px;flex-wrap:wrap;margin-top:12px;align-items:flex-end">${M.grupper.map(g => `<label style="display:block"><span class="small">${esc(g.navn)}</span><br>
      <input type="text" inputmode="decimal" value="${String(V.vaegte[g.key]).replace(".", ",")}" style="width:70px" onchange="buLignVaegt('${g.key}',this.value)"></label>`).join("")}</div>
    <div class="row" style="gap:16px;flex-wrap:wrap;margin-top:10px">
      <label class="small"><input type="checkbox" ${V.begge ? "checked" : ""} onchange="buLignSaet('begge',this.checked)"> Også ${BU_T.kind === "movie" ? "serier" : "film"}</label>
      <label class="small"><input type="checkbox" ${V.lavt ? "checked" : ""} onchange="buLignSaet('lavt',this.checked)"> Vis også titler med lavt kendskab</label></div>
    <div class="row" style="gap:8px;flex-wrap:wrap;margin-top:12px"><button class="b${ens ? "" : " pri"}" ${ens && std.valgt ? "disabled" : ""} onclick="buLignGem()">Gem som standard</button>
      <button class="b" onclick="buLignStart()">Tilbage til startværdierne</button>
      <button class="b" onclick="buSammenlign()">${BU_SAML && BU_SAML.id === BU_T.kind + BU_T.tmdb ? "Skjul sammenligningen" : "Sammenlign udgaverne"}</button></div>
    <div class="small" style="margin-top:8px">Vægtene er forholdet mellem grupperne; hver gruppes vægt deles ligeligt mellem dens punkter. ${std.valgt ? `Standard valgt ${buTid(std.valgt_at)}.` : "Du har ikke valgt en standard endnu."}</div></div>`;
  ud += buSamlKort();
  if (!r) return ud + '<div class="card empty" style="margin-top:8px">Regner …</div>' + buRapKort();
  if (r.fejl) return ud + `<div class="warn" style="margin-top:8px">${esc(r.fejl)}</div>` + buRapKort();
  if (!r.kilde.maerket) ud += `<div class="warn" style="margin-top:8px">Titlen er ikke mærket af AI'en endnu, så ligheden bygger kun på det, TMDB ved (genrer, længde, sprog, år). Listen bliver bedre, når titlen er mærket.</div>`;
  const par = x => `${esc(x.navn)} <span class="small">${buTal(x.a)} · ${buTal(x.b)}</span>`;
  ud += `<div class="card" style="padding:0;overflow-x:auto;margin-top:8px"><table><thead><tr><th>Titel</th><th>Ligner</th><th>Fælles og forskel</th><th class="hs">Dækning</th></tr></thead><tbody>
    ${r.titler.length ? r.titler.map(t => `<tr style="cursor:pointer" onclick="buVis('${t.kind}',${t.tmdb})"><td><b>${esc(t.title)}</b> <span class="small">${t.year ? "(" + t.year + ")" : ""}</span><div class="small">${t.kind === "movie" ? "Film" : "Serie"}${t.kendskab != null && t.kendskab < 0.4 ? ' · <span style="color:var(--warn)">lavt kendskab</span>' : ""}</div></td>
      <td><b>${t.score}</b><div class="small hs">lighed ${t.lighed}${t.tillaeg ? " · +" + String(t.tillaeg).replace(".", ",") + " nøgleord" : ""}</div></td>
      <td class="small"><b>Fælles:</b> ${t.faelles.length ? t.faelles.map(par).join(" · ") : "intet tydeligt"}${t.forskel.length ? `<br><b>Forskel:</b> ${t.forskel.map(par).join(" · ")}` : ""}${buOrdLinje(t) ? `<br><b>Nøgleord:</b> ${buOrdLinje(t)}` : (r.lag && r.lag.d && !t.har_ord ? '<br><span style="color:var(--mut,#a3aba8)">ingen nøgleord hos TMDB</span>' : "")}${t.samme_serie && t.samme_serie.length ? `<br><span style="color:var(--mut,#a3aba8)">Samme serie, ikke vist: ${esc(t.samme_serie.slice(0, 4).join(" · "))}${t.samme_serie.length > 4 ? " …" : ""}</span>` : ""}</td>
      <td class="small hs">${t.daekning} %</td></tr>`).join("") : '<tr><td colspan="4" class="empty">Ingen titler at sammenligne med endnu.</td></tr>'}</tbody></table></div>
    <div class="small" style="margin-top:6px">Sammenlignet med ${r.sammenlignet} titler. Tallet under "Ligner" er ligheden ganget med dækningen (hvor meget af vægten der kunne sammenlignes). Tallene efter hvert punkt er denne titel · den anden. Tryk på en titel for at gå videre.</div>`;
  return ud + buRapKort();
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
      `<div style="min-width:210px"><span${p.v > 0 ? ' style="font-weight:700"' : ""}>${esc(p.navn)}</span> <span class="small"${p.v > 0 ? ' style="color:var(--acc,#58D9AE)"' : ""}>${p.tilstand === "tmdb" || p.tilstand === "ai_sat" ? buTal(p.v) : BU_TILSTAND[p.tilstand]}</span></div>`).join("")}</div></div>`;
  }).join("");
  const A = t.ai, liste = L => L.map(x => `${esc(x.navn)} <b>${buTal(x.v ?? null)}</b>`).join(" · ");
  const aiKort = !A ? (f ? `<div class="card" style="margin-top:12px"><div class="row" style="justify-content:space-between;gap:10px;flex-wrap:wrap"><div class="small">${t.ai_fejl ? `AI'ens svar er afvist ${t.ai_fejl} gange for denne titel.` : "Titlen er ikke mærket af AI'en endnu."}</div>
      <button class="b sm" onclick="buMaerk()">Mærk titlen nu</button></div></div>` : "") : `<div class="card" style="margin-top:12px"><div class="row" style="justify-content:space-between;gap:10px;flex-wrap:wrap">
      <div><b>Sådan opfatter AI'en titlen</b><div class="small">${esc((A.model || "").replace("claude-", ""))} · mærket ${buTid(A.marked_at)} · prompt ${A.prompt_version} · katalog ${A.katalog_version}${A.om ? " · står til at blive mærket om" : ""}</div></div>
      <button class="b sm" onclick="buMaerk()">Mærk denne titel igen</button></div>
      <div style="margin-top:8px">${esc(A.beskrivelse)}</div>
      <div class="small" style="margin-top:6px"><b>Kendskab:</b> ${buKr(A.kendskab)}${A.kendskab < 0.4 ? ' <span style="color:var(--warn)">· lavt: AI\'en kender næppe titlen, så mærkerne bygger kun på TMDB\'s tekst</span>' : ""}</div>
      <div class="small" style="margin-top:6px"><b>Mærker for sig:</b> ${liste(A.ekstra)}</div>
      <div class="small" style="margin-top:4px"><b>Indholdsadvarsler:</b> ${liste(A.advarsler)}</div></div>`;
  return `<div class="row" style="margin-bottom:10px"><button class="b sm" onclick="BU_T=null;buRender()">← Tilbage til listen</button></div>
    <div class="card"><div class="row" style="justify-content:space-between;gap:10px;flex-wrap:wrap"><div><b style="font-size:18px">${esc(t.title)}</b>${t.year ? ` <span class="small">(${t.year})</span>` : ""}
      <div class="small">${t.kind === "movie" ? "Film" : "Serie"} · ${esc(t.bibliotek || "")}${t.i_plex ? "" : " · ikke længere i Plex"} · TMDB ${t.tmdb}${t.facts_at ? " · fakta hentet " + buTid(t.facts_at) : ""}</div></div>
      <button class="b sm" onclick="buIgen()">Hent fakta igen</button></div>${fakta}</div>
    ${aiKort}<p class="small" style="margin:12px 0 0">Tallene er på skalaen 0 · 0,3 · 0,6 · 1. "Afventer AI" betyder, at titlen ikke er mærket af AI'en endnu.</p>` + grupper + buLignKort();
}
function buKr(x, d = 2) { return x == null ? "–" : Number(x).toFixed(d).replace(".", ","); }
function buPct(x) { return x == null ? "–" : Math.round(100 * x) + " %"; }
async function buAiGem(b, tekst) {
  try { await api("/api/buddy/indstillinger", {method: "POST", body: JSON.stringify(b)}); toast(tekst || "Gemt"); await buHentAi(); } catch (e) { toast(e.message, true); }
}
function buLofter() {
  buAiGem({loft_dag: $("buLoftDag").value, loft_md: $("buLoftMd").value, loft_nat: $("buLoftNat").value, kurs: $("buKurs").value});
}
async function buAiKoer(sti, tekst) {
  try { await api("/api/buddy/ai/" + sti, {method: "POST"}); toast(tekst); setTimeout(buLoad, 1200); } catch (e) { toast(e.message, true); }
}
async function buAiOm() {
  const a = BU_AI, pr = (a.modeller.find(m => m.id === a.indst.model) || {}).pr_titel;
  if (!confirm(`${a.tal.foraeldet} titler er mærket med en anden model eller version. Skal de mærkes om?` + (pr ? `\n\nDet koster ca. ${buKr(a.tal.foraeldet * pr)} kr.` : "") + "\n\nDe mærkes om ved de næste kørsler, inden for lofterne.")) return;
  try { const r = await api("/api/buddy/ai/om", {method: "POST"}); toast(`${r.antal} titler bliver mærket om`); await buHentAi(); } catch (e) { toast(e.message, true); }
}
function buAi() {
  const a = BU_AI;
  if (!a) return '<div class="card empty">Henter …</div>';
  if (a.fejl) return `<div class="warn">${esc(a.fejl)}</div>`;
  const i = a.indst, t = a.tal, valgt = a.modeller.find(m => m.id === i.model);
  const tal = (n, tx) => `<div style="min-width:120px"><div style="font-size:22px;font-weight:700">${n}</div><div class="small">${tx}</div></div>`;
  const noegle = a.noegle ? "" : `<div class="warn" style="margin-bottom:12px"><b>API-nøglen mangler.</b> Læg linjen <code>ANTHROPIC_API_KEY=…</code> i <code>/opt/fangarr/fangarr.env</code> på feeder, og start Fangarr igen.
    Nøglen må aldrig stå i chatten eller i dokumentationen. Uden nøglen bruges der ingen AI.</div>`;
  const top = `<div class="card"><div class="row" style="gap:18px;flex-wrap:wrap;align-items:flex-end">
      ${tal(t.maerket, "titler mærket af AI")}${tal(t.mangler, "mangler mærker")}${tal(buKr(a.forbrug.dag) + " kr.", `brugt i dag<br>loft ${buKr(i.loft_dag, 0)} kr.`)}${tal(buKr(a.forbrug.md) + " kr.", `brugt denne måned<br>loft ${buKr(i.loft_md, 0)} kr.`)}
      <div style="margin-left:auto">${i.ai ? `<button class="b" onclick="buAiGem({ai:false},'AI er slået fra')">Slå AI fra</button>` : `<button class="b pri" onclick="buAiGem({ai:true},'AI er slået til')">Slå AI til</button>`}</div></div>
      <div class="small" style="margin-top:8px">${!i.ai ? '<b style="color:var(--warn)">AI er slået fra.</b> Der sendes intet til AI\'en: ingen mærkning, ingen modeltest.'
        : a.klar ? `<b style="color:var(--warn)">${esc(a.klar)}.</b> Mærkningen fortsætter af sig selv, når det er i orden igen.`
        : !i.model ? "Ingen model er valgt endnu, så der mærkes ikke. Kør modeltesten, og vælg en model."
        : `Natjobbet mærker op til ${i.loft_nat} titler pr. døgn med ${esc(valgt.navn)}. I dag: ${t.i_dag}.`}
        ${t.ai_fejl ? ` ${t.ai_fejl} titler er sat til side, fordi AI'ens svar blev afvist tre gange.` : ""}${t.om ? ` ${t.om} titler står til at blive mærket om.` : ""}</div>
      ${BU.koerer ? '<div class="small" style="margin-top:8px">En kørsel er i gang. Siden opdaterer sig selv hvert 5. sekund. <a href="#" onclick="buStop();return false">Stop kørslen</a></div>' : ""}</div>`;
  const model = `<h3 style="margin:18px 0 6px">Model</h3>
    <div class="card"><label style="display:flex;gap:8px;align-items:flex-start;margin-bottom:8px"><input type="radio" name="buModel" ${!i.model ? "checked" : ""} onchange="buAiGem({model:''},'Ingen model – der mærkes ikke')"> <span><b>Ingen model</b><div class="small">Der mærkes ikke.</div></span></label>
      ${a.modeller.map(m => `<label style="display:flex;gap:8px;align-items:flex-start;margin-bottom:8px"><input type="radio" name="buModel" ${i.model === m.id ? "checked" : ""} onchange="buAiGem({model:'${m.id}'},'${esc(m.navn)} er valgt')">
        <span><b>${esc(m.navn)}</b><div class="small">Listepris: ${buKr(m.ind)} $ ind og ${buKr(m.ud)} $ ud pr. 1 mio. tokens.
          ${m.pr_titel != null ? `Målt hos dig: <b>${buKr(m.pr_titel * 1000)} kr. pr. 1.000 titler</b>. De ${t.mangler} titler, der mangler, koster ca. ${buKr(t.mangler * m.pr_titel)} kr.` : "Prisen pr. titel kendes først efter modeltesten."}</div></span></label>`).join("")}
      <div class="row" style="gap:8px;flex-wrap:wrap;margin-top:6px">
        ${i.model && !BU.koerer ? `<button class="b pri" onclick="buAiKoer('maerk','Mærkningen er startet')">Mærk nu</button>` : ""}
        ${i.model && t.foraeldet ? `<button class="b" onclick="buAiOm()">Mærk ${t.foraeldet} forældede om …</button>` : ""}</div>
      <div class="small" style="margin-top:8px">En titel mærkes kun om, når du trykker på det. Promptversion ${a.prompt_version} · katalogversion ${a.katalog_version} · ${a.pr_kald} titler pr. kald.</div></div>`;
  const felt = (id, navn, v, hint) => `<label style="display:block;min-width:150px"><span class="small">${navn}</span><br><input ${id} type="text" inputmode="decimal" value="${String(v).replace(".", ",")}" style="width:110px"><div class="small">${hint}</div></label>`;
  const lofter = `<h3 style="margin:18px 0 6px">Lofter</h3>
    <div class="card"><div class="row" style="gap:16px;flex-wrap:wrap;align-items:flex-start">
      ${felt('id="buLoftDag"', "Kr. pr. dag", i.loft_dag, "")}${felt('id="buLoftMd"', "Kr. pr. måned", i.loft_md, "")}${felt('id="buLoftNat"', "Mærkninger pr. døgn", i.loft_nat, "")}${felt('id="buKurs"', "Kr. pr. dollar", i.kurs, "til omregning")}
      <button class="b" style="align-self:center" onclick="buLofter()">Gem lofter</button></div>
      <div class="small" style="margin-top:8px">Når et loft er nået, stopper mærkningen og fortsætter, hvor den slap, næste dag. Kronebeløbene regnes ud fra listepriserne og kursen her; Anthropics regning er den, der gælder.</div></div>`;
  const log = `<h3 style="margin:18px 0 6px">AI-log <span class="small">· de seneste ${a.log.length} kald</span></h3>
    <div class="card" style="padding:0;overflow-x:auto"><table><thead><tr><th>Tid</th><th>Formål</th><th class="hs">Model</th><th>Titler</th><th class="hs">Tokens ind/ud</th><th>Kr.</th><th class="hs">Sek.</th><th>Forsøg</th><th>Fejl</th></tr></thead>
      <tbody>${a.log.length ? a.log.map(x => `<tr><td class="small" style="white-space:nowrap">${buTid(x.ts)}</td><td class="small">${x.formaal === "modeltest" ? "Modeltest" : "Mærkning"}</td><td class="small hs">${esc((x.model || "").replace("claude-", ""))}</td>
        <td>${x.titler}</td><td class="small hs">${x.tokens_ind} / ${x.tokens_ud}</td><td>${buKr(x.pris_kr, 3)}</td><td class="small hs">${buKr(x.ms / 1000, 1)}</td><td class="small">${x.forsoeg}</td>
        <td class="small"${x.fejl ? ' style="color:var(--bad)"' : ""}>${esc(x.fejl || "")}</td></tr>`).join("") : '<tr><td colspan="9" class="empty">Ingen kald endnu.</td></tr>'}</tbody></table></div>`;
  return noegle + top + model + buTest() + lofter + log;
}
function buTest() {
  const a = BU_AI, r = BU_TEST;
  const knap = BU.koerer ? "" : `<button class="b${r && r.modeller.length ? "" : " pri"}" onclick="if(confirm('Modeltesten sender ca. 60 titler gennem begge modeller. Det koster få kroner og tager nogle minutter. Titlernes rigtige mærker røres ikke.'))buAiKoer('test','Modeltesten er startet')">${r && r.modeller.length ? "Kør modeltesten igen" : "Kør modeltesten"}</button>`;
  let ud = `<h3 style="margin:18px 0 6px">Modeltest</h3>`;
  if (!r || !r.modeller.length) return ud + `<div class="card"><div class="small" style="margin-bottom:8px">Ca. 60 af dine egne titler (kendte, nordiske, mellemkendte, nogle AI'en næppe kender, og titler med hård aldersgrænse) sendes gennem begge modeller.
    Bagefter ser du dem side om side med prisen pr. 1.000 titler, og så vælger du model.</div>${knap}</div>`;
  const P = {}; BU.grupper.forEach(g => g.punkter.forEach(p => P[p.key] = p.navn));
  BU.advarsler.forEach(x => P[x.key] = x.navn); BU.ekstra.forEach(x => P[x.key] = x.navn);
  const ids = r.modeller.map(m => m.id), kort = m => esc(m.navn.replace("Claude ", ""));
  ud += `<div class="card" style="padding:0;overflow-x:auto"><table><thead><tr><th>Model</th><th>Titler</th><th>Kr. pr. 1.000 titler</th><th class="hs">Testen kostede</th><th>Kendskab (snit)</th><th>"Ved ikke"</th><th class="hs">Afviste svar</th><th class="hs">Sek.</th></tr></thead>
    <tbody>${r.modeller.map(m => `<tr><td><b>${esc(m.navn)}</b></td><td>${m.titler}</td><td><b>${buKr(m.pr_1000)}</b></td><td class="hs">${buKr(m.kr)} kr.</td><td>${m.kendskab == null ? "–" : buKr(m.kendskab)}</td><td>${buPct(m.ved_ikke)}</td><td class="hs">${m.afviste}</td><td class="hs">${m.sek}</td></tr>`).join("")}</tbody></table></div>
    <div class="card" style="margin-top:12px"><div class="small">${r.enighed ? `De to modeller giver <b>samme værdi på ${buPct(r.enighed.ens)}</b> af punkterne og ligger højst ét trin fra hinanden på ${buPct(r.enighed.taet)} (${r.enighed.punkter} punkter i alt).` : "Modellerne kan ikke sammenlignes endnu."}
      ${r.enighed && r.enighed.graenser ? `<br><b>Grænser</b> (de fem punkter, "vis mig aldrig" kan spærre på): samme værdi på ${buPct(r.enighed.graenser.ens)}, højst ét trin på ${buPct(r.enighed.graenser.taet)}.
        <b${r.enighed.spaerre ? ' style="color:var(--warn)"' : ""}>${r.enighed.spaerre_titler} titler ville blive spærret af den ene model, men ikke af den anden</b> (${r.enighed.spaerre} punkter).
        <b${r.enighed.adv ? ' style="color:var(--warn)"' : ""}>${r.enighed.adv_titler} titler har en indholdsadvarsel hos den ene, som den anden ikke har sat</b> (${r.enighed.adv} advarsler). De titler er mærket ⚠ nedenfor.` : ""}
      <br>Åbn en titel, du kender godt, og se, hvem der rammer bedst. Særligt de nordiske titler og dem med lavt kendskab er værd at se på.</div><div style="margin-top:8px">${knap}</div></div>`;
  ud += r.titler.map(t => {
    const id = t.kind + t.tmdb, A = t.svar[ids[0]] || {}, B = t.svar[ids[1]] || {};
    const linje = (m, x) => `<div class="small" style="margin-top:6px"><b>${kort(m)}:</b> ${x.fejl ? `<span style="color:var(--bad)">${esc(x.fejl)}</span>` : !x.marks ? "intet svar" : `kendskab ${buKr(x.kendskab)} · ${esc(x.beskrivelse)}`}</div>`;
    let detal = "";
    if (BU_TEST_AABEN[id] && A.marks && B.marks) {
      const fors = Object.keys(A.marks).filter(k => A.marks[k] !== B.marks[k]);
      const eks = (x, f) => Object.entries(x[f] || {}).filter(([, v]) => v).map(([k, v]) => `${esc(P[k] || k)} ${buTal(v)}`).join(", ") || "ingen";
      detal = `<div style="display:flex;flex-wrap:wrap;gap:4px 18px;margin-top:8px">${fors.map(k => `<div class="small" style="min-width:230px"><b>${esc(P[k] || k)}</b> ${buTal(A.marks[k])} · ${buTal(B.marks[k])}</div>`).join("") || '<span class="small">Ingen forskelle.</span>'}</div>
        <div class="small" style="margin-top:8px"><b>Ens hos begge (over 0):</b> ${Object.keys(A.marks).filter(k => A.marks[k] === B.marks[k] && A.marks[k] > 0).map(k => `${esc(P[k] || k)} ${buTal(A.marks[k])}`).join(" · ") || "ingen"}</div>
        <div class="small" style="margin-top:6px"><b>Mærker for sig og advarsler:</b> ${kort(r.modeller[0])}: ${eks(A, "ekstra")}; ${eks(A, "advarsler")} · ${kort(r.modeller[1])}: ${eks(B, "ekstra")}; ${eks(B, "advarsler")}</div>`;
    }
    return `<div class="card" style="margin-top:8px"><div class="row" style="justify-content:space-between;gap:8px;cursor:pointer" onclick="BU_TEST_AABEN['${id}']=!BU_TEST_AABEN['${id}'];buRender()">
      <div><b>${esc(t.title)}</b> <span class="small">· ${t.kind === "movie" ? "film" : "serie"}</span></div><div class="small" style="white-space:nowrap">${t.forskelle} forskelle ${BU_TEST_AABEN[id] ? "▾" : "▸"}</div></div>
      ${(t.spaerre || []).length ? `<div class="small" style="margin-top:4px;color:var(--warn)">⚠ Spærres forskelligt: ${t.spaerre.map(k => `${esc(P[k] || k)} ${buTal(A.marks[k])} · ${buTal(B.marks[k])}`).join(", ")}</div>` : ""}
      ${(t.adv || []).length ? `<div class="small" style="margin-top:4px;color:var(--warn)">⚠ Advarsel kun hos den ene: ${t.adv.map(k => `${esc(P[k] || k)} ${buTal(A.advarsler[k] ?? null)} · ${buTal((B.advarsler || {})[k] ?? null)}`).join(", ")}</div>` : ""}
      ${linje(r.modeller[0], A)}${linje(r.modeller[1], B)}${BU_TEST_AABEN[id] && A.marks && B.marks ? `<div class="small" style="margin-top:8px">Forskelle, vist som ${kort(r.modeller[0])} · ${kort(r.modeller[1])}:</div>` : ""}${detal}</div>`;
  }).join("");
  return ud;
}
async function buMaerk() {
  try { toast("Sender titlen til AI'en …"); BU_T = await api(`/api/buddy/titel/${BU_T.kind}/${BU_T.tmdb}/maerk`, {method: "POST"}); toast("Titlen er mærket"); buRender(); } catch (e) { toast(e.message, true); }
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

// 3.23.0 – trin B1a: hvem har Buddy i guiden (standard: ingen), nødbremsen, og målingen af, om forslagene bliver brugt.
let BU_GUIDE = null, BU_MAAL = null, BU_MAAL_DAGE = 30;
async function buGuideGem(b) {
  try { BU_GUIDE = await api("/api/buddy/guide", {method: "POST", body: JSON.stringify(b)}); toast("Gemt"); buRender(); } catch (e) { toast(e.message, true); }
}
// 3.30.0 – reality-serierne sorteres i undertyper, så fravalget "Dating- og kendisreality" ikke rammer Top Gear og MasterChef.
function buReality(r) {
  if (!r) return "";
  const valg = t => r.typer.map(x => `<option value="${x.key}" ${x.key === t ? "selected" : ""}>${esc(x.navn)}</option>`).join("");
  return `<div style="margin-top:14px"><b>Reality-serierne</b> <span class="small">– ${r.i_alt} serier i Plex har TMDB's genre Reality. Fravalget "Dating- og kendisreality" rammer kun de to første typer.</span>
    <div class="small" style="margin-top:4px">${r.typer.map(x => `${x.fravalg ? "<b>" : ""}${esc(x.navn)}: ${x.antal}${x.fravalg ? "</b>" : ""}`).join(" · ")}${r.mangler ? ` · <span style="color:var(--warn)">${r.mangler} er ikke sorteret</span>` : ""}</div>
    ${r.mangler ? `<div style="margin-top:8px">${r.koerer ? '<span class="small">En kørsel er i gang …</span>' : r.klar ? `<span class="small" style="color:var(--warn)">${esc(r.klar)}</span>`
      : `<button class="b pri" onclick="buRealitySorter()">Sortér ${r.mangler} serier med ${esc(r.model_navn)}</button> <span class="small">Skøn: ca. ${String(r.skoen_kr).replace(".", ",")} kr. Kun titel, år, land og nøgleord sendes.</span>`}</div>` : ""}
    <details style="margin-top:8px"><summary class="small" style="cursor:pointer">Se og ret serierne</summary><div style="max-height:420px;overflow:auto;margin-top:6px"><table><tbody>
      ${r.serier.map((x, i) => `<tr><td>${esc(x.title)} <span class="small">${x.year || ""}${x.rettet ? " · rettet af dig" : ""}</span></td>
        <td><select onchange="buRealityRet(${i}, this.value)">${x.type ? "" : '<option value="" selected>Ikke sorteret</option>'}${valg(x.type)}</select></td></tr>`).join("")}
    </tbody></table></div></details></div>`;
}
async function buRealitySorter() {
  const r = BU_GUIDE.reality;
  if (!confirm(`Sortér ${r.mangler} reality-serier med ${r.model_navn}?\n\nSkøn: ca. ${String(r.skoen_kr).replace(".", ",")} kr. Den rigtige pris står i AI-loggen bagefter.\nTil AI'en sendes kun titel, år, land og TMDB's nøgleord – intet om kunder.`)) return;
  try { await api("/api/buddy/reality/sorter", {method: "POST"}); toast("Sorteringen er sat i gang"); setTimeout(buLoad, 1500); } catch (e) { toast(e.message, true); }
}
async function buRealityRet(i, type) {
  const x = BU_GUIDE.reality.serier[i];
  if (!type) return;
  try { BU_GUIDE.reality = await api("/api/buddy/reality/ret", {method: "POST", body: JSON.stringify({kind: x.kind, tmdb: x.tmdb, type})}); toast(`${x.title} er flyttet`); BU_GUIDE.fravalg = (await api("/api/buddy/guide")).fravalg; buRender(); } catch (e) { toast(e.message, true); }
}
async function buGuideForfra(uid) {
  const n = (BU_GUIDE.profiler[uid] || []).length;
  if (!confirm(`Start forfra for denne konto?\n\n${n} profil${n === 1 ? "" : "er"} og deres svar slettes helt, og guiden spørger "Hvem ser?" igen. Det kan ikke fortrydes.`)) return;
  try { BU_GUIDE = await api("/api/buddy/guide/forfra", {method: "POST", body: JSON.stringify({uid: Number(uid)})}); toast(`Startet forfra – ${BU_GUIDE.slettet} profil${BU_GUIDE.slettet === 1 ? "" : "er"} slettet`); buRender(); } catch (e) { toast(e.message, true); }
}
// 3.60.0: kunden har glemt admin-koden – koden fjernes, og kunden vælger en ny under Ret profiler i guiden
async function buGuideKode(uid) {
  if (!confirm("Nulstil admin-koden for denne konto?\n\nProfilerne og det, de må, bliver stående. Indtil kunden har valgt en ny kode under Ret profiler, kan alle i husstanden vælge admin-profilen.")) return;
  try { BU_GUIDE = await api("/api/buddy/guide/kode", {method: "POST", body: JSON.stringify({uid: Number(uid)})}); toast("Admin-koden er nulstillet"); buRender(); } catch (e) { toast(e.message, true); }
}
function buGuideKonto(uid, felt, til) {
  const k = JSON.parse(JSON.stringify(BU_GUIDE.konti)), navn = (BU_GUIDE.plex_konti.find(x => String(x.uid) === String(uid)) || {}).navn || (k[uid] || {}).navn || "";
  k[uid] = Object.assign({on: false, test: false, navn}, k[uid] || {});
  k[uid][felt] = til;
  if (felt === "on" && !til) k[uid].test = false;
  if (felt === "test" && til) k[uid].on = true;
  buGuideGem({konti: k});
}
function buGuideTilfoej() {
  const uid = $("buGuideNy").value;
  if (uid) buGuideKonto(uid, "on", true);
}
function buGuideBremse(til) {
  if (til && !confirm("Sluk Buddy for alle konti nu?\n\nGuiden viser så ingenting fra Buddy, og intet måles. Resten af guiden virker som før. Du kan tænde igen med samme knap.")) return;
  buGuideGem({slukket: til});
}
function buGuiden() {
  const g = BU_GUIDE;
  if (!g) return '<div class="card empty">Henter …</div>';
  if (g.fejl) return `<div class="warn">${esc(g.fejl)}</div>`;
  const valgte = Object.keys(g.konti), navn = uid => (g.plex_konti.find(x => String(x.uid) === String(uid)) || {}).navn || g.konti[uid].navn || "Ukendt konto";
  const ledige = g.plex_konti.filter(x => !g.konti[String(x.uid)]);
  return `<div class="card"><b>Hvem har Buddy i guiden?</b><div class="small" style="margin-top:4px">Buddy er slukket for alle konti, indtil du slår den til her. En konto uden Buddy ser guiden præcis som før, og intet om den bliver målt.
      Testværktøjer er de ekstra ting, kun du skal se, fx "Hvorfor fik jeg den?".</div>
    ${g.slukket ? `<div class="warn" style="margin-top:10px"><b>Buddy er slukket for alle.</b> Listen nedenfor gælder først igen, når du tænder. <button class="b" id="buBremseFra" style="margin-left:8px" onclick="buGuideBremse(false)">Tænd igen</button></div>`
                : `<div style="margin-top:10px"><button class="b" id="buBremse" style="border-color:var(--bad);color:var(--bad)" onclick="buGuideBremse(true)">Sluk Buddy for alle</button> <span class="small">Nødbremse – virker med det samme.</span></div>`}</div>
    <div class="card" style="padding:0;overflow-x:auto;margin-top:8px"><table><thead><tr><th>Plex-konto</th><th>Buddy i guiden</th><th>Testværktøjer</th><th>Profiler (højst ${g.profil_max})</th></tr></thead><tbody>
      ${valgte.length ? valgte.map(uid => `<tr><td><b>${esc(navn(uid))}</b>${g.ukendte.includes(Number(uid)) ? ' <span class="small" style="color:var(--warn)">· findes ikke længere i Tautulli</span>' : ""}</td>
        <td><label><input type="checkbox" ${g.konti[uid].on ? "checked" : ""} onchange="buGuideKonto('${uid}','on',this.checked)"> Slået til</label></td>
        <td><label><input type="checkbox" ${g.konti[uid].test ? "checked" : ""} onchange="buGuideKonto('${uid}','test',this.checked)"> Vis</label></td>
        <td>${(g.profiler[uid] || []).length ? (g.profiler[uid] || []).map(p => esc(p.navn) + (p.master ? " (admin)" : ` · ${["må ikke ønske", "må ønske", "ønsker skal godkendes"][p.oensk] || ""}${p.oensk ? (p.koeb ? " · må købe point" : " · må ikke købe point") : ""}${p.loft != null ? ` · loft ${p.loft} point/md. (brugt ${p.brugt})` : ""}`) + ` – ${p.smag.set} bekræftet set (${p.smag.elsker} elsker · ${p.smag.kan_lide} kan lide · ${p.smag.ikke_for_mig} ikke for mig)` + (p.smag.laert ? `<div class="small">Lært: ${esc(p.smag.laert)}</div>` : "") + (p.smag.form ? `<div class="small">Ser mest: ${esc(p.smag.form)}${p.smag.fravalg.length ? " · Vil aldrig se: " + p.smag.fravalg.map(esc).join(", ") : ""}</div>` : "")).join("<br>") : '<span class="small">Ingen endnu</span>'}
          ${(g.koder || []).includes(Number(uid)) ? `<div class="small" style="margin-top:6px">Admin-kode: valgt${(g.godk_venter || {})[uid] ? ` · ${(g.godk_venter || {})[uid]} ønske(r) venter på godkendelse` : ""} <button class="b" style="margin-left:6px" onclick="buGuideKode('${uid}')">Nulstil admin-koden</button></div>` : ""}
          ${g.konti[uid].test ? `<div><button class="b" style="margin-top:6px" onclick="buGuideForfra('${uid}')">Start forfra</button></div>` : ""}</td></tr>`).join("") : '<tr><td colspan="4" class="empty">Ingen konti har Buddy endnu.</td></tr>'}
    </tbody></table></div>
    <div class="row" style="gap:8px;flex-wrap:wrap;align-items:center;margin-top:10px"><select id="buGuideNy"><option value="">Vælg en Plex-konto …</option>${ledige.map(x => `<option value="${x.uid}">${esc(x.navn)}</option>`).join("")}</select>
      <button class="b pri" onclick="buGuideTilfoej()">Slå Buddy til for kontoen</button></div>
    <div class="card" style="margin-top:14px"><b>Mere som denne</b><div class="small" style="margin-top:4px">På titelkortet i guiden, for titler der ligger i Plex: "Fortsæt filmserien" (næste film i rækken) og "Mere som denne" (op til 10 forslag med en kort grund).
        Rækken vises kun med mindst ${g.mere.min_antal} forslag over lighed ${g.mere.min_lighed}. Motoren er låst; det her er kun, hvordan forslagene vises.</div>
      <label style="display:flex;gap:8px;align-items:flex-start;margin-top:10px"><input type="checkbox" id="buMereStraf" ${g.mere.straf ? "checked" : ""} onchange="buGuideGem({mere:{straf:this.checked}})">
        <span><b>Træk ${g.mere.straf_point} point fra svage film</b><div class="small">Kun når TMDB-bedømmelsen er under ${String(g.mere.straf_bed).replace(".", ",")} og mindst ${g.mere.straf_stemmer} har stemt. En titel med få stemmer rammes aldrig. Slå fra for at sammenligne.</div></span></label>
      <div class="small" style="margin-top:12px"><b>Det kan en profil vælge aldrig at se</b> – så mange titler i kataloget rammer hvert valg (tjek, at eksemplerne passer):<br>
        ${g.fravalg.map(f => `${esc(f.navn)}: ${f.antal}${f.eksempler.length ? " (fx " + f.eksempler.map(esc).join(", ") + ")" : ""}`).join("<br>")}</div>
      ${buReality(g.reality)}
      <div class="small" style="margin-top:12px"><b>Miljø-mærker, der ikke passer med sproget:</b> ${g.mere.miljoe.antal} af ${g.mere.miljoe.af} mærker for britisk eller nordisk miljø står på en titel med et andet originalsprog.
        De nævnes ikke i guiden.${g.mere.miljoe.titler.length ? " Eksempler: " + g.mere.miljoe.titler.map(t => `${esc(t.title)} (${t.year || "?"}, ${esc(t.maerke)}, sprog ${esc(t.sprog)})`).join(" · ") + (g.mere.miljoe.antal > g.mere.miljoe.titler.length ? " …" : "") : ""}</div></div>`;
}
// 3.31.0 – Smag (trin C1d): tre måder at lægge en profils svar sammen til forslag på, side om side. Kun her i Fangarr – guiden viser intet af det.
// 3.32.0 – en fjerde måde, "Lidt af det hele", og en oversigt over, hvor mange forslag hver af profilens titler gav.
let BU_SMAG = null, BU_SMAG_VALG = "";
async function buSmagHent(pid, test) {
  BU_SMAG_VALG = test ? "t:" + test : pid ? "p:" + pid : "";
  try { BU_SMAG = await api(`/api/buddy/smag?pid=${encodeURIComponent(pid || "")}&test=${encodeURIComponent(test || "")}`); } catch (e) { BU_SMAG = {fejl: e.message}; }
  buRender();
}
function buSmagSkift(v) { if (!v) return buSmagHent("", ""); v.startsWith("t:") ? buSmagHent("", v.slice(2)) : buSmagHent(v.slice(2), ""); }
async function buSmagVaelg(metode) {
  try { const r = await api("/api/buddy/smag/valg", {method: "POST", body: JSON.stringify({metode})}); BU_SMAG.valgt_metode = r.metode; toast("Valgt"); buRender(); } catch (e) { toast(e.message, true); }
}
function buSmagTekst() {
  const s = BU_SMAG, h = s.hvem, a = s.ankre, L = [];
  L.push(`Buddy – smag (trin C1d) · ${h.test ? "testprofil" : "profil"}: ${h.navn}${h.tekst ? " – " + h.tekst : ""}`);
  L.push(`Elsker: ${a.elsker.join(", ") || "–"}`); L.push(`Kan lide: ${a.kan_lide.join(", ") || "–"}`);
  if (a.set.length) L.push(`Set uden bedømmelse: ${a.set.join(", ")}`);
  L.push(`Ikke for mig: ${a.ikke_for_mig.join(", ") || "–"}`);
  L.push(`Foretrækker: ${h.form} · Vil aldrig se: ${h.fravalg.join(", ") || "–"}${h.laert ? " · Lært: " + h.laert : ""}`);
  if ((a.tal || []).length) { L.push(""); L.push("== Lidt af det hele: det gav hver titel =="); a.tal.forEach(t => L.push(`${t.titel} (${t.svar}): gav ${t.gav} · bedste match ${t.bedste} · gode nok ${t.gode}`)); }
  for (const m of s.metoder_liste || []) {
    L.push(""); L.push(`== ${m.navn} (${(s.metoder[m.key] || []).length}) ==`);
    (s.metoder[m.key] || []).forEach((x, i) => L.push(`${i + 1}. ${x.title} (${x.year || "?"}, ${x.kind === "tv" ? "serie" : "film"}) ${x.score}${x.kun_her ? " *kun her" : ""} · ligner ${x.fra.map(f => f.titel + " " + f.lighed).join(", ")}${x.straf ? ` · −${x.straf} (ligner ${x.nej})` : ""}`));
  }
  L.push(...buSmagNytTekst(s.nyt));
  return L.join("\n");
}
// 3.37.0: dine tre bud, trin 1 – valgene for syv dage, så de kan dømmes, før de kommer i guiden
let BU_BUD = null;
// 3.44.0: Prøv Buddy – samtalen vises her, som guiden senere vil vise den (tekst + kort), plus det, kun Jesper skal se (opslag, tid, pris)
let BU_CH = {id: null, ture: []};
function buHandl(h) { return (h || []).length ? `<div class="small" style="margin-top:4px">${h.map(x => `<span style="display:inline-block;padding:3px 9px;border:1px solid var(--line);border-radius:999px;margin-right:6px">${esc(x.tekst)}</span>`).join("")} <span style="opacity:.7">· knapper i guiden (etape 2-3)</span></div>` : ""; }
function buLinks(l) { return (l || []).map(x => `<div class="small" style="margin-top:4px">→ <a href="https://guide.stream365.vip/${esc(x.sted)}" target="_blank" rel="noopener">Se i guiden: ${esc(x.overskrift)}</a></div>`).join(""); }
function buSerie(k) { return k.afsnit ? " · " + k.afsnit + " afsnit" + (k.timer_i_alt ? " · ca. " + String(k.timer_i_alt).replace(".", ",") + " t. i alt" : "") : ""; }
function buChatUdkast(u) { return `<div style="margin-top:6px;padding:8px 10px;border:1px dashed var(--line);border-radius:8px"><b>Udkast til fejlmelding</b> <span class="small">· sendes ikke herfra</span>
  <div class="small">${esc(u.titel)} ${esc(u.aar || "")} · ${esc(u.problem_tekst)}${u.tekst ? " · " + esc(u.tekst) : ""}</div></div>`; }
function buChatKort(k) { const TT = {plex: "Se nu", delvist: "Delvist på Plex", mine: "Allerede ønsket", paavej: "På vej", auto: "Kommer selv", ikke_udkommet: "Ikke udkommet", kan: "Kan ønskes", ikke: "Fås ikke"};
  return `<div class="small" style="margin-top:4px;padding:5px 8px;border:1px solid var(--line);border-radius:8px"><b>${esc(k.titel)}</b> ${esc(k.aar || "")} · ${k.type === "tv" ? "serie" : "film"}${k.minutter ? " · " + k.minutter + " min." : ""}${buSerie(k)} · <b>${esc(TT[k.tilstand] || k.tilstand)}</b>${k.pris_point != null ? " · " + k.pris_point + " point" : ""}${k.dansk_tale ? " · dansk tale" : ""}</div>`; }
// 3.45.0: lydspor (dansk tale) og blindtesten Haiku mod Sonnet
async function buLyd(start) {
  const el = document.getElementById("bulyd"); if (!el) return;
  let j; try { j = await api("/api/buddy/chat/lyd", start ? {method: "POST"} : undefined); } catch (e) { toast(e.message, true); return; }
  el.innerHTML = `Dansk tale: lydsporene er hentet for <b>${j.kendt}</b> af ${j.familietitler} familiefilm og animationstitler · ${j.dansk} har dansk lydspor · seriers længde kendes for <b>${j.serier_timer}</b> af ${j.serier} serier (antal afsnit for ${j.serier_afsnit})${j.koerer ? ` · <b>henter … ${j.hentet}</b>${j.fejl ? " (" + j.fejl + " fejl)" : ""}` : ` · <a href="#" onclick="buLyd(1);return false">Hent nu</a>`}`;
  if (j.koerer) setTimeout(() => buLyd(), 4000);
}
let BU_CT = null;
async function buBlind(pid, start, facit) {
  const el = document.getElementById("butest"); if (!el) return;
  if (start === "egne") { const t = (document.getElementById("buegne").value || "").trim(), n = t.split("\n").filter(x => x.trim() && !x.trim().startsWith("#")).length;
    if (!n) { toast("Indsæt mindst ét spørgsmål", true); return; }
    if (!confirm("Kør " + Math.min(n, 120) + " egne spørgsmål mod Haiku? Det tager ca. " + Math.ceil(Math.min(n, 120) * 3 / 60) + " min. og koster rigtige AI-penge.")) return;
    try { await api("/api/buddy/chat/test", {method: "POST", body: JSON.stringify({pid: pid, egne: t})}); } catch (e) { toast(e.message, true); return; } }
  else if (start) { const kun = typeof start === "string" ? start : "";
    if (!confirm(kun ? "Kontrolrunden stiller de 20 spørgsmål til Haiku alene. Det tager et par minutter og koster ca. 10 øre. Start?" : "Blindtesten stiller 20 spørgsmål til begge modeller (40 svar). Det tager nogle minutter og koster rigtige AI-penge – ca. 2-3 kr. Start?")) return;
    try { await api("/api/buddy/chat/test", {method: "POST", body: JSON.stringify({pid: pid, model: kun})}); } catch (e) { toast(e.message, true); return; } }
  let j; try { j = await api("/api/buddy/chat/test" + (facit ? "?facit=1" : "")); } catch (e) { toast(e.message, true); return; }
  BU_CT = j; BU_CT.pid = pid;
  const F = [["krav", "brød et krav"], ["opdigtet", "opdigtede noget"], ["langt", "for langt"]];
  const side = (p, b) => { const s = p[b], d = p.dom || {};
    return `<div style="flex:1;min-width:260px;padding:8px 10px;border:1px solid var(--line);border-radius:8px"><b>${b}</b>${s.model ? ` <span class="small">· ${esc(s.model)} · ${((s.ms || 0) / 1000).toFixed(1)} sek. · ${(s.kr || 0).toFixed(3)} kr.</span>` : ""}${s.fejl ? ' <span class="small" style="color:var(--bad)">· teknisk fejl</span>' : ""}
      ${(s.ture || []).length > 1 ? s.ture.slice(0, -1).map(t => `<div class="small" style="opacity:.8;margin-top:4px">↳ <b>${esc(t.q)}</b><br>${esc(t.tekst)}${(t.kort || []).length ? " · kort: " + t.kort.map(k => esc(k.titel)).join(", ") : ""}</div>`).join("") + `<div class="small" style="margin-top:4px">↳ <b>${esc(s.ture[s.ture.length - 1].q)}</b></div>` : ""}
      <div style="margin-top:4px;white-space:pre-line">${esc(s.tekst) || "<i>(intet svar)</i>"}</div>${buLinks(s.links)}${buHandl(s.handlinger)}${(s.kort || []).map(buChatKort).join("")}${s.udkast ? buChatUdkast(s.udkast) : ""}
      ${s.opslag ? `<div class="small" style="opacity:.75;margin-top:4px">${s.opslag.map(o => esc(o.navn) + " " + esc(JSON.stringify(o.krav))).join("<br>")}</div>` : ""}
      <div class="small" style="margin-top:6px">${F.map(([k, n]) => `<label style="margin-right:8px"><input type="checkbox" ${(d[b] || []).includes(k) ? "checked" : ""} onchange="buBlindDom(${p.nr})" id="bt${p.nr}${b}${k}"> ${n}</label>`).join("")}</div></div>`; };
  const job = j.job || {};
  el.innerHTML = `<div class="small" style="margin-top:6px">${job.koerer ? `Testen kører: <b>${job.naaet} af ${job.i_alt}</b> svar …` : j.runde ? `Runde ${esc(j.runde)} · bedømt <b>${j.doemt} af ${j.par.length}</b>` : "Ingen runde endnu."}${job.fejl ? ` · <span style="color:var(--bad)">stoppet: ${esc(job.fejl)}</span>` : ""}
      ${!job.koerer && j.par.length ? ` · <a href="#" onclick="buBlind(${pid},0,1);return false">Vis facit</a> · <a href="#" onclick="buBlindKopi();return false">Kopiér til Claude</a>` : ""}</div>
    ${j.facit ? `<div class="card" style="margin-top:6px;padding:10px"><b>Facit</b><div class="small">${j.facit.modeller.map(m => `<b>${esc(m.navn)}</b>: ${j.en_model ? "i orden" : "bedst i"} ${m.bedst} · brød krav ${m.krav} · opdigtede ${m.opdigtet} · for langt ${m.langt} · tekniske fejl ${m.fejl} · ${m.sek_pr_svar} sek. og ${m.kr_pr_svar.toFixed(3)} kr. pr. svar`).join("<br>")}<br>Lige gode: ${j.facit.lige}</div></div>` : ""}
    ${j.par.map(p => `<div style="margin-top:10px;padding-top:8px;border-top:1px solid var(--line)"><b>${p.nr}.</b> ${esc(p.spoergsmaal)}
      <div class="row" style="gap:8px;flex-wrap:wrap;align-items:stretch;margin-top:6px">${side(p, "A")}${j.en_model ? "" : side(p, "B")}</div>
      <div class="small" style="margin-top:6px">${j.en_model ? "Svaret er:" : "Bedst:"} ${(j.en_model ? ["ok", "nej"] : ["A", "B", "lige"]).map(v => `<label style="margin-right:10px"><input type="radio" name="btb${p.nr}" value="${v}" ${(p.dom || {}).bedst === v ? "checked" : ""} onchange="buBlindDom(${p.nr})"> ${({lige: "lige gode", ok: "i orden", nej: "ikke godt nok"})[v] || v}</label>`).join("")}</div></div>`).join("")}`;
  if (job.koerer) setTimeout(() => buBlind(pid), 5000);
}
async function buBlindDom(nr) {
  const b = document.querySelector(`input[name="btb${nr}"]:checked`), F = ["krav", "opdigtet", "langt"];
  const kryds = s => F.filter(k => { const e = document.getElementById(`bt${nr}${s}${k}`); return e && e.checked; });
  const dom = {bedst: b ? b.value : "", A: kryds("A"), B: kryds("B")};
  try { await api("/api/buddy/chat/test/dom", {method: "POST", body: JSON.stringify({runde: BU_CT.runde, nr: nr, dom: dom})}); } catch (e) { toast(e.message, true); }
}
async function buBlindKopi() {
  let j; try { j = await api("/api/buddy/chat/test?facit=1&runde=" + encodeURIComponent(BU_CT.runde)); } catch (e) { toast(e.message, true); return; }
  const L = ["Buddy – blindtest " + j.runde + " (bedømt " + j.doemt + " af " + j.par.length + ")"];
  for (const m of j.facit.modeller) L.push(`${m.navn}: bedst ${m.bedst} · krav ${m.krav} · opdigtet ${m.opdigtet} · langt ${m.langt} · tekniske fejl ${m.fejl} · ${m.sek_pr_svar} sek. · ${m.kr_pr_svar} kr. pr. svar`);
  L.push("Lige gode: " + j.facit.lige);
  for (const p of j.par) { L.push("", p.nr + ". " + p.spoergsmaal + (p.dom ? `  [bedst: ${p.dom.bedst || "-"} · A: ${(p.dom.A || []).join(",") || "-"} · B: ${(p.dom.B || []).join(",") || "-"}]` : "  [ikke bedømt]"));
    for (const b of j.en_model ? ["A"] : ["A", "B"]) { const s = p[b];
      for (const t of (s.ture || []).slice(0, -1)) { L.push(`  led: ${t.q}`, `    svar: ${t.tekst}`); for (const k of t.kort || []) L.push(`    kort: ${k.titel} (${k.aar || "?"})`); for (const o of t.opslag || []) L.push(`    opslag: ${o.navn} ${JSON.stringify(o.krav)}${o.fundet == null ? "" : " → " + o.fundet}`); }
      if ((s.ture || []).length > 1) L.push(`  sidste led: ${s.ture[s.ture.length - 1].q}`);
      L.push(`  ${b} (${s.model}, ${((s.ms || 0) / 1000).toFixed(1)} sek., ${(s.kr || 0).toFixed(3)} kr.)${s.teknisk_fejl ? " FEJL " + s.teknisk_fejl : ""}: ${s.tekst}`);
      for (const k of s.kort || []) L.push(`    kort: ${k.titel} (${k.aar || "?"}, ${k.type === "tv" ? "serie" : "film"}${k.minutter ? ", " + k.minutter + " min." : ""}${buSerie(k)}) ${k.tilstand}${k.pris_point != null ? " " + k.pris_point + " point" : ""}${k.dansk_tale ? " dansk tale" : ""}`);
      if (s.udkast) L.push(`    udkast: ${s.udkast.titel} · ${s.udkast.problem_tekst} · ${s.udkast.tekst}`);
      for (const x of s.links || []) L.push(`    link: ${x.overskrift} (${x.sted})`);
      if ((s.handlinger || []).length) L.push("    knapper: " + s.handlinger.map(x => x.tekst).join(" · "));
      for (const o of s.opslag || []) L.push(`    opslag: ${o.navn} ${JSON.stringify(o.krav)}${o.fundet == null ? "" : " → " + o.fundet}${o.note ? " (" + o.note + ")" : ""}`); } }
  navigator.clipboard.writeText(L.join("\n")).then(() => toast("Kopieret"));
}
function buChatNy() { BU_CH = {id: null, ture: []}; const el = document.getElementById("buch"); if (el) el.innerHTML = ""; const k = document.getElementById("buchk"); if (k) k.style.display = "none"; }
function buChatTegn() {
  const el = document.getElementById("buch"); if (!el) return;
  const TT = {plex: "Se nu", delvist: "Delvist på Plex", mine: "Allerede ønsket", paavej: "På vej", auto: "Kommer selv", ikke_udkommet: "Ikke udkommet", kan: "Kan ønskes", ikke: "Fås ikke"};
  el.innerHTML = BU_CH.ture.map(t => `<div style="margin-top:10px;padding-top:8px;border-top:1px solid var(--line)">
    <div class="small" style="opacity:.75">Kunden:</div><div>${esc(t.q)}</div>
    ${t.r ? `<div class="small" style="opacity:.75;margin-top:6px">Buddy:</div><div style="white-space:pre-line">${esc(t.r.tekst) || "<i>(intet svar)</i>"}</div>${buLinks(t.r.links)}${buHandl(t.r.handlinger)}
      ${(t.r.kort || []).map(k => `<div style="margin-top:6px;padding:8px 10px;border:1px solid var(--line);border-radius:8px"><b>${esc(k.titel)}</b> <span class="small">${esc(k.aar || "")} · ${k.type === "tv" ? "serie" : "film"}${k.minutter ? " · " + k.minutter + " min." : ""}${buSerie(k)}${k.bedoemmelse ? " · ★ " + k.bedoemmelse : ""} · <b>${esc(TT[k.tilstand] || k.tilstand)}</b>${k.pris_point != null ? " · " + k.pris_point + " point" : ""}${k.klar_om_min ? " · klar om ca. " + k.klar_om_min + " min." : ""}${k.dansk_tale ? " · dansk tale" : ""}</span>
        ${k.linje ? `<div class="small">${esc(k.linje)}</div>` : ""}${(k.maerker || []).length ? `<div class="small" style="opacity:.75">${k.maerker.map(esc).join(" · ")}</div>` : ""}</div>`).join("")}
      ${t.r.udkast ? buChatUdkast(t.r.udkast) : ""}
      <div class="small" style="margin-top:6px;opacity:.8">${(t.r.opslag || []).map(o => `<b>${esc(o.navn)}</b> ${esc(JSON.stringify(o.krav))} ${o.fundet == null ? "" : " → " + o.fundet + " fundet"}${o.note ? " (" + esc(o.note) + ")" : ""}`).join("<br>") || "Ingen opslag"}
        <br>${esc(t.r.model || "")} · ${((t.r.ms || 0) / 1000).toFixed(1)} sek. · ${(t.r.kr || 0).toFixed(3)} kr.${t.r.tokens ? " · " + t.r.tokens[0] + " ind / " + t.r.tokens[1] + " ud" : ""} · ${t.r.brugt_i_dag} af ${t.r.loft} beskeder i dag
        ${t.r.fejl ? `<br><span style="color:var(--bad)">${esc(t.r.fejl)}</span>` : ""}${t.r.slukket ? `<br><span style="color:var(--warn)">${esc(t.r.slukket)}</span>` : ""}</div>` : `<div class="small" style="margin-top:6px">Buddy tænker …</div>`}</div>`).join("");
}
async function buChat(pid) {
  const i = document.getElementById("buchq"), q = (i.value || "").trim(); if (!q) return;
  const tur = {q: q, r: null}; BU_CH.ture.push(tur); i.value = ""; buChatTegn();
  try { tur.r = await api("/api/buddy/chat", {method: "POST", body: JSON.stringify({pid: pid, tekst: q, chat: BU_CH.id, model: document.getElementById("buchm").value, hele: document.getElementById("buchh").checked ? 1 : 0})}); }
  catch (e) { tur.r = {tekst: "", kort: [], opslag: [], fejl: "Kunne ikke hentes"}; }
  if (tur.r.chat) BU_CH.id = tur.r.chat;
  document.getElementById("buchk").style.display = ""; buChatTegn();
}
function buChatKopi() {
  const L = ["Prøv Buddy – samtale fra Fangarr"];
  for (const t of BU_CH.ture) { if (!t.r) continue;
    L.push("", "Kunden: " + t.q, "Buddy: " + t.r.tekst);
    for (const k of t.r.kort || []) L.push(`  kort: ${k.titel} (${k.aar || "?"}, ${k.type === "tv" ? "serie" : "film"}${k.minutter ? ", " + k.minutter + " min." : ""}) ${k.tilstand}${k.pris_point != null ? " " + k.pris_point + " point" : ""}`);
    for (const x of t.r.links || []) L.push(`  link: ${x.overskrift} (${x.sted})`);
    if ((t.r.handlinger || []).length) L.push("  knapper: " + t.r.handlinger.map(x => x.tekst).join(" · "));
    for (const o of t.r.opslag || []) L.push(`  opslag: ${o.navn} ${JSON.stringify(o.krav)} ${o.fundet == null ? "" : " → " + o.fundet}${o.note ? " (" + o.note + ")" : ""}`);
    L.push(`  ${t.r.model} · ${((t.r.ms || 0) / 1000).toFixed(1)} sek. · ${(t.r.kr || 0).toFixed(3)} kr.${t.r.fejl ? " · FEJL " + t.r.fejl : ""}`); }
  navigator.clipboard.writeText(L.join("\n")).then(() => toast("Kopieret"));
}
async function buBud(pid, hent) {
  const el = document.getElementById("bubud"); if (!el) return;
  el.innerHTML = `<div class="small" style="margin-top:6px">Finder buddene …</div>`;
  let j; try { j = await api("/api/buddy/bud?pid=" + pid + (hent ? "&hent=1" : "")); } catch (e) { j = {fejl: "Kunne ikke hentes"}; }
  BU_BUD = j;
  if (j.fejl) { el.innerHTML = `<div class="warn" style="margin-top:6px">${esc(j.fejl)}</div>`; return; }
  const kort = b => b ? `<b>${esc(b.title)}</b> <span style="opacity:.7">${esc(String(b.year || ""))} · ${b.kind === "tv" ? "serie" : "film"}${b.point != null ? " · " + b.point : ""}${b.bedoemmelse ? " · ★ " + b.bedoemmelse : ""}${b.dansk ? " · danske tekster" : ""}${b.pris ? " · " + b.pris + " point" : ""}</span><br><span class="small">${esc(b.linje || "")}</span>` : `<span style="opacity:.6">intet bud</span>`;
  const d0 = j.dage[0] || {kandidater: {}, profil: {}};
  const K = d0.kandidater || {};
  // 3.38.0: set-registeret – hvad profilen og kontoen har set. Bruges kun til at springe over, aldrig i smagen
  const st = j.set, sk = st ? st.konto : null;
  const setHtml = !st ? "" : `<div class="small" style="margin-top:8px"><b>Set-registeret:</b> Set af mig <b>${st.tal.mig}</b> · Ikke set <b>${st.tal.ikke}</b> · Set på kontoen <b>${st.tal.konto}</b>
    <span style="opacity:.75">(${Object.entries(st.kilder).map(([k, n]) => `${esc(k)} ${n}`).join(" · ") || "ingen"})</span><br>
    Kontoens historik: ${sk.at ? `${sk.afspilninger} afspilninger · ${sk.titler} titler · tilbage til ${esc((sk.fra || "").slice(0, 10))} · hentet ${esc(sk.at.replace("T", " "))}` : "ikke hentet endnu"}${sk.fejl ? ` <span style="color:var(--warn)">· Tautulli svarede ikke sidst (${esc(sk.fejl)})</span>` : ""}
    · ${st.profiler} profil${st.profiler === 1 ? "" : "er"} på kontoen · tæller ved film ${st.regler.film_pct} % eller ${st.regler.film_min} min., serie ${st.regler.serie_afsnit} afsnit.
    <button class="btn sm ghost" style="margin-left:6px" onclick="buBud(${pid}, 1)">Hent historikken igen</button></div>`;
  // 3.39.0: buddene står nu i guiden – her ses, hvor ofte profilen har trykket "Har set den" pr. rolle
  const gm = j.gemt, gemtHtml = !gm ? "" : `<div class="small" style="margin-top:8px"><b>"Har set den" de seneste ${gm.dage} dage:</b> ${j.roller.map(r => `${esc(r.navn)} ${gm.roller[r.key].set} af ${gm.roller[r.key].vist} viste`).join(" · ")}
    ${j.gennemgang ? `· <b>Gennemgangen:</b> ${j.gennemgang.sete} set · ${j.gennemgang.ikke} ikke set · ${j.gennemgang.tilbage} tilbage` : ""}
    <span style="opacity:.75">· et nyt bud glider ind højst ${j.regler.skift} gange pr. rolle pr. dag · Jokeren: plads ${j.regler.joker_fra}–${j.regler.joker_kendte}, film mindst ★${j.regler.joker_bedoemt}, serier mindst ★${j.regler.joker_bedoemt_serie}</span></div>`;
  el.innerHTML = setHtml + gemtHtml + `<div class="small" style="margin-top:8px">${d0.tilstand === "favoritter" ? "Profilen har for få svar – Se nu og Jokeren er generelle favoritter." : `Profilens hovedgenrer: ${esc((d0.profil.hovedgenrer || []).join(", ") || "–")} · træk, profilen kan lide: ${esc((d0.profil.kan_lide || []).join(", ") || "–")}`}</div>
    <div style="overflow-x:auto"><table style="margin-top:6px"><thead><tr><th>Dag</th>${j.roller.map(r => `<th>${esc(r.navn)}</th>`).join("")}</tr></thead><tbody>
    ${j.dage.map(d => `<tr><td style="white-space:nowrap">${esc(d.dag)}</td>${j.roller.map(r => `<td>${kort(d.bud[r.key])}</td>`).join("")}</tr>`).join("")}</tbody></table></div>
    <div class="small" style="margin-top:8px"><b>Valgt blandt (i dag):</b><br>
      Se nu: ${(K.se || []).map(x => `${esc(x.title)} ${x.point} (${esc(x.via)})`).join(" · ") || "–"}<br>
      Kan ønskes: ${(K.oensk || []).map(x => `${esc(x.title)} (${esc(x.ankre.join(", "))})${x.dansk ? " dk" : ""}`).join(" · ") || "–"}<br>
      Jokeren: ${(K.joker || []).map(x => `${esc(x.title)} ★${x.bedoemmelse} · lighed ${x.point} · ${esc(x.genrer.join("/"))} · bro: ${esc(x.bro.join(", "))}`).join(" · ") || "–"}</div>`;
  const k = document.getElementById("bubudk"); if (k) k.style.display = "";
}
function buBudKopi() {
  const j = BU_BUD; if (!j || j.fejl) return;
  const L = ["Buddy – dine tre bud (uden AI) – buddene her er regnet forfra og kan afvige fra dem, guiden har gemt for i dag"], d0 = j.dage[0] || {kandidater: {}, profil: {}}, K = d0.kandidater || {};
  if (j.set) L.push(`Set-registeret: Set af mig ${j.set.tal.mig} · Ikke set ${j.set.tal.ikke} · Set på kontoen ${j.set.tal.konto} (${Object.entries(j.set.kilder).map(([k, n]) => `${k} ${n}`).join(" · ")}) · historik: ${j.set.konto.afspilninger} afspilninger, ${j.set.konto.titler} titler, tilbage til ${(j.set.konto.fra || "").slice(0, 10)}, ${j.set.profiler} profiler${j.set.konto.fejl ? " · FEJL " + j.set.konto.fejl : ""}`);
  if (j.gemt) L.push(`"Har set den" de seneste ${j.gemt.dage} dage: ${j.roller.map(r => `${r.navn} ${j.gemt.roller[r.key].set} af ${j.gemt.roller[r.key].vist}`).join(" · ")} · Jokeren plads ${j.regler.joker_fra}–${j.regler.joker_kendte}, film ★${j.regler.joker_bedoemt}+, serier ★${j.regler.joker_bedoemt_serie}+`);
  L.push(`Tilstand: ${d0.tilstand} · hovedgenrer: ${(d0.profil.hovedgenrer || []).join(", ")} · kan lide: ${(d0.profil.kan_lide || []).join(", ")}`);
  for (const d of j.dage) {
    L.push("", "== " + d.dag + " ==");
    for (const r of j.roller) { const b = d.bud[r.key]; L.push(`${r.navn}: ${b ? `${b.title} (${b.year || "?"}, ${b.kind === "tv" ? "serie" : "film"})${b.point != null ? " lighed " + b.point : ""}${b.bedoemmelse ? " ★" + b.bedoemmelse : ""}${b.dansk ? " danske tekster" : ""}${b.pris ? " " + b.pris + " point" : ""} · ${b.linje || ""}` : "intet bud"}`); }
  }
  L.push("", "== Valgt blandt (i dag) ==", "Se nu: " + (K.se || []).map(x => `${x.title} ${x.point} (${x.via})`).join(" · "),
    "Kan ønskes: " + (K.oensk || []).map(x => `${x.title} (${x.ankre.join(", ")})${x.dansk ? " dk" : ""}`).join(" · "),
    "Jokeren: " + (K.joker || []).map(x => `${x.title} ★${x.bedoemmelse} lighed ${x.point} ${x.genrer.join("/")} bro: ${x.bro.join(", ")}`).join(" · "));
  navigator.clipboard.writeText(L.join("\n")).then(() => toast("Kopieret"));
}
// 3.35.0: hvorfor profilen får – eller ikke får – hylden "Nyt, som passer til dig"
function buSmagNyt(n) {
  if (n.fejl) return `<div class="card" style="margin-top:8px"><b>Nyt, som passer til dig</b><div class="small" style="color:var(--warn)">Kunne ikke regnes (${esc(n.fejl)}).</div></div>`;
  const hvorfor = !n.hentet || !n.plex ? "Plex gav ingen nye titler (svarede måske ikke)." : !n.har_smag ? "Profilen har ingen \"Rammer din smag\" endnu." : n.vises ? "" : `Kun ${n.passer} passer – kravet er ${n.krav}.`;
  return `<div class="card" style="margin-top:8px"><b>Nyt, som passer til dig</b> <span class="small" style="color:var(${n.vises ? "--ok" : "--warn"})">· ${n.vises ? "vises på forsiden" : "vises ikke"}</span>
    <div class="small" style="margin-top:4px">Nyt i Plex de seneste ${n.dage} dage: <b>${n.plex}</b> titler · ${n.i_katalog} kender Buddy · ${n.maerket} har mærker · ${n.kan} kan foreslås profilen ·
      <b>${n.passer}</b> ligner mindst ${n.graense}${n.i_smag ? ` (+ ${n.i_smag}, der allerede står i "Rammer din smag")` : ""}. ${esc(hvorfor)}
      ${n.top.length ? "<br><b>De bedste nye:</b> " + n.top.map(t => `${esc(t.title)} ${t.point} (${esc(t.via)})${t.i_smag ? " *" : ""}`).join(" · ") : ""}</div></div>`;
}
function buSmagNytTekst(n) {
  if (!n || n.fejl) return [];
  return ["", "== Nyt, som passer til dig ==", `Vises: ${n.vises ? "ja" : "nej"} · ${n.dage} dage · Plex ${n.plex} · kender ${n.i_katalog} · mærket ${n.maerket} · kan foreslås ${n.kan} · passer (mindst ${n.graense}) ${n.passer} · i Rammer din smag ${n.i_smag} · krav ${n.krav}`,
    ...n.top.map(t => `${t.title} (${t.year || "?"}) ${t.point} · ligner ${t.via}${t.i_smag ? " · står i Rammer din smag" : ""}`)];
}
function buSmagKopi() { navigator.clipboard.writeText(buSmagTekst()).then(() => toast("Kopieret"), () => toast("Kunne ikke kopiere", true)); }
function buSmag() {
  const s = BU_SMAG;
  if (!s) return '<div class="card empty">Henter …</div>';
  if (s.fejl) return `<div class="warn">${esc(s.fejl)}</div>`;
  const r = s.regler, vaelger = `<select onchange="buSmagSkift(this.value)"><option value="">Vælg en profil …</option>
    <optgroup label="Rigtige profiler">${s.profiler.map(p => `<option value="p:${p.pid}" ${BU_SMAG_VALG === "p:" + p.pid ? "selected" : ""}>${esc(p.navn)}</option>`).join("")}</optgroup>
    <optgroup label="Faste testprofiler (opdigtede)">${s.testprofiler.map(p => `<option value="t:${p.key}" ${BU_SMAG_VALG === "t:" + p.key ? "selected" : ""}>${esc(p.navn)} – ${esc(p.tekst)}</option>`).join("")}</optgroup></select>`;
  let ud = `<div class="card"><b>Hvordan skal en profils svar blive til forslag?</b><div class="small" style="margin-top:4px">Motoren er låst og sammenligner to titler ad gangen. Her ses fire måder at lægge alle profilens svar sammen på.
      Kig på din egen profil og på testprofilerne, og vælg den måde, der rammer bedst. Kunderne ser intet af det her endnu.</div>
    <div class="row" style="gap:8px;flex-wrap:wrap;align-items:center;margin-top:10px">${vaelger}${s.hvem && !s.grund ? ' <button class="b" onclick="buSmagKopi()">Kopiér til Claude</button>' : ""}</div>
    <div class="small" style="margin-top:8px">Regler: "Ikke for mig" trækker op til ${r.straf_max} point fra titler, der ligner den på mindst ${r.straf_fra} · "De bedste match" giver +${r.bonus} pr. ekstra titel, forslaget ligner på mindst ${r.bonus_fra} (højst +${r.bonus_max}) · film/serier-valget giver +${r.form_bonus}
      · "Lidt af det hele": højst ${r.loft_elsker} forslag pr. Elsker og ${r.loft_kan_lide} pr. Kan lide, og et forslag skal ligne titlen mindst ${r.bund} og højst ligge ${r.bund_under} under titlens bedste match – der fyldes ikke op.</div></div>`;
  if (!s.hvem) return ud;
  const h = s.hvem, a = s.ankre;
  ud += `<div class="card" style="margin-top:8px"><b>${esc(h.navn)}</b>${h.tekst ? ` <span class="small">– ${esc(h.tekst)}</span>` : ""}
    <div class="small" style="margin-top:4px"><b>Elsker:</b> ${a.elsker.map(esc).join(", ") || "–"}<br><b>Kan lide:</b> ${a.kan_lide.map(esc).join(", ") || "–"}${a.set.length ? "<br><b>Set uden bedømmelse:</b> " + a.set.map(esc).join(", ") : ""}
      <br><b>Ikke for mig:</b> ${a.ikke_for_mig.map(esc).join(", ") || "–"}<br><b>Foretrækker:</b> ${esc(h.form)} · <b>Vil aldrig se:</b> ${h.fravalg.map(esc).join(", ") || "–"}${h.laert ? " · <b>Lært:</b> " + esc(h.laert) : ""}
      ${a.uden_maerker ? `<br><span style="color:var(--warn)">${a.uden_maerker} af svarene er på titler, motoren ikke kender (uden mærker) – de tæller ikke med.</span>` : ""}</div></div>`;
  if (s.grund) return ud + `<div class="warn" style="margin-top:8px">${esc(s.grund)}</div>`;
  const SV = {elsker: "elsker", kan_lide: "kan lide", mig: "set", sammen: "set"};
  if ((a.tal || []).length) ud += `<div class="card" style="margin-top:8px"><b>Lidt af det hele: det gav hver titel</b>
    <div class="small" style="margin-top:4px">${a.tal.map(t => `${esc(t.titel)} <span style="opacity:.7">(${SV[t.svar] || esc(t.svar)})</span>: <b${t.gav ? "" : ' style="color:var(--warn)"'}>${t.gav} forslag</b> · bedste match ${t.bedste} · ${t.gode} gode nok`).join("<br>")}</div></div>`;
  if (s.nyt) ud += buSmagNyt(s.nyt);
  if (s.hvem && s.hvem.pid) ud += `<div class="card" style="margin-top:8px"><b>Dine tre bud</b> <span class="small">· trin 1, uden AI – vises ikke i guiden endnu</span>
    <div class="small" style="margin-top:4px">Se nu, Kan ønskes og Jokeren for i dag og de næste seks dage, som Buddy ville vælge dem. Første gang kan det tage lidt, fordi lignende titler slås op.</div>
    <div class="row" style="margin-top:6px;gap:6px"><button class="btn sm" onclick="buBud(${s.hvem.pid})">Vis buddene</button><button class="btn sm ghost" id="bubudk" style="display:none" onclick="buBudKopi()">Kopiér til Claude</button></div>
    <div id="bubud"></div></div>`;
  if (s.hvem && s.hvem.pid) ud += `<div class="card" style="margin-top:8px"><b>Prøv Buddy</b> <span class="small">· assistenten i søgefeltet, etape 1 – findes ikke i guiden endnu</span>
    <div class="small" style="margin-top:4px">Skriv et spørgsmål, som en kunde ville skrive det. Buddy svarer ud fra opslag i Fangarr (biblioteket, en bestemt titel, kontoen). Under svaret står, hvilke opslag der blev brugt, tiden og prisen.</div>
    <div class="row" style="margin-top:8px;gap:6px;flex-wrap:wrap;align-items:center">
      <input id="buchq" maxlength="500" placeholder="Fx: noget sjovt på under to timer" style="flex:1;min-width:220px" onkeydown="if(event.key==='Enter')buChat(${s.hvem.pid})">
      <select id="buchm"><option value="claude-haiku-5-5">Haiku</option><option value="claude-sonnet-5-5">Sonnet</option></select>
      <label class="small"><input type="checkbox" id="buchh"> hele husstanden</label>
      <button class="btn sm" onclick="buChat(${s.hvem.pid})">Spørg</button><button class="btn sm ghost" onclick="buChatNy()">Ny samtale</button>
      <button class="btn sm ghost" id="buchk" style="display:none" onclick="buChatKopi()">Kopiér til Claude</button></div>
    <div id="buch"></div>
    <div class="small" id="bulyd" style="margin-top:10px;padding-top:8px;border-top:1px solid var(--line)"><a href="#" onclick="buLyd();return false">Vis status for dansk tale</a></div>
    <div style="margin-top:10px;padding-top:8px;border-top:1px solid var(--line)"><b>Blindtest: Haiku mod Sonnet</b>
      <div class="small" style="margin-top:4px">De 20 spørgsmål stilles til begge modeller som den valgte profil. Svarene vises som A og B uden modelnavn. Sæt flueben ved fejl, vælg det bedste, og tryk Vis facit til sidst.</div>
      <div class="row" style="margin-top:6px;gap:6px"><button class="btn sm" onclick="buBlind(${s.hvem.pid},1)">Start ny runde</button><button class="btn sm" onclick="buBlind(${s.hvem.pid},'claude-haiku-5-5')">Kontrolrunde – kun Haiku</button><button class="btn sm ghost" onclick="buBlind(${s.hvem.pid})">Vis seneste runde</button></div>
      <details style="margin-top:8px"><summary class="small" style="cursor:pointer"><b>Stresstest med egne spørgsmål</b> · kun Haiku</summary>
        <div class="small" style="margin-top:4px">Ét spørgsmål pr. linje, højst 120. Skriv <b>&gt;&gt;</b> mellem led, der skal køres som én samtale (fx <i>en krimi &gt;&gt; vis flere</i>). Tæller ikke i døgnloftet, men koster rigtige AI-penge (ca. ½–1 øre pr. spørgsmål).</div>
        <textarea id="buegne" rows="7" style="width:100%;margin-top:6px" placeholder="Indsæt spørgsmålene her"></textarea>
        <button class="btn sm" style="margin-top:6px" onclick="buBlind(${s.hvem.pid},'egne')">Kør egne spørgsmål</button></details>
      <div id="butest"></div></div></div>`;
  ud += `<div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(300px,1fr));gap:8px;margin-top:8px">${s.metoder_liste.map(m => `<div class="card" style="padding:12px">
      <b>${esc(m.navn)}</b> <span class="small">(${(s.metoder[m.key] || []).length})</span>${s.valgt_metode === m.key ? ' <span class="small" style="color:var(--ok)">· valgt</span>' : ""}<div class="small" style="margin:2px 0 8px">${esc(m.tekst)}</div>
      ${(s.metoder[m.key] || []).map((x, i) => `<div style="padding:5px 0;border-top:1px solid var(--line)"><b>${i + 1}. ${esc(x.title)}</b> <span class="small">${x.year || ""}${x.kind === "tv" ? " · serie" : ""} · ${x.score}${x.kun_her ? ' · <span style="color:var(--warn)">kun her</span>' : ""}</span>
        <div class="small">ligner ${x.fra.map(f => esc(f.titel) + " " + f.lighed).join(" · ")}${x.straf ? ` · <span style="color:var(--bad)">−${x.straf} (ligner ${esc(x.nej)})</span>` : ""}</div></div>`).join("")}
      <button class="b ${s.valgt_metode === m.key ? "" : "pri"}" style="margin-top:10px" onclick="buSmagVaelg('${m.key}')">${s.valgt_metode === m.key ? "Valgt" : "Brug denne måde"}</button></div>`).join("")}</div>`;
  return ud;
}
function buAndel(a, b) { return b ? Math.round(100 * a / b) + " %" : "–"; }
function buMaaling() {
  const m = BU_MAAL;
  if (!m) return '<div class="card empty">Henter …</div>';
  if (m.fejl) return `<div class="warn">${esc(m.fejl)}</div>`;
  const r = m.regler;
  let ud = `<div class="card"><b>Bliver Buddys forslag brugt?</b><div class="small" style="margin-top:4px">Hvert forslag, der har været på skærmen i guiden, tælles her: blev det åbnet, lagt på watchlisten, afvist, startet og set?
      "Set" hentes fra Tautulli hver nat i ${r.foelg_dage} dage efter forslaget: en film fra ${r.faerdig_pct} %, en serie fra ${r.i_gang_afsnit} færdige afsnit ("kommet i gang").
      Kun konti med Buddy slået til tælles. Der gemmes Plex-id og titel, ingen navne, og intet sendes til AI. Rå linjer slettes efter ${r.raa_dage} dage.</div>
    <div class="row" style="gap:8px;align-items:center;margin-top:10px"><span class="small">Periode:</span>${[7, 30, 90].map(d => `<button class="b ${BU_MAAL_DAGE === d ? "pri" : ""}" onclick="BU_MAAL_DAGE=${d};buLoad()">${d} dage</button>`).join("")}
      <span class="small">${m.konti} ${m.konti === 1 ? "konto" : "konti"} har fået forslag i perioden</span></div></div>`;
  if (!m.steder.length) return ud + '<div class="card empty" style="margin-top:8px">Ingen forslag har været vist endnu. Tallene kommer, når "Mere som denne" er i guiden, og en konto med Buddy har set en række.</div>';
  ud += `<div class="card" style="padding:0;overflow-x:auto;margin-top:8px"><table><thead><tr><th>Sted</th><th>Rækker vist</th><th>Forslag vist</th><th>Åbnet</th><th class="hs">Åbn i Plex</th><th>På watchlisten</th><th class="hs">Afvist</th><th>Startet</th><th>Set</th><th class="hs">Forladt uden tryk</th></tr></thead><tbody>
    ${m.steder.map(s => `<tr><td><b>${esc(s.navn)}</b><div class="small">Plads 1–3: ${buAndel(s.top3.aabnet, s.top3.vist)} åbnet · plads 4+: ${buAndel(s.resten.aabnet, s.resten.vist)}</div></td><td>${s.lister}</td><td>${s.vist}</td>
      <td>${s.aabnet} <span class="small">${buAndel(s.aabnet, s.vist)}</span></td><td class="hs">${s.plex}</td><td>${s.liste} <span class="small">${buAndel(s.liste, s.vist)}</span></td><td class="hs">${s.afvist}</td>
      <td>${s.startet} <span class="small">${buAndel(s.startet, s.vist)}</span></td><td>${s.faerdig} <span class="small">${buAndel(s.faerdig, s.vist)}</span></td><td class="hs">${s.forladt}</td></tr>`).join("")}</tbody></table></div>`;
  if (m.overset.length) ud += `<h3 style="margin:16px 0 8px">Vist mindst tre gange uden at blive åbnet</h3><div class="card" style="padding:0"><table><tbody>
    ${m.overset.map(t => `<tr><td>${esc(t.title)} <span class="small">· ${t.kind === "movie" ? "film" : "serie"}</span></td><td>${t.vist} gange</td></tr>`).join("")}</tbody></table></div>`;
  if (m.gemt.length) ud += `<h3 style="margin:16px 0 8px">Ældre måneder (lagt sammen)</h3><div class="card" style="padding:0;overflow-x:auto"><table><thead><tr><th>Måned</th><th>Sted</th><th>Vist</th><th>Åbnet</th><th>På watchlisten</th><th>Startet</th><th>Set</th></tr></thead><tbody>
    ${m.gemt.map(g => `<tr><td>${esc(g.maaned)}</td><td>${esc(g.sted)}</td><td>${g.vist}</td><td>${g.aabnet}</td><td>${g.liste}</td><td>${g.startet}</td><td>${g.faerdig}</td></tr>`).join("")}</tbody></table></div>`;
  return ud;
}
