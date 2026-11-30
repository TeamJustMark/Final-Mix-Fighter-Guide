/* ---- Final Mix edition ---- */
let fmOnlyNew = false, fmIdx = 0;

function fmEntry(){
  return '<button class="fm-entry" id="fm-entry" type="button"><span class="fe-body"><span class="fe-title">What’s in Final Mix</span>' +
    '<span class="fe-desc">New challengers, online play, BEATBREAK training, My Music, stages and the controls Final Mix adds.</span></span>' +
    '<span class="fe-panels" aria-hidden="true"><i></i><i></i><i></i><i></i></span></button>';
}
function fmRenderFilter(){
  const el=document.getElementById('fm-filter');if(!el)return;
  const n=Object.keys(FM_NEW).length;
  el.innerHTML='<button class="fm-chip" type="button" data-new="0" aria-pressed="'+(!fmOnlyNew)+'">All fighters</button>' +
    '<button class="fm-chip" type="button" data-new="1" aria-pressed="'+fmOnlyNew+'">New challengers · '+n+'</button>';
  el.querySelectorAll('.fm-chip').forEach(b=>{b.onclick=()=>{const v=b.dataset.new==='1';if(v!==fmOnlyNew){fmOnlyNew=v;renderRoster();}};});
  const entry=document.getElementById('fm-entry');if(entry)entry.onclick=()=>go('finalmix');
}

/* the card under an existing fighter's name: the booklet's Final Mix tip */
function fmFighterCard(){
  const n=FM_NEW[currentChar],tip=FM_TIPS[currentChar];
  const e=releaseEscape;
  if(n)return '';   // new fighters: no detail block, the page title line says who they are
  const fmNote=FM_NOTES[currentChar];
  if(!tip&&!fmNote)return '';
  return '<div class="fm-card">'+(tip?'<span class="fc-tag">FINAL MIX TIP</span><span class="fc-title">'+e(tip[0])+'</span><p>'+e(tip[1])+'</p>':'<span class="fc-tag">FINAL MIX</span>')+(fmNote?'<p>'+fmNote+'</p>':'')+'</div>';
}

/* frame tables for the new fighters: measured in the running game, not read from scripts */
function fmTiming(record){
  return record?'Game frames · First hit '+(record.startup||'—')+' · FAF '+(record.faf||'—')+(record.landing&&record.landing!=='–'?' · Landing lag '+record.landing:'')+(record.autocancel?' · Autocancel '+record.autocancel:''):'No frame table for this move.';
}
function fmTable(record){
  const e=releaseEscape,info=FM_NEW[currentChar]||{},scripted=info.method&&info.method!=='measured';
  const extra=FRAME_EXTRAS[animationSlug(currentChar)];
  const note=scripted
    ? '<p class="fm-measured">Read from this fighter’s move scripts, with Final Mix’s balance adjustments applied. Charge levels, projectiles after release and conditional hits are summarised.</p>'
    : '<p class="fm-measured">Measured in the running game for the CPU bot’s move table (October 29 build): each row is one unbroken run of active frames, with the damage, angle and knockback of its strongest hitbox. Later balance changes, charge levels, projectiles after release and sourspots are not shown.</p>';
  const quals=extra&&extra.notes?'<details><summary>Source table qualifications</summary><p>'+e(extra.notes)+'</p></details>':'';
  if(!record)return '<p>No frame table for this move yet.</p>'+note+quals;
  const full=record.hits.some(h=>h.ID||(h.Hitbox&&h.Hitbox!=='strongest in window'));
  const cols=full?['Active','Damage','Angle','BKB / KBG','ID','Hitbox']:['Active','Damage','Angle','BKB / KBG'];
  return '<div class="anim-table-wrap"><table><thead><tr>'+cols.map(k=>'<th>'+(k==='Hitbox'?'Bone':k)+'</th>').join('')+'</tr></thead><tbody>' +
    record.hits.map(h=>'<tr>'+cols.map(k=>'<td>'+e(h[k]||'—')+'</td>').join('')+'</tr>').join('')+'</tbody></table></div>'+note +
    '<p>Animation frames above and game frames below can differ when a script changes motion speed.</p>'+quals;
}
function fmNoRig(host,m){
  const e=releaseEscape,records=animationCandidates(currentChar,m);
  host.innerHTML='<div class="anim-heading"><h3>'+e(m.name)+'</h3><span class="anim-label">'+(records.length?'MEASURED FRAMES':'NO PREVIEW')+'</span></div>' +
    '<p class="anim-caption">No animated preview has been exported for this move.</p>' +
    records.map(r=>'<p class="anim-timing">'+e(r.label)+' · '+fmTiming(r)+'</p>'+fmTable(r)).join('');
}

/* ---- Final Mix pages ---- */
function renderFinalMix(){
  pageEl.innerHTML =
    '<header><h1>What’s in Final Mix</h1>' +
    '<p class="sub">From the Final Mix instruction booklet: what is new, how to play online, and what each part of the game does.</p></header>' +
    '<div class="tags adv" id="fmtags"></div>' +
    '<div class="ready" aria-hidden="true"><div class="bar-y"></div><div class="bar-b"></div><div class="rtext" id="fmready"></div></div>' +
    '<div id="fmstage"></div>' +
    '<p class="hint">Left and right arrows step through the sections.</p>';
  renderFmTags();renderFmStage();
}
function renderFmTags(){
  const el=document.getElementById('fmtags');if(!el)return;
  el.innerHTML=FM_PAGES.map((t,i)=>'<button class="tag c'+(i%4)+(i===fmIdx?' selected':'')+'" data-i="'+i+'"><span class="tbody"><span class="pnum advname">'+t.short+'</span></span><span class="chip" aria-hidden="true"></span></button>').join('');
  el.querySelectorAll('.tag').forEach(b=>{b.onclick=()=>{fmIdx=+b.dataset.i;renderFmTags();renderFmStage();};});
}
function renderFmStage(){
  const stage=document.getElementById('fmstage'),ready=document.getElementById('fmready');if(!stage)return;
  const t=FM_PAGES[fmIdx],e=releaseEscape;
  ready.textContent=t.short;
  let extra='';
  if(t.roster){
    fmInkPrev=-1;
    extra='<div class="fm-roster">'+Object.keys(FM_NEW).map(name=>'<button class="fm-challenger ink'+fmInk(name)+'" type="button" data-name="'+e(name)+'"><span class="pwrap"><img class="riso" src="'+PORTRAITS[name]+'" alt="" loading="lazy"><img class="full" src="'+PORTRAITS[name]+'" alt="" loading="lazy"></span><span><span class="cn">'+e(name)+'</span><span class="cs">'+FM_NEW[name].series+'</span><span class="cx">'+FM_NEW[name].blurb+'</span></span></button>').join('')+'</div>';
  }
  stage.innerHTML='<div class="techpanel"'+(extra?' style="max-width:none"':'')+'><h2 class="techtitle">'+t.name+'</h2>'+renderTechBody(t.body,0)+extra+'</div>' +
    '<p class="fm-src">Text from the Super Smash Bros. Final Mix instruction booklet (Final Mix Ver. 0.01).</p>';
  stage.querySelectorAll('.fm-challenger').forEach(b=>{b.onclick=()=>{currentChar=b.dataset.name;go('training');};});
}

/* brand mark beside the breadcrumb */
const fmRenderCrumbs = renderCrumbs;
renderCrumbs = function(){
  fmRenderCrumbs();
  const b=document.createElement('span');b.className='fm-brand';
  b.textContent='Final Mix Fighter Guide';
  crumbsEl.appendChild(b);
};

/* motion and overlay source labels, in this guide's own words */
function fmSrc(t){
  if(/^Final Mix · /.test(String(t||''))&&FM_NEW[currentChar])return currentChar+' moveset';
  return String(t||'').replace(/\s*v0\.50\.\d+(-[a-z]+)?/g,'').replace(/HewDraw Remix|\bHDR\b/g,'Final Mix')
    .replace(/Final Mix · /,'').replace(/\s*\((Final Mix)\)/g,'').replace(/Final Mix Final Mix/g,'Final Mix');
}

/* "/" jumps to the fighter search; Escape in the search clears it */
document.addEventListener('keydown',e=>{
  const search=document.getElementById('fighter-search');
  if(e.key==='/'&&route==='select'&&search&&document.activeElement!==search&&!e.ctrlKey&&!e.metaKey&&!e.altKey){e.preventDefault();search.focus();search.select();}
  else if(e.key==='Escape'&&search&&document.activeElement===search&&search.value){fighterQuery='';search.value='';renderRoster();e.stopPropagation();}
},true);

/* move-group symbols, printed in the guide's inks (tools/make_icons.py) */
Object.entries({"Jab & Tilts":"tilts","Smash Attacks":"smash","Special Moves":"specials","Aerials":"aerials","Defense & Grab":"defense","Throws":"throws","Movement":"movement","Taunts":"taunts"})
  .forEach(([cat,file])=>{CAT_ICONS[cat]='<img src="brand/icons/'+file+'.png" alt="" width="256" height="256">';});

/* which of the four inks a portrait is printed in: scattered by name, never the same as the card before it */
let fmInkPrev=-1;
function fmInk(name){
  let h=7;for(const c of name)h=(h*31+c.charCodeAt(0))>>>0;
  let k=(h>>>3)%4;if(k===fmInkPrev)k=(k+1+(h%3))%4;
  fmInkPrev=k;return k;
}
