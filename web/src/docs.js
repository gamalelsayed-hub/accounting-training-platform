/* ===== مستندات الخادم (وضع الخلفية): دورتا الشراء والبيع، التحويل المخزني، والمطابقات =====
   كل زر يرسل إلى الخادم ويعرض ردّه؛ لا ترحيل في الواجهة ولا أرقام محسوبة محليًا. */
const BK={
 "sales-orders":{ar:"أمر بيع",pl:"أوامر البيع",p:"c",t:"order",next:["deliveries"]},
 "deliveries":{ar:"تسليم بضاعة",pl:"التسليمات",p:"c",t:"move",src:"sales-orders",sk:"so_line_id",st:"sales-status",sg:"orders",next:["sales-invoices"]},
 "sales-invoices":{ar:"فاتورة مبيعات",pl:"فواتير المبيعات",p:"c",t:"inv",src:"deliveries",sk:"delivery_line_id",st:"sales-status",sg:"deliveries",next:["receipt-vouchers","sales-returns"]},
 "receipt-vouchers":{ar:"سند قبض",pl:"سندات القبض",p:"c",t:"pay",inv:"sales-invoices",st:"sales-status"},
 "sales-returns":{ar:"مرتجع مبيعات",pl:"مرتجعات المبيعات",p:"c",t:"ret",src:"sales-invoices",sk:"invoice_line_id"},
 "purchase-orders":{ar:"أمر شراء",pl:"أوامر الشراء",p:"s",t:"order",next:["receipts"]},
 "receipts":{ar:"استلام بضاعة",pl:"الاستلامات",p:"s",t:"move",src:"purchase-orders",sk:"po_line_id",st:"purchase-status",sg:"orders",next:["purchase-invoices"]},
 "purchase-invoices":{ar:"فاتورة مشتريات",pl:"فواتير المشتريات",p:"s",t:"inv",src:"receipts",sk:"receipt_line_id",st:"purchase-status",sg:"receipts",exp:true,next:["payments","purchase-returns"]},
 "payments":{ar:"سند صرف لمورد",pl:"سندات الصرف",p:"s",t:"pay",inv:"purchase-invoices",st:"purchase-status"},
 "purchase-returns":{ar:"مرتجع مشتريات",pl:"مرتجعات المشتريات",p:"s",t:"ret",src:"purchase-invoices",sk:"invoice_line_id"}};
const BMAP={"sales-order":"sales-orders","sales-invoice":"sales-invoices","purchase-order":"purchase-orders","purchase-invoice":"purchase-invoices","stock-transfer":"transfer"};
const BMODS=[
 {k:"selling",ar:"المبيعات",links:[["customers","العملاء"],["bd/sales-orders","أوامر البيع"],["bd/deliveries","التسليمات"],["bd/sales-invoices","فواتير المبيعات"],["bd/sales-returns","مرتجعات المبيعات"]]},
 {k:"buying",ar:"المشتريات",links:[["suppliers","الموردون"],["bd/purchase-orders","أوامر الشراء"],["bd/receipts","الاستلامات"],["bd/purchase-invoices","فواتير المشتريات"],["bd/purchase-returns","مرتجعات المشتريات"]]},
 {k:"stock",ar:"المخزون",links:[["items","الأصناف"],["warehouses","الفروع والمستودعات"],["bd/transfer","التحويلات المخزنية"],["bd/count","الجرد والتسويات"],["bd/stock","رصيد المخزون"],["bd/moves","حركة المخزون"]]},
 {k:"accounts",ar:"الحسابات",links:[["bd/receipt-vouchers","سندات القبض"],["bd/payments","سندات الصرف"],["journal-entry","قيود اليومية"],["coa","دليل الحسابات"],["gl","دفتر الأستاذ"],["tb","ميزان المراجعة"],["fs","القوائم المالية"],["bd/parties","أرصدة العملاء والموردين"],["bd/checks","المطابقات والتناسق"],["backend","الربط بالخلفية"],["compare","مقارنة المحركين"]]}];
const BM={cid:null};
async function bMaster(){
  if(BM.cid===API.cfg().cid&&BM.items)return BM;
  const [p,i,w,t,c]=await Promise.all(["/parties","/items","/warehouses","/tax",""].map(x=>API.req("GET",API.co(x))));
  Object.assign(BM,{cid:API.cfg().cid,company:(c.company&&c.company.name)||"",parties:p.rows,items:i.rows,whs:w.rows,tax:t.rows.filter(x=>x.active),dtax:c.settings.default_tax_code});
  return BM;
}
const mi=c=>c/100, qd=q=>+(q/1000).toFixed(3);
const bParty=id=>{const x=(BM.parties||[]).find(p=>p.id===id);return x?x.name:"—"};
const bItem=id=>{const x=(BM.items||[]).find(p=>p.id===id);return x?x.code+" — "+x.name:id};
const bWh=id=>{const x=(BM.whs||[]).find(p=>p.id===id);return x?x.name:"—"};
const bCase=()=>{const d=curDay();return d?d.id:undefined};
const bSel=(id,opts,val,blank)=>'<select id="'+id+'">'+(blank?'<option value="">'+blank+'</option>':'')+opts.map(o=>'<option value="'+esc(o[0])+'"'+(String(o[0])===String(val)?" selected":"")+'>'+esc(o[1])+'</option>').join("")+'</select>';
const bTag=s=>s==="submitted"?'<span class="chip ok">معتمد</span>':'<span class="chip bad">ملغى</span>';

function bDocs(a){
  const k=a[1],id=a[2];
  if(k==="transfer")return bTransfer(id);
  if(k==="stock")return bStock();
  if(k==="checks")return bChecks();
  if(k==="count")return bCount(id);
  if(k==="moves")return bMoves();
  if(k==="parties")return bParties();
  if(!BK[k]){sysDash();return}
  if(id==="new")return bForm(k);
  if(id)return bView(k,id);
  return bList(k);
}
async function bList(k){
  const K=BK[k];bLoading(K.pl);
  try{
    await bMaster();const r=await API.req("GET",API.co("/docs/"+k));
    const modOf=K.t==="pay"?"الحسابات":{p:"المشتريات",c:"المبيعات"}[K.p];
    sysList({id:"bd:"+k,title:K.pl,badge:"الخادم",mod:modOf,newId:"bnew",newHref:"#/erp/bd/"+k+"/new",rows:r.rows.slice().reverse(),sort:null,
      search:x=>x.doc_no+" "+bParty(x.party_id),
      status:x=>x.status,date:x=>x.doc_date||"",href:x=>"#/erp/bd/"+k+"/"+x.id,
      cols:[{h:"الرقم",f:x=>'<a href="#/erp/bd/'+k+'/'+x.id+'">'+esc(x.doc_no)+'</a>',s:x=>x.doc_no},
        {h:"التاريخ",f:x=>x.doc_date,s:x=>x.doc_date},
        {h:"الطرف",f:x=>esc(bParty(x.party_id)),s:x=>bParty(x.party_id)},
        {h:"الصافي",n:1,hs:1,f:x=>x.net==null?"":fmt(mi(x.net)),s:x=>x.net||0},
        {h:"الضريبة",n:1,hs:1,f:x=>x.tax==null?"":fmt(mi(x.tax)),s:x=>x.tax||0},
        {h:"الإجمالي",n:1,f:x=>x.gross==null?"":fmt(mi(x.gross)),s:x=>x.gross||0},
        {h:"الحالة",f:x=>bTag(x.status),s:x=>x.status}]});
  }catch(e){$("#erpmain").innerHTML='<h2>'+K.pl+'</h2>'+errBox(e)}
}
async function bView(k,id){
  const K=BK[k];bLoading(K.ar);
  try{
    await bMaster();const d=await API.req("GET",API.co("/docs/"+k+"/"+id));
    const cost=K.t==="move"||K.t==="ret";
    const modOf=K.t==="pay"?"الحسابات":{p:"المشتريات",c:"المبيعات"}[K.p];
    let h=sysDocHead({mod:modOf,kind:K.ar,no:d.doc_no,chip:bTag(d.status).replace('chip ','chip big '),badge:"الخادم",listHref:"#/erp/bd/"+k});
    if(d.amounts)h+='<div class="stats"><div><small>الصافي</small><b>'+money(d.amounts.net)+'</b></div><div><small>الضريبة</small><b>'+money(d.amounts.tax)+'</b></div><div><small>الإجمالي</small><b>'+money(d.amounts.gross)+'</b></div></div>';
    h+='<div class="card">'+
      '<p>التاريخ: '+d.doc_date+' · الطرف: '+esc(d.amounts?bParty(d.amounts.party_id):"—")+' · '+bTag(d.status)+(d.data&&d.data.case?' · <span class="chip">الحالة '+esc(d.data.case)+'</span>':'')+(d.data&&d.data.method?' · '+(d.data.method==="cash"?"نقدًا":"بالبنك"):"")+'</p>';
    if(d.lines.length)h+='<div class="tblw" style="margin-top:10px"><table class="tbl"><tr><th>الصنف</th><th>المستودع</th><th class="n">الكمية</th><th class="n">السعر</th><th class="n">القيمة</th>'+(cost?'<th class="n">التكلفة</th>':'')+'</tr>'+
      d.lines.map(l=>'<tr><td>'+esc(bItem(l.item_id))+'</td><td>'+esc(l.warehouse_id?bWh(l.warehouse_id):"—")+'</td><td class="n">'+qd(l.qty)+'</td><td class="n">'+fmt(mi(l.unit_minor))+'</td><td class="n">'+fmt(mi(l.net_minor||l.value_minor))+'</td>'+(cost?'<td class="n">'+fmt(mi(l.value_minor))+'</td>':'')+'</tr>').join("")+'</table></div>';
    if(d.data&&d.data.expense)h+='<div class="tblw" style="margin-top:10px"><table class="tbl"><tr><th>حساب المصروف</th><th class="n">المبلغ</th></tr>'+d.data.expense.map(x=>'<tr><td>'+x.account+' — '+esc(accName(x.account))+'</td><td class="n">'+money(x.amount)+'</td></tr>').join("")+'</table></div>';
    if(d.allocations.length)h+='<p class="small mut">مخصص على: '+d.allocations.map(a=>'#'+a.invoice_doc_id+' ('+fmt(mi(a.amount))+')').join("، ")+'</p>';
    if(d.journal_entry_id)h+='<p class="small"><a href="#/erp/journal-entry/'+d.journal_entry_id+'">عرض القيد الذي ولّده المستند</a></p>';
    if(d.status==="submitted"){
      h+='<div class="row" style="margin-top:12px;flex-wrap:wrap">'+(K.next||[]).map(n=>'<button class="btn pri" data-next="'+n+'">إنشاء '+BK[n].ar+'</button>').join("")+
        '<input id="bcd" dir="ltr" placeholder="تاريخ الإلغاء (اختياري)" style="width:170px"><button class="btn" id="bc">إلغاء المستند</button></div>';
    }else h+='<p class="small mut">ملغى بتاريخ '+esc(d.cancelled_on||"")+'</p>';
    h+='<div id="bm" style="margin-top:10px"></div></div>';
    /* باركود + طباعة + أثر المستند في الدفاتر (عرض فقط من القيود المرحّلة) */
    const url=location.origin+location.pathname+"#/erp/bd/"+k+"/"+id;
    let ents=[];
    if(d.journal_entry_id){try{const e1=await API.req("GET",API.co("/journal-entries/"+d.journal_entry_id));ents.push(e1);if(e1.reversed_by_id)ents.push(await API.req("GET",API.co("/journal-entries/"+e1.reversed_by_id)))}catch(_){ents=[]}}
    h+='<div class="card row bqrc" style="margin-top:12px;gap:16px;align-items:center"><div class="bqr">'+QR.svg(url,120)+'</div><div><b>باركود المستند</b><p class="small mut">يفتح هذا المستند عند مسحه (يتطلب تسجيل الدخول إلى حسابك).</p><div class="row"><button class="btn pri" id="bprint" type="button">طباعة المستند</button></div></div></div>';
    if(ents.length){
      h+='<div class="card bimp" id="bimp" style="margin-top:12px"><div class="row sp"><h3>أثر المستند في الدفاتر</h3><a class="btn" id="bimp-tb" href="#/erp/tb/'+ents[0].id+'">افتح في ميزان المراجعة</a></div>'+
        ents.map(e=>'<p class="small" style="margin-top:10px"><a href="#/erp/journal-entry/'+e.id+'">'+esc(e.entry_no)+'</a> · '+e.entry_date+' · '+(e.reverses_id?'<span class="chip bad">قيد عكسي</span>':'<span class="chip ok">قيد المستند</span>')+'</p>'+
          '<div class="tblw"><table class="tbl"><tr><th>الحساب</th><th class="n">مدين</th><th class="n">دائن</th><th></th></tr>'+e.lines.map(l=>'<tr><td>'+esc(l.account)+' — '+esc(accName(l.account))+'</td><td class="n">'+(+l.debit?money(l.debit):"")+'</td><td class="n">'+(+l.credit?money(l.credit):"")+'</td><td><a class="small bimp-gl" href="#/erp/gl/'+encodeURIComponent(l.account)+'/'+e.id+'">في الأستاذ</a></td></tr>').join("")+'</table></div>').join("")+
        '<p class="small mut" style="margin-top:8px">القوائم المالية: ستظهر روابط تظليل البنود بعد تجربتك لهذه المرحلة.</p></div>';
    }
    $("#erpmain").innerHTML=h;
    if($("#bprint"))$("#bprint").onclick=()=>bPrintDoc(K,d,url);
    document.querySelectorAll("[data-next]").forEach(b=>b.onclick=()=>{E.bsrc={kind:b.dataset.next,src:+id,party:d.amounts&&d.amounts.party_id};location.hash="#/erp/bd/"+b.dataset.next+"/new"});
    if($("#bc"))$("#bc").onclick=async()=>{const b=$("#bc");if(!b.dataset.s){b.dataset.s=1;b.textContent="اضغط مرة أخرى لتأكيد الإلغاء";return}
      if(b.disabled)return;b.disabled=true;const dt=$("#bcd").value.trim();try{await API.req("POST",API.co("/docs/"+k+"/"+id+"/cancel"),dt?{date:dt}:{});bView(k,id)}catch(x){b.disabled=false;$("#bm").innerHTML=errBox(x)}};
  }catch(e){$("#erpmain").innerHTML='<h2>'+K.ar+'</h2>'+errBox(e)}
}

/* ---- النموذج ---- */
let BF=null;
async function bForm(k){
  const K=BK[k];bLoading(K.ar+" جديد");
  try{
    await bMaster();
    const pre=E.bsrc&&E.bsrc.kind===k?E.bsrc:null;E.bsrc=null;
    BF={k,date:sysDate(),memo:"",party:"",tax:BM.dtax,method:"bank",mode:K.src?"src":"direct",src:pre?String(pre.src):"",lines:[{item:"",qty:"",rate:"",wh:"w0"}],exp:[{account:"",amount:""}],srcDocs:[],srcLines:[],open:[],invs:[]};
    if(K.t==="pay"&&pre){const p=BM.parties.find(x=>x.id===pre.party);if(p)BF.party=p.code}
    if(K.src)BF.srcDocs=(await API.req("GET",API.co("/docs/"+K.src))).rows.filter(x=>x.status==="submitted");
    if(BF.src)await bLoadSrc();
    if(K.t==="pay"&&BF.party)await bLoadInvs(pre&&pre.src);
    bDraw();
  }catch(e){$("#erpmain").innerHTML='<h2>'+K.ar+'</h2>'+errBox(e)}
}
async function bLoadSrc(){
  const K=BK[BF.k];BF.srcLines=[];if(!BF.src)return;
  const d=await API.req("GET",API.co("/docs/"+K.src+"/"+BF.src));
  let rem={};if(K.st){const s=await API.req("GET",API.co("/reports/"+K.st));s[K.sg].forEach(r=>rem[r.line_id]=+r.remaining)}
  BF.srcParty=d.amounts&&d.amounts.party_id;
  BF.srcLines=d.lines.map(l=>({id:l.id,item:l.item_id,max:K.st?rem[l.id]||0:qd(l.qty),rate:mi(l.unit_minor),wh:l.warehouse_id,qty:K.st?String(rem[l.id]||0):"",nrate:"",nwh:K.t==="move"?"w0":""})).filter(l=>!K.st||l.max>0);
}
async function bLoadInvs(only){
  const K=BK[BF.k];const p=BM.parties.find(x=>x.code===BF.party);BF.invs=[];BF.open=[];if(!p)return;
  const [lst,st]=await Promise.all([API.req("GET",API.co("/docs/"+K.inv)),API.req("GET",API.co("/reports/"+K.st))]);
  const out={};st.invoices.forEach(r=>out[r.doc_no]=+r.outstanding);
  BF.invs=lst.rows.filter(x=>x.status==="submitted"&&x.party_id===p.id&&out[x.doc_no]>0).map(x=>({id:x.id,no:x.doc_no,date:x.doc_date,out:out[x.doc_no],amt:only&&x.id===only?String(out[x.doc_no]):""}));
  if(BF.k==="receipt-vouchers"){const ar=await API.req("GET",API.co("/reports/ar-reconciliation"));const r=ar.rows.find(x=>x.customer===BF.party);if(r&&+r.opening_outstanding>0)BF.open=[{out:+r.opening_outstanding,amt:""}]}
}
function bDraw(){
  const K=BK[BF.k],pf=K.p==="c"?"العميل":"المورد";
  const parties=BM.parties.filter(x=>x.kind===(K.p==="c"?"customer":"supplier")).map(x=>[x.code,x.name]);
  const items=BM.items.map(x=>[x.code,x.code+" — "+x.name]),whs=BM.whs.map(x=>[x.code,x.name]);
  let h='<div class="dpage" data-dc="'+docColor()+'"><div class="row sp"><h2>'+K.ar+' جديد <span class="chip gold">الخادم</span></h2><a class="btn" href="#/erp/bd/'+BF.k+'">القائمة</a></div><div style="margin-top:10px">'+fPick()+'</div><div class="fdoc" style="margin-top:12px">'+
   (bCase()?'<p class="small mut">سيُربط المستند بملف الحالة '+esc(bCase())+' لفحص عملك.</p>':'');
  let n=0;const S=(t,b,hint)=>fSec(++n,t,b,hint);
  let f1='<div class="fld"><label for="bf-date">التاريخ</label><input id="bf-date" dir="ltr" value="'+esc(BF.date)+'"></div>';
  const needParty=K.t==="order"||K.t==="pay"||(K.t==="move"&&BF.mode==="direct")||(K.t==="inv"&&BF.mode==="expense");
  if(needParty)f1='<div class="fld"><label for="bf-party">'+pf+'</label>'+bSel("bf-party",parties,BF.party,"اختر")+'</div>'+f1;
  if(K.t==="pay")f1+='<div class="fld"><label for="bf-method">طريقة السداد</label>'+bSel("bf-method",[["bank","بالبنك"],["cash","نقدًا"]],BF.method)+'</div>';
  f1+='<div class="fld wide"><label for="bf-memo">البيان</label><input id="bf-memo" value="'+esc(BF.memo)+'"></div>';
  if(K.t==="move"||K.exp){const ms=[["src",K.t==="move"?"من "+BK[K.src].ar:"من الاستلام"],[K.exp?"expense":"direct",K.exp?"فاتورة مصروفات (بلا استلام)":"مباشر بلا أمر"]];
    f1+='<div class="fld wide"><label>طريقة الإنشاء</label><div class="row">'+ms.map(m=>'<label class="row small"><input type="radio" name="bf-mode" value="'+m[0]+'"'+(BF.mode===m[0]?" checked":"")+'> '+m[1]+'</label>').join("")+'</div></div>'}
  h+=S(needParty?"بيانات "+pf:"بيانات المستند",fGrid(f1),"البيانات الأساسية");
  if(K.src&&BF.mode==="src"){
    h+=S("المستند المصدر ("+BK[K.src].ar+")",fGrid('<div class="fld wide"><label for="bf-src">'+BK[K.src].ar+'</label>'+bSel("bf-src",BF.srcDocs.map(x=>[x.id,x.doc_no+" · "+x.doc_date+" · "+bParty(x.party_id)]),BF.src,"اختر المستند")+'</div>'));
    let sb=BF.src&&BF.srcLines.length?'<div class="row" style="margin-bottom:10px"><button class="btn small" id="bf-fill" type="button">تعبئة كل السطور بالمتبقي</button><button class="btn small" id="bf-clear" type="button">تفريغ الكميات</button></div>':'';
    if(BF.src)sb+=BF.srcLines.length?'<div class="tblw"><table class="tbl"><tr><th>الصنف</th><th class="n">'+(K.st?"المتبقي":"الكمية الأصلية")+'</th><th>الكمية</th>'+(K.t==="inv"?'<th>السعر (فارغ = '+(K.p==="c"?"سعر الأمر":"سعر الاستلام")+')</th>':'')+(K.t==="move"?'<th>المستودع</th>':K.t==="ret"&&K.p==="c"?'<th>مستودع الإرجاع</th>':'')+'</tr>'+
      BF.srcLines.map((l,i)=>'<tr><td>'+esc(bItem(l.item))+'</td><td class="n">'+l.max+'</td><td><input class="bf-q" data-i="'+i+'" dir="ltr" value="'+esc(l.qty)+'" style="width:100px"> <button class="btn small bf-all1" type="button" data-i="'+i+'" title="كل المتبقي">الكل</button></td>'+(K.t==="inv"?'<td><input class="bf-r" data-i="'+i+'" dir="ltr" placeholder="'+fmt(l.rate)+'" value="'+esc(l.nrate)+'" style="width:100px"></td>':'')+
        (K.t==="move"||(K.t==="ret"&&K.p==="c")?'<td><select class="bf-w" data-i="'+i+'">'+(K.t==="ret"?'<option value="">المستودع الأصلي</option>':'')+whs.map(w=>'<option value="'+w[0]+'"'+(w[0]===l.nwh?" selected":"")+'>'+esc(w[1])+'</option>').join("")+'</select></td>':'')+'</tr>').join("")+'</table></div>':'<div class="msg">لا يوجد متبقٍ في هذا المستند.</div>';
    if(BF.src)h+=S("الأصناف والكميات",sb);
  }
  if(K.t==="order"||(K.t==="move"&&BF.mode==="direct")){
    h+=S("الأصناف",'<div class="tblw"><table class="tbl"><tr><th>الصنف</th><th>الكمية</th><th>السعر</th>'+(K.t==="move"?'<th>المستودع</th>':'')+'<th></th></tr>'+BF.lines.map((l,i)=>'<tr><td><select class="bl-i" data-i="'+i+'"><option value="">اختر</option>'+items.map(o=>'<option value="'+o[0]+'"'+(o[0]===l.item?" selected":"")+'>'+esc(o[1])+'</option>').join("")+'</select></td><td><input class="bl-q" data-i="'+i+'" dir="ltr" value="'+esc(l.qty)+'" style="width:90px"></td><td><input class="bl-r" data-i="'+i+'" dir="ltr" value="'+esc(l.rate)+'" style="width:90px"></td>'+(K.t==="move"?'<td><select class="bl-w" data-i="'+i+'">'+whs.map(w=>'<option value="'+w[0]+'"'+(w[0]===l.wh?" selected":"")+'>'+esc(w[1])+'</option>').join("")+'</select></td>':'')+'<td>'+(BF.lines.length>1?'<button class="btn small bl-x" type="button" data-i="'+i+'" aria-label="حذف السطر" title="حذف السطر">✕</button>':'')+'</td></tr>').join("")+'</table></div><button class="btn small" id="bf-add" type="button">+ سطر</button>');
  }
  if(K.t==="inv"&&BF.mode==="expense")h+=S("سطور المصروف",'<div class="tblw"><table class="tbl"><tr><th>حساب المصروف</th><th>المبلغ قبل الضريبة</th><th></th></tr>'+BF.exp.map((l,i)=>'<tr><td><input class="be-a" data-i="'+i+'" dir="ltr" placeholder="مثل 5450" value="'+esc(l.account)+'" style="width:110px"></td><td><input class="be-m" data-i="'+i+'" dir="ltr" value="'+esc(l.amount)+'" style="width:110px"></td><td>'+(BF.exp.length>1?'<button class="btn small be-x" type="button" data-i="'+i+'" aria-label="حذف السطر" title="حذف السطر">✕</button>':'')+'</td></tr>').join("")+'</table></div><button class="btn small" id="bf-eadd" type="button">+ سطر</button>');
  if(K.t==="pay"&&BF.party){
    const rows=BF.open.map((o,i)=>'<tr><td>الرصيد الافتتاحي</td><td>—</td><td class="n">'+fmt(o.out)+'</td><td><input class="bp-o" data-i="'+i+'" dir="ltr" value="'+esc(o.amt)+'" style="width:110px"></td></tr>').join("")+
      BF.invs.map((v,i)=>'<tr><td>'+esc(v.no)+'</td><td>'+v.date+'</td><td class="n">'+fmt(v.out)+'</td><td><input class="bp-a" data-i="'+i+'" dir="ltr" value="'+esc(v.amt)+'" style="width:110px"> <button class="btn small bp-all" data-i="'+i+'">الكل</button></td></tr>').join("");
    h+=S("الفواتير المستحقة",rows?'<div class="tblw"><table class="tbl"><tr><th>الفاتورة</th><th>التاريخ</th><th class="n">المتبقي</th><th>المخصص من هذا السند</th></tr>'+rows+'</table></div>':'<div class="msg">لا توجد أرصدة مستحقة لهذا الطرف.</div>',"وزّع مبلغ السند على الفواتير");
  }
  if(K.t==="order"||K.t==="inv")h+=S("الضريبة",fGrid('<div class="fld"><label for="bf-tax">الضريبة</label>'+bSel("bf-tax",BM.tax.map(x=>[x.code,x.name+" ("+x.rate+"%)"]),BF.tax)+'</div>'),"تُحسب في الخادم عند الاعتماد");
  h+='<div class="fm-bar"><button class="btn pri" id="bf-go" type="button">اعتماد وترحيل في الخادم</button><span class="small mut" id="bf-sum"></span><span class="small mut hide-sm">Ctrl+Enter للاعتماد</span></div><div id="bf-msg" style="margin-top:10px" role="alert"></div></div></div>';
  $("#erpmain").innerHTML=h;fPickWire();bWire();
  if(!BF.fd){BF.fd=1;const f=$("#bf-party")||$("#bf-date");if(f)f.focus()}
}
function bRead(){
  const v=id=>$(id)?$(id).value.trim():undefined;
  BF.date=v("#bf-date")||BF.date;BF.memo=v("#bf-memo")||"";if($("#bf-party"))BF.party=v("#bf-party");if($("#bf-tax"))BF.tax=v("#bf-tax");if($("#bf-method"))BF.method=v("#bf-method");
  const all=(c,f)=>document.querySelectorAll(c).forEach(e=>f(+e.dataset.i,e.value.trim()));
  all(".bf-q",(i,x)=>BF.srcLines[i].qty=x);all(".bf-r",(i,x)=>BF.srcLines[i].nrate=x);all(".bf-w",(i,x)=>BF.srcLines[i].nwh=x);
  all(".bl-i",(i,x)=>BF.lines[i].item=x);all(".bl-q",(i,x)=>BF.lines[i].qty=x);all(".bl-r",(i,x)=>BF.lines[i].rate=x);all(".bl-w",(i,x)=>BF.lines[i].wh=x);
  all(".be-a",(i,x)=>BF.exp[i].account=x);all(".be-m",(i,x)=>BF.exp[i].amount=x);
  all(".bp-a",(i,x)=>BF.invs[i].amt=x);all(".bp-o",(i,x)=>BF.open[i].amt=x);
}
function bWire(){
  const re=async f=>{bRead();try{await f()}catch(e){$("#bf-msg").innerHTML=errBox(e);return}bDraw()};
  if($("#bf-src"))$("#bf-src").onchange=()=>re(async()=>{BF.src=$("#bf-src").value;await bLoadSrc()});
  if($("#bf-party")&&BK[BF.k].t==="pay")$("#bf-party").onchange=()=>re(()=>bLoadInvs());
  document.querySelectorAll('input[name="bf-mode"]').forEach(r=>r.onchange=()=>re(async()=>{BF.mode=r.value}));
  if($("#bf-add"))$("#bf-add").onclick=()=>re(async()=>{BF.lines.push({item:"",qty:"",rate:"",wh:"w0"})});
  if($("#bf-eadd"))$("#bf-eadd").onclick=()=>re(async()=>{BF.exp.push({account:"",amount:""})});
  document.querySelectorAll(".bp-all").forEach(b=>b.onclick=()=>re(async()=>{BF.invs[+b.dataset.i].amt=String(BF.invs[+b.dataset.i].out)}));
  document.querySelectorAll(".bl-x").forEach(b=>b.onclick=()=>re(async()=>{BF.lines.splice(+b.dataset.i,1)}));
  document.querySelectorAll(".be-x").forEach(b=>b.onclick=()=>re(async()=>{BF.exp.splice(+b.dataset.i,1)}));
  document.querySelectorAll(".bf-all1").forEach(b=>b.onclick=()=>re(async()=>{BF.srcLines[+b.dataset.i].qty=String(BF.srcLines[+b.dataset.i].max)}));
  if($("#bf-fill"))$("#bf-fill").onclick=()=>re(async()=>{BF.srcLines.forEach(l=>l.qty=String(l.max))});
  if($("#bf-clear"))$("#bf-clear").onclick=()=>re(async()=>{BF.srcLines.forEach(l=>l.qty="")});
  $("#bf-go").onclick=bSubmit;
  const sum=()=>{const e=$("#bf-sum");if(!e)return;const n=[...document.querySelectorAll(".bl-q,.bf-q")].filter(x=>x.value.trim()).length+[...document.querySelectorAll(".be-m,.bp-a,.bp-o")].filter(x=>x.value.trim()).length;e.textContent=n?"سطور معبأة: "+n:""};
  $("#erpmain").oninput=sum;sum();
  $("#erpmain").onkeydown=e=>{if((e.ctrlKey||e.metaKey)&&e.key==="Enter"&&$("#bf-go")){e.preventDefault();bSubmit()}};
}
/* فحص خفيف قبل الإرسال لمنع الإرسال الفارغ فقط؛ الخادم هو الحَكَم في كل قاعدة محاسبية */
function bPre(b,K,pf){
  const bad=(sel,msg)=>{const e=document.querySelector(sel);if(e){e.setAttribute("aria-invalid","true");e.focus()}return msg};
  document.querySelectorAll("#erpmain [aria-invalid]").forEach(x=>x.removeAttribute("aria-invalid"));
  const pk=K.p==="c"?"customer":"supplier",needP=K.t==="order"||K.t==="pay"||(K.t==="move"&&BF.mode==="direct")||(K.t==="inv"&&BF.mode==="expense");
  if(needP&&!(b[pk]||b.supplier))return bad("#bf-party","اختر "+pf+" أولًا.");
  if(b.lines&&!b.lines.length)return bad(K.t==="order"||BF.mode==="direct"?".bl-i":".bf-q",K.t==="order"||BF.mode==="direct"?"أضف سطرًا واحدًا على الأقل باختيار صنف.":"أدخل كمية لسطر واحد على الأقل.");
  if(b.lines&&(K.t==="order"||BF.mode==="direct")){const i=b.lines.findIndex(l=>!String(l.qty||"").trim());if(i>=0)return bad('.bl-q[data-i="'+BF.lines.findIndex(l=>l.item===b.lines[i].item&&!String(l.qty||"").trim())+'"]',"أدخل الكمية لكل صنف مختار.")}
  if(b.allocations&&!b.allocations.length)return bad(".bp-a,.bp-o","وزّع مبلغًا على فاتورة واحدة على الأقل.");
  return null;
}
async function bSubmit(){
  if(BF.busy)return;                       // منع التكرار: لا يُرسل المستند مرتين بنقرتين
  bRead();const K=BK[BF.k],b={date:BF.date,memo:BF.memo||undefined,case:bCase()};
  const pk=K.p==="c"?"customer":"supplier";
  if(K.t==="order"){b[pk]=BF.party;b.tax_code=BF.tax;b.lines=BF.lines.filter(l=>l.item).map(l=>({item:l.item,qty:l.qty,rate:l.rate}))}
  else if(K.t==="pay"){b[pk]=BF.party;b.method=BF.method;b.allocations=BF.open.filter(o=>o.amt).map(o=>({opening:true,amount:o.amt})).concat(BF.invs.filter(v=>v.amt).map(v=>({invoice_id:v.id,amount:v.amt})))}
  else if(BF.mode==="direct"){b[pk]=BF.party;b.lines=BF.lines.filter(l=>l.item).map(l=>({item:l.item,qty:l.qty,rate:l.rate,warehouse:l.wh}))}
  else if(BF.mode==="expense"){b.supplier=BF.party;b.tax_code=BF.tax;b.lines=BF.exp.filter(l=>l.account).map(l=>({account:l.account,amount:l.amount}))}
  else{
    if(K.t==="inv")b.tax_code=BF.tax;
    b.lines=BF.srcLines.filter(l=>l.qty&&+l.qty>0).map(l=>{const x={qty:l.qty};x[K.sk]=l.id;if(l.nrate)x.rate=l.nrate;if(l.nwh)x.warehouse=l.nwh;return x});
  }
  const pre=bPre(b,K,K.p==="c"?"العميل":"المورد");if(pre){$("#bf-msg").innerHTML='<div class="msg bad" id="bf-pre">'+esc(pre)+'</div>';return}
  BF.busy=true;$("#bf-go").disabled=true;$("#bf-msg").innerHTML='<p class="mut small">جارٍ الترحيل في الخادم…</p>';
  try{const d=await API.req("POST",API.co("/docs/"+BF.k),b);location.hash="#/erp/bd/"+BF.k+"/"+d.id}catch(e){BF.busy=false;if($("#bf-go"))$("#bf-go").disabled=false;$("#bf-msg").innerHTML=errBox(e)}
}

/* ---- التحويل المخزني ورصيد المخزون والمطابقات ---- */
async function bTransfer(id){
  bLoading("التحويلات المخزنية");
  try{
    await bMaster();const items=BM.items.map(x=>[x.code,x.code+" — "+x.name]),whs=BM.whs.map(x=>[x.code,x.name]);
    if(id==="new"){
      $("#erpmain").innerHTML='<h2>تحويل مخزني جديد <span class="chip gold">الخادم</span></h2><div class="card" style="margin-top:12px">'+(bCase()?'<p class="small mut">سيُربط بملف الحالة '+esc(bCase())+'.</p>':'')+
        '<div class="grid g2"><div class="fld"><label for="bt-date">التاريخ</label><input id="bt-date" dir="ltr" value="'+esc(sysDate())+'"></div><div class="fld"><label for="bt-item">الصنف</label>'+bSel("bt-item",items,"","اختر")+'</div>'+
        '<div class="fld"><label for="bt-from">من</label>'+bSel("bt-from",whs,"w0")+'</div><div class="fld"><label for="bt-to">إلى</label>'+bSel("bt-to",whs,"w1")+'</div><div class="fld"><label for="bt-qty">الكمية</label><input id="bt-qty" dir="ltr"></div></div>'+
        '<div class="row"><button class="btn pri" id="bt-go">اعتماد وترحيل في الخادم</button></div><div id="bt-msg" style="margin-top:10px"></div></div>';
      $("#bt-go").onclick=async()=>{const g=$("#bt-go");if(g.disabled)return;g.disabled=true;try{const d=await API.req("POST",API.co("/stock-entries"),{type:"transfer",date:$("#bt-date").value.trim(),case:bCase(),lines:[{item:$("#bt-item").value,qty:$("#bt-qty").value.trim(),from:$("#bt-from").value,to:$("#bt-to").value}]});location.hash="#/erp/bd/transfer/"+d.id}catch(e){g.disabled=false;$("#bt-msg").innerHTML=errBox(e)}};
      return;
    }
    if(id){
      const d=await API.req("GET",API.co("/stock-entries/"+id));
      $("#erpmain").innerHTML='<div class="row sp"><h2>تحويل '+esc(d.doc_no)+' <span class="chip gold">الخادم</span></h2><a class="btn" href="#/erp/bd/transfer">القائمة</a></div><div class="card" style="margin-top:12px"><p>'+d.doc_date+' · '+bTag(d.status)+'</p><ul>'+
        (d.data.lines||[]).map(l=>'<li>'+esc(l.item)+': '+esc(l.qty)+' من '+esc(l.from)+' إلى '+esc(l.to)+'</li>').join("")+'</ul>'+(d.journal_entry_id?'<p class="small"><a href="#/erp/journal-entry/'+d.journal_entry_id+'">القيد</a></p>':'<p class="small mut">لا قيد (المستودعان على حساب المخزون نفسه).</p>')+
        (d.status==="submitted"?'<div class="row"><input id="bcd" dir="ltr" placeholder="تاريخ الإلغاء (اختياري)" style="width:170px"><button class="btn" id="bc">إلغاء</button></div>':'')+'<div id="bm" style="margin-top:10px"></div></div>';
      if($("#bc"))$("#bc").onclick=async()=>{const b=$("#bc");if(!b.dataset.s){b.dataset.s=1;b.textContent="اضغط مرة أخرى لتأكيد الإلغاء";return}if(b.disabled)return;b.disabled=true;const dt=$("#bcd").value.trim();try{await API.req("POST",API.co("/stock-entries/"+id),dt?{date:dt}:{});(location.hash.includes("/count/")?bCount:bTransfer)(id)}catch(x){b.disabled=false;$("#bm").innerHTML=errBox(x)}};
      return;
    }
    const r=await API.req("GET",API.co("/stock-entries"));
    $("#erpmain").innerHTML='<div class="row sp"><h2>التحويلات المخزنية <span class="chip gold">الخادم</span></h2><a class="btn pri" href="#/erp/bd/transfer/new">+ جديد</a></div><div class="card" style="margin-top:12px"><table class="tbl"><tr><th>الرقم</th><th>التاريخ</th><th>الحالة</th></tr>'+
      (r.rows.filter(x=>x.doc_type==="stock-transfer").reverse().map(x=>'<tr><td><a href="#/erp/bd/transfer/'+x.id+'">'+esc(x.doc_no)+'</a></td><td>'+x.doc_date+'</td><td>'+bTag(x.status)+'</td></tr>').join("")||'<tr><td colspan="3" class="mut">لا توجد تحويلات بعد.</td></tr>')+'</table></div>';
  }catch(e){$("#erpmain").innerHTML='<h2>التحويلات المخزنية</h2>'+errBox(e)}
}
async function bStock(){
  bLoading("رصيد المخزون");
  try{const r=await API.req("GET",API.co("/reports/stock-balance"));
    $("#erpmain").innerHTML='<h2>رصيد المخزون <span class="chip gold">الخادم</span></h2><div class="card" style="margin-top:12px"><div class="tblw"><table class="tbl"><tr><th>المستودع</th><th>الصنف</th><th class="n">الكمية</th><th class="n">القيمة</th><th class="n">متوسط التكلفة</th></tr>'+
      r.rows.map(x=>'<tr><td>'+esc(x.warehouse_name)+'</td><td>'+esc(x.item+" — "+x.item_name)+'</td><td class="n">'+(+x.qty)+'</td><td class="n">'+money(x.value)+'</td><td class="n">'+(x.avg_cost?money(x.avg_cost):"—")+'</td></tr>').join("")+'</table></div></div>';
  }catch(e){$("#erpmain").innerHTML='<h2>رصيد المخزون</h2>'+errBox(e)}
}
async function bChecks(){
  bLoading("المطابقات");
  const L=[["stock-reconciliation","المخزون مع الأستاذ"],["grni-reconciliation","بضاعة مستلمة غير مفوترة"],["ap-reconciliation","الموردون"],["cogs-reconciliation","تكلفة المبيعات"],["ar-reconciliation","العملاء"],["opening-reconciliation","الأرصدة الافتتاحية"]];
  try{const rs=await Promise.all(L.map(x=>API.req("GET",API.co("/reports/"+x[0]))));const cs=await API.req("GET",API.co("/reports/consistency"));
    const okN=L.filter((x,i)=>x[0]==="opening-reconciliation"?rs[i].posting_ok:rs[i].ok).length+cs.checks.filter(c=>c.ok).length,allN=L.length+cs.checks.length;
    $("#erpmain").innerHTML='<h2>المطابقات <span class="chip gold">الخادم</span></h2><div class="row sp" style="margin-top:10px"><span class="chip '+(okN===allN?"ok":"bad")+' chip big" id="ck-sum">'+okN+' من '+allN+' فحصًا مطابق</span><label class="row small"><input type="checkbox" id="ck-bad"> عرض غير المطابق فقط</label></div><div class="card" style="margin-top:12px"><table class="tbl" id="ck-t1"><tr><th>المطابقة</th><th>النتيجة</th><th>الملاحظات</th></tr>'+
      L.map((x,i)=>{const r=rs[i];const ok=x[0]==="opening-reconciliation"?r.posting_ok:r.ok;return'<tr data-ok="'+(ok?1:0)+'"><td>'+x[1]+'</td><td>'+(ok?'<span class="chip ok">مطابق</span>':'<span class="chip bad">غير مطابق</span>')+(x[0]==="opening-reconciliation"&&!r.approved?' <span class="chip bad">غير معتمد</span>':'')+'</td><td class="small">'+esc((x[0]==="opening-reconciliation"?r.approval_issues:r.issues||[]).join("؛ "))+'</td></tr>'}).join("")+'</table></div>'+
      '<div class="card" style="margin-top:12px"><h3>تناسق التقارير (مصدر واحد) '+(cs.ok?'<span class="chip ok" id="cs-ok">متناسق</span>':'<span class="chip bad" id="cs-ok">غير متناسق</span>')+'</h3><table class="tbl" style="margin-top:8px"><tr><th>الفحص</th><th>النتيجة</th><th>القيم</th></tr>'+
      cs.checks.map(c=>'<tr data-ok="'+(c.ok?1:0)+'"><td class="small">'+esc(c.check)+'</td><td>'+(c.ok?'<span class="chip ok">✓</span>':'<span class="chip bad">✗</span>')+'</td><td class="small">'+esc(Object.entries(c).filter(([k])=>!["check","ok","issues"].includes(k)).map(([k,v])=>k+": "+v).join(" · "))+'</td></tr>').join("")+'</table></div>';
    $("#ck-bad").onchange=e=>document.querySelectorAll("#erpmain tr[data-ok]").forEach(r=>r.hidden=e.target.checked&&r.dataset.ok==="1");
  }catch(e){$("#erpmain").innerHTML='<h2>المطابقات</h2>'+errBox(e)}
}

/* ---- فحص يوم الحالة على الخادم ---- */
async function bCheckDay(d){
  $("#cres").innerHTML='<p class="mut small">جارٍ الفحص في الخادم…</p>';
  try{
    const r=await API.req("GET",API.co("/day-check/"+d.id));
    E.res={tasks:r.tasks.map(t=>({ok:t.ok,opt:t.optional,msgs:t.msgs})),ok:r.ok,glOk:r.gl_ok,gh:r.gl_messages,server:true};
    if(r.ok){eP().done[d.id]=1;saveP()}
    drawPanel();
    let x="";
    if(r.valuation_differences.length)x+='<div class="msg small">'+esc(r.valuation_note)+'<ul>'+r.valuation_differences.map(v=>'<li>'+v.account+': الحالة '+fmt(+v.expected_case)+' والخادم '+fmt(+v.backend)+'</li>').join("")+'</ul></div>';
    if(!r.approved)x+='<div class="msg small">أرقام هذه الحالة ('+esc(r.unapproved_case_codes.join("، "))+') مفترضة وغير معتمدة بعد.</div>';
    $("#cres").insertAdjacentHTML("beforeend",'<p class="small mut">فُحص في الخادم.</p>'+x);
  }catch(e){$("#cres").innerHTML=errBox(e)}
}

/* ---- الجرد والتسويات ---- */
async function bCount(id){
  bLoading("الجرد والتسويات");
  try{
    await bMaster();const whs=BM.whs.map(x=>[x.code,x.name]);
    if(id==="new"){
      const w0=(BF&&BF.cw)||"w0";const bal=await API.req("GET",API.co("/reports/stock-balance?warehouse="+encodeURIComponent(w0)));
      const cur={};bal.rows.forEach(r=>cur[r.item]=r);
      $("#erpmain").innerHTML='<h2>جرد وتسوية جديدة <span class="chip gold">الخادم</span></h2><div class="card" style="margin-top:12px">'+(bCase()?'<p class="small mut">سيُربط بملف الحالة '+esc(bCase())+'.</p>':'')+
        '<p class="small mut">أدخل الكمية المعدودة فعليًا؛ الفرق عن رصيد النظام يُرحَّل عجزًا أو زيادة بالمتوسط المرجح. السعر مطلوب فقط لصنف بلا رصيد.</p>'+
        '<div class="grid g2"><div class="fld"><label for="bk-date">التاريخ</label><input id="bk-date" dir="ltr" value="'+esc(sysDate())+'"></div><div class="fld"><label for="bk-wh">المستودع</label>'+bSel("bk-wh",whs,w0)+'</div></div>'+
        '<div class="row" style="gap:8px;margin:8px 0;flex-wrap:wrap"><input type="text" id="bk-q" class="q" placeholder="ابحث عن صنف…" style="max-width:220px"><button class="btn small" id="bk-fill" type="button">تعبئة الفارغ برصيد النظام</button><span class="small mut" id="bk-n"></span></div><div class="tblw"><table class="tbl" id="bk-t"><tr><th>الصنف</th><th class="n">رصيد النظام</th><th>المعدود</th><th class="n">الفرق (معاينة)</th><th>سعر الوحدة (لصنف بلا رصيد)</th></tr>'+
        BM.items.map(it=>{const c=cur[it.code];return'<tr class="bk-r0"><td>'+esc(it.code+" — "+it.name)+'</td><td class="n">'+(c?+c.qty:0)+'</td><td><input class="bk-c" data-item="'+esc(it.code)+'" data-sys="'+(c?+c.qty:0)+'" dir="ltr" style="width:100px"></td><td class="n bk-d mut">—</td><td>'+(c&&+c.qty>0?'<span class="mut small">بالمتوسط</span>':'<input class="bk-r" data-item="'+esc(it.code)+'" dir="ltr" style="width:100px">')+'</td></tr>'}).join("")+'</table></div>'+
        '<div class="fm-bar"><button class="btn pri" id="bk-go" type="button">اعتماد الجرد وترحيل الفروق</button><span class="small mut hide-sm">Ctrl+Enter للاعتماد</span></div><div id="bk-msg" style="margin-top:10px" role="alert"></div></div>';
      const bkUp=()=>{let n=0;document.querySelectorAll(".bk-c").forEach(e=>{const v=e.value.trim(),d=e.closest("tr").querySelector(".bk-d");
        if(v===""||isNaN(+v)){d.textContent="—";d.className="n bk-d mut"}else{n++;const x=+(+v-+e.dataset.sys).toFixed(3);d.textContent=(x>0?"+":"")+x;d.className="n bk-d "+(x===0?"mut":x<0?"bad":"ok")}});
        $("#bk-n").textContent=n?"أُدخل "+n+" صنف":""};
      $("#bk-t").addEventListener("input",bkUp);
      $("#bk-q").oninput=e=>{const q=e.target.value.trim();document.querySelectorAll("#bk-t tr.bk-r0").forEach(r=>r.hidden=!!q&&!r.firstChild.textContent.includes(q))};
      $("#bk-fill").onclick=()=>{document.querySelectorAll(".bk-c").forEach(e=>{if(e.value.trim()==="")e.value=e.dataset.sys});bkUp()};
      $("#erpmain").onkeydown=e=>{if((e.ctrlKey||e.metaKey)&&e.key==="Enter"&&$("#bk-go")){e.preventDefault();$("#bk-go").click()}};
      $("#bk-wh").onchange=()=>{BF=BF||{};BF.cw=$("#bk-wh").value;bCount("new")};
      $("#bk-go").onclick=async()=>{const g=$("#bk-go");if(g.disabled)return;
        const w=$("#bk-wh").value,rates={};document.querySelectorAll(".bk-r").forEach(e=>{if(e.value.trim())rates[e.dataset.item]=e.value.trim()});
        const lines=[...document.querySelectorAll(".bk-c")].filter(e=>e.value.trim()!=="").map(e=>Object.assign({item:e.dataset.item,warehouse:w,counted:e.value.trim()},rates[e.dataset.item]?{rate:rates[e.dataset.item]}:{}));
        if(!lines.length){$("#bk-msg").innerHTML=errBox("أدخل الكمية المعدودة لصنف واحد على الأقل");return}
        g.disabled=true;try{const d=await API.req("POST",API.co("/stock-entries"),{type:"adjustment",date:$("#bk-date").value.trim(),case:bCase(),lines});location.hash="#/erp/bd/count/"+d.id}catch(e){g.disabled=false;$("#bk-msg").innerHTML=errBox(e)}};
      return;
    }
    if(id){
      const d=await API.req("GET",API.co("/stock-entries/"+id));
      $("#erpmain").innerHTML='<div class="row sp"><h2>جرد '+esc(d.doc_no)+' <span class="chip gold">الخادم</span></h2><a class="btn" href="#/erp/bd/count">القائمة</a></div><div class="card" style="margin-top:12px"><p>'+d.doc_date+' · '+bTag(d.status)+'</p><ul>'+
        (d.data.lines||[]).map(l=>'<li>'+esc(l.item)+' في '+esc(l.warehouse)+': المعدود '+esc(l.counted)+'</li>').join("")+'</ul>'+(d.journal_entry_id?'<p class="small"><a href="#/erp/journal-entry/'+d.journal_entry_id+'">قيد الفروق</a></p>':'<p class="small mut">لا فروق، فلا قيد.</p>')+
        (d.status==="submitted"?'<div class="row"><input id="bcd" dir="ltr" placeholder="تاريخ الإلغاء (اختياري)" style="width:170px"><button class="btn" id="bc">إلغاء</button></div>':'<p class="small mut">ملغى بتاريخ '+esc(d.cancelled_on||"")+'</p>')+'<div id="bm" style="margin-top:10px"></div></div>';
      if($("#bc"))$("#bc").onclick=async()=>{const b=$("#bc");if(!b.dataset.s){b.dataset.s=1;b.textContent="اضغط مرة أخرى لتأكيد الإلغاء";return}if(b.disabled)return;b.disabled=true;const dt=$("#bcd").value.trim();try{await API.req("POST",API.co("/stock-entries/"+id),dt?{date:dt}:{});bCount(id)}catch(x){b.disabled=false;$("#bm").innerHTML=errBox(x)}};
      return;
    }
    const r=await API.req("GET",API.co("/stock-entries"));
    $("#erpmain").innerHTML='<div class="row sp"><h2>الجرد والتسويات <span class="chip gold">الخادم</span></h2><a class="btn pri" href="#/erp/bd/count/new">+ جرد جديد</a></div><div class="card" style="margin-top:12px"><table class="tbl"><tr><th>الرقم</th><th>التاريخ</th><th>الحالة</th></tr>'+
      (r.rows.filter(x=>x.doc_type==="stock-adjustment").reverse().map(x=>'<tr><td><a href="#/erp/bd/count/'+x.id+'">'+esc(x.doc_no)+'</a></td><td>'+x.doc_date+'</td><td>'+bTag(x.status)+'</td></tr>').join("")||'<tr><td colspan="3" class="mut">لا يوجد جرد بعد.</td></tr>')+'</table></div>';
  }catch(e){$("#erpmain").innerHTML='<h2>الجرد والتسويات</h2>'+errBox(e)}
}
async function bMoves(){
  bLoading("حركة المخزون");
  try{await bMaster();const r=await API.req("GET",API.co("/reports/stock-movements"));
    const typ={opening:"افتتاحي",receipt:"استلام",delivery:"تسليم","sales-return":"مرتجع مبيعات","purchase-return":"مرتجع مشتريات","stock-transfer":"تحويل","stock-adjustment":"جرد"};
    $("#erpmain").innerHTML='<h2>حركة المخزون <span class="chip gold">الخادم</span></h2><div class="card" style="margin-top:12px"><div class="tblw"><table class="tbl"><tr><th>التاريخ</th><th>المستودع</th><th>الصنف</th><th>المستند</th><th class="n">الكمية</th><th class="n">القيمة</th><th class="n">رصيد الكمية</th><th class="n">رصيد القيمة</th></tr>'+
      r.rows.map(x=>'<tr><td>'+x.date+'</td><td>'+esc(x.warehouse)+'</td><td>'+esc(x.item)+'</td><td>'+esc((typ[x.type]||x.type)+" "+(x.doc_no||""))+(x.reversal?' <span class="chip bad">عكس إلغاء</span>':'')+'</td><td class="n">'+(+x.qty)+'</td><td class="n">'+money(x.value)+'</td><td class="n">'+(+x.bal_qty)+'</td><td class="n">'+money(x.bal_value)+'</td></tr>').join("")+'</table></div></div>';
  }catch(e){$("#erpmain").innerHTML='<h2>حركة المخزون</h2>'+errBox(e)}
}
async function bParties(){
  bLoading("أرصدة العملاء والموردين");
  try{const r=await API.req("GET",API.co("/reports/party-balances"));
    const tbl=(t,rows,tot)=>'<h3 style="margin-top:12px">'+t+'</h3><table class="tbl"><tr><th>الطرف</th><th class="n">الرصيد</th></tr>'+rows.map(x=>'<tr><td>'+esc(x.code+" — "+x.name)+'</td><td class="n">'+money(x.balance)+'</td></tr>').join("")+
      Object.entries(tot).map(([a,v])=>'<tr class="tot"><td>الإجمالي على '+a+' — '+esc(accName(a))+'</td><td class="n">'+money(v)+'</td></tr>').join("")+'</table>';
    $("#erpmain").innerHTML='<h2>أرصدة العملاء والموردين <span class="chip gold">الخادم</span></h2><div class="card" style="margin-top:12px"><p class="small mut">من سطور دفتر الأستاذ الموسومة بالطرف (الافتتاحي والمستندات، والإلغاء بقيوده العكسية).</p>'+
      tbl("العملاء (مدين)",r.customers,r.customer_totals_by_account)+tbl("الموردون (دائن)",r.suppliers,r.supplier_totals_by_account)+'</div>';
  }catch(e){$("#erpmain").innerHTML='<h2>أرصدة العملاء والموردين</h2>'+errBox(e)}
}

/* ---- البيانات الأساسية من الخادم بعدة طرق عرض (عرض فقط) ---- */
const bNum=s=>{const n=+s;return isNaN(n)?0:n};
async function bCoa(){
  bLoading("دليل الحسابات");
  try{
    const [a,tb]=await Promise.all([API.req("GET",API.co("/accounts")),API.req("GET",API.co("/reports/trial-balance?x=1")).catch(()=>null)]);
    const bal={};if(tb)tb.rows.forEach(r=>bal[r.account]=r.closing);
    const rows=a.rows.slice().sort((x,y)=>x.code>y.code?1:-1),byc=Object.fromEntries(rows.map(r=>[r.code,r]));
    /* عقد تجميع افتراضية للعرض الشجري فقط (أول رقم ثم أول رقمين) حين لا توجد حسابات أب فعلية بهذه الرموز؛ لا تُحفظ ولا تؤثر على أي رصيد */
    const vg=[],seen=new Set(rows.map(r=>r.code));
    rows.forEach(r=>{for(const n of [1,2]){const c=r.code.slice(0,n);if(c.length<r.code.length&&!seen.has(c)){seen.add(c);vg.push({code:c,name:"مجموعة "+c+(c.length===1?"":"…"),virt:true})}}});
    const trows=rows.concat(vg).sort((x,y)=>x.code>y.code?1:x.code<y.code?-1:0),codes=new Set(trows.map(r=>r.code));
    const parent=x=>{for(let n=x.code.length-1;n>0;n--){const p=x.code.slice(0,n);if(codes.has(p))return p}return null};
    const gsum={};if(tb)rows.forEach(r=>{const v=bNum(bal[r.code]);for(let n=1;n<r.code.length;n++){const p=r.code.slice(0,n);if(!byc[p])gsum[p]=(gsum[p]||0)+v}});
    const tag=x=>(x.is_control?' <span class="chip">رقابة</span>':'')+(x.unapproved?' <span class="chip gold">غير معتمد</span>':'');
    const has=!!tb;
    sysViews({id:"coa",title:"دليل الحسابات",mod:"الحسابات",badge:"الخادم",rows,treeRows:trows,key:x=>x.code,parent,label:x=>x.virt?'<span class="mut"><b class="n">'+esc(x.code)+'</b> — '+esc(x.name)+'</span>':'<b class="n">'+esc(x.code)+'</b> — '+esc(x.name)+tag(x),
      tcell:x=>x.virt?(has?'<span class="n" title="مجموع أرصدة الحسابات تحتها">'+fmt(gsum[x.code]||0)+'</span>':""):has&&bal[x.code]!==undefined?'<span class="n">'+money(bal[x.code])+'</span>':"",
      search:x=>x.code+" "+x.name,
      cols:[{h:"الرمز",f:x=>esc(x.code),s:x=>x.code},{h:"الحساب",f:x=>esc(x.name)+tag(x),t:x=>x.name,s:x=>x.name}].concat(has?[{h:"الرصيد (مدين +)",n:1,f:x=>bal[x.code]!==undefined?money(bal[x.code]):"",t:x=>bal[x.code]||"",s:x=>bNum(bal[x.code]),sum:x=>bNum(bal[x.code])}]:[]),
      card:x=>'<div class="mut small n">'+esc(x.code)+'</div><b>'+esc(x.name)+'</b><div>'+tag(x)+'</div>'+(has&&bal[x.code]!==undefined?'<div class="n vw-big">'+money(bal[x.code])+'</div>':""),
      group:x=>{const k=x.code.slice(0,1),r=byc[k];return{k,label:r?k+" — "+r.name:"المجموعة "+k}}});
  }catch(e){$("#erpmain").innerHTML='<h2>دليل الحسابات</h2>'+errBox(e)}
}
async function bPartiesV(kind){
  const ar=kind==="customer"?"العملاء":"الموردون";bLoading(ar);
  try{
    const [p,pb]=await Promise.all([API.req("GET",API.co("/parties")),API.req("GET",API.co("/reports/party-balances")).catch(()=>null)]);
    const bal={};if(pb)(pb[kind+"s"]||[]).forEach(r=>bal[r.code]=r.balance);const has=!!pb;
    const rows=p.rows.filter(x=>x.kind===kind);
    sysViews({id:"parties-"+kind,title:ar,mod:kind==="customer"?"المبيعات":"المشتريات",badge:"الخادم",rows,search:x=>x.code+" "+x.name+" "+(x.city||""),
      cols:[{h:"الرمز",f:x=>esc(x.code),s:x=>x.code},{h:"الاسم",f:x=>esc(x.name),t:x=>x.name,s:x=>x.name},{h:"المدينة",f:x=>esc(x.city||""),t:x=>x.city||"",s:x=>x.city||""}].concat(has?[{h:kind==="customer"?"الرصيد المستحق":"المستحق لهم",n:1,f:x=>money(bal[x.code]||0),t:x=>bal[x.code]||0,s:x=>bNum(bal[x.code]),sum:x=>bNum(bal[x.code])}]:[]),
      card:x=>'<div class="mut small">'+esc(x.code)+'</div><b>'+esc(x.name)+'</b><div class="mut small">'+esc(x.city||"")+'</div>'+(has?'<div class="n vw-big">'+money(bal[x.code]||0)+'</div>':""),
      group:x=>({k:x.city||"~",label:x.city||"بدون مدينة"})});
  }catch(e){$("#erpmain").innerHTML='<h2>'+ar+'</h2>'+errBox(e)}
}
async function bItemsV(){
  bLoading("الأصناف");
  try{
    const i=await API.req("GET",API.co("/items"));
    sysViews({id:"items",title:"الأصناف",mod:"المخزون",badge:"الخادم",rows:i.rows,search:x=>x.code+" "+x.name+" "+x.unit,
      cols:[{h:"الرمز",f:x=>esc(x.code),s:x=>x.code},{h:"الصنف",f:x=>esc(x.name),t:x=>x.name,s:x=>x.name},{h:"الوحدة",f:x=>esc(x.unit),t:x=>x.unit,s:x=>x.unit},{h:"سعر البيع",n:1,f:x=>money(x.price),t:x=>x.price,s:x=>bNum(x.price)}],
      card:x=>'<div class="mut small">'+esc(x.code)+'</div><b>'+esc(x.name)+'</b><div class="mut small">'+esc(x.unit)+'</div><div class="n vw-big">'+money(x.price)+'</div>',
      group:x=>({k:x.unit,label:"الوحدة: "+x.unit})});
  }catch(e){$("#erpmain").innerHTML='<h2>الأصناف</h2>'+errBox(e)}
}
async function bWhsV(){
  bLoading("الفروع والمستودعات");
  try{
    const [b,w]=await Promise.all([API.req("GET",API.co("/branches")),API.req("GET",API.co("/warehouses"))]);
    const bn=Object.fromEntries(b.rows.map(x=>[x.id,x]));
    const rows=b.rows.map(x=>({k:"b"+x.id,kind:"فرع",code:x.code,name:x.name,par:null,branch:x.id})).concat(w.rows.map(x=>({k:"w"+x.id,kind:"مستودع",code:x.code,name:x.name,par:"b"+x.branch_id,branch:x.branch_id,acct:x.stock_account})));
    sysViews({id:"whs",title:"الفروع والمستودعات",mod:"المخزون",badge:"الخادم",rows,key:x=>x.k,parent:x=>x.par,search:x=>x.code+" "+x.name,
      label:x=>(x.par?"":"<b>")+'<span class="n">'+esc(x.code)+'</span> — '+esc(x.name)+(x.par?"":"</b>"),tcell:x=>x.acct?'<span class="mut small">حساب المخزون '+esc(x.acct)+'</span>':'<span class="chip">'+x.kind+'</span>',
      cols:[{h:"النوع",f:x=>x.kind,s:x=>x.kind},{h:"الرمز",f:x=>esc(x.code),s:x=>x.code},{h:"الاسم",f:x=>esc(x.name),t:x=>x.name,s:x=>x.name},{h:"حساب المخزون",f:x=>esc(x.acct||""),t:x=>x.acct||"",s:x=>x.acct||""}],
      card:x=>'<span class="chip">'+x.kind+'</span><div class="mut small">'+esc(x.code)+'</div><b>'+esc(x.name)+'</b>'+(x.acct?'<div class="mut small">حساب المخزون '+esc(x.acct)+'</div>':""),
      group:x=>{const r=bn[x.branch];return{k:String(x.branch),label:r?"الفرع: "+r.code+" — "+r.name:"فرع غير معروف"}}});
  }catch(e){$("#erpmain").innerHTML='<h2>الفروع والمستودعات</h2>'+errBox(e)}
}

/* ---- مولّد QR مدمج (وضع البايت، تصحيح M، إصدارات 1–10) بلا أي مكتبة خارجية ---- */
const QR=(()=>{
  const ECC=[-1,10,16,26,18,24,16,18,22,22,26],NB=[-1,1,1,1,2,2,4,4,4,5,5];
  const gmul=(x,y)=>{let z=0;for(let i=7;i>=0;i--){z=(z<<1)^((z>>>7)*0x11D);z^=((y>>>i)&1)*x}return z&255};
  const rsDiv=d=>{const r=Array(d).fill(0);r[d-1]=1;let root=1;for(let i=0;i<d;i++){for(let j=0;j<d;j++){r[j]=gmul(r[j],root);if(j+1<d)r[j]^=r[j+1]}root=gmul(root,2)}return r};
  const rsRem=(data,div)=>{const r=div.map(()=>0);for(const b of data){const f=b^r.shift();r.push(0);div.forEach((c,i)=>r[i]^=gmul(c,f))}return r};
  const raw=v=>{let r=(16*v+128)*v+64;if(v>=2){const n=Math.floor(v/7)+2;r-=(25*n-10)*n-55;if(v>=7)r-=36}return r};
  const bit=(x,i)=>((x>>>i)&1)!==0;
  function make(text){
    const bytes=[...new TextEncoder().encode(text)];let ver=0;
    for(let v=1;v<=10;v++){const cap=Math.floor(raw(v)/8)-ECC[v]*NB[v];if(bytes.length+(v>=10?3:2)<=cap){ver=v;break}}
    if(!ver)return null;
    const size=ver*4+17,cap=Math.floor(raw(ver)/8)-ECC[ver]*NB[ver];
    const bb=[];const put=(val,n)=>{for(let i=n-1;i>=0;i--)bb.push((val>>>i)&1)};
    put(4,4);put(bytes.length,ver>=10?16:8);bytes.forEach(b=>put(b,8));
    put(0,Math.min(4,cap*8-bb.length));while(bb.length%8)bb.push(0);
    for(let p=0xEC;bb.length<cap*8;p^=0xEC^0x11)put(p,8);
    const data=[];for(let i=0;i<bb.length;i+=8)data.push(parseInt(bb.slice(i,i+8).join(""),2));
    const nb=NB[ver],el=ECC[ver],rc=Math.floor(raw(ver)/8),ns=nb-rc%nb,sl=Math.floor(rc/nb),div=rsDiv(el),blocks=[];
    for(let i=0,k=0;i<nb;i++){const d=data.slice(k,k+sl-el+(i<ns?0:1));k+=d.length;const e=rsRem(d,div);if(i<ns)d.push(0);blocks.push(d.concat(e))}
    const all=[];for(let i=0;i<blocks[0].length;i++)blocks.forEach((b,j)=>{if(i!==sl-el||j>=ns)all.push(b[i])});
    const M=Array.from({length:size},()=>Array(size).fill(false)),F=Array.from({length:size},()=>Array(size).fill(false));
    const set=(x,y,d)=>{M[y][x]=d;F[y][x]=true};
    for(let i=0;i<size;i++){set(6,i,i%2===0);set(i,6,i%2===0)}
    const finder=(cx,cy)=>{for(let dy=-4;dy<=4;dy++)for(let dx=-4;dx<=4;dx++){const d=Math.max(Math.abs(dx),Math.abs(dy)),x=cx+dx,y=cy+dy;if(x>=0&&x<size&&y>=0&&y<size)set(x,y,d!==2&&d!==4)}};
    finder(3,3);finder(size-4,3);finder(3,size-4);
    const na=ver===1?0:Math.floor(ver/7)+2,step=ver===1?0:Math.ceil((ver*4+4)/(na*2-2))*2,pos=ver===1?[]:[6];
    for(let p=size-7;pos.length<na;p-=step)pos.splice(1,0,p);
    pos.forEach((px,i)=>pos.forEach((py,j)=>{if((i===0&&j===0)||(i===0&&j===na-1)||(i===na-1&&j===0))return;for(let dy=-2;dy<=2;dy++)for(let dx=-2;dx<=2;dx++)set(px+dx,py+dy,Math.max(Math.abs(dx),Math.abs(dy))!==1)}));
    const fmt=m=>{const d=(0<<3)|m;let r=d;for(let i=0;i<10;i++)r=(r<<1)^((r>>>9)*0x537);const b=((d<<10)|r)^0x5412;
      for(let i=0;i<=5;i++)set(8,i,bit(b,i));set(8,7,bit(b,6));set(8,8,bit(b,7));set(7,8,bit(b,8));for(let i=9;i<15;i++)set(14-i,8,bit(b,i));
      for(let i=0;i<8;i++)set(size-1-i,8,bit(b,i));for(let i=8;i<15;i++)set(8,size-15+i,bit(b,i));set(8,size-8,true)};
    fmt(0);
    if(ver>=7){let r=ver;for(let i=0;i<12;i++)r=(r<<1)^((r>>>11)*0x1F25);const b=(ver<<12)|r;for(let i=0;i<18;i++){const a=size-11+i%3,c=Math.floor(i/3);set(a,c,bit(b,i));set(c,a,bit(b,i))}}
    let k=0;for(let right=size-1;right>=1;right-=2){if(right===6)right=5;for(let v=0;v<size;v++)for(let j=0;j<2;j++){const x=right-j,up=((right+1)&2)===0,y=up?size-1-v:v;if(!F[y][x]&&k<all.length*8){M[y][x]=bit(all[k>>>3],7-(k&7));k++}}}
    const MK=[(x,y)=>(x+y)%2===0,(x,y)=>y%2===0,(x,y)=>x%3===0,(x,y)=>(x+y)%3===0,(x,y)=>(Math.floor(x/3)+Math.floor(y/2))%2===0,(x,y)=>x*y%2+x*y%3===0,(x,y)=>(x*y%2+x*y%3)%2===0,(x,y)=>((x+y)%2+x*y%3)%2===0];
    const pen=()=>{let p=0,dark=0;for(let t=0;t<2;t++)for(let a=0;a<size;a++){let run=1;for(let b=1;b<size;b++){const c=t?M[b][a]:M[a][b],q=t?M[b-1][a]:M[a][b-1];if(c===q){run++;if(run===5)p+=3;else if(run>5)p++}else run=1}}
      for(let y=0;y<size-1;y++)for(let x=0;x<size-1;x++){const c=M[y][x];if(c===M[y][x+1]&&c===M[y+1][x]&&c===M[y+1][x+1])p+=3}
      M.forEach(r=>r.forEach(c=>{if(c)dark++}));p+=Math.floor(Math.abs(dark*20-size*size*10)/(size*size))*10;return p};
    let best=0,bp=1e9;
    for(let m=0;m<8;m++){for(let y=0;y<size;y++)for(let x=0;x<size;x++)if(!F[y][x]&&MK[m](x,y))M[y][x]=!M[y][x];fmt(m);const p=pen();if(p<bp){bp=p;best=m}
      for(let y=0;y<size;y++)for(let x=0;x<size;x++)if(!F[y][x]&&MK[m](x,y))M[y][x]=!M[y][x]}
    for(let y=0;y<size;y++)for(let x=0;x<size;x++)if(!F[y][x]&&MK[best](x,y))M[y][x]=!M[y][x];fmt(best);
    return M;
  }
  const svg=(text,px)=>{const M=make(text);if(!M)return"";const n=M.length,q=4;let d="";M.forEach((r,y)=>r.forEach((c,x)=>{if(c)d+="M"+(x+q)+" "+(y+q)+"h1v1h-1z"}));
    return '<svg class="qr" role="img" aria-label="رمز QR للمستند" viewBox="0 0 '+(n+q*2)+' '+(n+q*2)+'" width="'+(px||150)+'" height="'+(px||150)+'" shape-rendering="crispEdges"><rect width="100%" height="100%" fill="#fff"/><path d="'+d+'" fill="#000"/></svg>'};
  return{make,svg};
})();

/* ---- طباعة المستند: نسخة منفصلة في body تظهر في الطباعة فقط ---- */
function bPrintDoc(K,d,url){
  const cost=K.t==="move"||K.t==="ret",a=d.amounts;
  let h='<div class="pd"><div class="pd-h"><div><div class="pd-co">'+esc(BM.company||"")+'</div><h1>'+esc(K.ar)+'</h1><div class="pd-no">'+esc(d.doc_no)+'</div></div><div class="pd-qr">'+QR.svg(url,110)+'</div></div>'+
    (d.status!=="submitted"?'<div class="pd-x">ملغى'+(d.cancelled_on?' بتاريخ '+esc(d.cancelled_on):"")+'</div>':"")+
    '<table class="pd-m"><tr><td>التاريخ</td><td>'+esc(d.doc_date)+'</td><td>الطرف</td><td>'+esc(a?bParty(a.party_id):"—")+'</td></tr>'+
    (d.memo||(d.data&&d.data.method)?'<tr><td>ملاحظات</td><td colspan="3">'+esc(d.memo||"")+(d.data&&d.data.method?(d.memo?" · ":"")+(d.data.method==="cash"?"نقدًا":"بالبنك"):"")+'</td></tr>':"")+'</table>';
  if(d.lines&&d.lines.length)h+='<table class="pd-t"><tr><th>الصنف</th><th>المستودع</th><th>الكمية</th><th>السعر</th><th>القيمة</th>'+(cost?'<th>التكلفة</th>':'')+'</tr>'+
    d.lines.map(l=>'<tr><td>'+esc(bItem(l.item_id))+'</td><td>'+esc(l.warehouse_id?bWh(l.warehouse_id):"—")+'</td><td>'+qd(l.qty)+'</td><td>'+fmt(mi(l.unit_minor))+'</td><td>'+fmt(mi(l.net_minor||l.value_minor))+'</td>'+(cost?'<td>'+fmt(mi(l.value_minor))+'</td>':'')+'</tr>').join("")+'</table>';
  if(d.data&&d.data.expense)h+='<table class="pd-t"><tr><th>حساب المصروف</th><th>المبلغ</th></tr>'+d.data.expense.map(x=>'<tr><td>'+esc(x.account)+' — '+esc(accName(x.account))+'</td><td>'+money(x.amount)+'</td></tr>').join("")+'</table>';
  if(a)h+='<table class="pd-s"><tr><td>الصافي</td><td>'+money(a.net)+'</td></tr><tr><td>الضريبة</td><td>'+money(a.tax)+'</td></tr><tr class="pd-g"><td>الإجمالي</td><td>'+money(a.gross)+'</td></tr></table>';
  h+='<div class="pd-sig"><span>المحاسب</span><span>المستلم</span></div><p class="pd-f">نسخة تدريبية: الأسماء والأرقام مختلقة للتدريب · طُبع '+new Date().toLocaleDateString("ar-SA")+'</p></div>';
  document.querySelectorAll("#pdoc-root").forEach(x=>x.remove());
  const r=document.createElement("div");r.id="pdoc-root";r.innerHTML=h;document.body.appendChild(r);document.body.classList.add("printing-doc");
  const done=()=>{document.body.classList.remove("printing-doc");r.remove()};
  addEventListener("afterprint",done,{once:true});setTimeout(()=>window.print(),50);
}
