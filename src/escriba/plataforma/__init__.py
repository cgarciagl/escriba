"""
Escriba — Capa de plataforma.

Expone una interfaz única para todo lo que depende del sistema operativo; el
resto de la app importa desde aquí y no sabe si corre en Windows o en macOS.

    HotkeyManager(root, callback)   atajo global (start/stop)
    send_copy() / send_paste()      simular copiar/pegar en la app activa
    get_foreground_window()         recordar la ventana/app de origen
    activate_window(handle)         devolverle el foco antes de pegar
    init_app() / bring_app_to_front()
    StartupManager                  inicio automático (is_enabled/enable/disable)
    HOTKEY_LABEL, PRIMARY_MODIFIER_TK, SECRET_BACKEND
"""

from __future__ import annotations

import os
import shutil  # noqa: F401 (parcheado en tests como plataforma.shutil)
import subprocess  # noqa: F401 (parcheado en tests como plataforma.subprocess)
import sys
import time

from escriba.core.log import log_exception

IS_MAC = sys.platform == "darwin"
IS_WINDOWS = sys.platform == "win32"
IS_LINUX = sys.platform.startswith("linux")

if IS_MAC:
    from escriba.plataforma.macos import (  # noqa: F401
        HOTKEY_LABEL,
        HotkeyManager,
        StartupManager,
        activate_window,
        bring_app_to_front,
        get_foreground_app_name,
        get_foreground_window,
        hotkey_permission_denied,
        init_app,
        send_copy,
        send_paste,
    )

    PRIMARY_MODIFIER_TK = "Command"
    SECRET_BACKEND = "keychain"

    def enable_dpi_awareness():
        pass  # macOS gestiona Retina por su cuenta

    def monitor_workarea(x: int, y: int):
        return None  # se usa el tamaño de pantalla que reporta Tk

    def is_wayland() -> bool:
        return False
elif IS_WINDOWS:
    import ctypes

    from escriba.plataforma.hotkey import HotkeyManager  # noqa: F401
    from escriba.plataforma.hotkey import send_ctrl_c as send_copy  # noqa: F401
    from escriba.plataforma.hotkey import send_ctrl_v as send_paste  # noqa: F401
    from escriba.plataforma.startup import StartupManager  # noqa: F401

    HOTKEY_LABEL = "Win + Alt + E"
    PRIMARY_MODIFIER_TK = "Control"
    SECRET_BACKEND = "dpapi"

    def init_app():
        pass

    def enable_dpi_awareness():
        """Declara soporte de DPI para que el texto no se vea borroso con escalado.

        Debe llamarse ANTES de crear la ventana raíz de Tk.
        """
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(2)  # Per-monitor (Windows 8.1+)
        except Exception:
            try:
                ctypes.windll.user32.SetProcessDPIAware()     # Sistema (Vista+)
            except Exception:
                log_exception()

    def monitor_workarea(x: int, y: int):
        """Área de trabajo (sin barra de tareas) del monitor que contiene (x, y)."""
        try:
            import ctypes.wintypes as wt

            class MONITORINFO(ctypes.Structure):
                _fields_ = [("cbSize", wt.DWORD), ("rcMonitor", wt.RECT),
                            ("rcWork", wt.RECT), ("dwFlags", wt.DWORD)]

            user32 = ctypes.windll.user32
            monitor = user32.MonitorFromPoint(wt.POINT(int(x), int(y)), 2)  # MONITOR_DEFAULTTONEAREST
            info = MONITORINFO()
            info.cbSize = ctypes.sizeof(MONITORINFO)
            if not user32.GetMonitorInfoW(monitor, ctypes.byref(info)):
                return None
            r = info.rcWork
            return (r.left, r.top, r.right, r.bottom)
        except Exception:
            return None

    def bring_app_to_front():
        pass

    def get_foreground_window():
        return ctypes.windll.user32.GetForegroundWindow()

    def get_foreground_app_name(handle=None) -> str:
        """Devuelve el nombre del ejecutable (sin .exe, minúsculas) de la ventana activa."""
        try:
            import ctypes.wintypes as wt

            hwnd = handle or get_foreground_window()
            if not hwnd:
                return ""
            pid = wt.DWORD(0)
            ctypes.windll.user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            if not pid.value:
                return ""
            proc = ctypes.windll.kernel32.OpenProcess(0x1000, False, pid.value)  # PROCESS_QUERY_LIMITED_INFORMATION
            if not proc:
                return ""
            try:
                size = wt.DWORD(512)
                buf = ctypes.create_unicode_buffer(512)
                if ctypes.windll.kernel32.QueryFullProcessImageNameW(proc, 0, buf, ctypes.byref(size)):
                    base = os.path.basename(buf.value)
                    return os.path.splitext(base)[0].strip().lower()
            finally:
                ctypes.windll.kernel32.CloseHandle(proc)
        except Exception:
            pass
        return ""

    def activate_window(handle) -> bool:
        """Devuelve el foco a la ventana de origen y confirma que quedó activa."""
        if not handle:
            return False
        user32 = ctypes.windll.user32
        fore_tid = user32.GetWindowThreadProcessId(handle, None)
        cur_tid = ctypes.windll.kernel32.GetCurrentThreadId()
        attach = bool(fore_tid and fore_tid != cur_tid)
        if attach:
            user32.AttachThreadInput(cur_tid, fore_tid, True)
        try:
            user32.SetForegroundWindow(handle)
            user32.BringWindowToTop(handle)
        finally:
            if attach:
                user32.AttachThreadInput(cur_tid, fore_tid, False)
        time.sleep(0.25)
        return user32.GetForegroundWindow() == handle

    def clipboard_has_non_text() -> bool:
        """Indica si el portapapeles tiene contenido no textual (ej. imagen o archivo)."""
        try:
            user32 = ctypes.windll.user32
            if user32.CountClipboardFormats() <= 0:
                return False
            return not (
                user32.IsClipboardFormatAvailable(13)  # CF_UNICODETEXT
                or user32.IsClipboardFormatAvailable(1)  # CF_TEXT
            )
        except Exception:
            log_exception()
            return False

    # Formatos con los que los gestores de contraseñas marcan datos privados.
    # https://learn.microsoft.com/windows/win32/dataxchg/clipboard-formats#cloud-clipboard-and-clipboard-history-formats
    _SENSITIVE_CLIPBOARD_FORMATS = ("ExcludeClipboardContentFromMonitorProcessing", "Clipboard Viewer Ignore")

    def _read_clipboard_dword(fmt: int) -> int | None:
        """Lee un DWORD del portapapeles en el formato dado; None si no se pudo leer."""
        user32 = ctypes.windll.user32
        kernel32 = ctypes.windll.kernel32
        user32.GetClipboardData.argtypes = [ctypes.c_uint]
        user32.GetClipboardData.restype = ctypes.c_void_p
        kernel32.GlobalLock.argtypes = [ctypes.c_void_p]
        kernel32.GlobalLock.restype = ctypes.c_void_p
        kernel32.GlobalUnlock.argtypes = [ctypes.c_void_p]
        kernel32.GlobalUnlock.restype = ctypes.c_int
        kernel32.GlobalSize.argtypes = [ctypes.c_void_p]
        kernel32.GlobalSize.restype = ctypes.c_size_t
        if not user32.OpenClipboard(None):
            return None
        try:
            handle = user32.GetClipboardData(fmt)
            if not handle or kernel32.GlobalSize(handle) < 4:
                return None
            ptr = kernel32.GlobalLock(handle)
            if not ptr:
                return None
            try:
                return ctypes.c_uint32.from_address(ptr).value
            finally:
                kernel32.GlobalUnlock(handle)
        finally:
            user32.CloseClipboard()

    def clipboard_is_sensitive() -> bool:
        """Indica si el contenido del portapapeles viene marcado como privado (p. ej. una contraseña).

        Respeta `ExcludeClipboardContentFromMonitorProcessing`, `Clipboard Viewer Ignore`
        y `CanIncludeInClipboardHistory = 0`, que usan 1Password, Bitwarden, KeePass, etc.
        """
        try:
            user32 = ctypes.windll.user32
            for name in _SENSITIVE_CLIPBOARD_FORMATS:
                fmt = user32.RegisterClipboardFormatW(name)
                if fmt and user32.IsClipboardFormatAvailable(fmt):
                    return True
            fmt = user32.RegisterClipboardFormatW("CanIncludeInClipboardHistory")
            if fmt and user32.IsClipboardFormatAvailable(fmt):
                # 0 = no guardar en historial; si no se puede leer, se trata como privado.
                return _read_clipboard_dword(fmt) != 1
        except Exception:
            log_exception()
            return False
        return False

    def is_wayland() -> bool:
        return False
else:
    from escriba.plataforma.linux import (  # noqa: F401
        HOTKEY_LABEL,
        HotkeyManager,
        StartupManager,
        activate_window,
        bring_app_to_front,
        clipboard_has_non_text,
        clipboard_is_sensitive,
        get_foreground_app_name,
        get_foreground_window,
        has_wayland_tools,
        init_app,
        is_wayland,
        send_copy,
        send_paste,
        wl_copy as _wl_copy,
        wl_paste as _wl_paste,
    )

    PRIMARY_MODIFIER_TK = "Control"
    SECRET_BACKEND = "plain"

    def enable_dpi_awareness():
        pass  # X11 / Tk gestiona el escalado por su cuenta

    def monitor_workarea(x: int, y: int):
        return None  # se usa el tamaño de pantalla que reporta Tk


if not IS_LINUX:
    def has_wayland_tools() -> tuple[bool, bool]:
        return False, False


def clipboard_copy(text: str) -> bool:
    """Copia usando backend nativo Wayland si aplica; False indica usar pyperclip."""
    if IS_LINUX:
        return _wl_copy(text)
    return False


def clipboard_paste() -> str | None:
    """Lee usando backend nativo Wayland si aplica; None indica usar pyperclip."""
    if IS_LINUX:
        return _wl_paste()
    return None


if not IS_MAC:
    def hotkey_permission_denied() -> bool:
        """Solo macOS exige un permiso del sistema para los atajos globales."""
        return False


def hotkey_error_message(hotkey_label: str) -> str:
    """Texto del aviso cuando un atajo global no se pudo registrar."""
    from escriba.core.config import tr

    if hotkey_permission_denied():
        return tr("hotkey.error_permission_mac", hotkey=hotkey_label)
    return tr("hotkey.error", hotkey=hotkey_label)


if IS_MAC:
    def clipboard_has_non_text() -> bool:
        """En macOS no se inspecciona el portapapeles por la limitación documentada de NSPasteboard."""
        return False


if IS_MAC:
    def clipboard_is_sensitive() -> bool:
        """En macOS no se inspecciona el portapapeles: siempre False.

        Excluido a propósito (AGENTS.md, «Decisiones y limitaciones conocidas»): el intento con `NSPasteboard`
        coincidió con caídas intermitentes al arrancar en la CI de macOS sin causa identificada.
        """
        return False


def clamp_to_area(x: int, y: int, width: int, height: int, area) -> tuple[int, int]:
    """Ajusta (x, y) para que una ventana de width×height quepa dentro de area.

    area = (izquierda, arriba, derecha, abajo). Si la ventana no cabe a la
    derecha/abajo del punto, se desplaza hacia dentro del área.
    """
    left, top, right, bottom = area
    x = max(left, min(x, right - width))
    y = max(top, min(y, bottom - height))
    return int(x), int(y)


def tk_shortcut(windows_key: str, mac_key: str | None = None) -> str:
    """Secuencia Tk con el modificador principal: Control en Windows, Command en macOS."""
    return f"<{PRIMARY_MODIFIER_TK}-{mac_key if (IS_MAC and mac_key) else windows_key}>"


def shortcut_label(text: str) -> str:
    """Convierte "Ctrl+Enter" en "⌘↩" en macOS; en Windows lo deja igual."""
    if not IS_MAC:
        return text
    symbols = {"ctrl": "⌘", "cmd": "⌘", "command": "⌘", "alt": "⌥", "shift": "⇧",
               "enter": "↩", "espacio": "Espacio"}
    return "".join(symbols.get(p.strip().lower(), p.strip().upper()) for p in text.split("+"))


def format_hotkey_label(hotkey: str | None) -> str:
    """Formatea un atajo global como 'Win+Alt+E' para mostrarlo en la UI."""
    raw = (hotkey or "").strip()
    if not raw:
        return HOTKEY_LABEL
    parts = [p.strip() for p in raw.split("+") if p.strip()]
    if not parts:
        return HOTKEY_LABEL
    if IS_MAC:
        mac_map = {
            "ctrl": "⌃", "control": "⌃",
            "cmd": "⌘", "command": "⌘",
            "alt": "⌥", "option": "⌥",
            "shift": "⇧",
            "space": "Espacio", "espacio": "Espacio",
            "printscreen": "ImprPant", "print_screen": "ImprPant",
            "prtsc": "ImprPant", "prtscn": "ImprPant", "imprpant": "ImprPant",
        }
        return " + ".join(mac_map.get(p.lower(), p.upper()) for p in parts)
    win_map = {
        "ctrl": "Ctrl", "control": "Ctrl",
        "alt": "Alt", "option": "Alt",
        "shift": "Shift",
        "win": "Win", "super": "Super" if IS_LINUX else "Win",
        "space": "Espacio", "espacio": "Espacio",
        "printscreen": "ImprPant", "print_screen": "ImprPant",
        "prtsc": "ImprPant", "prtscn": "ImprPant", "imprpant": "ImprPant",
    }
    return " + ".join(win_map.get(p.lower(), p.upper() if len(p) == 1 else p.capitalize()) for p in parts)


def active_hotkey_label() -> str:
    """Devuelve el atajo global configurado formateado para la plataforma actual."""
    try:
        from escriba.core.config import ConfigManager

        return format_hotkey_label(ConfigManager.get("hotkey"))
    except Exception:
        return HOTKEY_LABEL


_INSTANCE_LOCK = None


def acquire_single_instance(name: str = "Escriba") -> bool:
    """Asegura una única instancia en ejecución. Devuelve False si ya hay otra activa."""
    global _INSTANCE_LOCK
    if _INSTANCE_LOCK is not None:
        return True

    if IS_WINDOWS:
        try:
            import ctypes as _ctypes

            kernel32 = _ctypes.windll.kernel32
            handle = kernel32.CreateMutexW(None, False, f"Local\\{name}_SingleInstance")
            last_err = kernel32.GetLastError()
            if last_err == 183:  # ERROR_ALREADY_EXISTS
                if handle:
                    kernel32.CloseHandle(handle)
                return False
            _INSTANCE_LOCK = handle
            return True
        except Exception:
            return True

    try:
        import fcntl
        import tempfile

        lock_path = f"{tempfile.gettempdir()}/{name.lower()}.lock"
        fh = open(lock_path, "a+", encoding="utf-8")
        try:
            fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            fh.close()
            return False
        _INSTANCE_LOCK = fh
        return True
    except Exception:
        return True


def release_single_instance():
    """Libera el bloqueo de instancia única al cerrar la app."""
    global _INSTANCE_LOCK
    if _INSTANCE_LOCK is None:
        return
    try:
        if IS_WINDOWS:
            import ctypes as _ctypes

            _ctypes.windll.kernel32.CloseHandle(_INSTANCE_LOCK)
        else:
            import fcntl

            fcntl.flock(_INSTANCE_LOCK.fileno(), fcntl.LOCK_UN)
            _INSTANCE_LOCK.close()
    except Exception:
        pass
    finally:
        _INSTANCE_LOCK = None

# ─────────────────────────────────────────────────────────────
# Re-exportación de submódulos de dominio (fachada pública única)
# ─────────────────────────────────────────────────────────────
from escriba.plataforma.apps import (  # noqa: E402, F401
    _CREATE_NO_WINDOW,
    _DESKTOP_FIELD_RE,
    _IGNORED_APP_PREFIXES,
    _discover_linux_apps,
    _discover_macos_apps,
    _discover_windows_app_paths,
    _discover_windows_apps,
    _discover_windows_start_menu,
    _discover_windows_uwp_apps,
    _find_editor_executable,
    _is_ignored_app_name,
    _parse_desktop_file,
    _parse_windows_start_apps_json,
    discover_installed_apps,
    launch_app,
    open_folder,
    open_path,
    run_system_command,
)
from escriba.plataforma.clipboard import (  # noqa: E402, F401
    _IMAGE_EXTS,
    _build_win_cf_html,
    _inline_md_to_html,
    _win_clipboard_api,
    _win_set_clipboard,
    copy_image_to_clipboard,
    copy_rich_text,
    get_clipboard_image,
    markdown_to_html,
)
from escriba.plataforma.screen import (  # noqa: E402, F401
    capture_screen,
    virtual_screen_geometry,
)
from escriba.plataforma.audio import (  # noqa: E402, F401
    AudioRecorder,
    AudioUnavailableError,
)
