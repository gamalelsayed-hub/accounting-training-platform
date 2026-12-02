/* ===== وضع الخلفية (اختياري) — المحرك المحلي يبقى كما هو ويعمل عند إيقاف هذا الوضع ===== */
const API={
  cfg(){P.api=P.api||{on:false,base:"",token:null,cid:null,email:""};return P.api},
  on(){const c=this.cfg();return !!(c.on&&c.token&&c.cid)},
  async req(m,path,body){
    const c=this.cfg();let r;
    try{r=await fetch((c.base||"")+path,{method:m,headers:Object.assign({"content-type":"application/json"},c.token?{authorization:"Bearer "+c.token}:{}),body:body===undefined?undefined:JSON.stringify(body)})}
    catch(e){throw new Error("تعذر الاتصال بالخادم: "+((c.base||location.origin)))}
    let j={};try{j=await r.json()}catch(e){}
    if(r.status===401&&c.token){c.token=null;c.on=false;saveP()}
    if(!r.ok)throw new Error(j.error||("خطأ من الخادم ("+r.status+")"));
    return j;
  },
  co(p){return"/api/companies/"+this.cfg().cid+p}
};
const money=s=>fmt(+s);
const errBox=e=>'<div class="msg bad">'+esc(e.message||e)+'</div>';
function bLoading(t){$("#erpmain").innerHTML='<h2>'+t+'</h2><p class="mut" style="margin-top:12px">جارٍ التحميل من الخادم…</p>'}

/* ---- شاشة الربط ---- */
async function eBackend(){
  const c=API.cfg();
  let h='<h2>الربط بالخلفية</h2><p class="mut small" style="margin-top:6px">عند التفعيل تُرحَّل قيود اليومية في الخادم، ويُقرأ دفتر الأستاذ وميزان المراجعة منه. باقي المستندات والدورات والاختبارات تبقى كما هي.</p>';
  h+='<div class="card" style="margin-top:12px"><div class="grid g2"><div class="fld"><label for="b-base">عنوان الخادم</label><input id="b-base" dir="ltr" placeholder="'+esc(location.origin)+'" value="'+esc(c.base)+'"></div><div class="fld"><label for="b-email">البريد</label><input id="b-email" dir="ltr" value="'+esc(c.email)+'"></div><div class="fld"><label for="b-name">الاسم (للتسجيل)</label><input id="b-name"></div><div class="fld"><label for="b-pw">كلمة المرور</label><input id="b-pw" type="password" dir="ltr"></div></div>'+
   '<div class="row" style="margin-top:10px"><button class="btn pri" id="b-login">دخول</button><button class="btn" id="b-reg">تسجيل حساب</button>'+(c.token?'<button class="btn" id="b-out">خروج من الخادم</button>':'')+'</div><div id="b-msg" style="margin-top:10px"></div></div>';
  if(c.token)h+='<div class="card" style="margin-top:12px" id="b-co"><p class="mut">جارٍ جلب الشركات…</p></div>';
  $("#erpmain").innerHTML=h;
  const msg=(t,ok)=>$("#b-msg").innerHTML='<div class="msg '+(ok?"ok":"bad")+'">'+esc(t)+'</div>';
  const keep=()=>{c.base=$("#b-base").value.trim().replace(/\/+$/,"");c.email=$("#b-email").value.trim();saveP()};
  $("#b-login").onclick=async()=>{keep();try{const r=await API.req("POST","/api/login",{email:c.email,password:$("#b-pw").value});c.token=r.token;saveP();eBackend()}catch(e){msg(e.message)}};
  $("#b-reg").onclick=async()=>{keep();try{await API.req("POST","/api/register",{email:c.email,name:$("#b-name").value,password:$("#b-pw").value});msg("تم التسجيل، اضغط دخول.",true)}catch(e){msg(e.message)}};
  if($("#b-out"))$("#b-out").onclick=async()=>{try{await API.req("POST","/api/logout",{})}catch(e){}c.token=null;c.on=false;c.cid=null;saveP();vErp(["backend"])};
  if(!c.token)return;
  try{
    const r=await API.req("GET","/api/companies");
    let k='<h3>الشركة على الخادم</h3>';
    if(!r.companies.length)k+='<p class="mut small" style="margin-top:6px">لا توجد شركة بعد. الإنشاء ينسخ قالب الشركة التجارية ويرحّل أرصدتها الافتتاحية.</p>';
    else k+='<div class="fld" style="margin-top:8px"><label for="b-cid">الشركة</label><select id="b-cid">'+r.companies.map(x=>'<option value="'+x.id+'"'+(x.id===c.cid?" selected":"")+'>'+esc(x.name)+' (#'+x.id+')</option>').join("")+'</select></div>';
    k+='<div class="row" style="margin-top:10px"><button class="btn" id="b-new">إنشاء شركة تجارية</button>'+(r.companies.length?'<label class="row small"><input type="checkbox" id="b-on"'+(c.on?" checked":"")+'> تفعيل وضع الخلفية</label>':'')+'</div>';
    $("#b-co").innerHTML=k;
    if(!c.cid&&r.companies.length){c.cid=r.companies[0].id;saveP()}
    if($("#b-cid"))$("#b-cid").onchange=e=>{c.cid=+e.target.value;saveP();vErp(["backend"])};
    $("#b-new").onclick=async()=>{try{const x=await API.req("POST","/api/companies",{template:"trade"});c.cid=x.id;saveP();vErp(["backend"])}catch(e){msg(e.message)}};
    if($("#b-on"))$("#b-on").onchange=e=>{c.on=e.target.checked;saveP();vErp(["backend"])};
  }catch(e){$("#b-co").innerHTML=errBox(e)}
}

/* ---- اليومية من الخادم ---- */
async function bJournal(id){
  if(id==="new"){newForm("journal-entry");return}
  if(id){return bJournalView(id)}
  bLoading("قيود اليومية");
  try{
    const r=await API.req("GET",API.co("/journal-entries"));
    const st={posted:["ok","مرحّل"],reversed:["bad","ملغى بقيد عكسي"]};
    $("#erpmain").innerHTML='<div class="row sp"><h2>قيود اليومية <span class="chip gold">الخادم</span></h2><a class="btn pri" href="#/erp/journal-entry/new">+ جديد</a></div><div class="card" style="margin-top:12px"><div class="tblw"><table class="tbl"><tr><th>الرقم</th><th>التاريخ</th><th>البيان</th><th>المصدر</th><th>الحالة</th></tr>'+
     r.rows.slice().reverse().map(x=>'<tr><td><a href="#/erp/journal-entry/'+x.id+'">'+esc(x.entry_no)+'</a></td><td>'+x.entry_date+'</td><td>'+esc(x.memo||"")+'</td><td class="small mut">'+esc(x.source_type==="manual"?"يدوي":x.source_type==="reversal"?"قيد عكسي":"مستند")+'</td><td><span class="chip '+(st[x.status]||["",""])[0]+'">'+(st[x.status]||["",x.status])[1]+'</span></td></tr>').join("")+'</table></div></div>';
  }catch(e){$("#erpmain").innerHTML='<h2>قيود اليومية</h2>'+errBox(e)}
}
async function bJournalView(id){
  bLoading("قيد يومية");
  try{
    const e=await API.req("GET",API.co("/journal-entries/"+id));
    let h='<div class="row sp"><h2>قيد '+esc(e.entry_no)+' <span class="chip gold">الخادم</span></h2><a class="btn" href="#/erp/journal-entry">القائمة</a></div><div class="card" style="margin-top:12px"><p>التاريخ: '+e.entry_date+' — '+esc(e.memo||"")+'</p>';
    if(e.reverses_id)h+='<p class="small mut">قيد عكسي للقيد <a href="#/erp/journal-entry/'+e.reverses_id+'">#'+e.reverses_id+'</a></p>';
    if(e.reversed_by_id)h+='<p class="small mut">أُلغي بالقيد العكسي <a href="#/erp/journal-entry/'+e.reversed_by_id+'">#'+e.reversed_by_id+'</a></p>';
    h+='<div class="tblw" style="margin-top:10px"><table class="tbl"><tr><th>الحساب</th><th class="n">مدين</th><th class="n">دائن</th></tr>'+e.lines.map(l=>'<tr><td>'+l.account+' — '+esc(accName(l.account))+'</td><td class="n">'+(+l.debit?money(l.debit):"")+'</td><td class="n">'+(+l.credit?money(l.credit):"")+'</td></tr>').join("")+'</table></div>';
    if(e.status==="posted"&&!e.reverses_id&&e.source_type==="manual")h+='<div class="row" style="margin-top:12px"><button class="btn" id="bc">إلغاء بقيد عكسي</button></div>';
    h+='<div id="bm" style="margin-top:10px"></div></div>';
    $("#erpmain").innerHTML=h;
    if($("#bc"))$("#bc").onclick=async()=>{const b=$("#bc");if(!b.dataset.s){b.dataset.s=1;b.textContent="اضغط مرة أخرى لتأكيد الإلغاء";return}
      try{await API.req("POST",API.co("/journal-entries/"+id),{});bJournalView(id)}catch(x){$("#bm").innerHTML=errBox(x)}};
  }catch(x){$("#erpmain").innerHTML='<h2>قيد يومية</h2>'+errBox(x)}
}
async function bSubmitJE(){
  const f=E.f;if(f._busy)return;f._busy=true;                    // منع التكرار
  const lines=(f.rows||[]).filter(r=>r.a).map(r=>({account:r.a,debit:String(+r.d||0),credit:String(+r.c||0)}));
  $("#fmsg").innerHTML='<p class="mut small">جارٍ الترحيل في الخادم…</p>';
  try{const e=await API.req("POST",API.co("/journal-entries"),{date:f.date,memo:f.memo||"قيد يومية",lines,case:curDay()?curDay().id:undefined});E.f=null;location.hash="#/erp/journal-entry/"+e.id}
  catch(e){f._busy=false;$("#fmsg").innerHTML=errBox(e)}
}

/* ---- دفتر الأستاذ وميزان المراجعة من الخادم ---- */
const B={from:"",to:""};
const dateBar=id=>'<div class="row" style="gap:8px;flex-wrap:wrap"><label class="mut small">من</label><input id="'+id+'f" dir="ltr" placeholder="YYYY-MM-DD" value="'+esc(B.from)+'" style="width:130px"><label class="mut small">إلى</label><input id="'+id+'t" dir="ltr" placeholder="YYYY-MM-DD" value="'+esc(B.to)+'" style="width:130px"><button class="btn" id="'+id+'go">عرض</button></div>';
const qs=()=>(B.from?"&from="+B.from:"")+(B.to?"&to="+B.to:"");
async function bGL(){
  bLoading("دفتر الأستاذ");
  try{
    const g=await API.req("GET",API.co("/reports/ledger?account="+encodeURIComponent(E.glAcc)+qs()));
    $("#erpmain").innerHTML='<h2>دفتر الأستاذ <span class="chip gold">الخادم</span></h2><div class="card" style="margin-top:12px"><div class="row" style="gap:10px;flex-wrap:wrap"><label for="gla" class="mut">الحساب</label><select id="gla">'+Object.entries(DATA.trade.chart).concat([["3990","فروق أرصدة افتتاحية غير معتمدة"]]).sort().map(([k,v])=>'<option value="'+k+'"'+(k===E.glAcc?" selected":"")+'>'+k+" — "+esc(v)+'</option>').join("")+'</select>'+dateBar("gl")+'</div>'+
      '<div class="tblw" style="margin-top:10px"><table class="tbl"><tr><th>التاريخ</th><th>القيد</th><th>البيان</th><th class="n">مدين</th><th class="n">دائن</th><th class="n">الرصيد</th></tr>'+
      '<tr class="tot"><td colspan="5">رصيد أول المدة'+(B.from?" (قبل "+esc(B.from)+")":"")+'</td><td class="n">'+money(g.opening_balance)+'</td></tr>'+
      g.rows.map(x=>'<tr><td>'+x.date+'</td><td>'+esc(x.entry_no)+'</td><td>'+esc(x.memo||"")+'</td><td class="n">'+(+x.debit?money(x.debit):"")+'</td><td class="n">'+(+x.credit?money(x.credit):"")+'</td><td class="n">'+money(x.running)+'</td></tr>').join("")+
      '<tr class="tot"><td colspan="5">رصيد آخر المدة</td><td class="n">'+money(g.balance)+'</td></tr></table></div></div>';
    $("#gla").onchange=e=>{E.glAcc=e.target.value;bGL()};
    $("#glgo").onclick=()=>{B.from=$("#glf").value.trim();B.to=$("#glt").value.trim();bGL()};
  }catch(e){$("#erpmain").innerHTML='<h2>دفتر الأستاذ</h2>'+errBox(e)}
}
/* ---- القوائم المالية من الخادم: كل رقم يأتي من /reports/income-statement و/balance-sheet و/cash-movement ---- */
const FSV={tab:"is"};
const fsRows=xs=>xs.map(x=>'<tr><td>'+x.account+' — '+esc(x.name)+(x.unapproved?' <span class="chip bad">غير معتمد</span>':'')+'</td><td class="n">'+money(x.amount)+'</td></tr>').join("");
const fsTot=(l,v,c)=>'<tr class="tot"><td>'+l+'</td><td class="n">'+money(v)+'</td></tr>';
const fsWarn=r=>(r.opening_approved===false?'<div class="msg bad" style="margin-bottom:10px">أرصدة افتتاحية غير معتمدة مضمّنة في هذه القائمة (راجع ميزان المراجعة).</div>':'')+
  (r.unclassified&&r.unclassified.length?'<div class="msg bad" style="margin-bottom:10px">حسابات برصيد خارج فئات القوائم: '+r.unclassified.map(x=>x.account+' ('+money(x.amount)+')').join("، ")+'</div>':'');
async function bFS(){
  bLoading("القوائم المالية");
  try{
    const t=FSV.tab;let body="",bar="";
    if(t==="bs"){
      const r=await API.req("GET",API.co("/reports/balance-sheet?x=1"+(B.to?"&as_of="+B.to:"")));
      bar='<div class="row" style="gap:8px;flex-wrap:wrap"><label class="mut small">حتى تاريخ</label><input id="fst" dir="ltr" placeholder="YYYY-MM-DD" value="'+esc(B.to)+'" style="width:130px"><button class="btn" id="fsgo">عرض</button></div>';
      body=fsWarn(r)+'<table class="tbl" id="fs-bs"><tr><th colspan="2">الأصول</th></tr>'+fsRows(r.assets)+fsTot("إجمالي الأصول",r.total_assets)+
        '<tr><th colspan="2">الخصوم</th></tr>'+fsRows(r.liabilities)+fsTot("إجمالي الخصوم",r.total_liabilities)+
        '<tr><th colspan="2">حقوق الملكية</th></tr>'+fsRows(r.equity)+'<tr><td>صافي دخل الفترة (تراكمي)</td><td class="n">'+money(r.net_income)+'</td></tr>'+fsTot("إجمالي حقوق الملكية",r.total_equity)+
        fsTot("الخصوم وحقوق الملكية",r.total_liabilities_and_equity)+'</table><p class="small" style="margin-top:8px">'+(r.balanced?'<span class="chip ok" id="fs-ok">الأصول = الخصوم + حقوق الملكية</span>':'<span class="chip bad" id="fs-ok">غير متوازن، الفرق '+money(r.equation_diff)+'</span>')+'</p>';
    }else if(t==="cf"){
      const r=await API.req("GET",API.co("/reports/cash-flow?x=1"+qs()));bar=dateBar("fs");
      const sub=l=>'<tr><td colspan="2" class="mut small" style="padding-top:10px"><b>'+l+'</b></td></tr>';
      const o=r.operating;
      body=(r.complete?'':'<div class="msg bad" style="margin-bottom:10px">القائمة غير مكتملة: حسابات عليها حركة بلا نشاط تدفق صالح — '+r.unclassified.concat(r.invalid).map(x=>x.account+' ('+money(x.movement)+')').join("، ")+'. لا يُوزَّع مبلغها على نشاط بالتخمين.</div>')+
        '<table class="tbl" id="fs-cf"><tr class="tot"><td>رصيد النقدية وما في حكمها أول المدة</td><td class="n">'+money(r.opening_cash)+'</td></tr><tr><th colspan="2">الأنشطة التشغيلية</th></tr>'+
        '<tr><td>صافي الدخل</td><td class="n">'+money(o.net_income)+'</td></tr>'+
        (o.noncash_adjustments.length?sub("تسويات بنود غير نقدية")+fsRows(o.noncash_adjustments):"")+
        (o.non_operating_income_adjustments.length?sub("استبعاد بنود دخل غير تشغيلية (تظهر في نشاطها)")+fsRows(o.non_operating_income_adjustments):"")+
        (o.working_capital_changes.length?sub("التغيرات في الحسابات التشغيلية (رأس المال العامل)")+fsRows(o.working_capital_changes):"")+
        fsTot("صافي التدفق من الأنشطة التشغيلية",o.total)+
        '<tr><th colspan="2">الأنشطة الاستثمارية</th></tr>'+fsRows(r.investing.lines)+fsTot("صافي التدفق من الأنشطة الاستثمارية",r.investing.total)+
        '<tr><th colspan="2">الأنشطة التمويلية</th></tr>'+fsRows(r.financing.lines)+fsTot("صافي التدفق من الأنشطة التمويلية",r.financing.total)+
        fsTot("صافي التغير في النقدية",r.net_change)+fsTot("رصيد النقدية وما في حكمها آخر المدة",r.closing_cash)+
        '</table><p class="small" style="margin-top:8px">'+(r.reconciled?'<span class="chip ok" id="fs-cf-ok">مجموع الأنشطة = التغير في النقدية، والرصيد يطابق الأستاذ</span>':'<span class="chip bad" id="fs-cf-ok">لا تطابق: الأنشطة '+money(r.net_change)+' والتغير الفعلي '+money(r.cash_net_change)+'</span>')+'</p>'+
        '<div class="msg small" style="margin-top:12px">'+esc(r.method)+'. الحسابات «النقدية»: '+r.cash_accounts.join("، ")+' (تُؤخذ رصيدًا أول المدة فقط ولا تدخل نشاطًا).</div>';
    }else if(t==="cm"){
      const r=await API.req("GET",API.co("/reports/cash-movement?x=1"+qs()));bar=dateBar("fs");
      body='<table class="tbl" id="fs-cm"><tr class="tot"><td>رصيد النقد والبنك أول المدة</td><td class="n">'+money(r.opening_balance)+'</td></tr><tr><th colspan="2">المقبوضات (حسب الحساب المقابل)</th></tr>'+fsRows(r.inflows)+fsTot("إجمالي المقبوضات",r.total_inflows)+
        '<tr><th colspan="2">المدفوعات (حسب الحساب المقابل)</th></tr>'+fsRows(r.outflows)+fsTot("إجمالي المدفوعات",r.total_outflows)+fsTot("صافي التغير في النقد",r.net_change)+fsTot("رصيد النقد والبنك آخر المدة",r.closing_balance)+
        '</table><div class="msg small" style="margin-top:12px">'+esc(r.note)+' الحسابات المشمولة: '+r.cash_accounts.join("، ")+'.</div>';
    }else{
      const r=await API.req("GET",API.co("/reports/income-statement?x=1"+qs()));bar=dateBar("fs");
      body=fsWarn(r)+'<table class="tbl" id="fs-is"><tr><th colspan="2">الإيرادات</th></tr>'+fsRows(r.revenue)+fsTot("إجمالي الإيرادات",r.total_revenue)+'<tr><th colspan="2">المصروفات</th></tr>'+fsRows(r.expenses)+fsTot("إجمالي المصروفات",r.total_expenses)+fsTot("صافي الدخل",r.net_income)+'</table>';
    }
    $("#erpmain").innerHTML='<div class="pg-h"><div><div class="crumb">الحسابات</div><h2>القوائم المالية <span class="chip gold">الخادم</span></h2></div><button class="btn" id="fsprint">طباعة</button></div>'+
      '<div class="card"><div class="row sp" style="margin-bottom:12px"><span class="seg" id="fs-tabs"><button data-t="is" class="'+(t==="is"?"on":"")+'">قائمة الدخل</button><button data-t="bs" class="'+(t==="bs"?"on":"")+'">المركز المالي</button><button data-t="cf" class="'+(t==="cf"?"on":"")+'">التدفقات النقدية</button><button data-t="cm" class="'+(t==="cm"?"on":"")+'">حركة النقد</button></span>'+bar+'</div><div class="tblw">'+body+'</div></div>';
    document.querySelectorAll("#fs-tabs button").forEach(b=>b.onclick=()=>{FSV.tab=b.dataset.t;bFS()});
    if($("#fsprint"))$("#fsprint").onclick=()=>window.print();
    if($("#fsgo"))$("#fsgo").onclick=()=>{if(t==="bs")B.to=$("#fst").value.trim();else{B.from=$("#fsf").value.trim();B.to=$("#fst").value.trim()}bFS()};
  }catch(e){$("#erpmain").innerHTML='<h2>القوائم المالية</h2>'+errBox(e)}
}

const CF_AR={operating:"تشغيلي",investing:"استثماري",financing:"تمويلي",noncash:"غير نقدي (تسوية)",cash:"نقدية وما في حكمها"};
async function bCoa(){
  bLoading("دليل الحسابات");
  try{
    const r=await API.req("GET",API.co("/accounts"));
    $("#erpmain").innerHTML='<h2>دليل الحسابات <span class="chip gold">الخادم</span></h2><div class="card" style="margin-top:12px"><p class="small mut">«نشاط التدفق» يحدد موضع الحساب في قائمة التدفقات النقدية. يُعيَّن من القالب ومقفل: لا يعدّله المتدرب.</p><div class="tblw"><table class="tbl" id="coa-srv"><tr><th>الرمز</th><th>الحساب</th><th>نشاط التدفق</th></tr>'+
      r.rows.map(x=>'<tr><td>'+esc(x.code)+'</td><td>'+esc(x.name)+(x.unapproved?' <span class="chip bad">غير معتمد</span>':'')+'</td><td data-cf="'+esc(x.cf_category||"")+'">'+(x.cf_category?esc(CF_AR[x.cf_category]):'<span class="mut">بلا نشاط (حساب غير معتمد)</span>')+'</td></tr>').join("")+'</table></div></div>';
  }catch(e){$("#erpmain").innerHTML='<h2>دليل الحسابات</h2>'+errBox(e)}
}
const DOC_AR={"purchase-order":"أمر شراء","receipt":"استلام بضاعة","purchase-invoice":"فاتورة مشتريات","payment-out":"سند صرف","purchase-return":"مرتجع مشتريات","sales-order":"أمر بيع","delivery":"تسليم بضاعة","sales-invoice":"فاتورة بيع","payment-in":"سند قبض","receipt-voucher":"سند قبض","sales-return":"مرتجع مبيعات","stock-transfer":"نقل مخزني","stock-adjustment":"تسوية جرد","journal-entry":"قيد يومية"};
const LV_AR={beginner:"مبتدئ",intermediate:"متوسط",advanced:"متقدم"};
async function bCases(){
  bLoading("ملفات الحالات");
  try{
    const [c,k]=await Promise.all([API.req("GET","/api/training-cases"),API.req("GET",API.co("/case-check"))]);
    SC.list=c.cases;SC.loaded=true;const st={};k.rows.forEach(r=>st[r.code]=r);const act=eP().active;
    if(!/#\/erp\/cases\/?$/.test(location.hash))return;      /* غادر المستخدم الشاشة أثناء التحميل: لا نمحو ما فتحه */
    $("#erpmain").innerHTML='<div class="pg-h"><div><div class="crumb">الحالات</div><h2>ملفات الحالات <span class="chip gold">الخادم</span></h2></div><span class="chip '+(k.ok?"ok":"")+'" id="cs-count">'+k.done+' من '+k.total+' مطابقة</span></div>'+
      '<p class="mut small" style="margin:6px 0 12px">كل حالة سيناريو كامل بمستندات النظام الحقيقية. افتح الحالة، نفّذ مستنداتها بالترتيب، ثم اضغط «تحقق من عملي». الحالات مبنية على بعضها فنفّذها بالتسلسل. <a href="#/erp/olddays">ملفات الأيام السابقة</a></p>'+
      c.cases.map(x=>{const r=st[x.code]||{};const s=r.ok?'<span class="chip ok">مطابقة</span>':r.started?'<span class="chip gold">قيد العمل</span>':'<span class="chip">لم تبدأ</span>';
        return'<div class="card" data-case="'+esc(x.code)+'" style="margin-bottom:10px"><div class="row sp"><span><span class="chip">'+esc(x.code)+'</span> <b>'+esc(x.title)+'</b></span><span>'+s+(x.assumed?' <span class="chip bad">غير معتمدة</span>':'')+'</span></div>'+
          '<div class="small mut" style="margin:6px 0">'+dstr(x.date)+(x.level?' · '+(LV_AR[x.level]||esc(x.level)):'')+(x.needs.length?' · تعتمد على: '+x.needs.map(esc).join("، "):'')+'</div>'+
          '<details><summary class="small">نص الحالة والمستندات المطلوبة</summary><p class="small" style="margin:8px 0">'+esc(x.text)+'</p><div class="small mut">المستندات: '+x.steps.map(t=>esc(DOC_AR[t.doc]||t.doc)).join(" ← ")+'</div></details>'+
          '<div class="row" style="margin-top:8px"><button class="btn small'+(act===x.code?" pri":"")+'" data-start="'+esc(x.code)+'">'+(act===x.code?"الحالة الحالية":"ابدأ هذه الحالة")+'</button></div></div>'}).join("");
    document.querySelectorAll("[data-start]").forEach(b=>b.onclick=()=>{eP().active=b.dataset.start;E.res=null;saveP();document.body.classList.toggle("cp-open",!!SYS().cp&&!!curDay());bCases();drawPanel()});
  }catch(e){$("#erpmain").innerHTML='<h2>ملفات الحالات</h2>'+errBox(e)}
}
async function bCheckCase(d){
  $("#cres").innerHTML='<p class="mut small">جارٍ الفحص في الخادم…</p>';
  try{
    const r=await API.req("GET",API.co("/case-check/"+encodeURIComponent(d.id)));
    if(r.ok){eP().done[d.id]=1;saveP()}
    let h=r.ok?'<div class="msg ok small" id="cs-ok">الحالة مطابقة: المستندات مكتملة والقيود تطابق المتوقع.</div>':'';
    if(!r.started)h+='<div class="msg small">لم تُنشأ أي مستندات بعد لهذه الحالة.</div>';
    if(r.missing_docs.length)h+='<div class="msg bad small">مستندات ناقصة:<ul>'+r.missing_docs.map(m=>'<li>'+esc(DOC_AR[m.doc_type]||m.doc_type)+': مطلوب '+m.required+' ومنفَّذ '+m.done+'</li>').join("")+'</ul></div>';
    if(r.started&&r.diffs.length)h+='<div class="msg bad small">فروق عن القيود المتوقعة (مدين − دائن):<table class="tbl"><tr><th>الحساب</th><th class="n">المتوقع</th><th class="n">الفعلي</th></tr>'+r.diffs.map(x=>'<tr><td>'+x.account+' — '+esc(accName(x.account))+'</td><td class="n">'+money(x.expected)+'</td><td class="n">'+money(x.actual)+'</td></tr>').join("")+'</table></div>';
    $("#cres").innerHTML=h;
    const b=document.querySelector("#casep .chip");if(b&&r.ok){b.className="chip ok";b.textContent="منجزة"}
  }catch(e){$("#cres").innerHTML=errBox(e)}
}
async function bTB(){
  bLoading("ميزان المراجعة");
  try{
    const t=await API.req("GET",API.co("/reports/trial-balance?x=1"+qs()));
    const nm=k=>k==="3990"?"فروق أرصدة افتتاحية غير معتمدة":accName(k);
    $("#erpmain").innerHTML='<h2>ميزان المراجعة <span class="chip gold">الخادم</span></h2><div class="card" style="margin-top:12px">'+dateBar("tb")+
      (t.unapproved_note?'<div class="msg" style="margin-top:10px">'+esc(t.unapproved_note)+' — الرصيد: '+money(t.unapproved_balance)+'</div>':'')+
      (t.opening_note?'<div class="msg" style="margin-top:10px">'+esc(t.opening_note)+'<ul class="small">'+t.unapproved_opening.map(o=>'<li>'+o.account+' — '+esc(nm(o.account))+': '+({derived_spec_mismatch:"مشتق يخالف المواصفات",derived_unapproved:"مشتق غير معتمد",balancing_unapproved:"موازن مؤقت غير معتمد"}[o.status]||"غير معتمد")+' (المرحَّل '+money(o.posted)+(o.spec_value?'، المواصفات '+money(o.spec_value)+'، الفرق '+money(o.spec_diff):'')+')</li>').join("")+'</ul></div>':'')+
      '<div class="tblw" style="margin-top:10px"><table class="tbl"><tr><th>الحساب</th><th class="n">أول المدة</th><th class="n">مدين الفترة</th><th class="n">دائن الفترة</th><th class="n">رصيد مدين</th><th class="n">رصيد دائن</th></tr>'+
      t.rows.map(r=>'<tr'+(r.unapproved?' style="opacity:.75"':'')+'><td>'+r.account+' — '+esc(nm(r.account))+(r.unapproved?' <span class="chip bad">غير معتمد</span>':'')+(r.opening_status&&!r.unapproved?' <span class="chip bad">'+(r.opening_status==="derived_spec_mismatch"?"افتتاحي مشتق يخالف المواصفات":"افتتاحي مشتق غير معتمد")+'</span>':'')+'</td><td class="n">'+money(r.opening)+'</td><td class="n">'+money(r.debit)+'</td><td class="n">'+money(r.credit)+'</td><td class="n">'+(+r.balance_debit?money(r.balance_debit):"")+'</td><td class="n">'+(+r.balance_credit?money(r.balance_credit):"")+'</td></tr>').join("")+
      '<tr class="tot"><td>الإجمالي</td><td class="n">'+money(t.opening_net)+'</td><td class="n">'+money(t.total_debit)+'</td><td class="n">'+money(t.total_credit)+'</td><td class="n">'+money(t.closing_total_debit)+'</td><td class="n">'+money(t.closing_total_credit)+'</td></tr></table></div>'+
      '<p class="small" style="margin-top:8px">'+(t.balanced?'<span class="chip ok">متوازن</span>':'<span class="chip bad">غير متوازن</span>')+'</p></div>';
    $("#tbgo").onclick=()=>{B.from=$("#tbf").value.trim();B.to=$("#tbt").value.trim();bTB()};
  }catch(e){$("#erpmain").innerHTML='<h2>ميزان المراجعة</h2>'+errBox(e)}
}

/* ---- مقارنة المحركين ---- */
async function eCompare(){
  bLoading("مقارنة المحركين");
  const local=glNet(live());
  let h='<h2>مقارنة المحركين</h2><p class="mut small" style="margin-top:6px">المحلي: ما في هذا المتصفح. الخادم: الشركة المختارة. يتطابقان فقط إن أُدخلت العمليات نفسها في الاثنين. الفرق المتوقع الوحيد: المحرك المحلي يضع الرقم الموازن في 3100، والخادم في 3990 (غير معتمد).</p>';
  if(!API.cfg().token||!API.cfg().cid){$("#erpmain").innerHTML=h+'<div class="msg">سجّل الدخول واختر شركة من «الربط بالخلفية» أولًا.</div>';return}
  try{
    const t=await API.req("GET",API.co("/reports/trial-balance"));
    const srv={};t.rows.forEach(r=>srv[r.account]=+r.closing);
    const ks=[...new Set([...Object.keys(local),...Object.keys(srv)])].sort();let n=0;
    h+='<div class="card" style="margin-top:12px"><div class="tblw"><table class="tbl"><tr><th>الحساب</th><th class="n">المحلي</th><th class="n">الخادم</th><th class="n">الفرق</th></tr>'+ks.map(k=>{const a=r2(local[k]||0),b=r2(srv[k]||0),d=r2(a-b);if(Math.abs(d)>=0.005)n++;
      return'<tr><td>'+k+' — '+esc(k==="3990"?"فروق أرصدة افتتاحية غير معتمدة":accName(k))+'</td><td class="n">'+fmt(a)+'</td><td class="n">'+fmt(b)+'</td><td class="n">'+(Math.abs(d)>=0.005?'<b>'+fmt(d)+'</b>':'✓')+'</td></tr>'}).join("")+'</table></div><p style="margin-top:8px">'+(n?'<span class="chip bad">حسابات مختلفة: '+n+'</span>':'<span class="chip ok">متطابق</span>')+'</p></div>';
    $("#erpmain").innerHTML=h;
  }catch(e){$("#erpmain").innerHTML=h+errBox(e)}
}
