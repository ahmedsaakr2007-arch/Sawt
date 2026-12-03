"""Browser tests: run the real page in Chrome with a recording speech engine."""
import os, sys, tempfile, base64, io, time
import pytest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import app as sawt
pw = pytest.importorskip("playwright.sync_api")

CHROME = next((p for p in ("/usr/bin/google-chrome", "/usr/bin/chromium", "/usr/bin/chromium-browser") if os.path.exists(p)), None)
STUB = """
window.__said = [];
Object.defineProperty(window,'speechSynthesis',{configurable:true,value:{ speaking:false, pending:false, onvoiceschanged:null, getVoices(){return []}, cancel(){}, speak(u){window.__said.push({text:u.text, rate:u.rate, lang:u.lang})} }});
window.SpeechSynthesisUtterance = function(t){this.text=t};
"""


@pytest.fixture(scope="module")
def server():
    a = sawt.create_app(tempfile.mktemp(), seed=True)
    srv = sawt.serve(a, 5097)
    yield "http://127.0.0.1:5097", a
    srv.shutdown()


@pytest.fixture()
def browser():
    if not CHROME:
        pytest.skip("no chrome")
    with pw.sync_playwright() as p:
        b = p.chromium.launch(executable_path=CHROME, args=["--no-sandbox"])
        yield b
        b.close()


def open_as(browser, base, user, lang="en", scheme="light"):
    ctx = browser.new_context(bypass_csp=True, viewport={"width": 390, "height": 900}, color_scheme=scheme)
    ctx.add_init_script(STUB)
    pg = ctx.new_page()
    pg.goto(base)
    pg.evaluate("l=>localStorage.setItem('sawt_lang',l)", lang)
    pg.reload()
    pg.fill("#u", user); pg.fill("#p", "demo1234"); pg.press("#p", "Enter")
    pg.wait_for_selector("#list .contact")
    pg.evaluate("l=>fetch('/api/settings',{method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify({lang:l})})", lang)
    pg.reload(); pg.wait_for_selector("#list .contact"); pg.evaluate("window.__said.length=0")
    pg.evaluate("document.querySelector('#btnRead').click()")
    return pg


def said(pg):
    return [x["text"] for x in pg.evaluate("window.__said")]


def api_send(base, a, sender, to_username, body=None, image=None):
    c = a.test_client()
    c.post("/api/login", json={"username": sender, "password": "demo1234"})
    uid = [x for x in c.get("/api/contacts").get_json() if x["username"] == to_username][0]["id"]
    payload = {"body": body or ""}
    if image:
        payload["image_b64"] = image
    assert c.post("/api/messages/%d" % uid, json=payload).status_code == 201


def red_png():
    from PIL import Image
    b = io.BytesIO(); Image.new("RGB", (200, 100), (210, 20, 20)).save(b, "PNG")
    return base64.b64encode(b.getvalue()).decode()


def test_screen_is_read_aloud_on_login(server, browser):
    pg = open_as(browser, server[0], "omar", "en")
    pg.wait_for_timeout(500)
    assert any("Chats screen" in s for s in said(pg))


def test_incoming_text_is_read_automatically(server, browser):
    base, a = server
    pg = open_as(browser, base, "omar", "en")
    api_send(base, a, "mona", "omar", body="see you at the library")
    pg.wait_for_function("window.__said.some(x=>x.text.includes('see you at the library'))", timeout=8000)
    assert any("Mona" in s and "library" in s for s in said(pg))


def test_incoming_image_is_described_in_words(server, browser):
    base, a = server
    pg = open_as(browser, base, "omar", "en")
    api_send(base, a, "mona", "omar", body="my red wall", image=red_png())
    pg.wait_for_function("window.__said.some(x=>x.text.includes('picture'))", timeout=8000)
    t = [s for s in said(pg) if "sent a picture" in s][-1]
    assert "my red wall" in t and "red" in t and "wide" in t


def test_arabic_is_rtl_and_reads_arabic(server, browser):
    pg = open_as(browser, server[0], "layla", "ar")
    assert pg.evaluate("document.documentElement.dir") == "rtl"
    pg.wait_for_timeout(400)
    assert any("شاشة المحادثات" in s for s in said(pg))


def test_auto_read_can_be_turned_off(server, browser):
    base, a = server
    pg = open_as(browser, base, "omar", "en")
    pg.evaluate("fetch('/api/settings',{method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify({auto_read:false})})")
    pg.reload(); pg.wait_for_selector("#list .contact")
    before = len(said(pg))
    api_send(base, a, "mona", "omar", body="silent one")
    pg.wait_for_timeout(4500)
    assert not any("silent one" in s for s in said(pg)[before:])
    pg.evaluate("fetch('/api/settings',{method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify({auto_read:true})})")


def test_speaking_rate_setting_is_applied(server, browser):
    pg = open_as(browser, server[0], "omar", "en")
    pg.evaluate("fetch('/api/settings',{method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify({rate:1.8})})")
    pg.reload(); pg.wait_for_selector("#list .contact")
    pg.wait_for_timeout(400)
    assert any(abs(x["rate"] - 1.8) < 0.01 for x in pg.evaluate("window.__said"))
    pg.evaluate("fetch('/api/settings',{method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify({rate:1.0})})")


def test_dark_button_toggles_and_follows_system(server, browser):
    pg = open_as(browser, server[0], "omar", "en", scheme="dark")
    assert pg.evaluate("document.documentElement.dataset.theme") == "dark"
    box = pg.evaluate("(()=>{const r=document.querySelector('#btnTheme').getBoundingClientRect();return [r.width,r.height,r.top,r.left]})()")
    assert box[0] >= 72 and box[1] >= 72 and box[2] < 40
    pg.evaluate("document.querySelector('#btnTheme').click()")
    assert pg.evaluate("document.documentElement.dataset.theme") == "light"


def test_send_message_by_typing(server, browser):
    base, a = server
    pg = open_as(browser, base, "omar", "en")
    pg.evaluate("[...document.querySelectorAll('.contact')].find(b=>b.textContent.includes('Layla')).click()")
    pg.wait_for_selector("#draft")
    pg.fill("#draft", "typed hello")
    pg.evaluate("document.querySelector('#sendBtn').click()")
    pg.wait_for_selector("text=typed hello")
    c = a.test_client(); c.post("/api/login", json={"username": "layla", "password": "demo1234"})
    omar = [x for x in c.get("/api/contacts").get_json() if x["username"] == "omar"][0]["id"]
    assert any(m["body"] == "typed hello" for m in c.get("/api/messages/%d" % omar).get_json())


def test_all_buttons_are_large(server, browser):
    pg = open_as(browser, server[0], "omar", "en")
    small = pg.evaluate("[...document.querySelectorAll('button')].filter(b=>b.offsetParent&&b.getBoundingClientRect().height<56).map(b=>b.textContent)")
    assert small == []
