"""Find og ønsk i guiden (Fangarr 2.8.0): søgefelt øverst på siden, en flydende "Ønsk en film"-knap og et vindue med søgning,
titelkort, ønske/køb og nedtælling til Plex. Alt kører i shadow DOM, så guidens egen CSS ikke påvirkes. Data kommer fra
/api/find/* i nyt (som sender videre til Fangarr). Nævner aldrig andre brugere."""

FIND_JS = r"""(function(){
if(window.S365Find)return;
var FT="Outfit,'DM Sans',system-ui,sans-serif",FB="'DM Sans',system-ui,-apple-system,'Segoe UI',Roboto,sans-serif";
function esc(v){return String(v==null?"":v).replace(/[&<>"']/g,function(c){return{"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c];});}
function kr(v){v=Number(v)||0;return(Math.round(v*100)/100).toFixed(v%1?2:0).replace(".",",")+" kr.";}
var I={s:'<path d="M11 18a7 7 0 1 0 0-14 7 7 0 0 0 0 14zM20 20l-4-4"/>',x:'<path d="M6 6l12 12M18 6L6 18"/>',b:'<path d="M15 18l-6-6 6-6"/>',
p:'<path d="M12 5v14M5 12h14"/>',ok:'<path d="M5 12l5 5 9-10"/>',play:'<path d="M8 5l11 7-11 7z"/>',clock:'<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>'};
function ic(n,s){return '<svg width="'+(s||18)+'" height="'+(s||18)+'" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'+I[n]+'</svg>';}
function api(p,b){return fetch("/api/find/"+p,{method:"POST",credentials:"same-origin",headers:{"Content-Type":"application/json"},body:JSON.stringify(b||{})})
.then(function(r){return r.json().catch(function(){return{};}).then(function(j){if(!r.ok){var e=new Error(typeof j.detail==="string"?j.detail:"Det kan ikke lade sig gøre lige nu.");e.status=r.status;e.data=j.detail;throw e;}return j;});});}
function p2(n){return String(n).padStart(2,"0");}
function clock(s){s=Math.max(0,Math.round(s));return p2(Math.floor(s/3600))+":"+p2(Math.floor(s%3600/60))+":"+p2(s%60);}
function about(s){if(s==null)return "";s=Math.max(60,s);if(s<3600)return "ca. "+Math.round(s/60)+" min";var h=s/3600;if(h<24){var m=Math.round((s%3600)/600)*10;return "ca. "+Math.floor(h)+" t"+(m&&h<6?" "+m+" min":"");}return "ca. "+Math.round(h/24)+" dage";}
function dk(d){if(!d)return "";var t=new Date(d+"T12:00:00");return t.toLocaleDateString("da-DK",{day:"numeric",month:"long",year:"numeric"});}
var LEFT=null,MINE=[],ENDS={};

var BAR_CSS=":host{all:initial;display:block;position:sticky;z-index:40;top:0}*{box-sizing:border-box}"+
".w{padding:10px 0 12px;background:linear-gradient(var(--bg,#0B0C0E) 70%,transparent)}"+
".f{all:unset;box-sizing:border-box;cursor:text;display:flex;align-items:center;gap:10px;width:100%;min-height:54px;padding:0 8px 0 16px;border-radius:999px;"+
"background:linear-gradient(var(--surface,#15171B),var(--surface,#15171B)) padding-box,linear-gradient(90deg,#58D9AE,#8B7CFF,#FF6FB1) border-box;border:2px solid transparent;"+
"font:500 15px/1.2 "+FB+";color:var(--muted,#A3ABA8);box-shadow:0 8px 30px rgba(139,124,255,.18)}"+
".f:hover{box-shadow:0 8px 34px rgba(139,124,255,.32)}.f:focus-visible{outline:2px solid #58D9AE;outline-offset:3px}"+
".f svg{color:#58D9AE;flex:none}.t{flex:1;min-width:0;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.t b{color:var(--fg,#F4F5F6);font-weight:700}"+
".l{flex:none;font:700 12px/1 "+FB+";padding:8px 12px;border-radius:999px;background:#58D9AE;color:#062219;white-space:nowrap}.l:empty{display:none}"+
"@media(max-width:520px){.t .lg{display:none}}";
var PROMO_CSS=":host{all:initial;display:block;margin:4px 0 18px}*{box-sizing:border-box}"+
".c{position:relative;overflow:hidden;border-radius:20px;padding:18px 18px 16px;color:var(--fg,#F4F5F6);font:15px/1.5 "+FB+";"+
"background:radial-gradient(120% 140% at 100% 0,rgba(139,124,255,.35),transparent 60%),radial-gradient(90% 120% at 0 100%,rgba(88,217,174,.28),transparent 60%),var(--surface,#15171B);border:1px solid rgba(139,124,255,.45)}"+
".e{font:700 11px/1 "+FB+";letter-spacing:.16em;color:#58D9AE}h3{margin:6px 0 4px;font:700 22px/1.15 "+FT+"}p{margin:0 0 12px;color:var(--muted,#A3ABA8);font-size:14px}"+
".u{display:flex;flex-wrap:wrap;gap:6px 14px;margin:0 0 14px;padding:0;list-style:none;font-size:13px;font-weight:600}.u li:before{content:'✓ ';color:#58D9AE}"+
"button{all:unset;cursor:pointer;display:inline-flex;align-items:center;gap:8px;min-height:44px;padding:0 18px;border-radius:999px;background:#58D9AE;color:#062219;font:700 15px/1 "+FB+"}button:focus-visible{outline:2px solid #fff;outline-offset:2px}";
var FAB_CSS=":host{all:initial;position:fixed;right:16px;bottom:16px;z-index:2147482000}button{all:unset;cursor:pointer;display:flex;align-items:center;gap:8px;min-height:52px;padding:0 20px 0 16px;border-radius:999px;"+
"background:linear-gradient(90deg,#58D9AE,#8B7CFF);color:#08110e;font:800 15px/1 "+FB+";box-shadow:0 10px 30px rgba(0,0,0,.45)}button:focus-visible{outline:2px solid #fff;outline-offset:3px}"+
"@media(min-width:1100px){:host{right:28px;bottom:28px}}";
var CSS=":host{all:initial}*{box-sizing:border-box}"+
".ov{position:fixed;inset:0;z-index:2147483000;background:rgba(4,5,6,.76);display:flex;align-items:flex-end;justify-content:center;font:15px/1.5 "+FB+";-webkit-font-smoothing:antialiased;opacity:0;transition:opacity .18s}.ov.in{opacity:1}"+
".sh{width:100%;max-width:640px;height:calc(100% - 20px);display:flex;flex-direction:column;background:var(--bg,#0B0C0E);color:var(--fg,#F4F5F6);border-radius:24px 24px 0 0;overflow:hidden;border:1px solid var(--line,#262A30);transform:translateY(30px);transition:transform .22s ease-out}.ov.in .sh{transform:none}"+
"@media(min-width:760px){.ov{align-items:center}.sh{border-radius:24px;height:calc(100% - 64px)}}"+
".hd{flex:none;display:flex;align-items:center;gap:8px;padding:12px 12px 8px}"+
".q{flex:1;display:flex;align-items:center;gap:8px;min-height:48px;padding:0 14px;border-radius:999px;background:linear-gradient(var(--surface,#15171B),var(--surface,#15171B)) padding-box,linear-gradient(90deg,#58D9AE,#8B7CFF,#FF6FB1) border-box;border:2px solid transparent;color:#58D9AE}"+
".q input{all:unset;flex:1;min-width:0;font:500 16px/1.2 "+FB+";color:var(--fg,#F4F5F6)}.q input::placeholder{color:var(--muted,#A3ABA8)}"+
".ib{all:unset;cursor:pointer;flex:none;width:44px;height:44px;border-radius:50%;display:grid;place-items:center;color:var(--muted,#A3ABA8);background:var(--surface,#15171B)}"+
".ib[hidden]{display:none}.bd{flex:1;min-height:0;overflow-y:auto;padding:6px 16px 28px;overscroll-behavior:contain}"+
"h2{margin:14px 0 8px;font:700 18px/1.2 "+FT+"}.mu{color:var(--muted,#A3ABA8);font-size:13px;line-height:1.45}.ld{padding:40px 0;text-align:center;color:var(--muted,#A3ABA8)}"+
".chips{display:flex;gap:8px;flex-wrap:wrap}.ch{font-size:12px;font-weight:700;padding:6px 11px;border-radius:999px;background:var(--surface-2,#1C1F24)}.ch.g{background:#58D9AE;color:#062219}"+
".lst{display:flex;flex-direction:column;gap:2px}.it{all:unset;cursor:pointer;display:flex;gap:12px;align-items:center;padding:8px;border-radius:14px}.it:hover,.it:focus-visible{background:var(--surface,#15171B)}"+
".po{flex:none;width:46px;height:69px;border-radius:8px;background:var(--surface-2,#1C1F24) center/cover}.it b{display:block;font-weight:700;line-height:1.25}.it .mu{font-size:12.5px}"+
".tag{display:inline-block;margin-top:4px;font-size:11px;font-weight:800;letter-spacing:.04em;padding:3px 8px;border-radius:6px;background:var(--surface-2,#1C1F24);color:var(--muted,#A3ABA8)}.tag.g{background:rgba(88,217,174,.15);color:#58D9AE}"+
".wl{display:flex;flex-direction:column;gap:8px}.wi{display:flex;justify-content:space-between;gap:12px;align-items:center;padding:12px 14px;border-radius:14px;background:var(--surface,#15171B);border:1px solid var(--line,#262A30)}"+
".wi b{display:block}.cl{font:800 20px/1 "+FT+";font-variant-numeric:tabular-nums;color:#58D9AE;white-space:nowrap}"+
".hero{position:relative;margin:0 -16px;min-height:200px;background:var(--surface,#15171B) center/cover;display:flex;align-items:flex-end}"+
".hero:after{content:'';position:absolute;inset:0;background:linear-gradient(transparent 20%,var(--bg,#0B0C0E))}"+
".hi{position:relative;z-index:1;display:flex;gap:14px;align-items:flex-end;padding:0 16px 4px}.hi .po{width:92px;height:138px;border-radius:12px;box-shadow:0 8px 24px rgba(0,0,0,.5)}"+
"h1{margin:0;font:800 26px/1.1 "+FT+"}.meta{font-size:13px;color:var(--muted,#A3ABA8);margin-top:4px}.rt{color:#F5C518;font-weight:800}"+
".bx{margin:16px 0;padding:16px;border-radius:18px;background:var(--surface,#15171B);border:1px solid var(--line,#262A30)}"+
".bx.k{background:radial-gradient(120% 140% at 100% 0,rgba(139,124,255,.22),transparent 60%),var(--surface,#15171B);border-color:rgba(139,124,255,.5)}"+
".bx h3{margin:0 0 4px;font:700 17px/1.25 "+FT+"}.g3{display:grid;grid-template-columns:repeat(3,1fr);gap:8px;margin:12px 0}.g3 div{background:var(--surface-2,#1C1F24);border-radius:10px;padding:8px 10px}"+
".g3 i{display:block;font-style:normal;font-size:10.5px;letter-spacing:.1em;font-weight:700;color:var(--muted,#A3ABA8)}.g3 b{font-size:14px}"+
".go{all:unset;cursor:pointer;box-sizing:border-box;width:100%;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:3px;min-height:58px;padding:8px 16px;border-radius:16px;"+
"background:linear-gradient(90deg,#58D9AE,#8B7CFF);color:#08110e;text-align:center}.go b{font:800 17px/1.1 "+FT+"}.go span{font-size:12.5px;font-weight:700;opacity:.85}"+
".go[disabled]{opacity:.45;cursor:default}.go:focus-visible,.bt:focus-visible,.it:focus-visible,.ib:focus-visible{outline:2px solid #58D9AE;outline-offset:2px}"+
".bt{all:unset;cursor:pointer;box-sizing:border-box;flex:1;min-height:44px;display:flex;align-items:center;justify-content:center;gap:7px;padding:0 14px;border-radius:999px;font-weight:700;font-size:14px;border:1px solid var(--line,#262A30);text-align:center}"+
".bts{display:flex;gap:10px;flex-wrap:wrap;margin-top:10px}.ov p{margin:8px 0}.err{color:#FF8A80;font-weight:600;font-size:14px;margin-top:8px}"+
".ss{display:flex;flex-direction:column;gap:6px;margin:10px 0}.se{display:flex;align-items:center;gap:10px;padding:10px 12px;border-radius:12px;background:var(--surface-2,#1C1F24);font-size:14px}"+
".se input{width:20px;height:20px;accent-color:#58D9AE}.se .mu{margin-left:auto;text-align:right}"+
".cast{display:flex;gap:10px;overflow-x:auto;padding-bottom:6px}.ca{flex:none;width:76px;font-size:11.5px;line-height:1.3}.ca div{width:76px;height:76px;border-radius:50%;background:var(--surface-2,#1C1F24) center/cover;margin-bottom:6px}"+
".spin{width:22px;height:22px;border-radius:50%;border:3px solid rgba(88,217,174,.25);border-top-color:#58D9AE;animation:r 1s linear infinite;flex:none}@keyframes r{to{transform:rotate(360deg)}}"+
".row{display:flex;gap:10px;align-items:center}.big{font:800 44px/1 "+FT+";font-variant-numeric:tabular-nums;color:#58D9AE;margin:6px 0}"+
".steps{list-style:none;margin:12px 0 0;padding:0;display:flex;flex-direction:column;gap:8px;font-size:14px}.steps li{display:flex;gap:10px;align-items:center;color:var(--muted,#A3ABA8)}.steps li.on{color:var(--fg,#F4F5F6);font-weight:700}"+
".steps li i{width:22px;height:22px;border-radius:50%;display:grid;place-items:center;font-style:normal;font-size:12px;background:var(--surface-2,#1C1F24)}.steps li.on i{background:#58D9AE;color:#062219}";

var ov=null,root,bd,qi,hist=[],timer=null,poll=null,sid=0;
function leftText(){if(!LEFT)return "";if(LEFT.family)return "Ubegrænset";var f=LEFT.film||0,t=LEFT.tv||0;
return f+" film"+(t?" · "+t+" sæson"+(t===1?"":"er"):"")+" tilbage";}
function updateLeft(l){if(l)LEFT=l;document.querySelectorAll("[data-s365-find-bar]").forEach(function(h){var x=h.shadowRoot&&h.shadowRoot.querySelector(".l");if(x)x.textContent=leftText();});}
function setMine(w){MINE=w||[];var now=Date.now();MINE.forEach(function(x){if(x.eta!=null)ENDS[x.id]=now+x.eta*1000;});}
function refreshMine(){return api("mine").then(function(j){setMine(j.wishes);updateLeft(j.left);return j;});}

function open(q){if(ov){if(q!=null){qi.value=q;doSearch();}return;}
var h=document.createElement("div");h.setAttribute("data-s365-find","");document.body.appendChild(h);root=h.attachShadow({mode:"open"});
root.innerHTML="<style>"+CSS+"</style><div class='ov' role='dialog' aria-modal='true' aria-label='Find og ønsk'><div class='sh'><div class='hd'>"+
"<button type='button' class='ib' data-a='back' aria-label='Tilbage' hidden>"+ic("b",20)+"</button>"+
"<label class='q'>"+ic("s",20)+"<input type='search' placeholder='Søg efter film eller serie …' aria-label='Søg efter film eller serie' autocomplete='off' enterkeyhint='search'></label>"+
"<button type='button' class='ib' data-a='close' aria-label='Luk'>"+ic("x",20)+"</button></div><div class='bd' tabindex='-1'></div></div></div>";
ov=root.querySelector(".ov");bd=root.querySelector(".bd");qi=root.querySelector("input");ov._host=h;
document.documentElement.style.overflow="hidden";requestAnimationFrame(function(){ov.classList.add("in");});
var deb=null;qi.addEventListener("input",function(){clearTimeout(deb);deb=setTimeout(doSearch,350);});
qi.addEventListener("keydown",function(e){if(e.key==="Enter"){clearTimeout(deb);doSearch();qi.blur();}});
ov.addEventListener("click",onClick);ov.addEventListener("change",onChange);
root.addEventListener("keydown",function(e){if(e.key==="Escape"){e.stopPropagation();close();}});
timer=setInterval(tick,1000);poll=setInterval(function(){refreshMine().then(function(){if(VIEW==="start")startView();});},30000);
if(q){qi.value=q;doSearch();}else{startView();refreshMine().then(function(){if(VIEW==="start")startView();}).catch(function(){});}
setTimeout(function(){qi.focus();},60);}
function close(){if(!ov)return;clearInterval(timer);clearInterval(poll);var h=ov._host;ov.classList.remove("in");ov=null;hist=[];
document.documentElement.style.overflow="";setTimeout(function(){h.remove();},200);}
var VIEW="start";
function show(v,html,push){if(push&&VIEW!==v)hist.push({v:VIEW,h:bd.innerHTML,s:bd.scrollTop});VIEW=v;bd.innerHTML=html;bd.scrollTop=0;
root.querySelector("[data-a=back]").hidden=!hist.length;}
function back(){var x=hist.pop();if(!x)return;VIEW=x.v;bd.innerHTML=x.h;bd.scrollTop=x.s;root.querySelector("[data-a=back]").hidden=!hist.length;if(VIEW==="start")startView();}

function phaseText(x){return{klar:"Ligger i Plex nu",hentes:"Hentes nu"+(x.percent!=null?" · "+x.percent+" %":""),importeres:"Hentet – lægges i Plex",tekster:"Får danske tekster",soeger:"Vi finder den bedste udgave"}[x.phase]||"På vej";}
function wishesHtml(){if(!MINE.length)return "";var h="<h2>Dine ønsker</h2><div class='wl'>";
MINE.forEach(function(x){h+="<div class='wi'><div><b>"+esc(x.title)+"</b><span class='mu'>"+esc(x.what)+" · "+esc(phaseText(x))+"</span></div>"+
(x.phase==="klar"?"<span class='tag g'>KLAR</span>":ENDS[x.id]?"<span class='cl' data-end='"+ENDS[x.id]+"'>"+clock((ENDS[x.id]-Date.now())/1000)+"</span>":"")+"</div>";});
return h+"</div><p class='mu'>Tiden rettes løbende, mens den hentes. Du får besked i Min konto, når den ligger i Plex.</p>";}
function startView(){var h="<div class='chips' style='margin-top:6px'>"+(LEFT?"<span class='ch g'>"+esc(leftText())+"</span>":"")+"<span class='ch'>Altid danske tekster</span><span class='ch'>Typisk klar samme dag</span></div>"+
"<h2>Mangler du en film eller serie?</h2><p class='mu'>Søg i alle film og serier – også dem, vi ikke har endnu. Du kan se, om den ligger i Plex, hvornår den udkommer, og hvor hurtigt vi kan have den klar til dig.</p>"+wishesHtml();
if(VIEW!=="start"&&!hist.length)VIEW="start";if(VIEW==="start"){bd.innerHTML=h;}else show("start",h,false);}

function doSearch(){var q=qi.value.trim();if(q.length<2){hist=[];VIEW="start";startView();root.querySelector("[data-a=back]").hidden=true;return;}
var my=++sid;hist=[];show("res","<div class='ld'>Søger …</div>");
api("search",{q:q}).then(function(j){if(my!==sid||!ov)return;var r=j.results||[];
if(!r.length){show("res","<div class='ld'>Vi fandt ikke noget med “"+esc(q)+"”.<br>Prøv titlen på engelsk eller uden årstal.</div>");return;}
var h="<div class='lst'>";r.forEach(function(x){h+="<button type='button' class='it' data-a='t' data-k='"+x.type+"' data-id='"+x.id+"'><span class='po' style=\"background-image:url('"+esc(x.poster)+"')\"></span><span><b>"+esc(x.title)+"</b>"+
"<span class='mu'>"+(x.type==="tv"?"Serie":"Film")+(x.year?" · "+esc(x.year):"")+"</span><br>"+(x.label?"<span class='tag"+(x.label==="På Plex"?" g":"")+"'>"+esc(x.label.toUpperCase())+"</span>":"<span class='tag'>SE MERE</span>")+"</span></button>";});
show("res",h+"</div>");}).catch(function(e){if(my===sid&&ov)show("res","<div class='ld'>"+esc(e.message)+"</div>");});}

var T=null;
function title(k,id){show("t","<div class='ld'>Henter …</div>",true);
api("title",{type:k,id:id}).then(function(d){if(!ov)return;T=d;if(d.wish&&d.wish.left)updateLeft(d.wish.left);renderTitle();
if(d.state==="kan"&&(!d.avail||d.avail.found==null||(d.avail.found&&!d.wish.eta&&d.type==="movie")))check();}).catch(function(e){show("t","<div class='ld'>"+esc(e.message)+"</div>");});}
function check(){T.checking=true;renderTitle();api("check",{type:T.type,id:T.id}).then(function(j){if(!ov||!T)return;T.checking=false;T.avail={found:j.found,busy:j.busy};
if(j.wish)T.wish=j.wish;if(j.seasons)T.seasons=j.seasons;renderTitle();}).catch(function(){T.checking=false;T.avail={found:null,busy:true};renderTitle();});}
function stateBox(d){var w=d.wish||{},L=w.left||{};
if(d.state==="plex")return "<div class='bx'><h3>"+ic("ok")+" Ligger på Stream365</h3><p class='mu'>Åbn Plex og søg efter "+esc(d.title)+". God fornøjelse!</p></div>";
if(d.state==="mine")return "<div class='bx k'><h3>Du har ønsket den</h3><p class='mu'>Den er på vej. Se nedtællingen under Dine ønsker.</p><div class='bts'><button type='button' class='bt' data-a='home'>Se dine ønsker</button></div></div>";
if(d.state==="paavej")return "<div class='bx'><h3>På vej til Stream365</h3><p class='mu'>Den bliver hentet allerede – du skal ikke gøre noget. Den ligger i Plex inden længe.</p></div>";
if(d.state==="auto")return "<div class='bx'><h3>Kommer automatisk</h3><p class='mu'>Nye film og serier som denne henter vi selv"+(d.dates&&d.dates.digital?", når den udkommer digitalt "+dk(d.dates.digital):"")+". Du skal ikke bruge et ønske på den.</p></div>";
if(d.state==="ikke_udkommet"){var dd=d.dates||{};return "<div class='bx'><h3>Ikke udkommet endnu</h3><p class='mu'>"+(dd.theatrical?"Biografpremiere: <b>"+dk(dd.theatrical)+"</b><br>":"")+(dd.digital?"Udkommer digitalt: <b>"+dk(dd.digital)+"</b><br>":"")+
(d.next?"Næste afsnit: <b>"+dk(d.next.date)+"</b><br>":"")+"Den kan ønskes, når den er udkommet digitalt.</p></div>";}
if(d.state==="delvist")return "<div class='bx'><h3>Delvist på Stream365</h3><p class='mu'>Nogle sæsoner ligger i Plex. De øvrige er ikke udkommet endnu eller kommer automatisk.</p></div>";
if(d.checking)return "<div class='bx k'><div class='row'><span class='spin'></span><div><h3>Tjekker om vi kan skaffe den …</h3><span class='mu'>Vi kigger hos vores kilder. Det tager typisk 5–30 sekunder.</span></div></div></div>";
var av=d.avail||{};
if(av.found===false)return "<div class='bx'><h3>Kan ikke skaffes lige nu</h3><p class='mu'>Vi har ikke fundet en god udgave hos vores kilder. Vi leder igen af os selv, så prøv at kigge forbi senere.</p></div>";
if(av.found==null)return "<div class='bx'><h3>Kan ikke tjekkes lige nu</h3><p class='mu'>Prøv igen om lidt.</p><div class='bts'><button type='button' class='bt' data-a='check'>Prøv igen</button></div></div>";
var tv=d.type==="tv",kind=tv?"tv":"film",price=tv?w.price_tv:w.price_film,n=1,eta=w.eta,ss="";
if(tv){var sel=d.sel||[];n=sel.length;eta=null;ss="<div class='ss'>";(d.seasons||[]).forEach(function(s){var on=s.state==="kan"&&s.found;
if(on&&sel.indexOf(s.n)>=0&&s.eta!=null)eta=Math.max(eta||0,s.eta);
ss+="<label class='se'><input type='checkbox' data-sn='"+s.n+"'"+(on?"":" disabled")+(sel.indexOf(s.n)>=0?" checked":"")+"><span>Sæson "+s.n+(s.episodes?" · "+s.episodes+" afsnit":"")+"</span><span class='mu'>"+
({plex:"Ligger i Plex",mine:"Ønsket",auto:"Kommer automatisk",ikke_udkommet:"Ikke udkommet"}[s.state]||(on?"Klar "+about(s.eta):"Kan ikke skaffes"))+"</span></label>";});ss+="</div>";}
var have=L.family?999:(L[kind]||0),need=Math.max(0,n-have),lbl=tv?(n?"Ønsk "+n+" sæson"+(n===1?"":"er"):"Vælg sæsoner"):"Ønsk filmen";
var sub=eta!=null?"Klar i Plex "+about(eta):"Klar i Plex typisk samme dag";
var foot=L.family?"Du kan fortryde, indtil vi begynder at hente.":need?(w.shop?"Dine ønsker er brugt – du køber "+need+" ønske"+(need===1?"":"r")+" for "+kr(need*price)+" i samme tryk":"Dine ønsker er brugt op denne måned"):
"Bruger "+n+" af dine "+have+" "+(tv?"sæsonønsker":"filmønsker")+" · kan fortrydes";
var h="<div class='bx k'><h3>Ligger ikke på Stream365 – endnu</h3><p class='mu'>Vi har fundet en god udgave"+(w.dansk?" med danske tekster":"")+" hos vores kilder. Ønsker du den nu, er den i Plex "+(eta!=null?"om "+about(eta):"typisk samme dag")+".</p>";
if(!tv)h+="<div class='g3'><div><i>KVALITET</i><b>"+esc(w.quality||"HD")+"</b></div><div><i>TEKSTER</i><b>Dansk</b></div><div><i>I PLEX</i><b>"+esc(eta!=null?about(eta).replace("ca. ",""):"i dag")+"</b></div></div>";
h+=ss;
if(need&&!w.shop&&!L.family)h+="<button type='button' class='go' data-a='shop'><b>Få flere ønsker</b><span>Se pakkerne</span></button>";
else h+="<button type='button' class='go' data-a='wish'"+(tv&&!n?" disabled":"")+"><b>"+(need?lbl+" · "+kr(need*price):lbl)+"</b><span>"+ic("clock",13)+" "+esc(sub)+"</span></button>";
h+="<p class='mu' style='text-align:center'>"+esc(foot)+"</p>"+(need&&w.shop?"<div class='bts'><button type='button' class='bt' data-a='shop'>Se pakker – fra 1,40 kr. pr. ønske</button></div>":"")+"<div class='err' id='werr' role='alert'></div></div>";
return h;}
function renderTitle(){var d=T;if(!d)return;var meta=[d.year,d.runtime?Math.floor(d.runtime/60)+" t "+(d.runtime%60)+" min":"",d.type==="tv"?"Serie":"",(d.genres||[]).join(", ")].filter(Boolean).join(" · ");
var h="<div class='hero' style=\"background-image:url('"+esc(d.backdrop)+"')\"><div class='hi'><span class='po' style=\"background-image:url('"+esc(d.poster)+"')\"></span><div><h1>"+esc(d.title)+"</h1><div class='meta'>"+esc(meta)+
(d.rating?" · <span class='rt'>★ "+String(d.rating).replace(".",",")+"</span>":"")+"</div></div></div></div>"+stateBox(d);
if(d.trailer)h+="<div class='bts'><a class='bt' href='"+esc(d.trailer)+"' target='_blank' rel='noopener'>"+ic("play",16)+" Se trailer</a></div>";
if(d.overview)h+="<h2>Handling</h2><p class='mu' style='font-size:14.5px'>"+esc(d.overview)+"</p>";
if(d.collection)h+="<p class='mu'>Del af <b>"+esc(d.collection)+"</b></p>";
if(d.cast&&d.cast.length){h+="<h2>Medvirkende</h2><div class='cast'>";d.cast.forEach(function(c){h+="<div class='ca'><div style=\"background-image:url('"+esc(c.photo)+"')\"></div><b>"+esc(c.name)+"</b><br><span class='mu'>"+esc(c.role)+"</span></div>";});h+="</div>";}
var sc=VIEW==="t"?bd.scrollTop:0;bd.innerHTML=h;bd.scrollTop=sc;}

function wish(buy){var d=T,b=root.querySelector("[data-a=wish]"),er=root.getElementById("werr");if(!b||b.disabled)return;b.disabled=true;b.querySelector("b").textContent="Sender ønsket …";
var w=d.wish||{},L=w.left||{},tv=d.type==="tv",n=tv?(d.sel||[]).length:1,need=L.family?0:Math.max(0,n-(L[tv?"tv":"film"]||0));
api("wish",{type:d.type,id:d.id,seasons:tv?d.sel:undefined,buy:need>0||!!buy}).then(function(j){updateLeft(j.left);
if(j.request_id&&j.eta!=null)ENDS[j.request_id]=Date.now()+j.eta*1000;done(j);refreshMine().catch(function(){});})
.catch(function(e){b.disabled=false;renderTitle();var x=root.getElementById("werr");if(x)x.textContent=e.status===402?"Dine ønsker er brugt. Prøv igen – så køber du ønsket samtidig.":e.message;});}
function done(j){var end=j.request_id&&ENDS[j.request_id];
show("done","<div style='text-align:center;padding-top:24px'><div class='chips' style='justify-content:center'><span class='ch g'>"+ic("ok",14)+" Ønsket er sendt</span></div>"+
"<h1 style='margin-top:14px'>Den er på vej!</h1><p class='mu'>"+esc(j.title)+" er ønsket"+(j.bought?" – og ønsket er købt og lagt på din næste betaling":"")+".</p>"+
(end?"<div class='mu' style='letter-spacing:.12em;font-weight:700;margin-top:18px'>I PLEX OM CA.</div><div class='big' data-end='"+end+"'>"+clock((end-Date.now())/1000)+"</div><div class='mu'>Tiden rettes løbende, mens den hentes</div>":"<p><b>Typisk klar samme dag.</b></p>")+
"</div><ol class='steps'><li class='on'><i>✓</i>Ønsket · lige nu</li><li><i>2</i>Vi finder og henter den bedste udgave</li><li><i>3</i>Danske tekster</li><li><i>4</i>Klar i Plex – du får besked i Min konto</li></ol>"+
"<div class='bts' style='margin-top:18px'><button type='button' class='bt' data-a='again'>"+ic("p",16)+" Ønsk en til</button><button type='button' class='bt' data-a='home'>Dine ønsker</button></div>"+
"<p class='mu' style='text-align:center'>Du kan fortryde i Min konto, indtil vi begynder at hente.</p>",true);hist=[];root.querySelector("[data-a=back]").hidden=true;}

function tick(){if(!ov)return;var now=Date.now();root.querySelectorAll("[data-end]").forEach(function(el){var s=(+el.getAttribute("data-end")-now)/1000;
el.textContent=s>0?clock(s):"Snart klar";});}
function onChange(e){var c=e.target;if(c.hasAttribute&&c.hasAttribute("data-sn")&&T){var n=+c.getAttribute("data-sn"),s=T.sel||[];s=s.filter(function(x){return x!==n;});if(c.checked)s.push(n);T.sel=s.sort(function(a,b){return a-b;});renderTitle();}}
function onClick(e){if(e.target===ov){close();return;}var b=e.target.closest&&e.target.closest("[data-a]");if(!b)return;var a=b.getAttribute("data-a");
if(a==="close")close();else if(a==="back")back();else if(a==="t")title(b.getAttribute("data-k"),+b.getAttribute("data-id"));
else if(a==="check")check();else if(a==="wish")wish();
else if(a==="shop"){close();setTimeout(function(){window.S365News&&window.S365News.shop&&window.S365News.shop({});},200);}
else if(a==="again"){qi.value="";hist=[];VIEW="start";startView();qi.focus();}
else if(a==="home"){hist=[];VIEW="start";qi.value="";startView();refreshMine().then(function(){if(VIEW==="start")startView();}).catch(function(){});}}

function bar(){var m=document.querySelector(".gmain")||document.querySelector("main")||document.body;
var h=document.createElement("div");h.setAttribute("data-s365-find-bar","");var r=h.attachShadow({mode:"open"});
r.innerHTML="<style>"+BAR_CSS+"</style><div class='w'><button type='button' class='f' aria-haspopup='dialog'>"+ic("s",20)+"<span class='t'><b>Søg i alle film og serier</b><span class='lg'> – også dem, vi ikke har endnu</span></span><span class='l'></span></button></div>";
r.querySelector("button").addEventListener("click",function(){open();});
var g=document.querySelector(".gbar");function top(){var cs=g&&getComputedStyle(g);h.style.top=(g&&cs.display!=="none"&&(cs.position==="fixed"||cs.position==="sticky")?g.getBoundingClientRect().height:0)+"px";}
top();window.addEventListener("resize",top);
m.insertBefore(h,m.firstChild);
var p=document.createElement("div");var pr=p.attachShadow({mode:"open"});
pr.innerHTML="<style>"+PROMO_CSS+"</style><div class='c'><div class='e'>NYT I GUIDEN</div><h3>Mangler du en film? Ønsk den her.</h3><p>Søg, se hvornår den kommer, og ønsk med ét tryk. Vi henter den, giver den danske tekster og lægger den i Plex.</p>"+
"<ul class='u'><li>Typisk klar samme dag</li><li>Altid danske tekster</li><li>Fra 1,40 kr. pr. film</li></ul><button type='button'>"+ic("s",18)+" Find en film eller serie</button></div>";
pr.querySelector("button").addEventListener("click",function(){open();});
var wrap=m.querySelector(".hero .entry")||m.querySelector(".hero");if(wrap&&wrap.parentNode)wrap.parentNode.insertBefore(p,wrap.classList.contains("entry")?wrap:wrap.nextSibling);else h.parentNode.insertBefore(p,h.nextSibling);
var f=document.createElement("div");var fr=f.attachShadow({mode:"open"});fr.innerHTML="<style>"+FAB_CSS+"</style><button type='button' aria-haspopup='dialog'>"+ic("p",20)+"Ønsk en film</button>";
fr.querySelector("button").addEventListener("click",function(){open();});document.body.appendChild(f);
if(window.IntersectionObserver){new IntersectionObserver(function(es){f.style.display=es[0].isIntersecting?"none":"";}).observe(p);}}
api("mine").then(function(j){if(j.open===false)return;setMine(j.wishes);LEFT=j.left;bar();updateLeft();}).catch(function(e){if(e.status!==401&&e.status!==404)bar();});
window.S365Find={open:open};
})();"""
