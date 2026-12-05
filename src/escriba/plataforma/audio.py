"""
Escriba — Grabación de audio del micrófono para el dictado (sin dependencias nuevas).

- Windows: MCI de `winmm.dll` (`mciSendStringW`), incluido en el sistema.
- Linux: `arecord` (ALSA), `pw-record` (PipeWire) o `parecord` (PulseAudio).
- macOS: `ffmpeg` (AVFoundation) o `rec` (SoX), si están instalados.

Todas las variantes producen un WAV PCM mono de 16 kHz, el formato que aceptan
Gemini y los modelos de OpenAI con entrada de audio.
"""

from __future__ import annotations

import os
import shutil
import signal
import subprocess
import tempfile
import time

SAMPLE_RATE = 16000


class AudioUnavailableError(RuntimeError):
    """No hay forma de grabar audio en este sistema."""


def _unix_command(path: str, is_mac: bool) -> list[str] | None:
    """Comando externo de grabación para macOS/Linux, o None si no hay ninguno."""
    if is_mac:
        if shutil.which("ffmpeg"):
            return ["ffmpeg", "-loglevel", "error", "-y", "-f", "avfoundation", "-i", ":0",
                    "-ac", "1", "-ar", str(SAMPLE_RATE), path]
        if shutil.which("rec"):
            return ["rec", "-q", "-c", "1", "-r", str(SAMPLE_RATE), "-b", "16", path]
        return None
    if shutil.which("arecord"):
        return ["arecord", "-q", "-f", "S16_LE", "-r", str(SAMPLE_RATE), "-c", "1", "-t", "wav", path]
    if shutil.which("pw-record"):
        return ["pw-record", "--rate", str(SAMPLE_RATE), "--channels", "1", "--format", "s16", path]
    if shutil.which("parecord"):
        return ["parecord", f"--rate={SAMPLE_RATE}", "--channels=1", "--file-format=wav", path]
    if shutil.which("ffmpeg"):
        return ["ffmpeg", "-loglevel", "error", "-y", "-f", "pulse", "-i", "default",
                "-ac", "1", "-ar", str(SAMPLE_RATE), path]
    return None


class AudioRecorder:
    """Graba del micrófono a un WAV temporal. `start()` → `stop()` devuelve los bytes."""

    ALIAS = "escriba_rec"

    def __init__(self):
        from escriba.plataforma import IS_MAC, IS_WINDOWS

        self._is_windows = IS_WINDOWS
        self._is_mac = IS_MAC
        self._proc: subprocess.Popen | None = None
        self._path = ""
        self._stderr = None
        self._started_at = 0.0
        self.recording = False

    @property
    def elapsed(self) -> float:
        return time.monotonic() - self._started_at if self.recording else 0.0

    # ── Windows (MCI) ───────────────────────────────────────
    def _mci(self, command: str) -> None:
        import ctypes

        buf = ctypes.create_unicode_buffer(256)
        err = ctypes.windll.winmm.mciSendStringW(command, buf, 255, 0)  # type: ignore[attr-defined]
        if err:
            msg = ctypes.create_unicode_buffer(256)
            ctypes.windll.winmm.mciGetErrorStringW(err, msg, 255)  # type: ignore[attr-defined]
            raise AudioUnavailableError(msg.value or f"MCI error {err}")

    def start(self) -> None:
        if self.recording:
            return
        fd, self._path = tempfile.mkstemp(prefix="escriba_dict_", suffix=".wav")
        os.close(fd)
        if self._is_windows:
            try:
                self._mci(f"close {self.ALIAS}")
            except AudioUnavailableError:
                pass
            try:
                self._mci(f"open new type waveaudio alias {self.ALIAS}")
            except Exception:
                self._cleanup()
                raise
            try:
                self._mci(
                    f"set {self.ALIAS} time format ms bitspersample 16 channels 1 "
                    f"samplespersec {SAMPLE_RATE} bytespersec {SAMPLE_RATE * 2} alignment 2"
                )
                self._mci(f"record {self.ALIAS}")
            except Exception:
                try:
                    self._mci(f"close {self.ALIAS}")
                except AudioUnavailableError:
                    pass
                self._cleanup()
                raise
        else:
            cmd = _unix_command(self._path, self._is_mac)
            if not cmd:
                self._cleanup()
                raise AudioUnavailableError("no recorder")
            # stderr va a un archivo y no a un PIPE: nadie lo lee mientras se graba y, si la
            # herramienta escribe mucho (avisos de ffmpeg, xruns de arecord), el PIPE se
            # llenaría y la grabación se quedaría colgada.
            self._stderr = tempfile.TemporaryFile()
            try:
                self._proc = subprocess.Popen(
                    cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=self._stderr,
                )
            except Exception:
                self._cleanup()
                raise
            time.sleep(0.15)
            if self._proc.poll() is not None:
                err = self._read_stderr()
                self._proc = None
                self._cleanup()
                raise AudioUnavailableError(err.strip() or "recorder exited")
        self._started_at = time.monotonic()
        self.recording = True

    def stop(self) -> bytes:
        """Detiene la grabación y devuelve el WAV (bytes). Borra el archivo temporal."""
        if not self.recording:
            return b""
        self.recording = False
        try:
            if self._is_windows:
                self._mci(f"stop {self.ALIAS}")
                self._mci(f'save {self.ALIAS} "{self._path}"')
                self._mci(f"close {self.ALIAS}")
            elif self._proc is not None:
                # SIGINT deja que la herramienta escriba la cabecera WAV final.
                self._proc.send_signal(signal.SIGINT)
                try:
                    self._proc.wait(timeout=4)
                except subprocess.TimeoutExpired:
                    self._proc.terminate()
                    self._proc.wait(timeout=2)
                self._proc = None
            with open(self._path, "rb") as f:
                return f.read()
        finally:
            self._cleanup()

    def cancel(self) -> None:
        if not self.recording:
            return
        self.recording = False
        try:
            if self._is_windows:
                try:
                    self._mci(f"close {self.ALIAS}")
                except AudioUnavailableError:
                    pass
            elif self._proc is not None:
                self._proc.kill()
                self._proc.wait(timeout=2)
                self._proc = None
        finally:
            self._cleanup()

    def _read_stderr(self) -> str:
        if self._stderr is None:
            return ""
        try:
            self._stderr.seek(0)
            return self._stderr.read(4096).decode("utf-8", "replace")
        except (OSError, ValueError):
            return ""

    def _cleanup(self):
        if self._stderr is not None:
            try:
                self._stderr.close()
            except OSError:
                pass
            self._stderr = None
        if self._path:
            try:
                os.unlink(self._path)
            except OSError:
                pass
            self._path = ""
