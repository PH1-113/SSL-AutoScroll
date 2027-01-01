#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
配置模型、状态机、异常分级、滚动参数预设、设置导入导出、日志队列与 settings 读写
"""

from __future__ import annotations

import json
import math
import queue
import random
import sys
import threading
import time
import traceback
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Any, Optional

APP_VERSION = "v0.12.16-beta"
SETTINGS_EXPORT_FORMAT = "AutoScroll-settings"
SETTINGS_EXPORT_VERSION = 1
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

MAX_CONSECUTIVE_ERRORS = 5
LOG_MAX_BYTES = 5 * 1024 * 1024
LOG_MAX_LINES = 2500
SHUTDOWN_DELAY = 120

MODE_MAP = {
    "单向循环": "topbottom",
    "乒乓模式": "pingpong",
}
VALID_MODES = {"topbottom", "pingpong"}
MODE_DISPLAY = {
    "topbottom": "单向循环",
    "pingpong": "乒乓模式",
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
    "load_wait": 4.0,
    "networkidle": False,
    "viewport_width": 1280,
    "viewport_height": 720,
    "window": "visible",
    "human_like": True,
    "anti_bg_detect": False,
}

QUICK_PARAMS = {
    "mode": "topbottom",
    "step": 240,
    "step_jitter": 0.22,
    "pause": 4.0,
    "pause_jitter": 0.30,
    "smooth": True,
    "human_like": True,
}

MODE_STANDARD = "标准"
MODE_QUICK = "快速"
MODE_CUSTOM = "自定义"
SCROLL_MODE_CHOICES = [MODE_STANDARD, MODE_QUICK, MODE_CUSTOM]
SETTINGS_EXPORT_KEYS = (
    "url", "config_mode", "mode", "step", "step_jitter", "pause", "pause_jitter", "smooth",
    "loops", "duration_hours", "auto_shutdown", "human_like", "anti_bg_detect",
    "hide_window", "networkidle", "load_wait", "state", "selector", "resolution",
    "viewport_width", "viewport_height", "show_advanced", "show_runtime_log",
)
SETTINGS_EXPORT_META_KEYS = ("format", "format_version", "app_version")

ANTI_BG_WARNING = (
    "此类“防离开检测”功能是在绕过平台运行状态检测，"
    "平台有后台行为分析，异常记录可能被标记。"
)


class RunState(Enum):
    IDLE = "idle"
    RUNNING = "running"
    COMPLETED = "completed"
    TIMEOUT = "timeout"
    STOPPED = "stopped"
    LOGIN_EXPIRED = "login_expired"
    CAPTCHA = "captcha"
    ERROR = "error"


class AutoScrollError(Exception):
    pass


class LoginExpiredError(AutoScrollError):
    pass


class CaptchaRequiredError(AutoScrollError):
    pass


class RecoverableError(AutoScrollError):
    pass


class FatalError(AutoScrollError):
    pass


def get_app_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


def resolve_app_path(p: str) -> Path:
    path = Path(p)
    if path.is_absolute():
        return path
    return get_app_dir() / path


def normalize_mode(v: str) -> str:
    if v in VALID_MODES:
        return v
    return MODE_MAP.get(v, "topbottom")


def safe_int(v, default: int) -> int:
    try:
        return int(float(v))
    except Exception:
        return default


def safe_float(v, default: float) -> float:
    try:
        return float(v)
    except Exception:
        return default


def format_hours_value(v) -> str:
    try:
        f = float(v)
        if abs(f + 1.0) < 1e-9:
            return "-1"
        if abs(f - round(f)) < 1e-9:
            return str(int(round(f)))
        return str(f)
    except Exception:
        return "-1"


def fmt_seconds(sec: float) -> str:
    sec = max(0, int(sec))
    h = sec // 3600
    m = (sec % 3600) // 60
    s = sec % 60
    if h > 0:
        return f"{h:02d}:{m:02d}:{s:02d}"
    return f"{m:02d}:{s:02d}"


def jitter(value: float, ratio: float) -> float:
    if ratio <= 0:
        return value
    return value * (1 + random.uniform(-ratio, ratio))


def jitter_int(value: int, ratio: float) -> int:
    return max(10, int(round(jitter(value, ratio))))


def build_chrome_args(window: str, width: Optional[int] = None, height: Optional[int] = None) -> list[str]:
    args = [
        "--disable-background-timer-throttling",
        "--disable-renderer-backgrounding",
        "--disable-backgrounding-occluded-windows",
        "--disable-features=CalculateNativeWinOcclusion",
        "--disable-blink-features=AutomationControlled",
        "--no-first-run",
        "--no-default-browser-check",
        "--disable-infobars",
        "--disable-notifications",
        "--mute-audio",
        "--lang=zh-CN",
    ]
    if width and height:
        args.append(f"--window-size={int(width)},{int(height)}")
    if window == "offscreen":
        args.append("--window-position=-32000,-32000")
    return args


def _finite_number(value, label: str) -> float:
    if isinstance(value, bool) or value is None:
        raise ValueError(f"{label} 必须是数字")
    try:
        number = float(value)
    except (TypeError, ValueError):
        raise ValueError(f"{label} 必须是数字")
    if not math.isfinite(number):
        raise ValueError(f"{label} 必须是有限数字")
    return number


def _require_int(value, label: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{label} 必须是整数")
    return value


def _require_bool(value, label: str) -> bool:
    if not isinstance(value, bool):
        raise ValueError(f"{label} 必须是布尔值 true 或 false")
    return value


def parse_exported_settings(data, base: dict) -> dict:
    """校验导出的设置文件；未出现的设置项沿用 base，凭据与主题字段禁止出现。"""
    if not isinstance(data, dict):
        raise ValueError("设置文件必须是 JSON 对象")
    if data.get("format") != SETTINGS_EXPORT_FORMAT:
        raise ValueError("不是 AutoScroll 导出的设置文件")
    version = _require_int(data.get("format_version"), "设置文件版本")
    if version != SETTINGS_EXPORT_VERSION:
        raise ValueError(f"不支持的设置文件版本：{version}")
    if not isinstance(base, dict) or any(key not in base for key in SETTINGS_EXPORT_KEYS):
        raise ValueError("内部设置基准不完整")

    allowed = set(SETTINGS_EXPORT_KEYS) | set(SETTINGS_EXPORT_META_KEYS)
    unknown = [key for key in data if key not in allowed]
    if unknown:
        raise ValueError(f"设置文件包含不支持的字段：{', '.join(str(k) for k in unknown)}")
    present = [key for key in SETTINGS_EXPORT_KEYS if key in data]
    if not present:
        raise ValueError("设置文件没有可导入的设置项")
    result = {key: base[key] for key in SETTINGS_EXPORT_KEYS}

    if "url" in data:
        if not isinstance(data["url"], str) or not data["url"].strip():
            raise ValueError("网址必须是非空字符串")
        result["url"] = data["url"].strip()
    if "config_mode" in data:
        if data["config_mode"] not in SCROLL_MODE_CHOICES:
            raise ValueError(f"不支持的滚动参数模式：{data['config_mode']}")
        result["config_mode"] = data["config_mode"]
    if "mode" in data:
        raw_mode = str(data["mode"]).strip()
        if raw_mode in VALID_MODES:
            result["mode"] = raw_mode
        elif raw_mode in MODE_MAP:
            result["mode"] = MODE_MAP[raw_mode]
        else:
            raise ValueError(f"不支持的滚动模式：{data['mode']}")
    if "step" in data:
        step = _require_int(data["step"], "步长")
        if step < 20:
            raise ValueError("步长必须是不小于 20 的整数")
        result["step"] = step
    if "pause" in data:
        pause = _finite_number(data["pause"], "间隔")
        if pause <= 0:
            raise ValueError("间隔必须大于 0 秒")
        result["pause"] = pause
    for key, label in (("step_jitter", "步长抖动"), ("pause_jitter", "间隔抖动")):
        if key in data:
            jitter = _finite_number(data[key], label)
            if jitter < 0 or jitter > 1:
                raise ValueError(f"{label} 必须在 0 到 1 之间")
            result[key] = jitter
    for key, label in (
        ("smooth", "平滑滚动"), ("auto_shutdown", "自动关机"), ("human_like", "随机行为"),
        ("anti_bg_detect", "伪装页面可见性"), ("hide_window", "隐藏挂机窗口"),
        ("networkidle", "网络延迟模式"), ("show_advanced", "显示高级选项"),
        ("show_runtime_log", "显示运行日志"),
    ):
        if key in data:
            result[key] = _require_bool(data[key], label)
    if "loops" in data:
        result["loops"] = _require_int(data["loops"], "循环次数")
    if "duration_hours" in data:
        result["duration_hours"] = _finite_number(data["duration_hours"], "挂机时长")
    if "load_wait" in data:
        load_wait = _finite_number(data["load_wait"], "加载等待")
        if load_wait < 0:
            raise ValueError("加载等待不能小于 0")
        result["load_wait"] = load_wait
    if "state" in data:
        if not isinstance(data["state"], str) or not data["state"].strip():
            raise ValueError("登录态文件必须是非空字符串")
        result["state"] = data["state"].strip()
    if "selector" in data:
        if not isinstance(data["selector"], str):
            raise ValueError("滚动容器选择器必须是字符串")
        result["selector"] = data["selector"]
    if "resolution" in data:
        if data["resolution"] not in RESOLUTION_PRESETS + ["自定义"]:
            raise ValueError(f"不支持的浏览器窗口分辨率：{data['resolution']}")
        result["resolution"] = data["resolution"]
    if "viewport_width" in data:
        width = _require_int(data["viewport_width"], "视口宽度")
        if width < 320:
            raise ValueError("视口宽度不能小于 320")
        result["viewport_width"] = width
    if "viewport_height" in data:
        height = _require_int(data["viewport_height"], "视口高度")
        if height < 240:
            raise ValueError("视口高度不能小于 240")
        result["viewport_height"] = height
    return result


def load_exported_settings(path: str, base: dict) -> dict:
    p = Path(path)
    try:
        text = p.read_text(encoding="utf-8-sig")
    except UnicodeDecodeError:
        raise ValueError("设置文件必须使用 UTF-8 编码")
    try:
        data = json.loads(text)
    except json.JSONDecodeError as e:
        raise ValueError(f"JSON 格式错误：第 {e.lineno} 行第 {e.colno} 列")
    return parse_exported_settings(data, base)


@dataclass
class TaskConfig:
    url: str = ""
    mode: str = "topbottom"
    step: int = 150
    step_jitter: float = 0.28
    pause: float = 7.5
    pause_jitter: float = 0.32
    loops: int = -1
    smooth: bool = True
    selector: Optional[str] = None
    load_wait: float = 4.0
    networkidle: bool = False
    viewport_width: int = 1280
    viewport_height: int = 720
    window: str = "visible"
    human_like: bool = True
    anti_bg_detect: bool = False
    state: str = "storage_state.json"
    duration_hours: float = -1.0
    auto_shutdown: bool = False
    account: str = ""
    password: str = ""
    device_scale_factor: float = 1.0


class LogQueue:
    def __init__(self, log_path: Optional[Path] = None) -> None:
        self._q: queue.Queue[tuple[str, str, str]] = queue.Queue()
        self.log_path = log_path
        self._lock = threading.Lock()
        self._rotate_if_needed()

    def _rotate_if_needed(self):
        if not self.log_path:
            return
        try:
            if self.log_path.exists() and self.log_path.stat().st_size > LOG_MAX_BYTES:
                old = Path(str(self.log_path) + ".1")
                if old.exists():
                    try:
                        old.unlink()
                    except Exception:
                        pass
                self.log_path.rename(old)
        except Exception:
            pass

    def _write_file(self, file_ts: str, msg: str, tag: str):
        if not self.log_path:
            return
        try:
            line = f"[{file_ts}] [{tag}] {msg}\n"
            with self._lock:
                with open(self.log_path, "a", encoding="utf-8") as f:
                    f.write(line)
                if self.log_path.exists() and self.log_path.stat().st_size > LOG_MAX_BYTES:
                    old = Path(str(self.log_path) + ".1")
                    if old.exists():
                        try:
                            old.unlink()
                        except Exception:
                            pass
                    self.log_path.rename(old)
        except Exception:
            pass

    def put(self, msg: str, tag: str = "auto") -> None:
        ui_ts = time.strftime("%H:%M:%S")
        file_ts = time.strftime("%Y-%m-%d %H:%M:%S")
        self._q.put((ui_ts, str(msg), tag))
        self._write_file(file_ts, str(msg), tag)

    def put_exc(self, msg: str, tag: str = "error") -> None:
        ui_ts = time.strftime("%H:%M:%S")
        file_ts = time.strftime("%Y-%m-%d %H:%M:%S")
        self._q.put((ui_ts, str(msg), tag))
        self._write_file(file_ts, str(msg), tag)
        if self.log_path:
            try:
                tb = traceback.format_exc()
                with self._lock:
                    with open(self.log_path, "a", encoding="utf-8") as f:
                        f.write(tb + "\n")
            except Exception:
                pass

    def drain(self) -> list[tuple[str, str, str]]:
        out = []
        while True:
            try:
                out.append(self._q.get_nowait())
            except queue.Empty:
                break
        return out


def load_settings(path: Path) -> Optional[dict]:
    try:
        if not path.exists():
            return None
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else None
    except Exception:
        return None


def save_settings_atomic(path: Path, data: dict[str, Any]) -> bool:
    try:
        tmp = path.with_name(path.name + ".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(path)
        return True
    except Exception:
        return False
