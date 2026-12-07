/* ===== مزامنة تقدّم المتدرب مع الخادم =====
   الحفظ المحلي يبقى كما هو (يعمل دون اتصال). عند الدخول بحساب حقيقي: يُجلب تقدّم الحساب ويُدمج مع المحلي (اتحاد لا يُضيّع شيئًا)،
   ثم يُرفع. بعد ذلك كل حفظ يُرفع بعد لحظة. */
const SYNC_KEYS=["prog","lessons","tests","nfq","lms","erp","start"];
const SY={t:null,ready:false,busy:false,again:false,err:null};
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
async function syPush(){
  if(!SY.ready||!syOn())return;
  if(SY.busy){SY.again=true;return}
  SY.busy=true;clearTimeout(SY.t);
  try{await API.req("PUT","/api/progress",{data:syPick()});SY.err=null}catch(e){SY.err=e.message}
  SY.busy=false;if(SY.again){SY.again=false;syQueue()}
}
/* يرجع true إذا تغيّر شيء محليًا بعد الدمج */
async function syPull(){
  SY.ready=false;
  if(!syOn())return false;
  let r;try{r=await API.req("GET","/api/progress")}catch(e){SY.err=e.message;return false}
  const before=JSON.stringify(syPick())+P.plan+JSON.stringify((P.lms||{}).quiz||{});
  const srvQuiz=(r.data.lms||{}).quiz||{};
  if(r.exists)SYNC_KEYS.forEach(k=>{if(r.data[k]!==undefined)P[k]=syMerge(P[k],r.data[k])});
  P.lms=P.lms||{watch:{},quiz:{},skip:{}};P.lms.quiz=srvQuiz;       /* نتائج الاختبارات يملكها الخادم: تُستبدل ولا تُدمج */
  if(r.plan)P.plan=r.plan;
  P.ov=P.ov||{brand:"",price:{},hide:{}};
  try{localStorage.setItem(K2,JSON.stringify(P))}catch(e){}
  SY.ready=true;SY.err=null;
  await syPush();
  return before!==JSON.stringify(syPick())+P.plan+JSON.stringify(P.lms.quiz);
}
/* عند الخروج: يُرفع آخر ما فُعل ثم يُمسح التقدّم من هذا الجهاز كي لا يختلط بحساب آخر */
async function syLogout(){
  if(syOn()){clearTimeout(SY.t);try{if(SY.ready)await API.req("PUT","/api/progress",{data:syPick()})}catch(e){}try{await API.req("POST","/api/logout",{})}catch(e){}
    P.prog={};P.lessons={};P.tests={};P.nfq={};delete P.lms;delete P.erp;delete P.start}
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
