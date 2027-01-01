#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
AutoScroll GUI
版本：0.12.16-beta
"""

from __future__ import annotations

import subprocess
import sys
import threading
import time
import re
import tkinter as tk
from pathlib import Path
from tkinter import ttk, filedialog, messagebox
from typing import Optional

from config_model import (
    ANTI_BG_WARNING,
    APP_VERSION,
    DEFAULT_PARAMS,
    DEFAULT_URL,
    LOG_MAX_LINES,
    MODE_CUSTOM,
    MODE_DISPLAY,
    MODE_QUICK,
    MODE_STANDARD,
    QUICK_PARAMS,
    RESOLUTION_PRESETS,
    SCROLL_MODE_CHOICES,
    SHUTDOWN_DELAY,
    RunState,
    TaskConfig,
    LogQueue,
    format_hours_value,
    get_app_dir,
    SETTINGS_EXPORT_FORMAT,
    SETTINGS_EXPORT_VERSION,
    load_exported_settings,
    load_settings,
    normalize_mode,
    safe_float,
    safe_int,
    save_settings_atomic,
)
from scroll_worker import ScrollWorker
from theme import (
    MODE_DARK,
    MODE_LIGHT,
    ComboArrow,
    ComboWrapper,
    PopupMenu,
    RoundedCard,
    RoundedButton,
    THEME_COLORS,
    PlaceholderEntry,
    PasswordEntry,
    ThemeToggle,
    ToolTip,
    blend_colors,
    setup_theme,
    apply_theme as apply_theme_colors,
    theme_mode,
    theme_name_for,
    get_current_colors,
    set_title_bar_dark,
)

UI_FONT = ("Microsoft YaHei UI", 10)
UI_FONT_BOLD = ("Microsoft YaHei UI", 10, "bold")
UI_FONT_SMALL = ("Microsoft YaHei UI", 9)


class App:
    def __init__(self, root: tk.Tk) -> None:
        global UI_FONT, UI_FONT_BOLD, UI_FONT_SMALL
        self.root = root
        self.app_dir = get_app_dir()
        self.settings_path = self.app_dir / "settings.json"
        self.log_path = self.app_dir / "auto_scroll.log"

        (self.style, self.dpi_scale, self.check_style,
         ui_font, ui_font_bold, ui_font_small, colors, sys_theme) = setup_theme(root)
        UI_FONT, UI_FONT_BOLD, UI_FONT_SMALL = ui_font, ui_font_bold, ui_font_small

        scale = max(0.75, self.dpi_scale)
        screen_w = root.winfo_screenwidth()
        screen_h = root.winfo_screenheight()
        logical_w = screen_w / scale
        logical_h = screen_h / scale

        win_logical_w = min(660, max(620, logical_w * 0.48))
        win_logical_h = min(820, max(560, logical_h * 0.78))
        win_w = int(win_logical_w * scale)
        win_h = int(win_logical_h * scale)
        x = max(0, int((screen_w - win_w) / 2))
        y = max(0, int((screen_h - win_h) / 2))
        self.root.geometry(f"{win_w}x{win_h}+{x}+{y}")

        min_w = int(440 * scale)
        min_h = int(min(520, logical_h * 0.55) * scale)
        self.root.minsize(max(480, min_w), max(380, min_h))
        self.root.title(f"AutoScroll {APP_VERSION}")

        self._default_res_name = "1280×800"
        self._default_vw = 1280
        self._default_vh = 800
        self._detect_default_resolution()

        self.log_queue = LogQueue(self.log_path)
        self.stop_event = threading.Event()

        self.worker: Optional[threading.Thread] = None
        self._current_worker: Optional[ScrollWorker] = None
        self._handled_finish = False
        self._running = False
        self._quitting = False
        self._tooltips: list[ToolTip] = []
        self._locked_widgets: list = []
        self._log_autoscroll_var = tk.BooleanVar(value=True)
        self._log_entries: list[tuple[str, str]] = []
        self._show_advanced_var = tk.BooleanVar(value=False)
        self._show_runtime_log_var = tk.BooleanVar(value=False)
        self.remember_var = tk.BooleanVar(value=False)
        self._pane_user_dragged = False
        self._saved_paned_pos: Optional[int] = None
        self._shutdown_deadline: Optional[float] = None
        self._log_hidden_sash: Optional[int] = None
        self._log_extra_width: Optional[int] = None
        self._geometry_with_log: Optional[str] = None
        self._theme_animation = None
        self._theme_anim_after = None
        self._theme_mode = theme_mode(sys_theme)

        self._build_ui()
        self._load_settings()
        self._apply_config_mode()
        self._on_resolution_change()
        self._sync_advanced_visibility()
        self._sync_runtime_log_visibility()
        self.apply_theme(theme_name_for(self._theme_mode), save=False)
        self._poll_queue()

    def _detect_default_resolution(self):
        scale = max(0.75, self.dpi_scale)
        sw = self.root.winfo_screenwidth()
        sh = self.root.winfo_screenheight()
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
            if (sw == w and sh == h) or (abs(lw - w) <= 6 and abs(lh - h) <= 6):
                self._default_res_name, self._default_vw, self._default_vh = name, w, h
                return
        best = ("1280×800", 1280, 800)
        best_score = 1e18
        for name, w, h in presets:
            diff = abs(lw - w) + abs(lh - h) * 1.2
            if w <= lw + 32 and h <= lh + 32:
                diff -= 80
            if diff < best_score:
                best_score = diff
                best = (name, w, h)
        self._default_res_name, self._default_vw, self._default_vh = best

    def _build_menubar(self) -> None:
        colors = get_current_colors()
        pad = max(1, int(round(self.dpi_scale)))

        menu_bar = ttk.Frame(self.root, style="MenuBar.TFrame")
        menu_bar.pack(side="top", fill="x")
        self.menu_bar = menu_bar

        settings_menu = PopupMenu(self.root)
        settings_menu.add_command(label="导入设置…", command=self._import_settings)
        settings_menu.add_command(label="导出设置…", command=self._export_settings)
        self.settings_menu = settings_menu

        def flat_button(text, command):
            return tk.Button(
                menu_bar, text=text, command=command, relief="flat", bd=0,
                highlightthickness=0, bg=colors["bg"], fg=colors["fg"],
                activebackground=colors["button_active_bg"], activeforeground=colors["fg"],
                disabledforeground=colors["disabled_fg"], font=UI_FONT_SMALL,
                padx=int(7 * pad), pady=int(2 * pad), cursor="hand2", takefocus=0,
            )

        self.settings_button = flat_button(
            "设置",
            command=lambda: self._show_dropdown(self.settings_menu, self.settings_button),
        )
        self.settings_button.pack(side="left")

        view_menu = PopupMenu(self.root)
        view_menu.add_checkbutton(
            label="显示运行日志",
            variable=self._show_runtime_log_var,
            command=self._on_runtime_log_toggle,
        )
        view_menu.add_checkbutton(
            label="显示高级选项",
            variable=self._show_advanced_var,
            command=self._sync_advanced_visibility,
        )
        self.view_menu = view_menu
        self.view_button = flat_button(
            "查看",
            command=lambda: self._show_dropdown(self.view_menu, self.view_button),
        )
        self.view_button.pack(side="left")
        for button in (self.settings_button, self.view_button):
            button.bind("<Enter>", lambda e, b=button: self._set_menu_button_hover(b, True), add="+")
            button.bind("<Leave>", lambda e, b=button: self._set_menu_button_hover(b, False), add="+")

    def _set_menu_button_hover(self, button, hovering):
        try:
            colors = get_current_colors()
            button.configure(
                bg=colors["button_active_bg"] if hovering else colors["bg"],
                fg=colors["accent"] if hovering else colors["fg"],
                activebackground=colors["button_active_bg"], activeforeground=colors["accent"],
            )
        except Exception:
            pass

    def _show_dropdown(self, menu, button):
        for other in (self.settings_menu, self.view_menu, self.log_menu):
            if other is not menu:
                other.close()
        if menu._window is not None:
            menu.close()
            return
        menu._owner = button
        try:
            menu.show(button.winfo_rootx(), button.winfo_rooty() + button.winfo_height() + 2)
        except Exception:
            pass

    def _close_popups(self):
        for menu in (self.settings_menu, self.view_menu, self.log_menu):
            try:
                menu.close()
            except Exception:
                pass

    def _build_ui(self) -> None:
        self._build_menubar()

        top = ttk.Frame(self.root, padding=(12, 4, 12, 2))
        self.status_var = tk.StringVar(value="就绪")
        self.status_label = ttk.Label(top, textvariable=self.status_var, style="Status.TLabel")
        self.status_label.pack(side="left")
        self.theme_toggle = ThemeToggle(top, command=self._toggle_theme_mode)
        self.theme_toggle.pack(side="right")
        self._tooltips.append(ToolTip(self.theme_toggle, "切换浅色 / 深色模式"))

        body = ttk.PanedWindow(self.root, orient="horizontal")
        self.body_paned = body

        left_container = ttk.Frame(body, padding=(0, 0, 4, 0))
        self.left_pane = left_container
        body.add(left_container, weight=3)

        self.left_canvas = tk.Canvas(
            left_container,
            bg=get_current_colors()["canvas_bg"],
            highlightthickness=0,
            width=int(400 * self.dpi_scale),
            height=int(460 * self.dpi_scale),
        )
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
        self._bind_hover_styles(left)
        self._bind_left_mousewheel(left)

        right = ttk.Frame(body, padding=(4, 0, 0, 0))
        self.log_pane = right
        body.add(right, weight=2)
        self._build_log(right)

        bottom = ttk.Frame(self.root, padding=(12, 6, 12, 10))
        self.start_btn = RoundedButton(bottom, text="▶ 开始 (F5)", kind="accent", command=self._toggle_run)
        self.start_btn.pack(side="left", padx=(0, 4))
        self.cancel_shutdown_btn = RoundedButton(bottom, text="取消关机", command=self._cancel_shutdown)
        self.cancel_shutdown_btn.pack(side="right", padx=(4, 4))
        self.cancel_shutdown_btn.pack_forget()
        self.exit_btn = RoundedButton(bottom, text="退出", command=self.on_quit)
        self.exit_btn.pack(side="right")
        common_width = max(self.start_btn._btn_w, self.exit_btn._btn_w)
        self.start_btn.set_width(common_width)
        self.exit_btn.set_width(common_width)
        self.cancel_shutdown_btn.set_width(common_width)

        bottom.pack(side="bottom", fill="x")
        top.pack(side="top", fill="x")
        body.pack(side="top", fill="both", expand=True, padx=10, pady=4)

        self.body_paned.bind("<ButtonRelease-1>", self._mark_pane_dragged, add="+")
        self.root.bind("<F5>", lambda e: self.start_run())
        self.root.bind("<F6>", lambda e: self.stop_run())
        self.root.bind("<ButtonPress-1>", self._on_root_click, add="+")
        self.root.bind_all("<FocusOut>", self._on_entry_focus_out, add="+")
        self.root.bind("<Destroy>", self._on_root_destroy, add="+")

        self.root.after_idle(self._init_pane_split)
        self.root.after(150, self._init_pane_split)
        self.root.after(450, self._init_pane_split)

    def _on_root_click(self, event=None):
        widget = getattr(event, "widget", None)
        for menu in (self.settings_menu, self.view_menu, self.log_menu):
            if menu._window is not None and menu._owner is not widget:
                menu.close()
        for control in getattr(self, "_locked_widgets", []):
            if control is widget:
                continue
            try:
                if hasattr(control, "selection_clear"):
                    control.selection_clear()
            except Exception:
                pass
        try:
            cls = widget.winfo_class() if widget is not None else ""
            if cls not in ("TEntry", "TCombobox", "Entry", "Text"):
                self.root.focus_set()
        except Exception:
            pass

    def _on_entry_focus_out(self, event=None):
        widget = getattr(event, "widget", None)
        if widget is None or isinstance(widget, tk.Text):
            return
        try:
            if hasattr(widget, "selection_clear"):
                widget.selection_clear()
        except Exception:
            pass

    def _mark_pane_dragged(self, event=None):
        self._pane_user_dragged = True

    def _set_status(self, text, danger=False):
        self.status_var.set(text)
        try:
            self.status_label.configure(style="Danger.TLabel" if danger else "Status.TLabel")
        except Exception:
            pass

    def _on_root_destroy(self, event=None):
        self._cancel_theme_animation()
        self._close_popups()
        for tip in self._tooltips:
            try:
                tip._hide()
            except Exception:
                pass

    def _init_pane_split(self):
        if self._pane_user_dragged:
            return
        if self._saved_paned_pos:
            try:
                self.body_paned.sashpos(0, self._saved_paned_pos)
                self._pane_user_dragged = True
                return
            except Exception:
                pass

        def apply(pos_ratio=0.6, tries=0):
            if self._pane_user_dragged:
                return
            try:
                self.root.update_idletasks()
                paned = self.body_paned
                if not paned or not paned.winfo_ismapped():
                    if tries < 20:
                        self.root.after(60, lambda: apply(pos_ratio, tries + 1))
                    return
                w = paned.winfo_width()
                if w < 200:
                    if tries < 20:
                        self.root.after(60, lambda: apply(pos_ratio, tries + 1))
                    return
                target = max(120, int((w - 4) * pos_ratio))
                paned.sashpos(0, target)
            except Exception:
                if tries < 20:
                    self.root.after(60, lambda: apply(pos_ratio, tries + 1))

        apply()

    def _restore_sash(self, pos):
        try:
            if pos is not None and pos > 0:
                self.body_paned.sashpos(0, pos)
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

    def _attach_combo_arrow(self, combo):
        arrow = ComboArrow(combo, command=lambda c=combo: self._open_combo(c))
        arrow.place(relx=1.0, x=-max(5, int(round(6 * self.dpi_scale))), rely=0.5, anchor="e")
        wrapper = combo.master
        if isinstance(wrapper, ComboWrapper):
            arrow.bind("<Enter>", lambda e, c=combo: self._set_hover_style(c, "Hover.TCombobox"), add="+")
            arrow.bind("<Leave>", lambda e, c=combo: self._set_hover_style(c, getattr(c, "_normal_style", "")), add="+")
        return arrow

    def _open_combo(self, combo):
        try:
            combo.focus_set()
            combo.tk.call("ttk::combobox::Post", str(combo))
        except Exception:
            pass

    def _set_hover_style(self, widget, style):
        try:
            if widget.instate(["disabled"]):
                return
            widget.configure(style=style)
        except Exception:
            pass

    def _bind_hover_styles(self, root):
        def walk(widget):
            cls = widget.winfo_class()
            if cls == "TEntry":
                normal = widget.cget("style")
                widget._normal_style = normal
                if normal == "Password.TEntry":
                    hover = "Hover.Password.TEntry"
                else:
                    hover = "Hover.TEntry"
                widget.bind("<Enter>", lambda e, w=widget, h=hover: self._set_hover_style(w, h), add="+")
                widget.bind("<Leave>", lambda e, w=widget: self._set_hover_style(w, getattr(w, "_normal_style", "")), add="+")
            elif cls == "TCombobox":
                normal = widget.cget("style")
                widget._normal_style = normal
                widget.bind("<Enter>", lambda e, w=widget: self._set_hover_style(w, "Hover.TCombobox"), add="+")
                widget.bind("<Leave>", lambda e, w=widget: self._set_hover_style(w, getattr(w, "_normal_style", "")), add="+")
            elif isinstance(widget, PlaceholderEntry):
                widget.bind("<Enter>", lambda e, w=widget: self._set_url_hover(w, True), add="+")
                widget.bind("<Leave>", lambda e, w=widget: self._set_url_hover(w, False), add="+")
            for child in widget.winfo_children():
                walk(child)
        walk(root)

    def _set_url_hover(self, widget, hovering):
        try:
            colors = get_current_colors()
            widget._hovered = bool(hovering)
            widget.configure(
                highlightbackground=colors["accent"] if hovering else colors["entry_border"],
                bg=colors["entry_bg"],
            )
        except Exception:
            pass

    def _build_left(self, parent: ttk.Frame) -> None:
        account = RoundedCard(parent, "账号", padding=9)
        self.account_card = account
        account.pack(fill="x", pady=(0, 5))
        body = account.body
        ttk.Label(body, text="账号:", style="Card.TLabel").grid(row=0, column=0, sticky="w")
        self.account_var = tk.StringVar()
        self.account_entry = ttk.Entry(body, textvariable=self.account_var)
        self.account_entry.grid(row=0, column=1, sticky="ew", padx=(10, 0))
        body.columnconfigure(1, weight=1)
        ttk.Label(body, text="密码:", style="Card.TLabel").grid(row=1, column=0, sticky="w", pady=(6, 0))
        self.password_var = tk.StringVar()
        self.password_entry = PasswordEntry(body, textvariable=self.password_var)
        self.password_entry.grid(row=1, column=1, sticky="ew", padx=(10, 0), pady=(6, 0))
        self.remember_chk = ttk.Checkbutton(
            body, text="记住账号和密码", variable=self.remember_var, style=self.check_style,
            command=self._on_remember_toggle,
        )
        self.remember_chk.grid(row=2, column=0, columnspan=2, sticky="w", pady=(6, 0))
        self._tooltips.append(ToolTip(self.password_entry.eye, "显示 / 隐藏密码"))

        config = RoundedCard(parent, "配置", padding=9)
        self.config_frame = config
        config.pack(fill="x", pady=(0, 5))
        body = config.body
        ttk.Label(body, text="网址:", style="Card.TLabel").grid(row=0, column=0, sticky="w")
        self.url_entry = PlaceholderEntry(
            body, DEFAULT_URL, font=UI_FONT, relief="flat", bd=0, highlightthickness=1,
            highlightbackground=get_current_colors()["entry_border"],
            highlightcolor=get_current_colors()["accent"],
        )
        self.url_entry.grid(row=0, column=1, sticky="ew", padx=(10, 0), ipady=4)
        body.columnconfigure(1, weight=1)
        ttk.Label(body, text="滚动参数:", style="Card.TLabel").grid(row=1, column=0, sticky="w", pady=(6, 0))
        self.config_mode_var = tk.StringVar(value=MODE_STANDARD)
        self.config_mode_wrap = ComboWrapper(body)
        self.config_mode_cmb = ttk.Combobox(
            self.config_mode_wrap, textvariable=self.config_mode_var,
            values=SCROLL_MODE_CHOICES, state="readonly", width=13,
        )
        self.config_mode_cmb.pack()
        self.config_mode_wrap.grid(row=1, column=1, sticky="w", padx=(10, 0), pady=(6, 0))
        self.config_mode_cmb.bind("<<ComboboxSelected>>", self._on_config_mode_change)
        self.config_mode_arrow = self._attach_combo_arrow(self.config_mode_cmb)

        self.scroll_fields = ttk.Frame(body, style="Card.TFrame")
        self.scroll_fields.grid(row=2, column=0, columnspan=2, sticky="ew", pady=(6, 0))
        ttk.Label(self.scroll_fields, text="滚动模式:", style="Card.TLabel").grid(row=0, column=0, sticky="w")
        self.mode_var = tk.StringVar(value="单向循环")
        self.mode_wrap = ComboWrapper(self.scroll_fields)
        self.mode_cmb = ttk.Combobox(
            self.mode_wrap, textvariable=self.mode_var,
            values=["单向循环", "乒乓模式"], state="readonly", width=13,
        )
        self.mode_cmb.pack()
        self.mode_wrap.grid(row=0, column=1, sticky="w", padx=(10, 0))
        self.mode_cmb.bind(
            "<<ComboboxSelected>>",
            lambda e: self._clear_combobox_selection(self.mode_cmb),
        )
        self.mode_arrow = self._attach_combo_arrow(self.mode_cmb)

        ttk.Label(self.scroll_fields, text="步长:", style="Card.TLabel").grid(row=1, column=0, sticky="w", pady=(6, 0))
        self.step_var = tk.IntVar(value=DEFAULT_PARAMS["step"])
        self.step_entry = ttk.Entry(self.scroll_fields, textvariable=self.step_var, width=8)
        self.step_entry.grid(row=1, column=1, sticky="w", padx=(10, 14), pady=(6, 0))
        ttk.Label(self.scroll_fields, text="步长抖动:", style="Card.TLabel").grid(row=1, column=2, sticky="w", pady=(6, 0))
        self.step_jitter_var = tk.DoubleVar(value=DEFAULT_PARAMS["step_jitter"])
        self.step_jitter_entry = ttk.Entry(self.scroll_fields, textvariable=self.step_jitter_var, width=7)
        self.step_jitter_entry.grid(row=1, column=3, sticky="w", padx=(10, 0), pady=(6, 0))

        ttk.Label(self.scroll_fields, text="间隔(秒):", style="Card.TLabel").grid(row=2, column=0, sticky="w", pady=(6, 0))
        self.pause_var = tk.DoubleVar(value=DEFAULT_PARAMS["pause"])
        self.pause_entry = ttk.Entry(self.scroll_fields, textvariable=self.pause_var, width=8)
        self.pause_entry.grid(row=2, column=1, sticky="w", padx=(10, 14), pady=(6, 0))
        ttk.Label(self.scroll_fields, text="间隔抖动:", style="Card.TLabel").grid(row=2, column=2, sticky="w", pady=(6, 0))
        self.pause_jitter_var = tk.DoubleVar(value=DEFAULT_PARAMS["pause_jitter"])
        self.pause_jitter_entry = ttk.Entry(self.scroll_fields, textvariable=self.pause_jitter_var, width=7)
        self.pause_jitter_entry.grid(row=2, column=3, sticky="w", padx=(10, 0), pady=(6, 0))

        self.smooth_var = tk.BooleanVar(value=DEFAULT_PARAMS["smooth"])
        self.smooth_chk = ttk.Checkbutton(
            self.scroll_fields, text="平滑滚动", variable=self.smooth_var, style=self.check_style,
        )
        self.smooth_chk.grid(row=3, column=0, columnspan=2, sticky="w", pady=(6, 0))

        self.human_var = tk.BooleanVar(value=True)
        self.human_chk = ttk.Checkbutton(
            self.scroll_fields, text="随机行为", variable=self.human_var, style=self.check_style,
        )
        self.human_chk.grid(row=4, column=0, columnspan=2, sticky="w", pady=(4, 0))

        hang_fields = ttk.Frame(body, style="Card.TFrame")
        hang_fields.grid(row=3, column=0, columnspan=2, sticky="ew", pady=(6, 0))
        ttk.Label(hang_fields, text="循环次数:", style="Card.TLabel").grid(row=0, column=0, sticky="w", pady=(0, 5))
        loops_box = ttk.Frame(hang_fields, style="Card.TFrame")
        loops_box.grid(row=0, column=1, columnspan=2, sticky="w", padx=(10, 0), pady=(0, 5))
        self.loops_var = tk.IntVar(value=-1)
        self.loops_entry = ttk.Entry(loops_box, textvariable=self.loops_var, width=8)
        self.loops_entry.pack(side="left")
        ttk.Label(loops_box, text="（-1=不限）", style="CardHint.TLabel").pack(side="left", padx=(8, 0))

        ttk.Label(hang_fields, text="挂机时长(小时):", style="Card.TLabel").grid(row=1, column=0, sticky="w", pady=(0, 5))
        self.hours_var = tk.StringVar(value="-1")
        self.hours_entry = ttk.Entry(hang_fields, textvariable=self.hours_var, width=8)
        self.hours_entry.grid(row=1, column=1, sticky="w", padx=(10, 0), pady=(0, 5))
        ttk.Label(hang_fields, text="（-1=不限）", style="CardHint.TLabel").grid(row=1, column=2, sticky="w", padx=(8, 0), pady=(0, 5))

        self.auto_shutdown_var = tk.BooleanVar(value=False)
        self.auto_shutdown_chk = ttk.Checkbutton(
            hang_fields, text="完成或出错后自动关机", variable=self.auto_shutdown_var, style=self.check_style,
        )
        self.auto_shutdown_chk.grid(row=2, column=0, columnspan=3, sticky="w")

        other = RoundedCard(parent, "其他", padding=9)
        self.other_card = other
        other.pack(fill="x", pady=(0, 5))
        body = other.body
        self.anti_bg_var = tk.BooleanVar(value=False)
        self.anti_bg_chk = ttk.Checkbutton(
            body, text="伪装页面可见性", variable=self.anti_bg_var,
            command=self._on_anti_bg_toggle, style=self.check_style,
        )
        self.anti_bg_chk.grid(row=0, column=0, sticky="w", pady=(0, 3))

        self.hide_window_var = tk.BooleanVar(value=False)
        self.hide_window_chk = ttk.Checkbutton(
            body, text="隐藏挂机窗口", variable=self.hide_window_var, style=self.check_style,
        )
        self.hide_window_chk.grid(row=1, column=0, sticky="w", pady=3)

        self.networkidle_var = tk.BooleanVar(value=False)
        self.networkidle_chk = ttk.Checkbutton(
            body, text="网络延迟模式", variable=self.networkidle_var, style=self.check_style,
        )
        self.networkidle_chk.grid(row=2, column=0, sticky="w", pady=(3, 0))

        self._tooltips.append(ToolTip(self.human_chk, "随机增加额外停顿，并偶尔小幅回看，使滚动更接近真实阅读节奏。"))
        self._tooltips.append(ToolTip(self.anti_bg_chk, "重写页面可见性与焦点状态、屏蔽 visibilitychange/blur 事件，降低后台暂停或检测影响。"))
        self._tooltips.append(ToolTip(self.hide_window_chk, "将自动打开的浏览器窗口移到屏幕外运行，不占用前台桌面。"))
        self._tooltips.append(ToolTip(self.networkidle_chk, "页面加载及学习通加载更多后等待网络请求稳定，超时自动继续。"))

        self.adv_frame = RoundedCard(parent, "高级", padding=9)
        self.adv_body = self.adv_frame.body
        ttk.Label(self.adv_body, text="加载等待(秒):", style="Card.TLabel").grid(row=0, column=0, sticky="w")
        self.load_wait_var = tk.DoubleVar(value=4.0)
        self.load_wait_entry = ttk.Entry(self.adv_body, textvariable=self.load_wait_var, width=6)
        self.load_wait_entry.grid(row=0, column=1, sticky="w", padx=(10, 0))

        ttk.Label(self.adv_body, text="浏览器窗口分辨率:", style="Card.TLabel").grid(row=1, column=0, sticky="w", pady=(6, 0))
        self.res_cmb_var = tk.StringVar(value=self._default_res_name)
        self.res_wrap = ComboWrapper(self.adv_body)
        self.res_cmb = ttk.Combobox(
            self.res_wrap, textvariable=self.res_cmb_var,
            values=RESOLUTION_PRESETS + ["自定义"], state="readonly", width=13,
        )
        self.res_cmb.pack()
        self.res_wrap.grid(row=1, column=1, sticky="w", padx=(10, 0), pady=(6, 0))
        self.res_cmb.bind("<<ComboboxSelected>>", self._on_resolution_change)
        self.res_arrow = self._attach_combo_arrow(self.res_cmb)

        self.vw_var = tk.IntVar(value=self._default_vw)
        self.vw_entry = ttk.Entry(self.adv_body, textvariable=self.vw_var, width=6)
        self.vw_entry.grid(row=2, column=1, sticky="w", padx=(10, 0), pady=(6, 0))
        ttk.Label(self.adv_body, text="×", style="Card.TLabel").grid(row=2, column=2, padx=(8, 8), pady=(6, 0))
        self.vh_var = tk.IntVar(value=self._default_vh)
        self.vh_entry = ttk.Entry(self.adv_body, textvariable=self.vh_var, width=6)
        self.vh_entry.grid(row=2, column=3, sticky="w", pady=(6, 0))

        self.state_label = ttk.Label(self.adv_body, text="登录态文件:", style="Card.TLabel")
        self.state_label.grid(row=3, column=0, sticky="w", pady=(6, 0))
        self.state_var = tk.StringVar(value="storage_state.json")
        self.state_entry = ttk.Entry(self.adv_body, textvariable=self.state_var)
        self.state_entry.grid(row=3, column=1, columnspan=3, sticky="ew", padx=(10, 0), pady=(6, 0))

        self.selector_label = ttk.Label(self.adv_body, text="滚动容器选择器:", style="Card.TLabel")
        self.selector_label.grid(row=4, column=0, sticky="w", pady=(6, 0))
        self.selector_var = tk.StringVar()
        self.selector_entry = ttk.Entry(self.adv_body, textvariable=self.selector_var)
        self.selector_entry.grid(row=4, column=1, columnspan=3, sticky="ew", padx=(10, 0), pady=(6, 0))
        self.adv_body.columnconfigure(3, weight=1)

        tip_state = "保存/读取登录 Cookie 的文件路径，用于免重复登录。"
        tip_selector = "手动指定需要滚动的 CSS 选择器；留空则由程序自动探测。"
        self._tooltips.append(ToolTip(self.state_label, tip_state))
        self._tooltips.append(ToolTip(self.state_entry, tip_state))
        self._tooltips.append(ToolTip(self.selector_label, tip_selector))
        self._tooltips.append(ToolTip(self.selector_entry, tip_selector))

        self._locked_widgets = [
            self.account_entry, self.password_entry.entry, self.remember_chk, self.url_entry,
            self.config_mode_cmb, self.mode_cmb, self.step_entry, self.step_jitter_entry,
            self.pause_entry, self.pause_jitter_entry, self.smooth_chk,
            self.loops_entry, self.hours_entry, self.auto_shutdown_chk,
            self.human_chk, self.anti_bg_chk, self.hide_window_chk,
            self.networkidle_chk, self.load_wait_entry, self.res_cmb,
            self.vw_entry, self.vh_entry, self.state_entry, self.selector_entry,
        ]

    def _on_resolution_change(self, event=None):
        if event is not None:
            self._clear_combobox_selection(self.res_cmb)
        val = self.res_cmb_var.get()
        if val == "自定义":
            self.vw_entry.config(state="normal" if not self._running else "disabled")
            self.vh_entry.config(state="normal" if not self._running else "disabled")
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
        colors = get_current_colors()
        self.log_card = RoundedCard(parent, "运行日志", padding=10)
        self.log_card.pack(fill="both", expand=True)
        self.log_container = self.log_card.body
        self.log_text = tk.Text(
            self.log_container, wrap="word", width=30, height=16, state="disabled",
            font=("Consolas", 9),
            bg=colors["log_bg"], fg=colors["log_fg"],
            relief="flat", bd=0, highlightthickness=1,
            highlightbackground=colors["border"], highlightcolor=colors["accent"],
            padx=6, pady=4,
        )
        self.log_scroll = ttk.Scrollbar(self.log_container, orient="vertical", command=self.log_text.yview)
        self.log_text.configure(yscrollcommand=self.log_scroll.set)
        self.log_scroll.pack(side="right", fill="y")
        self.log_text.pack(side="left", fill="both", expand=True)
        self.log_text.tag_config("info", foreground=colors["log_fg"])
        self.log_text.tag_config("user", foreground=colors["log_user"])
        self.log_text.tag_config("auto", foreground=colors["log_auto"])
        self.log_text.tag_config("error", foreground=colors["log_error"])
        self.log_text.tag_config("end", foreground=colors["log_end"])
        self.log_menu = PopupMenu(self.root)
        self.log_menu.add_command(label="复制全部", command=self._copy_log)
        self.log_menu.add_command(label="保存日志…", command=self._save_log)
        self.log_menu.add_command(label="清空日志", command=self._clear_log)
        self.log_menu.add_checkbutton(
            label="显示运行日志", variable=self._show_runtime_log_var,
            command=self._on_runtime_log_toggle,
        )
        self.log_menu.add_checkbutton(
            label="自动滚动到底部", variable=self._log_autoscroll_var,
            command=self._toggle_log_autoscroll,
        )
        self.log_text.bind("<Button-3>", self._show_log_menu)
        self.log_text.bind("<Control-c>", self._copy_selection)

    def _show_log_menu(self, event):
        try:
            for other in (self.settings_menu, self.view_menu):
                other.close()
            if self.log_menu._window is not None:
                self.log_menu.close()
                return
            self.log_menu._owner = None
            self.log_menu.show(event.x_root, event.y_root)
        except Exception:
            pass

    def _copy_selection(self, event=None):
        try:
            sel = self.log_text.get("sel.first", "sel.last")
            if sel:
                self.root.clipboard_clear()
                self.root.clipboard_append(sel)
            return "break"
        except Exception:
            return None

    def _copy_log(self):
        try:
            data = self.log_text.get("1.0", tk.END)
            self.root.clipboard_clear()
            self.root.clipboard_append(data)
        except Exception:
            pass

    def _save_log(self):
        try:
            path = filedialog.asksaveasfilename(
                title="保存日志", defaultextension=".txt",
                filetypes=[("文本文件", "*.txt"), ("所有文件", "*.*")],
            )
            if path:
                data = self.log_text.get("1.0", tk.END)
                Path(path).write_text(data, encoding="utf-8")
        except Exception as e:
            messagebox.showerror("错误", f"保存日志失败：{e}")

    def _clear_log(self):
        self._log_entries.clear()
        try:
            self.log_text.config(state="normal")
            self.log_text.delete("1.0", tk.END)
            self.log_text.config(state="disabled")
        except Exception:
            pass

    def _show_log_tag(self, tag: str) -> bool:
        return bool(self._show_runtime_log_var.get())

    def _render_log_text(self):
        try:
            self.log_text.config(state="normal")
            self.log_text.delete("1.0", tk.END)
            for line, tag in self._log_entries:
                if self._show_log_tag(tag):
                    self.log_text.insert("end", line, tag)
            if self._log_autoscroll_var.get():
                self.log_text.see("end")
            self.log_text.config(state="disabled")
        except Exception:
            pass

    def _append_log_entries(self, entries):
        if not entries:
            return
        for ts, msg, tag in entries:
            self._log_entries.append((f"[{ts}] {msg}\n", tag))
        overflow = len(self._log_entries) > LOG_MAX_LINES
        if overflow:
            del self._log_entries[:-LOG_MAX_LINES]
            self._render_log_text()
            return
        visible = [(line, tag) for line, tag in self._log_entries[-len(entries):]
                   if self._show_log_tag(tag)]
        if not visible:
            return
        try:
            self.log_text.config(state="normal")
            for line, tag in visible:
                self.log_text.insert("end", line, tag)
            if self._log_autoscroll_var.get():
                self.log_text.see("end")
            self.log_text.config(state="disabled")
        except Exception:
            pass

    def _on_runtime_log_toggle(self):
        self._sync_runtime_log_visibility()
        self._render_log_text()

    def _sync_runtime_log_visibility(self):
        visible = bool(self._show_runtime_log_var.get())
        try:
            self.root.update_idletasks()
            panes = {str(p) for p in self.body_paned.panes()}
            pane = str(self.log_pane)
            if visible:
                if pane not in panes:
                    self.body_paned.add(self.log_pane, weight=2)
                    pos = self._log_hidden_sash
                    self._log_hidden_sash = None
                    extra_width = self._log_extra_width or 0
                    self._log_extra_width = None
                    self._geometry_with_log = None
                    match = re.match(r"(\d+)x(\d+)([+-]\d+)([+-]\d+)", self.root.geometry())
                    if match and extra_width:
                        cur_width, height, x, y = match.groups()
                        target_width = int(cur_width) + int(extra_width)
                        self.root.geometry(f"{target_width}x{height}{x}{y}")
                    if pos:
                        self.root.after(20, lambda: self._restore_sash(pos))
                        self.root.after(120, lambda: self._restore_sash(pos))
            elif pane in panes:
                try:
                    pos = self.body_paned.sashpos(0)
                    if pos and pos > 0:
                        self._log_hidden_sash = pos
                except Exception:
                    pass
                self._geometry_with_log = self.root.geometry()
                self._hide_log_pane_now()
        except Exception:
            pass

    def _hide_log_pane_now(self):
        if self._show_runtime_log_var.get():
            return
        self.root.update_idletasks()
        pane = str(self.log_pane)
        if pane not in {str(p) for p in self.body_paned.panes()}:
            return
        left_width = self.left_pane.winfo_width()
        outer = self.root.winfo_width() - self.body_paned.winfo_width()
        if left_width < 80 or outer <= 0:
            self.root.after(30, self._hide_log_pane_now)
            return
        hidden_width = max(420, int(left_width + outer))
        current_width = self.root.winfo_width()
        self._log_extra_width = max(0, int(current_width - hidden_width))
        match = re.match(r"(\d+)x(\d+)([+-]\d+)([+-]\d+)", self.root.geometry())
        if not match:
            return
        _, height, x, y = match.groups()
        self.body_paned.forget(self.log_pane)
        self.root.geometry(f"{hidden_width}x{height}{x}{y}")

    def _toggle_log_autoscroll(self):
        if self._log_autoscroll_var.get():
            try:
                self.log_text.see("end")
            except Exception:
                pass

    def _on_anti_bg_toggle(self):
        if self.anti_bg_var.get():
            if not messagebox.askokcancel("警告", ANTI_BG_WARNING + "\n\n是否确认开启“伪装页面可见性”？"):
                self.anti_bg_var.set(False)

    def _on_remember_toggle(self):
        if self.remember_var.get():
            warning = (
                "开启后会将账号和密码以明文保存在程序目录的 settings.json 中，"
                "请勿将该文件发送给他人。\n\n是否确认开启“记住账号和密码”？"
            )
            if not messagebox.askokcancel("警告", warning):
                self.remember_var.set(False)

    def _sync_advanced_visibility(self):
        if self._show_advanced_var.get():
            if not self.adv_frame.winfo_manager():
                self.adv_frame.pack(fill="x", pady=(0, 5))
        else:
            self.adv_frame.pack_forget()
        self._refresh_left_panel()

    def _refresh_left_panel(self, sash_pos=None):
        self.left_frame.update_idletasks()
        self.left_canvas.configure(scrollregion=self.left_canvas.bbox("all"))
        self._update_left_scrollbar()
        try:
            self.left_canvas.itemconfigure(self.left_window_id, width=self.left_canvas.winfo_width())
        except Exception:
            pass
        if sash_pos is not None:
            self.root.after(10, lambda: self._restore_sash(sash_pos))
            self.root.after(60, lambda: self._restore_sash(sash_pos))

    def _toggle_theme_mode(self):
        self._theme_mode = MODE_DARK if self._theme_mode == MODE_LIGHT else MODE_LIGHT
        self._start_theme_animation(theme_name_for(self._theme_mode))

    def _cancel_theme_animation(self):
        if self._theme_anim_after is not None:
            try:
                self.root.after_cancel(self._theme_anim_after)
            except Exception:
                pass
        self._theme_anim_after = None
        self._theme_animation = None

    def _start_theme_animation(self, target_name: str):
        self._cancel_theme_animation()
        self._close_popups()
        self._theme_animation = {
            "start": dict(get_current_colors()),
            "target": dict(THEME_COLORS[target_name]),
            "name": target_name,
            "started": time.monotonic(),
            "duration": 0.70,
        }
        # 让 Windows 标题栏与内容区域从同一时刻开始过渡。
        set_title_bar_dark(self.root, theme_mode(target_name) == MODE_DARK)
        self._step_theme_animation()

    def _step_theme_animation(self):
        anim = self._theme_animation
        if anim is None:
            return
        if self._quitting:
            self._cancel_theme_animation()
            return
        elapsed = time.monotonic() - anim["started"]
        progress = min(1.0, elapsed / anim["duration"])
        eased = progress * progress * (3.0 - 2.0 * progress)
        if progress >= 1.0:
            self._theme_animation = None
            self._theme_anim_after = None
            self.apply_theme(anim["name"], save=True)
            return
        colors = blend_colors(anim["start"], anim["target"], eased)
        self.apply_theme(anim["name"], save=False, colors=colors, color_only=True)
        self._theme_anim_after = self.root.after(20, self._step_theme_animation)

    def _on_config_mode_change(self, event=None):
        self._clear_combobox_selection(self.config_mode_cmb)
        self._apply_config_mode()

    def _clear_combobox_selection(self, combobox):
        try:
            combobox.selection_clear()
        except Exception:
            pass
        try:
            self.root.focus_set()
        except Exception:
            pass

        def finish_choice():
            try:
                combobox.selection_clear()
                if self.root.focus_get() is combobox:
                    self.root.focus_set()
            except Exception:
                pass

        try:
            self.root.after_idle(finish_choice)
        except Exception:
            pass

    def _apply_config_mode(self):
        pos = None
        try:
            pos = self.body_paned.sashpos(0)
        except Exception:
            pass
        mode_name = self.config_mode_var.get()
        if mode_name == MODE_STANDARD:
            params = DEFAULT_PARAMS
        elif mode_name == MODE_QUICK:
            params = QUICK_PARAMS
        else:
            params = None
        if params is not None:
            self.mode_var.set(MODE_DISPLAY[params["mode"]])
            self.step_var.set(params["step"])
            self.step_jitter_var.set(params["step_jitter"])
            self.pause_var.set(params["pause"])
            self.pause_jitter_var.set(params["pause_jitter"])
            self.smooth_var.set(params["smooth"])
            self.human_var.set(bool(params.get("human_like", True)))
            self.scroll_fields.grid_remove()
        else:
            self.scroll_fields.grid()
        self._refresh_left_panel(pos)

    def _current_scroll_params(self) -> dict:
        mode_name = self.config_mode_var.get()
        if mode_name == MODE_STANDARD:
            params = DEFAULT_PARAMS
        elif mode_name == MODE_QUICK:
            params = QUICK_PARAMS
        else:
            params = None
        if params is not None:
            return {key: params[key] for key in
                    ("mode", "step", "step_jitter", "pause", "pause_jitter", "smooth")}
        return {
            "mode": normalize_mode(self.mode_var.get()),
            "step": max(20, int(self.step_var.get())),
            "step_jitter": float(self.step_jitter_var.get()),
            "pause": float(self.pause_var.get()),
            "pause_jitter": float(self.pause_jitter_var.get()),
            "smooth": bool(self.smooth_var.get()),
        }

    def _exportable_settings(self) -> dict:
        params = self._current_scroll_params()
        human_like = (
            bool(self.human_var.get())
            if self.config_mode_var.get() == MODE_CUSTOM
            else True
        )
        return {
            "url": self.url_entry.get_value(),
            "config_mode": self.config_mode_var.get(),
            "mode": params["mode"],
            "step": params["step"],
            "step_jitter": params["step_jitter"],
            "pause": params["pause"],
            "pause_jitter": params["pause_jitter"],
            "smooth": params["smooth"],
            "loops": int(self.loops_var.get()),
            "duration_hours": self._parse_hours(),
            "auto_shutdown": bool(self.auto_shutdown_var.get()),
            "human_like": human_like,
            "anti_bg_detect": bool(self.anti_bg_var.get()),
            "hide_window": bool(self.hide_window_var.get()),
            "networkidle": bool(self.networkidle_var.get()),
            "load_wait": float(self.load_wait_var.get()),
            "state": self.state_var.get().strip(),
            "selector": self.selector_var.get(),
            "resolution": self.res_cmb_var.get(),
            "viewport_width": int(self.vw_var.get()),
            "viewport_height": int(self.vh_var.get()),
            "show_advanced": bool(self._show_advanced_var.get()),
            "show_runtime_log": bool(self._show_runtime_log_var.get()),
        }

    def _export_settings(self):
        try:
            payload = {
                "format": SETTINGS_EXPORT_FORMAT,
                "format_version": SETTINGS_EXPORT_VERSION,
                "app_version": APP_VERSION,
            }
            payload.update(self._exportable_settings())
        except Exception as e:
            messagebox.showerror("导出失败", f"当前设置包含无效内容：{e}")
            return
        path = filedialog.asksaveasfilename(
            title="导出设置",
            defaultextension=".json",
            initialfile="AutoScroll-settings.json",
            filetypes=[("JSON 设置文件", "*.json"), ("所有文件", "*.*")],
        )
        if not path:
            return
        if not save_settings_atomic(Path(path), payload):
            messagebox.showerror("导出失败", "无法写入所选文件")
            return
        self.log_queue.put(f"用户操作：导出设置：{path}", "user")
        messagebox.showinfo("导出成功", f"设置已导出到：\n{path}")

    def _apply_imported_settings(self, data: dict):
        self.url_entry.set_value(data["url"])
        self.config_mode_var.set(data["config_mode"])
        self.mode_var.set(MODE_DISPLAY[data["mode"]])
        self.step_var.set(data["step"])
        self.step_jitter_var.set(data["step_jitter"])
        self.pause_var.set(data["pause"])
        self.pause_jitter_var.set(data["pause_jitter"])
        self.smooth_var.set(data["smooth"])
        self.human_var.set(data["human_like"])
        self.loops_var.set(data["loops"])
        self.hours_var.set(format_hours_value(data["duration_hours"]))
        self.auto_shutdown_var.set(data["auto_shutdown"])
        self.anti_bg_var.set(data["anti_bg_detect"])
        self.hide_window_var.set(data["hide_window"])
        self.networkidle_var.set(data["networkidle"])
        self.load_wait_var.set(data["load_wait"])
        self.state_var.set(data["state"])
        self.selector_var.set(data["selector"])
        self.res_cmb_var.set(data["resolution"])
        self.vw_var.set(data["viewport_width"])
        self.vh_var.set(data["viewport_height"])
        self._show_advanced_var.set(data["show_advanced"])
        self._show_runtime_log_var.set(data["show_runtime_log"])
        self._on_resolution_change()
        self._apply_config_mode()
        self._sync_advanced_visibility()
        self._sync_runtime_log_visibility()
        self._render_log_text()

    def _import_settings(self):
        if self._running:
            messagebox.showwarning("提示", "任务运行中，停止后再导入设置")
            return
        path = filedialog.askopenfilename(
            title="导入设置",
            filetypes=[("JSON 设置文件", "*.json"), ("所有文件", "*.*")],
        )
        if not path:
            return
        try:
            base = self._exportable_settings()
            imported = load_exported_settings(path, base)
        except Exception as e:
            messagebox.showerror("导入失败", str(e))
            return
        self._apply_imported_settings(imported)
        self.log_queue.put(f"用户操作：导入设置：{path}", "user")
        self._save_settings()
        messagebox.showinfo("导入成功", "设置已导入并保存")

    def _parse_hours(self) -> float:
        raw = str(self.hours_var.get()).strip()
        try:
            return float(raw)
        except Exception:
            return -1.0

    def _collect_task(self) -> TaskConfig:
        params = self._current_scroll_params()
        human_like = (
            bool(self.human_var.get())
            if self.config_mode_var.get() == MODE_CUSTOM
            else True
        )
        return TaskConfig(
            url=self.url_entry.get_value(),
            mode=params["mode"],
            step=params["step"],
            step_jitter=params["step_jitter"],
            pause=params["pause"],
            pause_jitter=params["pause_jitter"],
            loops=int(self.loops_var.get()),
            smooth=params["smooth"],
            selector=self.selector_var.get().strip() or None,
            load_wait=float(self.load_wait_var.get()),
            networkidle=bool(self.networkidle_var.get()),
            viewport_width=int(self.vw_var.get()),
            viewport_height=int(self.vh_var.get()),
            window="offscreen" if self.hide_window_var.get() else "visible",
            human_like=human_like,
            anti_bg_detect=bool(self.anti_bg_var.get()),
            state=self.state_var.get(),
            duration_hours=self._parse_hours(),
            auto_shutdown=bool(self.auto_shutdown_var.get()),
            account=self.account_var.get().strip(),
            password=self.password_var.get(),
            device_scale_factor=self.dpi_scale,
        )

    def _set_controls_enabled(self, enabled: bool):
        state = "normal" if enabled else "disabled"
        for w in self._locked_widgets:
            try:
                cls = w.winfo_class()
                if cls == "TCombobox":
                    w.configure(state="readonly" if enabled else "disabled")
                elif cls in ("TCheckbutton", "TButton"):
                    w.configure(state=state)
                elif cls == "Entry":
                    if w in (self.vw_entry, self.vh_entry) and self.res_cmb_var.get() != "自定义":
                        w.configure(state="disabled")
                    else:
                        w.configure(state=state)
                else:
                    w.configure(state=state)
            except Exception:
                pass

    def _load_settings(self):
        data = load_settings(self.settings_path)
        if not data:
            return
        try:
            remember = bool(data.get("remember_credentials", False))
            self.remember_var.set(remember)
            self.account_var.set(data.get("account", "") if remember else "")
            self.password_var.set(data.get("password", "") if remember else "")
            self.url_entry.set_value(data.get("url", DEFAULT_URL))
            config_mode = data.get("config_mode", MODE_STANDARD)
            self.config_mode_var.set(config_mode if config_mode in SCROLL_MODE_CHOICES else MODE_STANDARD)
            self.mode_var.set(data.get("mode", MODE_DISPLAY[DEFAULT_PARAMS["mode"]]))
            self.step_var.set(safe_int(data.get("step", DEFAULT_PARAMS["step"]), DEFAULT_PARAMS["step"]))
            self.step_jitter_var.set(safe_float(data.get("step_jitter", DEFAULT_PARAMS["step_jitter"]), DEFAULT_PARAMS["step_jitter"]))
            self.pause_var.set(safe_float(data.get("pause", DEFAULT_PARAMS["pause"]), DEFAULT_PARAMS["pause"]))
            self.pause_jitter_var.set(safe_float(data.get("pause_jitter", DEFAULT_PARAMS["pause_jitter"]), DEFAULT_PARAMS["pause_jitter"]))
            self.loops_var.set(safe_int(data.get("loops", -1), -1))
            self.smooth_var.set(bool(data.get("smooth", True)))
            self.hours_var.set(format_hours_value(data.get("duration_hours", -1)))
            self.auto_shutdown_var.set(bool(data.get("auto_shutdown", False)))
            self.human_var.set(bool(data.get("human_like", True)))
            self.anti_bg_var.set(bool(data.get("anti_bg_detect", False)))
            self.hide_window_var.set(bool(data.get("hide_window", False)))
            self.networkidle_var.set(bool(data.get("networkidle", False)))
            self.load_wait_var.set(safe_float(data.get("load_wait", 4.0), 4.0))
            self.state_var.set(str(data.get("state", "storage_state.json")))
            self.selector_var.set(str(data.get("selector", "")))
            self.res_cmb_var.set(data.get("resolution", self._default_res_name))
            self.vw_var.set(safe_int(data.get("viewport_width", self._default_vw), self._default_vw))
            self.vh_var.set(safe_int(data.get("viewport_height", self._default_vh), self._default_vh))
            mode = data.get("theme_mode", self._theme_mode)
            if mode in (MODE_LIGHT, MODE_DARK):
                self._theme_mode = mode
            self._show_advanced_var.set(bool(data.get("show_advanced", False)))
            # 运行日志面板每次启动默认关闭，不沿用旧配置中的显示状态。
            self._show_runtime_log_var.set(False)
            geom = data.get("geometry")
            if geom:
                try:
                    self.root.geometry(geom)
                except Exception:
                    pass
            pos = data.get("paned_pos")
            if pos:
                self._saved_paned_pos = int(pos)
        except Exception:
            pass

    def _save_settings(self):
        try:
            paned_pos = None
            try:
                paned_pos = self.body_paned.sashpos(0)
            except Exception:
                pass
            remember = bool(self.remember_var.get())
            data = {
                "remember_credentials": remember,
                "account": self.account_var.get().strip() if remember else "",
                "password": self.password_var.get() if remember else "",
                "url": self.url_entry.get_value(),
                "config_mode": self.config_mode_var.get(),
                "mode": self.mode_var.get(),
                "step": self.step_var.get(),
                "step_jitter": self.step_jitter_var.get(),
                "pause": self.pause_var.get(),
                "pause_jitter": self.pause_jitter_var.get(),
                "loops": self.loops_var.get(),
                "smooth": self.smooth_var.get(),
                "duration_hours": self._parse_hours(),
                "auto_shutdown": self.auto_shutdown_var.get(),
                "human_like": self.human_var.get(),
                "anti_bg_detect": self.anti_bg_var.get(),
                "hide_window": self.hide_window_var.get(),
                "networkidle": self.networkidle_var.get(),
                "load_wait": self.load_wait_var.get(),
                "state": self.state_var.get(),
                "selector": self.selector_var.get(),
                "resolution": self.res_cmb_var.get(),
                "viewport_width": self.vw_var.get(),
                "viewport_height": self.vh_var.get(),
                "theme_mode": self._theme_mode,
                "show_advanced": bool(self._show_advanced_var.get()),
                "show_runtime_log": bool(self._show_runtime_log_var.get()),
                "geometry": self._geometry_with_log or self.root.geometry(),
                "paned_pos": paned_pos,
            }
            save_settings_atomic(self.settings_path, data)
        except Exception:
            pass

    def start_run(self):
        if self._is_busy():
            messagebox.showwarning("提示", "已有任务在运行")
            return
        self.log_queue.put("用户操作：点击开始", "user")
        self._save_settings()
        task = self._collect_task()
        if not task.url:
            messagebox.showerror("错误", "请填写网址")
            return
        self._launch_worker([task])

    def _launch_worker(self, tasks: list[TaskConfig]):
        self.stop_event.clear()
        self._handled_finish = False
        self._shutdown_deadline = None
        self.cancel_shutdown_btn.pack_forget()
        worker = ScrollWorker(tasks, self.log_queue, self.stop_event, self.dpi_scale)
        self._current_worker = worker
        self.worker = threading.Thread(target=worker.run, daemon=True)
        self.worker.start()
        self._running = True
        self._refresh_buttons()
        self._set_status("运行中…")
        self._set_controls_enabled(False)

    def stop_run(self):
        if self._running:
            self.log_queue.put("用户操作：点击停止", "user")
            self.stop_event.set()
            self._set_status("正在停止…", danger=True)

    def on_quit(self):
        if self._is_busy():
            if not messagebox.askyesno("确认", "任务还在运行，确定退出？"):
                return
            self.stop_event.set()
        self._save_settings()
        self._quitting = True
        self._set_status("正在退出…", danger=True)
        self._wait_and_destroy()

    def _wait_and_destroy(self):
        still_alive = self.worker is not None and self.worker.is_alive()
        if still_alive:
            self.root.after(150, self._wait_and_destroy)
        else:
            try:
                self._save_settings()
            except Exception:
                pass
            self.root.destroy()

    def _is_busy(self):
        return self._running

    def _refresh_buttons(self):
        busy = self._is_busy()
        self.start_btn.set_kind("outline" if busy else "accent")
        self.start_btn.set_text("■ 停止 (F6)" if busy else "▶ 开始 (F5)")
        self.start_btn.set_state("normal")

    def _toggle_run(self):
        if self._running:
            self.stop_run()
        else:
            self.start_run()

    def _after_worker_finish(self):
        w = self._current_worker
        if not w:
            return
        state = w.state
        if state == RunState.TIMEOUT:
            self.log_queue.put("挂机结束：已达到设定挂机时长", "end")
            if w.auto_shutdown:
                self._do_shutdown("任务完成或出错，120秒后自动关机")
            else:
                messagebox.showinfo("挂机结束", "已达到设定挂机时长，任务已停止。")
        elif state == RunState.COMPLETED:
            self.log_queue.put("任务完成", "end")
            if w.auto_shutdown:
                self._do_shutdown("任务完成或出错，120秒后自动关机")
            else:
                messagebox.showinfo("任务完成", "任务已正常完成。")
        elif state == RunState.LOGIN_EXPIRED:
            self.log_queue.put("任务结束：登录态失效，请重新登录", "error")
            messagebox.showwarning("登录失效", "检测到登录态可能已失效，请检查账号密码后重试。")
        elif state == RunState.CAPTCHA:
            self.log_queue.put("任务结束：检测到验证码，需要手动处理", "error")
            messagebox.showwarning("需要验证", "检测到验证码/滑块，请手动处理后重新开始。")
        elif state == RunState.ERROR:
            self.log_queue.put("任务因出错结束", "error")
            if w.auto_shutdown:
                self._do_shutdown("连续出错达到阈值，120秒后自动关机")
        elif state == RunState.STOPPED:
            self.log_queue.put("任务已手动停止", "end")

    def _do_shutdown(self, msg: str):
        self.log_queue.put("执行自动关机：" + msg, "auto")
        try:
            subprocess.Popen(
                f'shutdown /s /t {SHUTDOWN_DELAY} /c "AutoScroll shutdown scheduled"',
                shell=True,
            )
            self._shutdown_deadline = time.monotonic() + SHUTDOWN_DELAY
            self.cancel_shutdown_btn.pack(side="right", padx=(4, 4))
            self.log_queue.put(
                f"已提交关机指令，{SHUTDOWN_DELAY} 秒后关机；可点击“取消关机”或执行 shutdown /a",
                "auto",
            )
        except Exception as e:
            self.log_queue.put(f"关机指令失败：{e}", "error")

    def _cancel_shutdown(self):
        try:
            subprocess.Popen("shutdown /a", shell=True)
            self.log_queue.put("用户操作：取消自动关机", "user")
        except Exception as e:
            self.log_queue.put(f"取消关机失败：{e}", "error")
        self._shutdown_deadline = None
        self.cancel_shutdown_btn.pack_forget()

    def _poll_queue(self):
        try:
            self._append_log_entries(self.log_queue.drain())
            extra = ""
            if self._shutdown_deadline is not None:
                rem = self._shutdown_deadline - time.monotonic()
                if rem <= 0:
                    self._shutdown_deadline = None
                    self.cancel_shutdown_btn.pack_forget()
                else:
                    extra = f" | 关机倒计时 {int(rem)} 秒"
            if self._running and self._current_worker:
                try:
                    self._set_status(self._current_worker.status_text() + extra)
                except Exception:
                    pass
            if self._running and self.worker and not self.worker.is_alive():
                self._running = False
                self._refresh_buttons()
                self._set_controls_enabled(True)
                self._on_resolution_change()
                self._set_status("就绪" + extra)
                self.log_queue.put("任务线程已结束", "end")
                if not self._handled_finish:
                    self._handled_finish = True
                    self._after_worker_finish()
        except Exception as e:
            print(f"poll error: {e}", file=sys.stderr)
        finally:
            if not self._quitting:
                self.root.after(100, self._poll_queue)

    def apply_theme(self, name: str, save: bool = True, colors: Optional[dict] = None,
                    color_only: bool = False):
        colors = apply_theme_colors(self.root, self.style, name, colors=colors, color_only=color_only)
        self._theme_mode = theme_mode(name)
        try:
            self.theme_toggle.set_mode(self._theme_mode)
        except Exception:
            pass
        if hasattr(self, "log_text"):
            self.log_text.tag_config("info", foreground=colors["log_fg"])
            self.log_text.tag_config("error", foreground=colors["log_error"])
            self.log_text.tag_config("user", foreground=colors["log_user"])
            self.log_text.tag_config("auto", foreground=colors["log_auto"])
            self.log_text.tag_config("end", foreground=colors["log_end"])
        if save:
            self._save_settings()


def main():
    root = tk.Tk()
    App(root)
    root.mainloop()


if __name__ == "__main__":
    main()
