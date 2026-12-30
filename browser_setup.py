#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
browser_setup.py — 使用系统已安装的 Edge / Chrome（优先跟随系统默认浏览器）
"""

from __future__ import annotations

try:
    import winreg
except Exception:
    winreg = None


def _log(log, msg):
    if log:
        try:
            log(msg)
            return
        except Exception:
            pass
    print(msg, flush=True)


def get_default_browser_order() -> list[str]:
    """返回优先尝试的浏览器 channel 列表。"""
    if winreg is not None:
        try:
            key_path = r"Software\Microsoft\Windows\Shell\Associations\UrlAssociations\http\UserChoice"
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key_path) as key:
                prog_id, _ = winreg.QueryValueEx(key, "ProgId")
                p = str(prog_id).lower()
                if "chrome" in p:
                    return ["chrome", "msedge"]
                if "edge" in p or "msedge" in p:
                    return ["msedge", "chrome"]
        except Exception:
            pass
    return ["msedge", "chrome"]


def launch_system_browser(p, window_args: list, log=None):
    """
    按系统默认浏览器优先启动 Edge / Chrome。
    返回 (browser, channel)。找不到则抛出 RuntimeError。
    """
    last_err = None
    order = get_default_browser_order()
    _log(log, f"浏览器启动顺序：{' -> '.join(order)}")

    for channel in order:
        try:
            browser = p.chromium.launch(
                channel=channel,
                headless=False,
                args=window_args,
            )
            _log(log, f"已使用系统浏览器：{channel}")
            return browser, channel
        except Exception as e:
            last_err = e
            _log(log, f"尝试 {channel} 失败：{e}")
            continue

    raise RuntimeError(
        f"未找到可用的系统 Edge 或 Chrome。请先安装其中之一。最后错误：{last_err}"
    )