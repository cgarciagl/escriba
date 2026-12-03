"""
Escriba — Lanzador universal (Alt+Space).

Búsqueda difusa de apps instaladas y portables, carpetas favoritas, historial de
portapapeles, calculadora, conversores, utilidades offline, comandos del sistema
y respuestas rápidas de IA.
"""

from __future__ import annotations

import json
import threading
import time
import tkinter as tk
import webbrowser
from typing import TYPE_CHECKING

import pyperclip
import ttkbootstrap as tb
from ttkbootstrap.constants import *

from escriba.assistant.actions import (
    action_name, expand_prompt_vars, extract_prompt_inputs, is_translation_action, load_actions,
    strip_code_fences,
)
from escriba.assistant.ai_clients import generate_text, is_ready
from escriba.core.config import ConfigManager, tr
from escriba.core.constants import APP_NAME
from escriba.launcher.core import (
    LAUNCHER_DISK_CACHE_TTL,
    _TR_LANG_NAMES,
    _shell_label,
    _truncate,
    filter_launcher_items,
    get_system_commands,
    load_custom_launcher_apps,
    load_favorite_folders,
    load_launcher_cache,
    save_launcher_cache,
)
from escriba.plataforma import (
    bring_app_to_front, clipboard_copy, clipboard_paste, discover_installed_apps,
    get_foreground_app_name, get_foreground_window, launch_app, monitor_workarea, open_folder,
    run_system_command,
)
from escriba.ui.common import (
    _FM_ACCENT, _FM_ACCENT_TEXT, _FM_BADGE, _FM_BG, _FM_BORDER, _FM_CARD, _FM_DANGER, _FM_HOVER,
    _FM_MUTED, _FM_SEP, _FM_TEXT, _FM_WARNING, MONO_FONT, UI_FONT, fade_window, scaled,
)
from escriba.assistant.result import ResultWindow, _used_model, provider_badge, start_ai_action

if TYPE_CHECKING:
    from escriba.app import EscribaApp


# ─────────────────────────────────────────────────────────────
# Lanzador de aplicaciones y comandos del sistema (estilo Ueli)
# ─────────────────────────────────────────────────────────────
LAUNCHER_WIDTH = 540
LAUNCHER_MAX_LIST_HEIGHT = 380



class LauncherWindow:
    """Lanzador rápido estilo Ueli (Alt+Space) para abrir apps y comandos del sistema."""

    def __init__(self, app: EscribaApp, cache_path: str | None = None):
        self.app = app
        self.window = None
        self._cache_path = cache_path
        self._apps_cache, self._apps_loaded_at = load_launcher_cache(cache_path)
        self._indexing: bool = False
        self._items: list[dict] = []
        self._rows: list[list[tk.Widget]] = []
        self._sel: int = 0
        self._query: str = ""
        self._pending_confirm: dict | None = None
        self._canvas = None
        self._inner_list = None
        self._canvas_win = None
        self._vscroll = None
        self._count_lbl = None
        self._confirm_bar = None
        self._confirm_lbl = None
        self._footer_frame = None
        self._prev_hwnd = None
        self._app_name = ""
        self._actions: list[dict] = []
        self._inline_frame = None
        self._inline_text = None
        self._inline_status = None
        self._inline_cancel: threading.Event | None = None
        self._inline_data: dict | None = None

    def _cache_is_fresh(self) -> bool:
        return bool(
            self._apps_cache
            and self._apps_loaded_at > 0
            and (time.time() - self._apps_loaded_at) < LAUNCHER_DISK_CACHE_TTL
        )

    def _all_apps(self) -> list[dict]:
        folders = load_favorite_folders()
        custom = load_custom_launcher_apps()
        if not custom and not folders:
            return self._apps_cache
        custom_names = {c["name"].lower() for c in custom}
        base = custom + [a for a in self._apps_cache if a.get("name", "").lower() not in custom_names]
        return folders + base

    def preload_apps(self, force: bool = False, notify: bool = False):
        """Indexa las aplicaciones instaladas en segundo plano solo si el caché en disco caducó."""
        if self._indexing:
            return
        if not force and self._cache_is_fresh():
            return
        self._indexing = True

        def task():
            try:
                apps = discover_installed_apps()
                save_launcher_cache(apps, self._cache_path)
            except Exception:
                apps = list(self._apps_cache)

            def finish():
                self._apps_cache = apps
                self._apps_loaded_at = time.time()
                self._indexing = False
                if self.window and self.window.winfo_exists():
                    self._update_count_badge()
                    self._refresh_results()
                if notify:
                    self.app.tooltip.show(
                        tr("launcher.refreshed", count=len(self._all_apps())), "success", 2500
                    )

            self.app.schedule(finish)

        threading.Thread(target=task, daemon=True).start()

    def toggle(self):
        """Alterna la visibilidad del lanzador (igual que Ueli / Spotlight)."""
        if self.window and self.window.winfo_exists():
            self.hide()
        else:
            self.show()

    def _place_window(self, win):
        win.update_idletasks()
        px, py = win.winfo_pointerx(), win.winfo_pointery()
        area = monitor_workarea(px, py) or (
            0, 0, win.winfo_screenwidth(), win.winfo_screenheight() - scaled(win, 40)
        )
        left, top, right, bottom = area
        w = scaled(win, LAUNCHER_WIDTH)
        x = left + max(0, (right - left - w) // 2)
        y = top + max(scaled(win, 40), int((bottom - top) * 0.20))
        win.geometry(f"{w}x{win.winfo_reqheight()}+{x}+{y}")

    def _update_count_badge(self):
        if not self._count_lbl or not self.window or not self.window.winfo_exists():
            return
        total = len(self._all_apps())
        if self._indexing and total == 0:
            self._count_lbl.configure(text=tr("launcher.indexing"))
        else:
            self._count_lbl.configure(text=tr("launcher.apps_count", count=total))

    def show(self):
        self.hide()
        self._query = ""
        self._sel = 0
        self._pending_confirm = None
        self._prev_hwnd = get_foreground_window()
        self._app_name = get_foreground_app_name(self._prev_hwnd)
        try:
            self._actions, _ = load_actions()
        except Exception:
            self._actions = []

        if not self._cache_is_fresh():
            self.preload_apps()

        win = tk.Toplevel(self.app.root)
        win.overrideredirect(True)
        win.attributes("-topmost", True)
        win.attributes("-alpha", 0.0)
        win.configure(bg=_FM_BORDER)
        self.window = win

        inner = tk.Frame(win, bg=_FM_BG, padx=14, pady=12)
        inner.pack(fill=BOTH, expand=True, padx=1, pady=1)

        # ── Encabezado compacto ─────────────────────────────
        hdr = tk.Frame(inner, bg=_FM_BG)
        hdr.pack(fill=X, pady=(0, 8))
        tk.Label(hdr, text="⚡", font=(UI_FONT, 11), bg=_FM_BG, fg=_FM_ACCENT).pack(side=LEFT)
        tk.Label(hdr, text=f" {APP_NAME}", font=(UI_FONT, 10, "bold"),
                 bg=_FM_BG, fg=_FM_TEXT).pack(side=LEFT)
        tk.Label(hdr, text=f"  ·  {tr('launcher.title')}",
                 font=(UI_FONT, 9), bg=_FM_BG, fg=_FM_ACCENT_TEXT).pack(side=LEFT)
        close = tk.Label(hdr, text="✕", font=(UI_FONT, 10), bg=_FM_BG, fg=_FM_MUTED, cursor="hand2")
        close.pack(side=RIGHT)
        close.bind("<Button-1>", lambda e: self.hide())
        self._count_lbl = tk.Label(hdr, text="", font=(UI_FONT, 8), bg=_FM_BG, fg=_FM_MUTED)
        self._count_lbl.pack(side=RIGHT, padx=(0, 10))
        self._update_count_badge()

        # ── Campo de búsqueda ───────────────────────────────
        box = tk.Frame(inner, bg=_FM_CARD, highlightthickness=1,
                       highlightbackground=_FM_ACCENT, highlightcolor=_FM_ACCENT)
        box.pack(fill=X)
        tk.Label(box, text="⌕", font=(UI_FONT, 14), bg=_FM_CARD, fg=_FM_ACCENT,
                 padx=8).pack(side=LEFT)
        self.search_var = tk.StringVar()
        self.input = tk.Entry(
            box, textvariable=self.search_var, font=(UI_FONT, 12),
            bg=_FM_CARD, fg=_FM_TEXT, insertbackground=_FM_ACCENT,
            relief="flat", borderwidth=0, highlightthickness=0,
        )
        self.input.pack(side=LEFT, fill=X, expand=True, ipady=8, padx=(0, 8))
        self._placeholder = tk.Label(
            box, text=tr("launcher.placeholder"), font=(UI_FONT, 11),
            bg=_FM_CARD, fg=_FM_MUTED, bd=0,
        )
        self._placeholder.place(x=scaled(win, 34), rely=0.5, anchor=W)
        self._placeholder.bind("<Button-1>", lambda e: self.input.focus_set())

        # ── Lista de resultados con scroll ──────────────────
        self.list_frame = tk.Frame(inner, bg=_FM_BG)
        self.list_frame.pack(fill=X, pady=(8, 0))
        self._canvas = tk.Canvas(self.list_frame, bg=_FM_BG, highlightthickness=0, bd=0, height=0)
        self._vscroll = tb.Scrollbar(
            self.list_frame, orient="vertical",
            command=self._canvas.yview, style="Escriba.Vertical.TScrollbar",
        )
        self._canvas.configure(yscrollcommand=self._vscroll.set)
        self._inner_list = tk.Frame(self._canvas, bg=_FM_BG)
        self._canvas_win = self._canvas.create_window((0, 0), window=self._inner_list, anchor="nw")
        self._canvas.pack(side=LEFT, fill=BOTH, expand=True)
        self._inner_list.bind("<Configure>", lambda e: self._sync_scroll_region())
        self._canvas.bind(
            "<Configure>",
            lambda e: self._canvas.itemconfigure(self._canvas_win, width=e.width),
        )
        for seq in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            self._canvas.bind(seq, self._on_mousewheel)
            self._inner_list.bind(seq, self._on_mousewheel)

        # ── Tarjeta de respuesta inline de IA ───────────────
        self._inline_frame = tk.Frame(
            inner, bg=_FM_CARD, padx=12, pady=10,
            highlightthickness=1, highlightbackground=_FM_ACCENT,
        )
        self._inline_status = tk.Label(
            self._inline_frame, text="", font=(UI_FONT, 8, "bold"),
            bg=_FM_CARD, fg=_FM_ACCENT_TEXT, anchor=W,
        )
        self._inline_status.pack(fill=X, pady=(0, 6))
        self._inline_text = tk.Text(
            self._inline_frame, height=4, wrap=tk.WORD, font=(UI_FONT, 10),
            bg=_FM_CARD, fg=_FM_TEXT, relief="flat", borderwidth=0,
            highlightthickness=0, state="disabled",
        )
        self._inline_text.pack(fill=X)
        tk.Label(
            self._inline_frame, text=tr("launcher.inline_hint"), font=(UI_FONT, 8),
            bg=_FM_CARD, fg=_FM_MUTED, anchor=W,
        ).pack(fill=X, pady=(6, 0))

        # ── Barra de confirmación inline (comandos críticos) ─
        self._confirm_bar = tk.Frame(inner, bg=_FM_CARD, padx=10, pady=8,
                                     highlightthickness=1, highlightbackground=_FM_WARNING)
        confirm_btns = tk.Frame(self._confirm_bar, bg=_FM_CARD)
        confirm_btns.pack(side=RIGHT, padx=(8, 0))
        tb.Button(
            confirm_btns, text=tr("common.cancel"), style="Escriba.TButton",
            command=self._cancel_confirm,
        ).pack(side=RIGHT, padx=(6, 0))
        tb.Button(
            confirm_btns, text=tr("launcher.confirm_btn"), bootstyle="warning",
            command=self._confirm_pending,
        ).pack(side=RIGHT)
        confirm_col = tk.Frame(self._confirm_bar, bg=_FM_CARD)
        confirm_col.pack(side=LEFT, fill=X, expand=True)
        self._confirm_lbl = tk.Label(
            confirm_col, text="", font=(UI_FONT, 9, "bold"),
            bg=_FM_CARD, fg=_FM_WARNING, anchor=W,
        )
        self._confirm_lbl.pack(fill=X)
        tk.Label(
            confirm_col, text=tr("launcher.confirm_hint"), font=(UI_FONT, 8),
            bg=_FM_CARD, fg=_FM_MUTED, anchor=W,
        ).pack(fill=X)

        # ── Pie ─────────────────────────────────────────────
        self._footer_frame = tk.Frame(inner, bg=_FM_BG)
        self._footer_frame.pack(fill=X, pady=(8, 0))
        tk.Frame(self._footer_frame, bg=_FM_SEP, height=1).pack(fill=X, pady=(0, 6))
        tk.Label(self._footer_frame, text=tr("launcher.footer"),
                 font=(UI_FONT, 8), bg=_FM_BG, fg=_FM_MUTED).pack(anchor=W)

        self._bind_keys(win)
        self._refresh_results()

        self._place_window(win)
        fade_window(win, 0.98, 0.22)
        win.bind("<FocusOut>", lambda e: win.after(220, self._check_focus))
        bring_app_to_front()
        win.focus_force()
        self.input.focus_set()

    def _bind_keys(self, win):
        def stop(handler):
            def wrapper(event):
                handler()
                return "break"
            return wrapper

        self.input.bind("<Up>", stop(lambda: self._move(-1)))
        self.input.bind("<Down>", stop(lambda: self._move(1)))
        self.input.bind("<Return>", stop(self._on_enter))
        self.input.bind("<KP_Enter>", stop(self._on_enter))
        self.input.bind("<Shift-Return>", stop(self._on_shift_enter))
        self.input.bind("<Shift-KP_Enter>", stop(self._on_shift_enter))
        self.input.bind("<Control-Shift-Return>", stop(self._on_admin_enter))
        self.input.bind("<Control-Shift-KP_Enter>", stop(self._on_admin_enter))
        self.input.bind("<Tab>", stop(self._on_tab))
        self.input.bind("<Escape>", stop(self._on_escape))
        self.input.bind("<KeyRelease>", lambda e: self._on_query_change())
        win.bind("<Escape>", lambda e: self._on_escape())

    def _on_mousewheel(self, event):
        if self._canvas and self._vscroll.winfo_ismapped():
            if getattr(event, "num", None) == 4:
                delta = -1
            elif getattr(event, "num", None) == 5:
                delta = 1
            else:
                delta = -1 if event.delta > 0 else 1
            self._canvas.yview_scroll(delta, "units")

    def _sync_scroll_region(self):
        if not self._canvas or not self._inner_list or not self.window or not self.window.winfo_exists():
            return
        self._canvas.configure(scrollregion=self._canvas.bbox("all"))
        req_h = self._inner_list.winfo_reqheight()
        max_h = scaled(self.window, LAUNCHER_MAX_LIST_HEIGHT)
        self._canvas.configure(height=min(req_h, max_h))
        if req_h > max_h:
            if not self._vscroll.winfo_ismapped():
                self._vscroll.pack(side=RIGHT, fill=Y)
        else:
            if self._vscroll.winfo_ismapped():
                self._vscroll.pack_forget()
        w = scaled(self.window, LAUNCHER_WIDTH)
        self.window.update_idletasks()
        self.window.geometry(f"{w}x{self.window.winfo_reqheight()}")

    def _on_query_change(self):
        if not self.window or not self.window.winfo_exists():
            return
        query = self.search_var.get()
        if query:
            self._placeholder.place_forget()
        else:
            self._placeholder.place(x=scaled(self.window, 34), rely=0.5, anchor=W)
        if query != self._query:
            self._query = query
            self._cancel_confirm()
            self._dismiss_inline()
            self._refresh_results()

    def _refresh_results(self):
        usage = ConfigManager.get("launcher_usage", {}) or {}
        cb_hist = getattr(self.app, "clipboard_history", None)
        self._items = filter_launcher_items(
            self._all_apps(), get_system_commands(), self._query, usage=usage,
            actions=self._actions, allow_ai_fallback=is_ready(),
            clipboard_history=cb_hist,
        )
        self._sel = 0
        self._render()

    def _render(self):
        if not self._inner_list or not self.window or not self.window.winfo_exists():
            return
        for child in self._inner_list.winfo_children():
            child.destroy()
        self._rows = []

        if not self._items:
            tk.Label(
                self._inner_list,
                text=tr("launcher.empty", query=_truncate(self._query, 32)),
                font=(UI_FONT, 9), bg=_FM_BG, fg=_FM_MUTED, pady=12,
            ).pack(anchor=W, padx=6)
            self.window.update_idletasks()
            self._sync_scroll_region()
            return

        grouped = not self._query.strip()
        last_section = None
        for index, item in enumerate(self._items):
            if grouped:
                section = item.get("section", "")
                if section and section != last_section:
                    tk.Label(
                        self._inner_list, text=section, font=(UI_FONT, 8, "bold"),
                        bg=_FM_BG, fg=_FM_MUTED,
                    ).pack(anchor=W, padx=6, pady=(6, 2))
                    last_section = section
            self._rows.append(self._make_row(index, item))

        self._highlight()
        self.window.update_idletasks()
        self._sync_scroll_region()

    def _make_row(self, index: int, item: dict) -> list[tk.Widget]:
        row = tk.Frame(self._inner_list, bg=_FM_BG, cursor="hand2", padx=8, pady=5)
        row.pack(fill=X)

        kind = item.get("kind")
        is_sys = kind == "system"
        is_calc = kind == "calc"
        is_util = kind in ("util", "util_json")
        is_web = kind == "web"
        is_folder = kind == "folder"
        is_cb = kind in ("cb", "cb_empty")
        is_ai = kind in ("ai_ask", "ai_cmd", "ai_clip", "ai_tr", "ai_action")
        is_mono = is_calc or kind == "util"
        icon = item.get("icon") or "▸"
        icon_fg = item.get("icon_fg") or (
            _FM_DANGER if item.get("confirm")
            else (_FM_ACCENT if (is_sys or is_calc or is_ai or is_web or is_util or is_folder or is_cb) else _FM_ACCENT_TEXT)
        )
        icon_lbl = tk.Label(row, text=icon, width=2, font=(UI_FONT, 12, "bold" if is_calc else "normal"),
                            bg=_FM_BG, fg=icon_fg)
        icon_lbl.pack(side=LEFT)

        text_col = tk.Frame(row, bg=_FM_BG)
        text_col.pack(side=LEFT, fill=X, expand=True, padx=(6, 8))
        name_lbl = tk.Label(
            text_col, text=_truncate(item.get("name", ""), 48),
            font=(MONO_FONT if is_mono else UI_FONT, 11 if is_calc else 10,
                  "bold" if (is_sys or is_calc or is_ai or is_web) else "normal"),
            bg=_FM_BG, fg=_FM_TEXT, anchor=W,
        )
        name_lbl.pack(fill=X)
        subtitle = _truncate(item.get("subtitle", ""), 64)
        sub_lbl = None
        if subtitle:
            sub_lbl = tk.Label(
                text_col, text=subtitle, font=(UI_FONT, 8),
                bg=_FM_BG, fg=_FM_MUTED, anchor=W,
            )
            sub_lbl.pack(fill=X)

        badge_map = {
            "calc": tr("launcher.badge_calc"),
            "system": tr("launcher.badge_system"),
            "custom": tr("launcher.badge_custom"),
            "folder": tr("launcher.badge_folder"),
            "web": tr("launcher.badge_web"),
            "util": tr("launcher.badge_util"),
            "util_json": tr("launcher.badge_util"),
            "cb": tr("launcher.badge_cb"),
            "cb_empty": tr("launcher.badge_cb"),
            "ai_ask": tr("launcher.badge_ai"),
            "ai_clip": tr("launcher.badge_ai"),
            "ai_cmd": tr("launcher.badge_cmd"),
            "ai_tr": tr("launcher.badge_tr"),
            "ai_action": tr("launcher.badge_action"),
        }
        badge_text = badge_map.get(kind, tr("launcher.badge_app"))
        badge = tk.Label(
            row, text=badge_text, font=(MONO_FONT, 8), bg=_FM_BADGE, fg=_FM_MUTED,
            padx=6, pady=1, highlightthickness=1, highlightbackground=_FM_BORDER,
        )
        badge.pack(side=RIGHT)

        bg_widgets: list[tk.Widget] = [row, icon_lbl, text_col, name_lbl]
        if sub_lbl is not None:
            bg_widgets.append(sub_lbl)
        all_widgets = bg_widgets + [badge]
        for w in all_widgets:
            w.bind("<Button-1>", lambda e, i=index: self._run_index(i))
            w.bind("<Enter>", lambda e, i=index: self._set_selection(i))
            for seq in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
                w.bind(seq, self._on_mousewheel)
        return bg_widgets

    def _highlight(self):
        for i, widgets in enumerate(self._rows):
            bg = _FM_HOVER if i == self._sel else _FM_BG
            for w in widgets:
                w.configure(bg=bg)

    def _ensure_visible(self, index: int):
        if not self._canvas or not self._rows or not (0 <= index < len(self._rows)):
            return
        total_h = self._inner_list.winfo_reqheight()
        if total_h <= 0:
            return
        row = self._rows[index][0]
        y0 = row.winfo_y()
        y1 = y0 + row.winfo_height()
        top_frac, bot_frac = self._canvas.yview()
        if y0 < top_frac * total_h:
            self._canvas.yview_moveto(y0 / total_h)
        elif y1 > bot_frac * total_h:
            vis_h = (bot_frac - top_frac) * total_h
            self._canvas.yview_moveto(max(0.0, (y1 - vis_h) / total_h))

    def _set_selection(self, index: int):
        if 0 <= index < len(self._rows):
            self._sel = index
            self._highlight()

    def _move(self, delta: int):
        if self._rows:
            self._cancel_confirm()
            self._dismiss_inline()
            new_idx = (self._sel + delta) % len(self._rows)
            self._set_selection(new_idx)
            self._ensure_visible(new_idx)

    def _on_enter(self):
        if self._inline_data is not None:
            answer = (self._inline_data.get("text") or "").strip()
            if answer:
                self._copy_text(answer)
                self.hide()
                self.app.tooltip.show(tr("launcher.inline_copied"), "success", 2200)
            return
        if self._pending_confirm is not None:
            self._confirm_pending()
            return
        self._run_index(self._sel, force_window=False)

    def _on_shift_enter(self):
        if self._inline_data is not None:
            self._expand_inline_to_window()
            return
        if self._pending_confirm is not None:
            self._confirm_pending()
            return
        self._run_index(self._sel, force_window=True)

    def _on_admin_enter(self):
        if self._inline_data is not None or self._pending_confirm is not None:
            return
        self._run_index(self._sel, as_admin=True)

    def _on_tab(self):
        if self._inline_data is not None:
            self._expand_inline_to_window()

    def _on_escape(self):
        if self._inline_data is not None or self._inline_cancel is not None:
            self._dismiss_inline()
            return
        if self._pending_confirm is not None:
            self._cancel_confirm()
            return
        self.hide()

    @staticmethod
    def _copy_text(value: str):
        try:
            if not clipboard_copy(value):
                pyperclip.copy(value)
        except Exception:
            pass

    @staticmethod
    def _read_clipboard() -> str:
        try:
            native = clipboard_paste()
            if native is not None:
                return native
            return pyperclip.paste() or ""
        except Exception:
            return ""

    def _dismiss_inline(self):
        if self._inline_cancel is not None:
            self._inline_cancel.set()
            self._inline_cancel = None
        self._inline_data = None
        if self._inline_frame and self._inline_frame.winfo_ismapped():
            self._inline_frame.pack_forget()
            self._sync_scroll_region()

    def _set_inline_text(self, text: str, monospace: bool = False):
        if not self._inline_text or not self.window or not self.window.winfo_exists():
            return
        self._inline_text.configure(
            state="normal",
            font=(MONO_FONT if monospace else UI_FONT, 10),
        )
        self._inline_text.delete("1.0", tk.END)
        self._inline_text.insert("1.0", text)
        lines = max(2, min(8, text.count("\n") + max(1, len(text) // 58 + 1)))
        self._inline_text.configure(height=lines, state="disabled")
        self._sync_scroll_region()

    def _expand_inline_to_window(self):
        data = self._inline_data
        if not data or not (data.get("text") or "").strip():
            return
        hwnd = self._prev_hwnd
        self.hide()
        ResultWindow(
            self.app,
            data["text"].strip(),
            hwnd,
            prompt=data.get("prompt", ""),
            selected_text=data.get("selected_text", ""),
            provider=data.get("provider") or ConfigManager.get("provider", "gemini"),
            label=data.get("label", ""),
            model=data.get("model", ""),
        )

    def _show_confirm(self, item: dict):
        self._pending_confirm = item
        if self._confirm_bar and self._confirm_lbl and self.window and self.window.winfo_exists():
            self._confirm_lbl.configure(text=tr("launcher.confirm_prompt", name=item["name"]))
            if not self._confirm_bar.winfo_ismapped():
                self._confirm_bar.pack(fill=X, pady=(8, 0), before=self._footer_frame)
            self._sync_scroll_region()

    def _cancel_confirm(self):
        self._pending_confirm = None
        if self._confirm_bar and self._confirm_bar.winfo_ismapped():
            self._confirm_bar.pack_forget()
            self._sync_scroll_region()

    def _confirm_pending(self):
        item = self._pending_confirm
        self._pending_confirm = None
        if item is not None:
            self._execute_item(item)

    @staticmethod
    def _record_usage(item_id: str):
        if not item_id or item_id == "sys:refresh_apps":
            return
        try:
            usage = ConfigManager.get("launcher_usage", {}) or {}
            if not isinstance(usage, dict):
                usage = {}
            usage[item_id] = int(usage.get(item_id, 0) or 0) + 1
            ConfigManager.set("launcher_usage", usage)
        except Exception:
            pass

    def _run_index(self, index: int, force_window: bool = False, as_admin: bool = False):
        if not (0 <= index < len(self._items)):
            return
        item = self._items[index]
        if item.get("kind") == "system" and item.get("confirm"):
            self._show_confirm(item)
            return
        self._execute_item(item, force_window=force_window, as_admin=as_admin)

    def _build_ai_request(self, item: dict) -> tuple[str, str, str, dict]:
        """Devuelve (system_prompt, user_text, label, kwargs) para un ítem de IA del lanzador."""
        kind = item.get("kind")
        query = item.get("query", "")
        if kind == "ai_cmd":
            shell = _shell_label()
            prompt = (
                f"Genera el comando exacto de {shell} para la siguiente tarea. "
                "Devuelve ÚNICAMENTE el comando en una sola línea (o las líneas mínimas necesarias), "
                "sin explicaciones ni bloques Markdown."
            )
            return prompt, query, f"❯  {query}", {"temperature": 0.2, "strip_markdown": True, "apply_language": False}
        if kind == "ai_tr":
            target = item.get("target_lang", "")
            if target and target in _TR_LANG_NAMES:
                lang_name = _TR_LANG_NAMES[target]
                prompt = (
                    f"Translate the following text to {lang_name}. "
                    "Return ONLY the translated text, without explanations or comments."
                )
            else:
                prompt = (
                    "If the following text is in Spanish, translate it to English. "
                    "Otherwise, translate it to Spanish. "
                    "Return ONLY the translated text, without explanations or comments."
                )
            return prompt, query, f"◐  {query}", {"temperature": 0.2, "apply_language": False}
        # ai_ask (pregunta rápida)
        prompt = (
            "Responde de forma directa, clara y concisa. "
            "Si la respuesta es breve (un dato, fórmula o definición), entrégala en 1 a 4 líneas sin relleno."
        )
        return prompt, query, f"⚡  {_truncate(query, 32)}", {"apply_language": True}

    def _run_inline_ai(self, item: dict):
        if not is_ready():
            self.hide()
            self.app.tooltip.show(
                tr("menu.not_configured"),
                "warning", duration=None,
                action=(tr("menu.open_config"), self.app.open_config),
            )
            return

        self._dismiss_inline()
        prompt, user_text, label, kwargs = self._build_ai_request(item)
        monospace = item.get("kind") == "ai_cmd"
        cancel = threading.Event()
        self._inline_cancel = cancel
        self._inline_data = {
            "text": "",
            "prompt": prompt,
            "selected_text": user_text,
            "label": label,
            "provider": "",
            "model": "",
        }
        if self._inline_frame and self.window and self.window.winfo_exists():
            self._inline_status.configure(text=tr("launcher.inline_thinking", app=APP_NAME), fg=_FM_ACCENT_TEXT)
            self._set_inline_text("", monospace=monospace)
            if not self._inline_frame.winfo_ismapped():
                self._inline_frame.pack(fill=X, pady=(8, 0), before=self._footer_frame)
            self._sync_scroll_region()

        chunks: list[str] = []

        def on_chunk(piece: str):
            if cancel.is_set():
                return
            chunks.append(piece)
            joined = "".join(chunks)
            if kwargs.get("strip_markdown"):
                joined = strip_code_fences(joined)

            def _upd():
                if self._inline_cancel is not cancel or not self.window or not self.window.winfo_exists():
                    return
                if self._inline_data is not None:
                    self._inline_data["text"] = joined
                self._set_inline_text(joined, monospace=monospace)

            self.app.schedule(_upd)

        def task():
            try:
                res, provider = generate_text(
                    prompt, user_text,
                    on_chunk=on_chunk if ConfigManager.get("streaming", True) else None,
                    cancel_event=cancel,
                    temperature=kwargs.get("temperature"),
                    apply_language=kwargs.get("apply_language", True),
                )
                model = _used_model(provider)
                if kwargs.get("strip_markdown"):
                    res = strip_code_fences(res)
                if hasattr(self.app, "history"):
                    self.app.history.add(label, prompt, user_text, res, provider, model=model)

                def _done():
                    if self._inline_cancel is not cancel or not self.window or not self.window.winfo_exists():
                        return
                    self._inline_cancel = None
                    self._inline_data = {
                        "text": res,
                        "prompt": prompt,
                        "selected_text": user_text,
                        "label": label,
                        "provider": provider,
                        "model": model,
                    }
                    self._inline_status.configure(
                        text=provider_badge(provider, model),
                        fg=_FM_ACCENT_TEXT,
                    )
                    self._set_inline_text(res, monospace=monospace)

                self.app.schedule(_done)
            except Exception as exc:
                if cancel.is_set():
                    return
                err_msg = str(exc)

                def _err():
                    if self._inline_cancel is not cancel or not self.window or not self.window.winfo_exists():
                        return
                    self._inline_cancel = None
                    self._inline_data = None
                    self._inline_status.configure(text=tr("launcher.inline_error", error=err_msg), fg=_FM_DANGER)
                    self._sync_scroll_region()

                self.app.schedule(_err)

        threading.Thread(target=task, daemon=True).start()

    def _execute_item(self, item: dict, force_window: bool = False, as_admin: bool = False):
        kind = item.get("kind")

        if kind in ("ai_ask", "ai_cmd", "ai_tr"):
            if not is_ready():
                self.hide()
                self.app.tooltip.show(
                    tr("menu.not_configured"),
                    "warning", duration=None,
                    action=(tr("menu.open_config"), self.app.open_config),
                )
                return
            if not force_window and item.get("inline", True):
                self._run_inline_ai(item)
                return
            hwnd = self._prev_hwnd
            self.hide()
            prompt, user_text, label, kwargs = self._build_ai_request(item)
            start_ai_action(self.app, prompt, user_text, hwnd, label, **kwargs)
            return

        if kind == "ai_clip":
            hwnd = self._prev_hwnd
            self.hide()
            if not is_ready():
                self.app.tooltip.show(
                    tr("menu.not_configured"),
                    "warning", duration=None,
                    action=(tr("menu.open_config"), self.app.open_config),
                )
                return
            clip_text = self._read_clipboard().strip()
            if not clip_text:
                self.app.tooltip.show(tr("launcher.ai_clip_empty"), "warning", 3000)
                return
            query = item.get("query", "")
            expanded = expand_prompt_vars(query, extra_vars={"app": self._app_name})
            start_ai_action(
                self.app, expanded, clip_text, hwnd, f"📋  {_truncate(query, 28)}",
                apply_language=not is_translation_action(expanded),
            )
            return

        if kind == "ai_action":
            action = item["action"]
            hwnd = self._prev_hwnd
            app_name = self._app_name
            self.hide()
            if not is_ready():
                self.app.tooltip.show(
                    tr("menu.not_configured"),
                    "warning", duration=None,
                    action=(tr("menu.open_config"), self.app.open_config),
                )
                return
            inputs = extract_prompt_inputs(action["prompt"])
            extra = None
            if inputs and hasattr(self.app, "floating_menu"):
                extra = self.app.floating_menu._ask_prompt_inputs(action_name(action), inputs)
                if extra is None:
                    return
            prompt = expand_prompt_vars(action["prompt"], extra_vars={"app": app_name, **(extra or {})})
            kwargs = {"apply_language": not is_translation_action(action)}
            if action.get("model"):
                kwargs["model"] = action["model"]
            if action.get("temperature") is not None:
                kwargs["temperature"] = action["temperature"]
            if action.get("strip_markdown"):
                kwargs["strip_markdown"] = True
            start_ai_action(
                self.app, prompt, "", hwnd, action["label"],
                auto_replace=bool(action.get("auto_replace")),
                **kwargs,
            )
            return

        if kind == "cb_empty":
            return
        if kind == "cb":
            value = str(item.get("value") or "")
            hwnd = self._prev_hwnd
            self.hide()
            if not value:
                return
            if force_window and hasattr(self.app, "floating_menu"):
                self.app.floating_menu.show(value, hwnd)
                return
            self._copy_text(value)
            self.app.tooltip.show(tr("launcher.cb_copied"), "success", 2200)
            return

        self.hide()
        if kind == "util_json":
            raw_clip = self._read_clipboard().strip()
            try:
                parsed = json.loads(raw_clip)
            except Exception:
                self.app.tooltip.show(tr("launcher.util_json_invalid"), "warning", 3000)
                return
            if item.get("minify"):
                formatted = json.dumps(parsed, ensure_ascii=False, separators=(",", ":"))
            else:
                formatted = json.dumps(parsed, ensure_ascii=False, indent=2)
            self._copy_text(formatted)
            self.app.tooltip.show(tr("launcher.util_json_copied"), "success", 2200)
            return
        if kind == "folder":
            self._record_usage(item["id"])
            global_editor = str(ConfigManager.get("launcher_folder_editor", "vscode") or "vscode")
            global_custom = str(ConfigManager.get("launcher_folder_custom_editor", "") or "")
            if as_admin:
                mode = global_editor
                custom_cmd = global_custom
            elif force_window:
                mode = "terminal"
                custom_cmd = ""
            else:
                mode = item.get("open_with", "explorer")
                custom_cmd = item.get("custom_cmd") or global_custom
            try:
                open_folder(item.get("path", ""), mode=mode, custom_cmd=custom_cmd)
            except Exception as exc:
                self.app.tooltip.show(
                    tr("launcher.folder_error", name=item.get("name", ""), error=exc),
                    "danger",
                )
            return
        if kind == "web":
            url = str(item.get("url") or "").strip()
            if url:
                try:
                    webbrowser.open(url)
                except Exception as exc:
                    self.app.tooltip.show(
                        tr("launcher.launch_error", name=url, error=exc),
                        "danger",
                    )
            return
        if kind in ("calc", "util"):
            value = str(item.get("value") or "")
            if value:
                self._copy_text(value)
                self.app.tooltip.show(tr("launcher.calc_copied", value=value), "success", 2200)
            return
        if kind == "system":
            cmd_id = item.get("command_id", "")
            if cmd_id == "refresh_apps":
                self.preload_apps(force=True, notify=True)
                return
            self._record_usage(item["id"])
            try:
                run_system_command(cmd_id)
            except Exception as exc:
                self.app.tooltip.show(
                    tr("launcher.cmd_error", name=item.get("name", ""), error=exc),
                    "danger",
                )
            return

        self._record_usage(item["id"])
        try:
            launch_app(item, as_admin=as_admin)
        except Exception as exc:
            self.app.tooltip.show(
                tr("launcher.launch_error", name=item.get("name", ""), error=exc),
                "danger",
            )

    def _check_focus(self):
        if not self.window or not self.window.winfo_exists():
            return
        try:
            f = self.window.focus_get()
            if f is None or not str(f).startswith(str(self.window)):
                self.hide()
        except Exception:
            self.hide()

    def hide(self):
        self._pending_confirm = None
        if self._inline_cancel is not None:
            self._inline_cancel.set()
            self._inline_cancel = None
        self._inline_data = None
        if self.window and self.window.winfo_exists():
            self.window.destroy()
        self.window = None


