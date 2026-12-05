# -*- coding: utf-8 -*-
"""大肥鱼「动效版」：把 Coopanion（Pal-AI-Lab/Coopanion）那套分层骨骼形象放进 Qt。

Coopanion 的桌宠本体是 WebGL2 画的分层 PNG（`web/kit/rig.js` 是渲染器，`web/kit/body.js`
是行为，`web/whale/figure.js` 是这只鱼的骨骼与表情），原本跑在 Electron 里。这里给它一个
最小宿主：本地静态服务器把形象包喂给 QtWebEngine，页面里直接 `createWhaleBody(...)` 并逐帧
`step()`，不需要 Electron、不需要 Cortico 后端。

对外接口：
    WhalePetWidget.do("happy")     # 播一个动作/表情（happy/jump/wave/sit/sleep…）
    WhalePetWidget.say("……")      # 在头顶气泡里说话
    WhalePetWidget.set_paused(True)
    WhalePetWidget.start()         # 懒启动：第一次显示时才拉服务器和页面

形象包目录（assets/whale_pack）：
    kit/body.js, kit/rig.js          渲染器与行为，原样来自 Coopanion
    whale/figure.js, model.json      这只鱼的骨骼、拆件、表情
    whale/tex/*.png (31)             本体拆件
    whale/feat/*.png (27)            五官与表情件

许可：分包（packages/cortico-world-desktop-pet）声明 AGPL-3.0-or-later；
角色原设「澜月（上善无影）」，DeepSeek 女仆二创 ZipZipPipe。自用可以，公开分发前先看清条款。
"""
from __future__ import annotations

import functools
import http.server
import os
import socketserver
import sys
import threading
import time
from pathlib import Path

from PyQt6.QtCore import QEvent, Qt, QUrl, QTimer, pyqtSignal
from PyQt6.QtGui import QColor
from PyQt6.QtWidgets import QLabel, QVBoxLayout, QWidget

_DEBUG_LOG = os.environ.get("DSH_WHALE_DEBUG")

# 平台字体：Windows 雅黑 / macOS 苹方 / Linux 思源黑体
UI_FONT = ("Microsoft YaHei UI" if sys.platform == "win32"
           else "PingFang SC" if sys.platform == "darwin"
           else "Noto Sans CJK SC")

# 打包成 exe 后，Chromium 的沙箱在部分环境里起不来（表现是页面白屏、QtWebEngineProcess 不启动）。
# 这里只加载本机 127.0.0.1 上我们自己生成的形象包页面，不开沙箱的风险可控。
# 必须在第一次 import QtWebEngine 之前设置。
os.environ.setdefault("QTWEBENGINE_DISABLE_SANDBOX", "1")


def _dbg(msg: str) -> None:
    """打包装起来以后看不到 stdout，用环境变量 DSH_WHALE_DEBUG=<文件路径> 落盘。"""
    if not _DEBUG_LOG:
        return
    try:
        with open(_DEBUG_LOG, "a", encoding="utf-8") as fh:
            fh.write(f"{time.strftime('%H:%M:%S')} {msg}\n")
    except OSError:
        pass

try:  # 缺 QtWebEngine 时降级成一句提示，工作台其余部分照常
    from PyQt6.QtWebEngineCore import QWebEnginePage, QWebEngineSettings
    from PyQt6.QtWebEngineWidgets import QWebEngineView

    WEBENGINE = True
    _dbg("QtWebEngine 导入成功")
except Exception as exc:  # pragma: no cover - 环境缺件
    _dbg(f"QtWebEngine 导入失败: {exc!r}")
    WEBENGINE = False

PAGE_HTML = """<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8">
<title>大肥鱼 动效版</title>
<style>
  html, body { margin: 0; height: 100%; overflow: hidden; background: transparent; }
  #root { position: fixed; inset: 0; cursor: pointer; visibility: hidden; }
  #bubble {
    position: fixed; z-index: 9; opacity: 0; pointer-events: none;
    max-width: 74%; padding: 7px 11px; border-radius: 12px;
    background: #fdfeff; border: 2px solid #9FD9F2; color: #2E5470;
    font: 14px/1.45 "Microsoft YaHei UI"; white-space: pre-wrap;
    box-shadow: 0 4px 14px rgba(46, 84, 112, .18);
    transition: opacity .16s ease; transform: translate(-50%, -100%);
  }
  #bubble.on { opacity: 1; }
</style></head>
<body>
<div id="root"></div>
<div id="bubble"></div>
<script type="module" src="/host.js"></script>
</body></html>
"""

# 气泡字体按平台替换
PAGE_HTML = PAGE_HTML.replace("Microsoft YaHei UI", UI_FONT)

HOST_JS = r"""
import * as kit from '/kit/body.js';
import { createWhaleBody } from '/whale/figure.js';

const root = document.getElementById('root');
const bubble = document.getElementById('bubble');
const base = new URL('/whale/', location.href);
const loadImage = (u) => new Promise((ok, bad) => {
  const im = new Image();
  im.onload = () => ok(im);
  im.onerror = () => bad(new Error('image failed: ' + u));
  im.src = String(u);
});

const scale = () => (Math.min(innerWidth, innerHeight) / 256) * 1.45 * zoom;
// 垂直居中靠给舞台一个 CSS 位移：位置是绝对的，不会像改 floorY 那样反复修正跑偏
let lift = 0;
const host = {
  root,
  bounds: () => ({ W: innerWidth, H: innerHeight, floorY: innerHeight, S: scale() }),
  emit: (kind, detail) => {
    // 戳一下就笑，并记一个计数给宿主轮询（Qt 那侧收不到真实鼠标事件）。
    // 一次按下只算一次戳：kit 会在按下和松开各报一次 poke。
    if (kind === 'touch' && detail && detail.kind === 'poke' && !gesturePoked) {
      gesturePoked = true;
      pokes += 1;
      window.__pokes = pokes;
      body?.do?.('happy');
    }
    window.__events = (window.__events || 0) + 1;
  },
  sound: () => {},
  start: { x: innerWidth / 2, facing: 1 },
};

let body = null, paused = false, bubbleTimer = 0, zoom = 1, pokes = 0, gesturePoked = false;

function placeBubble(text) {
  bubble.textContent = text;
  let p = { x: innerWidth / 2, y: innerHeight * 0.35 };
  try {
    const l = body?.layout?.();
    if (l?.bubble) p = l.bubble;
  } catch { /* 骨骼还没就绪就用默认位置 */ }
  // layout() 给的坐标已经含了舞台位移，这里不能再减 lift
  bubble.style.left = Math.round(p.x) + 'px';
  bubble.style.top = Math.round(p.y - 6) + 'px';
  bubble.classList.add('on');
  clearTimeout(bubbleTimer);
  bubbleTimer = setTimeout(() => bubble.classList.remove('on'), 2600);
}

try {
  const model = await (await fetch('/whale/model.json')).json();
  body = await createWhaleBody(base, {
    kit, host, model, scheme: 'deepseek-maid', loadImage, asset: (p) => new URL(p, base),
  });

  // 垂直居中：先清零位移再量盒子（layout() 会算进 CSS transform，带着量会自激跑飞）
  const center = () => {
    root.style.transform = 'none';
    requestAnimationFrame(() => {
      try {
        const b = body.layout?.()?.box;
        if (!b || !(b.h > 0.5) || b.h > innerHeight * 3) return;
        lift = Math.round(b.y + b.h / 2 - innerHeight / 2);
        root.style.transform = `translateY(${-lift}px)`;
      } catch { /* 量不到就保持原位 */ }
    });
  };
  // 先藏起来：骨骼建好、位置算准了再显示，避免"先掉到底再闪现到中间"
  const reveal = () => { root.style.visibility = 'visible'; };
  requestAnimationFrame(() => {
    center();
    setTimeout(reveal, 80);
  });
  setTimeout(reveal, 600);  // 兜底：怎么都得露面

  let last = performance.now();
  const tick = (now) => {
    const dt = Math.min(0.05, (now - last) / 1000);
    last = now;
    if (!paused) {
      try { body.step(dt, true); } catch (e) { window.__error = String(e); }
    }
    requestAnimationFrame(tick);
  };
  requestAnimationFrame(tick);

  // 指针：down/up 照传（她要察觉被戳），但按住期间不传 move —— 没有移动就没有拖拽。
  const at = (e) => ({ x: e.clientX, y: e.clientY });
  let pressing = false;
  root.addEventListener('pointerdown', (e) => { pressing = true; gesturePoked = false; body.pointer('down', at(e)); });
  root.addEventListener('pointerup', (e) => {
    pressing = false;
    body.pointer('up', at(e));
    // 兜底：这一下没落在她的命中圆上，也当成一次戳 —— 点这块地方就该有反应
    if (!gesturePoked) {
      gesturePoked = true;
      pokes += 1;
      window.__pokes = pokes;
      body.do?.('happy');
    }
  });
  root.addEventListener('pointermove', (e) => { if (!pressing) body.pointer('move', at(e)); });
  root.addEventListener('pointerleave', () => { pressing = false; body.pointer('leave'); });
  addEventListener('resize', () => { body.resize?.(); setTimeout(center, 150); });

  window.__do = (w) => { try { body.do(String(w)); return true; } catch { return false; } };
  window.__say = (t) => { placeBubble(String(t)); return true; };
  window.__paused = (v) => { paused = !!v; return paused; };
  window.__zoom = (k) => {
    zoom = Number(k) > 0 ? Number(k) : 1;
    body.resize?.();
    setTimeout(center, 150);
    return zoom;
  };
  window.__body = body;  // 自测/探针用
  window.__ready = true;
} catch (e) {
  window.__error = String(e && e.stack ? e.stack : e);
  document.body.insertAdjacentHTML('beforeend',
    `<pre style="position:fixed;left:8px;top:8px;color:#b00020;font:11px monospace">${window.__error}</pre>`);
}
"""


def _close_splash() -> None:
    """关掉 PyInstaller 的启动图。非打包运行时 import 失败，直接忽略。"""
    try:
        import pyi_splash  # type: ignore[import-not-found]

        pyi_splash.close()
        _dbg("splash closed")
    except Exception:
        pass


class _PackHandler(http.server.SimpleHTTPRequestHandler):
    """形象包目录的静态服务，外加两个内存里生成的入口文件。"""

    def __init__(self, *args, directory: str, **kwargs):
        super().__init__(*args, directory=directory, **kwargs)

    def _inline(self, body: str, ctype: str) -> None:
        data = body.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self) -> None:  # noqa: N802 - 基类命名
        if self.path in ("/", "/index.html"):
            return self._inline(PAGE_HTML, "text/html; charset=utf-8")
        if self.path == "/host.js":
            return self._inline(HOST_JS, "text/javascript; charset=utf-8")
        return super().do_GET()

    def log_message(self, *args) -> None:  # 别把每张图都刷到控制台
        pass


class _PackServer:
    def __init__(self, pack_dir: Path):
        self.pack_dir = pack_dir
        self.httpd: socketserver.TCPServer | None = None
        self.port = 0

    def start(self) -> int:
        if self.httpd is not None:
            return self.port
        handler = functools.partial(_PackHandler, directory=str(self.pack_dir))
        self.httpd = socketserver.ThreadingTCPServer(("127.0.0.1", 0), handler)
        self.httpd.daemon_threads = True
        self.port = self.httpd.server_address[1]
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        return self.port

    def stop(self) -> None:
        if self.httpd is not None:
            try:
                self.httpd.shutdown()
                self.httpd.server_close()
            finally:
                self.httpd = None


_QuietPage = None
if WEBENGINE:

    class _QuietPage(QWebEnginePage):  # type: ignore[misc]
        """把页面控制台（尤其是骨骼初始化失败）接到 stderr，别静默。"""

        def javaScriptConsoleMessage(self, level, message, line, source):  # noqa: N802
            _dbg(f"JS {source}:{line} {message}")
            print(f"[whale] {source}:{line} {message}")

    class _PetView(QWebEngineView):  # type: ignore[misc]
        """舞台本身没有事件：真实鼠标都落在内部子控件上（见 focusProxy 的过滤器）。"""


class WhalePetWidget(QWidget):
    """一块能动的「大肥鱼」。包不在或没装 QtWebEngine 时显示一行提示，不抛异常。"""

    clicked = pyqtSignal()

    def __init__(self, pack_dir: Path, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._server = _PackServer(pack_dir)
        self._started = False
        self._paused = False
        self._zoom = 1.0
        self._ready_checked = False
        self._pokes_seen = 0
        self._last_click_at = 0.0
        self._hooked = None

        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.ok = WEBENGINE and (pack_dir / "whale" / "figure.js").is_file()
        _dbg(f"pack={pack_dir} 存在={pack_dir.is_dir()} "
             f"figure.js={(pack_dir / 'whale' / 'figure.js').is_file()} ok={self.ok}")
        if not self.ok:
            why = "没装 PyQt6-WebEngine" if not WEBENGINE else f"形象包缺失：{pack_dir}"
            hint = QLabel(f"动效版不可用（{why}）", self)
            hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
            hint.setStyleSheet(f"color:#8FB2C9; font:13px '{UI_FONT}';")
            lay.addWidget(hint)
            self.view = None
            return

        self.view = _PetView(self)
        self.view.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)
        self._page = _QuietPage(self.view)
        self.view.setPage(self._page)
        self.view.setStyleSheet("background: transparent;")
        self.view.page().setBackgroundColor(QColor(0, 0, 0, 0))
        st = self.view.settings()
        st.setAttribute(QWebEngineSettings.WebAttribute.WebGLEnabled, True)
        st.setAttribute(QWebEngineSettings.WebAttribute.Accelerated2dCanvasEnabled, True)
        st.setAttribute(QWebEngineSettings.WebAttribute.ScrollAnimatorEnabled, False)
        lay.addWidget(self.view)

    # ---------------------------------------------------------------- 生命周期
    def start(self) -> None:
        if not self.ok or self._started or self.view is None:
            return
        self._started = True
        port = self._server.start()
        _dbg(f"local server on 127.0.0.1:{port}")
        # loadFinished 时模块脚本还没跑完，window.__zoom 还不存在：轮询到 ready 再上缩放
        self.view.loadFinished.connect(lambda _ok: self._wait_ready(0))
        self.view.load(QUrl(f"http://127.0.0.1:{port}/"))
        QTimer.singleShot(600, self._hook_surface)
        QTimer.singleShot(2000, self._hook_surface)

    def _hook_surface(self) -> None:
        """真实鼠标事件落在 QWebEngineView 的内部子控件上，得在它身上装过滤器。"""
        if self.view is None:
            return
        surface = self.view.focusProxy()
        if surface is not None and surface is not self._hooked:
            surface.installEventFilter(self)
            self._hooked = surface

    def eventFilter(self, obj, event):  # noqa: N802
        kind = event.type()
        if kind == QEvent.Type.ContextMenu:
            return True  # 吞掉 Chromium 的 Back/Forward/Reload 菜单
        if kind == QEvent.Type.MouseButtonPress and event.button() == Qt.MouseButton.LeftButton:
            now = time.monotonic()
            if now - self._last_click_at >= 0.3:  # 一次点击只算一次
                self._last_click_at = now
                self.clicked.emit()
        return super().eventFilter(obj, event)

    def _wait_ready(self, attempt: int) -> None:
        """等页面自己报 ready（骨骼建好），再把缩放和暂停状态补上去。"""
        if self.view is None or attempt > 40:
            return

        def done(ready) -> None:
            if ready:
                _dbg(f"page ready after {attempt} polls")
                _close_splash()
                self._apply_zoom()
                self.run_js(f"window.__paused && window.__paused({'true' if self._paused else 'false'})")
            else:
                if attempt in (0, 20, 40):
                    _dbg(f"waiting page ready (attempt {attempt})")
                QTimer.singleShot(150, lambda: self._wait_ready(attempt + 1))

        self.view.page().runJavaScript("!!window.__ready", 0, done)

    def close(self) -> None:  # 供工作台在退出时调用
        self._server.stop()

    # ---------------------------------------------------------------- 互动
    def run_js(self, code: str) -> None:
        if self.ok and self._started and self.view is not None:
            self.view.page().runJavaScript(code)

    def do(self, word: str) -> None:
        self.run_js(f"window.__do && window.__do({word!r})")

    def say(self, text: str) -> None:
        self.run_js(f"window.__say && window.__say({text!r})")

    def set_paused(self, paused: bool) -> None:
        self._paused = paused
        self.run_js(f"window.__paused && window.__paused({'true' if paused else 'false'})")

    def set_zoom(self, k: float) -> None:
        """整体缩放，1.0 是默认；首页用 0.85，进了功能页放大回 1.0。"""
        self._zoom = float(k)
        self.run_js(f"window.__zoom && window.__zoom({self._zoom!r})")

    def _apply_zoom(self) -> None:
        # 页面加载完成之后才认得 __zoom，所以加载完补一次
        self.run_js(f"window.__zoom && window.__zoom({self._zoom!r})")

    def error(self) -> None:
        """把页面里的错误打到控制台（自测用）。"""
        self.run_js("console.log('err=', window.__error || '', 'ready=', !!window.__ready)")
