"use strict";
const $=s=>document.querySelector(s);
const esc=s=>String(s==null?"":s).replace(/[&<>"]/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));
const fmt=n=>(Math.round(n*100)/100).toLocaleString("en-US",{minimumFractionDigits:0,maximumFractionDigits:2});
const LV={beginner:"مبتدئ",intermediate:"متوسط",advanced:"متقدم"};
const PASS=70,NQ=10;
const CO_ICON={trade:"ت",contracting:"م",medical:"ط",hotel:"ف",bank:"ب",education:"ع",manufacturing:"ص",period_end:"ن"};

/* ===== التخزين ===== */
const K2="atp-v2",K1="acct-train-v1";
let P={user:null,theme:"dark",plan:"free",prog:{},lessons:{},tests:{},nfq:{},ov:{brand:"",price:{},hide:{}}};
function loadP(){
  try{const x=JSON.parse(localStorage.getItem(K2)||"null");if(x)Object.assign(P,x);else{const o=JSON.parse(localStorage.getItem(K1)||"null");if(o)P.prog=o}}catch(e){}
  P.ov=Object.assign({brand:"",price:{},hide:{}},P.ov||{});
}
function saveP(){try{localStorage.setItem(K2,JSON.stringify(P))}catch(e){}if(typeof syQueue==="function")syQueue()}
const brand=()=>P.ov.brand||CONTENT.brand;
function applyTheme(){const r=document.documentElement;if(P.theme==="auto")r.removeAttribute("data-theme");else r.setAttribute("data-theme",P.theme)}

/* ===== حالة التدريب ===== */
let S={co:"trade",mode:"learn",tab:"cases",sel:null,lvl:"all",rows:[{},{}],res:null,view:"doc",dform:{},fsrc:"mine",test:null,nfco:"trade",nq:null};
const C=()=>DATA[S.co];
const accName=a=>C().chart[a]||a;
function st(co){co=co||S.co;return P.prog[co]=P.prog[co]||{done:{},fail:{},posted:[]}}
const uniqCodes=()=>{const s=new Set();Object.values(DATA).forEach(v=>v.cases.forEach(c=>s.add(c.code)));return s.size};
/* حالات المالك المخصصة تُحفظ في DATA[co].custom منفصلة عن الحالات الثابتة: لا تدخل الاختبارات ولا الشهادات ولا أرقام الواجهة التسويقية */
/* حالات المالك المخصصة التي أُدرجت في الاختبار والشهادة (خيار «تدخل الاختبار» لكل حالة) */
const examCases=co=>{const v=DATA[co];return v.cases.concat((v.custom||[]).filter(c=>c.in_exam))};
const caseList=co=>{const v=DATA[co||S.co];return v.cases.concat(v.custom||[])};
const doneN=k=>Object.keys(st(k).done).filter(c=>!/^U-/.test(c)).length;
async function loadCustomCases(){
  try{
    const r=await fetch((API.cfg().base||"")+"/api/custom-cases");if(!r.ok)return false;
    const j=await r.json();Object.values(DATA).forEach(v=>{v.custom=[]});
    (j.cases||[]).forEach(c=>{if(DATA[c.activity])DATA[c.activity].custom.push(c)});
    /* تعديلات المالك المنشورة على الحالات الثابتة: تحل محل الأصل (يُحفظ في _orig للرجوع إليه وللوحة المالك) */
    Object.values(DATA).forEach(v=>v.cases.forEach(x=>{if(x._orig){Object.assign(x,x._orig);delete x._orig}}));
    try{const r3=await fetch((API.cfg().base||"")+"/api/case-overrides");if(r3.ok)((await r3.json()).overrides||[]).forEach(o=>{const v=DATA[o.activity],x=v&&v.cases.find(y=>y.code===o.code);
      if(x){x._orig={level:x.level,situation:x.situation,screen:x.screen,explanation:x.explanation,entries:x.entries};Object.assign(x,{level:o.level,situation:o.situation,screen:o.screen,explanation:o.explanation,entries:o.entries})}})}catch(e){}
    try{const r2=await fetch((API.cfg().base||"")+"/api/custom-days");ERP.cdays=r2.ok?((await r2.json()).days||[]):[]}catch(e){ERP.cdays=[]}
    return true;
  }catch(e){return false}
}
const totalCases=()=>Object.values(DATA).reduce((a,v)=>a+v.cases.length,0);

/* ===== محرك المقارنة (نسخة من engine.py) ===== */
const EPS=0.005;
function net(lines){const m={};for(const l of lines){m[l.a]=(m[l.a]||0)+(l.d||0)-(l.c||0)}for(const k in m){if(Math.abs(m[k])<EPS)delete m[k]}return m}
const flat=es=>es.flat();
function same(a,b){const ks=new Set([...Object.keys(a),...Object.keys(b)]);for(const k of ks){if(Math.abs((a[k]||0)-(b[k]||0))>EPS)return false}return true}
function check(cs,lines){
  lines=lines.filter(l=>l.a&&((l.d||0)||(l.c||0)));
  if(cs.no_entry){return lines.length?{s:"wrong",hints:["هذه الحالة لا تستوجب قيدًا محاسبيًا."]}:{s:"correct",hints:[]}}
  if(!lines.length)return{s:"empty",hints:["أدخل سطور القيد أولًا."]};
  const td=lines.reduce((a,l)=>a+(l.d||0),0),tc=lines.reduce((a,l)=>a+(l.c||0),0);
  if(Math.abs(td-tc)>EPS)return{s:"unbalanced",hints:["القيد غير متوازن: المدين "+fmt(td)+" والدائن "+fmt(tc)+"."]};
  const sub=net(lines),main=net(flat(cs.entries));
  if(same(sub,main))return{s:"correct",hints:[]};
  for(const v of cs.variants||[]){if(same(sub,net(flat(v))))return{s:"variant",hints:["قيد بديل مقبول محاسبيًا."]}}
  const hints=[];
  for(const k of new Set([...Object.keys(main),...Object.keys(sub)])){
    const e=main[k]||0,g=sub[k]||0;
    if(Math.abs(e-g)<=EPS)continue;
    if(!e)hints.push("حساب غير لازم في هذا القيد: "+k+" "+accName(k));
    else if(!g)hints.push("ينقص حساب: "+k+" "+accName(k));
    else if(e*g<0)hints.push("الحساب "+k+" "+accName(k)+" في الجانب المعاكس.");
    else hints.push("مبلغ الحساب "+k+" "+accName(k)+" غير صحيح.");
  }
  return{s:"wrong",hints};
}
function solText(cs){
  if(cs.no_entry)return"لا يوجد قيد محاسبي لهذه الحالة.";
  return cs.entries.map((e,i)=>(cs.entries.length>1?"قيد "+(i+1)+": ":"")+e.map(l=>(l.d?"مدين ":"دائن ")+accName(l.a)+" "+fmt(l.d||l.c)).join("، ")).join("\n");
}
const okRes=r=>r&&(r.s==="correct"||r.s==="variant");

/* ===== شاشات المستندات ===== */
const CASHACC=["1100","1110","1111"];
function screenKind(cs){
  if(cs.no_entry||cs.entries.length!==1)return null;
  const L=cs.entries[0],dr=L.filter(l=>l.d>0),cr=L.filter(l=>l.c>0);
  if(cr.some(l=>l.a==="2200")&&cr.some(l=>l.a[0]==="4")&&cr.length===2&&dr.length===1&&/^1[12]/.test(dr[0].a))return"sales";
  if(dr.some(l=>l.a==="1400")&&dr.length===2&&cr.length===1)return"purchase";
  if(L.length===2&&dr.length===1&&cr.length===1){if(CASHACC.includes(dr[0].a))return"receipt";if(CASHACC.includes(cr[0].a))return"payment"}
  return null;
}
const SCREEN_NAME={sales:"فاتورة مبيعات",purchase:"فاتورة مشتريات",receipt:"سند قبض",payment:"سند صرف"};
const r2=n=>Math.round(n*100)/100;
function genLines(kind,f){
  const n=+f.n||0,rate=+f.rate||0,tax=r2(n*rate/100),gross=r2(n+tax);
  if(kind==="sales")return[{a:f.p,d:gross,c:0},{a:f.r,d:0,c:n},{a:f.t,d:0,c:tax}];
  if(kind==="purchase")return[{a:f.p,d:n,c:0},{a:f.t,d:tax,c:0},{a:f.r,d:0,c:gross}];
  return[{a:f.p,d:n,c:0},{a:f.r,d:0,c:n}];
}
function accOpts(sel){return'<option value="">— اختر الحساب —</option>'+Object.entries(C().chart).sort().map(([k,v])=>'<option value="'+k+'"'+(k===sel?" selected":"")+'>'+k+" — "+esc(v)+'</option>').join("")}
function lineRows(ls){return ls.length?ls.map(l=>'<tr><td>'+l.a+" — "+esc(accName(l.a))+'</td><td class="n">'+(l.d?fmt(l.d):"")+'</td><td class="n">'+(l.c?fmt(l.c):"")+'</td></tr>').join(""):'<tr><td colspan="3" class="mut">اختر الحسابات وأدخل المبلغ.</td></tr>'}
function docForm(kind){
  const f=S.dform,lab={sales:["حساب العميل أو النقدية","حساب الإيراد","حساب ضريبة القيمة المضافة"],purchase:["حساب المشتريات أو المخزون","حساب ضريبة المدخلات","حساب المورد أو النقدية"],receipt:["حساب الصندوق أو البنك","الحساب المقابل (دائن)",null],payment:["حساب الجهة (مدين)","حساب الصندوق أو البنك",null]}[kind];
  const key=kind==="purchase"?["p","t","r"]:["p","r","t"];
  let h='<h3>'+SCREEN_NAME[kind]+'</h3>';
  [0,1,2].forEach(i=>{if(lab[i])h+='<div class="fld"><label for="df-'+key[i]+'">'+lab[i]+'</label><select id="df-'+key[i]+'" data-df="'+key[i]+'">'+accOpts(f[key[i]])+'</select></div>'});
  const two=kind==="sales"||kind==="purchase";
  h+='<div class="fld"><label for="df-n">'+(two?"المبلغ قبل الضريبة":"المبلغ")+'</label><input type="text" class="amt" id="df-n" inputmode="decimal" data-df="n" value="'+esc(f.n||"")+'"></div>';
  if(two)h+='<div class="fld"><label for="df-rate">نسبة الضريبة %</label><input type="text" class="amt" id="df-rate" inputmode="decimal" data-df="rate" value="'+(f.rate!==undefined?esc(f.rate):15)+'"></div>';
  h+='<h3 style="margin-top:14px">القيد الذي سيولّده النظام</h3><div class="tblw"><table class="tbl" id="prev"><tr><th>الحساب</th><th class="n">مدين</th><th class="n">دائن</th></tr>'+lineRows(genLines(kind,Object.assign({rate:15},f)).filter(l=>l.a))+'</table></div>';
  h+='<div class="row" style="margin-top:12px"><button class="btn pri" id="postdoc">ترحيل المستند</button>'+(S.mode==="learn"?'<button class="btn" id="sol">أظهر الحل</button>':"")+'</div><div id="out"></div>';
  return h;
}

/* ===== شاشة التدريب ===== */
function vPractice(args){
  if(args[0]&&DATA[args[0]]){if(S.co!==args[0]){S.co=args[0];S.sel=null}}
  if(args[1]){S.sel=args[1];S.rows=[{},{}];S.dform={};S.res=null;S.tab="cases"}
  $("#app").innerHTML='<div class="row sp" style="margin-bottom:12px"><h1 style="font-size:28px">المرحلة ١: افهم القيد</h1><span class="chip" id="prog"></span></div>'+stageBar(1)+'<p class="mut" style="margin:0 0 12px">هنا تتعلم القيد المحاسبي نفسه: أي الحسابات تتأثر ولماذا ومن أي جانب، موقف واحد وقيد واحد بلا فواتير ولا مخزون. بعد عدة حالات انتقل إلى «٢ · النظام» لتطبّق ما تعلمته في يوم عمل حقيقي.</p>'+
   '<div class="card"><div class="row sp"><div class="row"><label for="co" class="mut">الشركة</label><select id="co">'+Object.entries(DATA).map(([k,v])=>'<option value="'+k+'"'+(k===S.co?" selected":"")+'>'+esc(v.name)+'</option>').join("")+'</select></div>'+
   '<span class="seg" id="mode"><button data-m="learn">وضع التعلم</button><button data-m="test">وضع الاختبار</button></span></div>'+
   '<div class="tabs" style="margin-top:14px" id="tabs"><button data-t="cases">الحالات</button><button data-t="journal">دفتر اليومية</button><button data-t="tb">ميزان المراجعة</button><button data-t="fs">القوائم المالية</button></div><div id="view"></div></div>';
  $("#co").onchange=e=>{S.co=e.target.value;S.sel=null;S.rows=[{},{}];S.res=null;location.hash="#/practice/"+S.co};
  document.querySelectorAll("#tabs button").forEach(b=>b.onclick=()=>{S.tab=b.dataset.t;pRender()});
  document.querySelectorAll("#mode button").forEach(b=>b.onclick=()=>{S.mode=b.dataset.m;S.res=null;pRender()});
  pRender();
}
function pRender(){
  $("#prog").textContent="أُنجز "+Object.keys(st().done).length+" من "+caseList().length+" حالة";
  document.querySelectorAll("#tabs button").forEach(b=>b.classList.toggle("on",b.dataset.t===S.tab));
  document.querySelectorAll("#mode button").forEach(b=>b.classList.toggle("on",b.dataset.m===S.mode));
  ({cases:vCases,journal:vJournal,tb:vTb,fs:vFs})[S.tab]();
}
function vCases(){
  const cs=caseList().filter(c=>S.lvl==="all"||c.level===S.lvl),s=st();
  $("#view").innerHTML='<div class="prac"><div>'+(isOwner()?'<div class="row sp" style="margin-bottom:8px"><span class="chip gold">أدوات المالك</span><button class="btn pri small" id="own-newc">+ حالة جديدة</button></div>':"")+'<div class="row" style="margin-bottom:8px"><select id="lvl" aria-label="المستوى"><option value="all">كل المستويات</option>'+Object.entries(LV).map(([k,v])=>'<option value="'+k+'"'+(S.lvl===k?" selected":"")+'>'+v+'</option>').join("")+'</select></div><div class="list">'+
   cs.map(c=>'<button class="item'+(S.sel===c.code?" on":"")+'" data-c="'+c.code+'"><span><b>'+c.code+'</b><span class="dot '+(s.done[c.code]?"ok":s.fail[c.code]?"bad":"")+'"></span><small>'+esc(c.situation)+'</small></span><span class="chip">'+LV[c.level]+'</span>'+(c.custom?'<span class="chip gold">مخصصة</span>':"")+'</button>').join("")+
   '</div></div><div id="case"></div></div>';
  $("#lvl").onchange=e=>{S.lvl=e.target.value;pRender()};
  if($("#own-newc"))$("#own-newc").onclick=()=>ownerNewCase(S.co);
  document.querySelectorAll(".item").forEach(e=>e.onclick=()=>{S.sel=e.dataset.c;S.rows=[{},{}];S.dform={};S.res=null;pRender()});
  drawCase();
}
function drawCase(){
  const el=$("#case"),cs=caseList().find(c=>c.code===S.sel);
  if(!cs){el.innerHTML='<div class="sit mut">اختر حالة من القائمة لتبدأ.</div>';return}
  const kind=screenKind(cs),useDoc=kind&&S.view!=="journal";
  const used=isOwner()?ERP.days.filter(d=>d.codes&&d.codes.includes(cs.code)):[];
  let h='<h2>'+cs.code+' <span class="chip">'+LV[cs.level]+'</span></h2>'+(isOwner()?'<div class="row" style="margin:6px 0"><button class="btn small" id="own-edc">تعديل الحالة</button>'+(used.length?'<span class="chip">تُستخدم في: '+used.map(d=>d.id).join("، ")+'</span>':"")+'</div>':"")+'<div class="sit">'+esc(cs.situation)+'</div><div class="mut small">الشاشة: '+esc(cs.screen)+'</div>'+
    '<details class="howto"><summary>كيف أحل هذه الحالة؟</summary><ol><li>اقرأ الموقف وحدّد ماذا حدث: ما الذي دخل وما الذي خرج؟</li><li>اختر الحسابات المتأثرة، ثم قرّر لكل حساب: مدين أم دائن؟</li><li>القاعدة: الأصول والمصروفات تزيد بالمدين، والخصوم وحقوق الملكية والإيرادات تزيد بالدائن.</li><li>اجعل مجموع المدين = مجموع الدائن، ثم اضغط «تحقق».</li></ol></details>';
  if(kind)h+='<div class="row" style="margin:10px 0"><span class="seg" id="vw"><button data-v="doc" class="'+(useDoc?"on":"")+'">شاشة المستند</button><button data-v="journal" class="'+(useDoc?"":"on")+'">قيد يومية</button></span></div>';
  if(useDoc){
    el.innerHTML=h+docForm(kind);
    el.querySelectorAll("[data-df]").forEach(x=>x.oninput=x.onchange=()=>{S.dform[x.dataset.df]=x.value;const t=$("#prev");if(t)t.innerHTML='<tr><th>الحساب</th><th class="n">مدين</th><th class="n">دائن</th></tr>'+lineRows(genLines(kind,Object.assign({rate:15},S.dform)).filter(l=>l.a))});
    $("#postdoc").onclick=()=>run(cs,genLines(kind,Object.assign({rate:15},S.dform)).filter(l=>l.a));
  }else{
    el.innerHTML=h+journalForm(cs,true);
    bindJournal(cs,drawCase);
    $("#chk").onclick=()=>run(cs,S.rows);
    if($("#noe"))$("#noe").onclick=()=>run(cs,[]);
  }
  document.querySelectorAll("#vw button").forEach(b=>b.onclick=()=>{S.view=b.dataset.v;S.res=null;drawCase()});
  if($("#sol"))$("#sol").onclick=()=>{$("#out").innerHTML='<div class="msg warn"><b>الحل:</b><br>'+esc(solText(cs)).replace(/\n/g,"<br>")+'<br><br>'+esc(cs.explanation)+'</div>'};
  if(S.res)showRes(cs);
}
function journalForm(cs,withButtons){
  let h='<h3 style="margin-top:12px">قيد اليومية</h3><div class="tblw"><table class="tbl"><tr><th>الحساب</th><th class="n">مدين</th><th class="n">دائن</th><th></th></tr>';
  S.rows.forEach((r,i)=>{h+='<tr><td><select aria-label="الحساب" data-i="'+i+'" data-f="a">'+accOpts(r.a||"")+'</select></td><td class="n"><input type="text" aria-label="مدين" class="amt" inputmode="decimal" data-i="'+i+'" data-f="d" value="'+(r.d||"")+'"></td><td class="n"><input type="text" aria-label="دائن" class="amt" inputmode="decimal" data-i="'+i+'" data-f="c" value="'+(r.c||"")+'"></td><td><button class="btn" aria-label="حذف السطر" data-del="'+i+'">×</button></td></tr>'});
  const td=S.rows.reduce((a,r)=>a+(+r.d||0),0),tc=S.rows.reduce((a,r)=>a+(+r.c||0),0);
  h+='<tr class="tot"><td>الإجمالي</td><td class="n">'+fmt(td)+'</td><td class="n">'+fmt(tc)+'</td><td></td></tr></table></div>';
  if(withButtons)h+='<div class="row" style="margin-top:12px"><button class="btn" id="add">+ سطر</button><button class="btn pri" id="chk">تحقق</button>'+(cs.no_entry?'<button class="btn" id="noe">لا يوجد قيد</button>':"")+(S.mode==="learn"?'<button class="btn" id="sol">أظهر الحل</button>':"")+'</div><div id="out"></div>';
  else h+='<div class="row" style="margin-top:12px"><button class="btn" id="add">+ سطر</button>'+(cs.no_entry?'<span class="mut small">قد لا تتطلب الحالة قيدًا: اترك الجدول فارغًا.</span>':"")+'</div>';
  return h;
}
function bindJournal(cs,redraw){
  const root=$("#case")||$("#app");
  root.querySelectorAll("[data-f]").forEach(x=>x.oninput=x.onchange=()=>{const r=S.rows[+x.dataset.i],f=x.dataset.f;r[f]=f==="a"?x.value:(+String(x.value).replace(/,/g,"")||0);if(f!=="a"){const td=S.rows.reduce((a,r)=>a+(+r.d||0),0),tc=S.rows.reduce((a,r)=>a+(+r.c||0),0),t=root.querySelector(".tot");if(t){t.children[1].textContent=fmt(td);t.children[2].textContent=fmt(tc)}}});
  root.querySelectorAll("[data-del]").forEach(x=>x.onclick=()=>{S.rows.splice(+x.dataset.del,1);if(!S.rows.length)S.rows=[{}];redraw()});
  $("#add").onclick=()=>{S.rows.push({});redraw()};
}
function run(cs,rows){
  const lines=rows.filter(r=>r.a).map(r=>({a:r.a,d:+r.d||0,c:+r.c||0}));
  S.res=check(cs,lines);S.res.lines=lines;
  const s=st();
  if(okRes(S.res)){s.done[cs.code]=1;delete s.fail[cs.code];if(!cs.no_entry&&!s.posted.some(p=>p.code===cs.code))s.posted.push({code:cs.code,lines:lines})}
  else if(S.res.s!=="empty"){if(!s.done[cs.code])s.fail[cs.code]=1}
  saveP();showRes(cs);$("#prog").textContent="أُنجز "+Object.keys(s.done).length+" من "+caseList().length+" حالة";
  const d=document.querySelector('.item[data-c="'+cs.code+'"] .dot');if(d)d.className="dot "+(s.done[cs.code]?"ok":s.fail[cs.code]?"bad":"");
}
function showRes(cs){
  const r=S.res,o=$("#out");if(!o)return;let h="";
  if(okRes(r))h='<div class="msg ok"><b>'+(r.s==="variant"?"صحيح (قيد بديل مقبول)":"صحيح")+'</b>'+(cs.explanation?'<br>'+esc(cs.explanation):"")+'<br><span class="small">رُحِّل القيد إلى دفتر اليومية.</span></div>';
  else{const hints=S.mode==="test"?["إجابة غير صحيحة. راجع القيد وحاول مرة أخرى."]:r.hints;h='<div class="msg bad"><b>'+(r.s==="unbalanced"?"القيد غير متوازن":r.s==="empty"?"لا توجد سطور":"القيد غير صحيح")+'</b><ul>'+hints.map(x=>"<li>"+esc(x)+"</li>").join("")+'</ul></div>'}
  o.innerHTML=h;
}
function trainee(){const lines=[...C().opening];for(const p of st().posted)for(const l of p.lines)lines.push(l);return net(lines)}
const src=()=>S.fsrc==="full"?C().tb:trainee();
function vJournal(){
  const p=st().posted;
  let h='<h3>الأرصدة الافتتاحية</h3><div class="tblw"><table class="tbl"><tr><th>الحساب</th><th class="n">مدين</th><th class="n">دائن</th></tr>'+lineRows(C().opening)+'</table></div><h3 style="margin-top:16px">قيود المتدرب</h3>';
  if(!p.length)h+='<div class="sit mut">لم تُرحَّل قيود بعد. أنجز حالات صحيحة وستظهر هنا.</div>';
  p.forEach(e=>{const cs=caseList().find(c=>c.code===e.code);h+='<div class="sit"><b>'+e.code+'</b> — '+esc(cs?cs.situation:"")+'<div class="tblw"><table class="tbl">'+lineRows(e.lines)+'</table></div></div>'});
  h+='<div class="row" style="margin-top:12px"><button class="btn" id="reset">تصفير قيود هذه الشركة</button></div>';
  $("#view").innerHTML=h;
  $("#reset").onclick=()=>{P.prog[S.co]={done:{},fail:{},posted:[]};syReset();saveP();pRender()};
}
function srcSwitch(){return'<div class="row" style="margin-bottom:12px"><span class="seg" id="ss"><button data-s="mine" class="'+(S.fsrc!=="full"?"on":"")+'">قيود المتدرب</button><button data-s="full" class="'+(S.fsrc==="full"?"on":"")+'">سيناريو ربع السنة الكامل</button></span></div>'}
function bindSrc(){document.querySelectorAll("#ss button").forEach(b=>b.onclick=()=>{S.fsrc=b.dataset.s;pRender()})}
function vTb(){
  const tb=src(),ks=Object.keys(tb).sort();let td=0,tc=0;
  const rows=ks.map(k=>{const v=tb[k],d=v>0?v:0,c=v<0?-v:0;td+=d;tc+=c;return'<tr><td>'+k+" — "+esc(accName(k))+'</td><td class="n">'+(d?fmt(d):"")+'</td><td class="n">'+(c?fmt(c):"")+'</td></tr>'}).join("");
  const ok=Math.abs(td-tc)<EPS;
  $("#view").innerHTML=srcSwitch()+'<div class="tblw"><table class="tbl"><tr><th>الحساب</th><th class="n">مدين</th><th class="n">دائن</th></tr>'+rows+'<tr class="tot"><td>الإجمالي</td><td class="n">'+fmt(td)+'</td><td class="n">'+fmt(tc)+'</td></tr></table></div><div class="msg '+(ok?"ok":"bad")+'">'+(ok?"الميزان متوازن":"الميزان غير متوازن، الفرق "+fmt(td-tc))+'</div>';
  bindSrc();
}
function fsGroups(tb){
  const ks=Object.keys(tb).sort();
  const grp=(p,sign)=>ks.filter(k=>p.includes(k[0])&&Math.abs(tb[k])>=EPS).map(k=>({k,v:tb[k]*sign}));
  const A=grp("1",1),L=grp("2",-1),Eq=grp("3",-1),R=grp("4",-1),X=grp("5",1),sum=a=>a.reduce((s,x)=>s+x.v,0);
  return{A,L,Eq,R,X,ta:sum(A),tl:sum(L),te:sum(Eq),tr:sum(R),tx:sum(X),ni:sum(R)-sum(X)};
}
function vFs(){
  const g=fsGroups(src()),t=a=>a.map(x=>'<tr><td>'+x.k+" — "+esc(accName(x.k))+'</td><td class="n">'+fmt(x.v)+'</td></tr>').join("");
  const ok=Math.abs(g.ta-(g.tl+g.te+g.ni))<EPS;
  $("#view").innerHTML=srcSwitch()+'<div class="grid g3" style="margin-bottom:14px"><div class="kpi">إجمالي الأصول<b>'+fmt(g.ta)+'</b></div><div class="kpi">الإيرادات<b>'+fmt(g.tr)+'</b></div><div class="kpi">صافي الدخل<b>'+fmt(g.ni)+'</b></div></div>'+
   '<div class="grid g2"><div class="tblw"><h3>قائمة الدخل</h3><table class="tbl">'+t(g.R)+'<tr class="tot"><td>إجمالي الإيرادات</td><td class="n">'+fmt(g.tr)+'</td></tr>'+t(g.X)+'<tr class="tot"><td>إجمالي المصروفات</td><td class="n">'+fmt(g.tx)+'</td></tr><tr class="tot"><td>صافي الدخل</td><td class="n">'+fmt(g.ni)+'</td></tr></table></div>'+
   '<div class="tblw"><h3>قائمة المركز المالي</h3><table class="tbl"><tr><th colspan="2">الأصول</th></tr>'+t(g.A)+'<tr class="tot"><td>إجمالي الأصول</td><td class="n">'+fmt(g.ta)+'</td></tr><tr><th colspan="2">الخصوم</th></tr>'+t(g.L)+'<tr class="tot"><td>إجمالي الخصوم</td><td class="n">'+fmt(g.tl)+'</td></tr><tr><th colspan="2">حقوق الملكية</th></tr>'+t(g.Eq)+'<tr><td>صافي دخل الفترة</td><td class="n">'+fmt(g.ni)+'</td></tr><tr class="tot"><td>الخصوم وحقوق الملكية</td><td class="n">'+fmt(g.tl+g.te+g.ni)+'</td></tr></table></div></div>'+
   '<div class="msg '+(ok?"ok":"bad")+'">'+(ok?"الميزانية متوازنة: الأصول = الخصوم + حقوق الملكية":"الميزانية غير متوازنة، الفرق "+fmt(g.ta-(g.tl+g.te+g.ni)))+'</div>';
  bindSrc();
}

/* ===== الصفحة الرئيسية ===== */
/* ===== شاشة البداية: دورات أو تطبيق عملي، ثم اختيار النشاط =====
   لا زر وهمي: النشاط الذي لم يُعمَّم عليه نظام ERP بعد يظهر «قيد التجهيز» بلا رابط للنظام، ورابطه الوحيد العامل هو «قيود سريعة». */
const ERP_READY={trade:1};
function vStart(a){
  const step=a[0]==="practical"?2:1,last=(P.start&&P.start.co)||null;
  let h;
  if(step===1){
    h='<section class="sec" style="margin-top:8px"><div class="crumb">البداية</div><h2>ماذا تريد أن تبدأ به؟</h2><p class="sub">اختر طريقة التعلم، وتقدر تنتقل بينهما في أي وقت.</p>'+
      '<div class="grid g2" style="margin-top:16px"><a class="card pick" id="st-courses" href="#/courses"><span class="badge">د</span><h3>الدورات</h3><p class="mut">دروس يشرحها محاسب، مع اختبارات وشهادات.</p><span class="chip">'+CONTENT.courses.length+' دورات</span></a>'+
      '<a class="card pick" id="st-practical" href="#/start/practical"><span class="badge">ت</span><h3>التطبيق العملي</h3><p class="mut">نظام شركة كامل تدخل فيه المستندات وتراجع القوائم، ثم تختار نشاطك.</p><span class="chip gold">'+Object.keys(DATA).length+' أنشطة</span></a></div>'+
      (last&&DATA[last]?'<p style="margin-top:16px"><a class="btn" id="st-last" href="'+(ERP_READY[last]?'#/erp/home':'#/practice/'+last)+'">متابعة: '+esc(DATA[last].name)+'</a></p>':'')+'</section>';
  }else{
    h='<section class="sec" style="margin-top:8px"><div class="crumb"><a href="#/">البداية</a> ‹ التطبيق العملي</div><h2>اختر نشاطك</h2><p class="sub">الشركة التجارية جاهزة بنظام كامل. بقية الأنشطة يُعمَّم عليها النظام بعد اعتماد التجارة؛ ويمكنك الآن التدرب عليها بالقيود السريعة.</p>'+
      '<div class="grid g4" style="margin-top:16px">'+Object.entries(DATA).map(([k,v])=>ERP_READY[k]
        ?'<a class="card act on" data-act="'+k+'" href="#/erp/home"><div class="row sp"><span class="badge">'+CO_ICON[k]+'</span><span class="chip ok">جاهز</span></div><h3>'+esc(v.name)+'</h3><p class="mut small">'+v.cases.length+' حالة · نظام كامل</p></a>'
        :'<div class="card act off" data-act="'+k+'"><div class="row sp"><span class="badge">'+CO_ICON[k]+'</span><span class="chip">قيد التجهيز</span></div><h3>'+esc(v.name)+'</h3><p class="mut small">'+v.cases.length+' حالة · النظام الكامل قيد التعميم</p><a class="small" href="#/practice/'+k+'">قيود سريعة</a></div>').join("")+'</div></section>';
  }
  $("#app").innerHTML=h;
  document.querySelectorAll("[data-act]").forEach(x=>x.addEventListener("click",()=>{if(x.classList.contains("on")){P.start={co:x.dataset.act};saveP()}}));
}
/* ===== الصفحة التسويقية (البداية): كل رقم فيها محسوب من محتوى المنصة الفعلي ===== */
function vLanding(){
  S.co="trade";
  const c0=DATA.trade.cases[0],pc=Object.keys(DATA).length,ent=c0.entries[0],nc=CONTENT.courses.length,tc=totalCases();
  const ic=d=>'<svg viewBox="0 0 24 24" aria-hidden="true">'+d+'</svg>';
  const FT=[
    ["قيود تلقائية من المستند","كل فاتورة وسند وتسليم يولّد قيده، ولا يُرحَّل شيء من الواجهة وحدها.",ic('<rect x="4" y="3" width="16" height="18" rx="3"/><path d="M8 8h8M8 12h8M8 16h4"/>')],
    ["مخزون بالتكلفة المتوسطة","حركة المخزون وقيمته تخرج من سجل واحد، ولا يسمح النظام برصيد سالب.",ic('<path d="M3 8l9-5 9 5-9 5-9-5z"/><path d="M3 8v8l9 5 9-5V8"/>')],
    ["قوائم مالية من الدفتر","قائمة الدخل والمركز المالي وحركة النقد مشتقة من القيود فقط.",ic('<path d="M4 20V10M10 20V4M16 20v-7M22 20H2"/>')],
    ["ميزان وتناسق","ميزان المراجعة وفحوص التناسق تكشف أي فرق بين المستندات والدفاتر.",ic('<path d="M12 3v18M5 7h14M7 7l-3 7a3 3 0 006 0L7 7zm10 0l-3 7a3 3 0 006 0l-3-7z"/>')],
    ["بيانات بعدة طرق عرض","دليل الحسابات والأطراف والأصناف: قائمة وشجري وبطاقات وتقرير، مع تصدير.",ic('<rect x="3" y="4" width="7" height="7" rx="1.5"/><rect x="14" y="4" width="7" height="7" rx="1.5"/><rect x="3" y="14" width="7" height="7" rx="1.5"/><path d="M14 17.5h7"/>')],
    ["تصنيف تدفقات تعدّله أنت","قواعد تصنيف النقد (تشغيلي/استثماري/تمويلي) قابلة للتعديل لكل شركة.",ic('<path d="M4 7h16M4 12h10M4 17h6"/><circle cx="18" cy="16" r="3"/>')]];
  const ST=[["اختر نشاطك","تبدأ بالشركة التجارية الجاهزة، وبقية الأنشطة تُضاف تباعًا."],["نفّذ الحالات","موقف عملي بمبالغ واضحة تدخله في شاشة المستند نفسها."],["راجع القوائم","الميزان والقوائم المالية تتغير فورًا بما أدخلت، وتتحقق من صحتها."]];
  const AC=Object.entries(DATA).map(([k,v])=>'<a class="card act '+(ERP_READY[k]?'on':'off')+' rv" href="'+(ERP_READY[k]?'#/erp/home':'#/practice/'+k)+'"><div class="row sp"><span class="badge">'+CO_ICON[k]+'</span><span class="chip '+(ERP_READY[k]?'ok':'')+'">'+(ERP_READY[k]?'نظام كامل':'قيد التجهيز')+'</span></div><h3>'+esc(v.name)+'</h3><p class="mut small">'+v.cases.length+' حالة تدريبية</p></a>').join("");
  const FQ=[["هل المنصة مجانية؟","الأسعار المعروضة في صفحة الأسعار للعرض فقط حاليًا، ولا يوجد دفع فعلي في هذه النسخة."],["أين تُحفظ بياناتي؟","في وضع الخلفية تُحفظ على الخادم لحسابك. وفي الوضع المحلي تُحفظ في متصفحك فقط."],["هل الأرقام والأسماء حقيقية؟","لا، كلها مختلقة للتدريب، ولا علاقة لها بأي شركة أو شخص."],["هل أحتاج خبرة سابقة؟","لا. توجد دورة للأساسيات، ثم تنتقل إلى الحالات العملية بالتدريج."]];
  $("#band").innerHTML='<div class="band lp"><i class="orb a"></i><i class="orb b"></i><i class="shp s1"></i><i class="shp s2"></i><i class="shp s3"></i><i class="shp s4"></i><canvas id="fx" aria-hidden="true"></canvas><div class="wrap"><section class="hero"><div><span class="chip gold">'+tc+' حالة تدريبية في '+pc+' أنشطة</span>'+
   '<h1>تعلّم المحاسبة على <em>نظام شركة كامل</em>، لا على أمثلة جامدة</h1><p class="lead">تدخل المستندات، فتتولد القيود والمخزون والقوائم المالية أمامك، وتتحقق من صحة عملك خطوة بخطوة.</p>'+
   '<div class="row"><a class="btn gold big" id="lp-go" href="#/start">ابدأ الآن</a><a class="btn big" id="lp-see" href="#/erp/home">شاهد النظام</a></div></div>'+
   '<div class="ledger" aria-label="مثال قيد"><div class="mut small" style="padding-top:14px">مثال: '+esc(c0.situation)+'</div><table class="tbl"><tr><th>الحساب</th><th class="n">مدين</th><th class="n">دائن</th></tr>'+ent.map(l=>'<tr><td>'+esc(accName(l.a))+'</td><td class="n">'+(l.d?fmt(l.d):"")+'</td><td class="n">'+(l.c?fmt(l.c):"")+'</td></tr>').join("")+'</table></div></section>'+
   '<div class="stats"><div><b data-n="'+tc+'">0</b><span>حالة تدريبية</span></div><div><b data-n="'+pc+'">0</b><span>أنشطة وشركات</span></div><div><b data-n="'+nc+'">0</b><span>دورات</span></div><div><b data-n="3">0</b><span>طرق للتعلم</span></div></div></div></div>';
  startFx();
  $("#app").innerHTML='<div class="lp-body">'+
   '<section class="sec"><h2 class="rv">ثلاث طرق للتعلم على نفس الأرقام</h2><p class="sub rv">تدريب عملي ودورات وفهم مالي لغير المحاسبين.</p><div class="grid g3">'+
    [["تدرّب على نظام حقيقي","شركة لكل نشاط بدليل حسابات ومستندات وقوائم.",ic('<rect x="4" y="3" width="16" height="18" rx="3"/><path d="M8 8h8M8 12h8M8 16h4"/>'),"#/start/practical"],["دورات يشرحها محاسب","دروس مرتبطة بحالات عملية، مع اختبارات وشهادات.",ic('<rect x="3" y="5" width="18" height="12" rx="2.5"/><path d="M10 9.5v4l4-2z"/><path d="M8 20h8"/>'),"#/courses"],["المالية لغير الماليين","اقرأ التقارير وافهم الأرقام دون كتابة قيود.",ic('<path d="M4 20V10M10 20V4M16 20v-7M22 20H2"/>'),"#/finance"]].map(x=>'<a class="card pill3 lp-way rv" href="'+x[3]+'"><span class="ico">'+x[2]+'</span><h3>'+x[0]+'</h3><p class="mut">'+x[1]+'</p></a>').join("")+'</div></section>'+
   '<section class="sec"><h2 class="rv">نظام متكامل، لا حاسبة قيود</h2><p class="sub rv">كل ما يلي موجود فعلًا في النظام الذي تتدرّب عليه.</p><div class="grid g3">'+FT.map(f=>'<div class="card lp-ft rv"><span class="ico">'+f[2]+'</span><h3>'+f[0]+'</h3><p class="mut">'+f[1]+'</p></div>').join("")+'</div></section>'+
   '<section class="sec"><h2 class="rv">كيف تعمل الحالة الواحدة</h2><div class="grid g3 lp-steps">'+ST.map((s,i)=>'<div class="card lp-st rv"><b class="lp-no">'+(i+1)+'</b><h3>'+s[0]+'</h3><p class="mut">'+s[1]+'</p></div>').join("")+'</div></section>'+
   '<section class="sec"><div class="row sp"><h2 class="rv">اختر نشاطك</h2><a href="#/practice">كل الأنشطة</a></div><div class="grid g4" style="margin-top:16px">'+AC+'</div></section>'+
   '<section class="sec"><h2 class="rv">أسئلة شائعة</h2><div class="lp-faq">'+FQ.map(q=>'<details class="card rv"><summary>'+q[0]+'</summary><p class="mut">'+q[1]+'</p></details>').join("")+'</div></section>'+
   '<section class="card cta sec lp-cta rv"><div class="row sp"><div><h2>جاهز تبدأ؟</h2><p style="margin-top:6px">ابدأ بالشركة التجارية الآن، وانتقل بين الدورات والتطبيق العملي في أي وقت.</p></div><div class="row"><a class="btn gold big" href="#/start">ابدأ الآن</a><a class="btn big" href="#/plans">الأسعار</a></div></div></section></div>';
  landFx();
}
function landFx(){
  const still=matchMedia("(prefers-reduced-motion:reduce)").matches,els=[...document.querySelectorAll(".lp-body .rv,.stats b[data-n]")];
  const count=b=>{const n=+b.dataset.n;if(still||n<2){b.textContent=fmt(n);return}const t0=performance.now();(function f(t){const k=Math.min(1,(t-t0)/900);b.textContent=fmt(Math.round(n*(1-Math.pow(1-k,3))));if(k<1&&b.isConnected)requestAnimationFrame(f)})(t0)};
  const on=e=>{if(e.tagName==="B")count(e);else e.classList.add("in")};
  if(still){els.forEach(e=>{on(e)});return}
  els.filter(e=>e.tagName!=="B").forEach(e=>e.classList.add("rv-p"));
  let left=els.slice(),q=0;
  const chk=()=>{q=0;if(!document.querySelector(".lp-body")){removeEventListener("scroll",ask);removeEventListener("resize",ask);return}
    left=left.filter(e=>{if(e.getBoundingClientRect().top<innerHeight-40){on(e);return false}return true});if(!left.length){removeEventListener("scroll",ask);removeEventListener("resize",ask)}};
  const ask=()=>{if(!q)q=requestAnimationFrame(chk)};
  addEventListener("scroll",ask,{passive:true});addEventListener("resize",ask);chk();
}
function vHome(){
  const c0=DATA.trade.cases[0],pc=Object.keys(DATA).length;
  S.co="trade";
  const ent=c0.entries[0];
  const secs=Object.entries(DATA).map(([k,v])=>'<a class="card" style="text-decoration:none;color:inherit" href="#/practice/'+k+'"><div class="row sp"><span class="badge">'+CO_ICON[k]+'</span><span class="chip">'+v.cases.length+' حالة</span></div><h3 style="margin-top:14px">'+esc(v.name)+'</h3><p class="mut small" style="margin-top:4px">شركة افتراضية بدليل حسابات ورصيد افتتاحي وسيناريو ربع سنة.</p></a>').join("");
  $("#band").innerHTML='<div class="band"><i class="orb a"></i><i class="orb b"></i><canvas id="fx" aria-hidden="true"></canvas><div class="wrap"><section class="hero"><div><span class="chip gold">'+totalCases()+' حالة تدريبية في '+pc+' أنشطة</span><h1>تدرّب على <em>نظام حقيقي</em>، ثم افهم الأرقام</h1><p class="lead">أنشئ القيود على شاشات تشبه شاشات النظام المحاسبي، وقارنها بالقيد الصحيح، ثم شاهد الميزان والقوائم تتكوّن من عملك.</p>'+
   '<div class="row"><a class="btn gold big" href="#/erp/cases">ابدأ أول يوم عمل</a><a class="btn big" href="#/courses">استعرض الدورات</a></div></div>'+
   '<div class="ledger" aria-label="مثال قيد"><div class="mut small" style="padding-top:14px">مثال: '+esc(c0.situation)+'</div><table class="tbl"><tr><th>الحساب</th><th class="n">مدين</th><th class="n">دائن</th></tr>'+ent.map(l=>'<tr><td>'+l.a+" — "+esc(DATA.trade.chart[l.a]||l.a)+'</td><td class="n">'+(l.d?fmt(l.d):"")+'</td><td class="n">'+(l.c?fmt(l.c):"")+'</td></tr>').join("")+'<tr class="tot"><td>الإجمالي</td><td class="n">1,150</td><td class="n">1,150</td></tr></table></div></section>'+
   '<div class="stats"><div><b>'+totalCases()+'</b><span>حالة تدريبية</span></div><div><b>'+pc+'</b><span>أنشطة وشركات</span></div><div><b>'+CONTENT.courses.length+'</b><span>دورات</span></div><div><b>3</b><span>مستويات</span></div></div></div></div>';
  startFx();
  $("#app").innerHTML=
  '<section class="sec" style="margin-top:8px"><h2>ثلاث طرق للتعلم على نفس الأرقام</h2><p class="sub">تدريب عملي ودورات وفهم مالي للقراء غير المحاسبين، كلها على بيانات الشركة نفسها.</p><div class="grid g3">'+
   '<div class="card pill3 rise"><span class="ico"><svg viewBox="0 0 24 24"><rect x="4" y="3" width="16" height="18" rx="3"/><path d="M8 8h8M8 12h8M8 16h4"/></svg></span><h3>تدرّب على نظام حقيقي</h3><p class="mut">شركة لكل نشاط بدليل حسابات وشاشات مستندات. يولّد النظام القيد من المستند ويقارنه بالصحيح ويشرح الفرق.</p></div>'+
   '<div class="card pill3 rise"><span class="ico"><svg viewBox="0 0 24 24"><rect x="3" y="5" width="18" height="12" rx="2.5"/><path d="M10 9.5v4l4-2z"/><path d="M8 20h8"/></svg></span><h3>دورات يشرحها محاسب</h3><p class="mut">كل درس مرتبط بحالات عملية تنفذها فور مشاهدته. اشترك في المنصة أو اشترِ الدورة التي تحتاجها.</p></div>'+
   '<div class="card pill3 rise"><span class="ico"><svg viewBox="0 0 24 24"><path d="M4 20V10M10 20V4M16 20v-7M22 20H2"/></svg></span><h3>المالية لغير الماليين</h3><p class="mut">لمن يقرأ التقارير ولا يكتب القيود: قائمة الدخل والمركز المالي والنسب، على أرقام الشركة نفسها.</p></div></div></section>'+
  '<section class="sec"><div class="row sp"><h2>اختر نشاطك</h2><a href="#/practice">كل الأنشطة</a></div><div class="grid g4" style="margin-top:16px">'+secs+'</div></section>'+
  '<section class="sec"><h2>كيف تعمل الحالة الواحدة</h2><div class="grid g4" style="margin-top:16px">'+[["اقرأ الموقف","موقف عملي بمبالغ واضحة، مثل بيع آجل مع ضريبة."],["افتح الشاشة","فاتورة أو سند أو قيد يومية حسب الحالة."],["رحّل","النظام يقارن قيدك بالصحيح، ولو أخطأت يقول أين."],["شاهد الأثر","القيد يدخل الميزان والقوائم مباشرة."]].map((x,i)=>'<div class="card"><span class="badge">'+(i+1)+'</span><h3 style="margin-top:12px">'+x[0]+'</h3><p class="mut small" style="margin-top:4px">'+x[1]+'</p></div>').join("")+'</div></section>'+
  '<section class="card cta sec"><div class="row sp"><div><h2>ابدأ مجانًا</h2><p style="margin-top:6px">دورة الأساسيات وحالات الشركة التجارية للمبتدئين مفتوحة. الاشتراك يفتح بقية الأنشطة والاختبارات والشهادات.</p></div><div class="row"><a class="btn gold big" href="#/login">إنشاء حساب</a><a class="btn big" style="background:rgba(255,255,255,.08);color:#fff;border-color:rgba(255,255,255,.25)" href="#/plans">الأسعار</a></div></div></section>';
}


/* ===== رسوم الخلفية: رموز محاسبية تطفو ببطء ===== */
function startFx(){
  const cv=$("#fx");if(!cv)return;const ctx=cv.getContext("2d");
  const G=["1,150","%","﷼","+","=","15%","٣٠٠","Dr","Cr","2,400","±","Σ","٩٠"];
  let w=0,h=0,ps=[];const dpr=Math.min(devicePixelRatio||1,2);
  const size=()=>{const r=cv.getBoundingClientRect();w=r.width;h=r.height;cv.width=w*dpr;cv.height=h*dpr;ctx.setTransform(dpr,0,0,dpr,0,0);const n=Math.round(w/45);ps=Array.from({length:n},()=>mk(true))};
  const mk=init=>({x:Math.random()*w,y:init?Math.random()*h:h+20,g:G[Math.floor(Math.random()*G.length)],s:12+Math.random()*16,v:.12+Math.random()*.3,a:.06+Math.random()*.16,d:Math.random()*6.28});
  const still=matchMedia("(prefers-reduced-motion:reduce)").matches;
  function draw(t){
    if(!cv.isConnected)return;
    ctx.clearRect(0,0,w,h);
    for(const p of ps){ctx.font="600 "+p.s+"px Cairo,sans-serif";ctx.fillStyle="rgba(227,194,119,"+p.a+")";ctx.fillText(p.g,p.x+Math.sin(t/1800+p.d)*10,p.y);if(!still){p.y-=p.v;if(p.y<-20)Object.assign(p,mk(false),{x:Math.random()*w})}}
    if(!still)requestAnimationFrame(draw)
  }
  size();addEventListener("resize",size);requestAnimationFrame(draw);
}

/* ===== الدخول ===== */
function vLogin(mode){
  if(P.user){location.hash="#/dash";return}
  if(mode==="forgot"){vForgot();return}
  const up=mode==="up";
  $("#app").innerHTML='<div class="card auth" style="max-width:460px;margin:20px auto"><h1 style="font-size:28px">'+(up?"إنشاء حساب":"تسجيل الدخول")+'</h1><p class="mut" style="margin:8px 0 14px">'+(up?"حسابك يحفظ تقدّمك ونتائجك وشهاداتك على الخادم، فتكمل من أي جهاز.":"ادخل لتكمل من حيث توقفت على أي جهاز.")+'</p>'+
  (up?'<div class="fld"><label for="un">الاسم</label><input type="text" id="un" autocomplete="name"></div>':"")+
  '<div class="fld"><label for="ue">البريد</label><input type="email" id="ue" autocomplete="email"></div><div class="fld"><label for="up">كلمة المرور'+(up?" (8 أحرف على الأقل)":"")+'</label><input type="password" id="up" autocomplete="'+(up?"new-password":"current-password")+'"></div>'+
  '<label class="small" style="display:block;margin-top:8px"><input type="checkbox" id="ur"> تذكرني على هذا الجهاز</label>'+
  '<div class="row" style="margin-top:14px"><button class="btn pri big" id="go">'+(up?"إنشاء الحساب":"دخول")+'</button><button class="btn big" id="sw">'+(up?"لدي حساب":"حساب جديد")+'</button><button class="btn big" id="guest">متابعة كزائر</button></div>'+(up?"":'<p style="margin-top:10px"><a href="#" id="fg" class="small">نسيت كلمة المرور؟</a></p>')+'<div id="lm" role="alert" style="margin-top:10px"></div><div class="msg warn small">الزائر يحفظ تقدّمه في هذا المتصفح فقط، ويضيع إن مُسحت بياناته. عند إنشاء حساب لاحقًا يُنقل تقدّمك إليه.</div></div>';
  $("#sw").onclick=()=>vLogin(up?"in":"up");
  if($("#fg"))$("#fg").onclick=e=>{e.preventDefault();vLogin("forgot")};
  $("#guest").onclick=()=>{P.user={name:"زائر",email:"",since:new Date().toISOString().slice(0,10)};P.plan="free";saveP();renderNav();location.hash="#/dash"};
  const go=async()=>{
    const c=API.cfg(),email=$("#ue").value.trim(),pw=$("#up").value,name=up?$("#un").value.trim():"";
    $("#go").disabled=true;
    try{
      if(up)await API.req("POST","/api/register",{email,name,password:pw});
      const r=await API.req("POST","/api/login",{email,password:pw});
      c.remember=$("#ur").checked;c.token=r.token;
      const me=await API.req("GET","/api/me");c.admin=!!me.admin;c.org_admin=me.org_admin||[];c.mail=!!me.mail;c.verified=!!me.verified;
      P.user={name:me.name,email:me.email,since:new Date().toISOString().slice(0,10),server:true};P.plan="free";saveP();
      await syPull();await loadLms();renderNav();location.hash="#/dash";route();
    }catch(e){$("#go").disabled=false;$("#lm").innerHTML='<div class="msg bad">'+esc(e.message)+'</div>'}
  };
  $("#go").onclick=go;$("#up").onkeydown=e=>{if(e.key==="Enter")go()};
}

/* ===== لوحتي ===== */
function lessonsAll(){const a=[];CONTENT.courses.forEach(c=>c.lessons.forEach(l=>a.push({c,l})));return a}
function courseProg(c){const n=c.lessons.length,d=c.lessons.filter(l=>P.lessons[l.id]).length;return{n,d,p:n?Math.round(d*100/n):0}}
function passedTests(){return Object.entries(P.tests).filter(([k,t])=>t.best>=PASS)}
const STAGES=[["1","افهم القيد","#/practice"],["2","طبّق في النظام","#/erp/cases"],["3","اختبر نفسك","#/tests"]];
const stageBar=n=>'<nav class="stagebar" aria-label="مراحل التعلم">'+STAGES.map(x=>'<a href="'+x[2]+'" class="'+(+x[0]===n?"on":"")+'"'+(+x[0]===n?' aria-current="step"':'')+'><b>'+x[0]+'</b> '+x[1]+'</a>').join("")+'<a href="#/journey" class="map">خريطة الرحلة</a></nav>';
const pbar=(a,b)=>'<div class="pbar" role="progressbar" aria-valuemin="0" aria-valuemax="'+b+'" aria-valuenow="'+a+'"><i style="width:'+(b?Math.min(100,Math.round(a/b*100)):0)+'%"></i></div>';
function vJourney(){
  const n1=Object.keys(DATA).reduce((a,k)=>a+doneN(k),0),t1=Object.values(DATA).reduce((a,v)=>a+v.cases.length,0);
  const ds=days(),dn=ds.filter(d=>eP().done[d.id]).length,dt=ds.length;
  const pt=passedTests().length,tt=Object.keys(DATA).length;
  const nc=DATA.trade.cases.find(c=>!st("trade").done[c.code]),nd=ds.find(d=>!eP().done[d.id]);
  let nx;
  if(n1<10&&nc)nx={t:"تابع المرحلة ١: افهم القيد",d:"ابدأ بالحالة "+nc.code+": "+nc.situation.slice(0,70)+". يُنصح بإنجاز 10 حالات تقريبًا قبل أول يوم عمل.",h:"#/practice/trade/"+nc.code};
  else if(dn<Math.min(3,dt)&&nd)nx={t:"جرّب يوم عمل في النظام",d:"«"+nd.title+"»: قصة ومهام تطبّق فيها القيد داخل نظام يشبه ERPNext.",h:"#/erp/file/"+nd.id};
  else if(pt<tt)nx={t:"اختبر نفسك",d:"اختبار لكل نشاط للتأكد من إتقان القيود، والنجاح من "+PASS+"%.",h:"#/tests"};
  else nx={t:"أحسنت، أكملت الرحلة",d:"يمكنك مراجعة أي مرحلة أو مواصلة بقية الأيام والأنشطة.",h:"#/practice"};
  const card=(n,t,why,a,b,lab,h,done)=>'<div class="card stage"><div class="row sp"><h3><span class="stn">'+n+'</span> '+t+'</h3>'+(done?'<span class="chip ok">مكتملة</span>':'')+'</div><p class="mut">'+why+'</p>'+pbar(a,b)+'<div class="row sp"><span class="small mut">'+lab+'</span><a class="btn'+(a?"":" pri")+'" href="'+h+'">'+(a?"تابع":"ابدأ")+'</a></div></div>';
  $("#app").innerHTML='<h1 style="font-size:30px">رحلة التعلّم</h1><p class="mut" style="margin:6px 0 16px">ثلاث مراحل مرتبة من الأسهل إلى الأقرب للعمل الحقيقي. الترتيب توصية، وتستطيع الدخول إلى أي مرحلة في أي وقت.</p>'+
    '<div class="card next"><div class="small mut">خطوتك التالية</div><h2 style="margin:4px 0">'+esc(nx.t)+'</h2><p class="mut">'+esc(nx.d)+'</p><a class="btn pri" href="'+nx.h+'">تابع</a></div>'+
    '<div class="grid g3" style="margin-top:16px">'+
    card("١","افهم القيد","تتعلم القيد نفسه: أي الحسابات تتأثر ولماذا. موقف واحد وقيد واحد، سريع ومناسب للمبتدئ.",n1,t1,n1+" من "+t1+" حالة","#/practice",n1>=t1)+
    card("٢","طبّق في النظام","يوم عمل داخل نظام ERP: مستندات ومخزون وقيود، وزر «تحقق» يفحص أثرها على الدفاتر.",dn,dt,dn+" من "+dt+" يومًا","#/erp/cases",dn>=dt)+
    card("٣","اختبر نفسك","اختبار لكل نشاط بحالات عشوائية بلا تلميحات، وشهادة عند النجاح.",pt,tt,pt+" من "+tt+" أنشطة","#/tests",pt>=tt)+'</div>';
}
function vDash(){
  const done=Object.values(P.prog).reduce((a,x)=>a+Object.keys(x.done||{}).length,0);
  const la=lessonsAll(),ld=la.filter(x=>P.lessons[x.l.id]).length;
  const next=la.find(x=>!P.lessons[x.l.id]&&!locked(x.c,x.l));
  let nextCase=null;for(const [k,v] of Object.entries(DATA)){const s=st(k);const c=v.cases.find(c=>!s.done[c.code]);if(c&&(doneN(k)>0||!nextCase)){nextCase={co:k,c};if(Object.keys(s.done).length>0)break}}
  $("#app").innerHTML='<h1 style="font-size:30px">أهلًا '+esc(P.user?P.user.name:"بك")+'</h1><p class="mut" style="margin:4px 0 18px">تابع من حيث توقفت.</p>'+
  '<div class="grid g4"><div class="kpi">حالات منجزة<b>'+done+'</b><span class="mut small">من '+totalCases()+'</span></div><div class="kpi">دروس مكتملة<b>'+ld+'</b><span class="mut small">من '+la.length+'</span></div><div class="kpi">اختبارات ناجحة<b>'+passedTests().length+'</b><span class="mut small">من '+Object.keys(DATA).length+'</span></div><div class="kpi">الباقة<b style="font-size:20px;direction:rtl;text-align:start">'+(P.plan==="pro"?"اشتراك":"مجانية")+'</b></div></div>'+
  '<div class="grid g2" style="margin-top:16px"><div class="card"><h3>الخطوة التالية</h3>'+
   (next?(()=>{const cp=courseProg(next.c);return'<p style="margin:8px 0 4px"><span class="mut small">دورتك الحالية: '+esc(next.c.title)+'</span><br>الدرس التالي: <b>'+esc(next.l.title)+'</b></p><div class="row sp small" style="margin-top:8px"><span class="mut">'+cp.d+' من '+cp.n+' دروس</span><b>'+cp.p+'%</b></div><div class="bar" style="margin-bottom:12px"><i style="width:'+cp.p+'%"></i></div><a class="btn pri" href="#/lesson/'+next.c.id+'/'+next.l.id+'">'+(ld>0?"أكمل من حيث توقفت":"ابدأ أول درس")+'</a> '})():'<p class="mut">أنهيت كل الدروس المتاحة لك.</p>')+
   (nextCase?'<a class="btn" href="#/practice/'+nextCase.co+'/'+nextCase.c.code+'">حالة: '+nextCase.c.code+'</a>':"")+'</div>'+
  '<div class="card"><h3>تقدمك في الأنشطة</h3><div style="display:grid;gap:10px;margin-top:10px">'+Object.entries(DATA).map(([k,v])=>{const d=doneN(k),p=Math.round(d*100/v.cases.length);return'<a href="#/practice/'+k+'" style="text-decoration:none;color:inherit"><div class="row sp small"><span>'+esc(v.name)+'</span><span class="mut">'+d+' / '+v.cases.length+'</span></div><div class="bar"><i style="width:'+p+'%"></i></div></a>'}).join("")+'</div></div></div>'+
  '<div class="card" style="margin-top:16px"><div class="row sp"><h3>الاختبارات والشهادات</h3><a href="#/tests">كل الاختبارات</a></div>'+(Object.keys(P.tests).length?'<div class="tblw"><table class="tbl"><tr><th>النشاط</th><th>أفضل نتيجة</th><th>المحاولات</th><th></th></tr>'+Object.entries(P.tests).map(([k,t])=>'<tr><td>'+esc(DATA[k].name)+'</td><td>'+t.best+'%</td><td>'+t.att.length+'</td><td>'+(t.best>=PASS?'<a href="#/cert/'+k+'">الشهادة</a>':'<span class="chip bad">لم ينجح بعد</span>')+'</td></tr>').join("")+'</table></div>':'<p class="mut" style="margin-top:6px">لم تخض اختبارًا بعد.</p>')+'</div>';
}

/* ===== الدورات والدروس ===== */
const price=c=>P.ov.price[c.id]!==undefined&&P.ov.price[c.id]!==""?+P.ov.price[c.id]:c.price;
const hidden=c=>!!P.ov.hide[c.id];
function locked(c,l){if(l.lk==="plan")return true;if(typeof syOn==="function"&&syOn())return false;return P.plan==="free"&&!(l.free||c.free)}
/* ===== المالية لغير الماليين ===== */
function metrics(co){
  const tb=DATA[co].tb,ch=DATA[co].chart,g=fsGroups(tb),ks=Object.keys(tb);
  const bal=k=>tb[k]||0,sumK=f=>ks.filter(f).reduce((s,k)=>s+bal(k),0);
  const rev=g.tr,ni=g.ni;
  const cogs=ks.filter(k=>k[0]==="5"&&/تكلفة/.test(ch[k]||"")).reduce((s,k)=>s+bal(k),0);
  const ca=sumK(k=>k[0]==="1"&&+k<1500),cl=-sumK(k=>k[0]==="2"&&!(+k>=2700&&+k<2900));
  const cash=sumK(k=>k[0]==="1"&&/^(الصندوق|البنك|النقدية)/.test(ch[k]||""));
  const ar=sumK(k=>k[0]==="1"&&/ذمم/.test(ch[k]||"")&&bal(k)>0),inv=sumK(k=>k[0]==="1"&&/مخزون/.test(ch[k]||"")&&bal(k)>0);
  return{g,rev,ni,cogs,gm:cogs>0?(rev-cogs)/rev:null,nm:rev?ni/rev:null,ca,cl,cr:cl>0?ca/cl:null,cash,arDays:rev?ar/rev*90:null,invDays:cogs>0?inv/cogs*90:null,ar,inv};
}
const pct=x=>x==null?"غير منطبق":fmt(x*100)+"%",dd=x=>x==null?"غير منطبق":Math.round(x)+" يومًا";
function cards(m,which){
  const k=(t,v,s)=>'<div class="kpi">'+t+'<b>'+v+'</b>'+(s?'<span class="mut small">'+s+'</span>':"")+'</div>';
  if(which==="income")return k("الإيرادات",fmt(m.rev))+k("تكلفة المبيعات",m.cogs?fmt(m.cogs):"غير منطبق")+k("المصروفات الكلية",fmt(m.g.tx))+k("صافي الدخل",fmt(m.ni));
  if(which==="balance")return k("إجمالي الأصول",fmt(m.g.ta))+k("إجمالي الخصوم",fmt(m.g.tl))+k("حقوق الملكية مع الدخل",fmt(m.g.te+m.ni),"الأصول = الخصوم + الملكية");
  if(which==="margin")return k("هامش مجمل الربح",pct(m.gm))+k("هامش صافي الربح",pct(m.nm),"من كل 100 ريال مبيعات");
  if(which==="liquidity")return k("نسبة التداول",m.cr==null?"غير منطبق":fmt(m.cr),"أصول متداولة ÷ التزامات متداولة")+k("النقد والبنك",fmt(m.cash));
  return k("أيام التحصيل",dd(m.arDays),"على ربع سنة 90 يومًا")+k("أيام المخزون",dd(m.invDays));
}
function seeded(co){let h=0;for(const ch of co)h=(h*31+ch.charCodeAt(0))>>>0;return()=>{h=(h*1664525+1013904223)>>>0;return h/4294967296}}
function mkQuiz(co){
  const m=metrics(co),rnd=seeded(co),qs=[];
  const nums=(v,f)=>{const o=[v,v*f[0],v*f[1],v*f[2]].map(x=>Math.round(x));return[...new Set(o)]};
  const shuf=a=>{a=a.slice();for(let i=a.length-1;i>0;i--){const j=Math.floor(rnd()*(i+1));[a[i],a[j]]=[a[j],a[i]]}return a};
  const add=(q,right,wrongs,why)=>qs.push({q,opts:shuf([right,...wrongs]),right,why});
  const ni=Math.round(m.ni);add("ما صافي دخل الفترة؟",fmt(ni),nums(ni,[1.3,0.7,1.8]).filter(x=>x!==ni).slice(0,3).map(fmt),"صافي الدخل = الإيرادات − كل المصروفات = "+fmt(m.ni));
  if(m.nm!=null){const v=Math.round(m.nm*100);add("كم هامش صافي الربح تقريبًا؟",v+"%",[v+6,Math.max(1,v-6),v*2].map(x=>x+"%").filter(x=>x!==v+"%"),"الهامش = صافي الدخل ÷ الإيرادات = "+pct(m.nm))}
  add("ما إجمالي الأصول؟",fmt(Math.round(m.g.ta)),nums(Math.round(m.g.ta),[1.25,0.8,1.6]).filter(x=>x!==Math.round(m.g.ta)).slice(0,3).map(fmt),"إجمالي الأصول من قائمة المركز المالي.");
  if(m.cr!=null)add("هل الأصول المتداولة تغطي الالتزامات المتداولة؟",m.cr>=1?"نعم، النسبة "+fmt(m.cr):"لا، النسبة "+fmt(m.cr),[m.cr>=1?"لا، النسبة أقل من 1":"نعم، النسبة أكبر من 1","لا يمكن معرفة ذلك من الأرقام"],"نسبة التداول = "+fmt(m.cr)+"، والحد الأدنى المريح 1.");
  add("ربحت الشركة لكن النقد قليل. ما السبب الأشيع؟","نمو الذمم والمخزون يحبس النقد",["الإيراد مسجَّل مرتين","الربح لا يدخل في الميزانية","الضريبة لا تُدفع"],"الربح محاسبي والنقد يتبع التحصيل والمخزون والسداد.");
  return qs;
}
function vFinance(){
  const co=S.nfco,m=metrics(co);
  if(!S.nq||S.nq.co!==co)S.nq={co,qs:mkQuiz(co),ans:{}};
  const q=S.nq;
  $("#app").innerHTML='<div class="row sp"><h1 style="font-size:30px">المالية لغير الماليين</h1><div class="row"><label for="nfco" class="mut">الشركة</label><select id="nfco">'+Object.entries(DATA).map(([k,v])=>'<option value="'+k+'"'+(k===co?" selected":"")+'>'+esc(v.name)+'</option>').join("")+'</select></div></div>'+
  '<p class="mut" style="margin:6px 0 16px">لمدير أو مالك أو مسؤول مبيعات يقرأ التقارير ولا يكتب القيود. الأرقام هنا حية من سيناريو الشركة المختارة.</p>'+
  CONTENT.nf.map((n,i)=>'<div class="card" style="margin-bottom:14px"><div class="row sp"><h3>'+(i+1)+'. '+esc(n.title)+'</h3><button class="btn small" data-nd="'+n.id+'">'+(P.lessons[n.id]?"مكتمل":"أنهيت")+'</button></div>'+n.body.map(t=>'<p style="margin-top:8px">'+esc(t)+'</p>').join("")+'<div class="grid g4" style="margin-top:12px">'+cards(m,n.metric)+'</div></div>').join("")+
  '<div class="card"><div class="row sp"><h3>اختبر فهمك</h3><span class="chip" id="nfs"></span></div><div id="nq"></div></div>';
  $("#nfco").onchange=e=>{S.nfco=e.target.value;vFinance()};
  document.querySelectorAll("[data-nd]").forEach(b=>b.onclick=()=>{const k=b.dataset.nd;lsToggle(k);saveP();b.textContent=P.lessons[k]?"مكتمل":"أنهيت"});
  drawNQ();
}
function drawNQ(){
  const q=S.nq,el=$("#nq");let right=0,all=true;
  el.innerHTML=q.qs.map((x,i)=>{const a=q.ans[i];if(a===undefined)all=false;if(a===x.right)right++;
    return'<div style="margin-top:12px"><b>'+(i+1)+'. '+esc(x.q)+'</b>'+x.opts.map(o=>'<button class="opt'+(a!==undefined?(o===x.right?" good":o===a?" bad":""):"")+'" data-q="'+i+'" data-o="'+esc(o)+'"'+(a!==undefined?" disabled":"")+'>'+esc(o)+'</button>').join("")+(a!==undefined?'<div class="msg '+(a===x.right?"ok":"warn")+' small">'+esc(x.why)+'</div>':"")+'</div>'}).join("");
  $("#nfs").textContent=Object.keys(q.ans).length+" / "+q.qs.length+" · صحيح "+right;
  if(all){P.nfq[q.co]=Math.max(P.nfq[q.co]||0,right);saveP()}
  el.querySelectorAll("[data-q]").forEach(b=>b.onclick=()=>{q.ans[+b.dataset.q]=b.dataset.o;drawNQ()});
}

/* ===== الاختبارات والشهادات ===== */
function vTests(){
  $("#app").innerHTML='<h1 style="font-size:30px">المرحلة ٣: اختبر نفسك</h1>'+stageBar(3)+'<p class="mut" style="margin:6px 0 16px">اختبار لكل نشاط: '+NQ+' حالات عشوائية بقيد يومية، بلا تلميحات. النجاح من '+PASS+'% ويمنحك شهادة.</p><div class="grid g3">'+
  Object.entries(DATA).map(([k,v])=>{const t=P.tests[k];return'<div class="card" style="display:grid;gap:8px;align-content:start"><div class="row sp"><h3>'+esc(v.name)+'</h3>'+(t&&t.best>=PASS?'<span class="chip ok">ناجح</span>':t?'<span class="chip bad">لم ينجح</span>':'<span class="chip">لم يبدأ</span>')+'</div><p class="mut small">'+(t?'أفضل نتيجة '+t.best+'% في '+t.att.length+' محاولات.':'لم تحاول بعد.')+'</p><div class="row"><a class="btn pri" href="#/test/'+k+'">'+(t?"محاولة جديدة":"ابدأ الاختبار")+'</a>'+(t&&t.best>=PASS?'<a class="btn" href="#/cert/'+k+'">الشهادة</a>':"")+'</div></div>'}).join("")+'</div>';
}
function startTest(co){
  S.co=co;const pool=examCases(co).sort(()=>Math.random()-.5).slice(0,NQ);
  S.test={co,codes:pool.map(c=>c.code),i:0,res:[],done:false};S.rows=[{},{}];S.mode="test";
}
function vTest(co){
  if(!DATA[co]){vNotFound();return}
  if(!S.test||S.test.co!==co)startTest(co);
  const T=S.test;S.co=co;
  if(T.i>=T.codes.length){finishTest();return}
  const cs=examCases(S.co).find(c=>c.code===T.codes[T.i]);
  $("#app").innerHTML='<div class="row sp"><h1 style="font-size:26px">اختبار '+esc(C().name)+'</h1><span class="chip">سؤال '+(T.i+1)+' من '+T.codes.length+'</span></div><div class="bar" style="margin:10px 0"><i style="width:'+Math.round(T.i*100/T.codes.length)+'%"></i></div><div class="card" id="case"><div class="sit">'+esc(cs.situation)+'</div><div class="mut small">الشاشة: '+esc(cs.screen)+'</div>'+journalForm(cs,false)+'<div class="row sp" style="margin-top:14px"><a href="#/tests" class="btn">إنهاء</a><button class="btn pri" id="nxt">تأكيد الإجابة</button></div></div>';
  bindJournal(cs,()=>vTest(co));
  $("#nxt").onclick=()=>{const lines=S.rows.filter(r=>r.a).map(r=>({a:r.a,d:+r.d||0,c:+r.c||0}));const r=check(cs,lines);T.res.push({code:cs.code,ok:okRes(r),situation:cs.situation,sol:solText(cs)});T.i++;S.rows=[{},{}];vTest(co)};
}
function finishTest(){
  const T=S.test,ok=T.res.filter(x=>x.ok).length,sc=Math.round(ok*100/T.res.length);
  if(!T.done){T.done=true;T.restart=false;const t=P.tests[T.co]=P.tests[T.co]||{best:0,att:[]};t.att.push({s:sc,d:new Date().toISOString().slice(0,10)});t.best=Math.max(t.best,sc);t.date=t.date&&t.best>sc?t.date:new Date().toISOString().slice(0,10);saveP()}
  const pass=sc>=PASS;
  $("#app").innerHTML='<div class="card"><div class="row sp"><h1 style="font-size:28px">نتيجة الاختبار</h1><span class="chip '+(pass?"ok":"bad")+'">'+(pass?"ناجح":"لم تنجح")+'</span></div><div class="grid g3" style="margin:14px 0"><div class="kpi">النتيجة<b>'+sc+'%</b></div><div class="kpi">الصحيح<b>'+ok+' / '+T.res.length+'</b></div><div class="kpi">حد النجاح<b>'+PASS+'%</b></div></div>'+
   '<h3>مراجعة الإجابات</h3>'+T.res.map(x=>'<div class="sit"><div class="row sp"><b>'+x.code+'</b><span class="chip '+(x.ok?"ok":"bad")+'">'+(x.ok?"صحيح":"خطأ")+'</span></div><div>'+esc(x.situation)+'</div>'+(x.ok?"":'<div class="mut small" style="margin-top:6px">الصحيح: '+esc(x.sol)+'</div>')+'</div>').join("")+
   '<div class="row" style="margin-top:12px"><a class="btn pri" href="#/test/'+T.co+'" id="again">محاولة جديدة</a><a class="btn" href="#/tests">الاختبارات</a>'+(pass?'<a class="btn" href="#/cert/'+T.co+'">الشهادة</a>':"")+'</div></div>';
  $("#again").onclick=e=>{e.preventDefault();S.test=null;vTest(T.co)};
}
function vCert(co){
  if(/^q\d+$/.test(co)){lmsCert(co.slice(1));return}
  const t=P.tests[co];if(!DATA[co]){vNotFound();return}
  if(!t||t.best<PASS){$("#app").innerHTML='<div class="card"><h2>الشهادة غير متاحة بعد</h2><p class="mut" style="margin:6px 0 12px">تحصل عليها بعد النجاح في اختبار '+esc(DATA[co].name)+' بنسبة '+PASS+'% أو أكثر.</p><a class="btn pri" href="#/test/'+co+'">ابدأ الاختبار</a></div>';return}
  $("#app").innerHTML='<div class="cert" id="cert"><div class="mut">'+esc(brand())+'</div><h2>شهادة إتمام</h2><p>تشهد المنصة بأن</p><div class="nm">'+esc(P.user?P.user.name:"المتدرب")+'</div><p>أتمّ بنجاح اختبار «محاسبة '+esc(DATA[co].name)+'» بنتيجة <b>'+t.best+'%</b></p><p class="mut small" style="margin-top:10px">التاريخ: '+esc(t.date||"")+' · ملخص نتيجة محلي غير موثّق إلكترونيًا؛ الشهادة الموثّقة برقم تحقق تصدر من اختبار الدورة</p></div><div class="row" style="margin-top:14px"><button class="btn pri" id="pr">طباعة</button><a class="btn" href="#/tests">رجوع</a></div>';
  $("#pr").onclick=()=>{try{window.print()}catch(e){}};
}

/* ===== الأسعار ===== */
function vPlans(){
  const row=(a,b,c)=>'<tr><td>'+a+'</td><td>'+b+'</td><td>'+c+'</td></tr>';
  $("#app").innerHTML='<h1 style="font-size:30px">الأسعار</h1><p class="mut" style="margin:6px 0 16px">لا يوجد دفع إلكتروني ولا تجديد تلقائي حاليًا. يُفعَّل الاشتراك من إدارة المنصة بعد التواصل معها، وتُنشر شروط الدفع والإلغاء والاسترداد قبل أي خصم. <a href="#/subscription">سياسة الاشتراك</a></p><div class="grid g3">'+
  '<div class="card" style="display:grid;gap:8px;align-content:start"><h3>مجاني</h3><div class="num">0 ر.س</div><p class="mut small">للتجربة والبداية.</p><ul class="small" style="padding-inline-start:18px;margin:0"><li>دورة الأساسيات كاملة</li><li>الدرس الأول من كل دورة</li><li>حالات الشركة التجارية</li></ul><button class="btn" data-pl="free">'+(P.plan==="free"?"باقتك الحالية":(syOn()?"باقتك تُدار من الإدارة":"معاينة المجانية"))+'</button></div>'+
  '<div class="card" style="display:grid;gap:8px;align-content:start;border-color:var(--acc)"><div class="row sp"><h3>اشتراك المنصة</h3><span class="chip gold">الأنسب</span></div><div class="num">49 ر.س / شهر</div><p class="mut small">كل التدريب والاختبارات.</p><ul class="small" style="padding-inline-start:18px;margin:0"><li>كل الأنشطة الثمانية وكل المستويات</li><li>اختبارات وشهادات</li><li>المالية لغير الماليين</li><li>كل دروس الدورات</li></ul><button class="btn pri" data-pl="pro">'+(P.plan==="pro"?"باقتك الحالية":(syOn()?"للاشتراك تواصل مع الإدارة":"معاينة الاشتراك"))+'</button></div>'+
  '<div class="card" style="display:grid;gap:8px;align-content:start"><h3>دورة منفردة</h3><div class="num">149 – 249 ر.س</div><p class="mut small">تشتري دورة واحدة وتبقى لك.</p><ul class="small" style="padding-inline-start:18px;margin:0"><li>كل دروس الدورة وفيديوهاتها</li><li>حالاتها العملية</li><li>شهادة النشاط</li></ul><a class="btn" href="#/courses">استعرض الدورات</a></div></div>'+
  '<div class="msg warn small">'+(syOn()?"باقة حسابك يمنحها المدير ولا تتغير من هذه الصفحة.":"أزرار المعاينة تبدّل العرض على جهازك فقط ليظهر لك القفل أو الفتح، ولا يتم أي دفع.")+'</div>';
  document.querySelectorAll("[data-pl]").forEach(b=>b.onclick=()=>{if(syOn()){alert("الباقة تُمنح من حسابك عند المدير ولا تُغيَّر من هنا.");return}P.plan=b.dataset.pl;saveP();vPlans()});
}

/* ===== لوحة المحتوى ===== */
function vAdmin(){
  const rows=Object.entries(DATA).map(([k,v])=>{const n=l=>v.cases.filter(c=>c.level===l).length;return'<tr><td>'+esc(v.name)+'</td><td class="n">'+n("beginner")+'</td><td class="n">'+n("intermediate")+'</td><td class="n">'+n("advanced")+'</td><td class="n">'+v.cases.length+'</td><td class="n">'+Object.keys(v.chart).length+'</td></tr>'}).join("");
  $("#app").innerHTML='<div class="row sp"><h1 style="font-size:30px">لوحة المحتوى</h1><span class="chip">للمشرف</span></div>'+
  '<div class="grid g2" style="margin-top:14px"><div class="card"><h3>اسم المنصة</h3><div class="row" style="margin-top:8px"><input type="text" id="bn" aria-label="اسم المنصة" value="'+esc(brand())+'"><button class="btn pri" id="bs">حفظ</button></div></div>'+
  '<div class="card"><h3>المستخدمون</h3><p class="mut small" style="margin-top:6px">المستخدم الحالي: '+esc(P.user?P.user.name:"لا يوجد")+'. قائمة المستخدمين والاشتراكات تظهر هنا بعد ربط الخادم.</p></div></div>'+
  '<div class="card" style="margin-top:16px"><h3>مكتبة الحالات</h3><div class="tblw"><table class="tbl"><tr><th>النشاط</th><th class="n">مبتدئ</th><th class="n">متوسط</th><th class="n">متقدم</th><th class="n">الحالات</th><th class="n">الحسابات</th></tr>'+rows+'</table></div></div>'+
  '<div class="card" style="margin-top:16px"><h3>الدورات والأسعار</h3><div class="tblw"><table class="tbl"><tr><th>الدورة</th><th class="n">الدروس</th><th>السعر (ر.س)</th><th>منشورة</th></tr>'+CONTENT.courses.map(c=>'<tr><td>'+esc(c.title)+'</td><td class="n">'+c.lessons.length+'</td><td><input type="text" class="amt" aria-label="سعر '+esc(c.title)+'" data-pr="'+c.id+'" value="'+price(c)+'"></td><td><input type="checkbox" aria-label="نشر '+esc(c.title)+'" data-pub="'+c.id+'"'+(hidden(c)?"":" checked")+'></td></tr>').join("")+'</table></div></div>'+
  '<div class="card" style="margin-top:16px"><h3>تصفح الحالات</h3><div class="row" style="margin:8px 0"><select id="ac" aria-label="النشاط">'+Object.entries(DATA).map(([k,v])=>'<option value="'+k+'">'+esc(v.name)+'</option>').join("")+'</select><input type="text" id="aq" aria-label="بحث" placeholder="ابحث في الموقف أو الرمز"></div><div class="tblw" id="at"></div></div>'+
  '<div class="card" style="margin-top:16px"><h3>نسخة بيانات التقدم</h3><p class="mut small">انسخ النص لحفظه أو الصقه في متصفح آخر ثم اضغط استيراد.</p><textarea id="ex" aria-label="بيانات التقدم">'+esc(JSON.stringify(P))+'</textarea><div class="row" style="margin-top:8px"><button class="btn" id="im">استيراد</button><span id="ims" class="small"></span></div></div>';
  $("#bs").onclick=()=>{P.ov.brand=$("#bn").value.trim();saveP();renderNav()};
  document.querySelectorAll("[data-pr]").forEach(x=>x.onchange=()=>{P.ov.price[x.dataset.pr]=+x.value||0;saveP()});
  document.querySelectorAll("[data-pub]").forEach(x=>x.onchange=()=>{if(x.checked)delete P.ov.hide[x.dataset.pub];else P.ov.hide[x.dataset.pub]=1;saveP()});
  const at=()=>{const v=DATA[$("#ac").value],q=$("#aq").value.trim();const cs=v.cases.filter(c=>!q||c.code.includes(q)||c.situation.includes(q));$("#at").innerHTML='<table class="tbl"><tr><th>الرمز</th><th>المستوى</th><th>الموقف</th><th>الشاشة</th></tr>'+cs.slice(0,60).map(c=>'<tr><td>'+c.code+'</td><td>'+LV[c.level]+'</td><td>'+esc(c.situation)+'</td><td>'+esc(c.screen)+'</td></tr>').join("")+'</table>'+(cs.length>60?'<p class="mut small">يعرض أول 60 من '+cs.length+'.</p>':"")};
  $("#ac").onchange=at;$("#aq").oninput=at;at();
  $("#im").onclick=()=>{try{const x=JSON.parse($("#ex").value);if(typeof x!=="object"||!x)throw 0;Object.assign(P,x);saveP();$("#ims").textContent="تم الاستيراد";$("#ims").className="small";renderNav()}catch(e){$("#ims").textContent="النص غير صالح";$("#ims").className="small"}};
}

/* ===== الإعدادات ===== */
function vSettings(){
  $("#app").innerHTML='<h1 style="font-size:30px">الإعدادات</h1><div class="card" style="margin-top:14px;max-width:640px"><div class="fld"><label for="sn">الاسم</label><input type="text" id="sn" value="'+esc(P.user?P.user.name:"")+'"></div><div class="fld"><label for="se">البريد</label><input type="email" id="se" value="'+esc(P.user?P.user.email:"")+'"></div>'+
  '<div class="fld"><label>المظهر</label><span class="seg" id="th"><button data-t="auto">تلقائي</button><button data-t="light">فاتح</button><button data-t="dark">داكن</button></span></div>'+
  '<div class="fld"><label>الباقة (معاينة)</label><span class="seg" id="pl"><button data-p="free">مجانية</button><button data-p="pro">اشتراك</button></span></div>'+
  '<div class="row" style="margin-top:12px"><button class="btn pri" id="ss">حفظ</button><button class="btn" id="rs">تصفير كل التقدم</button><a class="btn" href="#/admin">لوحة المحتوى</a></div><div id="sm"></div></div>';
  const mark=()=>{document.querySelectorAll("#th button").forEach(b=>b.classList.toggle("on",b.dataset.t===P.theme));document.querySelectorAll("#pl button").forEach(b=>b.classList.toggle("on",b.dataset.p===P.plan))};mark();
  document.querySelectorAll("#th button").forEach(b=>b.onclick=()=>{P.theme=b.dataset.t;saveP();applyTheme();mark()});
  document.querySelectorAll("#pl button").forEach(b=>b.onclick=()=>{if(syOn()){alert("الباقة تُمنح من حسابك عند المدير ولا تُغيَّر من هنا.");return}P.plan=b.dataset.p;saveP();mark()});
  $("#ss").onclick=()=>{P.user=Object.assign(P.user||{since:new Date().toISOString().slice(0,10)},{name:$("#sn").value.trim()||"متدرب",email:$("#se").value.trim()});saveP();renderNav();$("#sm").innerHTML='<div class="msg ok">تم الحفظ</div>'};
  $("#rs").onclick=()=>{if($("#rs").dataset.sure){P.prog={};P.lessons={};P.tests={};P.nfq={};syReset();S.test=null;S.nq=null;saveP();$("#sm").innerHTML='<div class="msg ok">صُفِّر التقدم</div>';$("#rs").textContent="تصفير كل التقدم";delete $("#rs").dataset.sure}else{$("#rs").dataset.sure=1;$("#rs").textContent="اضغط مرة أخرى للتأكيد"}};
}
function vNotFound(){$("#app").innerHTML='<div class="card"><h2>الصفحة غير موجودة</h2><a class="btn pri" href="#/">الرئيسية</a></div>'}

/*ERPJS*/
/* ===== التنقل والتوجيه ===== */
const NAVG=[["تعلّم",[["journey","رحلة التعلّم"],["courses","الدورات"],["finance","المالية لغير الماليين"]]],["تدرّب",[["practice","١ · القيود"],["erp","٢ · النظام"],["tests","٣ · الاختبارات"]]],["المنصة",[["home","عن المنصة"],["plans","الأسعار"]]]];
const shortName=n=>String(n||"").trim().split(/\s+/).slice(0,2).join(" ");
function ddClose(){document.querySelectorAll(".dd.open").forEach(d=>{d.classList.remove("open");const b=d.querySelector(".dd-b");if(b)b.setAttribute("aria-expanded","false")})}
function ddHtml(label,items,on,cls){return '<div class="dd'+(cls?" "+cls:"")+'"><button type="button" class="dd-b'+(on?" on":"")+'" aria-haspopup="true" aria-expanded="false">'+label+' <span class="dd-c" aria-hidden="true">▾</span></button><div class="dd-m" role="menu">'+items.join("")+'</div></div>'}
function renderNav(){
  $("#brand").textContent=brand();document.title=brand();
  const r=(location.hash.slice(2).split("/")[0])||"";
  const grp={course:"courses",lesson:"courses",test:"tests",cert:"tests"};const cur=r==="start"?"":(grp[r]||r);
  const lk=(h,t,c)=>'<a role="menuitem" href="#/'+h+'" class="'+(h===cur?"on":"")+(c?" "+c:"")+'">'+t+'</a>';
  $("#nav").innerHTML=NAVG.map(g=>ddHtml(g[0],g[1].map(n=>lk(n[0],n[1])),g[1].some(n=>n[0]===cur))).join("");
  const adm=API.cfg().admin&&API.cfg().token;
  const hasU=!!P.user,own=hasU||adm;
  $("#who").innerHTML=own?ddHtml('<span class="who-n">'+esc(hasU?shortName(P.user.name):"المدير")+'</span>',[hasU?lk("dash","لوحتي"):"",hasU?lk("settings","الإعدادات"):"",adm?lk("cases-admin","إدارة الحالات","gold"):"",adm?lk("trainees-admin","المتدربون","gold"):"",adm?lk("orgs-admin","الجهات","gold"):"",(API.cfg().org_admin||[]).length&&API.cfg().token?lk("org","لوحة الجهة","gold"):"",lk("erp/backend","الربط بالخلفية"),hasU?'<button type="button" role="menuitem" id="lo">خروج</button>':""],cur==="dash"||cur==="settings"||cur==="cases-admin","dd-u"):'<a class="btn pri" href="#/login">دخول</a>';
  if($("#lo"))$("#lo").onclick=async()=>{await syLogout();P.user=null;P.plan="free";saveP();await loadLms();renderNav();location.hash="#/";route()};
  document.querySelectorAll(".top .dd-b").forEach(b=>b.onclick=e=>{e.stopPropagation();const d=b.parentNode,was=d.classList.contains("open");ddClose();if(!was){d.classList.add("open");b.setAttribute("aria-expanded","true")}});
  document.querySelectorAll(".top .dd-m a,.top .dd-m button").forEach(x=>x.addEventListener("click",ddClose));
}
document.addEventListener("click",ddClose);
document.addEventListener("click",e=>{if(e.target.closest&&e.target.closest("#own-edc"))ownerEditCase(S.co,S.sel)});
document.addEventListener("keydown",e=>{if(e.key==="Escape")ddClose()});
/* ===== الصفحات القانونية: نصوص تصف السلوك الفعلي للمنصة اليوم، وتُراجَع عند أي تغيير (دفع، مزوّد جديد) ===== */
const LEGAL={
 privacy:["سياسة الخصوصية",[
  ["ما نجمعه","الاسم والبريد الإلكتروني وكلمة المرور (تُخزَّن مشفّرة بالتجزئة ولا نراها)، وتقدّمك في الدروس والحالات، ونتائج الاختبارات والشهادات الصادرة لك. في الوضع المحلي يبقى تقدّمك في متصفحك فقط."],
  ["كيف نستخدمه","لتشغيل حسابك ومزامنة تقدّمك بين أجهزتك، وإصدار الشهادات والتحقق منها، وإرسال رسائل تأكيد البريد واستعادة كلمة المرور. لا نبيع بياناتك ولا نعرض إعلانات."],
  ["من يعالج بياناتك","مزوّدو الاستضافة وقاعدة البيانات يخزّنون بياناتك لتشغيل المنصة، ومزوّد إرسال البريد يستلم عنوانك ونص الرسالة فقط لإيصالها. تُحفظ نسخ احتياطية مشفّرة للقاعدة مدة محدودة."],
  ["الشهادات","صفحة التحقق العام تعرض اسم الحامل وعنوان الدورة والدرجة وتاريخ الإصدار لمن يملك رقم الشهادة فقط."],
  ["حقوقك","تواصل مع إدارة المنصة لتصحيح بياناتك أو طلب حذف حسابك."]]],
 terms:["شروط الاستخدام",[
  ["طبيعة المنصة","منصة للتدريب على المحاسبة. كل الأسماء والأرقام والشركات في الحالات مختلقة للتعليم، ولا تمثّل شركة أو شخصًا حقيقيًا، ولا تُعدّ استشارة محاسبية أو ضريبية أو قانونية."],
  ["حسابك","أنت مسؤول عن سرّية كلمة مرورك. لا تشارك حسابك، ولا تحاول الوصول إلى بيانات غيرك أو تعطيل المنصة."],
  ["الشهادات","شهادة إتمام من المنصة تثبت اجتياز اختبارها، وليست شهادة مهنية أو أكاديمية معتمدة من جهة رسمية."],
  ["التغيير والإيقاف","قد نحدّث المحتوى والخصائص، ولإدارة المنصة تعليق حساب يسيء استخدام الخدمة."]]],
 subscription:["سياسة الاشتراك والإلغاء",[
  ["الوضع الحالي","لا يوجد دفع إلكتروني ولا تجديد تلقائي. تُفعَّل الباقة المدفوعة لحسابك يدويًا من إدارة المنصة بعد التواصل معها."],
  ["الإلغاء","يمكنك طلب إلغاء باقتك في أي وقت بالتواصل مع الإدارة، فتعود لحسابك المجاني ويبقى تقدّمك وشهاداتك الصادرة."],
  ["الدفع والاسترداد","عند إتاحة الدفع الإلكتروني ستُنشر هنا شروط الأسعار والتجديد والاسترداد قبل أي خصم، ولن يُخصم منك شيء دون موافقتك الصريحة."]]]
};
function vLegal(k){
  const d=LEGAL[k];
  $("#app").innerHTML='<div class="crumb"><a href="#/">البداية</a> ‹ '+d[0]+'</div><h1 style="font-size:30px;margin-bottom:14px">'+d[0]+'</h1><div class="card" style="display:grid;gap:14px;max-width:760px">'+d[1].map(x=>'<div><h3>'+x[0]+'</h3><p class="mut" style="margin-top:4px;line-height:1.9">'+x[1]+'</p></div>').join("")+'</div>';
}
let lastR=null;
function route(){
  const a=location.hash.replace(/^#\/?/,"").split("/").map(decodeURIComponent),r=a[0];
  if(r==="test"&&lastR!=="test")S.test=null;lastR=r;
  $("#band").innerHTML="";sysMode(r==="erp");renderNav();window.scrollTo(0,0);
  if(r!=="practice"&&r!=="test"&&S.mode==="test"&&!S.test)S.mode="learn";
  switch(r){
    case"":vLanding();break;case"start":vStart(a.slice(1));break;case"home":vHome();break;case"login":vLogin();break;case"dash":vDash();break;case"journey":vJourney();break;case"practice":vPractice(a.slice(1));break;case"erp":vErp(a.slice(1));break;
    case"courses":vCourses();break;case"course":vCourse(a[1]);break;case"lesson":vLesson(a[1],a[2]);break;case"section":vSection(a[1]);break;case"quiz":vQuiz(a[1]);break;case"courses-admin":vLmsAdmin();break;case"trainees-admin":vTrainees();break;case"verify":vVerify(a[1]);break;case"confirm":vConfirm(a[1]);break;case"reset":vReset(a[1]);break;case"orgs-admin":vOrgsAdmin();break;case"org":vOrg();break;
    case"finance":vFinance();break;case"tests":vTests();break;case"test":vTest(a[1]);break;case"cert":vCert(a[1]);break;
    case"plans":vPlans();break;case"privacy":case"terms":case"subscription":vLegal(r);break;case"admin":vAdmin();break;case"cases-admin":vCasesAdmin();break;case"settings":vSettings();break;default:vNotFound()
  }
  if(typeof vbar==="function")vbar();
}
loadP();applyTheme();
window.addEventListener("hashchange",route);
/* PWA: تثبيت المنصة وعملها دون اتصال (الصفحة فقط؛ لا تُخزَّن بيانات الخادم) */
if("serviceWorker" in navigator&&/^https?:$/.test(location.protocol))window.addEventListener("load",()=>{navigator.serviceWorker.register("sw.js").catch(()=>{})});
route();
/* بعد أول عرض: تحميل حالات المالك المخصصة وحالة الأدمن (إن كان مسجّل دخول للخلفية)، ثم إعادة العرض عند وجود جديد */
loadCustomCases().then(ch=>{if(ch&&/^#\/(practice|dash|journey|erp\/cases|erp\/file|$)/.test(location.hash||"#/"))route()});
loadLms().then(on=>{if(on&&/^#\/(courses|course|lesson|section|quiz|dash|journey|courses-admin|$)/.test(location.hash||"#/"))route()});
if(API.cfg().token)API.refreshAdmin();
syPull().then(ch=>{if(ch)route()});
