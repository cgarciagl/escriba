"""
Escriba — Pestaña «IA» de ConfigWindow: proveedor principal y respaldo, Google Gemini
(clave y modelo) y proveedor alternativo OpenAI-compatible, con la carga de modelos en segundo plano.
"""

from __future__ import annotations

import threading
import tkinter as tk
import webbrowser

import ttkbootstrap as tb
from ttkbootstrap.constants import LEFT, RIGHT, W, X

from escriba.assistant.ai_clients import GeminiClient, OpenAICompatibleClient
from escriba.core.config import ConfigManager, tr
from escriba.core.constants import (
    GEMINI_DEFAULT_MODEL,
    GEMINI_FALLBACK_MODELS,
    OPENAI_DEFAULT_BASE_URL,
    OPENAI_DEFAULT_MODEL,
)
from escriba.core.log import log_exception
from escriba.plataforma import IS_MAC, IS_WINDOWS
from escriba.ui.common import (
    _FM_ACCENT_TEXT,
    _FM_CARD,
    _FM_MUTED,
    _FM_WARNING,
    MONO_FONT,
    UI_FONT,
)

_WARN = _FM_WARNING


class AiTabMixin:
    """Pestaña «IA» de `ConfigWindow` (usa sus helpers `_card`, `_field_row`, `_secret_row`, `_status`…)."""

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
        key_hint = tr("config.key_mac") if IS_MAC else (tr("config.key_win") if IS_WINDOWS else tr("config.key_linux"))
        self._hint(gem_card, key_hint, pady=(0, 6), bg=_FM_CARD)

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
        self.test_gemini_btn = tb.Button(
            model_row, text=tr("config.test_connection"), style="Card.Escriba.TButton",
            command=lambda: self._test_ai_connection("gemini"),
        )
        self.test_gemini_btn.pack(side=LEFT, padx=(6, 0), ipady=1)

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
        self.test_alt_btn = tb.Button(
            alt_row, text=tr("config.test_connection"), style="Card.Escriba.TButton",
            command=lambda: self._test_ai_connection("openai"),
        )
        self.test_alt_btn.pack(side=LEFT, padx=(6, 0), ipady=1)

    # ── Modelos de Gemini ───────────────────────────────────
    def _async_fetch_models(self, key: str):
        """Descubre modelos fuera del hilo UI; el acceso a Tk queda en el callback."""
        models = GeminiClient.fetch_available_models(key)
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
            previous = self._settings_tracking_suspended
            self._settings_tracking_suspended = True
            try:
                self.model_var.set(models[0] if models else GEMINI_DEFAULT_MODEL)
            finally:
                self._settings_tracking_suspended = previous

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
            models, error = OpenAICompatibleClient.fetch_models_with_status(base, key)
            self.app.schedule(self._on_alt_models, models, error)

        threading.Thread(target=task, daemon=True).start()

    def _on_alt_models(self, models: list[str], error: str | None = None):
        if not self._alive():
            return
        self.alt_refresh_btn.configure(state="normal")
        if error:
            self._status(error, _WARN)
            return
        if not models:
            self._status(tr("config.alt_models_empty"), _WARN)
            return
        self.alt_model_cb["values"] = models
        if self.alt_model_var.get() not in models:
            previous = self._settings_tracking_suspended
            self._settings_tracking_suspended = True
            try:
                self.alt_model_var.set(models[0])
            finally:
                self._settings_tracking_suspended = previous
        self._status(tr("config.alt_models_ok", count=len(models)), _FM_ACCENT_TEXT)

    # ── Guardar (pestaña IA) ────────────────────────────────
    def _validate_ai_settings(self) -> tuple[bool, str]:
        """Valida la pestaña IA. Devuelve `(ok, aviso)`; si no es válida deja el error en el estado."""
        provider = self.provider_var.get()
        if provider == "openai" and not (
            self.alt_url_var.get().strip().rstrip("/") and self.alt_model_var.get().strip()
        ):
            self._status(tr("config.need_alt_fields"), _WARN)
            return False, ""
        if provider == "gemini" and not self.api_key_var.get().strip() and not self.fallback_var.get():
            return True, tr("config.no_gemini_warn")
        return True, ""

    def _save_ai_settings(self) -> bool:
        """Persiste proveedor, claves y modelos de la pestaña IA.

        Devuelve False (con el error en el estado) si no se pudo guardar una API Key
        en el almacén seguro (Llavero, Secret Service, DPAPI).
        """
        try:
            ConfigManager.set_api_key(self.api_key_var.get().strip())
            ConfigManager.set_openai_api_key(self.alt_key_var.get().strip())
        except OSError as e:
            self._status(tr("config.secret_save_err", error=e), _WARN)
            return False
        ConfigManager.set("model", self.model_var.get().strip() or GEMINI_DEFAULT_MODEL)
        ConfigManager.set("provider", self.provider_var.get())
        ConfigManager.set("openai_base_url", self.alt_url_var.get().strip().rstrip("/"))
        ConfigManager.set("openai_model", self.alt_model_var.get().strip())
        ConfigManager.set("fallback_enabled", bool(self.fallback_var.get()))
        return True

    # ── Prueba explícita de conexión y generación ──────────
    def _test_ai_connection(self, provider: str):
        """Prueba el proveedor seleccionado usando los valores visibles, aunque no estén guardados."""
        if provider == "gemini":
            api_key = self.api_key_var.get().strip()
            model = self.model_var.get().strip()
            if not api_key:
                self._status(tr("config.test_missing_gemini_key"), _WARN)
                return
            if not model:
                self._status(tr("config.test_missing_model"), _WARN)
                return
            button = self.test_gemini_btn
            self._status(tr("config.test_running", provider="Gemini"))
            def worker():
                return GeminiClient.test_connection(api_key, model)
        else:
            base = self.alt_url_var.get().strip()
            model = self.alt_model_var.get().strip()
            api_key = self.alt_key_var.get().strip()
            if not base or not model:
                self._status(tr("config.need_alt_fields"), _WARN)
                return
            button = self.test_alt_btn
            self._status(tr("config.test_running", provider=tr("config.openai_compatible")))
            def worker():
                return OpenAICompatibleClient.test_connection(base, model, api_key)

        button.configure(state="disabled")

        def task():
            try:
                worker()
                error = None
            except Exception as exc:
                log_exception()
                error = str(exc)
            self.app.schedule(self._on_ai_connection_tested, provider, error)

        threading.Thread(target=task, daemon=True).start()

    def _on_ai_connection_tested(self, provider: str, error: str | None):
        if not self._alive():
            return
        button = self.test_gemini_btn if provider == "gemini" else self.test_alt_btn
        button.configure(state="normal")
        if error:
            self._status(tr("config.test_failed", error=error), _WARN)
        else:
            label = "Gemini" if provider == "gemini" else tr("config.openai_compatible")
            self._status(tr("config.test_success", provider=label), _FM_ACCENT_TEXT)
