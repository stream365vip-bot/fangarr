"""Buddy i guiden – profiler og "Hvem ser?" (Fangarr 3.25.0, trin C1a) og "Hvad syntes du?" (3.26.0–3.27.0, trin C1b: har set og smag i ét tryk).

Vises kun for konti, hvor Buddy er slået til i Fangarr – alle andre får {"on": false}, og scriptet gør ingenting.
Hvilken profil der er valgt, huskes i kundens browser (localStorage) og sendes med som "pid"; Fangarr kontrollerer hver gang,
at profilen hører til den konto, der er logget ind. Alt kører i shadow DOM, så guidens egen CSS ikke påvirkes."""

BUDDY_JS = r"""(function(){
if(window.S365Profil)return;
// 3.48.0: telefonens tilbage-gestus (og browserens tilbage-knap) lukker det øverste vindue i guiden i stedet for at forlade siden.
// Hvert åbent vindue lægger ét trin i browserens historik; fælles for søgevinduet og Buddys vindue, så det øverste lukker først.
var BK=window.__s365bk||(window.__s365bk=(function(){var st=[],skip=0;
function trin(){try{history.pushState({s365:1},"");}catch(e){}}
// 3.61.1: et vindue med flere trin (søgning → titelkort) lægger nu ét trin i historikken for hvert skridt, mens kunden trykker.
// Før blev trinnet lagt på igen, mens kunden gik tilbage – det springer browseren over, så det næste "tilbage" lukkede hele appen (Jespers video 12. dec.).
window.addEventListener("popstate",function(){if(skip>0){skip--;return;}var f=st.pop();if(!f)return;var r=false;try{r=f();}catch(e){}if(r==="bliv"){st.push(f);trin();}});
function antal(f){var n=0;for(var i=0;i<st.length;i++)if(st[i]===f)n++;return n;}
return{on:function(f){if(st.indexOf(f)>=0)return;st.push(f);trin();},dyb:function(f){st.push(f);trin();},har:antal,
off:function(f){var n=antal(f);if(!n)return;st=st.filter(function(x){return x!==f;});skip++;try{history.go(-n);}catch(e){skip--;}}};})());
// Tilbage gør det samme som Escape: lukker gennemgangen eller vinduet – men ikke "Hvem ser?", når der endnu ikke er valgt en profil.
function bkBuddy(){if(!host||host.style.display==="none")return false;try{root.dispatchEvent(new KeyboardEvent("keydown",{key:"Escape"}));}catch(e){}return host.style.display!=="none"?"bliv":false;}
window.S365Profil={pid:null,navn:""};
var FT="Outfit,'DM Sans',system-ui,sans-serif",FB="'DM Sans',system-ui,-apple-system,'Segoe UI',Roboto,sans-serif",KEY="s365profil";
function esc(v){return String(v==null?"":v).replace(/[&<>"']/g,function(c){return{"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c];});}
// 3.60.0: admin-koden. Når koden er tastet, husker enheden et bevis i 30 dage – det følger med hvert kald, der hører admin til.
var AKEY="s365adm",ADMM="";
function admLaes(){try{return localStorage.getItem(AKEY)||ADMM||"";}catch(e){return ADMM||"";}}
function admSkriv(v){ADMM=v||"";try{if(v)localStorage.setItem(AKEY,v);else localStorage.removeItem(AKEY);}catch(e){}}
// 3.60.1: en almindelig profil kan også have en kode. Beviset huskes kun for den profil, der er valgt på enheden.
var PKEY="s365pk",PKM=null;
function pkLaes(pid){var v=PKM;try{v=JSON.parse(localStorage.getItem(PKEY)||"null")||PKM;}catch(e){}return v&&v.pid===pid&&v.t?v.t:"";}
function pkSkriv(pid,t){PKM=pid&&t?{pid:pid,t:t}:null;try{if(PKM)localStorage.setItem(PKEY,JSON.stringify(PKM));else localStorage.removeItem(PKEY);}catch(e){}}
function api(b){b=b||{};var ad=admLaes();if(ad&&b.adm===undefined)b.adm=ad;return fetch("/api/find/profil",{method:"POST",credentials:"same-origin",headers:{"Content-Type":"application/json"},body:JSON.stringify(b)})
.then(function(r){return r.json().catch(function(){return{};}).then(function(j){if(!r.ok)throw new Error(typeof j.detail==="string"?j.detail:"Det kan ikke lade sig gøre lige nu.");return j;});});}
var MEM=null;
function laes(){try{var v=JSON.parse(localStorage.getItem(KEY)||"null");return v&&typeof v==="object"?v:MEM;}catch(e){return MEM;}}
function skriv(v){MEM=v;try{if(v)localStorage.setItem(KEY,JSON.stringify(v));else localStorage.removeItem(KEY);}catch(e){}}
var P=null,CUR=null,MODE="valg",FEJL="",SLET=0,host=null,root=null,chips=[];
var KODE={efter:"",id:0},NY={navn:"",oensk:0,koeb:false,loft:""},REDIG={},GODK=null,OKTXT="";
var COL=["#58D9AE","#F2B84B","#F7D58A","#F7C35F","#6FB7FF"];
function farve(p){return p.farve||(p.id?COL[(p.id-1)%COL.length]:"#A3ABA8");}
function adminLaast(){return !!(P&&P.kode&&!P.er_admin);}                                  // kontoen har en kode, og den er ikke tastet på denne enhed
function erAdminProfil(pid){var p=pid?find(pid):null;return !!(p&&p.master);}            // "Hele familien" kan vælges af alle – men ønsker og køb derfra kræver koden (afgøres i Fangarr)
function bogstav(n){return esc((String(n||"?").trim().charAt(0)||"?").toUpperCase());}
function find(pid){if(pid===0)return P.faelles;for(var i=0;i<P.profiler.length;i++)if(P.profiler[i].id===pid)return P.profiler[i];return null;}
function gyldig(c){if(!c||typeof c.pid!=="number")return false;if(!find(c.pid))return false;
if(Date.now()-(c.at||0)>(P.husk_dage||30)*864e5)return false;
if(P.forfra){var f=Date.parse(P.forfra);if(f&&(c.valgt||0)<f)return false;}
if(adminLaast()&&erAdminProfil(c.pid))return false;
var gp=c.pid?find(c.pid):null;if(gp&&gp.kode&&!gp.master&&!pkLaes(gp.id))return false;return true;}
function glemAdm(){admSkriv("");if(P)P.er_admin=false;}
function saet(p){if(!p.master)glemAdm();if(!pkLaes(p.id))pkSkriv(0);   // 3.60.1: skiftes der væk fra admin, glemmes beviset – så koden kræves, hver gang nogen skifter til admin
CUR={pid:p.id,navn:p.navn,valgt:Date.now(),at:Date.now()};skriv(CUR);meld();setTimeout(tjekSet,0);}
function meld(){var p=CUR&&find(CUR.pid);window.S365Profil.pid=p?p.id:null;window.S365Profil.navn=p?p.navn:"";tegnChips();if(!p||!p.id)fjernKort();
try{document.dispatchEvent(new CustomEvent("s365profil",{detail:{pid:window.S365Profil.pid,navn:window.S365Profil.navn}}));}catch(e){}}

var CSS=":host{all:initial}*{box-sizing:border-box}"+
".ov{position:fixed;inset:0;z-index:2147483200;background:var(--bg,#0B0C0E);display:flex;align-items:flex-start;justify-content:center;overflow-y:auto;font:16px/1.5 "+FB+";color:var(--fg,#F4F5F6);-webkit-font-smoothing:antialiased}"+
".bx{width:100%;max-width:460px;padding:max(28px,env(safe-area-inset-top)) 18px 32px;display:flex;flex-direction:column;gap:14px;margin:auto}"+
".ey{font-size:12px;letter-spacing:.14em;font-weight:700;color:var(--mint,#58D9AE)}h1{margin:0;font:700 30px/1.15 "+FT+"}p{margin:0;color:var(--muted,#A3ABA8);font-size:15px;line-height:1.5}"+
".li{display:flex;flex-direction:column;gap:10px;margin-top:6px}"+
".bx.bred{max-width:860px}.gtl{font-size:13px;margin:0}.gg{display:grid;grid-template-columns:repeat(auto-fill,minmax(104px,1fr));gap:12px 10px}"+
".gp{all:unset;box-sizing:border-box;cursor:pointer;display:flex;flex-direction:column;gap:3px;min-width:0;border-radius:12px}.gp[disabled]{opacity:.5;cursor:default}"+
".gpp{position:relative;display:block;width:100%;aspect-ratio:2/3;border-radius:10px;background:var(--surface-2,#1C1F24) center/cover no-repeat;border:2px solid transparent}"+
".gp.on .gpp{border-color:var(--mint,#58D9AE)}.gp.on .gpp:after{content:'';position:absolute;inset:0;border-radius:8px;background:rgba(11,12,14,.55)}"+
".gpc{position:absolute;z-index:1;right:6px;top:6px;display:none;place-items:center;width:30px;height:30px;border-radius:50%;background:var(--mint,#58D9AE);color:var(--mint-ink,#062219);font:800 18px/1 "+FB+"}.gp.on .gpc{display:grid}"+
".gp b{font:700 13.5px/1.25 "+FB+";color:var(--fg,#F4F5F6);display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden;overflow-wrap:anywhere}.gpm{font-size:12.5px;color:var(--muted,#A3ABA8)}"+
".gp:focus-visible .gpp{outline:2px solid var(--mint,#58D9AE);outline-offset:2px}"+
".gft{position:sticky;bottom:0;display:flex;flex-direction:column;gap:8px;margin:6px -18px -32px;padding:12px 18px max(16px,env(safe-area-inset-bottom));background:var(--bg,#0B0C0E);border-top:1px solid var(--line,#262A30)}.gfn{font-size:13px;text-align:center}"+
".gto{display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:6px 12px;padding:10px 14px;border-radius:14px;background:var(--surface,#15171B);border:1px solid var(--line,#262A30);font-size:15px}"+
".gtm{padding:18px 16px;border-radius:16px;background:var(--surface,#15171B);border:1px solid var(--line,#262A30)}.gtm b{font:700 18px/1.3 "+FT+"}.gtm p{margin-top:4px}"+
".pr{all:unset;box-sizing:border-box;cursor:pointer;display:flex;align-items:center;gap:14px;width:100%;min-height:68px;padding:10px 14px;border-radius:16px;background:var(--surface,#15171B);border:1px solid var(--line,#262A30)}"+
".pr:hover{border-color:var(--mint,#58D9AE)}.pr:focus-visible,.bt:focus-visible,.lk:focus-visible,input:focus-visible,.x:focus-visible{outline:2px solid var(--mint,#58D9AE);outline-offset:2px}"+
".pr.on{border-color:var(--mint,#58D9AE)}.av{flex:none;display:grid;place-items:center;width:46px;height:46px;border-radius:50%;font:700 20px/1 "+FT+";color:#0B0C0E}"+
".nm{display:flex;flex-direction:column;min-width:0}.nm b{font:700 18px/1.25 "+FT+";overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.nm span{font-size:14px;color:var(--muted,#A3ABA8)}"+
".ny .av{background:transparent;border:2px dashed var(--line,#3A3F47);color:var(--fg,#F4F5F6)}.ny.foer{border-color:var(--mint,#58D9AE)}.ny.foer .av{background:var(--mint,#58D9AE);border:0;color:var(--mint-ink,#062219)}"+
".sk{margin-top:10px;font-size:12px;letter-spacing:.14em;font-weight:700;color:var(--muted,#A3ABA8)}"+
".bt{all:unset;box-sizing:border-box;cursor:pointer;display:inline-flex;align-items:center;justify-content:center;min-height:48px;padding:0 20px;border-radius:999px;font:700 16px/1 "+FB+";background:var(--mint,#58D9AE);color:var(--mint-ink,#062219)}"+
".bt.sek{background:transparent;color:var(--fg,#F4F5F6);border:1px solid var(--line,#262A30)}.bt.sek.on{border-color:var(--mint,#58D9AE)}.bt.far{background:transparent;color:var(--coral,#FF8A80);border:1px solid var(--coral,#FF8A80)}.bt[disabled]{opacity:.5;cursor:default}"+
".rk{display:flex;gap:10px;flex-wrap:wrap}.lk{all:unset;cursor:pointer;font-size:15px;color:var(--muted,#A3ABA8);text-decoration:underline;text-underline-offset:3px;align-self:flex-start;padding:8px 0}"+
"label{font-size:15px;font-weight:700}input{all:unset;box-sizing:border-box;width:100%;min-height:52px;padding:0 16px;border-radius:14px;background:var(--surface,#15171B);border:1px solid var(--line,#262A30);font:500 18px/1.2 "+FB+";color:var(--fg,#F4F5F6)}"+
".fj{color:var(--coral,#FF8A80);font-size:15px}.no{font-size:14px;color:var(--muted,#A3ABA8);background:var(--surface,#15171B);border:1px solid var(--line,#262A30);border-radius:14px;padding:12px 14px}"+
".ffs{margin:14px 0 4px}.ffs>b{display:block;font:800 15px/1.3 "+FT+";margin-bottom:8px}.ffr{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:10px;max-width:420px}"+
".ffv{margin:0;font-size:14px;color:var(--muted,#A3ABA8)}"+
".ffc{all:unset;cursor:pointer;display:block;min-width:0}.ffc:focus-visible{outline:2px solid #58D9AE;outline-offset:3px;border-radius:12px}.ffp{display:block;aspect-ratio:2/3;border-radius:12px;background:var(--surface-2,#1C1F24) center/cover no-repeat}"+
".fft{display:block;font:700 13px/1.3 "+FB+";margin-top:6px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.ffm{display:block;font-size:12px;color:var(--muted,#A3ABA8);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}"+
".rb{display:flex;flex-direction:column;gap:8px}.rb>b{font:700 15px/1.3 "+FB+";margin-top:4px}.sg{display:flex;flex-direction:column;gap:6px}"+
".sgb{all:unset;box-sizing:border-box;cursor:pointer;display:flex;align-items:center;gap:10px;min-height:46px;padding:0 14px;border-radius:14px;border:1px solid var(--line,#262A30);font:500 15px/1.3 "+FB+";color:var(--fg,#F4F5F6)}"+
".sgb:before{content:'';flex:none;width:18px;height:18px;border-radius:50%;border:2px solid var(--muted,#A3ABA8)}.sgb.on{border-color:var(--mint,#58D9AE);background:rgba(88,217,174,.1)}.sgb.on:before{border-color:var(--mint,#58D9AE);background:radial-gradient(var(--mint,#58D9AE) 45%,transparent 50%)}"+
".sgb:focus-visible{outline:2px solid var(--mint,#58D9AE);outline-offset:2px}.sg.to{flex-direction:row}.sg.to .sgb{flex:1}"+
".gk{display:flex;flex-direction:column;gap:8px;padding:14px;border-radius:16px;background:#17150F;border:1px solid #3A3320}.gk b{font:700 16px/1.3 "+FT+"}.gk span{font-size:14px;color:var(--muted,#A3ABA8)}"+
".ok{font-size:15px;color:var(--mint,#58D9AE)}.sn{display:flex;justify-content:space-between;gap:10px;padding:8px 0;border-bottom:1px solid var(--line,#262A30);font-size:14px}.sn span:last-child{flex:none;color:var(--muted,#A3ABA8)}"+
".pr .ad{font-size:12px;font-weight:700;letter-spacing:.06em;color:#D4A242}"+
".rd{display:flex;flex-direction:column;gap:10px;padding:14px;border-radius:16px;background:var(--surface,#15171B);border:1px solid var(--line,#262A30)}"+
".tc{display:flex;gap:14px;align-items:center;padding:12px;border-radius:18px;background:var(--surface,#15171B);border:1px solid var(--line,#262A30)}.po{flex:none;width:80px;height:120px;border-radius:10px;background:var(--surface-2,#1C1F24) center/cover no-repeat}"+
".tn{display:flex;flex-direction:column;gap:4px;min-width:0}.tn b{font:700 21px/1.2 "+FT+"}.tn span{font-size:15px;color:var(--muted,#A3ABA8)}.sv{display:flex;flex-direction:column;gap:8px}.sv .bt{width:100%;min-height:50px;font-size:17px}"+
".ch{display:flex;flex-wrap:wrap;gap:8px}.cp{all:unset;box-sizing:border-box;cursor:pointer;display:inline-flex;align-items:center;min-height:46px;padding:0 16px;border-radius:999px;border:1px solid var(--line,#262A30);font:700 15px/1 "+FB+";color:var(--fg,#F4F5F6)}"+
".cp[aria-pressed='true']{background:var(--coral,#FF8A80);border-color:var(--coral,#FF8A80);color:#0B0C0E}.cp:focus-visible{outline:2px solid var(--mint,#58D9AE);outline-offset:2px}"+
".pg{height:6px;border-radius:99px;background:var(--surface,#15171B);overflow:hidden}.pg i{display:block;height:100%;background:var(--mint,#58D9AE);border-radius:99px}.lr{display:flex;justify-content:space-between;gap:12px;flex-wrap:wrap}"+
".tp{display:flex;justify-content:space-between;align-items:flex-start;gap:12px}.x{all:unset;cursor:pointer;flex:none;width:44px;height:44px;border-radius:50%;display:grid;place-items:center;background:var(--surface,#15171B);color:var(--muted,#A3ABA8);font:400 24px/1 "+FB+"}";
var CHIP_CSS=":host{all:initial;display:inline-flex}*{box-sizing:border-box}"+
"button{all:unset;box-sizing:border-box;cursor:pointer;display:inline-flex;align-items:center;gap:8px;min-height:40px;padding:0 12px 0 5px;border-radius:999px;border:1px solid var(--line,#262A30);font:700 14px/1 "+FB+";color:var(--fg,#F4F5F6);white-space:nowrap;max-width:190px}"+
"button:hover{border-color:var(--mint,#58D9AE)}button:focus-visible{outline:2px solid var(--mint,#58D9AE);outline-offset:2px}"+
".av{flex:none;display:grid;place-items:center;width:30px;height:30px;border-radius:50%;font:700 14px/1 "+FT+";color:#0B0C0E}.n{overflow:hidden;text-overflow:ellipsis}"+
".full{width:100%;max-width:none;min-height:44px;justify-content:flex-start}@media(max-width:520px){button:not(.full){padding:0 5px}button:not(.full) .n{display:none}}";

function rk(p,sub){var on=CUR&&CUR.pid===p.id&&gyldig(CUR),ad=P.kode&&erAdminProfil(p.id);
return "<button type='button' class='pr"+(on?" on":"")+"' data-a='vaelg' data-id='"+p.id+"'><span class='av' style='background:"+farve(p)+"'>"+bogstav(p.navn)+"</span><span class='nm'><b>"+esc(p.navn)+"</b>"+(sub?"<span>"+esc(sub)+"</span>":"")+(ad?"<span class='ad'>ADMIN · KRÆVER KODE</span>":p.kode&&!p.master?"<span class='ad'>KRÆVER KODE</span>":"")+"</span></button>";}
function valgHtml(){var kan=gyldig(CUR),h="<div class='tp'><div><div class='ey'>BUDDY</div><h1>Hvem ser?</h1></div>"+(kan?"<button type='button' class='x' data-a='luk' aria-label='Luk'>×</button>":"")+"</div>"+
"<p>Vælg din profil, så får du forslag, der passer til dig.</p><div class='li'>";
P.profiler.forEach(function(p){h+=rk(p,CUR&&CUR.pid===p.id&&kan?"Valgt nu":"");});
if(P.profiler.length<P.max)h+="<button type='button' class='pr ny"+(P.profiler.length?"":" foer")+"' data-a='ny'><span class='av'>+</span><span class='nm'><b>Ny profil</b><span>"+(P.profiler.length?"Til en mere i husstanden":"Lav din egen – det tager ti sekunder")+"</span></span></button>";
h+="</div><div class='sk'>NÅR I SER SAMMEN</div><div class='li' style='margin-top:0'>"+rk(P.faelles,CUR&&CUR.pid===0&&kan?"Valgt nu":"Fælles forslag til alle")+"</div><div>"+(FEJL?"<div class='fj' role='alert'>"+esc(FEJL)+"</div>":"")+(P.venter?"<button type='button' class='bt sek' data-a='ret'>"+(P.venter===1?"1 ønske venter":P.venter+" ønsker venter")+" på godkendelse</button>":"")+(P.profiler.length?"<button type='button' class='lk' data-a='ret'>Ret profiler</button>":"");return h;}
function retBlok(v,pre){var h="<div class='rb'><b>Må ønske film og serier</b><div class='sg'>"+[[1,"Ja"],[2,"Ja, når admin har godkendt"],[0,"Nej"]].map(function(o){
return "<button type='button' class='sgb"+(v.oensk===o[0]?" on":"")+"' data-a='ro' data-id='"+pre+"' data-v='"+o[0]+"' aria-pressed='"+(v.oensk===o[0])+"'>"+o[1]+"</button>";}).join("")+"</div>";
if(v.oensk)h+="<b>Må købe point</b><div class='sg to'>"+[[1,"Ja"],[0,"Nej"]].map(function(o){return "<button type='button' class='sgb"+((v.koeb?1:0)===o[0]?" on":"")+"' data-a='rkb' data-id='"+pre+"' data-v='"+o[0]+"' aria-pressed='"+((v.koeb?1:0)===o[0])+"'>"+o[1]+"</button>";}).join("")+"</div>"+
"<label for='lf"+pre+"'>Loft for point pr. måned</label><input id='lf"+pre+"' inputmode='numeric' maxlength='6' placeholder='Intet loft' value='"+esc(v.loft==null?"":v.loft)+"' autocomplete='off'>";
return h+"</div>";}
function nyHtml(){var foerste=!P.profiler.length;return "<div class='ey'>BUDDY</div><h1>Ny profil</h1><p>"+(foerste?"Hvad skal jeg kalde dig? Et navn eller kælenavn er nok.":"Hvad skal profilen hedde, og hvad må den?")+"</p>"+
"<label for='pn'>Navn</label><input id='pn' maxlength='"+(P.navn_max||20)+"' autocomplete='off' autocapitalize='words' enterkeyhint='done' value='"+esc(NY.navn)+"'>"+
(foerste?"<div class='no'>Den første profil bliver admin. Admin må ønske, købe point og oprette profiler til resten af husstanden.</div>":retBlok(NY,0))+
(FEJL?"<div class='fj' role='alert'>"+esc(FEJL)+"</div>":"")+
"<div class='no'>Lige nu kan der kun laves profiler til voksne. Børneprofiler kommer senere.</div>"+
"<div class='rk'><button type='button' class='bt' data-a='opret'>Opret profil</button><button type='button' class='bt sek' data-a='tilbage'>Tilbage</button></div>";}
function kodeHtml(){var kp=KODE.profil?find(KODE.id):null;return "<div class='ey'>BUDDY</div><h1>"+(kp?"Kode til "+esc(kp.navn):"Admin-kode")+"</h1><p>Skriv koden på fire tal for at fortsætte.</p>"+
"<label for='pk'>Kode</label><input id='pk' type='password' inputmode='numeric' pattern='[0-9]*' maxlength='4' autocomplete='off' enterkeyhint='done'>"+
(FEJL?"<div class='fj' role='alert'>"+esc(FEJL)+"</div>":"")+
"<div class='rk'><button type='button' class='bt' data-a='kodeok'>Fortsæt</button><button type='button' class='bt sek' data-a='tilbage'>Tilbage</button></div>"+
"<div class='no'>"+(kp?"Har du glemt koden, kan admin vælge en ny under Ret profiler.":"Koden skal tastes, hver gang der skiftes til admin-profilen. Har du glemt den, så skriv til os – så nulstiller vi den.")+"</div>";}
function nykodeHtml(){var np=KODE.efter==="pkode"?find(KODE.id):null;return "<div class='ey'>BUDDY</div><h1>"+(np?"Kode til "+esc(np.navn):P.kode?"Skift admin-kode":"Vælg en admin-kode")+"</h1><p>"+(np?"Med en kode kan kun "+esc(np.navn)+" vælge sin profil.":"Koden beskytter admin-profilen, så kun du kan ønske uden grænser, købe point og rette profiler.")+"</p>"+
"<label for='k1'>Ny kode (fire tal)</label><input id='k1' type='password' inputmode='numeric' pattern='[0-9]*' maxlength='4' autocomplete='off'>"+
"<label for='k2'>Gentag koden</label><input id='k2' type='password' inputmode='numeric' pattern='[0-9]*' maxlength='4' autocomplete='off' enterkeyhint='done'>"+
(FEJL?"<div class='fj' role='alert'>"+esc(FEJL)+"</div>":"")+
"<div class='rk'><button type='button' class='bt' data-a='nykodeok'>Gem koden</button><button type='button' class='bt sek' data-a='tilbage'>Tilbage</button></div>"+
"<div class='no'>"+(np?"Koden skal tastes, hver gang der skiftes til profilen.":"Vælg en kode, de andre i husstanden ikke kender. Den skal tastes, hver gang der skiftes til admin-profilen.")+"</div>";}
function retDato(d){try{return new Date(d).toLocaleDateString("da-DK",{day:"numeric",month:"short"});}catch(e){return "";}}
function retHtml(){var h="<div class='ey'>BUDDY</div><h1>Ret profiler</h1><p>Skift navn, vælg hvad en profil må, eller slet den. \"Hele familien\" findes altid.</p>"+(FEJL?"<div class='fj' role='alert'>"+esc(FEJL)+"</div>":"")+(OKTXT?"<div class='ok' role='status'>"+esc(OKTXT)+"</div>":"");
if(GODK&&GODK.venter&&GODK.venter.length){h+="<div class='sk'>VENTER PÅ DIN GODKENDELSE</div>";GODK.venter.forEach(function(x){
h+="<div class='gk'><b>"+esc(x.title)+"</b><span>"+esc(x.navn)+" vil gerne ønske den"+(x.points!=null?" · "+x.points+" point":"")+" · "+esc(retDato(x.at))+"</span><div class='rk'><button type='button' class='bt' data-a='gja' data-id='"+x.id+"'>Godkend</button><button type='button' class='bt sek' data-a='gnej' data-id='"+x.id+"'>Afvis</button></div></div>";});}
P.profiler.forEach(function(p){h+="<div class='rd'>";
if(SLET===p.id)h+="<b>Slet "+esc(p.navn)+"?</b><p>Profilen og det, jeg har lært om den, forsvinder. Det kan ikke fortrydes.</p><div class='rk'><button type='button' class='bt far' data-a='slet2' data-id='"+p.id+"'>Ja, slet</button><button type='button' class='bt sek' data-a='behold'>Behold</button></div>";
else{h+="<label for='rn"+p.id+"'>Navn</label><input id='rn"+p.id+"' maxlength='"+(P.navn_max||20)+"' value='"+esc(p.navn)+"' autocomplete='off'><div class='rk'><button type='button' class='bt' data-a='gem' data-id='"+p.id+"'>Gem navn</button><button type='button' class='bt far' data-a='slet' data-id='"+p.id+"'>Slet</button></div>";
if(p.master)h+="<div class='no'>Admin – må ønske, købe point og rette profiler.</div>";
else{if(!REDIG[p.id])REDIG[p.id]={oensk:p.oensk,koeb:p.koeb,loft:p.loft==null?"":p.loft};h+=retBlok(REDIG[p.id],p.id)+"<div class='rk'><button type='button' class='bt sek' data-a='gemret' data-id='"+p.id+"'>Gem, hvad "+esc(p.navn)+" må</button></div>"+
"<div class='rb'><b>Kode til profilen</b><p>"+(p.kode?esc(p.navn)+" har en kode. Den skal tastes for at vælge profilen.":"Ingen kode. Alle i husstanden kan vælge profilen.")+"</p><div class='rk'><button type='button' class='bt sek' data-a='pkode' data-id='"+p.id+"'>"+(p.kode?"Skift kode":"Vælg kode")+"</button>"+(p.kode?"<button type='button' class='bt far' data-a='pkodefjern' data-id='"+p.id+"'>Fjern kode</button>":"")+"</div></div>";}}
h+="</div>";});
if(P.profiler.length)h+="<div class='rd'><b>Admin-kode</b><p>"+(P.kode?"Kontoen har en kode. Den skal tastes, hver gang der skiftes til admin-profilen.":"Der er ikke valgt en kode. Uden en kode kan alle i husstanden vælge admin-profilen.")+"</p><div class='rk'><button type='button' class='bt sek' data-a='skiftkode'>"+(P.kode?"Skift kode":"Vælg kode")+"</button></div></div>";
if(GODK&&GODK.seneste&&GODK.seneste.length){h+="<div class='sk'>SENESTE FRA PROFILERNE</div><div>";GODK.seneste.forEach(function(x){
h+="<div class='sn'><span><b>"+esc(x.navn)+"</b> "+esc(x.hvad)+" · "+esc(x.tekst)+"</span><span>"+(x.hvad==="ønskede"?x.points+" point":"+"+x.points+" point")+" · "+esc(retDato(x.at))+"</span></div>";});h+="</div>";}
return h+"<div class='rk'><button type='button' class='bt sek' data-a='tilbage'>Færdig</button></div>";}
function apiK(b){b=b||{};var ad=admLaes();if(ad)b.adm=ad;var m=null;if(P)P.profiler.forEach(function(p){if(p.master)m=p.id;});if(b.pid===undefined&&m)b.pid=m;
return fetch("/api/find/godk",{method:"POST",credentials:"same-origin",headers:{"Content-Type":"application/json"},body:JSON.stringify(b)}).then(function(r){return r.ok?r.json():null;}).catch(function(){return null;});}
function aabnRet(){MODE="ret";FEJL="";OKTXT="";SLET=0;REDIG={};tegn();apiK({}).then(function(j){if(j&&j.on){GODK=j;if(MODE==="ret")tegn();}});}
function huskFelter(){var i=root&&root.getElementById("pn");if(i)NY.navn=i.value;var l=root&&root.getElementById("lf0");if(l)NY.loft=l.value;
Object.keys(REDIG).forEach(function(k){var x=root&&root.getElementById("lf"+k);if(x)REDIG[k].loft=x.value;});}
function kraevKode(efter,id){KODE={efter:efter,id:id||0};MODE=P.kode?"kode":"nykode";FEJL="";tegn();}
function efterKode(){var e=KODE.efter,id=KODE.id;KODE={efter:"",id:0};FEJL="";
if(e==="vaelg"){var p=find(id);if(p){saet(p);luk();return;}MODE="valg";tegn();return;}
if(e==="ny"){MODE="ny";tegn();return;}
if(e==="opret"){MODE="ny";tegn();handl("opret");return;}
if(e==="gemret"){MODE="ret";tegn();handl("gemret",id);return;}
aabnRet();}
// ---- 3.26.0: Hvad har du selv set? Tautulli kender kun kontoen – profilen siger selv, hvad der er dens.
var S=null,KORT=null;
// 3.34.0: de tre første forslag på slutskærmen – måles som en af Buddys lister
function bh(l,hvad,k,id){if(!l)return;try{fetch("/api/find/buddyh",{method:"POST",credentials:"same-origin",headers:{"Content-Type":"application/json"},body:JSON.stringify({liste:l,hvad:hvad,type:k||undefined,id:id||undefined})}).catch(function(){});}catch(e){}}
function saetForslag(f){if(!S)return;var ny=f&&f.items&&f.items.length?f:null;if(ny&&(!S.forslag||S.forslag.liste!==ny.liste))bh(ny.liste,"synlig");S.forslag=ny;}
// 3.34.1: forslagene hentes for sig, og slutskærmen siger, at de er på vej – så ingen går, før de er der
function hentForslag(pid){apiS({pid:pid,hvad:"forslag"}).then(function(j){if(!S||S.pid!==pid)return;S.venter=false;saetForslag(j&&j.forslag);tegn();});}
function forslagHtml(){var f=S&&S.forslag;if(!f)return S&&S.venter?"<div class='ffs'><b>Dine første forslag</b><p class='ffv' role='status'>Finder dine første forslag …</p></div>":"";return "<div class='ffs'><b>Dine første forslag</b><div class='ffr'>"+f.items.map(function(x){
return "<button type='button' class='ffc' data-a='fs' data-id='"+(+x.id)+"' data-v='"+(x.type==="tv"?"tv":"movie")+"'><span class='ffp' style=\"background-image:url('"+esc(x.poster)+"')\"></span><span class='fft'>"+esc(x.title)+"</span><span class='ffm'>"+esc(x.sub||x.year||"")+"</span></button>";}).join("")+"</div></div>";}
function apiS(b){return fetch("/api/find/selvset",{method:"POST",credentials:"same-origin",headers:{"Content-Type":"application/json"},body:JSON.stringify(b||{})}).then(function(r){return r.ok?r.json():null;}).catch(function(){return null;});}
function dato(d){try{return new Date(d+"T12:00:00").toLocaleDateString("da-DK",{day:"numeric",month:"short"});}catch(e){return "";}}
function setHtml(){var n=S.t.length;
if(S.i>=n&&S.spm&&S.q===1)return "<div class='ey'>BUDDY · "+(S.ret?"RET DINE SVAR":"TO HURTIGE SPØRGSMÅL")+"</div><h1>Er der noget, du aldrig vil se?</h1><p>Vælg det, jeg aldrig skal foreslå dig – eller gå bare videre."+(S.ret?"":" Du kan altid rette det under Min konto.")+"</p>"+
"<div class='ch'>"+S.valg.map(function(o){return "<button type='button' class='cp' data-a='fv' data-v='"+esc(o.key)+"' aria-pressed='"+(S.fv[o.key]?"true":"false")+"'>"+esc(o.navn)+"</button>";}).join("")+"</div>"+
"<div class='rk'><button type='button' class='bt' data-a='q2'>Videre</button></div>";
if(S.i>=n&&S.spm&&S.q===2)return "<div class='ey'>BUDDY · SIDSTE SPØRGSMÅL</div><h1>Hvad foretrækker du?</h1><p>Så ved jeg, hvad jeg skal vise dig først.</p>"+
"<div class='sv'>"+[["film","Mest film"],["serier","Mest serier"],["begge","Begge dele"]].map(function(o){return "<button type='button' class='bt sek"+(S.form===o[0]?" on":"")+"' data-a='form' data-v='"+o[0]+"'>"+o[1]+(S.form===o[0]?" · valgt nu":"")+"</button>";}).join("")+"</div>";
if(S.i>=n)return "<div class='ey'>BUDDY</div><h1>Tak"+(CUR&&CUR.navn?", "+esc(CUR.navn):"")+"!</h1><p>"+(S.ja?"Jeg har gemt dine svar på "+S.ja+(S.ja===1?" titel":" titler")+". Du kan altid fortælle mig mere senere.":"Jeg har gemt dine svar. Du kan altid fortælle mig mere senere.")+"</p>"+
(S.laert?"<div class='no'><b style='display:block;color:var(--fg,#F4F5F6);margin-bottom:2px'>Det har jeg lært indtil nu</b>Indtil videre ser det ud til, at du er til "+esc(S.laert)+".</div>":"")+
forslagHtml()+
"<div class='rk'><button type='button' class='bt' data-a='setslut'>Til forsiden</button>"+(S.rest>0?"<button type='button' class='bt sek' data-a='setflere'>Fortsæt med "+Math.min(15,S.rest)+" mere</button>":"")+"</div>";
var x=S.t[S.i];
return "<div class='ey'>BUDDY · "+(S.i+1)+" AF "+n+"</div><h1>Hvad syntes du?</h1><div class='pg'><i style='width:"+Math.round(S.i/n*100)+"%'></i></div>"+
(S.i===0?"<p>Hjælp mig med at ramme din smag, så slipper du for at lede længe i aften. Det tager omkring et minut, og du kan altid stoppe undervejs.</p>"+(x.kendt?"<p>Her er nogle kendte titler. Har du ikke set en, så sig det.</p>":"<p>De her titler er set på kontoen. Har du ikke selv set en, så sig det – så blander jeg ikke de andres ind.</p>"):"")+
"<div class='tc'><span class='po' style=\"background-image:url('"+esc(x.poster)+"')\"></span><span class='tn'><b>"+esc(x.title)+"</b><span>"+esc([x.year,x.type==="tv"?"Serie":"Film"].filter(Boolean).join(" · "))+"</span>"+(x.set?"<span>Set "+esc(dato(x.set))+"</span>":"")+"</span></div>"+
"<div class='sv'><button type='button' class='bt sek' data-a='sv' data-v='elsker'>Elsker den</button><button type='button' class='bt sek' data-a='sv' data-v='kan_lide'>Kan lide den</button><button type='button' class='bt sek' data-a='sv' data-v='ikke_for_mig'>Ikke for mig</button><button type='button' class='bt sek' data-a='sv' data-v='ikke_set'>Har ikke set den</button></div>"+
"<div class='lr'><button type='button' class='lk' data-a='sv' data-v='ved_ikke'>Kan ikke huske det</button><button type='button' class='lk' data-a='setsenere'>Gør resten senere</button></div>";}
function setEnde(){if(S.spm){S.q=1;tegn();return;}S.venter=true;tegn();var sp=S.pid;apiS({pid:sp,hvad:"laert"}).then(function(j){if(j&&j.laert&&S){S.laert=j.laert;tegn();}});hentForslag(sp);}
function setLuk(faerdig){var pid=S&&S.pid;luk();MODE="valg";if(!pid)return;apiS({pid:pid,hvad:"slut",on:!!faerdig}).then(function(){tjekSet();});}
function tjekSet(){fjernKort();if(!CUR||!CUR.pid||!P||!find(CUR.pid))return;var pid=CUR.pid;
apiS({pid:pid}).then(function(j){if(!j||!j.on||!CUR||CUR.pid!==pid)return;S={t:j.titler||[],i:0,ja:0,pid:pid,faerdig:!!j.faerdig,rest:j.rest||0,spm:!!j.spm,valg:j.fravalg_valg||[],fv:{},q:0,laert:""};
if(j.vis&&(S.t.length||S.spm))setAaben();else if(j.kort&&(S.t.length||S.spm))kort(0);});}
function retSvar(){if(!CUR||!CUR.pid)return;var pid=CUR.pid;apiS({pid:pid,hvad:"ret"}).then(function(j){if(!j||!j.on||!j.fravalg_valg)return;var fv={};(j.fravalg||[]).forEach(function(k){fv[k]=true;});
S={t:[],i:0,ja:0,pid:pid,faerdig:true,rest:0,spm:true,valg:j.fravalg_valg,fv:fv,q:1,laert:"",ret:true,form:j.form||""};fjernKort();aaben("set");});}
function setAaben(){S.i=0;S.ja=0;if(!S.t.length&&S.spm)S.q=1;aaben("set");}
var KORT_CSS=":host{all:initial;display:block}*{box-sizing:border-box}.k{display:flex;align-items:center;gap:12px;flex-wrap:wrap;margin:14px 0 4px;padding:14px 16px;border-radius:16px;background:var(--surface,#15171B);border:1px solid var(--line,#262A30);font:15px/1.4 "+FB+";color:var(--fg,#F4F5F6)}"+
".t{flex:1;min-width:200px}.t b{display:block;font:700 17px/1.25 "+FT+"}.t span{color:var(--muted,#A3ABA8);font-size:14px}"+
"button{all:unset;box-sizing:border-box;cursor:pointer;display:inline-flex;align-items:center;min-height:44px;padding:0 18px;border-radius:999px;font:700 15px/1 "+FB+";background:var(--mint,#58D9AE);color:var(--mint-ink,#062219)}button.s{background:transparent;color:var(--muted,#A3ABA8);border:1px solid var(--line,#262A30)}button:focus-visible{outline:2px solid var(--mint,#58D9AE);outline-offset:2px}";
function fjernKort(){if(KORT&&KORT.parentNode)KORT.parentNode.removeChild(KORT);KORT=null;}
function kort(forsoeg){fjernKort();if(!S||(!S.t.length&&!S.spm))return;var bars=document.querySelectorAll("[data-s365-find-bar]"),anker=null;
for(var i=0;i<bars.length;i++)if(bars[i].shadowRoot&&bars[i].shadowRoot.getElementById("hi"))anker=bars[i];
if(!anker){if((forsoeg||0)<12)setTimeout(function(){if(!KORT)kort((forsoeg||0)+1);},500);return;}
var n=S.t.length,h=document.createElement("div");h.setAttribute("data-s365-set-kort","");var r=h.attachShadow?h.attachShadow({mode:"open"}):h;
r.innerHTML="<style>"+KORT_CSS+"</style><div class='k'><span class='t'><b>"+(n&&S.faerdig?(n===1?"1 ny titel er set på kontoen":n+" nye titler er set på kontoen"):"Hvad syntes du?")+"</b><span>"+(!n?"Jeg har to hurtige spørgsmål, så jeg kan ramme din smag.":S.faerdig?"Var det dig – og hvad syntes du?":"Jeg mangler dit svar på "+n+(n===1?" titel":" titler")+", så jeg kan ramme din smag.")+"</span></span><button type='button' data-a='ja'>Svar nu</button><button type='button' class='s' data-a='nej'>Ikke nu</button></div>";
r.addEventListener("click",function(e){var t=e.target;while(t&&t!==r&&t.tagName!=="BUTTON")t=t.parentNode;if(!t||t.tagName!=="BUTTON")return;if(t.getAttribute("data-a")==="ja"){fjernKort();setAaben();}else fjernKort();});
anker.parentNode.insertBefore(h,anker.nextSibling);KORT=h;}
// 3.41.0, Buddy trin S3: gennemgangen "Hvad har du selv set?" – 20 plakater ad gangen af det, kontoen har set. Et tryk vælger en plakat;
// "Resten har jeg ikke set" gemmer holdet (valgte = set af mig, resten = ikke set), "Spring over" ændrer intet. Intet gemmes, hvis skærmen bare lukkes.
var G=null;
function apiG(b){return fetch("/api/find/gennemgang",{method:"POST",credentials:"same-origin",headers:{"Content-Type":"application/json"},body:JSON.stringify(b)}).then(function(r){return r.json().catch(function(){return {};});});}
function genTag(j){if(!G)return;G.venter=false;if(j&&j.on){G.t=j.titler||[];G.rest=j.rest||0;G.ialt=j.i_alt||0;G.valgt={};if(j.gemt)G.sidst=j.gemt;if(j.fortrudt!==undefined)G.sidst=null;}else G.fejl="Det kan ikke lade sig gøre lige nu. Prøv igen om lidt.";tegn();
var f=root&&(root.querySelector(".gto button")||root.querySelector(".gp")||root.querySelector("[data-a=gl]"));if(f)try{f.focus({preventScroll:true});}catch(e){}try{root.querySelector(".ov").scrollTop=0;}catch(e){}}
function genHent(b){if(!G||G.venter)return;G.venter=true;G.fejl="";tegn();b.pid=G.pid;b.spring=G.spring;apiG(b).then(genTag).catch(function(){if(G){G.venter=false;G.fejl="Det kan ikke lade sig gøre lige nu. Prøv igen om lidt.";tegn();}});}
function genAaben(){if(!CUR||!CUR.pid||!P||!find(CUR.pid))return;G={pid:CUR.pid,t:[],valgt:{},rest:0,ialt:0,spring:[],sidst:null,venter:false,fejl:"",ny:true};aaben("gen");genHent({});}
function genNoegle(x){return x.type+":"+x.id;}
function genHtml(){var n=G.t.length,v=G.t.filter(function(x){return G.valgt[genNoegle(x)];}).length;
var h="<div class='tp'><div><div class='ey'>BUDDY</div><h1>Hvad har du selv set?</h1></div><button type='button' class='x' data-a='gl' aria-label='Luk'>×</button></div>"+
"<p>De her titler er set på kontoen. Tryk på dem, <b>du selv</b> har set – så foreslår jeg dig dem ikke. Resten kan jeg stadig foreslå dig.</p>";
if(G.sidst)h+="<div class='gto' role='status'><span>Gemt: "+G.sidst.sete+" set · "+G.sidst.ikke+" ikke set.</span><button type='button' class='lk' data-a='gf'>Fortryd</button></div>";
if(G.fejl)h+="<div class='fj' role='alert'>"+esc(G.fejl)+"</div>";
if(!n)return h+(G.venter?"<p role='status'>Henter titlerne …</p>":"<div class='gtm'><b>"+(G.spring.length||G.sidst?"Det var dem for nu.":"Jeg har ikke noget at spørge om lige nu.")+"</b><p>"+(G.spring.length?"Dem, du sprang over, spørger jeg om igen en anden gang.":G.sidst?"Tak – nu ved jeg bedre, hvad jeg kan foreslå dig.":"Der er ikke set noget på kontoen, som jeg er i tvivl om.")+"</p></div>")+"<div class='gft'><button type='button' class='bt' data-a='gl'>Til forsiden</button></div>";
h+="<p class='gtl'>"+n+" af "+G.ialt+(G.ialt===1?" titel":" titler")+"</p><div class='gg' role='group' aria-label='Titler, der er set på kontoen'>"+G.t.map(function(x){var on=!!G.valgt[genNoegle(x)];
return "<button type='button' class='gp"+(on?" on":"")+"' data-a='gp' data-v='"+esc(genNoegle(x))+"' aria-pressed='"+(on?"true":"false")+"'"+(G.venter?" disabled":"")+"><span class='gpp' style=\"background-image:url('"+esc(x.poster)+"')\"><span class='gpc' aria-hidden='true'>✓</span></span>"+
"<b>"+esc(x.title)+"</b><span class='gpm'>"+esc([x.year,x.type==="tv"?"Serie":"Film"].filter(Boolean).join(" · "))+"</span></button>";}).join("")+"</div>";
return h+"<div class='gft'><button type='button' class='bt' data-a='gg'"+(G.venter?" disabled":"")+">"+(v?"Gem "+v+" som set – resten har jeg ikke set":"Jeg har ikke set nogen af dem")+"</button>"+
"<button type='button' class='bt sek' data-a='gs'"+(G.venter?" disabled":"")+">Spring over</button><p class='gfn'>"+(v?v+" valgt. ":"")+"Spring over ændrer ingenting. Du kan fortryde lige efter, du har gemt.</p></div>";}
function genLuk(){G=null;luk();MODE="valg";}
function tegn(){if(!root)return;var bx=root.querySelector(".bx");bx.className=MODE==="gen"?"bx bred":"bx";try{root.querySelector(".ov").setAttribute("aria-label",MODE==="gen"?"Hvad har du selv set?":"Hvem ser?");}catch(e){}if(MODE==="gen"&&G){bx.innerHTML=genHtml();return;}
bx.innerHTML=MODE==="set"?setHtml():MODE==="ny"?nyHtml():MODE==="ret"?retHtml():MODE==="kode"?kodeHtml():MODE==="nykode"?nykodeHtml():valgHtml();
var i=MODE==="kode"?root.getElementById("pk"):MODE==="nykode"?root.getElementById("k1"):MODE==="ny"&&!NY.navn?root.getElementById("pn"):null;if(i){try{i.focus();}catch(e){}}}
function aaben(mode){MODE=mode||"valg";FEJL="";SLET=0;
if(!host){host=document.createElement("div");host.setAttribute("data-s365-profil","");root=host.attachShadow?host.attachShadow({mode:"open"}):host;
root.innerHTML="<style>"+CSS+"</style><div class='ov' role='dialog' aria-modal='true' aria-label='Hvem ser?'><div class='bx'></div></div>";
root.addEventListener("click",klik);root.addEventListener("keydown",function(e){if(e.key==="Enter"&&e.target&&e.target.id==="pn"){e.preventDefault();handl("opret");}
if(e.key==="Enter"&&e.target&&e.target.id==="pk"){e.preventDefault();handl("kodeok");}if(e.key==="Enter"&&e.target&&e.target.id==="k2"){e.preventDefault();handl("nykodeok");}
if(e.key==="Escape"&&MODE==="gen"){genLuk();return;}
if(e.key==="Escape"&&MODE==="set"){if(S&&S.ret){S=null;luk();MODE="valg";return;}setLuk(S&&S.i>=S.t.length&&!S.spm);return;}if(e.key==="Escape"&&gyldig(CUR))luk();});document.body.appendChild(host);}
host.style.display="";BK.on(bkBuddy);try{document.documentElement.style.overflow="hidden";}catch(e){}tegn();}
function luk(){var lp=CUR&&P&&CUR.pid?find(CUR.pid):null;if(!(lp&&lp.master))glemAdm();   // 3.60.1: kun admin-profilen beholder beviset
if(host)host.style.display="none";BK.off(bkBuddy);try{document.documentElement.style.overflow="";}catch(e){}
try{document.dispatchEvent(new CustomEvent("s365buddy"));}catch(e){}}
function tag(j){if(j&&j.on){P=j;FEJL=j.fejl||"";if(j.adm)admSkriv(j.adm);if(j.adm)P.er_admin=true;try{window.S365Profil.venter=j.venter||0;}catch(e){}}return j;}
function kald(b){return api(b).then(tag).catch(function(e){FEJL=e.message;return null;});}
function klik(e){var t=e.target;while(t&&t!==root&&!(t.getAttribute&&t.getAttribute("data-a")))t=t.parentNode;if(!t||t===root)return;handl(t.getAttribute("data-a"),+t.getAttribute("data-id"),t.getAttribute("data-v"));}
function t0(v){return v==null?"0":v;}
function handl(a,id,v){
if(MODE==="gen"&&G){if(a==="gl"){genLuk();return;}if(G.venter)return;
if(a==="gp"){G.valgt[v]=!G.valgt[v];var b=root.querySelector(".gp[data-v='"+v+"']");tegn();b=root.querySelector(".gp[data-v='"+v+"']");if(b)try{b.focus({preventScroll:true});}catch(e){}return;}
if(a==="gg"){var se=[],ik=[];G.t.forEach(function(x){(G.valgt[genNoegle(x)]?se:ik).push(genNoegle(x));});genHent({hvad:"svar",sete:se,ikke:ik});return;}
if(a==="gs"){G.t.forEach(function(x){G.spring.push(genNoegle(x));});G.sidst=null;genHent({});return;}
if(a==="gf"&&G.sidst){genHent({hvad:"fortryd",at:G.sidst.at});return;}
return;}
if(a==="sv"&&S&&S.i<S.t.length){var x=S.t[S.i];if(v!=="ved_ikke")S.ja++;apiS({pid:S.pid,hvad:"svar",type:x.type,id:x.id,svar:v});S.i++;if(S.i>=S.t.length)setEnde();else tegn();return;}
if(a==="fv"&&S){S.fv[v]=!S.fv[v];tegn();return;}
if(a==="q2"&&S){S.q=2;tegn();return;}
if(a==="form"&&S){var fl=Object.keys(S.fv).filter(function(k){return S.fv[k];});
if(S.ret){var rp=S.pid;S=null;luk();MODE="valg";apiS({pid:rp,hvad:"smag",fravalg:fl,form:v}).then(function(){try{document.dispatchEvent(new CustomEvent("s365buddy"));}catch(e){}});return;}
S.spm=false;S.q=0;S.venter=true;tegn();var sp=S.pid;apiS({pid:sp,hvad:"smag",fravalg:fl,form:v}).then(function(j){if(j&&j.laert&&S){S.laert=j.laert;tegn();}hentForslag(sp);});return;}
if(a==="setslut"){setLuk(true);return;}
if(a==="fs"&&S&&S.forslag){bh(S.forslag.liste,"aaben",v,id);setLuk(true);try{if(window.S365Find)window.S365Find.title(v,id);}catch(e){}return;}
if(a==="setflere"){var pid=S.pid,ja=S.ja;apiS({pid:pid,hvad:"slut",on:true}).then(function(){return apiS({pid:pid,hvad:"flere"});}).then(function(j){if(j&&j.on&&j.titler&&j.titler.length){S={t:j.titler,i:0,ja:ja,pid:pid,faerdig:true,rest:j.rest||0,spm:false,valg:[],fv:{},q:0,laert:""};tegn();}else setLuk(true);});return;}
if(a==="setsenere"){setLuk(false);return;}
if(a==="vaelg"){var p=find(id);if(!p)return;if(adminLaast()&&erAdminProfil(id)){kraevKode("vaelg",id);return;}
if(p.kode&&!p.master&&!pkLaes(p.id)){KODE={efter:"vaelg",id:id,profil:true};MODE="kode";FEJL="";tegn();return;}saet(p);luk();return;}
if(a==="luk"){luk();return;}
if(a==="ny"){NY={navn:"",oensk:0,koeb:false,loft:""};if(adminLaast()){kraevKode("ny");return;}MODE="ny";FEJL="";tegn();return;}
if(a==="ret"){if(adminLaast()){kraevKode("ret");return;}aabnRet();return;}
if(a==="tilbage"){var fra=MODE;MODE=(fra==="nykode"&&KODE.efter==="opret")?"ny":(fra==="nykode"&&(KODE.efter==="gemret"||KODE.efter==="skift"||KODE.efter==="pkode"))?"ret":"valg";KODE={efter:"",id:0};FEJL="";OKTXT="";SLET=0;if(CUR&&!find(CUR.pid)){CUR=null;skriv(null);meld();}tegn();return;}
if(a==="ro"||a==="rkb"){huskFelter();var rr=id?REDIG[id]:NY;if(!rr)return;if(a==="ro"){rr.oensk=+t0(v);if(!rr.oensk)rr.koeb=false;}else rr.koeb=v==="1";FEJL="";OKTXT="";tegn();return;}
if(a==="kodeok"){var ki=root.getElementById("pk"),kv=ki?ki.value:"";if(!/^[0-9]{4}$/.test(kv)){FEJL="Koden er fire tal.";tegn();return;}
if(KODE.profil){kald({hvad:"plaas",pid:KODE.id,kode:kv}).then(function(j){if(j&&j.pbevis&&!j.fejl){pkSkriv(KODE.id,j.pbevis);efterKode();return;}tegn();});return;}
kald({hvad:"laas",kode:kv}).then(function(j){if(j&&j.adm&&!j.fejl){efterKode();return;}tegn();});return;}
if(a==="nykodeok"){var k1=root.getElementById("k1"),k2=root.getElementById("k2"),n1=k1?k1.value:"",n2=k2?k2.value:"";
if(!/^[0-9]{4}$/.test(n1)){FEJL="Koden skal være fire tal.";tegn();return;}if(n1!==n2){FEJL="De to koder er ikke ens.";tegn();return;}
if(KODE.efter==="pkode"){var pk=KODE.id;kald({hvad:"pkode",pid:pk,ny:n1}).then(function(j){if(j&&j.laast){KODE={efter:"ret",id:0};MODE="kode";tegn();return;}if(j&&!j.fejl){KODE={efter:"",id:0};aabnRet();OKTXT="Koden er gemt.";tegn();return;}tegn();});return;}
kald({hvad:"kode",ny:n1}).then(function(j){if(j&&j.adm&&!j.fejl){if(KODE.efter==="skift"){KODE={efter:"",id:0};aabnRet();OKTXT="Koden er gemt.";tegn();return;}efterKode();return;}tegn();});return;}
if(a==="skiftkode"){KODE={efter:"skift",id:0};MODE="nykode";FEJL="";tegn();return;}
if(a==="pkode"){if(!P.kode){FEJL="Vælg først en admin-kode nederst på siden. Ellers kan alle fjerne profilens kode igen.";tegn();return;}KODE={efter:"pkode",id:id};MODE="nykode";FEJL="";tegn();return;}
if(a==="pkodefjern"){kald({hvad:"pkode",pid:id,ny:""}).then(function(j){if(j&&j.laast){kraevKode("ret");return;}if(j&&!j.fejl)OKTXT="Koden er fjernet.";tegn();});return;}
if(a==="gemret"){huskFelter();var rv=REDIG[id];if(!rv)return;var lo=String(rv.loft||"").trim();if(lo&&!/^[0-9]{1,6}$/.test(lo)){FEJL="Loftet skal være et tal.";tegn();return;}
if((rv.oensk!==1||!rv.koeb||lo)&&!P.kode){kraevKode("gemret",id);return;}
kald({hvad:"ret",pid:id,oensk:rv.oensk,koeb:!!rv.koeb,loft:lo?+lo:null}).then(function(j){if(j&&j.laast){kraevKode("gemret",id);return;}if(j&&!j.fejl){delete REDIG[id];OKTXT="Gemt.";}tegn();});return;}
if(a==="gja"||a==="gnej"){apiK({hvad:a==="gja"?"ja":"nej",id:id}).then(function(j){if(!j){FEJL="Det kan ikke lade sig gøre lige nu. Prøv igen om lidt.";tegn();return;}
GODK=j;FEJL=j.fejl||"";OKTXT=j.fejl?"":(a==="gja"?"Ønsket er sendt"+(j.oensket?": "+j.oensket:"")+".":"Ønsket er afvist.");P.venter=(j.venter||[]).length;try{window.S365Profil.venter=P.venter;}catch(e){}tegn();});return;}
if(a==="slet"){SLET=id;tegn();return;}
if(a==="behold"){SLET=0;tegn();return;}
if(a==="opret"){huskFelter();var n=NY.navn;if(!String(n).trim()){FEJL="Skriv et navn.";tegn();return;}
var foerste=!P.profiler.length,lo=String(NY.loft||"").trim();if(lo&&!/^[0-9]{1,6}$/.test(lo)){FEJL="Loftet skal være et tal.";tegn();return;}
if(!foerste&&(NY.oensk!==1||!NY.koeb||lo)&&!P.kode){kraevKode("opret");return;}      // begrænsninger kræver en admin-kode
var krop=foerste?{hvad:"opret",navn:n}:{hvad:"opret",navn:n,oensk:NY.oensk,koeb:!!NY.koeb,loft:lo?+lo:null};
kald(krop).then(function(j){if(j&&j.laast){kraevKode("opret");return;}
if(j&&j.id&&!j.fejl){var p=find(j.id);NY={navn:"",oensk:0,koeb:false,loft:""};
if(p&&(foerste||!P.kode)){saet(p);luk();return;}                                       // admin, der opretter til en anden, bliver på sin egen profil
MODE="valg";tegn();return;}tegn();});return;}
if(a==="gem"){var r=root.getElementById("rn"+id);kald({hvad:"omdoeb",pid:id,navn:r?r.value:""}).then(function(j){if(j&&!j.fejl&&CUR&&CUR.pid===id){var p=find(id);if(p){CUR.navn=p.navn;skriv(CUR);meld();}}tegn();});return;}
if(a==="slet2"){kald({hvad:"slet",pid:id}).then(function(j){SLET=0;if(CUR&&CUR.pid===id){CUR=null;skriv(null);meld();}if(P&&!P.profiler.length)MODE="valg";tegn();});return;}
}
// 3.25.1 (Jesper): profilen og Min konto er én knap. Knappen "Min konto" viser profilens forbogstav og navn og åbner Min konto som før;
// øverst i Min konto står "Du ser som …" med Skift profil. Findes knappen ikke, vises en lille profilknap i stedet.
var KNAP_CSS=".pav{flex:none;display:grid;place-items:center;width:28px;height:28px;margin-left:-8px;border-radius:50%;font:700 14px/1 "+FT+";color:#0B0C0E}.pnm{overflow:hidden;text-overflow:ellipsis;max-width:150px}"+
"@media(max-width:520px){button:not(.full) .pnm{display:none}button:not(.full){padding:0 6px 0 14px}}";
function kontoKnapper(){return [].slice.call(document.querySelectorAll("[data-s365-konto]"));}
function tegnKnapper(){var p=CUR&&P&&find(CUR.pid);kontoKnapper().forEach(function(h){var r=h.shadowRoot||h,b=r.querySelector("button");if(!b)return;
if(b.__s365===undefined){b.__s365=b.innerHTML;var st=document.createElement("style");st.textContent=KNAP_CSS;r.appendChild(st);}
if(p){b.innerHTML="<span class='pav' style='background:"+farve(p)+"'>"+bogstav(p.navn)+"</span><span class='pnm'>"+esc(p.navn)+"</span>";b.setAttribute("aria-label","Min konto. Profil: "+p.navn);}
else{b.innerHTML=b.__s365;b.removeAttribute("aria-label");}});}
function chip(full){var h=document.createElement("span");h.setAttribute("data-s365-profil-chip","");var r=h.attachShadow?h.attachShadow({mode:"open"}):h;
r.innerHTML="<style>"+CHIP_CSS+"</style><button type='button' class='"+(full?"full":"")+"' aria-haspopup='dialog'></button>";
r.querySelector("button").addEventListener("click",function(){aaben("valg");});chips.push(r);return h;}
function tegnChips(){tegnKnapper();tegnWidgets();var p=CUR&&P&&find(CUR.pid);chips.forEach(function(r){var b=r.querySelector("button");
b.innerHTML=p?"<span class='av' style='background:"+farve(p)+"'>"+bogstav(p.navn)+"</span><span class='n'>"+esc(p.navn)+"</span>":"<span class='av' style='background:#A3ABA8'>?</span><span class='n'>Hvem ser?</span>";
b.setAttribute("aria-label",p?"Profil: "+p.navn+". Skift profil":"Vælg profil");});}
function monter(){if(kontoKnapper().length)return;var f=chip(false);f.style.cssText="position:fixed;top:60px;right:12px;z-index:50";document.body.appendChild(f);}
var WID_CSS=":host{all:initial;display:block}*{box-sizing:border-box}.w{display:flex;align-items:center;flex-wrap:wrap;gap:8px 12px;padding:10px 12px;border-radius:16px;background:var(--surface,#15171B);border:1px solid var(--line,#262A30);font:15px/1.35 "+FB+";color:var(--fg,#F4F5F6)}"+
".av{flex:none;display:grid;place-items:center;width:40px;height:40px;border-radius:50%;font:700 18px/1 "+FT+";color:#0B0C0E}.t{flex:1;min-width:0;display:flex;flex-direction:column}.t span{font-size:13px;color:var(--muted,#A3ABA8)}.t b{font:700 17px/1.25 "+FT+";overflow:hidden;text-overflow:ellipsis;white-space:nowrap}"+
"button{all:unset;box-sizing:border-box;cursor:pointer;flex:none;display:inline-flex;align-items:center;min-height:40px;padding:0 14px;border-radius:999px;border:1px solid var(--line,#262A30);font:700 14px/1 "+FB+";color:var(--fg,#F4F5F6)}button:hover{border-color:var(--mint,#58D9AE)}button:focus-visible{outline:2px solid var(--mint,#58D9AE);outline-offset:2px}"+
"button.r{flex-basis:100%;min-height:36px;padding:0;border:0;font-weight:500;color:var(--muted,#A3ABA8);text-decoration:underline;text-underline-offset:3px}";
var widgets=[];
function tegnWidgets(){var p=CUR&&P&&find(CUR.pid);widgets=widgets.filter(function(r){return r.host&&r.host.isConnected!==false;});widgets.forEach(function(r){var w=r.querySelector(".w");if(!w)return;
w.innerHTML=(p?"<span class='av' style='background:"+farve(p)+"'>"+bogstav(p.navn)+"</span><span class='t'><span>Du ser som</span><b>"+esc(p.navn)+"</b></span>":"<span class='t'><b>Hvem ser?</b></span>")+"<button type='button' data-w='skift'>"+(p?"Skift profil":"Vælg profil")+"</button>"+(p&&p.id?"<button type='button' class='r' data-w='ret'>Ret det, du aldrig vil se</button>":"");});}
function widget(){if(!P)return null;var h=document.createElement("div");h.setAttribute("data-s365-profil-linje","");var r=h.attachShadow?h.attachShadow({mode:"open"}):h;
r.innerHTML="<style>"+WID_CSS+"</style><div class='w'></div>";r.addEventListener("click",function(e){var t=e.target;while(t&&t!==r&&t.tagName!=="BUTTON")t=t.parentNode;if(t&&t.tagName==="BUTTON"){if(t.getAttribute("data-w")==="ret")retSvar();else aaben("valg");}});
widgets.push(r);setTimeout(tegnWidgets,0);return h;}
function start(){api({}).then(function(j){if(!j||!j.on)return;P=j;CUR=laes();monter();
if(gyldig(CUR)){var p=find(CUR.pid);if(!p.master)glemAdm();CUR.navn=p.navn;CUR.at=Date.now();skriv(CUR);meld();tjekSet();}
else{CUR=null;meld();aaben("valg");}
window.S365Profil.skift=function(){aaben("valg");};window.S365Profil.gennemgang=genAaben;window.S365Profil.widget=widget;
// 3.60.0: resten af guiden spørger her, hvad den valgte profil må, og får beviset på admin-koden med til ønsker og køb
window.S365Profil.adm=function(){var p=CUR&&P&&CUR.pid?find(CUR.pid):null;return (p&&!p.master&&p.kode?pkLaes(p.id):admLaes())||undefined;};window.S365Profil.venter=j.venter||0;
window.S365Profil.maa=function(){var p=CUR&&P&&find(CUR.pid);if((!p||!p.id)&&adminLaast())return{oensk:0,koeb:false,loft:null,admin:false,kode:true};if(!p||!p.id||p.master)return{oensk:1,koeb:true,loft:null,admin:true};return{oensk:p.oensk,koeb:!!p.koeb,loft:p.loft,admin:false};};
window.S365Profil.godk=function(){aaben("valg");handl("ret");};}).catch(function(){});}
if(document.readyState==="loading")document.addEventListener("DOMContentLoaded",start);else start();
})();
"""
