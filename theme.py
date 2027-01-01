#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
主题系统、DPI 字体、圆角卡片、ToolTip、输入框、密码输入框与明暗切换图标
仅提供 Windows 11 风格的浅色与深色模式，两者共用完全相同的布局尺寸。
"""

from __future__ import annotations

import math
import sys
import tkinter as tk
from tkinter import ttk, font as tkfont
from typing import Optional

THEME_WIN11_LIGHT = "Windows11-浅色"
THEME_WIN11_DARK = "Windows11-深色"

MODE_LIGHT = "light"
MODE_DARK = "dark"

THEME_COLORS = {
    THEME_WIN11_LIGHT: {
        "bg": "#F3F3F3",
        "surface": "#FFFFFF",
        "card_bg": "#FFFFFF",
        "card_border": "#E5E5E5",
        "fg": "#1B1B1B",
        "muted": "#616161",
        "border": "#E0E0E0",
        "entry_bg": "#FFFFFF",
        "entry_fg": "#1B1B1B",
        "entry_border": "#D1D1D1",
        "placeholder_fg": "#8C8C8C",
        "button_bg": "#FDFDFD",
        "button_fg": "#1B1B1B",
        "button_border": "#D8D8D8",
        "button_active_bg": "#F0F0F0",
        "accent": "#0067C0",
        "accent_fg": "#FFFFFF",
        "accent_hover": "#005A9E",
        "danger": "#C42B1C",
        "danger_hover": "#A61B12",
        "danger_bg": "#FDE7E9",
        "check_bg": "#FFFFFF",
        "check_border": "#5F5F5F",
        "check_fg": "#FFFFFF",
        "log_bg": "#FFFFFF",
        "log_fg": "#1E1E1E",
        "log_error": "#C42B1C",
        "log_user": "#0F7B0F",
        "log_auto": "#9A5B00",
        "log_end": "#C42B1C",
        "tooltip_bg": "#FFFFFF",
        "tooltip_fg": "#1B1B1B",
        "tooltip_border": "#D1D1D1",
        "menu_bg": "#FBFBFB",
        "menu_fg": "#1B1B1B",
        "menu_active_bg": "#F0F0F0",
        "menu_active_fg": "#1B1B1B",
        "select_bg": "#CCE4F7",
        "select_fg": "#1B1B1B",
        "canvas_bg": "#F3F3F3",
        "disabled_fg": "#9A9A9A",
    },
    THEME_WIN11_DARK: {
        "bg": "#202020",
        "surface": "#2B2B2B",
        "card_bg": "#2B2B2B",
        "card_border": "#3D3D3D",
        "fg": "#F3F3F3",
        "muted": "#B0B0B0",
        "border": "#3D3D3D",
        "entry_bg": "#2D2D2D",
        "entry_fg": "#FFFFFF",
        "entry_border": "#4A4A4A",
        "placeholder_fg": "#8F8F8F",
        "button_bg": "#2D2D2D",
        "button_fg": "#FFFFFF",
        "button_border": "#4A4A4A",
        "button_active_bg": "#3A3A3A",
        "accent": "#60CDFF",
        "accent_fg": "#000000",
        "accent_hover": "#4CC2FF",
        "danger": "#FF6B6B",
        "danger_hover": "#FF8A8A",
        "danger_bg": "#4A2323",
        "check_bg": "#2B2B2B",
        "check_border": "#8A8A8A",
        "check_fg": "#000000",
        "log_bg": "#1C1C1C",
        "log_fg": "#E2E2E2",
        "log_error": "#F48771",
        "log_user": "#89D185",
        "log_auto": "#E0C46C",
        "log_end": "#F48771",
        "tooltip_bg": "#2D2D2D",
        "tooltip_fg": "#FFFFFF",
        "tooltip_border": "#4A4A4A",
        "menu_bg": "#2C2C2C",
        "menu_fg": "#FFFFFF",
        "menu_active_bg": "#3D3D3D",
        "menu_active_fg": "#FFFFFF",
        "select_bg": "#264F78",
        "select_fg": "#FFFFFF",
        "canvas_bg": "#202020",
        "disabled_fg": "#777777",
    },
}

CURRENT_COLORS = THEME_COLORS[THEME_WIN11_LIGHT]
CURRENT_DPI_SCALE = 1.0
CURRENT_THEME_NAME = THEME_WIN11_LIGHT
UI_FONT = ("Microsoft YaHei UI", 10)
UI_FONT_BOLD = ("Microsoft YaHei UI", 10, "bold")
UI_FONT_SMALL = ("Microsoft YaHei UI", 9)
ICON_FONT = "Segoe Fluent Icons"

_CHECK_IMAGES: Optional[tuple[tk.PhotoImage, tk.PhotoImage]] = None
_ARROW_IMAGE: Optional[tk.PhotoImage] = None


def detect_system_mode() -> str:
    """检测系统浅色/深色偏好。"""
    light = True
    try:
        import winreg
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize",
        ) as k:
            val, _ = winreg.QueryValueEx(k, "AppsUseLightTheme")
            light = bool(val)
    except Exception:
        light = True
    return MODE_LIGHT if light else MODE_DARK


def theme_name_for(mode: str) -> str:
    return THEME_WIN11_DARK if mode == MODE_DARK else THEME_WIN11_LIGHT


def theme_mode(name: str) -> str:
    return MODE_DARK if name == THEME_WIN11_DARK else MODE_LIGHT


def _detect_dpi(root: tk.Tk) -> int:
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
            dpi = int(round(root.winfo_fpixels("1i")))
    except Exception:
        try:
            dpi = int(round(root.winfo_fpixels("1i")))
        except Exception:
            dpi = 96
    return dpi if dpi > 0 else 96


class ToolTip:
    def __init__(self, widget, text: str):
        self.widget = widget
        self.text = text
        self.tipwindow: Optional[tk.Toplevel] = None
        self._after_id: Optional[str] = None
        widget.bind("<Enter>", self._on_enter, add="+")
        widget.bind("<Leave>", self._on_leave, add="+")
        widget.bind("<ButtonPress>", self._on_leave, add="+")
        widget.bind("<Destroy>", self._on_destroy, add="+")

    def _on_destroy(self, event=None):
        self._cancel()
        self._hide()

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
            colors = CURRENT_COLORS
            x = self.widget.winfo_rootx() + 12
            y = self.widget.winfo_rooty() + self.widget.winfo_height() + 4
            tw = tk.Toplevel(self.widget)
            tw.wm_overrideredirect(True)
            tw.attributes("-topmost", True)
            outer = tk.Frame(tw, bg=colors["tooltip_border"], padx=1, pady=1)
            outer.pack()
            label = tk.Label(
                outer,
                text=self.text,
                justify="left",
                bg=colors["tooltip_bg"],
                fg=colors["tooltip_fg"],
                relief="flat",
                bd=0,
                font=UI_FONT_SMALL,
                padx=8,
                pady=4,
                wraplength=340,
            )
            label.pack()
            tw.update_idletasks()
            w_req = tw.winfo_reqwidth()
            h_req = tw.winfo_reqheight()
            sw = tw.winfo_screenwidth()
            sh = tw.winfo_screenheight()
            if x + w_req > sw - 8:
                x = max(8, sw - w_req - 8)
            if y + h_req > sh - 8:
                y = max(8, self.widget.winfo_rooty() - h_req - 4)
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


def blend_colors(start: dict, target: dict, progress: float) -> dict:
    """按进度在两个主题调色板之间插值。"""
    p = max(0.0, min(1.0, float(progress)))
    result = {}
    for key, start_value in start.items():
        end_value = target.get(key, start_value)
        if isinstance(start_value, str) and start_value.startswith("#") and len(start_value) == 7:
            a = tuple(int(start_value[i:i + 2], 16) for i in (1, 3, 5))
            b = tuple(int(end_value[i:i + 2], 16) for i in (1, 3, 5))
            result[key] = "#%02X%02X%02X" % tuple(
                int(round(a[i] + (b[i] - a[i]) * p)) for i in range(3)
            )
        else:
            result[key] = end_value
    return result


def _round_rect(canvas: tk.Canvas, x1, y1, x2, y2, radius, **kwargs):
    r = max(1, min(radius, (x2 - x1) / 2.0, (y2 - y1) / 2.0))
    points = [
        x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r,
        x2, y2 - r, x2, y2, x2 - r, y2, x1 + r, y2,
        x1, y2, x1, y2 - r, x1, y1 + r, x1, y1,
    ]
    return canvas.create_polygon(points, smooth=True, splinesteps=36, **kwargs)


def set_title_bar_dark(root: tk.Tk, dark: bool):
    if sys.platform != "win32":
        return
    try:
        import ctypes
        from ctypes import wintypes
        user32 = ctypes.WinDLL("user32", use_last_error=True)
        dwmapi = ctypes.WinDLL("dwmapi", use_last_error=True)
        root.update_idletasks()
        hwnd = int(root.winfo_id())
        parent = user32.GetParent(hwnd)
        if parent:
            hwnd = parent
        value = wintypes.DWORD(1 if dark else 0)
        for attribute in (20, 19):
            try:
                if dwmapi.DwmSetWindowAttribute(
                    wintypes.HWND(hwnd), wintypes.DWORD(attribute),
                    ctypes.byref(value), ctypes.sizeof(value),
                ) == 0:
                    break
            except Exception:
                continue
    except Exception:
        pass


def set_title_bar_colors(root: tk.Tk, colors: dict):
    """在 Win11 上把标题栏背景/文字/边框颜色与界面调色板同步。"""
    if sys.platform != "win32":
        return
    try:
        import ctypes
        from ctypes import wintypes
        user32 = ctypes.WinDLL("user32", use_last_error=True)
        dwmapi = ctypes.WinDLL("dwmapi", use_last_error=True)
        hwnd = int(root.winfo_id())
        parent = user32.GetParent(hwnd)
        if parent:
            hwnd = parent
        for attribute, key in ((35, "bg"), (36, "fg"), (34, "border")):
            value_hex = colors[key].lstrip("#")
            r, g, b = (int(value_hex[i:i + 2], 16) for i in (0, 2, 4))
            colorref = wintypes.DWORD(r | (g << 8) | (b << 16))
            try:
                dwmapi.DwmSetWindowAttribute(
                    wintypes.HWND(hwnd), wintypes.DWORD(attribute),
                    ctypes.byref(colorref), ctypes.sizeof(colorref),
                )
            except Exception:
                pass
    except Exception:
        pass


class RoundedCard(tk.Frame):
    """Win11 风格圆角卡片容器；业务控件统一放入 body。"""

    def __init__(self, master, title: str = "", padding: int = 12, **kwargs):
        self._colors = CURRENT_COLORS
        scale = CURRENT_DPI_SCALE
        self._pad = max(5, int(round(padding * scale)))
        self._title_h = max(18, int(round(24 * scale))) if title else 0
        self._radius = max(6, int(round(10 * scale)))
        self._last_size = None
        super().__init__(master, bg=self._colors["bg"], highlightthickness=0, bd=0, **kwargs)
        self._canvas = tk.Canvas(self, bg=self._colors["bg"], highlightthickness=0, bd=0)
        self._canvas.place(x=0, y=0, relwidth=1, relheight=1)
        self._canvas._theme_managed = True
        self.body = ttk.Frame(self, style="Card.TFrame")
        top = self._title_h + max(2, int(round(3 * scale))) if title else self._pad
        self.body.pack(fill="both", expand=True, padx=self._pad, pady=(top, self._pad))
        self._title = None
        if title:
            self._title = tk.Label(
                self, text=title, bg=self._colors["card_bg"], fg=self._colors["fg"],
                font=UI_FONT_BOLD, anchor="w", bd=0, padx=0, pady=0,
            )
            self._title.place(x=self._pad + max(1, int(round(2 * scale))),
                              y=max(3, int(round(5 * scale))), anchor="nw")
        self.bind("<Configure>", self._on_configure, add="+")
        self.body.bind("<Configure>", self._on_configure, add="+")

    def _on_configure(self, event=None):
        self._draw()

    def _draw(self):
        try:
            w, h = self.winfo_width(), self.winfo_height()
            if w < 20 or h < 20:
                return
            c = self._canvas
            size = (w, h)
            if self._last_size != size or not c.find_withtag("card"):
                c.delete("all")
                _round_rect(
                    c, 1, 1, w - 1, h - 1, self._radius,
                    fill=self._colors["card_bg"], outline=self._colors["card_border"], width=1,
                    tags=("card",),
                )
                self._last_size = size
            else:
                c.itemconfigure(
                    "card", fill=self._colors["card_bg"], outline=self._colors["card_border"],
                )
        except Exception:
            pass

    def apply_theme(self, colors: dict):
        self._colors = colors
        try:
            self.configure(bg=colors["bg"])
        except Exception:
            pass
        try:
            self._canvas.configure(bg=colors["bg"])
        except Exception:
            pass
        if self._title is not None:
            try:
                self._title.configure(bg=colors["card_bg"], fg=colors["fg"])
            except Exception:
                pass
        self._draw()


class RoundedButton(tk.Canvas):
    """Win11 风格圆角按钮，支持强调/普通样式、悬停、禁用与主题颜色过渡。"""

    def __init__(self, master, text, command=None, kind="secondary", state="normal", **kwargs):
        self._text = text
        self._command = command
        self._kind = kind
        self._state = state
        self._hover = False
        self._pressed = False
        self._colors = CURRENT_COLORS
        scale = max(0.75, CURRENT_DPI_SCALE)
        self._font = UI_FONT_BOLD if kind == "accent" else UI_FONT
        measured = tkfont.Font(font=self._font).measure(text)
        self._btn_w = max(int(90 * scale), measured + int(30 * scale))
        self._btn_h = max(30, int(round(32 * scale)))
        self._radius = max(6, int(round(9 * scale)))
        super().__init__(
            master, width=self._btn_w, height=self._btn_h, bg=self._colors["bg"],
            highlightthickness=0, bd=0, takefocus=0,
            cursor="hand2" if state == "normal" else "arrow", **kwargs,
        )
        self.bind("<Enter>", self._on_enter, add="+")
        self.bind("<Leave>", self._on_leave, add="+")
        self.bind("<ButtonPress-1>", self._on_press, add="+")
        self.bind("<ButtonRelease-1>", self._on_release, add="+")
        self._render()

    def set_state(self, state):
        self._state = "normal" if state == "normal" else "disabled"
        self.configure(cursor="hand2" if self._state == "normal" else "arrow")
        if self._state != "normal":
            self._hover = False
            self._pressed = False
        self._render()

    def set_kind(self, kind):
        self._kind = kind
        self._font = UI_FONT_BOLD if kind == "accent" else UI_FONT
        self._render()

    def set_text(self, text):
        self._text = text
        self._render()

    def set_width(self, width):
        self._btn_w = int(width)
        self.configure(width=self._btn_w)
        self._render()

    def apply_theme(self, colors):
        self._colors = colors
        self.configure(bg=colors["bg"])
        self._render()

    def _on_enter(self, event=None):
        if self._state == "normal":
            self._hover = True
            self._render()

    def _on_leave(self, event=None):
        if self._hover:
            self._hover = False
            self._pressed = False
            self._render()

    def _on_press(self, event=None):
        if self._state == "normal":
            self._pressed = True
            self._render()

    def _on_release(self, event=None):
        if self._state == "normal" and self._pressed:
            self._pressed = False
            self._render()
            if self._command:
                self._command()

    def _render(self):
        c = self._colors
        try:
            if self._state != "normal":
                fill, fg, border = c["button_bg"], c["disabled_fg"], c["button_border"]
            elif self._kind == "accent":
                fill = c["accent_hover"] if (self._hover or self._pressed) else c["accent"]
                fg, border = c["accent_fg"], fill
            elif self._kind == "outline":
                fill = c["danger_bg"] if (self._hover or self._pressed) else c["bg"]
                fg, border = (c["danger_hover"], c["danger_hover"]) if (self._hover or self._pressed) else (c["danger"], c["danger"])
            else:
                fill = c["button_active_bg"] if (self._hover or self._pressed) else c["button_bg"]
                fg, border = c["button_fg"], c["button_border"]
            border_width = 2 if self._kind == "outline" else 1
            self.delete("all")
            _round_rect(
                self, 1, 1, self._btn_w - 1, self._btn_h - 1, self._radius,
                fill=fill, outline=border, width=border_width,
            )
            self.create_text(
                self._btn_w / 2.0, self._btn_h / 2.0, text=self._text,
                fill=fg, font=self._font, anchor="center",
            )
        except Exception:
            pass


class PopupMenu:
    """Win11 记事本风格的圆角弹出菜单，替代原生矩形 tk.Menu。"""

    def __init__(self, parent):
        self.parent = parent
        self.items = []
        self._window = None
        self._canvas = None
        self._row_bounds = []
        self._hover = -1
        self._layout = None
        self._owner = None

    def add_command(self, label, command):
        self.items.append({"type": "command", "label": label, "command": command})

    def add_checkbutton(self, label, variable, command):
        self.items.append({
            "type": "checkbutton", "label": label,
            "variable": variable, "command": command,
        })

    def close(self):
        win, self._window = self._window, None
        self._canvas = None
        self._row_bounds = []
        self._layout = None
        if win is not None:
            try:
                win.grab_release()
            except Exception:
                pass
            try:
                win.destroy()
            except Exception:
                pass

    def show(self, x, y):
        self.close()
        self._hover = -1
        colors = CURRENT_COLORS
        scale = max(0.75, CURRENT_DPI_SCALE)
        font_measure = tkfont.Font(font=UI_FONT)
        row_h = max(28, int(round(34 * scale)))
        pad_x = max(10, int(round(14 * scale)))
        pad_y = max(4, int(round(6 * scale)))
        has_checks = any(item["type"] == "checkbutton" for item in self.items)
        check_col = max(18, int(round(24 * scale))) if has_checks else 0
        text_width = max((font_measure.measure(item["label"]) for item in self.items), default=80)
        width = max(max(120, int(round(170 * scale))), text_width + check_col + pad_x * 2)
        height = len(self.items) * row_h + pad_y * 2
        radius = max(6, int(round(9 * scale)))
        transparent = "#010203"
        win = tk.Toplevel(self.parent)
        win.withdraw()
        win.overrideredirect(True)
        try:
            win.attributes("-topmost", True)
        except Exception:
            pass
        win.configure(bg=transparent)
        try:
            win.wm_attributes("-transparentcolor", transparent)
        except Exception:
            pass
        canvas = tk.Canvas(win, width=width, height=height, bg=transparent,
                           highlightthickness=0, bd=0, cursor="hand2")
        canvas.pack()
        self._window = win
        self._canvas = canvas
        self._layout = {
            "colors": colors, "width": width, "height": height,
            "row_h": row_h, "pad_x": pad_x, "pad_y": pad_y,
            "radius": radius, "check_col": check_col, "has_checks": has_checks,
        }
        self._row_bounds = []
        for index in range(len(self.items)):
            top = pad_y + index * row_h
            self._row_bounds.append((top, top + row_h))
        canvas.bind("<Motion>", self._on_motion)
        canvas.bind("<Leave>", self._on_leave)
        canvas.bind("<ButtonRelease-1>", self._on_release)
        win.bind("<Escape>", lambda e: self.close())
        win.bind("<FocusOut>", self._on_focus_out, add="+")
        win.geometry(f"{width}x{height}+{int(x)}+{int(y)}")
        self._redraw()
        win.deiconify()
        win.lift()
        win.update_idletasks()
        try:
            win.focus_force()
        except Exception:
            pass

    def _redraw(self):
        canvas = self._canvas
        layout = self._layout
        if canvas is None or layout is None:
            return
        colors = layout["colors"]
        width, height = layout["width"], layout["height"]
        row_h, pad_x, pad_y = layout["row_h"], layout["pad_x"], layout["pad_y"]
        radius, check_col = layout["radius"], layout["check_col"]
        canvas.delete("all")
        _round_rect(
            canvas, 1, 1, width - 1, height - 1, radius,
            fill=colors["menu_bg"], outline=colors["border"], width=1,
        )
        for index, item in enumerate(self.items):
            top = pad_y + index * row_h
            if index == self._hover:
                _round_rect(
                    canvas, max(2, pad_x - 8), top + 2, width - max(2, pad_x - 8), top + row_h - 2,
                    max(4, radius - 3), fill=colors["menu_active_bg"], outline="",
                )
            cy = top + row_h / 2.0
            if layout["has_checks"] and item["type"] == "checkbutton":
                try:
                    checked = bool(item["variable"].get())
                except Exception:
                    checked = False
                if checked:
                    canvas.create_text(
                        pad_x, cy, text="\ue73e", anchor="w", fill=colors["accent"],
                        font=(ICON_FONT, max(10, int(round(10 * CURRENT_DPI_SCALE))), "normal"),
                    )
            canvas.create_text(
                pad_x + check_col, cy, text=item["label"], anchor="w",
                fill=colors["menu_fg"], font=UI_FONT,
            )

    def _row_at(self, y):
        for index, (top, bottom) in enumerate(self._row_bounds):
            if top <= y < bottom:
                return index
        return -1

    def _on_motion(self, event=None):
        index = self._row_at(event.y) if event is not None else -1
        if index != self._hover:
            self._hover = index
            self._redraw()

    def _on_leave(self, event=None):
        if self._hover != -1:
            self._hover = -1
            self._redraw()

    def _on_focus_out(self, event=None):
        win = self._window
        if win is None:
            return
        def check():
            if self._window is not win:
                return
            try:
                # 仅当焦点离开整个应用时关闭；应用内切换由点击事件处理。
                if self.parent.focus_get() is None:
                    self.close()
            except Exception:
                pass
        try:
            win.after(80, check)
        except Exception:
            pass

    def _on_release(self, event=None):
        index = self._row_at(event.y) if event is not None else -1
        if index < 0:
            self.close()
            return
        item = self.items[index]
        self.close()
        try:
            self.parent.focus_set()
        except Exception:
            pass
        try:
            if item["type"] == "checkbutton":
                variable = item["variable"]
                variable.set(not bool(variable.get()))
            callback = item.get("command")
            if callback:
                callback()
        except Exception:
            pass


class ComboArrow(tk.Label):
    """覆盖在下拉框右侧的内部单箭头，不阻塞原下拉框边框。"""

    def __init__(self, master, command=None):
        super().__init__(
            master, image=_ARROW_IMAGE, bg=CURRENT_COLORS["entry_bg"],
            bd=0, highlightthickness=0, takefocus=0, cursor="hand2",
        )
        self._command = command
        self._colors = CURRENT_COLORS
        self.bind("<Button-1>", self._on_click, add="+")

    def _on_click(self, event=None):
        if self._command:
            self._command()
        return "break"

    def apply_theme(self, colors):
        self._colors = colors
        self.configure(bg=colors["entry_bg"], image=_ARROW_IMAGE)


class ComboWrapper(tk.Frame):
    """下拉框外圈：正常与卡片同色，鼠标进入时显示均匀的 2 像素强调色边框。"""

    def __init__(self, master):
        self._colors = CURRENT_COLORS
        self._hover = False
        super().__init__(
            master, bg=self._colors["card_bg"], bd=0,
            highlightthickness=0, highlightbackground=self._colors["card_bg"],
        )

    def set_hover(self, hovering):
        self._hover = bool(hovering)
        try:
            self.configure(
                highlightbackground=self._colors["accent"] if self._hover else self._colors["card_bg"]
            )
        except Exception:
            pass

    def apply_theme(self, colors):
        self._colors = colors
        self.configure(
            bg=colors["card_bg"],
            highlightbackground=colors["accent"] if self._hover else colors["card_bg"],
        )


class ThemeToggle(tk.Canvas):
    """右上角明暗模式图标：浅色显示太阳，深色显示月亮。"""

    def __init__(self, master, command=None, **kwargs):
        self._px = max(28, int(round(32 * CURRENT_DPI_SCALE)))
        super().__init__(
            master, width=self._px, height=self._px,
            highlightthickness=0, bd=0, cursor="hand2", takefocus=0, **kwargs,
        )
        self._command = command
        self._mode = MODE_LIGHT
        self._colors = CURRENT_COLORS
        self._hover = False
        self.bind("<Enter>", self._on_enter, add="+")
        self.bind("<Leave>", self._on_leave, add="+")
        self.bind("<ButtonRelease-1>", self._on_click, add="+")
        self._draw()

    def set_mode(self, mode: str):
        self._mode = mode if mode in (MODE_LIGHT, MODE_DARK) else MODE_LIGHT
        self._draw()

    def apply_theme(self, colors: dict):
        self._colors = colors
        self._draw()

    def _on_enter(self, event=None):
        self._hover = True
        self._draw()

    def _on_leave(self, event=None):
        self._hover = False
        self._draw()

    def _on_click(self, event=None):
        if self._command:
            self._command()

    def _draw(self):
        try:
            self.delete("all")
            colors = self._colors
            s = float(self._px)
            cx = cy = s / 2.0
            self.configure(bg=colors["bg"])
            if self._hover:
                self.create_oval(3, 3, s - 3, s - 3, fill=colors["button_active_bg"], outline="")
            glyph = "\ue706" if self._mode == MODE_LIGHT else "\ue708"
            size = max(12, int(round(12 * CURRENT_DPI_SCALE)))
            self.create_text(
                cx, cy, text=glyph, fill=colors["fg"],
                font=(ICON_FONT, size, "normal"), anchor="center",
            )
        except Exception:
            pass


class PasswordEntry(ttk.Frame):
    """带明暗显示按钮的密码输入框；聚焦期间强制切换到英文键盘布局。"""

    def __init__(self, master, textvariable=None, **kwargs):
        super().__init__(master, style="Card.TFrame", **kwargs)
        self.var = textvariable if textvariable is not None else tk.StringVar()
        self._colors = CURRENT_COLORS
        self._visible = False
        self._hover = False
        self._focus_after_id = None
        self._ime_hwnd = None
        self._ime_old = None
        self._imm_assoc = None
        self._imm_restore_default = None
        self.entry = ttk.Entry(
            self, textvariable=self.var, show="•", style="Password.TEntry",
        )
        self.entry.grid(row=0, column=0, sticky="nsew")
        self.rowconfigure(0, weight=1)
        self.columnconfigure(0, weight=1)
        scale = CURRENT_DPI_SCALE
        self._eye_w = max(22, int(round(27 * scale)))
        self._eye_h = max(18, int(round(22 * scale)))
        self.eye = tk.Canvas(
            self, width=self._eye_w, height=self._eye_h,
            highlightthickness=0, bd=0, cursor="hand2", takefocus=0,
            bg=self._colors["entry_bg"],
        )
        self.eye._theme_managed = True
        self.eye.place(relx=1.0, x=-max(2, int(round(3 * scale))), rely=0.5, anchor="e")
        self.eye.bind("<ButtonRelease-1>", self._toggle_visibility)
        self.eye.bind("<Enter>", self._on_eye_enter, add="+")
        self.eye.bind("<Leave>", self._on_eye_leave, add="+")
        self.entry.bind("<FocusIn>", self._on_focus_in, add="+")
        self.entry.bind("<FocusOut>", self._on_focus_out, add="+")
        self.entry.bind("<Destroy>", lambda e: self._restore_keyboard_layout(), add="+")
        self._draw_eye()

    def _on_focus_in(self, event=None):
        self._cancel_pending_force()
        self._disable_ime_input()
        self._focus_after_id = self.entry.after_idle(self._ensure_ime_disabled)

    def _on_focus_out(self, event=None):
        self._cancel_pending_force()
        self._restore_keyboard_layout()

    def _cancel_pending_force(self):
        if self._focus_after_id is not None:
            try:
                self.entry.after_cancel(self._focus_after_id)
            except Exception:
                pass
            self._focus_after_id = None

    def _ensure_ime_disabled(self):
        self._focus_after_id = None
        if sys.platform != "win32":
            return
        try:
            if self.entry.focus_get() is not self.entry:
                return
        except Exception:
            return
        self._disable_ime_input()

    def _disable_ime_input(self):
        """仅解除密码框窗口的输入法关联，不切换系统键盘布局。"""
        if sys.platform != "win32":
            return
        try:
            import ctypes
            user32 = ctypes.WinDLL("user32", use_last_error=True)
            user32.GetFocus.restype = ctypes.c_void_p
            imm32 = ctypes.WinDLL("imm32")
            associate = imm32.ImmAssociateContext
            associate.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
            associate.restype = ctypes.c_void_p
            restore_default = imm32.ImmAssociateContextEx
            restore_default.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_ulong]
            restore_default.restype = ctypes.c_int
            hwnd = int(user32.GetFocus() or 0)
            if not hwnd:
                return
            if self._ime_hwnd is None:
                old = associate(hwnd, None)
                self._ime_hwnd = hwnd
                self._ime_old = old
            else:
                associate(hwnd, None)
            self._imm_assoc = associate
            self._imm_restore_default = restore_default
        except Exception:
            pass

    def _restore_keyboard_layout(self):
        if sys.platform != "win32" or self._ime_hwnd is None:
            return
        try:
            if self._ime_old and self._imm_assoc is not None:
                self._imm_assoc(self._ime_hwnd, self._ime_old)
            elif self._imm_restore_default is not None:
                # IACE_DEFAULT：恢复该窗口的默认输入法上下文。
                self._imm_restore_default(self._ime_hwnd, None, 0x0010)
        except Exception:
            pass
        self._ime_hwnd = None
        self._ime_old = None
        self._imm_assoc = None
        self._imm_restore_default = None

    def _on_eye_enter(self, event=None):
        self._hover = True
        self._draw_eye()

    def _on_eye_leave(self, event=None):
        self._hover = False
        self._draw_eye()

    def _toggle_visibility(self, event=None):
        self._visible = not self._visible
        self.entry.configure(show="" if self._visible else "•")
        self._draw_eye()
        try:
            self.entry.focus_set()
        except Exception:
            pass
        return "break"

    def _draw_eye(self):
        try:
            self.eye.delete("all")
            colors = self._colors
            bg = colors["entry_bg"]
            self.eye.configure(bg=bg)
            w, h = self._eye_w, self._eye_h
            color = colors["accent"] if (self._visible or self._hover) else colors["muted"]
            glyph = "\ue7b3" if self._visible else "\ued1a"
            size = max(9, int(round(9 * CURRENT_DPI_SCALE)))
            self.eye.create_text(
                w / 2.0, h / 2.0, text=glyph, fill=color,
                font=(ICON_FONT, size, "normal"), anchor="center",
            )
        except Exception:
            pass

    def apply_theme(self, colors: dict):
        self._colors = colors
        self._draw_eye()


class PlaceholderEntry(tk.Entry):
    def __init__(self, master, placeholder: str, **kwargs):
        self.placeholder = placeholder
        self._showing_placeholder = False
        self._select_all_pending = False
        self._hovered = False
        self._normal_bg = CURRENT_COLORS["entry_bg"]
        self._normal_fg = CURRENT_COLORS["entry_fg"]
        self._placeholder_fg = CURRENT_COLORS["placeholder_fg"]
        kwargs.pop("bg", None)
        kwargs.pop("fg", None)
        kwargs.pop("insertbackground", None)
        super().__init__(master, bg=self._normal_bg, fg=self._normal_fg,
                         insertbackground=self._normal_fg,
                         disabledbackground=CURRENT_COLORS["bg"],
                         disabledforeground=CURRENT_COLORS["muted"], **kwargs)
        self.bind("<FocusIn>", self._on_focus_in)
        self.bind("<FocusOut>", self._on_focus_out)
        self.bind("<Button-1>", self._on_click_select_all, add="+")
        self._show_placeholder()

    def apply_theme(self, colors):
        self._normal_bg = colors["entry_bg"]
        self._normal_fg = colors["entry_fg"]
        self._placeholder_fg = colors["placeholder_fg"]
        border = colors["accent"] if self._hovered else colors["entry_border"]
        self.config(
            disabledbackground=colors["bg"], disabledforeground=colors["muted"],
            relief="flat", bd=0, highlightthickness=1,
            highlightbackground=border, highlightcolor=colors["accent"],
        )
        if self._showing_placeholder:
            self.config(bg=self._normal_bg, fg=self._placeholder_fg, insertbackground=self._normal_fg)
        else:
            self.config(bg=self._normal_bg, fg=self._normal_fg, insertbackground=self._normal_fg)

    def _show_placeholder(self):
        self._showing_placeholder = True
        self._select_all_pending = False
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
        if self._select_all_pending:
            self.after_idle(self._select_all_once)

    def _on_focus_out(self, event=None):
        if not self.get().strip():
            self._show_placeholder()
        else:
            self._select_all_pending = True

    def _on_click_select_all(self, event=None):
        if self._showing_placeholder or not self._select_all_pending:
            return None
        self.focus_set()
        self._select_all_once()
        return "break"

    def _select_all_once(self):
        if not self._select_all_pending or self._showing_placeholder or not self.get():
            return
        self.selection_range(0, tk.END)
        self.icursor(tk.END)
        self._select_all_pending = False

    def set_value(self, value: Optional[str]):
        if value is None or not str(value).strip() or str(value).strip() == self.placeholder:
            self._show_placeholder()
        else:
            self._showing_placeholder = False
            self._select_all_pending = True
            self.delete(0, tk.END)
            self.insert(0, str(value).strip())
            self.config(bg=self._normal_bg, fg=self._normal_fg)

    def get_value(self) -> str:
        if self._showing_placeholder:
            return self.placeholder
        v = self.get().strip()
        return v if v else self.placeholder


def _create_check_images(root: tk.Misc):
    return tuple(tk.PhotoImage(width=24, height=18) for _ in range(4))


def _create_arrow_image(root: tk.Misc):
    return tk.PhotoImage(width=18, height=18)


def _paint_arrow_image(image: tk.PhotoImage, color: str, bg: str):
    size = 18
    fg_rgb = tuple(int(color[i:i + 2], 16) for i in (1, 3, 5))
    bg_rgb = tuple(int(bg[i:i + 2], 16) for i in (1, 3, 5))
    segments = (((5.0, 7.0), (9.0, 11.0)), ((9.0, 11.0), (13.0, 7.0)))
    ss = 4

    def dist_segment(px, py, a, b):
        ax, ay = a
        bx, by = b
        dx, dy = bx - ax, by - ay
        t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy)))
        return math.hypot(px - (ax + t * dx), py - (ay + t * dy))

    rows = []
    for y in range(size):
        row = []
        for x in range(size):
            inside = 0
            for sy in range(ss):
                for sx in range(ss):
                    px = x + (sx + 0.5) / ss
                    py = y + (sy + 0.5) / ss
                    if min(dist_segment(px, py, a, b) for a, b in segments) <= 0.75:
                        inside += 1
            alpha = inside / (ss * ss)
            rgb = tuple(int(round(bg_rgb[i] + (fg_rgb[i] - bg_rgb[i]) * alpha)) for i in range(3))
            row.append("#%02X%02X%02X" % rgb)
        rows.append(row)
    _put_runs(image, rows)


def _put_runs(image: tk.PhotoImage, rows):
    for y, row in enumerate(rows):
        x = 0
        n = len(row)
        while x < n:
            color = row[x]
            end = x + 1
            while end < n and row[end] == color:
                end += 1
            image.put(color, to=(x, y, end, y + 1))
            x = end


def _paint_check_images(images, colors: dict):
    unchecked, checked, hover_unchecked, hover_checked = images
    size = 18
    width = 24
    radius = 4.5
    bg = colors["check_bg"]
    border = colors["check_border"]
    accent = colors["accent"]
    fg = colors["check_fg"]

    def inside(x, y, inset=0.0):
        left = top = inset
        right = bottom = size - inset
        r = max(0.0, radius - inset)
        if x < left or x >= right or y < top or y >= bottom:
            return False
        px = min(max(x + 0.5, left + r), right - r)
        py = min(max(y + 0.5, top + r), bottom - r)
        return (x + 0.5 - px) ** 2 + (y + 0.5 - py) ** 2 <= r * r

    def box_rows(fill, outline):
        rows = []
        for y in range(size):
            row = [bg] * width
            for x in range(size):
                if not inside(x, y):
                    continue
                row[x] = fill if inside(x, y, 1.0) else outline
            rows.append(row)
        return rows

    def rgb(color):
        return tuple(int(color[i:i + 2], 16) for i in (1, 3, 5))

    def seg_dist(px, py, a, b):
        ax, ay = a
        bx, by = b
        dx, dy = bx - ax, by - ay
        t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy)))
        return math.hypot(px - (ax + t * dx), py - (ay + t * dy))

    segments = (((4.5, 9.0), (8.0, 12.5)), ((8.0, 12.5), (14.0, 5.5)))
    fg_rgb = rgb(fg)
    unchecked_rows = box_rows(bg, border)
    hover_unchecked_rows = box_rows(colors["button_active_bg"], border)
    checked_rows = box_rows(accent, accent)
    hover_checked_rows = box_rows(colors["accent_hover"], colors["accent_hover"])
    for rows, base_color in ((checked_rows, accent), (hover_checked_rows, colors["accent_hover"])):
        base_rgb = rgb(base_color)
        for y in range(4, size - 3):
            for x in range(3, size - 2):
                inside_count = 0
                for sy in range(4):
                    for sx in range(4):
                        px = x + (sx + 0.5) / 4.0
                        py = y + (sy + 0.5) / 4.0
                        if min(seg_dist(px, py, a, b) for a, b in segments) <= 0.7:
                            inside_count += 1
                alpha = inside_count / 16.0
                if alpha > 0:
                    mixed = tuple(int(round(base_rgb[i] + (fg_rgb[i] - base_rgb[i]) * alpha)) for i in range(3))
                    rows[y][x] = "#%02X%02X%02X" % mixed
    _put_runs(unchecked, unchecked_rows)
    _put_runs(checked, checked_rows)
    _put_runs(hover_unchecked, hover_unchecked_rows)
    _put_runs(hover_checked, hover_checked_rows)


def _configure_styles(style: ttk.Style, colors: dict, dpi_scale: float):
    pad = max(1, int(round(dpi_scale)))
    btn_pad_x = int(11 * pad)
    btn_pad_y = int(4 * pad)
    entry_pad = (int(5 * pad), int(2 * pad), int(5 * pad), int(2 * pad))
    combo_pad = (int(5 * pad), int(2 * pad), int(16 * pad), int(2 * pad))
    card_bg = colors["card_bg"]

    style.configure(".", font=UI_FONT, background=colors["bg"], foreground=colors["fg"])
    style.configure("TFrame", background=colors["bg"])
    style.configure("TLabel", background=colors["bg"], foreground=colors["fg"], font=UI_FONT)
    style.configure("Hint.TLabel", background=colors["bg"], foreground=colors["muted"], font=UI_FONT_SMALL)
    style.configure("Status.TLabel", background=colors["bg"], foreground=colors["log_user"], font=UI_FONT_BOLD)
    style.configure("Danger.TLabel", background=colors["bg"], foreground=colors["log_error"], font=UI_FONT_BOLD)
    style.configure("MenuBar.TFrame", background=colors["bg"])
    style.configure("MenuBar.TButton", background=colors["bg"], foreground=colors["fg"],
                    font=UI_FONT, padding=(int(12 * pad), int(6 * pad)),
                    relief="flat", borderwidth=0, focuscolor=colors["bg"],
                    lightcolor=colors["bg"], darkcolor=colors["bg"], bordercolor=colors["bg"])
    style.map("MenuBar.TButton",
              background=[("active", colors["button_active_bg"]), ("pressed", colors["button_active_bg"])],
              foreground=[("active", colors["fg"])])
    style.configure("Link.TLabel", background=colors["bg"], foreground=colors["accent"], font=UI_FONT_BOLD)
    style.map("Link.TLabel", foreground=[("active", colors["accent_hover"])])

    style.configure("Card.TFrame", background=card_bg)
    style.configure("Card.TLabel", background=card_bg, foreground=colors["fg"], font=UI_FONT)
    style.configure("CardHint.TLabel", background=card_bg, foreground=colors["muted"], font=UI_FONT_SMALL)
    style.configure(
        "Card.TLabelframe", background=card_bg,
        bordercolor=colors["card_border"], lightcolor=colors["card_border"],
        darkcolor=colors["card_border"], relief="solid", borderwidth=1,
    )
    style.configure(
        "Card.TLabelframe.Label", background=card_bg,
        foreground=colors["fg"], font=UI_FONT_BOLD,
    )
    style.configure("TLabelframe", background=colors["bg"], bordercolor=colors["border"], relief="solid", borderwidth=1)
    style.configure("TLabelframe.Label", background=colors["bg"], foreground=colors["fg"], font=UI_FONT_BOLD)

    style.configure("TCheckbutton", background=colors["bg"], foreground=colors["fg"], font=UI_FONT,
                    focuscolor=colors["bg"])
    style.map("TCheckbutton", background=[("active", colors["bg"])],
              foreground=[("disabled", colors["disabled_fg"])])
    check_pad_y = max(3, int(round(3.3 * dpi_scale)))
    style.configure("Card.TCheckbutton", background=card_bg, foreground=colors["fg"], font=UI_FONT,
                    focuscolor=card_bg, padding=(0, check_pad_y))
    style.map("Card.TCheckbutton", background=[("active", card_bg)],
              foreground=[("disabled", colors["disabled_fg"])])

    style.configure("TButton", font=UI_FONT, padding=(btn_pad_x, btn_pad_y),
                    background=colors["button_bg"], foreground=colors["button_fg"],
                    bordercolor=colors["button_border"], lightcolor=colors["button_bg"],
                    darkcolor=colors["button_bg"], relief="solid", borderwidth=1)
    style.map("TButton",
              background=[("active", colors["button_active_bg"]), ("pressed", colors["button_active_bg"])],
              foreground=[("disabled", colors["disabled_fg"])],
              bordercolor=[("active", colors["accent"]), ("focus", colors["accent"])])

    style.configure("Accent.TButton", font=UI_FONT_BOLD, padding=(btn_pad_x, btn_pad_y),
                    background=colors["accent"], foreground=colors["accent_fg"],
                    bordercolor=colors["accent"], lightcolor=colors["accent"],
                    darkcolor=colors["accent"], relief="solid", borderwidth=1)
    style.map("Accent.TButton",
              background=[("active", colors["accent_hover"]), ("pressed", colors["accent_hover"])],
              foreground=[("disabled", colors["disabled_fg"])],
              bordercolor=[("disabled", colors["button_border"])],
              lightcolor=[("disabled", colors["button_border"])],
              darkcolor=[("disabled", colors["button_border"])])

    style.configure("TEntry", padding=entry_pad,
                    fieldbackground=colors["entry_bg"], foreground=colors["entry_fg"],
                    insertcolor=colors["entry_fg"],
                    bordercolor=colors["entry_border"], lightcolor=colors["entry_border"],
                    darkcolor=colors["entry_border"], relief="solid", borderwidth=1)
    style.map("TEntry",
              fieldbackground=[("disabled", card_bg), ("readonly", colors["entry_bg"])],
              foreground=[("disabled", colors["disabled_fg"])],
              bordercolor=[("focus", colors["accent"])])

    password_padding = (entry_pad[0], entry_pad[1],
                        entry_pad[2] + int(27 * dpi_scale), entry_pad[3])
    style.configure("Password.TEntry", padding=password_padding,
                    fieldbackground=colors["entry_bg"], foreground=colors["entry_fg"],
                    insertcolor=colors["entry_fg"], selectbackground=colors["select_bg"],
                    selectforeground=colors["select_fg"],
                    bordercolor=colors["entry_border"], lightcolor=colors["entry_border"],
                    darkcolor=colors["entry_border"], relief="solid", borderwidth=1)
    style.map("Password.TEntry",
              fieldbackground=[("disabled", card_bg), ("readonly", colors["entry_bg"])],
              foreground=[("disabled", colors["disabled_fg"])],
              selectbackground=[("disabled", card_bg)],
              selectforeground=[("disabled", colors["disabled_fg"])],
              bordercolor=[("focus", colors["accent"])])

    style.configure("TCombobox", padding=combo_pad,
                    fieldbackground=colors["entry_bg"], foreground=colors["entry_fg"],
                    selectbackground=colors["entry_bg"], selectforeground=colors["entry_fg"],
                    background=colors["entry_bg"], arrowcolor=colors["muted"],
                    arrowsize=max(12, int(8 * pad)),
                    bordercolor=colors["entry_border"], lightcolor=colors["entry_border"],
                    darkcolor=colors["entry_border"], relief="solid", borderwidth=1)
    style.map("TCombobox",
              fieldbackground=[("readonly", colors["entry_bg"]), ("disabled", card_bg)],
              foreground=[("readonly", colors["entry_fg"]), ("disabled", colors["disabled_fg"])],
              selectbackground=[("readonly", colors["entry_bg"]), ("focus", colors["entry_bg"]),
                                ("!disabled", colors["entry_bg"])],
              selectforeground=[("readonly", colors["entry_fg"]), ("focus", colors["entry_fg"]),
                                ("!disabled", colors["entry_fg"])],
              bordercolor=[("focus", colors["accent"])])
    style.configure("Hover.TEntry", fieldbackground=colors["entry_bg"], foreground=colors["entry_fg"],
                    insertcolor=colors["entry_fg"], bordercolor=colors["accent"],
                    lightcolor=colors["accent"], darkcolor=colors["accent"])
    style.configure("Hover.Password.TEntry", fieldbackground=colors["entry_bg"], foreground=colors["entry_fg"],
                    insertcolor=colors["entry_fg"], selectbackground=colors["select_bg"],
                    selectforeground=colors["select_fg"], bordercolor=colors["accent"],
                    lightcolor=colors["accent"], darkcolor=colors["accent"])
    style.configure("Hover.TCombobox", fieldbackground=colors["entry_bg"], foreground=colors["entry_fg"],
                    selectbackground=colors["entry_bg"], selectforeground=colors["entry_fg"],
                    background=colors["entry_bg"], arrowcolor=colors["accent"],
                    bordercolor=colors["accent"], lightcolor=colors["accent"], darkcolor=colors["accent"])
    style.configure("Hover.TEntry", padding=entry_pad,
                    fieldbackground=colors["entry_bg"], foreground=colors["entry_fg"],
                    insertcolor=colors["entry_fg"], bordercolor=colors["accent"],
                    lightcolor=colors["accent"], darkcolor=colors["accent"],
                    relief="solid", borderwidth=1)
    style.configure("Hover.Password.TEntry", padding=password_padding,
                    fieldbackground=colors["entry_bg"], foreground=colors["entry_fg"],
                    insertcolor=colors["entry_fg"], selectbackground=colors["select_bg"],
                    selectforeground=colors["select_fg"], bordercolor=colors["accent"],
                    lightcolor=colors["accent"], darkcolor=colors["accent"],
                    relief="solid", borderwidth=1)
    style.configure("Hover.TCombobox", padding=combo_pad,
                    fieldbackground=colors["entry_bg"], foreground=colors["entry_fg"],
                    selectbackground=colors["entry_bg"], selectforeground=colors["entry_fg"],
                    background=colors["entry_bg"], arrowcolor=colors["accent"],
                    bordercolor=colors["accent"], lightcolor=colors["accent"],
                    darkcolor=colors["accent"], relief="solid", borderwidth=1)

    style.configure("Vertical.TScrollbar",
                    background=colors["button_bg"], troughcolor=colors["bg"],
                    bordercolor=colors["bg"], arrowcolor=colors["fg"],
                    lightcolor=colors["button_bg"], darkcolor=colors["button_bg"])
    style.map("Vertical.TScrollbar",
              background=[("active", colors["button_active_bg"])])

    style.configure("TPanedwindow", background=colors["bg"])
    style.configure("Sash", sashthickness=int(6 * pad), gripcount=0, background=colors["bg"])


def _configure_style_colors(style: ttk.Style, colors: dict):
    """动画帧只更新颜色，不改动字体、内边距或布局参数。"""
    card_bg = colors["card_bg"]
    style.configure(".", background=colors["bg"], foreground=colors["fg"])
    style.configure("TFrame", background=colors["bg"])
    style.configure("TLabel", background=colors["bg"], foreground=colors["fg"])
    style.configure("Hint.TLabel", background=colors["bg"], foreground=colors["muted"])
    style.configure("Status.TLabel", background=colors["bg"], foreground=colors["log_user"])
    style.configure("Danger.TLabel", background=colors["bg"], foreground=colors["log_error"])
    style.configure("MenuBar.TFrame", background=colors["bg"])
    style.configure("MenuBar.TButton", background=colors["bg"], foreground=colors["fg"],
                    focuscolor=colors["bg"], lightcolor=colors["bg"],
                    darkcolor=colors["bg"], bordercolor=colors["bg"])
    style.map("MenuBar.TButton",
              background=[("active", colors["button_active_bg"]), ("pressed", colors["button_active_bg"])],
              foreground=[("active", colors["fg"])])
    style.configure("Link.TLabel", background=colors["bg"], foreground=colors["accent"])
    style.map("Link.TLabel", foreground=[("active", colors["accent_hover"])])

    style.configure("Card.TFrame", background=card_bg)
    style.configure("Card.TLabel", background=card_bg, foreground=colors["fg"])
    style.configure("CardHint.TLabel", background=card_bg, foreground=colors["muted"])
    style.configure("Card.TLabelframe", background=card_bg,
                    bordercolor=colors["card_border"], lightcolor=colors["card_border"],
                    darkcolor=colors["card_border"])
    style.configure("Card.TLabelframe.Label", background=card_bg, foreground=colors["fg"])
    style.configure("TLabelframe", background=colors["bg"], bordercolor=colors["border"])
    style.configure("TLabelframe.Label", background=colors["bg"], foreground=colors["fg"])

    style.configure("TCheckbutton", background=colors["bg"], foreground=colors["fg"],
                    focuscolor=colors["bg"])
    style.map("TCheckbutton", background=[("active", colors["bg"])],
              foreground=[("disabled", colors["disabled_fg"])])
    style.configure("Card.TCheckbutton", background=card_bg, foreground=colors["fg"],
                    focuscolor=card_bg)
    style.map("Card.TCheckbutton", background=[("active", card_bg)],
              foreground=[("disabled", colors["disabled_fg"])])

    style.configure("TButton", background=colors["button_bg"], foreground=colors["button_fg"],
                    bordercolor=colors["button_border"], lightcolor=colors["button_bg"],
                    darkcolor=colors["button_bg"])
    style.map("TButton",
              background=[("active", colors["button_active_bg"]), ("pressed", colors["button_active_bg"])],
              foreground=[("disabled", colors["disabled_fg"])],
              bordercolor=[("active", colors["accent"]), ("focus", colors["accent"])])
    style.configure("Accent.TButton", background=colors["accent"], foreground=colors["accent_fg"],
                    bordercolor=colors["accent"], lightcolor=colors["accent"],
                    darkcolor=colors["accent"])
    style.map("Accent.TButton",
              background=[("active", colors["accent_hover"]), ("pressed", colors["accent_hover"])],
              foreground=[("disabled", colors["disabled_fg"])],
              bordercolor=[("disabled", colors["button_border"])],
              lightcolor=[("disabled", colors["button_border"])],
              darkcolor=[("disabled", colors["button_border"])])

    style.configure("TEntry", fieldbackground=colors["entry_bg"], foreground=colors["entry_fg"],
                    insertcolor=colors["entry_fg"], bordercolor=colors["entry_border"],
                    lightcolor=colors["entry_border"], darkcolor=colors["entry_border"])
    style.map("TEntry",
              fieldbackground=[("disabled", card_bg), ("readonly", colors["entry_bg"])],
              foreground=[("disabled", colors["disabled_fg"])],
              bordercolor=[("focus", colors["accent"])])
    style.configure("Password.TEntry", fieldbackground=colors["entry_bg"], foreground=colors["entry_fg"],
                    insertcolor=colors["entry_fg"], selectbackground=colors["select_bg"],
                    selectforeground=colors["select_fg"], bordercolor=colors["entry_border"],
                    lightcolor=colors["entry_border"], darkcolor=colors["entry_border"])
    style.map("Password.TEntry",
              fieldbackground=[("disabled", card_bg), ("readonly", colors["entry_bg"])],
              foreground=[("disabled", colors["disabled_fg"])],
              selectbackground=[("disabled", card_bg)],
              selectforeground=[("disabled", colors["disabled_fg"])],
              bordercolor=[("focus", colors["accent"])])
    style.configure("TCombobox", fieldbackground=colors["entry_bg"], foreground=colors["entry_fg"],
                    selectbackground=colors["entry_bg"], selectforeground=colors["entry_fg"],
                    background=colors["entry_bg"], arrowcolor=colors["muted"],
                    bordercolor=colors["entry_border"], lightcolor=colors["entry_border"],
                    darkcolor=colors["entry_border"])
    style.map("TCombobox",
              fieldbackground=[("readonly", colors["entry_bg"]), ("disabled", card_bg)],
              foreground=[("readonly", colors["entry_fg"]), ("disabled", colors["disabled_fg"])],
              selectbackground=[("readonly", colors["entry_bg"]), ("focus", colors["entry_bg"]),
                                ("!disabled", colors["entry_bg"])],
              selectforeground=[("readonly", colors["entry_fg"]), ("focus", colors["entry_fg"]),
                                ("!disabled", colors["entry_fg"])],
              bordercolor=[("focus", colors["accent"])])
    style.configure("Vertical.TScrollbar", background=colors["button_bg"], troughcolor=colors["bg"],
                    bordercolor=colors["bg"], arrowcolor=colors["fg"],
                    lightcolor=colors["button_bg"], darkcolor=colors["button_bg"])
    style.map("Vertical.TScrollbar", background=[("active", colors["button_active_bg"])])
    style.configure("TPanedwindow", background=colors["bg"])
    style.configure("Sash", background=colors["bg"])


def _install_check_layout(style: ttk.Style):
    if _CHECK_IMAGES is None:
        return
    unchecked, checked, hover_unchecked, hover_checked = _CHECK_IMAGES
    try:
        style.element_create(
            "AutoScroll.Checkbutton.indicator", "image",
            unchecked,
            ("selected", checked),
            ("active", hover_unchecked),
            ("selected", "active", hover_checked),
            border=0, sticky="w",
        )
    except Exception:
        pass
    try:
        style.layout("Card.TCheckbutton", [
            ("Checkbutton.padding", {"sticky": "nswe", "children": [
                ("AutoScroll.Checkbutton.indicator", {"side": "left", "sticky": ""}),
                ("Checkbutton.focus", {"side": "left", "sticky": "w", "children": [
                    ("Checkbutton.label", {"sticky": "nswe"})
                ]})
            ]})
        ])
    except Exception:
        pass


def apply_theme(root: tk.Tk, style: ttk.Style, theme_name: str,
                colors: Optional[dict] = None, color_only: bool = False) -> dict:
    global CURRENT_COLORS, CURRENT_THEME_NAME, _CHECK_IMAGES
    if theme_name not in THEME_COLORS:
        theme_name = THEME_WIN11_LIGHT
    colors = colors if colors is not None else THEME_COLORS[theme_name]
    CURRENT_COLORS = colors
    CURRENT_THEME_NAME = theme_name

    if _CHECK_IMAGES is not None:
        _paint_check_images(_CHECK_IMAGES, colors)
    if _ARROW_IMAGE is not None:
        _paint_arrow_image(_ARROW_IMAGE, colors["muted"], colors["entry_bg"])

    try:
        root.configure(bg=colors["bg"])
    except Exception:
        pass
    if not color_only:
        set_title_bar_dark(root, theme_mode(theme_name) == MODE_DARK)
    set_title_bar_colors(root, colors)

    if not color_only:
        root.option_add("*Menu.background", colors["menu_bg"])
        root.option_add("*Menu.foreground", colors["menu_fg"])
        root.option_add("*Menu.activeBackground", colors["menu_active_bg"])
        root.option_add("*Menu.activeForeground", colors["menu_active_fg"])
        root.option_add("*Menu.disabledForeground", colors["disabled_fg"])
        root.option_add("*TCombobox*Listbox.background", colors["entry_bg"])
        root.option_add("*TCombobox*Listbox.foreground", colors["entry_fg"])
        root.option_add("*TCombobox*Listbox.selectBackground", colors["select_bg"])
        root.option_add("*TCombobox*Listbox.selectForeground", colors["select_fg"])
        _configure_styles(style, colors, CURRENT_DPI_SCALE)
    else:
        _configure_style_colors(style, colors)

    def walk(w):
        try:
            if isinstance(w, RoundedCard):
                w.apply_theme(colors)
            elif isinstance(w, RoundedButton):
                w.apply_theme(colors)
            elif isinstance(w, ComboArrow):
                w.apply_theme(colors)
            elif isinstance(w, ComboWrapper):
                w.apply_theme(colors)
            elif isinstance(w, ThemeToggle):
                w.apply_theme(colors)
            elif isinstance(w, PasswordEntry):
                w.apply_theme(colors)
            elif isinstance(w, PlaceholderEntry):
                w.apply_theme(colors)
            elif isinstance(w, tk.Button):
                w.configure(
                    bg=colors["bg"], fg=colors["fg"],
                    activebackground=colors["button_active_bg"], activeforeground=colors["fg"],
                    disabledforeground=colors["disabled_fg"], highlightbackground=colors["bg"],
                )
            elif isinstance(w, tk.Entry):
                w.configure(bg=colors["entry_bg"], fg=colors["entry_fg"],
                            insertbackground=colors["entry_fg"],
                            disabledbackground=colors["bg"],
                            disabledforeground=colors["disabled_fg"])
            elif isinstance(w, tk.Canvas):
                if not getattr(w, "_theme_managed", False):
                    w.configure(bg=colors["canvas_bg"])
            elif isinstance(w, tk.Menu):
                w.configure(
                    bg=colors["menu_bg"], fg=colors["menu_fg"],
                    activebackground=colors["menu_active_bg"],
                    activeforeground=colors["menu_active_fg"],
                    disabledforeground=colors["disabled_fg"],
                    selectcolor=colors["accent"],
                )
            elif isinstance(w, tk.Text):
                w.configure(
                    bg=colors["log_bg"], fg=colors["log_fg"],
                    insertbackground=colors["log_fg"],
                    selectbackground=colors["select_bg"],
                    selectforeground=colors["select_fg"],
                    highlightbackground=colors["border"],
                    highlightcolor=colors["accent"],
                )
                w.tag_config("info", foreground=colors["log_fg"])
                w.tag_config("user", foreground=colors["log_user"])
                w.tag_config("auto", foreground=colors["log_auto"])
                w.tag_config("error", foreground=colors["log_error"])
                w.tag_config("end", foreground=colors["log_end"])
        except Exception:
            pass
        try:
            for c in w.winfo_children():
                walk(c)
        except Exception:
            pass

    walk(root)
    return colors


def setup_theme(root: tk.Tk):
    global CURRENT_COLORS, CURRENT_DPI_SCALE, CURRENT_THEME_NAME
    global UI_FONT, UI_FONT_BOLD, UI_FONT_SMALL, ICON_FONT, _CHECK_IMAGES, _ARROW_IMAGE
    dpi = _detect_dpi(root)
    dpi_scale = max(0.75, min(2.5, dpi / 96.0))
    CURRENT_DPI_SCALE = dpi_scale
    try:
        root.tk.call("tk", "scaling", dpi / 72.0)
    except Exception:
        pass
    if dpi_scale >= 1.75:
        size = 11
    elif dpi_scale >= 1.35:
        size = 10
    else:
        size = 9
    UI_FONT = ("Microsoft YaHei UI", size)
    UI_FONT_BOLD = ("Microsoft YaHei UI", size, "bold")
    UI_FONT_SMALL = ("Microsoft YaHei UI", max(8, size - 1))
    try:
        families = set(tkfont.families(root))
        ICON_FONT = "Segoe Fluent Icons" if "Segoe Fluent Icons" in families else "Segoe MDL2 Assets"
    except Exception:
        ICON_FONT = "Segoe MDL2 Assets"
    root.option_add("*Font", UI_FONT)

    style = ttk.Style(root)
    style.theme_use("clam")

    images = _create_check_images(root)
    root._check_unchecked = images[0]
    root._check_checked = images[1]
    root._check_images = images
    _CHECK_IMAGES = images
    _install_check_layout(style)
    arrow = _create_arrow_image(root)
    root._combobox_arrow = arrow
    _ARROW_IMAGE = arrow
    try:
        style.layout("TCombobox", [
            ("Combobox.field", {"sticky": "nswe", "children": [
                ("Combobox.padding", {"sticky": "nswe", "children": [
                    ("Combobox.textarea", {"sticky": "nswe"})
                ]})
            ]}),
        ])
    except Exception:
        pass

    check_style = "Card.TCheckbutton"
    theme_name = theme_name_for(detect_system_mode())
    colors = apply_theme(root, style, theme_name)
    return style, dpi_scale, check_style, UI_FONT, UI_FONT_BOLD, UI_FONT_SMALL, colors, theme_name


def get_current_colors() -> dict:
    return CURRENT_COLORS
