"""
Escriba — Lanzador universal (Alt+Space).

Búsqueda difusa de apps instaladas y portables, carpetas favoritas, historial de
portapapeles, calculadora, conversores, utilidades offline, comandos del sistema
y respuestas rápidas de IA.
"""

from __future__ import annotations

import json
import os
import threading
import time
import tkinter as tk
import webbrowser
from typing import TYPE_CHECKING
from urllib.parse import urlparse

import pyperclip
import ttkbootstrap as tb
from ttkbootstrap.constants import *

from escriba.assistant.actions import (
    action_name, expand_prompt_vars, extract_prompt_inputs, is_translation_action, load_actions,
)
from escriba.assistant.ai_clients import is_ready
from escriba.core.config import ConfigManager, tr
from escriba.core.constants import APP_NAME
from escriba.core.log import log_exception
from escriba.launcher.inline_ai import LauncherInlineAIMixin, build_ai_request
from escriba.launcher.core import (
    LAUNCHER_DISK_CACHE_TTL,
    _truncate,
    append_note,
    notes_path,
    save_snippet,
    filter_launcher_items,
    get_system_commands,
    launcher_empty_suggestions,
    launcher_result_presentation,
    load_custom_launcher_apps,
    load_favorite_folders,
    load_launcher_cache,
    load_snippets,
    save_launcher_cache,
)
from escriba.plataforma import (
    IS_MAC, IS_WINDOWS,
    bring_app_to_front, clipboard_copy, clipboard_paste, discover_installed_apps,
    get_foreground_app_name, get_foreground_window, launch_app, monitor_workarea, open_folder,
    open_path, run_system_command, shortcut_label,
)
from escriba.ui.common import (
    _FM_ACCENT, _FM_ACCENT_TEXT, _FM_BADGE, _FM_BG, _FM_BORDER, _FM_CARD, _FM_DANGER, _FM_HOVER,
    _FM_MUTED, _FM_SEP, _FM_TEXT, _FM_WARNING, MONO_FONT, UI_FONT, fade_window, scaled,
)
from escriba.assistant.result import _paste_to_origin, start_ai_action
from escriba.launcher.web import SUMMARIZE_URL_PROMPT, fetch_page_text

if TYPE_CHECKING:
    from escriba.app import EscribaApp


# ─────────────────────────────────────────────────────────────
# Lanzador de aplicaciones y comandos del sistema (estilo Ueli)
# ─────────────────────────────────────────────────────────────
LAUNCHER_WIDTH = 540
LAUNCHER_MAX_LIST_HEIGHT = 380

_KEY_HINTS = {
    "folder": "launcher.keys.folder",
    "web": "launcher.keys.web",
    "calc": "launcher.keys.copy",
    "util": "launcher.keys.copy",
    "util_json": "launcher.keys.copy",
    "cb": "launcher.keys.clipboard",
    "snippet": "launcher.keys.snippet",
    "snippet_new": "launcher.keys.save",
    "note": "launcher.keys.save",
    "history": "launcher.keys.history",
    "system": "launcher.keys.run",
    "ai_action": "launcher.keys.run",
    "ai_clip": "launcher.keys.run",
    "ai_sum": "launcher.keys.run",
    "noop": "launcher.keys.close",
    "help": "launcher.keys.close",
    "cb_empty": "launcher.keys.close",
}


def launcher_key_hints(item: dict | None) -> str:
    """Teclas útiles para un resultado del lanzador (debe reflejar lo que hace cada `_exec_*`)."""
    kind = (item or {}).get("kind")
    if item is None:
        key = "launcher.keys.close"
    elif kind in ("ai_ask", "ai_cmd", "ai_tr", "ai_def", "ai_syn"):
        key = "launcher.keys.ask" if item.get("inline", True) else "launcher.keys.run"
    elif kind in _KEY_HINTS:
        key = _KEY_HINTS[kind]
    else:
        key = "launcher.keys.app_admin" if IS_WINDOWS and kind != "uwp" else "launcher.keys.open"
    return tr(key, enter=shortcut_label("Enter"), shift=shortcut_label("Shift+Enter"),
              admin="⌃⇧↩" if IS_MAC else "Ctrl+Shift+Enter")


class LauncherWindow(LauncherInlineAIMixin):
    """Lanzador rápido estilo Ueli (Alt+Space) para abrir apps y comandos del sistema."""

    def __init__(self, app: EscribaApp, cache_path: str | None = None):
        self.app = app
        self.window = None
        self._cache_path = cache_path
        self._apps_cache, self._apps_loaded_at = load_launcher_cache(cache_path)
        self._indexing: bool = False
        self._index_error: str | None = None
        self._items: list[dict] = []
        self._rows: list[list[tk.Widget]] = []
        self._quick_suggestions: list[tk.Widget] = []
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
        self._footer_lbl = None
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
        self._index_error = None
        if self.window and self.window.winfo_exists():
            self._update_count_badge()
            self._render()

        def task():
            error = None
            try:
                apps = discover_installed_apps()
            except Exception:
                log_exception()
                apps = list(self._apps_cache)
                error = "discovery"

            if error is None:
                try:
                    save_launcher_cache(apps, self._cache_path)
                except Exception:
                    # El índice en memoria sigue siendo válido aunque no pueda persistirse.
                    log_exception()

            self.app.schedule(lambda: self._finish_app_indexing(apps, error, notify))

        threading.Thread(target=task, daemon=True).start()

    def _finish_app_indexing(self, apps: list[dict], error: str | None, notify: bool):
        """Aplica en el hilo de Tk el resultado del indexado y actualiza su estado visible."""
        self._indexing = False
        self._index_error = error
        if error is None:
            self._apps_cache = apps
            self._apps_loaded_at = time.time()
        if self.window and self.window.winfo_exists():
            self._update_count_badge()
            self._refresh_results()
        if notify and error is None:
            self.app.tooltip.show(
                tr("launcher.refreshed", count=len(self._all_apps())), "success", 2500
            )

    def _retry_app_indexing(self):
        """Reintenta el descubrimiento tras un fallo, ignorando el caché caducado."""
        self.preload_apps(force=True)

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
            log_exception()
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
        self._help_button = tb.Button(
            hdr, text=tr("launcher.help_button"), style="Escriba.TButton",
            command=self._open_help,
        )
        self._help_button.pack(side=RIGHT, padx=(0, 8))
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
        tk.Label(self._footer_frame, text=tr("launcher.keys_all"),
                 font=(UI_FONT, 8), bg=_FM_BG, fg=_FM_MUTED).pack(side=RIGHT)
        self._footer_lbl = tk.Label(self._footer_frame, font=(UI_FONT, 8), bg=_FM_BG, fg=_FM_MUTED, anchor=W)
        self._footer_lbl.pack(side=LEFT)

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
        def on_tab(event):
            # Durante una respuesta inline, Tab abre la vista completa.
            if self._inline_data is not None:
                self._on_tab()
                return "break"
            # En la pantalla inicial, el foco debe poder salir del Entry hacia
            # las sugerencias del Canvas de forma consistente entre plataformas.
            if not self._query.strip() and self._quick_suggestions:
                self._quick_suggestions[0].focus_set()
                return "break"
            return None

        self.input.bind("<Tab>", on_tab)
        self.input.bind("<F1>", stop(self._open_help))
        self.input.bind("<Escape>", stop(self._on_escape))
        self.input.bind("<KeyRelease>", lambda e: self._on_query_change())
        win.bind("<F1>", lambda e: self._open_help())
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

    def _open_help(self):
        """Abre el catálogo de ayuda desde el acceso visible o F1."""
        self._apply_query_suggestion("help")

    def _make_query_suggestion(self, parent, text: str, compact: bool = False):
        """Crea una sugerencia activable con ratón y teclado, con foco visible."""
        link = tk.Label(
            parent,
            text=text if compact else f"↳  {text}",
            font=(UI_FONT, 8 if compact else 9),
            bg=_FM_BG,
            fg=_FM_ACCENT_TEXT,
            cursor="hand2",
            padx=5 if compact else 6,
            pady=3,
            anchor=W,
            takefocus=True,
            highlightthickness=1,
            highlightbackground=_FM_BG,
            highlightcolor=_FM_ACCENT,
        )
        link.bind("<Button-1>", lambda e, value=text: self._apply_query_suggestion(value))
        def activate(event, value=text):
            self._apply_query_suggestion(value)
            return "break"

        link.bind("<Return>", activate)
        link.bind("<KP_Enter>", activate)
        link.bind("<space>", activate)
        link.bind("<FocusIn>", lambda e, widget=link: widget.configure(
            bg=_FM_HOVER, fg=_FM_ACCENT, highlightbackground=_FM_ACCENT
        ))
        link.bind("<FocusOut>", lambda e, widget=link: widget.configure(
            bg=_FM_BG, fg=_FM_ACCENT_TEXT, highlightbackground=_FM_BG
        ))
        return link

    def _apply_query_suggestion(self, query: str):
        """Carga una sugerencia en el campo de búsqueda sin cerrar el lanzador."""
        if not self.window or not self.window.winfo_exists():
            return
        self.search_var.set(query)
        self._placeholder.place_forget()
        self._query = query
        self._cancel_confirm()
        self._dismiss_inline()
        self._refresh_results()
        self.input.focus_set()

    def _refresh_results(self):
        usage = ConfigManager.get("launcher_usage", {}) or {}
        cb_hist = getattr(self.app, "clipboard_history", None)
        self._items = filter_launcher_items(
            self._all_apps(), get_system_commands(), self._query, usage=usage,
            actions=self._actions, allow_ai_fallback=is_ready(),
            clipboard_history=cb_hist,
            history=getattr(self.app, "history", None),
            snippets=load_snippets(),
        )
        self._sel = 0
        self._render()

    def _render(self):
        if not self._inner_list or not self.window or not self.window.winfo_exists():
            return
        for child in self._inner_list.winfo_children():
            child.destroy()
        self._rows = []
        self._quick_suggestions = []

        if self._indexing:
            tk.Label(
                self._inner_list, text=tr("launcher.indexing_status"),
                font=(UI_FONT, 8), bg=_FM_BG, fg=_FM_MUTED, pady=4,
            ).pack(anchor=W, padx=8)
        elif self._index_error:
            status = tk.Frame(self._inner_list, bg=_FM_BG)
            status.pack(fill=X, padx=6, pady=(3, 5))
            tk.Label(
                status, text=tr("launcher.index_error"),
                font=(UI_FONT, 8), bg=_FM_BG, fg=_FM_DANGER,
            ).pack(side=LEFT, padx=(0, 8))
            tb.Button(
                status, text=tr("launcher.retry"), style="Escriba.TButton",
                command=self._retry_app_indexing,
            ).pack(side=LEFT)

        if not self._items:
            tk.Label(
                self._inner_list,
                text=tr("launcher.empty", query=_truncate(self._query, 32)),
                font=(UI_FONT, 9), bg=_FM_BG, fg=_FM_MUTED, pady=10,
            ).pack(anchor=W, padx=6)
            tk.Label(
                self._inner_list,
                text=tr("launcher.empty_hint"),
                font=(UI_FONT, 8), bg=_FM_BG, fg=_FM_MUTED,
            ).pack(anchor=W, padx=6, pady=(0, 5))
            for suggestion in launcher_empty_suggestions(self._query):
                link = self._make_query_suggestion(self._inner_list, suggestion)
                link.pack(anchor=W, fill=X)
            self._sync_footer()
            self.window.update_idletasks()
            self._sync_scroll_region()
            return

        grouped = not self._query.strip()
        if grouped:
            tk.Label(
                self._inner_list, text=tr("launcher.quick_title"),
                font=(UI_FONT, 8, "bold"), bg=_FM_BG, fg=_FM_MUTED,
            ).pack(anchor=W, padx=8, pady=(5, 2))
            quick_row = tk.Frame(self._inner_list, bg=_FM_BG)
            quick_row.pack(fill=X, padx=4, pady=(0, 5))
            for key in (
                "launcher.example.help",
                "launcher.example.ask",
                "launcher.example.translate_en",
            ):
                suggestion = tr(key)
                link = self._make_query_suggestion(quick_row, suggestion, compact=True)
                link.pack(side=LEFT, padx=(0, 4))
                self._quick_suggestions.append(link)
            if self._quick_suggestions:
                self._quick_suggestions[0].bind(
                    "<Shift-Tab>",
                    lambda _event: (self.input.focus_set(), "break")[1],
                )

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
        presentation = launcher_result_presentation(kind)
        is_calc = kind == "calc"
        icon = item.get("icon") or "▸"
        icon_fg = item.get("icon_fg") or (
            _FM_DANGER if item.get("confirm")
            else (_FM_ACCENT if presentation["accent"] else _FM_ACCENT_TEXT)
        )
        icon_lbl = tk.Label(
            row, text=icon, width=2,
            font=(UI_FONT, 12, "bold" if is_calc else "normal"),
            bg=_FM_BG, fg=icon_fg,
        )
        icon_lbl.pack(side=LEFT)

        text_col = tk.Frame(row, bg=_FM_BG)
        text_col.pack(side=LEFT, fill=X, expand=True, padx=(6, 8))
        name_lbl = tk.Label(
            text_col, text=_truncate(item.get("name", ""), 48),
            font=(
                MONO_FONT if presentation["monospace"] else UI_FONT,
                11 if is_calc else 10,
                "bold" if presentation["emphasized"] else "normal",
            ),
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

        badge = tk.Label(
            row, text=presentation["badge"], font=(MONO_FONT, 8),
            bg=_FM_BADGE, fg=_FM_MUTED, padx=6, pady=1,
            highlightthickness=1, highlightbackground=_FM_BORDER,
        )
        badge.pack(side=RIGHT)

        bg_widgets: list[tk.Widget] = [row, icon_lbl, text_col, name_lbl]
        if sub_lbl is not None:
            bg_widgets.append(sub_lbl)
        all_widgets = bg_widgets + [badge]
        for widget in all_widgets:
            widget.bind("<Button-1>", lambda e, i=index: self._run_index(i))
            widget.bind("<Enter>", lambda e, i=index: self._set_selection(i))
            for seq in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
                widget.bind(seq, self._on_mousewheel)
        return bg_widgets

    def _highlight(self):
        for i, widgets in enumerate(self._rows):
            bg = _FM_HOVER if i == self._sel else _FM_BG
            for w in widgets:
                w.configure(bg=bg)
        self._sync_footer()

    def _sync_footer(self):
        """Muestra en el pie solo las teclas que sirven para lo que está seleccionado."""
        if self._footer_lbl is None or not self._footer_lbl.winfo_exists():
            return
        if self._inline_data is not None or self._pending_confirm is not None:
            text = ""  # el panel de IA y la confirmación ya muestran sus propias teclas
        else:
            text = launcher_key_hints(self._items[self._sel] if 0 <= self._sel < len(self._items) else None)
        self._footer_lbl.configure(text=text)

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
            log_exception()

    @staticmethod
    def _read_clipboard() -> str:
        try:
            native = clipboard_paste()
            if native is not None:
                return native
            return pyperclip.paste() or ""
        except Exception:
            log_exception()
            return ""

    def _show_confirm(self, item: dict):
        self._pending_confirm = item
        if self._confirm_bar and self._confirm_lbl and self.window and self.window.winfo_exists():
            self._confirm_lbl.configure(text=tr("launcher.confirm_prompt", name=item["name"]))
            self._sync_footer()
            if not self._confirm_bar.winfo_ismapped():
                self._confirm_bar.pack(fill=X, pady=(8, 0), before=self._footer_frame)
            self._sync_scroll_region()

    def _cancel_confirm(self):
        self._pending_confirm = None
        if self._confirm_bar and self._confirm_bar.winfo_ismapped():
            self._confirm_bar.pack_forget()
            self._sync_footer()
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
            log_exception()

    def _run_index(self, index: int, force_window: bool = False, as_admin: bool = False):
        if not (0 <= index < len(self._items)):
            return
        item = self._items[index]
        if item.get("kind") == "system" and item.get("confirm"):
            self._show_confirm(item)
            return
        self._execute_item(item, force_window=force_window, as_admin=as_admin)

    # Tipo de resultado -> manejador. Lo que no esté aquí se lanza como app (`_exec_app`).
    _ITEM_HANDLERS = {
        "ai_ask": "_exec_ai_query",
        "ai_cmd": "_exec_ai_query",
        "ai_tr": "_exec_ai_query",
        "ai_def": "_exec_ai_query",
        "ai_syn": "_exec_ai_query",
        "ai_sum": "_exec_ai_summarize_url",
        "noop": "_exec_noop",
        "help": "_exec_noop",
        "snippet": "_exec_snippet",
        "snippet_new": "_exec_snippet_new",
        "note": "_exec_note",
        "history": "_exec_history",
        "ai_clip": "_exec_ai_clip",
        "ai_action": "_exec_ai_action",
        "cb_empty": "_exec_noop",
        "cb": "_exec_clipboard_entry",
        "util_json": "_exec_util_json",
        "folder": "_exec_folder",
        "web": "_exec_web",
        "calc": "_exec_copy_value",
        "util": "_exec_copy_value",
        "system": "_exec_system",
    }

    def _execute_item(self, item: dict, force_window: bool = False, as_admin: bool = False):
        handler = getattr(self, self._ITEM_HANDLERS.get(item.get("kind"), "_exec_app"))
        handler(item, force_window=force_window, as_admin=as_admin)

    def _warn_not_configured(self):
        self.app.tooltip.show(
            tr("menu.not_configured"),
            "warning", duration=None,
            action=(tr("menu.open_config"), self.app.open_config),
        )

    def _exec_noop(self, item: dict, force_window: bool = False, as_admin: bool = False):
        return

    def _exec_ai_query(self, item: dict, force_window: bool = False, as_admin: bool = False):
        """`?`/`ai`, `cmd`/`>` y `tr`: respuesta en línea, o en `ResultWindow` con Shift+Enter."""
        if not is_ready():
            self.hide()
            self._warn_not_configured()
            return
        if not force_window and item.get("inline", True):
            self._run_inline_ai(item)
            return
        hwnd = self._prev_hwnd
        self.hide()
        prompt, user_text, label, kwargs = build_ai_request(item)
        start_ai_action(self.app, prompt, user_text, hwnd, label, **kwargs)

    def _exec_ai_clip(self, item: dict, force_window: bool = False, as_admin: bool = False):
        """`clip <instrucción>`: aplica la instrucción al texto del portapapeles."""
        hwnd = self._prev_hwnd
        self.hide()
        if not is_ready():
            self._warn_not_configured()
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

    def _exec_ai_action(self, item: dict, force_window: bool = False, as_admin: bool = False):
        """`/acción`: ejecuta una acción de redacción de `actions.json` (pide `{input:...}` si hace falta)."""
        action = item["action"]
        hwnd = self._prev_hwnd
        app_name = self._app_name
        self.hide()
        if not is_ready():
            self._warn_not_configured()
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

    def _exec_clipboard_entry(self, item: dict, force_window: bool = False, as_admin: bool = False):
        """Entrada de `cb`: la copia, o con Shift+Enter la abre en el menú de acciones de IA."""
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

    def _exec_util_json(self, item: dict, force_window: bool = False, as_admin: bool = False):
        """`json` / `json min`: formatea o minifica el JSON del portapapeles y lo copia."""
        self.hide()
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

    def _exec_folder(self, item: dict, force_window: bool = False, as_admin: bool = False):
        """Carpeta favorita: Enter con su modo, Shift+Enter en terminal y Ctrl+Shift+Enter en el editor global."""
        self.hide()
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
            log_exception()
            self.app.tooltip.show(
                tr("launcher.folder_error", name=item.get("name", ""), error=exc),
                "danger",
            )

    def _exec_web(self, item: dict, force_window: bool = False, as_admin: bool = False):
        """Búsqueda web o URL directa en el navegador predeterminado."""
        self.hide()
        url = str(item.get("url") or "").strip()
        if url:
            try:
                webbrowser.open(url)
            except Exception as exc:
                log_exception()
                self.app.tooltip.show(
                    tr("launcher.launch_error", name=url, error=exc),
                    "danger",
                )

    def _exec_copy_value(self, item: dict, force_window: bool = False, as_admin: bool = False):
        """Resultado de calculadora o utilidad: copia el valor al portapapeles."""
        self.hide()
        value = str(item.get("value") or "")
        if value:
            self._copy_text(value)
            self.app.tooltip.show(tr("launcher.calc_copied", value=value), "success", 2200)

    def _exec_system(self, item: dict, force_window: bool = False, as_admin: bool = False):
        """Comando del sistema (apagar, reiniciar, bloquear…) o recarga del índice de apps."""
        self.hide()
        cmd_id = item.get("command_id", "")
        if cmd_id == "refresh_apps":
            self.preload_apps(force=True, notify=True)
            return
        if cmd_id in self._APP_COMMANDS:
            self._record_usage(item["id"])
            getattr(self, self._APP_COMMANDS[cmd_id])()
            return
        self._record_usage(item["id"])
        try:
            run_system_command(cmd_id)
        except Exception as exc:
            log_exception()
            self.app.tooltip.show(
                tr("launcher.cmd_error", name=item.get("name", ""), error=exc),
                "danger",
            )

    # Comandos del lanzador que abren herramientas propias de Escriba (no del sistema).
    _APP_COMMANDS = {
        "color_picker": "_cmd_color_picker",
        "dictate": "_cmd_dictate",
        "open_notes": "_cmd_open_notes",
        "manage_snippets": "_cmd_manage_snippets",
    }

    def _cmd_color_picker(self):
        if hasattr(self.app, "start_color_picker"):
            self.app.start_color_picker()

    def _cmd_dictate(self):
        if hasattr(self.app, "start_dictation"):
            self.app.start_dictation(self._prev_hwnd)

    def _cmd_open_notes(self):
        path = notes_path()
        try:
            if not os.path.exists(path):
                append_note(tr("launcher.notes_first"), path=path)
            open_path(path)
        except Exception as exc:
            log_exception()
            self.app.tooltip.show(tr("launcher.launch_error", name=path, error=exc), "danger")

    def _cmd_manage_snippets(self):
        if hasattr(self.app, "open_snippets_manager"):
            self.app.open_snippets_manager()

    def _exec_snippet(self, item: dict, force_window: bool = False, as_admin: bool = False):
        """Snippet `;nombre`: lo pega en la app de origen (Shift+Enter: solo lo copia)."""
        hwnd = self._prev_hwnd
        app_name = self._app_name
        self.hide()
        self._record_usage(item["id"])
        raw = str(item.get("value") or "")
        inputs = extract_prompt_inputs(raw)
        extra = None
        if inputs and hasattr(self.app, "floating_menu"):
            extra = self.app.floating_menu._ask_prompt_inputs(item.get("name", ""), inputs)
            if extra is None:
                return
        text = expand_prompt_vars(raw, extra_vars={"app": app_name, **(extra or {})})
        if force_window or not hwnd:
            self._copy_text(text)
            self.app.tooltip.show(tr("launcher.sn_copied"), "success", 2200)
            return
        threading.Thread(target=_paste_to_origin, args=(self.app, hwnd, text), daemon=True).start()

    def _exec_snippet_new(self, item: dict, force_window: bool = False, as_admin: bool = False):
        """`;+nombre`: guarda el texto del portapapeles como snippet."""
        self.hide()
        text = self._read_clipboard()
        name = str(item.get("snippet_name") or "").strip()
        if not text.strip():
            self.app.tooltip.show(tr("launcher.sn_clip_empty"), "warning", 3000)
            return
        if save_snippet(name, text):
            self.app.tooltip.show(tr("launcher.sn_saved", name=name), "success", 2600)

    def _exec_note(self, item: dict, force_window: bool = False, as_admin: bool = False):
        """`note texto`: añade la nota con fecha al archivo de notas."""
        self.hide()
        try:
            append_note(str(item.get("value") or ""))
            self.app.tooltip.show(
                tr("launcher.note_saved"), "success", 2600,
                action=(tr("launcher.sys_notes"), self._cmd_open_notes),
            )
        except Exception as exc:
            log_exception()
            self.app.tooltip.show(tr("launcher.note_error", error=exc), "danger")

    def _exec_history(self, item: dict, force_window: bool = False, as_admin: bool = False):
        """`hist`: reabre la respuesta (Shift+Enter: solo la copia)."""
        entry = item.get("entry")
        self.hide()
        if entry is None:
            return
        if force_window:
            self._copy_text(entry.result)
            self.app.tooltip.show(tr("result.copied"), "success", 2200)
            return
        self.app.open_history_entry(entry)

    def _exec_ai_summarize_url(self, item: dict, force_window: bool = False, as_admin: bool = False):
        """`sum <url>`: descarga la página en segundo plano y la resume en `ResultWindow`."""
        hwnd = self._prev_hwnd
        self.hide()
        if not is_ready():
            self._warn_not_configured()
            return
        url = str(item.get("url") or "")
        host = urlparse(url).netloc or url
        self.app.tooltip.show(tr("launcher.ai_sum_status"), "info", 2500)

        def task():
            try:
                title, text = fetch_page_text(url)
            except Exception as exc:
                log_exception()
                self.app.schedule(self.app.tooltip.show, tr("launcher.ai_sum_error", error=exc), "danger")
                return
            if not text.strip():
                self.app.schedule(self.app.tooltip.show, tr("launcher.ai_sum_empty"), "warning", 3500)
                return
            user_text = f"URL: {url}\n" + (f"Título: {title}\n" if title else "") + f"\n{text}"
            self.app.schedule(
                lambda: start_ai_action(
                    self.app, SUMMARIZE_URL_PROMPT, user_text, hwnd,
                    tr("launcher.ai_sum_label", host=host),
                ),
            )

        threading.Thread(target=task, daemon=True).start()

    def _exec_app(self, item: dict, force_window: bool = False, as_admin: bool = False):
        """App instalada o personalizada (Ctrl+Shift+Enter: como administrador)."""
        self.hide()
        self._record_usage(item["id"])
        try:
            launch_app(item, as_admin=as_admin)
        except Exception as exc:
            log_exception()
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


