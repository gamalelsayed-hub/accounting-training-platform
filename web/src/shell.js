/* ===== هيكل النظام: قائمة جانبية، شريط علوي، بحث عام، صفحة رئيسية، وقالب القوائم =====
   واجهة فقط؛ لا حساب ولا ترحيل هنا. كل رقم يُعرض يأتي من الخادم (وضع الخلفية) أو من المحرك المحلي كما هو. */
const SYS=()=>{P.sys=P.sys||{};if(!P.sys.theme)P.sys.theme="dark";if(!P.sys.open)P.sys.open={};if(P.sys.cp===undefined)P.sys.cp=true;return P.sys};
const IC={
 home:'<path d="M3 11l9-8 9 8"/><path d="M5 10v10h14V10"/>',
 selling:'<path d="M6 3h12v18l-3-2-3 2-3-2-3 2z"/><path d="M9 8h6M9 12h6"/>',
 buying:'<path d="M3 4h3l2 12h10l2-8H7"/><circle cx="10" cy="20" r="1.3"/><circle cx="17" cy="20" r="1.3"/>',
 stock:'<path d="M3 8l9-5 9 5v8l-9 5-9-5z"/><path d="M3 8l9 5 9-5M12 13v8"/>',
 accounts:'<path d="M5 4h11a3 3 0 013 3v13H8a3 3 0 01-3-3z"/><path d="M9 9h6M9 13h6"/>',
 cases:'<path d="M3 7a2 2 0 012-2h4l2 2h8a2 2 0 012 2v9a2 2 0 01-2 2H5a2 2 0 01-2-2z"/>',
 car:'<path d="M6 9l6 6 6-6"/>',
 search:'<circle cx="11" cy="11" r="7"/><path d="M20 20l-4-4"/>',
 task:'<path d="M9 11l3 3 8-8"/><path d="M20 12v7a2 2 0 01-2 2H6a2 2 0 01-2-2V6a2 2 0 012-2h9"/>',
 moon:'<path d="M20 14.5A8 8 0 019.5 4 8 8 0 1020 14.5z"/>',
 sun:'<circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M2 12h2M20 12h2M5 5l1.5 1.5M17.5 17.5L19 19M5 19l1.5-1.5M17.5 6.5L19 5"/>',
 menu:'<path d="M4 6h16M4 12h16M4 18h16"/>',
 back:'<path d="M15 6l-6 6 6 6"/>',
 full:'<path d="M4 9V4h5M20 9V4h-5M4 15v5h5M20 15v5h-5"/>'};
const ico=(k,c)=>'<svg class="sys-ic'+(c?" "+c:"")+'" viewBox="0 0 24 24" aria-hidden="true">'+(IC[k]||IC.cases)+'</svg>';

/* ---- تفعيل وضع النظام ---- */
function sysMode(on){
  const b=document.body;
  b.classList.toggle("sys",!!on);
  if(on){const s=SYS();b.setAttribute("data-sys",s.theme);b.classList.toggle("cp-open",!!s.cp&&!!curDay())}
  else{b.removeAttribute("data-sys");b.classList.remove("cp-open","sb-open")}
}
const sysLinks=()=>(API.on()?BMODS:MODS);
const sysCreate=()=>API.on()
  ?[["bd/sales-orders/new","أمر بيع"],["bd/purchase-orders/new","أمر شراء"],["bd/receipts/new","استلام بضاعة"],["bd/deliveries/new","تسليم بضاعة"],["bd/sales-invoices/new","فاتورة مبيعات"],["bd/purchase-invoices/new","فاتورة مشتريات"],["bd/receipt-vouchers/new","سند قبض"],["bd/payments/new","سند صرف"],["bd/transfer/new","تحويل مخزني"],["bd/count/new","جرد"],["journal-entry/new","قيد يومية"]]
  :[["sales-order/new","أمر بيع"],["purchase-order/new","أمر شراء"],["sales-invoice/new","فاتورة مبيعات"],["purchase-invoice/new","فاتورة مشتريات"],["payment-entry/new","سند قبض / صرف"],["stock-transfer/new","تحويل مخزني"],["journal-entry/new","قيد يومية"]];

let SYS_RT=0;
function sysFrame(a){
  SYS_RT++;
  const m=a[0]||"home",s=SYS(),on=API.on(),d=curDay();
  const act=h=>a.slice(0,h.split("/").length).join("/")===h;
  let side='<a class="sys-brand" href="#/erp/home"><i>م</i><span>الشركة التجارية</span></a>'+
    '<a class="lk '+(m==="home"?"on":"")+'" href="#/erp/home">'+ico("home")+'الرئيسية</a>';
  sysLinks().forEach(g=>{
    const has=g.links.some(l=>act(l[0])),open=s.open[g.k]!==undefined?s.open[g.k]:true,exp=open||has;
    side+='<button class="grp" data-g="'+g.k+'" aria-expanded="'+exp+'">'+ico(g.k)+g.ar+ico("car","car")+'</button>'+
      '<div class="sub" data-sub="'+g.k+'"'+(exp?"":" hidden")+'>'+g.links.map(l=>'<a class="lk '+(act(l[0])?"on":"")+'" href="#/erp/'+l[0]+'">'+l[1]+'</a>').join("")+'</div>';
  });
  side+='<div class="sep"></div><a class="lk '+(m==="cases"||m==="file"?"on":"")+'" href="#/erp/cases">'+ico("cases")+'ملفات التدريب</a>'+
    '<a class="lk" href="#/">'+ico("back")+'العودة إلى المنصة</a>';
  const top='<div class="sys-top"><button class="sys-ib sys-menu" id="sb-t" aria-label="القائمة">'+ico("menu")+'</button>'+
    (on?'<a class="chip ok" href="#/erp/backend" title="قيود اليومية والأستاذ والميزان من الخادم">وضع الخلفية</a>':'<a class="chip" href="#/erp/backend" title="المحرك المحلي: البيانات في متصفحك">محلي</a>')+
    '<div class="sys-search" id="cmd-t" role="button" tabindex="0">'+ico("search")+'<span>ابحث أو اكتب أمرًا</span><kbd>Ctrl K</kbd></div><div class="sp1"></div>'+
    '<span class="chip gold hide-sm" title="تاريخ النظام">تاريخ النظام: '+dstr(sysDate())+'</span>'+
    '<button class="sys-ib" id="cp-t" title="مهام التدريب" aria-label="مهام التدريب">'+ico("task")+(d&&!eP().done[d.id]?'<i class="dot"></i>':'')+'</button>'+
    '<button class="sys-ib hide-sm" id="fs-t" title="ملء الشاشة" aria-label="ملء الشاشة">'+ico("full")+'</button>'+
    '<button class="sys-ib" id="th-t" title="تبديل المظهر" aria-label="تبديل المظهر">'+ico(s.theme==="dark"?"sun":"moon")+'</button></div>';
  $("#app").innerHTML='<div class="sys-app"><div class="sys-scrim" id="sb-s"></div><aside class="sys-sb" aria-label="وحدات النظام">'+side+'</aside><div class="sys-col">'+top+
    '<div class="sys-body"><section id="erpmain"></section><aside id="casep"></aside></div></div></div>';
  $("#app").querySelectorAll(".grp").forEach(b=>b.onclick=()=>{const k=b.dataset.g,sub=$('[data-sub="'+k+'"]'),ex=b.getAttribute("aria-expanded")!=="true";b.setAttribute("aria-expanded",ex);sub.hidden=!ex;SYS().open[k]=ex;saveP()});
  $("#th-t").onclick=()=>{const s=SYS();s.theme=s.theme==="dark"?"light":"dark";saveP();document.body.setAttribute("data-sys",s.theme);$("#th-t").innerHTML=ico(s.theme==="dark"?"sun":"moon")};
  $("#cp-t").onclick=()=>{const s=SYS();s.cp=!document.body.classList.contains("cp-open");saveP();document.body.classList.toggle("cp-open",s.cp&&!!curDay())};
  $("#fs-t").onclick=()=>{if(document.fullscreenElement)document.exitFullscreen();else if(document.documentElement.requestFullscreen)document.documentElement.requestFullscreen().catch(()=>{})};
  $("#sb-t").onclick=()=>document.body.classList.toggle("sb-open");
  $("#sb-s").onclick=()=>document.body.classList.remove("sb-open");
  $("#cmd-t").onclick=cmdOpen;
  $("#app").querySelectorAll(".sys-sb a.lk").forEach(x=>x.addEventListener("click",()=>document.body.classList.remove("sb-open")));
}

/* ---- البحث العام (Ctrl+K) ---- */
let CMD={i:0,list:[]};
function cmdItems(){
  const L=[["home","الرئيسية","انتقال"],["cases","ملفات التدريب","انتقال"]];
  sysLinks().forEach(g=>g.links.forEach(l=>L.push([l[0],l[1],g.ar])));
  sysCreate().forEach(c=>L.push([c[0],"جديد: "+c[1],"إنشاء"]));
  return L;
}
function cmdOpen(){
  let o=$("#cmdk");
  if(!o){o=document.createElement("div");o.id="cmdk";o.innerHTML='<div class="bx"><input type="text" id="cmd-q" placeholder="اكتب اسم شاشة أو «جديد»…" autocomplete="off"><ul id="cmd-l"></ul></div>';document.body.appendChild(o);
    o.addEventListener("click",e=>{if(e.target===o)cmdClose()});
    $("#cmd-q").addEventListener("input",cmdDraw);
    $("#cmd-q").addEventListener("keydown",e=>{
      if(e.key==="ArrowDown"){CMD.i=Math.min(CMD.i+1,CMD.list.length-1);cmdDraw(1);e.preventDefault()}
      else if(e.key==="ArrowUp"){CMD.i=Math.max(CMD.i-1,0);cmdDraw(1);e.preventDefault()}
      else if(e.key==="Enter"){const x=CMD.list[CMD.i];if(x){cmdClose();location.hash="#/erp/"+x[0]}}
      else if(e.key==="Escape")cmdClose()})}
  o.classList.add("on");$("#cmd-q").value="";CMD.i=0;cmdDraw();$("#cmd-q").focus();
}
const cmdClose=()=>{const o=$("#cmdk");if(o)o.classList.remove("on")};
function cmdDraw(keep){
  const q=$("#cmd-q").value.trim();if(keep!==1)CMD.i=0;
  CMD.list=cmdItems().filter(x=>!q||x[1].includes(q)||x[2].includes(q));
  $("#cmd-l").innerHTML=CMD.list.length?CMD.list.map((x,i)=>'<li data-i="'+i+'" class="'+(i===CMD.i?"on":"")+'"><span>'+esc(x[1])+'</span><small>'+esc(x[2])+'</small></li>').join(""):'<li class="mut">لا نتائج.</li>';
  $("#cmd-l").querySelectorAll("li[data-i]").forEach(li=>li.onclick=()=>{const x=CMD.list[+li.dataset.i];cmdClose();location.hash="#/erp/"+x[0]});
}
document.addEventListener("keydown",e=>{
  if(!document.body.classList.contains("sys"))return;
  if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==="k"){e.preventDefault();cmdOpen()}
  else if(e.key==="Escape")cmdClose();
});

/* ---- الصفحة الرئيسية ---- */
async function sysDash(){
  const tk=SYS_RT,on=API.on(),d=curDay();
  let kp=[],okH="";
  const head='<div class="pg-h"><div><div class="crumb">النظام</div><h2>الرئيسية</h2></div><div class="row" style="position:relative"><button class="btn pri" id="nw">+ جديد</button></div></div>';
  $("#erpmain").innerHTML=head+'<p class="mut">جارٍ تحميل الاختصارات…</p>';
  try{
    if(on){
      await bMaster();
      const ks=Object.keys(BK),rs=await Promise.all(ks.map(k=>API.req("GET",API.co("/docs/"+k))));
      kp=ks.map((k,i)=>[BK[k].pl,"#/erp/bd/"+k,rs[i].rows.filter(x=>x.status==="submitted").length]);
      kp.push(["العملاء","#/erp/customers",BM.parties.filter(p=>p.kind==="customer").length]);
      kp.push(["الموردون","#/erp/suppliers",BM.parties.filter(p=>p.kind==="supplier").length]);
      kp.push(["الأصناف","#/erp/items",BM.items.length]);
      const cs=await API.req("GET",API.co("/reports/consistency"));
      okH='<a class="chip '+(cs.ok?"ok":"bad")+' chip big" href="#/erp/bd/checks">'+(cs.ok?"التقارير متناسقة مع الأستاذ":"يوجد عدم تناسق، افتح المطابقات")+'</a>';
    }else{
      const L=live(),c=t=>L.filter(x=>x.type===t).length,m=eM();
      kp=[["أوامر البيع","#/erp/sales-order",c("sales-order")],["فواتير المبيعات","#/erp/sales-invoice",c("sales-invoice")],["أوامر الشراء","#/erp/purchase-order",c("purchase-order")],["فواتير المشتريات","#/erp/purchase-invoice",c("purchase-invoice")],
        ["السندات","#/erp/payment-entry",c("payment-entry")],["قيود اليومية","#/erp/journal-entry",c("journal-entry")],["التحويلات","#/erp/stock-transfer",c("stock-transfer")],["العملاء","#/erp/customers",m.customers.length],["الموردون","#/erp/suppliers",m.suppliers.length],["الأصناف","#/erp/items",m.items.length]];
    }
  }catch(e){if(tk===SYS_RT)$("#erpmain").innerHTML=head+errBox(e);return}
  if(tk!==SYS_RT)return;
  const reps=on?[["الحسابات",[["tb","ميزان المراجعة"],["fs","القوائم المالية"],["gl","دفتر الأستاذ"],["coa","دليل الحسابات"],["bd/parties","أرصدة العملاء والموردين"],["bd/checks","المطابقات والتناسق"]]],["المخزون",[["bd/stock","رصيد المخزون"],["bd/moves","حركة المخزون"],["bd/count","الجرد والتسويات"]]]]
    :[["الحسابات",[["tb","ميزان المراجعة"],["gl","دفتر الأستاذ"],["coa","دليل الحسابات"],["fs","القوائم المالية"]]],["المخزون",[["stock-balance","رصيد المخزون"]]]];
  $("#erpmain").innerHTML=head+(okH?'<div style="margin-bottom:12px">'+okH+'</div>':'')+
    '<h3 style="margin:6px 0 10px">اختصاراتك</h3><div class="kp2">'+kp.map(x=>'<a href="'+x[1]+'"><span>'+x[0]+'</span><b>'+x[2]+'</b></a>').join("")+'</div>'+
    '<h3 style="margin:22px 0 10px">التقارير</h3><div class="card"><div class="rep">'+reps.map(g=>'<div><h4>'+g[0]+'</h4>'+g[1].map(l=>'<a href="#/erp/'+l[0]+'">'+l[1]+'</a>').join("")+'</div>').join("")+'</div></div>'+
    '<div class="card" style="margin-top:16px"><div class="row sp"><div><b>التدريب</b><div class="small mut">'+(d?'اليوم الحالي: '+esc(d.title)+' ('+dstr(d.date)+')':'لم تفتح حالة تدريب بعد.')+' · أنجزت '+Object.keys(eP().done).length+' من '+days().length+'</div></div><a class="btn" href="#/erp/cases">ملفات التدريب</a></div></div>';
  $("#nw").onclick=e=>{
    let mn=$("#nw-m");if(mn){mn.remove();return}
    mn=document.createElement("div");mn.id="nw-m";mn.className="card";mn.style.cssText="position:absolute;top:44px;inset-inline-end:0;z-index:15;display:grid;gap:2px;padding:8px;min-width:200px";
    mn.innerHTML=sysCreate().map(c=>'<a class="lk" style="padding:7px 10px;border-radius:8px;color:var(--ink);text-decoration:none" href="#/erp/'+c[0]+'">'+c[1]+'</a>').join("");
    e.target.parentNode.appendChild(mn);setTimeout(()=>document.addEventListener("click",()=>{const x=$("#nw-m");if(x)x.remove()},{once:true}),0);
  };
}

/* ---- قالب القوائم: بحث وفلاتر وفرز وترقيم؛ التصفية على الصفوف المحمّلة فقط ---- */
const LS={};
function sysList(o){
  const st=LS[o.id]=LS[o.id]||{q:"",s:"",d1:"",d2:"",sort:o.sort||null,dir:o.dir||-1,p:0},PS=20;
  $("#erpmain").innerHTML='<div class="pg-h"><div><div class="crumb">'+esc(o.mod||"")+'</div><h2>'+o.title+(o.badge?' <span class="chip gold">'+o.badge+'</span>':'')+'</h2></div><a class="btn pri" id="'+(o.newId||"ls-new")+'" href="'+o.newHref+'">+ جديد</a></div>'+
    '<div class="card" style="padding:0"><div class="tool" style="padding:12px 14px 0"><input type="text" class="q" id="ls-q" placeholder="بحث بالرقم أو الطرف…" value="'+esc(st.q)+'">'+
    '<select id="ls-s"><option value="">كل الحالات</option><option value="submitted">معتمد</option><option value="cancelled">ملغى</option></select>'+
    '<input type="date" id="ls-d1" title="من تاريخ" value="'+esc(st.d1)+'"><input type="date" id="ls-d2" title="إلى تاريخ" value="'+esc(st.d2)+'"><button class="btn" id="ls-x">مسح</button><span class="cnt" id="ls-c"></span></div>'+
    '<div class="tblw"><table class="lt" id="ls-t"></table></div><div class="pager" id="ls-p"></div></div>';
  $("#ls-s").value=st.s;
  const draw=()=>{
    let r=o.rows.filter(x=>(!st.q||o.search(x).toLowerCase().includes(st.q.toLowerCase()))&&(!st.s||o.status(x)===st.s)&&(!st.d1||o.date(x)>=st.d1)&&(!st.d2||o.date(x)<=st.d2));
    if(st.sort!==null){const c=o.cols[st.sort];r=r.slice().sort((a,b)=>{const x=c.s(a),y=c.s(b);return(x>y?1:x<y?-1:0)*st.dir})}
    const pages=Math.max(1,Math.ceil(r.length/PS));if(st.p>=pages)st.p=pages-1;
    const pg=r.slice(st.p*PS,st.p*PS+PS);
    $("#ls-t").innerHTML='<thead><tr>'+o.cols.map((c,i)=>'<th class="'+(c.n?"n":"")+(c.hs?" hs":"")+'" data-c="'+i+'">'+c.h+(st.sort===i?' <span class="ar">'+(st.dir>0?"▲":"▼")+'</span>':'')+'</th>').join("")+'</tr></thead><tbody>'+
      (pg.length?pg.map(x=>'<tr data-h="'+esc(o.href(x))+'" class="'+(o.status(x)==="cancelled"?"x":"")+'">'+o.cols.map(c=>'<td class="'+(c.n?"n":"")+(c.hs?" hs":"")+'">'+c.f(x)+'</td>').join("")+'</tr>').join(""):'<tr><td colspan="'+o.cols.length+'" class="mut" style="cursor:default">'+(o.rows.length?"لا نتائج مطابقة للتصفية.":"لا توجد مستندات بعد.")+'</td></tr>')+'</tbody>';
    $("#ls-c").textContent="عرض "+pg.length+" من "+r.length+(r.length!==o.rows.length?" (الإجمالي "+o.rows.length+")":"");
    $("#ls-p").innerHTML=pages>1?'<button class="btn" id="pv"'+(st.p?"":" disabled")+'>السابق</button><span>صفحة '+(st.p+1)+' من '+pages+'</span><button class="btn" id="nx"'+(st.p<pages-1?"":" disabled")+'>التالي</button>':'';
    $("#ls-t").querySelectorAll("th").forEach(h=>h.onclick=()=>{const i=+h.dataset.c;if(o.cols[i].s===undefined)return;if(st.sort===i)st.dir=-st.dir;else{st.sort=i;st.dir=1}draw()});
    $("#ls-t").querySelectorAll("tbody tr[data-h]").forEach(t=>t.onclick=e=>{if(e.target.closest("a"))return;location.hash=t.dataset.h});
    if($("#pv"))$("#pv").onclick=()=>{st.p--;draw()};if($("#nx"))$("#nx").onclick=()=>{st.p++;draw()};
  };
  const bind=(id,k)=>$(id).addEventListener("input",e=>{st[k]=e.target.value.trim();st.p=0;draw()});
  bind("#ls-q","q");bind("#ls-s","s");bind("#ls-d1","d1");bind("#ls-d2","d2");
  $("#ls-x").onclick=()=>{Object.assign(st,{q:"",s:"",d1:"",d2:"",p:0});$("#ls-q").value="";$("#ls-s").value="";$("#ls-d1").value="";$("#ls-d2").value="";draw()};
  draw();
}

/* رأس المستند: مسار التنقل والحالة */
function sysDocHead(o){
  return '<div class="pg-h"><div><div class="crumb"><a href="'+o.listHref+'">'+esc(o.mod||"")+'</a> ‹ <a href="'+o.listHref+'">'+esc(o.kind)+'</a></div><h2>'+esc(o.kind)+' '+esc(o.no)+'</h2></div>'+
    '<div class="row">'+o.chip+(o.badge?'<span class="chip gold">'+o.badge+'</span>':'')+'<a class="btn" href="'+o.listHref+'">القائمة</a></div></div>';
}
