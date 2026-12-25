"""
Escriba — Ejecución de acciones de IA y ventana de resultados.

Flujo con streaming:
  ThinkingWindow (con "Cancelar") → primer fragmento → ResultWindow en modo
  "generando" (con "Detener") → finish() habilita las acciones.
Sin streaming (o si la respuesta llega de golpe) se abre ResultWindow al final.

Atajos de la ventana de resultado (⌘ en lugar de Ctrl en macOS):
  Ctrl+Enter  sustituir el texto original
  Ctrl+Shift+C copiar
  Ctrl+R      volver a generar
  Ctrl+O      alternar resultado / original
  Esc         cerrar
"""

from __future__ import annotations

import difflib
import re
import threading
import time
import tkinter as tk
from tkinter import messagebox
from typing import TYPE_CHECKING

import pyperclip
import ttkbootstrap as tb
from ttkbootstrap.constants import *

from escriba.assistant.actions import (
    expand_prompt_vars,
    extract_prompt_inputs,
    is_translation_action,
    load_actions,
    strip_code_fences,
)
from escriba.assistant.ai_clients import PROVIDER_LABELS, CancelledByUser, generate_text, is_incomplete, needs_configuration
from escriba.core.config import ConfigManager, tr
from escriba.core.constants import APP_NAME, OPENAI_DEFAULT_MODEL
from escriba.core.log import log_exception
from escriba.plataforma import (
    PRIMARY_MODIFIER_TK,
    activate_window,
    clipboard_has_non_text,
    copy_rich_text,
    get_foreground_app_name,
    send_paste,
    shortcut_label,
)
from escriba.ui.common import (
    _FM_ACCENT, _FM_ACCENT_TEXT, _FM_BADGE, _FM_BG, _FM_CARD, _FM_HOVER, _FM_MUTED,
    _FM_SEP, _FM_TEXT, _FM_WARNING, MONO_FONT, UI_FONT, ThinkingWindow, apply_dark_style, center_window, scaled,
)

if TYPE_CHECKING:
    from escriba.app import EscribaApp

CUSTOM_PROMPT_LABEL = "✏️  Prompt personalizado"
_MOD = PRIMARY_MODIFIER_TK


def provider_badge(provider: str, model: str = "") -> str:
    """Texto del badge: proveedor + modelo usado."""
    if not model:
        if provider == "openai":
            model = ConfigManager.get("openai_model", OPENAI_DEFAULT_MODEL)
        else:
            model = ConfigManager.get("model") or ConfigManager.get_model()
    return f"⚡ {PROVIDER_LABELS.get(provider, provider)} ({model})"


def _used_model(provider: str, custom_model: str = "") -> str:
    if custom_model:
        primary = ConfigManager.get("provider", "gemini")
        if provider == primary:
            return custom_model
    if provider == "openai":
        return ConfigManager.get("openai_model", OPENAI_DEFAULT_MODEL)
    return ConfigManager.get("model") or ConfigManager.get_model()


def result_context_message(selected_text: str, app_name: str = "") -> str:
    """Describe el destino y el efecto de aplicar el resultado."""
    destination = app_name.strip() or tr("result.original_app")
    key = "result.context_replace" if (selected_text or "").strip() else "result.context_insert"
    return tr(key, app=destination)


def _confirm_replace_selection(parent, selected_text: str) -> bool:
    """Solicita confirmación solo para sustituir una selección existente, si está configurado."""
    if not (selected_text or "").strip():
        return True
    if not ConfigManager.get("confirm_replace_selection", False):
        return True
    return messagebox.askyesno(
        tr("result.confirm_replace_title"),
        tr("result.confirm_replace_message"),
        parent=parent,
    )


def _confirm_incomplete(parent) -> bool:
    """Pide confirmación antes de usar una respuesta cortada en lugar del texto original."""
    return messagebox.askyesno(
        tr("result.incomplete_title"),
        tr("result.incomplete_confirm"),
        icon="warning",
        default="no",
        parent=parent,
    )


def _word_count_text(original: str, result: str, elapsed_s: float | None = None) -> str:
    res_words = len((result or "").split())
    if (original or "").strip():
        orig_words = len(original.split())
        base = tr("result.words_range", orig=orig_words, res=res_words)
    else:
        word_lbl = tr("menu.word_singular") if res_words == 1 else tr("menu.word_plural")
        base = tr("result.words_single", res=res_words, word=word_lbl)
    if elapsed_s is not None:
        return f"{base} · {elapsed_s:.1f} s"
    return base


def _paste_to_origin(app: EscribaApp, prev_hwnd, text: str):
    """Pega `text` en `prev_hwnd` y restaura el portapapeles original.

    Si el portapapeles tenía datos no textuales (p. ej. una imagen), no se pueden
    restaurar después de un pegado correcto. La activación se verifica antes de
    modificar el portapapeles para no perder esos datos si falla el cambio de foco.
    """
    original_clip = ""
    try:
        original_clip = pyperclip.paste()
    except Exception:
        log_exception()
    restore = bool(original_clip) or not clipboard_has_non_text()
    try:
        activated = activate_window(prev_hwnd)
        if activated is False:
            raise RuntimeError(tr("result.focus_error"))
        if activated is None:
            # La plataforma no puede cambiar ni confirmar el foco (p. ej. Linux sin
            # xdotool): se pega como antes, tras dar margen al gestor de ventanas.
            time.sleep(0.15)
        if ConfigManager.get("rich_paste", False):
            copy_rich_text(text)
        else:
            pyperclip.copy(text)
        send_paste()
        time.sleep(0.30)
        app.schedule(app.tooltip.show, tr("result.replaced"), "success")
        return True
    except Exception as e:
        log_exception()
        app.schedule(app.tooltip.show, tr("result.replace_error", error=e), "danger")
        return False
    finally:
        if restore:
            try:
                pyperclip.copy(original_clip)
            except Exception:
                log_exception()


def _diff_tokens(tokens_a: list[str], tokens_b: list[str]) -> list[tuple[str, str]]:
    segments: list[tuple[str, str]] = []
    # Con textos largos, autojunk (activo por defecto) evita que las palabras muy repetidas
    # disparen el tiempo de cálculo.
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, tokens_a, tokens_b).get_opcodes():
        if tag == "equal":
            segments.append(("same", "".join(tokens_b[j1:j2])))
            continue
        if i2 > i1:
            segments.append(("del", "".join(tokens_a[i1:i2])))
        if j2 > j1:
            segments.append(("add", "".join(tokens_b[j1:j2])))
    return segments


def word_diff(original: str, current: str) -> list[tuple[str, str]]:
    """Diferencias por palabra como lista de ("same" | "del" | "add", texto).

    Une los cambios separados solo por un espacio o un signo para que se lean como frases, y si
    una parte se reescribió casi entera la muestra completa en vez de palabra por palabra.
    """
    # "10:00", "3.5" o "Thursday's" cuentan como una sola palabra.
    token_re = re.compile(r"\s+|\w+(?:[.,:/'’-]\w+)*|[^\w\s]")
    out: list[tuple[str, str]] = []
    old = new = ""

    def flush():
        nonlocal old, new
        if old:
            out.append(("del", old))
        if new:
            out.append(("add", new))
        old = new = ""

    # Primero por líneas: lo que no cambió no entra en la comparación por palabras.
    lines_a, lines_b = original.splitlines(keepends=True), current.splitlines(keepends=True)
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, lines_a, lines_b, autojunk=False).get_opcodes():
        a, b = "".join(lines_a[i1:i2]), "".join(lines_b[j1:j2])
        if tag == "equal":
            flush()
            out.append(("same", b))
            continue
        segments = _diff_tokens(token_re.findall(a), token_re.findall(b))
        kept = sum(len(re.sub(r"\W", "", text)) for kind, text in segments if kind == "same")
        if kept < 0.25 * max(len(re.sub(r"\W", "", a)), len(re.sub(r"\W", "", b))):
            segments = [("del", a), ("add", b)]
        for i, (kind, text) in enumerate(segments):
            if kind == "del":
                old += text
            elif kind == "add":
                new += text
            elif (old or new) and i + 1 < len(segments) and not re.search(r"\w|\n", text):
                old += text
                new += text
            else:
                flush()
                out.append(("same", text))
    flush()
    return out


# ─────────────────────────────────────────────────────────────
# Sesión de una petición (puente entre el hilo de trabajo y Tk)
# ─────────────────────────────────────────────────────────────
class _ResultSession:
    """Los métodos on_* se llaman desde el hilo de trabajo; el resto, en Tk."""

    def __init__(
        self,
        app: EscribaApp,
        prompt: str,
        text: str,
        prev_hwnd,
        label: str,
        auto_replace: bool = False,
        model: str = "",
        temperature: float | None = None,
        strip_markdown: bool = False,
        history_turns: list[tuple[str, str]] | None = None,
        user_input: str | None = None,
        apply_language: bool = True,
        attachments: list[dict] | None = None,
        empty_message: str | None = None,
    ):
        self.app = app
        self.prompt = prompt
        self.attachments = list(attachments) if attachments else []
        self.empty_message = empty_message
        self.text = text
        self.user_input = text if user_input is None else user_input
        self.prev_hwnd = prev_hwnd
        self.label = label
        self.auto_replace = auto_replace
        self.custom_model = (model or "").strip()
        self.model = self.custom_model
        self.temperature = temperature
        self.strip_markdown = strip_markdown
        self.history_turns = list(history_turns) if history_turns else []
        self.apply_language = apply_language
        self.elapsed_s: float | None = None
        self.incomplete = False
        self.cancel_event = threading.Event()
        self.thinking: ThinkingWindow | None = None
        self.window: ResultWindow | None = None
        self._opened = False  # solo lo toca el hilo de trabajo

    def cancel(self):
        self.cancel_event.set()

    # ── Hilo de trabajo ─────────────────────────────────────
    def on_chunk(self, piece: str):
        if not self._opened:
            self._opened = True
            self.app.schedule(self._open_streaming)
        self.app.schedule(self._append, piece)

    # ── Hilo de Tk ──────────────────────────────────────────
    def _close_thinking(self):
        if self.thinking:
            self.thinking.close()

    def _open_streaming(self):
        self._close_thinking()
        self.window = ResultWindow(
            self.app, "", self.prev_hwnd,
            prompt=self.prompt, selected_text=self.text,
            label=self.label, streaming=True, on_stop=self.cancel,
            temperature=self.temperature, strip_markdown=self.strip_markdown,
            history_turns=self.history_turns, custom_model=self.custom_model,
            apply_language=self.apply_language, attachments=self.attachments,
        )

    def _append(self, piece: str):
        if self.window:
            self.window.append_chunk(piece)

    def finish_empty(self, result: str, provider: str):
        """Respuesta vacía: no se pega nada encima de la selección ni se abre una ventana vacía."""
        if self.window:
            self.finish(result, provider)
            return
        self._close_thinking()
        self.app.tooltip.show(self.empty_message or tr("result.empty"), "warning", 4000)

    def finish(self, result: str, provider: str):
        self._close_thinking()
        next_turns = list(self.history_turns)
        next_turns.append((self.user_input, result))
        # Una respuesta cortada nunca se pega sola: borraría el final del texto original.
        if self.auto_replace and self.prev_hwnd and not self.window and not self.incomplete:
            threading.Thread(
                target=_paste_to_origin,
                args=(self.app, self.prev_hwnd, result),
                daemon=True,
            ).start()
            return
        if self.window:
            if self.model:
                self.window.model = self.model
            if self.elapsed_s is not None:
                self.window.elapsed_s = self.elapsed_s
            self.window._turns = next_turns
            self.window.incomplete = self.incomplete
            self.window.finish(result, provider)
        else:
            ResultWindow(
                self.app, result, self.prev_hwnd,
                prompt=self.prompt, selected_text=self.text,
                label=self.label, provider=provider, model=self.model,
                temperature=self.temperature, strip_markdown=self.strip_markdown,
                history_turns=next_turns, custom_model=self.custom_model,
                elapsed_s=self.elapsed_s, apply_language=self.apply_language,
                attachments=self.attachments, incomplete=self.incomplete,
            )

    def fail(self, exc: Exception):
        self._close_thinking()
        if isinstance(exc, CancelledByUser):
            if self.window:
                self.window.mark_stopped()
            else:
                self.app.tooltip.show(tr("result.cancelled"), "info", 2500)
            return

        if self.window:
            self.window.mark_failed()
        if needs_configuration(exc):
            action = (tr("menu.open_config"), self.app.open_config)
        else:
            action = (tr("result.retry"), lambda: start_ai_action(
                self.app, self.prompt, self.text, self.prev_hwnd, self.label,
                auto_replace=self.auto_replace,
                model=self.custom_model,
                temperature=self.temperature,
                strip_markdown=self.strip_markdown,
                history_turns=self.history_turns,
                user_input=self.user_input,
                apply_language=self.apply_language,
                attachments=self.attachments,
                empty_message=self.empty_message,
            ))
        self.app.tooltip.show(str(exc), "danger", action=action)


def run_ai_action(app: EscribaApp, session: _ResultSession):
    """Ejecuta la petición de una sesión (llamar en un hilo secundario)."""
    streaming = bool(ConfigManager.get("streaming", True)) and not (
        session.auto_replace and session.prev_hwnd
    )
    thinking = session.thinking

    def on_retry(attempt, max_retries, delay, reason):
        sec = max(1, int(round(delay)))
        if thinking:
            app.schedule(
                thinking.update_status,
                tr("result.retrying", attempt=attempt, max_retries=max_retries, sec=sec),
            )

    try:
        extra_kwargs = {}
        if session.custom_model:
            extra_kwargs["model"] = session.custom_model
        if session.temperature is not None:
            extra_kwargs["temperature"] = session.temperature
        if session.history_turns:
            extra_kwargs["history"] = session.history_turns
        if not session.apply_language:
            extra_kwargs["apply_language"] = False
        if session.attachments:
            extra_kwargs["attachments"] = session.attachments

        t0 = time.monotonic()
        result, provider = generate_text(
            session.prompt, session.user_input,
            on_retry=on_retry,
            on_chunk=session.on_chunk if streaming else None,
            on_status=(lambda message: app.schedule(thinking.update_status, message)) if thinking else None,
            cancel_event=session.cancel_event,
            **extra_kwargs,
        )
        session.incomplete = is_incomplete(result)  # antes de transformar el texto
        if session.strip_markdown:
            result = strip_code_fences(result)
        session.elapsed_s = round(time.monotonic() - t0, 2)
        session.model = _used_model(provider, session.custom_model)
        if not result.strip():
            app.schedule(session.finish_empty, result, provider)
            return
        app.history.add(
            session.label, session.prompt, session.text, result, provider, model=session.model,
            media=bool(session.attachments), incomplete=session.incomplete,
        )
        app.schedule(session.finish, result, provider)
    except Exception as e:
        if not isinstance(e, CancelledByUser):
            log_exception()
        app.schedule(session.fail, e)


def start_ai_action(
    app: EscribaApp,
    prompt: str,
    text: str,
    prev_hwnd,
    label: str,
    status: str | None = None,
    auto_replace: bool = False,
    model: str = "",
    temperature: float | None = None,
    strip_markdown: bool = False,
    history_turns: list[tuple[str, str]] | None = None,
    user_input: str | None = None,
    apply_language: bool = True,
    attachments: list[dict] | None = None,
    empty_message: str | None = None,
) -> _ResultSession:
    """Muestra el indicador de progreso y lanza la acción en un hilo."""
    session = _ResultSession(
        app, prompt, text, prev_hwnd, label,
        auto_replace=auto_replace,
        model=model,
        temperature=temperature,
        strip_markdown=strip_markdown,
        history_turns=history_turns,
        user_input=user_input,
        apply_language=apply_language,
        attachments=attachments,
        empty_message=empty_message,
    )
    session.thinking = ThinkingWindow(app.root, status or f"{label.strip()}…", on_cancel=session.cancel)
    threading.Thread(target=run_ai_action, args=(app, session), daemon=True).start()
    return session


# ─────────────────────────────────────────────────────────────
# Ventana de Resultados
# ─────────────────────────────────────────────────────────────
class ResultWindow:
    """Resultado de la IA: sustituir (acción principal), copiar, regenerar y comparar."""

    def __init__(
        self,
        app: EscribaApp,
        result: str,
        prev_hwnd,
        prompt: str = "",
        selected_text: str = "",
        provider: str = "gemini",
        label: str | None = None,
        streaming: bool = False,
        on_stop=None,
        model: str = "",
        temperature: float | None = None,
        strip_markdown: bool = False,
        history_turns: list[tuple[str, str]] | None = None,
        custom_model: str = "",
        elapsed_s: float | None = None,
        apply_language: bool = True,
        attachments: list[dict] | None = None,
        media_missing: bool = False,
        incomplete: bool = False,
    ):
        label = label or tr("result.custom_prompt")
        self.attachments = list(attachments) if attachments else []
        # Respuesta reabierta del historial cuya entrada era una imagen o un audio que ya no
        # se tiene: regenerar enviaría el prompt sin el adjunto y la IA inventaría la respuesta.
        self.media_missing = media_missing
        self.incomplete = incomplete  # el modelo cortó la respuesta antes de terminar
        self.app = app
        self.result = result
        self.prev_hwnd = prev_hwnd
        self.prompt = prompt
        self.selected_text = selected_text
        self.provider = provider
        self.model = model
        self.custom_model = custom_model
        self.temperature = temperature
        self.strip_markdown = strip_markdown
        self.label = label
        self.streaming = streaming
        self._on_stop = on_stop
        self.elapsed_s = elapsed_s
        self.apply_language = apply_language
        self.can_replace = bool(prev_hwnd)
        self._turns: list[tuple[str, str]] = (
            list(history_turns)
            if history_turns
            else ([(selected_text or prompt, result)] if not streaming and result else [])
        )
        self._hist_idx = 0

        win = tb.Toplevel(app.root)
        win.title(f"{APP_NAME} — {label.split('  ', 1)[-1].strip()}")
        win.attributes("-topmost", True)
        win.resizable(True, True)
        apply_dark_style(win)
        self.window = win
        center_window(win, 750, 460)

        frame = tk.Frame(win, bg=_FM_BG, padx=16, pady=12)
        frame.pack(fill=BOTH, expand=True)

        # ── Encabezado ──────────────────────────────────────
        hdr = tk.Frame(frame, bg=_FM_BG)
        hdr.pack(fill=X, pady=(0, 8))
        self._title_lbl = tk.Label(
            hdr, text=f"✦  {label.split('  ', 1)[-1].strip()}",
            font=(UI_FONT, 12, "bold"), bg=_FM_BG, fg=_FM_TEXT,
        )
        self._title_lbl.pack(side=LEFT)
        # A la derecha: historial, palabras y modelo.
        info = tk.Frame(hdr, bg=_FM_BG)
        info.pack(side=RIGHT)
        badge_f = tk.Frame(info, bg=_FM_BADGE)
        badge_f.pack(side=LEFT)
        self._badge = tk.Label(
            badge_f, text=tr("result.generating") if streaming else provider_badge(provider, model),
            font=(UI_FONT, 8, "bold"), bg=_FM_BADGE, fg=_FM_ACCENT_TEXT, padx=7, pady=3,
        )
        self._badge.pack()

        # Indica el destino y el efecto antes de aplicar el resultado.
        if prev_hwnd:
            origin_app = get_foreground_app_name(prev_hwnd)
            context = tk.Label(
                frame,
                text=result_context_message(selected_text, origin_app),
                font=(UI_FONT, 8),
                bg=_FM_BG,
                fg=_FM_MUTED,
                anchor=W,
            )
            context.pack(fill=X, pady=(0, 7))

        # Aviso de respuesta cortada: se empaqueta solo cuando hace falta (_sync_incomplete).
        self._incomplete_lbl = tk.Label(
            frame, text=tr("result.incomplete_notice"), font=(UI_FONT, 9, "bold"),
            bg=_FM_BG, fg=_FM_WARNING, anchor=W, justify=LEFT, wraplength=scaled(win, 700),
        )

        # ── Selector Resultado / Original / Cambios + Historial + Detener ──
        bar = tk.Frame(frame, bg=_FM_BG)
        bar.pack(fill=X, pady=(0, 6))
        self._bar = bar
        self._sync_incomplete()
        self.view_var = tk.StringVar(value="result")
        tb.Radiobutton(bar, text=tr("result.tab_result"), value="result", variable=self.view_var,
                       style="Escriba.Toolbutton", command=self._switch_view).pack(side=LEFT)
        self._original_rb = tb.Radiobutton(
            bar, text=tr("result.tab_original"), value="original", variable=self.view_var,
            style="Escriba.Toolbutton", command=self._switch_view,
        )
        if selected_text.strip():
            self._original_rb.pack(side=LEFT)
        self._diff_rb = tb.Radiobutton(
            bar, text=tr("result.tab_diff"), value="diff", variable=self.view_var,
            style="Escriba.Toolbutton", command=self._switch_view,
        )
        if selected_text.strip():
            self._diff_rb.pack(side=LEFT)

        self._stop_btn = tb.Button(bar, text=tr("result.stop"), style="Escriba.TButton",
                                   command=self._stop)
        if streaming and on_stop:
            self._stop_btn.pack(side=RIGHT)

        self._hist_next_btn = tb.Button(
            info, text="▶", style="Escriba.TButton", width=2,
            command=lambda: self._step_history(-1),
        )
        self._hist_prev_btn = tb.Button(
            info, text="◀", style="Escriba.TButton", width=2,
            command=lambda: self._step_history(1),
        )
        self._words_lbl = tk.Label(
            info, text="" if streaming else _word_count_text(selected_text, result, self.elapsed_s),
            font=(UI_FONT, 8), bg=_FM_BG, fg=_FM_MUTED,
        )
        if not streaming:
            self._pack_bar_extras()

        # ── Botones y barra de ajuste (se empaquetan antes para que siempre se vean) ──
        tk.Frame(frame, bg=_FM_SEP, height=1).pack(side=BOTTOM, fill=X, pady=(8, 0))
        btns = tk.Frame(frame, bg=_FM_BG)
        btns.pack(side=BOTTOM, fill=X, pady=(8, 0))

        refine_row = tk.Frame(frame, bg=_FM_BG)
        refine_row.pack(side=BOTTOM, fill=X, pady=(8, 0))
        self._refine_var = tk.StringVar()
        self._refine_entry = tb.Entry(refine_row, textvariable=self._refine_var,
                                      font=(UI_FONT, 9), style="Escriba.TEntry")
        self._refine_entry.pack(side=LEFT, fill=X, expand=True, ipady=2, padx=(0, 6))
        self._refine_btn = tb.Button(refine_row, text=tr("result.refine"), style="Escriba.TButton",
                                     command=self._refine)
        self._refine_btn.pack(side=LEFT)
        self._refine_entry.bind("<Return>", lambda e: self._refine())
        self._refine_hint = tk.Label(
            self._refine_entry, text=tr("result.refine_placeholder"), font=(UI_FONT, 9),
            bg=_FM_CARD, fg=_FM_MUTED, bd=0, cursor="xterm",
        )
        self._refine_hint.bind("<Button-1>", lambda e: self._refine_entry.focus_set())
        self._refine_var.trace_add("write", lambda *_a: self._sync_refine_hint())
        self._sync_refine_hint()

        primary_is_replace = self.can_replace
        replace_verb = tr("result.replace_verb") if selected_text.strip() else tr("result.insert_verb")
        self._replace_btn = tb.Button(
            btns, text=f"⬅  {replace_verb}   {shortcut_label('Ctrl+Enter')}",
            bootstyle="warning", command=self._replace,
        )
        copy_text = f"{tr('result.copy')}   {shortcut_label('Ctrl+Shift+C')}"
        if primary_is_replace:
            self._copy_btn = tb.Button(btns, text=copy_text, style="Escriba.TButton", command=self._copy)
        else:
            self._copy_btn = tb.Button(btns, text=copy_text, bootstyle="warning", command=self._copy)
        self._regen_btn = tb.Button(
            btns, text=f"{tr('result.regenerate')}   {shortcut_label('Ctrl+R')}",
            style="Escriba.TButton", command=self._regenerate,
        )
        self._more_btn = tb.Button(
            btns, text=tr("result.more"), style="Escriba.TButton", command=self._open_more_menu,
        )

        # Izquierda: seguir trabajando el texto. Derecha: usarlo.
        if primary_is_replace:
            self._replace_btn.pack(side=RIGHT, ipady=4)
            self._copy_btn.pack(side=RIGHT, ipady=2, padx=(0, 6))
        else:
            self._copy_btn.pack(side=RIGHT, ipady=4)
        self._regen_btn.pack(side=LEFT, ipady=2)
        self._more_btn.pack(side=LEFT, ipady=2, padx=(6, 0))

        # ── Área de texto: resultado, original y diff ────────
        self.txt_frame = tk.Frame(frame, bg=_FM_BG)
        self.txt_frame.pack(fill=BOTH, expand=True)
        self.text_widget = self._make_text(self.txt_frame, result)
        self.original_widget = self._make_text(self.txt_frame, selected_text)
        self.original_widget.configure(state="disabled", fg=_FM_MUTED)
        self.diff_widget = self._make_text(self.txt_frame, "")
        self.diff_widget.tag_configure("diff_add", background="#14332a", foreground="#6ee7b7")
        self.diff_widget.tag_configure("diff_del", background="#3b1923", foreground="#fda4af", overstrike=True)
        self.diff_widget.configure(state="disabled")
        self._configure_markdown_tags(self.text_widget)
        self._scroll = tb.Scrollbar(self.txt_frame, style="Escriba.Vertical.TScrollbar")
        self._show_widget(self.text_widget)

        self._bind_keys(win)
        if streaming:
            # Mientras llega el texto no se puede editar ni actuar sobre él.
            self.text_widget.configure(state="disabled", fg=_FM_MUTED)
            self._set_actions_enabled(False)
        else:
            self._apply_markdown_tags()
            self._set_actions_enabled(True)
        self.text_widget.focus_set()
        win.protocol("WM_DELETE_WINDOW", self._close)

    # ── Construcción ────────────────────────────────────────
    def _sync_refine_hint(self):
        if self._refine_var.get():
            self._refine_hint.place_forget()
        else:
            self._refine_hint.place(x=scaled(self.window, 8), rely=0.5, anchor=W)

    def _pack_bar_extras(self):
        try:
            entries = self.app.history.entries()
        except Exception:
            entries = []
        self._words_lbl.pack(side=LEFT, padx=(8, 0))
        if len(entries) > 1:
            self._hist_prev_btn.pack(side=LEFT, padx=(8, 0))
            self._hist_next_btn.pack(side=LEFT, padx=(2, 0))
            self._sync_history_buttons(len(entries))

    def _sync_incomplete(self):
        """Muestra u oculta el aviso de respuesta cortada sobre la barra de vistas."""
        if self.incomplete:
            self._incomplete_lbl.pack(fill=X, pady=(0, 7), before=self._bar)
        else:
            self._incomplete_lbl.pack_forget()

    def _sync_history_buttons(self, total: int):
        self._hist_prev_btn.configure(state="normal" if self._hist_idx + 1 < total else "disabled")
        self._hist_next_btn.configure(state="normal" if self._hist_idx > 0 else "disabled")

    def _step_history(self, delta: int):
        if not self._actions_enabled:
            return
        try:
            entries = self.app.history.entries()
        except Exception:
            return
        new_idx = self._hist_idx + delta
        if not (0 <= new_idx < len(entries)):
            return
        self._hist_idx = new_idx
        entry = entries[new_idx]
        self.result = entry.result
        self.prompt = entry.prompt
        self.selected_text = entry.selected_text
        self.provider = entry.provider
        self.model = entry.model
        self.label = entry.label
        self.elapsed_s = None
        self._turns = [(entry.selected_text or entry.prompt, entry.result)]
        # Los adjuntos eran de la respuesta con la que se abrió la ventana: no deben viajar
        # a otra entrada del historial (y las entradas con imagen o audio no se regeneran).
        self.attachments = []
        self.media_missing = bool(getattr(entry, "media", False))
        self.incomplete = bool(getattr(entry, "incomplete", False))
        self._sync_incomplete()
        self._regen_btn.configure(state="normal" if self.can_regenerate else "disabled")

        short_lbl = entry.label.split("  ", 1)[-1].strip()
        self.window.title(f"{APP_NAME} — {short_lbl}")
        self._title_lbl.configure(text=f"✦  {short_lbl}")
        self._badge.configure(text=provider_badge(entry.provider, entry.model))

        self.text_widget.configure(state="normal")
        self.text_widget.delete("1.0", tk.END)
        self.text_widget.insert("1.0", entry.result)
        self.text_widget.edit_reset()
        self._apply_markdown_tags()

        self.original_widget.configure(state="normal")
        self.original_widget.delete("1.0", tk.END)
        self.original_widget.insert("1.0", entry.selected_text)
        self.original_widget.configure(state="disabled")

        has_original = bool(entry.selected_text.strip())
        if has_original:
            if not self._original_rb.winfo_ismapped():
                self._original_rb.pack(side=LEFT, before=self._diff_rb)
            if not self._diff_rb.winfo_ismapped():
                self._diff_rb.pack(side=LEFT)
        else:
            self._original_rb.pack_forget()
            self._diff_rb.pack_forget()
            if self.view_var.get() in ("original", "diff"):
                self.view_var.set("result")
        self._switch_view()
        self._words_lbl.configure(text=_word_count_text(entry.selected_text, entry.result))
        self._sync_history_buttons(len(entries))

    @staticmethod
    def _make_text(parent, content: str) -> tk.Text:
        widget = tk.Text(parent, font=(UI_FONT, 10), wrap=tk.WORD, relief="flat",
                         bg=_FM_CARD, fg=_FM_TEXT, insertbackground=_FM_ACCENT,
                         padx=10, pady=10, undo=True)
        widget.insert("1.0", content)
        return widget

    @staticmethod
    def _configure_markdown_tags(widget: tk.Text):
        widget.tag_configure("md_bold", font=(UI_FONT, 10, "bold"), foreground="#ffffff")
        widget.tag_configure("md_heading", font=(UI_FONT, 11, "bold"), foreground=_FM_ACCENT_TEXT)
        widget.tag_configure("md_code", font=(MONO_FONT, 9), background=_FM_BADGE, foreground=_FM_ACCENT_TEXT)

    def _apply_markdown_tags(self):
        w = self.text_widget
        for tag in ("md_bold", "md_heading", "md_code"):
            w.tag_remove(tag, "1.0", tk.END)
        content = w.get("1.0", "end-1c")
        for m in re.finditer(r"```[\s\S]*?```|`[^`\n]+`", content):
            w.tag_add("md_code", f"1.0+{m.start()}c", f"1.0+{m.end()}c")
        for m in re.finditer(r"\*\*[^*\n]+\*\*", content):
            w.tag_add("md_bold", f"1.0+{m.start()}c", f"1.0+{m.end()}c")
        for m in re.finditer(r"(?m)^#{1,3}\s+.+$", content):
            w.tag_add("md_heading", f"1.0+{m.start()}c", f"1.0+{m.end()}c")

    def _render_diff(self):
        w = self.diff_widget
        w.configure(state="normal")
        w.delete("1.0", tk.END)
        previous = ""
        for kind, text in word_diff(self.selected_text, self.text_widget.get("1.0", "end-1c")):
            if kind == "del":
                # Un salto borrado se marca con un símbolo: tachado no se vería.
                text = re.sub(r"\r?\n", "↵ ", text)
            elif kind == "add" and previous and not previous[-1].isspace():
                w.insert(tk.END, " ")
            w.insert(tk.END, text, {"del": "diff_del", "add": "diff_add"}.get(kind, ""))
            previous = text if kind == "del" else ""
        w.configure(state="disabled")

    def _show_widget(self, widget: tk.Text):
        for w in (self.text_widget, self.original_widget, self.diff_widget, self._scroll):
            w.pack_forget()
        self._scroll.pack(side=RIGHT, fill=Y)
        widget.pack(fill=BOTH, expand=True)
        widget.configure(yscrollcommand=self._scroll.set)
        self._scroll.configure(command=widget.yview)

    def _bind_keys(self, win):
        def stop(handler):
            def wrapper(event):
                handler()
                return "break"
            return wrapper

        bindings = {
            f"<{_MOD}-Return>": self._replace_if_enabled,
            f"<{_MOD}-C>": self._copy_if_enabled,       # Ctrl+Shift+C (C mayúscula = con Shift)
            f"<{_MOD}-r>": self._regenerate_if_enabled,
            f"<{_MOD}-R>": self._regenerate_if_enabled,  # con Bloq Mayús
            f"<{_MOD}-o>": self._toggle_view,
            f"<{_MOD}-O>": self._toggle_view,            # con Bloq Mayús
            "<Escape>": self._close,
        }
        for seq, handler in bindings.items():
            win.bind(seq, stop(handler))
            self.text_widget.bind(seq, stop(handler))
            self.original_widget.bind(seq, stop(handler))
            self.diff_widget.bind(seq, stop(handler))

    # ── Vista ───────────────────────────────────────────────
    def _switch_view(self):
        mode = self.view_var.get()
        if mode == "original":
            self._show_widget(self.original_widget)
        elif mode == "diff":
            self._render_diff()
            self._show_widget(self.diff_widget)
        else:
            self._show_widget(self.text_widget)
            self.text_widget.focus_set()

    def _toggle_view(self):
        if not self.selected_text.strip():
            self.view_var.set("result")
            self._switch_view()
            return
        self.view_var.set("original" if self.view_var.get() == "result" else "result")
        self._switch_view()

    # ── Estado ──────────────────────────────────────────────
    def _alive(self) -> bool:
        return bool(self.window and self.window.winfo_exists())

    def _set_actions_enabled(self, enabled: bool):
        self._actions_enabled = enabled
        state = "normal" if enabled else "disabled"
        self._copy_btn.configure(state=state)
        self._refine_btn.configure(state=state)
        self._refine_entry.configure(state=state)
        self._more_btn.configure(state=state)
        self._regen_btn.configure(state="normal" if enabled and self.can_regenerate else "disabled")
        self._replace_btn.configure(state="normal" if enabled and self.can_replace else "disabled")

    def _end_streaming(self):
        self.streaming = False
        self._stop_btn.pack_forget()
        self.text_widget.configure(state="normal", fg=_FM_TEXT)
        self._set_actions_enabled(True)
        self._pack_bar_extras()

    # ── Streaming ───────────────────────────────────────────
    def append_chunk(self, piece: str):
        if not self._alive():
            return
        self.text_widget.configure(state="normal")
        self.text_widget.insert(tk.END, piece)
        self.text_widget.see(tk.END)
        self.text_widget.configure(state="disabled")

    def finish(self, result: str, provider: str, model: str = ""):
        self.result = result
        self.provider = provider
        if model:
            self.model = model
        if not self._alive():
            self.streaming = False
            return
        self._end_streaming()
        self._sync_incomplete()
        self.text_widget.delete("1.0", tk.END)
        self.text_widget.insert("1.0", result)
        self.text_widget.edit_reset()
        self._apply_markdown_tags()
        self._badge.configure(text=provider_badge(provider, self.model))
        self._words_lbl.configure(text=_word_count_text(self.selected_text, result, self.elapsed_s))
        self.text_widget.focus_set()

    def mark_failed(self):
        if not self._alive():
            self.streaming = False
            return
        self.incomplete = True  # la conexión falló con parte del texto ya recibido
        self._end_streaming()
        self._sync_incomplete()
        self._badge.configure(text=tr("result.interrupted"))

    def mark_stopped(self):
        if not self._alive():
            self.streaming = False
            return
        self._end_streaming()
        current = self.text_widget.get("1.0", "end-1c")
        self._words_lbl.configure(text=_word_count_text(self.selected_text, current, self.elapsed_s))
        self._badge.configure(text=tr("result.stopped"))

    def _stop(self):
        self._stop_btn.configure(state="disabled", text=tr("result.stopping"))
        if self._on_stop:
            self._on_stop()

    def _close(self):
        if self.streaming and self._on_stop:
            self._on_stop()
        if self._alive():
            self.window.destroy()

    # ── Acciones ────────────────────────────────────────────
    def _replace_if_enabled(self):
        if self._actions_enabled and self.can_replace:
            self._replace()

    def _copy_if_enabled(self):
        if self._actions_enabled:
            self._copy()

    @property
    def can_regenerate(self) -> bool:
        return bool(self.prompt) and not self.media_missing

    def _regenerate_if_enabled(self):
        if self._actions_enabled and self.can_regenerate:
            self._regenerate()

    def _copy(self):
        text = self.text_widget.get("1.0", "end-1c")
        if ConfigManager.get("rich_paste", False):
            copy_rich_text(text)
        else:
            pyperclip.copy(text)
        self.app.tooltip.show(tr("result.copied"), "success", 2000)

    def _replace(self):
        if not self._actions_enabled or not self.can_replace:
            return
        if self.incomplete and self.selected_text.strip():
            if not _confirm_incomplete(self.window):
                return
        elif not _confirm_replace_selection(self.window, self.selected_text):
            return
        text = self.text_widget.get("1.0", "end-1c")
        self._replace_btn.configure(state="disabled")
        # Se oculta (sin destruir) para que el foco vuelva a la app de origen y el
        # pegado no caiga en esta ventana, que es topmost; si falla, se vuelve a mostrar.
        try:
            self.window.withdraw()
        except tk.TclError:
            pass
        threading.Thread(target=self._do_replace, args=(text,), daemon=True).start()

    def _do_replace(self, text: str):
        success = _paste_to_origin(self.app, self.prev_hwnd, text)
        self.app.schedule(self._finish_replace, success)

    def _finish_replace(self, success: bool):
        """Cierra la ventana solo tras un pegado correcto; si falla, conserva el resultado."""
        if not self._alive():
            return
        if success:
            self.window.destroy()
            return
        self.window.deiconify()
        self.window.lift()
        if self._actions_enabled and self.can_replace:
            self._replace_btn.configure(state="normal")

    def _menu(self, parent) -> tk.Menu:
        return tk.Menu(
            parent, tearoff=0,
            bg=_FM_CARD, fg=_FM_TEXT,
            activebackground=_FM_HOVER, activeforeground=_FM_TEXT,
            disabledforeground=_FM_MUTED,
            bd=1,
        )

    def _build_more_menu(self) -> tk.Menu:
        """Menú «Más»: encadenar, alternar con el original y cerrar."""
        menu = self._menu(self.window)
        actions, _ = load_actions()
        chainable = [
            a for a in actions
            if (a.get("mode", "selection") or "selection") in ("selection", "both")
            and not extract_prompt_inputs(a["prompt"])
        ]
        if chainable:
            chain = self._menu(menu)
            for action in chainable:
                chain.add_command(label=action["label"], command=lambda a=action: self._chain_action(a))
            menu.add_cascade(label=tr("result.chain"), menu=chain)
        if self.selected_text.strip():
            menu.add_command(label=tr("result.toggle_original"), accelerator=shortcut_label("Ctrl+O"),
                             command=self._toggle_view)
        menu.add_separator()
        menu.add_command(label=tr("result.close"), accelerator="Esc", command=self._close)
        return menu

    def _open_more_menu(self):
        if not self._actions_enabled:
            return
        menu = self._build_more_menu()
        try:
            menu.tk_popup(
                self._more_btn.winfo_rootx(),
                self._more_btn.winfo_rooty() + self._more_btn.winfo_height(),
            )
        finally:
            menu.grab_release()

    def _chain_action(self, action: dict):
        current = self.text_widget.get("1.0", "end-1c")
        if not current.strip():
            return
        # La acción encadenada daría por completo un texto al que le falta el final.
        if self.incomplete and not _confirm_incomplete(self.window):
            return
        app_name = get_foreground_app_name(self.prev_hwnd) if self.prev_hwnd else ""
        expanded = expand_prompt_vars(action["prompt"], extra_vars={"app": app_name})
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
        if self._alive():
            self.window.destroy()
        start_ai_action(
            self.app,
            expanded,
            current,
            self.prev_hwnd,
            action["label"],
            **kwargs,
        )

    def _refine(self):
        if not self._actions_enabled:
            return
        instruction = self._refine_var.get().strip()
        if not instruction:
            return
        current = self.text_widget.get("1.0", "end-1c")
        turns = list(self._turns)
        if turns:
            turns[-1] = (turns[-1][0], current)
        else:
            turns = [(self.selected_text or self.prompt, current)]
        sys_prompt = self.prompt or tr("result.refine_prompt")
        self.window.destroy()
        start_ai_action(
            self.app,
            sys_prompt,
            self.selected_text,
            self.prev_hwnd,
            tr("result.refine"),
            status=tr("result.refining"),
            model=self.custom_model,
            temperature=self.temperature,
            strip_markdown=self.strip_markdown,
            history_turns=turns,
            user_input=instruction,
            apply_language=self.apply_language,
            attachments=self.attachments,
        )

    def _regenerate(self):
        self.window.destroy()
        start_ai_action(
            self.app,
            self.prompt,
            self.selected_text,
            self.prev_hwnd,
            self.label,
            status=tr("result.regenerating"),
            model=self.custom_model,
            temperature=self.temperature,
            strip_markdown=self.strip_markdown,
            apply_language=self.apply_language,
            attachments=self.attachments,
        )
