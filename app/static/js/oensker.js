// Seerr-ønsker: hvem der må ønske i Seerr (pakker, enkeltkøb, familie) og ændringerne i Seerr.
// ---------- siden Seerr-ønsker (1.23.0)
let OE = null;
const OE_MODES = [["fra", "Fra", "Fangarr rører ikke Seerr."], ["prove", "Prøvetilstand", "Fangarr viser kun, hvad den ville ændre i Seerr."], ["til", "Til", "Fangarr retter Seerr for alvor."]];
async function loadOensker() { ptLoad(); try { OE = await api("/api/oensker/state"); } catch (e) { toast(e.message, true); return; } renderOensker(); }
function renderOensker() {
  const d = OE, st = d.state || {}, s = d.settings, mode = s.mode;
  if (!d.enabled) {
    $("oeHead").innerHTML = '<div class="warn">Seerr er ikke sat op. Tilføj SEERR_URL og SEERR_APIKEY i fangarr.env (se LÆSMIG).</div>';
    ["oeWarn", "oePlan", "oeFam"].forEach(i => $(i).innerHTML = ""); $("oeCan").innerHTML = $("oeAcc").innerHTML = $("oeLog").innerHTML = ""; return;
  }
  $("oeHead").innerHTML = `<div class="card"><div class="row" style="justify-content:space-between;align-items:flex-start">
      <div><b>Styring af Seerr</b><div class="small">${OE_MODES.find(m => m[0] === mode)[2]} ${st.at ? "Senest gennemgået " + fmt(st.at) + "." : "Ikke gennemgået endnu."}${mode === "til" && st.at ? ` ${st.applied || 0} ${st.applied === 1 ? "ændring" : "ændringer"} lavet ved seneste gennemgang.` : ""}</div></div>
      <div class="pills" style="margin:0">${OE_MODES.map(([k, l]) => `<button class="${mode === k ? "on" : ""}" onclick="oeMode('${k}')">${l}</button>`).join("")}</div></div></div>`;
  const w = [];
  if (st.error) w.push(`<div class="warn"><b>Seerr svarer ikke.</b> ${esc(st.error)}</div>`);
  if (st.braked) w.push('<div class="warn"><b>Bremsen er slået til.</b> For mange ville miste retten til at ønske på én gang, så Fangarr har ikke fjernet nogen. Tjek listen herunder. Er den rigtig, kan du hæve bremsen under Indstillinger.</div>');
  (st.problems || []).forEach(x => w.push(`<div class="warn">${esc(x)}</div>`));
  (st.unclear || []).forEach(x => w.push(`<div class="warn"><a href="#" onclick="kOpen(${x.customer_id});return false">${esc(x.name)}</a> har tjenesten Ekstra ønsker (${kkr(x.price)}/md.), men Fangarr kan ikke se, hvilken pakke og konto det er: ${esc(x.why)}. Vælg pakken på kundekortet under Seerr-ønsker ud for den rigtige konto – den gamle tjeneste bliver til pakken, uden tillæg, når prisen passer.</div>`));
  (st.errors || []).forEach(x => w.push(`<div class="warn">${esc(x)}</div>`));
  // 3.12.0: navne, Fangarr har rettet (eller ville rette) i Seerr ud fra Tautulli
  if ((st.names || []).length) w.push(`<div class="small" style="margin:6px 0">${mode === "til" ? "Navne rettet i Seerr ved seneste gennemgang" : "Navne, der ville blive rettet i Seerr"}: ${st.names.slice(0, 15).map(x => `${esc(x.from)} → <b>${esc(x.to)}</b>`).join(" · ")}</div>`);
  $("oeWarn").innerHTML = w.join("");
  const plan = st.plan || [];
  $("oePlanTitle").textContent = mode === "prove" ? `Det ville Fangarr ændre i Seerr (${plan.length})` : mode === "til" ? "Ændringer ved seneste gennemgang" : "Ændringer i Seerr";
  $("oePlan").innerHTML = mode === "fra" ? '<div class="small">Styringen er slået fra.</div>' : plan.length ? `<div class="card" style="padding:0;overflow-x:auto"><table>
      <thead><tr><th>Seerr-bruger</th><th>Nu</th><th>Bliver</th><th class="hs">Grundlag</th></tr></thead><tbody>${plan.map(x => `<tr>
        <td><b>${x.customer_id ? `<a href="#" onclick="kOpen(${x.customer_id});return false" style="color:inherit">${esc(x.name)}</a>` : esc(x.name)}</b></td>
        <td class="small">${esc(x.from)}</td><td>${x.remove ? '<span class="pill bad">kan ikke ønske</span>' : esc(x.to)}${x.auto_off ? ' <span class="small">· Auto-anmod slås fra</span>' : ""}</td><td class="small hs">${esc(x.basis)}</td></tr>`).join("")}</tbody></table></div>`
    : '<div class="small">Seerr passer med Fangarr – der er intet at ændre.</div>';
  const can = st.can || [];
  if ($("oeCanH")) $("oeCanH").textContent = d.points_on ? "Point" : "Kan ønske";   // 3.3.2
  $("oeCan").innerHTML = can.length ? can.map(x => `<tr><td><b>${x.customer_id ? `<a href="#" onclick="kOpen(${x.customer_id});return false" style="color:inherit">${esc(x.name)}</a>` : esc(x.name)}</b></td>
      <td>${x.points != null ? `<b>${x.points.toLocaleString("da-DK")}</b> point` : esc(/familie|egen/i.test(x.basis) && x.limits === "ubegrænset" ? "ubegrænset (familie)" : x.limits)}</td><td class="small hs">${esc(x.points != null ? "Stream-point" : x.basis)}</td>
      <td class="small hs">${x.pused ? (x.pused.n ? `${x.pused.points.toLocaleString("da-DK")} point · ${x.pused.n} ønske${x.pused.n === 1 ? "" : "r"}` : "intet") : x.usage ? ksUnits(x.usage.film, x.usage.tv) || "intet" : "–"}</td></tr>`).join("")
    : '<tr><td colspan="4" class="empty">Ingen.</td></tr>';
  $("oeAcc").innerHTML = d.accounts.length ? d.accounts.map(x => `<tr><td><a href="#" onclick="kOpen(${x.customer_id});return false" style="color:inherit"><b>${esc(x.customer)}</b></a></td><td>${esc(x.account)}</td>
      <td>${x.package ? `${esc(x.package)} <span class="small">${kkr(x.price)}/md.</span>` : '<span class="small">ingen</span>'}${x.pending ? `<div class="small" style="color:var(--info)">${x.pending.name ? "skifter til " + esc(x.pending.name) : "stopper"} ${kDay(x.pending.date)}</div>` : ""}</td>
      <td class="hs">${ksUnits(x.film_left, x.tv_left) || '<span class="small">–</span>'}</td></tr>`).join("")
    : '<tr><td colspan="4" class="empty">Ingen kunder har en pakke eller købte ønsker endnu. Vælg det på kundekortet.</td></tr>';
  $("oeFam").innerHTML = d.family.length ? `<div class="card">${d.family.map(f => `<div style="margin:2px 0"><a href="#" onclick="kOpen(${f.customer_id});return false">${esc(f.name)}</a> <span class="small">${f.accounts.length ? esc(f.accounts.join(", ")) : "ingen Plex-konto koblet"}</span></div>`).join("")}</div>`
    : '<div class="small">Ingen kunder er mærket Egen (familie). Sæt Type til Egen på kundekortet, så kan de ønske ubegrænset.</div>';
  $("oe_untouchable").value = s.untouchable || ""; $("oe_price_film").value = s.price_film; $("oe_price_tv").value = s.price_tv; $("oe_brake").value = s.brake;
  const sh = d.shop || {};
  $("oe_shop").checked = !!s.shop;
  $("oeShopInfo").innerHTML = !sh.token ? '<div class="warn"><b>Nøglen mangler.</b> Køb i guiden kræver <code>NYT_TOKEN</code> i fangarr.env og samme nøgle hos guiden – se LÆSMIG › Køb i guiden.</div>'
    : sh.open ? '<div class="small" style="color:var(--ok)">Åbent – kunderne kan vælge pakke og købe ønsker i guiden.</div>'
    : !s.shop ? '<div class="small">Lukket – slå det til herunder.</div>'
    : '<div class="small" style="color:var(--warn)">Slået til, men lukket, fordi styringen af Seerr ikke står på Til.</div>';
  const secs = d.sections || [];
  $("oe_shop_section").innerHTML = '<option value="">Find selv afsnittet om Seerr</option>' +
    (s.shop_section && !secs.some(x => x.id === s.shop_section) ? `<option value="${esc(s.shop_section)}" selected>${esc(s.shop_section)} (findes ikke i guiden)</option>` : "") +
    secs.map(x => `<option value="${esc(x.id)}" ${x.id === s.shop_section ? "selected" : ""}>${esc(x.title)}</option>`).join("");
  $("oePkgs").innerHTML = s.packages.map(p => `<tr><td><b>${esc(p.name)}</b></td><td class="num"><input type="number" min="0" id="oep_${p.key}_film" value="${p.film}" style="width:80px"></td>
      <td class="num"><input type="number" min="0" id="oep_${p.key}_tv" value="${p.tv}" style="width:80px"></td><td class="num"><input type="text" inputmode="decimal" id="oep_${p.key}_price" value="${p.price}" style="width:90px"></td></tr>`).join("");
  $("oeLog").innerHTML = d.log.length ? d.log.map(l => `<tr><td style="white-space:nowrap;color:var(--muted)">${fmt(l.ts)}</td><td>${l.customer_id ? `<a href="#" onclick="kOpen(${l.customer_id});return false" style="color:inherit">${esc(l.text)}</a>` : esc(l.text)}</td></tr>`).join("")
    : '<tr><td class="empty">Intet endnu.</td></tr>';
}
async function oeMode(m) {
  const plan = ((OE.state || {}).plan || []).length;
  if (m === "til" && !confirm(`Slå styringen af Seerr til?\n\nFangarr retter nu Seerr for alvor${plan ? ` – de ${plan} ændringer på listen bliver lavet med det samme` : ""}. Admin og konti under Rør ikke røres aldrig.`)) return;
  try { await api("/api/oensker/settings", {method: "PUT", body: JSON.stringify({mode: m})}); toast(m === "til" ? "Styringen er slået til" : m === "prove" ? "Prøvetilstand" : "Styringen er slået fra"); await oeSync(true); }
  catch (e) { toast(e.message, true); }
}
async function oeSave() {
  const packages = OE.settings.packages.map(p => ({key: p.key, film: $(`oep_${p.key}_film`).value, tv: $(`oep_${p.key}_tv`).value, price: $(`oep_${p.key}_price`).value}));
  try { await api("/api/oensker/settings", {method: "PUT", body: JSON.stringify({untouchable: $("oe_untouchable").value, price_film: $("oe_price_film").value,
      price_tv: $("oe_price_tv").value, brake: $("oe_brake").value, packages, shop: $("oe_shop").checked, shop_section: $("oe_shop_section").value})}); toast("Gemt"); await oeSync(true); }
  catch (e) { toast(e.message, true); }
}
async function oeSync(quiet) {
  const b = $("oeSyncBtn"); b.disabled = true; b.textContent = "Gennemgår …";
  try { OE = await api("/api/oensker/sync", {method: "POST"}); renderOensker(); if (!quiet) toast("Seerr er gennemgået"); loadHome(); }
  catch (e) { toast(e.message, true); }
  finally { b.disabled = false; b.textContent = "Gennemgå Seerr nu"; }
}


// ---------- 2.22.8: giv ønsker til alle på én gang (fravælg dem, der ikke skal have)
async function oeGiveAll() {
  let L;
  try { L = await api("/api/oensker/give_list"); } catch (e) { toast(e.message, true); return; }
  const rowsHtml = L.map((x, i) => `<label style="display:flex;gap:8px;align-items:center;padding:3px 0"><input type="checkbox" class="oeg" data-i="${i}" checked>
      <span><b>${esc(x.customer)}</b>${x.account && x.account !== x.customer ? ` <span class="small">· ${esc(x.account)}</span>` : ""}${x.status !== "aktiv" ? ` <span class="small">(${esc(x.status)})</span>` : ""}</span></label>`).join("");
  giveDlg("Giv ønsker til alle", GIVE_NUM + `
      <div class="row" style="justify-content:space-between;margin:12px 0 4px"><b id="oegN"></b>
        <span class="small"><a href="#" id="oegAll">Vælg alle</a> · <a href="#" id="oegNone">Fravælg alle</a></span></div>
      <div style="max-height:45vh;overflow:auto;border:1px solid var(--line);border-radius:10px;padding:6px 10px">${rowsHtml || '<div class="small">Ingen aktive kunder uden familiepakke.</div>'}</div>
      <div class="small" style="margin-top:6px">Kun aktive kunder og kunder i prøveperiode. Familie (ubegrænset) er ikke med.</div>`, "Giv",
    async () => {
      const pick = [...document.querySelectorAll(".oeg")].filter(c => c.checked).map(c => L[+c.dataset.i]);
      if (!pick.length) throw new Error("Vælg mindst én kunde.");
      const r = await api("/api/oensker/give_all", {method: "POST", body: JSON.stringify({film: $("kgf").value, tv: $("kgt").value,
        accounts: pick.map(x => ({customer_id: x.customer_id, plex_user_id: x.plex_user_id}))})});
      toast(r.message); loadOensker();
    });
  const count = () => { const n = [...document.querySelectorAll(".oeg")].filter(c => c.checked).length; $("oegN").textContent = `${n} af ${L.length} valgt`; $("edSave").textContent = `Giv til ${n}`; };
  document.querySelectorAll(".oeg").forEach(c => c.addEventListener("change", count));
  $("oegAll").onclick = e => { e.preventDefault(); document.querySelectorAll(".oeg").forEach(c => c.checked = true); count(); };
  $("oegNone").onclick = e => { e.preventDefault(); document.querySelectorAll(".oeg").forEach(c => c.checked = false); count(); };
  count();
}


// ---------- 3.0.0: Stream-point – status, indstillinger, giv point og skiftet fra pakker
let PT = null;
async function ptLoad() { try { PT = await api("/api/point/state"); } catch (e) { $("ptBox").innerHTML = `<div class="warn">${esc(e.message)}</div>`; return; } ptRender(); }
function ptRender() {
  const s = PT.settings, n = v => Number(v).toLocaleString("da-DK");
  const pk = s.packages.map((p, i) => `<tr><td><input type="number" id="ptp${i}" value="${p.points}" style="width:90px"></td><td><input type="text" inputmode="decimal" id="ptk${i}" value="${p.price}" style="width:90px"></td>
      <td class="small">${(p.price / p.points * 100).toFixed(1).replace(".", ",")} øre pr. point${p.points * s.point_kr > p.price ? " · " + Math.round((1 - p.price / (p.points * s.point_kr)) * 100) + " % rabat" : ""}</td></tr>`).join("");
  const dc = s.season_disc.map((d, i) => `<span style="white-space:nowrap">${d[0]}+ sæsoner <input type="text" inputmode="decimal" id="ptd${i}" value="${d[1]}" style="width:60px"> %</span>`).join(" &nbsp; ");
  $("ptBox").innerHTML = `<div class="card"><div class="row" style="justify-content:space-between;align-items:flex-start;gap:12px;flex-wrap:wrap">
      <div><b>Stream-point</b> ${s.on ? '<span class="pill ok">slået til</span>' : '<span class="pill">slået fra</span>'}
        <div class="small">${s.on ? `Skiftet ${s.switched_at ? fmt(s.switched_at) : ""}. Kunderne har i alt <b>${n(PT.outstanding)}</b> ubrugte point (${kkr(PT.outstanding * s.point_kr)}). Solgt: ${PT.sold.n} køb, ${kkr(PT.sold.kr)}.`
          : "Kunderne bruger stadig de gamle pakker. Skiftet stopper pakkerne, omregner ubrugte ønsker til point + " + s.convert_pct + " % og giver " + s.welcome + " velkomstpoint."}
          Typisk: film ${n(PT.typical.film)} point, afsnit ${String(PT.typical.ep).replace(".", ",")} point.</div></div>
      <div class="btns">${s.on ? "" : '<button class="b pri" onclick="ptPreview()">Vis skiftet …</button>'}</div></div>
    <details style="margin-top:10px"><summary>Priser og indstillinger</summary>
      <div class="grid" style="margin-top:10px">
        <div class="field"><label for="pt_point_kr">1 point = kr.</label><input type="text" inputmode="decimal" id="pt_point_kr" value="${s.point_kr}"></div>
        <div class="field"><label for="pt_film_ppm">Film: point pr. minut</label><input type="text" inputmode="decimal" id="pt_film_ppm" value="${s.film_ppm}"></div>
        <div class="field"><label for="pt_tv_ppm">Serier: point pr. minut (manglende afsnit)</label><input type="text" inputmode="decimal" id="pt_tv_ppm" value="${s.tv_ppm}"></div>
        <div class="field"><label for="pt_season_cap">Loft pr. sæson (point)</label><input type="number" id="pt_season_cap" value="${s.season_cap}"></div>
        <div class="field"><label for="pt_single_pct">Enkeltkøb: tillæg i %</label><input type="number" id="pt_single_pct" value="${s.single_pct}"></div>
        <div class="field"><label for="pt_welcome">Velkomstpoint ved skiftet</label><input type="number" id="pt_welcome" value="${s.welcome}"></div>
      </div>
      <div class="small" style="margin:8px 0 4px">Rabat ved flere sæsoner i samme ønske:</div><div>${dc}</div>
      <div style="overflow-x:auto;margin-top:10px"><table><thead><tr><th>Point</th><th>Pris (kr.)</th><th></th></tr></thead><tbody>${pk}</tbody></table></div>
      <div class="btns" style="margin-top:10px"><button class="b pri" onclick="ptSave()">Gem priser</button></div>
      <div class="small" style="margin:14px 0 4px"><b>Beskeder i guidens klokke</b> – fjern fluebenet for at fjerne beskeden hos alle kunder (gemmes med det samme):</div>
      <div>${[["velkomst","Du har fået … velkomstpoint"],["omregning","Din ønskepakke er lavet om til … point"],["gave","Du har fået … Stream-point (gaver)"],["koeb","… Stream-point er lagt på din konto (køb)"]].map(([k, t]) =>
        `<label style="display:flex;gap:8px;align-items:center;padding:2px 0"><input type="checkbox" class="ptbell" data-k="${k}" ${(s.bell_hide || []).includes(k) ? "" : "checked"} onchange="ptBell()"> ${esc(t)}</label>`).join("")}</div>
      <div class="small">Analysen bag priserne: <code>docker exec fangarr python -m app.pointanalyse</code> (se claude/pointmodel.md).</div>
    </details></div>`;
}
async function ptSave() {
  const s = PT.settings;
  const body = {point_kr: $("pt_point_kr").value, film_ppm: $("pt_film_ppm").value, tv_ppm: $("pt_tv_ppm").value, season_cap: $("pt_season_cap").value,
    single_pct: $("pt_single_pct").value, welcome: $("pt_welcome").value,
    season_disc: s.season_disc.map((d, i) => [d[0], $("ptd" + i).value]),
    packages: s.packages.map((p, i) => ({points: $("ptp" + i).value, price: $("ptk" + i).value}))};
  try { PT = await api("/api/point/settings", {method: "PUT", body: JSON.stringify(body)}); ptRender(); toast("Gemt"); } catch (e) { toast(e.message, true); }
}
async function ptPreview() {
  let P; try { P = await api("/api/point/preview"); } catch (e) { toast(e.message, true); return; }
  const n = v => Number(v).toLocaleString("da-DK"), rows = P.rows.filter(r => !r.done);
  giveDlg("Skift til Stream-point", `<div class="small">Det her sker, når du trykker <b>Skift nu</b>. Fangarr tager først en kopi af databasen.</div>
      <ul class="small" style="margin:8px 0 8px 18px"><li><b>${P.total.stop}</b> gamle pakker stoppes fra kundens næste betaling (betalt periode er omregnet til point).</li>
        <li>Ubrugte ønsker bliver til point + ${P.settings.convert_pct} % (film ${P.settings.convert_film}, sæson ${P.settings.convert_tv}): i alt <b>${n(P.total.convert)}</b> point.</li>
        <li><b>${rows.length}</b> aktive kunder får ${P.settings.welcome} velkomstpoint (i alt ${n(P.total.welcome)}). Familie får ingen – de ønsker fortsat gratis.</li>
        <li>Kunderne får besked i guidens klokke. Seerr giver alle aktive kunder ubegrænsede ønsker – <b>derfor skal Seerr være lukket for kunderne</b>.</li></ul>
      ${P.errors.length ? `<div class="warn">${P.errors.map(esc).join("<br>")}</div>` : ""}
      <div style="max-height:40vh;overflow:auto;border:1px solid var(--line);border-radius:10px"><table><thead><tr><th>Kunde</th><th class="num">Film</th><th class="num">Sæsoner</th><th class="num">Omregnet</th><th class="num">Velkomst</th><th>Pakke stoppes</th></tr></thead>
        <tbody>${rows.map(r => `<tr><td>${esc(r.name)}</td><td class="num">${r.film || ""}</td><td class="num">${r.tv || ""}</td><td class="num">${r.convert ? n(r.convert) : ""}</td><td class="num">${r.welcome}</td>
          <td class="small">${r.stop.map(x => esc(x.package)).join(", ")}</td></tr>`).join("")}</tbody></table></div>
      <label class="check" style="margin-top:10px"><input type="checkbox" id="ptClosed"> Seerr er lukket for kunderne (bag Authelia), så de kun kan ønske i guiden</label>`, "Skift nu",
    async () => {
      if (!$("ptClosed").checked) throw new Error("Luk Seerr for kunderne først, og sæt fluebenet.");
      const r = await api("/api/point/switch", {method: "POST", body: JSON.stringify({seerr_closed: true})});
      toast(`Skiftet er lavet: ${r.customers} kunder, ${r.stopped} pakker stoppet.`);
      if (r.problems.length) alert("Tjek disse:\n\n" + r.problems.join("\n"));
      ptLoad(); loadOensker();
    });
}
async function ptGiveAll() {
  let L; try { L = await api("/api/point/give_list"); } catch (e) { toast(e.message, true); return; }
  const rowsHtml = L.map((x, i) => `<label style="display:flex;gap:8px;align-items:center;padding:3px 0"><input type="checkbox" class="ptg" data-i="${i}" checked>
      <span><b>${esc(x.customer)}</b> <span class="small">· ${x.balance} point</span></span></label>`).join("");
  giveDlg("Giv Stream-point til alle", `<div class="grid"><div class="field"><label for="kpp">Point</label><input type="number" id="kpp" value="100" min="1"></div>
      <div class="field"><label for="kpt">Tekst til kunden</label><input type="text" id="kpt" value="Gave fra Stream365" maxlength="200"></div></div>
      <div class="row" style="justify-content:space-between;margin:12px 0 4px"><b id="ptgN"></b><span class="small"><a href="#" id="ptgAll">Vælg alle</a> · <a href="#" id="ptgNone">Fravælg alle</a></span></div>
      <div style="max-height:45vh;overflow:auto;border:1px solid var(--line);border-radius:10px;padding:6px 10px">${rowsHtml || '<div class="small">Ingen aktive kunder.</div>'}</div>
      <div class="small" style="margin-top:6px">Kun aktive kunder. Familie (gratis ønsker) er ikke med. Kunderne får besked i guidens klokke.</div>`, "Giv",
    async () => {
      const pick = [...document.querySelectorAll(".ptg")].filter(c => c.checked).map(c => L[+c.dataset.i].customer_id);
      if (!pick.length) throw new Error("Vælg mindst én kunde.");
      const r = await api("/api/point/give_all", {method: "POST", body: JSON.stringify({points: $("kpp").value, text: $("kpt").value, customers: pick})});
      toast(r.message); ptLoad();
    });
  const count = () => { const k = [...document.querySelectorAll(".ptg")].filter(c => c.checked).length; $("ptgN").textContent = `${k} af ${L.length} valgt`; $("edSave").textContent = `Giv til ${k}`; };
  document.querySelectorAll(".ptg").forEach(c => c.addEventListener("change", count));
  $("ptgAll").onclick = e => { e.preventDefault(); document.querySelectorAll(".ptg").forEach(c => c.checked = true); count(); };
  $("ptgNone").onclick = e => { e.preventDefault(); document.querySelectorAll(".ptg").forEach(c => c.checked = false); count(); };
  count();
}

async function ptTakeAll() {   // 3.3.0: træk point fra alle (fra/tilvælg kunder)
  let L; try { L = await api("/api/point/take_list"); } catch (e) { toast(e.message, true); return; }
  const rowsHtml = L.map((x, i) => `<label style="display:flex;gap:8px;align-items:center;padding:3px 0"><input type="checkbox" class="ptk" data-i="${i}" checked>
      <span><b>${esc(x.customer)}</b> <span class="small">· ${x.balance} point${x.status !== "aktiv" ? " · " + esc(x.status) : ""} · <span class="ptkA" data-i="${i}"></span></span></span></label>`).join("");
  giveDlg("Træk Stream-point fra alle", `<div class="grid"><div class="field"><label for="kkp">Point</label><input type="number" id="kkp" value="100" min="1"></div>
      <div class="field"><label for="kkt">Note (vises i kundens bevægelser)</label><input type="text" id="kkt" value="Rettelse fra Stream365" maxlength="200"></div></div>
      <label style="display:flex;gap:8px;align-items:center;margin-top:8px"><input type="checkbox" id="kkAll"> Træk <b>alle</b> deres point (saldoen går til 0)</label>
      <div class="row" style="justify-content:space-between;margin:12px 0 4px"><b id="ptkN"></b><span class="small"><a href="#" id="ptkSel">Vælg alle</a> · <a href="#" id="ptkNone">Fravælg alle</a></span></div>
      <div style="max-height:45vh;overflow:auto;border:1px solid var(--line);border-radius:10px;padding:6px 10px">${rowsHtml || '<div class="small">Ingen kunder har point.</div>'}</div>
      <div class="small" style="margin-top:6px">Alle kunder med point (også inaktive). Har en kunde færre point, trækkes kun det, kunden har – aldrig under 0. Kunden får ingen besked. Kan fortrydes pr. kunde på kundekortet (Fortryd ved bevægelsen).</div>
      <div id="ptkWarn" class="small" style="margin-top:8px;color:var(--bad,#e5534b)"></div>`, "Træk",
    async () => {
      const pick = [...document.querySelectorAll(".ptk")].filter(c => c.checked).map(c => L[+c.dataset.i].customer_id);
      if (!pick.length) throw new Error("Vælg mindst én kunde.");
      const all = $("kkAll").checked, p = parseInt($("kkp").value, 10);
      if (!all && !(p > 0)) throw new Error("Skriv et antal point over 0.");
      if (!confirm(`Træk ${all ? "ALLE point" : p + " point"} fra ${pick.length} kunde${pick.length === 1 ? "" : "r"} – i alt ${sum()} point?\n\nKunderne får ingen besked. Kan fortrydes pr. kunde på kundekortet.`)) throw new Error("Annulleret.");
      const r = await api("/api/point/take_all", {method: "POST", body: JSON.stringify({points: p, all: all, text: $("kkt").value, customers: pick})});
      toast(r.message); ptLoad();
    });
  const take = x => $("kkAll").checked ? x.balance : Math.min(Math.max(parseInt($("kkp").value, 10) || 0, 0), x.balance);
  const sum = () => [...document.querySelectorAll(".ptk")].filter(c => c.checked).reduce((a, c) => a + take(L[+c.dataset.i]), 0);
  const count = () => {
    const k = [...document.querySelectorAll(".ptk")].filter(c => c.checked).length;
    document.querySelectorAll(".ptkA").forEach(el => { const x = L[+el.dataset.i]; el.textContent = `−${take(x)} → ${x.balance - take(x)}`; });
    $("kkp").disabled = $("kkAll").checked;
    $("ptkN").textContent = `${k} af ${L.length} valgt · i alt ${sum()} point`;
    $("edSave").textContent = `Træk fra ${k}`;
    $("ptkWarn").textContent = $("kkAll").checked && k ? "Alle valgte kunders point fjernes." : "";
  };
  document.querySelectorAll(".ptk").forEach(c => c.addEventListener("change", count));
  $("kkp").addEventListener("input", count); $("kkAll").addEventListener("change", count);
  $("ptkSel").onclick = e => { e.preventDefault(); document.querySelectorAll(".ptk").forEach(c => c.checked = true); count(); };
  $("ptkNone").onclick = e => { e.preventDefault(); document.querySelectorAll(".ptk").forEach(c => c.checked = false); count(); };
  count();
}

async function ptBell() {   // 3.3.1: fjern/vis beskeder om point i guidens klokke for alle kunder
  const hide = [...document.querySelectorAll(".ptbell")].filter(c => !c.checked).map(c => c.dataset.k);
  try { PT = await api("/api/point/settings", {method: "PUT", body: JSON.stringify({bell_hide: hide})}); toast(hide.length ? "Gemt – beskederne er fjernet fra klokken" : "Gemt – alle beskeder vises"); } catch (e) { toast(e.message, true); }
}
