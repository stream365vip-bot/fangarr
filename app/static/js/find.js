// Guide › Find og ønsk (2.8.0): indstillinger for søgning og ønsker direkte i guiden, og de seneste ønsker med skøn og faktisk tid.
let FI = null;
const FI_FIELDS = [
  ["speed_mb_s", "Typisk hentehastighed (MB/s)", "Bruges til skønnet, før hentningen er startet."],
  ["post_dansk_min", "Import + Plex, når der er danske tekster (min)", "Udgivelser med dansk tale eller danske tekster."],
  ["post_oversaet_min", "Import + oversættelse af tekster (min)", "Når Oversætteren skal lave de danske tekster."],
  ["scan_min", "Plex-scanning (min)", ""],
  ["min_seeders", "Mindst antal seedere", "Udgivelser med færre tæller ikke som \"kan skaffes\"."],
  ["frisk_min", "Tjek seedere igen efter (min)", "\"Kan skaffes\" huskes højst så længe – derefter tjekker kortet seederne igen, før kunden kan ønske."],
  ["doed_min", "Ingen delere: prøv næste udgave efter (min)", "Har hentningen hentet 0 B uden seedere så længe, blokeres udgaven, og den næste prøves."],
  ["auto_months", "Kommer automatisk: udkommet inden for (måneder)", "Nyere titler på sprogene herunder kan ikke ønskes – de kommer af sig selv."],
  ["auto_langs", "Kommer automatisk: sprog", "Sprogkoder adskilt med komma, fx da,en"],
  ["auto_vent_dage", "Kommer automatisk: kan ønskes efter (dage)", "Er en titel udkommet digitalt for så mange dage siden uden at ligge i Plex eller være på vej, er den ikke kommet af sig selv – så kan kunden ønske den som alle andre titler. Kendes den digitale dato ikke, regnes der fra biografpremieren + 120 dage. Serier: fra sæsonens start. 0 = slået fra."],
  ["live_per_hour", "Højst søgninger i Prowlarr pr. time", "Bremse, så trackerne ikke belastes."],
  ["oversaet_film_min", "Oversættelse af en film (min)", "Oversætteren uden batch. Bruges, indtil Fangarr har målt 3 rigtige."],
  ["oversaet_afsnit_min", "Oversættelse pr. afsnit (min)", "Som ovenfor, for serier."],
  ["plex_sek", "Fra vist til i Plex (sek.)", "Plex' scanning af mappen."],
  ["forslag_min_stemmer_film", "Forslag: mindst stemmer på TMDB (film)", "Kun kendte titler foreslås."],
  ["forslag_min_stemmer_serie", "Forslag: mindst stemmer på TMDB (serier)", ""],
  ["forslag_min_bedoemmelse", "Forslag: mindst bedømmelse", "TMDB, 0–10."],
  ["forslag_per_time", "Forslag: Prowlarr-tjek pr. time", "I opstarten hele døgnet, derefter kun kl. 01:00–03:30."],
  ["forslag_opstart_dage", "Forslag: opstart (dage)", "Så længe tjekkes der hele døgnet."],
  ["forslag_nat_max", "Forslag: højst tjek pr. nat", "Efter opstarten."],
];
function fiDur(s) { if (s == null) return "–"; s = Math.round(s / 60); return s < 60 ? `${s} min` : `${Math.floor(s / 60)} t ${s % 60} min`; }
async function fiLoad() {
  try { FI = await api("/api/find"); } catch (e) { $("fiBody").innerHTML = `<div class="warn">${esc(e.message)}</div>`; return; }
  const s = FI.settings;
  $("fiBody").innerHTML = `
    <div class="card"><h2>Plex-hjælperen på Mediabox</h2><p class="small">Får ønskede film i Plex på få sekunder: frisk mappeliste i rclone + Plex-scanning. Uden den venter Fangarr 62 sek. og scanner igen.</p>
      <div class="small">${FI.plexvis.enabled ? "✅ Sat op (" + esc(FI.plexvis.host) + ")" : "⚪ Ikke sat op – mangler " + [!FI.plexvis.host && "PLEXVIS_HOST i fangarr.env", !FI.plexvis.key && "nøglen plexvis_ed25519", !FI.plexvis.known_hosts && "plexvis_known_hosts"].filter(Boolean).join(", ")}
      ${FI.plexvis.at ? `<br>Senest: ${lt(FI.plexvis.at)} – ${FI.plexvis.ok ? "ok" : "fejl"} (${FI.plexvis.secs} sek.) ${esc(FI.plexvis.text || "")}` : ""}</div></div>
    ${FI.prowlarr ? "" : `<div class="warn">Prowlarr er ikke sat op (PROWLARR_URL og PROWLARR_APIKEY i fangarr.env). Indtil da kan kunderne søge og se kortene, men intet kan ønskes.</div>`}
    <div class="kpis">
      <div class="kpi"><div class="l">Tjekket i Prowlarr</div><div class="v">${FI.checked}</div><div class="s">titler husket</div></div>
      <div class="kpi"><div class="l">Kan skaffes</div><div class="v">${FI.found}</div><div class="s">af de tjekkede</div></div>
      <div class="kpi"><div class="l">Fra hentet til klar</div><div class="v">${fiDur(FI.post.dansk)} / ${fiDur(FI.post.oversat)}</div><div class="s">med danske tekster / skal oversættes · ${FI.post.n_dansk >= 3 ? "lært af " + FI.post.n_dansk : "fra indstillingerne"} / ${FI.post.n_oversat >= 3 ? "lært af " + FI.post.n_oversat : "fra indstillingerne"}</div></div>
      <div class="kpi"><div class="l">Faktisk tid til Plex</div><div class="v">${fiDur(FI.avg_real)}</div><div class="s">typisk (midterværdi af ${FI.n_real} ønsker)</div></div>
    </div>
    ${FI.forslag && FI.forslag.customers != null ? `<div class="card"><h2>"Fordi du så …" – forslag</h2><p class="small">Ud fra det, kunden selv har set (Tautulli). Kun kendte titler, der hverken ligger i Plex eller kommer af sig selv – og kun dem, Prowlarr har fundet, vises i guiden.</p>
      <div class="kpis"><div class="kpi"><div class="l">Kunder med forslag</div><div class="v">${FI.forslag.customers}</div></div>
      <div class="kpi"><div class="l">Forskellige forslag</div><div class="v">${FI.forslag.suggestions}</div></div>
      <div class="kpi"><div class="l">Tjekket / kan skaffes</div><div class="v">${FI.forslag.checked} / ${FI.forslag.found}</div></div>
      <div class="kpi"><div class="l">Tjek seneste time</div><div class="v">${FI.forslag.checks_last_hour}</div><div class="s">må lave ${FI.forslag.budget_now} mere nu</div></div></div>
      <div class="small">${FI.forslag.last_run ? "Senest beregnet: " + lt(FI.forslag.last_run) : "Ikke beregnet endnu"}${FI.forslag.last_check ? " · senest tjekket: " + lt(FI.forslag.last_check) : ""}${FI.forslag.last_err ? " · fejl: " + esc(FI.forslag.last_err) : ""}</div></div>` : ""}
    <div class="card"><h2>Indstillinger</h2>
      <label class="row" style="gap:8px;margin-bottom:10px"><input type="checkbox" id="fi_forslag_on" ${s.forslag_on !== false ? "checked" : ""}> Vis "Fordi du så …" i guiden</label>
      <label class="row" style="gap:8px;margin-bottom:10px"><input type="checkbox" id="fi_open" ${s.open ? "checked" : ""}> Vis Find og ønsk i guiden</label>
      <div class="grid">${FI_FIELDS.map(([k, l, h]) => `<div class="field"><label for="fi_${k}">${esc(l)}</label>
        <input type="${k === "auto_langs" ? "text" : "number"}" id="fi_${k}" value="${esc(s[k])}" min="0">${h ? `<div class="small">${esc(h)}</div>` : ""}</div>`).join("")}</div>
      <div class="field" style="margin-top:10px"><label for="fi_forslag_foerst">Tjek forslag først for (kunder)</label>
        <textarea id="fi_forslag_foerst" rows="5" placeholder="Ét navn pr. linje – præcis som på kundekortet" style="width:100%">${esc(s.forslag_foerst || "")}</textarea>
        <div class="small">Deres forslag beregnes igen med det samme, når listen gemmes, og tjekkes i Prowlarr før alle andres.${FI.forslag && FI.forslag.first ? ` Nu: ${FI.forslag.first.customers} kunder, ${FI.forslag.first.waiting} titler venter på tjek.` + (FI.forslag.first.unknown.length ? ` <span style="color:var(--warn)">Ukendte navne: ${esc(FI.forslag.first.unknown.join(", "))}</span>` : "") : ""}</div></div>
      <div class="btns" style="justify-content:flex-start;margin-top:10px"><button class="b pri" onclick="fiSave()">Gem indstillinger</button>
        <button class="b" onclick="fiForget()">Glem alle Prowlarr-svar</button></div>
      <p class="small">"Glem alle Prowlarr-svar" får Fangarr til at søge igen næste gang, en kunde åbner en titel. Brug det fx efter en ny tracker.</p></div>
    <div class="card" style="padding:0;overflow-x:auto"><table>
      <thead><tr><th>Ønsket</th><th>Kunde</th><th>Titel</th><th class="num">Skøn</th><th class="num">Faktisk</th></tr></thead>
      <tbody>${FI.wishes.length ? FI.wishes.map(w => `<tr><td>${lt(w.created)}</td><td>${esc(w.customer || "")}</td><td>${esc(w.title || "")}</td>
        <td class="num">${fiDur(w.est)}</td><td class="num">${w.real != null ? fiDur(w.real) : "<span class='small'>på vej</span>"}</td></tr>`).join("")
        : `<tr><td colspan="5" class="empty">Ingen ønsker fra guiden endnu.</td></tr>`}</tbody></table></div>`;
}
async function fiSave() {
  const b = {open: $("fi_open").checked, forslag_on: $("fi_forslag_on").checked};
  FI_FIELDS.forEach(([k]) => { b[k] = $("fi_" + k).value; });
  b.forslag_foerst = $("fi_forslag_foerst").value;
  try { await api("/api/find/settings", {method: "PUT", body: JSON.stringify(b)}); toast("Gemt"); fiLoad(); } catch (e) { toast(e.message, true); }
}
async function fiForget() {
  if (!confirm("Glem alle Prowlarr-svar? Titlerne søges igen, når kunderne åbner dem.")) return;
  try { await api("/api/find/glem", {method: "POST"}); toast("Glemt"); fiLoad(); } catch (e) { toast(e.message, true); }
}
