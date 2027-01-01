#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
浏览器滚动、自动登录、异常分级与状态机
"""

from __future__ import annotations

import random
import threading
import time
from typing import Optional

from playwright.sync_api import sync_playwright

from browser_setup import launch_system_browser
from config_model import (
    MAX_CONSECUTIVE_ERRORS,
    RunState,
    TaskConfig,
    CaptchaRequiredError,
    FatalError,
    LoginExpiredError,
    RecoverableError,
    build_chrome_args,
    fmt_seconds,
    jitter,
    jitter_int,
    normalize_mode,
    resolve_app_path,
)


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


class ScrollWorker:
    def __init__(self, tasks: list[TaskConfig], log, stop_event: threading.Event, dpi_scale: float = 1.0):
        self.tasks = tasks
        self.log = log
        self.stop_event = stop_event
        self.dpi_scale = dpi_scale
        self.browser = None
        first = tasks[0]
        self.duration_hours = first.duration_hours
        self.auto_shutdown = first.auto_shutdown
        self.state = RunState.IDLE
        self.consecutive_errors = 0
        self._timeout_logged = False
        self._start_time = time.monotonic()
        self._human_count = 0
        self._next_extra_stop = random.randint(10, 20)
        self._task_index = 0
        self._task_total = len(tasks)
        self.current_loops = 0
        self.load_more_count = 0
        self.current_url = ""
        self._last_login_check = 0.0
        self._last_reload = time.monotonic()
        self._reload_interval = random.uniform(2 * 3600, 4 * 3600)
        self._last_activity = time.monotonic()
        self._page_crashed = False
        self._browser_disconnected = False
        self._offscreen_checked = False
        self._reload_count = 0
        self._active_page = None
        self._auto_login_attempts = 0

    def status_text(self) -> str:
        elapsed = time.monotonic() - self._start_time
        remain = self._time_left()
        rem_text = fmt_seconds(remain) if remain is not None else "不限"
        return (
            f"运行中  已运行 {fmt_seconds(elapsed)} | 剩余 {rem_text} | "
            f"任务 {self._task_index}/{self._task_total} | 循环 {self.current_loops} | "
            f"加载更多 {self.load_more_count}"
        )

    def _time_left(self) -> Optional[float]:
        if self.duration_hours <= 0:
            return None
        return self.duration_hours * 3600.0 - (time.monotonic() - self._start_time)

    def _check_timeout(self) -> bool:
        remain = self._time_left()
        if remain is not None and remain <= 0:
            if self.state == RunState.RUNNING:
                self.state = RunState.TIMEOUT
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

    def _human_pause(self, task: TaskConfig) -> bool:
        if not task.human_like:
            return False
        self._human_count += 1
        if self._human_count >= self._next_extra_stop:
            self._human_count = 0
            self._next_extra_stop = random.randint(10, 20)
            wait = random.uniform(3.0, 8.0)
            self.log.put(f"随机行为：额外停顿 {wait:.1f} 秒", "auto")
            return self._wait_with_timeout(wait)
        return False

    def _human_after_scroll(self, page, frame, is_page, selector, delta, task, cdp) -> bool:
        if not task.human_like:
            return False
        if self._human_pause(task):
            return True
        if delta > 0 and random.random() < 0.05:
            back = random.randint(50, 100)
            self.log.put(f"随机行为：回看 {back} 像素", "auto")
            self._scroll_target_robust(page, frame, is_page, selector, -back, task, cdp)
            return self._wait_with_timeout(random.uniform(0.5, 1.5))
        return False

    def run(self) -> None:
        self.state = RunState.RUNNING
        self._start_time = time.monotonic()
        try:
            with sync_playwright() as p:
                try:
                    self._run_all(p)
                finally:
                    self._close_browser()
        except Exception as e:
            if self.state == RunState.RUNNING:
                self.state = RunState.ERROR
            self.log.put_exc(f"运行出错：{e}", "error")
        finally:
            if self.state == RunState.RUNNING:
                self.state = RunState.STOPPED if self.stop_event.is_set() else RunState.COMPLETED

    def _close_browser(self) -> None:
        try:
            if self._active_page:
                try:
                    self._active_page.close()
                except Exception as e:
                    self.log.put(f"关闭页面失败：{e}", "auto")
        except Exception:
            pass
        try:
            if self.browser:
                self.browser.close()
        except Exception as e:
            self.log.put(f"关闭浏览器失败：{e}", "auto")

    def _run_all(self, p) -> None:
        first = self.tasks[0]
        try:
            self.browser, _channel = launch_system_browser(
                p, build_chrome_args(first.window, first.viewport_width, first.viewport_height), self.log.put
            )
        except Exception as e:
            self.state = RunState.ERROR
            self.log.put_exc(f"启动浏览器失败：{e}", "error")
            if self.auto_shutdown:
                self.stop_event.set()
            return
        try:
            self.browser.on("disconnected", lambda: setattr(self, "_browser_disconnected", True))
        except Exception as e:
            self.log.put(f"注册浏览器断开事件失败：{e}", "auto")
        for i, task in enumerate(self.tasks, 1):
            if self.stop_event.is_set():
                break
            self._task_index = i
            self.current_url = task.url
            self.current_loops = 0
            self.load_more_count = 0
            self._offscreen_checked = False
            self._last_reload = time.monotonic()
            self._reload_interval = random.uniform(2 * 3600, 4 * 3600)
            self._auto_login_attempts = 0
            if len(self.tasks) > 1:
                self.log.put(f"===== 任务 {i}/{len(self.tasks)}：{task.url} =====", "auto")
            try:
                self._run_one_task(task)
            except LoginExpiredError as e:
                self.state = RunState.LOGIN_EXPIRED
                self.log.put(f"登录态失效：{e}", "error")
                self.stop_event.set()
                break
            except CaptchaRequiredError as e:
                self.state = RunState.CAPTCHA
                self.log.put(f"检测到验证码/滑块，请手动处理后重新开始：{e}", "error")
                self.stop_event.set()
                break
            except FatalError as e:
                self.state = RunState.ERROR
                self.log.put_exc(f"致命错误：{e}", "error")
                self.stop_event.set()
                break
            except RecoverableError as e:
                self.consecutive_errors += 1
                self.log.put_exc(f"可恢复错误：{e}", "error")
                if self.consecutive_errors >= MAX_CONSECUTIVE_ERRORS:
                    self.state = RunState.ERROR
                    self.stop_event.set()
                    self.log.put("连续出错次数过多，停止任务", "end")
                    break
                if self._wait_with_timeout(5.0):
                    break
                continue
            except Exception as e:
                self.state = RunState.ERROR
                self.log.put_exc(f"未分类错误：{e}", "error")
                self.stop_event.set()
                break
            self.consecutive_errors = 0

    def _run_one_task(self, task: TaskConfig) -> None:
        attempts = 0
        while not self.stop_event.is_set() and attempts < 3:
            attempts += 1
            context = None
            page = None
            self._page_crashed = False
            try:
                context = self._create_context(task)
                page = context.new_page()
                self._active_page = page
                try:
                    page.on("crash", lambda: setattr(self, "_page_crashed", True))
                except Exception as e:
                    self.log.put(f"注册页面崩溃事件失败：{e}", "auto")
                self._run_page(page, task)
                self.consecutive_errors = 0
                return
            except (LoginExpiredError, CaptchaRequiredError, FatalError):
                raise
            except Exception as e:
                self.consecutive_errors += 1
                self.log.put_exc(f"任务执行失败（第 {attempts}/3 次）：{e}", "error")
                if self.consecutive_errors >= MAX_CONSECUTIVE_ERRORS:
                    raise RecoverableError(f"连续失败：{e}")
                if self.stop_event.is_set():
                    return
                self.log.put("将在 5 秒后重试当前任务", "auto")
                if self._wait_with_timeout(5.0):
                    return
            finally:
                try:
                    if page:
                        page.close()
                except Exception as e:
                    self.log.put(f"关闭页面失败：{e}", "auto")
                try:
                    if context:
                        context.close()
                except Exception as e:
                    self.log.put(f"关闭上下文失败：{e}", "auto")
                self._active_page = None
        if not self.stop_event.is_set():
            raise RecoverableError("当前任务连续重试失败")

    def _create_context(self, task: TaskConfig):
        vw = task.viewport_width
        vh = task.viewport_height
        kwargs = {
            "viewport": {"width": vw, "height": vh},
            "screen": {"width": vw, "height": vh},
        }
        dsf = task.device_scale_factor or self.dpi_scale or 1.0
        try:
            kwargs["device_scale_factor"] = max(1.0, min(2.5, float(dsf)))
        except Exception:
            pass
        state_path = resolve_app_path(task.state)
        if state_path.exists() and state_path.stat().st_size > 0:
            kwargs["storage_state"] = str(state_path)
            self.log.put(f"已加载登录态：{state_path}", "auto")
        return self.browser.new_context(**kwargs)

    def _is_chaoxing(self, url: str) -> bool:
        return "chaoxing.com" in (url or "").lower()

    def _apply_cdp_active(self, cdp, task: TaskConfig) -> None:
        if not cdp:
            return
        try:
            cdp.send("Emulation.setFocusEmulationEnabled", {"enabled": True})
        except Exception as e:
            self.log.put(f"焦点模拟不可用：{e}", "error")
        try:
            cdp.send("Page.setWebLifecycleState", {"state": "active"})
        except Exception as e:
            self.log.put(f"页面活跃状态模拟不可用：{e}", "error")

    def _wait_network_quiet(self, page, task: TaskConfig, label: str = "页面"):
        if not task.networkidle:
            return
        self.log.put(f"网络延迟模式：等待{label}网络请求稳定", "auto")
        try:
            page.wait_for_load_state("networkidle", timeout=4000)
            self.log.put(f"网络延迟模式：{label}网络已稳定", "auto")
        except Exception:
            self.log.put(f"网络延迟模式：{label}等待超时，继续", "auto")
        try:
            page.wait_for_timeout(300)
        except Exception:
            pass

    def _looks_like_login(self, page) -> bool:
        try:
            url = (page.url or "").lower()
        except Exception:
            url = ""
        if any(k in url for k in ("login", "passport", "signin", "auth")):
            return True
        for frame in page.frames:
            try:
                ok = frame.evaluate("""() => {
                    const pwd = document.querySelector('input[type="password"]');
                    if (pwd) {
                        const s = getComputedStyle(pwd);
                        if (s.display !== 'none' && s.visibility !== 'hidden' && pwd.offsetParent !== null) return true;
                    }
                    if (document.querySelector('#loginForm, .loginForm, [class*="login-box"]')) return true;
                    return false;
                }""")
                if ok:
                    return True
            except Exception:
                continue
        return False

    def _has_captcha(self, page) -> bool:
        for frame in page.frames:
            try:
                ok = frame.evaluate("""() => {
                    const t = document.body ? (document.body.innerText || '') : '';
                    if (t.includes('拖动滑块') || t.includes('请完成验证') || t.includes('验证码')) return true;
                    if (document.querySelector('.verify-slider, #captcha, .captcha, iframe[src*="captcha"]')) return true;
                    return false;
                }""")
                if ok:
                    return True
            except Exception:
                continue
        return False

    def _login_success(self, page) -> bool:
        try:
            url = (page.url or "").lower()
        except Exception:
            url = ""
        if any(k in url for k in ("login", "passport", "signin", "auth")):
            return False
        if self._looks_like_login(page):
            return False
        return True

    def _find_locator_in_frames(self, page, selectors, timeout=1500):
        for frame in page.frames:
            for sel in selectors:
                try:
                    loc = frame.locator(sel).first
                    loc.wait_for(state="visible", timeout=timeout)
                    return loc
                except Exception:
                    continue
        return None

    def _try_click_login_entry(self, page) -> bool:
        for frame in page.frames:
            for sel in ["a:has-text('登录')", "button:has-text('登录')", ".login-btn", "#loginBtn"]:
                try:
                    loc = frame.locator(sel).first
                    if loc.is_visible(timeout=400):
                        loc.click()
                        page.wait_for_timeout(800)
                        return True
                except Exception:
                    continue
        return False

    def _auto_login(self, page, task: TaskConfig) -> bool:
        if not task.account or not task.password:
            raise LoginExpiredError("未提供账号密码，且当前处于登录页")
        if self._auto_login_attempts >= 3:
            raise LoginExpiredError("自动登录尝试次数过多")
        self._auto_login_attempts += 1
        self.log.put("检测到登录页，尝试自动填写账号密码登录...", "auto")
        try:
            for label in ["text=手机号登录", "text=密码登录", "text=账号登录"]:
                loc = self._find_locator_in_frames(page, [label], timeout=500)
                if loc:
                    try:
                        loc.click()
                        page.wait_for_timeout(500)
                    except Exception:
                        pass
                    break

            account_loc = self._find_locator_in_frames(
                page,
                ["#phone", "input[name='uname']", "input[name='phone']",
                 "input[placeholder*='手机号']", "input[type='tel']", "#uname",
                 "input[name='username']", "input[placeholder*='账号']"],
                timeout=5000,
            )
            password_loc = self._find_locator_in_frames(
                page,
                ["#pwd", "input[name='password']", "input[type='password']",
                 "input[placeholder*='密码']"],
                timeout=3000,
            )
            if not account_loc or not password_loc:
                raise LoginExpiredError("未找到登录输入框")
            try:
                account_loc.click()
            except Exception:
                pass
            account_loc.fill(task.account)
            try:
                password_loc.click()
            except Exception:
                pass
            password_loc.fill(task.password)
            submit_loc = self._find_locator_in_frames(
                page,
                ["#loginBtn", "button:has-text('登录')", "a:has-text('登录')",
                 ".login-btn", "input[type='submit']", "button[type='submit']"],
                timeout=2000,
            )
            if submit_loc:
                submit_loc.click()
            else:
                password_loc.press("Enter")
            try:
                page.wait_for_timeout(3000)
            except Exception:
                pass

            if self._has_captcha(page):
                self.log.put("检测到验证码/滑块，请在浏览器窗口中完成验证（最多等待 180 秒）", "auto")
                try:
                    if task.window == "offscreen":
                        page.evaluate("() => window.moveTo(100, 100)")
                except Exception:
                    pass
                deadline = time.monotonic() + 180
                while time.monotonic() < deadline and not self.stop_event.is_set():
                    if self._check_timeout():
                        return False
                    if self._login_success(page):
                        break
                    try:
                        page.wait_for_timeout(2000)
                    except Exception:
                        pass
                if not self._login_success(page):
                    raise CaptchaRequiredError("验证码等待超时")

            deadline = time.monotonic() + 20
            while time.monotonic() < deadline and not self.stop_event.is_set():
                if self._check_timeout():
                    return False
                if self._login_success(page):
                    break
                try:
                    page.wait_for_timeout(1000)
                except Exception:
                    pass

            if not self._login_success(page):
                if self._has_captcha(page):
                    raise CaptchaRequiredError("仍存在验证码")
                raise LoginExpiredError("自动登录未成功")

            state_path = resolve_app_path(task.state)
            try:
                page.context.storage_state(path=str(state_path))
                self.log.put(f"自动登录成功，登录态已保存：{state_path}", "auto")
            except Exception as e:
                self.log.put(f"保存登录态失败：{e}", "error")
            return True
        except (LoginExpiredError, CaptchaRequiredError):
            raise
        except Exception as e:
            raise LoginExpiredError(f"自动登录异常：{e}")

    def _maybe_check_login(self, page, task: TaskConfig, force: bool = False) -> bool:
        now = time.monotonic()
        if not force and now - self._last_login_check < 60:
            return False
        self._last_login_check = now
        if self._looks_like_login(page):
            if task.account and task.password:
                self._auto_login(page, task)
                return True
            raise LoginExpiredError("登录态失效")
        if self._has_captcha(page):
            raise CaptchaRequiredError("检测到验证码/滑块")
        return False

    def _is_reading_like(self, page) -> bool:
        for f in page.frames:
            try:
                ok = f.evaluate("""() => {
                    if (document.querySelector('#cardview') ||
                        document.querySelector('#loadbutton')) return true;
                    if (document.body && document.body.id === 'outerBody') return true;
                    return false;
                }""")
                if ok:
                    return True
            except Exception:
                continue
        try:
            key = " ".join(((f.name or "") + " " + (f.url or "")).lower() for f in page.frames)
            if any(k in key for k in ("panview", "pdf", "ppt", "reader", "knowledge")):
                return True
        except Exception:
            pass
        return False

    def _check_offscreen(self, page, task: TaskConfig):
        if task.window != "offscreen" or self._offscreen_checked:
            return
        self._offscreen_checked = True
        try:
            info = page.evaluate("() => ({x: window.screenX, y: window.screenY})")
            x, y = info.get("x", 0), info.get("y", 0)
            if x > -10000 and y > -10000:
                self.log.put(f"隐藏挂机窗口提示：窗口位置 ({x},{y}) 可能仍在屏幕内，尝试移出", "auto")
                try:
                    page.evaluate("() => window.moveTo(-32000, -32000)")
                    page.wait_for_timeout(300)
                    info2 = page.evaluate("() => ({x: window.screenX, y: window.screenY})")
                    x2, y2 = info2.get("x", 0), info2.get("y", 0)
                    if x2 > -10000 and y2 > -10000:
                        self.log.put("隐藏挂机窗口失败：系统可能钳制了窗口位置，建议使用“可见”或手动最小化", "error")
                except Exception as e:
                    self.log.put(f"移出窗口失败：{e}", "auto")
        except Exception as e:
            self.log.put(f"检查隐藏窗口位置失败：{e}", "auto")

    def _goto_with_retry(self, page, url: str):
        last_err = None
        for i in range(1, 4):
            if self.stop_event.is_set() or self._check_timeout():
                return
            try:
                page.goto(url, wait_until="domcontentloaded", timeout=30000)
                return
            except Exception as e:
                last_err = e
                self.log.put_exc(f"打开页面失败（第 {i}/3 次）：{e}", "error")
                if self._wait_with_timeout(5.0):
                    return
        raise RecoverableError(f"打开页面失败：{last_err}")

    def _log_viewport_info(self, page):
        try:
            info = page.evaluate("""() => ({
                iw: window.innerWidth,
                ih: window.innerHeight,
                ow: window.outerWidth,
                oh: window.outerHeight,
                dpr: window.devicePixelRatio || 1
            })""")
            self.log.put(
                f"视口信息：inner={info.get('iw')}×{info.get('ih')}, "
                f"outer={info.get('ow')}×{info.get('oh')}, dpr={info.get('dpr')}",
                "auto",
            )
        except Exception as e:
            self.log.put(f"读取视口信息失败：{e}", "auto")

    def _run_page(self, page, task: TaskConfig) -> None:
        self._human_count = 0
        self._next_extra_stop = random.randint(10, 20)
        self._last_activity = time.monotonic()

        def _handle_dialog(dialog):
            try:
                self.log.put(f"自动关闭 {dialog.type} 弹窗", "auto")
                dialog.dismiss()
            except Exception as e:
                self.log.put(f"关闭弹窗失败：{e}", "auto")

        page.on("dialog", _handle_dialog)
        if task.anti_bg_detect:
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

        self._goto_with_retry(page, task.url)
        try:
            page.wait_for_load_state("load", timeout=3000)
        except Exception:
            pass
        self._wait_network_quiet(page, task, "页面")
        self._apply_cdp_active(cdp, task)

        is_cx = self._is_chaoxing(task.url)
        if is_cx and task.account and task.password and not self._looks_like_login(page):
            if self._try_click_login_entry(page):
                try:
                    page.wait_for_load_state("domcontentloaded", timeout=5000)
                except Exception:
                    pass
                try:
                    page.wait_for_timeout(800)
                except Exception:
                    pass

        if self._looks_like_login(page):
            if not self._auto_login(page, task):
                raise LoginExpiredError("需要登录")
            self._goto_with_retry(page, task.url)
            try:
                page.wait_for_load_state("load", timeout=3000)
            except Exception:
                pass
            self._wait_network_quiet(page, task, "登录后页面")
            self._apply_cdp_active(cdp, task)

        self._maybe_check_login(page, task, force=True)
        self._check_offscreen(page, task)
        self._log_viewport_info(page)

        if self._wait_with_timeout(float(task.load_wait)):
            return
        self.log.put(f"已打开：{task.url}", "auto")
        if is_cx and not self._is_reading_like(page):
            self.log.put("提示：当前页面不像学习通阅读页，可能无法记录阅读时长", "auto")

        while not self.stop_event.is_set():
            if self._check_timeout():
                return
            result = self._dispatch_scroll(page, task, cdp, is_cx)
            if result == "relogin":
                self.log.put("自动登录后重新打开目标页面", "auto")
                self._goto_with_retry(page, task.url)
                try:
                    page.wait_for_load_state("load", timeout=3000)
                except Exception:
                    pass
                self._wait_network_quiet(page, task, "重新打开页面")
                self._apply_cdp_active(cdp, task)
                if self._wait_with_timeout(float(task.load_wait)):
                    return
                is_cx = self._is_chaoxing(task.url)
                continue
            if result == "reload":
                self._reload_count += 1
                self.log.put(f"长时运行维护：执行第 {self._reload_count} 次页面刷新", "auto")
                try:
                    page.reload(wait_until="domcontentloaded", timeout=30000)
                    try:
                        page.wait_for_load_state("load", timeout=3000)
                    except Exception:
                        pass
                    self._wait_network_quiet(page, task, "刷新后页面")
                    self._apply_cdp_active(cdp, task)
                    self._maybe_check_login(page, task, force=True)
                    self._last_reload = time.monotonic()
                    self._reload_interval = random.uniform(2 * 3600, 4 * 3600)
                    if self._wait_with_timeout(float(task.load_wait)):
                        return
                    is_cx = self._is_chaoxing(page.url or task.url)
                except (LoginExpiredError, CaptchaRequiredError):
                    raise
                except Exception as e:
                    self.log.put_exc(f"页面刷新失败：{e}", "error")
                    raise RecoverableError(f"页面刷新失败：{e}")
                continue
            break

    def _dispatch_scroll(self, page, task: TaskConfig, cdp, is_cx: bool) -> Optional[str]:
        if is_cx:
            zt_frame = self._find_zt_frame(page)
            if zt_frame is not None:
                return self._scroll_chaoxing_zt(page, zt_frame, task, cdp)
            frame, is_page, selector, desc = self._resolve_chaoxing_target(page, task)
            self.log.put(f"滚动目标：{desc}", "auto")
            return self._scroll_loop(page, frame, is_page, selector, task, cdp)
        frame, is_page, selector, desc = self._resolve_target(page, task)
        self.log.put(f"滚动目标：{desc}", "auto")
        return self._scroll_loop(page, frame, is_page, selector, task, cdp)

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
                continue
        return None

    def _resolve_target(self, page, task: TaskConfig):
        if task.selector:
            for frame in page.frames:
                try:
                    el = frame.query_selector(task.selector)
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
                    return frame, False, '[data-auto-scroll-target="1"]', f"指定容器：{task.selector}"
            self.log.put(f"未找到指定容器 {task.selector}，回退自动探测", "auto")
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

    def _resolve_chaoxing_target(self, page, task: TaskConfig):
        if task.selector:
            for frame in page.frames:
                try:
                    el = frame.query_selector(task.selector)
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
                    return frame, False, '[data-auto-scroll-target="1"]', f"指定容器：{task.selector}"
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

    def _scroll_target_robust(self, page, frame, is_page, selector, delta, task: TaskConfig, cdp=None) -> bool:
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
            if task.smooth:
                frames = 8
                part = delta / frames
                for _ in range(frames):
                    if self.stop_event.is_set():
                        return False
                    js_once(part)
                    page.wait_for_timeout(16)
            else:
                js_once(delta)
        except Exception as e:
            self.log.put(f"JS 滚动失败：{e}", "auto")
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
        except Exception as e:
            self.log.put(f"鼠标滚轮滚动失败：{e}", "auto")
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
            except Exception as e:
                self.log.put(f"CDP 滚动失败：{e}", "auto")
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
        except Exception as e:
            self.log.put(f"WheelEvent 滚动失败：{e}", "auto")
        return False

    def _scroll_to_boundary(self, page, frame, is_page, selector, bottom, task: TaskConfig, cdp=None):
        step = abs(max(20, jitter_int(int(task.step), float(task.step_jitter))))
        delta = step if bottom else -step
        fails = 0
        for _ in range(100000):
            if self.stop_event.is_set():
                return
            if self._check_timeout():
                return
            moved = self._scroll_target_robust(page, frame, is_page, selector, delta, task, cdp)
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

    def _zt_content_state(self, frame) -> Optional[dict]:
        try:
            return frame.evaluate("""() => {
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
            return None

    def _click_zt_loadbutton(self, frame, task: TaskConfig) -> bool:
        before = self._zt_content_state(frame)
        if not before:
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
        self.load_more_count += 1
        self.log.put("已点击“加载更多”，等待新内容加载...", "auto")
        deadline = time.monotonic() + 25.0
        loaded = False
        stable_count = 0
        last_state = None
        while not self.stop_event.is_set() and time.monotonic() < deadline:
            if self._check_timeout():
                return False
            if self._wait_with_timeout(0.6):
                return False
            state = self._zt_content_state(frame)
            if not state:
                continue
            increased = (
                state["cards"] > before["cards"] or
                state["ch"] > before["ch"] + 10 or
                state["bh"] > before["bh"] + 10 or
                (state["hasBtn"] and state["onclick"] != before["onclick"])
            )
            if increased:
                if last_state == state:
                    stable_count += 1
                else:
                    stable_count = 0
                last_state = state
                if stable_count >= 2:
                    loaded = True
                    break
            else:
                stable_count = 0
        if loaded:
            self.log.put("新内容加载完成并稳定", "auto")
            extra = random.uniform(2.0, 4.0)
            self.log.put(f"学习通新卡片加载后停顿 {extra:.1f} 秒", "auto")
            self._wait_with_timeout(extra)
            self._wait_network_quiet(frame.page, task, "加载更多后")
            return True
        self.log.put("等待加载更多内容超时", "auto")
        return False

    def _maybe_keep_alive(self, page, frame, is_page, selector, task: TaskConfig, cdp) -> Optional[str]:
        now = time.monotonic()
        if now - self._last_reload >= self._reload_interval:
            return "reload"
        if now - self._last_activity >= 150:
            self._last_activity = now
            self.log.put("学习通活跃保持：小幅上下滚动触发阅读事件", "auto")
            self._scroll_target_robust(page, frame, is_page, selector, 40, task, cdp)
            if self._wait_with_timeout(0.4):
                return "stop"
            self._scroll_target_robust(page, frame, is_page, selector, -40, task, cdp)
            if self._wait_with_timeout(0.4):
                return "stop"
        return None

    def _scroll_chaoxing_zt(self, page, frame, task: TaskConfig, cdp=None) -> Optional[str]:
        self.log.put("检测到学习通专题阅读页，启用自动加载更多滚动", "auto")
        deadline = time.monotonic() + 20.0
        while not self.stop_event.is_set() and time.monotonic() < deadline:
            if self._check_timeout():
                return "stop"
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
                return "stop"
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
                return "stop"
            if self._maybe_check_login(page, task):
                return "relogin"
            ka = self._maybe_keep_alive(page, frame, is_page, selector, task, cdp)
            if ka == "reload":
                return "reload"
            if ka == "stop":
                return "stop"
            btn = self._zt_btn_state(frame)
            if btn and btn.get("near"):
                if self._click_zt_loadbutton(frame, task):
                    fail_count = 0
                    continue
                fail_count += 1
                if fail_count >= 3:
                    self.log.put("连续点击“加载更多”失败，停止", "error")
                    return "stop"
                if self._wait_with_timeout(1.0):
                    return "stop"
                continue
            step = max(20, jitter_int(int(task.step), float(task.step_jitter)))
            moved = self._scroll_target_robust(page, frame, is_page, selector, step, task, cdp)
            if moved:
                fail_count = 0
                self._last_activity = time.monotonic()
                if self._wait_with_timeout(jitter(float(task.pause), float(task.pause_jitter))):
                    return "stop"
                if self._human_after_scroll(page, frame, is_page, selector, step, task, cdp):
                    return "stop"
                continue
            if btn:
                if self._click_zt_loadbutton(frame, task):
                    fail_count = 0
                    continue
                fail_count += 1
                if fail_count >= 3:
                    self.log.put("连续加载更多失败，停止", "error")
                    return "stop"
                if self._wait_with_timeout(1.0):
                    return "stop"
                continue
            self.log.put("未发现“加载更多”按钮，专题内容已全部加载", "auto")
            break
        if self.stop_event.is_set():
            return "stop"
        self.log.put("开始按所选模式继续滚动", "auto")
        return self._scroll_loop(page, frame, is_page, selector, task, cdp)

    def _scroll_loop(self, page, frame, is_page, selector, task: TaskConfig, cdp=None) -> Optional[str]:
        mode = normalize_mode(task.mode)
        direction = 1
        loops = 0
        zero_streak = 0
        self.log.put(
            f"开始滑动（模式={task.mode}, 步长={task.step}±{int(float(task.step_jitter) * 100)}%, "
            f"间隔={task.pause}±{int(float(task.pause_jitter) * 100)}%秒, "
            f"平滑={task.smooth}, 随机行为={task.human_like}, 防后台检测={task.anti_bg_detect}）",
            "auto",
        )
        while not self.stop_event.is_set():
            if self._check_timeout():
                return "stop"
            if self._maybe_check_login(page, task):
                return "relogin"
            ka = self._maybe_keep_alive(page, frame, is_page, selector, task, cdp)
            if ka == "reload":
                return "reload"
            if ka == "stop":
                return "stop"
            if mode == "topbottom":
                step = max(20, jitter_int(int(task.step), float(task.step_jitter)))
                moved = self._scroll_target_robust(page, frame, is_page, selector, step, task, cdp)
                if moved:
                    self._last_activity = time.monotonic()
                    if self._wait_with_timeout(jitter(float(task.pause), float(task.pause_jitter))):
                        return "stop"
                    if self._human_after_scroll(page, frame, is_page, selector, step, task, cdp):
                        return "stop"
                    continue
                self.log.put("已到底，返回顶部", "auto")
                self._scroll_to_boundary(page, frame, is_page, selector, False, task, cdp)
                if self._wait_with_timeout(jitter(float(task.pause), float(task.pause_jitter))):
                    return "stop"
                loops += 1
                self.current_loops = loops
                if int(task.loops) > 0 and loops >= int(task.loops):
                    self.state = RunState.COMPLETED
                    self.log.put(f"已完成 {loops} 次循环", "end")
                    return "stop"
            elif mode == "pingpong":
                step = max(20, jitter_int(int(task.step), float(task.step_jitter)))
                moved = self._scroll_target_robust(page, frame, is_page, selector, step * direction, task, cdp)
                if not moved:
                    direction *= -1
                    zero_streak += 1
                    if zero_streak >= 4:
                        self.log.put("连续多次无法滚动，停止", "end")
                        return "stop"
                    if self._wait_with_timeout(0.25):
                        return "stop"
                    continue
                zero_streak = 0
                self._last_activity = time.monotonic()
                if self._wait_with_timeout(jitter(float(task.pause), float(task.pause_jitter))):
                    return "stop"
                if self._human_after_scroll(page, frame, is_page, selector, step * direction, task, cdp):
                    return "stop"
                loops += 1
                self.current_loops = loops
                if int(task.loops) > 0 and loops >= int(task.loops):
                    self.state = RunState.COMPLETED
                    self.log.put(f"已完成 {loops} 次循环", "end")
                    return "stop"
        self.log.put("滚动结束", "end")
        return "stop"
