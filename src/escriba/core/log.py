"""
Escriba — Registro de errores (`escriba.log`) y diagnóstico para compartir.

Regla de privacidad: el registro NUNCA contiene textos del usuario, respuestas de la IA,
claves ni rutas personales. Por eso no se escribe el mensaje de una excepción (puede citar
el texto enviado o la respuesta del servidor): solo su tipo, un detalle seguro (código HTTP,
errno…) y los puntos del código por los que pasó. Usa siempre `log_exception()` y
`log_event()`; el texto de `log_event()` debe ser fijo o de datos técnicos.
"""

from __future__ import annotations

import faulthandler
import logging
import os
import platform
import re
import subprocess
import sys
import threading
import time
from logging.handlers import RotatingFileHandler

from escriba.core.constants import APP_NAME, APP_VERSION, CONFIG_DIR

LOG_FILE = os.path.join(CONFIG_DIR, "escriba.log")
CRASH_FILE = os.path.join(CONFIG_DIR, "crash.log")  # caídas nativas (segfault) en macOS y Linux

MAX_BYTES = 512 * 1024
REPORT_LINES = 150
_REPEAT_WINDOW_S = 60.0  # un mismo error (p. ej. en un sondeo) se anota como mucho una vez por minuto
_MAX_FRAMES = 10

_logger = logging.getLogger("escriba")
_logger.addHandler(logging.NullHandler())
_logger.setLevel(logging.INFO)
_logger.propagate = False

_lock = threading.Lock()
_recent: dict[tuple, float] = {}
_crash_stream = None

# Excepciones cuyo mensaje habla del código o del sistema, no del contenido del usuario.
_SAFE_MESSAGE_TYPES = {
    "TclError", "ImportError", "ModuleNotFoundError", "AttributeError", "NameError", "AudioUnavailableError",
}
_QUOTED_RE = re.compile(r'"(?!\.)[^"]*"')


class _PrivateRotatingHandler(RotatingFileHandler):
    """Archivo rotatorio legible solo por el usuario (0600 fuera de Windows)."""

    def _open(self):
        stream = super()._open()
        if os.name != "nt":
            try:
                os.chmod(self.baseFilename, 0o600)
            except OSError:
                pass
        return stream

    def handleError(self, record):
        """Un fallo al escribir el registro (disco lleno, permisos) no debe afectar a la app."""


# ─────────────────────────────────────────────────────────────
# Descripción segura de excepciones
# ─────────────────────────────────────────────────────────────
def _safe_detail(exc: BaseException) -> str:
    status = getattr(getattr(exc, "response", None), "status_code", None)
    if isinstance(status, int):
        return f"HTTP {status}"
    if isinstance(exc, subprocess.CalledProcessError):
        return f"código {exc.returncode}"
    if type(exc).__name__ in _SAFE_MESSAGE_TYPES:
        return _anonymize(_QUOTED_RE.sub('"…"', " ".join(str(exc).split())))[:200]
    if isinstance(exc, OSError) and isinstance(exc.errno, int):
        return f"errno {exc.errno}"
    return ""


def _frames(tb) -> list[str]:
    out = []
    while tb is not None:
        code = tb.tb_frame.f_code
        path = code.co_filename.replace("\\", "/")
        _, sep, tail = path.rpartition("/escriba/")
        name = f"escriba/{tail}" if sep else path.rpartition("/")[2]
        out.append(f"{name}:{tb.tb_lineno} {code.co_name}")
        tb = tb.tb_next
    return out[-_MAX_FRAMES:]


def describe_exception(exc: BaseException) -> str:
    """Tipo, detalle seguro y recorrido de la excepción y de sus causas (sin mensajes)."""
    parts = []
    seen: set[int] = set()
    current: BaseException | None = exc
    while current is not None and id(current) not in seen and len(parts) < 3:
        seen.add(id(current))
        detail = _safe_detail(current)
        text = type(current).__name__ + (f" ({detail})" if detail else "")
        frames = _frames(current.__traceback__)
        if frames:
            text += "\n    " + "\n    ".join(frames)
        parts.append(text)
        current = current.__cause__ or (None if current.__suppress_context__ else current.__context__)
    return "\n  causa: ".join(parts)


# ─────────────────────────────────────────────────────────────
# Escritura
# ─────────────────────────────────────────────────────────────
def log_event(message: str, level: int = logging.WARNING):
    """Anota un suceso técnico. No pasar nunca texto del usuario ni de la IA."""
    _logger.log(level, "%s", message)


def log_exception(exc: BaseException | None = None, level: int = logging.WARNING):
    """Anota la excepción dada o, dentro de un `except`, la que se está tratando. Nunca lanza."""
    try:
        exc = exc or sys.exc_info()[1]
        if exc is None:
            return
        text = describe_exception(exc)
        now = time.monotonic()
        key = (text, level)
        with _lock:
            last = _recent.get(key)
            if last is not None and now - last < _REPEAT_WINDOW_S:
                return
            if len(_recent) > 200:
                _recent.clear()
            _recent[key] = now
        _logger.log(level, "%s", text)
    except Exception:
        pass


def _on_uncaught(exc_type, exc, tb):
    if not issubclass(exc_type, (KeyboardInterrupt, SystemExit)):
        log_exception(exc, logging.ERROR)
    sys.__excepthook__(exc_type, exc, tb)


def _on_thread_uncaught(args):
    if args.exc_value is not None and not issubclass(args.exc_type, SystemExit):
        log_exception(args.exc_value, logging.ERROR)
    threading.__excepthook__(args)


def install_tk_hook(root):
    """Anota los errores de los callbacks de Tk, que sin consola se perderían."""
    previous = root.report_callback_exception

    def report(exc_type, exc, tb):
        log_exception(exc, logging.ERROR)
        previous(exc_type, exc, tb)

    root.report_callback_exception = report


def _enable_crash_log():
    # En Windows faulthandler también anota excepciones nativas ya controladas (COM), que
    # llenarían el archivo de falsas caídas. Si ya está activo (CI), se respeta su salida.
    global _crash_stream
    if sys.platform == "win32" or faulthandler.is_enabled():
        return
    mode = "a"
    if os.path.exists(CRASH_FILE) and os.path.getsize(CRASH_FILE) > MAX_BYTES:
        mode = "w"
    _crash_stream = open(CRASH_FILE, mode, encoding="utf-8")
    os.chmod(CRASH_FILE, 0o600)
    faulthandler.enable(_crash_stream, all_threads=True)


def setup_logging():
    """Activa el registro en disco y la captura de errores no controlados."""
    if any(isinstance(h, _PrivateRotatingHandler) for h in _logger.handlers):
        return
    try:
        os.makedirs(CONFIG_DIR, exist_ok=True)
        handler = _PrivateRotatingHandler(LOG_FILE, maxBytes=MAX_BYTES, backupCount=1, encoding="utf-8")
        handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
        _logger.addHandler(handler)
        _enable_crash_log()
    except OSError:
        pass  # carpeta sin permisos: la app funciona igual, sin registro
    sys.excepthook = _on_uncaught
    threading.excepthook = _on_thread_uncaught
    log_event(f"{APP_NAME} {APP_VERSION} iniciado en {platform.platform()}", logging.INFO)


# ─────────────────────────────────────────────────────────────
# Diagnóstico
# ─────────────────────────────────────────────────────────────
def _anonymize(text: str) -> str:
    """Sustituye la carpeta personal (que suele llevar el nombre del usuario) por `~`."""
    home = os.path.expanduser("~")
    if len(home) < 4:
        return text
    for variant in {home, home.replace("\\", "/")}:
        text = re.sub(re.escape(variant), "~", text, flags=re.IGNORECASE)
    return text


def _tail(path: str, lines: int) -> str:
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            return "".join(f.readlines()[-lines:]).strip()
    except OSError:
        return ""


def diagnostic_report(details: dict[str, str] | None = None) -> str:
    """Texto listo para pegar en un reporte: entorno, ajustes técnicos y últimas líneas del registro."""
    info = {
        "Version": f"{APP_VERSION} ({'build' if getattr(sys, 'frozen', False) else 'source'})",
        "System": f"{platform.platform()} · {platform.machine()}",
        "Python": platform.python_version(),
        **(details or {}),
    }
    parts = [f"{APP_NAME} — diagnostic"]
    parts += [f"{key}: {value}" for key, value in info.items()]
    parts += ["", "--- escriba.log ---", _tail(LOG_FILE, REPORT_LINES) or "(empty)"]
    crash = _tail(CRASH_FILE, 60)
    if crash:
        parts += ["", "--- crash.log ---", crash]
    return _anonymize("\n".join(parts))
