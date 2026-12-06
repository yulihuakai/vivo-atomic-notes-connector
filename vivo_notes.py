#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
vivo 原子笔记 · 云端直连写入器（不需要在手机上装任何东西）

原理：vivo 办公套件网页版（pc.vivo.com）里的“笔记”就是原子笔记的云端，
      在网页里新建的笔记会同步到手机。这里用无头浏览器登录一次，
      之后就能直接建笔记，手机上自动出现。

用法：
  python3 vivo_notes.py qr       # 生成扫码登录二维码（手机 设置 > vivo账号 扫码）
  python3 vivo_notes.py check    # 看登录状态
  python3 vivo_notes.py dump     # 登录后导出笔记页结构（调试用）
  python3 vivo_notes.py write --title 标题 --text 正文
"""
import argparse, base64, json, os, subprocess, sys, time, urllib.request
import websocket

CHROME = os.environ.get("AW_CHROME", "/usr/bin/chromium")
PORT = int(os.environ.get("AW_PORT", "9377"))
HERE = os.path.dirname(os.path.abspath(__file__))
PROFILE = os.environ.get("AW_PROFILE", os.path.join(HERE, "profile"))
STATE = os.path.join(HERE, "state.json")
LOGIN_URL = ("https://passport.vivo.com/#/login?client_id=131"
             "&redirect_uri=https%3A%2F%2Fpc.vivo.com%2Fsuite")
SUITE_URL = "https://pc.vivo.com/suite"


def chrome_running():
    try:
        tabs = json.load(urllib.request.urlopen("http://127.0.0.1:%d/json" % PORT, timeout=2))
        return [t for t in tabs if t.get("type") == "page"]
    except Exception:
        return []


def launch():
    pages = chrome_running()
    if pages:
        return
    os.makedirs(PROFILE, exist_ok=True)
    args = [CHROME, "--headless=new", "--no-sandbox", "--disable-gpu",
            "--disable-dev-shm-usage", "--no-proxy-server",
            "--remote-debugging-port=%d" % PORT,
            "--user-data-dir=%s" % PROFILE,
            "--window-size=1400,1000", "--lang=zh-CN", "--no-first-run",
            "--disable-blink-features=AutomationControlled", "about:blank"]
    subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     start_new_session=True)
    for _ in range(60):
        if chrome_running():
            return
        time.sleep(0.3)
    raise RuntimeError("chromium 启动失败")


class Tab:
    def __init__(self):
        pages = chrome_running()
        if not pages:
            launch()
            pages = chrome_running()
        self.ws = websocket.create_connection(pages[0]["webSocketDebuggerUrl"], timeout=40)
        self.mid = 0

    def send(self, method, **params):
        self.mid += 1
        mid = self.mid
        self.ws.send(json.dumps({"id": mid, "method": method, "params": params}))
        while True:
            msg = json.loads(self.ws.recv())
            if msg.get("id") == mid:
                if "error" in msg:
                    raise RuntimeError("%s: %s" % (method, msg["error"]))
                return msg.get("result", {})

    def goto(self, url, wait=4.0):
        self.send("Page.enable")
        self.send("Page.navigate", url=url)
        time.sleep(wait)

    def js(self, expr):
        r = self.send("Runtime.evaluate", expression=expr, returnByValue=True)
        return r.get("result", {}).get("value")

    def text(self):
        return self.js("document.body ? document.body.innerText : ''") or ""

    def url(self):
        return self.js("location.href") or ""

    def click_text(self, txt, wait=2.0):
        r = self.js("""(() => {
          const el = Array.from(document.querySelectorAll('*')).find(
            e => e.children.length === 0 && (e.innerText||'').trim() === %s);
          if (!el) return null;
          const r = el.getBoundingClientRect();
          el.click();
          return [Math.round(r.x + r.width/2), Math.round(r.y + r.height/2)];
        })()""" % json.dumps(txt))
        time.sleep(wait)
        return r

    def type_text(self, txt):
        self.send("Input.insertText", text=txt)

    def key(self, key, code=None, vk=None):
        for t in ("keyDown", "keyUp"):
            self.send("Input.dispatchKeyEvent", type=t, key=key,
                      code=code or key, windowsVirtualKeyCode=vk or 0)

    def shot(self, path):
        data = self.send("Page.captureScreenshot", format="png")["data"]
        open(path, "wb").write(base64.b64decode(data))
        return path


def save_state(**kw):
    try:
        old = json.load(open(STATE))
    except Exception:
        old = {}
    old.update(kw)
    json.dump(old, open(STATE, "w"), ensure_ascii=False, indent=2)


def cmd_qr(args):
    launch()
    t = Tab()
    t.goto(LOGIN_URL, wait=8)
    data = None
    for _ in range(12):  # 最多等约 36 秒：反复点“扫码登录”开关并找二维码画布
        t.js("(() => { const e = document.querySelector('.login-switch img.default'); if (e) e.click(); })()")
        time.sleep(3)
        data = t.js("""(() => {
          const c = Array.from(document.querySelectorAll('canvas')).find(
            e => e.getBoundingClientRect().width > 100);
          return c ? c.toDataURL('image/png') : null;
        })()""")
        if data:
            break
    if not data:
        print("没找到二维码（可能已经登录了，先跑 check）")
        return 2
    out = args.out or os.path.join(HERE, "login_qr.png")
    open(out, "wb").write(base64.b64decode(data.split(",", 1)[1]))
    save_state(port=PORT, profile=PROFILE, qr=out, qr_time=time.time())
    print("二维码已保存：", out)
    print("请用手机：设置 > vivo账号 > 扫一扫，扫描这张图。")
    return 0


def cmd_check(args):
    t = Tab()
    t.goto(SUITE_URL, wait=6)
    url = t.url()
    body = t.text()
    logged = ("passport.vivo.com" not in url) and ("登录/注册" not in body)
    save_state(logged_in=logged, last_check=time.time())
    print("URL:", url)
    print("登录状态：", "已登录" if logged else "未登录（需要扫码）")
    if logged:
        print("页面文字：", t.text()[:400].replace("\n", " / "))
    return 0 if logged else 1


def cmd_dump(args):
    t = Tab()
    t.goto(args.url or SUITE_URL, wait=6)
    print("URL:", t.url())
    print("---- 文字 ----")
    print(t.text()[:2000])
    print("---- 可点元素 ----")
    print(t.js("""(() => Array.from(document.querySelectorAll('button,[class*=btn],[class*=add],[class*=new],input,textarea,[contenteditable=true]'))
      .map(e => (e.tagName+'|'+(e.className||'').toString().slice(0,40)+'|'+((e.innerText||'').trim().slice(0,24))+'|'+(e.getAttribute('placeholder')||'')).slice(0,150))
      .slice(0,60).join('\\n'))()"""))
    if args.shot:
        t.shot(args.shot)
    return 0


def editor_state(t):
    """读编辑器状态：标题、正文、字数。"""
    return t.js("""(() => {
      const f = document.querySelector('iframe.tox-edit-area__iframe');
      if (!f || !f.contentDocument) return null;
      const d = f.contentDocument;
      const h1 = d.querySelector('h1');
      const body = d.body;
      const cnt = Array.from(document.querySelectorAll('*'))
        .filter(e => e.children.length === 0 && /^字数[:：]/.test((e.innerText||'').trim()))
        .map(e => (e.innerText||'').trim())[0] || '';
      return {title: h1 ? (h1.innerText||'').trim() : '', body: (body.innerText||'').trim(),
              h1: !!h1, count: cnt};
    })()""")


def focus_in_editor(t, which):
    """把光标放进编辑器里的标题(h1)或正文(body)。"""
    return t.js("""(() => {
      const f = document.querySelector('iframe.tox-edit-area__iframe');
      if (!f || !f.contentDocument) return false;
      const d = f.contentDocument;
      const el = %s;
      if (!el) return false;
      el.focus();
      const sel = d.getSelection();
      const range = d.createRange();
      range.selectNodeContents(el);
      range.collapse(false);
      sel.removeAllRanges();
      sel.addRange(range);
      return true;
    })()""" % ("d.querySelector('h1')" if which == "title" else "d.body"))


def press_enter(t):
    for typ in ("keyDown", "keyUp"):
        t.send("Input.dispatchKeyEvent", type=typ, key="Enter", code="Enter",
               windowsVirtualKeyCode=13, nativeVirtualKeyCode=13,
               text=("\r" if typ == "keyDown" else ""))


def type_lines(t, text):
    lines = text.split("\n")
    for i, line in enumerate(lines):
        if line:
            t.send("Input.insertText", text=line)
            time.sleep(0.15)
        if i < len(lines) - 1:
            press_enter(t)
            time.sleep(0.15)


def cmd_write(args):
    t = Tab()
    t.goto(SUITE_URL, wait=7)
    if "passport.vivo.com" in t.url() or "登录/注册" in t.text():
        print("未登录，请先运行：python3 vivo_notes.py qr")
        return 1
    t.js("""(() => {const el=Array.from(document.querySelectorAll('*')).find(e=>e.children.length===0&&(e.innerText||'').trim()==='原子笔记'); if(el) el.click();})()""")
    time.sleep(6)

    # 点“+”新建笔记（右上角第二个 op-right__item）
    clicked = t.js("""(() => {
      const items = Array.from(document.querySelectorAll('.op-right__item'))
        .filter(e => e.offsetParent !== null);
      if (items.length < 2) return 'no-plus';
      items[items.length-1].click();
      return 'clicked';
    })()""")
    if clicked != "clicked":
        print("失败：没找到“新建笔记”按钮（%s）" % clicked)
        return 2
    time.sleep(4)

    st = editor_state(t)
    if st is None:
        print("失败：编辑器没打开。")
        return 3
    if st["body"] or st["title"]:
        print("已停止：新建后编辑器里不是空的（可能是打开了一条已有笔记），为避免改动它，什么都没写。")
        return 4

    if args.title:
        if not focus_in_editor(t, "title"):
            print("失败：找不到标题栏。")
            return 5
        type_lines(t, args.title)
        time.sleep(0.5)
    if args.text:
        if not focus_in_editor(t, "body"):
            print("失败：找不到正文区。")
            return 5
        type_lines(t, args.text)
        time.sleep(1.0)

    # 等自动保存 / 同步
    saved = False
    for _ in range(20):
        time.sleep(1.5)
        txt = t.text()
        if "已完成数据同步" in txt and "正在保存" not in txt:
            saved = True
            break
    st2 = editor_state(t) or {}
    ok_title = (not args.title) or (args.title.split("\n")[0] in (st2.get("title") or ""))
    ok_body = (not args.text) or (args.text.split("\n")[0] in (st2.get("body") or ""))
    print("编辑器标题：", (st2.get("title") or "")[:40])
    print("字数：", st2.get("count"))
    print("同步：", "已完成" if saved else "未确认")
    if ok_title and ok_body:
        print("成功：已新建笔记并写入，内容已在云端保存。")
        return 0
    print("警告：写入后回读的内容和预期不完全一致，请到原子笔记里确认。")
    return 6




SESSION = os.path.join(HERE, "session.json")


def cmd_save_session(args):
    t = Tab()
    t.goto(SUITE_URL, wait=5)
    cookies = t.send("Network.getAllCookies").get("cookies", [])
    ls = {}
    for origin in ("https://pc.vivo.com", "https://passport.vivo.com"):
        t.goto(origin + "/#/", wait=3)
        ls[origin] = t.js("""(() => {const o={}; for (let i=0;i<localStorage.length;i++){const k=localStorage.key(i); o[k]=localStorage.getItem(k);} return o;})()""") or {}
    data = {"cookies": cookies, "localStorage": ls, "saved_at": time.time()}
    json.dump(data, open(SESSION, "w"), ensure_ascii=False)
    print("已保存登录会话：%d 个 cookie，%d 个域的 localStorage" % (len(cookies), len(ls)))
    return 0


def cmd_restore(args):
    if not os.path.exists(SESSION):
        print("没有保存过会话，请先扫码登录。")
        return 1
    data = json.load(open(SESSION))
    t = Tab()
    t.send("Network.enable")
    try:
        t.send("Network.setCookies", cookies=data.get("cookies", []))
    except Exception as e:
        print("写 cookie 失败：", e)
    for origin, items in (data.get("localStorage") or {}).items():
        if not items:
            continue
        t.goto(origin + "/#/", wait=3)
        t.js("""(() => {const o=%s; for (const k in o) { try { localStorage.setItem(k, o[k]); } catch(e){} } return true;})()""" % json.dumps(items))
    t.goto(SUITE_URL, wait=6)
    body = t.text()
    logged = ("passport.vivo.com" not in t.url()) and ("登录/注册" not in body)
    print("恢复后登录状态：", "已登录" if logged else "未登录（需要重新扫码）")
    return 0 if logged else 1


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("qr"); p.add_argument("--out")
    sub.add_parser("check")
    p = sub.add_parser("dump"); p.add_argument("--url"); p.add_argument("--shot")
    p = sub.add_parser("write"); p.add_argument("--title", default=""); p.add_argument("--text", required=True)
    sub.add_parser("save-session")
    sub.add_parser("restore")
    a = ap.parse_args()
    sys.exit({"qr": cmd_qr, "check": cmd_check, "dump": cmd_dump, "write": cmd_write,
     "save-session": cmd_save_session, "restore": cmd_restore}[a.cmd](a))


if __name__ == "__main__":
    main()
