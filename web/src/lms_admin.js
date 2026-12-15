/* ===== إدارة الدورات (للمالك): شجرة قسم ← دورة ← موضوع ← درس + محرر الاختبار ===== */
let LA={nodes:[],f:null};
const KIND_AR={section:"قسم",course:"دورة",topic:"موضوع",lesson:"درس"};
const CHILD_KINDS={section:["course"],course:["topic","lesson"],topic:["lesson"],lesson:[]};
const QT_AR={mcq:"اختيار من متعدد",tf:"صح أو خطأ",entry:"قيد محاسبي (يُصحَّح تلقائيًا)",case:"حالة من المنصة"};
const laKids=(pid,kind)=>LA.nodes.filter(n=>n.parent_id===pid&&(!kind||n.kind===kind)).sort((a,b)=>a.sort-b.sort||a.id-b.id);
const laGet=(o,p)=>p.split(".").reduce((a,k)=>a==null?a:a[k],o);
function laSet(o,p,v){const ks=p.split(".");const last=ks.pop();const t=ks.reduce((a,k)=>a[k],o);t[last]=v}
const laTabs='<div class="row" style="margin-top:12px"><a class="btn" href="#/cases-admin">قيود سريعة</a><button class="btn pri" disabled>الدورات</button><a class="btn" href="#/trainees-admin">المتدربون</a><a class="btn" href="#/orgs-admin">الجهات</a></div>';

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
   '<div class="row" style="margin-top:12px"><button class="btn pri" data-la="new" data-k="section">+ قسم</button><button class="btn" data-la="new" data-k="course">+ دورة</button>'+(hasCourses?"":'<button class="btn gold" id="la-imp">نقل الدورات الحالية (9) لأعدّلها</button>')+(LA.nodes.some(n=>n.kind==="course"&&n.data.key==="fin1")?"":'<button class="btn gold" id="la-pack">+ كورس «المالية لغير الماليين ١» (مسودة جاهزة)</button>')+'<a class="btn" href="#/courses">معاينة صفحة الدورات</a></div>'+
   '<div class="card" style="margin-top:14px"><p class="mut small">القسم يشبه قائمة تشغيل: يجمع دورات ويمكن أن يكون له اختبار نهائي مستقل. الدورة تحوي مواضيع (الفهرس) ودروسًا، ولكل مستوى اختبار اختياري. المسودة لا يراها غيرك حتى تنشرها، ولا يظهر الابن إن كان أبوه مسودة.</p></div>'+
   '<div class="card" style="margin-top:14px;padding:6px 18px" id="la-tree">'+(secs.length||loose.length?secs.map(s=>laTree(s,0)).join("")+(loose.length?'<div class="mut small" style="padding:10px 0 2px">دورات بلا قسم</div>'+loose.map(c=>laTree(c,0)).join(""):""):'<p class="mut" style="padding:12px 0">لا دورات بعد. اضغط «+ قسم» أو «+ دورة»'+(hasCourses?"":"، أو انقل الدورات الحالية لتعدّلها")+'.</p>')+'</div><div id="la-msg" style="margin-top:10px" role="alert"></div>';
  $("#app").insertAdjacentHTML("beforeend",'<div class="card" style="margin-top:14px" id="la-studio"></div>');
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
  if($("#la-pack"))$("#la-pack").onclick=()=>run(async()=>{const r=await API.req("POST","/api/admin/lms/pack",{pack:"fin1"});return'<div class="msg ok">أُضيف الكورس كمسودة ('+(r.lessons||0)+' دروس). راجعه وأضف روابط الفيديو ثم انشره.</div>'});
  if($("#la-imp"))$("#la-imp").onclick=()=>run(async()=>{const r=await API.req("POST","/api/admin/lms/import",{publish:true});return'<div class="msg ok">نُقلت '+r.imported+' دورات. تقدّم المتدربين محفوظ، وتستطيع الآن تعديل كل شيء.</div>'});
  laStudio();
}

/* ---- ربط استوديو المحاضرات: مفتاح يلصقه المدير في البرنامج ليضيف الدروس مسودات ---- */
async function laStudio(shown){
  const box=$("#la-studio");if(!box)return;
  let keys=[];try{keys=(await API.req("GET","/api/admin/studio-keys")).keys}catch(e){if(box.isConnected)box.innerHTML=errBox(e);return}
  if(!box.isConnected)return;                     /* أُعيد رسم الصفحة أثناء التحميل */
  const q=x=>box.querySelector(x);
  box.innerHTML='<h3>ربط استوديو المحاضرات</h3><p class="mut small" style="margin-top:6px">أنشئ مفتاحًا وألصقه في البرنامج - الإعدادات، منصة جمال إتقان. البرنامج يرفع الفيديو على يوتيوب غير مُدرج ثم يضيف الدرس هنا <b>مسودة</b>، وأنت تراجعه وتنشره. المفتاح لا يفتح غير إضافة الدروس وتحديثها، وتقدر تلغيه في أي وقت.</p>'+
   (shown?'<div class="msg ok" style="margin-top:10px">انسخ المفتاح الآن، لن يظهر مرة أخرى:<div class="row" style="margin-top:6px"><input id="st-tok" dir="ltr" readonly value="'+esc(shown)+'" style="flex:1"><button class="btn small" id="st-copy">نسخ</button></div></div>':"")+
   (keys.length?keys.map(k=>'<div class="row sp" style="padding:8px 0;border-bottom:1px solid var(--line)"><span><b>'+esc(k.name)+'</b> <span class="mut small" dir="ltr">'+esc(k.hint)+'</span><br><span class="mut small">آخر استخدام: '+esc(k.last_used||"لم يُستخدم بعد")+'</span></span><button class="btn small" data-stk="'+k.id+'">إلغاء المفتاح</button></div>').join(""):'<p class="mut small" style="margin-top:8px">لا مفاتيح بعد.</p>')+
   '<div class="row" style="margin-top:10px"><input id="st-name" placeholder="اسم الجهاز، مثل لابتوب البيت" style="flex:1;min-width:180px"><button class="btn pri" id="st-new">مفتاح جديد</button></div><div id="st-msg"></div>';
  q("#st-new").onclick=async()=>{try{const r=await API.req("POST","/api/admin/studio-keys",{name:q("#st-name").value});laStudio(r.token)}catch(e){q("#st-msg").innerHTML=errBox(e)}};
  if(q("#st-copy"))q("#st-copy").onclick=()=>{const i=q("#st-tok");i.select();try{navigator.clipboard.writeText(i.value)}catch(e){document.execCommand("copy")}q("#st-copy").textContent="تم النسخ"};
  box.querySelectorAll("[data-stk]").forEach(b=>b.onclick=async()=>{if(!confirm("إلغاء هذا المفتاح؟ البرنامج المرتبط به سيتوقف عن الإضافة."))return;try{await API.req("DELETE","/api/admin/studio-keys/"+b.dataset.stk);laStudio()}catch(e){q("#st-msg").innerHTML=errBox(e)}});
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
  const tabs='<div class="row" style="margin-top:12px"><a class="btn" href="#/cases-admin">قيود سريعة</a><a class="btn" href="#/courses-admin">الدورات</a><button class="btn pri" disabled>المتدربون</button><a class="btn" href="#/orgs-admin">الجهات</a></div>';
  const page=h=>{$("#app").innerHTML='<div class="row sp"><h1 style="font-size:30px">المتدربون</h1><span class="chip gold">مدير المنصة</span></div>'+tabs+h};
  if(!c.token){page('<div class="card" style="margin-top:14px"><p>سجّل الدخول بحساب مدير المنصة أولًا.</p><a class="btn pri" href="#/login">تسجيل الدخول</a></div>');return}
  page('<p class="mut" style="margin-top:14px">جارٍ التحميل…</p>');
  let r;try{r=await API.req("GET","/api/admin/progress")}catch(e){page('<div class="card" style="margin-top:14px">'+errBox(e)+'</div>');return}
  const rows=r.trainees,draw=q=>{
    const f=rows.filter(t=>!q||(t.name+" "+t.email).toLowerCase().includes(q.toLowerCase()));
    $("#tr-body").innerHTML=f.length?f.map(t=>'<tr><td>'+esc(t.name)+'</td><td dir="ltr">'+esc(t.email)+'</td><td>'+esc(t.joined)+'</td><td>'+esc(t.last||"—")+'</td><td>'+t.lessons+'</td><td>'+t.cases+'</td><td>'+t.quizzes_passed+'</td><td>'+(t.best_test||"—")+'</td><td><select data-plan="'+t.id+'" aria-label="الباقة"><option value="free"'+(t.plan==="free"?" selected":"")+'>مجانية</option><option value="pro"'+(t.plan==="pro"?" selected":"")+'>مشترك</option></select></td><td>'+(t.verified?'<span class="chip ok">مؤكَّد</span>':'<button class="btn small" data-vf="'+t.id+'">تأكيد يدوي</button>')+'</td></tr>').join(""):'<tr><td colspan="10" class="mut">لا نتائج</td></tr>';
    document.querySelectorAll("[data-vf]").forEach(b=>b.onclick=async()=>{const t=rows.find(x=>x.id===+b.dataset.vf);try{await API.req("PUT","/api/admin/users/"+t.id+"/verify");t.verified=true;draw($("#tr-q").value)}catch(e){alert(e.message)}});
    document.querySelectorAll("[data-plan]").forEach(sel=>sel.onchange=async()=>{const t=rows.find(x=>x.id===+sel.dataset.plan);try{await API.req("PUT","/api/admin/users/"+t.id+"/plan",{plan:sel.value});t.plan=sel.value;sel.style.outline="2px solid var(--ok,#2a7)"}catch(e){sel.value=t.plan;alert(e.message)}});
    $("#tr-n").textContent=f.length+" من "+rows.length;
  };
  page('<div class="card" style="margin-top:14px"><div class="row sp"><input id="tr-q" placeholder="بحث بالاسم أو البريد" style="max-width:280px" aria-label="بحث"><span class="row"><span class="mut small" id="tr-n"></span><button class="btn small" id="tr-csv">تصدير CSV</button></span></div>'+
    '<div style="overflow:auto;margin-top:10px"><table><thead><tr><th>الاسم</th><th>البريد</th><th>انضم</th><th>آخر نشاط</th><th>دروس مكتملة</th><th>حالات منجزة</th><th>اختبارات ناجحة</th><th>أفضل درجة</th><th>الباقة</th><th>البريد</th></tr></thead><tbody id="tr-body"></tbody></table></div></div>');
  draw("");$("#tr-q").oninput=e=>draw(e.target.value);
  $("#tr-csv").onclick=()=>{
    const q=v=>'"'+String(v==null?"":v).replace(/"/g,'""')+'"',H=["الاسم","البريد","انضم","آخر نشاط","دروس مكتملة","حالات منجزة","اختبارات ناجحة","أفضل درجة","الباقة"];
    const csv="\ufeff"+[H.map(q).join(",")].concat(rows.map(t=>[t.name,t.email,t.joined,t.last,t.lessons,t.cases,t.quizzes_passed,t.best_test,t.plan].map(q).join(","))).join("\n");
    const a=document.createElement("a");a.href=URL.createObjectURL(new Blob([csv],{type:"text/csv;charset=utf-8"}));a.download="trainees.csv";a.click();
  };
}

/* ===== الجهات المتعاقدة: إدارة المالك ===== */
let OA={orgs:[],nodes:[],f:null};
async function vOrgsAdmin(){
  const c=API.cfg();
  const tabs='<div class="row" style="margin-top:12px"><a class="btn" href="#/cases-admin">قيود سريعة</a><a class="btn" href="#/courses-admin">الدورات</a><a class="btn" href="#/trainees-admin">المتدربون</a><button class="btn pri" disabled>الجهات</button></div>';
  const page=h=>{$("#app").innerHTML='<div class="row sp"><h1 style="font-size:30px">الجهات المتعاقدة</h1><span class="chip gold">مدير المنصة</span></div>'+tabs+h};
  if(!c.token){page('<div class="card" style="margin-top:14px"><p>سجّل الدخول بحساب مدير المنصة أولًا.</p><a class="btn pri" href="#/login">تسجيل الدخول</a></div>');return}
  page('<p class="mut" style="margin-top:14px">جارٍ التحميل…</p>');
  try{OA.orgs=(await API.req("GET","/api/admin/orgs")).orgs;OA.nodes=(await API.req("GET","/api/admin/lms")).nodes}catch(e){page('<div class="card" style="margin-top:14px">'+errBox(e)+'</div>');return}
  OA.f=null;orgList(page);
}
function orgList(page){
  const rows=OA.orgs.map(o=>'<tr><td><b>'+esc(o.name)+'</b></td><td dir="ltr">'+esc(o.domain||"—")+'</td><td>'+o.used+' / '+o.seats+'</td><td>'+esc(o.until||"مفتوح")+'</td><td>'+(o.scope.length?o.scope.length+" عنصر":"كل المحتوى")+'</td><td>'+esc(o.admins.join("، ")||"—")+'</td><td>'+(o.valid?'<span class="chip ok">ساري</span>':'<span class="chip bad">منتهٍ/موقوف</span>')+'</td><td><button class="btn small" data-oe="'+o.id+'">تعديل</button> <button class="btn small" data-od="'+o.id+'">حذف</button></td></tr>').join("");
  page('<div class="row" style="margin-top:12px"><button class="btn pri" id="o-new">+ جهة</button></div><div class="card" style="margin-top:14px;overflow:auto"><p class="mut small" style="margin-bottom:8px">كل جهة لها عدد مقاعد ونطاق محتوى وتاريخ انتهاء، ومسؤول أو أكثر يدخل «لوحة الجهة» ويضيف متدربيه. أعضاء الجهة يفتح لهم المحتوى المدفوع ضمن نطاقها دون باقة فردية.</p>'+(rows?'<table><thead><tr><th>الجهة</th><th>نطاق البريد</th><th>المقاعد</th><th>ينتهي</th><th>المحتوى</th><th>المسؤولون</th><th>الحالة</th><th></th></tr></thead><tbody>'+rows+'</tbody></table>':'<p class="mut">لا جهات بعد.</p>')+'</div><div id="o-msg" role="alert" style="margin-top:10px"></div>');
  $("#o-new").onclick=()=>orgForm({id:null,name:"",domain:"",seats:10,until:"",auto_join:false,active:true,scope:[],admins:[]});
  document.querySelectorAll("[data-oe]").forEach(b=>b.onclick=()=>orgForm(JSON.parse(JSON.stringify(OA.orgs.find(o=>o.id===+b.dataset.oe)))));
  document.querySelectorAll("[data-od]").forEach(b=>b.onclick=async()=>{const o=OA.orgs.find(x=>x.id===+b.dataset.od);if(!confirm("حذف الجهة «"+o.name+"» وقائمة أعضائها؟ لا يُحذف حساب أي متدرب."))return;try{await API.req("DELETE","/api/admin/orgs/"+o.id);vOrgsAdmin()}catch(e){$("#o-msg").innerHTML=errBox(e)}});
}
function orgForm(o){
  OA.f=o;
  const secs=OA.nodes.filter(n=>n.kind==="section"),loose=OA.nodes.filter(n=>n.kind==="course"&&n.parent_id==null);
  const ck=n=>'<label style="display:block;margin-top:4px"><input type="checkbox" data-sc="'+n.id+'"'+(o.scope.includes(n.id)?" checked":"")+'> '+esc(n.title)+'</label>';
  const tree=secs.map(s=>ck(s)+OA.nodes.filter(c=>c.kind==="course"&&c.parent_id===s.id).map(c=>'<div style="padding-inline-start:22px">'+ck(c)+'</div>').join("")).join("")+loose.map(ck).join("");
  $("#app").innerHTML='<a href="#/orgs-admin" id="o-back" class="small">← الجهات</a><h1 style="font-size:26px;margin:8px 0">'+(o.id?"تعديل جهة":"إضافة جهة")+'</h1><div class="card"><div class="fgrid">'+
    '<div class="fld wide"><label>اسم الجهة *</label><input id="of-name" value="'+esc(o.name)+'"></div>'+
    '<div class="fld"><label>نطاق بريد الجهة (اختياري، مثل uni.edu.sa)</label><input id="of-dom" dir="ltr" value="'+esc(o.domain)+'"></div>'+
    '<div class="fld"><label>عدد المقاعد</label><input id="of-seats" inputmode="numeric" value="'+o.seats+'"></div>'+
    '<div class="fld"><label>تاريخ الانتهاء (YYYY-MM-DD، فارغ = مفتوح)</label><input id="of-until" dir="ltr" value="'+esc(o.until)+'"></div>'+
    '<div class="fld"><label><input type="checkbox" id="of-auto"'+(o.auto_join?" checked":"")+'> انضمام تلقائي لكل من يسجّل ببريد هذا النطاق (حتى امتلاء المقاعد)</label></div>'+
    '<div class="fld"><label><input type="checkbox" id="of-act"'+(o.active?" checked":"")+'> الجهة فعّالة</label></div>'+
    '<div class="fld wide"><label>مسؤولو الجهة (بريد في كل سطر؛ يدخلون «لوحة الجهة» ويضيفون المتدربين)</label><textarea id="of-adm" rows="3" dir="ltr">'+esc(o.admins.join("\n"))+'</textarea></div>'+
    '<div class="fld wide"><label>المحتوى المتاح لأعضائها (بلا تحديد = كل المحتوى المدفوع)</label><div style="max-height:260px;overflow:auto;border:1px solid var(--line);border-radius:10px;padding:8px 12px">'+(tree||'<span class="mut">لا دورات بعد</span>')+'</div></div>'+
    '</div></div><div class="fm-bar" style="margin-top:14px"><button class="btn pri" id="of-save">حفظ</button><a class="btn" href="#/orgs-admin" id="of-x">إلغاء</a><span id="of-m" role="alert"></span></div>';
  const back=e=>{e.preventDefault();vOrgsAdmin()};$("#o-back").onclick=back;$("#of-x").onclick=back;
  $("#of-save").onclick=async()=>{
    const b={name:$("#of-name").value.trim(),domain:$("#of-dom").value.trim(),seats:+$("#of-seats").value||0,until:$("#of-until").value.trim(),auto_join:$("#of-auto").checked,active:$("#of-act").checked,
      admins:$("#of-adm").value.split(/[\s,;،]+/).filter(Boolean),scope:[...document.querySelectorAll("[data-sc]:checked")].map(x=>+x.dataset.sc)};
    $("#of-save").disabled=true;
    try{await API.req(o.id?"PUT":"POST",o.id?"/api/admin/orgs/"+o.id:"/api/admin/orgs",b);vOrgsAdmin()}catch(e){$("#of-save").disabled=false;$("#of-m").innerHTML=errBox(e)}
  };
}

/* ===== لوحة الجهة: لمسؤول الجهة ===== */
let OG={orgs:[],sel:null,data:null,msg:""};
async function vOrg(){
  const c=API.cfg();
  if(!c.token){$("#app").innerHTML='<div class="card"><p>سجّل الدخول بحساب مسؤول الجهة.</p><a class="btn pri" href="#/login">تسجيل الدخول</a></div>';return}
  $("#app").innerHTML='<p class="mut">جارٍ التحميل…</p>';
  try{OG.orgs=(await API.req("GET","/api/org")).orgs}catch(e){$("#app").innerHTML='<div class="card">'+errBox(e)+'</div>';return}
  if(!OG.orgs.length){$("#app").innerHTML='<div class="card"><h2>لا توجد جهة تديرها</h2><p class="mut">اطلب من مدير المنصة إضافة بريدك مسؤولًا لجهتك.</p></div>';return}
  if(!OG.sel||!OG.orgs.find(o=>o.id===OG.sel))OG.sel=OG.orgs[0].id;
  await orgLoad();
}
async function orgLoad(){
  try{OG.data=await API.req("GET","/api/org/"+OG.sel+"/members")}catch(e){$("#app").innerHTML='<div class="card">'+errBox(e)+'</div>';return}
  orgDraw();
}
function orgDraw(){
  const d=OG.data,o=d.org,left=o.seats-o.used;
  const rows=q=>d.members.filter(m=>!q||(m.name+" "+m.email).toLowerCase().includes(q.toLowerCase())).map(m=>'<tr><td>'+esc(m.name||"—")+'</td><td dir="ltr">'+esc(m.email)+'</td><td>'+(m.role==="admin"?'<span class="chip gold">مسؤول</span>':m.registered?'<span class="chip ok">مسجّل</span>':'<span class="chip">لم يسجّل بعد</span>')+'</td><td>'+esc(m.last||"—")+'</td><td>'+m.lessons+'</td><td>'+m.quizzes_passed+'</td><td>'+m.certs+'</td><td>'+(m.role==="admin"?"":'<button class="btn small" data-rm="'+esc(m.email)+'">إزالة</button>')+'</td></tr>').join("")||'<tr><td colspan="8" class="mut">لا نتائج</td></tr>';
  $("#app").innerHTML='<div class="row sp"><h1 style="font-size:30px">لوحة الجهة</h1>'+(OG.orgs.length>1?'<select id="og-sel" aria-label="الجهة">'+OG.orgs.map(x=>'<option value="'+x.id+'"'+(x.id===OG.sel?" selected":"")+'>'+esc(x.name)+'</option>').join("")+'</select>':'<span class="chip gold">'+esc(o.name)+'</span>')+'</div>'+
   '<div class="grid g3" style="margin-top:14px"><div class="kpi">المقاعد المستخدمة<b>'+o.used+' / '+o.seats+'</b></div><div class="kpi">المتبقي<b>'+Math.max(0,left)+'</b></div><div class="kpi">ينتهي الاشتراك<b>'+esc(o.until||"مفتوح")+'</b></div></div>'+
   '<div class="card" style="margin-top:14px"><h3>إضافة متدربين</h3><p class="mut small" style="margin:6px 0 8px">اكتب البريد الجامعي، بريد في كل سطر أو مفصولة بفاصلة، أو ارفع ملفًا نصيًا/CSV. يدخلون بحساب مسجّل بالبريد نفسه فيفتح لهم محتوى الجهة تلقائيًا.</p><textarea id="og-em" rows="4" dir="ltr" placeholder="student1@'+esc(o.domain||"uni.edu.sa")+'"></textarea><div class="row" style="margin-top:8px"><button class="btn pri" id="og-add">إضافة</button><label class="btn small">رفع ملف<input type="file" id="og-file" accept=".txt,.csv" hidden></label></div><div id="og-res" role="alert" style="margin-top:8px">'+OG.msg+'</div></div>'+
   '<div class="card" style="margin-top:14px"><div class="row sp"><input id="og-q" placeholder="بحث بالاسم أو البريد" style="max-width:280px" aria-label="بحث"><button class="btn small" id="og-csv">تصدير CSV</button></div><div style="overflow:auto;margin-top:10px"><table><thead><tr><th>الاسم</th><th>البريد</th><th>الحالة</th><th>آخر نشاط</th><th>دروس مكتملة</th><th>اختبارات ناجحة</th><th>شهادات</th><th></th></tr></thead><tbody id="og-body">'+rows("")+'</tbody></table></div></div>';
  const bindRm=()=>document.querySelectorAll("[data-rm]").forEach(b=>b.onclick=async()=>{if(!confirm("إزالة "+b.dataset.rm+" من الجهة؟ يعود له مقعد."))return;try{await API.req("DELETE","/api/org/"+OG.sel+"/members",{email:b.dataset.rm});OG.msg="";orgLoad()}catch(e){$("#og-res").innerHTML=errBox(e)}});
  bindRm();
  if($("#og-sel"))$("#og-sel").onchange=e=>{OG.sel=+e.target.value;OG.msg="";orgLoad()};
  $("#og-q").oninput=e=>{$("#og-body").innerHTML=rows(e.target.value);bindRm()};
  const add=async txt=>{
    $("#og-add").disabled=true;
    try{const r=await API.req("POST","/api/org/"+OG.sel+"/members",{emails:txt});
      const part=(t,a,cls)=>a.length?'<div class="msg '+cls+' small">'+t+' ('+a.length+'): <span dir="ltr">'+esc(a.join("، "))+'</span></div>':"";
      OG.msg=part("أُضيف",r.added,"ok")+part("موجود مسبقًا",r.duplicate,"warn")+part("بريد غير صالح",r.invalid,"bad")+part("لا مقاعد كافية لهؤلاء",r.no_seats,"bad");
      orgLoad()}catch(e){$("#og-add").disabled=false;$("#og-res").innerHTML=errBox(e)}};
  $("#og-add").onclick=()=>add($("#og-em").value);
  $("#og-file").onchange=e=>{const f=e.target.files[0];if(!f)return;const rd=new FileReader();rd.onload=()=>add(String(rd.result||""));rd.readAsText(f)};
  $("#og-csv").onclick=()=>{
    const q=v=>'"'+String(v==null?"":v).replace(/"/g,'""')+'"',H=["الاسم","البريد","الحالة","آخر نشاط","دروس مكتملة","اختبارات ناجحة","شهادات"];
    const csv="\ufeff"+[H.map(q).join(",")].concat(d.members.map(m=>[m.name,m.email,m.role==="admin"?"مسؤول":m.registered?"مسجّل":"لم يسجّل",m.last,m.lessons,m.quizzes_passed,m.certs].map(q).join(","))).join("\n");
    const a=document.createElement("a");a.href=URL.createObjectURL(new Blob([csv],{type:"text/csv;charset=utf-8"}));a.download="org-members.csv";a.click();
  };
}
