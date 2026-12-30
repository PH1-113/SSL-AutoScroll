#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
AutoScroll GUI
版本：v0.9.3
"""

from __future__ import annotations

import json
import queue
import random
import subprocess
import sys
import threading
import time
import tkinter as tk
from pathlib import Path
from tkinter import ttk, filedialog, messagebox, scrolledtext
from typing import Optional

from playwright.sync_api import sync_playwright

from browser_setup import launch_system_browser


APP_VERSION = "v0.9.3"
DEFAULT_URL = "https://i.chaoxing.com"

RESOLUTION_PRESETS = [
    "1280×720",
    "1920×1080",
    "2560×1440",
    "1280×800",
    "1440×900",
    "1680×1050",
    "1920×1200",
]

APP_DPI_SCALE = 1.0
UI_FONT = ("Microsoft YaHei UI", 10)
UI_FONT_BOLD = ("Microsoft YaHei UI", 10, "bold")
UI_FONT_SMALL = ("Microsoft YaHei UI", 9)
CHECK_STYLE = "TCheckbutton"

MODE_MAP = {
    "单向循环": "topbottom",
    "乒乓模式": "pingpong",
    "到底回顶": "topbottom",
    "上下往复": "pingpong",
    "持续向下": "topbottom",
    "topbottom": "topbottom",
    "pingpong": "pingpong",
    "down": "topbottom",
}
MODE_DISPLAY = {
    "topbottom": "单向循环",
    "pingpong": "乒乓模式",
}
WINDOW_MAP = {
    "可见": "visible",
    "移出屏幕": "offscreen",
    "visible": "visible",
    "offscreen": "offscreen",
}
TIMEOUT_MAP = {
    "仅弹窗停止": "popup",
    "自动关机": "shutdown",
    "popup": "popup",
    "shutdown": "shutdown",
}
TASK_KEY_ALIAS = {
    "网址": "url", "链接": "url",
    "模式": "mode", "滚动模式": "mode",
    "步长": "step", "步长抖动": "step_jitter",
    "间隔": "pause", "间隔秒": "pause", "间隔抖动": "pause_jitter",
    "循环次数": "loops", "循环": "loops",
    "平滑滚动": "smooth", "容器选择器": "selector",
    "滚动容器选择器": "selector",
    "加载等待": "load_wait",
    "等待网络空闲": "networkidle",
    "网络延迟模式": "networkidle",
    "窗口": "window", "窗口模式": "window",
    "隐藏窗口": "hide_window",
    "隐藏挂机窗口": "hide_window",
    "登录态": "state", "登录态文件": "state",
    "挂机时长": "duration_hours", "挂机小时": "duration_hours",
    "到期动作": "timeout_action",
    "出错自动关机": "error_shutdown",
    "自动关机": "auto_shutdown",
    "完成或出错后自动关机": "auto_shutdown",
    "真人行为": "human_like",
    "模拟真人行为": "human_like",
    "防后台检测": "anti_bg_detect",
    "伪装页面可见性": "anti_bg_detect",
    "anti_bg_detect": "anti_bg_detect",
    "视口宽": "viewport_width", "视口高": "viewport_height",
    "窗口比例宽": "viewport_width", "窗口比例高": "viewport_height",
    "浏览器窗口分辨率宽": "viewport_width", "浏览器窗口分辨率高": "viewport_height",
}

DEFAULT_PARAMS = {
    "mode": "topbottom",
    "step": 150,
    "step_jitter": 0.28,
    "pause": 7.5,
    "pause_jitter": 0.32,
    "loops": -1,
    "smooth": True,
    "selector": None,
    "no_auto_selector": False,
    "load_wait": 4.0,
    "networkidle": False,
    "no_focus_emulation": False,
    "viewport_width": 1280,
    "viewport_height": 720,
    "window": "visible",
    "human_like": True,
    "anti_bg_detect": False,
    "block_media": False,
    "login": False,
}

ANTI_BG_WARNING = (
    "此类“防离开检测”功能是在绕过平台运行状态检测，"
    "平台有后台行为分析，异常记录可能被标记。"
)


def normalize_mode(v: str) -> str:
    return MODE_MAP.get(v, "topbottom")


def normalize_task_dict(d: Optional[dict]) -> dict:
    if not d:
        return {}
    return {TASK_KEY_ALIAS.get(k, k): v for k, v in d.items()}


class ToolTip:
    def __init__(self, widget, text: str):
        self.widget = widget
        self.text = text
        self.tipwindow: Optional[tk.Toplevel] = None
        self._after_id: Optional[str] = None
        widget.bind("<Enter>", self._on_enter, add="+")
        widget.bind("<Leave>", self._on_leave, add="+")
        widget.bind("<ButtonPress>", self._on_leave, add="+")

    def _on_enter(self, event=None):
        self._cancel()
        self._after_id = self.widget.after(350, self._show)

    def _on_leave(self, event=None):
        self._cancel()
        self._hide()

    def _cancel(self):
        if self._after_id:
            try:
                self.widget.after_cancel(self._after_id)
            except Exception:
                pass
            self._after_id = None

    def _show(self):
        if self.tipwindow or not self.text:
            return
        try:
            x = self.widget.winfo_rootx() + 12
            y = self.widget.winfo_rooty() + self.widget.winfo_height() + 4

            tw = tk.Toplevel(self.widget)
            tw.wm_overrideredirect(True)
            tw.attributes("-topmost", True)

            outer = tk.Frame(tw, bg="#CFCFCF", padx=1, pady=1)
            outer.pack()
            label = tk.Label(
                outer,
                text=self.text,
                justify="left",
                bg="#FFFFFF",
                fg="#1F1F1F",
                relief="flat",
                bd=0,
                font=UI_FONT_SMALL,
                padx=8,
                pady=4,
            )
            label.pack()
            tw.update_idletasks()

            w_req = tw.winfo_reqwidth()
            sw = tw.winfo_screenwidth()
            if x + w_req > sw - 8:
                x = max(8, sw - w_req - 8)
            tw.wm_geometry(f"+{x}+{y}")
            self.tipwindow = tw
        except Exception:
            self.tipwindow = None

    def _hide(self):
        if self.tipwindow:
            try:
                self.tipwindow.destroy()
            except Exception:
                pass
            self.tipwindow = None


class PlaceholderEntry(tk.Entry):
    def __init__(self, master, placeholder: str, **kwargs):
        self.placeholder = placeholder
        self._showing_placeholder = False
        self._normal_bg = "#FFFFFF"
        self._normal_fg = "#1F1F1F"
        self._placeholder_fg = "#C0C0C0"
        kwargs.pop("bg", None)
        kwargs.pop("fg", None)
        super().__init__(master, bg=self._normal_bg, fg=self._normal_fg, **kwargs)
        self.bind("<FocusIn>", self._on_focus_in)
        self.bind("<FocusOut>", self._on_focus_out)
        self._show_placeholder()

    def _show_placeholder(self):
        self._showing_placeholder = True
        self.delete(0, tk.END)
        self.insert(0, self.placeholder)
        self.config(bg=self._normal_bg, fg=self._placeholder_fg)

    def _clear_placeholder(self):
        if self._showing_placeholder:
            self._showing_placeholder = False
            self.delete(0, tk.END)
            self.config(bg=self._normal_bg, fg=self._normal_fg)

    def _on_focus_in(self, event=None):
        self._clear_placeholder()

    def _on_focus_out(self, event=None):
        if not self.get().strip():
            self._show_placeholder()

    def get_value(self) -> str:
        if self._showing_placeholder:
            return self.placeholder
        v = self.get().strip()
        return v if v else self.placeholder


def create_check_images(root: tk.Misc):
    size = 16
    unchecked = tk.PhotoImage(width=size, height=size)
    checked = tk.PhotoImage(width=size, height=size)

    unchecked.put("#FFFFFF", to=(0, 0, size, size))
    checked.put("#0067C0", to=(0, 0, size, size))

    border = "#8A8A8A"
    for i in range(size):
        unchecked.put(border, (i, 0))
        unchecked.put(border, (i, size - 1))
        unchecked.put(border, (0, i))
        unchecked.put(border, (size - 1, i))

    pts = set()

    def bresenham(x0, y0, x1, y1):
        dx = abs(x1 - x0)
        dy = abs(y1 - y0)
        sx = 1 if x0 < x1 else -1
        sy = 1 if y0 < y1 else -1
        err = dx - dy
        while True:
            pts.add((x0, y0))
            if x0 == x1 and y0 == y1:
                break
            e2 = 2 * err
            if e2 > -dy:
                err -= dy
                x0 += sx
            if e2 < dx:
                err += dx
                y0 += sy

    bresenham(3, 8, 6, 12)
    bresenham(6, 12, 13, 4)
    for x, y in pts:
        checked.put("#FFFFFF", (x, y))
        if x + 1 < size:
            checked.put("#FFFFFF", (x + 1, y))
        if y + 1 < size:
            checked.put("#FFFFFF", (x, y + 1))

    return unchecked, checked


def setup_theme(root: tk.Tk) -> ttk.Style:
    global APP_DPI_SCALE, UI_FONT, UI_FONT_BOLD, UI_FONT_SMALL, CHECK_STYLE

    dpi = 96
    try:
        import ctypes
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            ctypes.windll.user32.SetProcessDPIAware()
        try:
            dpi = int(ctypes.windll.user32.GetDpiForSystem())
        except Exception:
            dpi = int(root.winfo_fpixels("1i"))
    except Exception:
        try:
            dpi = int(root.winfo_fpixels("1i"))
        except Exception:
            dpi = 96

    if dpi <= 0:
        dpi = 96
    APP_DPI_SCALE = max(0.75, min(2.5, dpi / 96.0))

    try:
        root.tk.call("tk", "scaling", dpi / 72.0)
    except Exception:
        pass

    UI_FONT = ("Microsoft YaHei UI", 10)
    UI_FONT_BOLD = ("Microsoft YaHei UI", 10, "bold")
    UI_FONT_SMALL = ("Microsoft YaHei UI", 9)

    root.option_add("*Font", UI_FONT)
    root.configure(bg="#F3F3F3")

    style = ttk.Style(root)
    themes = style.theme_names()

    if "vista" in themes:
        style.theme_use("vista")
        native = True
    elif "xpnative" in themes:
        style.theme_use("xpnative")
        native = True
    else:
        style.theme_use("clam")
        native = False

    style.configure(".", font=UI_FONT)
    style.configure("TFrame", background="#F3F3F3")
    style.configure("TLabel", background="#F3F3F3", font=UI_FONT)
    style.configure("Hint.TLabel", background="#F3F3F3", foreground="#666666", font=UI_FONT_SMALL)
    style.configure("Status.TLabel", background="#F3F3F3", foreground="#0067C0", font=UI_FONT_BOLD)
    style.configure("TLabelframe", background="#F3F3F3")
    style.configure("TLabelframe.Label", background="#F3F3F3", foreground="#1A1A1A", font=UI_FONT_BOLD)
    style.configure("TCheckbutton", background="#F3F3F3", font=UI_FONT)

    if native:
        CHECK_STYLE = "TCheckbutton"
    else:
        pad = max(1, int(round(APP_DPI_SCALE)))
        style.configure("TButton", font=UI_FONT, padding=(int(10 * pad), int(4 * pad)))
        style.configure("Accent.TButton", font=UI_FONT_BOLD)
        style.configure("TEntry", padding=int(3 * pad))
        style.configure("TCombobox", padding=int(2 * pad))

        unchecked, checked = create_check_images(root)
        root._check_unchecked = unchecked
        root._check_checked = checked
        style.element_create(
            "Win11.Checkbutton.indicator", "image",
            unchecked, ("selected", checked),
            border=2, sticky="w"
        )
        style.layout("Win11.TCheckbutton", [
            ("Checkbutton.padding", {"sticky": "nswe", "children": [
                ("Win11.Checkbutton.indicator", {"side": "left", "sticky": ""}),
                ("Checkbutton.focus", {"side": "left", "sticky": "w", "children": [
                    ("Checkbutton.label", {"sticky": "nswe"})
                ]})
            ]})
        ])
        style.configure("Win11.TCheckbutton", background="#F3F3F3", font=UI_FONT)
        CHECK_STYLE = "Win11.TCheckbutton"

    return style


class LogQueue:
    def __init__(self) -> None:
        self._q: queue.Queue[tuple[str, str, str]] = queue.Queue()

    def put(self, msg: str, tag: str = "auto") -> None:
        self._q.put((time.strftime("%H:%M:%S"), str(msg), tag))

    def drain(self) -> list[tuple[str, str, str]]:
        out = []
        while True:
            try:
                out.append(self._q.get_nowait())
            except queue.Empty:
                break
        return out


def jitter(value: float, ratio: float) -> float:
    if ratio <= 0:
        return value
    return value * (1 + random.uniform(-ratio, ratio))


def jitter_int(value: int, ratio: float) -> int:
    return max(10, int(round(jitter(value, ratio))))


def build_chrome_args(window: str) -> list[str]:
    args = [
        "--disable-background-timer-throttling",
        "--disable-renderer-backgrounding",
        "--disable-backgrounding-occluded-windows",
        "--disable-features=CalculateNativeWinOcclusion",
        "--disable-blink-features=AutomationControlled",
    ]
    if window == "offscreen":
        args.append("--window-position=-32000,-32000")
    return args


def load_config(path: str) -> dict:
    p = Path(path)
    text = p.read_text(encoding="utf-8")
    if p.suffix.lower() in (".yaml", ".yml"):
        try:
            import yaml  # type: ignore
        except ImportError:
            raise RuntimeError("读取 YAML 配置需要 pyyaml：pip install pyyaml")
        return yaml.safe_load(text) or {}
    return json.loads(text) or {}


FRAME_DETECT_JS = """({excludeDirs}) => {
    const se = document.scrollingElement || document.documentElement;
    try {
        if (globalThis.__autoScrollTarget && globalThis.__autoScrollTarget.removeAttribute) {
            globalThis.__autoScrollTarget.removeAttribute('data-auto-scroll-target');
        }
    } catch (e) {}

    const canWindowScroll = () => {
        if (!se || se.scrollHeight <= se.clientHeight + 30) return false;
        const before = window.scrollY || se.scrollTop || 0;
        let moved = false;
        try {
            se.scrollTop = before + 2;
            const a = window.scrollY || se.scrollTop || 0;
            se.scrollTop = before - 2;
            const b = window.scrollY || se.scrollTop || 0;
            se.scrollTop = before;
            if (Math.abs(a - before) > 0.5 || Math.abs(b - before) > 0.5) moved = true;
        } catch (e) {}
        return moved;
    };

    if (canWindowScroll()) {
        globalThis.__autoScrollTarget = se;
        return {is_page: true, selector: null, max_scroll: se.scrollHeight - se.clientHeight};
    }

    const body = document.body;
    if (body && body.scrollHeight > body.clientHeight + 20) {
        const bst = getComputedStyle(body);
        const bodyScrollable = (
            body.id === 'outerBody' ||
            bst.overflowY === 'auto' ||
            bst.overflowY === 'scroll' ||
            body.scrollTop > 0
        );
        if (bodyScrollable) {
            globalThis.__autoScrollTarget = body;
            body.setAttribute('data-auto-scroll-target', '1');
            return {is_page: false, selector: '[data-auto-scroll-target="1"]',
                    max_scroll: body.scrollHeight - body.clientHeight};
        }
    }

    const all = [];
    const walk = (root) => {
        for (const el of root.querySelectorAll('*')) {
            all.push(el);
            if (el.shadowRoot) walk(el.shadowRoot);
        }
    };
    walk(document);

    let best = null, bestScore = 0;
    for (const el of all) {
        if (el === document.body || el === document.documentElement) continue;
        const maxScroll = el.scrollHeight - el.clientHeight;
        if (maxScroll <= 20) continue;
        const st = getComputedStyle(el);
        const ov = st.overflowY;
        if (!(ov === 'auto' || ov === 'scroll' || ov === 'overlay' || el.scrollTop > 0)) continue;
        if (st.display === 'none' || st.visibility === 'hidden') continue;
        if (el.clientHeight < 40 || el.clientWidth < 40) continue;
        if (excludeDirs) {
            const idc = ((el.id || '') + ' ' +
                (typeof el.className === 'string' ? el.className : '')).toLowerCase();
            if (idc.includes('coursetree') || idc.includes('catalog') ||
                idc.includes('sidebar') || idc.includes('menu')) continue;
        }
        const rect = el.getBoundingClientRect();
        if (rect.width <= 0 || rect.height <= 0) continue;
        const score = maxScroll + rect.width * rect.height * 0.01;
        if (score > bestScore) { bestScore = score; best = el; }
    }

    if (best) {
        globalThis.__autoScrollTarget = best;
        best.setAttribute('data-auto-scroll-target', '1');
        return {is_page: false, selector: '[data-auto-scroll-target="1"]',
                max_scroll: best.scrollHeight - best.clientHeight};
    }

    if (document.body && document.body.scrollHeight > document.body.clientHeight + 20) {
        globalThis.__autoScrollTarget = document.body;
        document.body.setAttribute('data-auto-scroll-target', '1');
        return {is_page: false, selector: '[data-auto-scroll-target="1"]',
                max_scroll: document.body.scrollHeight - document.body.clientHeight};
    }
    return null;
}"""

ANTI_BG_INIT_SCRIPT = """
(() => {
    try {
        Object.defineProperty(document, 'visibilityState', {
            get: () => 'visible', configurable: true
        });
        Object.defineProperty(document, 'hidden', {
            get: () => false, configurable: true
        });
        Object.defineProperty(document, 'webkitVisibilityState', {
            get: () => 'visible', configurable: true
        });
        Object.defineProperty(document, 'webkitHidden', {
            get: () => false, configurable: true
        });
        try { document.hasFocus = () => true; } catch (e) {}
        const origAdd = EventTarget.prototype.addEventListener;
        EventTarget.prototype.addEventListener = function(type, listener, options) {
            if (type === 'visibilitychange' ||
                type === 'webkitvisibilitychange' ||
                type === 'blur' ||
                type === 'focusout') {
                return;
            }
            return origAdd.call(this, type, listener, options);
        };
    } catch (e) {}
})();
"""


class ScrollWorker:
    def __init__(self, tasks: list[dict], log: LogQueue, stop_event: threading.Event) -> None:
        self.tasks = tasks
        self.log = log
        self.stop_event = stop_event
        self.browser = None
        first = tasks[0]
        self.duration_hours = float(first.get("duration_hours", -1) or -1)
        self.auto_shutdown = bool(first.get("auto_shutdown", False))
        self.finished_reason = "normal"
        self.error_occurred = False
        self._timeout_logged = False
        self._start_time = time.monotonic()
        self._human_count = 0
        self._next_extra_stop = random.randint(10, 20)

    def _time_left(self) -> Optional[float]:
        if self.duration_hours <= 0:
            return None
        return self.duration_hours * 3600.0 - (time.monotonic() - self._start_time)

    def _check_timeout(self) -> bool:
        remain = self._time_left()
        if remain is not None and remain <= 0:
            if self.finished_reason in ("normal",):
                self.finished_reason = "timeout"
            if not self._timeout_logged:
                self._timeout_logged = True
                self.log.put("已达到设定挂机时长，停止任务", "end")
            self.stop_event.set()
            return True
        return False

    def _wait_with_timeout(self, seconds: float) -> bool:
        end = time.monotonic() + max(0.0, float(seconds))
        while not self.stop_event.is_set():
            if self._check_timeout():
                return True
            now = time.monotonic()
            if now >= end:
                return False
            remain = self._time_left()
            chunk = min(0.5, end - now)
            if remain is not None:
                chunk = min(chunk, max(0.05, remain))
            if self.stop_event.wait(chunk):
                return True
        return True

    def _human_pause(self, params: dict) -> bool:
        if not params.get("human_like"):
            return False
        self._human_count += 1
        if self._human_count >= self._next_extra_stop:
            self._human_count = 0
            self._next_extra_stop = random.randint(10, 20)
            wait = random.uniform(3.0, 8.0)
            self.log.put(f"真人行为：额外停顿 {wait:.1f} 秒", "auto")
            return self._wait_with_timeout(wait)
        return False

    def _human_after_scroll(self, page, frame, is_page, selector, delta, params, cdp) -> bool:
        if not params.get("human_like"):
            return False
        if self._human_pause(params):
            return True
        if delta > 0 and random.random() < 0.05:
            back = random.randint(50, 100)
            self.log.put(f"真人行为：回看 {back} 像素", "auto")
            self._scroll_target_robust(page, frame, is_page, selector, -back, params, cdp)
            return self._wait_with_timeout(random.uniform(0.5, 1.5))
        return False

    def run(self) -> None:
        self._start_time = time.monotonic()
        try:
            with sync_playwright() as p:
                try:
                    self._run_all(p)
                finally:
                    self._close_browser()
        except Exception as e:
            self.error_occurred = True
            if self.finished_reason not in ("timeout", "completed"):
                self.finished_reason = "error"
            self.log.put(f"运行出错：{e}", "error")
        finally:
            if self.finished_reason == "normal" and self.stop_event.is_set():
                self.finished_reason = "stopped"

    def _close_browser(self) -> None:
        try:
            if self.browser:
                self.browser.close()
        except Exception:
            pass

    def _run_all(self, p) -> None:
        window = self.tasks[0].get("window", "visible")
        try:
            self.browser, _channel = launch_system_browser(p, build_chrome_args(window), self.log.put)
        except Exception as e:
            self.error_occurred = True
            self.finished_reason = "error"
            self.log.put(f"启动浏览器失败：{e}", "error")
            if self.auto_shutdown:
                self.stop_event.set()
            return

        for i, task in enumerate(self.tasks, 1):
            if self.stop_event.is_set():
                break
            if len(self.tasks) > 1:
                self.log.put(f"===== 任务 {i}/{len(self.tasks)}：{task.get('url')} =====", "auto")
            try:
                self._run_one_task(task)
            except Exception as e:
                self.error_occurred = True
                self.finished_reason = "error"
                self.log.put(f"任务出错：{e}", "error")
                if self.auto_shutdown:
                    self.stop_event.set()
                    break

    def _run_one_task(self, params: dict) -> None:
        context = self._create_context(params)
        page = context.new_page()
        try:
            self._run_page(page, params)
        finally:
            try:
                page.close()
            except Exception:
                pass
            try:
                context.close()
            except Exception:
                pass

    def _create_context(self, params: dict):
        kwargs = {
            "viewport": {
                "width": int(params["viewport_width"]),
                "height": int(params["viewport_height"]),
            }
        }
        try:
            dsf = float(params.get("device_scale_factor", APP_DPI_SCALE))
            if dsf > 0:
                kwargs["device_scale_factor"] = max(1.0, min(2.5, dsf))
        except Exception:
            pass

        state_path = Path(params["state"])
        if state_path.exists() and state_path.stat().st_size > 0:
            kwargs["storage_state"] = str(state_path)
            self.log.put(f"已加载登录态：{state_path}", "auto")
        context = self.browser.new_context(**kwargs)
        if params.get("block_media"):
            context.route(
                "**/*",
                lambda route: route.abort()
                if route.request.resource_type in ("image", "font", "media")
                else route.continue_(),
            )
        return context

    def _is_chaoxing(self, url: str) -> bool:
        return "chaoxing.com" in (url or "").lower()

    def _apply_cdp_active(self, cdp, params: dict) -> None:
        if not cdp:
            return
        if not params.get("no_focus_emulation"):
            try:
                cdp.send("Emulation.setFocusEmulationEnabled", {"enabled": True})
            except Exception as e:
                self.log.put(f"焦点模拟不可用：{e}", "error")
        try:
            cdp.send("Page.setWebLifecycleState", {"state": "active"})
        except Exception as e:
            self.log.put(f"页面活跃状态模拟不可用：{e}", "error")

    def _wait_network_quiet(self, page, params: dict, label: str = "页面") -> None:
        if not params.get("networkidle"):
            return
        self.log.put(f"网络延迟模式：等待{label}网络请求稳定", "auto")
        try:
            page.wait_for_load_state("networkidle", timeout=4000)
            self.log.put(f"网络延迟模式：{label}网络已稳定", "auto")
        except Exception:
            self.log.put(f"网络延迟模式：{label}等待超时，继续", "auto")
        page.wait_for_timeout(300)

    def _run_page(self, page, params: dict) -> None:
        self._human_count = 0
        self._next_extra_stop = random.randint(10, 20)

        def _handle_dialog(dialog):
            try:
                self.log.put(f"自动关闭 {dialog.type} 弹窗", "auto")
                dialog.dismiss()
            except Exception:
                pass

        page.on("dialog", _handle_dialog)

        if params.get("anti_bg_detect"):
            try:
                page.add_init_script(ANTI_BG_INIT_SCRIPT)
                self.log.put("已注入页面可见性伪装脚本（防后台检测）", "auto")
            except Exception as e:
                self.log.put(f"页面可见性伪装脚本注入失败：{e}", "error")

        cdp = None
        try:
            cdp = page.context.new_cdp_session(page)
        except Exception as e:
            self.log.put(f"CDP 会话不可用：{e}", "error")

        try:
            page.goto(params["url"], wait_until="domcontentloaded", timeout=30000)
        except Exception as e:
            self.error_occurred = True
            self.finished_reason = "error"
            self.log.put(f"打开页面失败：{e}", "error")
            if self.auto_shutdown:
                self.stop_event.set()
            return

        try:
            page.wait_for_load_state("load", timeout=3000)
        except Exception:
            pass

        self._wait_network_quiet(page, params, "页面")
        self._apply_cdp_active(cdp, params)

        if self._wait_with_timeout(float(params.get("load_wait", 4.0))):
            return

        self.log.put(f"已打开：{params['url']}", "auto")

        if self._is_chaoxing(params["url"]):
            zt_frame = self._find_zt_frame(page)
            if zt_frame is not None:
                self._scroll_chaoxing_zt(page, zt_frame, params, cdp)
            else:
                frame, is_page, selector, desc = self._resolve_chaoxing_target(page, params)
                self.log.put(f"滚动目标：{desc}", "auto")
                self._scroll_loop(page, frame, is_page, selector, params, cdp)
        else:
            frame, is_page, selector, desc = self._resolve_target(page, params)
            self.log.put(f"滚动目标：{desc}", "auto")
            self._scroll_loop(page, frame, is_page, selector, params, cdp)

    def _detect_in_frame(self, frame, exclude_dirs=False):
        try:
            return frame.evaluate(FRAME_DETECT_JS, {"excludeDirs": exclude_dirs})
        except Exception:
            return None

    def _find_zt_frame(self, page):
        for f in page.frames:
            try:
                ok = f.evaluate("""() => {
                    if (document.querySelector('#cardview') ||
                        document.querySelector('#loadbutton')) return true;
                    if (document.body && document.body.id === 'outerBody' &&
                        location.href.indexOf('/zt/') !== -1) return true;
                    return false;
                }""")
                if ok:
                    return f
            except Exception:
                pass
        return None

    def _resolve_target(self, page, params: dict):
        if params.get("selector"):
            for frame in page.frames:
                try:
                    el = frame.query_selector(params["selector"])
                except Exception:
                    continue
                if el:
                    try:
                        el.evaluate("""function() {
                            globalThis.__autoScrollTarget = this;
                            this.setAttribute('data-auto-scroll-target', '1');
                        }""")
                    except Exception:
                        pass
                    return frame, False, '[data-auto-scroll-target="1"]', f"指定容器：{params['selector']}"
            self.log.put(f"未找到指定容器 {params['selector']}，回退自动探测", "auto")

        if not params.get("no_auto_selector"):
            main = page.main_frame
            info = self._detect_in_frame(main, False)
            if info:
                desc = "整页" if info.get("is_page") else "主内容容器"
                return main, bool(info.get("is_page")), info.get("selector"), desc
            best = None
            best_score = -1.0
            for frame in page.frames:
                if frame == main:
                    continue
                info = self._detect_in_frame(frame, False)
                if not info:
                    continue
                try:
                    fb = frame.frame_element().bounding_box()
                    area = (fb["width"] * fb["height"]) if fb else 0
                except Exception:
                    area = 0
                score = area + float(info.get("max_scroll", 0))
                if score > best_score:
                    best_score = score
                    best = (frame, info)
            if best:
                frame, info = best
                return frame, bool(info.get("is_page")), info.get("selector"), "自动探测 iframe 容器"
        return page.main_frame, True, None, "整页"

    def _resolve_chaoxing_target(self, page, params: dict):
        if params.get("selector"):
            for frame in page.frames:
                try:
                    el = frame.query_selector(params["selector"])
                except Exception:
                    continue
                if el:
                    try:
                        el.evaluate("""function() {
                            globalThis.__autoScrollTarget = this;
                            this.setAttribute('data-auto-scroll-target', '1');
                        }""")
                    except Exception:
                        pass
                    return frame, False, '[data-auto-scroll-target="1"]', f"指定容器：{params['selector']}"

        best_frame_info = None
        best_score = -1.0
        for frame in page.frames:
            if frame == page.main_frame:
                continue
            key = ((frame.name or "") + " " + (frame.url or "")).lower()
            is_reader = any(k in key for k in ("panview", "pdf", "ppt", "office", "reader", "knowledge", "pptview"))
            try:
                fb = frame.frame_element().bounding_box()
            except Exception:
                fb = None
            if not fb or fb["width"] < 80 or fb["height"] < 80:
                continue
            info = self._detect_in_frame(frame, False)
            if not info:
                continue
            score = (1e7 if is_reader else 0) + fb["width"] * fb["height"] + float(info.get("max_scroll", 0))
            if score > best_score:
                best_score = score
                best_frame_info = (frame, info)

        if best_frame_info:
            frame, info = best_frame_info
            return frame, bool(info.get("is_page")), info.get("selector"), "iframe 容器"

        main = page.main_frame
        info = self._detect_in_frame(main, True)
        if info:
            return main, bool(info.get("is_page")), info.get("selector"), "主内容容器" if not info.get("is_page") else "整页"

        for sel in ("#coursetree", ".coursetree", "[id*='coursetree']", "[class*='coursetree']"):
            try:
                el = main.query_selector(sel)
            except Exception:
                el = None
            if el:
                try:
                    el.evaluate("""function() {
                        globalThis.__autoScrollTarget = this;
                        this.setAttribute('data-auto-scroll-target', '1');
                    }""")
                except Exception:
                    pass
                return main, False, '[data-auto-scroll-target="1"]', f"目录容器：{sel}"
        return main, True, None, "整页"

    def _snapshot_scroll(self, page) -> dict:
        snap = {}
        for idx, frame in enumerate(page.frames):
            try:
                snap[idx] = frame.evaluate("""() => {
                    const se = document.scrollingElement || document.documentElement;
                    const win = (window.scrollY || (se ? se.scrollTop : 0) || 0);
                    const t = globalThis.__autoScrollTarget;
                    const tTop = t ? (t.scrollTop || 0) : 0;
                    const bodyTop = document.body ? (document.body.scrollTop || 0) : 0;
                    return [win, tTop, bodyTop];
                }""")
            except Exception:
                pass
        return snap

    def _snapshot_changed(self, before: dict, after: dict) -> bool:
        for idx, a in after.items():
            b = before.get(idx)
            if not b:
                continue
            for i in range(min(len(a), len(b))):
                try:
                    if abs(float(a[i]) - float(b[i])) > 0.5:
                        return True
                except Exception:
                    pass
        return False

    def _get_target_point(self, page, frame, is_page, selector):
        vp = page.viewport_size or {"width": 1280, "height": 800}
        vw, vh = vp["width"], vp["height"]
        x, y = vw / 2.0, vh / 2.0
        try:
            if not is_page:
                rect = frame.evaluate("""() => {
                    const el = globalThis.__autoScrollTarget;
                    if (!el) return null;
                    const r = el.getBoundingClientRect();
                    if (!r || r.width < 2 || r.height < 2) return null;
                    return {x: r.left, y: r.top, w: r.width, h: r.height};
                }""")
                if rect:
                    cx = rect["x"] + rect["w"] / 2.0
                    cy = rect["y"] + rect["h"] / 2.0
                    if frame != page.main_frame:
                        fb = frame.frame_element().bounding_box()
                        if fb:
                            cx += fb["x"]
                            cy += fb["y"]
                    return min(max(cx, 1), vw - 1), min(max(cy, 1), vh - 1)
            elif frame != page.main_frame:
                fb = frame.frame_element().bounding_box()
                if fb:
                    return (min(max(fb["x"] + fb["width"] / 2.0, 1), vw - 1),
                            min(max(fb["y"] + fb["height"] / 2.0, 1), vh - 1))
        except Exception:
            pass
        return x, y

    def _scroll_target_robust(self, page, frame, is_page, selector, delta, params, cdp=None) -> bool:
        if self.stop_event.is_set():
            return False
        before = self._snapshot_scroll(page)

        def js_once(d):
            if is_page:
                frame.evaluate("(d) => window.scrollBy(0, d)", d)
            else:
                frame.evaluate("""(d) => {
                    const el = globalThis.__autoScrollTarget
                        || document.querySelector('[data-auto-scroll-target="1"]');
                    if (el) el.scrollTop = (el.scrollTop || 0) + d;
                }""", d)

        try:
            if params.get("smooth"):
                frames = 8
                part = delta / frames
                for _ in range(frames):
                    if self.stop_event.is_set():
                        return False
                    js_once(part)
                    page.wait_for_timeout(16)
            else:
                js_once(delta)
        except Exception:
            pass

        page.wait_for_timeout(60)
        if self._snapshot_changed(before, self._snapshot_scroll(page)):
            return True

        x, y = self._get_target_point(page, frame, is_page, selector)
        try:
            page.mouse.move(x, y)
            page.mouse.wheel(0, delta)
            page.wait_for_timeout(100)
            if self._snapshot_changed(before, self._snapshot_scroll(page)):
                return True
        except Exception:
            pass

        if cdp:
            try:
                cdp.send("Input.synthesizeScrollGesture", {
                    "x": float(x), "y": float(y),
                    "xDistance": 0, "yDistance": float(-delta),
                    "speed": 800, "gestureSourceType": "mouse",
                })
                page.wait_for_timeout(120)
                if self._snapshot_changed(before, self._snapshot_scroll(page)):
                    return True
            except Exception:
                pass

        try:
            frame.evaluate("""(d) => {
                const el = globalThis.__autoScrollTarget || document.scrollingElement;
                if (el) el.dispatchEvent(new WheelEvent('wheel', {
                    deltaY: d, bubbles: true, cancelable: true
                }));
            }""", delta)
            page.wait_for_timeout(80)
            if self._snapshot_changed(before, self._snapshot_scroll(page)):
                return True
        except Exception:
            pass
        return False

    def _scroll_to_boundary(self, page, frame, is_page, selector, bottom, params, cdp=None):
        step = abs(jitter_int(int(params["step"]), float(params["step_jitter"])))
        delta = step if bottom else -step
        fails = 0
        for _ in range(100000):
            if self.stop_event.is_set():
                return
            if self._check_timeout():
                return
            moved = self._scroll_target_robust(page, frame, is_page, selector, delta, params, cdp)
            if not moved:
                fails += 1
                if fails >= 2:
                    break
                if self._wait_with_timeout(0.35):
                    return
            else:
                fails = 0
                if self._wait_with_timeout(0.15):
                    return

    def _zt_btn_state(self, frame) -> Optional[dict]:
        try:
            return frame.evaluate("""() => {
                const b = document.querySelector('#loadbutton');
                if (!b) return null;
                const s = getComputedStyle(b);
                const r = b.getBoundingClientRect();
                if (s.display === 'none' || s.visibility === 'hidden' ||
                    r.width <= 0 || r.height <= 0) return null;
                const vh = window.innerHeight || 800;
                return {
                    top: r.top,
                    bottom: r.bottom,
                    vh: vh,
                    near: (r.bottom > -80) && (r.top < vh + 80),
                    onclick: b.getAttribute('onclick') || ''
                };
            }""")
        except Exception:
            return None

    def _click_zt_loadbutton(self, frame, params: dict) -> bool:
        try:
            before = frame.evaluate("""() => {
                const cv = document.querySelector('#cardview');
                const b = document.querySelector('#loadbutton');
                return {
                    cards: cv ? cv.children.length : 0,
                    ch: cv ? cv.scrollHeight : 0,
                    bh: document.body ? document.body.scrollHeight
                                      : document.documentElement.scrollHeight,
                    onclick: b ? (b.getAttribute('onclick') || '') : '',
                    hasBtn: !!b
                };
            }""")
        except Exception:
            return False

        try:
            clicked = frame.evaluate("""() => {
                const b = document.querySelector('#loadbutton');
                if (!b) return false;
                const s = getComputedStyle(b);
                const r = b.getBoundingClientRect();
                if (s.display === 'none' || s.visibility === 'hidden' ||
                    r.width <= 0 || r.height <= 0) return false;
                try { b.scrollIntoView({block: 'center'}); } catch (e) {}
                b.click();
                return true;
            }""")
        except Exception as e:
            self.log.put(f"点击加载更多失败：{e}", "error")
            return False

        if not clicked:
            return False

        self.log.put("已点击“加载更多”，等待新内容加载...", "auto")
        deadline = time.monotonic() + 25.0
        loaded = False
        while not self.stop_event.is_set() and time.monotonic() < deadline:
            if self._check_timeout():
                return False
            if self._wait_with_timeout(0.5):
                return False
            try:
                after = frame.evaluate("""() => {
                    const cv = document.querySelector('#cardview');
                    const b = document.querySelector('#loadbutton');
                    return {
                        cards: cv ? cv.children.length : 0,
                        ch: cv ? cv.scrollHeight : 0,
                        bh: document.body ? document.body.scrollHeight
                                          : document.documentElement.scrollHeight,
                        onclick: b ? (b.getAttribute('onclick') || '') : '',
                        hasBtn: !!b
                    };
                }""")
            except Exception:
                continue
            if (after["cards"] > before["cards"] or
                    after["ch"] > before["ch"] + 10 or
                    after["bh"] > before["bh"] + 10 or
                    (after["hasBtn"] and after["onclick"] != before["onclick"])):
                loaded = True
                break

        if loaded:
            self.log.put("新内容加载完成", "auto")
            if params.get("networkidle"):
                try:
                    self.log.put("网络延迟模式：等待新内容网络请求稳定", "auto")
                    frame.page.wait_for_load_state("networkidle", timeout=2000)
                except Exception:
                    pass
            extra = random.uniform(2.0, 4.0)
            self.log.put(f"学习通新卡片加载后停顿 {extra:.1f} 秒", "auto")
            self._wait_with_timeout(extra)
            return True

        self.log.put("等待加载更多内容超时", "auto")
        return False

    def _scroll_chaoxing_zt(self, page, frame, params: dict, cdp=None) -> None:
        self.log.put("检测到学习通专题阅读页，启用自动加载更多滚动", "auto")

        deadline = time.monotonic() + 20.0
        while not self.stop_event.is_set() and time.monotonic() < deadline:
            if self._check_timeout():
                return
            try:
                ready = frame.evaluate("""() => {
                    const cv = document.querySelector('#cardview');
                    return !!((cv && cv.children.length > 0) ||
                              document.querySelector('#loadbutton') ||
                              (document.body && document.body.scrollHeight > window.innerHeight + 50));
                }""")
            except Exception:
                ready = False
            if ready:
                break
            if self._wait_with_timeout(0.5):
                return

        info = self._detect_in_frame(frame, False)
        if info:
            is_page = bool(info.get("is_page"))
            selector = info.get("selector")
            self.log.put("滚动目标：" + ("整页" if is_page else "专题正文容器"), "auto")
        else:
            is_page = True
            selector = None
            self.log.put("滚动目标：整页", "auto")

        fail_count = 0
        while not self.stop_event.is_set():
            if self._check_timeout():
                return

            btn = self._zt_btn_state(frame)
            if btn and btn.get("near"):
                if self._click_zt_loadbutton(frame, params):
                    fail_count = 0
                    continue
                fail_count += 1
                if fail_count >= 3:
                    self.log.put("连续点击“加载更多”失败，停止", "error")
                    return
                if self._wait_with_timeout(1.0):
                    return
                continue

            step = jitter_int(int(params["step"]), float(params["step_jitter"]))
            moved = self._scroll_target_robust(page, frame, is_page, selector, step, params, cdp)
            if moved:
                fail_count = 0
                if self._wait_with_timeout(jitter(float(params["pause"]), float(params["pause_jitter"]))):
                    return
                if self._human_after_scroll(page, frame, is_page, selector, step, params, cdp):
                    return
                continue

            if btn:
                if self._click_zt_loadbutton(frame, params):
                    fail_count = 0
                    continue
                fail_count += 1
                if fail_count >= 3:
                    self.log.put("连续加载更多失败，停止", "error")
                    return
                if self._wait_with_timeout(1.0):
                    return
                continue

            self.log.put("未发现“加载更多”按钮，专题内容已全部加载", "auto")
            break

        if self.stop_event.is_set():
            return

        self.log.put("开始按所选模式继续滚动", "auto")
        self._scroll_loop(page, frame, is_page, selector, params, cdp)

    def _scroll_loop(self, page, frame, is_page, selector, params, cdp=None) -> None:
        mode = normalize_mode(params.get("mode", "topbottom"))
        direction = 1
        loops = 0
        zero_streak = 0
        self.log.put(
            f"开始滑动（模式={MODE_DISPLAY.get(mode, mode)}, "
            f"步长={params['step']}±{int(float(params['step_jitter']) * 100)}%, "
            f"间隔={params['pause']}±{int(float(params['pause_jitter']) * 100)}%秒, "
            f"平滑={params.get('smooth')}, 模拟真人={params.get('human_like')}, "
            f"防后台检测={params.get('anti_bg_detect')}）",
            "auto"
        )

        while not self.stop_event.is_set():
            if self._check_timeout():
                break

            if mode == "topbottom":
                step = jitter_int(int(params["step"]), float(params["step_jitter"]))
                moved = self._scroll_target_robust(page, frame, is_page, selector, step, params, cdp)
                if moved:
                    if self._wait_with_timeout(jitter(float(params["pause"]), float(params["pause_jitter"]))):
                        break
                    if self._human_after_scroll(page, frame, is_page, selector, step, params, cdp):
                        break
                    continue

                self.log.put("已到底，返回顶部", "auto")
                self._scroll_to_boundary(page, frame, is_page, selector, False, params, cdp)
                if self._wait_with_timeout(jitter(float(params["pause"]), float(params["pause_jitter"]))):
                    break
                loops += 1
                if int(params.get("loops", -1)) > 0 and loops >= int(params["loops"]):
                    self.finished_reason = "completed"
                    self.log.put(f"已完成 {loops} 次循环", "end")
                    break

            elif mode == "pingpong":
                step = jitter_int(int(params["step"]), float(params["step_jitter"]))
                moved = self._scroll_target_robust(page, frame, is_page, selector, step * direction, params, cdp)
                if not moved:
                    direction *= -1
                    zero_streak += 1
                    if zero_streak >= 4:
                        self.log.put("连续多次无法滚动，停止", "end")
                        break
                    if self._wait_with_timeout(0.25):
                        break
                    continue
                zero_streak = 0
                if self._wait_with_timeout(jitter(float(params["pause"]), float(params["pause_jitter"]))):
                    break
                if self._human_after_scroll(page, frame, is_page, selector, step * direction, params, cdp):
                    break
                loops += 1
                if int(params.get("loops", -1)) > 0 and loops >= int(params["loops"]):
                    self.finished_reason = "completed"
                    self.log.put(f"已完成 {loops} 次循环", "end")
                    break

        self.log.put("滚动结束", "end")


class LoginWorker:
    def __init__(self, url: str, state_path: str, log: LogQueue, done_event: threading.Event) -> None:
        self.url = url
        self.state_path = state_path
        self.log = log
        self.done_event = done_event

    def run(self) -> None:
        try:
            with sync_playwright() as p:
                try:
                    browser, _channel = launch_system_browser(p, build_chrome_args("visible"), self.log.put)
                except Exception as e:
                    self.log.put(f"登录页启动失败：{e}", "error")
                    return
                try:
                    context = browser.new_context()
                    page = context.new_page()
                    page.goto(self.url, wait_until="domcontentloaded", timeout=30000)
                    self.log.put("登录页已打开，完成登录后点击“我已登录”", "auto")
                    self.done_event.wait()
                    context.storage_state(path=self.state_path)
                    self.log.put(f"登录态已保存：{self.state_path}", "auto")
                    try:
                        page.close()
                    except Exception:
                        pass
                finally:
                    try:
                        browser.close()
                    except Exception:
                        pass
        except Exception as e:
            self.log.put(f"登录失败：{e}", "error")


def detect_default_resolution(root: tk.Tk):
    scale = max(0.75, APP_DPI_SCALE)
    sw = root.winfo_screenwidth()
    sh = root.winfo_screenheight()
    lw = sw / scale
    lh = sh / scale

    presets = [
        ("1280×720", 1280, 720),
        ("1920×1080", 1920, 1080),
        ("2560×1440", 2560, 1440),
        ("1280×800", 1280, 800),
        ("1440×900", 1440, 900),
        ("1680×1050", 1680, 1050),
        ("1920×1200", 1920, 1200),
    ]

    for name, w, h in presets:
        if (sw == w and sh == h) or (abs(lw - w) <= 4 and abs(lh - h) <= 4):
            return name, w, h

    best = ("1280×800", 1280, 800)
    best_score = 1e18
    for name, w, h in presets:
        diff = abs(lw - w) + abs(lh - h) * 1.2
        if w <= lw + 16 and h <= lh + 16:
            diff -= 60
        if diff < best_score:
            best_score = diff
            best = (name, w, h)
    return best


class App:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root

        scale = max(0.75, APP_DPI_SCALE)
        screen_w = root.winfo_screenwidth()
        screen_h = root.winfo_screenheight()
        logical_w = screen_w / scale
        logical_h = screen_h / scale

        win_logical_w = min(670, max(580, logical_w * 0.52))
        win_logical_h = min(630, max(500, logical_h * 0.86))
        win_w = int(win_logical_w * scale)
        win_h = int(win_logical_h * scale)

        x = max(0, int((screen_w - win_w) / 2))
        y = max(0, int((screen_h - win_h) / 2))
        self.root.geometry(f"{win_w}x{win_h}+{x}+{y}")

        min_w = int(min(600, logical_w * 0.5) * scale)
        min_h = int(min(440, logical_h * 0.5) * scale)
        self.root.minsize(max(420, min_w), max(320, min_h))
        self.root.title(f"AutoScroll {APP_VERSION}")

        res_name, default_vw, default_vh = detect_default_resolution(root)
        self._default_res_name = res_name
        self._default_vw = default_vw
        self._default_vh = default_vh

        self.log_queue = LogQueue()
        self.stop_event = threading.Event()
        self.login_done_event = threading.Event()

        self.worker: Optional[threading.Thread] = None
        self.login_worker: Optional[threading.Thread] = None
        self._current_worker: Optional[ScrollWorker] = None
        self._handled_finish = False
        self._running = False
        self._logging_in = False
        self._quitting = False
        self._adv_expanded = False
        self._tooltips: list[ToolTip] = []

        self._build_ui()
        self._apply_config_mode()
        self._on_resolution_change()
        self._poll_queue()

    def _find_paned(self):
        try:
            for child in self.root.winfo_children():
                if isinstance(child, ttk.PanedWindow):
                    return child
        except Exception:
            pass
        return None

    def _build_ui(self) -> None:
        top = ttk.Frame(self.root, padding=(12, 6, 12, 4))
        self.status_var = tk.StringVar(value="就绪")
        ttk.Label(top, textvariable=self.status_var, style="Status.TLabel").pack(side="left")
        ttk.Label(top, text=f"  {APP_VERSION}", style="Hint.TLabel").pack(side="left")

        body = ttk.PanedWindow(self.root, orient="horizontal")

        left_container = ttk.Frame(body, padding=(0, 0, 4, 0))
        body.add(left_container, weight=3)

        self.left_canvas = tk.Canvas(left_container, bg="#F3F3F3", highlightthickness=0)
        self.left_vscroll = ttk.Scrollbar(left_container, orient="vertical", command=self.left_canvas.yview)
        self.left_canvas.configure(yscrollcommand=self.left_vscroll.set)

        self.left_canvas.pack(side="left", fill="both", expand=True)

        left = ttk.Frame(self.left_canvas)
        self.left_window_id = self.left_canvas.create_window((0, 0), window=left, anchor="nw")
        self.left_frame = left

        def _on_left_configure(event):
            self.left_canvas.configure(scrollregion=self.left_canvas.bbox("all"))
            self._update_left_scrollbar()

        def _on_canvas_configure(event):
            self.left_canvas.itemconfigure(self.left_window_id, width=event.width)

        left.bind("<Configure>", _on_left_configure)
        self.left_canvas.bind("<Configure>", _on_canvas_configure)

        self._build_left(left)
        self._bind_left_mousewheel(left)

        right = ttk.Frame(body, padding=(4, 0, 0, 0))
        body.add(right, weight=2)
        self._build_log(right)

        bottom = ttk.Frame(self.root, padding=(12, 6, 12, 10))
        self.start_btn = ttk.Button(bottom, text="▶ 开始", style="Accent.TButton", command=self.start_run)
        self.start_btn.pack(side="left", padx=(0, 4))
        self.stop_btn = ttk.Button(bottom, text="■ 停止", command=self.stop_run, state="disabled")
        self.stop_btn.pack(side="left", padx=4)
        self.login_btn = ttk.Button(bottom, text="🔑 打开登录页", command=self.start_login)
        self.login_btn.pack(side="left", padx=4)
        self.login_done_btn = ttk.Button(bottom, text="✓ 我已登录", command=self.on_login_done, state="disabled")
        self.login_done_btn.pack(side="left", padx=4)
        ttk.Button(bottom, text="退出", command=self.on_quit).pack(side="right")

        bottom.pack(side="bottom", fill="x")
        top.pack(side="top", fill="x")
        body.pack(side="top", fill="both", expand=True, padx=10, pady=4)

        self.root.after(50, self._init_pane_split)

    def _init_pane_split(self):
        try:
            total_w = self.root.winfo_width()
            target = int(max(200, (total_w - 28) * 0.6))
            self.root.update_idletasks()
            paned = self._find_paned()
            if paned and hasattr(paned, "sashpos"):
                paned.sashpos(0, target)
        except Exception:
            pass

    def _bind_left_mousewheel(self, widget):
        def _on_mousewheel(event):
            if not self.left_vscroll.winfo_ismapped():
                return
            delta = event.delta
            if delta:
                self.left_canvas.yview_scroll(int(-delta / 120), "units")

        def _on_combobox_wheel(event):
            return "break"

        def _walk(w):
            cls = w.winfo_class()
            if cls == "TCombobox":
                w.bind("<MouseWheel>", _on_combobox_wheel)
            else:
                w.bind("<MouseWheel>", _on_mousewheel)
            for child in w.winfo_children():
                _walk(child)

        _walk(widget)

    def _update_left_scrollbar(self):
        try:
            self.left_canvas.update_idletasks()
            bbox = self.left_canvas.bbox("all")
            if not bbox:
                self.left_vscroll.pack_forget()
                return
            content_h = bbox[3] - bbox[1]
            canvas_h = self.left_canvas.winfo_height()
            if content_h > canvas_h + 2:
                self.left_vscroll.pack(side="right", fill="y", before=self.left_canvas)
            else:
                self.left_vscroll.pack_forget()
        except Exception:
            pass

    def _build_left(self, parent: ttk.Frame) -> None:
        target = ttk.LabelFrame(parent, text="目标", padding=6)
        target.pack(fill="x", pady=3)
        ttk.Label(target, text="网址:").grid(row=0, column=0, sticky="w")
        self.url_entry = PlaceholderEntry(
            target,
            DEFAULT_URL,
            font=UI_FONT,
            relief="solid",
            bd=1,
            highlightthickness=0,
            insertbackground="#1F1F1F"
        )
        self.url_entry.grid(row=0, column=1, sticky="ew", padx=4, ipady=2)
        target.columnconfigure(1, weight=1)

        ttk.Label(target, text="配置文件:").grid(row=1, column=0, sticky="w", pady=(5, 0))
        self.config_var = tk.StringVar()
        ttk.Entry(target, textvariable=self.config_var).grid(row=1, column=1, sticky="ew", padx=4, pady=(5, 0))
        ttk.Button(target, text="浏览…", command=self._browse_config).grid(row=1, column=2, pady=(5, 0))
        ttk.Label(target, text="填写配置文件后按多任务执行，忽略网址和界面参数",
                  style="Hint.TLabel").grid(row=2, column=0, columnspan=3, sticky="w", pady=(3, 0))

        scroll = ttk.LabelFrame(parent, text="滚动参数", padding=6)
        scroll.pack(fill="x", pady=3)

        config_bar = ttk.Frame(scroll)
        config_bar.pack(fill="x")
        ttk.Label(config_bar, text="配置:").pack(side="left")
        self.config_mode_var = tk.StringVar(value="默认配置")
        self.config_mode_cmb = ttk.Combobox(
            config_bar, textvariable=self.config_mode_var,
            values=["默认配置", "自定义配置"], state="readonly", width=12
        )
        self.config_mode_cmb.pack(side="left", padx=4)
        self.config_mode_cmb.bind("<<ComboboxSelected>>", self._on_config_mode_change)

        self.scroll_fields = ttk.Frame(scroll)

        ttk.Label(self.scroll_fields, text="滚动模式:").grid(row=0, column=0, sticky="w")
        self.mode_var = tk.StringVar(value="单向循环")
        self.mode_cmb = ttk.Combobox(
            self.scroll_fields, textvariable=self.mode_var,
            values=["单向循环", "乒乓模式"], state="readonly", width=12
        )
        self.mode_cmb.grid(row=0, column=1, sticky="w", padx=4)

        ttk.Label(self.scroll_fields, text="步长:").grid(row=1, column=0, sticky="w", pady=2)
        self.step_var = tk.IntVar(value=150)
        self.step_entry = ttk.Entry(self.scroll_fields, textvariable=self.step_var, width=8)
        self.step_entry.grid(row=1, column=1, sticky="w", padx=4)
        ttk.Label(self.scroll_fields, text="步长抖动:").grid(row=1, column=2, sticky="w", padx=4)
        self.step_jitter_var = tk.DoubleVar(value=0.28)
        self.step_jitter_entry = ttk.Entry(self.scroll_fields, textvariable=self.step_jitter_var, width=7)
        self.step_jitter_entry.grid(row=1, column=3, sticky="w")

        ttk.Label(self.scroll_fields, text="间隔(秒):").grid(row=2, column=0, sticky="w", pady=2)
        self.pause_var = tk.DoubleVar(value=7.5)
        self.pause_entry = ttk.Entry(self.scroll_fields, textvariable=self.pause_var, width=8)
        self.pause_entry.grid(row=2, column=1, sticky="w", padx=4)
        ttk.Label(self.scroll_fields, text="间隔抖动:").grid(row=2, column=2, sticky="w", padx=4)
        self.pause_jitter_var = tk.DoubleVar(value=0.32)
        self.pause_jitter_entry = ttk.Entry(self.scroll_fields, textvariable=self.pause_jitter_var, width=7)
        self.pause_jitter_entry.grid(row=2, column=3, sticky="w")

        self.smooth_var = tk.BooleanVar(value=True)
        self.smooth_chk = ttk.Checkbutton(
            self.scroll_fields, text="平滑滚动", variable=self.smooth_var, style=CHECK_STYLE)
        self.smooth_chk.grid(row=3, column=0, columnspan=2, sticky="w", pady=(4, 0))

        hang = ttk.LabelFrame(parent, text="挂机", padding=6)
        hang.pack(fill="x", pady=3)

        ttk.Label(hang, text="循环次数:").grid(row=0, column=0, sticky="w", pady=2)
        loops_box = ttk.Frame(hang)
        loops_box.grid(row=0, column=1, columnspan=2, sticky="w", padx=4, pady=2)
        self.loops_var = tk.IntVar(value=-1)
        self.loops_entry = ttk.Entry(loops_box, textvariable=self.loops_var, width=8)
        self.loops_entry.pack(side="left")
        ttk.Label(loops_box, text="（-1=不限）", style="Hint.TLabel").pack(side="left", padx=(4, 0))

        ttk.Label(hang, text="挂机时长(小时):").grid(row=1, column=0, sticky="w", pady=2)
        self.hours_var = tk.StringVar(value="-1")
        ttk.Entry(hang, textvariable=self.hours_var, width=8).grid(row=1, column=1, sticky="w", padx=4)
        ttk.Label(hang, text="（-1=不限）", style="Hint.TLabel").grid(row=1, column=2, sticky="w")

        self.auto_shutdown_var = tk.BooleanVar(value=False)
        self.auto_shutdown_chk = ttk.Checkbutton(
            hang, text="完成或出错后自动关机", variable=self.auto_shutdown_var,
            style=CHECK_STYLE
        )
        self.auto_shutdown_chk.grid(row=2, column=0, columnspan=3, sticky="w", pady=(4, 0))

        other = ttk.LabelFrame(parent, text="其他", padding=6)
        other.pack(fill="x", pady=3)

        self.human_var = tk.BooleanVar(value=True)
        self.human_chk = ttk.Checkbutton(
            other, text="模拟真人行为", variable=self.human_var,
            style=CHECK_STYLE
        )
        self.human_chk.grid(row=0, column=0, sticky="w", pady=1)

        self.anti_bg_var = tk.BooleanVar(value=False)
        self.anti_bg_chk = ttk.Checkbutton(
            other, text="伪装页面可见性", variable=self.anti_bg_var,
            command=self._on_anti_bg_toggle, style=CHECK_STYLE
        )
        self.anti_bg_chk.grid(row=1, column=0, sticky="w", pady=1)

        self.hide_window_var = tk.BooleanVar(value=False)
        self.hide_window_chk = ttk.Checkbutton(
            other, text="隐藏挂机窗口", variable=self.hide_window_var,
            style=CHECK_STYLE
        )
        self.hide_window_chk.grid(row=2, column=0, sticky="w", pady=1)

        self.networkidle_var = tk.BooleanVar(value=False)
        self.networkidle_chk = ttk.Checkbutton(
            other, text="网络延迟模式", variable=self.networkidle_var,
            style=CHECK_STYLE
        )
        self.networkidle_chk.grid(row=3, column=0, sticky="w", pady=1)

        self._tooltips.append(ToolTip(
            self.human_chk,
            "随机增加额外停顿，并偶尔小幅回看，使滚动更接近真实阅读节奏。"
        ))
        self._tooltips.append(ToolTip(
            self.anti_bg_chk,
            "重写页面可见性与焦点状态、屏蔽 visibilitychange/blur 事件，降低后台暂停或检测影响。"
        ))
        self._tooltips.append(ToolTip(
            self.hide_window_chk,
            "将自动打开的浏览器窗口移到屏幕外运行，不占用前台桌面。"
        ))
        self._tooltips.append(ToolTip(
            self.networkidle_chk,
            "页面打开或加载新内容后，等待网络请求稳定；若持续有请求，超时后自动继续。"
        ))

        adv = ttk.LabelFrame(parent, text="高级", padding=6)
        adv.pack(fill="x", pady=3)

        self.adv_toggle_label = tk.Label(
            adv, text="▸ 展开高级设置", fg="#0067C0", bg="#F3F3F3",
            font=UI_FONT_BOLD, cursor="hand2"
        )
        self.adv_toggle_label.pack(anchor="w")
        self.adv_toggle_label.bind("<Button-1>", lambda e: self._toggle_adv())
        self.adv_toggle_label.bind("<Enter>", lambda e: self.adv_toggle_label.config(fg="#005A9E"))
        self.adv_toggle_label.bind("<Leave>", lambda e: self.adv_toggle_label.config(fg="#0067C0"))

        self.adv_body = ttk.Frame(adv)

        ttk.Label(self.adv_body, text="加载等待(秒):").grid(row=0, column=0, sticky="w")
        self.load_wait_var = tk.DoubleVar(value=4.0)
        self.load_wait_entry = ttk.Entry(self.adv_body, textvariable=self.load_wait_var, width=6)
        self.load_wait_entry.grid(row=0, column=1, sticky="w", padx=4)

        ttk.Label(self.adv_body, text="浏览器窗口分辨率:").grid(row=1, column=0, sticky="w", pady=2)
        self.res_cmb_var = tk.StringVar(value=self._default_res_name)
        self.res_cmb = ttk.Combobox(
            self.adv_body,
            textvariable=self.res_cmb_var,
            values=RESOLUTION_PRESETS + ["自定义"],
            state="readonly",
            width=12,
        )
        self.res_cmb.grid(row=1, column=1, sticky="w", padx=4)
        self.res_cmb.bind("<<ComboboxSelected>>", self._on_resolution_change)

        self.vw_var = tk.IntVar(value=self._default_vw)
        self.vw_entry = ttk.Entry(self.adv_body, textvariable=self.vw_var, width=6)
        self.vw_entry.grid(row=2, column=1, sticky="w", padx=4, pady=2)
        ttk.Label(self.adv_body, text="×").grid(row=2, column=2)
        self.vh_var = tk.IntVar(value=self._default_vh)
        self.vh_entry = ttk.Entry(self.adv_body, textvariable=self.vh_var, width=6)
        self.vh_entry.grid(row=2, column=3, sticky="w")

        self.state_label = ttk.Label(self.adv_body, text="登录态文件:")
        self.state_label.grid(row=3, column=0, sticky="w", pady=2)
        self.state_var = tk.StringVar(value="storage_state.json")
        self.state_entry = ttk.Entry(self.adv_body, textvariable=self.state_var)
        self.state_entry.grid(row=3, column=1, columnspan=3, sticky="ew", padx=4)

        self.selector_label = ttk.Label(self.adv_body, text="滚动容器选择器:")
        self.selector_label.grid(row=4, column=0, sticky="w", pady=2)
        self.selector_var = tk.StringVar()
        self.selector_entry = ttk.Entry(self.adv_body, textvariable=self.selector_var)
        self.selector_entry.grid(row=4, column=1, columnspan=3, sticky="ew", padx=4)
        self.adv_body.columnconfigure(3, weight=1)

        tip_state = "保存/读取登录 Cookie 的文件路径，用于免重复登录。"
        tip_selector = "手动指定需要滚动的 CSS 选择器；留空则由程序自动探测。"
        self._tooltips.append(ToolTip(self.state_label, tip_state))
        self._tooltips.append(ToolTip(self.state_entry, tip_state))
        self._tooltips.append(ToolTip(self.selector_label, tip_selector))
        self._tooltips.append(ToolTip(self.selector_entry, tip_selector))

    def _on_resolution_change(self, event=None):
        val = self.res_cmb_var.get()
        if val == "自定义":
            self.vw_entry.config(state="normal")
            self.vh_entry.config(state="normal")
        else:
            try:
                w, h = val.replace("×", "x").split("x")
                self.vw_var.set(int(w))
                self.vh_var.set(int(h))
            except Exception:
                pass
            self.vw_entry.config(state="disabled")
            self.vh_entry.config(state="disabled")

    def _build_log(self, parent: ttk.Frame) -> None:
        ttk.Label(parent, text="运行日志", style="Status.TLabel").pack(anchor="w", pady=(0, 2))
        self.log_text = scrolledtext.ScrolledText(
            parent, wrap="word", height=16, state="disabled",
            font=("Consolas", 9),
            bg="#FFFFFF", fg="#1F1F1F",
            relief="flat", bd=0,
            highlightthickness=1,
            highlightbackground="#D6D6D6",
            highlightcolor="#0067C0",
            padx=6, pady=4
        )
        self.log_text.tag_config("info", foreground="#1F1F1F")
        self.log_text.tag_config("user", foreground="#107C10")
        self.log_text.tag_config("auto", foreground="#B26A00")
        self.log_text.tag_config("error", foreground="#C42B1C")
        self.log_text.tag_config("end", foreground="#C42B1C")
        self.log_text.pack(fill="both", expand=True, pady=2)

    def _on_anti_bg_toggle(self):
        if self.anti_bg_var.get():
            self.log_queue.put("用户操作：开启伪装页面可见性", "user")
            messagebox.showwarning("警告", ANTI_BG_WARNING)

    def _toggle_adv(self):
        self._adv_expanded = not self._adv_expanded
        if self._adv_expanded:
            self.adv_body.pack(fill="x", pady=(4, 0))
            self.adv_toggle_label.config(text="▾ 收起高级设置")
        else:
            self.adv_body.pack_forget()
            self.adv_toggle_label.config(text="▸ 展开高级设置")
        self.left_frame.update_idletasks()
        self.left_canvas.configure(scrollregion=self.left_canvas.bbox("all"))
        self._update_left_scrollbar()

    def _on_config_mode_change(self, event=None):
        self._apply_config_mode()

    def _apply_config_mode(self):
        paned = self._find_paned()
        pos_before = None
        if paned is not None and hasattr(paned, "sashpos"):
            try:
                pos_before = paned.sashpos(0)
            except Exception:
                pass

        default = (self.config_mode_var.get() == "默认配置")
        if default:
            self.mode_var.set(MODE_DISPLAY[DEFAULT_PARAMS["mode"]])
            self.step_var.set(DEFAULT_PARAMS["step"])
            self.step_jitter_var.set(DEFAULT_PARAMS["step_jitter"])
            self.pause_var.set(DEFAULT_PARAMS["pause"])
            self.pause_jitter_var.set(DEFAULT_PARAMS["pause_jitter"])
            self.smooth_var.set(DEFAULT_PARAMS["smooth"])
            self.scroll_fields.pack_forget()
        else:
            self.scroll_fields.pack(fill="x", pady=(4, 0))

        self.left_frame.update_idletasks()
        self.left_canvas.configure(scrollregion=self.left_canvas.bbox("all"))

        if pos_before is not None:
            try:
                self.root.after(10, lambda p=paned, pos=pos_before: p.sashpos(0, pos))
            except Exception:
                pass

        self._update_left_scrollbar()

    def _parse_hours(self) -> float:
        raw = str(self.hours_var.get()).strip()
        try:
            return float(raw)
        except Exception:
            return -1.0

    def _collect_params(self) -> dict:
        default = (self.config_mode_var.get() == "默认配置")
        params = {
            "url": self.url_entry.get_value(),
            "state": self.state_var.get(),
            "duration_hours": self._parse_hours(),
            "loops": int(self.loops_var.get()),
            "auto_shutdown": bool(self.auto_shutdown_var.get()),
            "human_like": bool(self.human_var.get()),
            "anti_bg_detect": bool(self.anti_bg_var.get()),
            "window": "offscreen" if self.hide_window_var.get() else "visible",
            "selector": self.selector_var.get().strip() or None,
            "no_auto_selector": False,
            "load_wait": float(self.load_wait_var.get()),
            "networkidle": bool(self.networkidle_var.get()),
            "no_focus_emulation": False,
            "viewport_width": int(self.vw_var.get()),
            "viewport_height": int(self.vh_var.get()),
            "device_scale_factor": APP_DPI_SCALE,
            "block_media": False,
            "login": False,
        }
        if default:
            for k in ("mode", "step", "step_jitter", "pause", "pause_jitter", "smooth"):
                params[k] = DEFAULT_PARAMS[k]
        else:
            params.update({
                "mode": normalize_mode(self.mode_var.get()),
                "step": int(self.step_var.get()),
                "step_jitter": float(self.step_jitter_var.get()),
                "pause": float(self.pause_var.get()),
                "pause_jitter": float(self.pause_jitter_var.get()),
                "smooth": bool(self.smooth_var.get()),
            })
        return params

    def _merge_task(self, task: dict, defaults: dict) -> dict:
        task = normalize_task_dict(task)
        defaults = normalize_task_dict(defaults)

        def pick(key, fallback):
            if key in task and task[key] is not None:
                return task[key]
            if key in defaults and defaults[key] is not None:
                return defaults[key]
            return fallback

        auto_default = bool(self.auto_shutdown_var.get())
        auto_val = pick("auto_shutdown", None)
        if auto_val is None:
            ta = pick("timeout_action", None)
            es = pick("error_shutdown", None)
            if ta == "shutdown" or es is True:
                auto_val = True
            else:
                auto_val = auto_default

        human_default = bool(self.human_var.get())
        anti_bg_default = bool(self.anti_bg_var.get())
        window_default = "offscreen" if self.hide_window_var.get() else "visible"

        raw_dh = pick("duration_hours", self.hours_var.get())
        try:
            duration_hours = float(raw_dh)
        except Exception:
            duration_hours = -1.0

        return {
            "url": task.get("url"),
            "mode": normalize_mode(pick("mode", DEFAULT_PARAMS["mode"])),
            "step": int(pick("step", DEFAULT_PARAMS["step"])),
            "step_jitter": float(pick("step_jitter", DEFAULT_PARAMS["step_jitter"])),
            "pause": float(pick("pause", DEFAULT_PARAMS["pause"])),
            "pause_jitter": float(pick("pause_jitter", DEFAULT_PARAMS["pause_jitter"])),
            "loops": int(pick("loops", int(self.loops_var.get()))),
            "smooth": bool(pick("smooth", DEFAULT_PARAMS["smooth"])),
            "selector": pick("selector", self.selector_var.get().strip() or None),
            "no_auto_selector": bool(pick("no_auto_selector", False)),
            "load_wait": float(pick("load_wait", float(self.load_wait_var.get()))),
            "networkidle": bool(pick("networkidle", bool(self.networkidle_var.get()))),
            "no_focus_emulation": bool(pick("no_focus_emulation", False)),
            "viewport_width": int(pick("viewport_width", int(self.vw_var.get()))),
            "viewport_height": int(pick("viewport_height", int(self.vh_var.get()))),
            "device_scale_factor": float(pick("device_scale_factor", APP_DPI_SCALE)),
            "window": WINDOW_MAP.get(pick("window", window_default), window_default),
            "state": pick("state", self.state_var.get()),
            "login": False,
            "block_media": False,
            "duration_hours": duration_hours,
            "auto_shutdown": bool(auto_val),
            "human_like": bool(pick("human_like", human_default)),
            "anti_bg_detect": bool(pick("anti_bg_detect", anti_bg_default)),
        }

    def _browse_config(self):
        path = filedialog.askopenfilename(
            title="选择配置文件",
            filetypes=[("YAML/JSON", "*.yaml *.yml *.json"), ("所有文件", "*.*")],
        )
        if path:
            self.config_var.set(path)

    def start_run(self):
        if self._is_busy():
            messagebox.showwarning("提示", "已有任务在运行")
            return
        self.log_queue.put("用户操作：点击开始", "user")
        config_path = self.config_var.get().strip()
        if config_path:
            self._start_config_mode(config_path)
        else:
            params = self._collect_params()
            if not params["url"]:
                messagebox.showerror("错误", "请填写网址，或指定配置文件")
                return
            self._launch_worker([params])

    def _start_config_mode(self, path: str):
        try:
            cfg = load_config(path)
        except Exception as e:
            messagebox.showerror("错误", f"读取配置失败：{e}")
            self.log_queue.put(f"读取配置失败：{e}", "error")
            return
        defaults = cfg.get("defaults", {}) or {}
        raw_tasks = cfg.get("tasks", []) or []
        if not raw_tasks:
            messagebox.showerror("错误", "配置文件里没有 tasks")
            return
        tasks = []
        for task in raw_tasks:
            params = self._merge_task(task, defaults)
            if params.get("url"):
                tasks.append(params)
        if not tasks:
            messagebox.showerror("错误", "配置文件中没有有效任务")
            return
        self._launch_worker(tasks)

    def _launch_worker(self, tasks: list[dict]):
        self.stop_event.clear()
        self._handled_finish = False
        worker = ScrollWorker(tasks, self.log_queue, self.stop_event)
        self._current_worker = worker
        self.worker = threading.Thread(target=worker.run, daemon=True)
        self.worker.start()
        self._running = True
        self._refresh_buttons()
        self.status_var.set("运行中…")

    def stop_run(self):
        if self._running:
            self.log_queue.put("用户操作：点击停止", "user")
            if self._current_worker and self._current_worker.finished_reason in ("normal",):
                self._current_worker.finished_reason = "stopped"
            self.stop_event.set()
            self.status_var.set("正在停止…")

    def start_login(self):
        url = self.url_entry.get_value()
        if not url:
            messagebox.showerror("错误", "请先填写网址")
            return
        if self._logging_in:
            messagebox.showinfo("提示", "登录流程已在进行中")
            return
        if self._running:
            messagebox.showinfo("提示", "请先停止当前运行任务")
            return

        self.log_queue.put("用户操作：打开登录页", "user")
        self.login_done_event.clear()
        worker = LoginWorker(url, self.state_var.get(), self.log_queue, self.login_done_event)
        self.login_worker = threading.Thread(target=worker.run, daemon=True)
        self.login_worker.start()
        self._logging_in = True
        self._refresh_buttons()
        self.status_var.set("请在浏览器中完成登录")

    def on_login_done(self):
        self.log_queue.put("用户操作：确认我已登录", "user")
        self.login_done_event.set()

    def on_quit(self):
        if self._is_busy():
            if not messagebox.askyesno("确认", "任务还在运行，确定退出？"):
                return
            if self._current_worker and self._current_worker.finished_reason in ("normal",):
                self._current_worker.finished_reason = "stopped"
            self.stop_event.set()
            self.login_done_event.set()
        self._quitting = True
        self.status_var.set("正在退出…")
        self._wait_and_destroy()

    def _wait_and_destroy(self):
        still_alive = False
        if self.worker and self.worker.is_alive():
            still_alive = True
        if self.login_worker and self.login_worker.is_alive():
            still_alive = True
        if still_alive:
            self.root.after(150, self._wait_and_destroy)
        else:
            self.root.destroy()

    def _is_busy(self):
        return self._running or self._logging_in

    def _refresh_buttons(self):
        busy = self._is_busy()
        self.start_btn.config(state="disabled" if busy else "normal")
        self.login_btn.config(state="disabled" if busy else "normal")
        self.stop_btn.config(state="normal" if self._running else "disabled")
        self.login_done_btn.config(state="normal" if self._logging_in else "disabled")

    def _after_worker_finish(self):
        w = self._current_worker
        if not w:
            return
        reason = w.finished_reason
        if reason == "timeout":
            self.log_queue.put("挂机结束：已达到设定挂机时长", "end")
            if w.auto_shutdown:
                self._do_shutdown("任务完成或出错，60秒后自动关机")
            else:
                messagebox.showinfo("挂机结束", "已达到设定挂机时长，任务已停止。")
        elif reason == "completed":
            self.log_queue.put("任务完成", "end")
            if w.auto_shutdown:
                self._do_shutdown("任务完成或出错，60秒后自动关机")
            else:
                messagebox.showinfo("任务完成", "任务已正常完成。")
        elif reason == "error":
            self.log_queue.put("任务因出错结束", "error")
            if w.auto_shutdown:
                self._do_shutdown("任务完成或出错，60秒后自动关机")
        elif reason == "stopped":
            self.log_queue.put("任务已手动停止", "end")

    def _do_shutdown(self, msg: str):
        self.log_queue.put("执行自动关机：" + msg, "auto")
        try:
            subprocess.Popen('shutdown /s /t 60 /c "AutoScroll shutdown scheduled"', shell=True)
            self.log_queue.put("已提交关机指令，60 秒后关机；如需取消请执行 shutdown /a", "auto")
        except Exception as e:
            self.log_queue.put(f"关机指令失败：{e}", "error")

    def _poll_queue(self):
        try:
            for ts, msg, tag in self.log_queue.drain():
                line = f"[{ts}] {msg}\n"
                self.log_text.config(state="normal")
                self.log_text.insert("end", line, tag)
                self.log_text.see("end")
                self.log_text.config(state="disabled")

            if self._running and self.worker and not self.worker.is_alive():
                self._running = False
                self._refresh_buttons()
                self.status_var.set("就绪")
                self.log_queue.put("任务线程已结束", "end")
                if not self._handled_finish:
                    self._handled_finish = True
                    self._after_worker_finish()

            if self._logging_in and self.login_worker and not self.login_worker.is_alive():
                self._logging_in = False
                self._refresh_buttons()
                self.status_var.set("就绪")
        except Exception as e:
            print(f"poll error: {e}", file=sys.stderr)
        finally:
            if not self._quitting:
                self.root.after(100, self._poll_queue)


def main():
    root = tk.Tk()
    setup_theme(root)
    App(root)
    root.mainloop()


if __name__ == "__main__":
    main()