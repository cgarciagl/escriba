"""
Escriba — Menú flotante tipo paleta de comandos.

- Aparece junto al cursor.
- Se escribe para filtrar acciones (sin importar acentos ni mayúsculas).
- ↑/↓ para moverse, Enter para ejecutar, Esc para cerrar.
- Si lo escrito no coincide con una acción (o se elige la última fila), se usa
  como instrucción personalizada. Shift+Enter añade un salto de línea.
- Los atajos de cada acción (Ctrl+R… / ⌘R…) siguen funcionando.
"""

from __future__ import annotations

import ast
import base64
import colorsys
import hashlib
import json
import math
import operator
import os
import re
import secrets
import string
import threading
import time
import tkinter as tk
import uuid
import webbrowser
from datetime import datetime, timedelta, timezone
from typing import TYPE_CHECKING
from urllib.parse import quote, quote_plus, unquote

import pyperclip
import ttkbootstrap as tb
from ttkbootstrap.constants import *

from actions import (
    action_icon, action_matches_app, action_name, add_custom_action, display_shortcut,
    expand_prompt_vars, extract_prompt_inputs, filter_actions, is_translation_action, load_actions,
    normalize_text, strip_code_fences,
)
from ai_clients import generate_text, is_ready
from config import ConfigManager, tr
from constants import APP_NAME, LAUNCHER_CACHE_FILE
from plataforma import (
    IS_MAC, IS_WINDOWS, bring_app_to_front, clipboard_copy, clipboard_paste,
    discover_installed_apps, get_foreground_app_name, get_foreground_window, launch_app,
    monitor_workarea, open_folder, run_system_command, tk_shortcut,
)
from ui_common import (
    _FM_ACCENT, _FM_ACCENT_TEXT, _FM_BADGE, _FM_BG, _FM_BORDER, _FM_CARD, _FM_DANGER, _FM_HOVER,
    _FM_MUTED, _FM_SEP, _FM_TEXT, _FM_WARNING, MONO_FONT, UI_FONT, apply_dark_style, center_window,
    fade_window, place_near_pointer, scaled,
)
from ui_result import ResultWindow, _used_model, provider_badge, start_ai_action

if TYPE_CHECKING:
    from escriba import EscribaApp

PLACEHOLDER = "Busca una acción o escribe tu propia instrucción"
PLACEHOLDER_COMPOSE = "Escribe qué quieres generar o redactar…"
MAX_LIST_HEIGHT = 340
MAX_INPUT_LINES = 4
LONG_TEXT_CHARS = 10000
MAX_RECENT_PROMPTS = 8


def group_by_section(actions: list[dict]) -> list[tuple[str, list[dict]]]:
    """Agrupa las acciones por sección conservando el orden de aparición."""
    groups: dict[str, list[dict]] = {}
    for action in actions:
        groups.setdefault(action.get("section", ""), []).append(action)
    return list(groups.items())


def button_text(action: dict) -> str:
    """Etiqueta con atajo (se conserva para compatibilidad y pruebas)."""
    shortcut = display_shortcut(action["shortcut"]) if action.get("shortcut_key") else ""
    return f"{action['label']}   ·  {shortcut}" if shortcut else action["label"]


def _mode_matches(action: dict, has_selection: bool) -> bool:
    mode = action.get("mode", "selection") or "selection"
    if has_selection:
        return mode in ("selection", "both")
    return mode in ("compose", "both")


def build_items(
    actions: list[dict],
    query: str,
    has_selection: bool = True,
    app_name: str = "",
    recent_prompts: list[str] | None = None,
) -> list[dict]:
    """Filas a mostrar: acciones filtradas, recientes opcionales e instrucción libre."""
    eligible = [
        a for a in actions
        if _mode_matches(a, has_selection) and action_matches_app(a, app_name)
    ]
    if app_name and not query.strip():
        app_specific = [a for a in eligible if a.get("apps")]
        if app_specific:
            promoted = [{**a, "section": tr("menu.section_for_app", app=app_name)} for a in app_specific]
            app_labels = {a["label"] for a in app_specific}
            eligible = promoted + [a for a in eligible if a["label"] not in app_labels]

    items = [{"kind": "action", "action": a} for a in filter_actions(eligible, query)]
    if not query.strip() and recent_prompts:
        for p in recent_prompts[:3]:
            if p and p.strip():
                items.append({"kind": "recent", "prompt": p.strip()})
    if query.strip():
        items.append({"kind": "custom", "prompt": query.strip()})
    return items


def _with_frequent_first(actions: list[dict]) -> list[dict]:
    """Coloca arriba hasta 2 acciones muy usadas (uso >= 2) sin duplicarlas."""
    usage = ConfigManager.get("action_usage", {}) or {}
    if not isinstance(usage, dict):
        return actions
    ranked = sorted(
        (a for a in actions if usage.get(a["label"], 0) >= 2),
        key=lambda a: usage.get(a["label"], 0),
        reverse=True,
    )[:2]
    if not ranked:
        return actions
    top_labels = {a["label"] for a in ranked}
    promoted = [{**a, "section": tr("menu.section_frequent")} for a in ranked]
    rest = [a for a in actions if a["label"] not in top_labels]
    return promoted + rest


def _truncate(text: str, width: int) -> str:
    text = " ".join(text.split())
    return text if len(text) <= width else text[: width - 1] + "…"


# ─────────────────────────────────────────────────────────────
# Menú Flotante de IA
# ─────────────────────────────────────────────────────────────
class FloatingMenu:
    """Paleta de comandos con las acciones de IA sobre el texto seleccionado."""

    def __init__(self, app: EscribaApp):
        self.app = app
        self.window = None
        self._prev_hwnd = None
        self._app_name = ""
        self._text = ""
        self._has_selection = True
        self._actions: list[dict] = []
        self._items: list[dict] = []
        self._rows: list[list[tk.Widget]] = []
        self._sel = 0
        self._query = ""
        self._canvas = None
        self._inner_list = None
        self._canvas_win = None
        self._vscroll = None

    @staticmethod
    def _recent_prompts() -> list[str]:
        try:
            raw = ConfigManager.get("recent_prompts", []) or []
            return [str(p).strip() for p in raw if isinstance(p, str) and p.strip()][:MAX_RECENT_PROMPTS]
        except Exception:
            return []

    @classmethod
    def _record_recent_prompt(cls, prompt: str):
        clean = (prompt or "").strip()
        if not clean:
            return
        try:
            cur = [p for p in cls._recent_prompts() if p != clean]
            ConfigManager.set("recent_prompts", ([clean] + cur)[:MAX_RECENT_PROMPTS])
        except Exception:
            pass

    # ── Apertura ────────────────────────────────────────────
    def show(self, selected_text: str):
        self.hide()
        if not is_ready():
            self.app.tooltip.show(
                tr("menu.not_configured"),
                "warning", duration=None,
                action=(tr("menu.open_config"), self.app.open_config),
            )
            return

        # Se leen en cada apertura: los cambios en actions.json se aplican al momento.
        actions, warnings = load_actions()
        self._actions = _with_frequent_first(actions)
        self._text = selected_text
        self._has_selection = bool(selected_text.strip())
        self._query = ""
        self._sel = 0
        self._prev_hwnd = get_foreground_window()
        self._app_name = get_foreground_app_name(self._prev_hwnd)

        win = tk.Toplevel(self.app.root)
        win.overrideredirect(True)
        win.attributes("-topmost", True)
        win.attributes("-alpha", 0.0)
        win.configure(bg=_FM_BORDER)
        self.window = win

        inner = tk.Frame(win, bg=_FM_BG, padx=12, pady=10)
        inner.pack(fill=BOTH, expand=True, padx=1, pady=1)

        # ── Encabezado ──────────────────────────────────────
        hdr = tk.Frame(inner, bg=_FM_BG)
        hdr.pack(fill=X, pady=(0, 8))
        tk.Label(hdr, text="⚡", font=(UI_FONT, 11), bg=_FM_BG, fg=_FM_ACCENT).pack(side=LEFT)
        tk.Label(hdr, text=f" {APP_NAME}", font=(UI_FONT, 10, "bold"),
                 bg=_FM_BG, fg=_FM_TEXT).pack(side=LEFT)
        if self._has_selection:
            words = len(selected_text.split())
            word_lbl = tr("menu.word_singular") if words == 1 else tr("menu.word_plural")
            tk.Label(hdr, text=f"  ·  {words} {word_lbl}",
                     font=(UI_FONT, 9), bg=_FM_BG, fg=_FM_MUTED).pack(side=LEFT)
            if len(selected_text) > LONG_TEXT_CHARS:
                tk.Label(hdr, text=tr("menu.long_text"),
                         font=(UI_FONT, 8, "bold"), bg=_FM_BG, fg=_FM_ACCENT_TEXT).pack(side=LEFT)
        else:
            tk.Label(hdr, text=tr("menu.compose_mode"),
                     font=(UI_FONT, 9), bg=_FM_BG, fg=_FM_ACCENT_TEXT).pack(side=LEFT)
        if self._app_name:
            tk.Label(hdr, text=f"  ·  {self._app_name}",
                     font=(UI_FONT, 8), bg=_FM_BG, fg=_FM_MUTED).pack(side=LEFT)
        close = tk.Label(hdr, text="✕", font=(UI_FONT, 10), bg=_FM_BG, fg=_FM_MUTED, cursor="hand2")
        close.pack(side=RIGHT)
        close.bind("<Button-1>", lambda e: self.hide())

        # ── Vista previa del texto ──────────────────────────
        if self._has_selection:
            prev = tk.Frame(inner, bg=_FM_BG)
            prev.pack(fill=X, pady=(0, 10))
            tk.Frame(prev, bg=_FM_ACCENT, width=2).pack(side=LEFT, fill=Y)
            tk.Label(prev, text=f"“{_truncate(selected_text, 90)}”", font=(UI_FONT, 9, "italic"),
                     bg=_FM_BG, fg=_FM_MUTED, wraplength=scaled(win, 340), justify=LEFT
                     ).pack(side=LEFT, padx=(8, 0))

        # ── Buscador / instrucción libre ────────────────────
        box = tk.Frame(inner, bg=_FM_CARD, highlightthickness=1,
                       highlightbackground=_FM_ACCENT, highlightcolor=_FM_ACCENT)
        box.pack(fill=X)
        self.input = tk.Text(box, height=1, width=46, wrap=tk.WORD, font=(UI_FONT, 10),
                             bg=_FM_CARD, fg=_FM_TEXT, insertbackground=_FM_ACCENT,
                             relief="flat", borderwidth=0, padx=8, pady=6, undo=True)
        self.input.pack(fill=X)
        ph_text = tr("menu.placeholder") if self._has_selection else tr("menu.placeholder_compose")
        self._placeholder = tk.Label(box, text=ph_text, font=(UI_FONT, 10),
                                     bg=_FM_CARD, fg=_FM_MUTED, bd=0, padx=0, pady=0)
        self._placeholder.place(x=scaled(win, 10), rely=0.5, anchor=W)
        self._placeholder.bind("<Button-1>", lambda e: self.input.focus_set())

        # ── Lista de acciones con scroll ────────────────────
        self.list_frame = tk.Frame(inner, bg=_FM_BG)
        self.list_frame.pack(fill=X, pady=(6, 0))
        self._canvas = tk.Canvas(self.list_frame, bg=_FM_BG, highlightthickness=0, bd=0, height=0)
        self._vscroll = tb.Scrollbar(self.list_frame, orient="vertical",
                                     command=self._canvas.yview, style="Escriba.Vertical.TScrollbar")
        self._canvas.configure(yscrollcommand=self._vscroll.set)
        self._inner_list = tk.Frame(self._canvas, bg=_FM_BG)
        self._canvas_win = self._canvas.create_window((0, 0), window=self._inner_list, anchor="nw")
        self._canvas.pack(side=LEFT, fill=BOTH, expand=True)
        self._inner_list.bind(
            "<Configure>",
            lambda e: self._sync_scroll_region(),
        )
        self._canvas.bind(
            "<Configure>",
            lambda e: self._canvas.itemconfigure(self._canvas_win, width=e.width),
        )
        for seq in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            self._canvas.bind(seq, self._on_mousewheel)
            self._inner_list.bind(seq, self._on_mousewheel)

        # ── Pie con ayudas de teclado ───────────────────────
        tk.Frame(inner, bg=_FM_SEP, height=1).pack(fill=X, pady=(8, 6))
        tk.Label(inner, text=tr("menu.footer"),
                 font=(UI_FONT, 8), bg=_FM_BG, fg=_FM_MUTED).pack(anchor=W)

        self._bind_keys(win)
        self._items = build_items(
            self._actions, "", has_selection=self._has_selection,
            app_name=self._app_name, recent_prompts=self._recent_prompts(),
        )
        self._render()

        place_near_pointer(win)
        fade_window(win, 0.98, 0.18)
        win.bind("<FocusOut>", lambda e: win.after(220, self._check_focus))
        bring_app_to_front()  # macOS: activar Escriba para recibir el teclado
        win.focus_force()
        self.input.focus_set()

        if warnings:
            self.app.tooltip.show(tr("menu.warnings", warnings="\n".join(warnings[:4])),
                                  "warning", 8000)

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
        max_h = scaled(self.window, MAX_LIST_HEIGHT)
        self._canvas.configure(height=min(req_h, max_h))
        if req_h > max_h:
            if not self._vscroll.winfo_ismapped():
                self._vscroll.pack(side=RIGHT, fill=Y)
        else:
            if self._vscroll.winfo_ismapped():
                self._vscroll.pack_forget()

    # ── Teclado ─────────────────────────────────────────────
    def _bind_keys(self, win):
        def stop(handler):
            def wrapper(event):
                handler()
                return "break"  # evita el comportamiento por defecto del campo de texto
            return wrapper

        self.input.bind("<Up>", stop(lambda: self._move(-1)))
        self.input.bind("<Down>", stop(lambda: self._move(1)))
        self.input.bind("<Return>", stop(self._run_selected))
        self.input.bind("<KP_Enter>", stop(self._run_selected))
        self.input.bind("<Shift-Return>", stop(self._newline))
        self.input.bind("<Escape>", stop(self.hide))
        self.input.bind(tk_shortcut("s"), stop(lambda: self._save_custom_prompt(self.input.get("1.0", "end-1c"))))
        self.input.bind("<KeyRelease>", lambda e: self._on_query_change())
        win.bind("<Escape>", lambda e: self.hide())

        for action in self._actions:
            if not (_mode_matches(action, self._has_selection) and action_matches_app(action, self._app_name)):
                continue
            key = action.get("shortcut_key")
            if key:
                handler = stop(lambda a=action: self._on_action(a))
                self.input.bind(key, handler)
                win.bind(key, handler)
                # Soportar Bloq Mayús activado para atajos de una letra (ej. <Control-r> -> <Control-R>).
                if len(key) >= 4 and key[-2].isalpha() and key[-2].islower() and key[-3] == "-":
                    upper_key = key[:-2] + key[-2].upper() + ">"
                    self.input.bind(upper_key, handler)
                    win.bind(upper_key, handler)

    def _newline(self):
        self.input.insert(tk.INSERT, "\n")
        self._on_query_change()

    def _on_query_change(self):
        if not self.window or not self.window.winfo_exists():
            return
        query = self.input.get("1.0", "end-1c")
        try:
            lines = int(self.input.count("1.0", "end", "displaylines")[0])
        except Exception:
            lines = query.count("\n") + 1
        self.input.configure(height=max(1, min(MAX_INPUT_LINES, lines)))
        if query.strip():
            self._placeholder.place_forget()
        else:
            self._placeholder.place(x=scaled(self.window, 10), rely=0.5, anchor=W)
        if query != self._query:
            self._query = query
            self._items = build_items(
                self._actions, query, has_selection=self._has_selection,
                app_name=self._app_name, recent_prompts=self._recent_prompts(),
            )
            self._sel = 0
            self._render()

    # ── Lista ───────────────────────────────────────────────
    def _render(self):
        container = self._inner_list
        for child in container.winfo_children():
            child.destroy()
        self._rows = []

        grouped = not self._query.strip()
        last_section = None
        for index, item in enumerate(self._items):
            if grouped:
                if item["kind"] == "action":
                    section = item["action"].get("section", "")
                elif item["kind"] == "recent":
                    section = tr("menu.section_recent")
                else:
                    section = None
                if section and section != last_section:
                    tk.Label(container, text=section, font=(UI_FONT, 8, "bold"),
                             bg=_FM_BG, fg=_FM_MUTED).pack(anchor=W, padx=6, pady=(5, 1))
                    last_section = section
            self._rows.append(self._make_row(index, item))

        self._highlight()
        if self.window:
            self.window.update_idletasks()
            self._sync_scroll_region()

    def _make_row(self, index: int, item: dict) -> list[tk.Widget]:
        row = tk.Frame(self._inner_list, bg=_FM_BG, cursor="hand2", padx=6, pady=3)
        row.pack(fill=X)
        kind = item["kind"]
        if kind == "action":
            action = item["action"]
            icon, text = action_icon(action), action_name(action)
            key = display_shortcut(action["shortcut"]) if action.get("shortcut_key") else ""
        elif kind == "recent":
            icon, text, key = "🕘", _truncate(item["prompt"], 42), "Enter"
        else:
            verb = tr("menu.verb_use") if self._has_selection else tr("menu.verb_generate")
            icon, text, key = "✏", f"{verb}: “{_truncate(item['prompt'], 34)}”", "Enter"

        icon_lbl = tk.Label(row, text=icon, width=2, font=(UI_FONT, 11), bg=_FM_BG, fg=_FM_ACCENT)
        icon_lbl.pack(side=LEFT)
        text_lbl = tk.Label(row, text=text, font=(UI_FONT, 10), bg=_FM_BG, fg=_FM_TEXT, anchor=W)
        text_lbl.pack(side=LEFT, fill=X, expand=True, padx=(6, 0))
        widgets: list[tk.Widget] = [row, icon_lbl, text_lbl]
        if key:
            badge = tk.Label(row, text=key, font=(MONO_FONT, 8), bg=_FM_BADGE, fg=_FM_MUTED,
                             padx=6, pady=1, highlightthickness=1, highlightbackground=_FM_BORDER)
            badge.pack(side=RIGHT)
            widgets.append(badge)
        if kind in ("custom", "recent"):
            save_lbl = tk.Label(
                row, text=tr("menu.save_badge"), font=(UI_FONT, 8), bg=_FM_BADGE, fg=_FM_ACCENT_TEXT,
                padx=6, pady=1, cursor="hand2",
            )
            save_lbl.pack(side=RIGHT, padx=(0, 4))
            save_lbl.bind("<Button-1>", lambda e, p=item["prompt"]: self._save_custom_prompt(p))

        for w in widgets:
            w.bind("<Button-1>", lambda e, i=index: self._run_index(i))
            w.bind("<Enter>", lambda e, i=index: self._set_selection(i))
            for seq in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
                w.bind(seq, self._on_mousewheel)
        return widgets

    def _save_custom_prompt(self, prompt: str):
        clean = (prompt or "").strip()
        if not clean:
            return
        try:
            label = _truncate(clean, 26)
            add_custom_action(label, clean, mode="both")
            actions, _ = load_actions()
            self._actions = _with_frequent_first(actions)
            self._items = build_items(
                self._actions, self._query, has_selection=self._has_selection,
                app_name=self._app_name, recent_prompts=self._recent_prompts(),
            )
            if self.window and self.window.winfo_exists():
                self._render()
            self.app.tooltip.show(tr("menu.saved_ok", label=label), "success", 2500)
        except Exception as exc:
            self.app.tooltip.show(tr("menu.saved_err", error=exc), "danger", 4000)

    def _highlight(self):
        for i, widgets in enumerate(self._rows):
            bg = _FM_HOVER if i == self._sel else _FM_BG
            for w in widgets[:3]:  # la insignia del atajo conserva su fondo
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
        view_h = total_h
        if y0 < top_frac * view_h:
            self._canvas.yview_moveto(y0 / view_h)
        elif y1 > bot_frac * view_h:
            vis_h = (bot_frac - top_frac) * view_h
            self._canvas.yview_moveto(max(0.0, (y1 - vis_h) / view_h))

    def _set_selection(self, index: int):
        if 0 <= index < len(self._rows):
            self._sel = index
            self._highlight()

    def _move(self, delta: int):
        if self._rows:
            new_idx = (self._sel + delta) % len(self._rows)
            self._set_selection(new_idx)
            self._ensure_visible(new_idx)

    def _run_selected(self):
        self._run_index(self._sel)

    def _run_index(self, index: int):
        if not (0 <= index < len(self._items)):
            return
        item = self._items[index]
        if item["kind"] == "action":
            self._on_action(item["action"])
        else:
            self._on_custom_prompt(item["prompt"])

    # ── Cierre y ejecución ──────────────────────────────────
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
        if self.window and self.window.winfo_exists():
            self.window.destroy()
        self.window = None

    @staticmethod
    def _record_usage(label: str):
        try:
            usage = ConfigManager.get("action_usage", {}) or {}
            if not isinstance(usage, dict):
                usage = {}
            usage[label] = int(usage.get(label, 0)) + 1
            ConfigManager.set("action_usage", usage)
        except Exception:
            pass

    def _ask_prompt_inputs(self, title: str, fields: list[str]) -> dict[str, str] | None:
        """Diálogo modal compacto para rellenar variables `{input:Etiqueta}`."""
        result: dict[str, str] | None = None
        dlg = tb.Toplevel(self.app.root)
        dlg.title(f"{APP_NAME} — {title}")
        dlg.resizable(False, False)
        dlg.attributes("-topmost", True)
        apply_dark_style(dlg)
        center_window(dlg, 380, 120 + len(fields) * 56)

        frame = tk.Frame(dlg, bg=_FM_BG, padx=18, pady=14)
        frame.pack(fill=BOTH, expand=True)

        vars_map: dict[str, tk.StringVar] = {}
        first_entry = None
        for name in fields:
            tk.Label(frame, text=name, font=(UI_FONT, 9, "bold"),
                     bg=_FM_BG, fg=_FM_TEXT).pack(anchor=W, pady=(0, 3))
            var = tk.StringVar()
            entry = tb.Entry(frame, textvariable=var, font=(UI_FONT, 10), style="Escriba.TEntry")
            entry.pack(fill=X, ipady=3, pady=(0, 8))
            vars_map[name] = var
            if first_entry is None:
                first_entry = entry

        btns = tk.Frame(frame, bg=_FM_BG)
        btns.pack(fill=X, pady=(4, 0))

        def _submit(event=None):
            nonlocal result
            result = {k: v.get().strip() for k, v in vars_map.items()}
            dlg.destroy()

        tb.Button(btns, text=tr("common.cancel"), style="Escriba.TButton",
                  command=dlg.destroy).pack(side=LEFT)
        tb.Button(btns, text=tr("menu.run"), bootstyle="warning",
                  command=_submit).pack(side=RIGHT)
        dlg.bind("<Return>", _submit)
        dlg.bind("<Escape>", lambda e: dlg.destroy())
        dlg.grab_set()
        if first_entry:
            first_entry.focus_set()
        dlg.wait_window()
        return result

    def _on_action(self, action: dict):
        self.hide()
        inputs = extract_prompt_inputs(action["prompt"])
        extra = None
        if inputs:
            extra = self._ask_prompt_inputs(action_name(action), inputs)
            if extra is None:
                return
        self._record_usage(action["label"])
        all_vars = {"app": self._app_name, **(extra or {})}
        prompt = expand_prompt_vars(action["prompt"], extra_vars=all_vars)
        apply_language = not is_translation_action(action)
        kwargs = {"apply_language": apply_language}
        if action.get("model"):
            kwargs["model"] = action["model"]
        if action.get("temperature") is not None:
            kwargs["temperature"] = action["temperature"]
        if action.get("strip_markdown"):
            kwargs["strip_markdown"] = True
        if hasattr(self.app, "remember_last_action"):
            self.app.remember_last_action(
                prompt=action["prompt"],
                label=action["label"],
                auto_replace=bool(action.get("auto_replace")),
                **kwargs,
            )
        start_ai_action(
            self.app, prompt, self._text, self._prev_hwnd, action["label"],
            auto_replace=bool(action.get("auto_replace")),
            **kwargs,
        )

    def _on_custom_prompt(self, prompt: str):
        self.hide()
        self._record_recent_prompt(prompt)
        inputs = extract_prompt_inputs(prompt)
        extra = None
        if inputs:
            extra = self._ask_prompt_inputs(tr("menu.free_instruction"), inputs)
            if extra is None:
                return
        all_vars = {"app": self._app_name, **(extra or {})}
        expanded = expand_prompt_vars(prompt, extra_vars=all_vars)
        apply_language = not is_translation_action(expanded)
        custom_label = tr("result.custom_prompt")
        if hasattr(self.app, "remember_last_action"):
            self.app.remember_last_action(
                prompt=prompt, label=custom_label, apply_language=apply_language
            )
        start_ai_action(
            self.app, expanded, self._text, self._prev_hwnd, custom_label,
            apply_language=apply_language,
        )


# ─────────────────────────────────────────────────────────────
# Lanzador de aplicaciones y comandos del sistema (estilo Ueli)
# ─────────────────────────────────────────────────────────────
LAUNCHER_WIDTH = 540
LAUNCHER_MAX_LIST_HEIGHT = 380


def get_system_commands() -> list[dict]:
    """Devuelve los comandos del sistema disponibles en el lanzador (bilingües)."""
    return [
        {
            "id": "sys:shutdown",
            "command_id": "shutdown",
            "kind": "system",
            "icon": "⏻",
            "name": tr("launcher.sys_shutdown"),
            "subtitle": tr("launcher.sys_shutdown_sub"),
            "keywords": "apagar shutdown shut down power off poweroff halt equipo computadora pc",
            "confirm": True,
        },
        {
            "id": "sys:restart",
            "command_id": "restart",
            "kind": "system",
            "icon": "↻",
            "name": tr("launcher.sys_restart"),
            "subtitle": tr("launcher.sys_restart_sub"),
            "keywords": "reiniciar restart reboot equipo computadora pc",
            "confirm": True,
        },
        {
            "id": "sys:sleep",
            "command_id": "sleep",
            "kind": "system",
            "icon": "☾",
            "name": tr("launcher.sys_sleep"),
            "subtitle": tr("launcher.sys_sleep_sub"),
            "keywords": "suspender sleep suspend reposo hibernar",
            "confirm": False,
        },
        {
            "id": "sys:lock",
            "command_id": "lock",
            "kind": "system",
            "icon": "⊘",
            "name": tr("launcher.sys_lock"),
            "subtitle": tr("launcher.sys_lock_sub"),
            "keywords": "bloquear lock pantalla screen sesion",
            "confirm": False,
        },
        {
            "id": "sys:sign_out",
            "command_id": "sign_out",
            "kind": "system",
            "icon": "↪",
            "name": tr("launcher.sys_sign_out"),
            "subtitle": tr("launcher.sys_sign_out_sub"),
            "keywords": "cerrar sesion sign out signout logout log off salir usuario",
            "confirm": True,
        },
        {
            "id": "sys:refresh_apps",
            "command_id": "refresh_apps",
            "kind": "system",
            "icon": "↺",
            "name": tr("launcher.sys_refresh"),
            "subtitle": tr("launcher.sys_refresh_sub"),
            "keywords": "recargar actualizar refrescar refresh reload apps aplicaciones programas",
            "confirm": False,
        },
    ]


def _is_subsequence(needle: str, haystack: str) -> bool:
    it = iter(haystack)
    return all(ch in it for ch in needle)


def score_launcher_item(item: dict, query: str, usage: dict | None = None) -> int:
    """Puntúa la relevancia de una app o comando frente a `query` (0 = sin coincidencia)."""
    q = normalize_text(query)
    if not q:
        return 0

    name = normalize_text(item.get("name", ""))
    keywords = normalize_text(item.get("keywords", ""))
    subtitle = normalize_text(item.get("subtitle", ""))
    words = [w for w in name.split() if w]
    kw_words = [w for w in keywords.split() if w]
    q_tokens = q.split()

    score = 0
    if name == q:
        score = 1000
    elif item.get("kind") == "system" and (q in kw_words or (len(q_tokens) > 1 and q in keywords)):
        score = 950
    elif name.startswith(q):
        score = max(750, 900 - len(name))
    elif item.get("kind") == "system" and len(q_tokens) == 1 and any(kw.startswith(q) for kw in kw_words):
        score = 820
    elif words and all(any(w.startswith(tok) for w in words) for tok in q_tokens):
        score = 720
    elif len(q_tokens) == 1 and len(words) >= 2:
        initials = "".join(w[0] for w in words if w)
        if initials.startswith(q):
            score = 660
    if score == 0:
        if q in name:
            score = max(450, 580 - name.index(q) * 3)
        elif all(tok in f"{name} {keywords}" for tok in q_tokens):
            score = 480
        elif all(tok in f"{name} {keywords} {subtitle}" for tok in q_tokens):
            score = 380
        elif len(q_tokens) == 1 and len(q) >= 2 and _is_subsequence(q, name):
            score = 260

    if score <= 0:
        return 0
    if usage:
        uses = int(usage.get(item.get("id", ""), 0) or 0)
        score += min(120, uses * 15)
    return score


_MATH_BIN_OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
}
_MATH_UNARY_OPS = {
    ast.UAdd: operator.pos,
    ast.USub: operator.neg,
}
_MATH_FUNCS = {
    "abs": abs,
    "round": round,
    "sqrt": math.sqrt,
    "sin": math.sin,
    "cos": math.cos,
    "tan": math.tan,
    "log": math.log,
    "log10": math.log10,
    "pow": pow,
    "floor": math.floor,
    "ceil": math.ceil,
}
_MATH_CONSTS = {
    "pi": math.pi,
    "e": math.e,
}


_PCT_OF_RE = re.compile(r"(?i)(\d+(?:\.\d+)?)\s*%\s+(?:de|of)\s+")
_PCT_ADD_RE = re.compile(r"([+-])\s*(\d+(?:\.\d+)?)\s*%(?!\s*[\d\w(])")
_PCT_UNIT_RE = re.compile(r"(\d+(?:\.\d+)?)\s*%(?!\s*[\d\w(])")


def _rewrite_percentages(expr: str) -> str:
    """Reescribe porcentajes naturales (`200 + 15%`, `500 - 20%`, `15% de 200`, `200 * 15%`).

    Conserva el operador módulo (`10 % 3`) cuando `%` va seguido de otro operando.
    """
    if "%" not in expr:
        return expr
    expr = _PCT_OF_RE.sub(r"((\1)/100)*", expr)

    # Reescribir `base + N%` y `base - N%` de izquierda a derecha (soporta encadenados y paréntesis).
    for _ in range(16):
        m = _PCT_ADD_RE.search(expr)
        if not m:
            break
        op_pos = m.start()
        depth = 0
        start = 0
        for i in range(op_pos - 1, -1, -1):
            ch = expr[i]
            if ch == ")":
                depth += 1
            elif ch == "(":
                if depth == 0:
                    start = i + 1
                    break
                depth -= 1
        base = expr[start:op_pos].strip()
        if not base:
            break
        op, pct = m.group(1), m.group(2)
        expr = f"{expr[:start]}(({base})*(1{op}({pct})/100)){expr[m.end():]}"

    return _PCT_UNIT_RE.sub(r"((\1)/100)", expr)


def evaluate_math_expression(query: str) -> str | None:
    """Evalúa expresiones aritméticas de forma segura (AST) y devuelve el resultado formateado."""
    raw = (query or "").strip()
    if not raw or len(raw) > 120:
        return None
    explicit = raw.startswith("=")
    expr = raw[1:].strip() if explicit else raw
    if not expr:
        return None
    expr = expr.replace("×", "*").replace("÷", "/").replace("^", "**")
    expr = _rewrite_percentages(expr)

    try:
        tree = ast.parse(expr, mode="eval")
    except SyntaxError:
        return None

    has_operation = explicit

    def _eval_node(node) -> float | int:
        nonlocal has_operation
        if isinstance(node, ast.Expression):
            return _eval_node(node.body)
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
            return node.value
        if isinstance(node, ast.BinOp) and type(node.op) in _MATH_BIN_OPS:
            has_operation = True
            left = _eval_node(node.left)
            right = _eval_node(node.right)
            if isinstance(node.op, ast.Pow) and (abs(right) > 300 or abs(left) > 1e9):
                raise ValueError("Exponent too large")
            return _MATH_BIN_OPS[type(node.op)](left, right)
        if isinstance(node, ast.UnaryOp) and type(node.op) in _MATH_UNARY_OPS:
            return _MATH_UNARY_OPS[type(node.op)](_eval_node(node.operand))
        if isinstance(node, ast.Name) and node.id.lower() in _MATH_CONSTS:
            return _MATH_CONSTS[node.id.lower()]
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            fn = _MATH_FUNCS.get(node.func.id.lower())
            if fn is None or node.keywords:
                raise ValueError("Unsupported function")
            has_operation = True
            args = [_eval_node(a) for a in node.args]
            if fn is pow and len(args) >= 2 and (abs(args[1]) > 300 or abs(args[0]) > 1e9):
                raise ValueError("Exponent too large")
            return fn(*args)
        raise ValueError("Unsupported expression")

    try:
        value = _eval_node(tree)
        if not has_operation or isinstance(value, bool):
            return None
        if not isinstance(value, (int, float)) or not math.isfinite(value):
            return None
        if isinstance(value, float):
            if value.is_integer() and abs(value) < 1e15:
                return str(int(value))
            rounded = round(value, 10)
            if isinstance(rounded, float) and rounded.is_integer() and abs(rounded) < 1e15:
                return str(int(rounded))
            return f"{rounded:.10g}"
        return str(value)
    except Exception:
        return None


_TR_LANG_NAMES = {
    "es": "Español",
    "en": "English",
    "fr": "Français",
    "de": "Deutsch",
    "pt": "Português",
    "it": "Italiano",
}


def _shell_label() -> str:
    if IS_WINDOWS:
        return "PowerShell / CMD / Git"
    if IS_MAC:
        return "macOS zsh / Git"
    return "Linux bash / Git"


def _make_ai_ask_item(text: str) -> dict:
    return {
        "id": "ai:ask",
        "kind": "ai_ask",
        "icon": "⚡",
        "name": tr("launcher.ai_ask", app=APP_NAME, query=_truncate(text, 40)),
        "subtitle": tr("launcher.ai_ask_sub"),
        "query": text,
        "inline": True,
        "keywords": "",
    }


def parse_launcher_ai_query(query: str, actions: list[dict] | None = None) -> list[dict]:
    """Interpreta prefijos de IA en el lanzador: `?`, `ai `, `cmd `, `> `, `clip `, `tr `, `/`."""
    clean = (query or "").strip()
    if not clean:
        return []
    low = clean.lower()

    # 1. Pregunta rápida a la IA: `? ...` o `ai ...`
    if clean.startswith("?"):
        body = clean[1:].strip()
        return [_make_ai_ask_item(body)] if body else []
    if low.startswith("ai "):
        body = clean[3:].strip()
        return [_make_ai_ask_item(body)] if body else []

    # 2. Generador de comandos de terminal: `cmd ...` o `> ...`
    if clean.startswith(">"):
        body = clean[1:].strip()
        if body:
            return [{
                "id": "ai:cmd",
                "kind": "ai_cmd",
                "icon": "❯",
                "name": tr("launcher.ai_cmd", query=_truncate(body, 40)),
                "subtitle": tr("launcher.ai_cmd_sub", shell=_shell_label()),
                "query": body,
                "inline": True,
                "keywords": "",
            }]
        return []
    if low.startswith("cmd "):
        body = clean[4:].strip()
        if body:
            return [{
                "id": "ai:cmd",
                "kind": "ai_cmd",
                "icon": "❯",
                "name": tr("launcher.ai_cmd", query=_truncate(body, 40)),
                "subtitle": tr("launcher.ai_cmd_sub", shell=_shell_label()),
                "query": body,
                "inline": True,
                "keywords": "",
            }]
        return []

    # 3. Procesar portapapeles con IA: `clip ...`
    if low.startswith("clip "):
        body = clean[5:].strip()
        if body:
            return [{
                "id": "ai:clip",
                "kind": "ai_clip",
                "icon": "▤",
                "name": tr("launcher.ai_clip", query=_truncate(body, 40)),
                "subtitle": tr("launcher.ai_clip_sub"),
                "query": body,
                "inline": False,
                "keywords": "",
            }]
        return []

    # 4. Traducción rápida al vuelo: `tr ...` o `trad ...`
    for pref in ("tr ", "trad "):
        if low.startswith(pref):
            body = clean[len(pref):].strip()
            if not body:
                return []
            parts = body.split(None, 1)
            target_lang = ""
            text_to_tr = body
            if len(parts) == 2 and parts[0].lower() in _TR_LANG_NAMES:
                target_lang = parts[0].lower()
                text_to_tr = parts[1].strip()
            target_lbl = _TR_LANG_NAMES.get(target_lang) or tr("launcher.ai_tr_auto")
            return [{
                "id": "ai:tr",
                "kind": "ai_tr",
                "icon": "◐",
                "name": tr("launcher.ai_tr", target=target_lbl, query=_truncate(text_to_tr, 34)),
                "subtitle": tr("launcher.ai_tr_sub"),
                "query": text_to_tr,
                "target_lang": target_lang,
                "inline": True,
                "keywords": "",
            }]

    # 5. Acciones de redacción de actions.json: `/...`
    if clean.startswith("/"):
        sub_q = clean[1:].strip()
        eligible = [a for a in (actions or []) if (a.get("mode") or "selection") in ("compose", "both")]
        matched = filter_actions(eligible, sub_q) if sub_q else eligible
        return [
            {
                "id": f"ai_action:{a['label']}",
                "kind": "ai_action",
                "icon": action_icon(a),
                "name": action_name(a),
                "subtitle": a.get("section", ""),
                "action": a,
                "keywords": "",
            }
            for a in matched
        ]

    return []


_DOMAIN_RE = re.compile(
    r"^(?:[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?\.)+[a-zA-Z]{2,24}(?::\d{1,5})?(?:/[^\s]*)?$"
)
_LOCALHOST_RE = re.compile(r"^localhost(?::\d{1,5})?(?:/[^\s]*)?$", re.IGNORECASE)
_NON_WEB_TLDS = {"exe", "lnk", "bat", "cmd", "msi", "app", "py", "js", "ts", "json", "txt", "md", "pdf", "zip"}


def parse_launcher_web_query(query: str) -> list[dict]:
    """Interpreta búsquedas web (`g `, `yt `, `gh `, `w `) y URLs directas."""
    clean = (query or "").strip()
    if not clean:
        return []
    low = clean.lower()

    engines = (
        ("g ", "Google", "https://www.google.com/search?q={q}"),
        ("yt ", "YouTube", "https://www.youtube.com/results?search_query={q}"),
        ("gh ", "GitHub", "https://github.com/search?q={q}"),
    )
    for pref, engine, tpl in engines:
        if low.startswith(pref):
            body = clean[len(pref):].strip()
            if not body:
                return []
            return [{
                "id": f"web:{engine.lower()}",
                "kind": "web",
                "icon": "↗",
                "name": tr("launcher.web_search", engine=engine, query=_truncate(body, 38)),
                "subtitle": tr("launcher.web_sub"),
                "url": tpl.format(q=quote_plus(body)),
                "keywords": "",
            }]

    if low.startswith("w "):
        body = clean[2:].strip()
        if body:
            lang = ConfigManager.get_language()
            return [{
                "id": "web:wikipedia",
                "kind": "web",
                "icon": "↗",
                "name": tr("launcher.web_search", engine="Wikipedia", query=_truncate(body, 38)),
                "subtitle": tr("launcher.web_sub"),
                "url": f"https://{lang}.wikipedia.org/wiki/Special:Search?search={quote_plus(body)}",
                "keywords": "",
            }]
        return []

    if " " not in clean:
        if low.startswith(("http://", "https://")):
            return [{
                "id": "web:url",
                "kind": "web",
                "icon": "↗",
                "name": tr("launcher.web_open", url=_truncate(clean, 44)),
                "subtitle": tr("launcher.web_sub"),
                "url": clean,
                "keywords": "",
            }]
        if _LOCALHOST_RE.match(clean):
            return [{
                "id": "web:url",
                "kind": "web",
                "icon": "↗",
                "name": tr("launcher.web_open", url=_truncate(clean, 44)),
                "subtitle": tr("launcher.web_sub"),
                "url": f"http://{clean}",
                "keywords": "",
            }]
        if _DOMAIN_RE.match(clean):
            host = clean.split("/", 1)[0].split(":", 1)[0]
            tld = host.rsplit(".", 1)[-1].lower()
            if tld not in _NON_WEB_TLDS:
                return [{
                    "id": "web:url",
                    "kind": "web",
                    "icon": "↗",
                    "name": tr("launcher.web_open", url=_truncate(clean, 44)),
                    "subtitle": tr("launcher.web_sub"),
                    "url": f"https://{clean}",
                    "keywords": "",
                }]
    return []


def _generate_secure_password(length: int = 16) -> str:
    length = max(8, min(64, int(length)))
    symbols = "!@#$%&*_-+=?"
    pools = (string.ascii_uppercase, string.ascii_lowercase, string.digits, symbols)
    chars = [secrets.choice(p) for p in pools]
    all_chars = "".join(pools)
    chars.extend(secrets.choice(all_chars) for _ in range(length - len(chars)))
    secrets.SystemRandom().shuffle(chars)
    return "".join(chars)


def parse_launcher_utility_query(query: str) -> list[dict]:
    """Utilerías rápidas 100 % offline: `uuid`, `pass [n]`, `b64 `, `b64d `, `ts [num]`."""
    clean = (query or "").strip()
    if not clean:
        return []
    low = clean.lower()

    if low == "uuid":
        val = str(uuid.uuid4())
        return [{
            "id": "util:uuid",
            "kind": "util",
            "icon": "✦",
            "name": val,
            "value": val,
            "subtitle": tr("launcher.util_uuid_sub"),
            "keywords": "",
        }]

    if low in ("pass", "pwd") or low.startswith(("pass ", "pwd ")):
        parts = clean.split()
        length = 16
        if len(parts) == 2 and parts[1].isdigit():
            length = max(8, min(64, int(parts[1])))
        elif len(parts) > 1:
            return []
        val = _generate_secure_password(length)
        return [{
            "id": "util:pass",
            "kind": "util",
            "icon": "✦",
            "name": val,
            "value": val,
            "subtitle": tr("launcher.util_pass_sub", length=length),
            "keywords": "",
        }]

    if low.startswith("b64 "):
        body = clean[4:]
        if body:
            val = base64.b64encode(body.encode("utf-8")).decode("ascii")
            return [{
                "id": "util:b64",
                "kind": "util",
                "icon": "✦",
                "name": _truncate(val, 48),
                "value": val,
                "subtitle": tr("launcher.util_b64_sub"),
                "keywords": "",
            }]
        return []

    if low.startswith("b64d "):
        body = clean[5:].strip()
        if body:
            try:
                pad = (-len(body)) % 4
                val = base64.b64decode(body + ("=" * pad), validate=True).decode("utf-8")
                return [{
                    "id": "util:b64d",
                    "kind": "util",
                    "icon": "✦",
                    "name": _truncate(val, 48),
                    "value": val,
                    "subtitle": tr("launcher.util_b64d_sub"),
                    "keywords": "",
                }]
            except Exception:
                return []
        return []

    if low in ("ts", "epoch") or low.startswith(("ts ", "epoch ")):
        parts = clean.split()
        if len(parts) == 1:
            now_ts = int(time.time())
            human = datetime.fromtimestamp(now_ts).strftime("%Y-%m-%d %H:%M:%S")
            return [{
                "id": "util:ts",
                "kind": "util",
                "icon": "✦",
                "name": str(now_ts),
                "value": str(now_ts),
                "subtitle": tr("launcher.util_ts_now_sub", human=human),
                "keywords": "",
            }]
        if len(parts) == 2:
            try:
                num = float(parts[1])
                sec = num / 1000.0 if abs(num) >= 1e12 else num
                human = datetime.fromtimestamp(sec).strftime("%Y-%m-%d %H:%M:%S")
                return [{
                    "id": "util:ts_conv",
                    "kind": "util",
                    "icon": "✦",
                    "name": human,
                    "value": human,
                    "subtitle": tr("launcher.util_ts_conv_sub", ts=parts[1]),
                    "keywords": "",
                }]
            except Exception:
                return []

    # Hash criptográfico rápido: `sha256 <texto>` / `md5 <texto>`
    for algo in ("sha256", "md5"):
        pref = f"{algo} "
        if low.startswith(pref):
            body = clean[len(pref):]
            if body:
                digest = hashlib.new(algo, body.encode("utf-8")).hexdigest()
                return [{
                    "id": f"util:{algo}",
                    "kind": "util",
                    "icon": "✦",
                    "name": _truncate(digest, 48),
                    "value": digest,
                    "subtitle": tr("launcher.util_hash_sub", algo=algo.upper()),
                    "keywords": "",
                }]
            return []

    # URL encode / decode: `url <texto>` / `urld <texto>`
    if low.startswith("url "):
        body = clean[4:]
        if body:
            val = quote(body, safe="")
            return [{
                "id": "util:url",
                "kind": "util",
                "icon": "✦",
                "name": _truncate(val, 48),
                "value": val,
                "subtitle": tr("launcher.util_url_enc_sub"),
                "keywords": "",
            }]
        return []
    if low.startswith("urld "):
        body = clean[5:].strip()
        if body:
            val = unquote(body)
            return [{
                "id": "util:urld",
                "kind": "util",
                "icon": "✦",
                "name": _truncate(val, 48),
                "value": val,
                "subtitle": tr("launcher.util_url_dec_sub"),
                "keywords": "",
            }]
        return []

    # Formatear / minificar JSON del portapapeles: `json` / `json min`
    if low in ("json", "json min", "json minify"):
        minify = low != "json"
        return [{
            "id": "util:json",
            "kind": "util_json",
            "icon": "✦",
            "name": tr("launcher.util_json_min") if minify else tr("launcher.util_json_pretty"),
            "subtitle": tr("launcher.util_json_sub"),
            "minify": minify,
            "keywords": "",
        }]

    # Zonas horarias rápidas: `hora <ciudad>` / `time <ciudad>`
    for pref in ("hora ", "time "):
        if low.startswith(pref):
            city_q = clean[len(pref):].strip()
            if city_q:
                tz_item = _lookup_timezone(city_q)
                return [tz_item] if tz_item else []
            return []

    # Conversor de colores: `#ff5c16`, `#f50`, `rgb(255, 92, 22)`
    color_item = _convert_color(clean)
    if color_item is not None:
        return [color_item]

    # Conversor de unidades: `10 km a mi`, `75 kg a lb`, `30 c a f`, `2048 mb a gb`
    unit_item = _convert_units(clean)
    if unit_item is not None:
        return [unit_item]

    return []


_UNIT_RE = re.compile(
    r"^(-?\d+(?:\.\d+)?)\s*([a-zA-Z°/]+)\s+(?:a|en|to|in)\s+([a-zA-Z°/]+)$",
    re.IGNORECASE,
)

# (categoría, factor hacia unidad base)
_LINEAR_UNITS: dict[str, tuple[str, float]] = {
    # Longitud (base: metro)
    "mm": ("len", 0.001), "cm": ("len", 0.01), "m": ("len", 1.0), "km": ("len", 1000.0),
    "in": ("len", 0.0254), "pulg": ("len", 0.0254), "ft": ("len", 0.3048), "pies": ("len", 0.3048),
    "yd": ("len", 0.9144), "mi": ("len", 1609.344),
    # Masa (base: gramo)
    "mg": ("mass", 0.001), "g": ("mass", 1.0), "kg": ("mass", 1000.0), "t": ("mass", 1_000_000.0),
    "ton": ("mass", 1_000_000.0), "oz": ("mass", 28.349523125), "lb": ("mass", 453.59237),
    "lbs": ("mass", 453.59237),
    # Datos digitales (base: byte, potencias de 1024)
    "b": ("data", 1.0), "kb": ("data", 1024.0), "mb": ("data", 1024.0 ** 2),
    "gb": ("data", 1024.0 ** 3), "tb": ("data", 1024.0 ** 4),
    # Velocidad (base: m/s)
    "m/s": ("speed", 1.0), "ms": ("speed", 1.0), "km/h": ("speed", 1000.0 / 3600.0),
    "kmh": ("speed", 1000.0 / 3600.0), "mph": ("speed", 1609.344 / 3600.0),
    "kn": ("speed", 1852.0 / 3600.0), "nudos": ("speed", 1852.0 / 3600.0),
    # Tiempo (base: segundo)
    "s": ("time", 1.0), "seg": ("time", 1.0), "min": ("time", 60.0),
    "h": ("time", 3600.0), "hr": ("time", 3600.0), "hrs": ("time", 3600.0),
    "d": ("time", 86400.0), "dia": ("time", 86400.0), "dias": ("time", 86400.0),
}
_TEMP_UNITS = {"c", "°c", "f", "°f", "k"}


def _format_num(value: float) -> str:
    if value.is_integer() and abs(value) < 1e15:
        return str(int(value))
    rounded = round(value, 6)
    if isinstance(rounded, float) and rounded.is_integer() and abs(rounded) < 1e15:
        return str(int(rounded))
    return f"{rounded:.6g}"


def _convert_units(query: str) -> dict | None:
    m = _UNIT_RE.match(query)
    if not m:
        return None
    val = float(m.group(1))
    src = m.group(2).lower()
    dst = m.group(3).lower()

    if src in _TEMP_UNITS and dst in _TEMP_UNITS:
        s, d = src.lstrip("°"), dst.lstrip("°")
        c = val if s == "c" else ((val - 32.0) * 5.0 / 9.0 if s == "f" else val - 273.15)
        out = c if d == "c" else (c * 9.0 / 5.0 + 32.0 if d == "f" else c + 273.15)
        unit_lbl = "K" if d == "k" else f"°{d.upper()}"
        formatted = f"{_format_num(out)} {unit_lbl}"
        return {
            "id": "util:unit",
            "kind": "util",
            "icon": "✦",
            "name": formatted,
            "value": formatted,
            "subtitle": tr("launcher.util_unit_sub", expr=query),
            "keywords": "",
        }

    src_info = _LINEAR_UNITS.get(src)
    dst_info = _LINEAR_UNITS.get(dst)
    if not src_info or not dst_info or src_info[0] != dst_info[0]:
        return None
    out = val * src_info[1] / dst_info[1]
    formatted = f"{_format_num(out)} {m.group(3)}"
    return {
        "id": "util:unit",
        "kind": "util",
        "icon": "✦",
        "name": formatted,
        "value": formatted,
        "subtitle": tr("launcher.util_unit_sub", expr=query),
        "keywords": "",
    }


_HEX_COLOR_RE = re.compile(r"^#([0-9a-fA-F]{3}|[0-9a-fA-F]{6})$")
_RGB_COLOR_RE = re.compile(r"^rgb\(\s*(\d{1,3})\s*,\s*(\d{1,3})\s*,\s*(\d{1,3})\s*\)$", re.IGNORECASE)


def _convert_color(query: str) -> dict | None:
    m_hex = _HEX_COLOR_RE.match(query)
    if m_hex:
        h = m_hex.group(1)
        if len(h) == 3:
            h = "".join(c * 2 for c in h)
        r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
        hex_str = f"#{h.lower()}"
        hue, lit, sat = colorsys.rgb_to_hls(r / 255.0, g / 255.0, b / 255.0)
        rgb_str = f"rgb({r}, {g}, {b})"
        hsl_str = f"hsl({round(hue * 360)}°, {round(sat * 100)}%, {round(lit * 100)}%)"
        return {
            "id": "util:color",
            "kind": "util",
            "icon": "■",
            "icon_fg": hex_str,
            "name": rgb_str,
            "value": rgb_str,
            "subtitle": tr("launcher.util_color_sub", alt=f"{hex_str}  ·  {hsl_str}"),
            "keywords": "",
        }

    m_rgb = _RGB_COLOR_RE.match(query)
    if m_rgb:
        r, g, b = int(m_rgb.group(1)), int(m_rgb.group(2)), int(m_rgb.group(3))
        if max(r, g, b) > 255:
            return None
        hex_str = f"#{r:02x}{g:02x}{b:02x}"
        hue, lit, sat = colorsys.rgb_to_hls(r / 255.0, g / 255.0, b / 255.0)
        hsl_str = f"hsl({round(hue * 360)}°, {round(sat * 100)}%, {round(lit * 100)}%)"
        return {
            "id": "util:color",
            "kind": "util",
            "icon": "■",
            "icon_fg": hex_str,
            "name": hex_str,
            "value": hex_str,
            "subtitle": tr("launcher.util_color_sub", alt=hsl_str),
            "keywords": "",
        }
    return None


# (Nombre visible, clave IANA, offset estándar en horas como respaldo si falta tzdata)
_CITY_TIMEZONES: dict[str, tuple[str, str, float]] = {
    "utc": ("UTC", "UTC", 0.0),
    "gmt": ("GMT", "UTC", 0.0),
    "cdmx": ("Ciudad de México", "America/Mexico_City", -6.0),
    "mexico": ("Ciudad de México", "America/Mexico_City", -6.0),
    "monterrey": ("Monterrey", "America/Monterrey", -6.0),
    "bogota": ("Bogotá", "America/Bogota", -5.0),
    "lima": ("Lima", "America/Lima", -5.0),
    "ny": ("Nueva York", "America/New_York", -5.0),
    "nyc": ("Nueva York", "America/New_York", -5.0),
    "nueva york": ("Nueva York", "America/New_York", -5.0),
    "new york": ("Nueva York", "America/New_York", -5.0),
    "miami": ("Miami", "America/New_York", -5.0),
    "la": ("Los Ángeles", "America/Los_Angeles", -8.0),
    "los angeles": ("Los Ángeles", "America/Los_Angeles", -8.0),
    "sf": ("San Francisco", "America/Los_Angeles", -8.0),
    "buenos aires": ("Buenos Aires", "America/Argentina/Buenos_Aires", -3.0),
    "santiago": ("Santiago", "America/Santiago", -4.0),
    "sao paulo": ("São Paulo", "America/Sao_Paulo", -3.0),
    "madrid": ("Madrid", "Europe/Madrid", 1.0),
    "espana": ("Madrid", "Europe/Madrid", 1.0),
    "barcelona": ("Barcelona", "Europe/Madrid", 1.0),
    "londres": ("Londres", "Europe/London", 0.0),
    "london": ("Londres", "Europe/London", 0.0),
    "paris": ("París", "Europe/Paris", 1.0),
    "berlin": ("Berlín", "Europe/Berlin", 1.0),
    "roma": ("Roma", "Europe/Rome", 1.0),
    "tokio": ("Tokio", "Asia/Tokyo", 9.0),
    "tokyo": ("Tokio", "Asia/Tokyo", 9.0),
    "seul": ("Seúl", "Asia/Seoul", 9.0),
    "seoul": ("Seúl", "Asia/Seoul", 9.0),
    "sidney": ("Sídney", "Australia/Sydney", 10.0),
    "sydney": ("Sídney", "Australia/Sydney", 10.0),
}


def _lookup_timezone(city_query: str) -> dict | None:
    key = normalize_text(city_query)
    if not key:
        return None
    match = _CITY_TIMEZONES.get(key)
    if not match:
        for k, val in _CITY_TIMEZONES.items():
            if k.startswith(key) or key in k:
                match = val
                break
    if not match:
        return None
    city_name, iana, fallback_hours = match
    now_utc = datetime.now(timezone.utc)
    tz_obj = None
    try:
        from zoneinfo import ZoneInfo

        tz_obj = ZoneInfo(iana)
    except Exception:
        tz_obj = timezone(timedelta(hours=fallback_hours))
    local_dt = now_utc.astimezone(tz_obj)
    time_str = local_dt.strftime("%H:%M  (%Y-%m-%d)")
    off = local_dt.utcoffset() or timedelta(0)
    total_min = int(off.total_seconds() // 60)
    sign = "+" if total_min >= 0 else "-"
    hh, mm = divmod(abs(total_min), 60)
    offset_lbl = f"UTC{sign}{hh:02d}:{mm:02d}"
    return {
        "id": f"util:tz:{iana}",
        "kind": "util",
        "icon": "◷",
        "name": time_str,
        "value": local_dt.strftime("%Y-%m-%d %H:%M"),
        "subtitle": tr("launcher.util_tz_sub", city=city_name, offset=offset_lbl),
        "keywords": "",
    }


def parse_launcher_clipboard_query(query: str, clipboard_history=None) -> list[dict]:
    """Historial de portapapeles buscable: `cb` o `cb <filtro>`."""
    clean = (query or "").strip()
    if not clean:
        return []
    low = clean.lower()
    if low != "cb" and not low.startswith("cb "):
        return []
    sub_q = clean[3:].strip() if len(clean) > 2 else ""
    entries = clipboard_history.entries(sub_q) if clipboard_history is not None else []
    if not entries:
        return [{
            "id": "cb:empty",
            "kind": "cb_empty",
            "icon": "▤",
            "name": tr("launcher.cb_empty"),
            "subtitle": tr("launcher.cb_empty_sub"),
            "keywords": "",
        }]
    out: list[dict] = []
    for idx, entry in enumerate(entries):
        preview = " ".join(entry.text.split())
        out.append({
            "id": f"cb:{idx}",
            "kind": "cb",
            "icon": "▤",
            "name": _truncate(preview, 48),
            "value": entry.text,
            "subtitle": tr(
                "launcher.cb_sub",
                time=entry.timestamp.strftime("%H:%M"),
                chars=len(entry.text),
            ),
            "keywords": "",
        })
    return out


def _folder_mode_label(mode: str, custom_cmd: str = "") -> str:
    mode = (mode or "explorer").strip().lower()
    if mode == "terminal":
        return tr("launcher.folder_opt_terminal")
    if mode == "vscode":
        return tr("launcher.folder_opt_vscode")
    if mode == "zed":
        return tr("launcher.folder_opt_zed")
    if mode == "custom":
        cmd = str(custom_cmd or "").strip().strip('"')
        return os.path.splitext(os.path.basename(cmd))[0] if cmd else tr("launcher.folder_opt_custom")
    return tr("launcher.folder_opt_explorer")


def load_favorite_folders() -> list[dict]:
    """Devuelve las carpetas favoritas configuradas en config.json."""
    try:
        raw = ConfigManager.get("launcher_folders", []) or []
        global_editor = str(ConfigManager.get("launcher_folder_editor", "vscode") or "vscode")
        global_custom = str(ConfigManager.get("launcher_folder_custom_editor", "") or "")
    except Exception:
        return []
    if not isinstance(raw, list):
        return []
    editor_lbl = _folder_mode_label(global_editor, global_custom)
    out: list[dict] = []
    seen: set[str] = set()
    for entry in raw:
        if not isinstance(entry, dict):
            continue
        name = str(entry.get("name") or "").strip()
        path = str(entry.get("path") or "").strip()
        if not name or not path:
            continue
        key = name.lower()
        if key in seen:
            continue
        seen.add(key)
        open_with = str(entry.get("open_with") or "explorer").strip().lower()
        custom_cmd = str(entry.get("custom_cmd") or "").strip()
        default_lbl = _folder_mode_label(open_with, custom_cmd or global_custom)
        out.append({
            "id": f"folder:{key}",
            "name": name,
            "path": path,
            "target": path,
            "open_with": open_with,
            "custom_cmd": custom_cmd,
            "kind": "folder",
            "icon": "▣",
            "subtitle": tr(
                "launcher.folder_sub",
                path=_truncate(path, 26),
                default=default_lbl,
                editor=editor_lbl,
            ),
            "keywords": f"carpeta folder dir {os.path.basename(path)} {path}".strip(),
        })
    return out


def filter_launcher_items(
    apps: list[dict],
    system_commands: list[dict],
    query: str,
    usage: dict | None = None,
    limit: int = 12,
    actions: list[dict] | None = None,
    allow_ai_fallback: bool = False,
    clipboard_history=None,
) -> list[dict]:
    """Filtra y ordena apps, carpetas, comandos del sistema, calculadora, web, utilerías, portapapeles e IA."""
    usage = usage if isinstance(usage, dict) else {}
    clean = (query or "").strip()
    if not clean:
        all_by_id = {item["id"]: item for item in (*apps, *system_commands)}
        frequent_ids = sorted(
            (item_id for item_id, count in usage.items() if count and item_id in all_by_id),
            key=lambda item_id: int(usage.get(item_id, 0) or 0),
            reverse=True,
        )[:5]
        frequent = [
            {**all_by_id[i], "section": tr("launcher.section_frequent")}
            for i in frequent_ids
        ]
        used_ids = set(frequent_ids)
        sys_items = [
            {**cmd, "section": tr("launcher.section_system")}
            for cmd in system_commands
            if cmd["id"] not in used_ids and cmd.get("command_id") != "refresh_apps"
        ]
        result = frequent + sys_items
        if len(result) < 8:
            extra_apps = [
                {**a, "section": tr("launcher.section_apps")}
                for a in apps
                if a["id"] not in used_ids
            ][: max(0, 8 - len(result))]
            result.extend(extra_apps)
        return result

    cb_items = parse_launcher_clipboard_query(clean, clipboard_history=clipboard_history)
    if cb_items:
        return cb_items[:limit]

    ai_items = parse_launcher_ai_query(clean, actions=actions)
    if ai_items:
        return ai_items[:limit]

    web_items = parse_launcher_web_query(clean)
    if web_items:
        return web_items[:limit]

    util_items = parse_launcher_utility_query(clean)
    if util_items:
        return util_items[:limit]

    calc_val = evaluate_math_expression(clean)
    prefix_items: list[dict] = []
    if calc_val is not None:
        prefix_items.append({
            "id": "calc:result",
            "kind": "calc",
            "icon": "=",
            "name": f"= {calc_val}",
            "value": calc_val,
            "subtitle": tr("launcher.calc_sub", expr=clean.lstrip("=").strip()),
            "keywords": "",
        })

    scored: list[tuple[int, str, dict]] = []
    for item in (*system_commands, *apps):
        sc = score_launcher_item(item, clean, usage=usage)
        if sc > 0:
            scored.append((sc, item.get("name", "").lower(), item))
    scored.sort(key=lambda t: (-t[0], t[1]))
    results = prefix_items + [item for _, _, item in scored[: max(0, limit - len(prefix_items))]]
    if not results and allow_ai_fallback and len(clean) >= 3:
        results = [_make_ai_ask_item(clean)]
    return results


def load_launcher_cache(path: str | None = None) -> tuple[list[dict], float]:
    """Lee el índice en disco de apps instaladas (`launcher_cache.json`)."""
    target = path or LAUNCHER_CACHE_FILE
    try:
        with open(target, encoding="utf-8") as fh:
            data = json.load(fh)
        apps = data.get("apps")
        updated_at = float(data.get("updated_at") or 0.0)
        if isinstance(apps, list):
            clean = [a for a in apps if isinstance(a, dict) and a.get("name") and a.get("target")]
            return clean, updated_at
    except Exception:
        pass
    return [], 0.0


def save_launcher_cache(apps: list[dict], path: str | None = None) -> None:
    """Guarda en disco el índice de apps instaladas para evitar reescanear en cada arranque."""
    target = path or LAUNCHER_CACHE_FILE
    try:
        parent = os.path.dirname(target)
        if parent:
            os.makedirs(parent, exist_ok=True)
        tmp = f"{target}.tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump({"updated_at": time.time(), "apps": apps}, fh, ensure_ascii=False)
        os.replace(tmp, target)
    except Exception:
        pass


def load_custom_launcher_apps() -> list[dict]:
    """Devuelve los programas portables/personalizados definidos en config.json."""
    try:
        raw = ConfigManager.get("launcher_custom_apps", []) or []
    except Exception:
        return []
    if not isinstance(raw, list):
        return []
    out: list[dict] = []
    seen: set[str] = set()
    for entry in raw:
        if not isinstance(entry, dict):
            continue
        name = str(entry.get("name") or "").strip()
        target = str(entry.get("target") or "").strip()
        if not name or not target:
            continue
        key = name.lower()
        if key in seen:
            continue
        seen.add(key)
        args = str(entry.get("args") or "").strip()
        keywords = str(entry.get("keywords") or "").strip()
        out.append({
            "id": f"custom:{key}",
            "name": name,
            "target": target,
            "args": args,
            "kind": "custom",
            "icon": "◆",
            "subtitle": target,
            "keywords": f"portable {os.path.basename(target)} {keywords}".strip(),
        })
    return out


LAUNCHER_DISK_CACHE_TTL = 86400.0  # reutilizar índice en disco 24 horas entre arranques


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


