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
    (isOwner()?'<a class="lk" href="#/cases-admin">'+ico("cases")+'إدارة الحالات</a>':"")+'<a class="lk" href="#/">'+ico("back")+'العودة إلى المنصة</a>';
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

/* ---- الصفحة الرئيسية: اختصارات يخصّصها المستخدم من كل الوحدات ----
   كل اختصار رابط فقط (قائمة أو «جديد»)؛ العدّاد يأتي من الخادم أو المحرك المحلي ولا يُعرض لما لا عدّاد له. تُحفظ القائمة في متصفح المستخدم لكل وضع (خلفية/محلي). */
let SC_EDIT=false;
const scKey=()=>API.on()?"b":"l";
const scDefault=()=>API.on()
  ?[...Object.keys(BK).map(k=>"bd/"+k),"customers","suppliers","items"]
  :["sales-order","sales-invoice","purchase-order","purchase-invoice","payment-entry","journal-entry","stock-transfer","customers","suppliers","items"];
function scCatalog(){
  const G=sysLinks().map(g=>({g:g.ar,items:g.links.map(l=>[l[0],l[1]])}));
  G.push({g:"إنشاء جديد",items:sysCreate().map(c=>[c[0],"جديد: "+c[1]])});
  G.push({g:"التدريب",items:[["cases","ملفات التدريب"]]});
  return G;
}
function scTitle(h){for(const g of scCatalog())for(const i of g.items)if(i[0]===h)return i[1];return null}
function scList(){
  const s=SYS();s.sc=s.sc||{};
  if(!Array.isArray(s.sc[scKey()]))return scDefault().map(h=>({h,t:scTitle(h)||h}));
  return s.sc[scKey()];
}
function scSave(list){const s=SYS();s.sc=s.sc||{};s.sc[scKey()]=list;saveP()}
async function scCounts(list){
  const on=API.on(),o={},hs=list.filter(x=>x.h).map(x=>x.h);
  if(on){
    await bMaster();
    const ks=[...new Set(hs.filter(h=>h.startsWith("bd/")&&BK[h.slice(3)]).map(h=>h.slice(3)))];
    const rs=await Promise.all(ks.map(k=>API.req("GET",API.co("/docs/"+k))));
    ks.forEach((k,i)=>o["bd/"+k]=rs[i].rows.filter(x=>x.status==="submitted").length);
    o.customers=BM.parties.filter(p=>p.kind==="customer").length;o.suppliers=BM.parties.filter(p=>p.kind==="supplier").length;o.items=BM.items.length;
  }else{
    const L=live(),c=t=>L.filter(x=>x.type===t).length,m=eM();
    ["sales-order","sales-invoice","purchase-order","purchase-invoice","payment-entry","journal-entry","stock-transfer"].forEach(t=>o[t]=c(t));
    o.customers=m.customers.length;o.suppliers=m.suppliers.length;o.items=m.items.length;
  }
  return o;
}
async function sysDash(){
  const tk=SYS_RT,on=API.on(),d=curDay();
  let counts={},okH="",warn="";
  const head='<div class="pg-h"><div><div class="crumb">النظام</div><h2>الرئيسية</h2></div><div class="row" style="position:relative"><button class="btn" id="sc-ed" aria-pressed="false">تخصيص الاختصارات</button><button class="btn pri" id="nw">+ جديد</button></div></div>';
  $("#erpmain").innerHTML=head+'<p class="mut">جارٍ تحميل الاختصارات…</p>';
  try{
    counts=await scCounts(scList());
    if(on){const cs=await API.req("GET",API.co("/reports/consistency"));
      okH='<a class="chip '+(cs.ok?"ok":"bad")+' chip big" href="#/erp/bd/checks">'+(cs.ok?"التقارير متناسقة مع الأستاذ":"يوجد عدم تناسق، افتح المطابقات")+'</a>'}
  }catch(e){warn=errBox(e)}
  if(tk!==SYS_RT||!$("#erpmain"))return;                /* غادر المستخدم الشاشة أثناء التحميل */
  const reps=on?[["الحسابات",[["tb","ميزان المراجعة"],["fs","القوائم المالية"],["gl","دفتر الأستاذ"],["coa","دليل الحسابات"],["bd/parties","أرصدة العملاء والموردين"],["bd/checks","المطابقات والتناسق"]]],["المخزون",[["bd/stock","رصيد المخزون"],["bd/moves","حركة المخزون"],["bd/count","الجرد والتسويات"]]]]
    :[["الحسابات",[["tb","ميزان المراجعة"],["gl","دفتر الأستاذ"],["coa","دليل الحسابات"],["fs","القوائم المالية"]]],["المخزون",[["stock-balance","رصيد المخزون"]]]];
  const lateCounts=async()=>{               /* العدّادات تصل بعد الرسم فلا تُبطئ الإضافة والترتيب */
    try{const c=await scCounts(scList());if(tk!==SYS_RT||!$("#sc-grid"))return;counts=c;
      document.querySelectorAll("#sc-grid .sc-t").forEach(a=>{const h=a.getAttribute("href").replace("#/erp/","");if(counts[h]!==undefined&&!a.querySelector("b")){const b=document.createElement("b");b.textContent=counts[h];a.insertBefore(b,a.querySelector(".sc-ctl"))}})}catch(e){}
  };
  const paint=()=>{
    const list=scList(),ed=SC_EDIT;
    const tile=(x,i)=>{
      const ctl=ed?'<span class="sc-ctl"><button type="button" data-a="pv" data-i="'+i+'" aria-label="تقديم" title="تقديم"'+(i?"":" disabled")+'>›</button><button type="button" data-a="nx" data-i="'+i+'" aria-label="تأخير" title="تأخير"'+(i<list.length-1?"":" disabled")+'>‹</button><button type="button" data-a="rm" data-i="'+i+'" aria-label="حذف" title="حذف">✕</button></span>':'';
      const dr=ed?' draggable="true" data-i="'+i+'"':'';
      if(x.sec!==undefined)return '<div class="sc-sec'+(ed?" ed":"")+'"'+dr+'><h3>'+esc(x.sec)+'</h3>'+ctl+'</div>';
      const t=scTitle(x.h)||x.t||x.h,n=counts[x.h],isNew=/\/new$/.test(x.h);
      return '<a class="sc-t'+(ed?" ed":"")+'" href="#/erp/'+esc(x.h)+'"'+dr+'><span>'+esc(t)+'</span>'+(n!==undefined?'<b>'+n+'</b>':isNew?'<b class="pl">+</b>':'')+ctl+'</a>';
    };
    let picker="";
    if(ed){
      const have=new Set(list.filter(x=>x.h).map(x=>x.h));
      picker='<div class="card" id="sc-pk" style="margin-top:14px"><div class="row sp" style="margin-bottom:8px"><b>أضف اختصارًا من أي وحدة</b><input type="text" class="q" id="sc-q" placeholder="ابحث…" style="max-width:220px"></div>'+
        scCatalog().map(g=>'<div class="sc-g" data-g><h4>'+esc(g.g)+'</h4><div class="sc-opts">'+g.items.map(i=>'<button type="button" class="btn sc-o" data-h="'+esc(i[0])+'"'+(have.has(i[0])?" disabled":"")+'>'+(have.has(i[0])?"✓ ":"+ ")+esc(i[1])+'</button>').join("")+'</div></div>').join("")+
        '<div class="row" style="gap:8px;margin-top:12px;flex-wrap:wrap"><input type="text" id="sc-sec" placeholder="عنوان قسم (مثل: يوميتي)" style="max-width:240px"><button type="button" class="btn" id="sc-addsec">+ عنوان</button><div class="sp1"></div><button type="button" class="btn" id="sc-rs">استعادة الافتراضي</button></div></div>';
    }
    $("#erpmain").innerHTML=head+warn+(okH?'<div style="margin-bottom:12px">'+okH+'</div>':'')+
      '<div class="row sp" style="margin:6px 0 10px"><h3 style="margin:0">اختصاراتك</h3>'+(ed?'<span class="small mut">رتّب بالسحب أو بالأسهم، وأضف من الأسفل</span>':'')+'</div>'+
      '<div class="sc-grid kp2" id="sc-grid">'+(list.length?list.map(tile).join(""):'<p class="mut">لا اختصارات. اضغط «تخصيص الاختصارات» وأضف ما تريد.</p>')+'</div>'+picker+
      (ed?'':'<h3 style="margin:22px 0 10px">التقارير</h3><div class="card"><div class="rep">'+reps.map(g=>'<div><h4>'+g[0]+'</h4>'+g[1].map(l=>'<a href="#/erp/'+l[0]+'">'+l[1]+'</a>').join("")+'</div>').join("")+'</div></div>'+
      '<div class="card" style="margin-top:16px"><div class="row sp"><div><b>التدريب</b><div class="small mut">'+(d?'اليوم الحالي: '+esc(d.title)+' ('+dstr(d.date)+')':'لم تفتح حالة تدريب بعد.')+' · أنجزت '+Object.keys(eP().done).length+' من '+days().length+'</div></div><a class="btn" href="#/erp/cases">ملفات التدريب</a></div></div>');
    const b=$("#sc-ed");b.textContent=ed?"تم":"تخصيص الاختصارات";b.setAttribute("aria-pressed",ed);b.classList.toggle("pri",ed);
    b.onclick=()=>{SC_EDIT=!SC_EDIT;paint();lateCounts()};
    $("#nw").onclick=e=>{
      let mn=$("#nw-m");if(mn){mn.remove();return}
      mn=document.createElement("div");mn.id="nw-m";mn.className="card";mn.style.cssText="position:absolute;top:44px;inset-inline-end:0;z-index:15;display:grid;gap:2px;padding:8px;min-width:200px";
      mn.innerHTML=sysCreate().map(c=>'<a class="lk" style="padding:7px 10px;border-radius:8px;color:var(--ink);text-decoration:none" href="#/erp/'+c[0]+'">'+c[1]+'</a>').join("");
      e.target.parentNode.appendChild(mn);setTimeout(()=>document.addEventListener("click",()=>{const x=$("#nw-m");if(x)x.remove()},{once:true}),0);
    };
    if(!ed)return;
    const mv=(i,j)=>{const l=scList().slice();if(j<0||j>=l.length||i===j)return;const [x]=l.splice(i,1);l.splice(j,0,x);scSave(l);paint()};
    $("#sc-grid").querySelectorAll(".sc-ctl button").forEach(bt=>bt.onclick=e=>{e.preventDefault();e.stopPropagation();const i=+bt.dataset.i,a=bt.dataset.a,l=scList().slice();
      if(a==="pv")mv(i,i-1);else if(a==="nx")mv(i,i+1);else{l.splice(i,1);scSave(l);paint()}});
    $("#sc-grid").querySelectorAll("[draggable]").forEach(el=>{
      el.addEventListener("click",e=>e.preventDefault());
      el.addEventListener("dragstart",e=>{e.dataTransfer.setData("text/plain",el.dataset.i);e.dataTransfer.effectAllowed="move"});
      el.addEventListener("dragover",e=>{e.preventDefault();el.classList.add("over")});
      el.addEventListener("dragleave",()=>el.classList.remove("over"));
      el.addEventListener("drop",e=>{e.preventDefault();mv(+e.dataTransfer.getData("text/plain"),+el.dataset.i)})});
    $("#sc-pk").querySelectorAll(".sc-o").forEach(bt=>bt.onclick=()=>{const l=scList().slice(),h=bt.dataset.h;if(l.some(x=>x.h===h))return;l.push({h,t:scTitle(h)||h});scSave(l);paint();lateCounts()});
    $("#sc-addsec").onclick=()=>{const v=$("#sc-sec").value.trim();if(!v)return;const l=scList().slice();l.push({sec:v});scSave(l);paint()};
    $("#sc-rs").onclick=()=>{const s=SYS();if(s.sc)delete s.sc[scKey()];saveP();paint();lateCounts()};
    $("#sc-q").oninput=e=>{const q=e.target.value.trim();$("#sc-pk").querySelectorAll(".sc-o").forEach(o=>o.hidden=!!q&&!o.textContent.includes(q));$("#sc-pk").querySelectorAll("[data-g]").forEach(g=>g.hidden=![...g.querySelectorAll(".sc-o")].some(o=>!o.hidden))};
  };
  paint();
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

/* ---- قالب عرض البيانات الأساسية بعدة طرق: قائمة / شجري / بطاقات / تقرير (عرض فقط، لا يغيّر أي بيانات) ---- */
const VW_MODES={list:"قائمة",tree:"شجري",cards:"بطاقات",report:"تقرير"};
function sysViews(o){
  const modes=["list","tree","cards","report"].filter(m=>({list:o.cols,tree:o.parent,cards:o.card,report:o.group})[m]);
  const V=SYS().vw=SYS().vw||{};
  const st=o.st||(o.st={q:"",sort:null,dir:1,shut:{}});
  let mode=modes.includes(V[o.id])?V[o.id]:modes[0];
  const txt=h=>{const t=document.createElement("div");t.innerHTML=h;return t.textContent.trim()};
  const bySearch=r=>!st.q||o.search(r).toLowerCase().includes(st.q.toLowerCase());
  $("#erpmain").innerHTML='<div class="pg-h"><div><div class="crumb">'+esc(o.mod||"")+'</div><h2>'+o.title+(o.badge?' <span class="chip gold">'+o.badge+'</span>':'')+'</h2></div>'+
    '<div class="row">'+[].concat(o.add||[]).map((a,i)=>'<button class="btn pri vw-add" data-i="'+i+'" type="button" aria-expanded="false">'+a.label+'</button>').join("")+'<div class="seg vw-sw" role="group" aria-label="طريقة العرض">'+modes.map(m=>'<button type="button" data-m="'+m+'" aria-pressed="false">'+VW_MODES[m]+'</button>').join("")+'</div></div></div><div id="vw-form"></div>'+
    '<div class="card" style="padding:12px 14px"><div class="tool"><input type="text" class="q" id="vw-q" placeholder="بحث…" value="'+esc(st.q)+'">'+
    '<button class="btn" id="vw-ex" type="button" hidden>فتح الكل</button><button class="btn" id="vw-co" type="button" hidden>طي الكل</button>'+
    '<button class="btn" id="vw-csv" type="button">تصدير CSV</button><span class="cnt" id="vw-c"></span></div><div id="vw-b"></div></div>';
  const rows=()=>o.rows.filter(bySearch);
  const tbl=(rs,foot)=>'<div class="tblw"><table class="tbl vw-t"><thead><tr>'+o.cols.map((c,i)=>'<th class="'+(c.n?"n":"")+'" data-c="'+i+'"'+(c.s?' tabindex="0"':'')+'>'+c.h+(st.sort===i?' <span class="ar">'+(st.dir>0?"▲":"▼")+'</span>':'')+'</th>').join("")+''+(o.edit?'<th></th>':'')+'</tr></thead><tbody>'+
    (rs.length?rs.map(x=>'<tr'+(o.href?' data-h="'+esc(o.href(x))+'"':'')+'>'+o.cols.map(c=>'<td class="'+(c.n?"n":"")+'">'+c.f(x)+'</td>').join("")+(o.edit?'<td class="vw-eb">'+(o.edit.can(x)?'<button class="btn small vw-ed" type="button" data-k="'+esc(o.key?o.key(x):(x.code!==undefined?x.code:x.id))+'" aria-label="تعديل">تعديل</button>':'')+'</td>':'')+'</tr>').join(""):'<tr><td colspan="'+(o.cols.length+(o.edit?1:0))+'" class="mut">لا توجد بيانات مطابقة.</td></tr>')+(foot||"")+'</tbody></table></div>';
  const sorted=rs=>{if(st.sort===null)return rs;const c=o.cols[st.sort];return rs.slice().sort((a,b)=>{const x=c.s(a),y=c.s(b);return(x>y?1:x<y?-1:0)*st.dir})};
  const sums=rs=>o.cols.map(c=>c.sum?rs.reduce((a,x)=>a+(+c.sum(x)||0),0):null);
  const sumRow=(lab,rs,cls)=>{const s=sums(rs);return s.some(v=>v!==null)?'<tr class="'+cls+'">'+o.cols.map((c,i)=>'<td class="'+(c.n?"n":"")+'">'+(i===0?lab:(s[i]===null?"":fmt(s[i])))+'</td>').join("")+'</tr>':""};
  const draw=()=>{
    const rs=rows(),b=$("#vw-b");
    $("#vw-c").textContent=rs.length+" من "+o.rows.length;
    $("#vw-ex").hidden=$("#vw-co").hidden=mode!=="tree";
    document.querySelectorAll(".vw-sw button").forEach(x=>x.setAttribute("aria-pressed",x.dataset.m===mode));
    if(mode==="list"){b.innerHTML=tbl(sorted(rs),o.cols.some(c=>c.sum)?sumRow("الإجمالي",rs,"tot"):"")}
    else if(mode==="cards"){b.innerHTML='<div class="vw-cards">'+(rs.length?rs.map(x=>'<div class="vw-card"'+(o.href?' data-h="'+esc(o.href(x))+'"':'')+'>'+o.card(x)+'</div>').join(""):'<p class="mut">لا توجد بيانات مطابقة.</p>')+'</div>'}
    else if(mode==="report"){
      const g=new Map();rs.forEach(x=>{const k=o.group(x);if(!g.has(k.k))g.set(k.k,{l:k.label,r:[]});g.get(k.k).r.push(x)});
      b.innerHTML=g.size?[...g.entries()].sort((a,c)=>a[0]>c[0]?1:-1).map(([k,v])=>'<h3 class="vw-g">'+esc(v.l)+' <span class="mut small">('+v.r.length+')</span></h3>'+tbl(sorted(v.r),sumRow("إجمالي المجموعة",v.r,"tot"))).join("")+(o.cols.some(c=>c.sum)?'<div class="tblw"><table class="tbl">'+sumRow("الإجمالي العام",rs,"tot")+'</table></div>':""):'<p class="mut">لا توجد بيانات مطابقة.</p>';
    }else{
      const TR=o.treeRows||o.rows,kids=new Map(),keys=new Set(TR.map(o.key));
      TR.forEach(x=>{let p=o.parent(x);if(p!==null&&!keys.has(p))p=null;if(!kids.has(p))kids.set(p,[]);kids.get(p).push(x)});
      const hit=new Set();
      if(st.q){const par=new Map(TR.map(x=>[o.key(x),o.parent(x)]));rs.forEach(x=>{let k=o.key(x);while(k!==null&&k!==undefined&&!hit.has(k)){hit.add(k);k=par.get(k)}})}
      const out=[],walk=(p,d)=>{(kids.get(p)||[]).forEach(x=>{const k=o.key(x),has=(kids.get(k)||[]).length>0;if(st.q&&!hit.has(k))return;const shut=!st.q&&st.shut[k];
        out.push('<div class="vw-n" role="treeitem" style="--d:'+d+'"'+(has?' aria-expanded="'+!shut+'"':'')+'>'+(has?'<button type="button" class="vw-tg" data-k="'+esc(k)+'" aria-label="فتح أو طي">'+(shut?"▸":"▾")+'</button>':'<span class="vw-tg"></span>')+
          '<span class="vw-l"'+(o.href?' data-h="'+esc(o.href(x))+'"':'')+'>'+o.label(x)+'</span>'+(o.tcell?'<span class="vw-x">'+o.tcell(x)+'</span>':'')+(o.edit&&!x.virt&&o.edit.can(x)?'<button class="btn small vw-ed" type="button" data-k="'+esc(o.key(x))+'" aria-label="تعديل">تعديل</button>':'')+'</div>');if(has&&!shut)walk(k,d+1)})};
      walk(null,0);b.innerHTML='<div class="vw-tree" role="tree">'+(out.join("")||'<p class="mut">لا توجد بيانات مطابقة.</p>')+'</div>';
    }
    b.querySelectorAll("th[data-c]").forEach(h=>h.onclick=()=>{const i=+h.dataset.c;if(!o.cols[i].s)return;if(st.sort===i)st.dir=-st.dir;else{st.sort=i;st.dir=1}draw()});
    b.querySelectorAll("[data-h]").forEach(t=>t.onclick=e=>{if(e.target.closest("a,button"))return;location.hash=t.dataset.h});
    if(o.edit)b.querySelectorAll(".vw-ed").forEach(t=>t.onclick=e=>{e.stopPropagation();const x=(o.treeRows||o.rows).find(r=>String(o.key?o.key(r):(r.code!==undefined?r.code:r.id))===t.dataset.k);if(x)sysAddWire(Object.assign({},o.edit.form(x),{now:true}),"e"+t.dataset.k)});
    b.querySelectorAll(".vw-tg[data-k]").forEach(t=>t.onclick=()=>{st.shut[t.dataset.k]=!st.shut[t.dataset.k];draw()});
  };
  document.querySelectorAll(".vw-sw button").forEach(x=>x.onclick=()=>{mode=x.dataset.m;V[o.id]=mode;saveP();draw()});
  $("#vw-q").addEventListener("input",e=>{st.q=e.target.value.trim();draw()});
  $("#vw-ex").onclick=()=>{st.shut={};draw()};
  $("#vw-co").onclick=()=>{const k=new Set((o.treeRows||o.rows).map(o.parent).filter(p=>p!==null));k.forEach(x=>st.shut[x]=true);draw()};
  $("#vw-csv").onclick=()=>{
    const rs=sorted(rows()),q=v=>'"'+String(v).replace(/"/g,'""')+'"';
    const lines=[o.cols.map(c=>q(txt(c.h))).join(",")].concat(rs.map(x=>o.cols.map(c=>q(c.t?c.t(x):txt(c.f(x)))).join(",")));
    const a=document.createElement("a");a.href=URL.createObjectURL(new Blob(["﻿"+lines.join("\r\n")],{type:"text/csv;charset=utf-8"}));a.download=(o.id||"data")+".csv";a.click();setTimeout(()=>URL.revokeObjectURL(a.href),2000);
  };
  if(o.add)[].concat(o.add).forEach((a,i)=>sysAddWire(a,i));
  draw();
}

/* نموذج «إضافة» داخل صفحة العرض: الحقول من o.add.fields، والإرسال يمرّ بالخادم (أو بالمحرك المحلي) ثم تُعاد الصفحة */
function sysAddWire(A,idx){
  const box=$("#vw-form"),btn=document.querySelector('.vw-add[data-i="'+idx+'"]')||document.createElement("button");
  const fld=f=>'<div class="fld'+(f.wide?" wide":"")+'"><label for="af-'+f.k+'">'+esc(f.label)+(f.req?' <span class="mut">*</span>':'')+'</label>'+
    (f.opts?'<select id="af-'+f.k+'">'+(f.opts.length&&f.blank?'<option value="">'+esc(f.blank)+'</option>':'')+f.opts.map(x=>'<option value="'+esc(x[0])+'"'+(String(x[0])===String(f.v)?" selected":"")+'>'+esc(x[1])+'</option>').join("")+'</select>':
    '<input id="af-'+f.k+'" '+(f.ltr?'dir="ltr" ':'')+'inputmode="'+(f.num?"decimal":"text")+'" placeholder="'+esc(f.ph||"")+'" value="'+esc(f.v==null?"":f.v)+'" autocomplete="off">')+(f.hint?'<small class="mut">'+esc(f.hint)+'</small>':'')+'</div>';
  const close=()=>{box.innerHTML="";box.dataset.o="";document.querySelectorAll(".vw-add").forEach(b=>b.setAttribute("aria-expanded","false"))};
  btn.onclick=()=>{
    const same=box.dataset.o===String(idx);close();if(same)return;
    box.dataset.o=String(idx);btn.setAttribute("aria-expanded","true");
    box.innerHTML='<div class="dpage" data-dc="'+docColor()+'" style="margin:0 0 14px;padding:0;min-height:0;box-shadow:none;background:none">'+fSec(1,A.title,fGrid(A.fields().map(fld).join("")),A.hint)+
      '<div class="fm-bar" style="margin-top:10px"><button class="btn pri" id="af-go" type="button">حفظ</button><button class="btn" id="af-x" type="button">إلغاء</button><span id="af-m" role="alert"></span></div></div>';
    $("#af-x").onclick=close;
    const first=box.querySelector("input,select");if(first)first.focus();
    const go=async()=>{
      const v={};A.fields().forEach(f=>v[f.k]=($("#af-"+f.k).value||"").trim());
      const miss=A.fields().find(f=>f.req&&!v[f.k]);
      if(miss){$("#af-m").innerHTML='<span class="msg bad">'+esc(miss.label)+" مطلوب.</span>";$("#af-"+miss.k).focus();return}
      const g=$("#af-go");g.disabled=true;
      try{await A.submit(v);await A.done()}catch(e){g.disabled=false;$("#af-m").innerHTML=errBox(e)}
    };
    $("#af-go").onclick=go;
    box.onkeydown=e=>{if(e.key==="Enter"&&e.target.tagName!=="SELECT"){e.preventDefault();go()}if(e.key==="Escape")close()};
  };
  if(A.now){box.dataset.o="";btn.onclick();box.scrollIntoView({block:"nearest"})}
}


/* ---- أقسام نموذج المستند (على نمط ERPNext): كل قسم بطاقة بعنوان ورقم وحقول مرتبة في شبكة ---- */
function fSec(n,title,body,hint){
  return '<section class="fsec"><div class="fsec-h"><span class="fsec-n">'+n+'</span><h3>'+esc(title)+'</h3>'+(hint?'<span class="fsec-t">'+esc(hint)+'</span>':'')+'</div><div class="fsec-b">'+body+'</div></section>';
}
function fGrid(inner){return '<div class="fgrid">'+inner+'</div>'}

/* ---- منتقي لون المستند: يحفظ الاختيار في تفضيلات المستخدم ويطبّقه فورًا على كل المستندات ---- */
const DOC_COLORS=[["dark","داكن (الافتراضي)","#0e1830"],["white","أبيض","#ffffff"],["yellow","أصفر","#fff3c4"],["green","أخضر","#dff3e4"],["blue","أزرق","#dde9fb"],["rose","وردي","#fce0e8"],["violet","بنفسجي","#e8e1fa"],["gray","رمادي","#e7ebf2"]];
function docColor(){return DOC_COLORS.some(x=>x[0]===P.docColor)?P.docColor:"dark"}
function fPick(){
  const c=docColor();
  return '<div class="dcp" id="dcp" role="group" aria-label="لون خلفية المستند"><small>خلفية المستند</small>'+DOC_COLORS.map(x=>'<button type="button" data-c="'+x[0]+'" title="'+x[1]+'" aria-label="'+x[1]+'" aria-pressed="'+(x[0]===c)+'" class="'+(x[0]===c?"on":"")+'" style="background:'+x[2]+'"></button>').join("")+'</div>';
}
function fPickWire(){
  document.querySelectorAll("#dcp button").forEach(b=>b.onclick=()=>{P.docColor=b.dataset.c;saveP();const pg=document.querySelector(".dpage");if(pg)pg.dataset.dc=docColor();document.querySelectorAll("#dcp button").forEach(x=>{const on=x===b;x.classList.toggle("on",on);x.setAttribute("aria-pressed",on)})});
}
