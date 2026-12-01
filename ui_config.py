"""
Escriba — Ventana de Configuración (pestañas Gemini / Alternativo / General).
"""

from __future__ import annotations

import os
import subprocess
import sys
import threading
import tkinter as tk
import webbrowser
from tkinter import filedialog, messagebox
from typing import TYPE_CHECKING

import ttkbootstrap as tb
from ttkbootstrap.constants import *

from actions import export_actions, import_actions, load_actions, save_actions, write_defaults
from ai_clients import GeminiClient, OpenAICompatibleClient
from config import ConfigManager, tr
from constants import (
    APP_NAME,
    APP_VERSION,
    CAPTURE_HOTKEY_PRESETS,
    DEFAULT_CAPTURE_ACTION,
    DEFAULT_CAPTURE_HOTKEY,
    DEFAULT_HOTKEY,
    DEFAULT_LAUNCHER_HOTKEY,
    DEFAULT_REPEAT_HOTKEY,
    GEMINI_DEFAULT_MODEL,
    GEMINI_FALLBACK_MODELS,
    HISTORY_FILE,
    HOTKEY_PRESETS,
    LANGUAGE_LABELS,
    LAUNCHER_HOTKEY_PRESETS,
    OPENAI_DEFAULT_BASE_URL,
    OPENAI_DEFAULT_MODEL,
    REPEAT_HOTKEY_PRESETS,
    SUPPORTED_LANGUAGES,
)
from plataforma import IS_MAC, StartupManager
from updater import check_for_update
from ui_common import (
    _FM_ACCENT, _FM_ACCENT_FG, _FM_ACCENT_TEXT, _FM_BG, _FM_BORDER, _FM_CARD, _FM_DANGER,
    _FM_MUTED, _FM_SEP, _FM_TEXT, _FM_WARNING, MONO_FONT, UI_FONT,
    apply_dark_style, center_window, scaled,
)

if TYPE_CHECKING:
    from escriba import EscribaApp

_WARN = _FM_WARNING
_LABEL_TO_LANG = {v: k for k, v in LANGUAGE_LABELS.items()}


def _mode_labels() -> dict[str, str]:
    return {
        "selection": tr("config.mode_selection"),
        "compose": tr("config.mode_compose"),
        "both": tr("config.mode_both"),
    }


def open_in_editor(path: str):
    """Abre un archivo con la aplicación predeterminada del sistema."""
    if hasattr(os, "startfile"):
        os.startfile(path)  # Windows
    elif sys.platform == "darwin":
        subprocess.Popen(["open", path])
    else:
        subprocess.Popen(["xdg-open", path])


class ConfigWindow:
    """Formulario de proveedores de IA, acciones, streaming y arranque."""

    WIDTH, HEIGHT = 600, 760

    def __init__(self, app: EscribaApp):
        self.app = app
        self.window = None
        self._actions_dirty = False

    # ── Helpers de maquetación ──────────────────────────────
    @staticmethod
    def _title(parent, text: str, pady=(0, 6)):
        tk.Label(parent, text=text, font=(UI_FONT, 10, "bold"),
                 bg=_FM_BG, fg=_FM_TEXT).pack(anchor=W, pady=pady)

    @staticmethod
    def _hint(parent, text: str, pady=(0, 14)) -> tk.Label:
        lbl = tk.Label(parent, text=text, font=(UI_FONT, 8), bg=_FM_BG,
                       fg=_FM_MUTED, wraplength=450, justify=LEFT)
        lbl.pack(anchor=W, pady=pady)
        return lbl

    @staticmethod
    def _tab(notebook, text: str) -> tk.Frame:
        tab = tk.Frame(notebook, bg=_FM_BG, padx=20, pady=16)
        notebook.add(tab, text=f"  {text}  ")
        return tab

    # ── Construcción ────────────────────────────────────────
    def show(self, welcome: bool = False):
        if self.window and self.window.winfo_exists():
            self.window.lift()
            self.window.focus_force()
            return

        win = tb.Toplevel(self.app.root)
        win.title(tr("config.title", app=APP_NAME))
        win.resizable(False, False)
        win.attributes("-topmost", True)
        apply_dark_style(win)
        center_window(win, self.WIDTH, self.HEIGHT)
        self.window = win

        frame = tk.Frame(win, bg=_FM_BG, padx=20, pady=16)
        frame.pack(fill=BOTH, expand=True)

        # ── Header ──────────────────────────────────────────
        hdr = tk.Frame(frame, bg=_FM_BG)
        hdr.pack(fill=X, pady=(0, 10))
        badge = tk.Frame(hdr, bg=_FM_ACCENT, padx=10, pady=8)
        badge.pack(side=LEFT, padx=(0, 12))
        tk.Label(badge, text="⚡︎", font=(UI_FONT, 16, "bold"),
                 bg=_FM_ACCENT, fg=_FM_ACCENT_FG).pack()
        title_col = tk.Frame(hdr, bg=_FM_BG)
        title_col.pack(side=LEFT)
        tk.Label(title_col, text=APP_NAME,
                 font=(UI_FONT, 14, "bold"), bg=_FM_BG, fg=_FM_TEXT).pack(anchor=W)
        tk.Label(title_col, text=tr("config.subtitle"),
                 font=(UI_FONT, 9), bg=_FM_BG, fg=_FM_MUTED).pack(anchor=W)

        # ── Pie: estado + guardar (se empaqueta antes para que siempre se vea) ──
        footer = tk.Frame(frame, bg=_FM_BG)
        footer.pack(side=BOTTOM, fill=X, pady=(10, 0))
        self.status_var = tk.StringVar()
        self.status_lbl = tk.Label(footer, textvariable=self.status_var,
                                   font=(UI_FONT, 9), wraplength=480,
                                   bg=_FM_BG, fg=_FM_MUTED)
        self.status_lbl.pack(anchor=W, pady=(0, 8))
        tb.Button(footer, text=tr("config.save_close"), bootstyle="warning",
                  width=26, command=self._save).pack()

        notebook = tb.Notebook(frame, style="Escriba.TNotebook")
        notebook.pack(fill=BOTH, expand=True)

        self._build_gemini_tab(self._tab(notebook, tr("config.tab_gemini")))
        self._build_alt_tab(self._tab(notebook, tr("config.tab_alt")))
        self._build_actions_tab(self._tab(notebook, tr("config.tab_actions")))
        self._build_general_tab(self._tab(notebook, tr("config.tab_general")))

        # Indicadores acento sobre el fondo de Escriba (no el del tema)
        style = tb.Style()
        for name in ("warning.TCheckbutton", "warning.TRadiobutton"):
            style.configure(name, background=_FM_BG, foreground=_FM_TEXT, font=(UI_FONT, 9))
            style.map(name, background=[("active", _FM_BG)])

        self.key_entry.focus_set()
        if welcome:
            self._status(tr("config.welcome"), _FM_ACCENT_TEXT)
        def _on_return(event):
            wclass = event.widget.winfo_class() if event and event.widget else ""
            if wclass not in ("TButton", "Button", "TCombobox", "Text"):
                self._save()

        win.bind("<Return>", _on_return)
        win.bind("<Escape>", lambda e: self._close())
        win.protocol("WM_DELETE_WINDOW", self._close)

        # Intentar cargar modelos en segundo plano al abrir si hay key
        if self.api_key_var.get().strip():
            threading.Thread(target=self._async_fetch_models, daemon=True).start()

    @staticmethod
    def _secret_row(parent, var: tk.StringVar, font_size: int = 11) -> tb.Entry:
        row = tk.Frame(parent, bg=_FM_BG)
        row.pack(fill=X, pady=(0, 4))
        entry = tb.Entry(row, textvariable=var, show="•",
                         font=(MONO_FONT, font_size), style="Escriba.TEntry")
        entry.pack(side=LEFT, fill=X, expand=True, ipady=4, padx=(0, 6))

        def toggle():
            showing = entry.cget("show") == ""
            entry.configure(show="•" if showing else "")
            btn.configure(text="👁" if showing else "🙈")

        btn = tb.Button(row, text="👁", style="Escriba.TButton", width=3, command=toggle)
        btn.pack(side=LEFT, ipady=2)
        return entry

    def _build_gemini_tab(self, tab):
        self._title(tab, tr("config.gemini_key"))
        self.api_key_var = tk.StringVar(value=ConfigManager.get_api_key())
        self.key_entry = self._secret_row(tab, self.api_key_var, font_size=11)

        url_label = tk.Label(tab, text=tr("config.gemini_get_key"),
                             font=(UI_FONT, 9), bg=_FM_BG, fg=_FM_MUTED, cursor="hand2")
        url_label.pack(anchor=W, pady=(0, 4))
        url_label.bind("<Button-1>", lambda e: webbrowser.open("https://aistudio.google.com/apikey"))
        self._hint(tab, tr("config.key_mac") if IS_MAC else tr("config.key_win"))

        self._title(tab, tr("config.gemini_model"))
        current_model = ConfigManager.get("model", GEMINI_DEFAULT_MODEL)
        self.model_var = tk.StringVar(value=current_model)

        model_row = tk.Frame(tab, bg=_FM_BG)
        model_row.pack(fill=X, pady=(0, 4))
        initial_models = [GEMINI_DEFAULT_MODEL] + [m for m in GEMINI_FALLBACK_MODELS if m != GEMINI_DEFAULT_MODEL]
        if current_model not in initial_models:
            initial_models.insert(0, current_model)

        self.model_cb = tb.Combobox(model_row, textvariable=self.model_var, values=initial_models,
                                    state="readonly", style="Escriba.TCombobox", font=(MONO_FONT, 10))
        self.model_cb.pack(side=LEFT, fill=X, expand=True, ipady=4, padx=(0, 8))

        self.refresh_btn = tb.Button(model_row, text=tr("config.refresh"),
                                     style="Escriba.TButton", command=self._refresh_models)
        self.refresh_btn.pack(side=LEFT, ipady=2)
        self._hint(tab, tr("config.gemini_default_hint", model=GEMINI_DEFAULT_MODEL))

    def _build_alt_tab(self, tab):
        self._hint(tab, tr("config.alt_hint"), pady=(0, 12))

        self._title(tab, tr("config.primary_provider"))
        self.provider_var = tk.StringVar(value=ConfigManager.get("provider", "gemini"))
        prov_row = tk.Frame(tab, bg=_FM_BG)
        prov_row.pack(fill=X, pady=(0, 12))
        tb.Radiobutton(prov_row, text="Google Gemini", value="gemini",
                       variable=self.provider_var, bootstyle="warning").pack(side=LEFT, padx=(0, 18))
        tb.Radiobutton(prov_row, text=tr("config.openai_compatible"), value="openai",
                       variable=self.provider_var, bootstyle="warning").pack(side=LEFT)

        self._title(tab, tr("config.base_url"))
        self.alt_url_var = tk.StringVar(value=ConfigManager.get("openai_base_url", OPENAI_DEFAULT_BASE_URL))
        tb.Entry(tab, textvariable=self.alt_url_var, font=(MONO_FONT, 10),
                 style="Escriba.TEntry").pack(fill=X, ipady=4, pady=(0, 10))

        self._title(tab, tr("config.api_key_opt"))
        self.alt_key_var = tk.StringVar(value=ConfigManager.get_openai_api_key())
        self._secret_row(tab, self.alt_key_var, font_size=10)

        self._title(tab, tr("config.model"))
        alt_row = tk.Frame(tab, bg=_FM_BG)
        alt_row.pack(fill=X, pady=(0, 10))
        self.alt_model_var = tk.StringVar(value=ConfigManager.get("openai_model", OPENAI_DEFAULT_MODEL))
        self.alt_model_cb = tb.Combobox(alt_row, textvariable=self.alt_model_var,
                                        values=[self.alt_model_var.get()],
                                        style="Escriba.TCombobox", font=(MONO_FONT, 10))
        self.alt_model_cb.pack(side=LEFT, fill=X, expand=True, ipady=3, padx=(0, 8))
        self.alt_refresh_btn = tb.Button(alt_row, text=tr("config.list"), style="Escriba.TButton",
                                         command=self._refresh_alt_models)
        self.alt_refresh_btn.pack(side=LEFT, ipady=2)

        self.fallback_var = tk.BooleanVar(value=bool(ConfigManager.get("fallback_enabled", False)))
        tb.Checkbutton(tab, text=tr("config.fallback_chk"),
                       variable=self.fallback_var,
                       bootstyle="warning").pack(anchor=W, pady=(4, 0))

    def _build_actions_tab(self, tab):
        self._edited_actions, _ = load_actions()
        self._selected_action_idx = 0 if self._edited_actions else -1
        self._actions_dirty = False

        cols = tk.Frame(tab, bg=_FM_BG)
        cols.pack(fill=BOTH, expand=True)

        left = tk.Frame(cols, bg=_FM_BG, width=180)
        left.pack(side=LEFT, fill=Y, padx=(0, 12))
        left.pack_propagate(False)

        self._act_listbox = tk.Listbox(
            left, bg=_FM_CARD, fg=_FM_TEXT, selectbackground=_FM_ACCENT,
            selectforeground=_FM_ACCENT_FG, relief="flat", highlightthickness=1,
            highlightbackground=_FM_BORDER, font=(UI_FONT, 9), exportselection=False,
        )
        self._act_listbox.pack(fill=BOTH, expand=True, pady=(0, 6))
        self._act_listbox.bind("<<ListboxSelect>>", self._on_action_select)

        lbtns = tk.Frame(left, bg=_FM_BG)
        lbtns.pack(fill=X)
        for txt, cmd in (("+", self._act_add), ("▲", lambda: self._act_move(-1)),
                         ("▼", lambda: self._act_move(1)), ("🗑", self._act_delete)):
            tb.Button(lbtns, text=txt, style="Escriba.TButton", width=2,
                      command=cmd).pack(side=LEFT, expand=True, fill=X, padx=1)

        right = tk.Frame(cols, bg=_FM_BG)
        right.pack(side=LEFT, fill=BOTH, expand=True)

        mode_labels = _mode_labels()
        self._act_label_var = tk.StringVar()
        self._act_section_var = tk.StringVar()
        self._act_shortcut_var = tk.StringVar()
        self._act_mode_var = tk.StringVar(value=mode_labels["selection"])
        self._act_temp_var = tk.StringVar()
        self._act_model_var = tk.StringVar()
        self._act_apps_var = tk.StringVar()
        self._act_auto_var = tk.BooleanVar()
        self._act_strip_md_var = tk.BooleanVar()

        self._title(right, tr("config.act_label"), pady=(0, 2))
        tb.Entry(right, textvariable=self._act_label_var, font=(UI_FONT, 9),
                 style="Escriba.TEntry").pack(fill=X, pady=(0, 6))

        meta = tk.Frame(right, bg=_FM_BG)
        meta.pack(fill=X, pady=(0, 6))
        c1 = tk.Frame(meta, bg=_FM_BG)
        c1.pack(side=LEFT, fill=X, expand=True, padx=(0, 6))
        self._title(c1, tr("config.act_section"), pady=(0, 2))
        tb.Entry(c1, textvariable=self._act_section_var, font=(UI_FONT, 9),
                 style="Escriba.TEntry", width=14).pack(fill=X)
        c2 = tk.Frame(meta, bg=_FM_BG)
        c2.pack(side=LEFT, fill=X, expand=True)
        self._title(c2, tr("config.act_shortcut"), pady=(0, 2))
        tb.Entry(c2, textvariable=self._act_shortcut_var, font=(MONO_FONT, 9),
                 style="Escriba.TEntry", width=12).pack(fill=X)

        adv = tk.Frame(right, bg=_FM_BG)
        adv.pack(fill=X, pady=(0, 6))
        a1 = tk.Frame(adv, bg=_FM_BG)
        a1.pack(side=LEFT, fill=X, expand=True, padx=(0, 6))
        self._title(a1, tr("config.act_mode"), pady=(0, 2))
        tb.Combobox(
            a1, textvariable=self._act_mode_var, values=list(mode_labels.values()),
            state="readonly", style="Escriba.TCombobox", font=(UI_FONT, 8), width=14,
        ).pack(fill=X)
        a2 = tk.Frame(adv, bg=_FM_BG)
        a2.pack(side=LEFT, padx=(0, 6))
        self._title(a2, tr("config.act_temp"), pady=(0, 2))
        tb.Entry(a2, textvariable=self._act_temp_var, font=(MONO_FONT, 8),
                 style="Escriba.TEntry", width=6).pack(fill=X)
        a3 = tk.Frame(adv, bg=_FM_BG)
        a3.pack(side=LEFT, fill=X, expand=True)
        self._title(a3, tr("config.act_model"), pady=(0, 2))
        tb.Entry(a3, textvariable=self._act_model_var, font=(MONO_FONT, 8),
                 style="Escriba.TEntry").pack(fill=X)

        self._title(right, tr("config.act_apps"), pady=(0, 2))
        tb.Entry(right, textvariable=self._act_apps_var, font=(MONO_FONT, 8),
                 style="Escriba.TEntry").pack(fill=X, pady=(0, 6))

        tb.Checkbutton(right, text=tr("config.act_auto"),
                       variable=self._act_auto_var, bootstyle="warning").pack(anchor=W, pady=(0, 3))
        tb.Checkbutton(right, text=tr("config.act_strip_md"),
                       variable=self._act_strip_md_var, bootstyle="warning").pack(anchor=W, pady=(0, 6))

        self._title(right, tr("config.act_prompt"), pady=(0, 2))
        self._act_prompt_txt = tk.Text(
            right, height=3, wrap=tk.WORD, font=(UI_FONT, 9),
            bg=_FM_CARD, fg=_FM_TEXT, insertbackground=_FM_ACCENT,
            relief="flat", highlightthickness=1, highlightbackground=_FM_BORDER, padx=6, pady=6,
        )
        self._act_prompt_txt.pack(fill=BOTH, expand=True, pady=(0, 8))

        act_btns = tk.Frame(right, bg=_FM_BG)
        act_btns.pack(fill=X)
        tb.Button(act_btns, text=tr("config.act_import"), style="Escriba.TButton",
                  command=self._import_actions).pack(side=LEFT, padx=(0, 4))
        tb.Button(act_btns, text=tr("config.act_export"), style="Escriba.TButton",
                  command=self._export_actions).pack(side=LEFT)
        tb.Button(act_btns, text=tr("config.act_save"), style="Escriba.TButton",
                  command=self._save_visual_actions).pack(side=RIGHT)

        self._refresh_actions_listbox()

    def _refresh_actions_listbox(self):
        self._act_listbox.delete(0, tk.END)
        for a in self._edited_actions:
            self._act_listbox.insert(tk.END, a["label"])
        if 0 <= self._selected_action_idx < len(self._edited_actions):
            self._act_listbox.selection_set(self._selected_action_idx)
            self._load_action_fields(self._selected_action_idx)

    def _load_action_fields(self, idx: int):
        if not (0 <= idx < len(self._edited_actions)):
            return
        a = self._edited_actions[idx]
        mode_labels = _mode_labels()
        self._act_label_var.set(a.get("label", ""))
        self._act_section_var.set(a.get("section", ""))
        self._act_shortcut_var.set(a.get("shortcut", ""))
        mode_key = a.get("mode", "selection") or "selection"
        self._act_mode_var.set(mode_labels.get(mode_key, mode_labels["selection"]))
        temp = a.get("temperature")
        self._act_temp_var.set("" if temp is None else str(temp))
        self._act_model_var.set(a.get("model", ""))
        self._act_apps_var.set(", ".join(a.get("apps", [])))
        self._act_auto_var.set(bool(a.get("auto_replace", False)))
        self._act_strip_md_var.set(bool(a.get("strip_markdown", False)))
        self._act_prompt_txt.delete("1.0", tk.END)
        self._act_prompt_txt.insert("1.0", a.get("prompt", ""))

    def _commit_current_action(self) -> bool:
        idx = self._selected_action_idx
        if not (0 <= idx < len(self._edited_actions)):
            return False
        cur = self._edited_actions[idx]
        before = dict(cur)

        cur["label"] = self._act_label_var.get().strip() or cur["label"]
        cur["section"] = self._act_section_var.get().strip() or tr("actions.default_section")
        cur["shortcut"] = self._act_shortcut_var.get().strip()
        if self._act_auto_var.get():
            cur["auto_replace"] = True
        else:
            cur.pop("auto_replace", None)
        if self._act_strip_md_var.get():
            cur["strip_markdown"] = True
        else:
            cur.pop("strip_markdown", None)
        cur["prompt"] = self._act_prompt_txt.get("1.0", "end-1c").strip() or cur["prompt"]

        label_to_mode = {v: k for k, v in _mode_labels().items()}
        mode = label_to_mode.get(self._act_mode_var.get(), "selection")
        if mode == "selection":
            cur.pop("mode", None)
        else:
            cur["mode"] = mode

        raw_temp = self._act_temp_var.get().strip()
        if raw_temp:
            try:
                cur["temperature"] = round(float(raw_temp), 2)
            except ValueError:
                cur["temperature"] = raw_temp
        else:
            cur.pop("temperature", None)

        model = self._act_model_var.get().strip()
        if model:
            cur["model"] = model
        else:
            cur.pop("model", None)

        apps = [p.strip().lower() for p in self._act_apps_var.get().split(",") if p.strip()]
        if apps:
            cur["apps"] = apps
        else:
            cur.pop("apps", None)

        changed = cur != before
        if changed:
            self._actions_dirty = True
        return changed

    def _on_action_select(self, event):
        sel = self._act_listbox.curselection()
        if not sel:
            return
        self._commit_current_action()
        self._selected_action_idx = sel[0]
        self._load_action_fields(self._selected_action_idx)

    def _act_add(self):
        self._commit_current_action()
        self._edited_actions.append({
            "label": tr("config.act_new_label"),
            "prompt": tr("config.act_new_prompt"),
            "section": tr("actions.custom_section"),
            "bootstyle": "info-outline",
            "shortcut": "",
            "auto_replace": False,
        })
        self._actions_dirty = True
        self._selected_action_idx = len(self._edited_actions) - 1
        self._refresh_actions_listbox()

    def _act_move(self, delta: int):
        idx = self._selected_action_idx
        new_idx = idx + delta
        if not (0 <= idx < len(self._edited_actions) and 0 <= new_idx < len(self._edited_actions)):
            return
        self._commit_current_action()
        self._edited_actions[idx], self._edited_actions[new_idx] = (
            self._edited_actions[new_idx], self._edited_actions[idx]
        )
        self._actions_dirty = True
        self._selected_action_idx = new_idx
        self._refresh_actions_listbox()

    def _act_delete(self):
        if len(self._edited_actions) <= 1:
            self._status(tr("config.act_min_one"), _WARN)
            return
        idx = self._selected_action_idx
        if 0 <= idx < len(self._edited_actions):
            self._edited_actions.pop(idx)
            self._actions_dirty = True
            self._selected_action_idx = min(idx, len(self._edited_actions) - 1)
            self._refresh_actions_listbox()

    def _import_actions(self):
        path = filedialog.askopenfilename(
            parent=self.window,
            title=tr("config.act_import_title"),
            filetypes=[("JSON", "*.json"), (tr("config.all_files"), "*.*")],
        )
        if not path:
            return
        try:
            imported, warnings = import_actions(path)
            self._edited_actions = imported
            self._selected_action_idx = 0
            self._actions_dirty = True
            self._refresh_actions_listbox()
            msg = tr("config.act_imported", count=len(imported))
            self._status(msg if not warnings else f"⚠️ {msg} ({warnings[0]})",
                         _WARN if warnings else _FM_ACCENT_TEXT)
        except Exception as e:
            self._status(tr("config.act_import_err", error=e), _FM_DANGER)

    def _export_actions(self):
        self._commit_current_action()
        path = filedialog.asksaveasfilename(
            parent=self.window,
            title=tr("config.act_export_title"),
            defaultextension=".json",
            initialfile="escriba-acciones.json",
            filetypes=[("JSON", "*.json")],
        )
        if not path:
            return
        try:
            export_actions(path, self._edited_actions)
            self._status(tr("config.act_exported", file=os.path.basename(path)), _FM_ACCENT_TEXT)
        except Exception as e:
            self._status(tr("config.act_export_err", error=e), _FM_DANGER)

    def _save_visual_actions(self):
        self._commit_current_action()
        try:
            warnings = save_actions(self._edited_actions)
            self._edited_actions, _ = load_actions()
            self._actions_dirty = False
            self._refresh_actions_listbox()
            if warnings:
                self._status(tr("config.act_saved_warn", warning=warnings[0]), _WARN)
            else:
                self._status(tr("config.act_saved"), _FM_ACCENT_TEXT)
        except Exception as e:
            self._status(tr("config.act_save_err", error=e), _FM_DANGER)

    def _build_general_tab(self, tab):
        lang_row = tk.Frame(tab, bg=_FM_BG)
        lang_row.pack(fill=X, pady=(0, 8))
        tk.Label(lang_row, text=tr("config.language"), width=18, anchor=W,
                 font=(UI_FONT, 10, "bold"), bg=_FM_BG, fg=_FM_TEXT).pack(side=LEFT)
        current_lang = ConfigManager.get_language()
        self.language_var = tk.StringVar(value=LANGUAGE_LABELS.get(current_lang, LANGUAGE_LABELS["es"]))
        tb.Combobox(
            lang_row,
            textvariable=self.language_var,
            values=[LANGUAGE_LABELS[k] for k in SUPPORTED_LANGUAGES],
            state="readonly",
            style="Escriba.TCombobox",
            font=(UI_FONT, 9),
            width=18,
        ).pack(side=LEFT)

        hotkey_row = tk.Frame(tab, bg=_FM_BG)
        hotkey_row.pack(fill=X, pady=(0, 8))
        tk.Label(hotkey_row, text=tr("config.hotkey"), width=18, anchor=W,
                 font=(UI_FONT, 10, "bold"), bg=_FM_BG, fg=_FM_TEXT).pack(side=LEFT)
        current_hk = ConfigManager.get("hotkey") or DEFAULT_HOTKEY
        self.hotkey_var = tk.StringVar(value=current_hk)
        presets = list(HOTKEY_PRESETS)
        if current_hk not in presets:
            presets.insert(0, current_hk)
        tb.Combobox(hotkey_row, textvariable=self.hotkey_var, values=presets,
                    style="Escriba.TCombobox", font=(MONO_FONT, 9), width=18).pack(side=LEFT)

        repeat_row = tk.Frame(tab, bg=_FM_BG)
        repeat_row.pack(fill=X, pady=(0, 8))
        tk.Label(repeat_row, text=tr("config.repeat_hotkey"), width=18, anchor=W,
                 font=(UI_FONT, 9), bg=_FM_BG, fg=_FM_MUTED).pack(side=LEFT)
        current_rep = ConfigManager.get("repeat_hotkey", DEFAULT_REPEAT_HOTKEY) or ""
        self.repeat_hotkey_var = tk.StringVar(value=current_rep)
        rep_presets = list(REPEAT_HOTKEY_PRESETS)
        if current_rep not in rep_presets:
            rep_presets.insert(0, current_rep)
        tb.Combobox(repeat_row, textvariable=self.repeat_hotkey_var, values=rep_presets,
                    style="Escriba.TCombobox", font=(MONO_FONT, 9), width=18).pack(side=LEFT)

        launcher_row = tk.Frame(tab, bg=_FM_BG)
        launcher_row.pack(fill=X, pady=(0, 10))
        tk.Label(launcher_row, text=tr("config.launcher_hotkey"), width=18, anchor=W,
                 font=(UI_FONT, 9), bg=_FM_BG, fg=_FM_MUTED).pack(side=LEFT)
        current_lhk = ConfigManager.get("launcher_hotkey", DEFAULT_LAUNCHER_HOTKEY)
        if current_lhk is None:
            current_lhk = DEFAULT_LAUNCHER_HOTKEY
        current_lhk = str(current_lhk).strip()
        self.launcher_hotkey_var = tk.StringVar(value=current_lhk)
        lhk_presets = list(LAUNCHER_HOTKEY_PRESETS)
        if current_lhk not in lhk_presets:
            lhk_presets.insert(0, current_lhk)
        tb.Combobox(launcher_row, textvariable=self.launcher_hotkey_var, values=lhk_presets,
                    style="Escriba.TCombobox", font=(MONO_FONT, 9), width=18).pack(side=LEFT)
        tb.Button(
            launcher_row, text=tr("config.launcher_custom_btn"), style="Escriba.TButton",
            command=self._open_custom_apps_dialog,
        ).pack(side=LEFT, padx=(8, 0), ipady=1)
        tb.Button(
            launcher_row, text=tr("config.launcher_folders_btn"), style="Escriba.TButton",
            command=self._open_folders_dialog,
        ).pack(side=LEFT, padx=(6, 0), ipady=1)

        capture_row = tk.Frame(tab, bg=_FM_BG)
        capture_row.pack(fill=X, pady=(0, 8))
        tk.Label(capture_row, text=tr("config.capture_hotkey"), width=18, anchor=W,
                 font=(UI_FONT, 9), bg=_FM_BG, fg=_FM_MUTED).pack(side=LEFT)
        current_chk = ConfigManager.get("capture_hotkey", DEFAULT_CAPTURE_HOTKEY)
        if current_chk is None:
            current_chk = DEFAULT_CAPTURE_HOTKEY
        current_chk = str(current_chk).strip()
        self.capture_hotkey_var = tk.StringVar(value=current_chk)
        chk_presets = list(CAPTURE_HOTKEY_PRESETS)
        if current_chk not in chk_presets:
            chk_presets.insert(0, current_chk)
        tb.Combobox(capture_row, textvariable=self.capture_hotkey_var, values=chk_presets,
                    style="Escriba.TCombobox", font=(MONO_FONT, 9), width=18).pack(side=LEFT)

        cap_after_row = tk.Frame(tab, bg=_FM_BG)
        cap_after_row.pack(fill=X, pady=(0, 10))
        tk.Label(cap_after_row, text=tr("config.capture_after"), width=18, anchor=W,
                 font=(UI_FONT, 9), bg=_FM_BG, fg=_FM_MUTED).pack(side=LEFT)
        self._capture_after_map = [
            ("menu", tr("config.capture_after_menu")),
            ("copy", tr("config.capture_after_copy")),
            ("editor", tr("config.capture_after_editor")),
        ]
        cur_after = str(ConfigManager.get("capture_after_action", DEFAULT_CAPTURE_ACTION) or "menu")
        cur_after_lbl = dict(self._capture_after_map).get(cur_after, self._capture_after_map[0][1])
        self.capture_after_var = tk.StringVar(value=cur_after_lbl)
        tb.Combobox(
            cap_after_row,
            textvariable=self.capture_after_var,
            values=[lbl for _, lbl in self._capture_after_map],
            state="readonly",
            style="Escriba.TCombobox",
            font=(UI_FONT, 9),
            width=32,
        ).pack(side=LEFT)

        self.streaming_var = tk.BooleanVar(value=bool(ConfigManager.get("streaming", True)))
        tb.Checkbutton(tab, text=tr("config.streaming"),
                       variable=self.streaming_var,
                       bootstyle="warning").pack(anchor=W, pady=(0, 8))

        self.rich_paste_var = tk.BooleanVar(value=bool(ConfigManager.get("rich_paste", False)))
        tb.Checkbutton(tab, text=tr("config.rich_paste"),
                       variable=self.rich_paste_var,
                       bootstyle="warning").pack(anchor=W, pady=(0, 8))

        self.persist_history_var = tk.BooleanVar(value=bool(ConfigManager.get("persist_history", True)))
        tb.Checkbutton(tab, text=tr("config.persist_history"),
                       variable=self.persist_history_var,
                       bootstyle="warning").pack(anchor=W, pady=(0, 8))

        self.autostart_var = tk.BooleanVar(value=StartupManager.is_enabled())
        tb.Checkbutton(tab, text=tr("config.autostart"),
                       variable=self.autostart_var,
                       bootstyle="warning").pack(anchor=W, pady=(0, 8))

        self.auto_update_var = tk.BooleanVar(value=bool(ConfigManager.get("auto_update_check", True)))
        tb.Checkbutton(tab, text=tr("config.auto_update"),
                       variable=self.auto_update_var,
                       bootstyle="warning").pack(anchor=W, pady=(0, 10))

        upd_row = tk.Frame(tab, bg=_FM_BG)
        upd_row.pack(fill=X, pady=(0, 12))
        tk.Label(upd_row, text=tr("config.current_version", version=APP_VERSION),
                 font=(UI_FONT, 9), bg=_FM_BG, fg=_FM_MUTED).pack(side=LEFT)
        self.check_update_btn = tb.Button(
            upd_row, text=tr("config.check_updates"), style="Escriba.TButton",
            command=self._check_updates,
        )
        self.check_update_btn.pack(side=RIGHT, ipady=2)

        tk.Frame(tab, bg=_FM_SEP, height=1).pack(fill=X, pady=(0, 10))
        self._title(tab, tr("config.menu_actions"))
        self._hint(tab, tr("config.menu_actions_hint"), pady=(0, 8))
        act_row = tk.Frame(tab, bg=_FM_BG)
        act_row.pack(fill=X)
        tb.Button(act_row, text=tr("config.open_actions"), style="Escriba.TButton",
                  command=self._edit_actions).pack(side=LEFT, expand=True, fill=X, padx=(0, 6), ipady=3)
        tb.Button(act_row, text=tr("config.reset_actions"), style="Escriba.TButton",
                  command=self._reset_actions).pack(side=LEFT, expand=True, fill=X, ipady=3)

    # ── Estado ──────────────────────────────────────────────
    def _status(self, text: str, color: str = _FM_MUTED):
        self.status_var.set(text)
        self.status_lbl.configure(fg=color)

    def _alive(self) -> bool:
        return bool(self.window and self.window.winfo_exists())

    # ── Modelos de Gemini ───────────────────────────────────
    def _async_fetch_models(self):
        key = self.api_key_var.get().strip()
        models = GeminiClient.fetch_available_models(key)
        if self._alive():
            self.app.schedule(self._update_model_combobox, models)

    def _refresh_models(self):
        key = self.api_key_var.get().strip()
        if not key:
            self._status(tr("config.need_gemini_key"), _WARN)
            return
        self._status(tr("config.fetching_models"))
        self.refresh_btn.configure(state="disabled")

        def task():
            models, err = GeminiClient.fetch_models_with_status(key)
            self.app.schedule(self._on_models_refreshed, models, err)

        threading.Thread(target=task, daemon=True).start()

    def _on_models_refreshed(self, models: list[str], error: str | None = None):
        if not self._alive():
            return
        self.refresh_btn.configure(state="normal")
        self._update_model_combobox(models)
        if error:
            self._status(tr("config.models_err", error=error), _WARN)
        else:
            self._status(tr("config.models_ok", count=len(models)), _FM_ACCENT_TEXT)

    def _update_model_combobox(self, models: list[str]):
        if not self._alive():
            return
        self.model_cb["values"] = models
        if self.model_var.get() not in models:
            self.model_var.set(models[0] if models else GEMINI_DEFAULT_MODEL)

    # ── Modelos del proveedor alternativo ───────────────────
    def _refresh_alt_models(self):
        base = self.alt_url_var.get().strip()
        key = self.alt_key_var.get().strip()
        if not base:
            self._status(tr("config.need_alt_url"), _WARN)
            return
        self._status(tr("config.fetching_alt_models", base=base))
        self.alt_refresh_btn.configure(state="disabled")

        def task():
            models = OpenAICompatibleClient.fetch_available_models(base, key)
            self.app.schedule(self._on_alt_models, models)

        threading.Thread(target=task, daemon=True).start()

    def _on_alt_models(self, models: list[str]):
        if not self._alive():
            return
        self.alt_refresh_btn.configure(state="normal")
        if not models:
            self._status(tr("config.alt_models_err"), _WARN)
            return
        self.alt_model_cb["values"] = models
        if self.alt_model_var.get() not in models:
            self.alt_model_var.set(models[0])
        self._status(tr("config.alt_models_ok", count=len(models)), _FM_ACCENT_TEXT)

    # ── Acciones ────────────────────────────────────────────
    def _edit_actions(self):
        try:
            path = write_defaults()
            open_in_editor(path)
            self._status(tr("config.editing_actions", path=path), _FM_ACCENT_TEXT)
        except Exception as e:
            self._status(tr("config.open_actions_err", error=e), _FM_DANGER)

    def _reset_actions(self):
        if not messagebox.askyesno(
            APP_NAME, tr("config.reset_confirm"), parent=self.window):
            return
        try:
            write_defaults(overwrite=True)
            self._edited_actions, _ = load_actions()
            self._actions_dirty = False
            self._selected_action_idx = 0 if self._edited_actions else -1
            self._refresh_actions_listbox()
            self._status(tr("config.reset_ok"), _FM_ACCENT_TEXT)
        except Exception as e:
            self._status(tr("config.reset_err", error=e), _FM_DANGER)

    # ── Programas portables / personalizados del lanzador ───
    def _open_custom_apps_dialog(self):
        dlg = tb.Toplevel(self.window or self.app.root)
        dlg.title(tr("launcher.custom_title", app=APP_NAME))
        dlg.resizable(False, False)
        dlg.attributes("-topmost", True)
        apply_dark_style(dlg)
        center_window(dlg, 520, 500)

        frame = tk.Frame(dlg, bg=_FM_BG, padx=18, pady=14)
        frame.pack(fill=BOTH, expand=True)

        tk.Label(
            frame, text=tr("launcher.custom_hint"), font=(UI_FONT, 8),
            bg=_FM_BG, fg=_FM_MUTED, wraplength=scaled(dlg, 470), justify=LEFT,
        ).pack(anchor=W, pady=(0, 10))

        raw = ConfigManager.get("launcher_custom_apps", []) or []
        items: list[dict] = [dict(a) for a in raw if isinstance(a, dict) and a.get("name") and a.get("target")]

        list_frame = tk.Frame(frame, bg=_FM_BG)
        listbox = tk.Listbox(
            list_frame, height=5, bg=_FM_CARD, fg=_FM_TEXT, selectbackground=_FM_ACCENT,
            selectforeground=_FM_ACCENT_FG, font=(UI_FONT, 9), relief="flat",
            highlightthickness=1, highlightbackground=_FM_BORDER, activestyle="none",
        )
        listbox.pack(side=LEFT, fill=BOTH, expand=True)
        sb = tb.Scrollbar(list_frame, orient="vertical", command=listbox.yview,
                          style="Escriba.Vertical.TScrollbar")
        sb.pack(side=RIGHT, fill=Y)
        listbox.configure(yscrollcommand=sb.set)

        name_var = tk.StringVar()
        path_var = tk.StringVar()
        args_var = tk.StringVar()
        status_var = tk.StringVar()

        def _refresh_list():
            listbox.delete(0, tk.END)
            for it in items:
                listbox.insert(tk.END, f"◆  {it['name']}  —  {it['target']}")

        def _persist():
            ConfigManager.set("launcher_custom_apps", items)

        def _browse():
            ftypes = [
                (tr("launcher.custom_executables"), "*.exe *.bat *.cmd *.lnk *.app"),
                (tr("config.all_files"), "*.*"),
            ]
            chosen = filedialog.askopenfilename(
                parent=dlg,
                title=tr("launcher.custom_browse_title"),
                filetypes=ftypes,
            )
            if not chosen:
                return
            path_var.set(chosen)
            if not name_var.get().strip():
                stem = os.path.splitext(os.path.basename(chosen))[0]
                name_var.set(stem)

        def _add():
            name = name_var.get().strip()
            target = path_var.get().strip().strip('"')
            args = args_var.get().strip()
            if not name or not target:
                status_var.set(tr("launcher.custom_need_fields"))
                return
            entry = {"name": name, "target": target}
            if args:
                entry["args"] = args
            items[:] = [it for it in items if it["name"].lower() != name.lower()]
            items.append(entry)
            _persist()
            _refresh_list()
            name_var.set("")
            path_var.set("")
            args_var.set("")
            status_var.set(tr("launcher.custom_added", name=name))

        def _remove():
            sel = listbox.curselection()
            if not sel:
                return
            idx = sel[0]
            if 0 <= idx < len(items):
                items.pop(idx)
                _persist()
                _refresh_list()
                status_var.set(tr("launcher.custom_removed"))

        btns = tk.Frame(frame, bg=_FM_BG)
        btns.pack(side=BOTTOM, fill=X)
        tb.Button(btns, text=tr("launcher.custom_remove"), style="Escriba.TButton",
                  command=_remove).pack(side=LEFT)
        tb.Button(btns, text=tr("common.close"), style="Escriba.TButton",
                  command=dlg.destroy).pack(side=RIGHT, padx=(6, 0))
        tb.Button(btns, text=tr("launcher.custom_add"), bootstyle="warning",
                  command=_add).pack(side=RIGHT)

        tk.Label(frame, textvariable=status_var, font=(UI_FONT, 8),
                 bg=_FM_BG, fg=_FM_ACCENT_TEXT).pack(side=BOTTOM, anchor=W, pady=(0, 6))

        form = tk.Frame(frame, bg=_FM_BG)
        form.pack(side=BOTTOM, fill=X, pady=(0, 8))

        tk.Label(form, text=tr("launcher.custom_name"), font=(UI_FONT, 8, "bold"),
                 bg=_FM_BG, fg=_FM_TEXT).pack(anchor=W)
        tb.Entry(form, textvariable=name_var, font=(UI_FONT, 9),
                 style="Escriba.TEntry").pack(fill=X, ipady=2, pady=(2, 6))

        tk.Label(form, text=tr("launcher.custom_path"), font=(UI_FONT, 8, "bold"),
                 bg=_FM_BG, fg=_FM_TEXT).pack(anchor=W)
        path_row = tk.Frame(form, bg=_FM_BG)
        path_row.pack(fill=X, pady=(2, 6))
        tb.Entry(path_row, textvariable=path_var, font=(MONO_FONT, 9),
                 style="Escriba.TEntry").pack(side=LEFT, fill=X, expand=True, ipady=2, padx=(0, 6))
        tb.Button(path_row, text=tr("launcher.custom_browse"), style="Escriba.TButton",
                  command=_browse).pack(side=RIGHT, ipady=1)

        tk.Label(form, text=tr("launcher.custom_args"), font=(UI_FONT, 8, "bold"),
                 bg=_FM_BG, fg=_FM_MUTED).pack(anchor=W)
        tb.Entry(form, textvariable=args_var, font=(MONO_FONT, 9),
                 style="Escriba.TEntry").pack(fill=X, ipady=2, pady=(2, 6))

        list_frame.pack(fill=BOTH, expand=True, pady=(0, 10))

        _refresh_list()
        dlg.bind("<Escape>", lambda e: dlg.destroy())
        dlg.grab_set()

    # ── Carpetas favoritas del lanzador ─────────────────────
    def _open_folders_dialog(self):
        dlg = tb.Toplevel(self.window or self.app.root)
        dlg.title(tr("launcher.folder_title", app=APP_NAME))
        dlg.resizable(False, False)
        dlg.attributes("-topmost", True)
        apply_dark_style(dlg)
        center_window(dlg, 560, 580)

        frame = tk.Frame(dlg, bg=_FM_BG, padx=18, pady=14)
        frame.pack(fill=BOTH, expand=True)

        tk.Label(
            frame, text=tr("launcher.folder_hint"), font=(UI_FONT, 8),
            bg=_FM_BG, fg=_FM_MUTED, wraplength=scaled(dlg, 510), justify=LEFT,
        ).pack(anchor=W, pady=(0, 10))

        mode_options = [
            ("explorer", tr("launcher.folder_opt_explorer")),
            ("terminal", tr("launcher.folder_opt_terminal")),
            ("vscode", tr("launcher.folder_opt_vscode")),
            ("zed", tr("launcher.folder_opt_zed")),
            ("custom", tr("launcher.folder_opt_custom")),
        ]
        editor_options = [
            ("vscode", tr("launcher.folder_opt_vscode")),
            ("zed", tr("launcher.folder_opt_zed")),
            ("custom", tr("launcher.folder_opt_custom")),
        ]
        id_to_lbl = dict(mode_options)
        lbl_to_id = {v: k for k, v in mode_options}

        raw = ConfigManager.get("launcher_folders", []) or []
        items: list[dict] = [
            dict(f) for f in raw if isinstance(f, dict) and f.get("name") and f.get("path")
        ]

        list_frame = tk.Frame(frame, bg=_FM_BG)
        listbox = tk.Listbox(
            list_frame, height=5, bg=_FM_CARD, fg=_FM_TEXT, selectbackground=_FM_ACCENT,
            selectforeground=_FM_ACCENT_FG, font=(UI_FONT, 9), relief="flat",
            highlightthickness=1, highlightbackground=_FM_BORDER, activestyle="none",
        )
        listbox.pack(side=LEFT, fill=BOTH, expand=True)
        sb = tb.Scrollbar(list_frame, orient="vertical", command=listbox.yview,
                          style="Escriba.Vertical.TScrollbar")
        sb.pack(side=RIGHT, fill=Y)
        listbox.configure(yscrollcommand=sb.set)

        name_var = tk.StringVar()
        path_var = tk.StringVar()
        open_with_var = tk.StringVar(value=id_to_lbl["explorer"])
        cur_editor = str(ConfigManager.get("launcher_folder_editor", "vscode") or "vscode")
        editor_var = tk.StringVar(value=id_to_lbl.get(cur_editor, id_to_lbl["vscode"]))
        custom_editor_var = tk.StringVar(
            value=str(ConfigManager.get("launcher_folder_custom_editor", "") or "")
        )
        status_var = tk.StringVar()

        def _refresh_list():
            listbox.delete(0, tk.END)
            for it in items:
                m_lbl = id_to_lbl.get(it.get("open_with", "explorer"), id_to_lbl["explorer"])
                listbox.insert(tk.END, f"▣  {it['name']}  [{m_lbl}]  —  {it['path']}")

        def _persist():
            ConfigManager.set("launcher_folders", items)
            ConfigManager.set("launcher_folder_editor", lbl_to_id.get(editor_var.get(), "vscode"))
            ConfigManager.set("launcher_folder_custom_editor", custom_editor_var.get().strip())

        def _browse_folder():
            chosen = filedialog.askdirectory(
                parent=dlg,
                title=tr("launcher.folder_browse_title"),
            )
            if not chosen:
                return
            path_var.set(os.path.normpath(chosen))
            if not name_var.get().strip():
                base = os.path.basename(os.path.normpath(chosen))
                if base:
                    name_var.set(base)

        def _browse_editor():
            ftypes = [
                (tr("launcher.custom_executables"), "*.exe *.bat *.cmd *.lnk *.app"),
                (tr("config.all_files"), "*.*"),
            ]
            chosen = filedialog.askopenfilename(
                parent=dlg,
                title=tr("launcher.custom_browse_title"),
                filetypes=ftypes,
            )
            if chosen:
                custom_editor_var.set(chosen)
                _persist()

        def _add():
            name = name_var.get().strip()
            path = path_var.get().strip().strip('"')
            if not name or not path:
                status_var.set(tr("launcher.folder_need_fields"))
                return
            mode_id = lbl_to_id.get(open_with_var.get(), "explorer")
            entry = {"name": name, "path": path, "open_with": mode_id}
            if mode_id == "custom" and custom_editor_var.get().strip():
                entry["custom_cmd"] = custom_editor_var.get().strip()
            items[:] = [it for it in items if it["name"].lower() != name.lower()]
            items.append(entry)
            _persist()
            _refresh_list()
            name_var.set("")
            path_var.set("")
            status_var.set(tr("launcher.folder_added", name=name))

        def _remove():
            sel = listbox.curselection()
            if not sel:
                return
            idx = sel[0]
            if 0 <= idx < len(items):
                items.pop(idx)
                _persist()
                _refresh_list()
                status_var.set(tr("launcher.folder_removed"))

        def _close():
            _persist()
            dlg.destroy()

        btns = tk.Frame(frame, bg=_FM_BG)
        btns.pack(side=BOTTOM, fill=X)
        tb.Button(btns, text=tr("launcher.custom_remove"), style="Escriba.TButton",
                  command=_remove).pack(side=LEFT)
        tb.Button(btns, text=tr("common.close"), style="Escriba.TButton",
                  command=_close).pack(side=RIGHT, padx=(6, 0))
        tb.Button(btns, text=tr("launcher.custom_add"), bootstyle="warning",
                  command=_add).pack(side=RIGHT)

        tk.Label(frame, textvariable=status_var, font=(UI_FONT, 8),
                 bg=_FM_BG, fg=_FM_ACCENT_TEXT).pack(side=BOTTOM, anchor=W, pady=(0, 6))

        form = tk.Frame(frame, bg=_FM_BG)
        form.pack(side=BOTTOM, fill=X, pady=(0, 8))

        tk.Label(form, text=tr("launcher.folder_name"), font=(UI_FONT, 8, "bold"),
                 bg=_FM_BG, fg=_FM_TEXT).pack(anchor=W)
        tb.Entry(form, textvariable=name_var, font=(UI_FONT, 9),
                 style="Escriba.TEntry").pack(fill=X, ipady=2, pady=(2, 6))

        tk.Label(form, text=tr("launcher.folder_path"), font=(UI_FONT, 8, "bold"),
                 bg=_FM_BG, fg=_FM_TEXT).pack(anchor=W)
        path_row = tk.Frame(form, bg=_FM_BG)
        path_row.pack(fill=X, pady=(2, 6))
        tb.Entry(path_row, textvariable=path_var, font=(MONO_FONT, 9),
                 style="Escriba.TEntry").pack(side=LEFT, fill=X, expand=True, ipady=2, padx=(0, 6))
        tb.Button(path_row, text=tr("launcher.custom_browse"), style="Escriba.TButton",
                  command=_browse_folder).pack(side=RIGHT, ipady=1)

        opts_row = tk.Frame(form, bg=_FM_BG)
        opts_row.pack(fill=X, pady=(2, 6))
        left_col = tk.Frame(opts_row, bg=_FM_BG)
        left_col.pack(side=LEFT, fill=X, expand=True, padx=(0, 8))
        tk.Label(left_col, text=tr("launcher.folder_open_with"), font=(UI_FONT, 8, "bold"),
                 bg=_FM_BG, fg=_FM_TEXT).pack(anchor=W)
        tb.Combobox(
            left_col, textvariable=open_with_var,
            values=[lbl for _, lbl in mode_options],
            state="readonly", style="Escriba.TCombobox", font=(UI_FONT, 9),
        ).pack(fill=X, pady=(2, 0))

        right_col = tk.Frame(opts_row, bg=_FM_BG)
        right_col.pack(side=RIGHT, fill=X, expand=True)
        tk.Label(right_col, text=tr("launcher.folder_editor_label"), font=(UI_FONT, 8, "bold"),
                 bg=_FM_BG, fg=_FM_TEXT).pack(anchor=W)
        ed_combo = tb.Combobox(
            right_col, textvariable=editor_var,
            values=[lbl for _, lbl in editor_options],
            state="readonly", style="Escriba.TCombobox", font=(UI_FONT, 9),
        )
        ed_combo.pack(fill=X, pady=(2, 0))
        ed_combo.bind("<<ComboboxSelected>>", lambda e: _persist())

        tk.Label(form, text=tr("launcher.folder_custom_editor"), font=(UI_FONT, 8, "bold"),
                 bg=_FM_BG, fg=_FM_MUTED).pack(anchor=W)
        ed_row = tk.Frame(form, bg=_FM_BG)
        ed_row.pack(fill=X, pady=(2, 4))
        tb.Entry(ed_row, textvariable=custom_editor_var, font=(MONO_FONT, 9),
                 style="Escriba.TEntry").pack(side=LEFT, fill=X, expand=True, ipady=2, padx=(0, 6))
        tb.Button(ed_row, text=tr("launcher.custom_browse"), style="Escriba.TButton",
                  command=_browse_editor).pack(side=RIGHT, ipady=1)

        list_frame.pack(fill=BOTH, expand=True, pady=(0, 10))

        _refresh_list()
        dlg.bind("<Escape>", lambda e: _close())
        dlg.protocol("WM_DELETE_WINDOW", _close)
        dlg.grab_set()

    # ── Actualizaciones ─────────────────────────────────────
    def _check_updates(self):
        self._status(tr("config.checking_updates"))
        self.check_update_btn.configure(state="disabled")

        def task():
            info, err = check_for_update()
            self.app.schedule(self._on_manual_update_check, info, err)

        threading.Thread(target=task, daemon=True).start()

    def _on_manual_update_check(self, info, error: str | None = None):
        if not self._alive():
            return
        self.check_update_btn.configure(state="normal")
        if error:
            self._status(tr("config.updates_err", error=error), _WARN)
        elif info:
            self._status(tr("config.updates_new", version=info.version), _FM_ACCENT_TEXT)
            if hasattr(self.app, "_notify_update"):
                self.app._notify_update(info)
        else:
            self._status(tr("config.updates_ok", version=APP_VERSION), _FM_ACCENT_TEXT)

    # ── Guardar ─────────────────────────────────────────────
    def _save(self):
        provider = self.provider_var.get()
        alt_url = self.alt_url_var.get().strip().rstrip("/")
        alt_model = self.alt_model_var.get().strip()
        gemini_key = self.api_key_var.get().strip()

        if provider == "openai" and not (alt_url and alt_model):
            self._status(tr("config.need_alt_fields"), _WARN)
            return
        note = ""
        if provider == "gemini" and not gemini_key and not self.fallback_var.get():
            note = tr("config.no_gemini_warn")

        if self._commit_current_action() or self._actions_dirty:
            try:
                warnings = save_actions(self._edited_actions)
                self._edited_actions, _ = load_actions()
                self._actions_dirty = False
                if self._alive():
                    self._refresh_actions_listbox()
                if warnings:
                    note += tr("config.actions_warn", warning=warnings[0])
            except Exception as e:
                self._status(tr("config.act_save_err", error=e), _FM_DANGER)
                return

        prev_lang = ConfigManager.get_language()
        new_lang = _LABEL_TO_LANG.get(self.language_var.get(), prev_lang)
        ConfigManager.set_language(new_lang)
        if new_lang != prev_lang and hasattr(self.app, "on_language_changed"):
            self.app.on_language_changed()

        prev_hotkey = ConfigManager.get("hotkey") or DEFAULT_HOTKEY
        new_hotkey = self.hotkey_var.get().strip() or DEFAULT_HOTKEY
        prev_repeat = ConfigManager.get("repeat_hotkey", DEFAULT_REPEAT_HOTKEY) or ""
        new_repeat = self.repeat_hotkey_var.get().strip()
        if new_repeat and new_repeat.lower() == new_hotkey.lower():
            new_repeat = ""
            note += tr("config.repeat_conflict")
        prev_launcher = ConfigManager.get("launcher_hotkey", DEFAULT_LAUNCHER_HOTKEY)
        if prev_launcher is None:
            prev_launcher = DEFAULT_LAUNCHER_HOTKEY
        prev_launcher = str(prev_launcher).strip()
        new_launcher = self.launcher_hotkey_var.get().strip()
        if new_launcher and new_launcher.lower() in {new_hotkey.lower(), new_repeat.lower()}:
            new_launcher = ""
            note += tr("config.launcher_conflict")
        prev_capture = ConfigManager.get("capture_hotkey", DEFAULT_CAPTURE_HOTKEY)
        if prev_capture is None:
            prev_capture = DEFAULT_CAPTURE_HOTKEY
        prev_capture = str(prev_capture).strip()
        new_capture = self.capture_hotkey_var.get().strip()
        if new_capture and new_capture.lower() in {
            new_hotkey.lower(), new_repeat.lower(), new_launcher.lower()
        }:
            new_capture = ""
            note += tr("config.capture_conflict")
        after_lbl_to_id = {lbl: cid for cid, lbl in self._capture_after_map}
        new_capture_after = after_lbl_to_id.get(self.capture_after_var.get(), DEFAULT_CAPTURE_ACTION)

        ConfigManager.set_api_key(gemini_key)
        ConfigManager.set("model", self.model_var.get().strip() or GEMINI_DEFAULT_MODEL)
        ConfigManager.set("provider", provider)
        ConfigManager.set("openai_base_url", alt_url)
        ConfigManager.set("openai_model", alt_model)
        ConfigManager.set_openai_api_key(self.alt_key_var.get().strip())
        ConfigManager.set("fallback_enabled", bool(self.fallback_var.get()))
        ConfigManager.set("streaming", bool(self.streaming_var.get()))
        ConfigManager.set("rich_paste", bool(self.rich_paste_var.get()))
        persist_hist = bool(self.persist_history_var.get())
        ConfigManager.set("persist_history", persist_hist)
        if hasattr(self.app, "history") and hasattr(self.app.history, "set_storage_path"):
            self.app.history.set_storage_path(HISTORY_FILE if persist_hist else None, clear_disk=not persist_hist)
        ConfigManager.set("auto_update_check", bool(self.auto_update_var.get()))
        ConfigManager.set("hotkey", new_hotkey)
        ConfigManager.set("repeat_hotkey", new_repeat)
        ConfigManager.set("launcher_hotkey", new_launcher)
        ConfigManager.set("capture_hotkey", new_capture)
        ConfigManager.set("capture_after_action", new_capture_after)
        if (
            new_hotkey != prev_hotkey
            or new_repeat != prev_repeat
            or new_launcher != prev_launcher
            or new_capture != prev_capture
        ) and hasattr(self.app, "reload_hotkey"):
            self.app.reload_hotkey(new_hotkey, new_repeat, new_launcher, new_capture)

        try:
            if self.autostart_var.get():
                StartupManager.enable()
            else:
                StartupManager.disable()
            ConfigManager.set("autostart", bool(self.autostart_var.get()))
        except OSError as e:
            self._status(tr("config.autostart_err", error=e), _WARN)
            return

        if note:
            self._status(tr("config.saved_warn") + note, _WARN)
            return  # se deja abierta para que el aviso se pueda leer
        self._status(tr("config.saved_ok"), _FM_ACCENT_TEXT)
        self.window.after(900, self._close)

    def _close(self):
        if self._alive():
            self.window.destroy()
        self.window = None
