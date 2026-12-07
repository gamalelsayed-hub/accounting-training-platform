/* ===== الدورات (LMS): أقسام ← دورات ← مواضيع ← دروس، واختبار اختياري في أي مستوى =====
   المحتوى من الخادم (/api/lms) يديره المالك؛ وبغيابه تبقى الدورات الأصلية من content.json.
   تقدّم المتدرب ونتائجه في متصفحه (P.lessons وP.lms) كبقية المنصة. */
const LMS={on:false,secs:[],courses:[],by:{},drafts:false};
const LP=()=>{P.lms=P.lms||{watch:{},quiz:{},skip:{}};return P.lms};
const lmsNode=id=>LMS.by[id];
const qpass=nid=>!!(LP().quiz["q"+nid]&&LP().quiz["q"+nid].pass);
const qOn=x=>!!(x&&x.exam&&x.exam.on);

async function loadLms(){
  try{
    const adm=typeof isOwner==="function"&&isOwner();
    const r=adm?await API.req("GET","/api/admin/lms"):await fetch((API.cfg().base||"")+"/api/lms").then(x=>x.ok?x.json():null);
    if(!r)return false;
    lmsBuild(r.nodes||[],adm);return LMS.on;
  }catch(e){return false}
}
function lmsBuild(nodes,adm){
  if(!CONTENT.legacy)CONTENT.legacy=CONTENT.courses;
  const by={};nodes.forEach(n=>{by[n.id]=n;n.kids=[]});
  nodes.forEach(n=>{if(n.parent_id!=null&&by[n.parent_id])by[n.parent_id].kids.push(n)});
  const kids=(n,k)=>n.kids.filter(x=>x.kind===k);
  const mkLesson=(n,c,tp)=>({nid:n.id,id:n.data.key||"n"+n.id,title:n.title,min:n.data.min||0,body:n.data.body||[],cases:n.data.cases||[],free:!!n.data.free,video:n.data.video||"",watch:n.data.watch||0,
    exam:n.data.exam||null,unlock:n.data.unlock_on_pass!==false,draft:!n.active,topic:tp,course:c});
  const courses=nodes.filter(n=>n.kind==="course").map(n=>{
    const d=n.data,c={nid:n.id,id:d.key||"n"+n.id,title:n.title,desc:d.desc||"",price:d.price||0,level:d.level||"beginner",free:!!d.free,co:d.co||"trade",lock:d.lock||"none",
      exam:d.exam||null,skip:!!d.skip,cert:d.cert!==false,draft:!n.active,topics:[],lessons:[],section:n.parent_id};
    const direct=kids(n,"lesson");
    if(direct.length){const t={nid:null,title:"",exam:null,implicit:true,lessons:[]};direct.forEach(x=>{const l=mkLesson(x,c,t);t.lessons.push(l)});c.topics.push(t)}
    kids(n,"topic").forEach(tn=>{const t={nid:tn.id,title:tn.title,desc:tn.data.desc||"",exam:tn.data.exam||null,lessons:[],draft:!tn.active};
      kids(tn,"lesson").forEach(x=>t.lessons.push(mkLesson(x,c,t)));c.topics.push(t)});
    c.topics.sort((a,b)=>0);
    c.topics.forEach(t=>t.lessons.forEach(l=>c.lessons.push(l)));
    return c});
  const secs=nodes.filter(n=>n.kind==="section").map(n=>({nid:n.id,id:"s"+n.id,title:n.title,desc:n.data.desc||"",audience:n.data.audience||"",exam:n.data.exam||null,skip:!!n.data.skip,draft:!n.active,
    courses:courses.filter(c=>c.section===n.id)}));
  LMS.by=by;LMS.secs=secs;LMS.courses=courses;LMS.drafts=!!adm;
  LMS.on=courses.length>0;
  CONTENT.courses=LMS.on?courses:CONTENT.legacy;
}

/* ===== الفيديو: يوتيوب (مع تتبّع المشاهدة) أو ملف مباشر أو Vimeo ===== */
const ytId=u=>{const m=String(u||"").match(/(?:youtu\.be\/|youtube\.com\/(?:watch\?(?:[^#]*&)?v=|embed\/|shorts\/|live\/))([\w-]{11})/);return m?m[1]:""};
const vmId=u=>{const m=String(u||"").match(/vimeo\.com\/(?:video\/)?(\d+)/);return m?m[1]:""};
const isFile=u=>/\.(mp4|webm|ogg)(\?.*)?$/i.test(String(u||""));
let YTP=null;
function loadYT(){
  if(YTP)return YTP;
  YTP=new Promise((res,rej)=>{
    if(window.YT&&YT.Player)return res();
    const t=setTimeout(()=>{YTP=null;rej(new Error("yt"))},7000);
    window.onYouTubeIframeAPIReady=()=>{clearTimeout(t);res()};
    const s=document.createElement("script");s.src="https://www.youtube.com/iframe_api";s.onerror=()=>{clearTimeout(t);YTP=null;rej(new Error("yt"))};document.head.appendChild(s);
  });return YTP;
}
const watchPct=l=>{const w=LP().watch[l.id];return w&&w.d?Math.min(100,Math.round(w.s*100/w.d)):0};
function lmsTrack(l,cur,dur,playing,state){
  const w=LP().watch[l.id]=LP().watch[l.id]||{s:0,d:0,last:null};
  if(dur>0)w.d=dur;
  if(playing&&state.last!=null){const dl=cur-state.last;if(dl>0&&dl<=3)w.s+=dl}
  state.last=playing?cur:null;saveP();
  const p=watchPct(l);if($("#wp"))$("#wp").textContent=p+"%";
  if($("#wpb"))$("#wpb").style.width=p+"%";
  lmsGateFinish(l);
}
function lmsGateFinish(l){
  const b=$("#fin");if(!b||P.lessons[l.id])return;
  const need=l.video&&l.watch>0&&LMS.track!==false,ok=!need||watchPct(l)>=l.watch;
  b.disabled=!ok;if($("#wneed"))$("#wneed").style.display=ok?"none":"";
}
function lmsVideo(l){
  if(!l.video)return'<div class="vid"><div><b style="font-size:18px">مكان فيديو الشرح</b><p style="opacity:.8;margin-top:6px">يُسجَّل الفيديو بعد اعتماد المحتوى، ثم يظهر هنا.</p></div></div>';
  const y=ytId(l.video),v=vmId(l.video);
  if(y)return'<div class="vid yt"><div id="yt"></div></div>';
  if(v)return'<div class="vid yt"><iframe src="https://player.vimeo.com/video/'+v+'" allow="autoplay; fullscreen" allowfullscreen title="'+esc(l.title)+'"></iframe></div>';
  if(isFile(l.video))return'<div class="vid yt"><video id="vf" controls playsinline src="'+esc(l.video)+'"></video></div>';
  return'<div class="card"><a class="btn" href="'+esc(l.video)+'" target="_blank" rel="noopener">افتح الفيديو</a></div>';
}
function lmsBindVideo(l){
  if(!l.video)return;const y=ytId(l.video),st={last:null};
  LMS.track=true;
  if(y){
    loadYT().then(()=>{
      if(!$("#yt"))return;
      let p;const tick=()=>{if(!$("#yt")||!p||!p.getCurrentTime){return}clearInterval(LMS.timer);LMS.timer=setInterval(()=>{if(!$("#yt")){clearInterval(LMS.timer);return}
        try{const s=p.getPlayerState();lmsTrack(l,p.getCurrentTime(),p.getDuration(),s===1,st)}catch(e){}},1000)};
      p=new YT.Player("yt",{videoId:y,playerVars:{rel:0,modestbranding:1,playsinline:1},events:{onReady:tick,onStateChange:e=>{if(e.data===0)lmsTrack(l,p.getDuration(),p.getDuration(),false,st)}}});
    }).catch(()=>{LMS.track=false;const h=$("#yt");if(h)h.outerHTML='<iframe src="https://www.youtube.com/embed/'+y+'" allowfullscreen title="'+esc(l.title)+'"></iframe>';lmsGateFinish(l)});
  }else if(isFile(l.video)){
    const v=$("#vf");if(v){v.ontimeupdate=()=>lmsTrack(l,v.currentTime,v.duration||0,!v.paused,st);v.onended=()=>lmsTrack(l,v.duration,v.duration,false,st)}
  }else LMS.track=false;
}

/* ===== القفل ===== */
function seqLock(c,l){
  if(c.lock==="none"||LP().skip[c.id])return"";
  const i=c.lessons.indexOf(l);if(i<=0)return"";
  const p=c.lessons[i-1];
  if(!P.lessons[p.id])return"أنهِ الدرس السابق أولًا: "+p.title;
  if(c.lock==="pass"){
    if(qOn(p)&&p.unlock&&!qpass(p.nid))return"انجح في اختبار الدرس السابق أولًا: "+p.title;
    const t=p.topic;if(t&&t.nid&&qOn(t)&&t.lessons[t.lessons.length-1]===p&&!qpass(t.nid))return"انجح في اختبار الموضوع أولًا: "+t.title;
  }
  return"";
}
const lessonState=(c,l)=>P.lessons[l.id]?"done":(locked(c,l)?"paid":(seqLock(c,l)?"seq":"open"));
const chipOf=s=>s==="done"?'<span class="chip ok">مكتمل</span>':s==="paid"?'<span class="chip bad">مقفل</span>':s==="seq"?'<span class="chip bad">مقفل حتى تنهي السابق</span>':'<span class="chip">متاح</span>';
const draftChip=x=>x.draft?' <span class="chip">مسودة</span>':"";
const examBadge=(x,nid)=>qOn(x)?'<span class="chip gold">'+(qpass(nid)?"اختبار: ناجح":"اختبار")+'</span>':"";

/* ===== الصفحات ===== */
function courseCard(c){
  const p=courseProg(c);
  return'<a class="card" href="#/course/'+c.id+'" style="text-decoration:none;color:inherit;display:grid;gap:8px;align-content:start"><div class="row sp"><span class="chip">'+LV[c.level]+'</span>'+(price(c)?'<span class="chip gold">'+price(c)+' ر.س</span>':'<span class="chip ok">مجانية</span>')+draftChip(c)+'</div><h3>'+esc(c.title)+'</h3><p class="mut small">'+esc(c.desc)+'</p><div class="bar"><i style="width:'+p.p+'%"></i></div><span class="small mut">'+c.lessons.length+' دروس · أنجزت '+p.d+'</span></a>';
}
function ownerBar(){return isOwner()?'<div class="row" style="margin:8px 0"><span class="chip gold">أدوات المالك</span><a class="btn small" href="#/courses-admin">إدارة الدورات</a></div>':""}
function vCourses(){
  if(!LMS.on||!LMS.secs.length){
    const cs=CONTENT.courses.filter(c=>!hidden(c));
    $("#app").innerHTML='<div class="row sp"><h1 style="font-size:30px">الدورات</h1><span class="chip gold">أسعار تجريبية للمراجعة</span></div>'+ownerBar()+'<p class="mut" style="margin:6px 0 16px">كل درس مرتبط بحالات عملية. الدرس الأول من كل دورة مفتوح للتجربة.</p><div class="grid g3">'+cs.map(courseCard).join("")+'</div>';return}
  const loose=LMS.courses.filter(c=>c.section==null&&!hidden(c));
  $("#app").innerHTML='<div class="row sp"><h1 style="font-size:30px">الدورات</h1></div>'+ownerBar()+
   LMS.secs.map(s=>'<section style="margin-top:22px"><div class="row sp"><h2><a href="#/section/'+s.nid+'" style="text-decoration:none;color:inherit">'+esc(s.title)+'</a>'+draftChip(s)+'</h2><span class="row">'+examBadge(s,s.nid)+'<a class="btn small" href="#/section/'+s.nid+'">عرض القسم</a></span></div>'+(s.desc?'<p class="mut" style="margin:4px 0 10px">'+esc(s.desc)+'</p>':"")+
     '<div class="grid g3">'+(s.courses.filter(c=>!hidden(c)).map(courseCard).join("")||'<p class="mut">لا دورات في هذا القسم بعد.</p>')+'</div></section>').join("")+
   (loose.length?'<section style="margin-top:22px"><h2>دورات أخرى</h2><div class="grid g3" style="margin-top:8px">'+loose.map(courseCard).join("")+'</div></section>':"");
}
function examCard(x,nid,title,note){
  if(!qOn(x))return"";
  const q=LP().quiz["q"+nid]||{},ex=x.exam;
  return'<div class="card" style="margin-top:14px"><div class="row sp"><h3>'+esc(ex.title||title)+'</h3>'+(q.pass?'<span class="chip ok">ناجح · '+q.best+'%</span>':q.att?'<span class="chip">أفضل نتيجة '+q.best+'%</span>':'<span class="chip">لم تبدأ</span>')+'</div><p class="mut small" style="margin:6px 0 10px">'+Math.min(ex.count,ex.questions.length)+' سؤال · النجاح من '+ex.pass+'%'+(ex.time?' · '+ex.time+' دقيقة':"")+(ex.attempts?' · '+(q.att||0)+' من '+ex.attempts+' محاولات':"")+(note?' · '+note:"")+'</p><div class="row"><a class="btn pri" href="#/quiz/'+nid+'">'+(q.att?"محاولة جديدة":"ابدأ الاختبار")+'</a>'+(q.pass?'<a class="btn" href="#/cert/q'+nid+'">الشهادة</a>':"")+'</div></div>';
}
function vSection(nid){
  const s=LMS.secs.find(x=>String(x.nid)===String(nid));if(!s){vNotFound();return}
  const skipNote=qOn(s)&&s.skip&&!qpass(s.nid)?'اجتزه لتتخطى كل دورات القسم':"";
  $("#app").innerHTML='<a href="#/courses" class="small">← كل الدورات</a><h1 style="font-size:30px;margin:8px 0">'+esc(s.title)+draftChip(s)+'</h1>'+ownerBar()+'<p class="mut">'+esc(s.desc)+'</p><div class="grid g3" style="margin-top:14px">'+s.courses.filter(c=>!hidden(c)).map(courseCard).join("")+'</div>'+
   (qOn(s)&&s.skip?'<div class="msg" style="margin-top:14px">تعرف هذا القسم؟ اجتز الاختبار النهائي مباشرة لتتخطى دوراته كلها.</div>':"")+examCard(s,s.nid,"الاختبار النهائي للقسم",skipNote);
}
function vCourse(id){
  const c=CONTENT.courses.find(x=>x.id===id);if(!c){vNotFound();return}
  const p=courseProg(c),sec=c.section!=null&&LMS.by[c.section];
  let rows="",n=0;
  c.topics.forEach(t=>{
    if(!t.implicit)rows+='<div class="row sp" style="padding:14px 0 4px"><h3>'+esc(t.title)+draftChip(t)+'</h3>'+examBadge(t,t.nid)+'</div>'+(t.desc?'<p class="mut small">'+esc(t.desc)+'</p>':"");
    t.lessons.forEach(l=>{n++;const s=lessonState(c,l);
      rows+='<a href="#/lesson/'+c.id+'/'+l.id+'" style="display:flex;justify-content:space-between;gap:10px;padding:12px 0;border-bottom:1px solid var(--line);text-decoration:none;color:inherit"><span><b>'+n+'. '+esc(l.title)+'</b>'+draftChip(l)+'<br><span class="mut small">'+(l.min?l.min+' دقيقة · ':"")+(l.video?'فيديو · ':"")+l.cases.length+' حالة عملية'+(qOn(l)?' · اختبار':"")+'</span></span><span>'+chipOf(s)+'</span></a>'});
    if(!t.implicit&&qOn(t)&&LMS.on)rows+=examCard(t,t.nid,"اختبار الموضوع: "+t.title);
  });
  const sk=LP().skip[c.id];
  $("#app").innerHTML='<a href="#/courses" class="small">← كل الدورات</a>'+(sec?' <a href="#/section/'+sec.id+'" class="small">· '+esc(sec.title)+'</a>':"")+'<div class="row sp" style="margin:8px 0"><h1 style="font-size:30px">'+esc(c.title)+draftChip(c)+'</h1>'+(price(c)?'<span class="chip gold">'+price(c)+' ر.س أو ضمن الاشتراك</span>':'<span class="chip ok">مجانية</span>')+'</div>'+ownerBar()+'<p class="mut">'+esc(c.desc)+'</p><div class="bar" style="margin:12px 0"><i style="width:'+p.p+'%"></i></div>'+
   (sk?'<div class="msg ok">تخطّيت هذه الدورة باجتياز اختبارها.</div>':"")+
   (qOn(c)&&c.skip&&!sk?'<div class="card" style="margin:10px 0"><b>تعرف هذه الدورة؟</b><p class="mut small" style="margin:4px 0 8px">اجتز اختبارها النهائي مباشرة لتتخطى دروسها وتحصل على الشهادة.</p><a class="btn pri" href="#/quiz/'+c.nid+'">اختبر مستواك وتخطَّ الدورة</a></div>':"")+
   '<div class="card" style="padding:6px 18px">'+rows+'</div>'+examCard(c,c.nid,"الاختبار النهائي للدورة");
}
function vLesson(cid,lid){
  const c=CONTENT.courses.find(x=>x.id===cid),i=c?c.lessons.findIndex(x=>x.id===lid):-1;if(i<0){vNotFound();return}
  const l=c.lessons[i],pl=locked(c,l),sq=pl?"":seqLock(c,l),co=c.co||"trade",prev=c.lessons[i-1],nx=c.lessons[i+1];
  clearInterval(LMS.timer);
  let h='<a href="#/course/'+c.id+'" class="small">← '+esc(c.title)+'</a><h1 style="font-size:28px;margin:8px 0">'+(i+1)+'. '+esc(l.title)+draftChip(l)+'</h1>';
  if(pl){h+='<div class="card"><h3>هذا الدرس ضمن الاشتراك</h3><p class="mut" style="margin:6px 0 12px">الدرس الأول من كل دورة مجاني. افتح بقية الدروس بالاشتراك أو بشراء الدورة.</p><a class="btn pri" href="#/plans">عرض الأسعار</a></div>'}
  else if(sq){h+='<div class="card"><h3>الدرس مقفل</h3><p class="mut" style="margin:6px 0 12px">'+esc(sq)+'</p>'+(prev?'<a class="btn pri" href="#/lesson/'+c.id+'/'+prev.id+'">اذهب إلى الدرس السابق</a>':"")+'</div>'}
  else{
    const done=!!P.lessons[l.id],needW=l.video&&l.watch>0;
    h+='<div class="grid" style="grid-template-columns:1.4fr 1fr;gap:16px" id="lg"><div>'+lmsVideo(l)+
     (needW&&!done?'<div class="card" style="margin-top:10px"><div class="row sp"><span>المشاهدة المطلوبة '+l.watch+'%</span><b id="wp">'+watchPct(l)+'%</b></div><div class="bar"><i id="wpb" style="width:'+watchPct(l)+'%"></i></div></div>':"")+
     (l.body.length?'<div class="card" style="margin-top:14px"><h3>ملخص الدرس</h3>'+l.body.map(t=>'<p style="margin-top:8px">'+esc(t)+'</p>').join("")+'</div>':"")+
     examCard(l,l.nid,"اختبار الدرس",l.unlock&&c.lock==="pass"?"النجاح يفتح الدرس التالي":"")+'</div>'+
     '<div class="card" style="align-self:start"><h3>طبّق الآن</h3><p class="mut small" style="margin:4px 0 10px">'+l.cases.length+' حالة مرتبطة بهذا الدرس</p>'+
     l.cases.map(k=>{const cs=caseList(co).find(x=>x.code===k);const dn=st(co).done[k];return cs?'<a class="item" style="text-decoration:none;color:inherit;display:flex" href="#/practice/'+co+'/'+k+'"><span><b>'+k+'</b><span class="dot '+(dn?"ok":"")+'"></span><small>'+esc(cs.situation)+'</small></span></a>':""}).join("")+'</div></div>'+
     '<div class="row sp" style="margin-top:16px"><div class="row">'+(prev?'<a class="btn" href="#/lesson/'+c.id+'/'+prev.id+'">السابق</a>':"")+(nx?'<a class="btn" href="#/lesson/'+c.id+'/'+nx.id+'">التالي</a>':"")+'</div><span class="row"><span class="mut small" id="wneed" style="display:none">أكمل مشاهدة الفيديو لتفتح الزر</span><button class="btn pri" id="fin">'+(done?"إلغاء الإكمال":"أنهيت الدرس")+'</button></span></div>';
  }
  $("#app").innerHTML=h;
  const lg=$("#lg");if(lg&&matchMedia("(max-width:760px)").matches)lg.style.gridTemplateColumns="1fr";
  if($("#fin")){$("#fin").onclick=()=>{if(P.lessons[l.id])delete P.lessons[l.id];else P.lessons[l.id]=1;saveP();vLesson(cid,lid)};lmsGateFinish(l);lmsBindVideo(l)}
}

/* ===== الاختبارات ===== */
let QZ=null;
function lmsCaseQ(q){
  const v=DATA[q.co];if(!v)return null;const cs=caseList(q.co).find(x=>x.code===q.code);if(!cs)return null;
  return{t:"entry",co:q.co,q:cs.situation,entries:cs.entries,variants:cs.variants||[],no_entry:cs.no_entry,why:q.why||cs.explanation||"",code:q.code};
}
function qBuild(ex){
  const pool=ex.questions.map(q=>q.t==="case"?lmsCaseQ(q):q).filter(Boolean);
  const arr=ex.shuffle?pool.slice().sort(()=>Math.random()-.5):pool.slice();
  return arr.slice(0,Math.min(ex.count||arr.length,arr.length)).map(q=>{
    if(q.t==="mcq"){const o=q.opts.map((_,i)=>i);if(ex.shuffle)o.sort(()=>Math.random()-.5);return{...q,order:o}}
    return q});
}
function qGrade(q,a){
  if(q.t==="mcq")return Array.isArray(a)&&a.length===q.ans.length&&q.ans.every(x=>a.includes(x));
  if(q.t==="tf")return a===q.ans;
  const lines=(a||[]).filter(r=>r.a).map(r=>({a:r.a,d:+r.d||0,c:+r.c||0}));
  return okRes(check({entries:q.entries,variants:q.variants||[],no_entry:!!q.no_entry},lines));
}
const qSol=q=>q.t==="mcq"?q.ans.map(i=>q.opts[i]).join("، "):q.t==="tf"?(q.ans?"صح":"خطأ"):solText({entries:q.entries,no_entry:q.no_entry});
function quizOwner(nid){const n=LMS.by[nid];if(!n)return null;
  if(n.kind==="course")return LMS.courses.find(c=>c.nid===nid);
  if(n.kind==="section")return LMS.secs.find(s=>s.nid===nid);
  return null}
function vQuiz(id){
  const nid=+id,n=LMS.by[nid],ex=n&&n.data&&n.data.exam;
  if(!n||!ex||!ex.on){$("#app").innerHTML='<div class="card"><h2>لا يوجد اختبار هنا</h2><a class="btn" href="#/courses">الدورات</a></div>';return}
  const q=LP().quiz["q"+nid]||{att:0,best:0},left=ex.attempts?ex.attempts-(q.att||0):Infinity;
  if(!QZ||QZ.nid!==nid||QZ.done){
    if(left<=0){$("#app").innerHTML='<div class="card"><h2>استنفدت محاولات هذا الاختبار</h2><p class="mut" style="margin:6px 0 12px">أفضل نتيجة لك '+(q.best||0)+'%. تواصل مع المدرّب إن احتجت محاولة إضافية.</p><a class="btn" href="'+lmsBack(n)+'">رجوع</a></div>';return}
    $("#app").innerHTML='<div class="card"><h1 style="font-size:26px">'+esc(ex.title||n.title)+'</h1><div class="grid g3" style="margin:14px 0"><div class="kpi">الأسئلة<b>'+Math.min(ex.count,ex.questions.length)+'</b></div><div class="kpi">حد النجاح<b>'+ex.pass+'%</b></div><div class="kpi">'+(ex.time?'المدة<b>'+ex.time+' د':'المحاولات<b>'+(ex.attempts?left+' متبقية':"بلا حد"))+'</b></div></div><div class="row"><button class="btn pri" id="qgo">ابدأ الاختبار</button><a class="btn" href="'+lmsBack(n)+'">رجوع</a></div></div>';
    $("#qgo").onclick=()=>{QZ={nid,ex,qs:qBuild(ex),i:0,res:[],a:null,fb:false,done:false,deadline:ex.time?Date.now()+ex.time*60000:0};S.rows=[{},{}];vQuiz(nid)};
    return;
  }
  vQuizQ();
}
const lmsBack=n=>n.kind==="section"?"#/section/"+n.id:"#/course/"+courseKeyOf(n);
function courseKeyOf(n){let x=n;while(x&&x.kind!=="course")x=LMS.by[x.parent_id];return x?(x.data.key||"n"+x.id):""}
function vQuizQ(){
  const Z=QZ;clearInterval(Z.timer);
  if(Z.i>=Z.qs.length){finishQuiz();return}
  const q=Z.qs[Z.i],tot=Z.qs.length;
  let body="";
  if(q.t==="mcq"){
    const multi=q.ans.length>1;Z.a=Z.a||[];
    body='<p style="margin:10px 0;font-size:17px">'+esc(q.q)+'</p>'+(multi?'<p class="mut small">اختر كل الإجابات الصحيحة.</p>':"")+q.order.map(i=>'<label class="item" style="display:flex;gap:8px;align-items:center;cursor:pointer;margin-top:6px"><input type="'+(multi?"checkbox":"radio")+'" name="qo" value="'+i+'"'+(Z.a.includes(i)?" checked":"")+(Z.fb?" disabled":"")+'> <span>'+esc(q.opts[i])+'</span></label>').join("");
  }else if(q.t==="tf"){
    body='<p style="margin:10px 0;font-size:17px">'+esc(q.q)+'</p><div class="row"><button class="btn'+(Z.a===true?" pri":"")+'" data-tf="1"'+(Z.fb?" disabled":"")+'>صح</button><button class="btn'+(Z.a===false?" pri":"")+'" data-tf="0"'+(Z.fb?" disabled":"")+'>خطأ</button></div>';
  }else{
    S.co=q.co;
    body='<div class="sit" style="margin:10px 0">'+esc(q.q)+'</div>'+journalForm({no_entry:q.no_entry},false);
  }
  let fb="";
  if(Z.fb){const ok=qGrade(q,Z.q_a);fb='<div class="msg '+(ok?"ok":"bad")+'" style="margin-top:12px"><b>'+(ok?"إجابة صحيحة":"إجابة خاطئة")+'</b>'+(ok?"":'<div class="small" style="margin-top:4px;white-space:pre-line">الصحيح: '+esc(qSol(q))+'</div>')+(q.why?'<div class="small" style="margin-top:4px">'+esc(q.why)+'</div>':"")+'</div>'}
  const last=Z.i===tot-1;
  $("#app").innerHTML='<div class="row sp"><h1 style="font-size:24px">'+esc(Z.ex.title||(LMS.by[Z.nid]||{}).title||"اختبار")+'</h1><span class="row">'+(Z.deadline?'<span class="chip" id="qt"></span>':"")+'<span class="chip">سؤال '+(Z.i+1)+' من '+tot+'</span></span></div><div class="bar" style="margin:10px 0"><i style="width:'+Math.round(Z.i*100/tot)+'%"></i></div><div class="card" id="case">'+body+fb+'<div class="row" style="margin-top:14px"><button class="btn pri" id="qn">'+(Z.fb?(last?"إنهاء":"متابعة"):(Z.ex.show==="after"?"تحقق":last?"إنهاء":"التالي"))+'</button></div></div>';
  if(q.t==="mcq")document.querySelectorAll('[name="qo"]').forEach(x=>x.onchange=()=>{Z.a=[...document.querySelectorAll('[name="qo"]:checked')].map(y=>+y.value)});
  if(q.t==="tf")document.querySelectorAll("[data-tf]").forEach(b=>b.onclick=()=>{Z.a=b.dataset.tf==="1";vQuizQ()});
  if(q.t==="entry")bindJournal({no_entry:q.no_entry},vQuizQ);
  $("#qn").onclick=()=>{
    const ans=q.t==="entry"?S.rows.map(r=>({...r})):Z.a;
    if(Z.ex.show==="after"&&!Z.fb){Z.q_a=ans;Z.fb=true;vQuizQ();return}
    Z.res.push({q,a:Z.fb?Z.q_a:ans});Z.i++;Z.a=null;Z.fb=false;S.rows=[{},{}];vQuizQ();
  };
  if(Z.deadline){const tk=()=>{const left=Math.max(0,Z.deadline-Date.now());const e=$("#qt");if(!e){clearInterval(Z.timer);return}e.textContent=Math.floor(left/60000)+":"+String(Math.floor(left/1000)%60).padStart(2,"0");
    if(left<=0){clearInterval(Z.timer);const ans=q.t==="entry"?S.rows.map(r=>({...r})):Z.a;Z.res.push({q,a:ans});for(let k=Z.i+1;k<Z.qs.length;k++)Z.res.push({q:Z.qs[k],a:null});Z.i=Z.qs.length;vQuizQ()}};tk();Z.timer=setInterval(tk,500)}
}
function finishQuiz(){
  const Z=QZ;clearInterval(Z.timer);if(Z.done){return}
  const ok=Z.res.filter(r=>qGrade(r.q,r.a)).length,sc=Z.res.length?Math.round(ok*100/Z.res.length):0,pass=sc>=Z.ex.pass,n=LMS.by[Z.nid];
  const key="q"+Z.nid,q=LP().quiz[key]=LP().quiz[key]||{att:0,best:0,pass:false};
  q.att++;q.best=Math.max(q.best,sc);q.pass=q.pass||pass;q.date=new Date().toISOString().slice(0,10);
  let skipped=false;
  if(pass){
    if(n.kind==="lesson"&&n.data.unlock_on_pass!==false){const k=n.data.key||"n"+n.id;P.lessons[k]=1}
    if(n.kind==="course"&&n.data.skip){const c=LMS.courses.find(x=>x.nid===n.id);if(c){c.lessons.forEach(l=>{if(!P.lessons[l.id])P.lessons[l.id]=1});LP().skip[c.id]=1;skipped=true}}
    if(n.kind==="section"&&n.data.skip){const s=LMS.secs.find(x=>x.nid===n.id);if(s)s.courses.forEach(c=>{c.lessons.forEach(l=>{if(!P.lessons[l.id])P.lessons[l.id]=1});LP().skip[c.id]=1});skipped=true}
  }
  saveP();Z.done=true;
  const left=Z.ex.attempts?Z.ex.attempts-q.att:Infinity,show=Z.ex.show!=="never";
  $("#app").innerHTML='<div class="card"><div class="row sp"><h1 style="font-size:28px">نتيجة الاختبار</h1><span class="chip '+(pass?"ok":"bad")+'">'+(pass?"ناجح":"لم تنجح")+'</span></div><div class="grid g3" style="margin:14px 0"><div class="kpi">النتيجة<b>'+sc+'%</b></div><div class="kpi">الصحيح<b>'+ok+' / '+Z.res.length+'</b></div><div class="kpi">حد النجاح<b>'+Z.ex.pass+'%</b></div></div>'+
   (skipped?'<div class="msg ok">تخطّيت المحتوى باجتياز الاختبار، وعُلّمت دروسه مكتملة.</div>':"")+
   (show?'<h3>مراجعة الإجابات</h3>'+Z.res.map(r=>{const g=qGrade(r.q,r.a);return'<div class="sit"><div class="row sp"><b>'+esc(r.q.q).slice(0,120)+'</b><span class="chip '+(g?"ok":"bad")+'">'+(g?"صحيح":"خطأ")+'</span></div>'+(g?"":'<div class="mut small" style="margin-top:6px;white-space:pre-line">الصحيح: '+esc(qSol(r.q))+'</div>')+(r.q.why?'<div class="small" style="margin-top:4px">'+esc(r.q.why)+'</div>':"")+'</div>'}).join(""):"")+
   '<div class="row" style="margin-top:12px">'+(left>0?'<button class="btn pri" id="qagain">محاولة جديدة</button>':"")+'<a class="btn" href="'+lmsBack(n)+'">رجوع</a>'+(pass&&(n.kind==="course"||n.kind==="section")&&n.data.cert!==false?'<a class="btn" href="#/cert/q'+n.id+'">الشهادة</a>':"")+'</div></div>';
  if($("#qagain"))$("#qagain").onclick=()=>{QZ=null;vQuiz(Z.nid)};
}
function lmsCert(id){
  const nid=+id,n=LMS.by[nid],q=LP().quiz["q"+nid],ex=n&&n.data.exam;
  if(!n||!ex||(n.kind!=="course"&&n.kind!=="section")){vNotFound();return}
  if(!q||!q.pass){$("#app").innerHTML='<div class="card"><h2>الشهادة غير متاحة بعد</h2><p class="mut" style="margin:6px 0 12px">تحصل عليها بعد النجاح في اختبار «'+esc(n.title)+'» بنسبة '+ex.pass+'% أو أكثر.</p><a class="btn pri" href="#/quiz/'+nid+'">ابدأ الاختبار</a></div>';return}
  $("#app").innerHTML='<div class="cert" id="cert"><div class="mut">'+esc(brand())+'</div><h2>شهادة إتمام</h2><p>تشهد المنصة بأن</p><div class="nm">'+esc(P.user?P.user.name:"المتدرب")+'</div><p>أتمّ بنجاح '+(n.kind==="course"?"دورة":"قسم")+' «'+esc(n.title)+'» بنتيجة <b>'+q.best+'%</b></p><p class="mut small" style="margin-top:10px">التاريخ: '+esc(q.date||"")+'</p></div><div class="row" style="margin-top:14px"><button class="btn pri" id="pr">طباعة</button><a class="btn" href="'+lmsBack(n)+'">رجوع</a></div>';
  $("#pr").onclick=()=>{try{window.print()}catch(e){}};
}
