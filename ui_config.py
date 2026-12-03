"""
Escriba — Ventana de Configuración (pestañas Gemini / Alternativo / General).
"""

from __future__ import annotations

import threading
import tkinter as tk
import webbrowser
from typing import TYPE_CHECKING

import ttkbootstrap as tb
from ttkbootstrap.constants import *

from actions import load_actions, save_actions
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
from ui_common import (
    _FM_ACCENT, _FM_ACCENT_FG, _FM_ACCENT_TEXT, _FM_BG, _FM_DANGER,
    _FM_MUTED, _FM_SEP, _FM_TEXT, _FM_WARNING, MONO_FONT, UI_FONT,
    apply_dark_style, center_window,
)
from ui_config_actions import ActionsTabMixin, _mode_labels, open_in_editor  # noqa: F401
from ui_config_dialogs import LauncherDialogsMixin
from updater import check_for_update

if TYPE_CHECKING:
    from escriba import EscribaApp

_WARN = _FM_WARNING
_LABEL_TO_LANG = {v: k for k, v in LANGUAGE_LABELS.items()}


def resolve_hotkey_conflicts(
    new_hotkey: str,
    new_repeat: str,
    new_launcher: str,
    new_capture: str,
    *,
    launcher_enabled: bool = True,
    capture_enabled: bool = True,
) -> tuple[str, str, str, str, str]:
    """Normaliza los 4 atajos y desactiva los secundarios que entren en conflicto.

    Devuelve `(hotkey, repeat, launcher, capture, note)`.
    """
    hotkey = (new_hotkey or "").strip() or DEFAULT_HOTKEY
    repeat = (new_repeat or "").strip()
    launcher = (new_launcher or "").strip()
    capture = (new_capture or "").strip()
    note = ""

    used = {hotkey.lower()}
    if repeat and repeat.lower() in used:
        repeat = ""
        note += tr("config.repeat_conflict")
    elif repeat:
        used.add(repeat.lower())

    if launcher_enabled:
        if launcher and launcher.lower() in used:
            launcher = ""
            note += tr("config.launcher_conflict")
        elif launcher:
            used.add(launcher.lower())

    if capture_enabled:
        if capture and capture.lower() in used:
            capture = ""
            note += tr("config.capture_conflict")

    return hotkey, repeat, launcher, capture, note


class ConfigWindow(ActionsTabMixin, LauncherDialogsMixin):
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
        launcher_row.pack(fill=X, pady=(0, 8))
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
        self._launcher_hotkey_cb = tb.Combobox(
            launcher_row, textvariable=self.launcher_hotkey_var, values=lhk_presets,
            style="Escriba.TCombobox", font=(MONO_FONT, 9), width=18,
        )
        self._launcher_hotkey_cb.pack(side=LEFT)
        self._launcher_custom_btn = tb.Button(
            launcher_row, text=tr("config.launcher_custom_btn"), style="Escriba.TButton",
            command=self._open_custom_apps_dialog,
        )
        self._launcher_custom_btn.pack(side=LEFT, padx=(8, 0), ipady=1)
        self._launcher_folders_btn = tb.Button(
            launcher_row, text=tr("config.launcher_folders_btn"), style="Escriba.TButton",
            command=self._open_folders_dialog,
        )
        self._launcher_folders_btn.pack(side=LEFT, padx=(6, 0), ipady=1)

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
        self._capture_hotkey_cb = tb.Combobox(
            capture_row, textvariable=self.capture_hotkey_var, values=chk_presets,
            style="Escriba.TCombobox", font=(MONO_FONT, 9), width=18,
        )
        self._capture_hotkey_cb.pack(side=LEFT)

        cap_after_row = tk.Frame(tab, bg=_FM_BG)
        cap_after_row.pack(fill=X, pady=(0, 8))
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
        self._capture_after_cb = tb.Combobox(
            cap_after_row,
            textvariable=self.capture_after_var,
            values=[lbl for _, lbl in self._capture_after_map],
            state="readonly",
            style="Escriba.TCombobox",
            font=(UI_FONT, 9),
            width=32,
        )
        self._capture_after_cb.pack(side=LEFT)

        mod_row = tk.Frame(tab, bg=_FM_BG)
        mod_row.pack(fill=X, pady=(2, 8))
        tk.Label(mod_row, text=tr("config.modules"), width=18, anchor=W,
                 font=(UI_FONT, 9), bg=_FM_BG, fg=_FM_MUTED).pack(side=LEFT)
        self.module_launcher_var = tk.BooleanVar(
            value=self._module_flag("module_launcher_enabled")
        )
        self.module_capture_var = tk.BooleanVar(
            value=self._module_flag("module_capture_enabled")
        )
        self.clipboard_history_var = tk.BooleanVar(
            value=self._module_flag("clipboard_history_enabled")
        )
        tb.Checkbutton(
            mod_row, text=tr("config.module_launcher"),
            variable=self.module_launcher_var, bootstyle="warning",
            command=self._sync_module_controls,
        ).pack(side=LEFT, padx=(0, 12))
        tb.Checkbutton(
            mod_row, text=tr("config.module_capture"),
            variable=self.module_capture_var, bootstyle="warning",
            command=self._sync_module_controls,
        ).pack(side=LEFT, padx=(0, 12))
        self._clipboard_hist_chk = tb.Checkbutton(
            mod_row, text=tr("config.module_clipboard"),
            variable=self.clipboard_history_var, bootstyle="warning",
        )
        self._clipboard_hist_chk.pack(side=LEFT)
        self._sync_module_controls()

        self.streaming_var = tk.BooleanVar(value=bool(ConfigManager.get("streaming", True)))
        tb.Checkbutton(tab, text=tr("config.streaming"),
                       variable=self.streaming_var,
                       bootstyle="warning").pack(anchor=W, pady=(0, 6))

        self.rich_paste_var = tk.BooleanVar(value=bool(ConfigManager.get("rich_paste", False)))
        tb.Checkbutton(tab, text=tr("config.rich_paste"),
                       variable=self.rich_paste_var,
                       bootstyle="warning").pack(anchor=W, pady=(0, 6))

        self.persist_history_var = tk.BooleanVar(value=bool(ConfigManager.get("persist_history", True)))
        tb.Checkbutton(tab, text=tr("config.persist_history"),
                       variable=self.persist_history_var,
                       bootstyle="warning").pack(anchor=W, pady=(0, 6))

        self.autostart_var = tk.BooleanVar(value=StartupManager.is_enabled())
        tb.Checkbutton(tab, text=tr("config.autostart"),
                       variable=self.autostart_var,
                       bootstyle="warning").pack(anchor=W, pady=(0, 6))

        self.auto_update_var = tk.BooleanVar(value=bool(ConfigManager.get("auto_update_check", True)))
        tb.Checkbutton(tab, text=tr("config.auto_update"),
                       variable=self.auto_update_var,
                       bootstyle="warning").pack(anchor=W, pady=(0, 8))

        upd_row = tk.Frame(tab, bg=_FM_BG)
        upd_row.pack(fill=X, pady=(0, 10))
        tk.Label(upd_row, text=tr("config.current_version", version=APP_VERSION),
                 font=(UI_FONT, 9), bg=_FM_BG, fg=_FM_MUTED).pack(side=LEFT)
        self.check_update_btn = tb.Button(
            upd_row, text=tr("config.check_updates"), style="Escriba.TButton",
            command=self._check_updates,
        )
        self.check_update_btn.pack(side=RIGHT, ipady=2)

        tk.Frame(tab, bg=_FM_SEP, height=1).pack(fill=X, pady=(0, 8))
        self._title(tab, tr("config.menu_actions"))
        self._hint(tab, tr("config.menu_actions_hint"), pady=(0, 6))
        act_row = tk.Frame(tab, bg=_FM_BG)
        act_row.pack(fill=X)
        tb.Button(act_row, text=tr("config.open_actions"), style="Escriba.TButton",
                  command=self._edit_actions).pack(side=LEFT, expand=True, fill=X, padx=(0, 6), ipady=3)
        tb.Button(act_row, text=tr("config.reset_actions"), style="Escriba.TButton",
                  command=self._reset_actions).pack(side=LEFT, expand=True, fill=X, ipady=3)

    @staticmethod
    def _module_flag(key: str, default: bool = True) -> bool:
        val = ConfigManager.get(key, default)
        return default if val is None else bool(val)

    def _sync_module_controls(self):
        """Habilita o atenúa los controles dependientes de cada módulo."""
        l_state = "normal" if self.module_launcher_var.get() else "disabled"
        self._launcher_hotkey_cb.configure(state=l_state)
        self._launcher_custom_btn.configure(state=l_state)
        self._launcher_folders_btn.configure(state=l_state)
        self._clipboard_hist_chk.configure(state=l_state)

        cap_on = self.module_capture_var.get()
        self._capture_hotkey_cb.configure(state="normal" if cap_on else "disabled")
        self._capture_after_cb.configure(state="readonly" if cap_on else "disabled")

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

        prev_launcher_en = self._module_flag("module_launcher_enabled")
        prev_capture_en = self._module_flag("module_capture_enabled")
        prev_clipboard_en = self._module_flag("clipboard_history_enabled")
        new_launcher_en = bool(self.module_launcher_var.get())
        new_capture_en = bool(self.module_capture_var.get())
        new_clipboard_en = bool(self.clipboard_history_var.get())

        prev_hotkey = ConfigManager.get("hotkey") or DEFAULT_HOTKEY
        prev_repeat = ConfigManager.get("repeat_hotkey", DEFAULT_REPEAT_HOTKEY) or ""
        prev_launcher = ConfigManager.get("launcher_hotkey", DEFAULT_LAUNCHER_HOTKEY)
        if prev_launcher is None:
            prev_launcher = DEFAULT_LAUNCHER_HOTKEY
        prev_launcher = str(prev_launcher).strip()
        prev_capture = ConfigManager.get("capture_hotkey", DEFAULT_CAPTURE_HOTKEY)
        if prev_capture is None:
            prev_capture = DEFAULT_CAPTURE_HOTKEY
        prev_capture = str(prev_capture).strip()

        new_hotkey, new_repeat, new_launcher, new_capture, conflict_note = resolve_hotkey_conflicts(
            self.hotkey_var.get(),
            self.repeat_hotkey_var.get(),
            self.launcher_hotkey_var.get(),
            self.capture_hotkey_var.get(),
            launcher_enabled=new_launcher_en,
            capture_enabled=new_capture_en,
        )
        note += conflict_note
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
        ConfigManager.set("module_launcher_enabled", new_launcher_en)
        ConfigManager.set("module_capture_enabled", new_capture_en)
        ConfigManager.set("clipboard_history_enabled", new_clipboard_en)
        ConfigManager.set("hotkey", new_hotkey)
        ConfigManager.set("repeat_hotkey", new_repeat)
        ConfigManager.set("launcher_hotkey", new_launcher)
        ConfigManager.set("capture_hotkey", new_capture)
        ConfigManager.set("capture_after_action", new_capture_after)

        modules_changed = (
            new_launcher_en != prev_launcher_en
            or new_capture_en != prev_capture_en
            or new_clipboard_en != prev_clipboard_en
        )
        hotkeys_changed = (
            new_hotkey != prev_hotkey
            or new_repeat != prev_repeat
            or new_launcher != prev_launcher
            or new_capture != prev_capture
        )
        if modules_changed and hasattr(self.app, "reload_modules"):
            self.app.reload_modules(new_hotkey, new_repeat, new_launcher, new_capture)
        elif (hotkeys_changed or modules_changed) and hasattr(self.app, "reload_hotkey"):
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
