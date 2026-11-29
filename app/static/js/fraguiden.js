// Kunder › Fra guiden (2.7.0): henvisninger, fejl og ønsker til abonnementet, som kunderne sender fra Min konto i guiden.
// Fangarr ændrer intet selv – Jesper skriver til vennen, fejlsøger eller retter kundekortet og sætter status.
let FG = null, FGF = "aabne";
const FG_FILTERS = [["aabne", "Nye"], ["ven", "Henvisninger"], ["fejl", "Fejl"], ["aendring", "Ønsker"], ["alle", "Alle"]];
async function loadFg() {
  const kind = ["ven", "fejl", "aendring"].includes(FGF) ? FGF : "";
  try { FG = await api(`/api/fraguiden?vis=${FGF === "aabne" ? "aabne" : "alle"}&kind=${kind}`); }
  catch (e) { $("fgList").innerHTML = `<div class="warn">${esc(e.message)}</div>`; return; }
  renderFg();
}
function fgPick(f) { FGF = f; loadFg(); }
function fgContact(d) {
  if (!d.link) return "";
  const icon = {fb: "Facebook", sms: "SMS", tg: "Telegram"}[d.method] || "";
  return `<a class="b sm" href="${esc(d.link)}" target="_blank" rel="noopener" title="${d.method === "sms" ? "Åbner en ny SMS på telefonen" : "Åbner profilen"}">${esc(icon)}: ${esc(d.show || d.link)}</a>` +
    (d.method === "sms" ? ` <button class="b sm" onclick="sCopyNow('${esc(d.show).replace(/ /g, "")}');toast('Nummeret er kopieret')">Kopiér nummer</button>` : "");
}
function renderFg() {
  const n = FG.new || {};
  $("fgPills").innerHTML = FG_FILTERS.map(([k, l]) => {
    const c = k === "aabne" ? (n.ven || 0) + (n.fejl || 0) + (n.aendring || 0) : n[k] || 0;
    return `<button class="${FGF === k ? "on" : ""}" onclick="fgPick('${k}')">${l}${k !== "alle" ? `<span>${c}</span>` : ""}</button>`;
  }).join("");
  if (!FG.items.length) { $("fgList").innerHTML = `<div class="empty">${FGF === "aabne" ? "Ingen nye beskeder fra guiden." : "Intet endnu."}</div>`; return; }
  $("fgList").innerHTML = FG.items.map(x => {
    const d = x.data, isNew = x.status === "ny";
    let head = "", body = "", btns = "";
    if (x.kind === "ven") {
      head = `🤝 <b>${esc(x.customer)}</b> henviste <b>${esc(d.name)}</b>`;
      body = `<div style="margin:8px 0">${fgContact(d)}</div>${d.note ? `<div class="small">“${esc(d.note)}”</div>` : ""}<div class="small">Kunden har bekræftet, at vennen ved, at I skriver.</div>`;
      if (x.status !== "kunde") btns += FG.referral ? `<button class="b pri sm" onclick="fgNewCustomer(${x.id})">Opret som ny kunde</button>` : `<span class="small">Henvisning er slået fra under Kunder › Indstillinger.</span>`;
      if (x.new_cid) btns += `<button class="b sm" onclick="go('cust','liste');kOpen(${x.new_cid})">Den nye kunde</button>`;
    } else if (x.kind === "fejl") {
      head = `🛠 <b>${esc(x.customer)}</b> – ${esc(x.what_da)}${d.title ? `: <b>${esc(d.title)}</b>` : ""} <span class="small">(${esc(x.device_da.toLowerCase())})</span>`;
      body = `<div style="margin:6px 0">“${esc(d.text)}”</div>`;
      btns += `<button class="b pri sm" onclick="fsOpen(${x.customer_id}, ${esc(JSON.stringify(d.title || ""))})">Fejlsøg</button>`;
    } else {
      head = `📝 <b>${esc(x.customer)}</b> ønsker: <b>${esc(d.label)}</b>`;
      body = d.text ? `<div style="margin:6px 0">“${esc(d.text)}”</div>` : "";
    }
    if (x.kind !== "ven" || x.customer_id) btns += `<button class="b sm" onclick="go('cust','liste');kOpen(${x.customer_id})">Kundekort</button>`;
    const sel = `<select onchange="fgSet(${x.id}, this.value)" aria-label="Status" style="width:auto;min-width:150px;flex:none">${x.statuses.map(([k, l]) => `<option value="${k}" ${k === x.status ? "selected" : ""}>${esc(l)}</option>`).join("")}</select>`;
    return `<div class="card" style="${isNew ? "border-color:var(--accent-line)" : ""}">
      <div class="row" style="justify-content:space-between;align-items:flex-start;gap:10px"><div>${head}<div class="small">${esc(x.kind_da)} · ${lt(x.created)}${x.handled_at ? ` · ${esc(x.status_da.toLowerCase())} ${lt(x.handled_at)}` : ""}</div></div>${sel}</div>
      ${body}
      <div class="field" style="margin-top:8px"><label for="fgr${x.id}">Kort svar til kunden (vises i Min konto, valgfrit)</label>
        <div style="display:flex;gap:6px"><input type="text" id="fgr${x.id}" maxlength="300" value="${esc(x.reply)}" placeholder="${{ven: "fx Tak – Per er blevet kunde", fejl: "fx Det er rettet nu – prøv igen", aendring: "fx Vi har stoppet din IPTV fra 1. januar"}[x.kind]}">
        <button class="b sm" onclick="fgSet(${x.id})">Gem svar</button></div></div>
      <div class="row" style="margin-top:8px;gap:6px">${btns}</div></div>`;
  }).join("");
}
async function fgSet(id, status) {
  const body = {reply: ($("fgr" + id) || {}).value || ""};
  if (status) body.status = status;
  try { await api(`/api/fraguiden/${id}`, {method: "POST", body: JSON.stringify(body)}); toast(status ? "Status gemt" : "Svaret er gemt"); loadFg(); loadHome(); }
  catch (e) { toast(e.message, true); }
}
function fgNewCustomer(id) {
  const x = FG.items.find(i => i.id === id); if (!x) return;
  const d = x.data, pre = {name: d.name, referred_by: x.customer_id, fg_id: id, notes: `Henvist af ${x.customer} via guiden.` + (d.note ? ` “${d.note}”` : "")};
  if (d.method === "sms") Object.assign(pre, {contact: "SMS", phone: (d.link || "").replace(/^sms:/, "")});
  if (d.method === "tg") Object.assign(pre, {contact: "TG", tg: d.show});
  if (d.method === "fb") Object.assign(pre, {contact: "FB", fb: (d.link || "").replace(/^https:\/\/[^/]+\//, "").replace(/^profile\.php\?id=/, "")});
  nkStart(pre);
}
