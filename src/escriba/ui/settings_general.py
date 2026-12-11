"""
Escriba — Pestaña «General» de ConfigWindow: idioma, inicio automático y actualizaciones.
"""

from __future__ import annotations

import threading
import tkinter as tk

import ttkbootstrap as tb
from ttkbootstrap.constants import LEFT, RIGHT, W, X

from escriba.core.config import ConfigManager, tr
from escriba.core.constants import (
    APP_VERSION,
    LANGUAGE_LABELS,
    SUPPORTED_LANGUAGES,
)
from escriba.core.updater import check_for_update
from escriba.plataforma import StartupManager
from escriba.ui.common import (
    _FM_ACCENT_TEXT,
    _FM_CARD,
    _FM_MUTED,
    _FM_WARNING,
    UI_FONT,
)

_WARN = _FM_WARNING
_LABEL_TO_LANG = {v: k for k, v in LANGUAGE_LABELS.items()}


class GeneralTabMixin:
    """Pestaña «General» de `ConfigWindow` (idioma, arranque y comprobación manual de actualizaciones)."""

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

        # Las configuraciones antiguas sin esta clave siguen el mismo valor por defecto
        # que el arranque de la aplicación: inicio automático activado.
        self.autostart_var = tk.BooleanVar(value=bool(ConfigManager.get("autostart", True)))
        tb.Checkbutton(
            sys_card, text=tr("config.autostart"),
            variable=self.autostart_var, style="Card.warning.TCheckbutton",
        ).pack(anchor=W)
        self.confirm_replace_var = tk.BooleanVar(
            value=bool(ConfigManager.get("confirm_replace_selection", False))
        )
        tb.Checkbutton(
            sys_card, text=tr("config.confirm_replace_selection"),
            variable=self.confirm_replace_var, style="Card.warning.TCheckbutton",
        ).pack(anchor=W, pady=(6, 0))
        tb.Button(
            sys_card, text=tr("config.setup_guide"),
            style="Card.Escriba.TButton", command=self._show_welcome_guide,
        ).pack(anchor="e", pady=(10, 0))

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

    # ── Guardar (pestaña General) ───────────────────────────
    def _apply_language(self):
        """Guarda el idioma elegido y avisa a la app si cambió."""
        prev_lang = ConfigManager.get_language()
        new_lang = _LABEL_TO_LANG.get(self.language_var.get(), prev_lang)
        ConfigManager.set_language(new_lang)
        if new_lang != prev_lang and hasattr(self.app, "on_language_changed"):
            self.app.on_language_changed()

    def _save_general_settings(self) -> bool:
        """Persiste actualizaciones e inicio automático. Devuelve False si falló el arranque automático."""
        ConfigManager.set("auto_update_check", bool(self.auto_update_var.get()))
        ConfigManager.set(
            "confirm_replace_selection", bool(self.confirm_replace_var.get())
        )
        try:
            if self.autostart_var.get():
                StartupManager.enable()
            else:
                StartupManager.disable()
            ConfigManager.set("autostart", bool(self.autostart_var.get()))
        except OSError as e:
            self._status(tr("config.autostart_err", error=e), _WARN)
            return False
        return True
