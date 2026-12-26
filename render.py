"""AI Nagar Live — a self-contained, visual dashboard for Dashpur (city.html + data.json).

Reads world.json, characters.json and days/day_NN.json, embeds everything into one
HTML page (no network, no libraries): town map with 20 walking citizens, day actions,
newspaper, citizen detail, trend charts, timeline slider to replay any day.
The page polls data.json every 5 s and picks up new days without a reload.
"""
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "city.html")
DATA_JSON = os.path.join(HERE, "data.json")
DAYS = os.path.join(HERE, "days")

TEMPLATE = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>Dashpur — AI Nagar Live</title>
<meta name="viewport" content="width=device-width,initial-scale=1">
<style>
*{box-sizing:border-box}
body{margin:0;background:#0b0f1e;color:#e8eaf5;font-family:system-ui,Segoe UI,Roboto,sans-serif;font-size:14px}
header{padding:12px 22px 10px;background:linear-gradient(120deg,#171c36,#251d46);border-bottom:1px solid #2e3760;position:sticky;top:0;z-index:20}
.hrow{display:flex;align-items:center;gap:14px;flex-wrap:wrap}
h1{margin:0;font-size:22px;letter-spacing:.3px}
.daybadge{background:#2a3160;border-radius:999px;padding:3px 12px;font-weight:700;font-size:13px;color:#ffd66b}
.live{margin-left:auto;font-size:11.5px;color:#7cd68a}
.stats{display:flex;gap:10px;flex-wrap:wrap;margin-top:10px}
.stat{background:#1a2142;border:1px solid #2f3a68;border-radius:10px;padding:6px 12px;min-width:96px}
.stat .v{font-size:19px;font-weight:700}
.stat .k{font-size:10.5px;color:#93a0c8}
.chips{display:flex;gap:6px;flex-wrap:wrap;margin-top:8px}
.chip{background:#222b52;border-radius:999px;padding:3px 10px;font-size:11.5px;color:#c7cff5}
.chip.law{background:#2d3a2b;color:#bfe3b3}
main{display:flex;gap:14px;padding:14px 18px 70px;max-width:1460px;margin:auto;align-items:flex-start}
.col{display:flex;flex-direction:column;gap:14px}
.col.main{flex:1 1 820px;min-width:0}
.col.side{width:400px;flex:0 0 400px}
.panel{background:#121833;border:1px solid #28325a;border-radius:14px;padding:12px 14px}
h2{margin:0 0 8px;font-size:15px;color:#c8d1ff}
#map{position:relative;height:470px;background:
  radial-gradient(circle at 30% 30%, #1a2146 0, #0f1530 55%, #0b1022 100%);
  border-radius:10px;overflow:hidden}
#map:before{content:"";position:absolute;inset:0;
  background-image:linear-gradient(#222c55 1px,transparent 1px),linear-gradient(90deg,#222c55 1px,transparent 1px);
  background-size:44px 44px;opacity:.35}
.place{position:absolute;transform:translate(-50%,-50%);font-size:11.5px;background:#1d2650cc;border:1px solid #3a4880;border-radius:8px;padding:2px 8px;color:#b9c4f2;white-space:nowrap;z-index:2}
.tok{position:absolute;transform:translate(-50%,-50%);z-index:5;display:flex;flex-direction:column;align-items:center;gap:1px;background:transparent;border:0;cursor:pointer;padding:0;width:74px}
.tok .face{font-size:22px;line-height:1;filter:drop-shadow(0 2px 3px #000a);transition:transform .2s}
.tok .nm{font-size:10.5px;background:#0d132acc;border:1px solid #44538f;border-radius:999px;padding:0 6px;color:#dfe5ff;white-space:nowrap}
.tok.sel .nm{background:#5b4bc7;border-color:#9a8bff;color:#fff}
.tok:hover .face{transform:scale(1.2)}
.tok.walk .face{animation:bob .45s infinite alternate}
@keyframes bob{from{transform:translateY(0)}to{transform:translateY(-3px)}}
.actions{display:grid;grid-template-columns:1fr 1fr;gap:8px}
.act{background:#151c3a;border:1px solid #2b355e;border-radius:9px;padding:7px 10px;font-size:12.5px;line-height:1.35}
.act b{font-size:12.5px;color:#fff}
.act .tag{font-size:10px;background:#28336a;border-radius:6px;padding:1px 6px;color:#9fb0e8;margin-left:4px}
.act .res{color:#98a3c9;font-style:italic}
.paper p.sum{margin:0 0 8px;line-height:1.45}
.paper ul{margin:0;padding-left:18px}
.paper li{margin-bottom:4px}
.dline{font-size:12.5px;color:#b8c1e8;margin:4px 0}
.dlbl{color:#7f8ab8;font-size:10px;letter-spacing:.5px}
.pill{display:inline-block;border-radius:999px;padding:1px 9px;font-size:11px;color:#0b0f1e;font-weight:700}
.dmem{font-size:12px;color:#cfd6f5;background:#1a2144;border-left:3px solid #5b68c9;padding:5px 8px;border-radius:4px;margin-top:5px}
.crow{display:flex;align-items:center;gap:8px;margin:4px 0;font-size:12px}
.crow span{width:96px;color:#aab4dc}
.crow b{min-width:26px;text-align:right}
.timeline{position:fixed;left:0;right:0;bottom:0;background:#131a35ee;border-top:1px solid #2c3763;display:flex;align-items:center;gap:12px;padding:8px 22px;z-index:30;backdrop-filter:blur(4px)}
.timeline input[type=range]{flex:1;accent-color:#8f7bff}
.timeline .lab{font-size:12px;color:#9da8d2;min-width:52px}
.muted{color:#8894be;font-size:11.5px}
@media (max-width: 980px){
  main{flex-direction:column;padding:10px 10px 70px;gap:10px}
  .col.main,.col.side{width:100%;flex:1 1 auto;min-width:0}
  #map{height:420px}
  .actions{grid-template-columns:1fr}
  h1{font-size:18px}
  .daybadge{font-size:12px;padding:2px 10px}
  .stat{padding:4px 8px;min-width:84px}
  .stat .v{font-size:16px}
  .tok{width:56px}
  .tok .face{font-size:18px}
  .tok .nm{font-size:9px;padding:0 4px}
  .place{font-size:9.5px;padding:1px 5px}
  .panel{padding:10px}
  .crow span{width:84px}
}
</style>
</head>
<body>
<header>
  <div class="hrow">
    <h1>🏙️ Dashpur <span class="muted">— AI Nagar</span></h1>
    <span class="daybadge" id="dayBadge">Day —</span>
    <span class="live" id="live">● live — citizens walking · updates every ~5 s</span>
  </div>
  <div class="stats" id="stats"></div>
  <div class="chips" id="chips"></div>
</header>
<main>
  <div class="col main">
    <div class="panel">
      <h2>🗺️ The town — 20 citizens at work</h2>
      <div id="map"></div>
      <div class="muted" style="margin-top:6px">They walk around town all the time — where they go depends on what they did that day. Tap a citizen to see who they are and what they did.</div>
    </div>
    <div class="panel">
      <h2 id="actsTitle">🗣️ What the citizens did</h2>
      <div class="actions" id="actions"></div>
    </div>
  </div>
  <aside class="col side">
    <div class="panel paper" id="paper"></div>
    <div class="panel" id="detail"></div>
    <div class="panel" id="charts"></div>
  </aside>
</main>
<footer class="timeline">
  <span class="lab">Day 1</span>
  <input id="slider" type="range" min="1" max="__DAY__" value="__DAY__" step="1">
  <span class="lab" style="text-align:right">Day <b id="daymax">__DAY__</b></span>
</footer>
<script>
const D = __DATA__;
let W = D.world, CH = D.citizens, DAYS = D.days, HIST = D.history;
let BY = {}; CH.forEach(c => BY[c.id] = c);
const EMO = {c01:'🏪',c02:'📦',c03:'🏛️',c04:'☕',c05:'👩‍🏫',c06:'🩺',c07:'💉',c08:'🛺',c09:'🌾',c10:'🏦',c11:'📰',c12:'👮',c13:'🏠',c14:'🎓',c15:'✂️',c16:'🔧',c17:'🍬',c18:'👴',c19:'💻',c20:'🕉️'};
const POS = {c01:[19,45],c13:[30,45],c16:[21,55],c17:[32,55],
 c02:[42,86],c04:[62,38],c11:[72,39],c03:[72,14],c12:[89,27],
 c05:[39,18],c14:[50,22],c06:[44,60],c07:[54,61],c08:[82,74],
 c18:[73,78],c09:[7,27],c10:[88,51],c15:[8,65],c19:[24,89],c20:[27,13]};
const PLACES = [
 ["🌾 Fields",8,17],["🛕 Temple",27,4],["🏫 School",44,9],["🏛️ Municipal Office",71,4],
 ["🚓 Police Chowki",89,14],["☕ Tea Stall",66,26],["🛍️ Main Bazaar",24,35],
 ["🏦 Bank",88,41],["🏥 Clinic",50,49],["✂️ Tailor Gali",8,54],
 ["📦 Godown",43,76],["🏠 Rooms",24,79],["🚌 Bus Stand",79,65]
];
const PLACE_XY = {fields:[8,17],temple:[27,4],school:[44,9],municipal:[71,4],police:[89,14],tea:[66,26],bazaar:[24,35],bank:[88,41],clinic:[50,49],tailor:[8,54],godown:[43,76],rooms:[24,79],bus:[79,65]};
const PLACEBYID = {c01:'bazaar',c02:'godown',c03:'municipal',c04:'tea',c05:'school',c06:'clinic',c07:'clinic',c08:'bus',c09:'fields',c10:'bank',c11:'tea',c12:'police',c13:'bazaar',c14:'school',c15:'tailor',c16:'bazaar',c17:'bazaar',c18:'bus',c19:'rooms',c20:'temple'};
const KWD = [
 [['school','class','exam','uniform','student','mock','priya'],'school'],
 [['clinic','hospital','ekg','dispensary','patient','verma','nurse','meena'],'clinic'],
 [['bank','manager','loan','cheque','credit','account','passbook'],'bank'],
 [['police','chowki','constable','fir','thumbprint','suresh'],'police'],
 [['municipal','council','drainage','tender','ward','chairman','office'],'municipal'],
 [['temple','aarti','pooja','puja','shastri','roof pledge'],'temple'],
 [['bus stand','bus','auto','rickshaw','axle','raju'],'bus'],
 [['godown','warehouse','wholesale','sacks','veggie','vegetable','kishan'],'godown'],
 [['field','farm','khet','crop','harvest'],'fields'],
 [['tailor','sew','stitch','firoz'],'tailor'],
 [['tea stall','tea','chai','dhaba'],'tea'],
 [['bazaar','shop','dukan','stall','kirana','bakery','atta','galla'],'bazaar'],
 [['room','chawl','house','home','ghar','rent','hostel'],'rooms']
];
const MOODC = {hopeful:'#7dd87d',worried:'#e6c15a',cheerful:'#ffd84d',tired:'#9a8f8a',angry:'#ff6b6b',proud:'#c58bff',neutral:'#8fb3d9'};
let curDay = W.day;
let sel = 'c01';
let appliedDay = null;
const P = {};
(function(){ const m=location.hash.match(/d=(\d+)/); if(m){ const v=+m[1]; if(v>=1 && v<=W.day) curDay=v; } })();

function clamp(v,a,b){ return Math.max(a, Math.min(b, v)); }
function actionsOf(d){ const dd=DAYS[String(d)]; return (dd&&dd.actions)||((W.news[d-1]&&W.news[d-1].actions)||[]); }
function stateAt(d){ return HIST[d] || {indices:W.indices, prices:W.prices}; }
function moodAt(c,d){
  const dd=DAYS[String(d)];
  if(dd && dd.referee && dd.referee.results){
    for(const r of dd.referee.results){ if(r.id===c.id && r.mood) return String(r.mood).toLowerCase(); }
  }
  return (c.mood||'neutral').toLowerCase();
}
function esc(s){ return String(s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;'); }
function spark(vals,color){
  const w=118,h=26,mn=Math.min.apply(null,vals),mx=Math.max.apply(null,vals);
  const pts=vals.map(function(v,i){ const x = vals.length>1 ? i*(w/(vals.length-1)) : w/2;
    const y = h-2-((mx===mn)?(h/2-2):((v-mn)/(mx-mn))*(h-4)); return x.toFixed(1)+','+y.toFixed(1); }).join(' ');
  return '<svg width="'+w+'" height="'+h+'" viewBox="0 0 '+w+' '+h+'"><polyline fill="none" stroke="'+color+'" stroke-width="2" points="'+pts+'"/></svg>';
}

function destFor(cid,d){
  const acts=actionsOf(d); let txt='';
  for(const a of acts){ if(a.id===cid){ txt=((a.action||'')+' '+(a.expected_effect||'')+' '+(a.result||'')).toLowerCase(); break; } }
  let place=null;
  for(const pair of KWD){
    for(const k of pair[0]){ if(txt.indexOf(k)>=0){ place=pair[1]; break; } }
    if(place) break;
  }
  if(!place) place=PLACEBYID[cid]||'bazaar';
  const base=PLACE_XY[place]||[50,50];
  let h=13; const s=cid+':'+d;
  for(let i=0;i<s.length;i++){ h=(h*31+s.charCodeAt(i))%997; }
  const jx=((h%11)-5)*0.8;
  const jy=(((h>>2)%7)-3)*0.85;
  return [clamp(base[0]+jx,4,96), clamp(base[1]+7.5+jy,6,93)];
}

function initMap(){
  const map=document.getElementById('map');
  let h='';
  PLACES.forEach(function(p){ h+='<div class="place" style="left:'+p[1]+'%;top:'+p[2]+'%">'+p[0]+'</div>'; });
  CH.forEach(function(c){
    const p=POS[c.id]||[50,50];
    h+='<button class="tok" id="tok_'+c.id+'" style="left:'+p[0]+'%;top:'+p[1]+'%" title="'+esc(c.name)+' — '+esc(c.profession)+'">'+
       '<span class="face">'+(EMO[c.id]||'🙂')+'</span><span class="nm">'+esc(c.name.split(' ')[0])+'</span></button>';
  });
  map.innerHTML=h;
  CH.forEach(function(c){ document.getElementById('tok_'+c.id).onclick=function(){ sel=c.id; renderAll(); }; });
}

function initPositions(){
  CH.forEach(function(c){
    const d0=destFor(c.id,curDay);
    P[c.id]={x:d0[0], y:d0[1], ax:d0[0], ay:d0[1], tx:d0[0], ty:d0[1], next:0};
    const t=document.getElementById('tok_'+c.id);
    t.style.left=d0[0]+'%'; t.style.top=d0[1]+'%';
  });
  appliedDay=curDay;
}

function retarget(d){
  if(appliedDay===d) return;
  appliedDay=d;
  CH.forEach(function(c){
    const dest=destFor(c.id,d);
    const p=P[c.id]; if(!p) return;
    p.ax=dest[0]; p.ay=dest[1]; p.tx=dest[0]; p.ty=dest[1]; p.next=0;
  });
}

let lastT=0;
function tick(now){
  const dt=Math.min(0.08,(now-lastT)/1000); lastT=now;
  CH.forEach(function(c){
    const p=P[c.id]; if(!p) return;
    const t=document.getElementById('tok_'+c.id); if(!t) return;
    const dx=p.tx-p.x, dy=p.ty-p.y, dist=Math.sqrt(dx*dx+dy*dy);
    if(dist>0.05){
      const k=Math.min(1, (8.0*dt)/dist);
      p.x+=dx*k; p.y+=dy*k; t.classList.add('walk');
    } else {
      t.classList.remove('walk');
      if(now>p.next){
        const a=Math.random()*6.283, r=1.5+Math.random()*3.2;
        p.tx=clamp(p.ax+Math.cos(a)*r,3,97);
        p.ty=clamp(p.ay+Math.sin(a)*r*0.75,4,94);
        p.next=now+3500+Math.random()*6000;
      }
    }
    t.style.left=p.x.toFixed(2)+'%'; t.style.top=p.y.toFixed(2)+'%';
  });
  requestAnimationFrame(tick);
}

function renderHeader(d){
  const st=stateAt(d), ind=st.indices, pr=st.prices;
  document.getElementById('dayBadge').textContent='Day '+d+' of '+W.day;
  document.getElementById('stats').innerHTML=
    '<div class="stat"><div class="v">'+ind.happiness+'</div><div class="k">😊 Happiness /100</div></div>'+
    '<div class="stat"><div class="v">'+ind.trust_council+'</div><div class="k">🏛️ Trust in council</div></div>'+
    '<div class="stat"><div class="v">'+ind.tension+'</div><div class="k">⚡ Tension</div></div>'+
    '<div class="stat"><div class="v">₹'+Number(W.treasury).toLocaleString('en-IN')+'</div><div class="k">🏦 Treasury</div></div>'+
    '<div class="stat"><div class="v">'+CH.length+'</div><div class="k">👥 Citizens</div></div>'+
    '<div class="stat"><div class="v">'+W.tax_rate_pct+'%</div><div class="k">Tax</div></div>';
  let ch='';
  ch+='<span class="chip">🌾 wheat ₹'+pr.wheat_kg+'/kg</span><span class="chip">🍚 rice ₹'+pr.rice_kg+'/kg</span>';
  ch+='<span class="chip">🥛 milk ₹'+pr.milk_litre+'/L</span><span class="chip">🍵 tea ₹'+pr.tea_cup+'/cup</span>';
  ch+='<span class="chip">🥦 veggies ₹'+pr.veggie_basket+'</span><span class="chip">🛺 auto ₹'+pr.auto_fare+'</span>';
  (W.laws||[]).forEach(function(l){ ch+='<span class="chip law">📜 '+esc(l)+'</span>'; });
  document.getElementById('chips').innerHTML=ch;
}

function renderMap(d){
  CH.forEach(function(c){
    const t=document.getElementById('tok_'+c.id); if(!t) return;
    const m=moodAt(c,d);
    t.querySelector('.face').style.filter='drop-shadow(0 0 6px '+ (MOODC[m]||'#8fb3d9') +')';
    t.classList.toggle('sel', c.id===sel);
  });
}

function renderActions(d){
  const acts=actionsOf(d);
  document.getElementById('actsTitle').textContent='🗣️ What the citizens did — Day '+d;
  let h='';
  acts.forEach(function(a){
    const c=BY[a.id]||{};
    h+='<div class="act"><b>'+(EMO[a.id]||'🙂')+' '+esc(a.name||c.name||a.id)+'</b>'+
       '<span class="tag">'+esc(a.type||'')+'</span><br>'+esc(a.action||'')+
       '<br><span class="res">→ '+esc((a.result||'').slice(0,240))+'</span></div>';
  });
  document.getElementById('actions').innerHTML=h||'<div class="muted">No actions recorded for this day.</div>';
}

function renderPaper(d){
  const e=W.news[d-1]||{};
  let h='<h2>📰 The Dashpur Times — Day '+d+'</h2>';
  h+='<p class="sum">'+esc(e.summary||'')+'</p><ul>';
  (e.headlines||[]).forEach(function(x){ h+='<li>'+esc(x)+'</li>'; });
  h+='</ul>';
  const asm=W.assembly||{};
  const hist=(asm.history||[]).filter(function(x){ return (x.decided_day||x.day||0)<=d; });
  if(hist.length || (d===W.day && (asm.pending||[]).length)){
    h+='<h2 style="margin-top:12px">🏛️ Constitution — the laws citizens wrote</h2><ul>';
    hist.slice(-10).forEach(function(x){ h+='<li>'+(x.passed?'✅':'❌')+' '+esc(x.text)+' <span class="muted">· Day '+esc(x.decided_day||x.day)+' · '+x.yes+'–'+x.no+'–'+x.abstain+'</span></li>'; });
    if(d===W.day){ (asm.pending||[]).forEach(function(p){ h+='<li>⏳ '+esc(p.text)+' <span class="muted">(proposed by '+esc(p.by)+')</span></li>'; }); }
    h+='</ul>';
  }
  document.getElementById('paper').innerHTML=h;
}

function renderDetail(d){
  const c=BY[sel];
  if(!c){ document.getElementById('detail').innerHTML=''; return; }
  const acts=actionsOf(d); let a=null;
  for(let i=0;i<acts.length;i++){ if(acts[i].id===sel){ a=acts[i]; break; } }
  const m=(moodAt(c,d)||'neutral'); const col=MOODC[m]||'#8fb3d9';
  let h='<h2>'+(EMO[c.id]||'🙂')+' '+esc(c.name)+' <span class="muted">· '+c.age+'</span></h2>';
  h+='<div class="dline">'+esc(c.profession)+' &nbsp;·&nbsp; <span class="pill" style="background:'+col+'">'+esc(m)+'</span></div>';
  h+='<div class="dline">💰 ₹'+Number(c.money).toLocaleString('en-IN')+' &nbsp;·&nbsp; 📈 influence '+c.influence+'/10</div>';
  h+='<div class="dline"><span class="dlbl">PERSONALITY</span><br>'+esc(c.personality)+'</div>';
  h+='<div class="dline"><span class="dlbl">GOALS</span><br>this week: '+esc((c.goals||{}).short||'')+'<br>this year: '+esc((c.goals||{}).long||'')+'</div>';
  if(a){
    h+='<div class="dmem"><b>Day '+d+'</b> — '+esc(a.action||'')+'<br><i>→ '+esc(a.result||'')+'</i></div>';
  }
  let rl='';
  (c.relationships||[]).slice(0,5).forEach(function(r){
    const o=BY[r.to]; if(!o) return;
    const sign=(r.affinity>=0?'+':'')+r.affinity;
    rl+=esc(o.name.split(' ')[0])+' ('+esc(r.type||'')+' '+sign+') · ';
  });
  if(rl) h+='<div class="dline"><span class="dlbl">RELATIONSHIPS</span><br>'+rl.slice(0,-3)+'</div>';
  const mem=(c.memories||[]).filter(function(x){ return x.indexOf('[Day '+d+']')===0; });
  if(mem.length){ h+='<div class="dmem">🧠 '+esc(mem[mem.length-1])+'</div>'; }
  document.getElementById('detail').innerHTML=h;
}

function renderCharts(d){
  const hs=[],ts=[],xs=[],wh=[],tea=[];
  for(let i=1;i<=d;i++){ const s=stateAt(i); hs.push(s.indices.happiness); ts.push(s.indices.trust_council); xs.push(s.indices.tension); wh.push(s.prices.wheat_kg); tea.push(s.prices.tea_cup); }
  let h='<h2>📈 Trend — Day 1 → '+d+'</h2>';
  h+='<div class="crow"><span>😊 Happiness</span>'+spark(hs,'#7dd87d')+'<b>'+hs[hs.length-1]+'</b></div>';
  h+='<div class="crow"><span>🏛️ Trust</span>'+spark(ts,'#8fb3d9')+'<b>'+ts[ts.length-1]+'</b></div>';
  h+='<div class="crow"><span>⚡ Tension</span>'+spark(xs,'#ff8b6b')+'<b>'+xs[xs.length-1]+'</b></div>';
  h+='<div class="crow"><span>🌾 Wheat ₹</span>'+spark(wh,'#e6c15a')+'<b>'+wh[wh.length-1]+'</b></div>';
  h+='<div class="crow"><span>🍵 Tea ₹</span>'+spark(tea,'#c58bff')+'<b>'+tea[tea.length-1]+'</b></div>';
  document.getElementById('charts').innerHTML=h;
}

function renderAll(){
  renderHeader(curDay); renderMap(curDay); renderActions(curDay); renderPaper(curDay);
  renderDetail(curDay); renderCharts(curDay);
  const sl=document.getElementById('slider'); if(sl) sl.value=curDay;
}

function setDay(d){
  curDay=d; history.replaceState(null,'','#d='+curDay);
  retarget(curDay); renderAll();
}

async function poll(){
  try{
    const r=await fetch('data.json?ts='+Date.now(),{cache:'no-store'});
    if(r.ok){
      const nd=await r.json();
      if(nd.world && nd.world.day>W.day){
        const oldMax=W.day, wasLatest=(curDay===oldMax);
        W=nd.world; CH=nd.citizens; DAYS=nd.days; HIST=nd.history;
        BY={}; CH.forEach(function(c){ BY[c.id]=c; });
        const sl=document.getElementById('slider'); sl.max=W.day;
        document.getElementById('daymax').textContent=W.day;
        appliedDay=null;
        if(wasLatest) curDay=W.day;
        retarget(curDay); renderAll();
      }
    }
  }catch(e){}
  setTimeout(poll, 5000);
}

initMap();
initPositions();
renderAll();
document.getElementById('slider').addEventListener('input', function(e){ setDay(+e.target.value); });
requestAnimationFrame(tick);
setTimeout(poll, 4000);
</script>
</body>
</html>
"""


def load_days():
    out = {}
    if os.path.isdir(DAYS):
        for fn in os.listdir(DAYS):
            if fn.startswith("day_") and fn.endswith(".json"):
                try:
                    out[str(int(fn[4:6]))] = json.load(open(os.path.join(DAYS, fn)))
                except Exception:
                    pass
    return out


def history(world, days):
    """Reconstruct per-day state snapshots (indices+prices) back from the final state."""
    n = world.get("day", 0)
    hist = [None] * (n + 1)
    cur = {"indices": dict(world["indices"]), "prices": dict(world["prices"])}
    for d in range(n, 0, -1):
        st = None
        if d - 1 < len(world.get("news", [])):
            st = world["news"][d - 1].get("state")
        if st:
            cur = {"indices": dict(st["indices"]), "prices": dict(st["prices"])}
        hist[d] = {"indices": dict(cur["indices"]), "prices": dict(cur["prices"])}
        wc = (days.get(str(d)) or {}).get("referee", {}).get("world_changes") or {}
        for k in ("happiness", "trust_council", "tension"):
            try:
                v = float(wc.get(k, 0) or 0)
                cur["indices"][k] = round(float(cur["indices"][k]) - v, 1)
            except Exception:
                pass
        for k, dv in (wc.get("prices") or {}).items():
            if k in cur["prices"]:
                try:
                    cur["prices"][k] = round(float(cur["prices"][k]) - float(dv or 0), 1)
                except Exception:
                    pass
    return hist


def render():
    world = json.load(open(os.path.join(HERE, "world.json")))
    chars = json.load(open(os.path.join(HERE, "characters.json")))["citizens"]
    days = load_days()
    hist = history(world, days)
    data = {"world": world, "citizens": chars, "days": days, "history": hist}
    js = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
    doc = TEMPLATE.replace("__DATA__", js).replace("__DAY__", str(world.get("day", 0)))
    with open(OUT, "w", encoding="utf-8") as f:
        f.write(doc)
    with open(DATA_JSON, "w", encoding="utf-8") as f:
        f.write(js)
    return OUT


if __name__ == "__main__":
    print(render())
