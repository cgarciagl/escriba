"""
Escriba — Ventana de Configuración modular por pestañas (IA / Asistente / Acciones / Lanzador / Captura / General).
"""

from __future__ import annotations

import threading
import tkinter as tk
import webbrowser
from typing import TYPE_CHECKING

import ttkbootstrap as tb
from ttkbootstrap.constants import *

from escriba.assistant.actions import load_actions, save_actions
from escriba.assistant.ai_clients import GeminiClient, OpenAICompatibleClient
from escriba.core.config import ConfigManager, tr
from escriba.core.constants import (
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
from escriba.plataforma import IS_MAC, StartupManager
from escriba.ui.common import (
    _FM_ACCENT,
    _FM_ACCENT_FG,
    _FM_ACCENT_TEXT,
    _FM_BADGE,
    _FM_BG,
    _FM_BORDER,
    _FM_CARD,
    _FM_DANGER,
    _FM_HOVER,
    _FM_MUTED,
    _FM_SEP,
    _FM_SUCCESS,
    _FM_TEXT,
    _FM_WARNING,
    MONO_FONT,
    UI_FONT,
    apply_dark_style,
    center_window,
)
from escriba.ui.settings_actions import ActionsTabMixin, _mode_labels, open_in_editor  # noqa: F401
from escriba.ui.settings_dialogs import LauncherDialogsMixin
from escriba.core.updater import check_for_update

if TYPE_CHECKING:
    from escriba.app import EscribaApp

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
    """Ventana de configuración organizada por pestañas y por módulo."""

    WIDTH, HEIGHT = 700, 725

    def __init__(self, app: EscribaApp):
        self.app = app
        self.window = None
        self._actions_dirty = False

    # ── Helpers de maquetación ──────────────────────────────
    @staticmethod
    def _title(parent, text: str, pady=(0, 6), bg: str = _FM_BG):
        tk.Label(parent, text=text, font=(UI_FONT, 10, "bold"),
                 bg=bg, fg=_FM_TEXT).pack(anchor=W, pady=pady)

    @staticmethod
    def _hint(parent, text: str, pady=(0, 10), bg: str = _FM_BG, wrap: int = 580) -> tk.Label:
        lbl = tk.Label(parent, text=text, font=(UI_FONT, 8), bg=bg,
                       fg=_FM_MUTED, wraplength=wrap, justify=LEFT)
        lbl.pack(anchor=W, pady=pady)
        return lbl

    @staticmethod
    def _tab(notebook, text: str) -> tk.Frame:
        tab = tk.Frame(notebook, bg=_FM_BG, padx=16, pady=14)
        notebook.add(tab, text=f"  {text}  ")
        return tab

    @staticmethod
    def _card(
        parent,
        title: str,
        subtitle: str | None = None,
        with_badge: bool = False,
        pady=(0, 10),
    ):
        """Crea una tarjeta elevada (`_FM_CARD`) con borde sutil y cabecera limpia."""
        card = tk.Frame(
            parent,
            bg=_FM_CARD,
            highlightbackground=_FM_SEP,
            highlightcolor=_FM_SEP,
            highlightthickness=1,
            padx=16,
            pady=12,
        )
        card.pack(fill=X, pady=pady)

        hdr = tk.Frame(card, bg=_FM_CARD)
        hdr.pack(fill=X, pady=(0, 4 if subtitle else 8))
        tk.Label(
            hdr, text=title, font=(UI_FONT, 10, "bold"), bg=_FM_CARD, fg=_FM_TEXT
        ).pack(side=LEFT)

        badge_lbl = None
        if with_badge:
            badge_lbl = tk.Label(
                hdr,
                text="",
                font=(UI_FONT, 8, "bold"),
                bg=_FM_BADGE,
                fg=_FM_SUCCESS,
                padx=8,
                pady=2,
            )
            badge_lbl.pack(side=RIGHT)

        if subtitle:
            tk.Label(
                card,
                text=subtitle,
                font=(UI_FONT, 8),
                bg=_FM_CARD,
                fg=_FM_MUTED,
                wraplength=590,
                justify=LEFT,
            ).pack(anchor=W, pady=(0, 8))

        if with_badge:
            return card, badge_lbl
        return card

    @staticmethod
    def _field_row(parent, label: str, width: int = 18, pady=(0, 8), bg: str = _FM_CARD) -> tk.Frame:
        row = tk.Frame(parent, bg=bg)
        row.pack(fill=X, pady=pady)
        tk.Label(
            row, text=label, width=width, anchor=W,
            font=(UI_FONT, 9), bg=bg, fg=_FM_MUTED,
        ).pack(side=LEFT)
        return row

    @staticmethod
    def _secret_row(parent, var: tk.StringVar, font_size: int = 10, bg: str = _FM_CARD) -> tb.Entry:
        row = tk.Frame(parent, bg=bg)
        row.pack(fill=X, pady=(0, 4))
        entry = tb.Entry(row, textvariable=var, show="•",
                         font=(MONO_FONT, font_size), style="Escriba.TEntry")
        entry.pack(side=LEFT, fill=X, expand=True, ipady=3, padx=(0, 6))

        def toggle():
            showing = entry.cget("show") == ""
            entry.configure(show="•" if showing else "")
            btn.configure(text="👁" if showing else "🙈")

        btn_style = "Card.Escriba.TButton" if bg == _FM_CARD else "Escriba.TButton"
        btn = tb.Button(row, text="👁", style=btn_style, width=3, command=toggle)
        btn.pack(side=LEFT, ipady=1)
        return entry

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

        # Estilos sobre fondo base (_FM_BG) y sobre tarjetas (_FM_CARD)
        style = tb.Style()
        for name in ("warning.TCheckbutton", "warning.TRadiobutton"):
            style.configure(name, background=_FM_BG, foreground=_FM_TEXT, font=(UI_FONT, 9))
            style.map(name, background=[("active", _FM_BG)])
            card_style = f"Card.{name}"
            style.configure(card_style, background=_FM_CARD, foreground=_FM_TEXT, font=(UI_FONT, 9))
            style.map(
                card_style,
                background=[("active", _FM_CARD), ("disabled", _FM_CARD)],
                foreground=[("disabled", _FM_MUTED)],
            )
        style.configure(
            "Card.Escriba.TButton",
            background=_FM_HOVER,
            foreground=_FM_TEXT,
            bordercolor=_FM_BORDER,
            lightcolor=_FM_BORDER,
            darkcolor=_FM_BORDER,
            focuscolor=_FM_BORDER,
            relief="solid",
            borderwidth=1,
            font=(UI_FONT, 9),
            padding=(10, 5),
        )
        style.map(
            "Card.Escriba.TButton",
            background=[("disabled", _FM_CARD), ("pressed", _FM_BG), ("active", _FM_BORDER)],
            foreground=[("disabled", _FM_MUTED), ("active", _FM_TEXT)],
            bordercolor=[("disabled", _FM_SEP), ("active", _FM_ACCENT)],
        )

        frame = tk.Frame(win, bg=_FM_BG, padx=20, pady=16)
        frame.pack(fill=BOTH, expand=True)

        # ── Header ──────────────────────────────────────────
        hdr = tk.Frame(frame, bg=_FM_BG)
        hdr.pack(fill=X, pady=(0, 12))
        badge = tk.Frame(hdr, bg=_FM_ACCENT, padx=10, pady=7)
        badge.pack(side=LEFT, padx=(0, 12))
        tk.Label(badge, text="⚡︎", font=(UI_FONT, 15, "bold"),
                 bg=_FM_ACCENT, fg=_FM_ACCENT_FG).pack()
        title_col = tk.Frame(hdr, bg=_FM_BG)
        title_col.pack(side=LEFT)
        tk.Label(title_col, text=APP_NAME,
                 font=(UI_FONT, 14, "bold"), bg=_FM_BG, fg=_FM_TEXT).pack(anchor=W)
        tk.Label(title_col, text=tr("config.subtitle"),
                 font=(UI_FONT, 9), bg=_FM_BG, fg=_FM_MUTED).pack(anchor=W)

        ver_pill = tk.Frame(
            hdr, bg=_FM_BADGE, highlightbackground=_FM_SEP, highlightthickness=1, padx=10, pady=4
        )
        ver_pill.pack(side=RIGHT, anchor="center")
        tk.Label(
            ver_pill, text=f"v{APP_VERSION}", font=(MONO_FONT, 8, "bold"),
            bg=_FM_BADGE, fg=_FM_MUTED,
        ).pack()

        # ── Pie: separador + botones (primero para no recortarse) + estado ──
        footer_wrap = tk.Frame(frame, bg=_FM_BG)
        footer_wrap.pack(side=BOTTOM, fill=X, pady=(10, 0))
        tk.Frame(footer_wrap, bg=_FM_SEP, height=1).pack(fill=X, pady=(0, 10))
        footer = tk.Frame(footer_wrap, bg=_FM_BG)
        footer.pack(fill=X)

        tb.Button(
            footer, text=tr("config.save_close"), bootstyle="warning",
            width=20, command=self._save,
        ).pack(side=RIGHT)
        tb.Button(
            footer, text=tr("common.cancel"), style="Card.Escriba.TButton",
            command=self._close,
        ).pack(side=RIGHT, padx=(0, 8))

        self.status_var = tk.StringVar()
        self.status_lbl = tk.Label(
            footer, textvariable=self.status_var, font=(UI_FONT, 9),
            wraplength=330, justify=LEFT, bg=_FM_BG, fg=_FM_MUTED,
        )
        self.status_lbl.pack(side=LEFT, fill=X, expand=True, padx=(0, 12))

        # ── Pestañas por módulo ─────────────────────────────
        notebook = tb.Notebook(frame, style="Escriba.TNotebook")
        notebook.pack(fill=BOTH, expand=True)

        self._build_ai_tab(self._tab(notebook, tr("config.tab_ai")))
        self._build_assistant_tab(self._tab(notebook, tr("config.tab_assistant")))
        self._build_actions_tab(self._tab(notebook, tr("config.tab_actions")))
        self._build_launcher_tab(self._tab(notebook, tr("config.tab_launcher")))
        self._build_capture_tab(self._tab(notebook, tr("config.tab_capture")))
        self._build_general_tab(self._tab(notebook, tr("config.tab_general")))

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

        if self.api_key_var.get().strip():
            threading.Thread(target=self._async_fetch_models, daemon=True).start()

    # ── Pestaña 1: IA (Gemini + Proveedor alternativo) ──────
    def _build_ai_tab(self, tab):
        # Tarjeta: Proveedor principal y respaldo
        prov_card = self._card(tab, tr("config.ai_provider_card"), pady=(0, 8))
        self.provider_var = tk.StringVar(value=ConfigManager.get("provider", "gemini"))
        prov_row = tk.Frame(prov_card, bg=_FM_CARD)
        prov_row.pack(fill=X, pady=(0, 6))
        tb.Radiobutton(
            prov_row, text="Google Gemini", value="gemini",
            variable=self.provider_var, style="Card.warning.TRadiobutton",
        ).pack(side=LEFT, padx=(0, 22))
        tb.Radiobutton(
            prov_row, text=tr("config.openai_compatible"), value="openai",
            variable=self.provider_var, style="Card.warning.TRadiobutton",
        ).pack(side=LEFT)

        self.fallback_var = tk.BooleanVar(value=bool(ConfigManager.get("fallback_enabled", False)))
        tb.Checkbutton(
            prov_card, text=tr("config.fallback_chk"),
            variable=self.fallback_var, style="Card.warning.TCheckbutton",
        ).pack(anchor=W)

        # Tarjeta: Google Gemini
        gem_card = self._card(tab, tr("config.ai_gemini_card"), pady=(0, 8))
        key_hdr = tk.Frame(gem_card, bg=_FM_CARD)
        key_hdr.pack(fill=X, pady=(0, 4))
        tk.Label(key_hdr, text=tr("config.gemini_key"), font=(UI_FONT, 9),
                 bg=_FM_CARD, fg=_FM_MUTED).pack(side=LEFT)
        url_label = tk.Label(
            key_hdr, text=tr("config.gemini_get_key"), font=(UI_FONT, 8),
            bg=_FM_CARD, fg=_FM_ACCENT_TEXT, cursor="hand2",
        )
        url_label.pack(side=RIGHT)
        url_label.bind("<Button-1>", lambda e: webbrowser.open("https://aistudio.google.com/apikey"))

        self.api_key_var = tk.StringVar(value=ConfigManager.get_api_key())
        self.key_entry = self._secret_row(gem_card, self.api_key_var, font_size=10, bg=_FM_CARD)
        self._hint(gem_card, tr("config.key_mac") if IS_MAC else tr("config.key_win"),
                   pady=(0, 6), bg=_FM_CARD)

        current_model = ConfigManager.get("model", GEMINI_DEFAULT_MODEL)
        self.model_var = tk.StringVar(value=current_model)
        model_row = self._field_row(gem_card, tr("config.gemini_model"), width=16, pady=(0, 0), bg=_FM_CARD)
        initial_models = [GEMINI_DEFAULT_MODEL] + [
            m for m in GEMINI_FALLBACK_MODELS if m != GEMINI_DEFAULT_MODEL
        ]
        if current_model not in initial_models:
            initial_models.insert(0, current_model)
        self.model_cb = tb.Combobox(
            model_row, textvariable=self.model_var, values=initial_models,
            state="readonly", style="Escriba.TCombobox", font=(MONO_FONT, 9),
        )
        self.model_cb.pack(side=LEFT, fill=X, expand=True, ipady=3, padx=(0, 8))
        self.refresh_btn = tb.Button(
            model_row, text=tr("config.refresh"), style="Card.Escriba.TButton",
            command=self._refresh_models,
        )
        self.refresh_btn.pack(side=LEFT, ipady=1)

        # Tarjeta: Proveedor alternativo (OpenAI-compatible)
        alt_card = self._card(tab, tr("config.ai_alt_card"), subtitle=tr("config.alt_hint"), pady=(0, 0))
        self.alt_url_var = tk.StringVar(value=ConfigManager.get("openai_base_url", OPENAI_DEFAULT_BASE_URL))
        url_row = self._field_row(alt_card, tr("config.base_url"), width=16, pady=(0, 6), bg=_FM_CARD)
        tb.Entry(
            url_row, textvariable=self.alt_url_var, font=(MONO_FONT, 9), style="Escriba.TEntry"
        ).pack(side=LEFT, fill=X, expand=True, ipady=3)

        self.alt_key_var = tk.StringVar(value=ConfigManager.get_openai_api_key())
        alt_key_row = self._field_row(alt_card, tr("config.api_key_opt"), width=16, pady=(0, 6), bg=_FM_CARD)
        alt_key_holder = tk.Frame(alt_key_row, bg=_FM_CARD)
        alt_key_holder.pack(side=LEFT, fill=X, expand=True)
        self._secret_row(alt_key_holder, self.alt_key_var, font_size=9, bg=_FM_CARD)

        self.alt_model_var = tk.StringVar(value=ConfigManager.get("openai_model", OPENAI_DEFAULT_MODEL))
        alt_row = self._field_row(alt_card, tr("config.model"), width=16, pady=(0, 0), bg=_FM_CARD)
        self.alt_model_cb = tb.Combobox(
            alt_row, textvariable=self.alt_model_var, values=[self.alt_model_var.get()],
            style="Escriba.TCombobox", font=(MONO_FONT, 9),
        )
        self.alt_model_cb.pack(side=LEFT, fill=X, expand=True, ipady=3, padx=(0, 8))
        self.alt_refresh_btn = tb.Button(
            alt_row, text=tr("config.list"), style="Card.Escriba.TButton",
            command=self._refresh_alt_models,
        )
        self.alt_refresh_btn.pack(side=LEFT, ipady=1)

    # ── Pestaña 2: Asistente de texto ───────────────────────
    def _build_assistant_tab(self, tab):
        hk_card = self._card(
            tab,
            tr("config.assistant_shortcuts_card"),
            subtitle=tr("config.assistant_shortcuts_hint"),
        )
        current_hk = ConfigManager.get("hotkey") or DEFAULT_HOTKEY
        self.hotkey_var = tk.StringVar(value=current_hk)
        presets = list(HOTKEY_PRESETS)
        if current_hk not in presets:
            presets.insert(0, current_hk)
        hk_row = self._field_row(hk_card, tr("config.hotkey"), width=18, pady=(0, 8))
        tb.Combobox(
            hk_row, textvariable=self.hotkey_var, values=presets,
            style="Escriba.TCombobox", font=(MONO_FONT, 9), width=22,
        ).pack(side=LEFT)

        current_rep = ConfigManager.get("repeat_hotkey", DEFAULT_REPEAT_HOTKEY) or ""
        self.repeat_hotkey_var = tk.StringVar(value=current_rep)
        rep_presets = list(REPEAT_HOTKEY_PRESETS)
        if current_rep not in rep_presets:
            rep_presets.insert(0, current_rep)
        rep_row = self._field_row(hk_card, tr("config.repeat_hotkey"), width=18, pady=(0, 0))
        tb.Combobox(
            rep_row, textvariable=self.repeat_hotkey_var, values=rep_presets,
            style="Escriba.TCombobox", font=(MONO_FONT, 9), width=22,
        ).pack(side=LEFT)

        beh_card = self._card(tab, tr("config.assistant_behavior_card"))
        self.streaming_var = tk.BooleanVar(value=bool(ConfigManager.get("streaming", True)))
        tb.Checkbutton(
            beh_card, text=tr("config.streaming"),
            variable=self.streaming_var, style="Card.warning.TCheckbutton",
        ).pack(anchor=W, pady=(0, 8))

        self.rich_paste_var = tk.BooleanVar(value=bool(ConfigManager.get("rich_paste", False)))
        tb.Checkbutton(
            beh_card, text=tr("config.rich_paste"),
            variable=self.rich_paste_var, style="Card.warning.TCheckbutton",
        ).pack(anchor=W, pady=(0, 8))

        self.persist_history_var = tk.BooleanVar(value=bool(ConfigManager.get("persist_history", True)))
        tb.Checkbutton(
            beh_card, text=tr("config.persist_history"),
            variable=self.persist_history_var, style="Card.warning.TCheckbutton",
        ).pack(anchor=W)

        act_card = self._card(
            tab, tr("config.menu_actions"), subtitle=tr("config.menu_actions_hint"), pady=(0, 0)
        )
        act_row = tk.Frame(act_card, bg=_FM_CARD)
        act_row.pack(fill=X)
        tb.Button(
            act_row, text=tr("config.open_actions"), style="Card.Escriba.TButton",
            command=self._edit_actions,
        ).pack(side=LEFT, expand=True, fill=X, padx=(0, 8), ipady=3)
        tb.Button(
            act_row, text=tr("config.reset_actions"), style="Card.Escriba.TButton",
            command=self._reset_actions,
        ).pack(side=LEFT, expand=True, fill=X, ipady=3)

    # ── Pestaña 4: Lanzador universal ───────────────────────
    def _build_launcher_tab(self, tab):
        mod_card, self._launcher_badge = self._card(
            tab,
            tr("config.launcher_module_card"),
            subtitle=tr("config.launcher_module_hint"),
            with_badge=True,
        )
        self.module_launcher_var = tk.BooleanVar(
            value=self._module_flag("module_launcher_enabled")
        )
        tb.Checkbutton(
            mod_card, text=tr("config.launcher_enable_chk"),
            variable=self.module_launcher_var, style="Card.warning.TCheckbutton",
            command=self._sync_module_controls,
        ).pack(anchor=W)

        cfg_card = self._card(tab, tr("config.launcher_config_card"))
        current_lhk = ConfigManager.get("launcher_hotkey", DEFAULT_LAUNCHER_HOTKEY)
        if current_lhk is None:
            current_lhk = DEFAULT_LAUNCHER_HOTKEY
        current_lhk = str(current_lhk).strip()
        self.launcher_hotkey_var = tk.StringVar(value=current_lhk)
        lhk_presets = list(LAUNCHER_HOTKEY_PRESETS)
        if current_lhk not in lhk_presets:
            lhk_presets.insert(0, current_lhk)
        lhk_row = self._field_row(cfg_card, tr("config.launcher_hotkey"), width=18, pady=(0, 10))
        self._launcher_hotkey_cb = tb.Combobox(
            lhk_row, textvariable=self.launcher_hotkey_var, values=lhk_presets,
            style="Escriba.TCombobox", font=(MONO_FONT, 9), width=22,
        )
        self._launcher_hotkey_cb.pack(side=LEFT)

        btn_row = tk.Frame(cfg_card, bg=_FM_CARD)
        btn_row.pack(fill=X)
        self._launcher_custom_btn = tb.Button(
            btn_row, text=tr("config.launcher_custom_btn"), style="Card.Escriba.TButton",
            command=self._open_custom_apps_dialog,
        )
        self._launcher_custom_btn.pack(side=LEFT, expand=True, fill=X, padx=(0, 8), ipady=3)
        self._launcher_folders_btn = tb.Button(
            btn_row, text=tr("config.launcher_folders_btn"), style="Card.Escriba.TButton",
            command=self._open_folders_dialog,
        )
        self._launcher_folders_btn.pack(side=LEFT, expand=True, fill=X, ipady=3)

        cb_card, self._clipboard_badge = self._card(
            tab,
            tr("config.launcher_clipboard_card"),
            subtitle=tr("config.launcher_clipboard_hint"),
            with_badge=True,
            pady=(0, 0),
        )
        self.clipboard_history_var = tk.BooleanVar(
            value=self._module_flag("clipboard_history_enabled")
        )
        self._clipboard_hist_chk = tb.Checkbutton(
            cb_card, text=tr("config.launcher_clipboard_chk"),
            variable=self.clipboard_history_var, style="Card.warning.TCheckbutton",
            command=self._sync_module_controls,
        )
        self._clipboard_hist_chk.pack(anchor=W)

    # ── Pestaña 5: Captura y editor de pantalla ─────────────
    def _build_capture_tab(self, tab):
        mod_card, self._capture_badge = self._card(
            tab,
            tr("config.capture_module_card"),
            subtitle=tr("config.capture_module_hint"),
            with_badge=True,
        )
        self.module_capture_var = tk.BooleanVar(
            value=self._module_flag("module_capture_enabled")
        )
        tb.Checkbutton(
            mod_card, text=tr("config.capture_enable_chk"),
            variable=self.module_capture_var, style="Card.warning.TCheckbutton",
            command=self._sync_module_controls,
        ).pack(anchor=W)

        cfg_card = self._card(tab, tr("config.capture_config_card"), pady=(0, 0))
        current_chk = ConfigManager.get("capture_hotkey", DEFAULT_CAPTURE_HOTKEY)
        if current_chk is None:
            current_chk = DEFAULT_CAPTURE_HOTKEY
        current_chk = str(current_chk).strip()
        self.capture_hotkey_var = tk.StringVar(value=current_chk)
        chk_presets = list(CAPTURE_HOTKEY_PRESETS)
        if current_chk not in chk_presets:
            chk_presets.insert(0, current_chk)
        chk_row = self._field_row(cfg_card, tr("config.capture_hotkey"), width=18, pady=(0, 10))
        self._capture_hotkey_cb = tb.Combobox(
            chk_row, textvariable=self.capture_hotkey_var, values=chk_presets,
            style="Escriba.TCombobox", font=(MONO_FONT, 9), width=22,
        )
        self._capture_hotkey_cb.pack(side=LEFT)

        self._capture_after_map = [
            ("menu", tr("config.capture_after_menu")),
            ("copy", tr("config.capture_after_copy")),
            ("editor", tr("config.capture_after_editor")),
        ]
        cur_after = str(ConfigManager.get("capture_after_action", DEFAULT_CAPTURE_ACTION) or "menu")
        cur_after_lbl = dict(self._capture_after_map).get(cur_after, self._capture_after_map[0][1])
        self.capture_after_var = tk.StringVar(value=cur_after_lbl)
        after_row = self._field_row(cfg_card, tr("config.capture_after"), width=18, pady=(0, 0))
        self._capture_after_cb = tb.Combobox(
            after_row,
            textvariable=self.capture_after_var,
            values=[lbl for _, lbl in self._capture_after_map],
            state="readonly",
            style="Escriba.TCombobox",
            font=(UI_FONT, 9),
            width=36,
        )
        self._capture_after_cb.pack(side=LEFT)

        self._sync_module_controls()

    # ── Pestaña 6: General (Idioma, sistema y actualizaciones)
    def _build_general_tab(self, tab):
        sys_card = self._card(tab, tr("config.general_system_card"))
        current_lang = ConfigManager.get_language()
        self.language_var = tk.StringVar(value=LANGUAGE_LABELS.get(current_lang, LANGUAGE_LABELS["es"]))
        lang_row = self._field_row(sys_card, tr("config.language"), width=18, pady=(0, 10))
        tb.Combobox(
            lang_row,
            textvariable=self.language_var,
            values=[LANGUAGE_LABELS[k] for k in SUPPORTED_LANGUAGES],
            state="readonly",
            style="Escriba.TCombobox",
            font=(UI_FONT, 9),
            width=22,
        ).pack(side=LEFT)

        self.autostart_var = tk.BooleanVar(value=StartupManager.is_enabled())
        tb.Checkbutton(
            sys_card, text=tr("config.autostart"),
            variable=self.autostart_var, style="Card.warning.TCheckbutton",
        ).pack(anchor=W)

        upd_card = self._card(tab, tr("config.general_updates_card"), pady=(0, 0))
        self.auto_update_var = tk.BooleanVar(value=bool(ConfigManager.get("auto_update_check", True)))
        tb.Checkbutton(
            upd_card, text=tr("config.auto_update"),
            variable=self.auto_update_var, style="Card.warning.TCheckbutton",
        ).pack(anchor=W, pady=(0, 10))

        upd_row = tk.Frame(upd_card, bg=_FM_CARD)
        upd_row.pack(fill=X)
        tk.Label(
            upd_row, text=tr("config.current_version", version=APP_VERSION),
            font=(UI_FONT, 9), bg=_FM_CARD, fg=_FM_MUTED,
        ).pack(side=LEFT)
        self.check_update_btn = tb.Button(
            upd_row, text=tr("config.check_updates"), style="Card.Escriba.TButton",
            command=self._check_updates,
        )
        self.check_update_btn.pack(side=RIGHT, ipady=2)

    @staticmethod
    def _module_flag(key: str, default: bool = True) -> bool:
        val = ConfigManager.get(key, default)
        return default if val is None else bool(val)

    @staticmethod
    def _set_badge(label: tk.Label | None, active: bool):
        if not label:
            return
        label.configure(
            text=tr("config.status_active") if active else tr("config.status_inactive"),
            fg=_FM_SUCCESS if active else _FM_MUTED,
        )

    def _sync_module_controls(self):
        """Habilita o atenúa los controles y actualiza los indicadores de estado de cada módulo."""
        launcher_on = bool(self.module_launcher_var.get())
        l_state = "normal" if launcher_on else "disabled"
        self._launcher_hotkey_cb.configure(state=l_state)
        self._launcher_custom_btn.configure(state=l_state)
        self._launcher_folders_btn.configure(state=l_state)
        self._clipboard_hist_chk.configure(state=l_state)
        self._set_badge(getattr(self, "_launcher_badge", None), launcher_on)
        self._set_badge(
            getattr(self, "_clipboard_badge", None),
            launcher_on and bool(self.clipboard_history_var.get()),
        )

        cap_on = bool(self.module_capture_var.get())
        self._capture_hotkey_cb.configure(state="normal" if cap_on else "disabled")
        self._capture_after_cb.configure(state="readonly" if cap_on else "disabled")
        self._set_badge(getattr(self, "_capture_badge", None), cap_on)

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
