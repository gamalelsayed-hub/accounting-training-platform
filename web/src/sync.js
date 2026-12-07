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
  const c=API.cfg();c.token=null;c.admin=false;c.org_admin=[];c.on=false;SY.ready=false;
}
addEventListener("visibilitychange",()=>{if(document.visibilityState==="hidden"&&SY.ready&&syOn()){clearTimeout(SY.t);syPush()}});
