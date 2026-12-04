// Guide › Forside (3.4.0): hylderne på guidens forside – Jesper laver dem selv.
let HY = null, HYP = null;
const HY_VIEW = {row: "Vandret række", list: "Fold-ud liste"};
const HY_HEAD = {text: "Tekst", icon: "Kun ikon", both: "Ikon + tekst"};
const HY_SHOW = {both: "I Plex og kan ønskes (Plex øverst)", plex: "Kun titler i Plex", wish: "Kun titler, der kan ønskes"};
const HY_SORT = {list: "Kildens rækkefølge (MDBList: nyeste på listen først)", random: "Tilfældig (ny hver dag)", new: "Nyeste først (efter udgivelsesdato)"};
const HY_WHO = {all: "Alle", points: "Kunder med Stream-point", family: "Kun familie (Egen)"};
const HY_ICON = {film: "Film", tv: "Tv/serie", jul: "Jul", stjerne: "Stjerne", hjerte: "Hjerte", flag: "Dansk", spoegelse: "Gyser",
  latter: "Komedie", raket: "Sci-fi", pokal: "Prisvinder", barn: "Børn", dokumentar: "Dokumentar", musik: "Musik", sport: "Sport", lyn: "Action", blad: "Drama"};

async function hyLoad() {
  try { HY = await api("/api/hylder"); } catch (e) { $("hyBody").innerHTML = `<div class="warn">${esc(e.message)}</div>`; return; }
  hyRender();
}
function hyStats(s) {
  if (!s) return "";
  return `${s.total} titler · ${s.plex} i Plex · ${s.kan} kan ønskes${s.andet ? ` · ${s.andet} på vej/udkommer` : ""}`;
}
function hyRender() {
  const L = HY.shelves;
  const warn = HY.mdblist_key ? "" : `<div class="warn" style="margin-bottom:12px">MDBList-nøglen mangler. Tilføj linjen <code>MDBLIST_APIKEY=…</code> i <code>/opt/fangarr/fangarr.env</code> (samme nøgle som Agregarr bruger), og genstart Fangarr. Hylder med MDBList-lister kan ikke hentes før.</div>`;
  $("hyBody").innerHTML = warn + `
    <div class="row" style="justify-content:space-between;margin-bottom:10px"><p class="small" style="margin:0">Rækkefølgen her er rækkefølgen på forsiden. Kunderne kan selv slå hylder fra og flytte dem i guiden (Tilpas). "Ny bruger" og "ønsker på vej" står altid øverst.</p>
      <button class="b pri" onclick="hyEdit()">+ Ny hylde</button></div>
    <div class="card" style="padding:0;overflow-x:auto"><table>
      <thead><tr><th></th><th>Hylde</th><th class="hs">Kilde</th><th>Visning</th><th class="hs">Overskrift</th><th class="hs">Vises for</th><th>Aktiv</th><th></th></tr></thead>
      <tbody>${L.length ? L.map((x, i) => `<tr${x.enabled ? "" : ' style="opacity:.55"'}>
        <td style="white-space:nowrap"><button class="b sm" aria-label="Flyt op" ${i ? "" : "disabled"} onclick="hyMove(${i},-1)">↑</button> <button class="b sm" aria-label="Flyt ned" ${i < L.length - 1 ? "" : "disabled"} onclick="hyMove(${i},1)">↓</button></td>
        <td><b>${esc(x.name)}</b><div class="small">${esc(hyStats(x.stats))}${x.err ? ` <span style="color:var(--bad)">· ${esc(x.err)}</span>` : ""}${x.date_from || x.date_to ? ` · ${esc(x.date_from || "…")}–${esc(x.date_to || "…")}` : ""}</div></td>
        <td class="small hs">${esc(x.source_name)}</td><td class="small">${HY_VIEW[x.view] || x.view}</td>
        <td class="small hs">${HY_HEAD[x.head]}${x.head !== "text" ? ` · ${x.icon === "upload" ? "eget ikon" : HY_ICON[x.icon] || x.icon}` : ""}</td>
        <td class="small hs">${HY_WHO[x.who] || x.who}</td><td>${x.enabled ? "Ja" : "Nej"}</td>
        <td style="white-space:nowrap"><button class="b sm" onclick="hyEdit(${x.id})">Ret</button>${["forslag_plex","forslag","serie","fs","actor","klassik"].includes(x.source) ? "" : ` <button class="b sm" onclick="hyRefresh(${x.id})">Hent igen</button>`}</td></tr>`).join("")
        : '<tr><td colspan="8" class="empty">Ingen hylder endnu.</td></tr>'}</tbody></table></div>
    <p class="small" style="margin-top:10px">Fælles hylder (MDBList, Plex, håndplukkede) hentes igen hver nat kl. 2, og deres status (i Plex, på vej …) opdateres hver 3. time. Automatiske hylder følger kundens forslag (hver nat kl. 1). Skriv <code>{titel}</code> i navnet på en automatisk hylde for at få én række pr. titel, kunden har set (fx "Fordi du så {titel}").</p>`;
}
async function hyMove(i, d) {
  const ids = HY.shelves.map(x => x.id); [ids[i], ids[i + d]] = [ids[i + d], ids[i]];
  try { await api("/api/hylder/order", {method: "POST", body: JSON.stringify({ids})}); hyLoad(); } catch (e) { toast(e.message, true); }
}
async function hyRefresh(id) {
  toast("Henter titlerne …");
  try { const r = await api(`/api/hylder/${id}/refresh`, {method: "POST"}); toast(hyStats(r.stats)); hyLoad(); } catch (e) { toast(e.message, true); }
}
async function hyEdit(id) {
  if (!HYP) { try { HYP = await api("/api/hylder/plex"); } catch (e) { HYP = {collections: []}; } }
  const x = id ? HY.shelves.find(s => s.id === id) : {source: "mdblist", view: "row", head: "text", icon: "film", show: "both", sort: "list", who: "all", max_items: 20, enabled: true, plex_first: true};
  const cols = (HYP.collections || []).map(c => [c.key, `${c.library} › ${c.title} (${c.count})`]);
  const fields = [
    {k: "name", label: "Navn på hylden", type: "text", ph: "fx Gyserklassikere", hint: "Står som overskrift (også når overskriften kun er et ikon – så læses navnet op for blinde)."},
    {k: "source", label: "Hvor kommer titlerne fra?", type: "select", options: Object.entries(HY.sources)},
    {k: "param", label: "MDBList-adresser, antal dage eller titler", type: "textarea",
      hint: "MDBList: adressen på listen, fx https://mdblist.com/lists/brugernavn/listenavn – flere lister (fx én med film og én med serier): én adresse pr. linje, højst 6; titlerne flettes efter den dato, de er lagt på listen (nyeste først) · Nyt på Stream365: antal dage (fx 7) · Håndplukkede: én titel pr. linje – adressen fra themoviedb.org eller film:123 / serie:123 · Automatiske hylder: tom."},
    {k: "coll", label: "Samling i Plex (kun når kilden er en samling i Plex)", type: "select", options: [["", "– vælg –"], ...cols]},
    {k: "view", label: "Visning", type: "select", options: Object.entries(HY_VIEW)},
    {k: "head", label: "Overskrift", type: "select", options: Object.entries(HY_HEAD)},
    {k: "icon", label: "Ikon (når overskriften har ikon)", type: "select", options: [...Object.entries(HY_ICON), ["upload", "Eget ikon (upload nedenfor)"]]},
    {k: "show", label: "Hvilke titler vises", type: "select", options: Object.entries(HY_SHOW), hint: "Titler, der ikke kan skaffes eller ikke er udkommet, vises med deres status – de skjules ikke."},
    {k: "sort", label: "Rækkefølge", type: "select", options: Object.entries(HY_SORT)},
    {k: "plex_first", label: "Titler, der ligger i Plex, står forrest", type: "check", hint: "Slå fra, hvis rækkefølgen skal gælde uanset Plex – fx en liste med de senest tilføjede film, hvor nogle ligger i Plex og andre kan ønskes. Gælder ikke de automatiske hylder."},
    {k: "max_items", label: "Højst antal titler (4–60)", type: "int"},
    {k: "who", label: "Vises for", type: "select", options: Object.entries(HY_WHO)},
    {k: "date_from", label: "Aktiv fra (tom = altid)", type: "date"}, {k: "date_to", label: "Aktiv til (tom = altid)", type: "date"},
    {k: "enabled", label: "Vis hylden", type: "check"}];
  kForm(id ? "Ret hylde" : "Ny hylde", fields, {...x, coll: x.source === "plex_samling" ? x.param : ""}, async v => {
    const b = {...v, id: id || 0};
    if (v.source === "plex_samling") b.param = v.coll;
    const f = $("hyIcon") && $("hyIcon").files[0];
    if (f) { if (f.size > 120000) throw new Error("Ikonet er for stort – højst 120 kB."); b.icon_img = await new Promise((ok, no) => { const r = new FileReader(); r.onload = () => ok(r.result); r.onerror = no; r.readAsDataURL(f); }); }
    const r = await api("/api/hylder", {method: "POST", body: JSON.stringify(b)});
    toast((r.error ? "Gemt – men: " + r.error : (r.stats ? "Gemt · " + hyStats(r.stats) : "Gemt")) + (r.info ? " · " + r.info : ""), !!r.error);
    hyLoad();
  }, id ? "Gem" : "Opret");
  $("edBody").insertAdjacentHTML("beforeend", `<div class="field"><label for="hyIcon">Eget ikon (PNG eller WebP, højst 120 kB) – firkantet: 256 × 256 px · bredt logo: op til 4:1, mindst 132 px højt, fx 528 × 132 px. bedst 264 px højt eller mere, så det står skarpt. Et bredt logo står direkte på guidens baggrund uden ramme: brug gennemsigtig baggrund (WebP eller PNG – ikke JPEG), og farver der kan ses på både sort og brun. Fangarr skærer selv gennemsigtig luft væk, så alle brede logoer får samme højde i guiden. Er logoet lavet på ensfarvet sort baggrund, gør Fangarr selv baggrunden gennemsigtig – brug ikke sorte eller meget mørke farver i selve logoet, de bliver også gennemsigtige${x.icon_img ? " – der er et gemt ikon" : ""}</label><input type="file" id="hyIcon" accept="image/png,image/jpeg,image/webp"></div>` +
    (id ? `<div class="row" style="margin-top:8px"><button class="b danger" type="button" onclick="hyDelete(${id})">Slet hylden</button></div>` : ""));
}
async function hyDelete(id) {
  if (!confirm("Slet hylden? Kunderne ser den ikke længere. Det kan ikke fortrydes.")) return;
  try { await api("/api/hylder/" + id, {method: "DELETE"}); edlg.close(); toast("Hylden er slettet"); hyLoad(); } catch (e) { toast(e.message, true); }
}
