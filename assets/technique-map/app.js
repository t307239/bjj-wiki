/* 柔術の技マップ（Wiki 版）。もとの試作から、アカウント保存と言語の切り替えを外し、
   記録はこのブラウザ（localStorage）だけに残す。言語はページの言語（/ja/・/en/・/pt/）で決まる。 */
(()=>{
const D=window.BJJ,P=D.P,K=D.K,UI=D.UI,LANGS=['ja','en','pt'];
/* Wiki の技のページの名前（ページを作るときに埋め込む）。?add=slug で来たときの名前と、復習の答えに出す「Wiki で読む」に使う */
const WIKI=(()=>{try{return JSON.parse(document.getElementById('bm-wiki').textContent)}catch(_){return {pages:{},byKey:{}}}})();
/* 計測。技の名前やメモなど、本人が書いた文字は送らない */
const ga=(name,params)=>{try{if(window.gtag)window.gtag('event',name,Object.assign({lang},params||{}))}catch(_){}};
const flag=k=>{try{return localStorage.getItem(k)}catch(_){return null}};
const setFlag=(k,v)=>{try{localStorage.setItem(k,v)}catch(_){}};
const $=id=>document.getElementById(id);
const BM=$('bm');
/* Wiki 版で足した言葉 */
const XUI={
  ja:{readWiki:'Wiki で読む',importBtn:'記録を読み込む',importPh:'書き出した記録をここに貼る',importGo:'読み込む',
    importBad:'読み込めませんでした。書き出した記録をそのまま貼ってください',importNone:'新しく足す記録はありませんでした',importDone:'{n}件の記録を足しました',
    already:'この技はもう復習に入っています',a2hs:'記録はこのブラウザにだけ残ります。書き始める前に、共有ボタンから「ホーム画面に追加」して、そこから開いて使うと記録が消えにくくなります。'},
  en:{readWiki:'Read on the wiki',importBtn:'Import notes',importPh:'Paste notes you exported',importGo:'Import',
    importBad:'Could not read that. Paste the exported notes exactly as they were copied',importNone:'Nothing new to add',importDone:'Added {n} items',
    already:'This technique is already in your reviews',a2hs:'Your notes stay only in this browser. Before you start, add this page to your Home Screen from the Share button and open it from there, so your notes are less likely to be cleared.'},
  pt:{readWiki:'Ler na wiki',importBtn:'Importar anotações',importPh:'Cole aqui as anotações exportadas',importGo:'Importar',
    importBad:'Não foi possível ler. Cole as anotações exportadas sem alterar nada',importNone:'Nada novo para adicionar',importDone:'{n} itens adicionados',
    already:'Esta técnica já está nas suas revisões',a2hs:'Suas anotações ficam só neste navegador. Antes de começar, adicione esta página à Tela de Início pelo botão Compartilhar e abra por lá, para que não se percam.'}
};
const esc=s=>String(s).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const still=matchMedia('(prefers-reduced-motion: reduce)').matches;
let lang='ja',ui=UI.ja;
const tr=s=>{const a=String(s).split('|');return a[LANGS.indexOf(lang)]??a[0]};
/* 技の鍵は「ポジション.側.日本語名」。並べ替えても自分の印が外れないように、順番ではなく名前で結ぶ */
const BASE=D.T.map(([p,s,k,n,r,cs,g],x)=>({i:'b'+x,key:'b:'+p+'.'+s+'.'+n.split('|')[0],p,s,k,n,r,gi:g||'',own:false,cs:cs.map(([ck,cn,cr])=>({k:ck,n:cn,r:cr}))}));
let techs=BASE.slice();
const other=(p,s)=>{const o=P[p];return s===o.L?o.R:o.L};
let pos='cg',focus='',gi='all',hist=[],open=new Set(),skipHash=false,onlyMine=false;
/* 表示は「全体図」(all) と「ポジション」(pos)。sel は全体図で選んだ点（'cg.b'・'stand'・'fin'） */
let view='home',sel='';

/* 自分の記録。印・メモ・自分の技・自分の返しを、1件ずつ別の文書として持つ（上書きで消し合わないため） */
const me={marks:new Map(),notes:[],mine:[],mycs:[],revs:new Map()};
let store='wait',armed='';
const drafts=new Map(),forms=new Set();
const LS='bjjmap.mine.v1';
const today=()=>{const d=new Date();return `${d.getFullYear()}-${String(d.getMonth()+1).padStart(2,'0')}-${String(d.getDate()).padStart(2,'0')}`};
const rid=()=>'l'+Date.now().toString(36)+Math.random().toString(36).slice(2,7);
const hid=s=>{let h=5381;for(const ch of s)h=((h*33)^ch.codePointAt(0))>>>0;return 'k'+h.toString(36)};
const clean=(s,n)=>String(s||'').replace(/\|/g,'｜').trim().slice(0,n);
const sideOk=(p,s)=>p==='stand'?true:!!P[p]&&(s===P[p].L||s===P[p].R);
const resOk=r=>r==='fin'||r==='stand'||(typeof r==='string'&&(([p,s])=>p!=='stand'&&!!P[p]&&sideOk(p,s))(r.split('.')));

/* 道着の絞り込み。'gi' は道着ありの試合だけ、'nogi' はノーギだけで使う技 */
const giOk=g=>!g||gi==='all'||g===gi;
const posOk=id=>giOk(P[id].gi||'');
const resPos=r=>r==='fin'?null:r.split('.')[0];
const notesOf=key=>me.notes.filter(n=>n.key===key);
const mycsOf=key=>me.mycs.filter(c=>c.key===key&&K[c.k]&&resOk(c.r)).map(c=>({k:c.k,n:c.n,r:c.r,own:true,id:c.id}));
const marked=t=>t.own||me.marks.has(t.key)||notesOf(t.key).length>0||mycsOf(t.key).length>0;
const tOk=t=>giOk(t.gi)&&posOk(t.p)&&(!t.r||t.r==='fin'||posOk(resPos(t.r)))&&(!onlyMine||marked(t));
const cOk=c=>c.r==='fin'||posOk(resPos(c.r));
const csOf=t=>[...t.cs,...mycsOf(t.key)].filter(cOk);
function rebuildTechs(){
  /* ホームの書く欄は名前・どこから・ポイントだけなので、種類（k）と行き先（r）は空でもよい。空の技は流れ図の矢印には載せない */
  const mine=me.mine.filter(m=>P[m.p]&&sideOk(m.p,m.s)&&typeof m.n==='string'&&m.n).map(m=>({i:'u'+m.id,key:'u:'+m.id,id:m.id,p:m.p,s:m.p==='stand'?(m.s==='g'?'g':'a'):m.s,k:K[m.k]?m.k:'',n:m.n,r:typeof m.r==='string'&&resOk(m.r)?m.r:'',gi:'',own:true,cs:[],pt:Array.isArray(m.pt)?m.pt.filter(x=>typeof x==='string'&&x).slice(0,3):[],cue:typeof m.cue==='string'?m.cue:'',d:typeof m.d==='string'?m.d:'',w:typeof m.w==='string'&&WIKI.pages[m.w]?m.w:''}));
  techs=BASE.concat(mine);
}
function resName(r){
  if(r==='fin')return ui.fin;
  const [p,s]=r.split('.'),o=P[p],nm=tr(o.n);
  if(!s||!o.ss[s])return nm;
  const ss=tr(o.ss[s]);
  /* 「タートル（亀）（攻め）」のように括弧が重ならないよう、名前の後ろの括弧は外してから側を足す */
  return lang==='ja'?`${nm.replace(/（[^（）]*）$/,'')}（${ss}）`:`${nm} (${ss})`;
}
const kChip=k=>K[k]?`<span class="k" style="--kc:var(--k-${k})">${esc(tr(K[k].n))}</span>`:'';
const nodeKey=(p,s)=>p==='stand'?'stand':`${p}.${s}`;
const MK={ok:'markOk',work:'markWork',stuck:'markStuck'};
function resOptions(sel){
  let h=`<option value="fin"${sel==='fin'?' selected':''}>${esc(ui.fin)}</option>`;
  for(const [,,ids] of D.GROUPS)for(const p of ids){
    if(!posOk(p))continue;
    if(p==='stand'){h+=`<option value="stand"${sel==='stand'?' selected':''}>${esc(tr(P.stand.n))}</option>`;continue}
    for(const s of [P[p].L,P[p].R]){const v=`${p}.${s}`;h+=`<option value="${v}"${sel===v?' selected':''}>${esc(resName(v))}</option>`}
  }
  return h;
}
const kindOptions=sel=>Object.keys(K).map(k=>`<option value="${k}"${sel===k?' selected':''}>${esc(tr(K[k].n))}</option>`).join('');
const dv=(k,d)=>drafts.has(k)?drafts.get(k):d;

function renderTop(){
  $('q').placeholder=ui.search;$('q').setAttribute('aria-label',ui.search);
  const o=$('gi').options;o[0].textContent=ui.giAll;o[1].textContent=ui.gi;o[2].textContent=ui.nogi;
  $('open3d').textContent=ui.see3d;
  $('views').setAttribute('aria-label',ui.views);
  for(const b of $('views').querySelectorAll('button'))b.textContent=b.dataset.v==='home'?ui.viewHome:b.dataset.v==='all'?ui.viewAll:ui.viewPos;
  $('noteAll').textContent=ui.noteAll;
  $('onlyMine').textContent=ui.onlyMine;$('onlyMine').setAttribute('aria-pressed',String(onlyMine));
  $('toMap').textContent=ui.toMap;
  $('note').textContent=ui.note;
  $('legend').innerHTML=`<b>${esc(ui.legend)}</b>`+Object.keys(K).map(kChip).join('');
  $('ovTitle').textContent=ui.view3d;$('ovHint').textContent=ui.hint3d;$('close3d').textContent=ui.close;
  $('xpBtn').textContent=ui.exportBtn;$('xpCopy').textContent=ui.copy;
  $('imBtn').textContent=ui.importBtn;$('imText').placeholder=ui.importPh;$('imText').setAttribute('aria-label',ui.importBtn);$('imGo').textContent=ui.importGo;
  $('a2hsText').textContent=ui.a2hs;$('a2hsX').textContent=ui.close;
  document.querySelector('.posnav').setAttribute('aria-label',ui.positions);
  renderStore();
}
function renderStore(){
  $('store').textContent={db:ui.storeDb,local:ui.storeLocal,wait:ui.storeWait,stale:ui.storeStale,none:ui.storeNone}[store]||'';
}
function renderChips(){
  $('chips').innerHTML=D.GROUPS.map(([g,gn,ids])=>`<div class="grp"><span class="gl">${esc(tr(gn))}</span>${ids.map(id=>{
    const n=techs.filter(t=>t.p===id&&marked(t)).length;
    return `<button type="button" class="chip" data-p="${id}" aria-current="${id===pos}" ${posOk(id)?'':'disabled'}>${esc(tr(P[id].n))}${P[id].gi?`<small>${esc(ui.tagGi)}</small>`:''}${n?`<span class="mc">${n}</span>`:''}</button>`;
  }).join('')}</div>`).join('');
  const c=$('chips').querySelector('[aria-current="true"]');
  if(c){const box=$('chips');box.scrollLeft=Math.max(0,c.offsetLeft-box.clientWidth/2+c.offsetWidth/2)}
}
function fromName(p,s){return p!=='stand'&&s?resName(`${p}.${s}`):tr(P[p].n)}
/* このポジションへ来る技：自分の技の行き先と、相手の返しの行き先の両方から集める */
function incoming(){
  const out=[],seen=new Set();
  const push=(name,p,s)=>{const go=nodeKey(p,s),key=name+'>'+go;if(seen.has(key))return;seen.add(key);out.push({name,go,from:fromName(p,s)})};
  for(const t of techs){
    if(!tOk(t)||t.p===pos)continue;
    if(resPos(t.r)===pos)push(tr(t.n),t.p,t.s);
    for(const c of csOf(t))if(resPos(c.r)===pos)push(tr(c.n),t.p,t.p==='stand'?'':other(t.p,t.s));
  }
  return out;
}
function delBtn(id,attr){return `<button type="button" class="x${armed===id?' armed':''}" ${attr}="${esc(id)}">${esc(armed===id?ui.delSure:ui.del)}</button>`}
function noteHtml(n){return `<li class="ni"><div class="nd"><span>${esc(n.d||'')}</span>${delBtn('n:'+n.id,'data-delnote')}</div><p>${esc(n.x||'')}</p></li>`}
function myHtml(t){
  const m=me.marks.get(t.key)||'',ns=notesOf(t.key).slice().sort((a,b)=>(b.at||0)-(a.at||0));
  const ok=ns.filter(n=>n.t==='ok'),st=ns.filter(n=>n.t==='stuck');
  const ro=store==='none';
  const marks=['ok','work','stuck'].map(k=>`<button type="button" class="mb ${k}" data-mark="${k}" data-key="${esc(t.key)}" aria-pressed="${m===k}"${ro?' disabled':''}>${esc(ui[MK[k]])}</button>`).join('');
  const cmp=ns.length?`<div class="cmp"><div><h4>${esc(ui.noteOk)}</h4><ul>${ok.map(noteHtml).join('')||'<li class="none">—</li>'}</ul></div><div><h4>${esc(ui.noteStuck)}</h4><ul>${st.map(noteHtml).join('')||'<li class="none">—</li>'}</ul></div></div>`:'';
  const dk='n:'+t.i;
  const edit=ro?'':`<textarea class="nt" id="nt-${esc(t.i)}" data-dk="${esc(dk)}" maxlength="500" placeholder="${esc(ui.notePh)}">${esc(dv(dk,''))}</textarea><div class="row"><button type="button" class="btn sm" data-note="ok" data-t="${esc(t.i)}">${esc(ui.saveOk)}</button><button type="button" class="btn sm" data-note="stuck" data-t="${esc(t.i)}">${esc(ui.saveStuck)}</button></div>`;
  const del=t.own&&!ro?`<div class="row">${delBtn('u:'+t.id,'data-delmine')}</div>`:'';
  const rv=me.revs.get(t.key),rvb=ro?'':`<div class="row rvt"><button type="button" class="btn sm" data-rvt="${esc(t.key)}">${esc(rv?ui.outRv:ui.inRv)}</button>${rv?`<span class="cl">${esc(ui.rvDue.replace('{d}',md(rv.due)))}</span>`:''}</div>`;
  return `<div class="my"><p class="cl">${esc(ui.myRecord)}</p><div class="marks" role="group" aria-label="${esc(ui.myRecord)}">${marks}</div>${rvb}${cmp}${edit}${del}</div>`;
}
function cFormHtml(t){
  const fk='c:'+t.i,show=forms.has(fk);
  if(store==='none')return '';
  return `<button type="button" class="lk" data-form="${esc(fk)}" aria-expanded="${show}">${esc(ui.addCounter)}</button><div class="form" data-fk="${esc(fk)}"${show?'':' hidden'}><label>${esc(ui.fName)}<input data-dk="${esc(fk)}:n" maxlength="60" value="${esc(dv(fk+':n',''))}"></label><label>${esc(ui.fKind)}<select data-dk="${esc(fk)}:k">${kindOptions(dv(fk+':k','defense'))}</select></label><label>${esc(ui.fResult)}<select data-dk="${esc(fk)}:r">${resOptions(dv(fk+':r',nodeKey(t.p,t.p==='stand'?'':other(t.p,t.s))))}</select></label><div class="row"><button type="button" class="btn sm" data-addc="${esc(t.i)}">${esc(ui.add)}</button><button type="button" class="btn sm" data-form="${esc(fk)}">${esc(ui.cancel)}</button></div></div>`;
}
function techHtml(t){
  const isOpen=open.has(t.i),cs=csOf(t),m=me.marks.get(t.key),nn=notesOf(t.key).length;
  const go=!t.r?'':t.r==='fin'?`<span class="go fin">${esc(ui.fin)}</span>`:`<button type="button" class="go" data-go="${esc(t.r)}">→ ${esc(resName(t.r))}</button>`;
  const tag=t.gi?`<span class="gtag">${esc(t.gi==='gi'?ui.tagGi:ui.tagNogi)}</span>`:'';
  const own=t.own?`<span class="own">${esc(ui.mineTag)}</span>`:'';
  const mk=m?`<span class="mk ${m}">${esc(ui[MK[m]])}</span>`:'';
  const cnt=cs.length?`<span class="cnt">${esc(ui.counterN.replace('{n}',cs.length))}</span>`:'';
  const nc=nn?`<span class="cnt">${esc(ui.notesN.replace('{n}',nn))}</span>`:'';
  const list=cs.length?cs.map(c=>{
    const to=c.r==='fin'?`<span class="to fin">${esc(ui.fin)}</span>`:`<span class="to">→ ${esc(resName(c.r))}</span>`;
    const inner=`${kChip(c.k)}${c.own?`<span class="own">${esc(ui.mineTag)}</span>`:''}<span class="cnm">${esc(tr(c.n))}</span>${to}`;
    const x=c.own&&store!=='none'?delBtn('c:'+c.id,'data-delc'):'';
    return c.r==='fin'||c.own?`<div class="cn">${inner}${c.r!=='fin'&&c.own?`<button type="button" class="x" data-go="${esc(c.r)}">→</button>`:''}${x}</div>`:`<button type="button" class="cn" data-go="${esc(c.r)}">${inner}</button>`;
  }).join(''):`<p class="none">${esc(ui.noCounters)}</p>`;
  return `<div class="tn${isOpen?' open':''}" id="t${esc(t.i)}" data-side="${t.s}"><button type="button" class="tb" data-t="${esc(t.i)}" aria-expanded="${isOpen}" aria-controls="cs${esc(t.i)}">${kChip(t.k)}<span class="nm">${esc(tr(t.n))}</span>${own}${mk}${tag}${cnt}${nc}</button>${go}<div class="cs" id="cs${esc(t.i)}"${isOpen?'':' hidden'}>${ptsHtml(t)}${vidLinks(t)}<p class="cl">${esc(ui.counters)}</p>${list}${cFormHtml(t)}${myHtml(t)}</div></div>`;
}
function tFormHtml(side){
  if(store==='none')return '';
  const fk='m:'+pos+'.'+side,show=forms.has(fk);
  return `<button type="button" class="lk" data-form="${esc(fk)}" aria-expanded="${show}">${esc(ui.addTech)}</button><div class="form" data-fk="${esc(fk)}"${show?'':' hidden'}><label>${esc(ui.fName)}<input data-dk="${esc(fk)}:n" maxlength="60" value="${esc(dv(fk+':n',''))}"></label><label>${esc(ui.fKind)}<select data-dk="${esc(fk)}:k">${kindOptions(dv(fk+':k','move'))}</select></label><label>${esc(ui.fResult)}<select data-dk="${esc(fk)}:r">${resOptions(dv(fk+':r','fin'))}</select></label>${ptFields(fk)}<div class="row"><button type="button" class="btn sm" data-addt="${esc(side)}">${esc(ui.add)}</button><button type="button" class="btn sm" data-form="${esc(fk)}">${esc(ui.cancel)}</button></div></div>`;
}
function colHtml(side){
  const list=techs.filter(t=>t.p===pos&&t.s===side&&tOk(t));
  const you=focus===side?`<span class="you">${esc(ui.you)}</span>`:'';
  const empty=onlyMine?`<p class="none">${esc(ui.emptyMine)}</p>`:'<p class="none">—</p>';
  return `<h3 class="sh"><i></i>${esc(tr(P[pos].s[side]))}${you}</h3>${list.map(techHtml).join('')||empty}${tFormHtml(side)}`;
}
function ctrHtml(){
  const o=P[pos],g=D.GROUPS.find(x=>x[0]===o.g),inc=incoming();
  return `<p class="cg">${esc(tr(g[1]))}${o.gi?` · ${esc(ui.tagGi)}`:''}</p><h2>${esc(tr(o.n))}</h2>${lang!=='en'?`<p class="ce">${esc(o.n.split('|')[1])}</p>`:''}<div class="row"><button type="button" class="back" id="back"${hist.length?'':' disabled'}>← ${esc(ui.back)}</button><button type="button" class="back" id="toAll">${esc(ui.toAll)}</button></div><details class="inc"${inc.length?'':' hidden'}><summary>${esc(ui.incoming)} · ${inc.length}</summary><div class="incl">${inc.map(x=>`<button type="button" class="ic" data-go="${esc(x.go)}">${esc(x.name)}<span>← ${esc(x.from)}</span></button>`).join('')}</div></details>`;
}
function renderMap(){
  const o=P[pos];
  $('ctr').innerHTML=ctrHtml();
  $('colL').dataset.side=o.L;$('colR').dataset.side=o.R;
  $('colL').innerHTML=colHtml(o.L);
  $('colR').innerHTML=colHtml(o.R);
  requestAnimationFrame(draw);
}
/* 入力中の欄を作り直すと書いた文字が消えるので、入力中は描き直しを待つ */
let pend=false,deferred=false;
const busyField=()=>{const a=document.activeElement;return !!(a&&a.closest&&a.closest('#mm,#lrn')&&/^(INPUT|TEXTAREA|SELECT)$/.test(a.tagName))};
function render(){
  const home=view==='home',all=view==='all',pv=view==='pos';
  $('home').hidden=!home;$('allv').hidden=!all;$('top').hidden=!pv;document.querySelector('.posnav').hidden=!pv;
  BM.classList.toggle('home',home);document.body.classList.toggle('bm-wide',!home);
  for(const b of $('views').querySelectorAll('button'))b.setAttribute('aria-pressed',String(b.dataset.v===view));
  $('lead').textContent=home?ui.leadHome:all?ui.leadAll:ui.lead;
  BM.classList.toggle('sheet',all&&!!sel);
  if(home)renderLearn();else if(all)renderAll();else{renderChips();renderMap()}
  if(RV)renderRv();
  renderStore();keep();
}

/* 全体図：柔術の流れ。箱は自分のいる場所（左は自分が下、右は自分が上）、矢印はそこからすること。上から下へ試合の進む順 */
const BLK={S:['stand'],B:['cg.b','og.b','hg.b','bf.b','dlr.b','sp.b','kg.b','slx.b','ag.t'],T1:['cg.t','og.t','hg.t','bf.t','dlr.t','sp.t','kg.t','slx.t','ag.b'],T2:['sc.t','kob.t','ns.t','tu.t','m.t','bk.t'],D:['sc.b','kob.b','ns.b','tu.b','m.b','bk.b'],F:['fin']};
const BSIDE={B:'b',T1:'t',T2:'t',D:'b'},AREA={S:'s',B:'b',T1:'t1',T2:'t2',D:'d',F:'f'},BORD=['S','B','T1','T2','D','F'];
const BOF={};for(const k in BLK)for(const id of BLK[k])BOF[id]=k;
/* 矢印にするのは主な流れだけ。ほかの行き先（ガードの中からの極めなど）は箱のパネルに出す */
const FLOW=[['pull','S','B'],['td','S','T2'],['sw','B','T1'],['swb','B','T2'],['pass','T1','T2'],['esc','D','B'],['subT','T2','F'],['subB','B','F']];
const FLOWKEY=Object.fromEntries(FLOW.map(([id,a,b])=>[a+'>'+b,id]));
const pOf=id=>id==='fin'||id==='stand'?id:id.split('.')[0];
const nodeOk=id=>id==='fin'||id==='stand'||(!!BOF[id]&&posOk(pOf(id)));
const validSel=s=>typeof s==='string'&&(!!BLK[s]||(s.includes('>')&&s.split('>').length===2&&s.split('>').every(x=>!!BLK[x])));
const toNode=r=>r==='fin'?'fin':r==='stand'?'stand':r;
const KORD=Object.keys(K);
const byKind=(a,b)=>KORD.indexOf(a.k)-KORD.indexOf(b.k)||tr(a.n).localeCompare(tr(b.n));
function chipName(id){
  if(id==='fin')return ui.fin;
  const p=pOf(id),o=P[p];
  if(id==='stand')return tr(o.sh);
  if(id==='tu.t')return ui.tuAtk;
  if(p==='ag'){const ss=tr(o.ss[id.split('.')[1]]);return lang==='ja'?`${tr(o.sh)}（${ss}）`:`${tr(o.sh)} (${ss})`}
  return tr(o.sh);
}
function markCounts(id){
  const c={ok:0,work:0,stuck:0};
  for(const t of techs)if(nodeKey(t.p,t.s)===id&&giOk(t.gi)){const m=me.marks.get(t.key);if(m)c[m]++}
  return c;
}
const hasMine=id=>techs.some(t=>nodeKey(t.p,t.s)===id&&giOk(t.gi)&&marked(t));
const bName=k=>{const n=ui.blk[k].n,s=BSIDE[k];if(!s)return n;const w=s==='b'?ui.sideB:ui.sideT;return lang==='ja'?`${n}（${w}）`:`${n} (${w})`};
/* 箱から箱へのつながり。同じ箱の中の移り変わりは数えない */
let BE=new Map();
function blockEdges(){
  const m=new Map();
  for(const t of techs){
    if(!tOk(t))continue;
    if(!t.r||!K[t.k])continue;
    const a=BOF[nodeKey(t.p,t.s)],b=BOF[toNode(t.r)];
    if(!a||!b||a===b)continue;
    const key=a+'>'+b;
    if(!m.has(key))m.set(key,{key,a,b,list:[],ks:{}});
    const e=m.get(key);e.list.push(t);e.ks[t.k]=(e.ks[t.k]||0)+1;
  }
  for(const e of m.values())e.k=Object.keys(e.ks).sort((x,y)=>e.ks[y]-e.ks[x])[0];
  return m;
}
const edgeVerb=e=>{const f=FLOWKEY[e.key];return f?ui.flow[f]:[...new Set(e.list.map(t=>t.k))].slice(0,2).map(k=>tr(K[k].n)).join(lang==='ja'?'・':' / ')};
const isOn=e=>sel===e.key||(!!BLK[sel]&&(sel==='F'?e.b==='F':e.a===sel));
function relMap(){
  const m=new Map();
  if(!sel)return m;
  if(sel.includes('>')){const e=BE.get(sel);if(e){m.set(e.a,e.k);m.set(e.b,e.k)}return m}
  for(const e of BE.values())if(isOn(e)){const o=sel==='F'?e.a:e.b;if(!m.has(o))m.set(o,e.k)}
  return m;
}
function blockHtml(k,rel){
  const ids=BLK[k].filter(nodeOk),side=BSIDE[k]||'';
  const m={ok:0,work:0,stuck:0};for(const id of ids){const c=markCounts(id);for(const x in m)m[x]+=c[x]}
  const on=sel===k,r=rel.get(k);
  const cls=['bk',k==='F'?'goal':'',on?'on':'',r&&!on?'rel':'',sel&&!on&&!r?'far':'',onlyMine&&k!=='F'&&!ids.some(hasMine)?'dim':'',!sel&&focus&&BOF[nodeKey(pos,focus)]===k?'cur':''].filter(Boolean).join(' ');
  const st=`grid-area:${AREA[k]}${r&&!on?`;--dc:var(--k-${r})`:''}`;
  const tag=side?`<span class="tg">${esc(side==='b'?ui.youB:ui.youT)}</span>`:'';
  const dots=['ok','work','stuck'].filter(x=>m[x]).map(x=>`<span class="dm ${x}" title="${esc(ui[MK[x]])}">${m[x]}</span>`).join('');
  return `<button type="button" class="${cls}" style="${st}" data-blk="${k}" data-side="${side}" aria-pressed="${on}">${tag}<b>${esc(ui.blk[k].n)}</b><small>${esc(ui.blk[k].d)}</small>${dots?`<span class="bm">${dots}</span>`:''}</button>`;
}
function chipHtml(id){
  const ok=nodeOk(id),m=markCounts(id),p=pOf(id),dim=onlyMine&&!hasMine(id);
  const tag=P[p]&&P[p].gi?`<small>${esc(ui.tagGi)}</small>`:'';
  const dots=['ok','work','stuck'].filter(k=>m[k]).map(k=>`<span class="dm ${k}" title="${esc(ui[MK[k]])}">${m[k]}</span>`).join('');
  return `<button type="button" class="nd${dim?' dim':''}" data-openp="${id}"${ok?'':' disabled'}>${esc(chipName(id))}${tag}${dots}</button>`;
}
function exitHtml(e,inc){
  const o=inc?e.a:e.b;
  return `<button type="button" class="pi" data-edge="${e.key}"><span class="k" style="--kc:var(--k-${e.k})">${esc(edgeVerb(e))}</span><span class="nm">${inc?'← ':'→ '}${esc(bName(o))}</span><span class="cnt">${esc(ui.techN.replace('{n}',e.list.length))}</span></button>`;
}
function techItem(t){
  const m=me.marks.get(t.key);
  const mk=m?`<span class="mk ${m}">${esc(ui[MK[m]])}</span>`:'';
  const own=t.own?`<span class="own">${esc(ui.mineTag)}</span>`:'';
  const from=t.p==='stand'?tr(P.stand.n):resName(nodeKey(t.p,t.s)),to=t.r==='fin'?ui.fin:t.r?resName(t.r):'';
  return `<button type="button" class="pi" data-tech="${esc(t.i)}">${kChip(t.k)}<span class="nm">${esc(tr(t.n))}</span>${own}${mk}<span class="to">${esc(from)} → ${esc(to)}</span></button>`;
}
function panelHtml(){
  if(!sel)return `<p class="hint">${esc(ui.pickHint)}</p>`;
  const x=`<button type="button" class="x" data-unsel>${esc(ui.close)}</button>`;
  const none=`<p class="none">${esc(onlyMine?ui.emptyMine:ui.noOut)}</p>`;
  if(sel.includes('>')){
    const e=BE.get(sel),[a,b]=sel.split('>'),list=e?e.list.slice().sort(byKind):[];
    const title=e?edgeVerb(e):(ui.flow[FLOWKEY[sel]]||'');
    return `<div class="pnh"><div><h3>${esc(title)}</h3><p class="ps">${esc(bName(a))} → ${esc(bName(b))}</p></div>${x}</div><p class="cl">${esc(ui.techList)} · ${list.length}</p><div class="pl">${list.map(techItem).join('')||none}</div>`;
  }
  const k=sel,side=BSIDE[k]||'',ids=BLK[k].filter(id=>id!=='fin'),inc=k==='F';
  const head=`<div class="pnh"><div>${side?`<span class="tg ${side}">${esc(side==='b'?ui.youB:ui.youT)}</span>`:''}<h3>${esc(ui.blk[k].n)}</h3><p class="ps">${esc(ui.blk[k].d)}</p></div>${x}</div>`;
  const chips=ids.length?`<p class="cl">${esc(ui.posIn)}</p><div class="cps">${ids.map(chipHtml).join('')}</div>`:'';
  const fo=e=>{const i=FLOW.findIndex(f=>f[1]+'>'+f[2]===e.key);return i<0?99:i};
  const exits=[...BE.values()].filter(e=>inc?e.b===k:e.a===k).sort((p,q)=>fo(p)-fo(q)||q.list.length-p.list.length);
  return head+chips+`<p class="cl">${esc(inc?ui.toGoal:ui.goesTo)}</p><div class="pl">${exits.map(e=>exitHtml(e,inc)).join('')||none}</div>`;
}
function renderAll(){
  BE=blockEdges();
  const rel=relMap();
  $('rm').innerHTML='<svg id="lw" aria-hidden="true"></svg>'+BORD.map(k=>blockHtml(k,rel)).join('')+'<div id="pills"></div>';
  const pn=$('pn');pn.innerHTML=panelHtml();pn.classList.toggle('empty',!sel);
  requestAnimationFrame(drawAll);
}
const f1=v=>v.toFixed(1);
const bez=(a,b,c,d,t)=>{const u=1-t;return u*u*u*a+3*u*u*t*b+3*u*t*t*c+t*t*t*d};
function head(x,y,dx,dy){const L=Math.hypot(dx,dy)||1,ux=dx/L,uy=dy/L,bx=x-ux*9,by=y-uy*9;return `M${f1(x)} ${f1(y)}L${f1(bx-uy*5)} ${f1(by+ux*5)}L${f1(bx+uy*5)} ${f1(by-ux*5)}Z`}
function cub(x1,y1,c1x,c1y,c2x,c2y,x2,y2){return {d:`M${f1(x1)} ${f1(y1)}C${f1(c1x)} ${f1(c1y)} ${f1(c2x)} ${f1(c2y)} ${f1(x2)} ${f1(y2)}`,ah:head(x2,y2,x2-c2x,y2-c2y),lx:bez(x1,c1x,c2x,x2,0.5),ly:bez(y1,c1y,c2y,y2,0.5)}}
/* 矢印の通り道。長い2本（テイクダウン、下からの極め）は外側を回して、ほかの箱を横切らないようにする */
function geom(id,A,B,xl,xr){
  const k=Math.max(22,(B.t-A.b)*0.5);
  switch(id){
    case 'pull':{const x1=A.l+A.w*0.25;return cub(x1,A.b,x1,A.b+k,B.cx,B.t-k,B.cx,B.t)}
    case 'subT':{const x2=B.r-B.w*0.25;return cub(A.cx,A.b,A.cx,A.b+k,x2,B.t-k,x2,B.t)}
    case 'swb':{const x1=A.r-16,x2=B.l+16;return cub(x1,A.b,x1,A.b+k,x2,B.t-k,x2,B.t)}
    case 'pass':{const x=A.r-34;return cub(x,A.b,x,A.b+10,x,B.t-10,x,B.t)}
    case 'esc':{const x=B.l+34;return cub(x,A.t,x,A.t-10,x,B.b+10,x,B.b)}
    case 'sw':{const y=A.cy,g=cub(A.r,y,A.r+10,y,B.l-10,y,B.l,y);g.ly=y-18;return g}
    case 'td':{const y1=A.cy,y2=B.cy,r=10;return {d:`M${f1(A.r)} ${f1(y1)}H${f1(xr-r)}Q${f1(xr)} ${f1(y1)} ${f1(xr)} ${f1(y1+r)}V${f1(y2-r)}Q${f1(xr)} ${f1(y2)} ${f1(xr-r)} ${f1(y2)}H${f1(B.r)}`,ah:head(B.r,y2,-1,0),lx:(A.r+xr)/2,ly:y1-17}}
    case 'subB':{const y1=A.cy,y2=B.cy,r=10;return {d:`M${f1(A.l)} ${f1(y1)}H${f1(xl+r)}Q${f1(xl)} ${f1(y1)} ${f1(xl)} ${f1(y1+r)}V${f1(y2-r)}Q${f1(xl)} ${f1(y2)} ${f1(xl+r)} ${f1(y2)}H${f1(B.l)}`,ah:head(B.l,y2,1,0),lx:(xl+B.l)/2,ly:y2-17}}
  }
  return null;
}
function drawAll(){
  if(view!=='all')return;
  const rm=$('rm'),svg=$('lw'),pills=$('pills');if(!rm||!svg||!pills)return;
  const box=rm.getBoundingClientRect();if(!box.width)return;
  const R={};
  for(const el of rm.querySelectorAll('.bk')){const r=el.getBoundingClientRect();R[el.dataset.blk]={l:r.left-box.left,r:r.right-box.left,t:r.top-box.top,b:r.bottom-box.top,w:r.width,cx:r.left-box.left+r.width/2,cy:r.top-box.top+r.height/2}}
  const lane=parseFloat(getComputedStyle(rm).paddingLeft)||22,xl=lane/2,xr=box.width-lane/2;
  const out=[],ph=[];
  for(const [id,a,b] of FLOW){
    const e=BE.get(a+'>'+b),A=R[a],B=R[b];if(!e||!A||!B)continue;
    const g=geom(id,A,B,xl,xr);if(!g)continue;
    const on=isOn(e),far=sel&&!on?' far':'',st=`--ec:var(--k-${e.k})`,w=(2.2+Math.min(e.list.length,12)*0.16).toFixed(2);
    out.push(`<path class="ar${far}" style="${st}" stroke-width="${w}" d="${g.d}"/><path class="ah${far}" style="${st}" d="${g.ah}"/>`);
    ph.push(`<button type="button" class="pill${far}${sel===e.key?' on':''}" style="${st};left:${f1(g.lx)}px;top:${f1(g.ly)}px" data-edge="${e.key}">${esc(ui.flow[id])}</button>`);
  }
  svg.setAttribute('width',box.width);svg.setAttribute('height',box.height);
  svg.setAttribute('viewBox',`0 0 ${box.width} ${box.height}`);
  svg.innerHTML=out.join('');pills.innerHTML=ph.join('');
}
function select(id){
  if(id&&!validSel(id))return;
  sel=id||'';armed='';render();
  if(sel)reveal();
}
/* 選んだ箱と関係する箱が、下から出る板に隠れないように動かす */
function reveal(){
  const els=[...document.querySelectorAll('#rm .bk.on,#rm .bk.rel')];if(!els.length)return;
  const wide=matchMedia('(min-width: 1000px)').matches,top=12;
  const bottom=(wide?innerHeight:Math.min(innerHeight,$('pn').getBoundingClientRect().top))-12;
  let lo=Infinity,hi=-Infinity;for(const el of els){const r=el.getBoundingClientRect();lo=Math.min(lo,r.top);hi=Math.max(hi,r.bottom)}
  const on=document.querySelector('#rm .bk.on');
  let dy=0;
  if(hi-lo<=bottom-top){if(lo<top)dy=lo-top;else if(hi>bottom)dy=hi-bottom}
  else if(on){const r=on.getBoundingClientRect();if(r.top<top)dy=r.top-top;else if(r.bottom>bottom)dy=r.bottom-bottom}
  if(Math.abs(dy)>4)scrollBy({top:dy,behavior:still?'auto':'smooth'});
}
function openTech(i){
  const t=techs.find(x=>x.i===i);if(!t)return;
  go(t.p,t.s);open.add(t.i);renderMap();keep();
  const el=$('t'+t.i);if(el)el.scrollIntoView({block:'center',behavior:'auto'});
}
/* 記憶の工夫：自分で書く（生成効果）、見ないで思い出す（想起練習）、日にちをあけて繰り返す（分散学習）、
   答えを見る前に頭の中で動きを1回やる（メンタルプラクティス）。間隔は 0→1→3→6→14→30→60 日。
   Why: 記録はこのブラウザにしか残らず、Safari は 7 日開かれないサイトの記録を消すことがある。
   はじめの数回を 7 日より短くして、習慣になるまでに記録が消えにくいようにする */
const IV=[0,1,3,6,14,30,60];
const md=ds=>{const a=String(ds||'').split('-');return a.length===3?`${+a[1]}/${+a[2]}`:''};
const addDays=(ds,n)=>{const [y,m,d]=ds.split('-').map(Number),t=new Date(y,m-1,d+n);return `${t.getFullYear()}-${String(t.getMonth()+1).padStart(2,'0')}-${String(t.getDate()).padStart(2,'0')}`};
function nextOf(r,g){const st=r&&Number.isInteger(r.st)?r.st:0,ns=g==='again'?1:g==='hard'?Math.max(1,st):Math.min(st+1,IV.length-1);return {st:ns,due:addDays(today(),IV[ns])}}
const dLabel=n=>n<=1?ui.dTomorrow:n<7?ui.dDays.replace('{n}',n):n<14?ui.dWeek:n<30?ui.d2Week:n<60?ui.dMonth:ui.d2Month;
/* ホームでは道着の絞り込みが見えないので、復習は絞り込みに関係なく全部を出す */
const deckItems=()=>techs.filter(t=>me.revs.has(t.key));
const dueItems=()=>{const d=today();return deckItems().filter(t=>me.revs.get(t.key).due<=d)};
function nextDue(){const d=today();let best='',n=0;for(const t of deckItems()){const x=me.revs.get(t.key).due;if(x>d){if(!best||x<best){best=x;n=1}else if(x===best)n++}}return {best,n}}
function fromOptions(sel){
  let h='';
  for(const [,,ids] of D.GROUPS)for(const p of ids){
    if(!posOk(p))continue;
    for(const s of p==='stand'?['a','g']:[P[p].L,P[p].R]){
      const v=`${p}.${s}`,nm=p==='stand'?(lang==='ja'?`${tr(P.stand.n)}（${tr(P.stand.s[s])}）`:`${tr(P.stand.n)} (${tr(P.stand.s[s])})`):resName(v);
      h+=`<option value="${v}"${sel===v?' selected':''}>${esc(nm)}</option>`;
    }
  }
  return h;
}
const ptFields=fk=>`<fieldset class="pf"><legend>${esc(ui.fPts)}</legend>${[1,2,3].map(i=>`<input data-dk="${esc(fk)}:p${i}" maxlength="80" value="${esc(dv(fk+':p'+i,''))}" aria-label="${esc(ui.fPts)} ${i}">`).join('')}</fieldset><label>${esc(ui.fCue)}<input data-dk="${esc(fk)}:c" maxlength="80" value="${esc(dv(fk+':c',''))}"></label>`;
function readPt(box,fk){
  const v=k=>{const el=box.querySelector(`[data-dk="${CSS.escape(fk+k)}"]`);return el?el.value:''};
  return {pt:[':p1',':p2',':p3'].map(k=>clean(v(k),80)).filter(Boolean),cue:clean(v(':c'),80)};
}
/* 動画は保存も貼り付けもせず、技の名前で探す画面を開くだけにする（YouTube は検索結果、インスタはハッシュタグの画面）。
   インスタのタグは投稿が多い英語名から作る（括弧と「from 〜」を外して記号を除く） */
const wikiOf=t=>t.w||WIKI.byKey[t.key]||'';
function wikiLink(t){const w=wikiOf(t);return w&&WIKI.pages[w]?`<a class="btn sm" href="${esc(w)}.html">${esc(ui.readWiki)}</a>`:''}
function vidLinks(t){
  const parts=String(t.n).split('|'),name=tr(t.n),en=parts[1]||name;
  const strip=x=>String(x).replace(/（[^）]*）|\([^)]*\)/g,'').trim();
  const pos=t.p==='stand'?'':strip(tr(P[t.p].n)),posEn=t.p==='stand'?'':strip(String(P[t.p].n).split('|')[1]||'');
  const q=lang==='ja'?`${name} ${pos} 柔術`:lang==='pt'?`${name} ${pos} jiu jitsu`:`${en} ${posEn} bjj`;
  const tag=en.replace(/\([^)]*\)/g,'').replace(/\bfrom\b.*$/i,'').normalize('NFKC').toLowerCase().replace(/[^\p{L}\p{N}]/gu,'');
  const yt='https://www.youtube.com/results?search_query='+encodeURIComponent(q.replace(/\s+/g,' ').trim());
  const ig=tag?'https://www.instagram.com/explore/tags/'+encodeURIComponent(tag)+'/':'';
  return `<div class="vl"><span class="cl">${esc(ui.vidFind)}</span><a class="btn sm" href="${esc(yt)}" target="_blank" rel="noopener noreferrer">${esc(ui.vidYT)}</a>${ig?`<a class="btn sm" href="${esc(ig)}" target="_blank" rel="noopener noreferrer">${esc(ui.vidIG)}</a>`:''}${wikiLink(t)}</div>`;
}
function ptsHtml(t){
  if(!t.own||(!(t.pt&&t.pt.length)&&!t.cue))return '';
  return `<div class="pts">${t.pt&&t.pt.length?`<p class="cl">${esc(ui.pts)}</p><ol>${t.pt.map(x=>`<li>${esc(x)}</li>`).join('')}</ol>`:''}${t.cue?`<p class="cue"><b>${esc(ui.cue)}</b>${esc(t.cue)}</p>`:''}${t.d?`<p class="cl">${esc(ui.fDate)} ${esc(md(t.d))}</p>`:''}</div>`;
}
let learnOpen=false,fromWiki='';
/* ホーム。見せるのは「今日の復習」と「習った技を書く」の2つだけ（ほかは下の「技の一覧と流れ図」へ）。
   書く欄は名前・どこから・ポイントの3つに絞る。書く手間が小さいほど続き、思い出す練習には名前と出だしとポイントがあれば足りるため */
const PT_MAX=3,PT_LEN=80;
function renderLearn(){
  const el=$('lrn');if(!el)return;
  const ready=store==='db'||store==='local'||store==='stale',n=deckItems().length,due=dueItems().length,nx=nextDue();
  let rv;
  if(store==='none')rv=`<p class="hx">${esc(ui.storeNone)}</p>`;
  else if(store==='wait')rv=`<p class="hx">${esc(ui.storeWait)}</p>`;
  else if(!n)rv=`<p class="hs">${esc(ui.hEmpty)}</p><p class="hx">${esc(ui.rvEmpty)}</p>`;
  else if(due)rv=`<p class="hn"><b>${due}</b><span>${esc(ui.hUnit)}</span></p><button type="button" class="btn hb rvgo" id="rvStart">${esc(ui.rvStart)}</button>`;
  /* 今日の分を終えた日は「終わりました」と出す（小さな達成の手応えが、次の日も開く理由になる） */
  else rv=`<p class="hs">${esc([...me.revs.values()].some(r=>r&&r.last===today())?ui.hDone:ui.hNone)}</p>${nx.best?`<p class="hx">${esc(ui.rvNext.replace('{d}',md(nx.best)).replace('{n}',nx.n))}</p>`:''}`;
  const wr=learnOpen&&ready
    ?`<div class="hf"><label>${esc(ui.fTech)}<input data-dk="L:n" maxlength="60" autocomplete="off" enterkeyhint="next" placeholder="${esc(ui.namePh)}" value="${esc(dv('L:n',''))}"></label><label>${esc(ui.fFrom)}<select data-dk="L:f">${fromOptions(dv('L:f','cg.b'))}</select></label><label>${esc(ui.fPtsLines)}<textarea data-dk="L:t" maxlength="400" rows="3" placeholder="${esc(ui.ptsPh)}">${esc(dv('L:t',''))}</textarea></label><div class="row"><button type="button" class="btn hb pri" id="learnSave">${esc(ui.write)}</button><button type="button" class="btn" id="learnBtn2">${esc(ui.cancel)}</button></div></div>`
    :`<button type="button" class="btn hb${due?'':' pri'}" id="learnBtn" aria-expanded="false"${ready?'':' disabled'}>${esc(ui.writeBtn)}</button>`;
  el.innerHTML=`<article class="hc" aria-labelledby="hRv"><h2 id="hRv">${esc(ui.rvToday)}</h2>${rv}</article><article class="hc" aria-labelledby="hWr"><h2 id="hWr">${esc(ui.writeTitle)}</h2>${wr}</article>`;
}
function saveLearn(){
  const box=$('lrn'),fld=k=>box.querySelector(`[data-dk="L:${k}"]`),v=k=>{const el=fld(k);return el?el.value:''};
  const n=clean(v('n'),60);
  if(!n){toast(ui.needName);const el=fld('n');if(el)el.focus();return}
  const [p,s]=v('f').split('.');
  if(!P[p]||(p==='stand'?!['a','g'].includes(s):!sideOk(p,s))){toast(ui.saveFail);return}
  /* ポイントは1行に1つ。3つを超えたり1行が長すぎたりしたら、黙って切らずに知らせて直してもらう（要点を絞ること自体が覚える助けになる） */
  const lines=v('t').split(/\r?\n/).map(x=>x.trim()).filter(Boolean);
  if(lines.length>PT_MAX||lines.some(x=>x.length>PT_LEN)){toast(lines.length>PT_MAX?ui.ptsMax:ui.ptsLong);const el=fld('t');if(el)el.focus();return}
  const pt=lines.map(x=>clean(x,PT_LEN));
  /* 「どこから」は残す：同じ授業で同じ形から続けて書くことが多いため */
  for(const x of ['n','t'])drafts.delete('L:'+x);
  learnOpen=false;
  const w=fromWiki;fromWiki='';
  S.learn({p,s,k:'',n,r:'',d:today(),pt,cue:'',w});toast(ui.learned);renderLearn();
  ga('technique_saved',{source:w?'wiki':'manual',technique:w});
  afterSave();
  /* 書いたあとは「今日の復習」が見える位置へ戻す */
  const top=$('lrn').getBoundingClientRect().top;if(top<0)$('lrn').scrollIntoView({block:'start',behavior:still?'auto':'smooth'});
}
function toggleRev(key){
  if(me.revs.has(key))S.rev(key,null);else S.rev(key,{key,st:0,due:today(),n:0,last:'',at:Date.now()});
}
/* 思い出す練習。今日の分を混ぜて（同じポジションが続かないように）1枚ずつ出す */
let RV=null;
function openReview(){
  const q=dueItems().map(t=>t.key);
  for(let i=q.length-1;i>0;i--){const j=Math.floor(Math.random()*(i+1));[q[i],q[j]]=[q[j],q[i]]}
  RV={q,i:0,show:false,re:new Set(),cur:{}};
  $('rv').hidden=false;document.documentElement.style.overflow='hidden';
  renderRv();const b=$('rvShow')||document.querySelector('[data-rvclose]')||$('rvClose');if(b)b.focus();
}
function closeReview(){RV=null;$('rv').hidden=true;document.documentElement.style.overflow='';render()}
function renderRv(){
  const box=$('rv');if(!RV){box.innerHTML='';return}
  const prog=RV.i<RV.q.length?esc(ui.progress.replace('{i}',RV.i+1).replace('{n}',RV.q.length)):'';
  let body;
  if(RV.i>=RV.q.length){
    const nx=nextDue();
    body=`<div class="rvc"><p class="rvq"><b>${esc(ui.rvDone)}</b></p>${nx.best?`<p class="rvhint">${esc(ui.rvDoneNext.replace('{d}',md(nx.best)).replace('{n}',nx.n))}</p>`:''}<button type="button" class="btn rvbig" data-rvclose>${esc(ui.close)}</button></div>`;
  }else{
    const t=techs.find(x=>x.key===RV.q[RV.i]);
    if(!t){RV.i++;renderRv();return}
    const from=t.p==='stand'?tr(P.stand.n):resName(nodeKey(t.p,t.s));
    let back='';
    if(RV.show){
      const to=!t.r?'':t.r==='fin'?`<span class="to fin">${esc(ui.fin)}</span>`:`<span class="to">→ ${esc(resName(t.r))}</span>`;
      const pts=t.own&&t.pt&&t.pt.length?`<div><p class="cl">${esc(ui.pts)}</p><ol>${t.pt.map(x=>`<li>${esc(x)}</li>`).join('')}</ol></div>`:'';
      const cue=t.own&&t.cue?`<p class="cue"><b>${esc(ui.cue)}</b>${esc(t.cue)}</p>`:'';
      const cs=csOf(t).slice(0,5);
      const cl=cs.length?`<div class="rvl"><p class="cl">${esc(ui.counters)}</p>${cs.map(c=>`<div class="cn">${kChip(c.k)}<span class="cnm">${esc(tr(c.n))}</span><span class="to">→ ${esc(c.r==='fin'?ui.fin:resName(c.r))}</span></div>`).join('')}</div>`:'';
      const ns=notesOf(t.key).slice().sort((a,b)=>(b.at||0)-(a.at||0)).slice(0,2);
      const nl=ns.length?`<div class="rvl"><p class="cl">${esc(ui.yourNotes)}</p>${ns.map(n=>`<div class="ni"><div class="nd"><span>${esc(md(n.d))} · ${esc(n.t==='ok'?ui.noteOk:ui.noteStuck)}</span></div><p>${esc(n.x||'')}</p></div>`).join('')}</div>`:'';
      const r=RV.cur[t.key]||me.revs.get(t.key);
      const gb=['again','hard','good'].map(g=>{const nx=nextOf(r,g);return `<button type="button" data-grade="${g}"><span>${esc(ui[{again:'rvAgain',hard:'rvHard',good:'rvGood'}[g]])}</span><small>${esc(g==='again'?ui.rvAgainSub:dLabel(IV[nx.st]))}</small></button>`}).join('');
      back=`<div class="rva">${to}<div class="pts">${pts}${cue}</div>${cl}${nl}${vidLinks(t)}<div class="rvg">${gb}</div></div>`.replace('<div class="pts"></div>','');
    }
    body=`<div class="rvc"><p class="rvfrom">${esc(from)}</p><div class="rvq">${kChip(t.k)}<b>${esc(tr(t.n))}</b></div><p class="rvhint">${esc(ui.rvPrompt)}</p><p class="rvrc">${esc(t.own&&!t.r&&!csOf(t).length?ui.rvRecallPts:ui.rvRecall)}</p>${RV.show?back:`<button type="button" class="btn rvbig" id="rvShow">${esc(ui.rvShow)}</button>`}</div>`;
  }
  box.innerHTML=`<div class="rvw"><div class="rvh"><h2 id="rvTitle">${esc(ui.rvTitle)}</h2><span class="rvp">${prog}</span><button type="button" class="btn sm" id="rvClose">${esc(ui.close)}</button></div>${body}<p class="why">${esc(ui.rvWhy)}</p></div>`;
}
function grade(g){
  if(!RV||RV.i>=RV.q.length)return;
  const key=RV.q[RV.i],r=RV.cur[key]||me.revs.get(key),nx=nextOf(r,g);
  const data={key,st:nx.st,due:nx.due,n:(r&&Number.isInteger(r.n)?r.n:0)+1,last:today(),at:Date.now()};
  RV.cur[key]=data;S.rev(key,data);
  /* 出てこなかった技は、この回の最後にもう一度出す（すぐ覚え直す） */
  if(g==='again'&&!RV.re.has(key)){RV.re.add(key);RV.q.push(key)}
  RV.i++;RV.show=false;renderRv();
  recallCheck();
  if(RV.i>=RV.q.length)ga('review_done',Object.assign({count:RV.q.length},daysParam()));
  const b=$('rvShow')||document.querySelector('[data-rvclose]')||$('rvClose');if(b)b.focus();
}
function setHash(h){if(decodeURIComponent(location.hash.slice(1))!==h){skipHash=true;try{location.hash=h}catch(_){skipHash=false}}}
function setView(v){
  if(v===view)return;
  if(v==='pos'){go(pos,focus);return}
  view=v==='all'?'all':'home';armed='';setHash(view);render();
  if(view==='all')$('allv').scrollIntoView({block:'start',behavior:'auto'});else scrollTo({top:0,behavior:'auto'});
}
function scheduleRender(){
  if(pend)return;pend=true;
  requestAnimationFrame(()=>{pend=false;if(busyField()){deferred=true;renderStore();return}render()});
}
document.addEventListener('focusout',()=>{if(deferred)setTimeout(()=>{if(deferred&&!busyField()){deferred=false;render()}},350)});
/* 真ん中のポジションから技へ線を引く。広い画面は左右へ、狭い画面は左の線から枝を出す */
function draw(){
  const mm=$('mm'),svg=$('wires'),box=mm.getBoundingClientRect();
  if(!box.width)return;
  const c=$('ctr').getBoundingClientRect(),wide=matchMedia('(min-width: 900px)').matches,out=[];
  for(const col of [$('colL'),$('colR')]){
    const side=col.dataset.side,cls=side==='b'||side==='g'?'wb':'wt',left=col.id==='colL';
    for(const el of col.querySelectorAll('.tn')){
      const r=el.getBoundingClientRect();if(!r.height)continue;
      const y2=r.top-box.top+Math.min(29,r.height/2);
      let d;
      if(wide){
        const y1=c.top-box.top+c.height/2,x1=left?c.left-box.left:c.right-box.left,x2=left?r.right-box.left:r.left-box.left,mx=(x1+x2)/2;
        d=`M${x1.toFixed(1)} ${y1.toFixed(1)}C${mx.toFixed(1)} ${y1.toFixed(1)} ${mx.toFixed(1)} ${y2.toFixed(1)} ${x2.toFixed(1)} ${y2.toFixed(1)}`;
      }else{
        const sx=left?12:26,y1=c.bottom-box.top,x2=r.left-box.left;
        d=`M${sx} ${y1.toFixed(1)}V${(y2-12).toFixed(1)}Q${sx} ${y2.toFixed(1)} ${sx+12} ${y2.toFixed(1)}H${x2.toFixed(1)}`;
      }
      out.push(`<path class="${cls}" d="${d}"/>`);
    }
  }
  svg.setAttribute('width',box.width);svg.setAttribute('height',box.height);
  svg.setAttribute('viewBox',`0 0 ${box.width} ${box.height}`);
  svg.innerHTML=out.join('');
}
function keep(){}
function go(p,s,fromBack){
  if(!P[p]||!posOk(p))return;
  const wasAll=view!=='pos';
  /* 全体図から来たときは「前のポジション」に積まない（全体図では別のポジションを見ていないため） */
  if(!fromBack&&!wasAll&&p!==pos){hist.push({p:pos,s:focus});if(hist.length>60)hist.shift()}
  view='pos';pos=p;focus=s||'';open=new Set();armed='';
  setHash(p);
  render();
  const top=$('mm').getBoundingClientRect().top;
  if(top<0||top>innerHeight*0.7)(wasAll?document.querySelector('.posnav'):$('top')).scrollIntoView({block:'start',behavior:still||wasAll?'auto':'smooth'});
}
let toastTimer=0;
function toast(msg){const t=$('toast');t.textContent=msg;t.hidden=false;clearTimeout(toastTimer);toastTimer=setTimeout(()=>{t.hidden=true},4000)}
addEventListener('hashchange',()=>{
  if(skipHash){skipHash=false;return}
  const h=decodeURIComponent(location.hash.slice(1));
  if(P[h]){if(view!=='pos'||h!==pos)go(h,'')}
  else{const v=h==='all'?'all':'home';if(view!==v){view=v;render()}}
});

/* 保存。記録はこのブラウザの localStorage にだけ置く（アカウントもサーバーもない）。
   1つの JSON にまとめて書くので、書くたびに全体を保存し直す */
function saveLocal(){try{localStorage.setItem(LS,JSON.stringify({marks:[...me.marks].map(([key,m])=>({key,m})),notes:me.notes,mine:me.mine,mycs:me.mycs,revs:[...me.revs.values()]}))}catch(_){toast(ui.saveFail)}}
function readStore(d){
  return {
    marks:new Map((Array.isArray(d.marks)?d.marks:[]).filter(x=>x&&typeof x.key==='string'&&MK[x.m]).map(x=>[x.key,x.m])),
    notes:(Array.isArray(d.notes)?d.notes:[]).filter(x=>x&&typeof x.key==='string'),
    mine:(Array.isArray(d.mine)?d.mine:[]).filter(x=>x&&x.id),
    mycs:(Array.isArray(d.mycs)?d.mycs:[]).filter(x=>x&&x.id),
    revs:new Map((Array.isArray(d.revs)?d.revs:[]).filter(x=>x&&typeof x.key==='string'&&typeof x.due==='string').map(x=>[x.key,x]))
  };
}
function loadLocal(){
  try{Object.assign(me,readStore(JSON.parse(localStorage.getItem(LS)||'{}')))}catch(_){}
}
function toLocal(){store='local';loadLocal();rebuildTechs();render()}
const S={
  mark:(key,m)=>{if(m)me.marks.set(key,m);else me.marks.delete(key);saveLocal();render()},
  note:(key,t,x)=>{me.notes.push({id:rid(),key,t,x,d:today(),at:Date.now()});saveLocal();render()},
  delNote:id=>{me.notes=me.notes.filter(n=>n.id!==id);saveLocal();render()},
  /* 自分の技を足すと、同じ id で復習の予定も作る（初回の復習は今日） */
  learn:o=>{
    const id=rid(),key='u:'+id;
    me.mine.push({id,...o,at:Date.now()});me.revs.set(key,{key,st:0,due:today(),n:0,last:'',at:Date.now()});
    saveLocal();rebuildTechs();render();
  },
  rev:(key,data)=>{if(data)me.revs.set(key,data);else me.revs.delete(key);saveLocal();render()},
  delMine:id=>{
    const key='u:'+id;
    me.mine=me.mine.filter(m=>m.id!==id);me.marks.delete(key);me.notes=me.notes.filter(n=>n.key!==key);me.mycs=me.mycs.filter(c=>c.key!==key);me.revs.delete(key);
    saveLocal();rebuildTechs();render();
  },
  addC:o=>{me.mycs.push({id:rid(),...o,at:Date.now()});saveLocal();render()},
  delC:id=>{me.mycs=me.mycs.filter(c=>c.id!==id);saveLocal();render()}
};
/* 書き出した記録を読み込む。今の記録は消さずに足す（同じ技の印と復習は、読み込んだ方を使う）。
   Why: 記録はこのブラウザにしか残らないので、端末やブラウザを替えるときの逃げ道にする */
function importText(text){
  let d;try{d=JSON.parse(text)}catch(_){toast(ui.importBad);return false}
  if(!d||typeof d!=='object'){toast(ui.importBad);return false}
  /* 書き出しの形（reviews・counters）と保存の形（revs・mycs）のどちらも受け付ける */
  const x=readStore({marks:d.marks,notes:d.notes,mine:d.mine,mycs:d.mycs||d.counters,revs:d.revs||d.reviews});
  const ids=new Set(me.mine.map(m=>m.id)),nk=new Set(me.notes.map(n=>n.key+'|'+n.d+'|'+n.x)),ck=new Set(me.mycs.map(c=>c.key+'|'+c.n+'|'+c.r));
  let n=0;
  for(const m of x.mine){if(ids.has(m.id)||!P[m.p]||typeof m.n!=='string')continue;me.mine.push({...m,at:m.at||Date.now()});n++}
  for(const [k,v] of x.marks){if(me.marks.get(k)===v)continue;me.marks.set(k,v);n++}
  for(const r of x.revs.values()){const o=me.revs.get(r.key);if(o&&o.due===r.due&&o.st===r.st)continue;me.revs.set(r.key,{key:r.key,st:Number.isInteger(r.st)?r.st:0,due:r.due,n:Number.isInteger(r.n)?r.n:0,last:typeof r.last==='string'?r.last:'',at:Date.now()});n++}
  for(const o of x.notes){const k=o.key+'|'+o.d+'|'+o.x;if(nk.has(k)||typeof o.x!=='string')continue;me.notes.push({id:o.id||rid(),key:o.key,t:o.t==='ok'?'ok':'stuck',x:clean(o.x,500),d:typeof o.d==='string'?o.d:today(),at:Date.now()});n++}
  for(const c of x.mycs){const k=c.key+'|'+c.n+'|'+c.r;if(ck.has(k)||!K[c.k]||!resOk(c.r))continue;me.mycs.push({id:c.id||rid(),key:c.key,k:c.k,n:clean(c.n,60),r:c.r,at:Date.now()});n++}
  if(!n){toast(ui.importNone);return false}
  saveLocal();rebuildTechs();render();toast(ui.importDone.replace('{n}',n));
  return true;
}
/* 書いたあと：消されにくい保存を頼む（ブラウザが認めた場合だけ効く） */
function afterSave(){
  if(!flag('bjjmap.first')){setFlag('bjjmap.first',today());ga('first_save',{first:today()})}
  /* 書いたあとにホーム画面へ追加すると、そちらは空で始まる。「書き始める前に」の案内は役目を終えたので隠す */
  $('a2hs').hidden=true;
  try{if(navigator.storage&&navigator.storage.persist)navigator.storage.persist().catch(()=>{})}catch(_){}
}
/* iPhone・iPad の Safari で、まだ何も書いていない人に一度だけ「ホーム画面に追加」を案内する。
   Why: Safari は 7 日開かないサイトの記録を消すことがあるが、ホーム画面から開くページは消されない。
   ホーム画面のページと Safari の記録は別々に残るので、書く前に案内する */
function a2hsHint(){
  const ios=/iP(hone|ad|od)/.test(navigator.userAgent)||(navigator.platform==='MacIntel'&&navigator.maxTouchPoints>1);
  const standalone=matchMedia('(display-mode: standalone)').matches||navigator.standalone===true;
  if(!ios||standalone||flag('bjjmap.a2hs')||me.mine.length||me.revs.size)return;
  setFlag('bjjmap.a2hs','1');$('a2hs').hidden=false;
}
/* Wiki の技のページの「復習に入れる」から来たとき（?add=slug）：名前と出だしを入れた書く欄を開く */
function fromAdd(){
  const u=new URL(location.href),slug=u.searchParams.get('add')||'',ref=u.searchParams.get('ref')||'';
  ga('map_open',{ref:ref.slice(0,60)});
  if(!slug)return;
  u.searchParams.delete('add');u.searchParams.delete('ref');
  try{history.replaceState(null,'',u.pathname+u.search+u.hash)}catch(_){}
  const pg=WIKI.pages[slug];if(!pg)return;
  if(me.mine.some(m=>m.w===slug)){toast(ui.already);return}
  view='home';learnOpen=true;fromWiki=slug;
  drafts.set('L:n',pg.n);
  if(pg.f)drafts.set('L:f',pg.f);
  render();
  const el=document.querySelector('#lrn [data-dk="L:t"]');
  if(el){el.scrollIntoView({block:'center',behavior:'auto'});el.focus({preventScroll:true})}
}
/* 初めて書いた日（bjjmap.first）から今日までの日数。まだ書いていなければ null */
function sinceFirst(){
  const f=flag('bjjmap.first');if(!f||!/^\d{4}-\d{2}-\d{2}$/.test(f))return null;
  const [y,m,d]=f.split('-').map(Number);
  return Math.round((new Date(today()+'T00:00:00')-new Date(y,m-1,d))/86400000);
}
const daysParam=()=>{const n=sinceFirst();return n===null?{}:{days:n,first:flag('bjjmap.first')}};
/* 初めて書いた日から 7〜13 日目に開いたら、一度だけ「1週間後に戻ってきた」を送る */
function returnCheck(){
  const days=sinceFirst();if(days===null||flag('bjjmap.w1'))return;
  if(days>=7&&days<=13){setFlag('bjjmap.w1','1');ga('return_week1',daysParam())}
}
/* 思い出す練習で答えをつけたとき、ブラウザごとに一度だけ送る。
   Why: 主に見る数字を「開いた」でなく「思い出す練習をした」にするため（Fable 12/21）。
   書いた当日は初回の復習が当日に来るので数えない（入れるとほぼ全員が「できた」になる） */
function recallCheck(){
  const days=sinceFirst();if(days===null)return;
  if(days>=1&&days<=3&&!flag('bjjmap.r13')){setFlag('bjjmap.r13','1');ga('recall_d1_3',daysParam())}
  if(days>=7&&days<=13&&!flag('bjjmap.rw1')){setFlag('bjjmap.rw1','1');ga('recall_week1',daysParam())}
}

const found=$('found'),q=$('q');
q.addEventListener('input',()=>{
  const s=q.value.trim().toLowerCase();
  if(!s){found.hidden=true;found.textContent='';return}
  const res=[];
  for(const id in P)if(posOk(id)&&P[id].n.toLowerCase().includes(s))res.push({go:id,open:'',t:tr(P[id].n),sub:ui.positions});
  for(const t of techs){
    if(!tOk(t))continue;
    if(t.n.toLowerCase().includes(s))res.push({go:nodeKey(t.p,t.s),open:t.i,t:tr(t.n),sub:fromName(t.p,t.s)});
    for(const c of csOf(t))if(c.n.toLowerCase().includes(s))res.push({go:nodeKey(t.p,t.p==='stand'?'':other(t.p,t.s)),open:t.i,t:tr(c.n),sub:`${ui.counters}: ${tr(t.n)}`});
  }
  const list=res.slice(0,10);
  found.innerHTML=list.length?list.map(r=>`<button type="button" class="fr" data-go="${esc(r.go)}" data-open="${esc(r.open)}">${esc(r.t)}<small>${esc(r.sub)}</small></button>`).join(''):`<p class="none">${esc(ui.none)}</p>`;
  found.hidden=false;
});
q.addEventListener('keydown',e=>{if(e.key==='Escape')found.hidden=true});
$('gi').addEventListener('change',e=>{
  gi=e.target.value;
  if(view==='pos'){if(!posOk(pos))go('cg','');else render();return}
  if(!posOk(pos)){pos='cg';focus=''}
  if(sel&&!validSel(sel))sel='';
  render();
});
document.addEventListener('input',e=>{const k=e.target.dataset&&e.target.dataset.dk;if(k)drafts.set(k,e.target.value)});
document.addEventListener('change',e=>{const k=e.target.dataset&&e.target.dataset.dk;if(k)drafts.set(k,e.target.value)});
document.addEventListener('keydown',e=>{if(e.key!=='Escape')return;if(RV){closeReview();return}if(!$('ov').hidden)close3d();else if(view==='all'&&sel)select('')});
const findT=i=>techs.find(t=>t.i===i);
document.addEventListener('click',e=>{
  const T=e.target;
  if(!T.closest('#sbox'))found.hidden=true;
  const wasArmed=armed;
  if(!T.closest('[data-delnote],[data-delmine],[data-delc]'))armed='';
  if(T.closest('#learnBtn,#learnBtn2')){learnOpen=!learnOpen;if(!learnOpen)fromWiki='';renderLearn();if(learnOpen){const el=document.querySelector('#lrn [data-dk="L:n"]');if(el)el.focus()}return}
  if(T.closest('#learnSave')){saveLearn();return}
  if(T.closest('#rvStart')){openReview();return}
  if(T.closest('#rvShow')){if(RV){RV.show=true;renderRv();const g=document.querySelector('#rv .rvg');if(g)g.scrollIntoView({block:'nearest'})}return}
  const gb=T.closest('[data-grade]');if(gb){grade(gb.dataset.grade);return}
  if(T.closest('#rvClose,[data-rvclose]')){closeReview();return}
  const rt=T.closest('[data-rvt]');if(rt){toggleRev(rt.dataset.rvt);return}
  const tb=T.closest('.tb');
  if(tb){
    const i=tb.dataset.t;
    if(open.has(i))open.delete(i);else open.add(i);
    const on=open.has(i);
    $('t'+i).classList.toggle('open',on);tb.setAttribute('aria-expanded',String(on));$('cs'+i).hidden=!on;
    if(wasArmed)render();else{keep();requestAnimationFrame(draw)}
    return;
  }
  const mb=T.closest('[data-mark]');
  if(mb){const key=mb.dataset.key,m=mb.dataset.mark;S.mark(key,me.marks.get(key)===m?'':m);return}
  const nb=T.closest('[data-note]');
  if(nb){
    const t=findT(nb.dataset.t);if(!t)return;
    const dk='n:'+t.i,el=$('nt-'+t.i),x=clean(el?el.value:drafts.get(dk),500);
    if(!x){toast(ui.needText);if(el)el.focus();return}
    drafts.delete(dk);if(el)el.value='';
    S.note(t.key,nb.dataset.note==='ok'?'ok':'stuck',x);return;
  }
  for(const [attr,fn] of [['data-delnote',id=>S.delNote(id.slice(2))],['data-delmine',id=>S.delMine(id.slice(2))],['data-delc',id=>S.delC(id.slice(2))]]){
    const b=T.closest(`[${attr}]`);
    if(b){const id=b.getAttribute(attr);if(armed===id){armed='';fn(id)}else{armed=id;render()}return}
  }
  const fb=T.closest('[data-form]');
  if(fb){const fk=fb.dataset.form;if(forms.has(fk))forms.delete(fk);else forms.add(fk);render();
    if(forms.has(fk)){const inp=document.querySelector(`[data-dk="${CSS.escape(fk+':n')}"]`);if(inp)inp.focus()}return}
  const at=T.closest('[data-addt]');
  if(at){
    const side=at.dataset.addt,fk='m:'+pos+'.'+side,box=at.closest('.form');
    const n=clean(box.querySelector('input').value,60),[ks,rs]=box.querySelectorAll('select');
    if(!n){toast(ui.needText);box.querySelector('input').focus();return}
    if(!K[ks.value]||!resOk(rs.value))return;
    const {pt,cue}=readPt(box,fk);
    for(const s of [':n',':k',':r',':p1',':p2',':p3',':c'])drafts.delete(fk+s);
    forms.delete(fk);
    S.learn({p:pos,s:side,k:ks.value,n,r:rs.value,d:today(),pt,cue});toast(ui.learned);return;
  }
  const ac=T.closest('[data-addc]');
  if(ac){
    const t=findT(ac.dataset.addc);if(!t)return;
    const fk='c:'+t.i,box=ac.closest('.form');
    const n=clean(box.querySelector('input').value,60),[ks,rs]=box.querySelectorAll('select');
    if(!n){toast(ui.needText);box.querySelector('input').focus();return}
    if(!K[ks.value]||!resOk(rs.value))return;
    for(const s of [':n',':k',':r'])drafts.delete(fk+s);
    forms.delete(fk);
    S.addC({key:t.key,k:ks.value,n,r:rs.value});return;
  }
  const vb=T.closest('[data-v]');
  if(vb){setView(vb.dataset.v);return}
  const bb=T.closest('[data-blk]');
  if(bb){select(sel===bb.dataset.blk?'':bb.dataset.blk);return}
  const eb=T.closest('[data-edge]');
  if(eb){select(sel===eb.dataset.edge&&eb.classList.contains('pill')?'':eb.dataset.edge);return}
  const tk=T.closest('[data-tech]');
  if(tk){openTech(tk.dataset.tech);return}
  if(T.closest('[data-unsel]')){select('');return}
  const ob=T.closest('[data-openp]');
  if(ob){const [p,s]=ob.dataset.openp.split('.');go(p,s||'');return}
  if(T.closest('#toAll')){setView('all');return}
  if(T.closest('#toMap')){setView('all');return}
  if(view==='all'&&sel&&T.closest('#rm')){select('');return}
  const g=T.closest('[data-go]');
  if(g){
    const [p,s]=g.dataset.go.split('.'),op=g.dataset.open||'';
    if(g.classList.contains('fr')){found.hidden=true;q.blur()}
    go(p,s||'');
    if(op){open.add(op);renderMap();keep();const el=$('t'+op);if(el)el.scrollIntoView({block:'center',behavior:still?'auto':'smooth'})}
    return;
  }
  const ch=T.closest('.chip');
  if(ch&&!ch.disabled){go(ch.dataset.p,'');return}
  if(T.closest('#back')){const x=hist.pop();if(x)go(x.p,x.s,true);return}
  if(T.closest('#onlyMine')){onlyMine=!onlyMine;$('onlyMine').setAttribute('aria-pressed',String(onlyMine));render();return}
  if(T.closest('#open3d')){open3d();return}
  if(T.closest('#close3d')){close3d();return}
  if(T.closest('#xpBtn')){
    const box=$('xp'),on=box.hidden;box.hidden=!on;$('xpBtn').setAttribute('aria-expanded',String(on));
    if(on)$('xpText').value=JSON.stringify({exported:today(),marks:[...me.marks].map(([key,m])=>({key,m})),notes:me.notes.map(({key,t,x,d})=>({key,t,x,d})),mine:me.mine.map(({id,p,s,k,n,r,d,pt,cue,w})=>({id,p,s,k,n,r,d,pt,cue,w})),reviews:[...me.revs.values()].map(({key,st,due,n,last})=>({key,st,due,n,last})),counters:me.mycs.map(({key,k,n,r})=>({key,k,n,r}))},null,1);
    return;
  }
  if(T.closest('#imBtn')){const box=$('im'),on=box.hidden;box.hidden=!on;$('imBtn').setAttribute('aria-expanded',String(on));if(on)$('imText').focus();return}
  if(T.closest('#imGo')){if(importText($('imText').value)){$('imText').value='';$('im').hidden=true;$('imBtn').setAttribute('aria-expanded','false')}return}
  if(T.closest('#a2hsX')){$('a2hs').hidden=true;return}
  if(T.closest('#xpCopy')){
    const v=$('xpText').value;
    try{navigator.clipboard.writeText(v).then(()=>toast(ui.copied),()=>{$('xpText').select();toast(ui.copyFail)})}catch(_){$('xpText').select();toast(ui.copyFail)}
    return;
  }
  if(wasArmed)render();
});
/* 全体の 3D 表示。ボタンを押したときだけ three.js を読み込む */
let G3=null;
const yOf=(p,s)=>p==='stand'?0:p==='ag'?(s==='t'?18:-18):(s==='t'?55:-55);
const SIDEC={t:'#f4efe6',b:'#6ea0ff'};
function short3(n){const o=P[n.p],sh=tr(o.sh);if(n.p==='stand')return sh;const ss=tr(o.ss[n.s]);return lang==='ja'?`${sh}・${ss}`:`${sh} (${ss})`}
const loadScript=src=>new Promise((ok,ng)=>{const s=document.createElement('script');s.src=src;s.onload=ok;s.onerror=()=>ng(new Error('load'));document.head.appendChild(s)});
async function open3d(){
  $('ov').hidden=false;document.documentElement.style.overflow='hidden';
  $('close3d').focus();
  const msg=$('msg3');
  try{
    if(!window.THREE){msg.textContent=ui.loading3d;msg.hidden=false;await loadScript('https://cdn.jsdelivr.net/npm/three@0.128.0/build/three.min.js')}
    if(!THREE.OrbitControls)await loadScript('https://cdn.jsdelivr.net/npm/three@0.128.0/examples/js/controls/OrbitControls.js');
    msg.hidden=true;
    if(!G3)G3=init3();
    G3.resize();build3();G3.fit();
    if(!G3.run){G3.run=true;requestAnimationFrame(tick3)}
  }catch(err){msg.textContent=ui.fail3d;msg.hidden=false}
}
function close3d(){
  $('ov').hidden=true;document.documentElement.style.overflow='';
  if(G3)G3.run=false;
  $('open3d').focus();
}
function init3(){
  const cv=$('c3'),st=$('st3');
  const R=new THREE.WebGLRenderer({canvas:cv,antialias:true,alpha:true});
  R.setPixelRatio(Math.min(devicePixelRatio||1,2));
  const S3=new THREE.Scene(),cam=new THREE.PerspectiveCamera(48,1,1,4000),ctl=new THREE.OrbitControls(cam,cv);
  ctl.enableDamping=true;ctl.dampingFactor=0.08;ctl.rotateSpeed=0.7;ctl.minDistance=60;ctl.maxDistance=1600;
  ctl.autoRotate=!still;ctl.autoRotateSpeed=0.5;
  /* 触ったら回転を止める。動く点はタップしにくいため */
  ctl.addEventListener('start',()=>{ctl.autoRotate=false});
  S3.add(new THREE.AmbientLight(0xffffff,0.8));
  const sun=new THREE.DirectionalLight(0xffffff,0.55);sun.position.set(90,160,110);S3.add(sun);
  const g={R,S:S3,cam,ctl,V:new THREE.Vector3(),UP:new THREE.Vector3(0,1,0),SPH:new THREE.SphereGeometry(1,24,16),CONE:new THREE.ConeGeometry(1.9,5.2,12),W:1,H:1,run:false,dirty:true,objs:[],nodes:[],edges:[]};
  g.resize=()=>{const w=st.clientWidth,h=st.clientHeight;if(!w||!h)return;g.W=w;g.H=h;R.setSize(w,h,false);cam.aspect=w/h;cam.updateProjectionMatrix();g.dirty=true};
  new ResizeObserver(g.resize).observe(st);
  g.fit=()=>{
    let rxz=0,ry=0;for(const n of g.nodes){rxz=Math.max(rxz,Math.hypot(n.x,n.z));ry=Math.max(ry,Math.abs(n.y))}
    const t=Math.tan(cam.fov*Math.PI/360),d=Math.max(160,(rxz+16)/(t*cam.aspect),(ry*0.93+rxz*0.36+16)/t);
    ctl.target.set(0,0,0);cam.position.set(0,d*0.36,d*0.93);g.dirty=true;
  };
  let down=null,pts=0,multi=false;
  cv.addEventListener('pointerdown',e=>{pts++;if(pts>1)multi=true;down={x:e.clientX,y:e.clientY}});
  cv.addEventListener('pointercancel',()=>{pts=Math.max(0,pts-1);down=null;if(!pts)multi=false});
  cv.addEventListener('pointerup',e=>{
    pts=Math.max(0,pts-1);
    if(multi){if(!pts)multi=false;down=null;return}
    if(!down)return;
    const m=Math.hypot(e.clientX-down.x,e.clientY-down.y);down=null;
    if(m>8)return;
    const n=pick3(e.clientX,e.clientY);
    if(n){close3d();go(n.p,n.s)}
  });
  return g;
}
/* 点の近くか名前の上を押したら、その点を選ぶ。重なったときは手前を優先 */
function pick3(cx,cy){
  const r=$('st3').getBoundingClientRect(),x=cx-r.left,y=cy-r.top;
  let best=null,sc=Infinity;
  for(const n of G3.nodes){
    if(!n.vis)continue;
    const b=n.el.getBoundingClientRect();
    const near=Math.hypot(x-n.sx,y-n.sy)<=24,inL=b.width>0&&cx>=b.left-4&&cx<=b.right+4&&cy>=b.top-4&&cy<=b.bottom+4;
    if((near||inL)&&n.sz<sc){sc=n.sz;best=n}
  }
  return best;
}
function layout(ns,es){
  for(let it=0;it<480;it++){
    const heat=1-it/480;
    for(const p of ns){p.vx=0;p.vy=0;p.vz=0}
    for(let i=0;i<ns.length;i++)for(let j=i+1;j<ns.length;j++){
      const p=ns[i],q2=ns[j];let dx=p.x-q2.x,dy=p.y-q2.y,dz=p.z-q2.z;
      const d2=dx*dx+dy*dy+dz*dz+0.01,d=Math.sqrt(d2),f=2600/d2;
      dx/=d;dy/=d;dz/=d;p.vx+=dx*f;p.vy+=dy*f;p.vz+=dz*f;q2.vx-=dx*f;q2.vy-=dy*f;q2.vz-=dz*f;
    }
    for(const e of es){
      const p=e.a,q2=e.b;let dx=q2.x-p.x,dy=q2.y-p.y,dz=q2.z-p.z;
      const d=Math.sqrt(dx*dx+dy*dy+dz*dz)+0.01,f=(d-55)*0.03;
      dx/=d;dy/=d;dz/=d;p.vx+=dx*f;p.vy+=dy*f;p.vz+=dz*f;q2.vx-=dx*f;q2.vy-=dy*f;q2.vz-=dz*f;
    }
    for(const p of ns){
      p.vy+=(yOf(p.p,p.s)-p.y)*0.3;p.vx-=p.x*0.012;p.vz-=p.z*0.012;
      const m=Math.hypot(p.vx,p.vy,p.vz);
      if(m>0){const s=Math.min(6,m)*heat*1.6/m;p.x+=p.vx*s;p.y+=p.vy*s;p.z+=p.vz*s}
    }
  }
}
function build3(){
  const g=G3,S3=g.S;
  for(const o of g.objs){S3.remove(o);if(o.geometry!==g.SPH&&o.geometry!==g.CONE)o.geometry.dispose();o.material.dispose()}
  g.objs=[];$('lb3').textContent='';
  const ns=[];
  for(const [,,ids] of D.GROUPS)for(const p of ids){
    if(!posOk(p))continue;
    if(p==='stand')ns.push({id:'stand',p,s:''});else for(const s of [P[p].L,P[p].R])ns.push({id:`${p}.${s}`,p,s});
  }
  const byId=Object.fromEntries(ns.map(n=>[n.id,n]));
  ns.forEach((n,i)=>{n.x=Math.cos(i*2.4)*80;n.z=Math.sin(i*2.4)*80;n.y=yOf(n.p,n.s)});
  /* 同じ向きの線は1本にまとめる（同じ2点を結ぶ技が多いため） */
  const em=new Map();
  const add=(a,b,k)=>{if(!byId[a]||!byId[b]||a===b)return;const key=a+'>'+b;if(!em.has(key))em.set(key,{a:byId[a],b:byId[b],k})};
  for(const t of techs){
    if(!tOk(t))continue;
    if(t.r&&t.r!=='fin'&&K[t.k]){const [rp,rs]=t.r.split('.');add(nodeKey(t.p,t.s),nodeKey(rp,rs||''),t.k)}
    for(const c of csOf(t)){if(c.r==='fin')continue;const [cp,cs2]=c.r.split('.');add(nodeKey(t.p,t.p==='stand'?'':other(t.p,t.s)),nodeKey(cp,cs2||''),c.k)}
  }
  const es=[...em.values()];
  layout(ns,es);
  for(const n of ns){
    const m=new THREE.Mesh(g.SPH,new THREE.MeshStandardMaterial({color:n.p==='stand'?'#c9d1dc':SIDEC[n.s],roughness:0.45,metalness:0.05}));
    m.position.set(n.x,n.y,n.z);S3.add(m);g.objs.push(m);n.mesh=m;
    const el=document.createElement('span');el.className='l3';el.textContent=short3(n);$('lb3').appendChild(el);n.el=el;
  }
  const pair={};
  for(const e of es){
    const key=[e.a.id,e.b.id].sort().join('|'),idx=pair[key]=(pair[key]||0)+1;
    const A=new THREE.Vector3(e.a.x,e.a.y,e.a.z),B=new THREE.Vector3(e.b.x,e.b.y,e.b.z);
    const dir=e.a.id<e.b.id?new THREE.Vector3().subVectors(B,A):new THREE.Vector3().subVectors(A,B);
    const side=new THREE.Vector3().crossVectors(dir,g.UP);if(side.lengthSq()<0.01)side.set(1,0,0);
    side.normalize().multiplyScalar(A.distanceTo(B)*0.12*(idx%2?1:-1));
    const cur=new THREE.QuadraticBezierCurve3(A,A.clone().add(B).multiplyScalar(0.5).add(side),B);
    const colr=K[e.k].c[1];
    const tube=new THREE.Mesh(new THREE.TubeGeometry(cur,20,0.7,6,false),new THREE.MeshBasicMaterial({color:colr,transparent:true,opacity:0.5,depthWrite:false}));
    S3.add(tube);g.objs.push(tube);
    const L=Math.max(cur.getLength(),1),u=Math.max(0.5,1-8.5/L);
    const cone=new THREE.Mesh(g.CONE,new THREE.MeshBasicMaterial({color:colr,transparent:true,opacity:0.6,depthWrite:false}));
    cone.position.copy(cur.getPoint(u));cone.quaternion.setFromUnitVectors(g.UP,cur.getTangent(u).normalize());
    S3.add(cone);g.objs.push(cone);
    e.tube=tube;e.cone=cone;
  }
  g.nodes=ns;g.edges=es;
  for(const n of ns){const c=n.p===pos;n.el.className='l3'+(c?' cur':'');n.mesh.scale.setScalar(c?7:5)}
  for(const e of es){const on=e.a.p===pos;e.tube.material.opacity=on?0.95:0.28;e.cone.material.opacity=on?1:0.3}
  g.dirty=true;
}
function place3(){
  const g=G3;
  for(const n of g.nodes){
    g.V.set(n.x,n.y,n.z).project(g.cam);
    if(g.V.z>1||g.V.z<-1){n.vis=false;n.el.style.display='none';continue}
    n.vis=true;n.sx=(g.V.x+1)*g.W/2;n.sy=(1-g.V.y)*g.H/2;n.sz=g.cam.position.distanceTo(n.mesh.position);
    n.el.style.display='';
    n.el.style.transform=`translate(${n.sx.toFixed(1)}px,${n.sy.toFixed(1)}px) translate(-50%,calc(-100% - 10px))`;
    n.el.style.zIndex=String((n.p===pos?5000:1000)-Math.round(n.sz));
  }
}
function tick3(){
  const g=G3;if(!g||!g.run)return;
  requestAnimationFrame(tick3);
  const moved=g.ctl.update();
  if(moved||g.dirty){g.R.render(g.S,g.cam);place3();g.dirty=false}
}

function start(){
  /* 言語はページの言語。足りない言葉は英語で埋める */
  const l=(document.documentElement.lang||'en').slice(0,2);
  lang=LANGS.includes(l)?l:'en';ui=Object.assign({},UI.en,XUI.en,UI[lang],XUI[lang]);
  $('gi').value=gi;
  const h=decodeURIComponent(location.hash.slice(1));
  if(P[h])pos=h;
  if(!posOk(pos))pos='cg';
  /* はじめはホーム（今日の復習と書く欄だけ）。#all なら全体図、ポジションの名前つきの URL ならそのポジションから */
  view=P[h]?'pos':h==='all'?'all':'home';
  /* 初めて開いた人には、返し技が開いた状態を1つ見せる（この地図の売り） */
  if(pos==='cg'){const t=BASE.find(x=>x.p==='cg'&&x.s==='b'&&x.n.startsWith('三角絞め'));if(t)open.add(t.i)}
  renderTop();toLocal();
  const ro=new ResizeObserver(()=>{draw();drawAll()});ro.observe($('mm'));ro.observe($('rm'));
  if(document.fonts&&document.fonts.ready)document.fonts.ready.then(()=>{draw();drawAll()});
  a2hsHint();fromAdd();returnCheck();
}
start();
})();
