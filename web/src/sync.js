/* ===== مزامنة تقدّم المتدرب مع الخادم =====
   الحفظ المحلي يبقى كما هو (يعمل دون اتصال). عند الدخول بحساب حقيقي: يُجلب تقدّم الحساب ويُدمج مع المحلي (اتحاد لا يُضيّع شيئًا)،
   ثم يُرفع. بعد ذلك كل حفظ يُرفع بعد لحظة. */
const SYNC_KEYS=["prog","lessons","tests","nfq","lms","erp","start","lrm","rst"];
const SY={t:null,ready:false,busy:false,again:false,err:null,rev:0};
/* الدروس: قيمة الإكمال وقت الإكمال، والإلغاء يترك «شاهد حذف» (lrm) بوقته، فيفوز الأحدث بين الجهازين ولا يعود المحذوف بعد المزامنة.
   التصفير الكامل يسجّل P.rst.t؛ ومن لديه تصفير أحدث يُعتمد تقدّمه كاملًا ويُسقَط تقدّم الطرف الأقدم. */
function lsDone(k){P.lessons=P.lessons||{};P.lessons[k]=Date.now();if(P.lrm)delete P.lrm[k]}
function lsUndo(k){if(P.lessons)delete P.lessons[k];P.lrm=P.lrm||{};P.lrm[k]=Date.now()}
function lsToggle(k){if(P.lessons&&P.lessons[k])lsUndo(k);else lsDone(k)}
function syReset(){P.rst={t:Date.now()};P.lrm={}}
const SY_RK=["prog","lessons","tests","nfq"];
function syMergeAll(loc,srv){
  const lr=(loc.rst||{}).t||0,sr=(srv.rst||{}).t||0;let L=loc,S=srv;
  if(sr>lr){L=Object.assign({},loc);SY_RK.forEach(k=>delete L[k]);L.lrm={}}
  else if(lr>sr){S=Object.assign({},srv);SY_RK.forEach(k=>delete S[k]);S.lrm={}}
  const o={};
  SYNC_KEYS.forEach(k=>{if(k==="lessons"||k==="lrm")return;const v=syMerge(L[k],S[k]);if(v!==undefined)o[k]=v});
  const ls={},rm={},num=x=>typeof x==="number"?x:(x?1:0);
  const ks=new Set([].concat(Object.keys(L.lessons||{}),Object.keys(S.lessons||{}),Object.keys(L.lrm||{}),Object.keys(S.lrm||{})));
  ks.forEach(k=>{const d=Math.max(num((L.lessons||{})[k]),num((S.lessons||{})[k])),r=Math.max(num((L.lrm||{})[k]),num((S.lrm||{})[k]));if(d>r)ls[k]=d;else if(r)rm[k]=r});
  o.lessons=ls;o.lrm=rm;
  return o}
function syMerge(a,b){
  if(a===undefined)return b;if(b===undefined)return a;
  if(typeof a==="number"&&typeof b==="number")return Math.max(a,b);
  if(typeof a==="boolean"&&typeof b==="boolean")return a||b;
  if(Array.isArray(a)&&Array.isArray(b)){const seen=new Set(),o=[];a.concat(b).forEach(x=>{const k=JSON.stringify(x);if(!seen.has(k)){seen.add(k);o.push(x)}});return o}
  if(a&&b&&typeof a==="object"&&typeof b==="object"&&!Array.isArray(a)&&!Array.isArray(b)){const o={};Object.keys(a).concat(Object.keys(b)).forEach(k=>{if(!(k in o))o[k]=syMerge(a[k],b[k])});return o}
  return a;
}
const syOn=()=>!!(P.user&&P.user.server&&API.cfg().token);
const syPick=()=>{const o={};SYNC_KEYS.forEach(k=>{if(P[k]!==undefined)o[k]=P[k]});if(o.lms)o.lms=Object.assign({},o.lms,{quiz:undefined});return o};
function syQueue(){
  if(!SY.ready||!syOn())return;
  clearTimeout(SY.t);SY.t=setTimeout(syPush,1200);
}
async function syPush(n){
  if(!SY.ready||!syOn())return;
  if(SY.busy){SY.again=true;return}
  SY.busy=true;clearTimeout(SY.t);
  try{const r=await API.req("PUT","/api/progress",{data:syPick(),base:SY.rev});SY.rev=r.rev;SY.err=null}
  catch(e){
    if(e.status===409&&(n||0)<3){SY.busy=false;if(await syFetchMerge())return syPush((n||0)+1);return}   /* نسخة أحدث على الخادم: ادمجها ثم أعد الرفع */
    SY.err=e.message}
  SY.busy=false;if(SY.again){SY.again=false;syQueue()}
}
/* يجلب نسخة الخادم ويدمجها محليًا؛ يرجع true عند النجاح */
async function syFetchMerge(){
  let r;try{r=await API.req("GET","/api/progress")}catch(e){SY.err=e.message;return false}
  if(r.exists){const m=syMergeAll(syPick(),r.data);SYNC_KEYS.forEach(k=>{if(m[k]!==undefined)P[k]=m[k]})}
  SY.rev=r.rev||0;
  P.lms=P.lms||{watch:{},quiz:{},skip:{}};P.lms.quiz=(r.data.lms||{}).quiz||{};
  if(r.plan)P.plan=r.plan;
  try{localStorage.setItem(K2,JSON.stringify(P))}catch(e){}
  return true}
/* يرجع true إذا تغيّر شيء محليًا بعد الدمج */
async function syPull(){
  SY.ready=false;
  if(!syOn())return false;
  const before=JSON.stringify(syPick())+P.plan+JSON.stringify((P.lms||{}).quiz||{});
  if(!await syFetchMerge())return false;
  P.ov=P.ov||{brand:"",price:{},hide:{}};
  SY.ready=true;SY.err=null;
  await syPush();
  return before!==JSON.stringify(syPick())+P.plan+JSON.stringify(P.lms.quiz);
}
/* عند الخروج: يُرفع آخر ما فُعل ثم يُمسح التقدّم من هذا الجهاز كي لا يختلط بحساب آخر */
async function syLogout(){
  if(syOn()){clearTimeout(SY.t);try{if(SY.ready)await API.req("PUT","/api/progress",{data:syPick()})}catch(e){}try{await API.req("POST","/api/logout",{})}catch(e){}
    P.prog={};P.lessons={};P.tests={};P.nfq={};P.lrm={};delete P.rst;delete P.lms;delete P.erp;delete P.start;SY.rev=0}
  const c=API.cfg();c.token=null;c.admin=false;c.org_admin=[];c.mail=false;c.verified=true;c.on=false;SY.ready=false;
}
addEventListener("visibilitychange",()=>{if(document.visibilityState==="hidden"&&SY.ready&&syOn()){clearTimeout(SY.t);syPush()}});

/* ===== تأكيد البريد: شريط التنبيه وصفحات الرابط ===== */
function vbar(){
  const c=API.cfg(),need=!!(c.token&&c.mail&&c.verified===false);
  let b=document.getElementById("vbar");
  if(!need){if(b)b.remove();return}
  if(!b){b=document.createElement("div");b.id="vbar";b.className="msg warn";b.setAttribute("role","status");b.style.cssText="margin:10px auto;max-width:1100px";$("#app").parentNode.insertBefore(b,$("#app"))}
  b.innerHTML='لم تؤكد بريدك بعد: افتح رسالة التأكيد في بريدك لتفعيل اشتراك جهتك وإصدار شهاداتك. <button class="btn small" id="vresend" type="button">إعادة إرسال</button> <span id="vm"></span>';
  $("#vresend").onclick=async()=>{$("#vresend").disabled=true;try{await API.req("POST","/api/email/resend");$("#vm").textContent="أُرسلت الرسالة."}catch(e){$("#vm").textContent=e.message;$("#vresend").disabled=false}};
}
async function vConfirm(tok){
  $("#app").innerHTML='<p class="mut">جارٍ التأكيد…</p>';
  try{await API.req("POST","/api/email/confirm",{token:tok});const c=API.cfg();c.verified=true;saveP();
    $("#app").innerHTML='<div class="card auth" style="max-width:520px;margin:20px auto"><div class="msg ok"><b>تم تأكيد بريدك</b></div><p class="mut" style="margin:10px 0">يمكنك الآن الاستفادة من اشتراك جهتك وإصدار شهاداتك.</p><a class="btn pri" href="#/dash">متابعة</a></div>';
    if(c.token)API.refreshAdmin()}
  catch(e){$("#app").innerHTML='<div class="card auth" style="max-width:520px;margin:20px auto"><div class="msg bad"><b>'+esc(e.message)+'</b></div><a class="btn" href="#/login" style="margin-top:10px">تسجيل الدخول</a></div>'}
}
function vForgot(){
  $("#app").innerHTML='<div class="card auth" style="max-width:460px;margin:20px auto"><h1 style="font-size:26px">استعادة كلمة المرور</h1><p class="mut" style="margin:8px 0 14px">اكتب بريدك وسنرسل لك رابطًا لتعيين كلمة مرور جديدة.</p><div class="fld"><label for="fe">البريد</label><input type="email" id="fe" autocomplete="email"></div><div class="row" style="margin-top:12px"><button class="btn pri" id="fgo">إرسال الرابط</button><a class="btn" href="#/login" id="fback">رجوع</a></div><div id="fm" role="alert" style="margin-top:10px"></div></div>';
  $("#fback").onclick=e=>{e.preventDefault();vLogin("in")};
  $("#fgo").onclick=async()=>{$("#fgo").disabled=true;try{await API.req("POST","/api/forgot",{email:$("#fe").value.trim()});$("#fm").innerHTML='<div class="msg ok">إن كان البريد مسجّلًا فقد أُرسل إليه الرابط. افحص الوارد والرسائل غير المرغوبة.</div>'}catch(e){$("#fm").innerHTML='<div class="msg bad">'+esc(e.message)+'</div>'}$("#fgo").disabled=false};
}
function vReset(tok){
  $("#app").innerHTML='<div class="card auth" style="max-width:460px;margin:20px auto"><h1 style="font-size:26px">كلمة مرور جديدة</h1><div class="fld"><label for="rp">كلمة المرور (8 أحرف على الأقل)</label><input type="password" id="rp" autocomplete="new-password"></div><div class="row" style="margin-top:12px"><button class="btn pri" id="rgo">حفظ</button></div><div id="rm" role="alert" style="margin-top:10px"></div></div>';
  $("#rgo").onclick=async()=>{$("#rgo").disabled=true;try{await API.req("POST","/api/reset",{token:tok,password:$("#rp").value});$("#rm").innerHTML='<div class="msg ok">تم تغيير كلمة المرور. <a href="#/login">سجّل الدخول</a></div>'}catch(e){$("#rgo").disabled=false;$("#rm").innerHTML='<div class="msg bad">'+esc(e.message)+'</div>'}};
}
