/* ===== نظام ERP مصغّر: الشركة التجارية ===== */
const MO={1:"يناير",2:"فبراير",3:"مارس",4:"أبريل",5:"مايو",6:"يونيو",7:"يوليو",8:"أغسطس",9:"سبتمبر",10:"أكتوبر",11:"نوفمبر",12:"ديسمبر"};
const dstr=s=>{const[y,m,d]=s.split("-").map(Number);return d+" "+MO[m]+" "+y};
const DT={
 "sales-order":{ar:"أمر بيع",mod:"selling",px:"SO",party:"c",gl:false,line:"price"},
 "sales-invoice":{ar:"فاتورة مبيعات",mod:"selling",px:"SINV",party:"c",gl:true,line:"price",inv:true},
 "purchase-order":{ar:"أمر شراء",mod:"buying",px:"PO",party:"s",gl:false,line:"cost"},
 "purchase-invoice":{ar:"فاتورة مشتريات",mod:"buying",px:"PINV",party:"s",gl:true,line:"cost",inv:true},
 "payment-entry":{ar:"سند قبض / صرف",mod:"accounts",px:"PE",gl:true},
 "journal-entry":{ar:"قيد يومية",mod:"accounts",px:"JV",gl:true},
 "stock-transfer":{ar:"تحويل مخزني",mod:"stock",px:"ST",gl:true}};
const MODS=[
 {k:"selling",ar:"المبيعات",links:[["customers","العملاء"],["sales-order","أوامر البيع"],["sales-invoice","فواتير المبيعات"]]},
 {k:"buying",ar:"المشتريات",links:[["suppliers","الموردون"],["purchase-order","أوامر الشراء"],["purchase-invoice","فواتير المشتريات"]]},
 {k:"stock",ar:"المخزون",links:[["items","الأصناف"],["stock-transfer","التحويلات المخزنية"],["stock-balance","رصيد المخزون"]]},
 {k:"accounts",ar:"الحسابات",links:[["payment-entry","سندات القبض والصرف"],["journal-entry","قيود اليومية"],["coa","دليل الحسابات"],["gl","دفتر الأستاذ"],["tb","ميزان المراجعة"],["fs","القوائم المالية"],["backend","الربط بالخلفية"],["compare","مقارنة المحركين"]]}];
const E={f:null,res:null,glAcc:"1100",panel:true};
const eM=()=>ERP.master, eP=()=>{P.erp=P.erp||{};return P.erp.trade=P.erp.trade||{docs:[],n:{},done:{},active:null}};
const eById=(arr,id)=>arr.find(x=>x.id===id);
const eName=(k,id)=>{const m=eM(),a=k==="c"?m.customers:k==="s"?m.suppliers:k==="i"?m.items:m.warehouses;const x=eById(a,id);return x?x.name:id};
const docs=()=>eP().docs;
const live=()=>docs().filter(d=>d.status==="submitted");
/* ---- توليد القيود والحركة المخزنية ---- */
const payAcc=m=>m==="bank"?"1110":m==="cash"?"1100":null;
function totals(d){
  const net=r2((d.items||[]).reduce((a,l)=>a+(+l.qty||0)*(+l.rate||0),0)),tax=r2(net*(+d.tax||0)/100);
  return{net,tax,gross:r2(net+tax)};
}
function genGL(d){
  const m=eM(),L=[];const add=(a,dr,cr)=>{if(a&&(dr||cr))L.push({a,d:r2(dr||0),c:r2(cr||0)})};
  const costOf=(i,q)=>r2(eById(m.items,i.item).cost*q);
  if(d.type==="sales-invoice"){
    const t=totals(d);add(payAcc(d.mode)||"1200",t.gross,0);add("4100",0,t.net);add("2200",0,t.tax);
    if(d.stock){const acct=eById(m.warehouses,d.wh).acct;const c=r2(d.items.reduce((a,l)=>a+costOf(l,+l.qty||0),0));add("5100",c,0);add(acct,0,c)}
  }else if(d.type==="purchase-invoice"){
    const t=totals(d);
    if(d.stock){const acct=eById(m.warehouses,d.wh).acct;add(acct,t.net,0)}else add("5840",t.net,0);
    add("1400",t.tax,0);add(payAcc(d.mode)||"2100",0,t.gross);
  }else if(d.type==="payment-entry"){
    const a=payAcc(d.mode);
    if(d.dir==="receive"){add(a,d.amount,0);add("1200",0,d.amount)}else{add("2100",d.amount,0);add(a,0,d.amount)}
  }else if(d.type==="stock-transfer"){
    const fa=eById(m.warehouses,d.from).acct,ta=eById(m.warehouses,d.to).acct;
    if(fa!==ta){const c=r2(d.items.reduce((a,l)=>a+costOf(l,+l.qty||0),0));add(ta,c,0);add(fa,0,c)}
  }else if(d.type==="journal-entry"){d.rows.forEach(r=>add(r.a,+r.d||0,+r.c||0))}
  return L;
}
function stockMoves(d){
  const mv=[];
  if(d.type==="sales-invoice"&&d.stock)d.items.forEach(l=>mv.push({w:d.wh,i:l.item,q:-l.qty}));
  if(d.type==="purchase-invoice"&&d.stock)d.items.forEach(l=>mv.push({w:d.wh,i:l.item,q:+l.qty}));
  if(d.type==="stock-transfer")d.items.forEach(l=>{mv.push({w:d.from,i:l.item,q:-l.qty});mv.push({w:d.to,i:l.item,q:+l.qty})});
  return mv;
}
function stockBal(){
  const b={};const add=(w,i,q)=>{const k=w+"|"+i;b[k]=(b[k]||0)+q};
  eM().stock0.forEach(s=>add(s.w,s.i,s.q));
  live().forEach(d=>stockMoves(d).forEach(x=>add(x.w,x.i,x.q)));
  return b;
}
const whQty=(w,i)=>stockBal()[w+"|"+i]||0;
function glNet(list){const ls=[...DATA.trade.opening.map(l=>({a:l.a,d:l.d||0,c:l.c||0}))];list.forEach(d=>d.gl.forEach(l=>ls.push(l)));return net(ls)}
function partyBal(kind,id){
  let b=kind==="c"?(eById(eM().customers,id).open||0):0;
  live().forEach(d=>{
    if(kind==="c"){if(d.type==="sales-invoice"&&d.party===id&&d.mode==="credit")b+=totals(d).gross;if(d.type==="payment-entry"&&d.dir==="receive"&&d.party===id)b-=d.amount}
    else{if(d.type==="purchase-invoice"&&d.party===id&&d.mode==="credit")b+=totals(d).gross;if(d.type==="payment-entry"&&d.dir==="pay"&&d.party===id)b-=d.amount}
  });
  return r2(b);
}
function outstanding(inv){
  const paid=live().filter(d=>d.type==="payment-entry"&&d.ref===inv.name).reduce((a,d)=>a+d.amount,0);
  return r2(totals(inv).gross-paid);
}
/* ---- الحالة النشطة والفحص ---- */
/* نشاط الشركة الحالية: في وضع الخلفية هو قالب الشركة المختارة، وفي الوضع المحلي تجارة. يوم T01–T17 للتجارة فقط */
const curAct=()=>{const c=API.cfg();return c.on&&c.act?c.act:"trade"};
const days=()=>{const a=curAct();return(a==="trade"?ERP.days:[]).concat((ERP.cdays||[]).filter(d=>(d.activity||"trade")===a))};
const curDay=()=>{const a=eP().active;return days().find(x=>x.id===a)||null};
const sysDate=()=>{const d=curDay();return d?d.date:"2026-01-01"};
function expectedNet(day){const L=[],add=es=>es.flat().forEach(l=>L.push({a:l.a||l.account,d:l.d||0,c:l.c||0}));
  day.codes.forEach(c=>{const cs=DATA.trade.cases.find(x=>x.code===c)||(DATA.trade.custom||[]).find(x=>x.code===c);if(cs)add(cs.entries)});
  (day.own||[]).forEach(e=>add([e]));return net(L)}
function cmpDoc(t,d,day){
  const m=[];
  if(d.date!==day.date)m.push("تاريخ المستند "+d.date+" وتاريخ الحالة "+day.date+".");
  if(t.party&&d.party!==t.party)m.push("الطرف غير صحيح: اخترت «"+eName(d.type.startsWith("pay")?(d.dir==="receive"?"c":"s"):DT[d.type].party,d.party)+"» والمطلوب «"+eName(t.party[0],t.party)+"».");
  if(t.mode&&d.mode!==t.mode)m.push("طريقة الدفع غير صحيحة: المطلوب "+({credit:"آجل",cash:"نقدي",bank:"بنك"})[t.mode]+".");
  if(t.stock!==undefined&&!!d.stock!==t.stock)m.push(t.stock?"لم تفعّل «تحديث المخزون»، فلن تُخصم الكمية ولن تُسجَّل التكلفة.":"«تحديث المخزون» مفعّل ولا داعي له هنا.");
  if(t.wh&&d.wh!==t.wh)m.push("المستودع غير صحيح، المطلوب «"+eName("w",t.wh)+"».");
  if(t.from&&d.from!==t.from)m.push("مستودع المصدر غير صحيح.");
  if(t.to&&d.to!==t.to)m.push("مستودع الوجهة غير صحيح.");
  if(t.dir&&d.dir!==t.dir)m.push("اتجاه السند غير صحيح.");
  if(t.amount!==undefined&&Math.abs((d.amount||0)-t.amount)>EPS)m.push("مبلغ السند "+fmt(d.amount||0)+" والمطلوب "+fmt(t.amount)+".");
  if(t.ref&&!d.ref)m.push("لم تربط السند بفاتورة، فيبقى رصيد الفاتورة مفتوحًا.");
  if(t.items&&d.items){
    const key=x=>x.item;const a=[...t.items].sort((p,q)=>key(p)<key(q)?-1:1),b=[...d.items].filter(x=>x.item).sort((p,q)=>key(p)<key(q)?-1:1);
    if(a.length!==b.length)m.push("عدد الأصناف "+b.length+" والمطلوب "+a.length+".");
    else a.forEach((x,i)=>{const y=b[i];if(x.item!==y.item)m.push("الصنف غير صحيح: «"+eName("i",y.item)+"» بدل «"+eName("i",x.item)+"».");
      else{if(+y.qty!==x.qty)m.push("كمية «"+eName("i",x.item)+"» "+y.qty+" والمطلوب "+x.qty+".");if(x.rate!==undefined&&Math.abs((+y.rate||0)-x.rate)>EPS)m.push("سعر «"+eName("i",x.item)+"» "+fmt(+y.rate||0)+" والمطلوب "+fmt(x.rate)+".")}});
  }
  return m;
}
function checkDay(day){
  const ds=live().filter(d=>d.case===day.id);
  const tasks=day.tasks.map(t=>{
    const c=ds.filter(d=>d.type===t.type);
    if(!c.length)return{ok:false,opt:!!t.opt,msgs:["لم تُنشأ بعد."]};
    let best=null;c.forEach(d=>{const m=cmpDoc(t,d,day);if(!best||m.length<best.msgs.length)best={msgs:m,d}});
    return{ok:best.msgs.length===0,opt:!!t.opt,msgs:best.msgs,doc:best.d.name};
  });
  const sub=net(ds.flatMap(d=>d.gl)),main=expectedNet(day);
  let glOk=same(sub,main);const gh=[];
  if(!glOk){for(const k of new Set([...Object.keys(main),...Object.keys(sub)])){const e=main[k]||0,g=sub[k]||0;if(Math.abs(e-g)<=EPS)continue;
    if(!e)gh.push("أثر غير متوقع على "+k+" "+accName(k));else if(!g)gh.push("ينقص أثر على "+k+" "+accName(k));else if(e*g<0)gh.push("الحساب "+k+" "+accName(k)+" في الجانب المعاكس.");else gh.push("مبلغ الحساب "+k+" "+accName(k)+" غير صحيح.")}}
  if(!glOk){const dup=new Set(ds.map(d=>d.type)).size<ds.length;if(dup)gh.push("لديك أكثر من مستند من النوع نفسه في هذه الحالة، ألغِ المستند الخاطئ من قائمته ثم تحقق مجددًا.")}
  const ok=tasks.every(t=>t.ok||t.opt)&&glOk;
  return{tasks,glOk,gh,ok};
}
/* ---- العرض ---- */
function vErp(a){
  S.co="trade";eApplyAdds();
  const m=a[0]||"home";
  sysFrame(a);
  const on=API.on();
  const f={home:sysDash,cases:eCases,file:eFile,customers:on?()=>bPartiesV("customer"):()=>eParty("c"),suppliers:on?()=>bPartiesV("supplier"):()=>eParty("s"),items:on?bItemsV:eItems,warehouses:on?bWhsV:sysDash,"stock-balance":on?bStock:eStock,coa:on?bCoa:eCoa,gl:on?bGL:eGL,tb:on?bTB:eTB,fs:on?bFS:eFS,backend:eBackend,compare:eCompare,bd:on?bDocs:sysDash}[m];
  if(f)f(a);else if(DT[m]){if(on&&m==="journal-entry")bJournal(a[1]);else if(on&&BMAP[m])bDocs(["bd",BMAP[m],a[1]&&a[1]!=="new"?undefined:a[1]]);else if(on&&m==="payment-entry")$("#erpmain").innerHTML='<h2>سندات القبض والصرف</h2><div class="msg" style="margin-top:12px">في وضع الخلفية: <a href="#/erp/bd/receipt-vouchers">سندات القبض</a> · <a href="#/erp/bd/payments">سندات الصرف</a></div>';else if(on&&a[1]==="new")$("#erpmain").innerHTML='<h2>'+DT[m].ar+'</h2><div class="msg" style="margin-top:12px">في وضع الخلفية يُنقل إلى الخادم الآن: قيود اليومية ودفتر الأستاذ وميزان المراجعة فقط. هذا المستند لم يُنقل بعد؛ أوقف وضع الخلفية من «الربط بالخلفية» لاستخدامه محليًا.</div>';else eDocs(m,a[1])}else eHome();
  drawPanel();
}
function eHome(){
  const d=curDay(),p=eP(),done=Object.keys(p.done).length;
  $("#erpmain").innerHTML='<div class="card"><h2>سطح المكتب</h2><p class="mut" style="margin:6px 0 14px">اختر وحدة من القائمة، أو ابدأ من ملف الحالة. كل عملية تنفذها تُقيَّد في الدفاتر وتظهر في الميزان والقوائم.</p>'+
   '<div class="grid g2">'+MODS.map(x=>'<div class="card"><h3>'+x.ar+'</h3><div style="display:grid;gap:4px;margin-top:8px">'+x.links.map(l=>'<a href="#/erp/'+l[0]+'">'+l[1]+'</a>').join("")+'</div></div>').join("")+'</div>'+
   '<div class="msg ok small">'+(d?'الحالة الحالية: '+d.title+' ('+dstr(d.date)+')':'لم تفتح حالة بعد. افتح «ملفات الحالات».')+' · أنجزت '+done+' من '+days().length+'.</div></div>';
}
function eCases(){
  const p=eP();
  if(isOwner()&&!ERP.ownerLoaded){ERP.ownerLoaded=true;ownerDays().then(()=>{if(location.hash==="#/erp/cases")eCases()})}
  const own=isOwner(),card=(x,draft)=>'<div><a class="card folder" href="#/erp/file/'+x.id+'"><div class="row sp"><span class="chip">'+dstr(x.date)+'</span>'+(draft?'<span class="chip">مسودة (أنت فقط)</span>':p.done[x.id]?'<span class="chip ok">منجز</span>':p.active===x.id?'<span class="chip gold">قيد العمل</span>':'<span class="chip">جديد</span>')+'</div><h3 style="margin-top:10px">'+(draft?"":x.n+". ")+esc(x.title)+'</h3><p class="mut small">'+esc(x.story.slice(0,90))+'…</p></a>'+
    (own&&(x.custom||draft)?'<div class="row" style="margin-top:6px"><button class="btn small own-ed" data-id="'+x.id+'">تعديل</button><button class="btn small own-tg" data-id="'+x.id+'" data-v="'+(draft?1:0)+'">'+(draft?"نشر للمتدربين":"إلغاء النشر")+'</button></div>':"")+'</div>';
  $("#erpmain").innerHTML=(own?'<div class="row sp" style="margin-bottom:10px"><span class="chip gold">أدوات المالك</span><span class="row"><button class="btn pri small" id="own-new">+ يوم جديد</button><a class="btn small" href="#/cases-admin">إدارة الحالات</a></span></div>':"")+'<h2>المرحلة ٢: طبّق في النظام</h2>'+stageBar(2)+'<p class="mut" style="margin:4px 0 14px">أيام عمل للشركة التجارية. افتح الملف، اقرأه، ثم نفّذ المطلوب داخل النظام. الأيام T08 فما فوق قيود يومية، وتناسب من أتقن المرحلة ١.</p><div class="grid g2">'+
   days().map(x=>card(x,false)).join("")+(own?(ERP.drafts||[]).map(x=>card(x,true)).join(""):"")+'</div>';
  if(own){$("#own-new").onclick=ownerNewDay;
    document.querySelectorAll(".own-ed").forEach(b=>b.onclick=()=>ownerEditDay(b.dataset.id));
    document.querySelectorAll(".own-tg").forEach(b=>b.onclick=()=>ownerToggleDay(b.dataset.id,b.dataset.v==="1"))}
}
function eFile(a){
  const x=days().find(d=>d.id===a[1])||(isOwner()?(ERP.drafts||[]).find(d=>d.id===a[1]):null),draft=x&&!days().includes(x);if(!x){eCases();return}
  $("#erpmain").innerHTML='<div class="paper"><div class="ph"><div><b>الشركة التجارية</b><div class="small mut">قسم المحاسبة · ملف عمل</div></div><div class="small mut" style="text-align:end">ملف رقم '+x.n+'<br>'+dstr(x.date)+'</div></div><h2 style="margin:14px 0 8px">'+esc(x.title)+'</h2><h3>الموقف</h3><p>'+esc(x.story)+'</p>'+
   x.att.map(t=>'<div class="att"><b>مرفق: '+esc(t.t)+'</b><ul>'+t.rows.map(r=>'<li>'+esc(r)+'</li>').join("")+'</ul></div>').join("")+
   '<h3>المطلوب</h3><ol>'+x.tasks.map(t=>'<li>'+esc(t.text)+'</li>').join("")+'</ol></div><div class="row" style="margin-top:14px">'+(draft?'<span class="msg">هذه مسودة تراها أنت فقط. انشرها من «ملفات التدريب» ليبدأ العمل عليها ويُفحص.</span>':'<button class="btn gold big" id="startd">ابدأ العمل في النظام</button>')+'<a class="btn" href="#/erp/cases">رجوع</a></div>';
  if(!draft)$("#startd").onclick=()=>{eP().active=x.id;E.res=null;saveP();location.hash="#/erp/home"};
}
function drawPanel(){
  const el=$("#casep"),d=curDay();if(!el)return;
  if(!d){el.innerHTML='';return}
  const done=eP().done[d.id];
  el.innerHTML='<div class="card casep"><div class="row sp"><b>ملف الحالة '+d.n+'</b><span class="row" style="gap:6px"><span class="chip '+(done?"ok":"gold")+'">'+(done?"منجز":dstr(d.date))+'</span><button class="btn cp-x" id="cpx" type="button" aria-label="الخروج من الحالة" title="الخروج من الحالة (يبقى عملك محفوظًا)">✕</button></span></div><div style="font-weight:700;margin:6px 0">'+esc(d.title)+'</div><p class="small mut">'+esc(d.story)+'</p>'+
   '<ol class="small" style="padding-inline-start:18px;margin:10px 0">'+d.tasks.map((t,i)=>{const r=E.res&&E.res.tasks[i];return'<li>'+esc(t.text)+(t.opt?' <span class="mut">(اختياري)</span>':"")+(r?(r.ok?' <span class="chip ok">تم</span>':t.opt&&r.msgs[0]==="لم تُنشأ بعد."?"":' <span class="chip bad">ناقص</span>'):"")+'</li>'}).join("")+'</ol>'+
   '<div class="row"><button class="btn pri" id="chkd">تحقق من عملي</button><a class="btn small" href="#/erp/file/'+d.id+'">الملف كاملًا</a></div><div id="cres">'+(E.res?resHTML(E.res,d):"")+'</div></div>';
  $("#cpx").onclick=()=>{eP().active=null;E.res=null;saveP();route()};
  $("#chkd").onclick=()=>{if(API.on())return bCheckDay(d);E.res=checkDay(d);if(E.res.ok){eP().done[d.id]=1;saveP()}drawPanel()};
}
function resHTML(r,d){
  if(r.ok)return'<div class="msg ok"><b>أحسنت، الحالة سليمة.</b><br>أثر العمليات على الدفاتر مطابق. راجع «دفتر الأستاذ» لترى القيود التي ولّدها النظام.'+(days().find(x=>x.n===d.n+1)?'<br><a href="#/erp/file/'+days().find(x=>x.n===d.n+1).id+'">الحالة التالية</a>':"")+'</div>';
  let h='<div class="msg bad"><b>ما زال في العمل نقص</b><ul>';
  r.tasks.forEach((t,i)=>{if(!t.ok&&!(t.opt&&t.msgs[0]==="لم تُنشأ بعد.")){h+='<li><b>'+esc(d.tasks[i].text)+'</b><ul>'+t.msgs.map(m=>'<li>'+esc(m)+'</li>').join("")+'</ul></li>'}});
  if(!r.glOk&&r.tasks.every(t=>t.ok||t.opt))h+='<li>أثر المستندات على الحسابات لا يطابق المتوقع:<ul>'+r.gh.map(m=>'<li>'+esc(m)+'</li>').join("")+'</ul></li>';
  return h+'</ul></div>';
}
/* ---- قوائم المستندات ونماذجها ---- */
function eDocs(type,id){
  const T=DT[type];
  if(id==="new"){newForm(type);return}
  if(id){const d=docs().find(x=>x.name===id);if(d){viewDoc(d);return}}
  const ds=docs().filter(d=>d.type===type).slice().reverse();
  const modOf={selling:"المبيعات",buying:"المشتريات",stock:"المخزون",accounts:"الحسابات"}[T.mod];
  sysList({id:"loc:"+type,title:T.ar,mod:modOf,newHref:"#/erp/"+type+"/new",rows:ds,sort:null,
    search:d=>d.name+" "+docParty(d),status:d=>d.status,date:d=>d.date||"",href:d=>"#/erp/"+type+"/"+d.name,
    cols:[{h:"الرقم",f:d=>'<a href="#/erp/'+type+'/'+d.name+'">'+d.name+'</a>',s:d=>d.name},{h:"التاريخ",f:d=>d.date,s:d=>d.date},
      {h:"الطرف",f:d=>esc(docParty(d)),s:d=>docParty(d)},{h:"الإجمالي",n:1,f:d=>fmt(docTotal(d)),s:d=>docTotal(d)},
      {h:"الحالة",f:d=>'<span class="chip '+(d.status==="submitted"?"ok":"bad")+'">'+(d.status==="submitted"?"معتمد":"ملغى")+'</span>',s:d=>d.status}]});
}
const docParty=d=>d.type==="payment-entry"?eName(d.dir==="receive"?"c":"s",d.party):d.party?eName(DT[d.type].party,d.party):"";
const docTotal=d=>d.type==="payment-entry"?d.amount:d.type==="journal-entry"?d.rows.reduce((a,r)=>a+(+r.d||0),0):d.items?totals(d).gross:0;
function newForm(type){
  if(!E.f||E.f.type!==type||E.f._k!==eP().n){
    const T=DT[type],f={type,date:sysDate(),items:[{}],tax:eM().tax,mode:"credit",stock:false,wh:"w0",_k:eP().n};
    if(type==="payment-entry"||type==="journal-entry")delete f.items;
    if(type==="payment-entry"){f.dir="receive";f.mode="bank";f.amount="";f.ref=""}
    if(type==="stock-transfer"){f.from="w1";f.to="w2"}
    if(type==="journal-entry"){f.rows=[{},{}]}
    E.f=f;
  }
  drawForm();
}
function opts(arr,sel,ph){return'<option value="">'+(ph||"— اختر —")+'</option>'+arr.map(x=>'<option value="'+x.id+'"'+(x.id===sel?" selected":"")+'>'+esc(x.name)+'</option>').join("")}
function drawForm(){
  const f=E.f,T=DT[f.type],m=eM();let h='<div class="dpage" data-dc="'+docColor()+'"><div class="row sp"><h2>'+T.ar+' جديد</h2><a class="btn" href="#/erp/'+f.type+'">رجوع للقائمة</a></div><div style="margin-top:10px">'+fPick()+'</div><div class="fdoc" style="margin-top:12px" id="frm">';
  let n=0;const S=(t,b,hint)=>fSec(++n,t,b,hint);
  const D='<div class="fld"><label for="f-date">التاريخ</label><input type="text" id="f-date" class="amt" value="'+esc(f.date)+'" data-k="date" style="direction:ltr"></div>';
  if(f.type==="payment-entry"){
    let g='<div class="fld wide"><label>النوع</label><span class="seg" id="f-dir"><button data-v="receive" class="'+(f.dir==="receive"?"on":"")+'">قبض من عميل</button><button data-v="pay" class="'+(f.dir==="pay"?"on":"")+'">صرف لمورد</button></span></div>';
    g+='<div class="fld"><label for="f-party">'+(f.dir==="receive"?"العميل":"المورد")+'</label><select id="f-party" data-k="party">'+opts(f.dir==="receive"?m.customers:m.suppliers,f.party)+'</select></div>'+D;
    g+='<div class="fld"><label for="f-mode">طريقة السداد</label><select id="f-mode" data-k="mode"><option value="bank"'+(f.mode==="bank"?" selected":"")+'>تحويل بنكي</option><option value="cash"'+(f.mode==="cash"?" selected":"")+'>نقدًا (الصندوق)</option></select></div>';
    g+='<div class="fld"><label for="f-amount">المبلغ</label><input type="text" id="f-amount" class="amt" data-k="amount" inputmode="decimal" value="'+esc(f.amount)+'"></div>';
    h+=S("بيانات "+(f.dir==="receive"?"العميل":"المورد"),fGrid(g),"البيانات الأساسية");
    const inv=f.party?live().filter(d=>d.type===(f.dir==="receive"?"sales-invoice":"purchase-invoice")&&d.party===f.party&&d.mode==="credit"&&outstanding(d)>0):[];
    h+=S("الربط بفاتورة",fGrid('<div class="fld wide"><label for="f-ref">الفاتورة المرتبطة</label><select id="f-ref" data-k="ref"><option value="">— بدون ربط —</option>'+inv.map(d=>'<option value="'+d.name+'"'+(f.ref===d.name?" selected":"")+'>'+d.name+' · المتبقي '+fmt(outstanding(d))+'</option>').join("")+'</select></div>'),"اختياري");
  }else if(f.type==="journal-entry"){
    h+=S("بيانات القيد",fGrid(D),"البيانات الأساسية");
    h+=S("سطور القيد",'<div class="tblw"><table class="tbl"><tr><th>الحساب</th><th class="n">مدين</th><th class="n">دائن</th><th></th></tr>'+f.rows.map((r,i)=>'<tr><td><select data-r="'+i+'" data-f="a" aria-label="الحساب">'+accOpts(r.a||"")+'</select></td><td class="n"><input type="text" class="amt" data-r="'+i+'" data-f="d" aria-label="مدين" value="'+(r.d||"")+'"></td><td class="n"><input type="text" class="amt" data-r="'+i+'" data-f="c" aria-label="دائن" value="'+(r.c||"")+'"></td><td><button class="btn" data-rd="'+i+'" aria-label="حذف">×</button></td></tr>').join("")+'<tr class="tot"><td>الإجمالي</td><td class="n" id="jd"></td><td class="n" id="jc"></td><td></td></tr></table></div><div class="row" style="margin-top:10px"><button class="btn" id="addr">+ سطر</button></div>',"يجب أن يتساوى المدين والدائن");
  }else{
    let g=D;
    if(f.type==="stock-transfer"){
      g+='<div class="fld"><label for="f-from">من مستودع</label><select id="f-from" data-k="from">'+opts(m.warehouses,f.from)+'</select></div><div class="fld"><label for="f-to">إلى مستودع</label><select id="f-to" data-k="to">'+opts(m.warehouses,f.to)+'</select></div>';
      h+=S("بيانات التحويل",fGrid(g),"البيانات الأساسية");
    }else{
      g='<div class="fld"><label for="f-party">'+(T.party==="c"?"العميل":"المورد")+'</label><select id="f-party" data-k="party">'+opts(T.party==="c"?m.customers:m.suppliers,f.party)+'</select></div>'+g;
      if(T.inv)g+='<div class="fld"><label for="f-mode">شروط الدفع</label><select id="f-mode" data-k="mode"><option value="credit"'+(f.mode==="credit"?" selected":"")+'>آجل</option><option value="cash"'+(f.mode==="cash"?" selected":"")+'>نقدي (الصندوق)</option><option value="bank"'+(f.mode==="bank"?" selected":"")+'>بنك</option></select></div>';
      if(T.inv||f.type.endsWith("order"))g+='<div class="fld"><label for="f-wh">المستودع</label><select id="f-wh" data-k="wh">'+opts(m.warehouses,f.wh)+'</select></div>';
      if(T.inv)g+='<div class="fld wide"><label for="f-stock">تحديث المخزون</label><label class="row"><input type="checkbox" id="f-stock" data-k="stock"'+(f.stock?" checked":"")+'> يحرّك الكميات ويولّد قيد التكلفة</label></div>';
      h+=S("بيانات "+(T.party==="c"?"العميل":"المورد"),fGrid(g),"البيانات الأساسية");
    }
    h+=S("الأصناف",'<div class="tblw"><table class="tbl"><tr><th>الصنف</th><th class="n">المتاح</th><th class="n">الكمية</th>'+(f.type==="stock-transfer"?"":'<th class="n">السعر</th><th class="n">المبلغ</th>')+'<th></th></tr>'+
     f.items.map((l,i)=>{const w=f.type==="stock-transfer"?f.from:f.wh;return'<tr><td><select data-i="'+i+'" data-f="item" aria-label="الصنف">'+opts(m.items.map(x=>({id:x.id,name:x.name+" ("+x.unit+")"})),l.item)+'</select></td><td class="n mut">'+(l.item&&w?fmt(whQty(w,l.item)):"")+'</td><td class="n"><input type="text" class="amt" style="width:90px" data-i="'+i+'" data-f="qty" aria-label="الكمية" value="'+(l.qty||"")+'"></td>'+(f.type==="stock-transfer"?"":'<td class="n"><input type="text" class="amt" style="width:90px" data-i="'+i+'" data-f="rate" aria-label="السعر" value="'+(l.rate===undefined?"":l.rate)+'"></td><td class="n" id="la'+i+'">'+fmt((+l.qty||0)*(+l.rate||0))+'</td>')+'<td><button class="btn" data-id="'+i+'" aria-label="حذف">×</button></td></tr>'}).join("")+'</table></div><div class="row" style="margin-top:10px"><button class="btn" id="addi">+ صنف</button></div>');
    if(f.type!=="stock-transfer")h+=S("الضريبة والإجماليات",fGrid('<div class="fld"><label for="f-tax">نسبة الضريبة %</label><input type="text" id="f-tax" class="amt" data-k="tax" value="'+esc(f.tax)+'"></div>')+'<div class="grid g3" style="margin-top:14px" id="tt"></div>');
  }
  h+='<div class="fm-bar"><button class="btn pri big" id="sub">اعتماد</button></div><div id="fmsg"></div></div></div>';
  $("#erpmain").innerHTML=h;
  fPickWire();const root=$("#frm");
  root.querySelectorAll("[data-k]").forEach(x=>{const k=x.dataset.k,fn=()=>{f[k]=x.type==="checkbox"?x.checked:x.value;if(x.tagName==="SELECT"||x.type==="checkbox"){if(k==="party")f.ref="";drawForm()}else tot()};x.oninput=x.onchange=fn});
  root.querySelectorAll("[data-i]").forEach(x=>{if(x.dataset.f)x.oninput=x.onchange=()=>{const l=f.items[+x.dataset.i],k=x.dataset.f;l[k]=x.value;if(k==="item"){const it=eById(m.items,x.value);if(it&&f.type!=="stock-transfer")l.rate=DT[f.type].line==="price"?it.price:it.cost;drawForm()}else tot()}});
  root.querySelectorAll("[data-id]").forEach(x=>x.onclick=()=>{f.items.splice(+x.dataset.id,1);if(!f.items.length)f.items=[{}];drawForm()});
  if($("#addi"))$("#addi").onclick=()=>{f.items.push({});drawForm()};
  root.querySelectorAll("[data-r]").forEach(x=>x.oninput=x.onchange=()=>{const r=f.rows[+x.dataset.r],k=x.dataset.f;r[k]=k==="a"?x.value:(+String(x.value).replace(/,/g,"")||0);if(k!=="a")tot()});
  root.querySelectorAll("[data-rd]").forEach(x=>x.onclick=()=>{f.rows.splice(+x.dataset.rd,1);if(!f.rows.length)f.rows=[{}];drawForm()});
  if($("#addr"))$("#addr").onclick=()=>{f.rows.push({});drawForm()};
  root.querySelectorAll("#f-dir button").forEach(b=>b.onclick=()=>{f.dir=b.dataset.v;f.party="";f.ref="";drawForm()});
  $("#sub").onclick=submitDoc;tot();
}
function tot(){
  const f=E.f;
  if(f.items&&f.type!=="stock-transfer"){f.items.forEach((l,i)=>{const e=$("#la"+i);if(e)e.textContent=fmt((+l.qty||0)*(+l.rate||0))});const t=totals(f),e=$("#tt");if(e)e.innerHTML='<div class="kpi">الإجمالي قبل الضريبة<b>'+fmt(t.net)+'</b></div><div class="kpi">الضريبة<b>'+fmt(t.tax)+'</b></div><div class="kpi">الإجمالي النهائي<b>'+fmt(t.gross)+'</b></div>'}
  if(f.rows){const td=f.rows.reduce((a,r)=>a+(+r.d||0),0),tc=f.rows.reduce((a,r)=>a+(+r.c||0),0);if($("#jd")){$("#jd").textContent=fmt(td);$("#jc").textContent=fmt(tc)}}
}
function submitDoc(){
  if(API.on()&&E.f&&E.f.type==="journal-entry")return bSubmitJE();
  const f=E.f,T=DT[f.type],err=[];
  const d=JSON.parse(JSON.stringify(f));delete d._k;
  if(!/^\d{4}-\d{2}-\d{2}$/.test(d.date))err.push("اكتب التاريخ بصيغة 2026-01-01.");
  if(d.items){d.items=d.items.filter(l=>l.item||l.qty);d.items.forEach(l=>{l.qty=+l.qty||0;l.rate=l.rate===undefined?0:+l.rate||0});if(!d.items.length||d.items.some(l=>!l.item||l.qty<=0))err.push("أكمل الأصناف والكميات.");if(T.inv||f.type.endsWith("order")){if(!d.party)err.push("اختر "+(T.party==="c"?"العميل":"المورد")+".")}}
  if(f.type==="payment-entry"){d.amount=+String(d.amount).replace(/,/g,"")||0;if(!d.party)err.push("اختر الطرف.");if(d.amount<=0)err.push("اكتب المبلغ.");
    if(d.ref){const inv=docs().find(x=>x.name===d.ref);if(inv&&d.amount>outstanding(inv)+EPS)err.push("المبلغ أكبر من المتبقي على الفاتورة ("+fmt(outstanding(inv))+").")}}
  if(f.type==="stock-transfer"){if(!d.from||!d.to||d.from===d.to)err.push("اختر مستودعين مختلفين.")}
  if(f.type==="journal-entry"){d.rows=d.rows.filter(r=>r.a);const td=d.rows.reduce((a,r)=>a+(+r.d||0),0),tc=d.rows.reduce((a,r)=>a+(+r.c||0),0);if(d.rows.length<2)err.push("القيد يحتاج حسابين على الأقل.");else if(Math.abs(td-tc)>EPS)err.push("القيد غير متوازن: المدين "+fmt(td)+" والدائن "+fmt(tc)+".")}
  if(d.stock||f.type==="stock-transfer"){const w=f.type==="stock-transfer"?d.from:d.wh;const out=(f.type==="sales-invoice"||f.type==="stock-transfer");if(out&&w&&d.items)d.items.forEach(l=>{if(l.item&&l.qty>whQty(w,l.item)+EPS)err.push("الكمية المتاحة من «"+eName("i",l.item)+"» في «"+eName("w",w)+"» هي "+fmt(whQty(w,l.item))+" فقط.")})}
  if(err.length){$("#fmsg").innerHTML='<div class="msg bad"><ul>'+err.map(x=>'<li>'+esc(x)+'</li>').join("")+'</ul></div>';return}
  const p=eP();p.n[f.type]=(p.n[f.type]||0)+1;
  d.name=T.px+"-"+String(p.n[f.type]).padStart(4,"0");d.status="submitted";d.case=p.active||null;d.gl=T.gl?genGL(d):[];
  p.docs.push(d);saveP();E.f=null;location.hash="#/erp/"+f.type+"/"+d.name;
}
function viewDoc(d){
  const T=DT[d.type],m=eM();
  const modOf={selling:"المبيعات",buying:"المشتريات",stock:"المخزون",accounts:"الحسابات"}[T.mod];
  let h=sysDocHead({mod:modOf,kind:T.ar,no:d.name,chip:'<span class="chip big '+(d.status==="submitted"?"ok":"bad")+'">'+(d.status==="submitted"?"معتمد":"ملغى")+'</span>',listHref:"#/erp/"+d.type})+
    '<div class="stats"><div><small>التاريخ</small><b>'+d.date+'</b></div>'+(d.party?'<div><small>'+(d.type==="payment-entry"?(d.dir==="receive"?"العميل":"المورد"):T.party==="c"?"العميل":"المورد")+'</small><b style="direction:rtl">'+esc(docParty(d))+'</b></div>':'')+'<div><small>الإجمالي</small><b>'+fmt(docTotal(d))+'</b></div></div><div class="card">';
  if(d.items)h+='<div class="tblw" style="margin-top:12px"><table class="tbl"><tr><th>الصنف</th><th class="n">الكمية</th>'+(d.type==="stock-transfer"?"":'<th class="n">السعر</th><th class="n">المبلغ</th>')+'</tr>'+d.items.map(l=>'<tr><td>'+esc(eName("i",l.item))+'</td><td class="n">'+fmt(l.qty)+'</td>'+(d.type==="stock-transfer"?"":'<td class="n">'+fmt(l.rate)+'</td><td class="n">'+fmt(l.qty*l.rate)+'</td>')+'</tr>').join("")+'</table></div>';
  if(d.ref)h+='<p class="small mut" style="margin-top:8px">مرتبط بالفاتورة '+d.ref+'</p>';
  if(d.type==="sales-order"||d.type==="purchase-order")h+='<div class="row" style="margin-top:10px"><button class="btn pri" id="mk">إنشاء '+(d.type==="sales-order"?"فاتورة مبيعات":"فاتورة مشتريات")+' منه</button></div>';
  h+='<h3 style="margin-top:16px">دفتر الأستاذ (ما ولّده النظام)</h3>'+(d.gl.length?'<div class="tblw"><table class="tbl"><tr><th>الحساب</th><th class="n">مدين</th><th class="n">دائن</th></tr>'+lineRows(d.gl)+'</table></div>':'<p class="mut small">هذا المستند لا يولّد قيودًا.</p>');
  const sm=stockMoves(d);if(sm.length)h+='<h3 style="margin-top:14px">حركة المخزون</h3><div class="tblw"><table class="tbl"><tr><th>المستودع</th><th>الصنف</th><th class="n">الكمية</th></tr>'+sm.map(x=>'<tr><td>'+esc(eName("w",x.w))+'</td><td>'+esc(eName("i",x.i))+'</td><td class="n">'+fmt(x.q)+'</td></tr>').join("")+'</table></div>';
  if(d.status==="submitted"&&T.gl!==undefined)h+='<div class="row" style="margin-top:14px"><button class="btn" id="cn">إلغاء المستند</button></div>';
  $("#erpmain").innerHTML=h+'</div>';
  if($("#cn"))$("#cn").onclick=()=>{if($("#cn").dataset.s){d.status="cancelled";saveP();viewDoc(d);drawPanel()}else{$("#cn").dataset.s=1;$("#cn").textContent="اضغط مرة أخرى لتأكيد الإلغاء"}};
  if($("#mk"))$("#mk").onclick=()=>{const t=d.type==="sales-order"?"sales-invoice":"purchase-invoice";E.f={type:t,date:sysDate(),items:JSON.parse(JSON.stringify(d.items)),tax:d.tax,mode:"credit",stock:false,wh:d.wh||"w0",party:d.party,_k:eP().n};location.hash="#/erp/"+t+"/new"};
}
/* ---- البيانات الأساسية والتقارير ---- */
/* إضافات المستخدم في الوضع المحلي: تُحفظ مع ملف المتدرب وتُدمج في بيانات الشركة (لا قيود ولا أرصدة؛ الأرصدة تأتي من المستندات فقط) */
const eAdds=()=>{const p=eP();return p.adds=p.adds||{customers:[],suppliers:[],items:[],chart:{}}};
function eApplyAdds(){
  const a=eAdds(),m=ERP.master;
  ["customers","suppliers","items"].forEach(k=>{m[k]=m[k].filter(x=>!x._u);a[k].forEach(x=>m[k].push(Object.assign({_u:true},x)))});
  (DATA.trade._uc||[]).forEach(c=>delete DATA.trade.chart[c]);
  DATA.trade._uc=Object.keys(a.chart);Object.entries(a.chart).forEach(([c,n])=>{DATA.trade.chart[c]=n});
}
const eNextId=(arr,p)=>{let m=0;arr.forEach(x=>{const r=String(x.id).match(/(\d+)$/);if(r)m=Math.max(m,+r[1])});return p+(m+1)};
function eParty(k){
  const kind=k==="c"?"customers":"suppliers",arr=eM()[kind],one=k==="c",ar=one?"العملاء":"الموردون";
  const bal=x=>partyBal(k,x.id);
  sysViews({id:"lparties-"+k,title:ar,mod:one?"المبيعات":"المشتريات",rows:arr,search:x=>x.name+" "+(x.city||""),
    add:{label:one?"+ عميل":"+ مورد",title:one?"عميل جديد":"مورد جديد",hint:"يبدأ برصيد صفر؛ الأرصدة تأتي من الفواتير والسندات",
      fields:()=>[{k:"name",label:one?"اسم العميل":"اسم المورد",req:1},{k:"city",label:"المدينة"}],
      submit:async v=>{eAdds()[kind].push({id:eNextId(arr,one?"c":"s"),name:v.name,city:v.city||"",open:0});saveP();eApplyAdds()},done:async()=>eParty(k)},
    edit:{can:x=>!!x._u,form:x=>({title:"تعديل "+x.name,hint:"للسجلات التي أضفتها أنت فقط؛ بيانات الشركة الأساسية ثابتة",fields:()=>[{k:"name",label:one?"اسم العميل":"اسم المورد",req:1,v:x.name},{k:"city",label:"المدينة",v:x.city||""}],
      submit:async v=>{const r=eAdds()[kind].find(y=>y.id===x.id);r.name=v.name;r.city=v.city;saveP();eApplyAdds()},done:async()=>eParty(k)})},
    cols:[{h:"الاسم",f:x=>esc(x.name),t:x=>x.name,s:x=>x.name},{h:"المدينة",f:x=>esc(x.city||""),t:x=>x.city||"",s:x=>x.city||""},{h:one?"الرصيد المستحق":"الرصيد المستحق لهم",n:1,f:x=>fmt(bal(x)),t:x=>bal(x),s:x=>bal(x),sum:x=>bal(x)}],
    card:x=>'<b>'+esc(x.name)+'</b><div class="mut small">'+esc(x.city||"")+'</div><div class="n vw-big">'+fmt(bal(x))+'</div>',
    group:x=>({k:x.city||"~",label:x.city||"بدون مدينة"})});
}
function eItems(){
  sysViews({id:"litems",title:"الأصناف",mod:"المخزون",rows:eM().items,search:x=>x.name+" "+x.unit,
    add:{label:"+ صنف",title:"صنف جديد",hint:"التكلفة هنا تكلفة الوحدة في التدريب المحلي (تُستخدم في قيد تكلفة المبيعات)",
      fields:()=>[{k:"name",label:"اسم الصنف",req:1},{k:"unit",label:"الوحدة",req:1,ph:"كيس، طن، متر…"},{k:"price",label:"سعر البيع",num:1,ltr:1,v:"0"},{k:"cost",label:"تكلفة الوحدة",num:1,ltr:1,v:"0"}],
      submit:async v=>{const pr=+v.price,co=+v.cost;if(!(pr>=0)||!(co>=0))throw new Error("السعر والتكلفة أرقام لا تقل عن صفر");eAdds().items.push({id:eNextId(eM().items,"i"),name:v.name,unit:v.unit,price:pr,cost:co});saveP();eApplyAdds()},done:async()=>eItems()},
    edit:{can:x=>!!x._u,form:x=>({title:"تعديل "+x.name,hint:"للأصناف التي أضفتها أنت فقط",fields:()=>[{k:"name",label:"اسم الصنف",req:1,v:x.name},{k:"price",label:"سعر البيع",num:1,ltr:1,v:x.price}],
      submit:async v=>{const pr=+v.price;if(!(pr>=0))throw new Error("السعر رقم لا يقل عن صفر");const r=eAdds().items.find(y=>y.id===x.id);r.name=v.name;r.price=pr;saveP();eApplyAdds()},done:async()=>eItems()})},
    cols:[{h:"الصنف",f:x=>esc(x.name),t:x=>x.name,s:x=>x.name},{h:"الوحدة",f:x=>esc(x.unit),t:x=>x.unit,s:x=>x.unit},{h:"سعر البيع",n:1,f:x=>fmt(x.price),t:x=>x.price,s:x=>x.price},{h:"التكلفة",n:1,f:x=>fmt(x.cost),t:x=>x.cost,s:x=>x.cost}],
    card:x=>'<b>'+esc(x.name)+'</b><div class="mut small">'+esc(x.unit)+'</div><div class="n vw-big">'+fmt(x.price)+'</div><div class="mut small">التكلفة '+fmt(x.cost)+'</div>',
    group:x=>({k:x.unit,label:"الوحدة: "+x.unit})});
}
function eStock(){
  const b=stockBal(),m=eM();let tv={};
  $("#erpmain").innerHTML='<h2>رصيد المخزون</h2><div class="card" style="margin-top:12px"><div class="tblw"><table class="tbl"><tr><th>الصنف</th>'+m.warehouses.map(w=>'<th class="n">'+esc(w.name)+'</th>').join("")+'<th class="n">القيمة</th></tr>'+m.items.map(i=>{let v=0;const c=m.warehouses.map(w=>{const q=b[w.id+"|"+i.id]||0;v+=q*i.cost;tv[w.id]=(tv[w.id]||0)+q*i.cost;return'<td class="n">'+fmt(q)+'</td>'}).join("");return'<tr><td>'+esc(i.name)+'</td>'+c+'<td class="n">'+fmt(v)+'</td></tr>'}).join("")+'<tr class="tot"><td>القيمة</td>'+m.warehouses.map(w=>'<td class="n">'+fmt(tv[w.id]||0)+'</td>').join("")+'<td class="n">'+fmt(Object.values(tv).reduce((a,x)=>a+x,0))+'</td></tr></table></div><p class="small mut" style="margin-top:8px">قيمة كل مستودع تطابق رصيد حساب مخزونه في الميزان (الرئيسي 1300، فرع 1 حساب 1320، فرع 2 حساب 1321).</p></div>';
}
function eCoa(){
  const ch=DATA.trade.chart,rows=Object.entries(ch).map(([code,name])=>({code,name})).sort((x,y)=>x.code>y.code?1:-1),byc=Object.fromEntries(rows.map(r=>[r.code,r]));
  const vg=[],seen=new Set(rows.map(r=>r.code));
  rows.forEach(r=>{for(const n of [1,2]){const c=r.code.slice(0,n);if(c.length<r.code.length&&!seen.has(c)){seen.add(c);vg.push({code:c,name:"مجموعة "+c+(c.length===1?"":"…"),virt:true})}}});
  const trows=rows.concat(vg).sort((x,y)=>x.code>y.code?1:x.code<y.code?-1:0),codes=new Set(trows.map(r=>r.code));
  sysViews({id:"lcoa",title:"دليل الحسابات",mod:"الحسابات",rows,treeRows:trows,key:x=>x.code,search:x=>x.code+" "+x.name,
    parent:x=>{for(let n=x.code.length-1;n>0;n--){const p=x.code.slice(0,n);if(codes.has(p))return p}return null},
    label:x=>x.virt?'<span class="mut"><b class="n">'+esc(x.code)+'</b> — '+esc(x.name)+'</span>':'<b class="n">'+esc(x.code)+'</b> — '+esc(x.name),
    add:{label:"+ حساب",title:"حساب جديد",hint:"1 أصول · 2 خصوم · 3 حقوق ملكية · 4 إيرادات · 5 مصروفات",
      fields:()=>[{k:"code",label:"رمز الحساب",req:1,ltr:1,ph:"مثل 5450",hint:"3 إلى 6 أرقام ويبدأ برقم المجموعة"},{k:"name",label:"اسم الحساب",req:1,wide:1}],
      submit:async v=>{if(!/^[1-5]\d{2,5}$/.test(v.code))throw new Error("رمز الحساب أرقام (3 إلى 6) ويبدأ بـ 1 إلى 5");if(DATA.trade.chart[v.code])throw new Error("رمز الحساب مكرر");eAdds().chart[v.code]=v.name;saveP();eApplyAdds()},done:async()=>eCoa()},
    edit:{can:x=>!x.virt&&Object.prototype.hasOwnProperty.call(eAdds().chart,x.code),form:x=>({title:"تعديل الحساب "+x.code,hint:"للحسابات التي أضفتها أنت فقط",fields:()=>[{k:"name",label:"اسم الحساب",req:1,wide:1,v:x.name}],
      submit:async v=>{eAdds().chart[x.code]=v.name;saveP();eApplyAdds()},done:async()=>eCoa()})},
    cols:[{h:"الرمز",f:x=>esc(x.code),s:x=>x.code},{h:"الحساب",f:x=>esc(x.name),t:x=>x.name,s:x=>x.name}],
    card:x=>'<div class="mut small n">'+esc(x.code)+'</div><b>'+esc(x.name)+'</b>',
    group:x=>{const k=x.code.slice(0,1),r=byc[k];return{k,label:r?k+" — "+r.name:"المجموعة "+k}}});
}
function eGL(){
  const ls=[];DATA.trade.opening.forEach(l=>{if(l.a===E.glAcc)ls.push({date:"افتتاحي",name:"رصيد افتتاحي",d:l.d||0,c:l.c||0})});
  live().forEach(d=>d.gl.forEach(l=>{if(l.a===E.glAcc)ls.push({date:d.date,name:d.name,d:l.d,c:l.c})}));
  let run=0;
  $("#erpmain").innerHTML='<h2>دفتر الأستاذ</h2><div class="card" style="margin-top:12px"><div class="row"><label for="gla" class="mut">الحساب</label><select id="gla">'+Object.entries(DATA.trade.chart).sort().map(([k,v])=>'<option value="'+k+'"'+(k===E.glAcc?" selected":"")+'>'+k+" — "+esc(v)+'</option>').join("")+'</select></div><div class="tblw" style="margin-top:10px"><table class="tbl"><tr><th>التاريخ</th><th>المستند</th><th class="n">مدين</th><th class="n">دائن</th><th class="n">الرصيد</th></tr>'+
   (ls.length?ls.map(x=>{run+=x.d-x.c;return'<tr><td>'+x.date+'</td><td>'+x.name+'</td><td class="n">'+(x.d?fmt(x.d):"")+'</td><td class="n">'+(x.c?fmt(x.c):"")+'</td><td class="n">'+fmt(run)+'</td></tr>'}).join(""):'<tr><td colspan="5" class="mut">لا حركة.</td></tr>')+'</table></div></div>';
  $("#gla").onchange=e=>{E.glAcc=e.target.value;eGL()};
}
function eTB(){
  const tb=glNet(live()),ks=Object.keys(tb).sort();let td=0,tc=0;
  $("#erpmain").innerHTML='<h2>ميزان المراجعة</h2><div class="card" style="margin-top:12px"><div class="tblw"><table class="tbl"><tr><th>الحساب</th><th class="n">مدين</th><th class="n">دائن</th></tr>'+ks.map(k=>{const v=tb[k],d=v>0?v:0,c=v<0?-v:0;td+=d;tc+=c;return'<tr><td>'+k+' — '+esc(accName(k))+'</td><td class="n">'+(d?fmt(d):"")+'</td><td class="n">'+(c?fmt(c):"")+'</td></tr>'}).join("")+'<tr class="tot"><td>الإجمالي</td><td class="n">'+fmt(td)+'</td><td class="n">'+fmt(tc)+'</td></tr></table></div><div class="msg '+(Math.abs(td-tc)<EPS?"ok":"bad")+'">'+(Math.abs(td-tc)<EPS?"الميزان متوازن":"الميزان غير متوازن")+'</div></div>';
}
function eFS(){
  const g=fsGroups(glNet(live())),t=a=>a.map(x=>'<tr><td>'+x.k+' — '+esc(accName(x.k))+'</td><td class="n">'+fmt(x.v)+'</td></tr>').join("");
  $("#erpmain").innerHTML='<h2>القوائم المالية</h2><div class="grid g2" style="margin-top:12px"><div class="card tblw"><h3>قائمة الدخل</h3><table class="tbl">'+t(g.R)+'<tr class="tot"><td>الإيرادات</td><td class="n">'+fmt(g.tr)+'</td></tr>'+t(g.X)+'<tr class="tot"><td>المصروفات</td><td class="n">'+fmt(g.tx)+'</td></tr><tr class="tot"><td>صافي الدخل</td><td class="n">'+fmt(g.ni)+'</td></tr></table></div><div class="card tblw"><h3>المركز المالي</h3><table class="tbl"><tr><th colspan="2">الأصول</th></tr>'+t(g.A)+'<tr class="tot"><td>إجمالي الأصول</td><td class="n">'+fmt(g.ta)+'</td></tr><tr><th colspan="2">الخصوم</th></tr>'+t(g.L)+'<tr><th colspan="2">حقوق الملكية</th></tr>'+t(g.Eq)+'<tr><td>صافي دخل الفترة</td><td class="n">'+fmt(g.ni)+'</td></tr><tr class="tot"><td>الخصوم وحقوق الملكية</td><td class="n">'+fmt(g.tl+g.te+g.ni)+'</td></tr></table></div></div>';
}
