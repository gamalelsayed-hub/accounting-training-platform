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
    const r=await API.req("GET",adm?"/api/admin/lms":"/api/lms");
    if(!r)return false;
    lmsBuild(r.nodes||[],adm);return LMS.on;
  }catch(e){return false}
}
function lmsBuild(nodes,adm){
  if(!CONTENT.legacy)CONTENT.legacy=CONTENT.courses;
  const by={};nodes.forEach(n=>{by[n.id]=n;n.kids=[]});
  nodes.forEach(n=>{if(n.parent_id!=null&&by[n.parent_id])by[n.parent_id].kids.push(n)});
  const kids=(n,k)=>n.kids.filter(x=>x.kind===k);
  const mkLesson=(n,c,tp)=>({nid:n.id,id:n.data.key||"n"+n.id,title:n.title,min:n.data.min||0,body:n.data.body||[],cases:n.data.cases||[],free:!!n.data.free,video:n.data.video||"",vlogin:!!n.data._vlogin,watch:n.data.watch||0,
    exam:n.data.exam||null,unlock:n.data.unlock_on_pass!==false,lk:n.data._lk||"",draft:!n.active,topic:tp,course:c});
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
  if(l.vlogin)return'<div class="vid vid-login"><div><b style="font-size:18px">سجّل الدخول لمشاهدة الفيديو</b><p style="opacity:.8;margin:6px 0 12px">الفيديوهات متاحة للمتدربين المسجّلين فقط.</p><a class="btn pri" href="#/login">دخول أو إنشاء حساب</a></div></div>';
  if(!l.video)return'<div class="vid"><div><b style="font-size:18px">مكان فيديو الشرح</b><p style="opacity:.8;margin-top:6px">يُسجَّل الفيديو بعد اعتماد المحتوى، ثم يظهر هنا.</p></div></div>';
  const y=ytId(l.video),v=vmId(l.video);
  /* يوتيوب: مشغّل بلا أزرار يوتيوب ولا اقتراحات، وأزرارنا تحت الصورة (لا شيء فوق المشغّل التزامًا بشروط يوتيوب) */
  if(y)return'<div class="pv" id="pv" oncontextmenu="return false"><div class="vid yt"><div id="yt"></div></div><div class="pv-bar" dir="ltr">'+
    '<button class="pv-b" id="pv-play" aria-label="تشغيل">▶</button><span class="pv-t" id="pv-cur">0:00</span>'+
    '<input type="range" id="pv-seek" min="0" max="1000" value="0" aria-label="موضع الفيديو"><span class="pv-t" id="pv-dur">0:00</span>'+
    '<button class="pv-b" id="pv-mute" aria-label="كتم الصوت">🔊</button><input type="range" id="pv-vol" min="0" max="100" value="100" aria-label="مستوى الصوت">'+
    '<select id="pv-rate" aria-label="السرعة"><option value="0.75">0.75×</option><option value="1" selected>1×</option><option value="1.25">1.25×</option><option value="1.5">1.5×</option><option value="2">2×</option></select>'+
    '<button class="pv-b" id="pv-fs" aria-label="ملء الشاشة">⛶</button></div></div>';
  if(v)return'<div class="vid yt"><iframe src="https://player.vimeo.com/video/'+v+'" allow="autoplay; fullscreen" allowfullscreen title="'+esc(l.title)+'"></iframe></div>';
  if(isFile(l.video))return'<div class="vid yt" oncontextmenu="return false"><video id="vf" controls controlslist="nodownload" disablepictureinpicture playsinline src="'+esc(l.video)+'"></video></div>';
  return'<div class="card"><a class="btn" href="'+esc(l.video)+'" target="_blank" rel="noopener">افتح الفيديو</a></div>';
}
const pvTime=t=>{t=Math.max(0,Math.floor(t||0));const h=Math.floor(t/3600),m=Math.floor(t%3600/60),x=String(t%60).padStart(2,"0");return h?h+":"+String(m).padStart(2,"0")+":"+x:m+":"+x};
function pvControls(p){
  const $p=id=>document.getElementById(id);let drag=false;
  const draw=()=>{if(!$p("pv-play"))return;let d=0,c=0,st=-1;try{d=p.getDuration()||0;c=p.getCurrentTime()||0;st=p.getPlayerState()}catch(e){}
    $p("pv-play").textContent=st===1||st===3?"❚❚":"▶";$p("pv-play").setAttribute("aria-label",st===1?"إيقاف مؤقت":"تشغيل");
    $p("pv-cur").textContent=pvTime(c);$p("pv-dur").textContent=pvTime(d);if(!drag&&d)$p("pv-seek").value=Math.round(c*1000/d)};
  $p("pv-play").onclick=()=>{try{p.getPlayerState()===1?p.pauseVideo():p.playVideo()}catch(e){}};
  const sk=$p("pv-seek");sk.oninput=()=>{drag=true;try{$p("pv-cur").textContent=pvTime(sk.value*p.getDuration()/1000)}catch(e){}};
  sk.onchange=()=>{drag=false;try{p.seekTo(sk.value*p.getDuration()/1000,true)}catch(e){}};
  $p("pv-mute").onclick=()=>{try{if(p.isMuted()){p.unMute();$p("pv-mute").textContent="🔊"}else{p.mute();$p("pv-mute").textContent="🔇"}}catch(e){}};
  $p("pv-vol").oninput=()=>{try{p.setVolume(+$p("pv-vol").value);if(+$p("pv-vol").value>0&&p.isMuted()){p.unMute();$p("pv-mute").textContent="🔊"}}catch(e){}};
  $p("pv-rate").onchange=()=>{try{p.setPlaybackRate(+$p("pv-rate").value)}catch(e){}};
  $p("pv-fs").onclick=()=>{const w=$p("pv");if(!w)return;if(document.fullscreenElement)document.exitFullscreen();else if(w.requestFullscreen)w.requestFullscreen();else if(w.webkitRequestFullscreen)w.webkitRequestFullscreen()};
  $p("pv").onkeydown=e=>{if(e.target.tagName==="INPUT"||e.target.tagName==="SELECT")return;
    if(e.key===" "||e.key==="k"){e.preventDefault();$p("pv-play").click()}
    else if(e.key==="ArrowRight"||e.key==="ArrowLeft"){e.preventDefault();try{p.seekTo(p.getCurrentTime()+(e.key==="ArrowRight"?5:-5),true)}catch(x){}}};
  return draw;
}
function lmsBindVideo(l){
  if(!l.video)return;const y=ytId(l.video),st={last:null};
  LMS.track=true;
  if(y){
    loadYT().then(()=>{
      if(!$("#yt"))return;
      let p,draw=()=>{};const tick=()=>{if(!$("#yt")||!p||!p.getCurrentTime){return}draw=pvControls(p);clearInterval(LMS.timer);LMS.timer=setInterval(()=>{if(!$("#yt")){clearInterval(LMS.timer);return}
        try{const s=p.getPlayerState();lmsTrack(l,p.getCurrentTime(),p.getDuration(),s===1,st);draw()}catch(e){}},500)};
      /* معاملات موثّقة في واجهة يوتيوب: بلا أزرار يوتيوب ولا لوحة مفاتيح ولا ملء شاشة منه ولا ملاحظات، والاقتراحات من القناة نفسها فقط، ونطاق بلا ملفات تتبّع */
      p=new YT.Player("yt",{host:"https://www.youtube-nocookie.com",videoId:y,playerVars:{controls:0,disablekb:1,fs:0,rel:0,iv_load_policy:3,modestbranding:1,playsinline:1,origin:location.origin},
        events:{onReady:tick,onStateChange:e=>{draw();if(e.data===0)lmsTrack(l,p.getDuration(),p.getDuration(),false,st)}}});
    }).catch(()=>{LMS.track=false;const h=$("#pv");if(h)h.outerHTML='<div class="vid"><div><b>تعذّر تحميل مشغّل الفيديو</b><p style="opacity:.8;margin:6px 0 12px">تأكد من الإنترنت ثم أعد المحاولة.</p><button class="btn pri" onclick="location.reload()">إعادة المحاولة</button></div></div>';lmsGateFinish(l)});
  }else if(isFile(l.video)){
    const v=$("#vf");if(v){v.ontimeupdate=()=>lmsTrack(l,v.currentTime,v.duration||0,!v.paused,st);v.onended=()=>lmsTrack(l,v.duration,v.duration,false,st)}
  }else LMS.track=false;
}

/* ===== القفل ===== */
function seqLock(c,l){
  if(l.lk==="seq"){const pv=c.lessons[c.lessons.indexOf(l)-1];return"انجح في اختبار الدرس السابق أولًا"+(pv?": "+pv.title:"")}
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
const courseMin=c=>c.lessons.reduce((a,l)=>a+(+l.min||0),0);
const fmtMin=m=>m>=60?(Math.floor(m/60)+" س"+(m%60?" و"+m%60+" د":"")):m+" دقيقة";
function lessonSteps(c,l,co,done){
  const q=LP().quiz["q"+l.nid]||{},ds=st(co).done,dn=l.cases.filter(k=>ds[k]).length,st_=[];
  if(l.video)st_.push({t:"شاهد الفيديو",ok:done||(l.watch>0?watchPct(l)>=l.watch:watchPct(l)>=90),d:l.watch>0?watchPct(l)+"%":""});
  if(l.cases.length)st_.push({t:"طبّق الحالات",ok:dn>=l.cases.length,d:dn+"/"+l.cases.length});
  if(qOn(l))st_.push({t:"اختبر نفسك",ok:!!q.pass,d:q.pass?q.best+"%":""});
  st_.push({t:"أنهِ الدرس",ok:done,d:""});
  const nx=st_.find(x=>!x.ok);
  return'<div class="card" style="margin:6px 0 14px;padding:12px 16px"><div class="row" style="gap:8px;flex-wrap:wrap">'+st_.map((x,i)=>'<span class="chip'+(x.ok?" ok":"")+'">'+(x.ok?"✓ ":(i+1)+". ")+x.t+(x.d?" · "+x.d:"")+'</span>').join("")+'</div><p class="mut small" style="margin-top:8px">'+(nx?"الخطوة التالية: "+nx.t:"أنجزت كل خطوات هذا الدرس.")+'</p></div>';
}
function courseCard(c){
  const p=courseProg(c);
  return'<a class="card" href="#/course/'+c.id+'" style="text-decoration:none;color:inherit;display:grid;gap:8px;align-content:start"><div class="row sp"><span class="chip">'+LV[c.level]+'</span>'+(price(c)?'<span class="chip gold">'+price(c)+' ر.س</span>':'<span class="chip ok">مجانية</span>')+draftChip(c)+'</div><h3>'+esc(c.title)+'</h3><p class="mut small">'+esc(c.desc)+'</p><div class="bar"><i style="width:'+p.p+'%"></i></div><span class="small mut">'+c.lessons.length+' دروس'+(courseMin(c)?' · '+fmtMin(courseMin(c)):'')+' · أنجزت '+p.d+'</span></a>';
}
function ownerBar(){return isOwner()?'<div class="row" style="margin:8px 0"><span class="chip gold">أدوات المالك</span><a class="btn small" href="#/courses-admin">إدارة الدورات</a></div>':""}
function vCourses(){
  if(!LMS.on||!LMS.secs.length){
    const cs=CONTENT.courses.filter(c=>!hidden(c));
    $("#app").innerHTML='<div class="row sp"><h1 style="font-size:30px">الدورات</h1></div>'+ownerBar()+'<p class="mut" style="margin:6px 0 16px">كل درس مرتبط بحالات عملية. الدرس الأول من كل دورة مفتوح للتجربة.</p><div class="grid g3">'+cs.map(courseCard).join("")+'</div>';return}
  const loose=LMS.courses.filter(c=>c.section==null&&!hidden(c));
  $("#app").innerHTML='<div class="row sp"><h1 style="font-size:30px">الدورات</h1></div>'+ownerBar()+
   LMS.secs.map(s=>'<section style="margin-top:22px"><div class="row sp"><h2><a href="#/section/'+s.nid+'" style="text-decoration:none;color:inherit">'+esc(s.title)+'</a>'+draftChip(s)+'</h2><span class="row">'+examBadge(s,s.nid)+'<a class="btn small" href="#/section/'+s.nid+'">عرض القسم</a></span></div>'+(s.desc?'<p class="mut" style="margin:4px 0 10px">'+esc(s.desc)+'</p>':"")+
     '<div class="grid g3">'+(s.courses.filter(c=>!hidden(c)).map(courseCard).join("")||'<p class="mut">لا دورات في هذا القسم بعد.</p>')+'</div></section>').join("")+
   (loose.length?'<section style="margin-top:22px"><h2>دورات أخرى</h2><div class="grid g3" style="margin-top:8px">'+loose.map(courseCard).join("")+'</div></section>':"");
}
function examCard(x,nid,title,note){
  if(!qOn(x))return"";
  const q=LP().quiz["q"+nid]||{},ex=x.exam;
  return'<div class="card" style="margin-top:14px"><div class="row sp"><h3>'+esc(ex.title||title)+'</h3>'+(q.pass?'<span class="chip ok">ناجح · '+q.best+'%</span>':q.att?'<span class="chip">أفضل نتيجة '+q.best+'%</span>':'<span class="chip">لم تبدأ</span>')+'</div><p class="mut small" style="margin:6px 0 10px">'+Math.min(ex.count,exN(ex))+' سؤال · النجاح من '+ex.pass+'%'+(ex.time?' · '+ex.time+' دقيقة':"")+(ex.attempts?' · '+(q.att||0)+' من '+ex.attempts+' محاولات':"")+(note?' · '+note:"")+'</p><div class="row"><a class="btn pri" href="#/quiz/'+nid+'">'+(q.att?"محاولة جديدة":"ابدأ الاختبار")+'</a>'+(q.pass?'<a class="btn" href="#/cert/q'+nid+'">الشهادة</a>':"")+'</div></div>';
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
  (c.topics||[{implicit:true,lessons:c.lessons}]).forEach(t=>{
    if(!t.implicit)rows+='<div class="row sp" style="padding:14px 0 4px"><h3>'+esc(t.title)+draftChip(t)+'</h3>'+examBadge(t,t.nid)+'</div>'+(t.desc?'<p class="mut small">'+esc(t.desc)+'</p>':"");
    t.lessons.forEach(l=>{n++;const s=lessonState(c,l);
      rows+='<a href="#/lesson/'+c.id+'/'+l.id+'" style="display:flex;justify-content:space-between;gap:10px;padding:12px 0;border-bottom:1px solid var(--line);text-decoration:none;color:inherit"><span><b>'+n+'. '+esc(l.title)+'</b>'+draftChip(l)+'<br><span class="mut small">'+(l.min?l.min+' دقيقة · ':"")+(l.video||l.vlogin?'فيديو · ':"")+l.cases.length+' حالة عملية'+(qOn(l)?' · اختبار':"")+'</span></span><span>'+chipOf(s)+'</span></a>'});
    if(!t.implicit&&qOn(t)&&LMS.on)rows+=examCard(t,t.nid,"اختبار الموضوع: "+t.title);
  });
  const sk=LP().skip[c.id];
  $("#app").innerHTML='<a href="#/courses" class="small">← كل الدورات</a>'+(sec?' <a href="#/section/'+sec.id+'" class="small">· '+esc(sec.title)+'</a>':"")+'<div class="row sp" style="margin:8px 0"><h1 style="font-size:30px">'+esc(c.title)+draftChip(c)+'</h1>'+(price(c)?'<span class="chip gold">'+price(c)+' ر.س أو ضمن الاشتراك</span>':'<span class="chip ok">مجانية</span>')+'</div>'+ownerBar()+'<p class="mut">'+esc(c.desc)+'</p>'+(courseMin(c)?'<p class="mut small" style="margin-top:6px">'+c.lessons.length+' دروس · المدة الإجمالية نحو '+fmtMin(courseMin(c))+'</p>':"")+'<div class="bar" style="margin:12px 0"><i style="width:'+p.p+'%"></i></div>'+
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
    h+=lessonSteps(c,l,co,done);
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
  if($("#fin")){$("#fin").onclick=()=>{lsToggle(l.id);saveP();vLesson(cid,lid)};lmsGateFinish(l);lmsBindVideo(l)}
}

/* ===== الاختبارات ===== */
let QZ=null;
function lmsCaseQ(q){
  const v=DATA[q.co];if(!v)return null;const cs=caseList(q.co).find(x=>x.code===q.code);if(!cs)return null;
  return{t:"entry",co:q.co,q:cs.situation,entries:cs.entries,variants:cs.variants||[],no_entry:cs.no_entry,why:q.why||cs.explanation||"",code:q.code};
}
function quizOwner(nid){const n=LMS.by[nid];if(!n)return null;
  if(n.kind==="course")return LMS.courses.find(c=>c.nid===nid);
  if(n.kind==="section")return LMS.secs.find(s=>s.nid===nid);
  return null}
const exN=ex=>ex.n!=null?ex.n:(ex.questions||[]).length;
function vQuiz(id){
  const nid=+id,n=LMS.by[nid],ex=n&&n.data&&n.data.exam;
  if(!n||!ex||!ex.on){$("#app").innerHTML='<div class="card"><h2>لا يوجد اختبار هنا</h2><a class="btn" href="#/courses">الدورات</a></div>';return}
  if(!syOn()){$("#app").innerHTML='<div class="card"><h2>الاختبار يتطلب حسابًا</h2><p class="mut" style="margin:6px 0 12px">تُصحَّح الاختبارات على الخادم وتُحفظ نتيجتك وشهادتك في حسابك. أنشئ حسابًا أو سجّل الدخول.</p><div class="row"><a class="btn pri" href="#/login">تسجيل الدخول</a><a class="btn" href="'+lmsBack(n)+'">رجوع</a></div></div>';return}
  if(QZ&&QZ.nid===nid&&!QZ.done){vQuizQ();return}
  $("#app").innerHTML='<p class="mut">جارٍ التحميل…</p>';
  API.req("GET","/api/quiz/"+nid+"/status").then(q=>{
    LP().quiz["q"+nid]={att:q.att,best:q.best,pass:q.pass,date:q.date};
    const left=q.left==null?Infinity:q.left;
    if(left<=0){$("#app").innerHTML='<div class="card"><h2>استنفدت محاولات هذا الاختبار</h2><p class="mut" style="margin:6px 0 12px">أفضل نتيجة لك '+(q.best||0)+'%. تواصل مع المدرّب إن احتجت محاولة إضافية.</p><a class="btn" href="'+lmsBack(n)+'">رجوع</a></div>';return}
    $("#app").innerHTML='<div class="card"><h1 style="font-size:26px">'+esc(ex.title||n.title)+'</h1><div class="grid g3" style="margin:14px 0"><div class="kpi">الأسئلة<b>'+Math.min(ex.count||exN(ex),exN(ex))+'</b></div><div class="kpi">حد النجاح<b>'+ex.pass+'%</b></div><div class="kpi">'+(ex.time?'المدة<b>'+ex.time+' د':'المحاولات<b>'+(ex.attempts?left+' متبقية':"بلا حد"))+'</b></div></div><div class="row"><button class="btn pri" id="qgo">ابدأ الاختبار</button><a class="btn" href="'+lmsBack(n)+'">رجوع</a></div><div id="qerr" role="alert"></div></div>';
    $("#qgo").onclick=async()=>{
      $("#qgo").disabled=true;
      try{const r=await API.req("POST","/api/quiz/"+nid+"/start");
        let i=0;while(r.answered.includes(i))i++;
        QZ={nid,ex,att:r.attempt,qs:r.questions,i,a:null,fb:null,done:false,show:r.show,deadline:r.seconds_left==null?0:Date.now()+r.seconds_left*1000};S.rows=[{},{}];vQuiz(nid)}
      catch(e){$("#qgo").disabled=false;$("#qerr").innerHTML=errBox(e)}};
  }).catch(e=>{$("#app").innerHTML='<div class="card">'+errBox(e)+'</div>'});
}
const lmsBack=n=>n.kind==="section"?"#/section/"+n.id:"#/course/"+courseKeyOf(n);
function courseKeyOf(n){let x=n;while(x&&x.kind!=="course")x=LMS.by[x.parent_id];return x?(x.data.key||"n"+x.id):""}
function vQuizQ(){
  const Z=QZ;clearInterval(Z.timer);
  if(Z.i>=Z.qs.length){finishQuiz();return}
  const q=Z.qs[Z.i],tot=Z.qs.length;
  let body="";
  if(q.t==="mcq"){
    Z.a=Z.a||[];
    body='<p style="margin:10px 0;font-size:17px">'+esc(q.q)+'</p>'+(q.multi?'<p class="mut small">اختر كل الإجابات الصحيحة.</p>':"")+q.opts.map((o,i)=>'<label class="item" style="display:flex;gap:8px;align-items:center;cursor:pointer;margin-top:6px"><input type="'+(q.multi?"checkbox":"radio")+'" name="qo" value="'+i+'"'+(Z.a.includes(i)?" checked":"")+(Z.fb?" disabled":"")+'> <span>'+esc(o)+'</span></label>').join("");
  }else if(q.t==="tf"){
    body='<p style="margin:10px 0;font-size:17px">'+esc(q.q)+'</p><div class="row"><button class="btn'+(Z.a===true?" pri":"")+'" data-tf="1"'+(Z.fb?" disabled":"")+'>صح</button><button class="btn'+(Z.a===false?" pri":"")+'" data-tf="0"'+(Z.fb?" disabled":"")+'>خطأ</button></div>';
  }else{
    S.co=q.co;
    body='<div class="sit" style="margin:10px 0">'+esc(q.q)+'</div>'+journalForm({no_entry:q.no_entry},false);
  }
  let fb="";
  if(Z.fb){const f=Z.fb;fb='<div class="msg '+(f.ok?"ok":"bad")+'" style="margin-top:12px"><b>'+(f.ok?"إجابة صحيحة":"إجابة خاطئة")+'</b>'+(f.ok?"":'<div class="small" style="margin-top:4px;white-space:pre-line">الصحيح: '+esc(f.sol)+'</div>')+(f.why?'<div class="small" style="margin-top:4px">'+esc(f.why)+'</div>':"")+'</div>'}
  const last=Z.i===tot-1;
  $("#app").innerHTML='<div class="row sp"><h1 style="font-size:24px">'+esc(Z.ex.title||(LMS.by[Z.nid]||{}).title||"اختبار")+'</h1><span class="row">'+(Z.deadline?'<span class="chip" id="qt"></span>':"")+'<span class="chip">سؤال '+(Z.i+1)+' من '+tot+'</span></span></div><div class="bar" style="margin:10px 0"><i style="width:'+Math.round(Z.i*100/tot)+'%"></i></div><div class="card" id="case">'+body+fb+'<div class="row" style="margin-top:14px"><button class="btn pri" id="qn">'+(Z.fb?(last?"إنهاء":"متابعة"):(Z.show==="after"?"تحقق":last?"إنهاء":"التالي"))+'</button></div><div id="qerr" role="alert"></div></div>';
  if(q.t==="mcq")document.querySelectorAll('[name="qo"]').forEach(x=>x.onchange=()=>{Z.a=[...document.querySelectorAll('[name="qo"]:checked')].map(y=>+y.value)});
  if(q.t==="tf")document.querySelectorAll("[data-tf]").forEach(b=>b.onclick=()=>{Z.a=b.dataset.tf==="1";vQuizQ()});
  if(q.t==="entry")bindJournal({no_entry:q.no_entry},vQuizQ);
  const cur=()=>q.t==="entry"?S.rows.map(r=>({a:r.a||"",d:r.d||"",c:r.c||""})):(Z.a==null?(q.t==="mcq"?[]:null):Z.a);
  const send=async()=>{const a=cur();if(a===null)return null;return API.req("POST","/api/quiz/attempt/"+Z.att+"/answer",{i:Z.i,a})};
  const next=()=>{Z.i++;Z.a=null;Z.fb=null;S.rows=[{},{}];vQuizQ()};
  $("#qn").onclick=async()=>{
    if(Z.fb){next();return}
    $("#qn").disabled=true;
    try{
      const r=await send();
      if(Z.show==="after"&&r){Z.fb=r;vQuizQ();return}
      next();
    }catch(e){$("#qn").disabled=false;$("#qerr").innerHTML=errBox(e)}
  };
  if(Z.deadline){const tk=async()=>{const left=Math.max(0,Z.deadline-Date.now());const e=$("#qt");if(!e){clearInterval(Z.timer);return}e.textContent=Math.floor(left/60000)+":"+String(Math.floor(left/1000)%60).padStart(2,"0");
    if(left<=0){clearInterval(Z.timer);try{if(!Z.fb)await send()}catch(x){}Z.i=Z.qs.length;finishQuiz()}};tk();Z.timer=setInterval(tk,500)}
}
async function finishQuiz(){
  const Z=QZ;clearInterval(Z.timer);if(Z.done)return;Z.done=true;
  $("#app").innerHTML='<p class="mut">جارٍ احتساب النتيجة…</p>';
  let r;try{r=await API.req("POST","/api/quiz/attempt/"+Z.att+"/finish")}catch(e){Z.done=false;$("#app").innerHTML='<div class="card">'+errBox(e)+'<a class="btn" href="#/courses">الدورات</a></div>';return}
  const n=LMS.by[Z.nid],pass=r.pass,sc=r.score,tot=Z.qs.length,ok=r.review?r.review.filter(x=>x.ok).length:Math.round(sc*tot/100);
  LP().quiz["q"+Z.nid]={att:r.att,best:r.best,pass:r.passed_ever,date:new Date().toISOString().slice(0,10)};
  let skipped=false;
  if(pass){
    if(n.kind==="lesson"&&n.data.unlock_on_pass!==false){const k=n.data.key||"n"+n.id;lsDone(k)}
    if(n.kind==="course"&&n.data.skip){const c=LMS.courses.find(x=>x.nid===n.id);if(c){c.lessons.forEach(l=>{if(!P.lessons[l.id])lsDone(l.id)});LP().skip[c.id]=1;skipped=true}}
    if(n.kind==="section"&&n.data.skip){const s=LMS.secs.find(x=>x.nid===n.id);if(s)s.courses.forEach(c=>{c.lessons.forEach(l=>{if(!P.lessons[l.id])lsDone(l.id)});LP().skip[c.id]=1});skipped=true}
  }
  saveP();
  if(pass&&(r.skip||n.kind==="lesson"||n.kind==="topic"))loadLms().then(()=>{});          /* يفتح ما قُفل بهذا النجاح */
  const left=r.left==null?Infinity:r.left;
  $("#app").innerHTML='<div class="card"><div class="row sp"><h1 style="font-size:28px">نتيجة الاختبار</h1><span class="chip '+(pass?"ok":"bad")+'">'+(pass?"ناجح":"لم تنجح")+'</span></div><div class="grid g3" style="margin:14px 0"><div class="kpi">النتيجة<b>'+sc+'%</b></div><div class="kpi">الصحيح<b>'+ok+' / '+tot+'</b></div><div class="kpi">حد النجاح<b>'+Z.ex.pass+'%</b></div></div>'+
   (skipped?'<div class="msg ok">تخطّيت المحتوى باجتياز الاختبار، وعُلّمت دروسه مكتملة.</div>':"")+
   (r.review?'<h3>مراجعة الإجابات</h3>'+r.review.map((v,i)=>{const q=Z.qs[i];return'<div class="sit"><div class="row sp"><b>'+esc(q.q).slice(0,120)+'</b><span class="chip '+(v.ok?"ok":"bad")+'">'+(v.ok?"صحيح":"خطأ")+'</span></div>'+(v.ok?"":'<div class="mut small" style="margin-top:6px;white-space:pre-line">الصحيح: '+esc(v.sol)+'</div>')+(v.why?'<div class="small" style="margin-top:4px">'+esc(v.why)+'</div>':"")+'</div>'}).join(""):"")+
   '<div class="row" style="margin-top:12px">'+(left>0?'<button class="btn pri" id="qagain">محاولة جديدة</button>':"")+'<a class="btn" href="'+lmsBack(n)+'">رجوع</a>'+(r.cert?'<a class="btn gold" href="#/cert/q'+Z.nid+'">الشهادة</a>':"")+'</div></div>';
  if($("#qagain"))$("#qagain").onclick=()=>{QZ=null;vQuiz(Z.nid)};
}
async function lmsCert(id){
  const nid=+id,n=LMS.by[nid],ex=n&&n.data.exam;
  if(!n||!ex||(n.kind!=="course"&&n.kind!=="section")){vNotFound();return}
  if(!syOn()){$("#app").innerHTML='<div class="card"><h2>الشهادة الموثّقة تتطلب حسابًا</h2><p class="mut" style="margin:6px 0 12px">تصدر الشهادة من الخادم برقم تحقق بعد نجاحك في الاختبار وأنت مسجّل الدخول.</p><a class="btn pri" href="#/login">تسجيل الدخول</a></div>';return}
  $("#app").innerHTML='<p class="mut">جارٍ التحميل…</p>';
  let c;try{c=await API.req("GET","/api/cert/"+nid)}catch(e){$("#app").innerHTML='<div class="card"><h2>الشهادة غير متاحة بعد</h2><p class="mut" style="margin:6px 0 12px">تحصل عليها بعد النجاح في اختبار «'+esc(n.title)+'» بنسبة '+ex.pass+'% أو أكثر.</p><a class="btn pri" href="#/quiz/'+nid+'">ابدأ الاختبار</a></div>';return}
  const vu=location.origin+location.pathname+"#/verify/"+c.code;
  $("#app").innerHTML='<div class="cert" id="cert"><div class="mut">'+esc(brand())+'</div><h2>شهادة إتمام</h2><p>تشهد المنصة بأن</p><div class="nm">'+esc(c.holder)+'</div><p>أتمّ بنجاح '+(c.kind==="course"?"دورة":"قسم")+' «'+esc(c.title)+'» بنتيجة <b>'+c.score+'%</b></p><p class="mut small" style="margin-top:10px">التاريخ: '+esc(c.issued)+'</p><p class="small" style="margin-top:6px">رقم الشهادة: <b dir="ltr">'+esc(c.code)+'</b></p><p class="mut small" dir="ltr" style="word-break:break-all">'+esc(vu)+'</p></div><div class="row" style="margin-top:14px"><button class="btn pri" id="pr">طباعة</button><a class="btn" href="'+lmsBack(n)+'">رجوع</a></div>';
  $("#pr").onclick=()=>{try{window.print()}catch(e){}};
}
async function vVerify(code){
  $("#app").innerHTML='<p class="mut">جارٍ التحقق…</p>';
  try{const r=await API.req("GET","/api/verify/"+encodeURIComponent(code||""));
    $("#app").innerHTML='<div class="card" style="max-width:520px;margin:20px auto"><div class="msg ok"><b>شهادة صحيحة</b></div><p style="margin-top:12px">صادرة إلى <b>'+esc(r.holder)+'</b></p><p>عن '+(r.kind==="course"?"دورة":"قسم")+' «'+esc(r.title)+'» بنتيجة '+r.score+'%</p><p class="mut small">تاريخ الإصدار: '+esc(r.issued)+' · الرقم: <span dir="ltr">'+esc(r.code)+'</span></p></div>';
  }catch(e){$("#app").innerHTML='<div class="card" style="max-width:520px;margin:20px auto"><div class="msg bad"><b>رقم الشهادة غير صحيح</b></div><p class="mut small" style="margin-top:8px">تأكد من الرقم كما هو مكتوب على الشهادة.</p></div>'}
}
