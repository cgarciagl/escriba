"""
Escriba — Dictado por voz.

Graba el micrófono (`plataforma.AudioRecorder`), envía el audio al modelo de IA
como adjunto y pega la transcripción en la app donde estaba el usuario (o la
muestra en `ResultWindow` si no hay ventana de origen).
"""

from __future__ import annotations

import tkinter as tk
from typing import TYPE_CHECKING

import ttkbootstrap as tb
from ttkbootstrap.constants import BOTH, LEFT, RIGHT, X

from escriba.assistant.ai_clients import is_ready, make_attachment
from escriba.assistant.result import start_ai_action
from escriba.core.config import tr
from escriba.core.log import log_exception
from escriba.plataforma import AudioRecorder, AudioUnavailableError, IS_MAC, IS_WINDOWS
from escriba.ui.common import (
    _FM_BG, _FM_BORDER, _FM_DANGER, _FM_MUTED, _FM_TEXT, MONO_FONT, UI_FONT,
    apply_dark_style, position_bottom_right,
)

if TYPE_CHECKING:
    from escriba.app import EscribaApp

MAX_SECONDS = 300  # 5 minutos: el audio va en línea en la petición

DICTATION_PROMPT = (
    "Transcribe the attached audio faithfully, in the language it is spoken. "
    "Fix punctuation and capitalization, remove filler words, false starts and repetitions, "
    "and start a new paragraph where the speaker pauses for long or says 'new paragraph' "
    "(or its equivalent in their language). Return ONLY the transcribed text, with no comments. "
    "If there is no intelligible speech, return an empty line."
)


def recorder_help() -> str:
    """Mensaje para cuando no hay herramienta de grabación disponible."""
    if IS_WINDOWS:
        return tr("dictation.no_mic")
    if IS_MAC:
        return tr("dictation.need_ffmpeg_mac")
    return tr("dictation.need_tool_linux")


def format_elapsed(seconds: float) -> str:
    s = max(0, int(seconds))
    return f"{s // 60}:{s % 60:02d}"


class DictationWindow:
    """Indicador flotante «Grabando…» con Detener (Enter) y Cancelar (Esc)."""

    def __init__(self, app: EscribaApp):
        self.app = app
        self.window: tk.Toplevel | None = None
        self.recorder: AudioRecorder | None = None
        self._prev_hwnd = None
        self._tick_id = None
        self._time_lbl = None

    def start(self, prev_hwnd=None):
        if self.window and self.window.winfo_exists():
            self.window.lift()
            return
        if not is_ready():
            self.app.tooltip.show(
                tr("menu.not_configured"), "warning", duration=None,
                action=(tr("menu.open_config"), self.app.open_config),
            )
            return
        self._prev_hwnd = prev_hwnd
        self.recorder = AudioRecorder()
        try:
            self.recorder.start()
        except AudioUnavailableError as exc:
            log_exception()
            detail = str(exc)
            msg = recorder_help() if detail == "no recorder" else tr("dictation.error", error=detail)
            self.app.tooltip.show(msg, "danger", 8000)
            self.recorder = None
            return
        except Exception as exc:
            log_exception()
            self.app.tooltip.show(tr("dictation.error", error=exc), "danger", 6000)
            self.recorder = None
            return
        self._build()

    def _build(self):
        win = tk.Toplevel(self.app.root)
        self.window = win
        win.overrideredirect(True)
        win.attributes("-topmost", True)
        apply_dark_style(win)
        outer = tk.Frame(win, bg=_FM_BORDER, padx=1, pady=1)
        outer.pack(fill=BOTH, expand=True)
        body = tk.Frame(outer, bg=_FM_BG, padx=12, pady=10)
        body.pack(fill=BOTH, expand=True)

        top = tk.Frame(body, bg=_FM_BG)
        top.pack(fill=X)
        tk.Label(top, text="●", font=(UI_FONT, 12), bg=_FM_BG, fg=_FM_DANGER).pack(side=LEFT)
        tk.Label(top, text=f" {tr('dictation.recording')}", font=(UI_FONT, 10, "bold"),
                 bg=_FM_BG, fg=_FM_TEXT).pack(side=LEFT)
        self._time_lbl = tk.Label(top, text="0:00", font=(MONO_FONT, 10), bg=_FM_BG, fg=_FM_MUTED)
        self._time_lbl.pack(side=RIGHT, padx=(16, 0))
        tk.Label(body, text=tr("dictation.hint"), font=(UI_FONT, 8),
                 bg=_FM_BG, fg=_FM_MUTED).pack(anchor="w", pady=(4, 8))

        btns = tk.Frame(body, bg=_FM_BG)
        btns.pack(fill=X)
        tb.Button(btns, text=tr("dictation.stop"), bootstyle="warning", command=self.finish).pack(
            side=LEFT, padx=(0, 6), ipady=2)
        tb.Button(btns, text=tr("common.cancel"), style="Escriba.TButton", command=self.cancel).pack(
            side=LEFT, ipady=2)

        win.bind("<Return>", lambda e: self.finish())
        win.bind("<Escape>", lambda e: self.cancel())
        position_bottom_right(win)
        win.focus_force()
        self._tick()

    def _tick(self):
        if not self.recorder or not self.recorder.recording or not self.window:
            return
        elapsed = self.recorder.elapsed
        if self._time_lbl is not None:
            self._time_lbl.configure(text=format_elapsed(elapsed))
        if elapsed >= MAX_SECONDS:
            self.finish()
            return
        self._tick_id = self.window.after(250, self._tick)

    def _close_window(self):
        if self.window is not None:
            if self._tick_id:
                try:
                    self.window.after_cancel(self._tick_id)
                except tk.TclError:
                    pass
            try:
                self.window.destroy()
            except tk.TclError:
                pass
        self.window = None
        self._tick_id = None

    def cancel(self):
        self._close_window()
        if self.recorder:
            self.recorder.cancel()
        self.recorder = None

    def finish(self):
        recorder = self.recorder
        self.recorder = None
        self._close_window()
        if recorder is None:
            return
        try:
            wav = recorder.stop()
        except Exception as exc:
            log_exception()
            self.app.tooltip.show(tr("dictation.error", error=exc), "danger", 6000)
            return
        if len(wav) < 2000:  # cabecera WAV + unos pocos milisegundos
            self.app.tooltip.show(tr("dictation.too_short"), "warning", 3500)
            return
        hwnd = self._prev_hwnd
        start_ai_action(
            self.app, DICTATION_PROMPT, tr("dictation.user"), hwnd, tr("dictation.label"),
            status=tr("dictation.transcribing"),
            auto_replace=bool(hwnd),
            temperature=0.0,
            apply_language=False,
            attachments=[make_attachment(wav, "audio/wav")],
            empty_message=tr("dictation.no_speech"),
        )
