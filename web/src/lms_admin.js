/* ===== إدارة الدورات (للمالك): شجرة قسم ← دورة ← موضوع ← درس + محرر الاختبار ===== */
let LA={nodes:[],f:null};
const KIND_AR={section:"قسم",course:"دورة",topic:"موضوع",lesson:"درس"};
const CHILD_KINDS={section:["course"],course:["topic","lesson"],topic:["lesson"],lesson:[]};
const QT_AR={mcq:"اختيار من متعدد",tf:"صح أو خطأ",entry:"قيد محاسبي (يُصحَّح تلقائيًا)",case:"حالة من المنصة"};
const laKids=(pid,kind)=>LA.nodes.filter(n=>n.parent_id===pid&&(!kind||n.kind===kind)).sort((a,b)=>a.sort-b.sort||a.id-b.id);
const laGet=(o,p)=>p.split(".").reduce((a,k)=>a==null?a:a[k],o);
function laSet(o,p,v){const ks=p.split(".");const last=ks.pop();const t=ks.reduce((a,k)=>a[k],o);t[last]=v}
const laTabs='<div class="row" style="margin-top:12px"><a class="btn" href="#/cases-admin">قيود سريعة</a><button class="btn pri" disabled>الدورات</button><a class="btn" href="#/trainees-admin">المتدربون</a></div>';

async function vLmsAdmin(){
  const c=API.cfg();
  const page=h=>{$("#app").innerHTML='<div class="row sp"><h1 style="font-size:30px">إدارة الدورات</h1><span class="chip gold">مدير المنصة</span></div>'+laTabs+h};
  if(!c.token){page('<div class="card" style="margin-top:14px"><p>سجّل الدخول في «الربط بالخلفية» بحساب مدير المنصة أولًا.</p><a class="btn pri" href="#/erp/backend">الربط بالخلفية</a></div>');return}
  page('<p class="mut" style="margin-top:14px">جارٍ التحميل من الخادم…</p>');
  try{LA.nodes=(await API.req("GET","/api/admin/lms")).nodes}catch(e){page('<div class="card" style="margin-top:14px">'+errBox(e)+'</div>');return}
  LA.f=null;laList();
}
function laRowHtml(n,depth){
  const d=n.data||{},kids=LA.nodes.filter(x=>x.parent_id===n.id),nl=n.kind==="course"?LA.nodes.filter(x=>x.kind==="lesson"&&(x.parent_id===n.id||kids.some(k=>k.id===x.parent_id))).length:0;
  const chips=(n.active?'<span class="chip ok">منشور</span>':'<span class="chip">مسودة</span>')+(d.exam&&d.exam.on?' <span class="chip gold">اختبار '+d.exam.questions.length+' سؤال</span>':"")+(d.video?' <span class="chip">فيديو</span>':"")+(n.kind==="course"?' <span class="chip">'+nl+' درس</span>'+(d.lock&&d.lock!=="none"?' <span class="chip">قفل</span>':""):"")+(d.skip?' <span class="chip">تخطٍّ</span>':"");
  const add=CHILD_KINDS[n.kind].map(k=>'<button class="btn small" data-la="add" data-id="'+n.id+'" data-k="'+k+'">+ '+KIND_AR[k]+'</button>').join("");
  return'<div class="la-row" style="display:flex;flex-wrap:wrap;gap:8px;align-items:center;justify-content:space-between;padding:8px 0;border-bottom:1px solid var(--line);padding-inline-start:'+(depth*22)+'px"><span><span class="chip">'+KIND_AR[n.kind]+'</span> <b>'+esc(n.title)+'</b> '+chips+'</span><span class="row" style="gap:4px"><button class="btn small" data-la="up" data-id="'+n.id+'" aria-label="تقديم">↑</button><button class="btn small" data-la="down" data-id="'+n.id+'" aria-label="تأخير">↓</button><button class="btn small" data-la="edit" data-id="'+n.id+'">تعديل</button><button class="btn small" data-la="tg" data-id="'+n.id+'" data-v="'+(n.active?0:1)+'">'+(n.active?"إلغاء النشر":"نشر")+'</button>'+add+'<button class="btn small" data-la="del" data-id="'+n.id+'">حذف</button></span></div>';
}
function laTree(n,depth){
  let h=laRowHtml(n,depth);
  laKids(n.id,"course").concat(laKids(n.id,"topic"),laKids(n.id,"lesson")).forEach(k=>{h+=laTree(k,depth+1)});
  return h;
}
function laList(){
  const secs=laKids(null,"section"),loose=laKids(null,"course"),hasCourses=LA.nodes.some(n=>n.kind==="course");
  $("#app").innerHTML='<div class="row sp"><h1 style="font-size:30px">إدارة الدورات</h1><span class="chip gold">مدير المنصة</span></div>'+laTabs+
   '<div class="row" style="margin-top:12px"><button class="btn pri" data-la="new" data-k="section">+ قسم</button><button class="btn" data-la="new" data-k="course">+ دورة</button>'+(hasCourses?"":'<button class="btn gold" id="la-imp">نقل الدورات الحالية (9) لأعدّلها</button>')+'<a class="btn" href="#/courses">معاينة صفحة الدورات</a></div>'+
   '<div class="card" style="margin-top:14px"><p class="mut small">القسم يشبه قائمة تشغيل: يجمع دورات ويمكن أن يكون له اختبار نهائي مستقل. الدورة تحوي مواضيع (الفهرس) ودروسًا، ولكل مستوى اختبار اختياري. المسودة لا يراها غيرك حتى تنشرها، ولا يظهر الابن إن كان أبوه مسودة.</p></div>'+
   '<div class="card" style="margin-top:14px;padding:6px 18px" id="la-tree">'+(secs.length||loose.length?secs.map(s=>laTree(s,0)).join("")+(loose.length?'<div class="mut small" style="padding:10px 0 2px">دورات بلا قسم</div>'+loose.map(c=>laTree(c,0)).join(""):""):'<p class="mut" style="padding:12px 0">لا دورات بعد. اضغط «+ قسم» أو «+ دورة»'+(hasCourses?"":"، أو انقل الدورات الحالية لتعدّلها")+'.</p>')+'</div><div id="la-msg" style="margin-top:10px" role="alert"></div>';
  const refresh=async()=>{LA.nodes=(await API.req("GET","/api/admin/lms")).nodes;await loadLms();laList()};
  const run=async fn=>{try{const note=await fn();await refresh();if(note)$("#la-msg").innerHTML=note}catch(e){$("#la-msg").innerHTML=errBox(e)}};
  document.querySelectorAll("[data-la]").forEach(b=>b.onclick=()=>{
    const id=+b.dataset.id,a=b.dataset.la;
    if(a==="new")laOpen({kind:b.dataset.k,parent_id:null});
    else if(a==="add")laOpen({kind:b.dataset.k,parent_id:id});
    else if(a==="edit")laOpen(LA.nodes.find(n=>n.id===id));
    else if(a==="up"||a==="down")run(()=>API.req("POST","/api/admin/lms/"+id+"/move",{dir:a}));
    else if(a==="tg")run(()=>API.req("PUT","/api/admin/lms/"+id,{active:b.dataset.v==="1"}));
    else if(a==="del"){const n=LA.nodes.find(x=>x.id===id);if(confirm("حذف «"+n.title+"» وكل ما بداخله؟ لا يمكن التراجع."))run(()=>API.req("DELETE","/api/admin/lms/"+id))}
  });
  if($("#la-imp"))$("#la-imp").onclick=()=>run(async()=>{const r=await API.req("POST","/api/admin/lms/import",{publish:true});return'<div class="msg ok">نُقلت '+r.imported+' دورات. تقدّم المتدربين محفوظ، وتستطيع الآن تعديل كل شيء.</div>'});
}

/* ---- النموذج ---- */
function laBlank(k,parent){
  const d={desc:""};
  if(k==="section")Object.assign(d,{audience:"",skip:false});
  if(k==="course")Object.assign(d,{co:"trade",level:"beginner",price:0,free:true,lock:"none",skip:false,cert:true});
  if(k==="lesson")Object.assign(d,{min:0,video:"",watch:0,free:true,unlock_on_pass:true,body:[],cases:[]});
  return{id:null,kind:k,parent_id:parent,title:"",active:false,data:d};
}
function laOpen(n){
  const f=n.id?JSON.parse(JSON.stringify(n)):laBlank(n.kind,n.parent_id);
  f.data=f.data||{};
  const e=f.data.exam||{};
  f.data.exam={on:!!e.on,title:e.title||"",count:e.count||10,pass:e.pass==null?70:e.pass,attempts:e.attempts||0,time:e.time||0,show:e.show||"end",shuffle:e.shuffle!==false,
    questions:(e.questions||[]).map(q=>q.t==="entry"?{...q,lines:(q.entries[0]||[]).map(l=>({a:l.a,d:l.d?String(l.d):"",c:l.c?String(l.c):""}))}:{...q})};
  if(f.kind==="lesson"){f.data.body_t=(f.data.body||[]).join("\n");f.data.cases_t=(f.data.cases||[]).join(", ")}
  LA.f=f;laForm();
}
const laIn=(label,p,val,opt)=>'<div class="fld'+(opt&&opt.wide?" wide":"")+'"><label>'+label+'</label><input data-p="'+p+'" value="'+esc(String(val==null?"":val))+'"'+(opt&&opt.num?' inputmode="numeric"':"")+(opt&&opt.ph?' placeholder="'+esc(opt.ph)+'"':"")+'></div>';
const laTa=(label,p,val,rows)=>'<div class="fld wide"><label>'+label+'</label><textarea rows="'+(rows||3)+'" data-p="'+p+'">'+esc(val||"")+'</textarea></div>';
const laCk=(label,p,val)=>'<div class="fld"><label><input type="checkbox" data-p="'+p+'"'+(val?" checked":"")+'> '+label+'</label></div>';
const laSel=(label,p,val,opts)=>'<div class="fld"><label>'+label+'</label><select data-p="'+p+'">'+opts.map(o=>'<option value="'+o[0]+'"'+(String(o[0])===String(val)?" selected":"")+'>'+esc(o[1])+'</option>').join("")+'</select></div>';
function laQ(q,i){
  const P0="data.exam.questions."+i+".",ch=DATA[q.co||"trade"].chart,accs=Object.entries(ch).sort();
  let b="";
  if(q.t==="mcq")b=laTa("نص السؤال",P0+"q",q.q,2)+'<div class="fld wide"><label>الخيارات (حدّد الصحيح، ويجوز أكثر من واحد)</label>'+q.opts.map((o,j)=>'<div class="row" style="margin-top:4px"><input type="checkbox" data-mk="'+i+'" data-j="'+j+'"'+(q.ans.includes(j)?" checked":"")+' aria-label="صحيح"><input style="flex:1" data-p="'+P0+'opts.'+j+'" value="'+esc(o)+'"><button class="btn small" data-qa="rmopt" data-i="'+i+'" data-j="'+j+'">×</button></div>').join("")+'<button class="btn small" style="margin-top:6px" data-qa="addopt" data-i="'+i+'">+ خيار</button></div>';
  else if(q.t==="tf")b=laTa("نص العبارة",P0+"q",q.q,2)+laSel("الإجابة الصحيحة",P0+"ans",String(q.ans),[["true","صح"],["false","خطأ"]]);
  else if(q.t==="entry")b=laSel("النشاط",P0+"co",q.co||"trade",Object.entries(DATA).map(([k,v])=>[k,v.name]))+laTa("الموقف",P0+"q",q.q,2)+
    '<div class="fld wide"><label>القيد الصحيح (يجب أن يتوازن)</label>'+q.lines.map((l,j)=>'<div class="row" style="margin-top:4px"><select style="flex:2" data-p="'+P0+'lines.'+j+'.a"><option value="">— الحساب —</option>'+accs.map(([k,n])=>'<option value="'+k+'"'+(k===l.a?" selected":"")+'>'+k+" — "+esc(n)+'</option>').join("")+'</select><input style="flex:1" placeholder="مدين" inputmode="decimal" data-p="'+P0+'lines.'+j+'.d" value="'+esc(l.d)+'"><input style="flex:1" placeholder="دائن" inputmode="decimal" data-p="'+P0+'lines.'+j+'.c" value="'+esc(l.c)+'"><button class="btn small" data-qa="rmline" data-i="'+i+'" data-j="'+j+'">×</button></div>').join("")+'<button class="btn small" style="margin-top:6px" data-qa="addline" data-i="'+i+'">+ سطر</button></div>';
  else if(q.t==="case")b=laSel("النشاط",P0+"co",q.co||"trade",Object.entries(DATA).map(([k,v])=>[k,v.name]))+'<div class="fld"><label>رمز الحالة (من «قيود سريعة»)</label><input list="la-cl-'+i+'" data-p="'+P0+'code" value="'+esc(q.code||"")+'"><datalist id="la-cl-'+i+'">'+caseList(q.co||"trade").map(c=>'<option value="'+c.code+'">'+esc(c.situation.slice(0,50))+'</option>').join("")+'</datalist></div>';
  b+=laTa("شرح الإجابة (يظهر للمتدرب بعد الحل، اختياري)",P0+"why",q.why,2);
  return'<div class="card" style="margin-top:10px"><div class="row sp"><b>سؤال '+(i+1)+' · '+QT_AR[q.t]+'</b><span class="row" style="gap:4px"><button class="btn small" data-qa="up" data-i="'+i+'">↑</button><button class="btn small" data-qa="down" data-i="'+i+'">↓</button><button class="btn small" data-qa="del" data-i="'+i+'">حذف</button></span></div><div class="fgrid">'+b+'</div></div>';
}
function laForm(){
  const f=LA.f,d=f.data,ex=d.exam,k=f.kind,secs=LA.nodes.filter(n=>n.kind==="section");
  let h='<a href="#/courses-admin" class="small" id="la-back">← الدورات</a><h1 style="font-size:26px;margin:8px 0">'+(f.id?"تعديل ":"إضافة ")+KIND_AR[k]+'</h1>';
  let g=laIn("العنوان <span class='mut'>*</span>","title",f.title,{wide:true})+laTa("الوصف","data.desc",d.desc,3);
  if(k==="section")g+=laIn("الفئة (مثل: لغير الماليين)","data.audience",d.audience)+laCk("اختبار القسم يتيح تخطّي كل دورات القسم","data.skip",d.skip);
  if(k==="course"){
    g+=laSel("القسم","parent_id",f.parent_id==null?"":f.parent_id,[["","بلا قسم"]].concat(secs.map(s=>[s.id,s.title])))+laSel("النشاط (للحالات المرتبطة بالدروس)","data.co",d.co,Object.entries(DATA).map(([a,v])=>[a,v.name]))+
      laSel("المستوى","data.level",d.level,[["beginner","مبتدئ"],["intermediate","متوسط"],["advanced","متقدم"]])+laIn("السعر (ر.س)","data.price",d.price,{num:true})+
      laSel("قفل الدروس","data.lock",d.lock,[["none","بلا قفل: كل الدروس مفتوحة"],["done","يُقفل الدرس حتى إنهاء الذي قبله"],["pass","يُقفل حتى النجاح في اختبار الدرس السابق"]])+
      laCk("مجانية للجميع (وإلا تظهر لصاحب الباقة المجانية مقفلة عدا الدروس المجانية)","data.free",d.free)+laCk("اختبار الدورة يتيح تخطّيها (يُعلَّم كل دروسها مكتملة)","data.skip",d.skip)+laCk("تُمنح شهادة عند النجاح في اختبار الدورة","data.cert",d.cert);
  }
  if(k==="lesson"){
    const par=f.parent_id,opts=[];LA.nodes.filter(n=>n.kind==="course").forEach(c=>{opts.push([c.id,c.title]);laKids(c.id,"topic").forEach(t=>opts.push([t.id,"   ↳ "+c.title+" ‹ "+t.title]))});
    g+=laSel("مكان الدرس","parent_id",par==null?"":par,opts)+laIn("المدة (دقائق)","data.min",d.min,{num:true})+laIn("رابط الفيديو (يوتيوب أو Vimeo أو ملف mp4)","data.video",d.video,{wide:true,ph:"https://youtu.be/…"})+
      laIn("نسبة المشاهدة المطلوبة لإنهاء الدرس % (0 = بلا شرط)","data.watch",d.watch,{num:true})+laCk("درس مجاني (يفتح للباقة المجانية)","data.free",d.free)+laCk("نجاح المتدرب في اختبار الدرس يُكمل الدرس","data.unlock_on_pass",d.unlock_on_pass)+
      laTa("نص الدرس (فقرة لكل سطر)","data.body_t",d.body_t,5)+laTa("رموز الحالات المرتبطة (افصل بفاصلة، مثل C-S-01, C-S-02)","data.cases_t",d.cases_t,2);
  }
  if(k==="topic")g+=laSel("الدورة","parent_id",f.parent_id,LA.nodes.filter(n=>n.kind==="course").map(c=>[c.id,c.title]));
  h+='<div class="card" style="margin-top:10px"><div class="fgrid">'+g+'</div></div>';
  h+='<div class="card" style="margin-top:14px"><h3>اختبار هذا ال'+KIND_AR[k]+'</h3><div class="fgrid" style="margin-top:8px">'+laCk("تفعيل الاختبار","data.exam.on",ex.on)+laIn("عنوان الاختبار (اختياري)","data.exam.title",ex.title)+
    laIn("عدد الأسئلة التي تُسحب","data.exam.count",ex.count,{num:true})+laIn("درجة النجاح %","data.exam.pass",ex.pass,{num:true})+laIn("عدد المحاولات (0 = بلا حد)","data.exam.attempts",ex.attempts,{num:true})+laIn("المدة بالدقائق (0 = بلا حد)","data.exam.time",ex.time,{num:true})+
    laSel("إظهار الصحيح","data.exam.show",ex.show,[["end","في نهاية الاختبار"],["after","بعد كل سؤال"],["never","لا يُظهر"]])+laCk("ترتيب عشوائي للأسئلة والخيارات","data.exam.shuffle",ex.shuffle)+'</div>'+
    '<p class="mut small" style="margin-top:6px">تُسحب «عدد الأسئلة» من بنك الأسئلة أدناه عشوائيًا. أضف أكثر من العدد المطلوب ليختلف الاختبار بين محاولة وأخرى.</p>'+
    ex.questions.map(laQ).join("")+'<div class="row" style="margin-top:10px">'+Object.entries(QT_AR).map(([t,n])=>'<button class="btn small" data-qa="new" data-t="'+t+'">+ '+n+'</button>').join("")+'</div></div>';
  h+='<div class="fm-bar" style="margin-top:14px"><button class="btn" id="la-save">حفظ'+(f.id?"":" كمسودة")+'</button>'+(f.id?"":'<button class="btn pri" id="la-pub">حفظ ونشر</button>')+'<a class="btn" href="#/courses-admin">إلغاء</a><span id="la-m" role="alert"></span></div>';
  $("#app").innerHTML=h;
  /* ربط الحقول بالحالة */
  const rd=el=>{const p=el.dataset.p;if(!p)return;let v=el.type==="checkbox"?el.checked:el.value;
    if(p.endsWith(".ans")&&el.tagName==="SELECT")v=v==="true";
    laSet(LA.f,p,v)};
  document.querySelectorAll("[data-p]").forEach(el=>{el.oninput=el.onchange=()=>{rd(el);if(el.dataset.p.endsWith(".co")||el.dataset.p==="data.exam.on")laForm()}});
  document.querySelectorAll("[data-mk]").forEach(el=>el.onchange=()=>{const q=ex.questions[+el.dataset.mk],j=+el.dataset.j;q.ans=el.checked?[...new Set(q.ans.concat(j))].sort():q.ans.filter(x=>x!==j)});
  document.querySelectorAll("[data-qa]").forEach(b=>b.onclick=()=>{
    const a=b.dataset.qa,i=+b.dataset.i,j=+b.dataset.j,qs=ex.questions;
    if(a==="new"){const t=b.dataset.t;qs.push(t==="mcq"?{t,q:"",opts:["",""],ans:[0],why:""}:t==="tf"?{t,q:"",ans:true,why:""}:t==="entry"?{t,co:"trade",q:"",lines:[{a:"",d:"",c:""},{a:"",d:"",c:""}],why:""}:{t,co:"trade",code:"",why:""})}
    else if(a==="del")qs.splice(i,1);
    else if(a==="up"&&i>0)[qs[i-1],qs[i]]=[qs[i],qs[i-1]];
    else if(a==="down"&&i<qs.length-1)[qs[i+1],qs[i]]=[qs[i],qs[i+1]];
    else if(a==="addopt")qs[i].opts.push("");
    else if(a==="rmopt"){qs[i].opts.splice(j,1);qs[i].ans=qs[i].ans.filter(x=>x!==j).map(x=>x>j?x-1:x)}
    else if(a==="addline")qs[i].lines.push({a:"",d:"",c:""});
    else if(a==="rmline")qs[i].lines.splice(j,1);
    laForm();
  });
  const num=(v,def)=>v===""||v==null||isNaN(+v)?def:+v;
  const save=async pub=>{
    const x=LA.f,dt=JSON.parse(JSON.stringify(x.data));
    const e=dt.exam;["count","pass","attempts","time"].forEach(k=>{e[k]=num(e[k],0)});
    e.questions=e.questions.map(q=>{if(q.t==="entry"){const lines=q.lines.filter(l=>l.a||l.d||l.c).map(l=>({a:l.a,d:l.d||"0",c:l.c||"0"}));const o={t:"entry",co:q.co,q:q.q,entries:[lines],why:q.why};return o}return q});
    if(!e.on&&!e.questions.length)delete dt.exam;
    if(x.kind==="lesson"){dt.body=String(dt.body_t||"").split("\n").map(s=>s.trim()).filter(Boolean);dt.cases=String(dt.cases_t||"").split(/[\s,،]+/).filter(Boolean);dt.min=num(dt.min,0);dt.watch=num(dt.watch,0)}
    delete dt.body_t;delete dt.cases_t;
    if(x.kind==="course")dt.price=num(dt.price,0);
    const body={title:x.title,data:dt};
    const pid=x.parent_id===""?null:(x.parent_id==null?null:+x.parent_id);
    $("#la-save").disabled=true;if($("#la-pub"))$("#la-pub").disabled=true;
    try{
      if(x.id){body.parent_id=pid;await API.req("PUT","/api/admin/lms/"+x.id,body)}
      else await API.req("POST","/api/admin/lms",{...body,kind:x.kind,parent_id:pid,active:!!pub});
      await loadLms();LA.f=null;location.hash==="#/courses-admin"?vLmsAdmin():(location.hash="#/courses-admin");
    }catch(er){$("#la-save").disabled=false;if($("#la-pub"))$("#la-pub").disabled=false;$("#la-m").innerHTML=errBox(er)}
  };
  $("#la-save").onclick=()=>save(false);if($("#la-pub"))$("#la-pub").onclick=()=>save(true);
  $("#la-back").onclick=e=>{e.preventDefault();LA.f=null;vLmsAdmin()};
}

/* ===== المتدربون: تقدّم كل حساب (للمالك) ===== */
async function vTrainees(){
  const c=API.cfg();
  const tabs='<div class="row" style="margin-top:12px"><a class="btn" href="#/cases-admin">قيود سريعة</a><a class="btn" href="#/courses-admin">الدورات</a><button class="btn pri" disabled>المتدربون</button></div>';
  const page=h=>{$("#app").innerHTML='<div class="row sp"><h1 style="font-size:30px">المتدربون</h1><span class="chip gold">مدير المنصة</span></div>'+tabs+h};
  if(!c.token){page('<div class="card" style="margin-top:14px"><p>سجّل الدخول بحساب مدير المنصة أولًا.</p><a class="btn pri" href="#/login">تسجيل الدخول</a></div>');return}
  page('<p class="mut" style="margin-top:14px">جارٍ التحميل…</p>');
  let r;try{r=await API.req("GET","/api/admin/progress")}catch(e){page('<div class="card" style="margin-top:14px">'+errBox(e)+'</div>');return}
  const rows=r.trainees,draw=q=>{
    const f=rows.filter(t=>!q||(t.name+" "+t.email).toLowerCase().includes(q.toLowerCase()));
    $("#tr-body").innerHTML=f.length?f.map(t=>'<tr><td>'+esc(t.name)+'</td><td dir="ltr">'+esc(t.email)+'</td><td>'+esc(t.joined)+'</td><td>'+esc(t.last||"—")+'</td><td>'+t.lessons+'</td><td>'+t.cases+'</td><td>'+t.quizzes_passed+'</td><td>'+(t.best_test||"—")+'</td><td><select data-plan="'+t.id+'" aria-label="الباقة"><option value="free"'+(t.plan==="free"?" selected":"")+'>مجانية</option><option value="pro"'+(t.plan==="pro"?" selected":"")+'>مشترك</option></select></td></tr>').join(""):'<tr><td colspan="9" class="mut">لا نتائج</td></tr>';
    document.querySelectorAll("[data-plan]").forEach(sel=>sel.onchange=async()=>{const t=rows.find(x=>x.id===+sel.dataset.plan);try{await API.req("PUT","/api/admin/users/"+t.id+"/plan",{plan:sel.value});t.plan=sel.value;sel.style.outline="2px solid var(--ok,#2a7)"}catch(e){sel.value=t.plan;alert(e.message)}});
    $("#tr-n").textContent=f.length+" من "+rows.length;
  };
  page('<div class="card" style="margin-top:14px"><div class="row sp"><input id="tr-q" placeholder="بحث بالاسم أو البريد" style="max-width:280px" aria-label="بحث"><span class="row"><span class="mut small" id="tr-n"></span><button class="btn small" id="tr-csv">تصدير CSV</button></span></div>'+
    '<div style="overflow:auto;margin-top:10px"><table><thead><tr><th>الاسم</th><th>البريد</th><th>انضم</th><th>آخر نشاط</th><th>دروس مكتملة</th><th>حالات منجزة</th><th>اختبارات ناجحة</th><th>أفضل درجة</th><th>الباقة</th></tr></thead><tbody id="tr-body"></tbody></table></div></div>');
  draw("");$("#tr-q").oninput=e=>draw(e.target.value);
  $("#tr-csv").onclick=()=>{
    const q=v=>'"'+String(v==null?"":v).replace(/"/g,'""')+'"',H=["الاسم","البريد","انضم","آخر نشاط","دروس مكتملة","حالات منجزة","اختبارات ناجحة","أفضل درجة","الباقة"];
    const csv="\ufeff"+[H.map(q).join(",")].concat(rows.map(t=>[t.name,t.email,t.joined,t.last,t.lessons,t.cases,t.quizzes_passed,t.best_test,t.plan].map(q).join(","))).join("\n");
    const a=document.createElement("a");a.href=URL.createObjectURL(new Blob([csv],{type:"text/csv;charset=utf-8"}));a.download="trainees.csv";a.click();
  };
}
