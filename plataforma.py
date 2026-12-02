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

import html
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import time

IS_MAC = sys.platform == "darwin"
IS_WINDOWS = sys.platform == "win32"
IS_LINUX = sys.platform.startswith("linux")

if IS_MAC:
    from macos import (  # noqa: F401
        HOTKEY_LABEL,
        HotkeyManager,
        StartupManager,
        activate_window,
        bring_app_to_front,
        clipboard_is_sensitive,
        get_foreground_app_name,
        get_foreground_window,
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

    from hotkey import HotkeyManager  # noqa: F401
    from hotkey import send_ctrl_c as send_copy  # noqa: F401
    from hotkey import send_ctrl_v as send_paste  # noqa: F401
    from startup import StartupManager  # noqa: F401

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
                pass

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

    def activate_window(handle) -> None:
        """Devuelve el foco a la ventana de origen (AttachThreadInput + SetForegroundWindow)."""
        if not handle:
            return
        user32 = ctypes.windll.user32
        fore_tid = user32.GetWindowThreadProcessId(handle, None)
        cur_tid = ctypes.windll.kernel32.GetCurrentThreadId()
        attach = bool(fore_tid and fore_tid != cur_tid)
        if attach:
            user32.AttachThreadInput(cur_tid, fore_tid, True)
        user32.SetForegroundWindow(handle)
        user32.BringWindowToTop(handle)
        if attach:
            user32.AttachThreadInput(cur_tid, fore_tid, False)
        time.sleep(0.25)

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
            return False
        return False

    def is_wayland() -> bool:
        return False
else:
    from linux_platform import (  # noqa: F401
        HOTKEY_LABEL,
        HotkeyManager,
        StartupManager,
        activate_window,
        bring_app_to_front,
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


if not IS_WINDOWS:
    def clipboard_has_non_text() -> bool:
        """Indica si el portapapeles contiene datos no textuales."""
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
        from config import ConfigManager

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


def _inline_md_to_html(line: str) -> str:
    escaped = html.escape(line)
    escaped = re.sub(r"`([^`\n]+)`", r"<code>\1</code>", escaped)
    escaped = re.sub(r"\*\*([^*\n]+)\*\*", r"<strong>\1</strong>", escaped)
    escaped = re.sub(r"(?<!\*)\*([^*\n]+)\*(?!\*)", r"<em>\1</em>", escaped)
    return escaped


def markdown_to_html(text: str) -> str:
    """Convierte Markdown básico (encabezados, listas, negritas, código) a HTML limpio."""
    lines = (text or "").splitlines()
    out: list[str] = []
    in_code = False
    list_tag: str | None = None

    def _close_list():
        nonlocal list_tag
        if list_tag:
            out.append(f"</{list_tag}>")
            list_tag = None

    for line in lines:
        if line.strip().startswith("```"):
            _close_list()
            if in_code:
                out.append("</code></pre>")
                in_code = False
            else:
                out.append("<pre><code>")
                in_code = True
            continue
        if in_code:
            out.append(html.escape(line) + "\n")
            continue

        heading = re.match(r"^(#{1,3})\s+(.+)$", line)
        if heading:
            _close_list()
            lvl = len(heading.group(1))
            out.append(f"<h{lvl}>{_inline_md_to_html(heading.group(2).strip())}</h{lvl}>")
            continue

        ul = re.match(r"^\s*[-*•]\s+(.+)$", line)
        if ul:
            if list_tag != "ul":
                _close_list()
                list_tag = "ul"
                out.append("<ul>")
            out.append(f"<li>{_inline_md_to_html(ul.group(1))}</li>")
            continue

        ol = re.match(r"^\s*\d+[.)]\s+(.+)$", line)
        if ol:
            if list_tag != "ol":
                _close_list()
                list_tag = "ol"
                out.append("<ol>")
            out.append(f"<li>{_inline_md_to_html(ol.group(1))}</li>")
            continue

        _close_list()
        if line.strip():
            out.append(f"<p>{_inline_md_to_html(line)}</p>")

    _close_list()
    if in_code:
        out.append("</code></pre>")
    return "\n".join(out)


def _build_win_cf_html(fragment: str) -> bytes:
    header_tpl = (
        "Version:0.9\r\n"
        "StartHTML:{start_html:08d}\r\n"
        "EndHTML:{end_html:08d}\r\n"
        "StartFragment:{start_frag:08d}\r\n"
        "EndFragment:{end_frag:08d}\r\n"
    )
    prefix = "<html>\r\n<body>\r\n<!--StartFragment-->"
    suffix = "<!--EndFragment-->\r\n</body>\r\n</html>"
    frag_bytes = fragment.encode("utf-8")
    dummy = header_tpl.format(start_html=0, end_html=0, start_frag=0, end_frag=0).encode("utf-8")
    start_html = len(dummy)
    start_frag = start_html + len(prefix.encode("utf-8"))
    end_frag = start_frag + len(frag_bytes)
    end_html = end_frag + len(suffix.encode("utf-8"))
    header = header_tpl.format(
        start_html=start_html, end_html=end_html,
        start_frag=start_frag, end_frag=end_frag,
    ).encode("utf-8")
    return header + prefix.encode("utf-8") + frag_bytes + suffix.encode("utf-8") + b"\x00"


def copy_rich_text(plain_text: str, html_text: str | None = None) -> bool:
    """Copia texto plano y HTML simultáneamente al portapapeles; vuelve a texto plano si falla."""
    fragment = markdown_to_html(plain_text) if html_text is None else html_text
    if IS_WINDOWS:
        try:
            import ctypes as _ctypes

            user32 = _ctypes.windll.user32
            kernel32 = _ctypes.windll.kernel32
            html_bytes = _build_win_cf_html(fragment)
            uni_bytes = (plain_text or "").encode("utf-16-le") + b"\x00\x00"
            html_fmt = user32.RegisterClipboardFormatW("HTML Format")

            def _alloc(raw: bytes):
                h = kernel32.GlobalAlloc(0x0002, len(raw))
                if not h:
                    return None
                ptr = kernel32.GlobalLock(h)
                if not ptr:
                    kernel32.GlobalFree(h)
                    return None
                _ctypes.memmove(ptr, raw, len(raw))
                kernel32.GlobalUnlock(h)
                return h

            if user32.OpenClipboard(None):
                try:
                    user32.EmptyClipboard()
                    h_uni = _alloc(uni_bytes)
                    if h_uni:
                        user32.SetClipboardData(13, h_uni)
                    if html_fmt:
                        h_html = _alloc(html_bytes)
                        if h_html:
                            user32.SetClipboardData(html_fmt, h_html)
                    return True
                finally:
                    user32.CloseClipboard()
        except Exception:
            pass
    elif IS_MAC:
        try:
            from AppKit import NSPasteboard, NSPasteboardTypeHTML, NSPasteboardTypeString

            pb = NSPasteboard.generalPasteboard()
            pb.clearContents()
            pb.declareTypes_owner_([NSPasteboardTypeHTML, NSPasteboardTypeString], None)
            pb.setString_forType_(fragment, NSPasteboardTypeHTML)
            pb.setString_forType_(plain_text, NSPasteboardTypeString)
            return True
        except Exception:
            pass

    elif IS_LINUX and is_wayland():
        if _wl_copy(plain_text, html_text=fragment):
            return True

    if clipboard_copy(plain_text):
        return False
    import pyperclip
    pyperclip.copy(plain_text)
    return False


# ─────────────────────────────────────────────────────────────
# Lanzador de aplicaciones y comandos del sistema (estilo Ueli)
# ─────────────────────────────────────────────────────────────
_CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
_DESKTOP_FIELD_RE = re.compile(r"%[fFuUdDnNickvm]")
_IGNORED_APP_PREFIXES = ("uninstall", "desinstalar", "remove ", "eliminar ")


def _is_ignored_app_name(name: str) -> bool:
    low = (name or "").strip().lower()
    if not low:
        return True
    if low.startswith(_IGNORED_APP_PREFIXES):
        return True
    if low.endswith(" uninstall") or low.endswith(" uninstaller"):
        return True
    return False


def _discover_windows_start_menu(dirs: list[str] | None = None) -> list[dict]:
    """Escanea accesos directos del Menú Inicio de Windows (.lnk, .url, .appref-ms, .exe)."""
    if dirs is None:
        dirs = []
        for env_var in ("PROGRAMDATA", "APPDATA"):
            base = os.environ.get(env_var)
            if base:
                dirs.append(os.path.join(base, "Microsoft", "Windows", "Start Menu", "Programs"))
    valid_exts = {".lnk", ".url", ".appref-ms", ".exe"}
    found: list[dict] = []
    seen: set[str] = set()
    for root_dir in dirs:
        if not root_dir or not os.path.isdir(root_dir):
            continue
        for cur_root, _, files in os.walk(root_dir):
            rel = os.path.relpath(cur_root, root_dir)
            folder_hint = "" if rel == "." else rel.replace("\\", " / ")
            for fname in files:
                stem, ext = os.path.splitext(fname)
                if ext.lower() not in valid_exts:
                    continue
                if _is_ignored_app_name(stem):
                    continue
                key = stem.strip().lower()
                if key in seen:
                    continue
                seen.add(key)
                full_path = os.path.join(cur_root, fname)
                found.append({
                    "id": f"app:{key}",
                    "name": stem.strip(),
                    "target": full_path,
                    "kind": "app",
                    "subtitle": folder_hint or full_path,
                    "keywords": folder_hint,
                })
    return found


def _parse_windows_start_apps_json(raw_json: str) -> list[dict]:
    """Convierte la salida JSON de `Get-StartApps` en entradas del lanzador."""
    text = (raw_json or "").strip()
    if not text:
        return []
    try:
        data = json.loads(text)
    except Exception:
        return []
    if isinstance(data, dict):
        data = [data]
    if not isinstance(data, list):
        return []
    out: list[dict] = []
    for entry in data:
        if not isinstance(entry, dict):
            continue
        name = str(entry.get("Name") or "").strip()
        app_id = str(entry.get("AppID") or "").strip()
        if not name or not app_id or _is_ignored_app_name(name):
            continue
        out.append({
            "id": f"uwp:{app_id.lower()}",
            "name": name,
            "target": app_id,
            "kind": "uwp",
            "subtitle": "Windows App",
            "keywords": app_id,
        })
    return out


def _discover_windows_uwp_apps() -> list[dict]:
    """Obtiene aplicaciones UWP/MSIX/Store vía PowerShell `Get-StartApps`."""
    try:
        res = subprocess.run(
            [
                "powershell", "-NoProfile", "-NonInteractive", "-Command",
                "[Console]::OutputEncoding = [System.Text.Encoding]::UTF8; "
                "Get-StartApps | ConvertTo-Json -Compress",
            ],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            timeout=6, creationflags=_CREATE_NO_WINDOW,
        )
        if res.returncode == 0 and res.stdout:
            return _parse_windows_start_apps_json(res.stdout)
    except Exception:
        pass
    return []


def _discover_windows_app_paths() -> list[dict]:
    """Lee ejecutables registrados en HKLM/HKCU App Paths de Windows."""
    try:
        import winreg
    except Exception:
        return []
    out: list[dict] = []
    subkey_path = r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths"
    for hive in (getattr(winreg, "HKEY_LOCAL_MACHINE", None), getattr(winreg, "HKEY_CURRENT_USER", None)):
        if hive is None:
            continue
        try:
            with winreg.OpenKey(hive, subkey_path) as root_key:
                idx = 0
                while True:
                    try:
                        exe_name = winreg.EnumKey(root_key, idx)
                        idx += 1
                    except OSError:
                        break
                    try:
                        with winreg.OpenKey(root_key, exe_name) as app_key:
                            val, _ = winreg.QueryValueEx(app_key, "")
                    except OSError:
                        continue
                    target = os.path.expandvars(str(val or "").strip().strip('"'))
                    if not target or not os.path.isfile(target):
                        continue
                    stem = os.path.splitext(exe_name)[0].strip()
                    if _is_ignored_app_name(stem):
                        continue
                    out.append({
                        "id": f"app:{stem.lower()}",
                        "name": stem,
                        "target": target,
                        "kind": "app",
                        "subtitle": target,
                        "keywords": exe_name,
                    })
        except OSError:
            continue
    return out


def _discover_windows_apps() -> list[dict]:
    merged: dict[str, dict] = {}
    for entry in _discover_windows_start_menu():
        merged[entry["name"].lower()] = entry
    for entry in _discover_windows_uwp_apps():
        merged.setdefault(entry["name"].lower(), entry)
    for entry in _discover_windows_app_paths():
        merged.setdefault(entry["name"].lower(), entry)
    return sorted(merged.values(), key=lambda a: a["name"].lower())


def _discover_macos_apps(dirs: list[str] | None = None) -> list[dict]:
    """Escanea paquetes .app en las carpetas estándar de macOS."""
    if dirs is None:
        dirs = [
            "/Applications",
            "/System/Applications",
            "/System/Applications/Utilities",
            os.path.expanduser("~/Applications"),
        ]
    found: dict[str, dict] = {}
    for base in dirs:
        if not base or not os.path.isdir(base):
            continue
        try:
            entries = os.listdir(base)
        except OSError:
            continue
        for item in entries:
            full = os.path.join(base, item)
            if item.endswith(".app") and os.path.isdir(full):
                name = item[:-4].strip()
                if name and name.lower() not in found:
                    found[name.lower()] = {
                        "id": f"app:{name.lower()}",
                        "name": name,
                        "target": full,
                        "kind": "app",
                        "subtitle": base,
                        "keywords": "",
                    }
            elif os.path.isdir(full) and not item.startswith("."):
                try:
                    sub_entries = os.listdir(full)
                except OSError:
                    continue
                for sub in sub_entries:
                    if sub.endswith(".app"):
                        sub_full = os.path.join(full, sub)
                        name = sub[:-4].strip()
                        if name and name.lower() not in found:
                            found[name.lower()] = {
                                "id": f"app:{name.lower()}",
                                "name": name,
                                "target": sub_full,
                                "kind": "app",
                                "subtitle": full,
                                "keywords": item,
                            }
    return sorted(found.values(), key=lambda a: a["name"].lower())


def _parse_desktop_file(path: str) -> dict | None:
    """Extrae Name y Exec de un archivo .desktop de Linux (XDG)."""
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            lines = fh.readlines()
    except OSError:
        return None
    in_section = False
    fields: dict[str, str] = {}
    for raw in lines:
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("["):
            if in_section:
                break
            in_section = line == "[Desktop Entry]"
            continue
        if not in_section or "=" not in line:
            continue
        k, v = line.split("=", 1)
        fields.setdefault(k.strip(), v.strip())
    if fields.get("Type") != "Application":
        return None
    if fields.get("NoDisplay", "").lower() == "true" or fields.get("Hidden", "").lower() == "true":
        return None
    name = fields.get("Name", "").strip()
    exec_cmd = fields.get("Exec", "").strip()
    if not name or not exec_cmd:
        return None
    generic = fields.get("GenericName", "").strip()
    keywords = fields.get("Keywords", "").replace(";", " ").strip()
    return {
        "id": f"app:{name.lower()}",
        "name": name,
        "target": exec_cmd,
        "kind": "app",
        "subtitle": generic or os.path.basename(path),
        "keywords": f"{generic} {keywords}".strip(),
    }


def _discover_linux_apps(dirs: list[str] | None = None) -> list[dict]:
    """Escanea archivos .desktop en directorios estándar de aplicaciones XDG."""
    if dirs is None:
        dirs = [
            os.path.expanduser("~/.local/share/applications"),
            "/usr/local/share/applications",
            "/usr/share/applications",
            "/var/lib/flatpak/exports/share/applications",
            "/var/lib/snapd/desktop/applications",
        ]
    found: dict[str, dict] = {}
    for base in dirs:
        if not base or not os.path.isdir(base):
            continue
        for cur_root, _, files in os.walk(base):
            for fname in files:
                if not fname.endswith(".desktop"):
                    continue
                entry = _parse_desktop_file(os.path.join(cur_root, fname))
                if entry and entry["name"].lower() not in found:
                    found[entry["name"].lower()] = entry
    return sorted(found.values(), key=lambda a: a["name"].lower())


def discover_installed_apps() -> list[dict]:
    """Devuelve las aplicaciones instaladas en el sistema operativo actual."""
    if IS_WINDOWS:
        return _discover_windows_apps()
    if IS_MAC:
        return _discover_macos_apps()
    return _discover_linux_apps()


def launch_app(app_entry: dict, as_admin: bool = False) -> None:
    """Abre una aplicación descubierta o un programa portable/personalizado."""
    target = str(app_entry.get("target") or "").strip()
    if not target:
        raise ValueError("Aplicación sin destino válido.")
    kind = app_entry.get("kind", "app")
    raw_args = str(app_entry.get("args") or "").strip()
    if IS_WINDOWS:
        if kind == "uwp":
            subprocess.Popen(
                ["explorer.exe", f"shell:AppsFolder\\{target}"],
                creationflags=_CREATE_NO_WINDOW,
            )
            return
        cwd = os.path.dirname(target) if os.path.isfile(target) else None
        if as_admin:
            import ctypes as _ctypes

            ret = _ctypes.windll.shell32.ShellExecuteW(
                None, "runas", target, raw_args or None, cwd or None, 1
            )
            if isinstance(ret, int) and ret <= 32 and ret != 5:
                raise OSError(f"ShellExecuteW(runas) falló con código {ret}")
            return
        if raw_args:
            if target.lower().endswith(".lnk"):
                import ctypes as _ctypes

                ret = _ctypes.windll.shell32.ShellExecuteW(
                    None, "open", target, raw_args, cwd or None, 1
                )
                if isinstance(ret, int) and ret <= 32:
                    raise OSError(f"ShellExecuteW(open) falló con código {ret}")
                return
            extra_args = shlex.split(raw_args, posix=False)
            subprocess.Popen([target, *extra_args], cwd=cwd or None)
        elif kind == "custom" and target.lower().endswith(".exe") and os.path.isfile(target):
            subprocess.Popen([target], cwd=cwd or None)
        else:
            os.startfile(target)  # type: ignore[attr-defined]
    elif IS_MAC:
        cmd = ["open", "-a", target]
        if raw_args:
            cmd.extend(["--args", *shlex.split(raw_args)])
        subprocess.Popen(cmd, start_new_session=True)
    else:
        cleaned = _DESKTOP_FIELD_RE.sub("", target).strip()
        cmd = shlex.split(cleaned)
        if not cmd:
            raise ValueError("Comando Exec vacío.")
        if raw_args:
            cmd.extend(shlex.split(raw_args))
        cwd = os.path.dirname(cmd[0]) if kind == "custom" and os.path.isfile(cmd[0]) else None
        subprocess.Popen(cmd, cwd=cwd or None, start_new_session=True)


def run_system_command(command_id: str) -> None:
    """Ejecuta un comando de energía/sesión del sistema (shutdown, restart, sleep, lock, sign_out)."""
    if IS_WINDOWS:
        if command_id == "shutdown":
            subprocess.Popen(["shutdown", "/s", "/t", "0"], creationflags=_CREATE_NO_WINDOW)
        elif command_id == "restart":
            subprocess.Popen(["shutdown", "/r", "/t", "0"], creationflags=_CREATE_NO_WINDOW)
        elif command_id == "sleep":
            import ctypes as _ctypes

            _ctypes.windll.powrprof.SetSuspendState(False, False, False)
        elif command_id == "lock":
            import ctypes as _ctypes

            _ctypes.windll.user32.LockWorkStation()
        elif command_id == "sign_out":
            subprocess.Popen(["shutdown", "/l"], creationflags=_CREATE_NO_WINDOW)
        else:
            raise ValueError(f"Comando de sistema desconocido: {command_id}")
        return

    if IS_MAC:
        mac_cmds = {
            "shutdown": ["osascript", "-e", 'tell application "System Events" to shut down'],
            "restart": ["osascript", "-e", 'tell application "System Events" to restart'],
            "sleep": ["pmset", "sleepnow"],
            "lock": ["pmset", "displaysleepnow"],
            "sign_out": ["osascript", "-e", 'tell application "System Events" to log out'],
        }
        cmd = mac_cmds.get(command_id)
        if not cmd:
            raise ValueError(f"Comando de sistema desconocido: {command_id}")
        subprocess.Popen(cmd, start_new_session=True)
        return

    # Linux
    if command_id == "shutdown":
        cmd = ["systemctl", "poweroff"] if shutil.which("systemctl") else ["shutdown", "-h", "now"]
    elif command_id == "restart":
        cmd = ["systemctl", "reboot"] if shutil.which("systemctl") else ["reboot"]
    elif command_id == "sleep":
        cmd = ["systemctl", "suspend"]
    elif command_id == "lock":
        cmd = ["loginctl", "lock-session"] if shutil.which("loginctl") else ["xdg-screensaver", "lock"]
    elif command_id == "sign_out":
        user = os.environ.get("USER") or ""
        cmd = ["loginctl", "terminate-user", user] if user else ["loginctl", "terminate-session", "self"]
    else:
        raise ValueError(f"Comando de sistema desconocido: {command_id}")
    subprocess.Popen(cmd, start_new_session=True)


def _find_editor_executable(editor_id: str) -> str | None:
    """Localiza el ejecutable de editores soportados (`vscode`, `zed`)."""
    editor_id = (editor_id or "").strip().lower()
    if editor_id == "vscode":
        found = shutil.which("code")
        if found:
            return found
        if IS_WINDOWS:
            candidates = [
                os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs", "Microsoft VS Code", "bin", "code.cmd"),
                os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs", "Microsoft VS Code", "Code.exe"),
                os.path.join(os.environ.get("PROGRAMFILES", ""), "Microsoft VS Code", "bin", "code.cmd"),
                os.path.join(os.environ.get("PROGRAMFILES", ""), "Microsoft VS Code", "Code.exe"),
            ]
            for c in candidates:
                if c and os.path.isfile(c):
                    return c
        elif IS_MAC and os.path.isdir("/Applications/Visual Studio Code.app"):
            return "/Applications/Visual Studio Code.app"
        return None

    if editor_id == "zed":
        found = shutil.which("zed")
        if found:
            return found
        if IS_WINDOWS:
            candidates = [
                os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs", "Zed", "Zed.exe"),
                os.path.join(os.environ.get("LOCALAPPDATA", ""), "Zed", "Zed.exe"),
                os.path.join(os.environ.get("PROGRAMFILES", ""), "Zed", "Zed.exe"),
            ]
            for c in candidates:
                if c and os.path.isfile(c):
                    return c
        elif IS_MAC and os.path.isdir("/Applications/Zed.app"):
            return "/Applications/Zed.app"
        return None

    return None


def open_folder(path: str, mode: str = "explorer", custom_cmd: str = "") -> None:
    """Abre una carpeta en el explorador, la terminal, VS Code, Zed o un programa personalizado."""
    folder = os.path.expandvars(os.path.expanduser(str(path or "").strip().strip('"')))
    if not folder or not os.path.isdir(folder):
        raise FileNotFoundError(f"Carpeta no encontrada: {folder or path}")

    mode = (mode or "explorer").strip().lower()
    if mode == "explorer":
        if IS_WINDOWS:
            os.startfile(folder)  # type: ignore[attr-defined]
        elif IS_MAC:
            subprocess.Popen(["open", folder], start_new_session=True)
        else:
            subprocess.Popen(["xdg-open", folder], start_new_session=True)
        return

    if mode == "terminal":
        if IS_WINDOWS:
            if shutil.which("wt"):
                subprocess.Popen(["wt", "-d", folder])
                return
            shell = shutil.which("pwsh") or shutil.which("powershell") or "cmd.exe"
            new_console = getattr(subprocess, "CREATE_NEW_CONSOLE", 0)
            if os.path.basename(shell).lower().startswith("cmd"):
                subprocess.Popen([shell, "/k"], cwd=folder, creationflags=new_console)
            else:
                subprocess.Popen([shell, "-NoExit"], cwd=folder, creationflags=new_console)
            return
        if IS_MAC:
            subprocess.Popen(["open", "-a", "Terminal", folder], start_new_session=True)
            return
        for term in ("x-terminal-emulator", "gnome-terminal", "konsole", "alacritty", "kitty", "xterm"):
            exe = shutil.which(term)
            if exe:
                subprocess.Popen([exe], cwd=folder, start_new_session=True)
                return
        raise FileNotFoundError("No se encontró un emulador de terminal.")

    if mode in ("vscode", "zed"):
        exe = _find_editor_executable(mode)
        if not exe:
            label = "VS Code" if mode == "vscode" else "Zed"
            raise FileNotFoundError(f"No se encontró {label} instalado en el sistema.")
        if IS_MAC and exe.endswith(".app"):
            subprocess.Popen(["open", "-a", exe, folder], start_new_session=True)
        elif IS_WINDOWS and exe.lower().endswith((".cmd", ".bat")):
            subprocess.Popen([exe, folder], creationflags=_CREATE_NO_WINDOW)
        else:
            kwargs = {} if IS_WINDOWS else {"start_new_session": True}
            subprocess.Popen([exe, folder], **kwargs)
        return

    # Programa personalizado (ruta o comando)
    raw_cmd = str(custom_cmd or "").strip()
    if not raw_cmd:
        raise ValueError("No se configuró un programa personalizado para abrir la carpeta.")
    if os.path.exists(raw_cmd.strip('"')):
        parts = [raw_cmd.strip('"')]
    else:
        parts = [p.strip('"') for p in shlex.split(raw_cmd, posix=not IS_WINDOWS)]
    if not parts:
        raise ValueError("Comando personalizado vacío.")
    if IS_MAC and len(parts) == 1 and parts[0].endswith(".app"):
        subprocess.Popen(["open", "-a", parts[0], folder], start_new_session=True)
    elif IS_WINDOWS and parts[0].lower().endswith((".cmd", ".bat")):
        subprocess.Popen([*parts, folder], creationflags=_CREATE_NO_WINDOW)
    else:
        kwargs = {} if IS_WINDOWS else {"start_new_session": True}
        subprocess.Popen([*parts, folder], **kwargs)


# ─────────────────────────────────────────────────────────────
# Captura de pantalla y portapapeles de imágenes (estilo Greenshot)
# ─────────────────────────────────────────────────────────────
_IMAGE_EXTS = (".png", ".jpg", ".jpeg", ".bmp", ".webp", ".gif", ".tif", ".tiff")


def virtual_screen_geometry() -> tuple[int, int, int, int] | None:
    """Devuelve (x, y, ancho, alto) del escritorio virtual completo (multi-monitor)."""
    if IS_WINDOWS:
        try:
            import ctypes as _ctypes

            user32 = _ctypes.windll.user32
            x = int(user32.GetSystemMetrics(76))   # SM_XVIRTUALSCREEN
            y = int(user32.GetSystemMetrics(77))   # SM_YVIRTUALSCREEN
            w = int(user32.GetSystemMetrics(78))   # SM_CXVIRTUALSCREEN
            h = int(user32.GetSystemMetrics(79))   # SM_CYVIRTUALSCREEN
            if w > 0 and h > 0:
                return (x, y, w, h)
        except Exception:
            pass
    return None


def capture_screen():
    """Captura el escritorio completo y devuelve (PIL.Image RGBA, origen_x, origen_y)."""
    from PIL import Image, ImageGrab

    if IS_WINDOWS:
        geom = virtual_screen_geometry()
        ox, oy = (geom[0], geom[1]) if geom else (0, 0)
        img = ImageGrab.grab(all_screens=True)
        return img.convert("RGBA"), ox, oy

    if IS_MAC:
        try:
            img = ImageGrab.grab()
            return img.convert("RGBA"), 0, 0
        except Exception:
            import tempfile

            with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as tmp:
                tmp_path = tmp.name
            try:
                subprocess.run(["screencapture", "-x", tmp_path], check=True, timeout=5)
                with Image.open(tmp_path) as opened:
                    return opened.convert("RGBA"), 0, 0
            finally:
                try:
                    os.remove(tmp_path)
                except OSError:
                    pass

    # Linux (Wayland / X11)
    if IS_LINUX and is_wayland() and shutil.which("grim"):
        import io

        res = subprocess.run(["grim", "-"], capture_output=True, timeout=5, check=True)
        return Image.open(io.BytesIO(res.stdout)).convert("RGBA"), 0, 0

    try:
        img = ImageGrab.grab()
        return img.convert("RGBA"), 0, 0
    except Exception:
        import tempfile

        with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as tmp:
            tmp_path = tmp.name
        try:
            for cmd in (["scrot", tmp_path], ["gnome-screenshot", "-f", tmp_path]):
                if shutil.which(cmd[0]):
                    subprocess.run(cmd, check=True, timeout=5)
                    with Image.open(tmp_path) as opened:
                        return opened.convert("RGBA"), 0, 0
            raise RuntimeError("No screen capture backend available.")
        finally:
            try:
                os.remove(tmp_path)
            except OSError:
                pass


def copy_image_to_clipboard(image) -> bool:
    """Copia una imagen PIL al portapapeles del sistema (CF_DIB + PNG en Windows)."""
    import io

    if image is None:
        return False

    if IS_WINDOWS:
        try:
            import ctypes as _ctypes

            rgb = image.convert("RGB")
            bmp_buf = io.BytesIO()
            rgb.save(bmp_buf, "BMP")
            dib_bytes = bmp_buf.getvalue()[14:]  # quitar cabecera BITMAPFILEHEADER (14 bytes)

            png_buf = io.BytesIO()
            image.save(png_buf, "PNG")
            png_bytes = png_buf.getvalue()

            user32 = _ctypes.windll.user32
            kernel32 = _ctypes.windll.kernel32
            kernel32.GlobalAlloc.argtypes = [_ctypes.c_uint, _ctypes.c_size_t]
            kernel32.GlobalAlloc.restype = _ctypes.c_void_p
            kernel32.GlobalLock.argtypes = [_ctypes.c_void_p]
            kernel32.GlobalLock.restype = _ctypes.c_void_p
            kernel32.GlobalUnlock.argtypes = [_ctypes.c_void_p]
            kernel32.GlobalUnlock.restype = _ctypes.c_int
            kernel32.GlobalFree.argtypes = [_ctypes.c_void_p]
            kernel32.GlobalFree.restype = _ctypes.c_void_p
            user32.SetClipboardData.argtypes = [_ctypes.c_uint, _ctypes.c_void_p]
            user32.SetClipboardData.restype = _ctypes.c_void_p

            png_fmt = user32.RegisterClipboardFormatW("PNG")

            def _alloc(raw: bytes):
                h = kernel32.GlobalAlloc(0x0002, len(raw))  # GMEM_MOVEABLE
                if not h:
                    return None
                ptr = kernel32.GlobalLock(h)
                if not ptr:
                    kernel32.GlobalFree(h)
                    return None
                _ctypes.memmove(ptr, raw, len(raw))
                kernel32.GlobalUnlock(h)
                return h

            opened = False
            for _ in range(5):
                if user32.OpenClipboard(None):
                    opened = True
                    break
                time.sleep(0.03)
            if not opened:
                return False
            try:
                user32.EmptyClipboard()
                h_dib = _alloc(dib_bytes)
                if not h_dib:
                    return False
                if not user32.SetClipboardData(8, h_dib):  # CF_DIB
                    kernel32.GlobalFree(h_dib)
                    return False
                if png_fmt:
                    h_png = _alloc(png_bytes)
                    if h_png and not user32.SetClipboardData(png_fmt, h_png):
                        kernel32.GlobalFree(h_png)
                return True
            finally:
                user32.CloseClipboard()
        except Exception:
            return False

    if IS_MAC:
        try:
            from AppKit import NSData, NSPasteboard, NSPasteboardTypePNG

            png_buf = io.BytesIO()
            image.save(png_buf, "PNG")
            data = NSData.dataWithBytes_length_(png_buf.getvalue(), len(png_buf.getvalue()))
            pb = NSPasteboard.generalPasteboard()
            pb.clearContents()
            pb.setData_forType_(data, NSPasteboardTypePNG)
            return True
        except Exception:
            return False

    # Linux (Wayland / X11)
    try:
        png_buf = io.BytesIO()
        image.save(png_buf, "PNG")
        raw = png_buf.getvalue()
        if is_wayland() and shutil.which("wl-copy"):
            subprocess.run(
                ["wl-copy", "--type", "image/png"],
                input=raw, capture_output=True, timeout=3, check=True,
            )
            return True
        if shutil.which("xclip"):
            subprocess.run(
                ["xclip", "-selection", "clipboard", "-t", "image/png", "-i"],
                input=raw, capture_output=True, timeout=3, check=True,
            )
            return True
    except Exception:
        pass
    return False


def get_clipboard_image():
    """Lee una imagen del portapapeles (o primer archivo de imagen copiado) como PIL RGBA."""
    import io
    from PIL import Image, ImageGrab

    if IS_LINUX:
        try:
            if is_wayland() and shutil.which("wl-paste"):
                res = subprocess.run(
                    ["wl-paste", "--type", "image/png"],
                    capture_output=True, timeout=3,
                )
                if res.returncode == 0 and res.stdout:
                    return Image.open(io.BytesIO(res.stdout)).convert("RGBA")
            elif shutil.which("xclip"):
                res = subprocess.run(
                    ["xclip", "-selection", "clipboard", "-t", "image/png", "-o"],
                    capture_output=True, timeout=3,
                )
                if res.returncode == 0 and res.stdout:
                    return Image.open(io.BytesIO(res.stdout)).convert("RGBA")
        except Exception:
            pass
        return None

    try:
        clip = ImageGrab.grabclipboard()
        if isinstance(clip, Image.Image):
            return clip.convert("RGBA")
        if isinstance(clip, list):
            for path in clip:
                if (
                    isinstance(path, str)
                    and os.path.isfile(path)
                    and path.lower().endswith(_IMAGE_EXTS)
                ):
                    with Image.open(path) as opened:
                        return opened.convert("RGBA")
    except Exception:
        pass
    return None



