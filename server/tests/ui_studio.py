"""ربط استوديو المحاضرات من لوحة الدورات: إنشاء مفتاح يظهر مرة واحدة، استخدامه لإضافة درس مسودة، ظهور الدرس في الشجرة، ثم إلغاء المفتاح."""
import json, os, subprocess, sys, time, urllib.request
from playwright.sync_api import sync_playwright
from server.tests import dbh
from server.tests.parity_t01_t07 import free_port, ROOT
R = {}
# بديل محلي لواجهة يوتيوب: نفس الدوال التي يستدعيها المشغّل، ويسجّل ما يُطلب منه
FAKE_YT = """window.__yt={calls:[],ready:false};window.YT={Player:function(id,cfg){window.__yt.cfg=cfg;var el=document.getElementById(id),f=document.createElement('iframe');f.id=id;el.replaceWith(f);
var st=-1,t=0,d=300,m=false,c=window.__yt.calls,me=this;
this.getDuration=function(){return d};this.getCurrentTime=function(){return t};this.getPlayerState=function(){return st};
this.playVideo=function(){c.push('play');st=1;cfg.events.onStateChange({data:1})};this.pauseVideo=function(){c.push('pause');st=2;cfg.events.onStateChange({data:2})};
this.seekTo=function(x){c.push('seek:'+Math.round(x));t=x};this.mute=function(){c.push('mute');m=true};this.unMute=function(){c.push('unmute');m=false};this.isMuted=function(){return m};
this.setVolume=function(v){c.push('vol:'+v)};this.setPlaybackRate=function(r){c.push('rate:'+r)};
setTimeout(function(){window.__yt.ready=true;cfg.events.onReady({target:me})},50)}};setTimeout(function(){window.onYouTubeIframeAPIReady()},10);"""
def ok(n, c): R[n] = bool(c)


def api(base, m, path, tok, body=None):
    rq = urllib.request.Request(base + path, method=m, data=json.dumps(body).encode() if body is not None else None,
                                headers={"content-type": "application/json", "authorization": "Bearer " + tok})
    try:
        with urllib.request.urlopen(rq) as r:
            return r.status, json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b"{}")


def main():
    port = free_port(); db = dbh.new_target(); base = f"http://127.0.0.1:{port}"
    subprocess.run([sys.executable, "web/src/build.py"], cwd=ROOT, check=True, capture_output=True)
    srv = subprocess.Popen([sys.executable, "-m", "uvicorn", "server.app:app", "--port", str(port), "--log-level", "warning"], cwd=ROOT, env={**os.environ, "ATP_SERVE": "1", "ATP_DB": db, "ATP_OWNER_EMAIL": "owner@x.com"})
    try:
        for _ in range(50):
            try: urllib.request.urlopen(base + "/"); break
            except Exception: time.sleep(0.2)
        with sync_playwright() as pw:
            br = pw.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
            errs = []
            own = br.new_page(viewport={"width": 1366, "height": 1000}); own.on("pageerror", lambda e: errs.append(str(e)))
            own.goto(base + "/"); own.evaluate("localStorage.clear();sessionStorage.clear()")
            own.goto(base + "/#/erp/backend"); own.wait_for_selector("#b-login")
            own.fill("#b-email", "owner@x.com"); own.fill("#b-name", "م"); own.fill("#b-pw", "password123")
            own.click("#b-reg"); own.wait_for_selector("#b-msg .msg"); own.click("#b-login"); own.wait_for_selector("#b-new")
            own.goto(base + "/#/courses-admin"); own.wait_for_selector("#st-new")
            ok("studio_card_shown", "ربط استوديو المحاضرات" in own.inner_text("#la-studio"))
            own.click('[data-la="new"][data-k="course"]'); own.wait_for_selector('[data-p="title"]')
            own.fill('[data-p="title"]', "دورة الاستوديو"); own.click("#la-pub"); own.wait_for_selector("text=دورة الاستوديو"); own.wait_for_selector("#st-new")
            own.fill("#st-name", "لابتوب البيت"); own.click("#st-new"); own.wait_for_selector("#st-tok")
            tok = own.input_value("#st-tok")
            ok("token_shown_once", tok.startswith("atps_"))
            s, cs = api(base, "GET", "/api/studio/v1/courses", tok)
            cid = [c["id"] for c in cs["items"] if c["title"] == "دورة الاستوديو"][0]
            s, r = api(base, "POST", f"/api/studio/v1/courses/{cid}/lessons", tok, {"title": "درس من البرنامج", "youtubeUrl": "https://youtu.be/dQw4w9WgXcQ", "durationSec": 300, "status": "draft"})
            ok("lesson_created", s == 200 and r.get("status") == "draft")
            own.reload(); own.wait_for_selector("text=درس من البرنامج")
            row = own.locator(".la-row", has_text="درس من البرنامج")
            ok("lesson_is_draft_with_video", "مسودة" in row.inner_text() and "فيديو" in row.inner_text())
            ok("token_not_shown_again", own.locator("#st-tok").count() == 0 and "لابتوب البيت" in own.inner_text("#la-studio"))
            own.screenshot(path="/tmp/ui_studio.png", full_page=True)
            # المشغّل: درس منشور يشاهده متدرب مسجّل. واجهة يوتيوب بديلة محلية (لا إنترنت في الاختبار) تسجّل المعاملات والأوامر
            lid = r["id"]
            own.locator(".la-row", has_text="درس من البرنامج").locator('[data-la="tg"]').click(); own.wait_for_selector(".la-row:has-text('درس من البرنامج') .chip.ok")
            tr = br.new_page(viewport={"width": 1280, "height": 900}); tr.on("pageerror", lambda e: errs.append("t:" + str(e)))
            tr.route("https://www.youtube.com/iframe_api", lambda rt: rt.fulfill(content_type="text/javascript", body=FAKE_YT))
            tr.goto(base + "/"); tr.evaluate("localStorage.clear();sessionStorage.clear()")
            tr.goto(base + "/#/courses"); tr.click("text=دورة الاستوديو"); tr.click("text=درس من البرنامج"); tr.wait_for_selector(".vid-login")
            ok("visitor_asked_to_sign_in", "youtu" not in tr.content())
            tr.click(".vid-login a"); tr.wait_for_selector("#sw"); tr.click("#sw"); tr.wait_for_selector("#un")
            tr.fill("#un", "متدرب"); tr.fill("#ue", "t@x.com"); tr.fill("#up", "password123"); tr.click("#go"); tr.wait_for_url("**/#/dash")
            tr.goto(base + "/#/courses"); tr.click("text=دورة الاستوديو"); tr.click("text=درس من البرنامج")
            try: tr.wait_for_selector("#pv-play", timeout=8000)
            except Exception: tr.screenshot(path="/tmp/ui_fail.png"); print(tr.url, tr.inner_text("#app")[:600]); raise
            tr.wait_for_function("window.__yt && window.__yt.ready")
            cfg = tr.evaluate("window.__yt.cfg")
            ok("player_hides_youtube_controls", cfg["host"] == "https://www.youtube-nocookie.com" and cfg["playerVars"]["controls"] == 0 and cfg["playerVars"]["fs"] == 0 and cfg["playerVars"]["rel"] == 0 and cfg["playerVars"]["disablekb"] == 1)
            tr.click("#pv-play"); tr.wait_for_function("document.querySelector('#pv-play').textContent.includes('❚')")
            tr.select_option("#pv-rate", "1.5"); tr.click("#pv-mute")
            tr.eval_on_selector("#pv-seek", "e=>{e.value=500;e.dispatchEvent(new Event('input'));e.dispatchEvent(new Event('change'))}")
            calls = tr.evaluate("window.__yt.calls")
            ok("our_controls_drive_player", "play" in calls and "rate:1.5" in calls and "mute" in calls and "seek:150" in calls)
            ok("nothing_over_the_player", tr.evaluate("(()=>{const f=document.querySelector('#pv .vid.yt').getBoundingClientRect(),b=document.querySelector('.pv-bar').getBoundingClientRect();return b.top>=f.bottom-1})()"))
            tr.screenshot(path="/tmp/ui_player.png")
            own.on("dialog", lambda d: d.accept())
            own.click("[data-stk]"); own.wait_for_selector("text=لا مفاتيح بعد")
            ok("revoked_key_refused", api(base, "GET", "/api/studio/v1/me", tok)[0] == 401)
            ok("no_page_errors", not errs); print(errs)
            br.close()
    finally:
        srv.terminate(); dbh.drop_target(db)
    print(json.dumps(R, ensure_ascii=False, indent=1))
    sys.exit(0 if all(R.values()) else 1)


if __name__ == "__main__":
    main()
