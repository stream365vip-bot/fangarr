// 2.5: Ny kunde (guide i fire trin), Stop kunde og Genåbn, prøveperiode og indstillinger for nye kunder.
let NK = null, NKS = null;
const nkdlg = $("nkdlg");
const NK_STEPS = ["Oplysninger", "Plex-kontoen", "Fangarr gør resten", "Velkomst"];
const NK_ICON = {ok: "✓", fejl: "✗", delvis: "!", sprunget: "–", venter: "·"};
async function nkState() { NKS = await api("/api/forloeb/state"); return NKS; }
const nkCopy = (id) => { const v = $(id).value; sCopyNow(v); toast("Kopieret"); };

async function nkStart(pre) {     // pre (2.7.0): udfyldt fra en henvisning under Kunder › Fra guiden
  try { await kNeed(); await nkState(); } catch (e) { toast(e.message, true); return; }
  NK = {step: 0, d: {freq: NKS.settings.freq, price: K.settings.plex_price, trial_days: 0, contact: "", ...(pre || {})}, flow: null};
  nkRender(); nkdlg.showModal();
}
async function nkResume(cid) {       // fra kundekortet: fortsæt med Plex-kontoen eller velkomsten
  try { await nkState(); NK = {step: 2, d: {}, flow: await api(`/api/forloeb/${cid}/konto`)}; } catch (e) { toast(e.message, true); return; }
  if (NK.flow.steps.every(s => s.state === "ok" || s.state === "sprunget")) NK.step = 3;
  nkRender(); nkdlg.showModal();
}
function nkHead() {
  return `<div class="nksteps">${NK_STEPS.map((t, i) => `<span class="${i === NK.step ? "on" : i < NK.step ? "done" : ""}">${i + 1}. ${t}</span>`).join("")}</div>`;
}
function nkRender() {
  $("nkTitle").textContent = NK.flow ? `Ny kunde: ${NK.flow.name}` : "Ny kunde"; $("nkErr").textContent = "";
  const f = [nkStep1, nkStep2, nkStep3, nkStep4][NK.step];
  f();
}
function nkVal(id) { const el = $(id); return el ? el.value.trim() : ""; }

// ---------- 1. oplysninger
function nkStep1() {
  const d = NK.d, sel = (id, opts, cur) => `<select id="${id}">${opts.map(([v, l]) => `<option value="${esc(v)}" ${String(v) === String(cur ?? "") ? "selected" : ""}>${esc(l)}</option>`).join("")}</select>`;
  $("nkBody").innerHTML = nkHead() + `<div class="grid">
      <div class="field"><label for="nk_name">Kundens fulde navn</label><input type="text" id="nk_name" value="${esc(d.name || "")}" placeholder="fx John S. Smith" autocomplete="off">
        <div class="small">Skriv det, som det skal stå på Plex-kontoen, fx John S. Smith.</div></div>
      <div class="field"><label for="nk_phone">Telefon</label><input type="text" id="nk_phone" value="${esc(d.phone || "")}" autocomplete="off"></div>
      <div class="field"><label for="nk_cmail">Kundens egen e-mail (valgfri)</label><input type="text" id="nk_cmail" value="${esc(d.customer_email || "")}" autocomplete="off" spellcheck="false">
        <div class="small">Kun til kontakt. Plex-kontoen får sin egen adresse på domænet i næste trin.</div></div>
      <div class="field"><label for="nk_contact">Kontakt via</label>${sel("nk_contact", [["", "– vælg –"], ["TG", "Telegram"], ["FB", "Messenger"], ["SMS", "SMS"]], d.contact)}</div>
      <div class="field"><label for="nk_tg">Telegram-brugernavn eller nummer</label><input type="text" id="nk_tg" value="${esc(d.tg || "")}" placeholder="@brugernavn" autocomplete="off" spellcheck="false"></div>
      <div class="field"><label for="nk_fb">Messenger-brugernavn</label><input type="text" id="nk_fb" value="${esc(d.fb || "")}" placeholder="fornavn.efternavn.12" autocomplete="off" spellcheck="false"></div>
      <div class="field"><label for="nk_method">Betalingsmetode</label>${sel("nk_method", [["", "– vælg –"], ["MobilePay", "MobilePay"], ["Revolut", "Revolut"], ["Andet", "Andet"]], d.method)}</div>
      <div class="field"><label for="nk_freq">Hvor tit betaler kunden?</label>${sel("nk_freq", K_FREQ.filter(x => x[0]), d.freq)}
        <div class="small">Første opkrævning laves i dag og dækker hele perioden. Betalingsdatoen bliver dagens dato.</div></div>
      <div class="field"><label for="nk_price">Plex pr. måned (kr.)</label><input type="text" inputmode="decimal" id="nk_price" value="${esc(d.price ?? "")}"></div>
      <div class="field"><label for="nk_iptv">IPTV pr. måned (kr., valgfrit)</label><input type="text" inputmode="decimal" id="nk_iptv" value="${esc(d.iptv || "")}" placeholder="tomt = ingen IPTV">
        <div class="small">IPTV-linjen (brugernavn, kode, udløb) tilføjer du på kundekortet bagefter.</div></div>
      ${NKS.referral_active ? `<div class="field"><label for="nk_ref">Henvist af (valgfrit)</label><select id="nk_ref"><option value="">– ingen –</option>${NKS.referrers.map(r => `<option value="${r.id}" ${String(r.id) === String(d.referred_by || "") ? "selected" : ""}>${esc(r.name)}</option>`).join("")}</select>
        <div class="small">Den nye kunde får én gratis måned på første opkrævning. Den, der har henvist, får én måneds rabat på sin næste opkrævning, når den nye kunde har betalt første gang. Gælder til ${kDay(NKS.settings.referral_until)}.</div></div>` : ""}
      <div class="field"><label for="nk_trial">Prøveperiode (dage)</label><input type="number" id="nk_trial" min="0" max="90" value="${esc(d.trial_days ?? 0)}">
        <div class="small">0 = ingen prøveperiode. Med prøveperiode opkræves kunden ikke, før du trykker Fortsæt. Du får besked i Stream365 Drift på dagen, den udløber.</div></div>
    </div>
    <div class="field" style="margin-top:12px"><label for="nk_notes">Noter</label><textarea id="nk_notes" style="min-height:50px">${esc(d.notes || "")}</textarea></div>`;
  $("nkFoot").innerHTML = `<button class="b" onclick="nkdlg.close();kNewSimple()" title="Kun et kundekort – uden Plex-konto">Kun kundekort</button><button class="b pri" onclick="nkTo2()">Næste</button>`;
}
async function nkTo2() {
  const d = NK.d;
  Object.assign(d, {name: nkVal("nk_name"), phone: nkVal("nk_phone"), customer_email: nkVal("nk_cmail"), contact: nkVal("nk_contact"), tg: nkVal("nk_tg"), fb: nkVal("nk_fb"), method: nkVal("nk_method"),
    freq: nkVal("nk_freq"), price: nkVal("nk_price"), iptv: nkVal("nk_iptv"), referred_by: $("nk_ref") ? nkVal("nk_ref") : "", trial_days: nkVal("nk_trial") || 0, notes: nkVal("nk_notes")});
  if (!d.name) { $("nkErr").textContent = "Skriv kundens navn"; return; }
  if (!d.method) { $("nkErr").textContent = "Vælg betalingsmetode"; return; }
  if (!d.username) {
    try { Object.assign(d, await api("/api/forloeb/forslag", {method: "POST", body: JSON.stringify({name: d.name})})); } catch (e) { $("nkErr").textContent = e.message; return; }
  }
  NK.step = 1; nkRender();
}

// ---------- 2. Plex-kontoen
function nkStep2() {
  const d = NK.d, cp = id => `<button class="b sm" type="button" onclick="nkCopy('${id}')">Kopiér</button>`;
  $("nkBody").innerHTML = nkHead() + `<div class="grid">
      <div class="field"><label for="nk_user">Brugernavn</label><div style="display:flex;gap:6px"><input type="text" id="nk_user" value="${esc(d.username)}" autocomplete="off" spellcheck="false" oninput="nkUserChanged()">${cp("nk_user")}</div>
        <div class="small" id="nk_userInfo">Ledigt i Fangarr.</div></div>
      <div class="field"><label for="nk_mail">E-mail</label><div style="display:flex;gap:6px"><input type="text" id="nk_mail" value="${esc(d.email)}" autocomplete="off" spellcheck="false">${cp("nk_mail")}</div>
        <div class="small">Mails til adressen kommer til din egen mail (Cloudflare Email Routing).</div></div>
      <div class="field"><label for="nk_pw">Kodeord</label><div style="display:flex;gap:6px"><input type="text" id="nk_pw" value="${esc(d.password)}" autocomplete="off" spellcheck="false">${cp("nk_pw")}
        <button class="b sm" type="button" onclick="nkNewPw()">Nyt</button></div>
        <div class="small">Let at taste på et tv. Gemmes kun på kundekortet bag Vis kode.</div></div>
      <div class="field"><label>Fulde navn på kontoen</label><div style="display:flex;gap:6px"><input type="text" id="nk_full" value="${esc(d.name)}" readonly>${cp("nk_full")}</div></div>
    </div>
    <div class="card" style="margin:14px 0 0"><b>Opret kontoen på plex.tv</b>
      <ol class="nkol">
        <li>Åbn <a href="https://www.plex.tv/sign-up/" target="_blank" rel="noopener">plex.tv/sign-up</a> i et privat vindue (så du ikke er logget ind som dig selv).</li>
        <li>Opret kontoen med e-mailen og kodeordet ovenfor.</li>
        <li>Gå til kontoens indstillinger (Konto) og sæt <b>brugernavnet</b> og det <b>fulde navn</b> ovenfor.</li>
        <li>Sæt <b>Sprog: Dansk</b> og under <b>Privatliv</b>: visningshistorik, anmeldelser, Se senere-liste og venner = Privat, kontosynlighed = Kun venner. Det kan Plex kun gøre fra sine egne apps.</li>
        <li>Spørger Plex om samtykke til reklamer ("Giv dit samtykke"), så tryk <b>I Do Not Agree</b>. Reklamer vises kun ved Plex' egne gratis film, som er slået fra.</li>
        <li>Log ud igen, og tryk <b>Opret kunden og fortsæt</b> her.</li>
      </ol>
      <div class="small">Plex sender en bekræftelsesmail til adressen – den kommer til din egen mail. Lyd og undertekster, set-indikatorer, bedømmelser, online mediekilder, Opdag og synkronisering af visningsstatus sætter Fangarr i næste trin.</div></div>`;
  $("nkFoot").innerHTML = `<button class="b" onclick="NK.step=0;nkRender()">Tilbage</button><button class="b pri" id="nkCreate" onclick="nkCreate()">Opret kunden og fortsæt</button>`;
  nkUserChanged();
}
let NK_UT = null;
function nkUserChanged() {
  clearTimeout(NK_UT);
  NK_UT = setTimeout(async () => {
    const u = nkVal("nk_user").toLowerCase(), info = $("nk_userInfo"); if (!info) return;
    if (!u) { info.textContent = ""; return; }
    try { const r = await api("/api/forloeb/ledigt?username=" + encodeURIComponent(u)); info.innerHTML = r.taken ? '<span style="color:var(--bad)">Bruges allerede af en kunde i Fangarr – vælg et andet.</span>' : "Ledigt i Fangarr. Plex siger selv til, hvis navnet er taget hos dem."; } catch (e) {}
    const m = $("nk_mail"); if (m && m.value.endsWith("@" + NKS.settings.mail_domain)) m.value = u + "@" + NKS.settings.mail_domain;
  }, 250);
}
async function nkNewPw() { try { $("nk_pw").value = (await api("/api/forloeb/forslag", {method: "POST", body: JSON.stringify({name: NK.d.name})})).password; } catch (e) { toast(e.message, true); } }
async function nkCreate() {
  const d = NK.d; d.username = nkVal("nk_user").toLowerCase(); d.email = nkVal("nk_mail").toLowerCase(); d.password = nkVal("nk_pw");
  const extra = Number(String(d.iptv || "").replace(",", ".")) > 0 ? [{service: "iptv", price: d.iptv}] : [];
  $("nkCreate").disabled = true;
  try {
    NK.flow = await api("/api/forloeb/ny", {method: "POST", body: JSON.stringify({...d, extra, referred_by: d.referred_by ? Number(d.referred_by) : null})});
    if (d.fg_id) { try { await api(`/api/fraguiden/${d.fg_id}`, {method: "POST", body: JSON.stringify({status: "kunde", new_cid: NK.flow.customer_id})}); } catch (e) {} }
    NK.step = 2; nkRender(); if (TAB === "cust") loadCust(); loadHome();
  } catch (e) { $("nkErr").textContent = e.message; $("nkCreate").disabled = false; }
}

// ---------- 3. Fangarr gør resten
function nkStep3() {
  const f = NK.flow, started = f.steps.some(s => s.state !== "venter");
  $("nkBody").innerHTML = nkHead() + `<p class="small" style="margin-top:0">Kunden <b>${esc(f.name)}</b> er oprettet${f.status === "prøve" ? ` med prøveperiode til ${kDay(f.trial_end)}` : ""}. Brugernavn: <b>${esc(f.username)}</b>.
      ${started ? "" : "Når du har oprettet kontoen på plex.tv, så tryk <b>Kør</b>."}</p>
    ${f.plex_ready ? "" : '<div class="small" style="color:var(--warn)">PLEX_URL og PLEX_TOKEN mangler i fangarr.env – Fangarr kan ikke dele serveren.</div>'}
    <div class="kl">${f.steps.map(s => `<div class="kr"><div class="who"><b><span class="nkst ${s.state}">${NK_ICON[s.state] || "·"}</span> ${esc(s.title)}</b>
        ${s.text ? `<div class="small">${esc(s.text)}</div>` : ""}</div>
      <div class="btns">${started && s.state !== "ok" && s.state !== "sprunget" ? `<button class="b sm" onclick="nkRun(['${s.key}'])">Prøv igen</button>` : ""}</div></div>`).join("")}</div>`;
  const allOk = f.steps.every(s => s.state === "ok" || s.state === "sprunget");
  $("nkFoot").innerHTML = `<button class="b" onclick="nkdlg.close();kOpen(${f.customer_id})">Kundekort</button>` +
    (started ? `<button class="b" onclick="nkRun()">Kør alle igen</button>` : "") +
    (allOk || started ? `<button class="b pri" onclick="NK.step=3;nkRender()">${allOk ? "Næste" : "Fortsæt alligevel"}</button>` : `<button class="b pri" id="nkRunBtn" onclick="nkRun()">Kør</button>`);
}
async function nkRun(only) {
  const btns = $("nkFoot").querySelectorAll("button"); btns.forEach(b => b.disabled = true);
  $("nkErr").textContent = "Arbejder … det tager op til et halvt minut.";
  try { NK.flow = await api(`/api/forloeb/${NK.flow.customer_id}/konto`, {method: "POST", body: JSON.stringify(only ? {only} : {})}); nkRender(); }
  catch (e) { $("nkErr").textContent = e.message; btns.forEach(b => b.disabled = false); }
}

// ---------- 4. velkomst
function nkStep4() {
  const f = NK.flow, w = f.welcome;
  $("nkBody").innerHTML = nkHead() + `<p style="margin-top:0">Velkomstbeskeden med login og link til guiden lægges i send-køen. Du sender den selv i Telegram eller Messenger.</p>
    <div class="small">Skabelonen hedder <b>Velkomst med login</b> og rettes under Beskeder › Skabeloner. Felterne {brugernavn} og {kodeord} fyldes ud fra kundekortet.</div>
    ${w ? `<div class="small" style="margin-top:10px">Velkomsten ligger allerede i send-køen (${w.status === "sendt" ? "sendt" : "venter"}).</div>` : ""}`;
  $("nkFoot").innerHTML = `<button class="b" onclick="NK.step=2;nkRender()">Tilbage</button><button class="b" onclick="nkdlg.close();kOpen(${f.customer_id})">Kundekort</button>` +
    (w ? `<button class="b pri" onclick="nkSendWelcome(${w.id})">Åbn i send-køen</button>` : `<button class="b pri" onclick="nkWelcome()">Læg i send-køen og send</button>`);
}
async function nkWelcome() {
  try { const r = await api(`/api/forloeb/${NK.flow.customer_id}/velkomst`, {method: "POST"}); NK.flow = r; await nkSendWelcome(r.queue_id); }
  catch (e) { $("nkErr").textContent = e.message; }
}
async function nkSendWelcome(qid) {
  nkdlg.close(); go("besk", "koe");
  setTimeout(async () => { await bqOpen(qid); bqNext(qid); }, 300);
}

// ---------- kundekortet: prøveperiode, planlagt stop, Stop kunde og Genåbn
function nkCardBanner(c) {
  let h = "";
  if (c.status === "prøve") h += `<div class="card nkban"><b>Prøveperiode${c.trial_end ? " til " + kDay(c.trial_end) : ""}</b>
      <div class="small">Kunden opkræves ikke, før du trykker Fortsæt som kunde. Adgangen fortsætter, indtil du vælger.</div>
      <div class="btns" style="margin-top:8px"><button class="b sm pri" onclick="nkTrial(${c.id},'fortsaet')">Fortsæt som kunde</button><button class="b sm" onclick="nkTrial(${c.id},'forlaeng')">+3 dage</button><button class="b sm danger" onclick="nkStop(${c.id})">Stop</button></div></div>`;
  if (c.stop_date && c.status !== "stoppet") h += `<div class="card nkban"><b>Stoppes ${kDay(c.stop_date)}</b>
      <div class="small">Indtil da kører alt som før. På dagen fjernes Plex-delingen, og resten gøres som valgt.</div>
      <div class="btns" style="margin-top:8px"><button class="b sm" onclick="nkStopCancel(${c.id})">Annullér det planlagte stop</button></div></div>`;
  if (c.status === "stoppet" && c.stopped_at) h += `<div class="small" style="margin-bottom:10px">Stoppet ${kDay(c.stopped_at)}${c.stop_reason && NKS ? " – " + esc(NKS.reasons[c.stop_reason] || "") : ""}.</div>`;
  return h;
}
function nkCardButtons(c) {
  const plex = c.services.find(s => s.service === "plex" && s.note === "oprettet med Ny kunde");
  return (plex && !plex.plex_user_id ? `<button class="b" onclick="kdlg.close();nkResume(${c.id})">Plex-konto</button>` : "") +
    (c.status === "stoppet" ? `<button class="b" onclick="nkReopen(${c.id})">Genåbn</button>` : `<button class="b danger" onclick="nkStop(${c.id})">Stop kunde</button>`);
}
async function nkTrial(cid, action) {
  try { const r = await api(`/api/forloeb/${cid}/proeve`, {method: "POST", body: JSON.stringify({action})}); toast(r.message); await kOpen(cid); kAfter(); }
  catch (e) { toast(e.message, true); }
}
async function nkStopCancel(cid) {
  try { await api(`/api/forloeb/${cid}/stop`, {method: "DELETE"}); toast("Det planlagte stop er annulleret"); await kOpen(cid); kAfter(); } catch (e) { toast(e.message, true); }
}
async function nkStop(cid) {
  let p; try { if (!NKS) await nkState(); p = await api(`/api/forloeb/${cid}/stop`); } catch (e) { toast(e.message, true); return; }
  const kr = a => a.map(x => `${K_MONTH[Number(x.period.slice(5, 7)) - 1]} ${x.period.slice(0, 4)} (${kkr(x.amount)})`).join(", ");
  const plex = p.plex.length ? p.plex.map(a => `<li>Plex: <b>${esc(a.name)}</b> – ${a.shares === null ? (p.plex_ready ? "kunne ikke tjekkes" : "PLEX_URL/PLEX_TOKEN mangler – fjern delingen i hånden") :
      a.shares === 1 ? "delingen fjernes" : a.shares === 0 ? "ingen deling fundet (allerede fjernet?)" : `<span style="color:var(--bad)">${a.shares} delinger passer – Fangarr stopper for en sikkerheds skyld</span>`}</li>`).join("") : "<li>Ingen Plex-konto på kundekortet.</li>";
  $("edTitle").textContent = `Stop ${p.name}`; $("edErr").textContent = p.plex_error ? "Plex: " + p.plex_error : ""; $("edSave").textContent = "Stop kunden"; $("edSave").disabled = false;
  $("edBody").innerHTML = `${p.warn ? `<div class="card" style="color:var(--warn);margin:0 0 12px">${esc(p.warn)}</div>` : ""}
    <div class="field"><label>Hvornår?</label>
      <label class="check"><input type="radio" name="nkw" value="nu" checked> Med det samme</label>
      <label class="check"><input type="radio" name="nkw" value="dato"> På en dato: <input type="date" id="nk_sdate" value="${esc(p.paid_until || "")}" style="width:auto;margin-left:6px"></label>
      <div class="small">${p.paid_until ? `Den betalte periode udløber ${kDay(p.paid_until)} – foreslået som dato.` : "Der er ingen betalt periode at gå ud fra."} Planlagte stop udføres om natten (kl. ${NKS.settings.stop_hour}).</div></div>
    <div class="grid">
      <div class="field"><label for="nk_reason">Årsag</label><select id="nk_reason">${Object.entries(p.reasons).filter(([k]) => k !== "proeve" || p.status === "prøve").map(([k, l]) => `<option value="${k}" ${k === (p.status === "prøve" ? "proeve" : "selv") ? "selected" : ""}>${esc(l)}</option>`).join("")}</select></div>
      <div class="field"><label for="nk_note">Note (valgfri)</label><input type="text" id="nk_note" autocomplete="off"></div>
    </div>
    ${p.unpaid.length ? `<div class="field"><label>Anmodet, men ikke betalt: ${esc(kr(p.unpaid))}</label>
      <label class="check"><input type="radio" name="nku" value="behold" checked> Lad den stå (kunden skal stadig betale)</label>
      <label class="check"><input type="radio" name="nku" value="annuller"> Annullér den (sprunget over)</label></div>` : ""}
    <label class="check" style="margin:8px 0 12px"><input type="checkbox" id="nk_farvel" checked> Læg farvel-beskeden i send-køen</label>
    <div class="card" style="margin:0"><b>Det sker</b><ul class="nkol">${plex}
      <li>Status sættes til Stoppet – så lukker Seerr for ønsker af sig selv.</li>
      ${p.skip.length ? `<li>Ikke anmodede opkrævninger springes over: ${esc(kr(p.skip))}.</li>` : ""}
      ${p.iptv.length ? `<li>IPTV fornyes ikke: ${p.iptv.map(l => esc(l.label)).join(", ")}.</li>` : ""}
      <li>Årsag og note kommer på tidslinjen. Du kan altid trykke <b>Genåbn</b> – historikken i Plex bevares.</li></ul></div>`;
  $("edSave").onclick = async () => {
    const when = document.querySelector('input[name="nkw"]:checked').value, unpaid = document.querySelector('input[name="nku"]:checked');
    const body = {confirm: true, reason: $("nk_reason").value, note: $("nk_note").value.trim(), unpaid: unpaid ? unpaid.value : "behold", farvel: $("nk_farvel").checked,
      date: when === "dato" ? $("nk_sdate").value : ""};
    if (when === "dato" && !body.date) { $("edErr").textContent = "Vælg en dato"; return; }
    $("edSave").disabled = true;
    try { const r = await api(`/api/forloeb/${cid}/stop`, {method: "POST", body: JSON.stringify(body)}); edlg.close(); toast(r.message); await kOpen(cid); kAfter(); }
    catch (e) { $("edErr").textContent = e.message; $("edSave").disabled = false; }
  };
  edlg.showModal();
}
function nkReopen(cid) {
  const today = new Date().toISOString().slice(0, 10);
  kForm("Genåbn kunden", [{k: "date", label: "Opkrævning fra", type: "date", hint: "Første opkrævning laves på datoen (i dag = med det samme), og betalingsdatoen bliver den dag."},
    {k: "iptv", label: "IPTV-linjerne skal fornyes igen", type: "check"}], {date: today, iptv: false},
    async v => { const r = await api(`/api/forloeb/${cid}/genaabn`, {method: "POST", body: JSON.stringify(v)}); toast(r.message); await kOpen(cid); kAfter(); }, "Genåbn");
}

// ---------- indstillinger (Kunder › Indstillinger › Ny kunde)
async function nkSettingsLoad() {
  try { await nkState(); } catch (e) { return; }
  const s = NKS.settings;
  $("nks_referral_on").checked = !!s.referral_on; $("nks_referral_until").value = s.referral_until || ""; $("nks_mail_domain").value = s.mail_domain || "";
  $("nks_freq").value = s.freq || "kvartal"; $("nks_trial_hour").value = s.trial_hour; $("nks_stop_hour").value = s.stop_hour;
  $("nks_info").textContent = NKS.referral_active ? "Henvisning er slået til." : "Henvisning er slået fra eller udløbet.";
}
async function nkSettingsSave() {
  try {
    NKS = await api("/api/forloeb/settings", {method: "PUT", body: JSON.stringify({referral_on: $("nks_referral_on").checked, referral_until: $("nks_referral_until").value,
      mail_domain: $("nks_mail_domain").value, freq: $("nks_freq").value, trial_hour: $("nks_trial_hour").value, stop_hour: $("nks_stop_hour").value})});
    toast("Gemt"); nkSettingsLoad();
  } catch (e) { toast(e.message, true); }
}
