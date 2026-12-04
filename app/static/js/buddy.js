// Guide › Buddy (3.16.0, etape 1a): kataloget med de 60 punkter. Status, Titler og AI kommer i 1b og 1c.
let BU = null, BU_TAB = "katalog";
const BU_TABS = [["status", "Status"], ["titler", "Titler"], ["ai", "AI"], ["katalog", "Katalog"]];
const BU_KILDE = {tmdb: "TMDB", ai: "AI", "tmdb+ai": "TMDB + AI"};
const BU_ROLLE = {S: "Smag", F: "Format", O: "Opdagelse", G: "Grænse"};
const BU_SENERE = {
  status: ["Kommer i næste trin (1b)", "Her kommer antal titler i kataloget, hvor mange der er mærket, og de seneste natkørsler."],
  titler: ["Kommer i næste trin (1b)", "Her kan du søge en titel og se, hvordan Buddy opfatter den: alle mærker, AI'ens kendskab og den korte beskrivelse."],
  ai: ["Kommer i trin 1c", "Her kommer valgt model, forbrug i kroner, lofter og knappen, der slår AI helt fra. Der bruges ingen AI endnu."],
};

async function buLoad() {
  try { BU = await api("/api/buddy"); } catch (e) { $("buBody").innerHTML = `<div class="warn">${esc(e.message)}</div>`; return; }
  buRender();
}
function buGo(t) { BU_TAB = t; buRender(); }
function buTal(v) { return v === null ? "ved ikke" : String(v).replace(".", ","); }
function buRender() {
  const tabs = `<div class="row" style="gap:6px;margin-bottom:12px" role="tablist">${BU_TABS.map(([k, n]) =>
    `<button class="b sm${k === BU_TAB ? " pri" : ""}" role="tab" aria-selected="${k === BU_TAB}" onclick="buGo('${k}')">${n}</button>`).join("")}</div>`;
  const top = `<div class="card" style="margin-bottom:12px"><b>Buddy er under opbygning (etape ${esc(BU.etape)}).</b>
    <div class="small" style="margin-top:4px">Kunderne ser ingenting, guiden er uændret, og der bruges ingen AI endnu. Lige nu findes kun kataloget:
    de ${BU.antal} punkter, som hver film og serie senere bliver mærket på.</div></div>`;
  $("buBody").innerHTML = top + tabs + (BU_TAB === "katalog" ? buKatalog() : buSenere(BU_TAB));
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
  const regler = `
    <h3 style="margin:18px 0 6px">Faste regler til AI'en</h3>
    <div class="card"><ol class="small" style="margin:0;padding-left:20px">${BU.regler.map(r => `<li>${esc(r)}</li>`).join("")}</ol></div>`;
  return `<div class="card"><b>Katalogversion ${BU.katalog_version}</b> · ${BU.antal} punkter
      <div class="small" style="margin-top:6px">Kilde <b>TMDB</b>: Fangarr regner selv værdien ud fra fakta, uden AI. Kilde <b>AI</b>: AI'en giver en værdi efter definitionen.
      AI'en skal mærke ${BU.ai_film} punkter på en film og op til ${BU.ai_serie} på en serie.</div>
      <div class="small" style="margin-top:6px">Skalaen: ${skala}</div>
      <div class="small" style="margin-top:6px">Kataloget kan kun læses her. Det rettes i koden, og så tælles katalogversionen op.</div></div>`
    + grupper + adv + regler;
}
