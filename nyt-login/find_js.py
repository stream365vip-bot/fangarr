"""Find og ønsk i guiden (Fangarr 2.8.0): søgefelt øverst på siden, en flydende "Ønsk en film"-knap og et vindue med søgning,
titelkort, ønske/køb og nedtælling til Plex. Alt kører i shadow DOM, så guidens egen CSS ikke påvirkes. Data kommer fra
/api/find/* i nyt (som sender videre til Fangarr). Nævner aldrig andre brugere."""

FIND_JS = r"""(function(){
if(window.S365Find)return;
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
function bkFind(){if(!ov)return false;if(hist.length){back();if(!ov)return false;return BK.har&&BK.har(bkFind)?true:"bliv";}close();return false;}
var FT="Outfit,'DM Sans',system-ui,sans-serif",FB="'DM Sans',system-ui,-apple-system,'Segoe UI',Roboto,sans-serif";
// 3.52.0: Buddys figur (popcorn-maskotten). Billeder og tider kommer fra nyt-login/buddy_figur.py – udseendet følger klokken på enheden.
var BF=__BUDDY_FIG__;
function bfTid(){var d=new Date(),h=d.getHours(),t=BF.tider,k=t[t.length-1][1];for(var i=0;i<t.length;i++)if(h>=t[i][0])k=t[i][1];if(BF.jul.indexOf(d.getMonth()+1)>=0&&BF.jul_erstatter.indexOf(k)>=0)k="jul";return k;}
/* 3.53.0: små bevægelser. Avataren fra 38 px og den store figur er tre billeder oven på hinanden (grund, blink, tale) – kun
   gennemsigtigheden skiftes, så der aldrig kommer et tomt glimt. Mindre avatarer står stille. Blink hvert 6.–10. sek., pause når
   siden ikke ses. Vip (leder), hop (jubel) og nik (undskyld) er CSS og slås fra ved "reducér bevægelse". */
var BF_CSS="@keyframes bfsw{0%,100%{transform:rotate(-7deg)}50%{transform:rotate(7deg)}}.bfsw{animation:bfsw 1.8s ease-in-out infinite;transform-origin:50% 85%}"+
"@keyframes bfhop{0%,100%{transform:translateY(0)}30%{transform:translateY(-12px) scale(1.04)}55%{transform:translateY(0)}72%{transform:translateY(-4px)}}.bfhop{animation:bfhop .9s ease-out 1}"+
"@keyframes bfnik{0%,100%{transform:rotate(0)}35%{transform:rotate(-9deg)}65%{transform:rotate(3deg)}}.bfnik{animation:bfnik .8s ease-in-out 1;transform-origin:50% 85%}"+
"@media(prefers-reduced-motion:reduce){.bfsw,.bfhop,.bfnik{animation:none}}";
var BF_LAG={av:["av","blink","tal"],stor:["stor","storblink"],hoved:["hoved","hovedblink","hovedtal"]};
function bfLag(art,s,rund,hh){var k=bfTid(),st="position:absolute;inset:0;width:100%;height:100%;"+(rund?"border-radius:50%;":""),h="<span data-bf-anim='"+art+"' style='position:relative;display:block;flex:none;width:"+s+"px;height:"+(hh||s)+"px'>";
BF_LAG[art].forEach(function(g,n){h+="<img data-bf-k='"+n+"' src='"+BF[g][k]+"' alt='' style='"+st+(n?"opacity:0":"")+"'>";});return h+"</span>";}
function bfAv(s){if(s>=38)return bfLag("av",s,true);return "<img data-bf-av src='"+BF.av[bfTid()]+"' width='"+s+"' height='"+s+"' alt='' style='display:block;flex:none;width:"+s+"px;height:"+s+"px;border-radius:50%'>";}
function bfStor(s){if(!bfLevOk("hvile"))return bfLag("stor",s,false);return "<img data-bf-levstor src='"+bfStorSrc()+"' width='"+s+"' height='"+s+"' alt='' style='display:block;flex:none;width:"+s+"px;height:"+s+"px'>";}
/* 3.53.1: lille ikon i et kort – zoomet ind på ansigtet og med en tynd rav-kant som kortets ramme */
function bfAvKort(s){return "<span style='display:block;flex:none;width:"+s+"px;height:"+s+"px;border-radius:50%;overflow:hidden;box-shadow:0 0 0 1.5px #8a6d2f'><img data-bf-av src='"+BF.av[bfTid()]+"' alt='' style='display:block;width:100%;height:100%;transform:scale(1.28);transform-origin:50% 66%'></span>";}
/* 3.58.0: levende Buddy (animerede WebP, looper). Ved "reducér bevægelse" eller hvis filerne mangler bruges de faste billeder som før.
   Startskærmen: vinker de første 8 sek. pr. besøg og hviler så; om natten sover han, i december (dag) vinker han i sne. */
var BF_RM=false;try{BF_RM=window.matchMedia("(prefers-reduced-motion: reduce)").matches;}catch(e){}
function bfLevOk(n){return !BF_RM&&BF.lev&&!!BF.lev[n];}
function bfLev(n,s,st,fb,kl){return bfLevOk(n)?bfFig(BF.lev[n],s,st):bfFig(fb,s,st,kl);}
var BF_V0=0;
function bfStorSrc(){var k=bfTid();if(k==="nat"&&bfLevOk("sover"))return BF.lev.sover;if(k==="jul"&&bfLevOk("jul"))return BF.lev.jul;if(!BF_V0)BF_V0=Date.now();return Date.now()-BF_V0<8000?BF.lev.vink:BF.lev.hvile;}
function bfLevTick(){if(!bfLevOk("hvile")||document.visibilityState==="hidden")return;bfRod().forEach(function(r){if(!r||!r.querySelectorAll)return;
r.querySelectorAll("img[data-bf-levstor]").forEach(function(i){var u=bfStorSrc();if(i.getAttribute("src")!==u)i.setAttribute("src",u);});
r.querySelectorAll("img[data-bf-lev]").forEach(function(i){var u=BF.lev[i.getAttribute("data-bf-lev")];if(u&&i.getAttribute("src")!==u)i.setAttribute("src",u);});});}
setInterval(bfLevTick,1000);
function bfTost(n,tekst){if(!bfLevOk(n)||typeof bcOn!=="function"||!bcOn()||!document.body)return;var g=document.querySelector("[data-s365-bftost]");if(g)g.remove();
g=document.createElement("div");g.setAttribute("data-s365-bftost","");g.setAttribute("role","status");
g.style.cssText="position:fixed;left:50%;bottom:calc(84px + env(safe-area-inset-bottom,0px));transform:translateX(-50%);z-index:2147483000;display:flex;align-items:center;gap:10px;padding:6px 18px 6px 8px;border-radius:999px;background:#15171B;border:1.5px solid #58D9AE;color:#EAF7F1;font:600 14px/1.3 system-ui,sans-serif;box-shadow:0 10px 30px rgba(0,0,0,.5);max-width:calc(100vw - 32px)";
g.innerHTML=bfFig(BF.lev[n],52,"flex:none")+"<span>"+esc(tekst)+"</span>";document.body.appendChild(g);setTimeout(function(){if(g.parentNode)g.remove();},3500);}
function bfFig(src,s,st,kl){return "<img"+(kl?" class='"+kl+"'":"")+" src='"+src+"' width='"+s+"' height='"+s+"' alt='' style='display:block;width:"+s+"px;height:"+s+"px;"+(st||"")+"'>";}
function bfOpdater(el){if(!el||!el.querySelectorAll)return;var k=bfTid(),a=BF.av[k],b=BF.stor[k];el.querySelectorAll("img[data-bf-av]").forEach(function(i){if(i.getAttribute("src")!==a)i.setAttribute("src",a);});el.querySelectorAll("img[data-bf-stor]").forEach(function(i){if(i.getAttribute("src")!==b)i.setAttribute("src",b);});var hv=BF.hoved[k];el.querySelectorAll("img[data-bf-hoved]").forEach(function(i){if(i.getAttribute("src")!==hv)i.setAttribute("src",hv);});
el.querySelectorAll("[data-bf-anim]").forEach(function(sp){var g=BF_LAG[sp.getAttribute("data-bf-anim")]||[];sp.querySelectorAll("img[data-bf-k]").forEach(function(i){var u=BF[g[+i.getAttribute("data-bf-k")]];if(u&&i.getAttribute("src")!==u[k])i.setAttribute("src",u[k]);});});}
function bfRod(){var r=[document],f=document.querySelector("[data-s365-buddyknap]");if(f&&f.shadowRoot)r.push(f.shadowRoot);if(typeof root!=="undefined"&&root)r.push(root);return r;}
function bfBlink(){setTimeout(bfBlink,6000+Math.random()*4000);if(document.hidden)return;
bfRod().forEach(function(r){r.querySelectorAll("[data-bf-anim] img[data-bf-k='1']").forEach(function(i){var g=i.parentNode.querySelector("img[data-bf-k='0']");if(!g||g.getAttribute("src")===i.getAttribute("src")||!i.offsetParent)return;i.style.opacity="1";setTimeout(function(){i.style.opacity="0";},160);});});}
setTimeout(bfBlink,6000);
function bfTal(){if(typeof root==="undefined"||!root)return;var i=root.querySelector(".bcav img[data-bf-k='2']");if(!i)return;var n=0;(function t(){i.style.opacity=n%2?"0":"1";if(++n<8)setTimeout(t,170);else i.style.opacity="0";})();}
function esc(v){return String(v==null?"":v).replace(/[&<>"']/g,function(c){return{"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c];});}
function kr(v){v=Number(v)||0;return(Math.round(v*100)/100).toFixed(v%1?2:0).replace(".",",")+" kr.";}
// 3.43.0: bølgerne fra Stream365-logoet – mærket på titler, der ligger i Plex (afløser "SE NU" på plakaterne)
function bolge(s){s=s||16;return '<svg width="'+s+'" height="'+Math.round(s*.84)+'" viewBox="0 0 24 20" fill="none" stroke-width="3" stroke-linecap="round" aria-hidden="true"><path d="M2 4c2.500-2 4.500-2 7 0s4.500 2 7 0 4-1.500 6-.5" stroke="#7EE8C4"/><path d="M2 10c2.500-2 4.500-2 7 0s4.500 2 7 0 4-1.500 6-.5" stroke="#58D9AE"/><path d="M2 16c2.500-2 4.500-2 7 0s4.500 2 7 0 4-1.500 6-.5" stroke="#2F8F6C"/></svg>';}
var I={back:'<path d="M19 12H5M11 18l-6-6 6-6"/>',cal:'<rect x="3" y="5" width="18" height="16" rx="2"/><path d="M3 10h18M8 3v4M16 3v4"/>',bell:'<path d="M6 16V11a6 6 0 0 1 12 0v5l1.5 2h-15zM10 20a2 2 0 0 0 4 0"/>',warn:'<path d="M12 4l9 16H3zM12 10v4M12 17h.01"/>',s:'<path d="M11 18a7 7 0 1 0 0-14 7 7 0 0 0 0 14zM20 20l-4-4"/>',x:'<path d="M6 6l12 12M18 6L6 18"/>',b:'<path d="M15 18l-6-6 6-6"/>',
p:'<path d="M12 5v14M5 12h14"/>',ok:'<path d="M5 12l5 5 9-10"/>',play:'<path d="M8 5l11 7-11 7z"/>',clock:'<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>'};
function ic(n,s){return '<svg width="'+(s||18)+'" height="'+(s||18)+'" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'+I[n]+'</svg>';}
// 3.60.0: ønsker og pointkøb fortæller, hvilken profil der spørger, og tager beviset på admin-koden med – Fangarr afgør, hvad profilen må
function bMaa(){var p=window.S365Profil;try{return p&&p.maa?p.maa():{oensk:1,koeb:true,loft:null,admin:true};}catch(e){return{oensk:1,koeb:true,loft:null,admin:true};}}
function api(p,b){if(p==="wish"||p==="pointkoeb"){b=b||{};var pf=window.S365Profil;if(pf&&typeof pf.pid==="number"&&b.pid===undefined)b.pid=pf.pid;if(pf&&pf.adm)b.adm=pf.adm();}
return fetch("/api/find/"+p,{method:"POST",credentials:"same-origin",headers:{"Content-Type":"application/json"},body:JSON.stringify(b||{})})
.then(function(r){return r.json().catch(function(){return{};}).then(function(j){if(!r.ok){var e=new Error(typeof j.detail==="string"?j.detail:"Det kan ikke lade sig gøre lige nu.");e.status=r.status;e.data=j.detail;throw e;}return j;});});}
function p2(n){return String(n).padStart(2,"0");}
function clock(s){s=Math.max(0,Math.round(s));return p2(Math.floor(s/3600))+":"+p2(Math.floor(s%3600/60))+":"+p2(s%60);}
function about(s){if(s==null)return "";s=Math.max(60,s);if(s<3600)return "ca. "+Math.round(s/60)+" min";var h=s/3600;if(h<24){var m=Math.round((s%3600)/600)*10;return "ca. "+Math.floor(h)+" t"+(m&&h<6?" "+m+" min":"");}return "ca. "+Math.round(h/24)+" dage";}
function dk(d){if(!d)return "";var t=new Date(d+"T12:00:00");return t.toLocaleDateString("da-DK",{day:"numeric",month:"long",year:"numeric"});}
var LEFT=null,MINE=[],ENDS={};
var CG=0;function coin(n){n=n||16;var id="s365cg"+(++CG);   // 3.0.0: Stream-point – S-mønten (ikon D)
return "<svg class='coin' width='"+n+"' height='"+n+"' viewBox='0 0 34 34' aria-hidden='true'><defs><linearGradient id='"+id+"' x1='0' y1='0' x2='1' y2='1'><stop offset='0' stop-color='#58D9AE'/><stop offset='.5' stop-color='#A9D98A'/><stop offset='1' stop-color='#F2B84B'/></linearGradient></defs><circle cx='17' cy='17' r='15.5' fill='url(#"+id+")'/><circle cx='17' cy='17' r='12' fill='#0B0C0E'/><text x='17' y='22.5' text-anchor='middle' font-size='15' font-weight='800' fill='#F4F5F6' font-family='Outfit,DM Sans,system-ui,sans-serif'>S</text></svg>";}
function pn(n){return Number(n||0).toLocaleString("da-DK");}
function krs(v){return Number(v||0).toLocaleString("da-DK",{minimumFractionDigits:2,maximumFractionDigits:2})+" kr.";}
/* 3.2.5: på telefon/tablet åbner tastaturet først, når kunden trykker i søgefeltet */
function TOUCH(){try{return matchMedia("(hover:none) and (pointer:coarse)").matches;}catch(e){return false;}}
var PT=null;function PTon(){return !!(LEFT&&LEFT.points!=null);}
function loadPT(){return api("point",{}).then(function(j){PT=j;return j;}).catch(function(){return null;});}

var BAR_CSS=":host{all:initial;display:block;position:sticky;z-index:40;top:0;height:0}*{box-sizing:border-box}"+
".w{position:absolute;left:0;right:0;top:0;padding:10px 0 12px;background:linear-gradient(var(--bg,#0B0C0E) 78%,transparent);transform:translateY(-110%);opacity:0;pointer-events:none;transition:transform .25s ease,opacity .25s ease}"+
".w.on{transform:none;opacity:1;pointer-events:auto}@media(prefers-reduced-motion:reduce){.w{transition:none}}"+
".f{all:unset;box-sizing:border-box;cursor:text;display:flex;align-items:center;gap:10px;width:100%;min-height:54px;padding:0 8px 0 16px;border-radius:999px;"+
"background:linear-gradient(var(--surface,#15171B),var(--surface,#15171B)) padding-box,linear-gradient(90deg,#58D9AE,#F2B84B) border-box;border:2px solid transparent;"+
"font:500 15px/1.2 "+FB+";color:var(--muted,#A3ABA8);box-shadow:0 8px 30px rgba(242,184,75,.18)}"+
".f:hover{box-shadow:0 8px 34px rgba(242,184,75,.32)}.f:focus-visible{outline:2px solid #58D9AE;outline-offset:3px}"+
".f svg{color:#58D9AE;flex:none}.t{flex:1;min-width:0;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.t b{color:var(--fg,#F4F5F6);font-weight:700}"+
".l{flex:none;display:flex;flex-direction:column;align-items:center;justify-content:center;min-width:62px;padding:6px 10px;border-radius:999px;background:#58D9AE;color:#062219;line-height:1}.l:empty{display:none}"+
".l strong{font:800 16px/1 "+FT+"}.l span{font:700 10px/1.2 "+FB+"}"+
".f{position:relative;overflow:hidden}.f.gl:after{content:'';position:absolute;top:0;bottom:0;width:30%;left:-30%;background:linear-gradient(100deg,transparent,rgba(255,255,255,.22),transparent);animation:sw 1.6s ease-in-out 1}"+
".au{margin:10px 0 0;font-size:13px;line-height:1.45;color:var(--muted,#A3ABA8);text-wrap:pretty}.l{cursor:pointer}.l .vh{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0);white-space:nowrap}.l{min-width:0}.t .sub:before{content:' – '}@media(max-width:620px){.t .sub{display:block;font-size:.8em;margin-top:2px}.t .sub:before{content:''}}"+"@keyframes sw{to{left:110%}}@media(max-width:620px){.t .lg{display:none}}@media(prefers-reduced-motion:reduce){.f.gl:after{display:none}}";
var BIG_CSS=":host{all:initial;display:block;margin:4px 0 22px;min-width:0;max-width:100%}.fr{min-width:0;max-width:100%}*{box-sizing:border-box}.hw{display:inline-block;margin-top:10px;color:var(--mint,#58D9AE);font-weight:700;font-size:14px;text-decoration:none}.hw:hover{text-decoration:underline}.hw:focus-visible{outline:2px solid var(--mint,#58D9AE);outline-offset:2px}"+
".tk{all:unset;box-sizing:border-box;cursor:pointer;display:flex;align-items:center;gap:10px;width:100%;margin-top:12px;padding:6px 6px 6px 8px;border-radius:12px;background:var(--surface,#15171B);border:1px solid var(--line,#262A30);font:500 13px/1.3 "+FB+";color:var(--muted,#A3ABA8)}.tk:empty{display:none}"+
".tk .tp{flex:none;width:22px;height:32px;border-radius:5px;background:var(--surface-2,#1C1F24) center/cover no-repeat}.tk .tt{flex:1;min-width:0;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;transition:opacity .3s}.tk .tt b{color:var(--fg,#F4F5F6);font-weight:700}"+
".tk .tx{all:unset;cursor:pointer;flex:none;display:grid;place-items:center;width:40px;height:40px;margin:-4px -2px -4px 0;border-radius:999px}.tk .tx:hover{background:rgba(255,255,255,.07)}.tk:focus-visible,.tk .tx:focus-visible{outline:2px solid #58D9AE}"+
".c{color:var(--fg,#F4F5F6);font:15px/1.5 "+FB+"}.e{font:800 11.5px/1 "+FB+";letter-spacing:.16em;color:#58D9AE}h3{margin:8px 0 12px;font:800 clamp(22px,3vw,30px)/1.15 "+FT+"}"+
".rb{position:relative;display:block;border-radius:999px;padding:2.5px;overflow:hidden;isolation:isolate;box-shadow:0 10px 40px rgba(242,184,75,.25)}"+
".rb:before{content:'';position:absolute;left:50%;top:50%;width:2400px;height:2400px;margin:-1200px 0 0 -1200px;z-index:-1;background:conic-gradient(#58D9AE,#9BE7C8,#F2B84B,#F7D58A,#58D9AE);animation:rot 4s linear infinite}"+
".rb .t,.u li,p{text-wrap:pretty}.u li{white-space:nowrap}"+
".rb:before{will-change:transform}.rb .f{position:relative;z-index:1}"+      /* 3.54.2: Chrome kunne tegne den drejende regnbue OVEN PÅ feltet (kun kanten skal ses) */
"@keyframes rot{to{transform:rotate(360deg)}}@media(prefers-reduced-motion:reduce){.rb:before{animation:none}}"+
".f{all:unset;box-sizing:border-box;cursor:text;display:flex;align-items:center;gap:12px;width:100%;min-height:62px;padding:0 9px 0 20px;border-radius:999px;background:var(--surface,#15171B);font:500 15.5px/1.25 "+FB+";color:var(--muted,#A3ABA8)}"+
".f:focus-visible{outline:2px solid #fff;outline-offset:4px}.f svg{color:#58D9AE;flex:none}.t{flex:1;min-width:0}.t b{color:var(--fg,#F4F5F6);font-weight:700}"+
".l{flex:none;display:flex;flex-direction:column;align-items:center;justify-content:center;min-width:66px;padding:7px 12px;border-radius:999px;background:#58D9AE;color:#062219;line-height:1}.l:empty{display:none}"+
".l strong{font:800 18px/1 "+FT+"}.l span{font:700 10.5px/1.2 "+FB+"}.u{display:flex;flex-wrap:wrap;gap:6px 16px;margin:12px 0 0;padding:0;list-style:none;font-size:13px;font-weight:600;color:var(--muted,#A3ABA8)}.u li:before{content:'✓ ';color:#58D9AE}"+".au{margin:10px 0 0;font-size:13px;line-height:1.45;color:var(--muted,#A3ABA8);text-wrap:pretty}.l{cursor:pointer}.l .vh{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0);white-space:nowrap}.l{min-width:0}.t .sub:before{content:' – '}@media(max-width:620px){.t .sub{display:block;font-size:.8em;margin-top:2px}.t .sub:before{content:''}}"+
".fr .prow.run{scroll-snap-type:none;scrollbar-width:none}.fr .prow.run::-webkit-scrollbar{display:none}"+".fr h4{margin:20px 0 10px;font:800 17px/1.2 "+FT+"}.fr .mu{color:var(--muted,#A3ABA8)}"+".prow{display:flex;gap:10px;overflow-x:auto;scroll-snap-type:x mandatory;padding:2px 2px 8px;scrollbar-width:thin}"+
".sgc{all:unset;cursor:pointer;flex:none;width:118px;scroll-snap-align:start}.sgc:focus-visible{outline:2px solid #58D9AE;outline-offset:3px;border-radius:12px}"+
".sgp{display:block;position:relative;aspect-ratio:2/3;border-radius:12px;background:var(--surface-2,#1C1F24) center/cover no-repeat;box-shadow:0 6px 18px rgba(0,0,0,.35)}"+
".sgp i{position:absolute;white-space:nowrap;left:6px;bottom:6px;font:800 9.5px/1 "+FB+";letter-spacing:.05em;padding:5px 7px;border-radius:999px;background:#58D9AE;color:#062219;font-style:normal}"+
".sgc b{display:block;font:700 13px/1.3 "+FB+";margin-top:7px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;color:var(--fg,#F4F5F6)}.sgc .mu{font-size:12px;line-height:1.3;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}";
BIG_CSS+=".pl:empty{display:none}.pl{margin-top:12px}.pw{all:unset;cursor:pointer;box-sizing:border-box;display:inline-flex;align-items:center;gap:7px;max-width:100%;min-height:38px;padding:0 15px;border-radius:999px;background:rgba(242,184,75,.14);border:1px solid rgba(242,184,75,.45);color:var(--fg,#F4F5F6);font:600 13.5px/1.2 "+FB+"}"+
".pw svg{color:#F2B84B;flex:none}.pw span{color:var(--muted,#A3ABA8)}.pw span[aria-hidden]{font-size:17px;margin-left:2px}.pw:hover{border-color:#F2B84B}.pw:focus-visible{outline:2px solid #fff;outline-offset:2px}"+
".nb:empty{display:none}.nbc{position:relative;margin-top:16px;padding:16px 56px 16px 18px;border-radius:18px;background:linear-gradient(135deg,rgba(88,217,174,.16),rgba(242,184,75,.16));border:1px solid rgba(88,217,174,.4)}"+
".nbc b{display:block;margin-top:6px;font:800 19px/1.2 "+FT+"}.nbc p{margin:4px 0 12px;font-size:14px;color:var(--muted,#A3ABA8)}"+
".nbs{display:inline-flex;align-items:center;min-height:42px;padding:0 18px;border-radius:999px;background:#58D9AE;color:#062219;font:800 14.5px/1 "+FB+";text-decoration:none}.nbs:focus-visible,.nbx:focus-visible{outline:2px solid #fff;outline-offset:2px}"+
".nbx{all:unset;cursor:pointer;position:absolute;top:10px;right:10px;width:40px;height:40px;border-radius:50%;display:grid;place-items:center;background:rgba(88,217,174,.14);font:400 22px/1 "+FB+";color:var(--fg,#F4F5F6)}.nbx:hover{background:rgba(88,217,174,.26)}";
var PROMO_CSS=":host{all:initial;display:block;margin:4px 0 18px}*{box-sizing:border-box}"+
".c{position:relative;overflow:hidden;border-radius:20px;padding:18px 18px 16px;color:var(--fg,#F4F5F6);font:15px/1.5 "+FB+";"+
"background:radial-gradient(120% 140% at 100% 0,rgba(242,184,75,.35),transparent 60%),radial-gradient(90% 120% at 0 100%,rgba(88,217,174,.28),transparent 60%),var(--surface,#15171B);border:1px solid rgba(242,184,75,.45)}"+
".e{font:700 11px/1 "+FB+";letter-spacing:.16em;color:#58D9AE}h3{margin:6px 0 4px;font:700 22px/1.15 "+FT+"}p{margin:0 0 12px;color:var(--muted,#A3ABA8);font-size:14px}"+
".u{display:flex;flex-wrap:wrap;gap:6px 14px;margin:0 0 14px;padding:0;list-style:none;font-size:13px;font-weight:600}.u li:before{content:'✓ ';color:#58D9AE}"+
"button{all:unset;cursor:pointer;display:inline-flex;align-items:center;gap:8px;min-height:44px;padding:0 18px;border-radius:999px;background:#58D9AE;color:#062219;font:700 15px/1 "+FB+"}button:focus-visible{outline:2px solid #fff;outline-offset:2px}";
var CSS=":host{all:initial}*{box-sizing:border-box}"+
".ov{position:fixed;inset:0;z-index:2147483000;background:rgba(4,5,6,.76);display:flex;align-items:flex-end;justify-content:center;font:15px/1.5 "+FB+";-webkit-font-smoothing:antialiased;opacity:0;transition:opacity .18s}.ov.in{opacity:1}"+
".sh{width:100%;max-width:640px;height:calc(100% - 20px);display:flex;flex-direction:column;background:var(--bg,#0B0C0E);color:var(--fg,#F4F5F6);border-radius:24px 24px 0 0;overflow:hidden;border:1px solid var(--line,#262A30);transform:translateY(30px);transition:transform .22s ease-out}.ov.in .sh{transform:none}"+
"@media(min-width:760px){.ov{align-items:center}.sh{border-radius:24px;height:calc(100% - 64px)}}"+
".hd{flex:none;display:flex;align-items:center;gap:8px;padding:12px 12px 8px}"+
".q{flex:1;display:flex;align-items:center;gap:8px;min-height:48px;padding:0 14px;border-radius:999px;background:linear-gradient(var(--surface,#15171B),var(--surface,#15171B)) padding-box,linear-gradient(90deg,#58D9AE,#F2B84B) border-box;border:2px solid transparent;color:#58D9AE}"+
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
".buf{margin:-4px 0 10px;font-size:14px;line-height:1.35;color:var(--muted,#9AA3A0)}"+
".bul{display:flex;flex-direction:column;gap:8px}.bur{display:flex;flex-direction:column;gap:4px}"+
".buc{all:unset;cursor:pointer;display:flex;gap:12px;align-items:center;padding:8px;border-radius:14px;background:var(--surface-2,#1C1F24);min-height:44px}.buc:focus-visible{outline:2px solid #58D9AE;outline-offset:2px}"+
".bup{flex:none;width:54px;aspect-ratio:2/3;border-radius:8px;background:#0E1013 center/cover no-repeat}.but{display:flex;flex-direction:column;gap:2px;min-width:0}"+
".but b{font:700 15px/1.25 "+FT+"}.but .mu{font-size:13px}.bug{font-size:14px;line-height:1.35;color:var(--text,#E8ECEA)}"+
".bsr{box-sizing:border-box;display:flex;align-items:center;justify-content:center;flex-wrap:wrap;gap:4px 12px;width:100%;min-height:48px;margin-top:8px;padding:6px 14px;border-radius:14px;border:1px solid var(--line,#262A30);font:700 14.5px/1.3 "+FB+";color:var(--muted,#A3ABA8)}.bsr span{display:inline-flex;align-items:center;gap:7px}"+
".bsf{all:unset;cursor:pointer;display:inline-flex;align-items:center;min-height:44px;padding:0 6px;font-weight:700;color:#58D9AE;text-decoration:underline;text-underline-offset:3px}"+
".buh{all:unset;cursor:pointer;font-size:12.5px;color:var(--muted,#A3ABA8);text-decoration:underline;padding:4px 8px;align-self:flex-start}"+
".bux{margin:0 8px;padding:10px;border-radius:10px;background:#0E1013;font:12px/1.45 ui-monospace,Menlo,monospace;white-space:pre-wrap;overflow-wrap:anywhere}"+
".hero{position:relative;margin:0 -16px;min-height:200px;background:var(--surface,#15171B) center/cover;display:flex;align-items:flex-end}"+
".hero:after{content:'';position:absolute;inset:0;background:linear-gradient(transparent 20%,var(--bg,#0B0C0E))}"+
".tp{all:unset;cursor:pointer;box-sizing:border-box;position:absolute;z-index:2;top:12px;right:14px;width:46px;height:32px;border-radius:9px;display:grid;place-items:center;color:#fff;background:rgba(255,0,0,.82);box-shadow:0 2px 10px rgba(0,0,0,.4);transition:transform .15s,background .15s}"+".tp:before{content:'';position:absolute;inset:-8px}.tp svg{margin-left:2px;fill:#fff}.tp:hover{background:#FF0000;transform:scale(1.07)}.tp:active{transform:scale(.96)}.tp:focus-visible{outline:3px solid #fff;outline-offset:2px}"+".tv{position:relative;margin:0 -16px;aspect-ratio:16/9;background:#000}.tv iframe{position:absolute;inset:0;width:100%;height:100%;border:0}"+".tvx{all:unset;cursor:pointer;position:absolute;z-index:2;top:8px;right:8px;width:36px;height:36px;border-radius:50%;display:grid;place-items:center;color:#fff;background:rgba(0,0,0,.6)}.tvx:focus-visible{outline:2px solid #fff}"+".tvf{position:absolute;inset:0;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:12px;padding:16px;text-align:center;color:#fff;font-size:14px}"+".yt{all:unset;cursor:pointer;display:inline-flex;align-items:center;gap:7px;min-height:44px;padding:0 18px;border-radius:999px;background:#FF0000;color:#fff;font-weight:700;font-size:14px}"+
".hi{position:relative;z-index:1;display:flex;gap:14px;align-items:flex-end;padding:0 16px 4px}.hi .po{width:92px;height:138px;border-radius:12px;box-shadow:0 8px 24px rgba(0,0,0,.5)}"+
"h1{margin:0;font:800 26px/1.1 "+FT+"}.meta{font-size:13px;color:var(--muted,#A3ABA8);margin-top:4px}.sp{display:flex;flex-wrap:wrap;align-items:center;gap:6px 8px;margin-top:7px;font-size:12.5px;color:var(--muted,#A3ABA8)}.sg{font-weight:700;font-size:11.5px;letter-spacing:.02em;padding:3px 9px;border-radius:999px;white-space:nowrap}.sg.ja{background:var(--mint,#58D9AE);color:#0B0C0E}.sg.nej{background:var(--surface-2,#1C1F24);color:var(--fg,#EDEFEE);box-shadow:inset 0 0 0 1px var(--line,#262A30)}.rt{color:#F5C518;font-weight:800}"+
".bx{margin:16px 0;padding:16px;border-radius:18px;background:var(--surface,#15171B);border:1px solid var(--line,#262A30)}"+
".bx.k{background:radial-gradient(120% 140% at 100% 0,rgba(242,184,75,.22),transparent 60%),var(--surface,#15171B);border-color:rgba(242,184,75,.5)}"+
".bx h3{margin:0 0 4px;font:700 17px/1.25 "+FT+"}.g3{display:grid;grid-template-columns:repeat(3,1fr);gap:8px;margin:12px 0}.g3 div{background:var(--surface-2,#1C1F24);border-radius:10px;padding:8px 10px}"+
".g3 i{display:block;font-style:normal;font-size:10.5px;letter-spacing:.1em;font-weight:700;color:var(--muted,#A3ABA8)}.g3 b{font-size:14px}"+
".go{all:unset;cursor:pointer;box-sizing:border-box;width:100%;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:3px;min-height:58px;padding:8px 16px;border-radius:16px;"+
"background:linear-gradient(90deg,#58D9AE,#F2B84B);color:#08110e;text-align:center}.go b{font:800 17px/1.1 "+FT+"}.go span{font-size:12.5px;font-weight:700;opacity:.85}"+
".go[disabled]{opacity:.45;cursor:default}.go:focus-visible,.bt:focus-visible,.it:focus-visible,.ib:focus-visible{outline:2px solid #58D9AE;outline-offset:2px}"+
".sx{all:unset;cursor:pointer;flex:none;display:grid;place-items:center;width:30px;height:30px;margin:-4px -4px -4px 0;border-radius:999px;color:var(--muted,#A3ABA8)}.sx svg{transform:rotate(-90deg);transition:transform .2s}.sx.op svg{transform:rotate(90deg)}.sx:hover{background:rgba(255,255,255,.06)}.sx:focus-visible{outline:2px solid #58D9AE}"+
".eps{margin:4px 0 4px 14px;padding:6px 0 6px 12px;border-left:2px solid var(--line,#262A30);display:flex;flex-direction:column;gap:2px;font-size:13.5px}"+
".ep{display:flex;align-items:center;gap:10px;padding:5px 8px;border-radius:8px;color:var(--muted,#A3ABA8)}.ep i{font-style:normal;width:16px;display:grid;place-items:center}.ep b{min-width:22px;font-weight:700}.ep span{flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.ep em{font-style:normal;font-size:12px}"+
".ep.in{color:var(--fg,#F4F5F6)}.ep.in i,.ep.in em{color:#58D9AE}"+
".ep span small{margin-left:8px;font-size:12px;opacity:.75}.ep.fr i,.ep.fr em{color:#F2B84B}"+
".prow{display:flex;gap:10px;overflow-x:auto;scroll-snap-type:x mandatory;padding:2px 2px 8px;scrollbar-width:thin}"+
".sgc{all:unset;cursor:pointer;flex:none;width:118px;scroll-snap-align:start}.sgc:focus-visible{outline:2px solid #58D9AE;outline-offset:3px;border-radius:12px}"+
".sgp{display:block;position:relative;aspect-ratio:2/3;border-radius:12px;background:var(--surface-2,#1C1F24) center/cover no-repeat;box-shadow:0 6px 18px rgba(0,0,0,.35)}"+
".sgp i{position:absolute;white-space:nowrap;left:6px;bottom:6px;font:800 9.5px/1 "+FB+";letter-spacing:.05em;padding:5px 7px;border-radius:999px;background:#58D9AE;color:#062219;font-style:normal}"+
".sgc b{display:block;font:700 13px/1.3 "+FB+";margin-top:7px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;color:var(--fg,#F4F5F6)}.sgc .mu{font-size:12px;line-height:1.3;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}"+"button.ch{border:0;cursor:pointer;color:inherit;font-family:inherit}button.ch:focus-visible{outline:2px solid #58D9AE}.gch{margin:18px 0 0}"+
".fejl{all:unset;cursor:pointer;display:inline-flex;align-items:center;gap:6px;margin-top:12px;font-size:13px;color:var(--muted,#A3ABA8);text-decoration:underline;text-underline-offset:3px}.fejl:hover{color:var(--fg,#F4F5F6)}.fejl:focus-visible{outline:2px solid #58D9AE;outline-offset:3px}"+
".pers{all:unset;cursor:pointer;box-sizing:border-box;display:flex;gap:14px;align-items:center;width:100%;padding:12px;margin:0 0 10px;border-radius:16px;background:linear-gradient(90deg,rgba(88,217,174,.12),rgba(242,184,75,.12));border:1px solid rgba(242,184,75,.35)}.pers:focus-visible{outline:2px solid #58D9AE}"+
".pav{flex:none;width:64px;height:64px;border-radius:50%;background:var(--surface-2,#1C1F24) center/cover no-repeat}.pers b{display:block;font-size:16px;margin-bottom:2px}"+
".phd{display:flex;gap:16px;align-items:center;margin:4px 0 12px}.pph{flex:none;width:96px;height:96px;border-radius:50%;background:var(--surface-2,#1C1F24) center/cover no-repeat;box-shadow:0 8px 24px rgba(0,0,0,.4)}.phd h1{margin:2px 0 4px;font:800 24px/1.15 "+FT+"}"+
".flw.on{color:#58D9AE;border-color:rgba(88,217,174,.5)}"+
".kal{display:flex;flex-direction:column;gap:6px;margin:6px 0 8px}.kr{all:unset;cursor:pointer;box-sizing:border-box;display:flex;gap:12px;align-items:center;padding:10px 12px;border-radius:14px;background:var(--surface,#15171B);border:1px solid var(--line,#262A30)}"+
".kr:focus-visible{outline:2px solid #58D9AE}.kr b{display:block;font-size:14.5px}.kr .mu{font-size:12.5px}.kc{flex:none;min-width:62px;text-align:center;padding:7px 8px;border-radius:10px;background:var(--surface-2,#1C1F24);font:800 11px/1.1 "+FB+";letter-spacing:.05em}"+
".kr.hot{border-color:rgba(88,217,174,.55)}.kr.hot .kc{background:#58D9AE;color:#062219}"+
".qi{display:flex;align-items:center;gap:12px;margin-top:8px;padding:12px 14px;border-radius:14px;border:1px solid var(--line,#262A30);background:var(--surface,#15171B)}.qi b{display:block;font-size:15px}.qi small{display:block;color:var(--muted,#A3ABA8);font-size:13px;margin-top:1px}.qp{flex:none;display:flex;flex-direction:column;align-items:center;min-width:44px}.qp small{margin-top:3px!important;font-size:12px!important}.qn{flex:none;min-width:30px;text-align:center;font-size:26px;font-weight:800;line-height:1;color:var(--mint,#58D9AE)}.ql{all:unset;cursor:pointer;margin-left:auto;white-space:nowrap;color:var(--mint,#58D9AE);font-weight:700;font-size:14px;padding:8px 4px}.ql:hover{text-decoration:underline}.ql:focus-visible{outline:2px solid var(--mint,#58D9AE);outline-offset:2px}.cxb{flex:none!important;display:flex!important;justify-content:center;align-items:center;width:100%!important;box-sizing:border-box;margin-top:10px;min-height:44px!important;font-weight:700!important;font-size:15px!important;opacity:1;color:#FF8A8A!important;background:rgba(255,138,138,.10)!important;border:1.5px solid rgba(255,138,138,.55)!important;border-radius:999px!important}.cxb:hover{background:rgba(255,138,138,.18)!important}.cxh{margin:6px 0 0;text-align:center;font-size:12.5px;color:var(--muted,#A3ABA8)}.cxl{margin-top:10px;padding:12px;border-radius:14px;background:rgba(255,138,138,.08);border:1px solid rgba(255,138,138,.35);font-size:14px}.cxl [data-a=cxy]{background:#E5484D!important;color:#fff!important;border-color:#E5484D!important}.wlok{color:#58D9AE!important;border-color:rgba(88,217,174,.5)!important;opacity:1!important}.bt{all:unset;cursor:pointer;box-sizing:border-box;flex:1;min-height:44px;display:flex;align-items:center;justify-content:center;gap:7px;padding:0 14px;border-radius:999px;font-weight:700;font-size:14px;border:1px solid var(--line,#262A30);text-align:center}"+
".coin{display:inline-block;vertical-align:-3px;flex:none}.qi .coin{flex:none}.pp{display:inline-flex;align-items:center;gap:5px}"+
".pkl{display:flex;flex-direction:column;gap:8px;margin:10px 0}.pk{all:unset;cursor:pointer;box-sizing:border-box;display:flex;justify-content:space-between;align-items:center;gap:10px;padding:12px 14px;border-radius:14px;background:var(--surface,#15171B);border:1px solid var(--line,#262A30)}"+
".pk.on,.pk:hover{border-color:#F2B84B}.pk:focus-visible{outline:2px solid #58D9AE;outline-offset:2px}.pkp{display:flex;align-items:center;gap:8px;font-size:14px}.pkp b{font:800 19px/1 "+FT+"}"+
".pkr{text-align:right;font-size:12.5px;color:var(--muted,#A3ABA8)}.pkr b{display:block;font:800 17px/1.1 "+FT+";color:var(--fg,#F4F5F6)}.pkr i{font-style:normal;color:#58D9AE;font-weight:800}"+
".cmp{margin:10px 0;border-radius:12px;background:var(--bg,#0B0C0E);padding:8px 12px}.cmp div{display:flex;justify-content:space-between;gap:10px;font-size:13.5px;padding:3px 0;color:var(--muted,#A3ABA8)}"+
".sah{display:flex;justify-content:space-between;align-items:center;margin:10px 0 4px}.sah b{font-size:14px}.sall{all:unset;cursor:pointer;color:#58D9AE;font-weight:700;font-size:13.5px;padding:6px 2px}.sall:focus-visible{outline:2px solid #58D9AE}"+
".spp{display:inline-flex;align-items:center;gap:4px;font-weight:800;white-space:nowrap;color:var(--fg,#F4F5F6)}"+
".rc{margin:12px 0 10px;padding:10px 12px;border-radius:14px;background:var(--bg,#0B0C0E);border:1px solid rgba(242,184,75,.45)}.rl{display:flex;justify-content:space-between;gap:10px;padding:3px 0;font-size:13.5px;color:var(--muted,#A3ABA8)}"+
".rl b{color:var(--fg,#F4F5F6);white-space:nowrap;display:inline-flex;align-items:center;gap:5px}.rl.rdis,.rl.rdis b{color:#58D9AE}.rl.rtot{border-top:1px solid var(--line,#262A30);margin-top:5px;padding-top:8px;font-size:15px;color:var(--fg,#F4F5F6);font-weight:700}.rl.rtot b{font:800 17px/1.1 "+FT+"}.rl.rsub{font-size:12.5px}"+
".tip{margin-top:6px;padding:6px 10px;border-radius:10px;background:rgba(240,211,154,.1);color:#F0D39A;font-size:12.5px;font-weight:700}"+
".ln1{margin:10px 0 12px;padding:8px 11px;border-radius:10px;background:rgba(88,217,174,.12);color:#9EE6C9;font-size:13.5px;font-weight:700;line-height:1.35}"+
".prr{display:flex;align-items:baseline;justify-content:space-between;flex-wrap:wrap;gap:4px 12px;margin:2px 0 4px}.prr b{display:inline-flex;align-items:center;gap:7px;font:800 21px/1.1 "+FT+";color:var(--fg,#F4F5F6)}.prr span{font-size:13.5px;font-weight:700;color:#F4C0D1}"+
".orw{display:flex;align-items:center;justify-content:space-between;gap:12px}.orw .bt{flex:none;min-height:44px;padding:0 20px}"+
".ovc{display:-webkit-box;-webkit-line-clamp:3;-webkit-box-orient:vertical;overflow:hidden}.ovc.alt{display:block}.ovm{all:unset;cursor:pointer;display:inline-flex;align-items:center;min-height:40px;font:700 14px/1 "+FB+";color:#58D9AE}.ovm:focus-visible{outline:2px solid #58D9AE;outline-offset:2px;border-radius:6px}"+
".ca div.ci{display:grid;place-items:center;font:700 22px/1 "+FB+";color:#8F99A3}"+
".miss{margin:4px 0 2px;padding:8px 10px;border-radius:10px;background:rgba(232,106,166,.1);color:#F4C0D1;text-align:center;font-size:13.5px;font-weight:700}"+
".opt{margin-top:10px;padding:12px;border-radius:14px;border:1px solid var(--line,#262A30)}.opt.best{border:2px solid #58D9AE;background:rgba(88,217,174,.06)}"+
".obadge{display:inline-block;font-size:11px;font-weight:800;padding:2px 9px;border-radius:999px;background:#58D9AE;color:#062219;margin-bottom:6px}"+
".oh{display:flex;justify-content:space-between;align-items:baseline;gap:10px}.oh b{font:800 15.5px/1.2 "+FT+"}.os{color:var(--muted,#A3ABA8);font-size:12.5px;margin-top:3px}"+
".og{background:#58D9AE!important;color:#062219!important;border-color:#58D9AE!important}.ocf{margin-top:10px;font-size:13.5px}"+
"/* 3.59.0: pointshoppen som egen side i vinduet (Jesper 12. dec.) */.sh.pm .q{display:none}.pth{display:none;flex:1;min-width:0;padding-left:4px;font:700 19px/1.2 "+FT+";color:var(--fg,#F4F5F6)}.sh.pm .pth{display:block}"+
".psb{display:flex;align-items:center;gap:14px;margin-top:4px;padding:14px;border-radius:18px;border:1px solid #3A3320;background:#17150F}.psb>span{min-width:0}.psb small{display:block;font:800 12px/1.2 "+FB+";letter-spacing:.06em;color:#D4A242}.psb b{display:block;font:700 28px/1.1 "+FT+";margin:3px 0}.psb i{display:block;font-style:normal;font-size:13px;color:var(--muted,#A3ABA8)}"+
".pk{min-height:76px}.pkp{flex-direction:column;align-items:flex-start;gap:4px;min-width:0}.pkp>span{display:flex;align-items:center;gap:8px;flex-wrap:wrap}.pkp em{font-style:normal;font-size:13px;color:var(--muted,#A3ABA8)}.pkb{font:800 11px/1 "+FB+";padding:4px 8px;border-radius:10px;background:#D4A242;color:#0B0C0E}.pk.best{border-color:#5A4A20}.pk.on,.pk.best.on{border-color:#D4A242;background:#211C10}.pkr{flex:none}.pkr u{text-decoration:none}"+
".pok{display:flex;align-items:center;gap:10px;margin:12px 0 0;padding:12px 14px;border-radius:14px;background:rgba(88,217,174,.14);border:1px solid #58D9AE;font-size:14px;line-height:1.4}"+
".pcs{position:sticky;bottom:0;z-index:2;margin:14px -6px 0;padding:16px 14px;border-radius:18px;background:#17191D;border:1px solid #3A3F47;box-shadow:0 -12px 28px rgba(0,0,0,.6)}.pcs h3{margin:0 0 6px;font:700 19px/1.2 "+FT+"}.pcs .saf{display:flex;justify-content:space-between;gap:10px;margin:10px 0 4px;padding:10px 12px;border-radius:12px;background:var(--bg,#0B0C0E);border:1px solid var(--line,#262A30);font-size:14.5px}.pcs .bt{display:block;width:100%;box-sizing:border-box;text-align:center;min-height:48px;margin-top:8px}.pcs .bt.ja{background:#D4A242;color:#0B0C0E;border-color:#D4A242;font:700 17px/1 "+FT+";min-height:54px}"+
".pru{margin:14px 0 8px;padding:12px 14px;border-radius:14px;background:#121418;border:1px solid var(--line,#262A30);font-size:13.5px;line-height:1.45}.pru div+div{margin-top:6px}"+
".pu{margin:14px 0 8px;padding-left:18px;font-size:13.5px;line-height:1.5;color:var(--muted,#A3ABA8)}.pu li{margin:2px 0}"+
".cmp div.me{color:var(--fg,#F4F5F6);font-weight:700}.cmp div.best{color:#58D9AE;font-weight:700}"+
".bts{display:flex;gap:10px;flex-wrap:wrap;margin-top:10px}.ov p{margin:8px 0}.err{color:#FF8A80;font-weight:600;font-size:14px;margin-top:8px}"+
".ss{display:flex;flex-direction:column;gap:6px;margin:10px 0}.se{display:flex;align-items:center;gap:10px;padding:10px 12px;border-radius:12px;background:var(--surface-2,#1C1F24);font-size:14px}"+
".se input{width:20px;height:20px;accent-color:#58D9AE}.se .mu{margin-left:auto;text-align:right}"+
".cast{display:flex;gap:10px;overflow-x:auto;padding-bottom:6px}.ca{flex:none;width:76px;font-size:11.5px;line-height:1.3}.ca div{width:76px;height:76px;border-radius:50%;background:var(--surface-2,#1C1F24) center/cover;margin-bottom:6px}"+
".cab{all:unset;box-sizing:border-box;cursor:pointer;color:inherit;text-align:left}.cab div{transition:box-shadow .15s}.cab:hover div,.cab:focus-visible div{box-shadow:0 0 0 2px #58D9AE}.cab:focus-visible{outline:none}"+
".spin{width:22px;height:22px;border-radius:50%;border:3px solid rgba(88,217,174,.25);border-top-color:#58D9AE;animation:r 1s linear infinite;flex:none}@keyframes r{to{transform:rotate(360deg)}}"+
".row{display:flex;gap:10px;align-items:center}.big{font:800 44px/1 "+FT+";font-variant-numeric:tabular-nums;color:#58D9AE;margin:6px 0}"+
".steps li{align-items:flex-start!important}.steps b{display:block}.steps li i{flex:none;margin-top:1px}.steps li span{line-height:1.35}"+".spin.sm{width:14px;height:14px;border-width:2px}.steps li.act{color:var(--fg,#F4F5F6)}.steps li.act i{background:transparent;border:2px solid #58D9AE}.steps li.late i{background:#FF8A80;color:#2a0b08;border:0}.steps li span .mu{font-weight:500}"+
".zero{animation:zp 1.4s ease-in-out infinite}@keyframes zp{50%{opacity:.45}}"+".steps li .sb i{width:16px;height:16px;margin-top:0;border:0;font-size:10px}.steps li .sb.done i{background:rgba(88,217,174,.2);color:#58D9AE}.steps li .sb.active i{background:transparent;border:0}.steps .sbt b{display:inline}"+
".sbs{display:flex;flex-direction:column;gap:5px;margin-top:6px}.sb{display:flex;align-items:center;gap:8px;font-size:13px;color:var(--muted,#A3ABA8)}.sb i{flex:none;width:16px;height:16px;border-radius:50%;display:grid;place-items:center;font-style:normal;font-size:10px;background:var(--surface-2,#1C1F24)}"+
".sb.done{color:var(--fg,#F4F5F6)}.sb.done i{background:rgba(88,217,174,.2);color:#58D9AE}.sb.active{color:var(--fg,#F4F5F6);font-weight:700}.sb.active i{background:transparent}.spin.xs{width:12px;height:12px;border-width:2px}"+
".shim{display:block;position:relative;height:4px;border-radius:999px;background:var(--surface-2,#1C1F24);overflow:hidden;margin-top:4px}.shim span{position:absolute;top:0;bottom:0;width:35%;border-radius:999px;background:linear-gradient(90deg,transparent,#58D9AE,#F2B84B,transparent);animation:sh 1.6s ease-in-out infinite}"+
"@keyframes sh{0%{left:-35%}100%{left:100%}}.sbt{font-size:12px}.sbt b{font-variant-numeric:tabular-nums;color:var(--fg,#F4F5F6)}@media(prefers-reduced-motion:reduce){.shim span{animation:none;left:0;width:100%;opacity:.4}}"+
".rt{display:block;margin-top:4px;font:800 21px/1.15 "+FT+";letter-spacing:.01em;color:var(--fg,#F4F5F6)}.rs{display:block;font-size:11px;letter-spacing:.14em;font-weight:700;color:var(--muted,#A3ABA8);text-transform:uppercase;margin-top:2px}"+
".fp{display:inline-block;margin-top:6px;font-size:11.5px;font-weight:800;padding:3px 10px;border-radius:999px;background:#F2B84B;color:#120d33}"+
".pb{display:block;margin-top:8px}.pbt{display:block;height:10px;border-radius:999px;background:var(--surface-2,#1C1F24);overflow:hidden}.pbf{display:block;height:100%;border-radius:999px;background:linear-gradient(90deg,#58D9AE,#F2B84B);transition:width .2s linear}"+
".pbl{display:flex;justify-content:space-between;margin-top:6px;font-size:13px}.pbn{font:800 15px/1 "+FT+";color:#58D9AE}"+
".rdy{display:inline-block;font-size:13px;font-weight:700;padding:6px 12px;border-radius:999px;background:rgba(240,211,154,.12);color:#F0D39A;border:1px solid rgba(240,211,154,.3)}"+
".rul{all:unset;cursor:pointer;font-size:13px;font-weight:700;color:#F7D58A;padding:6px 12px;border-radius:999px;border:1px solid rgba(242,184,75,.4);animation:zp 2.4s ease-in-out infinite}.rul:focus-visible{outline:2px solid #F2B84B;outline-offset:2px}"+
".hero2{position:relative;height:150px;margin:-6px -16px 0;overflow:hidden;border-radius:0 0 22px 22px;background:radial-gradient(70% 90% at 30% 40%,#3c5a4a,transparent 60%),radial-gradient(60% 80% at 80% 30%,#4b3f7a,transparent 60%),var(--surface,#15171B) center/cover;animation:kb 14s ease-in-out infinite alternate}"+
"@keyframes kb{from{background-size:110%}to{background-size:125%;background-position:40% 50%}}.hero2 .hg{position:absolute;inset:0;background:linear-gradient(transparent 30%,var(--bg,#0B0C0E))}.hero2 .hb{position:absolute;left:16px;bottom:10px}"+
".wc{margin-top:12px;padding:16px;border-radius:18px;background:var(--surface,#15171B);border:1px solid var(--line,#262A30);display:flex;flex-direction:column;gap:12px}.wc.vd{border-color:rgba(242,184,75,.45);background:radial-gradient(120% 140% at 100% 0,rgba(242,184,75,.18),transparent 60%),var(--surface,#15171B)}"+
".wk{font-size:11.5px;letter-spacing:.13em;font-weight:800;color:#58D9AE}.fact{font:700 18px/1.35 "+FT+";min-height:72px;transition:opacity .3s}.dots{display:flex;gap:6px}.dots span{width:6px;height:6px;border-radius:999px;background:#3A3C40;transition:width .3s}.dots span.on{width:18px;background:#F2B84B}"+
".ph{flex:none;width:44px;height:44px;border-radius:50%;background:var(--surface-2,#1C1F24) center/cover}.pr{display:flex;gap:10px;overflow-x:auto;padding-bottom:4px}"+
".steps li>span{flex:1;min-width:0}.sgc{all:unset;cursor:pointer;flex:none;width:100px;font-size:12.5px;line-height:1.25;display:flex;flex-direction:column;justify-content:flex-start;align-self:flex-start}.pr{align-items:flex-start}.sgc b{display:block;margin-top:6px}.sgc .mu{font-size:11.5px}.pi{display:flex;align-items:flex-end;width:100px;height:150px;border-radius:10px;background:var(--surface-2,#1C1F24) center/cover;padding:6px;box-sizing:border-box}"+
".pp{font-size:10px;font-weight:800;padding:2px 6px;border-radius:5px;background:#58D9AE;color:#062219}.sgc:focus-visible,.cpi:focus-visible{outline:2px solid #58D9AE;outline-offset:2px;border-radius:10px}"+
".cp{display:flex;gap:8px;flex-wrap:wrap}.cpi{all:unset;cursor:pointer;flex:1;min-width:84px;padding:10px;border-radius:12px;background:var(--surface-2,#1C1F24);font-size:13px}.cpi b{display:block}.cpi span{font-size:11.5px;color:#58D9AE}.cpi.kan{border:1px dashed #F2B84B}.cpi.kan span{color:#F7D58A}.cpi.denne span{color:#F0D39A}"+
".tot{display:flex;align-items:center;gap:6px;margin-top:10px;padding:8px 12px;border-radius:12px;background:rgba(88,217,174,.1);color:#58D9AE;font-size:13.5px}.tot b{color:var(--fg,#F4F5F6)}"+
".tag.late{background:rgba(255,138,128,.15);color:#FF8A80}"+
".steps{list-style:none;margin:12px 0 0;padding:0;display:flex;flex-direction:column;gap:8px;font-size:14px}.steps li{display:flex;gap:10px;align-items:center;color:var(--muted,#A3ABA8)}.steps li.on{color:var(--fg,#F4F5F6);font-weight:700}"+
".steps li i{width:22px;height:22px;border-radius:50%;display:grid;place-items:center;font-style:normal;font-size:12px;background:var(--surface-2,#1C1F24)}.steps li.on i{background:#58D9AE;color:#062219}";

var ov=null,root,bd,qi,hist=[],timer=null,poll=null,sid=0;
/* 3.54.3: tastaturet må ikke dække skrivefeltet. Chrome på Android lægger tastaturet OVEN PÅ siden, så vinduet følger den synlige del af skærmen. */
function vvFit(){var v=window.visualViewport;if(!ov||!v)return;var lukket=v.height>=window.innerHeight-2&&v.offsetTop<1;ov.style.top=lukket?"":v.offsetTop+"px";ov.style.height=lukket?"":v.height+"px";ov.style.bottom=lukket?"":"auto";}
try{if(window.visualViewport){visualViewport.addEventListener("resize",vvFit);visualViewport.addEventListener("scroll",vvFit);}}catch(e){}
function leftText(){if(!LEFT)return "";if(LEFT.family)return "Ubegrænset";if(PTon())return pn(LEFT.points)+" Stream-point";var f=LEFT.film||0,t=LEFT.tv||0;
return f+" film"+(t?" · "+t+" sæson"+(t===1?"":"er"):"")+" tilbage";}
function leftPill(){if(!LEFT)return "";if(LEFT.family)return "<strong>∞</strong><span>ubegrænset</span>";if(PTon())return "<strong style='display:inline-flex;align-items:center;gap:5px'>"+coin(22)+pn(LEFT.points)+"<span aria-hidden='true'>&nbsp;pt</span></strong><span class='vh'> point</span>";var n=(LEFT.film||0)+(LEFT.tv||0);
return n?"<strong>"+n+"</strong><span>ønske"+(n===1?"":"r")+"</span>":"<strong>+</strong><span>få flere</span>";}
function updateLeft(l){if(l)LEFT=l;if(PTon()&&!PT)loadPT().then(function(){if(ov&&VIEW==="start")startView();});document.querySelectorAll("[data-s365-find-bar]").forEach(function(h){h.shadowRoot&&h.shadowRoot.querySelectorAll(".l").forEach(function(x){x.innerHTML=leftPill();x.title=leftText();});});}
function setMine(w){var old={};MINE.forEach(function(x){old[x.id]=x.phase;});MINE=w||[];var now=Date.now();
MINE.forEach(function(x){if(x.eta!=null){var e=now+x.eta*1000;if(!ENDS[x.id]||Math.abs(ENDS[x.id]-e)>20000||x.eta<120)ENDS[x.id]=e;}else delete ENDS[x.id];
if(x.phase==="klar"&&old[x.id]&&old[x.id]!=="klar"&&!seen(x.id))fanfare(x);});paintPill();}
function seen(id){try{return (localStorage.getItem("s365fanfare")||"").split(",").indexOf(String(id))>=0;}catch(e){return false;}}
function markSeen(id){try{var a=(localStorage.getItem("s365fanfare")||"").split(",").filter(Boolean).slice(-40);a.push(String(id));localStorage.setItem("s365fanfare",a.join(","));}catch(e){}}
function refreshMine(){return api("mine").then(function(j){setMine(j.wishes);updateLeft(j.left);return j;});}

function open(q){if(ov){if(q!=null){qi.value=q;doSearch();}return;}
var h=document.createElement("div");h.setAttribute("data-s365-find","");document.body.appendChild(h);root=h.attachShadow({mode:"open"});
root.innerHTML="<style>"+CSS+BC_CSS+BF_CSS+"</style><div class='ov' role='dialog' aria-modal='true' aria-label='Find og ønsk'><div class='sh'><div class='hd'>"+
"<button type='button' class='ib' data-a='back' aria-label='Tilbage' hidden>"+ic("b",20)+"</button>"+
"<label class='q'>"+ic("s",20)+"<input type='search' placeholder='Søg efter film eller serie …' aria-label='Søg efter film eller serie' autocomplete='off' enterkeyhint='search'></label><div class='pth'>Stream-point</div>"+
"<div class='bch'><span class='bcav'>"+bfAv(38)+"</span><div><b>Buddy</b><span>Din hjælper på Stream365</span></div><button type='button' class='bcny' data-a='bcn' hidden>Ny samtale</button></div>"+
"<button type='button' class='ib' data-a='close' aria-label='Luk'>"+ic("x",20)+"</button></div><div class='bd' tabindex='-1'></div>"+
"<form class='bci' novalidate><input class='bcin' type='text' maxlength='500' placeholder='Skriv til Buddy …' aria-label='Skriv til Buddy' autocomplete='off' enterkeyhint='send'><button type='submit' class='bcgo' aria-label='Send'>"+bcIc("op",20)+"</button></form></div></div>";
ov=root.querySelector(".ov");bd=root.querySelector(".bd");qi=root.querySelector("input");ov._host=h;bi=root.querySelector(".bcin");
root.querySelector(".bci").addEventListener("submit",function(e){e.preventDefault();var v=bi.value.trim();if(!v)return;bi.value="";bcAsk(v);});
document.documentElement.style.overflow="hidden";requestAnimationFrame(function(){ov.classList.add("in");});
var deb=null;qi.addEventListener("input",function(){clearTimeout(deb);deb=setTimeout(doSearch,350);});
qi.addEventListener("keydown",function(e){if(e.key==="Enter"){clearTimeout(deb);bcSend();qi.blur();}});
ov.addEventListener("click",onClick);ov.addEventListener("change",onChange);
root.addEventListener("keydown",function(e){if(e.key==="Escape"){e.stopPropagation();close();}});
BK.on(bkFind);timer=setInterval(tick,1000);var pollN=0;poll=setInterval(function(){pollN++;var dl=MINE.some(function(x){return x.phase==="hentes";});var soon=MINE.some(function(x){return x.phase!=="klar"&&(x.phase==="plex"||x.phase==="server"||(x.eta!=null&&x.eta<90));});
if(!dl&&!(soon&&pollN%2===0)&&pollN%5)return;refreshMine().then(function(){if(VIEW==="start")startView();else if(VIEW==="done")refreshLive();});},2000);
FS_G=null;FS=FSF;loadFs();loadKal();
if(q){qi.value=q;doSearch();}else{startView();refreshMine().then(function(){if(VIEW==="start")startView();}).catch(function(){});}
setTimeout(function(){if(!TOUCH())qi.focus();},60);}
function close(){if(!ov)return;BK.off(bkFind);bcLuk();clearInterval(timer);clearInterval(poll);var h=ov._host;ov.classList.remove("in");ov=null;hist=[];
document.documentElement.style.overflow="";setTimeout(function(){h.remove();},200);}
var VIEW="start";
function show(v,html,push){if(push&&VIEW!==v){hist.push({v:VIEW,h:bd.innerHTML,s:bd.scrollTop});if(BK.dyb)BK.dyb(bkFind);}   // 3.61.1: ét trin i historikken pr. skridt
VIEW=v;bd.innerHTML=html;bd.scrollTop=0;
root.querySelector("[data-a=back]").hidden=!hist.length;bcSync();}
function back(){var x=hist.pop();if(!x)return;if(x.luk){close();return;}VIEW=x.v;bd.innerHTML=x.h;bd.scrollTop=x.s;root.querySelector("[data-a=back]").hidden=!hist.length;if(VIEW==="start")startView();else if(VIEW==="bc"){BC.keep=true;bcVis();bd.scrollTop=x.s;}bcSync();}

function phaseText(x){if(x.delayed)return "Forsinket";return{klar:"Ligger i Plex nu",finder:"Vi finder den bedste udgave",server:"Lægges på serveren",plex:"Lægges i Plex",hentes:x.noseed?"Venter på nogen at hente fra":"Hentes nu"+(x.percent!=null?" · "+x.percent+" %":""),importeres:"Hentet – lægges i Plex",tekster:"Får danske tekster",soeger:"Vi finder den bedste udgave"}[x.phase]||"På vej";}
function foundTxt(t){return t==null?"":t<60?"Fundet på "+Math.max(1,Math.round(t))+" sek.":"Fundet på "+totDur(t);}
function richHtml(r){if(!r)return "";return "<span class='rt'>"+esc(r.title)+"</span><span class='rs'>"+esc([r.year].concat(r.tags||[]).filter(Boolean).join(" · "))+"</span>"+(r.found!=null?"<span class='fp'>"+esc(foundTxt(r.found))+"</span>":"");}
function barHtml(x){var now=Date.now();return "<span class='pb' data-pct='"+(x.percent||0)+"' data-rate='"+(x.rate||0)+"' data-at='"+now+"'><span class='pbt'><span class='pbf' style='width:"+(x.percent||0)+"%'></span></span><span class='pbl'><span class='mu'>Hentes</span><b class='pbn'>"+Math.floor(x.percent||0)+" %</b></span></span>";}
function subsHtml(st){var t=st.since?Date.parse(st.since):0;
return "<span class='sbs'>"+st.subs.map(function(u){return "<span class='sb "+u.state+"'><i>"+(u.state==="done"?"✓":u.state==="active"?"<span class='spin xs'></span>":"")+"</i>"+esc(u.label)+"</span>";}).join("")+
"<span class='shim'><span></span></span>"+(t?"<span class='mu sbt'>i gang i <b data-since='"+t+"'>"+mmss((Date.now()-t)/1000)+"</b></span>":"")+"</span>";}
function mmss(v){v=Math.max(0,Math.floor(v));return Math.floor(v/60)+":"+p2(v%60);}
function stepsHtml(x){if(!x||!x.steps)return "";var h="<ol class='steps'>";x.steps.forEach(function(st,i){
var cls=st.state==="done"?"on":st.state==="active"?"act":"";var mark=st.state==="done"?"✓":st.state==="active"?(x.delayed?"!":"<span class='spin sm'></span>"):(i+1);
var body=st.id==="finder"&&st.rich?richHtml(st.rich):st.id==="hentes"&&st.state==="active"&&x.noseed?"<span class='mu' style='display:block'>Venter på nogen at hente fra. Kommer der ingen inden for få minutter, prøver vi en anden udgave.</span>":st.id==="hentes"&&st.state==="active"?barHtml(x):(st.detail&&st.state!=="todo"&&!st.subs?"<span class='mu' style='display:block'>"+esc(st.detail)+"</span>":"");
if(st.subs)body+=subsHtml(st);
h+="<li class='"+cls+(x.delayed&&st.state==="active"?" late":"")+"'><i>"+mark+"</i><span><b>"+esc(st.label)+"</b>"+body+"</span></li>";});return h+"</ol>";}
function totDur(t){t=Math.max(0,Math.round(t||0));if(t<60)return "under 1 min";if(t<3600)return Math.floor(t/60)+" min";
if(t<86400){var m=Math.floor(t%3600/60);return Math.floor(t/3600)+" t"+(m?" "+m+" min":"");}var h=Math.floor(t%86400/3600);return Math.floor(t/86400)+" døgn"+(h?" "+h+" t":"");}
function totHtml(x){return x.total!=null?"<div class='tot'>"+ic("clock",16)+" Fra ønske til Plex: <b>"+esc(totDur(x.total))+"</b></div>":"";}
function yearOf(t){var m=/\((\d{4})\)$/.exec(t||"");return m?m[1]:"";}
var WL={};   // husker trykket, så knappen ikke nulstilles, når listen opdateres hvert 2. sekund
function wlBtn(type,id,title,year){if(!type||!id)return "";var st=WL[type+":"+id];
if(st==="ok")return "<button type='button' class='bt wlb wlok' style='margin-top:8px;width:100%' data-a='wl' data-fjern='1' data-k='"+type+"' data-id='"+id+"' data-t='"+esc(title)+"' data-y='"+esc(year||"")+"'>"+WL_OK+"</button>";
return "<button type='button' class='bt wlb' style='margin-top:8px;width:100%' data-a='wl' data-k='"+type+"' data-id='"+id+"' data-t='"+esc(title)+"' data-y='"+esc(year||"")+"'"+(st==="busy"?" disabled>Lægger på din Plex watchlist …":">"+WL_IDLE)+"</button>";}
function wlFor(x){return wlBtn(x.type,x.tmdb,(x.title||"").replace(/ \(\d{4}\)$/,""),yearOf(x.title));}
var WL_IDLE=ic("p",16)+" Tilføj til Plex watchlist",WL_OK=ic("ok",16)+" På din Plex watchlist · tryk for at fjerne";
// 3.57.0: profilens egen del af Plex watchlist (WLL.items) – det, profilen selv har lagt på fra guiden. Kontoens admin ser også hele listen (WLA).
var WLL={items:[],master:false},WLA=null,HYWL=false;
function wlKendt(k,id){return WLL.items.some(function(x){return x.type===k&&+x.id===+id;});}
function wlSaet(items){if(!items)return;WLL.items=items;Object.keys(WL).forEach(function(k){if(WL[k]==="ok"&&!wlKendt(k.split(":")[0],k.split(":")[1]))delete WL[k];});items.forEach(function(x){WL[x.type+":"+x.id]="ok";});try{if(HYR)hyPaint();}catch(e){}}
function wlHent(){try{api("wl",{hvad:"liste",pid:bPid()}).then(function(j){WLL.master=!!(j&&j.master);wlSaet(j&&j.items||[]);if(HYWL)wlAlle();}).catch(function(){});}catch(e){}}
var WLA_VENT=false;
function wlAlle(){if(!WLL.master){WLA=null;return;}if(WLA_VENT)return;WLA_VENT=true;fetch("/api/watchlist/alle",{method:"POST",credentials:"same-origin",headers:{"Content-Type":"application/json"},body:JSON.stringify({pid:bPid()})}).then(function(r){return r.json().catch(function(){return{};}).then(function(j){return{r:r,j:j};});}).then(function(o){WLA_VENT=false;WLA=o.r.ok?(o.j.items||[]):(o.r.status===401?"plex":"fejl");if(HYR)hyPaint();}).catch(function(){WLA_VENT=false;WLA="fejl";if(HYR)hyPaint();});}
function wlFjernDirekte(k,id,t,y){var key=k+":"+id;fetch("/api/watchlist",{method:"POST",credentials:"same-origin",headers:{"Content-Type":"application/json"},body:JSON.stringify({type:k,id:+id,title:t||"x",year:y||"",fjern:true,pid:bPid()})}).then(function(r){return r.json().catch(function(){return{};}).then(function(j){if(r.ok){delete WL[key];if(j.items)wlSaet(j.items);else{WLL.items=WLL.items.filter(function(x){return !(x.type===k&&+x.id===+id);});hyPaint();}}});}).catch(function(){});}
function wlSet(key,st,html){WL[key]=st;var q="[data-a=wl][data-k='"+key.split(":")[0]+"'][data-id='"+key.split(":")[1]+"']";
[document].concat([].slice.call(document.querySelectorAll("div")).filter(function(d){return d.shadowRoot;}).map(function(d){return d.shadowRoot;})).forEach(function(r){r.querySelectorAll(q).forEach(function(x){x.disabled=st!=="idle"&&st!=="ok";x.innerHTML=html;x.classList.toggle("wlok",st==="ok");if(st==="ok")x.setAttribute("data-fjern","1");else x.removeAttribute("data-fjern");});});}
var WL_NEED=false;
function wlPopup(b,key,set){var w=window.open("/wl-login","s365wl","width=520,height=720");if(!w){WL_NEED=true;set("err",ic("p",16)+" Tryk igen for at godkende hos Plex");return;}
WL_NEED=false;set("busy","Godkend hos Plex i det lille vindue …");
var on=function(e){if(e.origin!==location.origin||e.data!=="s365-wl-ok")return;window.removeEventListener("message",on);addWl(b,true);};window.addEventListener("message",on);
var chk=setInterval(function(){if(w.closed){clearInterval(chk);setTimeout(function(){if(WL[key]==="busy"&&!WL[key+"#again"])set("err",WL_IDLE);},1500);}},700);}
function addWl(b,again){var body={type:b.getAttribute("data-k"),id:+b.getAttribute("data-id"),title:b.getAttribute("data-t"),year:b.getAttribute("data-y")};var key=body.type+":"+body.id;
body.pid=bPid();
if(b.getAttribute("data-fjern")){body.fjern=true;wlSet(key,"busy","Fjerner fra din Plex watchlist …");   // 3.56.0: tryk igen = fjern (Jesper 11. dec.)
fetch("/api/watchlist",{method:"POST",credentials:"same-origin",headers:{"Content-Type":"application/json"},body:JSON.stringify(body)}).then(function(r){return r.json().catch(function(){return{};}).then(function(j){if(r.ok){delete WL[key];wlSet(key,"idle",WL_IDLE);if(j.items)wlSaet(j.items);}else{WL[key]="ok";wlSet(key,"ok",WL_OK);}});}).catch(function(){WL[key]="ok";wlSet(key,"ok",WL_OK);});return;}
var set=function(st,html){if(st==="err"){delete WL[key];}else WL[key]=st;wlSet(key,st==="err"?"idle":st,html);};
if(WL_NEED&&!again){wlPopup(b,key,set);return;}if(again)WL[key+"#again"]=1;set("busy","Lægger på din Plex watchlist …");
fetch("/api/watchlist",{method:"POST",credentials:"same-origin",headers:{"Content-Type":"application/json"},body:JSON.stringify(body)}).then(function(r){return r.json().catch(function(){return{};}).then(function(j){return{r:r,j:j};});}).then(function(o){
if(o.r.ok){set("ok",WL_OK);buddyFra("liste");bfTost("hjerte","Tilføjet til din Plex watchlist");if(o.j&&o.j.items)wlSaet(o.j.items);return;}
if(o.r.status===401&&o.j.detail&&o.j.detail.need==="plex"&&!again){wlPopup(b,key,set);return;}
set("err",ic("p",16)+" Prøv igen – "+esc(typeof o.j.detail==="string"?o.j.detail:"det lykkedes ikke"));}).catch(function(){set("err",WL_IDLE);});}
function plexBtn(x){return x.plex&&x.plex.url?"<a class='go' style='margin-top:10px' href='"+esc(x.plex.url)+"' target='_blank' rel='noopener'><b>Se den nu i Plex</b><span>"+(x.plex.library?"Ligger i biblioteket "+esc(x.plex.library):"")+"</span></a>":"";}
function etaHtml(x,big){if(x.phase==="klar")return "<span class='tag g'>KLAR</span>";if(x.delayed)return "<span class='tag late'>FORSINKET</span>";
return ENDS[x.id]?"<span class='"+(big?"big":"cl")+"' data-end='"+ENDS[x.id]+"'>"+clock((ENDS[x.id]-Date.now())/1000)+"</span>":"";}
var CXL=null,CXE={};
function cxlHtml(x){if(!x.can_cancel||x.phase==="klar")return "";
if(CXL===x.id)return "<div class='cxl'><span>Vil du fortryde <b>"+esc(x.title)+"</b>? "+(PTon()?"Du får dine point tilbage.":"Du får ønsket tilbage.")+"</span><div class='row' style='margin-top:8px;gap:8px'><button type='button' class='bt' data-a='cxy' data-id='"+x.id+"'>Ja, fortryd</button><button type='button' class='bt' data-a='cxn'>Nej</button></div></div>";
return "<button type='button' class='bt cxb' data-a='cx' data-id='"+x.id+"'>✕ Fortryd ønsket</button><p class='cxh'>Du kan fortryde, indtil vi begynder at hente.</p>"+(CXE[x.id]?"<p class='mu' style='color:#FF8A8A;margin:6px 0 0'>"+esc(CXE[x.id])+"</p>":"");}
function cancelWish(b){var id=+b.getAttribute("data-id");b.disabled=true;b.textContent="Fortryder …";
fetch("/api/konto/fjern",{method:"POST",credentials:"same-origin",headers:{"Content-Type":"application/json"},body:JSON.stringify({id:id})}).then(function(r){return r.json().catch(function(){return{};}).then(function(j){return{r:r,j:j};});}).then(function(o){
CXL=null;if(!o.r.ok)CXE[id]=typeof o.j.detail==="string"?o.j.detail:"Det lykkedes ikke. Prøv igen om lidt.";else delete CXE[id];
if(o.r.ok&&typeof KAL!=="undefined"){KAL=null;try{loadKal();}catch(e){}}
return refreshMine();}).catch(function(){CXL=null;CXE[id]="Det lykkedes ikke. Prøv igen om lidt.";}).then(function(){if(VIEW==="start")startView();else if(VIEW==="done"){if(MINE.some(function(m){return m.id===id;}))refreshLive();else{hist=[];startView();}}});}
function reCx(){if(VIEW==="done")refreshLive();else startView();}
function wHid(){return (window.S365P&&S365P.wish_hidden)||[];}
function wishesHtml(){var L=MINE.filter(function(x){return !(x.phase==="klar"&&wHid().indexOf(String(x.id))>=0);});if(!L.length)return "";var h="<h2>Dine ønsker</h2><div class='wl'>";
L.forEach(function(x){h+="<div class='wi' style='flex-direction:column;align-items:stretch'><div class='row' style='justify-content:space-between'><div><b>"+esc(x.title)+"</b><span class='mu'>"+esc(x.what)+" · "+esc(phaseText(x))+"</span></div>"+etaHtml(x)+"</div>"+
(x.steps&&x.phase!=="klar"?stepsHtml(x)+"<button type='button' class='bt' style='margin-top:8px' data-a='follow' data-id='"+x.id+"'>Følg ønsket og se mens du venter</button>"+cxlHtml(x):"")+(x.phase==="klar"?totHtml(x)+plexBtn(x)+wlFor(x)+"<button type='button' class='bt cxb' data-a='wh' data-id='"+x.id+"'>Fjern fra listen</button>":"")+"</div>";});
return h+"</div><p class='mu'>Tiden kommer direkte fra vores servere og rettes løbende. Du får besked her og i Min konto, når den ligger i Plex.</p>";}
function personView(id){show("p","<div class='ld'>Henter …</div>",true);
api("person",{id:id}).then(function(d){if(!ov||VIEW!=="p")return;var h="<div class='phd'><span class='pph' style=\"background-image:url('"+esc(d.photo)+"')\"></span><div><div class='mu'>"+esc(d.job.toUpperCase())+"</div><h1>"+esc(d.name)+"</h1>"+
(d.born?"<div class='mu'>Født "+esc(dkDate(d.born))+(d.place?" · "+esc(d.place):"")+"</div>":"")+"</div></div>"+(d.bio?"<p class='mu' style='font-size:14px'>"+esc(d.bio)+"</p>":"");
(d.rows||[]).forEach(function(r){h+="<h2>"+esc(r.title)+"</h2><div class='prow'>"+r.items.map(pcard).join("")+"</div>";});
if(!(d.rows||[]).length)h+="<p class='mu'>Vi fandt ingen film eller serier.</p>";bd.innerHTML=h;}).catch(function(e){if(ov&&VIEW==="p")bd.innerHTML="<div class='ld'>"+esc(e.message)+"</div>";});}
function dkDate(t){var m=/^(\d{4})-(\d{2})-(\d{2})/.exec(t||"");return m?(+m[3])+". "+["januar","februar","marts","april","maj","juni","juli","august","september","oktober","november","december"][+m[2]-1]+" "+m[1]:t;}
var FS=null,FS_G=null,FSF=null;
function shortEta(v){v=Math.max(60,v);if(v<3600)return "CA. "+Math.round(v/60)+" MIN";if(v<86400)return "CA. "+Math.round(v/3600)+" T";return "CA. "+Math.round(v/86400)+" DAGE";}
function pcard(x){return "<button type='button' class='sgc' data-a='t' data-k='"+x.type+"' data-id='"+x.id+"'><span class='sgp' style=\"background-image:url('"+esc(x.poster)+"')\">"+
(x.eta!=null?"<i>"+esc(shortEta(x.eta))+"</i>":"")+"</span><b>"+esc(x.title)+"</b><span class='mu'>"+esc(x.sub||x.year||"")+"</span></button>";}
function fsHtml(){if(!FS)return "";var h="";
if(FS.genres&&FS.genres.length){h+="<div class='chips gch'><button type='button' class='ch"+(FS_G?"":" g")+"' data-a='fg' data-g=''>Til dig</button>";
FS.genres.forEach(function(g){h+="<button type='button' class='ch"+(String(FS_G)===String(g.id)?" g":"")+"' data-a='fg' data-g='"+g.id+"'>"+esc(g.name)+"</button>";});h+="</div>";}
(FS.rows||[]).forEach(function(r){h+="<h2>"+esc(r.title)+"</h2><div class='prow'>"+r.items.map(pcard).join("")+"</div>";});
if(FS_G&&!(FS.rows||[]).length)h+="<p class='mu'>Ingen forslag i den genre lige nu.</p>";return h;}
function loadFs(){var g=FS_G;api("forslag",g?{genre:+g}:{}).then(function(j){if(g!==FS_G)return;FS=j;if(!g)FSF=j;if(ov&&VIEW==="start")startView();paintFront();}).catch(function(){});}
function frontRow(j){return j&&(j.front||(j.rows&&j.rows[0]))||null;}
function paintFront(){var r=frontRow(FSF),hyOn=HY&&HY.length;document.querySelectorAll("[data-s365-find-bar]").forEach(function(hh){var fr=hh.shadowRoot&&hh.shadowRoot.querySelector(".fr");if(!fr)return;
if(!r||hyOn){fr.innerHTML="";return;}var items=r.items.map(pcard).join("");fr.innerHTML="<h4>"+esc(r.title)+"</h4><div class='prow run'>"+items+(r.items.length>=4?items:"")+"</div>";autoRun(fr.querySelector(".prow"),r.items.length>=4);});
TK=r?r.items:[];TKI=0;paintTicker();}
function autoRun(el,loop){if(!loop||!el||(window.matchMedia&&matchMedia("(prefers-reduced-motion: reduce)").matches))return;var hold=0,last=0;
function stop(){hold=Date.now()+4000;}el.addEventListener("pointerdown",stop,{passive:true});el.addEventListener("wheel",stop,{passive:true});el.addEventListener("touchstart",stop,{passive:true});
el.addEventListener("mouseenter",function(){hold=Infinity;});el.addEventListener("mouseleave",function(){hold=Date.now()+800;});
var acc=0;(function step(t){if(!el.isConnected)return;var dt=last?Math.min(64,t-last):16;last=t;if(Date.now()>hold&&document.visibilityState==="visible"){acc+=dt*0.03;if(acc>=1){var n=Math.floor(acc);acc-=n;el.scrollLeft+=n;var half=el.scrollWidth/2;if(el.scrollLeft>=half)el.scrollLeft-=half;}}requestAnimationFrame(step);})(0);}
var TK=[],TKI=0,TKR=null,TK_OFF=false;try{TK_OFF=localStorage.getItem("s365_tk_off")==="1";}catch(e){}
function tickerSetup(r){TKR=r;var t=r.querySelector(".tk");
t.addEventListener("click",function(e){if(e.target.closest(".tx")){TK_OFF=true;try{localStorage.setItem("s365_tk_off","1");}catch(x){}paintTicker();return;}var x=tkL()[TKI];if(x){open();title(x.type,x.id);}});
t.addEventListener("keydown",function(e){if(e.key==="Enter"){var x=tkL()[TKI];if(x){open();title(x.type,x.id);}}});
setInterval(function(){if(!tkL().length||TK_OFF||document.visibilityState!=="visible")return;var tt=t.querySelector(".tt");if(tt)tt.style.opacity=0;setTimeout(function(){TKI=(TKI+1)%tkL().length;paintTicker();},300);},6000);}
// 3.35.0: konti med Buddy ser i stedet, hvad der er kommet på Stream365 det seneste døgn – og hvornår (Jesper 6. dec.)
var TKN=[],TKN_AT=0;function tkL(){return window.S365BuddyKonto?TKN:TK;}
function tkHent(){api("nylig",{}).then(function(j){TKN=j&&j.on&&j.items?j.items:[];TKN_AT=Date.now();if(TKI>=TKN.length)TKI=0;paintTicker();}).catch(function(){});}
function tkSiden(x){var s=(x.siden||0)+(Date.now()-TKN_AT)/1000,m=Math.max(1,Math.round(s/60));if(m<60)return "for "+m+" min. siden";var h=Math.round(m/60);return "for "+h+(h===1?" time":" timer")+" siden";}
function tkNyt(x){var e="";if(x.type==="tv"){if(x.afsnit===1)e=x.nr?" · S"+x.nr[0]+" E"+x.nr[1]:" · nyt afsnit";else if(x.afsnit>1)e=" · "+(x.saeson!=null?"sæson "+x.saeson+" · ":"")+x.afsnit+" afsnit";}
return "Tilføjet "+esc(tkSiden(x))+": <b>"+esc(x.title)+"</b>"+esc(e);}
function paintTicker(){if(!TKR)return;var t=TKR.querySelector(".tk"),x=tkL()[TKI];if(TK_OFF||!x){t.innerHTML="";return;}
if(window.S365BuddyKonto){t.setAttribute("aria-label",x.title+" – åbn kortet");t.innerHTML="<span class='tp' style=\"background-image:url('"+esc(x.poster)+"')\"></span><span class='tt'>"+tkNyt(x)+"</span><span class='tx' role='button' aria-label='Skjul linjen'>"+ic("x",14)+"</span>";return;}
t.setAttribute("aria-label",x.title+" – åbn kortet");t.innerHTML="<span class='tp' style=\"background-image:url('"+esc(x.poster)+"')\"></span><span class='tt'>"+esc(x.sub||"Til dig")+": <b>"+esc(x.title)+"</b>"+(x.eta!=null?" · klar "+esc(about(x.eta)):"")+"</span><span class='tx' role='button' aria-label='Skjul forslag'>"+ic("x",14)+"</span>";}
function shopOk(){return !!(LEFT&&!LEFT.family&&window.S365ShopOpen&&window.S365News&&S365News.shop);}
function dkDay(iso){var d=new Date(iso+"T12:00:00");if(isNaN(d))return "";return d.getDate()+". "+["jan.","feb.","mar.","apr.","maj","jun.","jul.","aug.","sep.","okt.","nov.","dec."][d.getMonth()];}
function quotaHtml(){if(!LEFT)return "";   // 2.22.4/2.22.7: ønsker tilbage (film og sæsoner) og hvornår de fornyes
if(LEFT.family)return "<div class='qi'><span class='qn'>∞</span><span><b>Ubegrænsede ønsker</b><small>Ønsk lige så mange film og serier, du vil.</small></span></div>";
if(PTon()){var ty=(PT&&PT.typical)||{film:55,ep:12.4};return "<div class='qi'>"+coin(34)+"<span style='min-width:0'><b>"+pn(LEFT.points)+" Stream-point</b><small>En film koster typisk ca. "+pn(ty.film)+" point, et serieafsnit ca. "+String(Math.round(ty.ep))+" point</small></span><button type='button' class='ql' data-a='buyp'>Køb point →</button></div>";}
var f=LEFT.film||0,t=LEFT.tv||0,R=LEFT.renew||{},Q=LEFT.quota||{},sub;
var nx=[R.film,R.tv].filter(Boolean).sort()[0];
if(nx)sub="Næste ønske tilbage "+dkDay(nx);
else if(Q.film||Q.tv)sub="Pakken giver "+(Q.film||0)+" film og "+(Q.tv||0)+" sæson"+((Q.tv||0)===1?"":"er")+" pr. 30 dage";
else sub=(f||t)?"Købte ønsker":"Ingen ønsker i din pakke";
return "<div class='qi'><span class='qp'><span class='qn'>"+f+"</span><small>film</small></span><span class='qp'><span class='qn'>"+t+"</span><small>sæson"+(t===1?"":"er")+"</small></span>"+
"<span style='min-width:0'><b>tilbage</b><small>"+esc(sub)+"</small></span>"+(shopOk()?"<button type='button' class='ql' data-a='shop'>Køb flere →</button>":"")+"</div>";}
function startView(){var h=bcSenesteHtml()+quotaHtml()+
"<h2>Mangler du en film eller serie?</h2><p class='mu'>Søg i alle film og serier – også dem, vi ikke har endnu. Du kan se, om den ligger i Plex, hvornår den udkommer, og hvor hurtigt vi kan have den klar til dig. Det går typisk samme dag – ofte på få minutter – og der er altid danske tekster.</p><p style='margin:6px 0 0'><a href='#' data-a='howto' style='color:var(--mint,#58D9AE);font-weight:700;text-decoration:none'>Sådan ønsker du – se guiden med billeder →</a></p>"+wishesHtml()+kalHtml()+fsHtml();
if(VIEW!=="start"&&!hist.length)VIEW="start";if(VIEW==="start"){var sl=[].map.call(bd.querySelectorAll(".prow"),function(x){return x.scrollLeft;});bd.innerHTML=h;
[].forEach.call(bd.querySelectorAll(".prow"),function(x,i){if(sl[i])x.scrollLeft=sl[i];});bcSync();}else show("start",h,false);}

function doSearch(){var q=qi.value.trim();if(q.length<2){hist=[];VIEW="start";startView();root.querySelector("[data-a=back]").hidden=true;return;}
var my=++sid;hist=[];show("res","<div class='ld'>Søger …</div>");
api("search",{q:q}).then(function(j){if(my!==sid||!ov)return;var r=j.results||[];
if(!r.length&&!(j.people||[]).length){show("res",bcGuideHtml(q)+(bcOn()?bcBro(q,true):"<div class='ld'>Vi fandt ikke noget med “"+esc(q)+"”.<br>Prøv titlen på engelsk eller uden årstal.</div>"));return;}
var h=bcGuideHtml(q);(j.people||[]).forEach(function(p){h+="<button type='button' class='pers' data-a='person' data-id='"+p.id+"'><span class='pav' style=\"background-image:url('"+esc(p.photo)+"')\"></span><span><b>"+esc(p.name)+"</b><span class='mu'>"+esc(p.job)+(p.known&&p.known.length?" · kendt fra "+esc(p.known.join(", ")):"")+"</span><br><span class='tag'>SE FILM OG SERIER</span></span></button>";});
h+="<div class='lst'>";r.forEach(function(x){h+="<button type='button' class='it' data-a='t' data-k='"+x.type+"' data-id='"+x.id+"'><span class='po' style=\"background-image:url('"+esc(x.poster)+"')\"></span><span><b>"+esc(x.title)+"</b>"+
"<span class='mu'>"+(x.type==="tv"?"Serie":"Film")+(x.year?" · "+esc(x.year):"")+"</span><br>"+(x.label?"<span class='tag"+(x.label==="På Plex"?" g":"")+"'>"+esc(x.label.toUpperCase())+"</span>":"<span class='tag'>SE MERE</span>")+"</span></button>";});
show("res",h+"</div>"+(bcNorm(q).split(" ").length>=3?bcBro(q,false):""));}).catch(function(e){if(my===sid&&ov)show("res","<div class='ld'>"+esc(e.message)+"</div>");});}

var T=null;
function title(k,id){show("t","<div class='ld'>Henter …</div>",true);
api("title",{type:k,id:id}).then(function(d){if(!ov)return;T=d;WCF=false;PCF=null;
api("ligner",{type:k,id:id}).then(function(j){if(T===d&&j.items&&j.items.length){d.ligner=j.items;if(VIEW==="t")renderTitle();}}).catch(function(){});
if(d.state==="plex")api("buddy",{type:k,id:id,pid:bPid()}).then(function(j){if(T===d&&j&&j.on){if(j.serie||j.mere)d.buddy=j;if(j.kan_set){d.kset=true;d.bset=j.set||"";}if((d.buddy||d.kset)&&VIEW==="t")renderTitle();}}).catch(function(){});if(d.wish&&d.wish.left)updateLeft(d.wish.left);renderTitle();
if(d.state==="kan"&&(!d.avail||d.avail.found==null||(d.avail.found&&!d.wish.eta&&d.type==="movie")))check();}).catch(function(e){show("t","<div class='ld'>"+esc(e.message)+"</div>");});}
function check(){T.checking=true;renderTitle();api("check",{type:T.type,id:T.id}).then(function(j){if(!ov||!T)return;T.checking=false;T.avail={found:j.found,busy:j.busy};
if(j.wish)T.wish=j.wish;if(j.seasons)T.seasons=j.seasons;if(j.sprog)T.sprog=j.sprog;renderTitle();}).catch(function(){T.checking=false;T.avail={found:null,busy:true};renderTitle();});}
var ST_TXT={plex:"Ligger i Plex",mine:"Ønsket",auto:"Kommer automatisk",ikke_udkommet:"Ikke udkommet"};
function epsHtml(x){if(x==="loading")return "<div class='eps'><span class='mu'>Henter afsnit …</span></div>";if(x==="fejl")return "<div class='eps'><span class='mu'>Afsnittene kan ikke hentes lige nu.</span></div>";
var td=isoToday(),h="<div class='eps'>";(x.episodes||[]).forEach(function(e){var fr=!e.plex&&e.date&&e.date>td,dt=e.date?kortDato(e.date):"";
// 3.56.0: udgivelsesdato på hvert afsnit – "Kommer 18. dec." for det, der ikke er udkommet (Jesper 11. dec.)
h+="<div class='ep"+(e.plex?" in":"")+(fr?" fr":"")+"'><i>"+(e.plex?ic("ok",14):fr?ic("cal",13):"–")+"</i><b>"+e.n+"</b><span>"+esc(e.title||("Afsnit "+e.n))+(dt&&!fr?"<small>"+esc(dt)+"</small>":"")+"</span><em>"+(e.plex?"I Plex":fr?"Kommer "+esc(dt):"Mangler")+"</em></div>";});return h+"</div>";}
function kortDato(d){var m=/^(\d{4})-(\d{2})-(\d{2})/.exec(d||"");if(!m)return "";var y=+m[1]!==new Date().getFullYear()?" "+m[1]:"";return (+m[3])+". "+["jan.","feb.","mar.","apr.","maj","jun.","jul.","aug.","sep.","okt.","nov.","dec."][+m[2]-1]+y;}
function seasonRow(s,o){var st=ST_TXT[s.state]||(o.on?"Klar "+about(s.eta):"Kan ikke skaffes");
if(s.state!=="plex"&&s.inplex)st=s.inplex+" af "+s.episodes+" i Plex · "+st;
var wp=T&&T.wish&&T.wish.points&&T.wish.points.seasons&&T.wish.points.seasons[String(s.n)];
var stH=wp&&o.on?"<span class='spp'>"+pn(wp.points)+" "+coin(14)+"</span>":null;
var op=T&&T.open&&T.open[s.n],can=s.inplex>0||(o.alle&&s.episodes>0&&s.state!=="ikke_udkommet");
return "<div class='sw'><label class='se'>"+(o.box?"<input type='checkbox' data-sn='"+s.n+"'"+(o.on?"":" disabled")+(o.checked?" checked":"")+">":"")+"<span>Sæson "+s.n+(s.episodes?" · "+s.episodes+" afsnit":"")+"</span>"+(stH||"<span class='mu'>"+esc(st)+"</span>")+
(can?"<button type='button' class='sx"+(op?" op":"")+"' data-a='eps' data-sn='"+s.n+"' aria-expanded='"+(op?"true":"false")+"' aria-label='Vis afsnit i sæson "+s.n+"'>"+ic("b",16)+"</button>":"")+"</label>"+(op?epsHtml(op):"")+"</div>";}
function seasonsRO(d){if(d.type!=="tv"||!(d.seasons||[]).some(function(s){return s.inplex>0;}))return "";var h="<div class='ss'>";(d.seasons||[]).forEach(function(s){h+=seasonRow(s,{alle:true});});return h+"</div>";}
function delvisTv(d){return d.type==="tv"&&(d.seasons||[]).some(function(s){return s.inplex>0;});}
function toggleEps(n){if(!T)return;T.open=T.open||{};if(T.open[n]){delete T.open[n];renderTitle();return;}T.open[n]="loading";renderTitle();var id=T.id;
api("season",{type:"tv",id:id,n:n}).then(function(j){if(T&&T.id===id&&T.open&&T.open[n]){T.open[n]=j;renderTitle();}}).catch(function(){if(T&&T.id===id&&T.open&&T.open[n]){T.open[n]="fejl";renderTitle();}});}
function followBtn(d,later){return d.following?"<button type='button' class='bt flw on' style='margin-top:10px;width:100%' data-a='flw'>"+ic("ok",16)+(later?" Gemt i din kalender · Fjern":" Du får besked i din kalender · Stop")+"</button>":
"<button type='button' class='bt flw' style='margin-top:10px;width:100%' data-a='flw'>"+(later?ic("cal",16)+" Gem i min kalender":ic("bell",16)+" Giv mig besked")+"</button>";}
var KAL=null;
function loadKal(){api("kalender",{}).then(function(j){KAL=j.follows||[];if(ov&&VIEW==="start")startView();}).catch(function(){});}
function kalHtml(){var rows=[];MINE.forEach(function(x){if(x.phase!=="klar"&&x.eta!=null){var t=new Date(Date.now()+x.eta*1000);rows.push({chip:"I DAG",t:x.title,s:"Dit ønske · klar ca. kl. "+p2(t.getHours())+":"+p2(t.getMinutes()),a:"follow",id:x.id});}});
(KAL||[]).forEach(function(f){var c=f.ready?"NU":f.plex?"I PLEX":f.date?kalDate(f.date):"SNART";rows.push({chip:c,t:f.title,s:f.text,a:"t",k:f.type,id:f.id,hot:f.ready||f.plex});});
if(!rows.length)return "";var h="<h2>Din kalender</h2><div class='kal'>";rows.forEach(function(r){h+="<button type='button' class='kr"+(r.hot?" hot":"")+"' data-a='"+r.a+"'"+(r.k?" data-k='"+r.k+"'":"")+" data-id='"+r.id+"'><span class='kc'>"+esc(r.chip)+"</span><span><b>"+esc(r.t)+"</b><span class='mu'>"+esc(r.s)+"</span></span></button>";});
return h+"</div><p class='mu' style='font-size:12.5px'>Kun dine egne ønsker og de titler, du følger. Tryk Giv mig besked på en titel for at følge den.</p>";}
function kalDate(t){var m=/^(\d{4})-(\d{2})-(\d{2})/.exec(t||"");return m?(+m[3])+". "+["JAN","FEB","MAR","APR","MAJ","JUN","JUL","AUG","SEP","OKT","NOV","DEC"][+m[2]-1]:"";}
function fejlBtn(){return window.S365Konto?"<button type='button' class='fejl' data-a='fejl'>"+ic("warn",14)+" Meld en fejl ved titlen</button>":"";}
/* 3.2.0: "På vej" efter hvor filmen er (digital udgivelse) + hint om Giv mig besked */
function isoToday(){var t=new Date();return t.getFullYear()+"-"+p2(t.getMonth()+1)+"-"+p2(t.getDate());}
function flwHint(d,what){if(d.following)return "";return "<p class='mu' style='margin-top:8px'>Tryk <b>Giv mig besked</b>, så får du besked i klokken her i guiden, "+(what==="kan"?"når den kan ønskes.":"når den ligger i Plex.")+"</p>";}
function paavejBox(d){var dd=d.dates||{},td=isoToday(),old=new Date(Date.now()-120*864e5).toISOString().slice(0,10),h3,p,dl="";
var base="Den er ønsket og hentes automatisk, ";
if(dd.digital&&dd.digital>td){h3="Venter på digital udgivelse";p=base+"når den udkommer digitalt – du skal ikke gøre noget.";
dl=(dd.theatrical?"🎬 Biografpremiere <b>"+dk(dd.theatrical)+"</b> · ":"")+"💻 Digital udgivelse ca. <b>"+dk(dd.digital)+"</b>";}
else if(!dd.digital&&dd.theatrical&&dd.theatrical>old){h3="Venter på digital udgivelse";p=base+"når den udkommer digitalt – du skal ikke gøre noget. Datoen er ikke annonceret endnu, men film kommer typisk 2–3 måneder efter biografpremieren ("+dk(dd.theatrical)+").";}
else{h3="Vi søger stadig efter den";p="Den er udkommet, og serveren leder af sig selv efter en udgave i god kvalitet med danske tekster. Den er allerede ønsket, så et ønske mere gør det ikke hurtigere.";if(dd.digital)dl="💻 Udkom digitalt <b>"+dk(dd.digital)+"</b>";}
return "<div class='bx'><h3>"+h3+"</h3><p class='mu'>"+p+(dl?"<br>"+dl:"")+"</p>"+flwHint(d,"plex")+followBtn(d)+"</div>";}
function stateBox(d){var w=d.wish||{},L=w.left||{};
if(d.state==="plex")return "<div class='bx'><h3>"+ic("ok")+" Ligger på Stream365</h3><p class='mu'>"+(d.plex&&d.plex.url?"Tryk på knappen, så åbner "+esc(d.title)+" direkte i Plex. God fornøjelse!":"Åbn Plex og søg efter "+esc(d.title)+". God fornøjelse!")+"</p>"+plexBtn(d)+wlBtn(d.type,d.id,d.title,d.year)+setHtml(d)+seasonsRO(d)+fejlBtn()+"</div>";
if(d.state==="mine")return "<div class='bx k'><h3>Du har ønsket den</h3><p class='mu'>Den er på vej. Se nedtællingen under Dine ønsker.</p><div class='bts'><button type='button' class='bt' data-a='home'>Se dine ønsker</button></div></div>";
if(d.state==="paavej")return paavejBox(d);
if(d.state==="auto"&&delvisTv(d))return "<div class='bx'><h3>Delvist på Stream365</h3><p class='mu'>Nogle afsnit ligger i Plex. Resten henter vi selv, når de udkommer – du skal ikke bruge et ønske. Tryk på pilen ved en sæson for at se, hvilke afsnit der ligger klar, og hvornår de næste kommer.</p>"+plexBtn(d)+seasonsRO(d)+flwHint(d,"plex")+followBtn(d)+fejlBtn()+"</div>";
if(d.state==="auto")return "<div class='bx'><h3>Kommer automatisk</h3><p class='mu'>Nye film og serier som denne henter vi selv"+(d.dates&&d.dates.digital?", når den udkommer digitalt "+dk(d.dates.digital):"")+". Du skal ikke bruge et ønske på den.</p>"+flwHint(d,"plex")+followBtn(d)+"</div>";
if(d.state==="ikke_udkommet"){var dd=d.dates||{};return "<div class='bx'><h3>Ikke udkommet endnu</h3><p class='mu'>"+(dd.theatrical?"Biografpremiere: <b>"+dk(dd.theatrical)+"</b><br>":"")+(dd.digital?"Udkommer digitalt: <b>"+dk(dd.digital)+"</b><br>":"")+
(d.next?"Næste afsnit: <b>"+dk(d.next.date)+"</b><br>":"")+"Den kan ønskes, når den er udkommet digitalt.</p>"+flwHint(d,"kan")+followBtn(d)+"</div>";}
if(d.state==="delvist")return "<div class='bx'><h3>Delvist på Stream365</h3><p class='mu'>Nogle afsnit ligger i Plex. Tryk på pilen ved en sæson for at se, hvilke afsnit der ligger klar, og hvornår de næste kommer.</p>"+plexBtn(d)+seasonsRO(d)+fejlBtn()+"</div>";
if(d.checking)return "<div class='bx k'><div class='row'><span class='spin'></span><div><h3>Tjekker om vi kan skaffe den …</h3><span class='mu'>Vi kigger hos vores kilder. Det tager typisk 5–30 sekunder.</span></div></div></div>";
var av=d.avail||{};
if(av.found===false)return "<div class='bx'><h3>Kan ikke skaffes lige nu</h3><p class='mu'>Vi har ikke fundet en god udgave hos vores kilder. Vi leder igen af os selv – tryk Giv mig besked, så kan du se det i din kalender, når den kan ønskes.</p>"+followBtn(d)+"</div>";
if(av.found==null)return "<div class='bx'><h3>Kan ikke tjekkes lige nu</h3><p class='mu'>Prøv igen om lidt.</p><div class='bts'><button type='button' class='bt' data-a='check'>Prøv igen</button></div></div>";
var tv=d.type==="tv",kind=tv?"tv":"film",price=tv?w.price_tv:w.price_film,n=1,eta=w.eta,ss="";
var anyOn=false;if(tv){var sel=d.sel||[];n=sel.length;eta=null;ss="<div class='ss'>";(d.seasons||[]).forEach(function(s){var on=s.state==="kan"&&s.found;if(on)anyOn=true;
if(on&&sel.indexOf(s.n)>=0&&s.eta!=null)eta=Math.max(eta||0,s.eta);
ss+=seasonRow(s,{box:true,on:on,checked:sel.indexOf(s.n)>=0});});ss+="</div>";}
if(tv&&!anyOn)return "<div class='bx'><h3>Kan ikke skaffes lige nu</h3><p class='mu'>Vi har ikke fundet en god udgave af "+((d.seasons||[]).length>1?"de manglende sæsoner":"serien")+" hos vores kilder. Vi leder igen af os selv – tryk Giv mig besked, så kan du se det i din kalender, når den kan ønskes.</p>"+ss.replace(/<input /g,"<input disabled ")+followBtn(d)+"</div>";
if(w.points)return pointBox(d,w,tv,n,eta,ss);
var have=L.family?999:(L[kind]||0),need=Math.max(0,n-have),lbl=tv?(n?"Ønsk "+n+" sæson"+(n===1?"":"er"):"Vælg sæsoner"):"Ønsk filmen";
var sub=eta!=null?"Klar i Plex "+about(eta):"Klar i Plex typisk samme dag";
var foot=L.family?"Du kan fortryde, indtil vi begynder at hente.":need?(w.shop?"Dine ønsker er brugt – du køber "+need+" ønske"+(need===1?"":"r")+" for "+kr(need*price)+" i samme tryk":"Dine ønsker er brugt op denne måned"):
"Bruger "+n+" af dine "+have+" "+(tv?"sæsonønsker":"filmønsker")+" · kan fortrydes";
var part=tv&&(d.seasons||[]).some(function(s){return s.inplex>0;});
var h="<div class='bx k'><h3>"+(part?"Delvist på Stream365 – resten kan ønskes":"Ligger ikke på Stream365 – endnu")+"</h3><p class='mu'>Vi har fundet en god udgave"+(part?" af det, der mangler,":"")+(w.dansk?" med danske tekster":"")+" hos vores kilder. Ønsker du den nu, er den i Plex "+(eta!=null?"om "+about(eta):"typisk samme dag")+".</p>";
if(!tv)h+="<div class='g3'><div><i>KVALITET</i><b>"+esc(w.quality||"HD")+"</b></div><div><i>TEKSTER</i><b>Dansk</b></div><div><i>I PLEX</i><b>"+esc(eta!=null?about(eta).replace("ca. ",""):"i dag")+"</b></div></div>";
h+=selAllHdr(d)+ss;
if(need&&!w.shop&&!L.family)h+="<button type='button' class='go' data-a='shop'><b>Få flere ønsker</b><span>Se pakkerne</span></button>";
else{var wb="<button type='button' class='go' data-a='wish'"+(tv&&!n?" disabled":"")+"><b>"+(need?lbl+" · "+kr(need*price):lbl)+"</b><span>"+ic("clock",13)+" "+esc(sub)+"</span></button>";
h+=(tv&&!n)?wb:wcf(esc(tv?n+" sæson"+(n===1?"":"er")+" af "+d.title:d.title),need?kr(need*price):"",wb);}
h+=(WCF?"":"<p class='mu' style='text-align:center'>"+esc(foot)+"</p>")+(need&&w.shop?"<div class='bts'><button type='button' class='bt' data-a='shop'>Se pakker – fra 1,40 kr. pr. ønske</button></div>":"")+"<div class='err' id='werr' role='alert'></div>"+followBtn(d,true)+"</div>";
return h;}
function wcf(what,cost,btn){   // 3.3.6: "Ønsk …?" med Ja / Annuller, så man kan nå at ombestemme sig
var mm=bMaa();   // 3.60.0: profiler, der ikke må ønske, eller hvor admin skal godkende
if(!mm.oensk)return "<p class='mu' style='margin-top:12px;padding:12px 14px;border-radius:14px;border:1px solid var(--line,#262A30)'>"+(mm.kode?"Ønsker fra \"Hele familien\" kræver admin-koden. Tryk på Skift profil, og vælg admin-profilen.":"Din profil må ikke ønske. Spørg den, der har admin-profilen.")+"</p>";
if(mm.oensk===2){if(!WCF)return btn.replace("data-a='wish'","data-a='wcf'").replace("<b>Ønsk ","<b>Bed admin om ");
return "<div class='ocf' style='margin-top:12px'><span>Send <b>"+what+"</b> til godkendelse? Admin skal sige ja, før den bliver ønsket"+(cost?" for "+cost:"")+".</span><div class='row' style='gap:8px;margin-top:10px'><button type='button' class='bt og' data-a='wish'>Ja, send</button><button type='button' class='bt' data-a='wcfno'>Annuller</button></div></div>";}
if(!WCF)return btn.replace("data-a='wish'","data-a='wcf'");
return "<div class='ocf' style='margin-top:12px'><span>Ønsk <b>"+what+"</b>"+(cost?" for "+cost:"")+"? Du kan fortryde, indtil vi begynder at hente.</span><div class='row' style='gap:8px;margin-top:10px'><button type='button' class='bt og' data-a='wish'>Ja, ønsk</button><button type='button' class='bt' data-a='wcfno'>Annuller</button></div></div>";}
function ptPrice(d){var P=(d.wish||{}).points||{};if(d.type!=="tv")return {p:P.film||0,before:P.film||0,disc:0};
var sel=d.sel||[],before=0,eps=0;sel.forEach(function(n){var x=(P.seasons||{})[String(n)];if(x){before+=x.points;eps+=x.missing||0;}});var disc=0;
(P.season_disc||[]).forEach(function(r){if(sel.length>=r[0])disc=Math.max(disc,+r[1]);});
return {p:before?Math.max(1,Math.ceil(+(before*(1-disc/100)).toFixed(6))):0,before:before,disc:disc,eps:eps};}
function singleKr(p,P){return Math.round(p*(P.point_kr||0.1)*(1+(P.single_pct||10)/100)*100)/100;}
function bestBuy(need,L){var best=null,cur=[];   // 3.1.0: billigste pakker, der dækker det, der mangler
function go(i,pts,kr){if(best&&kr>=best.kr)return;if(pts>=need){best={pts:pts,kr:Math.round(kr*100)/100,list:cur.slice()};return;}if(i>=L.length)return;
var mx=Math.min(12,Math.ceil((need-pts)/L[i].points));for(var k=mx;k>=0;k--){for(var j=0;j<k;j++)cur.push(i);go(i+1,pts+k*L[i].points,kr+k*L[i].price);cur.length-=k;}}
go(0,0,0);return best;}
/* 3.3.5: Vælg alle / Fravælg alle over sæsonlisten – også for familie (ubegrænset) og uden point */
function selAllHdr(d){if(d.type!=="tv")return "";var can=(d.seasons||[]).filter(function(s){return s.state==="kan"&&s.found;});if(can.length<2)return "";
var allOn=can.every(function(s){return (d.sel||[]).indexOf(s.n)>=0;});return "<div class='sah'><b>Vælg sæsoner</b><button type='button' class='sall' data-a='selall'>"+(allOn?"Fravælg alle":"✓ Vælg alle")+"</button></div>";}
var PCF=null,WCF=false;   // 3.3.6: WCF = åben bekræftelse af et almindeligt ønske
   // åben bekræftelse i pointkortet: "pk" (køb og ønsk) eller "single"
function pointBox(d,w,tv,n,eta,ss){var P=w.points,q=ptPrice(d),bal=P.balance||0,ok=bal>=q.p;   // 3.0.0 / 3.1.0: Stream-point
var sub=eta!=null?"klar ca. "+about(eta).replace("ca. ",""):"klar typisk samme dag";
var part=tv&&(d.seasons||[]).some(function(s){return s.inplex>0;});
var h="<div class='bx k'><h3>"+(part?"Delvist på Stream365 – resten kan ønskes":"Ligger ikke på Stream365 – endnu")+"</h3>";
// 3.43.0: én linje i stedet for et afsnit og tre bokse – kvalitet, tekster og hvornår den er klar står ét sted
h+=tv?"<p class='mu'>Vi har fundet en god udgave"+(part?" af det, der mangler,":"")+(w.dansk?" med danske tekster":"")+" hos vores kilder. Ønsker du den nu, er den i Plex "+(eta!=null?"om "+about(eta):"typisk samme dag")+".</p>"
:"<div class='ln1'>"+esc([w.quality||"HD","Danske tekster","I Plex "+(eta!=null?"om "+about(eta):"typisk samme dag")].join(" · "))+"</div>";
if(tv)h+=selAllHdr(d);
h+=ss;
if(tv&&!n)return h+"<button type='button' class='go' disabled><b>Vælg sæsoner</b><span>Prisen står ved hver sæson</span></button>"+followBtn(d,true)+"</div>";
// kvitteringen
var r="<div class='rc'>";
if(tv){r+="<div class='rl'><span>"+n+" sæson"+(n===1?"":"er")+(q.eps?" · "+q.eps+" afsnit":"")+"</span><b>"+pn(q.before)+" point</b></div>";
if(q.disc)r+="<div class='rl rdis'><span>Rabat for "+n+" sæsoner (−"+String(q.disc).replace(".",",")+" %)</span><b>−"+pn(q.before-q.p)+"</b></div>";}
else r+="<div class='rl'><span>"+esc(d.title)+(d.runtime?" · "+Math.floor(d.runtime/60)+" t "+(d.runtime%60)+" min":"")+"</span><b>"+pn(q.p)+" point</b></div>";
r+="<div class='rl rtot'><span>I alt</span><b>"+coin(16)+pn(q.p)+" point</b></div>";
r+="<div class='rl rsub'><span>"+(tv&&q.eps?"ca. "+String(Math.round(q.p/q.eps*10)/10).replace(".",",")+" point pr. afsnit · ":"")+esc(sub)+"</span></div>";
// rabattip
if(tv){var rest=(d.seasons||[]).filter(function(s){return s.state==="kan"&&s.found&&(d.sel||[]).indexOf(s.n)<0;}).length,nx=null;
(P.season_disc||[]).forEach(function(t){if(t[0]>n&&(nx==null||t[0]<nx[0]))nx=t;});
if(nx&&rest>=nx[0]-n)r+="<div class='tip'>Tip: vælg "+(nx[0]-n)+" sæson"+(nx[0]-n===1?"":"er")+" mere, og få "+String(nx[1]).replace(".",",")+" % rabat</div>";}
// 3.43.0, film: prisen står stort på én linje i stedet for kvitteringen – og hvad der mangler, lige ved siden af
if(!tv)r="<div><div class='prr'><b>"+coin(20)+pn(q.p)+" point</b>"+(ok?"":"<span>Du har "+pn(bal)+" – du mangler "+pn(q.p-bal)+"</span>")+"</div>";
h+=r+"</div>";
var what=tv?(n===1?"sæsonen":n+" sæsoner"):"filmen";
if(ok){h+=wcf(esc(tv?n+" sæson"+(n===1?"":"er")+" af "+d.title:d.title),pn(q.p)+" point","<button type='button' class='go' data-a='wish'><b>Ønsk "+(tv?n+" sæson"+(n===1?"":"er"):"filmen")+" · "+pn(q.p)+" point</b><span>"+ic("clock",13)+" Klar i Plex "+esc(sub.replace("klar ",""))+"</span></button>");
h+="<p class='mu' style='text-align:center'>Du har "+pn(bal)+" point – bagefter "+pn(bal-q.p)+". Kan fortrydes, indtil vi begynder at hente.</p>";}
else{var need=q.p-bal,bb=bestBuy(need,P.packages||[]),one=singleKr(q.p,P);
if(tv)h+="<div class='miss'>Du har "+pn(bal)+" point – du mangler "+pn(need)+"</div>";
if(bb){var parts={};bb.list.forEach(function(i){var x=P.packages[i].points;parts[x]=(parts[x]||0)+1;});
var ptxt=Object.keys(parts).sort(function(a,b){return b-a;}).map(function(x){return (parts[x]>1?parts[x]+" × ":"")+pn(+x);}).join(" + ");
var save=Math.round((one-bb.kr)*100)/100;
h+="<div class='opt best'><span class='obadge'>Billigst</span><div class='oh'><b>Køb "+pn(bb.pts)+" point og ønsk</b><b>"+krs(bb.kr)+"</b></div><div class='os'>"+(bb.list.length>1?ptxt+" point · ":"")+(save>0?"du sparer "+krs(save)+" · ":"")+pn(bal+bb.pts-q.p)+" point tilbage bagefter</div>";
h+=PCF==="pk"?"<div class='ocf'><span>Køb "+pn(bb.pts)+" point for "+krs(bb.kr)+" og ønsk "+what+"? Beløbet lægges på din næste betaling.</span><div class='row' style='gap:8px;margin-top:8px'><button type='button' class='bt og' data-a='pkwish' data-pk='"+bb.list.join(",")+"'>Ja, køb og ønsk</button><button type='button' class='bt' data-a='pcfno'>Annuller</button></div></div>"
:"<button type='button' class='bt og' style='width:100%;margin-top:8px' data-a='pcf' data-v='pk'>Køb og ønsk – "+krs(bb.kr)+"</button>";
h+="</div>";}
h+="<div class='opt'><div class='orw'><div><div class='oh'><b>Køb kun "+(tv?(n===1?"denne sæson":"disse sæsoner"):"denne film")+"</b></div><div class='os'>"+krs(one)+" · enkeltkøb koster "+(P.single_pct||10)+" % ekstra</div></div>"+
(PCF==="single"?"":"<button type='button' class='bt' data-a='pcf' data-v='single' aria-label='Køb for "+krs(one)+"'>Køb</button>")+"</div>";
h+=PCF==="single"?"<div class='ocf'><span>Køb "+what+" for "+krs(one)+"? Beløbet lægges på din næste betaling.</span><div class='row' style='gap:8px;margin-top:8px'><button type='button' class='bt og' data-a='single'>Ja, køb for "+krs(one)+"</button><button type='button' class='bt' data-a='pcfno'>Annuller</button></div></div>"
:"";
h+="</div><p class='mu' style='text-align:center;font-size:12.5px'>Beløbet lægges på din næste betaling · <a href='#' data-a='buyp' style='color:var(--mint,#58D9AE)'>Se alle pakker</a></p>";}
return h+"<div class='err' id='werr' role='alert'></div>"+followBtn(d,true)+"</div>";}
var PKSEL=null,PKDONE=null;
// 3.59.0 (Jesper 12. dec.: "Point shoppen er godkendt"): saldoen stort øverst, pakkerne som kort med hvad de rækker til, bekræftelse med saldoen bagefter, kvittering
function ptRaek(n,P){var ty=(P&&P.typical)||{film:55,ep:6.2},f=Math.floor(n/Math.max(1,ty.film)),ss=Math.floor(n/Math.max(1,Math.min((P&&P.season_cap)||250,Math.round(ty.ep*16))));
return f+" film eller "+ss+" sæson"+(ss===1?"":"er");}
function buyHtml(){var P=PT||{},L=P.packages||[],base=P.point_kr||0.1,bal=P.balance||(LEFT&&LEFT.points)||0;
var h="<div class='psb'>"+coin(52)+"<span><small>DU HAR</small><b>"+pn(bal)+" point</b><i>Rækker til ca. "+ptRaek(bal,P)+"</i></span></div>";
if(PKDONE)h+="<div class='pok' role='status'>"+ic("ok",20)+"<span>"+esc(PKDONE)+"</span></div>";
if(!bMaa().koeb)return h+"<p class='mu' style='margin-top:12px;padding:12px 14px;border-radius:14px;border:1px solid var(--line,#262A30)'>"+(bMaa().kode?"Køb af point kræver admin-koden. Tryk på Skift profil, og vælg admin-profilen.":"Din profil må ikke købe point. Spørg den, der har admin-profilen.")+"</p>";
h+="<h2>Vælg en pakke</h2><div class='pkl'>";
var pcs=L.map(function(x){var full=x.points*base;return full>x.price?Math.round((1-x.price/full)*100):0;}),mx=Math.max.apply(null,pcs.concat([0]));
L.forEach(function(x,i){var pc=pcs[i],best=pc>0&&pc===mx;
h+="<button type='button' class='pk"+(best?" best":"")+(PKSEL===i?" on":"")+"' data-a='pk' data-n='"+i+"' aria-pressed='"+(PKSEL===i)+"'><span class='pkp'><span><b>"+pn(x.points)+"</b> point"+(best?"<span class='pkb'>Bedste pris</span>":"")+"</span><em>Ca. "+ptRaek(x.points,P)+"</em></span><span class='pkr'><b>"+krs(x.price)+"</b>"+(pc?"<i>Spar "+pc+" %</i>":"<u>Uden rabat</u>")+"</span></button>";});
h+="</div><p class='mu' style='font-size:13px'>Beløbet lægges på din næste betaling. Pointene virker med det samme.</p>";
var ty=P.typical||{film:55,ep:6.2};
h+="<div class='pru'><div>En film koster typisk ca. "+pn(ty.film)+" point, et serieafsnit ca. "+String(Math.round(ty.ep))+" point.</div><div>Højst "+pn(P.season_cap||250)+" point pr. sæson, og rabat ved flere sæsoner.</div><div>Pointene udløber aldrig. Købte point kan ikke returneres eller veksles til penge.</div><div>Fortryder du et ønske, før vi begynder at hente, får du pointene tilbage.</div></div>";
if(P.history&&P.history.length){h+="<h2>Dine seneste bevægelser</h2><div class='wl'>";P.history.slice(0,8).forEach(function(x){var dl=x.delta||0;
h+="<div class='wi'><span><b>"+esc(x.label)+"</b><span class='mu' style='font-size:12.5px;display:block'>"+esc(x.text)+"</span></span><span class='cl' style='font-size:16px'>"+(x.kind==="enkeltkoeb"?krs(x.amount):x.kind==="fortryd"?"+"+pn(x.points):(dl>0?"+":"")+pn(dl))+"</span></div>";});h+="</div>";}
if(PKSEL!=null&&L[PKSEL]){var x=L[PKSEL];h+="<div class='pcs'><h3>Køb "+pn(x.points)+" point for "+krs(x.price)+"?</h3><span class='mu'>Beløbet lægges på din næste betaling. Pointene virker med det samme og kan ikke returneres.</span><div class='saf'><span class='mu'>Din saldo bagefter</span><b>"+pn(bal+x.points)+" point</b></div><button type='button' class='bt ja' data-a='pkgo'>Ja, køb</button><button type='button' class='bt' data-a='pkno'>Annuller</button><div class='err' id='perr' role='alert'></div></div>";}
return h;}
function buyView(){PKSEL=null;PKDONE=null;show("buy",buyHtml(),true);loadPT().then(function(){if(VIEW==="buy")bd.innerHTML=buyHtml();});}
function buyNow(b){var x=(PT.packages||[])[PKSEL];if(!x)return;b.disabled=true;b.textContent="Køber …";
api("pointkoeb",{n:PKSEL}).then(function(j){PT=j.info||PT;updateLeft({points:j.balance,film:0,tv:0});PKSEL=null;
var fra=hist.length?hist[hist.length-1]:null;
if(fra&&fra.v==="t"&&T){back();if(T){T.wish=T.wish||{};if(T.wish.points)T.wish.points.balance=j.balance;renderTitle();}}
else{PKDONE=pn(x.points)+" point er lagt på din konto. "+krs(x.price)+" kommer på din næste betaling.";if(VIEW==="buy"){bd.innerHTML=buyHtml();bd.scrollTop=0;}}})
.catch(function(e){b.disabled=false;b.textContent="Ja, køb";var er=root.getElementById("perr");if(er)er.textContent=e.message;});}
function singleHtml(){var d=T,P=(d.wish||{}).points||{},q=ptPrice(d),one=singleKr(q.p,P),L=P.packages||[],base=P.point_kr||0.1;
var what=esc(d.title)+(d.type==="tv"?" – sæson "+(d.sel||[]).join(", "):"");
var h="<div class='bx k'><h3>Køb "+what+" for "+krs(one)+"?</h3><p class='mu'>Enkeltkøb koster "+(P.single_pct||10)+" % ekstra. Med en pakke betaler du mindre for det samme:</p><div class='cmp'>";
h+="<div class='me'><span>Enkeltkøb</span><b>"+krs(one)+"</b></div>";var best=null;
L.forEach(function(x,i){var v=Math.round(q.p*x.price/x.points*100)/100;if(best==null||v<best.v)best={i:i,v:v};});
L.forEach(function(x,i){var v=Math.round(q.p*x.price/x.points*100)/100;h+="<div"+(best&&best.i===i?" class='best'":"")+"><span>"+pn(x.points)+" point · "+krs(x.price)+"</span><span>"+krs(v)+"</span></div>";});
h+="</div><p class='mu' style='font-size:12.5px'>Beløbet lægges på din næste betaling. Fortryder du ønsket, før vi begynder at hente, fjernes beløbet igen.</p>";
h+="<div class='row' style='gap:8px;flex-wrap:wrap'><button type='button' class='bt' data-a='singlego' style='background:#58D9AE;color:#062219;border-color:#58D9AE'>Ja, køb for "+krs(one)+"</button><button type='button' class='bt' data-a='buyp'>Se pakker</button></div><div class='err' id='werr' role='alert'></div>";
return h+"<p style='text-align:center;margin-top:10px'><button type='button' class='fejl' data-a='back' style='text-decoration:none'>Annuller</button></p></div>";}
function ytFail(){if(!ov||!T)return;var tv=root.querySelector(".tv");if(!tv)return;tv.innerHTML="<div class='tvf'><span>Denne trailer må kun ses på YouTube.</span><a class='yt' href='"+esc(T.trailer)+"' target='_blank' rel='noopener'>"+ic("play",16)+" Se den på YouTube</a></div><button type='button' class='tvx' data-a='trx' aria-label='Luk trailer'>"+ic("x",18)+"</button>";var a=tv.querySelector(".yt");if(a)a.focus();}
window.addEventListener("message",function(e){if(!/^https:\/\/www\.youtube(-nocookie)?\.com$/.test(e.origin))return;var m;try{m=typeof e.data==="string"?JSON.parse(e.data):e.data;}catch(_){return;}if(m&&m.event==="onError")ytFail();});
function playTrailer(b){var d=T;if(!d||!d.trailer_key)return;var hero=b.closest(".hero");if(!hero)return;var tv=document.createElement("div");tv.className="tv";
var src="https://www.youtube-nocookie.com/embed/"+encodeURIComponent(d.trailer_key)+"?autoplay=1&playsinline=1&rel=0&modestbranding=1&enablejsapi=1&hl=da&cc_lang_pref=da&origin="+encodeURIComponent(location.origin);
tv.innerHTML="<iframe title='Trailer: "+esc(d.title)+"' src='"+src+"' allow='autoplay; encrypted-media; picture-in-picture; fullscreen' allowfullscreen referrerpolicy='strict-origin-when-cross-origin'></iframe><button type='button' class='tvx' data-a='trx' aria-label='Luk trailer'>"+ic("x",18)+"</button>";
hero.parentNode.replaceChild(tv,hero);var f=tv.querySelector("iframe");f.addEventListener("load",function(){try{f.contentWindow.postMessage(JSON.stringify({event:"listening",id:"s365",channel:"widget"}),"*");}catch(_){}});
var bdx=root.querySelector(".bd");if(bdx)bdx.scrollTop=0;}
// 3.11.0: originalsprog på alle kort; dansk tale kun på familiefilm og animation (Jespers valg 1a/2c/3a, 3. dec.)
function sprogLine(d){var g=d.sprog;if(!g)return "";var p=[];
if(g.familie&&g.dansk===true)p.push("<span class='sg ja'>"+(g.kilde==="udgave"?"Findes med dansk tale":"Dansk tale")+"</span>");
if(g.familie&&g.dansk===false)p.push("<span class='sg nej'>"+(g.kilde==="udgave"?"Ikke fundet med dansk tale":"Kun "+esc((g.tale&&g.tale.length?g.tale.join(" og "):g.orig)||"original")+" tale")+"</span>");
if(g.orig)p.push("<span class='so'>Originalsprog: "+esc(g.orig)+"</span>");
return p.length?"<div class='sp'>"+p.join("")+"</div>":"";}
// 3.24.0 – Buddy på titelkortet: "Fortsæt filmserien" og "Mere som denne". Vises kun for konti, hvor Buddy er slået til i Fangarr.
// Målingen: rækken meldes "synlig" én gang, når den faktisk er på skærmen, og hvert tryk meldes med listens nummer. Fejler noget, sker der ingenting.
var BSET={},BFRA=null,BHV={};
function bPid(){var p=window.S365Profil;return p&&typeof p.pid==="number"?p.pid:undefined;}   // 3.25.0: den valgte profil (Hvem ser?)
function bEv(l,hvad,k,id){if(!l)return;try{api("buddyh",{liste:l,hvad:hvad,type:k||undefined,id:id||undefined}).catch(function(){});}catch(e){}}
function bRow(x,l,i,sub,test){return "<div class='bur'><button type='button' class='buc' data-a='t' data-k='"+x.type+"' data-id='"+x.id+"' data-bl='"+(l||0)+"'><span class='bup' style=\"background-image:url('"+esc(x.poster)+"')\"></span>"+
"<span class='but'><b>"+esc(x.title)+"</b><span class='mu'>"+esc([x.year,x.type==="tv"?"Serie":"",x.set?"Set":""].filter(Boolean).join(" · "))+"</span>"+(sub?"<span class='bug'>"+esc(sub)+"</span>":"")+"</span></button>"+
(test&&x.hvorfor?"<button type='button' class='buh' data-a='bhv' data-i='"+i+"'>Hvorfor fik jeg den?</button>"+(BHV[x.type+":"+x.id]?"<pre class='bux'>"+esc(x.hvorfor)+"</pre><button type='button' class='buh' data-a='bkop' data-i='"+i+"'>Kopiér til Claude</button>":""):"")+"</div>";}
// 3.39.0: "Har set den" på titelkortet – skriver kun i set-registeret (aldrig smag). Det seneste tryk kan fortrydes, så længe kortet er åbent
function setHtml(d){if(!d.kset)return "";if(d.bset==="mig")return "<div class='bsr' role='status'><span>"+ic("ok",16)+" "+(d.bnu?"Markeret som set – jeg foreslår dig den ikke igen":"Du har set den")+"</span><button type='button' class='bsf' data-a='tsf'>"+(d.bnu?"Fortryd":"Har ikke set den")+"</button></div>";
return "<button type='button' class='bt wlb bsb' style='margin-top:8px;width:100%' data-a='ts'>"+ic("ok",16)+" Har set den</button>";}
function setTryk(fortryd){var d=T;if(!d||d.bvent)return;d.bvent=true;api("bud",{pid:bPid(),hvad:fortryd?"titel_fortryd":"titel",type:d.type,id:d.id,svar:fortryd?(d.bfoer||""):undefined}).then(function(j){d.bvent=false;if(T!==d||!j||!j.ok)return;
d.bset=j.set||"";d.bnu=!fortryd;if(!fortryd)d.bfoer=j.foer||"";renderTitle();var f=root.querySelector(fortryd?"[data-a=ts]":"[data-a=tsf]");if(f)f.focus();if(fortryd){try{document.dispatchEvent(new CustomEvent("s365buddy"));}catch(e){}}else if(HYR){hyFjern(d.type,d.id);hyPaint();}}).catch(function(){d.bvent=false;});}
function buddyHtml(d){var b=d.buddy,h="";if(!b)return h;
if(b.serie)h+="<h2>Fortsæt filmserien</h2><div class='bul' data-bs='"+(b.serie.liste||0)+"'>"+bRow(b.serie,b.serie.liste,-1,b.serie.navn?"Næste film i "+b.serie.navn:"Næste film i rækken",false)+"</div>";
if(b.mere&&b.mere.items&&b.mere.items.length)h+="<h2>Mere som denne</h2>"+(b.mere.faelles?"<p class='buf'>Det har de til fælles: "+esc(b.mere.faelles)+"</p>":"")+"<div class='bul' data-bs='"+(b.mere.liste||0)+"'>"+b.mere.items.map(function(x,i){return bRow(x,b.mere.liste,i,x.grund,b.test);}).join("")+"</div>";
return h;}
function buddySynlig(){var els=bd.querySelectorAll("[data-bs]");if(!els.length)return;
function meld(el){var l=+el.getAttribute("data-bs");if(l&&!BSET[l]){BSET[l]=1;bEv(l,"synlig");}}
if(!("IntersectionObserver" in window)){[].forEach.call(els,meld);return;}
var io=new IntersectionObserver(function(en){en.forEach(function(e){if(e.isIntersecting){meld(e.target);io.unobserve(e.target);}});},{threshold:0.3});
[].forEach.call(els,function(el){if(!BSET[+el.getAttribute("data-bs")])io.observe(el);});}
function buddyTryk(b){var l=+b.getAttribute("data-bl"),k=b.getAttribute("data-k"),id=+b.getAttribute("data-id");if(!l)return;bEv(l,"aaben",k,id);BFRA={l:l,k:k,id:id};}
function buddyFra(hvad){if(BFRA&&T&&T.type===BFRA.k&&T.id===BFRA.id)bEv(BFRA.l,hvad,BFRA.k,BFRA.id);}
function buddyHvorfor(b,kop){var d=T,x=d&&d.buddy&&d.buddy.mere&&d.buddy.mere.items[+b.getAttribute("data-i")];if(!x)return;
if(kop){var t="Buddy – Hvorfor fik jeg den?\nUdgangspunkt: "+d.title+(d.year?" ("+d.year+")":"")+"\n\n"+x.hvorfor;try{navigator.clipboard.writeText(t).then(function(){b.textContent="Kopieret";});}catch(e){b.textContent="Kunne ikke kopiere";}return;}
var key=x.type+":"+x.id;BHV[key]=!BHV[key];renderTitle();}
function renderTitle(){var d=T;if(!d)return;var meta=[d.year,d.runtime?Math.floor(d.runtime/60)+" t "+(d.runtime%60)+" min":"",d.type==="tv"?"Serie":"",(d.genres||[]).join(", ")].filter(Boolean).join(" · ");
var tp=!d.trailer?"":d.trailer_embed?"<button type='button' class='tp' data-a='tr' aria-label='Se trailer'>"+ic("play",16)+"</button>":"<a class='tp' href='"+esc(d.trailer)+"' target='_blank' rel='noopener' aria-label='Se trailer på YouTube'>"+ic("play",16)+"</a>";
var h="<div class='hero' style=\"background-image:url('"+esc(d.backdrop)+"')\">"+tp+"<div class='hi'><span class='po' style=\"background-image:url('"+esc(d.poster)+"')\"></span><div><h1>"+esc(d.title)+"</h1><div class='meta'>"+esc(meta)+
(d.rating?" · <span class='rt'>★ "+String(d.rating).replace(".",",")+"</span>":"")+"</div>"+sprogLine(d)+"</div></div></div>";
// 3.43.0: handlingen står over boksen (tre linjer + Læs mere), så man ser, hvad titlen handler om, før prisen. 3.43.1: på alle titelkort, også titler i Plex (Jesper 10. dec.)
var oen=!!d.overview;
if(oen)h+="<h2>Handling</h2><p class='mu ovc"+(d.ovAlt?" alt":"")+"' style='font-size:14.5px'>"+esc(d.overview)+"</p>"+(!d.ovAlt&&d.overview.length>170?"<button type='button' class='ovm' data-a='ov'>Læs mere</button>":"");
h+=stateBox(d);
if(d.overview&&!oen)h+="<h2>Handling</h2><p class='mu' style='font-size:14.5px'>"+esc(d.overview)+"</p>";
if(d.collection)h+="<p class='mu'>Del af <b>"+esc(d.collection)+"</b></p>";
if(d.cast&&d.cast.length){h+="<h2>Medvirkende</h2><div class='cast'>";d.cast.forEach(function(c){var ini=String(c.name||"").split(/\s+/).filter(Boolean).map(function(w){return w.charAt(0).toUpperCase();});ini=ini.length>1?ini[0]+ini[ini.length-1]:(ini[0]||"");
var inner=(c.photo?"<div style=\"background-image:url('"+esc(c.photo)+"')\"></div>":"<div class='ci' aria-hidden='true'>"+esc(ini)+"</div>")+"<b>"+esc(c.name)+"</b><br><span class='mu'>"+esc(c.role)+"</span>";h+=c.id?"<button type='button' class='ca cab' data-a='person' data-id='"+c.id+"' aria-label='Se alt med "+esc(c.name)+"'>"+inner+"</button>":"<div class='ca'>"+inner+"</div>";});h+="</div>";}
h+=buddyHtml(d);
if(d.ligner&&d.ligner.length)h+="<h2>Ligner – og kan ønskes</h2><div class='prow'>"+d.ligner.map(pcard).join("")+"</div>";
var sc=VIEW==="t"?bd.scrollTop:0;bd.innerHTML=h;bd.scrollTop=sc;buddySynlig();}

function wish(buy,pay,pk){var d=T,b=root.querySelector(pk?"[data-a=pkwish]":pay?"[data-a=single]":"[data-a=wish]"),er=root.getElementById("werr");if(!b||b.disabled)return;b.disabled=true;(b.querySelector("b")||b).textContent="Sender ønsket …";
var w=d.wish||{},L=w.left||{},tv=d.type==="tv",n=tv?(d.sel||[]).length:1,need=L.family?0:Math.max(0,n-(L[tv?"tv":"film"]||0));
api("wish",{type:d.type,id:d.id,seasons:tv?d.sel:undefined,buy:need>0||!!buy,pay:pay||undefined,pk:pk||undefined}).then(function(j){PCF=null;WCF=false;updateLeft(j.left);if(j.points!=null)loadPT();
if(j.venter){show("godk","<div style='text-align:center;padding:26px 6px'>"+bfLev("tommel",96,"margin:0 auto 10px",BF.udtryk.jubel)+"<h2 style='margin:0 0 6px'>Sendt til godkendelse</h2><p class='mu'><b style='color:var(--fg,#F4F5F6)'>"+esc(j.title)+"</b> venter nu på, at admin siger ja"+(j.points!=null?" ("+pn(j.points)+" point)":"")+". Der er ikke trukket point endnu.</p><div class='bts' style='margin-top:16px'><button type='button' class='bt' data-a='home'>Find noget mere</button></div></div>",true);return;}
if(j.request_id&&j.eta!=null)ENDS[j.request_id]=Date.now()+j.eta*1000;done(j);refreshMine().then(refreshLive).catch(function(){});})
.catch(function(e){b.disabled=false;PCF=null;WCF=false;if(pk)loadPT();renderTitle();var x=root.getElementById("werr");if(x)x.textContent=e.status===402?(e.data&&e.data.points!=null?"Du mangler "+pn(e.data.need)+" point.":"Dine ønsker er brugt. Prøv igen – så køber du ønsket samtidig."):e.message;});}
var DONE_ID=null,EXTRA={},FACT=0;
function readyAt(x){if(x.eta==null||x.phase==="klar")return "";var t=new Date(Date.now()+x.eta*1000),hh=t.getHours();
return "<span class='rdy'>Klar til kl. "+p2(hh)+":"+p2(t.getMinutes())+(hh>=16&&hh<=23?" – perfekt til aftenens film":"")+"</span>";}
function liveHtml(){var x=MINE.filter(function(m){return m.id===DONE_ID;})[0];if(!x)return "";
var wait=x.phase!=="klar";
return "<div class='mu' style='letter-spacing:.12em;font-weight:700;margin-top:18px;text-align:center'>"+(x.phase==="klar"?"KLAR I PLEX":x.delayed?"FORSINKET":x.eta===0?"LIGE OM LIDT":"I PLEX OM CA.")+"</div><div style='text-align:center'>"+(x.phase==="klar"||x.delayed?"":etaHtml(x,true))+"</div>"+
"<div style='text-align:center;display:flex;flex-direction:column;align-items:center;gap:8px;margin-top:6px'>"+readyAt(x)+(wait?"<button type='button' class='rul' data-a='rul'>Mens du venter – rul ned ↓</button>":"")+"</div>"+(wait?"<div style='margin-top:12px'>"+cxlHtml(x)+"</div>":"")+
(x.phase==="klar"?totHtml(x):"")+stepsHtml(x)+(x.phase==="klar"?plexBtn(x)+wlFor(x):"");}
function refreshLive(){var el=root&&root.getElementById("live");if(el&&VIEW==="done")el.innerHTML=liveHtml();var x=MINE.filter(function(m){return m.id===DONE_ID;})[0];if(x)loadExtra(x);}
function loadExtra(x){if(!x||!x.tmdb)return;var k=x.type+":"+x.tmdb,w=root&&root.getElementById("wait");if(!w||w.getAttribute("data-k")===k)return;w.setAttribute("data-k",k);
var go=function(d){if(!ov||!root.getElementById("wait"))return;EXTRA[k]=d;w.innerHTML=waitHtml(x,d);var hb=root.getElementById("hero");if(hb&&d.backdrops&&d.backdrops[0])hb.style.backgroundImage="url('"+d.backdrops[0]+"')";};
if(EXTRA[k])go(EXTRA[k]);else api("extra",{type:x.type,id:x.tmdb}).then(go).catch(function(){});}
function posters(list){return "<div class='pr'>"+list.map(function(t){return "<button type='button' class='sgc' data-a='t' data-k='"+t.type+"' data-id='"+t.id+"'><span class='pi' style=\"background-image:url('"+esc(t.poster)+"')\"><span class='pp'>PÅ PLEX</span></span><b>"+esc(t.title)+"</b><span class='mu'>"+esc(t.year+(t.type==="tv"?" · Serie":""))+"</span></button>";}).join("")+"</div>";}
function factsList(x,d){var f=(d.facts||[]).slice();if(d.runtime){var rt=d.runtime,t=new Date(Date.now()+((x.eta||0)*1000)),e=new Date(t.getTime()+rt*60000);
f.push("Varer "+totDur(rt*60)+(x.eta!=null&&x.phase!=="klar"?" – klar kl. "+p2(t.getHours())+":"+p2(t.getMinutes())+", så du er færdig "+p2(e.getHours())+":"+p2(e.getMinutes())+".":"."));}return f;}
function waitHtml(x,d){var h="<h2 id='waitTop' style='margin-top:22px'>"+(x.phase==="klar"?"Mere om filmen":"Mens du venter")+"</h2>",f=factsList(x,d);
if(f.length){h+="<div class='wc vd'><div class='wk' style='color:#F2B84B'>VIDSTE DU?</div><div class='fact' id='fact'>"+esc(f[FACT%f.length])+"</div><div class='dots'>"+f.map(function(_,i){return "<span class='"+(i===FACT%f.length?"on":"")+"'></span>";}).join("")+"</div></div>";}
if(d.also&&d.also.titles&&d.also.titles.length){h+="<div class='wc'><div class='row' style='gap:10px'>"+(d.also.photo?"<span class='ph' style=\"background-image:url('"+esc(d.also.photo)+"')\"></span>":"")+"<div><div class='wk'>OGSÅ MED "+esc(d.also.name.toUpperCase())+" PÅ STREAM365</div><div class='mu' style='font-size:12.5px'>Se dem nu, mens du venter</div></div></div>"+posters(d.also.titles)+"</div>";}
if(d.similar&&d.similar.length){h+="<div class='wc'><div class='wk'>MENS DU VENTER, KAN DU SE …</div><div class='mu' style='font-size:12.5px;margin-top:-6px'>Ligner "+esc((x.title||"").replace(/ \(\d{4}\)$/,""))+" – og ligger allerede i Plex</div>"+posters(d.similar)+"</div>";}
if(d.collection&&d.collection.parts&&d.collection.parts.length>1){h+="<div class='wc'><div class='row' style='justify-content:space-between'><div class='wk' style='color:#F0D39A'>FILMSERIEN</div><span class='mu' style='font-size:12px'>"+esc(d.collection.name)+"</span></div><div class='cp'>"+
d.collection.parts.map(function(p){var lbl={denne:"Ønsket nu",plex:"Ligger i Plex",paavej:"På vej",kan:"Kan ønskes"}[p.state];return "<button type='button' class='cpi "+p.state+"' data-a='t' data-k='movie' data-id='"+p.id+"'><b>Del "+p.n+"</b><span>"+esc(lbl)+"</span></button>";}).join("")+"</div></div>";}
return h;}
function rotateFact(){if(!ov)return;var el=root.getElementById("fact"),x=MINE.filter(function(m){return m.id===DONE_ID;})[0];if(!el||!x)return;var d=EXTRA[x.type+":"+x.tmdb];if(!d)return;var f=factsList(x,d);if(!f.length)return;
FACT++;el.style.opacity=0;setTimeout(function(){el.textContent=f[FACT%f.length];el.style.opacity=1;root.querySelectorAll(".dots span").forEach(function(s,i){s.className=i===FACT%f.length?"on":"";});},300);}
function follow(id,j){DONE_ID=id;FACT=0;var x=MINE.filter(function(m){return m.id===id;})[0]||{};j=j||{};var end=ENDS[id];
show("done","<div class='hero2' id='hero'><span class='hs'></span><span class='hg'></span>"+(j.fresh?"<span class='ch g hb'>"+ic("ok",14)+" Ønsket er sendt</span>":"")+"</div>"+
"<div style='text-align:center'><h1 style='margin-top:6px'>"+(j.fresh?"Den er på vej!":esc(x.title||j.title||""))+"</h1><p class='mu'>"+(j.fresh?esc(j.title)+" er ønsket"+(j.bought?" – og ønsket er købt og lagt på din næste betaling":"")+".":"Følg den trin for trin – tiden kommer direkte fra vores servere.")+"</p></div>"+
"<div id='live'></div><div id='wait'></div>"+
"<div class='bts' style='margin-top:18px'><button type='button' class='bt' data-a='again'>"+ic("p",16)+" Ønsk en til</button><button type='button' class='bt' data-a='home'>Dine ønsker</button></div>"+
"",true);
if(j.fresh){hist=[];root.querySelector("[data-a=back]").hidden=true;}
var el=root.getElementById("live");if(el)el.innerHTML=liveHtml()||(end?"<div style='text-align:center'><span class='big' data-end='"+end+"'>"+clock((end-Date.now())/1000)+"</span></div>":"");if(x.id)loadExtra(x);}
function done(j){follow(j.request_id,{fresh:true,title:j.title,bought:j.bought});}
function doneOld(j){DONE_ID=j.request_id;var end=j.request_id&&ENDS[j.request_id];
show("done","<div style='text-align:center;padding-top:24px'><div class='chips' style='justify-content:center'><span class='ch g'>"+ic("ok",14)+" Ønsket er sendt</span></div>"+
"<h1 style='margin-top:14px'>Den er på vej!</h1><p class='mu'>"+esc(j.title)+" er ønsket"+(j.bought?" – og ønsket er købt og lagt på din næste betaling":"")+".</p>"+
"<div class='mu'>Følg den trin for trin her – tiden kommer direkte fra vores servere.</div>"+
"</div><div id='live'></div>"+
"<div class='bts' style='margin-top:18px'><button type='button' class='bt' data-a='again'>"+ic("p",16)+" Ønsk en til</button><button type='button' class='bt' data-a='home'>Dine ønsker</button></div>"+
"<p class='mu' style='text-align:center'>Du kan fortryde i Min konto, indtil vi begynder at hente.</p>",true);hist=[];root.querySelector("[data-a=back]").hidden=true;
var el=root.getElementById("live");if(el)el.innerHTML=liveHtml()||(end?"<div style='text-align:center'><span class='big' data-end='"+end+"'>"+clock((end-Date.now())/1000)+"</span></div>":"");}

var TICKN=0;setInterval(function(){if(!ov)return;var now=Date.now();root.querySelectorAll(".pb").forEach(function(b){var p=+b.getAttribute("data-pct"),r=+b.getAttribute("data-rate"),a=+b.getAttribute("data-at");
var v=Math.min(p<100?99.9:100,p+r*(now-a)/1000);var f=b.querySelector(".pbf"),n=b.querySelector(".pbn");if(f)f.style.width=v+"%";if(n)n.textContent=Math.floor(v)+" %";});},200);
function tick(){if(!ov)return;var now=Date.now();if(++TICKN%8===0)rotateFact();root.querySelectorAll("[data-since]").forEach(function(el){el.textContent=mmss((now-+el.getAttribute("data-since"))/1000);});root.querySelectorAll("[data-end]").forEach(function(el){var s=(+el.getAttribute("data-end")-now)/1000;
el.textContent=s>0?clock(s):"00:00:00";if(s<=0)el.classList.add("zero");});}
function onChange(e){var c=e.target;if(c.hasAttribute&&c.hasAttribute("data-sn")&&T){var n=+c.getAttribute("data-sn"),s=T.sel||[];s=s.filter(function(x){return x!==n;});if(c.checked)s.push(n);T.sel=s.sort(function(a,b){return a-b;});PCF=null;WCF=false;renderTitle();}}
function onClick(e){if(e.target===ov){close();return;}if(e.target.closest&&e.target.closest("a.go"))buddyFra("plex");var b=e.target.closest&&e.target.closest("[data-a]");if(!b)return;var a=b.getAttribute("data-a");
if(b.tagName==="A"&&b.getAttribute("href")==="#")e.preventDefault();   // 3.59.0: et link med "#" måtte skifte guidens adresse, så "Se alle pakker" ikke åbnede shoppen
if(a.slice(0,2)==="bc"&&bcClick(a,b))return;
if(a==="tr")playTrailer(b);else if(a==="trx")renderTitle();else if(a==="close")close();else if(a==="back")back();else if(a==="t"){buddyTryk(b);title(b.getAttribute("data-k"),+b.getAttribute("data-id"));}
else if(a==="bhv")buddyHvorfor(b,false);else if(a==="bkop")buddyHvorfor(b,true);
else if(a==="wl")addWl(b);
else if(a==="flw"&&T){var on=!T.following,d0=T;b.disabled=true;api("follow",{type:T.type,id:T.id,title:T.title,on:on}).then(function(j){d0.following=j.following;KAL=null;loadKal();if(T===d0)renderTitle();}).catch(function(e){b.disabled=false;b.textContent=e.message;});}
else if(a==="person")personView(+b.getAttribute("data-id"));
else if(a==="ts")setTryk(false);else if(a==="tsf")setTryk(true);
else if(a==="fejl"){var tt=T?T.title+(T.year?" ("+T.year+")":""):"";close();if(window.S365Konto)window.S365Konto.open(null,{form:"fejl",title:tt});}
else if(a==="fg"){FS_G=b.getAttribute("data-g")||null;loadFs();}
else if(a==="eps"){e.preventDefault();toggleEps(+b.getAttribute("data-sn"));}
else if(a==="follow")follow(+b.getAttribute("data-id"));
else if(a==="cx"){CXL=+b.getAttribute("data-id");delete CXE[CXL];reCx();var y=root.querySelector("[data-a=cxy]");if(y)y.focus();}
else if(a==="cxn"){CXL=null;reCx();}
else if(a==="cxy")cancelWish(b);
else if(a==="howto"){e.preventDefault();close();setTimeout(function(){if(window.S365Go){S365Go("oensk-trin");return;}var g=document.getElementById("oensk-trin");if(g){g.scrollIntoView({behavior:"smooth",block:"start"});history.replaceState(null,"","#oensk-trin");}},200);}
else if(a==="wh"){var wid=String(b.getAttribute("data-id"));window.S365P=window.S365P||{};S365P.wish_hidden=wHid().concat([wid]);startView();
 try{fetch("/api/prefs",{method:"POST",credentials:"same-origin",headers:{"Content-Type":"application/json"},body:JSON.stringify({wish_hide:[wid]})});}catch(e){}}
else if(a==="rul"){var wt=root.getElementById("waitTop")||root.getElementById("wait");if(wt)wt.scrollIntoView({behavior:"smooth",block:"start"});}
else if(a==="check")check();else if(a==="wish")wish();
else if(a==="wcf"&&T){WCF=true;PCF=null;renderTitle();var y=root.querySelector(".ocf [data-a=wish]");if(y){y.focus();y.scrollIntoView({block:"center",behavior:"smooth"});}}
else if(a==="wcfno"&&T){WCF=false;renderTitle();}
else if(a==="shop"){if(PTon()){buyView();return;}close();setTimeout(function(){window.S365News&&window.S365News.shop&&window.S365News.shop({});},200);}
else if(a==="buyp")buyView();
else if(a==="pk"){PKSEL=+b.getAttribute("data-n");PKDONE=null;bd.innerHTML=buyHtml();var g=root.querySelector("[data-a=pkgo]");if(g)g.focus();}
else if(a==="pkno"){PKSEL=null;bd.innerHTML=buyHtml();}
else if(a==="pkgo")buyNow(b);
else if(a==="single"&&T)wish(false,"single");
else if(a==="pcf"&&T){PCF=b.getAttribute("data-v");renderTitle();var y=root.querySelector(PCF==="pk"?"[data-a=pkwish]":"[data-a=single]");if(y)y.focus();}
else if(a==="pcfno"&&T){PCF=null;WCF=false;renderTitle();}
else if(a==="ov"&&T){T.ovAlt=true;renderTitle();}
else if(a==="pkwish"&&T)wish(false,null,b.getAttribute("data-pk").split(",").map(Number));
else if(a==="selall"&&T){var cn=(T.seasons||[]).filter(function(x){return x.state==="kan"&&x.found;}).map(function(x){return x.n;});
T.sel=cn.every(function(x){return (T.sel||[]).indexOf(x)>=0;})?[]:cn;PCF=null;WCF=false;renderTitle();}
else if(a==="again"){qi.value="";hist=[];VIEW="start";startView();qi.focus();}
else if(a==="home"){hist=[];VIEW="start";qi.value="";startView();refreshMine().then(function(){if(VIEW==="start")startView();}).catch(function(){});}}

function bar(){var m=document.querySelector(".gmain")||document.querySelector("main")||document.body;
var h=document.createElement("div");h.setAttribute("data-s365-find-bar","");var r=h.attachShadow({mode:"open"});
r.innerHTML="<style>"+BAR_CSS+"</style><div class='w'><button type='button' class='f' aria-haspopup='dialog'>"+ic("s",20)+"<span class='t'><b>Find film eller serie</b><span class='lg'> – Ikke i Plex? Ønsk den her</span></span><span class='l'></span></button></div>";
r.querySelector("button").addEventListener("click",function(e){if(e.target.closest(".l")&&PTon()){window.S365Find.buy();return;}open();});
var glDone=false;window.addEventListener("scroll",function(){if(glDone||window.scrollY<300)return;glDone=true;var b=r.querySelector(".f");b.classList.add("gl");setTimeout(function(){b.classList.remove("gl");},1800);},{passive:true});
var g=document.querySelector(".gbar");function top(){var cs=g&&getComputedStyle(g);h.style.top=(g&&cs.display!=="none"&&(cs.position==="fixed"||cs.position==="sticky")?g.getBoundingClientRect().height:0)+"px";}
top();window.addEventListener("resize",top);
// 3.57.2: toppen kan blive højere, når Drift og klokken er hentet – søgelinjen må aldrig ligge hen over logoet
if(g&&window.ResizeObserver){try{new ResizeObserver(top).observe(g);}catch(e){}}setTimeout(top,1200);setTimeout(top,3500);
m.insertBefore(h,m.firstChild);
var p=document.createElement("div");p.setAttribute("data-s365-find-bar","");var pr=p.attachShadow({mode:"open"});
pr.innerHTML="<style>"+BIG_CSS+"</style><div class='c'><div class='e' id='hi'>"+esc(greet().e)+"</div><h3 id='hq'>"+esc(greet().q)+"</h3>"+
"<span class='rb'><button type='button' class='f' aria-haspopup='dialog'>"+ic("s",22)+"<span class='t'><b>Find film eller serie</b><span class='sub'>Ikke i Plex? Ønsk den her</span></span><span class='l'></span></button></span>"+
"<div class='pl'></div><p class='au'>Nye film og serier med dansk eller engelsk tale kommer automatisk på Stream365 – dem behøver du ikke at ønske.</p><div class='tk' role='button' tabindex='0'></div><div class='nb'></div><div class='fr'></div></div>";
pr.querySelector("button").addEventListener("click",function(e){if(e.target.closest(".l")&&PTon()){window.S365Find.buy();return;}open();});
pr.querySelector(".pl").addEventListener("click",function(e){if(e.target.closest(".pw"))open();});
pr.querySelector(".nb").addEventListener("click",function(e){if(e.target.closest(".nbx")){nbOff(pr);var b=pr.querySelector(".rb .f");if(b)b.focus();}else if(e.target.closest(".nbs"))nbOff(pr);});
paintNb(pr);document.documentElement.classList.add("s365-hy");
pr.querySelector(".fr").addEventListener("click",function(e){var c=e.target.closest&&e.target.closest("[data-a=t]");if(!c)return;open();title(c.getAttribute("data-k"),+c.getAttribute("data-id"));});
setTimeout(function(){if(!FSF)api("forslag",{}).then(function(j){FSF=j;if(!FS)FS=j;paintFront();}).catch(function(){});},600);
var slot=document.getElementById("s365-find-slot");var wrap=m.querySelector(".hero .entry")||m.querySelector(".hero");if(slot)slot.appendChild(p);else if(wrap&&wrap.parentNode)wrap.parentNode.insertBefore(p,wrap.classList.contains("entry")?wrap:wrap.nextSibling);else h.parentNode.insertBefore(p,h.nextSibling);
hyBar(p);paintPill();
var w=r.querySelector(".w");   // 2.15.0 (Jespers valg A): søgelinjen øverst vises først, når det store felt er rullet væk
if(window.IntersectionObserver){new IntersectionObserver(function(es){top();w.classList.toggle("on",!es[0].isIntersecting&&es[0].boundingClientRect.top<0);},{threshold:0}).observe(p);}else w.classList.add("on");
// 3.57.2: på undersiderne (Nyt, Din Plex watchlist) står kun søgefeltet – hilsen, tekst og "Tilføjet for …" er forsidens (Jesper 11. dec.)
function subSide(){var sub=location.hash==="#nyt"||location.hash==="#watchlist";["#hi","#hq",".au",".tk",".nb",".fr"].forEach(function(q){var x=pr.querySelector(q);if(x)x.style.display=sub?"none":"";});}
subSide();window.addEventListener("hashchange",function(){setTimeout(subSide,0);});
tickerSetup(pr);}   // 3.43.0: linjen står under søgefeltet øverst og følger ikke med, når man ruller
// 2.22.6 (Jespers valg A): hilsen med fornavn efter tidspunktet i den lille overskrift – fylder intet ekstra
var FIRST="";
function greet(){var h=new Date().getHours(),g=h<5?"Godnat":h<10?"Godmorgen":h<12?"Godformiddag":h<18?"Godeftermiddag":"Godaften";
var pf=window.S365Profil,nv=pf&&typeof pf.pid==="number"?(pf.pid===0?"":String(pf.navn||"")):FIRST;   // 3.25.1: hils på profilen; "Hele familien" får ingen navn
return {e:(g+(nv?", "+nv:"")).toUpperCase(),q:"Hvad vil du se "+(h<5?"i nat":h<18?"i dag":"i aften")+"?"};}
function paintGreet(){document.querySelectorAll("[data-s365-find-bar]").forEach(function(x){var r=x.shadowRoot;if(!r)return;var a=r.getElementById("hi"),b=r.getElementById("hq"),g=greet();if(a)a.textContent=g.e;if(b)b.textContent=g.q;});}
setInterval(paintGreet,60000);document.addEventListener("s365profil",paintGreet);
// 3.33.0: Buddys hylder følger profilen – forsiden hentes igen, når profilen skiftes, eller opstarten lukkes
var hyT=0;function hyIgen(){if(!HYR)return;clearTimeout(hyT);hyT=setTimeout(function(){hyLoad();},250);}
document.addEventListener("s365profil",hyIgen);document.addEventListener("s365buddy",hyIgen);
var AC=null;document.addEventListener("pointerdown",function(){try{AC=AC||new (window.AudioContext||window.webkitAudioContext)();if(AC.state==="suspended")AC.resume();}catch(e){}},{passive:true});
function tone(seq){try{AC=AC||new (window.AudioContext||window.webkitAudioContext)();if(AC.state==="suspended")AC.resume();var t=AC.currentTime;seq.forEach(function(n){var o=AC.createOscillator(),g=AC.createGain();o.type="triangle";o.frequency.value=n[0];
g.gain.setValueAtTime(0,t+n[1]);g.gain.linearRampToValueAtTime(.18,t+n[1]+.02);g.gain.exponentialRampToValueAtTime(.001,t+n[1]+n[2]);o.connect(g);g.connect(AC.destination);o.start(t+n[1]);o.stop(t+n[1]+n[2]+.05);});}catch(e){}}
var FAN_CSS=":host{all:initial}.fo{position:fixed;inset:0;z-index:2147483600;display:flex;align-items:center;justify-content:center;background:rgba(4,5,6,.7);font:15px/1.5 "+FB+"}canvas{position:fixed;inset:0;pointer-events:none}"+
".cd{position:relative;text-align:center;width:min(360px,90vw);padding:26px 22px;border-radius:24px;background:var(--bg,#0B0C0E);color:var(--fg,#F4F5F6);border:1px solid rgba(242,184,75,.5);transform:scale(.6);opacity:0;transition:all .5s cubic-bezier(.2,1.4,.4,1)}.cd.on{transform:none;opacity:1}"+
".tt{margin:14px auto 0;padding:10px 14px;border-radius:14px;background:rgba(88,217,174,.1);border:1px solid rgba(88,217,174,.35)}.tt span{display:block;font-size:11px;letter-spacing:.12em;text-transform:uppercase;font-weight:700;color:#58D9AE}.tt b{font:800 28px/1.1 "+FT+";color:var(--fg,#F4F5F6)}"+
".ic{width:64px;height:64px;margin:0 auto 12px;border-radius:18px;display:grid;place-items:center;background:#58D9AE;color:#062219}h2{margin:0;font:800 26px/1.15 "+FT+"}p{margin:6px 0 0;color:var(--muted,#A3ABA8)}"+
"a,button{all:unset;cursor:pointer;box-sizing:border-box;display:flex;align-items:center;justify-content:center;width:100%;min-height:50px;margin-top:14px;border-radius:999px;font:800 16px/1 "+FT+"}a{background:linear-gradient(90deg,#58D9AE,#F2B84B);color:#08110e}button{min-height:44px;margin-top:8px;color:var(--muted,#A3ABA8);font-weight:700;font-size:14px}a:focus-visible,button:focus-visible{outline:2px solid #fff;outline-offset:2px}";
function fanfare(x){markSeen(x.id);var h=document.createElement("div");document.body.appendChild(h);var r=h.attachShadow({mode:"open"});
r.innerHTML="<style>"+FAN_CSS+"</style><div class='fo' role='dialog' aria-modal='true' aria-label='Klar i Plex'><canvas></canvas><div class='cd'><div class='ic'><svg width='34' height='34' viewBox='0 0 24 24' fill='none' stroke='currentColor' stroke-width='2.2' stroke-linecap='round' stroke-linejoin='round'><rect x='3' y='5' width='18' height='14' rx='2'/><path d='M10 9l5 3-5 3z'/></svg></div>"+
"<h2>Klar i Plex</h2><p><b style='color:var(--fg,#F4F5F6)'>"+esc(x.title)+"</b>"+(x.plex&&x.plex.library?"<br>Ligger i biblioteket "+esc(x.plex.library):"")+"</p>"+
(x.total!=null?"<div class='tt'><span>Fra ønske til Plex</span><b>"+esc(totDur(x.total))+"</b></div>":"")+
(x.plex&&x.plex.url?"<a href='"+esc(x.plex.url)+"' target='_blank' rel='noopener'>Se den nu i Plex</a>":"")+(x.tmdb?"<button type='button' class='wl' data-a='wl'>Tilføj til Plex watchlist</button>":"")+"<button type='button' class='x'>Luk</button></div></div>";
var fo=r.querySelector(".fo"),cd=r.querySelector(".cd"),c=r.querySelector("canvas"),g=c.getContext("2d");c.width=innerWidth;c.height=innerHeight;
function shut(){h.remove();}r.querySelector("button.x").addEventListener("click",shut);
var wb=r.querySelector("button.wl");if(wb){wb.setAttribute("data-k",x.type);wb.setAttribute("data-id",x.tmdb);wb.setAttribute("data-t",(x.title||"").replace(/ \(\d{4}\)$/,""));wb.setAttribute("data-y",yearOf(x.title));wb.addEventListener("click",function(){addWl(wb);});}fo.addEventListener("click",function(e){if(e.target===fo)shut();});
r.addEventListener("keydown",function(e){if(e.key==="Escape")shut();});setTimeout(function(){cd.classList.add("on");var f=r.querySelector("a,button");if(f)f.focus();},150);
tone([[523,0,.18],[659,.16,.18],[784,.32,.18],[1047,.5,.7]]);
if(window.matchMedia&&matchMedia("(prefers-reduced-motion: reduce)").matches)return;
var cols=["#58D9AE","#F2B84B","#F7D58A","#F5C518"],P=[];for(var i=0;i<180;i++)P.push({x:c.width/2,y:c.height*.55,vx:(Math.random()-.5)*14,vy:-Math.random()*14-4,s:Math.random()*8+4,c:cols[i%4],a:Math.random()*6});
var n=0;(function an(){g.clearRect(0,0,c.width,c.height);P.forEach(function(p){p.x+=p.vx;p.y+=p.vy;p.vy+=.3;p.vx*=.99;p.a+=.12;g.save();g.translate(p.x,p.y);g.rotate(p.a);g.fillStyle=p.c;g.fillRect(-p.s/2,-p.s/4,p.s,p.s/2);g.restore();});if(++n<200)requestAnimationFrame(an);else g.clearRect(0,0,c.width,c.height);})();}
function bgPoll(){if(document.hidden||ov)return;if(!MINE.some(function(x){return x.phase!=="klar";}))return;refreshMine().catch(function(){});}
var bgN=0;setInterval(function(){var soon=MINE.some(function(x){return x.phase!=="klar"&&(x.phase==="plex"||(x.eta!=null&&x.eta<90));});if(soon||!(++bgN%6))bgPoll();},5000);document.addEventListener("visibilitychange",function(){if(!document.hidden)bgPoll();});
// 3.5.0 – den nye forside (etape 2): ønsker på vej, Ny bruger, TIL DIG med hylder fra Fangarr › Guide › Forside og Tilpas
var HYI={film:'<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M7 4v16M17 4v16M3 9h4M17 9h4M3 15h4M17 15h4"/>',tv:'<rect x="3" y="6" width="18" height="12" rx="2"/><path d="M8 21h8M9 3l3 3 3-3"/>',
jul:'<path d="M12 2v20M4 7l16 10M20 7L4 17M9 4l3 3 3-3M9 20l3-3 3 3"/>',stjerne:'<path d="M12 3l2.8 5.8 6.2.9-4.5 4.4 1 6.2L12 17.4 6.5 20.3l1-6.2L3 9.7l6.2-.9z"/>',
hjerte:'<path d="M12 20s-7-4.4-7-10a4 4 0 0 1 7-2.6A4 4 0 0 1 19 10c0 5.6-7 10-7 10z"/>',flag:'<rect x="3" y="5" width="18" height="14" rx="1.5"/><path d="M9 5v14M3 12h18"/>',
spoegelse:'<path d="M6 20V10a6 6 0 0 1 12 0v10l-2-1.5-2 1.5-2-1.5-2 1.5-2-1.5zM10 10h.01M14 10h.01"/>',latter:'<circle cx="12" cy="12" r="9"/><path d="M8 14a4 4 0 0 0 8 0zM9 9h.01M15 9h.01"/>',
raket:'<path d="M12 3c3 2 5 6 4 11l-4 3-4-3c-1-5 1-9 4-11zM8 14l-3 3 3 1M16 14l3 3-3 1M12 9h.01"/>',pokal:'<path d="M8 4h8v5a4 4 0 0 1-8 0zM8 6H5a3 3 0 0 0 3 4M16 6h3a3 3 0 0 1-3 4M12 13v4M8 21h8M9 17h6"/>',
barn:'<circle cx="12" cy="7" r="3"/><path d="M6 21v-3a6 6 0 0 1 12 0v3M9 12l-3 3M15 12l3 3"/>',dokumentar:'<circle cx="12" cy="12" r="9"/><path d="M12 8v5M12 16h.01"/>',
musik:'<path d="M9 18V5l11-2v13M9 18a3 3 0 1 1-6 0 3 3 0 0 1 6 0zM20 16a3 3 0 1 1-6 0 3 3 0 0 1 6 0z"/>',sport:'<circle cx="12" cy="12" r="9"/><path d="M12 3v18M3 12h18M5.6 5.6c3.5 3.5 3.5 9.3 0 12.8M18.4 5.6c-3.5 3.5-3.5 9.3 0 12.8"/>',
lyn:'<path d="M13 2L4 14h7l-1 8 9-12h-7z"/>',blad:'<path d="M5 19c0-9 6-14 15-14-1 9-6 15-15 14zM5 19l7-7"/>'};
var HYC={film:["#22303D","#9CC8FF"],tv:["#1E3A5F","#9CC8FF"],jul:["#7A1E2B","#FFE3A3"],stjerne:["#3A2F12","#E8C15A"],hjerte:["#4A1E33","#FF9CC4"],flag:["#5A1A1E","#FFD1D1"],
spoegelse:["#2A2236","#C9B8FF"],latter:["#3D3512","#FFE08A"],raket:["#1F2A4A","#A9C4FF"],pokal:["#3A2F12","#E8C15A"],barn:["#163A2F","#9CF0CF"],dokumentar:["#2A2F36","#D3D8D6"],
musik:["#33213F","#E1B8FF"],sport:["#17352A","#8CE3B8"],lyn:["#3F2A12","#FFC48A"],blad:["#2A3317","#C8E89C"]};
function hyIc(x,big,sq){var k=HYI[x.icon]?x.icon:"film",c=HYC[k]||HYC.film,sz=big?44:30;
// 3.10.0: eget ikon i sin egen form – bredt (logo) op til 4:1 med diskret baggrund og runde hjørner (Jesper); sq = altid firkant (Tilpas)
// 3.13.1: alle brede ikoner har samme højde (30 / 44) – små billeder forstørres; Fangarr skærer gennemsigtig luft væk ved upload
// 3.13.0: brede ikoner står direkte på sidens baggrund – ingen baggrund, ramme eller runde hjørner (Jesper 3. dec.)
// 3.10.2: med ikon står overskrift og antal på én linje, midt for ikonet (Jesper 3. dec.)
// 3.10.1: brede ikoner fylder hele feltet – ingen luft om billedet, feltet følger billedets form (Jesper 3. dec.)
if(x.icon_img)return "<span class='hi"+(big?" big":"")+(sq?"":" im")+"'><img src='"+esc(x.icon_img)+"' alt=''></span>";
return "<span class='hi"+(big?" big":"")+"' style='background:"+c[0]+";color:"+c[1]+"'><svg width='"+(big?24:17)+"' height='"+(big?24:17)+"' viewBox='0 0 24 24' fill='none' stroke='currentColor' stroke-width='2' stroke-linecap='round' stroke-linejoin='round' aria-hidden='true'>"+HYI[k]+"</svg></span>";}
function hyBadge(x){var b=x.badge||"";if(b==="KLAR")b=x.eta!=null?"KLAR "+shortEta(x.eta):"KAN ØNSKES";
var k=b==="SE NU"||b==="DELVIST"?"se":b.indexOf("KLAR")===0||b==="KAN ØNSKES"?"kl":b.indexOf("KAN IKKE")===0?"no":"st";
// 3.43.0: korte mærker, så de ikke klippes på en telefon – og bølgerne i stedet for "SE NU" (Jesper 10. dec.)
if(b==="SE NU")return {t:b,k:k,bw:true};
if(b.indexOf("UDKOMMER ")===0)b=b.slice(9);else if(b==="KOMMER AUTOMATISK")b="KOMMER SELV";else if(b.indexOf("KAN IKKE")===0)b="FÅS IKKE";else if(b.indexOf("KLAR CA.")===0)b=b.slice(5);
return {t:b,k:k};}
function hyMrk(b){return !b.t?"":b.bw?"<i class='bw' role='img' aria-label='Ligger på Stream365' title='Ligger på Stream365'><img src='/logo-boelger.svg?v=3540' alt='' width='22' height='18'></i>":"<i class='"+b.k+"'>"+esc(b.t)+"</i>";}
function wlKort(x,fjern){return "<span class='wlk'>"+hyCard({type:x.type,id:x.id,title:x.title,year:x.year,poster:x.poster,badge:""})+(fjern?"<button type='button' class='wlx' data-a='wlx' data-k='"+x.type+"' data-id='"+(+x.id)+"' data-t='"+esc(x.title||"")+"' data-y='"+esc(x.year||"")+"' aria-label='Fjern "+esc(x.title||"")+" fra din Plex watchlist'>×</button>":"")+"</span>";}
function wlRaekke(){return "<section class='sh rw'><div class='rh'><h4><span class='hh'>Din Plex watchlist</span></h4><button type='button' class='va' data-a='wlg'>Vis alle ›</button></div><div class='prow'>"+WLL.items.map(function(x){return wlKort(x,true);}).join("")+"</div></section>";}
function wlSide(){var h="<div class='td nyb'><button type='button' class='tl tlp' data-a='nyx'>"+ic("back",16)+" Tilbage til forsiden</button></div><h3 class='nyh'>Din Plex watchlist</h3><p class='mu nyp'>Det, "+(bPid()!==undefined&&window.S365Profil&&S365Profil.navn?esc(S365Profil.navn):"du")+" selv har lagt på fra guiden. Tryk × for at fjerne en titel – den forsvinder også fra Plex.</p>";
h+=WLL.items.length?"<div class='prow grid'>"+WLL.items.map(function(x){return wlKort(x,true);}).join("")+"</div>":"<p class='mu em'>Du har ikke lagt noget på endnu. Åbn en titel, og tryk <b>Tilføj til Plex watchlist</b>.</p>";
if(WLL.master){h+="<h3 class='nyh' style='margin-top:28px'>Hele kontoens Plex watchlist</h3><p class='mu nyp'>Kun du som kontoens admin ser hele listen – også det, andre i hjemmet og Plex-appen har lagt på.</p>";
if(WLA===null)h+="<p class='mu'>Henter …</p>";else if(WLA==="plex")h+="<p class='mu'>Plex skal godkende guiden først: åbn en titel, og tryk <b>Tilføj til Plex watchlist</b> én gang.</p>";else if(WLA==="fejl")h+="<p class='mu'>Plex svarer ikke lige nu. Prøv igen om lidt.</p>";
else h+=WLA.length?"<div class='prow grid'>"+WLA.map(function(x){return wlKort(x,false);}).join("")+"</div>":"<p class='mu'>Watchlisten er tom.</p>";}
return h;}
function hyCard(x,l){var b=hyBadge(x);return "<button type='button' class='sgc' data-a='t' data-k='"+x.type+"' data-id='"+x.id+"'"+(l?" data-bl='"+(+l)+"'":"")+"><span class='sgp' style=\"background-image:url('"+esc(x.poster)+"')\">"+
hyMrk(b)+"</span><b>"+esc(x.title)+"</b><span class='mu'>"+esc(x.sub||x.year||"")+"</span></button>";}
function hyLi(x){var b=hyBadge(x);return "<li><button type='button' class='hl' data-a='t' data-k='"+x.type+"' data-id='"+x.id+"'><span class='lp' style=\"background-image:url('"+esc(x.poster)+"')\"></span>"+
"<span class='lt'><b>"+esc(x.title)+"</b><span class='mu'>"+esc(x.sub||x.year||"")+"</span></span>"+hyMrk(b)+"</button></li>";}
var HY=null,HYR=null,HYD=null,HYFOLD={},HYALL={},HYTP=false;
// 3.39.0, Buddy trin S2: Dine tre bud øverst på forsiden. Buddene ligger gemt på serveren pr. profil og dag; "Har set den" lader et nyt glide ind.
var BUD=null,BUDS=null,BUDB=false,BUDN=0,BUDF=0,BUDG=0;
function budLoad(n){var pid=bPid();if(pid===undefined){if(BUD){BUD=null;BUDS=null;hyPaint();}return;}var nr=++BUDN;
api("bud",{pid:pid}).then(function(j){if(nr!==BUDN||bPid()!==pid)return;if(j&&j.venter&&(n||0)<8){setTimeout(function(){if(nr===BUDN){BUDN--;budLoad((n||0)+1);}},2500);return;}BUD=j&&j.on&&j.bud&&j.bud.length?j.bud:null;BUDG=j&&j.on&&+j.gen||0;hyPaint();}).catch(function(){});}
function budKort(x){var rl="<span class='bdr'>"+esc(x.navn).toUpperCase()+"</span>";
if(x.tom)return "<div class='bdc tm'>"+rl+"<p class='mu'>"+esc(x.tom)+"</p></div>";
var meta=[x.year,x.type==="tv"?"Serie":"Film",x.rolle==="oensk"&&x.pris?x.pris+" point":""].filter(Boolean).join(" · ");
return "<div class='bdc'"+(x.liste?" data-bs='"+(+x.liste)+"'":"")+"><button type='button' class='bdm' data-a='t' data-k='"+x.type+"' data-id='"+(+x.id)+"'"+(x.liste?" data-bl='"+(+x.liste)+"'":"")+"><span class='bdp' style=\"background-image:url('"+esc(x.poster)+"')\"></span>"+
"<span class='bdx'>"+rl+"<b>"+esc(x.title)+"</b><span class='mu'>"+esc(meta)+"</span><span class='bdl'>"+esc(x.linje||"")+"</span></span></button>"+
(x.kan_set?"<button type='button' class='bds' data-a='bs' data-r='"+esc(x.rolle)+"' data-k='"+x.type+"' data-id='"+(+x.id)+"'"+(BUDB?" disabled":"")+" aria-label='Har set "+esc(x.title)+"'>Har set den</button>":"")+"</div>";}
function budSidst(){var s=BUDS;if(!s)return "";
return "<div class='bdo' role='status'>"+bfLev("jubel",56,"flex:none",BF.udtryk.jubel,s._hop?"":"bfhop")+(s._hop=1,"")+"<span class='bdq'>Markeret som set: <b>"+esc(s.title)+"</b>."+(s.tak?" Tak – det har jeg noteret.":s.kan_bedoemmes?" Hvad syntes du?":"")+"</span>"+
(s.kan_bedoemmes&&!s.tak?"<span class='bdv'><button type='button' data-a='bv' data-v='elsker'>Elsker den</button><button type='button' data-a='bv' data-v='kan_lide'>Kan lide den</button><button type='button' data-a='bv' data-v='ikke_for_mig'>Ikke for mig</button></span>":"")+
"<span class='bdv'>"+(s.uden_fortryd?"":"<button type='button' class='lk' data-a='bf'>Fortryd</button>")+"<button type='button' class='lk' data-a='bx'>Luk</button></span></div>";}
function budHtml(){if(!BUD||!BUD.length)return "";
return "<section class='bd' aria-labelledby='bdh'><div class='bdt'><span style='align-self:center'>"+(bfLevOk("tommel")?bfFig(BF.lev.tommel,46,"margin:-6px 0"):bfAvKort(36))+"</span><span class='e bde'>I DAG</span><h3 id='bdh'>Buddy anbefaler</h3></div>"+budSidst()+"<div class='bdg'>"+BUD.map(budKort).join("")+"</div>"+
// 3.41.0, trin S3: indgangen til gennemgangen "Hvad har du selv set?"
(BUDG>0&&window.S365Profil&&window.S365Profil.gennemgang?"<div class='bdn'>"+bfLev("wow",56,"flex:none",BF.udtryk.nysgerrig)+"<span class='bdni' aria-hidden='true'>"+BUDG+"</span><span class='bdnt'><b>Hvad har du selv set?</b><span>"+(BUDG===1?"1 titel er":BUDG+" titler er")+" set på kontoen, uden at jeg ved, om det var dig. Fortæl mig det, så rammer jeg bedre.</span></span><button type='button' data-a='gen'>Gå dem igennem</button></div>":"")+"</section>";}
function budTryk(b,a){var pid=bPid();if(pid===undefined||BUDB)return;
if(a==="bx"){BUDS=null;hyPaint();return;}
if(a==="bv"){var s=BUDS;if(!s)return;BUDB=true;api("selvset",{pid:pid,hvad:"svar",type:s.type,id:s.id,svar:b.getAttribute("data-v")}).then(function(j){BUDB=false;if(BUDS===s&&j&&j.ok)s.tak=true;hyPaint();budFokus();}).catch(function(){BUDB=false;hyPaint();});hyPaint();return;}
var q=a==="bf"?(BUDS?{hvad:"fortryd",rolle:BUDS.rolle,type:BUDS.type,id:BUDS.id}:null):{hvad:"set",rolle:b.getAttribute("data-r"),type:b.getAttribute("data-k"),id:+b.getAttribute("data-id")};if(!q)return;q.pid=pid;
BUDB=true;hyPaint();api("bud",q).then(function(j){BUDB=false;if(bPid()!==pid)return;if(j&&j.on){BUD=j.bud&&j.bud.length?j.bud:null;BUDG=+j.gen||0;BUDS=a==="bf"?null:(j.sidst||null);if(a==="bs")hyFjern(q.type,q.id);}hyPaint();budFokus();if(a==="bf")hyIgen();}).catch(function(){BUDB=false;hyPaint();});}
// 3.40.0: en titel, profilen har set, tages ud af de rækker, der allerede er hentet – i stedet for at hente alle hylderne igen efter hvert tryk
function hyFjern(k,id){function f(rk){return (rk||[]).map(function(r){var it=(r.items||[]).filter(function(x){return !(x.type===k&&+x.id===+id);});if(it.length===(r.items||[]).length)return r;var n={};for(var q in r)n[q]=r[q];n.items=it;return n;}).filter(function(r){return (r.items||[]).length;});}
if(HY)HY=f(HY);if(HYN&&HYN.shelves)HYN.shelves=f(HYN.shelves);}
function budFokus(){BUDF=Date.now();var f=HYR&&(HYR.querySelector(".bdo button")||HYR.querySelector(".bds"));if(f)try{f.focus();}catch(e){}}
var HYN=null,HYNYT=false;function hyNytSide(){var v=location.hash==="#nyt"&&!!HYN,w=location.hash==="#watchlist";if(w!==HYWL){HYWL=w;if(w){WLA=null;wlHent();}hyPaint();}if(v!==HYNYT){HYNYT=v;hyPaint();}var m=document.querySelector("a[data-nav='nyt']");if(m){m.style.display=HYN&&HYN.shelves.length?"":"none";}try{window.dispatchEvent(new Event("scroll"));}catch(e){}}
window.addEventListener("hashchange",function(){setTimeout(hyNytSide,0);});
function hyP(){return window.S365P||(window.S365P={});}
function hyHide(){return hyP().hy_hide!==false;}
function hySave(b){Object.keys(b).forEach(function(k){if(k!=="hy_reset")hyP()[k]=b[k];});if(b.hy_reset){delete hyP().hy_hide;delete hyP().hy_off;delete hyP().hy_order;}
try{fetch("/api/prefs",{method:"POST",credentials:"same-origin",headers:{"Content-Type":"application/json"},body:JSON.stringify(b)});}catch(e){}}
function hyGroups(){var g=[],m={};(HY||[]).forEach(function(r){var k=String(r.shelf);if(!m[k]){m[k]={id:k,name:r.name||r.title,icon:r.icon,icon_img:r.icon_img,head:r.head,rows:[]};g.push(m[k]);}m[k].rows.push(r);});
var ord=hyP().hy_order||[];if(ord.length){g=g.map(function(x,i){var j=ord.indexOf(x.id);return {x:x,k:j<0?(x.id.indexOf("b-")===0?i-1000:1000+i):j};}).sort(function(a,b){return a.k-b.k;}).map(function(a){return a.x;});}return g;}
function hyRows(){var off=hyP().hy_off||[],out=[];hyGroups().forEach(function(g){if(off.indexOf(g.id)<0)out=out.concat(g.rows);});return out;}
function hyHead(r,n){var t=esc(r.title);if(r.head==="icon")return hyIc(r,true)+"<span class='vh'>"+t+"</span>";return (r.head==="both"?hyIc(r):"")+"<span class='ht"+(r.head==="both"?" il":"")+"'>"+t+(n!=null?"<small>"+n+(n===1?" titel":" titler")+"</small>":"")+"</span>";}
var CHV="<svg class='cv' width='18' height='18' viewBox='0 0 24 24' fill='none' stroke='currentColor' stroke-width='2.4' stroke-linecap='round' stroke-linejoin='round' aria-hidden='true'><path d='M6 9l6 6 6-6'/></svg>";
function hyPaint(){if(!HYR)return;var c=HYR.querySelector(".c"),rows=hyRows();
if((!HY||!HY.length)&&!(BUD&&BUD.length)){c.innerHTML="";HYR.host.hidden=true;return;}HY=HY||[];HYR.host.hidden=false;
var allIn=rows.length&&rows.every(function(r){return HYFOLD[r.id];});
var h="<div class='td'><span class='e'>TIL DIG</span><span class='tb'><button type='button' class='tl' data-a='tp'><svg width='15' height='15' viewBox='0 0 24 24' fill='none' stroke='currentColor' stroke-width='2.2' stroke-linecap='round' aria-hidden='true'><path d='M4 7h10M18 7h2M4 17h4M12 17h8'/><circle cx='16' cy='7' r='2'/><circle cx='10' cy='17' r='2'/></svg>Tilpas</button>"+
(rows.length?"<button type='button' class='tl' data-a='fa' aria-pressed='"+allIn+"'>"+(allIn?"Fold alle ud":"Fold alle ind")+"</button>":"")+"</span></div>";
if(!rows.length)h+="<p class='mu em'>Du har slået alle rækker fra. Tryk <b>Tilpas</b> for at slå dem til igen.</p>";
function rk(r,i){var fold=!!HYFOLD[r.id],all=!!HYALL[r.id],id="hy"+i,n=r.items.length;
if(r.view==="list"){h+="<section class='sh ls"+(fold?" fo":"")+"'><h4><button type='button' class='hh' data-a='fold' data-r='"+esc(r.id)+"' aria-expanded='"+!fold+"' aria-controls='"+id+"'>"+hyHead(r,n)+CHV+"</button></h4>";
if(!fold){var shown=all?r.items:r.items.slice(0,5);h+="<ul class='hlst' id='"+id+"'>"+shown.map(hyLi).join("")+"</ul>"+(n>5?"<button type='button' class='va' data-a='all' data-r='"+esc(r.id)+"'>"+(all?"Vis færre ▴":"Vis alle "+n+" ▾")+"</button>":"");}
h+="</section>";}
else{h+="<section class='sh rw"+(fold?" fo":"")+"'"+(r.liste&&!fold?" data-bs='"+(+r.liste)+"'":"")+"><div class='rh'><h4><button type='button' class='hh' data-a='fold' data-r='"+esc(r.id)+"' aria-expanded='"+!fold+"' aria-controls='"+id+"'>"+hyHead(r)+CHV+"</button></h4>"+
(!fold&&n>6?"<button type='button' class='va' data-a='all' data-r='"+esc(r.id)+"'>"+(all?"Vis færre":"Vis alle "+n+" ›")+"</button>":"")+"</div>";
if(!fold)h+="<div class='prow"+(all?" grid":"")+"' id='"+id+"'>"+r.items.map(function(x){return hyCard(x,r.liste);}).join("")+"</div>";h+="</section>";}}
// 3.36.0: siden "Nyt" – "Nyt på Stream365" og tjenesternes rækker på deres egen side (kun konti med Buddy); forsiden har et kort, der fører derhen
if(HYWL){h=wlSide();}
else if(HYNYT&&HYN){var off=hyP().hy_off||[],nr=HYN.shelves.filter(function(r){return off.indexOf(String(r.shelf))<0;});
h="<div class='td nyb'><button type='button' class='tl tlp' data-a='nyx'>"+ic("back",16)+" Tilbage til forsiden</button></div><h3 class='nyh'>Nyt</h3><p class='mu nyp'>Det nyeste på Stream365 og nye premierer fra tjenesterne."+(HYN.uge?" "+HYN.uge+(HYN.uge===1?" ny":" nye")+" i denne uge.":"")+"</p>";
nr.forEach(rk);}
else{if(HYN&&HYN.shelves.length)h+="<button type='button' class='nyk' data-a='ny'><span class='nyn'>"+(HYN.uge?HYN.uge:"<svg width='22' height='22' viewBox='0 0 24 24' fill='none' stroke='currentColor' stroke-width='2.2' stroke-linecap='round' stroke-linejoin='round' aria-hidden='true'>"+HYI.lyn+"</svg>")+"</span><span class='nyt'><b>Nyt i denne uge</b><span>"+(HYN.uge?HYN.uge+(HYN.uge===1?" ny titel":" nye titler")+" på Stream365 – og de nyeste premierer fra streamingtjenesterne":"De nyeste premierer fra streamingtjenesterne og det seneste på Stream365")+"</span></span><span class='nya'>Se det nye ›</span></button>";
if(WLL.items.length)h+=wlRaekke();
rows.forEach(rk);h=budHtml()+h;}
h+="<p class='hp'><b>Brug for hjælp?</b> <a href='#oensk-trin'>Sådan ønsker du</a> · <a href='#app'>Plex-appen</a> · <a href='#vejledninger'>Alle vejledninger</a></p>";
var sl=[].map.call(c.querySelectorAll(".prow"),function(x){return x.scrollLeft;});c.innerHTML=h;[].forEach.call(c.querySelectorAll(".hi.im img"),function(im){function w(){if(im.naturalHeight&&im.naturalWidth/im.naturalHeight>1.2)im.parentNode.classList.add("wd");}if(im.complete)w();else im.addEventListener("load",w);});[].forEach.call(c.querySelectorAll(".prow"),function(x,i){if(sl[i])x.scrollLeft=sl[i];});
hySynlig();if(HYTP)hyTilpas();if(BUDF&&Date.now()-BUDF<1500){var bf=HYR.querySelector(".bdo button")||HYR.querySelector(".bds");if(bf)try{bf.focus({preventScroll:true});}catch(e){}}}
// 3.34.0: Buddys hylder måles som "Mere som denne" – rækken meldes, når den har været på skærmen, og tryk på et kort huskes
var HYIO=null;function hySynlig(){var els=HYR.querySelectorAll("[data-bs]");if(HYIO){HYIO.disconnect();HYIO=null;}if(!els.length)return;
function meld(el){var l=+el.getAttribute("data-bs");if(l&&!BSET[l]){BSET[l]=1;bEv(l,"synlig");}}
if(!("IntersectionObserver" in window)){[].forEach.call(els,meld);return;}
HYIO=new IntersectionObserver(function(en){en.forEach(function(e){if(e.isIntersecting){meld(e.target);HYIO.unobserve(e.target);}});},{threshold:0.3});
[].forEach.call(els,function(el){if(!BSET[+el.getAttribute("data-bs")])HYIO.observe(el);});}
function hyTilpas(){HYTP=true;var d=HYD.querySelector(".tp"),g=hyGroups(),off=hyP().hy_off||[],hide=hyHide();
var h="<div class='tpw' role='dialog' aria-modal='true' aria-labelledby='tph'><div class='tph'><h3 id='tph'>Tilpas forsiden</h3><button type='button' class='dn' data-a='tpx'>Færdig</button></div>"+
"<button type='button' class='sw' role='switch' aria-checked='"+hide+"' data-a='hs'><span><b>Skjul det, jeg har set</b><span class='mu'>Gælder alle rækker</span></span><span class='tg'></span></button>"+
"<p class='ey'>DINE RÆKKER</p><ul class='tpl'>"+g.map(function(x,i){var on=off.indexOf(x.id)<0;return "<li"+(on?"":" class='of'")+">"+hyIc(x,false,true)+
"<button type='button' class='sw' role='switch' aria-checked='"+on+"' data-a='ton' data-s='"+esc(x.id)+"'><span><b>"+esc(x.name)+"</b></span><span class='tg'></span></button>"+
"<span class='mv'><button type='button' data-a='up' data-i='"+i+"' aria-label='Flyt "+esc(x.name)+" op'"+(i?"":" disabled")+">↑</button><button type='button' data-a='dw' data-i='"+i+"' aria-label='Flyt "+esc(x.name)+" ned'"+(i<g.length-1?"":" disabled")+">↓</button></span></li>";}).join("")+"</ul>"+
"<p class='mu sm'>Dine valg gemmes på din konto og gælder på alle dine enheder. Nye rækker fra Stream365 kommer nederst.</p><button type='button' class='rs' data-a='rst'>Nulstil til standard</button></div>";
var f=d.contains(d.getRootNode().activeElement)&&d.getRootNode().activeElement,fa=f&&f.getAttribute("data-a"),fs=f&&(f.getAttribute("data-s")||f.getAttribute("data-i"));
d.innerHTML=h;d.hidden=false;var nf=fa&&d.querySelector("[data-a='"+fa+"']"+(fs!=null?"[data-"+(f.getAttribute("data-s")!=null?"s":"i")+"='"+fs+"']":""));
if(nf&&!nf.disabled)nf.focus();else if(!fa)d.querySelector("[data-a=tpx]").focus();else d.querySelector("[data-a=tpx]").focus();}
function hyTpClose(){HYTP=false;var d=HYD.querySelector(".tp");d.hidden=true;d.innerHTML="";var b=HYR.querySelector("[data-a=tp]");if(b)b.focus();}
function hyLoad(){budLoad();wlHent();return api("hylder",{hide:hyHide(),pid:bPid()}).then(function(j){HY=j.shelves||[];HYN=j.nyt&&j.nyt.shelves&&j.nyt.shelves.length?j.nyt:null;HYNYT=location.hash==="#nyt"&&!!HYN;if(j.buddy_konto&&!window.S365BuddyKonto){window.S365BuddyKonto=true;TKI=0;paintTicker();tkHent();setInterval(function(){if(document.visibilityState==="visible")tkHent();},600000);}hyPaint();hyNytSide();paintFront();}).catch(function(){HY=null;hyPaint();});}
function hyClick(e){var b=e.target.closest&&e.target.closest("[data-a]");if(!b)return;var a=b.getAttribute("data-a"),r=b.getAttribute("data-r");
if(a==="t"){if(b.getAttribute("data-bl"))buddyTryk(b);else BFRA=null;open();title(b.getAttribute("data-k"),+b.getAttribute("data-id"));}
else if(a==="bs"||a==="bf"||a==="bv"||a==="bx")budTryk(b,a);
else if(a==="gen"){if(window.S365Profil&&window.S365Profil.gennemgang)window.S365Profil.gennemgang();}
else if(a==="fold"){HYFOLD[r]=!HYFOLD[r];hyPaint();var nb=HYR.querySelector("[data-a=fold][data-r='"+r.replace(/'/g,"")+"']");if(nb)nb.focus();}
else if(a==="all"){HYALL[r]=!HYALL[r];hyPaint();}
else if(a==="fa"){var rows=hyRows(),allIn=rows.every(function(x){return HYFOLD[x.id];});rows.forEach(function(x){HYFOLD[x.id]=!allIn;});hyPaint();var nb=HYR.querySelector("[data-a=fa]");if(nb)nb.focus();}
else if(a==="ny"){location.hash="nyt";}else if(a==="wlg"){location.hash="watchlist";}else if(a==="wlx"){wlFjernDirekte(b.getAttribute("data-k"),b.getAttribute("data-id"),b.getAttribute("data-t"),b.getAttribute("data-y"));}else if(a==="nyx"){location.hash="top";}
else if(a==="tp")hyTilpas();else if(a==="tpx")hyTpClose();
else if(a==="hs"){hySave({hy_hide:!hyHide()});hyTilpas();hyLoad();}
else if(a==="ton"){var s=b.getAttribute("data-s"),off=(hyP().hy_off||[]).slice(),k=off.indexOf(s);if(k<0)off.push(s);else off.splice(k,1);hySave({hy_off:off});hyPaint();}
else if(a==="up"||a==="dw"){var g=hyGroups().map(function(x){return x.id;}),i=+b.getAttribute("data-i"),j=a==="up"?i-1:i+1;if(j<0||j>=g.length)return;var t=g[i];g[i]=g[j];g[j]=t;hySave({hy_order:g});hyPaint();
 var nb=HYD.querySelector(".tp [data-a="+a+"][data-i='"+j+"']");if(nb&&!nb.disabled)nb.focus();else{nb=HYD.querySelector(".tp [data-a="+(a==="up"?"dw":"up")+"][data-i='"+j+"']");if(nb)nb.focus();}}
else if(a==="rst"){HYFOLD={};hySave({hy_reset:true});hyTilpas();hyLoad();}}
var HY_CSS=":host{all:initial;display:block;margin:6px 0 24px;min-width:0;max-width:100%}*{box-sizing:border-box}.c{color:var(--fg,#F4F5F6);font:15px/1.5 "+FB+";min-width:0}"+
".vh{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0);white-space:nowrap}.mu{color:var(--muted,#A3ABA8)}.em{margin:8px 0 0}"+
".td{display:flex;align-items:center;justify-content:space-between;gap:10px;margin:0 0 6px}.e,.ey{font:800 11.5px/1 "+FB+";letter-spacing:.16em;color:#58D9AE}.tb{display:flex;gap:6px;flex-wrap:wrap;justify-content:flex-end}"+
".tl{all:unset;cursor:pointer;display:inline-flex;align-items:center;gap:6px;min-height:36px;padding:0 13px;border-radius:999px;background:var(--surface,#15171B);border:1px solid var(--line,#262A30);font:700 13px/1 "+FB+";color:var(--fg,#F4F5F6)}"+
".tlp{min-height:44px;padding:0 18px;font-size:14.5px;background:linear-gradient(90deg,#58D9AE,#F2B84B);border:0;color:#0B0D10}.tlp svg{flex:none}.tlp:hover{filter:brightness(1.06)}.nyb{position:sticky;top:8px;z-index:3}@media(max-width:960px){.nyb{top:76px}}"+
".tl:hover{border-color:#58D9AE}button:focus-visible,a:focus-visible{outline:2px solid #58D9AE;outline-offset:2px}"+
".sh{margin-top:18px}.rh{display:flex;align-items:center;justify-content:space-between;gap:10px}h4{margin:0 0 10px;font:800 17px/1.2 "+FT+";min-width:0}"+
".hh{all:unset;cursor:pointer;display:flex;align-items:center;gap:10px;min-height:36px;max-width:100%;border-radius:10px}.hh .ht{min-width:0}.hh .ht.il{display:flex;align-items:baseline;flex-wrap:wrap;column-gap:8px}.hh .ht.il small{display:inline;margin-top:0;white-space:nowrap}.hh small{display:block;font:500 12.5px/1.3 "+FB+";color:var(--muted,#A3ABA8);margin-top:2px}"+
".cv{flex:none;color:var(--muted,#A3ABA8);transition:transform .2s}.fo .cv{transform:rotate(-90deg)}.fo h4{margin-bottom:0}"+
".hi{flex:none;display:grid;place-items:center;width:30px;height:30px;border-radius:9px;overflow:hidden}.hi.big{width:44px;height:44px;border-radius:12px}.hi img{width:100%;height:100%;object-fit:cover}.hi.im{width:auto;min-width:30px;max-width:120px}.hi.big.im{min-width:44px;max-width:176px}.hi.im{display:flex;align-items:center;justify-content:center}.hi.im img{width:auto;height:30px;max-width:100%;object-fit:contain}.hi.big.im img{height:44px}.hi.im.wd{height:auto;border-radius:0;overflow:visible}.hi.im.wd img{display:block;width:auto;height:30px;max-width:120px;object-fit:contain}.hi.big.im.wd img{height:44px;max-width:176px}.hi.big.im{min-width:0;max-width:136px}.hi.big.im img,.hi.big.im.wd img{height:34px;max-width:136px}@media(max-width:700px){.hi.big.im{max-width:104px}.hi.big.im img,.hi.big.im.wd img{height:26px;max-width:104px}}"+
".va{all:unset;cursor:pointer;flex:none;display:inline-flex;align-items:center;min-height:44px;font:700 13.5px/1 "+FB+";color:#58D9AE;padding:0 6px;border-radius:6px}.ls .va{display:block;margin-top:6px}"+
".prow{display:flex;gap:10px;overflow-x:auto;scroll-snap-type:x mandatory;padding:2px 2px 8px;scrollbar-width:thin}.prow.grid{flex-wrap:wrap;overflow:visible}"+
".sgc{all:unset;cursor:pointer;flex:none;width:118px;scroll-snap-align:start}.sgc:focus-visible{outline:2px solid #58D9AE;outline-offset:3px;border-radius:12px}"+
".sgp{display:block;position:relative;aspect-ratio:2/3;border-radius:12px;background:var(--surface-2,#1C1F24) center/cover no-repeat;box-shadow:0 6px 18px rgba(0,0,0,.35)}"+
"i{font:800 9.5px/1.15 "+FB+";letter-spacing:.05em;padding:5px 7px;border-radius:999px;font-style:normal;white-space:nowrap}.sgp i{position:absolute;left:6px;bottom:6px;max-width:calc(100% - 12px);overflow:hidden;text-overflow:ellipsis}"+
"i.bw{display:grid;place-items:center;width:auto;height:auto;padding:0!important;border-radius:0;background:none!important;box-shadow:none!important;border:0!important;flex:none}.bw img{display:block;width:22px;height:18px;filter:drop-shadow(0 1px 2px rgba(0,0,0,.9)) drop-shadow(0 0 6px rgba(0,0,0,.7))}"+
"i.se{background:#F2F4F3;color:#0B0C0F}i.kl{background:#58D9AE;color:#062219}i.st{background:#2C5A49;color:#E6FFF6}i.no{background:#3A3F4A;color:#E3E6E5}"+
".sgc b{display:block;font:700 13px/1.3 "+FB+";margin-top:7px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;color:var(--fg,#F4F5F6)}.sgc .mu{display:block;font-size:12px;line-height:1.3;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}"+
".hlst{list-style:none;margin:0;padding:0;border-radius:14px;background:var(--surface,#15171B);border:1px solid var(--line,#262A30);overflow:hidden}.hlst li+li{border-top:1px solid var(--line,#262A30)}"+
".hl{all:unset;cursor:pointer;box-sizing:border-box;display:flex;align-items:center;gap:12px;width:100%;padding:9px 12px}.hl:hover{background:var(--surface-2,#1C1F24)}.hl:focus-visible{outline-offset:-2px}"+
".lp{flex:none;width:40px;height:60px;border-radius:7px;background:var(--surface-2,#1C1F24) center/cover no-repeat}.lt{flex:1;min-width:0}.lt b{display:block;font:700 14px/1.3 "+FB+";white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.lt .mu{display:block;font-size:12.5px}"+
".nyk{all:unset;cursor:pointer;box-sizing:border-box;display:flex;align-items:center;gap:14px;width:100%;margin:8px 0 4px;padding:14px 18px;border-radius:16px;background:linear-gradient(90deg,#58D9AE,#F2B84B);color:#0B0D10}.nyk .nyt b{display:block;font:800 16.5px/1.25 "+FB+"}.nyk .nyt span{display:block;font:500 13.5px/1.35 "+FB+";color:#22302B;margin-top:2px}.nyn{flex:none;display:grid;place-items:center;min-width:48px;height:48px;padding:0 10px;border-radius:999px;background:#0B0D10;color:#F2B84B;font:800 20px/1 "+FB+"}.nyk:hover{filter:brightness(1.05)}.wlk{position:relative;flex:none;display:block}.wlx{all:unset;cursor:pointer;position:absolute;right:6px;top:6px;width:30px;height:30px;border-radius:50%;background:rgba(0,0,0,.78);color:#fff;display:grid;place-items:center;font:400 20px/1 "+FB+";z-index:2}.wlx:hover{background:#000}"+
".nyt{flex:1;min-width:0}.nyt b{display:block;font:800 15px/1.3 "+FT+"}.nyt .mu{display:block;font-size:13px}.nya{flex:none;font:800 14px/1 "+FB+";color:#0B0D10;white-space:nowrap}@media(max-width:520px){.nya{display:none}}.nyh{margin:10px 0 2px;font:800 24px/1.2 "+FT+"}.nyp{margin:0 0 4px;font-size:14px}"+
".bd{margin:0 0 22px;padding:14px;border-radius:18px;border:1px solid rgba(226,194,117,.5);background:linear-gradient(180deg,rgba(226,194,117,.09),rgba(226,194,117,0) 70%)}"+
".bdt{display:flex;align-items:baseline;gap:10px;flex-wrap:wrap;margin:0 0 10px}.bdt h3{margin:0;font:800 19px/1.2 "+FT+"}.e.bde,.bdr{color:#E2C275}"+
".bdg{display:grid;gap:10px;grid-template-columns:minmax(0,1fr)}@media(min-width:820px){.bdg{grid-template-columns:repeat(3,minmax(0,1fr))}}"+
".bdc{display:flex;flex-direction:column;gap:8px;min-width:0;padding:10px;border-radius:14px;background:var(--surface,#15171B);border:1px solid var(--line,#262A30)}.bdc.tm{justify-content:center;min-height:96px}.bdc.tm p{margin:4px 0 0;font-size:14px}"+
".bdm{all:unset;box-sizing:border-box;cursor:pointer;display:flex;gap:12px;align-items:flex-start;min-width:0;border-radius:10px}.bdm:hover b{text-decoration:underline}"+
".bdp{flex:none;width:72px;aspect-ratio:2/3;border-radius:9px;background:var(--surface-2,#1C1F24) center/cover no-repeat}"+
".bdx{display:flex;flex-direction:column;gap:3px;min-width:0}.bdr{font:800 11px/1.2 "+FB+";letter-spacing:.14em}.bdx b{font:800 16.5px/1.25 "+FT+";overflow-wrap:anywhere}.bdx .mu{font-size:13px}.bdl{font-size:13.5px;line-height:1.4;margin-top:2px}"+
".bds{all:unset;box-sizing:border-box;cursor:pointer;display:flex;align-items:center;justify-content:center;min-height:44px;margin-top:auto;border-radius:999px;border:1px solid var(--line,#262A30);font:700 14px/1 "+FB+";color:var(--fg,#F4F5F6)}.bds:hover{border-color:#58D9AE}.bds[disabled]{opacity:.5;cursor:default}"+
".bdn{display:flex;align-items:center;flex-wrap:wrap;gap:12px 16px;margin:14px 0 0;padding:14px 16px;border-radius:16px;background:rgba(88,217,174,.10);border:1px solid rgba(88,217,174,.45)}"+
".bdni{flex:none;display:grid;place-items:center;min-width:48px;height:48px;padding:0 10px;box-sizing:border-box;border-radius:999px;background:#58D9AE;color:#062219;font:800 19px/1 "+FB+"}"+
".bdnt{flex:1;min-width:200px;display:flex;flex-direction:column;gap:3px}.bdnt b{font:700 17px/1.25 "+FB+";color:var(--fg,#F4F5F6)}.bdnt span{font-size:14.5px;line-height:1.4;color:var(--muted,#A3ABA8)}"+
".bdn button{all:unset;box-sizing:border-box;cursor:pointer;display:inline-flex;align-items:center;justify-content:center;min-height:48px;padding:0 22px;border-radius:999px;background:#58D9AE;color:#062219;font:700 16px/1 "+FB+"}.bdn button:hover{filter:brightness(1.08)}.bdn button:focus-visible{outline:2px solid #F4F5F6;outline-offset:2px}"+
"@media(max-width:560px){.bdn button{width:100%}}"+
".bdo{display:flex;align-items:center;flex-wrap:wrap;gap:8px 12px;margin:0 0 10px;padding:10px 12px;border-radius:14px;background:var(--surface,#15171B);border:1px solid var(--line,#262A30);font-size:14.5px}.bdq{flex:1;min-width:200px}"+
".bdv{display:flex;flex-wrap:wrap;gap:6px}.bdv button{all:unset;box-sizing:border-box;cursor:pointer;display:inline-flex;align-items:center;min-height:44px;padding:0 14px;border-radius:999px;border:1px solid var(--line,#262A30);font:700 14px/1 "+FB+";color:var(--fg,#F4F5F6)}.bdv button:hover{border-color:#58D9AE}"+
".bdv button.lk{border:0;padding:0 8px;color:#58D9AE;text-decoration:underline;text-underline-offset:3px}"+
".hp{margin:26px 0 0;font-size:14px;color:var(--muted,#A3ABA8)}.hp b{color:var(--fg,#F4F5F6);margin-right:4px}.hp a{color:#58D9AE;font-weight:700;text-decoration:none}.hp a:hover{text-decoration:underline}"+
".tp{position:fixed;inset:0;z-index:2147483500;display:flex;align-items:flex-end;justify-content:center;background:rgba(4,5,6,.7)}.tp[hidden]{display:none}@media(min-width:700px){.tp{align-items:center}}"+
".tpw{width:min(480px,100%);max-height:88vh;overflow:auto;background:var(--bg,#0B0C0E);color:var(--fg,#F4F5F6);font:15px/1.5 "+FB+";border:1px solid var(--line,#262A30);border-radius:22px 22px 0 0;padding:18px 18px 22px}@media(min-width:700px){.tpw{border-radius:22px}}"+
".tph{display:flex;align-items:center;justify-content:space-between;margin-bottom:12px}.tph h3{margin:0;font:800 21px/1.2 "+FT+"}.dn{all:unset;cursor:pointer;min-height:40px;padding:0 18px;border-radius:999px;background:#58D9AE;color:#062219;font:800 14.5px/40px "+FB+"}"+
".sw{all:unset;cursor:pointer;box-sizing:border-box;display:flex;align-items:center;justify-content:space-between;gap:12px;width:100%;min-height:52px;padding:8px 12px;border-radius:14px;background:var(--surface,#15171B);flex:1;min-width:0}"+
".sw>span:first-child{min-width:0}.sw b{display:block;font-weight:700;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.sw .mu{display:block;font-size:12.5px}"+
".tg{flex:none;position:relative;width:42px;height:24px;border-radius:999px;background:#3A3F4A;transition:background .2s}.tg:after{content:'';position:absolute;top:3px;left:3px;width:18px;height:18px;border-radius:50%;background:#fff;transition:left .2s}"+
".sw[aria-checked=true] .tg{background:#58D9AE}.sw[aria-checked=true] .tg:after{left:21px}"+
".ey{margin:20px 0 8px}.tpl{list-style:none;margin:0;padding:0;display:grid;gap:8px}.tpl li{display:flex;align-items:center;gap:8px}.tpl li.of .hi,.tpl li.of .sw b{opacity:.55}.tpl{grid-template-columns:minmax(0,1fr)}.tpl li{min-width:0}.tpl .sw{width:auto;min-height:46px;padding:6px 12px}.tpl .hi{width:28px;height:28px}.mv button{width:36px}"+
".mv{display:flex;gap:4px;flex:none}.mv button{all:unset;cursor:pointer;display:grid;place-items:center;width:38px;height:38px;border-radius:10px;background:var(--surface,#15171B);font:700 16px/1 "+FB+"}.mv button[disabled]{opacity:.3;cursor:default}"+
".sm{font-size:13px;margin:14px 0 0}.rs{all:unset;cursor:pointer;margin-top:12px;font:700 14px/1 "+FB+";color:var(--coral,#FF8A80);padding:8px 0}"+
"@media(prefers-reduced-motion:reduce){.cv,.tg,.tg:after{transition:none}}";
function hyBar(after){var h=document.createElement("div");h.setAttribute("data-s365-hylder","");h.hidden=true;var r=h.attachShadow({mode:"open"});HYR=r;
r.innerHTML="<style>"+HY_CSS+BF_CSS+"</style><div class='c'></div>";r.addEventListener("click",hyClick);
var dh=document.createElement("div");dh.setAttribute("data-s365-tilpas","");dh.style.margin="0";document.body.appendChild(dh);var dr=dh.attachShadow({mode:"open"});HYD=dr;
dr.innerHTML="<style>"+HY_CSS+"</style><div class='tp' hidden></div>";
dr.addEventListener("click",function(e){if(e.target.classList&&e.target.classList.contains("tp")){hyTpClose();return;}hyClick(e);});
r=dr;r.addEventListener("keydown",function(e){if(e.key==="Escape"&&HYTP){e.stopPropagation();hyTpClose();}
 if(e.key==="Tab"&&HYTP){var f=[].filter.call(r.querySelectorAll(".tp button"),function(x){return !x.disabled;});if(!f.length)return;var a=r.activeElement;
 if(e.shiftKey&&a===f[0]){e.preventDefault();f[f.length-1].focus();}else if(!e.shiftKey&&a===f[f.length-1]){e.preventDefault();f[0].focus();}}});
var ns=document.getElementById("s365-news-slot");if(ns&&ns.parentNode)ns.parentNode.insertBefore(h,ns.nextSibling);else after.parentNode.insertBefore(h,after.nextSibling);hyLoad();}
// "ønsker på vej"-pillen og Ny bruger (i det store søgefelts shadow DOM)
function paintPill(){document.querySelectorAll("[data-s365-find-bar]").forEach(function(hh){var pl=hh.shadowRoot&&hh.shadowRoot.querySelector(".pl");if(!pl)return;
var act=MINE.filter(function(x){return x.phase!=="klar";});if(!act.length){pl.innerHTML="";return;}
var t=null;act.forEach(function(x){var e=ENDS[x.id];if(e&&(t==null||e<t))t=e;});var d=t?new Date(Math.max(t,Date.now())):null;
pl.innerHTML="<button type='button' class='pw'><svg width='16' height='16' viewBox='0 0 24 24' fill='none' stroke='currentColor' stroke-width='2.4' aria-hidden='true'><circle cx='12' cy='12' r='9'/><path d='M12 3a9 9 0 0 1 9 9h-9z' fill='currentColor'/></svg><b>"+act.length+(act.length===1?" ønske":" ønsker")+" på vej</b>"+
(d?"<span> · klar ca. "+p2(d.getHours())+":"+p2(d.getMinutes())+"</span>":"")+"<span aria-hidden='true'>›</span></button>";});}
function startOff(){try{return !!hyP().start_off||(hyP().start_off!==false&&localStorage.getItem("s365start")==="off");}catch(e){return !!hyP().start_off;}}
function paintNb(pr){var nb=pr.querySelector(".nb");if(!nb)return;if(startOff()){nb.innerHTML="";return;}
nb.innerHTML="<div class='nbc'><span class='e'>FØRSTE GANG HER?</span><b>Kom godt i gang</b><p>Fem korte trin, så er du klar til at se i bedste kvalitet med danske tekster. Tager ca. 10 minutter.</p>"+
"<a href='#start' class='nbs'>Start her →</a><button type='button' class='nbx' aria-label='Skjul – du finder Start her i menuen'>×</button></div>";}
function nbOff(pr){hyP().start_off=true;try{localStorage.setItem("s365start","off");}catch(e){}document.documentElement.classList.add("s365-start-off");paintNb(pr);
try{fetch("/api/prefs",{method:"POST",credentials:"same-origin",headers:{"Content-Type":"application/json"},body:JSON.stringify({start_off:true})});}catch(e){}}
api("mine").then(function(j){if(j.open===false)return;setMine(j.wishes);LEFT=j.left;FIRST=String(j.first_name||"").slice(0,24);bar();updateLeft();paintGreet();}).catch(function(e){if(e.status!==401&&e.status!==404)bar();});
/* ---- 3.49.0: Buddy i søgefeltet (etape 2). Mens man skriver, søges der i titler som altid. Ved send afgør feltet selv, om det er en titel eller et spørgsmål.
   Kun konti, der har Buddy (en valgt profil); alle andre får præcis den søgning, de har i dag. ---- */
var BC={chat:null,ture:[],hvem:null,prof:null,alle:{},gl:false,nr:0,fald:"",w:{},keep:false,skriv:false},BC_MAX=10000;
var BC_CSS=".bc0{margin:2px 0 14px}.bcsl{margin:12px 0 7px;font:700 11px/1 "+FB+";letter-spacing:.1em;color:var(--muted,#A3ABA8)}"+
".bcpf{display:flex;flex-wrap:wrap;gap:7px}.bcpf button,.bcfq button{all:unset;box-sizing:border-box;cursor:pointer;border:1px solid var(--line,#262A30);background:var(--surface,#15171B);border-radius:999px;padding:9px 14px;font:700 13px/1 "+FB+";color:var(--muted,#A3ABA8)}"+
".bcpf button.on{border-color:#58D9AE;background:rgba(88,217,174,.12);color:var(--fg,#F4F5F6)}"+
".bcg2{display:grid;grid-template-columns:1fr 1fr;gap:8px}.bcg2 button{all:unset;box-sizing:border-box;cursor:pointer;display:flex;align-items:center;gap:9px;min-height:46px;padding:0 13px;border:1px solid var(--line,#262A30);background:var(--surface,#15171B);border-radius:12px;font:700 14px/1.2 "+FB+";color:var(--fg,#F4F5F6)}.bcg2 svg{color:#58D9AE;flex:none}"+
".bcslr{display:flex;align-items:center;justify-content:space-between}.bcry{all:unset;cursor:pointer;font:700 12px/1 "+FB+";letter-spacing:0;color:#58D9AE;padding:6px 0}"+
".bcrw{display:flex;align-items:center;border-bottom:1px solid var(--line,#262A30)}.bcrx{all:unset;cursor:pointer;flex:none;display:flex;align-items:center;justify-content:center;width:44px;height:44px;font:400 22px/1 "+FB+";color:var(--muted,#A3ABA8)}.bcrx:hover{color:var(--fg,#F4F5F6)}"+
".bcrc{all:unset;box-sizing:border-box;cursor:pointer;display:flex;align-items:center;gap:10px;width:100%;min-height:44px;font:500 14.5px/1.3 "+FB+";color:var(--fg,#F4F5F6)}.bcrc svg{color:var(--muted,#A3ABA8);flex:none}"+
".bc{display:flex;flex-direction:column;gap:10px;min-height:100%}.bcme{align-self:flex-end;max-width:84%;background:#1f5c45;border-radius:16px 16px 4px 16px;padding:10px 13px;font-size:14.5px;line-height:1.4;overflow-wrap:anywhere}"+
".bcbu{align-self:stretch;background:var(--surface,#15171B);border:1px solid var(--line,#262A30);border-radius:16px 16px 16px 4px;padding:12px 13px;font-size:14.5px;line-height:1.45}.bcbu p{margin:0;white-space:pre-line}.bcbu p+p{margin-top:8px}"+
".bcol{margin:9px 0 0;padding:0;list-style:none;counter-reset:n}.bcol li{counter-increment:n;display:flex;gap:9px;padding:4px 0;font-size:14px;line-height:1.4}.bcol li:before{content:counter(n);flex:none;width:21px;height:21px;border-radius:50%;background:#1f5c45;display:grid;place-items:center;font:800 11px/1 "+FB+";margin-top:1px}"+
".bclk{all:unset;box-sizing:border-box;cursor:pointer;display:block;width:100%;margin-top:9px;padding:11px 12px;border:1px solid var(--line,#262A30);border-radius:10px;font:700 13.5px/1.25 "+FB+";color:var(--fg,#F4F5F6)}.bclk.g{border-color:#5c4a24;background:#221b10;color:#F7D58A}"+
".bcfl{display:flex;justify-content:space-between;align-items:center;gap:8px;margin-top:10px;padding-top:10px;border-top:1px solid var(--line,#262A30);font-size:13px;color:var(--muted,#A3ABA8)}.bcfl button{all:unset;cursor:pointer;border:1px solid var(--line,#262A30);border-radius:9px;padding:9px 12px;font:700 13px/1 "+FB+";color:var(--fg,#F4F5F6)}"+
".bcbt{display:flex;flex-wrap:wrap;gap:8px;margin-top:10px}.bcbt button{all:unset;box-sizing:border-box;cursor:pointer;min-height:42px;padding:0 14px;border-radius:10px;border:1px solid #2f8f6c;color:#9EE6C9;font:700 13.5px/1 "+FB+";display:inline-flex;align-items:center}.bcbt button.p{background:#58D9AE;border-color:#58D9AE;color:#062219}"+
".bck{display:flex;gap:11px;padding:11px 0;border-top:1px solid var(--line,#262A30)}.bck:first-of-type{margin-top:10px}"+
".bckp{all:unset;cursor:pointer;flex:none;width:52px;height:78px;border-radius:9px;background:#22262c center/cover no-repeat;position:relative}.bckp i{position:absolute;left:3px;bottom:3px;width:22px;height:22px;border-radius:50%;background:rgba(11,12,14,.84);display:grid;place-items:center}"+
".bckx{flex:1;min-width:0}.bckt{all:unset;cursor:pointer;display:block;width:100%}.bckt b{display:block;font:800 15px/1.2 "+FT+";overflow-wrap:anywhere}.bckt span{display:block;font-size:12.5px;color:var(--muted,#A3ABA8);margin-top:2px}.bckt span.l{color:var(--fg,#F4F5F6);opacity:.86;font-size:13px;line-height:1.3;margin-top:3px}.bckt span.f{color:#58D9AE;font-weight:700;font-size:12px;margin-top:3px}"+
".bck .wlb,.bcw{all:unset;box-sizing:border-box;cursor:pointer;display:inline-flex!important;align-items:center;gap:6px;width:auto!important;min-height:38px;margin-top:8px!important;padding:0 12px;border-radius:10px;background:#58D9AE;color:#062219;font:700 13px/1.1 "+FB+"}.bck .wlb[disabled]{background:transparent;color:#9EE6C9;border:1px solid #2f8f6c;cursor:default}"+
".bcw{background:transparent;color:#ffd97a;border:1px solid #8a6d1f}.bcw[disabled]{opacity:.7;cursor:default}"+
".bccf{margin-top:8px;padding:10px 12px;border:1px solid #8a6d1f;background:#1c1708;border-radius:12px;font-size:13px;line-height:1.4}.bccf.ok{border-color:#2f8f6c;background:rgba(88,217,174,.08)}.bccf b{display:block;font-size:14px;margin-bottom:3px}"+
".bcfq{display:flex;flex-wrap:wrap;gap:7px}.bcfq button{color:var(--fg,#F4F5F6)}"+
".bcsk{height:11px;border-radius:6px;background:#22262c;margin:3px 0 9px;animation:bcp 1.1s ease-in-out infinite alternate}.bcsk.k{width:70%}@keyframes bcp{from{opacity:.45}to{opacity:1}}@media(prefers-reduced-motion:reduce){.bcsk{animation:none}}"+
".bcvt{display:flex;justify-content:space-between;align-items:center;gap:8px;font-size:13px;color:var(--muted,#A3ABA8)}.bcvt span:before{content:'';display:inline-block;width:8px;height:8px;border-radius:50%;background:#58D9AE;margin-right:8px}.bcvt button{all:unset;cursor:pointer;border:1px solid var(--line,#262A30);border-radius:9px;padding:9px 12px;font:700 13px/1 "+FB+";color:var(--fg,#F4F5F6)}"+
".bco{all:unset;cursor:pointer;align-self:center;padding:8px 12px;font-size:12.5px;color:var(--muted,#A3ABA8);text-decoration:underline}"+
".bcb{position:sticky;bottom:-28px;margin:auto -16px -28px;padding:10px 16px 14px;display:flex;flex-wrap:wrap;gap:8px;background:var(--bg,#0B0C0E);border-top:1px solid var(--line,#262A30)}.bcb button{all:unset;cursor:pointer;min-height:42px;padding:0 13px;border:1px solid var(--line,#262A30);border-radius:10px;font:700 13px/1 "+FB+";color:var(--fg,#F4F5F6);display:inline-flex;align-items:center}"+
".bcdr{border:1px dashed var(--line,#3a4048);border-radius:12px;padding:10px 12px;margin-top:10px;font-size:13.5px}.bcdr b{display:block;margin-bottom:3px}"+
".bcfa{margin:0 0 10px;padding:10px 12px;border:1px dashed var(--line,#3a4048);border-radius:12px;font-size:13.5px;color:var(--muted,#A3ABA8)}"+
".bcgv{all:unset;box-sizing:border-box;cursor:pointer;display:flex;align-items:center;gap:10px;width:100%;margin:0 0 8px;padding:10px 12px;border:1px solid var(--line,#262A30);border-radius:12px;font:700 14px/1.25 "+FB+";color:var(--fg,#F4F5F6)}.bcgv i{flex:none;width:28px;height:28px;border-radius:8px;background:#1b1e3a;color:#b9b0ff;display:grid;place-items:center;font-style:normal}.bcgv span{display:block;font:500 12.5px/1.3 "+FB+";color:var(--muted,#A3ABA8)}";
BC_CSS+=".bch,.bci{display:none}.sh.bm .q{display:none}.sh.bm .bch{flex:1;min-width:0;display:flex;align-items:center;gap:10px}.bch>div{flex:1;min-width:0}.bch b{display:block;font:800 17px/1.1 "+FT+"}.bch span{display:block;font:500 12.5px/1.3 "+FB+";color:var(--muted,#A3ABA8);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}"+
".bcav{flex:none;width:38px;height:38px;border-radius:50%;display:grid!important;place-items:center;background:#24352F;overflow:hidden;color:#062219!important}"+
".bcny{all:unset;box-sizing:border-box;cursor:pointer;flex:none;border:1px solid var(--line,#262A30);border-radius:999px;padding:9px 12px;font:700 12.5px/1 "+FB+";color:var(--fg,#F4F5F6);white-space:nowrap}.bcny[hidden]{display:none}"+
".sh.bm .bci{flex:none;display:flex;align-items:center;gap:8px;padding:10px 12px calc(12px + env(safe-area-inset-bottom,0px));border-top:1px solid var(--line,#262A30);background:var(--bg,#0B0C0E)}"+
".bcin{all:unset;box-sizing:border-box;flex:1;min-width:0;height:48px;border-radius:999px;border:1px solid var(--line,#2f353c);background:var(--surface,#15171B);padding:0 16px;font:500 16px/1.2 "+FB+";color:var(--fg,#F4F5F6)}.bcin::placeholder{color:var(--muted,#A3ABA8)}.bcin:focus{border-color:#58D9AE}"+
".bcgo{all:unset;cursor:pointer;flex:none;width:48px;height:48px;border-radius:50%;display:grid;place-items:center;background:#58D9AE;color:#062219}"+
".sh.bm .bd{padding-bottom:14px}.bckn{all:unset;box-sizing:border-box;cursor:pointer;display:flex;align-items:center;gap:11px;width:100%;margin:0 0 7px;padding:11px 12px;border:1px solid var(--line,#262A30);background:var(--surface,#15171B);border-radius:13px}"+
".bckn i{flex:none;width:34px;height:34px;border-radius:10px;background:rgba(88,217,174,.13);color:#58D9AE;display:grid;place-items:center;font-style:normal}.bckn b{display:block;font:700 14px/1.25 "+FB+";color:var(--fg,#F4F5F6)}.bckn span{display:block;font:500 12.5px/1.35 "+FB+";color:var(--muted,#A3ABA8)}"+
".bcbr{margin:8px 0 12px;padding:14px;border:1px solid #2f8f6c;border-radius:16px;background:rgba(88,217,174,.06);text-align:center}.bcbr b{display:block;font:700 15px/1.3 "+FB+"}.bcbr span{display:block;font-size:13.5px;color:var(--muted,#A3ABA8)}"+
".bcbr button{all:unset;box-sizing:border-box;cursor:pointer;display:flex;align-items:center;justify-content:center;gap:8px;width:100%;min-height:48px;margin-top:10px;padding:8px 14px;border-radius:999px;border:1.5px solid transparent;background:linear-gradient(#15171B,#15171B) padding-box,linear-gradient(135deg,#58D9AE,#F2B84B) border-box;color:#EAF7F1;font:800 14.5px/1.25 "+FB+"}";
function bcOn(){return bPid()!==undefined;}
var bi=null,BC_GEM=40*60*1000,BC_KAN=__BUDDY_KAN__,BC_BL=null;
// 3.56.0: et tilfældigt eksempel pr. emne fra puljen, og emnerne i tilfældig rækkefølge – "Find noget at se" står altid øverst (Jesper 11. dec.)
function bcKanBland(){if(BC_BL&&Date.now()-BC_BL.at<5000)return BC_BL.l;var r=function(a){return a[Math.floor(Math.random()*a.length)];},l=BC_KAN.map(function(k){var e=(k.eksempler&&k.eksempler.length)?k.eksempler:[k.eksempel];return {ikon:k.ikon,titel:k.titel,eks:r(e),f:k.forrest};});
var f=l.filter(function(k){return k.f;}),o=l.filter(function(k){return !k.f;});for(var i=o.length-1;i>0;i--){var j=Math.floor(Math.random()*(i+1)),t=o[i];o[i]=o[j];o[j]=t;}BC_BL={at:Date.now(),l:f.concat(o)};return BC_BL.l;}
/* 3.51.0: Buddy har sin egen skærm. Hovedet og skrivefeltet nederst vises kun, mens samtalen er fremme. */
function bcSync(){if(!ov)return;var m=VIEW==="bc",sh=root.querySelector(".sh");if(!sh)return;sh.classList.toggle("bm",m);sh.classList.toggle("pm",VIEW==="buy");var ny=root.querySelector(".bcny");if(ny)ny.hidden=!BC.ture.length;}
function bcLuk(){BC.nr++;BC.ture=BC.ture.filter(function(t){return t.st==="ok";});BC.fald="";}
function openBuddy(q){if(!bcOn()){open(q);return;}var frisk=!ov;if(frisk)open();if(Date.now()-(BC.sidst||0)>BC_GEM)bcNulstil();
if(frisk){hist=[];VIEW="bc";}bcVis();if(q)bcAsk(String(q));else setTimeout(function(){if(bi&&!TOUCH())bi.focus();},80);}
function bcBro(q,tom){if(!bcOn())return "";var k=q.length>44?q.slice(0,42)+"…":q;
return "<div class='bcbr'>"+(tom?"<b>Ingen titler hedder det.</b><span>Prøv titlen på engelsk – eller lad Buddy finde noget ud fra en beskrivelse.</span>":"<span>Var det ikke det, du ledte efter?</span>")+"<button type='button' data-a='bcbro' data-q='"+esc(q)+"'><img data-bf-hoved src='"+BF.hoved[bfTid()]+"' alt='' width='28' height='35' style='display:block;flex:none;width:28px;height:35px;margin:-6px 0 -4px'><span style='color:inherit;font:inherit'>Spørg Buddy om “"+esc(k)+"”</span></button></div>";}
function bcSenesteHtml(){if(!bcOn())return "";var s=bcSeneste();if(!s.length)return "";var h="<div class='bc0'><div class='bcsl bcslr'><span>SENESTE SØGNINGER</span><button type='button' class='bcry' data-a='bcry'>Ryd alle</button></div>";s.forEach(function(q){h+="<div class='bcrw'><button type='button' class='bcrc' data-a='bcr' data-q='"+esc(q)+"'>"+bcIc("ur",17)+"<span>"+esc(q)+"</span></button><button type='button' class='bcrx' data-a='bcrx' data-q='"+esc(q)+"' aria-label='Fjern "+esc(q)+" fra seneste søgninger'>×</button></div>";});return h+"</div>";}
// 3.56.0: søgehistorikken kan ryddes – én linje ad gangen eller det hele (Jesper 11. dec.)
function bcGlem(q){try{var l=JSON.parse(localStorage.getItem("s365soeg")||"[]");localStorage.setItem("s365soeg",JSON.stringify(q==null?[]:l.filter(function(x){return x!==q;})));}catch(e){}if(VIEW==="start")startView();}
function bcNorm(s){return String(s||"").toLowerCase().replace(/[^a-z0-9æøåäöéü ]+/g," ").replace(/\s+/g," ").trim();}
function bcHusk(q){try{var l=JSON.parse(localStorage.getItem("s365soeg")||"[]").filter(function(x){return x!==q;});l.unshift(q);localStorage.setItem("s365soeg",JSON.stringify(l.slice(0,5)));}catch(e){}}
function bcSeneste(){try{var l=JSON.parse(localStorage.getItem("s365soeg")||"[]");return Array.isArray(l)?l.filter(function(x){return !/^(vis flere|flere|en (film|serie) i stedet|vis dem uden)/i.test(String(x));}).slice(0,3):[];}catch(e){return [];}}
function bcHvem(){var p=bPid();if(BC.hvem&&BC.hvem.hele)return{hele:1,pid:p};return{pid:BC.hvem&&BC.hvem.pid!=null?BC.hvem.pid:p};}
var BC_I={heart:'<path d="M12 20s-7-4.4-7-9.6A3.9 3.9 0 0 1 12 8a3.9 3.9 0 0 1 7 2.4C19 15.6 12 20 12 20z"/>',bolt:'<path d="M13 3 5 14h6l-1 7 8-11h-6z"/>',smil:'<circle cx="12" cy="12" r="9"/><path d="M8.5 14.5a4.5 4.5 0 0 0 7 0M9 10h.01M15 10h.01"/>',spm:'<path d="M9 9a3 3 0 1 1 4.5 2.6c-.9.5-1.5 1.2-1.5 2.4M12 18h.01"/>',ur:'<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',soeg:'<circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/>',plus:'<path d="M14.7 6.3a4 4 0 0 0-5.4 5.4L4 17l3 3 5.3-5.3a4 4 0 0 0 5.4-5.4l-2.5 2.5-2.1-.4-.4-2.1z"/>',konto:'<path d="M12 12a4 4 0 1 0 0-8 4 4 0 0 0 0 8zM4 21a8 8 0 0 1 16 0"/>',
gnist:'<path d="M12 3l1.9 5.1L19 10l-5.1 1.9L12 17l-1.9-5.1L5 10l5.1-1.9zM19 16l.8 2.2L22 19l-2.2.8L19 22l-.8-2.2L16 19l2.2-.8z"/>',op:'<path d="M12 19V5M6 11l6-6 6 6"/>'};
function bcIc(n,s){return '<svg width="'+(s||18)+'" height="'+(s||18)+'" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'+BC_I[n]+'</svg>';}
function bcIntroHtml(){
if(BC.prof===null){BC.prof=[];api("profil",{}).then(function(j){BC.prof=(j&&j.profiler)||[];if(ov&&VIEW==="bc"&&!BC.ture.length&&BC.prof.length>1)bcVis();}).catch(function(){});}
var h="<div class='bc0'><div style='display:flex;justify-content:center;margin:2px 0 4px'>"+bfStor(120)+"</div>",cur=bcHvem();
if(BC.prof.length>1){h+="<div class='bcsl'>HVEM SPØRGER?</div><div class='bcpf'>";BC.prof.forEach(function(p){var on=!cur.hele&&cur.pid===p.id;h+="<button type='button' data-a='bcp' data-p='"+p.id+"' aria-pressed='"+on+"' class='"+(on?"on":"")+"'>"+esc(p.navn)+"</button>";});
h+="<button type='button' data-a='bcp' data-p='h' aria-pressed='"+!!cur.hele+"' class='"+(cur.hele?"on":"")+"'>Hele familien</button></div>";}
h+="<div class='bcsl'>DET KAN BUDDY</div>";bcKanBland().forEach(function(k){h+="<button type='button' class='bckn' data-a='bcq' data-q='"+esc(k.eks)+"'><i>"+bcIc(k.ikon,18)+"</i><div><b>"+esc(k.titel)+"</b><span>“"+esc(k.eks)+"”</span></div></button>";});
h+="<button type='button' class='bclk g' data-a='bck' style='display:block;margin:6px auto 0'>Se alt, Buddy kan →</button>";

return h+"</div>";}
/* Vejledningerne som søgeresultat (uden AI): afsnit i guiden, hvis overskrift indeholder det, der er skrevet. */
/* 3.49.3: almindelige ord ("alle", "film", "serie" …) må ikke alene give en vejledning som søgeresultat. */
var BC_FYLD=/^(alle|film|filmen|filmene|serie|serien|serier|serierne|noget|gerne|hvor|hvad|hvordan|ikke|mine|flere|plex|stream365|have|kan|skal|med|som|den|det|der|til|fra)$/;
function bcGuideHtml(q){if(!bcOn())return "";var n=bcNorm(q);if(n.length<3)return "";var h="",ant=0;
[].forEach.call(document.querySelectorAll("section[id] > h2, section[id] h2"),function(el){if(ant>=2)return;var sec=el.closest("section[id]");if(!sec)return;var t=bcNorm(el.textContent);
var ord=n.split(" ").filter(function(w){return w.length>=4&&!BC_FYLD.test(w);});
if(ord.length&&(ord.length>=2||ord[0].length>=6)&&ord.every(function(w){return t.indexOf(w)>=0;})){ant++;h+="<button type='button' class='bcgv' data-a='bcg' data-s='#"+esc(sec.id)+"'><i>?</i><div>"+esc(el.textContent.trim())+"<span>Åbn vejledningen i guiden</span></div></button>";}});
return h?"<div class='bcsl' style='margin-top:2px'>I VEJLEDNINGERNE</div>"+h:"";}
function bcSend(){var q=qi.value.trim();if(q.length>=2&&bcOn())bcHusk(q);doSearch();}
function bcAsk(q,stille){q=String(q||"").trim().slice(0,500);if(!q)return;var tur={q:q,r:null,st:"vent"};BC.ture.push(tur);var my=++BC.nr,done=false,hv=bcHvem();++sid;bcVis();
var t=setTimeout(function(){if(done||my!==BC.nr)return;done=true;bcFald(tur);},BC_MAX);
api("spoerg",{tekst:q,chat:BC.chat||undefined,pid:hv.pid,hele:hv.hele}).then(function(j){if(done||my!==BC.nr||!ov)return;done=true;clearTimeout(t);
if(!j||!j.on||j.slukket||j.fejl){bcFald(tur,!!(j&&(j.slukket||!j.on)));return;}if(j.chat)BC.chat=j.chat;tur.r=j;tur.st="ok";if(VIEW==="bc"){bcVis();bfTal();}})
.catch(function(){if(done||my!==BC.nr)return;done=true;clearTimeout(t);bcFald(tur);});}
/* Buddy svarer ikke (fejl, slået fra eller for langsom): sig det roligt i samtalen, og tilbyd at prøve igen eller søge i stedet (3.51.0). */
function bcFald(tur,stille){tur.st=stille?"pause":"fejl";if(ov&&VIEW==="bc")bcVis();}
function bcMeta(k){var m=[k.aar];if(k.type==="tv"){if(k.afsnit)m.push(k.afsnit+" afsnit");if(k.timer_i_alt)m.push("ca. "+String(k.timer_i_alt).replace(".",",")+" t. i alt");}else if(k.minutter)m.push(k.minutter+" min.");if(k.dansk_tale)m.push("dansk tale");return m.filter(Boolean).join(" · ");}
function bcKort(k){var at=" data-a='t' data-k='"+esc(k.type)+"' data-id='"+(+k.id)+"'",plex=k.tilstand==="plex"||k.tilstand==="delvist",l=k.linje,kn="";
if(k.kan_oenskes){l=l||("Kan ønskes"+(k.pris_point!=null?" · "+k.pris_point+" point":"")+(k.klar_om_min?" · klar om ca. "+k.klar_om_min+" min.":""));kn=k.type==="movie"?bcOensk(k):"<button type='button' class='bcw'"+at+">Vælg sæsoner og ønsk</button>";}
else if(plex)kn=wlBtn(k.type,k.id,k.titel,k.aar);
else l=l||({mine:"Du har allerede ønsket den.",paavej:"Den er på vej.",auto:"Den kommer af sig selv, når den udkommer.",ikke_udkommet:"Den er ikke udkommet endnu.",ikke:"Den kan ikke skaffes lige nu."}[k.tilstand]||"");
return "<div class='bck'><button type='button' class='bckp'"+at+" aria-label='"+esc(k.titel)+"' style=\"background-image:url('"+esc(k.plakat||"")+"')\">"+(plex?"<i>"+bolge(13)+"</i>":"")+"</button><div class='bckx'><button type='button' class='bckt'"+at+"><b>"+esc(k.titel)+"</b><span>"+esc(bcMeta(k))+"</span>"+(k.fordi?"<span class='f'>"+esc(k.fordi)+"</span>":"")+(l?"<span class='l'>"+esc(l)+"</span>":"")+"</button>"+kn+"</div></div>";}
/* 3.49.0: ønsk en film direkte i svaret – samme adresse i Fangarr som titelkortet (pris og saldo afgøres dér). */
function bcOensk(k){var key=k.type+":"+k.id,st=BC.w[key]||"",dk=" data-k='"+esc(k.type)+"' data-id='"+(+k.id)+"'",pr=k.pris_point,har=k.har_point,pt=pr!=null?" · "+pr+" point":"";
if(!st)return "<button type='button' class='bcw' data-a='bcw'"+dk+">Ønsk"+pt+"</button>";
if(st==="send")return "<button type='button' class='bcw' disabled>Sender ønsket …</button>";
if(st==="ok")return "<div class='bccf ok'><b>Ønsket er sendt</b>"+(k.klar_om_min?"Klar om ca. "+k.klar_om_min+" min. ":"")+"Du kan følge det og fortryde på titelkortet.<div class='bcbt'><button type='button' class='p' data-a='t'"+dk+">Følg ønsket</button></div></div>";
var mgl=pr!=null&&har!=null&&har<pr,fejl=st.indexOf("fejl:")===0?st.slice(5):"";
var h="<div class='bccf'><b>Ønsk "+esc(k.titel)+"?</b>"+(fejl?"<span style='color:#ffb4a8'>"+esc(fejl)+"</span>":(pr!=null?pr+" point":"")+(har!=null?" · du har "+har:"")+(k.klar_om_min?" · klar om ca. "+k.klar_om_min+" min.":"")+(mgl?"<br>Du mangler "+(pr-har)+" point.":"<br>Du kan fortryde, indtil vi begynder at hente."))+"<div class='bcbt'>";
h+=mgl||st==="mangler"?"<button type='button' class='p' data-a='bch' data-v='pointshop'>Køb point</button>":"<button type='button' class='p' data-a='bcwj'"+dk+">"+(fejl?"Prøv igen":"Ønsk nu")+"</button>";
return h+"<button type='button' data-a='bcwn'"+dk+">Fortryd</button></div></div>";}
function bcOenskNu(key){var p=key.split(":");BC.w[key]="send";BC.keep=true;bcVis();
api("wish",{type:p[0],id:+p[1]}).then(function(j){BC.w[key]="ok";try{updateLeft(j.left);if(j.points!=null)loadPT();if(j.request_id&&j.eta!=null)ENDS[j.request_id]=Date.now()+j.eta*1000;refreshMine().then(refreshLive).catch(function(){});}catch(e){}if(ov&&VIEW==="bc"){BC.keep=true;bcVis();}})
.catch(function(e){var m=e&&e.status===402;BC.w[key]=m?"mangler":"fejl:"+((e&&e.message)||"Det kan ikke lade sig gøre lige nu.");if(m){BC.ture.forEach(function(t){((t.r||{}).kort||[]).forEach(function(k){if(k.type+":"+k.id===key&&e.data&&e.data.points!=null){k.pris_point=e.data.points;if(e.data.balance!=null)k.har_point=e.data.balance;}});});}if(ov&&VIEW==="bc"){BC.keep=true;bcVis();}});}
function bcTur(t,i){var h="<div class='bcme'>"+esc(t.q)+"</div>";
if(t.st==="fejl"||t.st==="pause")return h+"<div class='bcbu'><div style='display:flex;align-items:center;gap:12px'>"+bfLev("undskyld",64,"flex:none",BF.udtryk.undskyld,t._nik?"":"bfnik")+(t._nik=1,"")+"<p>"+(t.st==="pause"?"Buddy holder pause lige nu.":"Buddy svarer ikke lige nu. Prøv igen om lidt.")+"</p></div><div class='bcbt'><button type='button' class='p' data-a='bcig' data-q='"+esc(t.q)+"'>Prøv igen</button><button type='button' data-a='bcs' data-q='"+esc(t.q)+"'>Søg i kataloget i stedet</button></div></div>";
if(t.st!=="ok")return h+"<div class='bcbu' role='status'><div style='display:flex;align-items:center;gap:12px;margin-bottom:6px'>"+bfLev("taenk",64,"flex:none",BF.udtryk.leder,"bfsw")+"<div style='flex:1;min-width:0'><div class='bcsk'></div><div class='bcsk k'></div></div></div><div class='bcvt'><span>Buddy leder i biblioteket …</span><button type='button' data-a='bcx'>Annuller</button></div></div>";
var r=t.r,alle=!!BC.alle[i],tr=r.trin||[],syn=r.synlige_trin||3,fold=tr.length>syn+1&&!alle;h+="<div class='bcbu'>";
if(r.tekst)h+="<p>"+esc(r.tekst)+"</p>";
if(tr.length){h+="<ol class='bcol'>";(fold?tr.slice(0,syn):tr).forEach(function(x){h+="<li><span>"+esc(x)+"</span></li>";});h+="</ol>";if(fold)h+="<button type='button' class='bclk' data-a='bct' data-i='"+i+"'>Vis alle "+tr.length+" trin</button>";}
if(r.efter&&!fold)h+="<p style='margin-top:9px'>"+esc(r.efter)+"</p>";
(r.links||[]).slice(0,1).forEach(function(l){h+="<button type='button' class='bclk g' data-a='bcg' data-s='"+esc(l.sted)+"'>Se hele vejledningen i guiden →</button>";});
if(r.udkast){var u=r.udkast,tt=u.titel+(u.aar?" ("+u.aar+")":"");h+="<div class='bcdr'><b>"+esc(u.titel)+" · "+esc(u.problem_tekst)+"</b>"+esc(u.tekst)+"<div class='bcbt'><button type='button' class='p' data-a='bcm' data-t='"+esc(tt)+"' data-x='"+esc(u.tekst)+"'>Meld fejlen</button></div></div>";}
else if(tr.length&&window.S365Konto)h+="<div class='bcfl'><span>Virker det stadig ikke?</span><button type='button' data-a='bcm'>Meld en fejl</button></div>";
if((r.handlinger||[]).length){h+="<div class='bcbt'>";r.handlinger.forEach(function(x,n){h+="<button type='button' class='"+(n?"":"p")+"' data-a='bch' data-v='"+esc(x.type)+"'"+(x.id?" data-id='"+(+x.id)+"'":"")+">"+esc(x.tekst)+"</button>";});h+="</div>";}
(r.kort||[]).forEach(function(k){h+=bcKort(k);});
h+="</div>";
if(i===BC.ture.length-1&&(r.forslag||[]).length){h+="<div class='bcfq'>";r.forslag.forEach(function(f){h+="<button type='button' data-a='bcf' data-q='"+esc(f)+"'>"+esc(f)+"</button>";});h+="</div>";}
return h;}
function bcVis(){var n=BC.ture.length,h="<div class='bc'>";if(!n)h+=bcIntroHtml();else BC.ture.forEach(function(t,i){h+=bcTur(t,i);});h+="</div>";
var keep=VIEW==="bc"&&BC.keep,sc=keep?bd.scrollTop:0;BC.keep=false;show("bc",h,true);BC.sidst=Date.now();
if(keep)bd.scrollTop=sc;else if(n){var l=bd.querySelectorAll(".bcme");l=l[l.length-1];if(l)bd.scrollTop=Math.max(0,l.getBoundingClientRect().top-bd.getBoundingClientRect().top+bd.scrollTop-8);}}
function bcGaaTil(s){var id=String(s||"").replace("#","");close();setTimeout(function(){if(window.S365Go){window.S365Go(id);return;}var g=document.getElementById(id);if(g){g.scrollIntoView({behavior:"smooth",block:"start"});try{history.replaceState(null,"","#"+id);}catch(e){}}},220);}
function bcClick(a,b){var q=b.getAttribute("data-q")||"";
if(a==="bcq"||a==="bcf"){bcAsk(q,true);}
else if(a==="bcig"){BC.ture.pop();bcAsk(q,true);}
else if(a==="bcbro"){openBuddy(q);}
else if(a==="bck")bcGaaTil("#buddy");
else if(a==="bcr"){qi.value=q;bcSend();}
else if(a==="bcrx"){bcGlem(q);}else if(a==="bcry"){bcGlem(null);}
else if(a==="bcp"){var p=b.getAttribute("data-p");BC.hvem=p==="h"?{hele:1}:{pid:+p};BC.chat=null;bcVis();}
else if(a==="bcx"){BC.nr++;BC.ture.pop();bcVis();}
else if(a==="bct"){BC.alle[+b.getAttribute("data-i")]=1;BC.keep=true;bcVis();}

else if(a==="bcw"||a==="bcwn"||a==="bcwj"){var wk=b.getAttribute("data-k")+":"+b.getAttribute("data-id");if(a==="bcwj"){bcOenskNu(wk);return true;}if(a==="bcw")BC.w[wk]="cf";else delete BC.w[wk];BC.keep=true;bcVis();}
else if(a==="bcs"){var l=BC.ture[BC.ture.length-1];qi.value=q||(l?l.q:"");hist=[];doSearch();}
else if(a==="bcn"){bcNulstil();BC.keep=false;bcVis();bd.scrollTop=0;try{if(!TOUCH())bi.focus();}catch(e){}}
else if(a==="bcg")bcGaaTil(b.getAttribute("data-s"));
else if(a==="bch"){var v=b.getAttribute("data-v");if(v==="person"){personView(+b.getAttribute("data-id"));return true;}if(v==="henvis"){close();setTimeout(function(){window.S365Konto&&window.S365Konto.open(null,{form:"ven"});},200);return true;}if(v==="pointshop"){if(PTon()){buyView();return true;}close();setTimeout(function(){window.S365News&&window.S365News.shop&&window.S365News.shop({});},200);}else{close();setTimeout(function(){window.S365Konto&&window.S365Konto.open(null,{});},200);}}
else if(a==="bcm"){var tt=b.getAttribute("data-t")||"",tx=b.getAttribute("data-x")||"";close();setTimeout(function(){window.S365Konto&&window.S365Konto.open(null,{form:"fejl",title:tt,text:tx});},200);}
else return false;return true;}
function bcNulstil(){BC.nr++;BC.ture=[];BC.chat=null;BC.alle={};BC.gl=false;BC.fald="";BC.w={};}
/* 3.51.0: Buddy er altid fremme – en fast knap nederst til højre på alle sider i guiden, for konti med Buddy. Den ligger under alle vinduer
   (z-index 15), så et åbent titelkort, Min konto eller en formular dækker den af sig selv. */
function bcFab(){var on=bcOn(),el=document.querySelector("[data-s365-buddyknap]");try{document.documentElement.classList.toggle("s365-buddy",on);}catch(e){}
if(!on){if(el)el.remove();return;}
var skjul=!!ov||document.documentElement.style.overflow==="hidden";       /* 3.51.1: et åbent vindue (søgning, Buddy, Min konto, Hvem ser?) låser siden – så er knappen væk, ikke bare dæmpet bag vinduet */
try{bfOpdater(el&&el.shadowRoot);bfOpdater(document);if(typeof root!=="undefined"&&root)bfOpdater(root);}catch(e){}
if(el){el.style.display=skjul?"none":"";return;}if(!document.body)return;el=document.createElement("div");if(skjul)el.style.display="none";el.setAttribute("data-s365-buddyknap","");var r=el.attachShadow({mode:"open"});
r.innerHTML="<style>button{all:unset;box-sizing:border-box;cursor:pointer;position:fixed;right:16px;bottom:calc(16px + env(safe-area-inset-bottom,0px));z-index:15;height:52px;padding:0 18px 0 70px;border-radius:999px;display:flex;align-items:center;border:1.5px solid transparent;background:linear-gradient(#15171B,#15171B) padding-box,linear-gradient(135deg,#58D9AE,#F2B84B) border-box;color:#EAF7F1;font:800 15px/1 "+FB+";box-shadow:0 8px 24px rgba(0,0,0,.55),0 0 18px rgba(88,217,174,.18);-webkit-tap-highlight-color:transparent}"+
"button .bfk{position:absolute;left:6px;bottom:-1.5px;width:58px;height:67px;overflow:hidden;border-radius:0 0 0 26px;pointer-events:none}button .bfk>span{position:absolute;left:0;top:0}"+
"button:focus-visible{outline:3px solid #fff;outline-offset:2px}@media print{button{display:none}}</style><button type='button' aria-label='Spørg Buddy'><span class='bfk'>"+bfLag("hoved",58,false,73)+"</span>Spørg Buddy</button>";
r.querySelector("button").addEventListener("click",function(){openBuddy();});document.body.appendChild(el);}
bcFab();setInterval(bcFab,2000);
try{new MutationObserver(bcFab).observe(document.documentElement,{attributes:true,attributeFilter:["style"]});}catch(e){}
window.S365Find={open:open,buddy:openBuddy,title:function(k,id){open();title(k,+id);},buy:function(){var ny=!ov;open();setTimeout(function(){buyView();if(ny){hist=[{luk:1}];root.querySelector("[data-a=back]").hidden=false;}},60);},pt:function(){return PTon()&&!!bMaa().koeb;}};
})();"""

import json as _json

from buddy_kan import til_guiden_js as _kan

FIND_JS = FIND_JS.replace("__BUDDY_KAN__", _json.dumps(_kan(), ensure_ascii=False))
from buddy_figur import til_guiden_js as _fig   # noqa: E402
FIND_JS = FIND_JS.replace("__BUDDY_FIG__", _json.dumps(_fig(), ensure_ascii=False))   # 3.52.0: Buddys figur og tider kommer fra buddy_figur.py   # 3.51.0: forslagene på Buddys startskærm kommer fra buddy_kan.py
