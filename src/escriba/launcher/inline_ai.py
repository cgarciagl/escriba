"""
Escriba — Lanzador: respuestas rápidas de IA dentro de la ventana (`?`, `ai`, `cmd`/`>`, `tr`).

- `build_ai_request()`: prompt de sistema, texto, etiqueta y opciones para cada tipo de consulta.
- `LauncherInlineAIMixin`: panel de respuesta en línea de `LauncherWindow` (streaming, cancelación,
  error y paso a `ResultWindow` completa).
"""

from __future__ import annotations

import threading
import tkinter as tk

from ttkbootstrap.constants import X

from escriba.assistant.actions import strip_code_fences
from escriba.assistant.ai_clients import generate_text, is_incomplete
from escriba.assistant.result import ResultWindow, _used_model, provider_badge
from escriba.core.config import ConfigManager, tr
from escriba.core.constants import APP_NAME
from escriba.core.log import log_exception
from escriba.launcher.queries import _TR_LANG_NAMES, _shell_label
from escriba.launcher.text import _truncate
from escriba.ui.common import _FM_ACCENT_TEXT, _FM_DANGER, _FM_WARNING, MONO_FONT, UI_FONT


def build_ai_request(item: dict) -> tuple[str, str, str, dict]:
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
            # Sin idioma explícito: lo que no esté en el idioma del usuario se traduce a él;
            # si ya lo está, al otro idioma de la app (es ↔ en).
            native, other = ("Spanish", "English") if ConfigManager.get_language() == "es" else ("English", "Spanish")
            prompt = (
                f"If the following text is in {native}, translate it to {other}. "
                f"Otherwise, translate it to {native}. "
                "Return ONLY the translated text, without explanations or comments."
            )
        return prompt, query, f"◐  {query}", {"temperature": 0.2, "apply_language": False}
    if kind == "ai_def":
        prompt = (
            "Actúa como un diccionario. Da la definición de la palabra o expresión del usuario: "
            "categoría gramatical, 1 a 3 acepciones breves y un ejemplo de uso. "
            "Si es una palabra en otro idioma, indica también su traducción. Sé conciso."
        )
        return prompt, query, f"📖  {_truncate(query, 32)}", {"temperature": 0.2, "apply_language": True}
    if kind == "ai_syn":
        prompt = (
            "Da sinónimos de la palabra o expresión del usuario, en su mismo idioma, agrupados por "
            "matiz si tiene varios sentidos, y al final una línea con antónimos. "
            "Formato compacto: listas separadas por comas, sin explicaciones largas."
        )
        return prompt, query, f"≈  {_truncate(query, 32)}", {"temperature": 0.3, "apply_language": True}
    # ai_ask (pregunta rápida)
    prompt = (
        "Responde de forma directa, clara y concisa. "
        "Si la respuesta es breve (un dato, fórmula o definición), entrégala en 1 a 4 líneas sin relleno."
    )
    return prompt, query, f"⚡  {_truncate(query, 32)}", {"apply_language": True}


class LauncherInlineAIMixin:
    """Panel de IA en línea de `LauncherWindow` (usa `_inline_*`, `window`, `app` y `_sync_scroll_region`)."""

    def _dismiss_inline(self):
        if self._inline_cancel is not None:
            self._inline_cancel.set()
            self._inline_cancel = None
        self._inline_data = None
        self._sync_footer()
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
            incomplete=bool(data.get("incomplete")),
        )

    def _run_inline_ai(self, item: dict):
        """Responde una consulta `?`/`cmd`/`tr` dentro del lanzador, con streaming y cancelable.

        Quien llama ya comprobó `is_ready()` (ver `LauncherWindow._exec_ai_query`).
        """
        self._dismiss_inline()
        prompt, user_text, label, kwargs = build_ai_request(item)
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
            self._sync_footer()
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
                incomplete = is_incomplete(res)
                model = _used_model(provider)
                if kwargs.get("strip_markdown"):
                    res = strip_code_fences(res)
                if hasattr(self.app, "history"):
                    self.app.history.add(label, prompt, user_text, res, provider, model=model, incomplete=incomplete)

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
                        "incomplete": incomplete,
                    }
                    badge = provider_badge(provider, model)
                    self._inline_status.configure(
                        text=f"{badge} · {tr('launcher.inline_incomplete')}" if incomplete else badge,
                        fg=_FM_WARNING if incomplete else _FM_ACCENT_TEXT,
                    )
                    self._set_inline_text(res, monospace=monospace)

                self.app.schedule(_done)
            except Exception as exc:
                if cancel.is_set():
                    return
                log_exception()
                err_msg = str(exc)

                def _err():
                    if self._inline_cancel is not cancel or not self.window or not self.window.winfo_exists():
                        return
                    self._inline_cancel = None
                    self._inline_data = None
                    self._sync_footer()
                    self._inline_status.configure(text=tr("launcher.inline_error", error=err_msg), fg=_FM_DANGER)
                    self._sync_scroll_region()

                self.app.schedule(_err)

        threading.Thread(target=task, daemon=True).start()
