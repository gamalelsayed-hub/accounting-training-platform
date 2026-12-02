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
 {k:"selling",ar:"المبيعات",links:[["customers","العملاء"],["bd/sales-orders","أوامر البيع"],["bd/deliveries","التسليمات"],["bd/sales-invoices","فواتير المبيعات"],["bd/receipt-vouchers","سندات القبض"],["bd/sales-returns","مرتجعات المبيعات"]]},
 {k:"buying",ar:"المشتريات",links:[["suppliers","الموردون"],["bd/purchase-orders","أوامر الشراء"],["bd/receipts","الاستلامات"],["bd/purchase-invoices","فواتير المشتريات"],["bd/payments","سندات الصرف"],["bd/purchase-returns","مرتجعات المشتريات"]]},
 {k:"stock",ar:"المخزون",links:[["items","الأصناف"],["bd/transfer","التحويلات المخزنية"],["bd/count","الجرد والتسويات"],["bd/stock","رصيد المخزون"],["bd/moves","حركة المخزون"]]},
 {k:"accounts",ar:"الحسابات",links:[["journal-entry","قيود اليومية"],["coa","دليل الحسابات"],["gl","دفتر الأستاذ"],["tb","ميزان المراجعة"],["fs","القوائم المالية"],["bd/parties","أرصدة العملاء والموردين"],["bd/checks","المطابقات والتناسق"],["backend","الربط بالخلفية"],["compare","مقارنة المحركين"]]}];
const BM={cid:null};
async function bMaster(){
  if(BM.cid===API.cfg().cid&&BM.items)return BM;
  const [p,i,w,t,c]=await Promise.all(["/parties","/items","/warehouses","/tax",""].map(x=>API.req("GET",API.co(x))));
  Object.assign(BM,{cid:API.cfg().cid,parties:p.rows,items:i.rows,whs:w.rows,tax:t.rows.filter(x=>x.active),dtax:c.settings.default_tax_code});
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
    const modOf={p:"المشتريات",c:"المبيعات"}[K.p];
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
    const modOf={p:"المشتريات",c:"المبيعات"}[K.p];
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
    $("#erpmain").innerHTML=h;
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
  let h='<div class="row sp"><h2>'+K.ar+' جديد <span class="chip gold">الخادم</span></h2><a class="btn" href="#/erp/bd/'+BF.k+'">القائمة</a></div><div class="card" style="margin-top:12px">'+
   (bCase()?'<p class="small mut">سيُربط المستند بملف الحالة '+esc(bCase())+' لفحص عملك.</p>':'')+
   '<div class="grid g2"><div class="fld"><label for="bf-date">التاريخ</label><input id="bf-date" dir="ltr" value="'+esc(BF.date)+'"></div><div class="fld"><label for="bf-memo">البيان</label><input id="bf-memo" value="'+esc(BF.memo)+'"></div>';
  const needParty=K.t==="order"||K.t==="pay"||(K.t==="move"&&BF.mode==="direct")||(K.t==="inv"&&BF.mode==="expense");
  if(needParty)h+='<div class="fld"><label for="bf-party">'+pf+'</label>'+bSel("bf-party",parties,BF.party,"اختر")+'</div>';
  if(K.t==="order"||K.t==="inv")h+='<div class="fld"><label for="bf-tax">الضريبة</label>'+bSel("bf-tax",BM.tax.map(x=>[x.code,x.name+" ("+x.rate+"%)"]),BF.tax)+'</div>';
  if(K.t==="pay")h+='<div class="fld"><label for="bf-method">الطريقة</label>'+bSel("bf-method",[["bank","بالبنك"],["cash","نقدًا"]],BF.method)+'</div>';
  h+='</div>';
  if(K.t==="move"||K.exp){const ms=[["src",K.t==="move"?"من "+BK[K.src].ar:"من الاستلام"],[K.exp?"expense":"direct",K.exp?"فاتورة مصروفات (بلا استلام)":"مباشر بلا أمر"]];
    h+='<div class="row" style="margin-top:8px">'+ms.map(m=>'<label class="row small"><input type="radio" name="bf-mode" value="'+m[0]+'"'+(BF.mode===m[0]?" checked":"")+'> '+m[1]+'</label>').join("")+'</div>'}
  if(K.src&&BF.mode==="src"){
    h+='<div class="fld" style="margin-top:8px"><label for="bf-src">'+BK[K.src].ar+'</label>'+bSel("bf-src",BF.srcDocs.map(x=>[x.id,x.doc_no+" · "+x.doc_date+" · "+bParty(x.party_id)]),BF.src,"اختر المستند")+'</div>';
    if(BF.src)h+=BF.srcLines.length?'<div class="tblw"><table class="tbl"><tr><th>الصنف</th><th class="n">'+(K.st?"المتبقي":"الكمية الأصلية")+'</th><th>الكمية</th>'+(K.t==="inv"?'<th>السعر (فارغ = '+(K.p==="c"?"سعر الأمر":"سعر الاستلام")+')</th>':'')+(K.t==="move"?'<th>المستودع</th>':K.t==="ret"&&K.p==="c"?'<th>مستودع الإرجاع</th>':'')+'</tr>'+
      BF.srcLines.map((l,i)=>'<tr><td>'+esc(bItem(l.item))+'</td><td class="n">'+l.max+'</td><td><input class="bf-q" data-i="'+i+'" dir="ltr" value="'+esc(l.qty)+'" style="width:100px"></td>'+(K.t==="inv"?'<td><input class="bf-r" data-i="'+i+'" dir="ltr" placeholder="'+fmt(l.rate)+'" value="'+esc(l.nrate)+'" style="width:100px"></td>':'')+
        (K.t==="move"||(K.t==="ret"&&K.p==="c")?'<td><select class="bf-w" data-i="'+i+'">'+(K.t==="ret"?'<option value="">المستودع الأصلي</option>':'')+whs.map(w=>'<option value="'+w[0]+'"'+(w[0]===l.nwh?" selected":"")+'>'+esc(w[1])+'</option>').join("")+'</select></td>':'')+'</tr>').join("")+'</table></div>':'<div class="msg">لا يوجد متبقٍ في هذا المستند.</div>';
  }
  if(K.t==="order"||(K.t==="move"&&BF.mode==="direct")){
    h+='<div class="tblw" style="margin-top:8px"><table class="tbl"><tr><th>الصنف</th><th>الكمية</th><th>السعر</th>'+(K.t==="move"?'<th>المستودع</th>':'')+'</tr>'+BF.lines.map((l,i)=>'<tr><td><select class="bl-i" data-i="'+i+'"><option value="">اختر</option>'+items.map(o=>'<option value="'+o[0]+'"'+(o[0]===l.item?" selected":"")+'>'+esc(o[1])+'</option>').join("")+'</select></td><td><input class="bl-q" data-i="'+i+'" dir="ltr" value="'+esc(l.qty)+'" style="width:90px"></td><td><input class="bl-r" data-i="'+i+'" dir="ltr" value="'+esc(l.rate)+'" style="width:90px"></td>'+(K.t==="move"?'<td><select class="bl-w" data-i="'+i+'">'+whs.map(w=>'<option value="'+w[0]+'"'+(w[0]===l.wh?" selected":"")+'>'+esc(w[1])+'</option>').join("")+'</select></td>':'')+'</tr>').join("")+'</table></div><button class="btn small" id="bf-add">+ سطر</button>';
  }
  if(K.t==="inv"&&BF.mode==="expense")h+='<div class="tblw" style="margin-top:8px"><table class="tbl"><tr><th>حساب المصروف</th><th>المبلغ قبل الضريبة</th></tr>'+BF.exp.map((l,i)=>'<tr><td><input class="be-a" data-i="'+i+'" dir="ltr" placeholder="مثل 5450" value="'+esc(l.account)+'" style="width:110px"></td><td><input class="be-m" data-i="'+i+'" dir="ltr" value="'+esc(l.amount)+'" style="width:110px"></td></tr>').join("")+'</table></div><button class="btn small" id="bf-eadd">+ سطر</button>';
  if(K.t==="pay"&&BF.party){
    const rows=BF.open.map((o,i)=>'<tr><td>الرصيد الافتتاحي</td><td>—</td><td class="n">'+fmt(o.out)+'</td><td><input class="bp-o" data-i="'+i+'" dir="ltr" value="'+esc(o.amt)+'" style="width:110px"></td></tr>').join("")+
      BF.invs.map((v,i)=>'<tr><td>'+esc(v.no)+'</td><td>'+v.date+'</td><td class="n">'+fmt(v.out)+'</td><td><input class="bp-a" data-i="'+i+'" dir="ltr" value="'+esc(v.amt)+'" style="width:110px"> <button class="btn small bp-all" data-i="'+i+'">الكل</button></td></tr>').join("");
    h+=rows?'<div class="tblw" style="margin-top:8px"><table class="tbl"><tr><th>الفاتورة</th><th>التاريخ</th><th class="n">المتبقي</th><th>المخصص من هذا السند</th></tr>'+rows+'</table></div>':'<div class="msg">لا توجد أرصدة مستحقة لهذا الطرف.</div>';
  }
  h+='<div class="row" style="margin-top:12px"><button class="btn pri" id="bf-go">اعتماد وترحيل في الخادم</button></div><div id="bf-msg" style="margin-top:10px"></div></div>';
  $("#erpmain").innerHTML=h;bWire();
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
  $("#bf-go").onclick=bSubmit;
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
    $("#erpmain").innerHTML='<h2>المطابقات <span class="chip gold">الخادم</span></h2><div class="card" style="margin-top:12px"><table class="tbl"><tr><th>المطابقة</th><th>النتيجة</th><th>الملاحظات</th></tr>'+
      L.map((x,i)=>{const r=rs[i];const ok=x[0]==="opening-reconciliation"?r.posting_ok:r.ok;return'<tr><td>'+x[1]+'</td><td>'+(ok?'<span class="chip ok">مطابق</span>':'<span class="chip bad">غير مطابق</span>')+(x[0]==="opening-reconciliation"&&!r.approved?' <span class="chip bad">غير معتمد</span>':'')+'</td><td class="small">'+esc((x[0]==="opening-reconciliation"?r.approval_issues:r.issues||[]).join("؛ "))+'</td></tr>'}).join("")+'</table></div>'+
      '<div class="card" style="margin-top:12px"><h3>تناسق التقارير (مصدر واحد) '+(cs.ok?'<span class="chip ok" id="cs-ok">متناسق</span>':'<span class="chip bad" id="cs-ok">غير متناسق</span>')+'</h3><table class="tbl" style="margin-top:8px"><tr><th>الفحص</th><th>النتيجة</th><th>القيم</th></tr>'+
      cs.checks.map(c=>'<tr><td class="small">'+esc(c.check)+'</td><td>'+(c.ok?'<span class="chip ok">✓</span>':'<span class="chip bad">✗</span>')+'</td><td class="small">'+esc(Object.entries(c).filter(([k])=>!["check","ok","issues"].includes(k)).map(([k,v])=>k+": "+v).join(" · "))+'</td></tr>').join("")+'</table></div>';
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
        '<div class="tblw"><table class="tbl"><tr><th>الصنف</th><th class="n">رصيد النظام</th><th>المعدود</th><th>سعر الوحدة (لصنف بلا رصيد)</th></tr>'+
        BM.items.map(it=>{const c=cur[it.code];return'<tr><td>'+esc(it.code+" — "+it.name)+'</td><td class="n">'+(c?+c.qty:0)+'</td><td><input class="bk-c" data-item="'+esc(it.code)+'" dir="ltr" style="width:100px"></td><td>'+(c&&+c.qty>0?'<span class="mut small">بالمتوسط</span>':'<input class="bk-r" data-item="'+esc(it.code)+'" dir="ltr" style="width:100px">')+'</td></tr>'}).join("")+'</table></div>'+
        '<div class="row"><button class="btn pri" id="bk-go">اعتماد الجرد وترحيل الفروق</button></div><div id="bk-msg" style="margin-top:10px"></div></div>';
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
