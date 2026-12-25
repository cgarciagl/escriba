"""
Escriba — Implementación para macOS de las funciones dependientes del sistema.

Equivalencias con Windows:
  RegisterHotKey            → Quartz CGEventTapCreate en CFRunLoopGetMain()
  keybd_event Ctrl+C/V      → CGEvent Cmd+C/V con banderas explícitas
  GetForegroundWindow       → NSWorkspace.frontmostApplication
  SetForegroundWindow       → NSRunningApplication.activateWithOptions_
  HKCU\\...\\Run              → LaunchAgent en ~/Library/LaunchAgents
  DPAPI                     → Llavero de macOS (comando `security`)

Permisos: macOS pedirá **Accesibilidad** (para enviar Cmd+C/V) y
**Monitorización de entrada** (para el atajo global). Se conceden en
Ajustes del Sistema → Privacidad y seguridad.

Las dependencias de PyObjC se importan de forma diferida para que este
módulo pueda importarse (y probarse) en cualquier sistema.
"""

from __future__ import annotations

import os
import plistlib
import subprocess
import sys
import threading
import time

from escriba.core.constants import APP_NAME, MAIN_SCRIPT
from escriba.core.log import log_exception

HOTKEY_LABEL = "⌃ + ⌘ + E"

# Códigos de tecla virtuales (distribución ANSI, <HIToolbox/Events.h>) y banderas de Quartz
_KVK_ANSI_C = 8
_KVK_ANSI_V = 9
_FLAG_SHIFT     = 1 << 17  # kCGEventFlagMaskShift
_FLAG_CONTROL   = 1 << 18  # kCGEventFlagMaskControl
_FLAG_ALTERNATE = 1 << 19  # kCGEventFlagMaskAlternate
_FLAG_COMMAND   = 1 << 20  # kCGEventFlagMaskCommand
_MODIFIER_MASK  = _FLAG_SHIFT | _FLAG_CONTROL | _FLAG_ALTERNATE | _FLAG_COMMAND

_MODIFIER_MAP = {
    "ctrl": _FLAG_CONTROL, "control": _FLAG_CONTROL,
    "cmd": _FLAG_COMMAND, "command": _FLAG_COMMAND,
    "alt": _FLAG_ALTERNATE, "option": _FLAG_ALTERNATE,
    "shift": _FLAG_SHIFT,
}

_KVK_MAP = {
    "a": 0x00, "s": 0x01, "d": 0x02, "f": 0x03, "h": 0x04, "g": 0x05,
    "z": 0x06, "x": 0x07, "c": 0x08, "v": 0x09, "b": 0x0B, "q": 0x0C,
    "w": 0x0D, "e": 0x0E, "r": 0x0F, "y": 0x10, "t": 0x11,
    "1": 0x12, "2": 0x13, "3": 0x14, "4": 0x15, "6": 0x16, "5": 0x17,
    "9": 0x19, "7": 0x1A, "8": 0x1C, "0": 0x1D,
    "o": 0x1F, "u": 0x20, "i": 0x22, "p": 0x23, "l": 0x25, "j": 0x26,
    "k": 0x28, "n": 0x2D, "m": 0x2E,
    "space": 0x31, "espacio": 0x31,
    "f1": 0x7A, "f2": 0x78, "f3": 0x63, "f4": 0x76,
    "f5": 0x60, "f6": 0x61, "f7": 0x62, "f8": 0x64,
    "f9": 0x65, "f10": 0x6D, "f11": 0x67, "f12": 0x6F,
    "printscreen": 0x69, "print_screen": 0x69, "prtsc": 0x69,
    "prtscn": 0x69, "imprpant": 0x69, "snapshot": 0x69,
}

_DEFAULT_HOTKEY_COMBO = (_FLAG_CONTROL | _FLAG_COMMAND, _KVK_MAP["e"])


# ─────────────────────────────────────────────────────────────
# Arranque de la app
# ─────────────────────────────────────────────────────────────
def init_app():
    """Oculta el ícono del Dock (app de barra de menús, como LSUIElement)."""
    try:
        from AppKit import NSApplication, NSApplicationActivationPolicyAccessory

        NSApplication.sharedApplication().setActivationPolicy_(NSApplicationActivationPolicyAccessory)
    except Exception:
        log_exception()


def bring_app_to_front():
    """Activa Escriba para que sus ventanas reciban el teclado."""
    try:
        from AppKit import NSApplication

        NSApplication.sharedApplication().activateIgnoringOtherApps_(True)
    except Exception:
        log_exception()


# ─────────────────────────────────────────────────────────────
# Teclado: Cmd+C / Cmd+V
# ─────────────────────────────────────────────────────────────
def _post_command_key(keycode: int):
    """Envía Cmd+<tecla> con banderas explícitas.

    Fijar las banderas del evento hace que se ignoren los modificadores que el
    usuario aún tenga presionados (Ctrl del atajo global), así que no hace falta
    "soltarlos" como en Windows.
    """
    import Quartz

    for key_down in (True, False):
        event = Quartz.CGEventCreateKeyboardEvent(None, keycode, key_down)
        Quartz.CGEventSetFlags(event, _FLAG_COMMAND)
        Quartz.CGEventPost(Quartz.kCGHIDEventTap, event)
        time.sleep(0.01)


def send_copy():
    time.sleep(0.05)
    _post_command_key(_KVK_ANSI_C)


def send_paste():
    _post_command_key(_KVK_ANSI_V)


# ─────────────────────────────────────────────────────────────
# Aplicación en primer plano
# ─────────────────────────────────────────────────────────────
def get_foreground_window():
    """Devuelve la app activa (NSRunningApplication) o None."""
    try:
        from AppKit import NSWorkspace

        return NSWorkspace.sharedWorkspace().frontmostApplication()
    except Exception:
        log_exception()
        return None


def get_foreground_app_name(handle=None) -> str:
    """Devuelve el nombre en minúsculas de la app en primer plano o ''."""
    try:
        target = handle or get_foreground_window()
        if target is None:
            return ""
        name = target.localizedName() or ""
        return str(name).strip().lower()
    except Exception:
        log_exception()
        return ""


def activate_window(handle) -> bool:
    """Vuelve a poner en primer plano la app donde estaba el texto."""
    if handle is None:
        return False
    try:
        from AppKit import NSApplicationActivateIgnoringOtherApps, NSWorkspace

        requested = bool(handle.activateWithOptions_(NSApplicationActivateIgnoringOtherApps))
        time.sleep(0.25)
    except Exception:
        log_exception()
        return False
    # `activateWithOptions_` está deprecado desde macOS 14 y su valor de retorno no
    # es fiable: se confirma comparando el PID de la app que quedó en primer plano.
    try:
        front = NSWorkspace.sharedWorkspace().frontmostApplication()
        if front is not None:
            return int(front.processIdentifier()) == int(handle.processIdentifier())
    except Exception:
        log_exception()
    return requested


# ─────────────────────────────────────────────────────────────
# Atajo global (Quartz CGEventTapCreate en el bucle principal)
# ─────────────────────────────────────────────────────────────
# Teclas que pueden usarse solas, igual que en Windows y Linux (F1–F12 e ImprPant/F13).
_STANDALONE_KEYS = {
    name for name in _KVK_MAP
    if (name.startswith("f") and name[1:].isdigit())
    or name in ("printscreen", "print_screen", "prtsc", "prtscn", "imprpant", "snapshot")
}


def _parse_hotkey(hotkey: str | None) -> tuple[int, int] | None:
    """Convierte 'Ctrl+Cmd+E' en `(flags, keycode)`.

    Sin atajo configurado usa el predeterminado. Si el texto no es válido devuelve
    None en lugar de caer en Ctrl+Cmd+E: así no se roba el atajo principal en
    silencio y quien registra puede avisar al usuario.
    """
    if not hotkey or not isinstance(hotkey, str):
        return _DEFAULT_HOTKEY_COMBO
    parts = [p.strip().lower() for p in hotkey.split("+") if p.strip()]
    if not parts:
        return _DEFAULT_HOTKEY_COMBO
    if len(parts) == 1:
        key = parts[0]
        return (0, _KVK_MAP[key]) if key in _STANDALONE_KEYS else None
    mods = 0
    for p in parts[:-1]:
        flag = _MODIFIER_MAP.get(p)
        if not flag:
            return None
        mods |= flag
    keycode = _KVK_MAP.get(parts[-1])
    if keycode is None:
        return None
    return (mods, keycode)


class _MacHotkeyTap:
    """Dispatcher único de atajos globales sobre `CGEventTapCreate` en `CFRunLoopGetMain()`.

    Se integra directamente en el bucle principal de Cocoa que ya mueve Tk y
    `pystray`: no crea hilos secundarios ni invoca APIs de HIToolbox/Carbon
    fuera del hilo principal (causa del fallo `Trace/BPT trap: 5` de `pynput`
    en macOS Monterey y posteriores).
    """

    def __init__(self):
        self._entries: dict[int, tuple[tuple[int, int], callable]] = {}
        self._by_combo: dict[tuple[int, int], callable] = {}
        self._quartz = None
        self._tap = None
        self._source = None
        self._run_loop = None
        # True si macOS negó el event tap (falta Monitorización de entrada).
        self.permission_denied = False

    def register(self, key: int, combo: tuple[int, int], callback) -> bool:
        """Registra el atajo.

        Devuelve False si la combinación ya la usa otro atajo (como haría
        RegisterHotKey en Windows) o si macOS no permitió crear el event tap.
        """
        import Quartz

        self._quartz = Quartz
        if any(other == combo for k, (other, _cb) in self._entries.items() if k != key):
            self._entries.pop(key, None)
            self._rebuild_index()
            return False
        self._entries[key] = (combo, callback)
        self._rebuild_index()
        self._ensure_tap()
        return self._tap is not None

    def unregister(self, key: int):
        if key not in self._entries:
            return
        self._entries.pop(key, None)
        self._rebuild_index()
        if not self._entries:
            self._teardown_tap()

    def _rebuild_index(self):
        self._by_combo = {combo: cb for combo, cb in self._entries.values()}

    def _ensure_tap(self):
        if self._tap is not None or self._quartz is None:
            return
        q = self._quartz
        tap = q.CGEventTapCreate(
            q.kCGSessionEventTap,
            q.kCGHeadInsertEventTap,
            q.kCGEventTapOptionListenOnly,
            q.CGEventMaskBit(q.kCGEventKeyDown),
            self._on_event,
            None,
        )
        if tap is None:
            # Sin permiso de Monitorización de entrada: no crashea, pero se recuerda
            # para mostrar un aviso que explique cómo concederlo.
            self.permission_denied = True
            return
        self.permission_denied = False
        source = q.CFMachPortCreateRunLoopSource(None, tap, 0)
        run_loop = q.CFRunLoopGetMain()
        q.CFRunLoopAddSource(run_loop, source, q.kCFRunLoopCommonModes)
        q.CGEventTapEnable(tap, True)
        self._tap = tap
        self._source = source
        self._run_loop = run_loop

    def _teardown_tap(self):
        if self._tap is None or self._quartz is None:
            return
        q = self._quartz
        try:
            q.CGEventTapEnable(self._tap, False)
            if self._source is not None and self._run_loop is not None:
                q.CFRunLoopRemoveSource(self._run_loop, self._source, q.kCFRunLoopCommonModes)
            q.CFMachPortInvalidate(self._tap)
        except Exception:
            log_exception()
        finally:
            self._tap = None
            self._source = None
            self._run_loop = None

    def _on_event(self, _proxy, event_type, event, _refcon):
        try:
            q = self._quartz
            if event_type in (q.kCGEventTapDisabledByTimeout, q.kCGEventTapDisabledByUserInput):
                if self._tap is not None:
                    q.CGEventTapEnable(self._tap, True)
                return event
            if event_type == q.kCGEventKeyDown:
                if not q.CGEventGetIntegerValueField(event, q.kCGKeyboardEventAutorepeat):
                    keycode = int(q.CGEventGetIntegerValueField(event, q.kCGKeyboardEventKeycode))
                    flags = int(q.CGEventGetFlags(event)) & _MODIFIER_MASK
                    cb = self._by_combo.get((flags, keycode))
                    if cb is not None:
                        cb()
        except Exception:
            log_exception()
        return event


_HOTKEY_TAP = _MacHotkeyTap()


def hotkey_permission_denied() -> bool:
    """Indica si macOS negó el permiso de Monitorización de entrada al registrar atajos."""
    return _HOTKEY_TAP.permission_denied


class HotkeyManager:
    """Registra el atajo global en macOS con Quartz CGEventTap (por defecto Ctrl+Cmd+E)."""

    def __init__(self, root, callback, hotkey: str | None = None, hotkey_id: int = 1):
        self.root = root
        self.callback = callback
        self.hotkey = hotkey
        self._hotkey_id = hotkey_id
        self._active = False

    def _fire(self):
        # Igual que en Windows: el trabajo va en otro hilo para no bloquear el event tap.
        threading.Thread(target=self.callback, daemon=True).start()

    def start(self, hotkey: str | None = None):
        if hotkey is not None:
            self.hotkey = hotkey
        try:
            combo = _parse_hotkey(self.hotkey)
            if combo is None:
                # Atajo inválido: se libera el anterior y se avisa en vez de usar otro.
                _HOTKEY_TAP.unregister(id(self))
                self._active = False
                ok = False
            else:
                ok = _HOTKEY_TAP.register(id(self), combo, self._fire)
                self._active = id(self) in _HOTKEY_TAP._entries
        except Exception:
            log_exception()
            ok = False
        if not ok and self.callback:
            # Atajo inválido, ya en uso o sin permiso de Monitorización de entrada: se
            # avisa en vez de dejarlo muerto en silencio. Sin permiso, el registro se
            # conserva para que funcione en cuanto otro start() consiga crear el tap.
            self.root.after(0, lambda: self.callback(error=True))

    def stop(self):
        if self._active:
            try:
                _HOTKEY_TAP.unregister(id(self))
            except Exception:
                pass
            self._active = False


# ─────────────────────────────────────────────────────────────
# Inicio automático: LaunchAgent
# ─────────────────────────────────────────────────────────────
LAUNCH_AGENT_LABEL = "com.cgarciagl.escriba"
LAUNCH_AGENTS_DIR = os.path.expanduser("~/Library/LaunchAgents")


class StartupManager:
    """Crea/elimina ~/Library/LaunchAgents/com.cgarciagl.escriba.plist."""

    @staticmethod
    def plist_path() -> str:
        return os.path.join(LAUNCH_AGENTS_DIR, f"{LAUNCH_AGENT_LABEL}.plist")

    @staticmethod
    def _program_arguments() -> list[str]:
        if getattr(sys, "frozen", False):
            return [sys.executable]
        main_script = MAIN_SCRIPT
        return [sys.executable, main_script]

    @classmethod
    def is_enabled(cls) -> bool:
        return os.path.exists(cls.plist_path())

    @classmethod
    def enable(cls):
        os.makedirs(LAUNCH_AGENTS_DIR, exist_ok=True)
        data = {
            "Label": LAUNCH_AGENT_LABEL,
            "ProgramArguments": cls._program_arguments(),
            "RunAtLoad": True,
            "ProcessType": "Interactive",
        }
        with open(cls.plist_path(), "wb") as f:
            plistlib.dump(data, f)

    @classmethod
    def disable(cls):
        try:
            os.remove(cls.plist_path())
        except FileNotFoundError:
            pass


# ─────────────────────────────────────────────────────────────
# Secretos: Llavero de macOS
# ─────────────────────────────────────────────────────────────
KEYCHAIN_SERVICE = APP_NAME


def keychain_get(name: str) -> str:
    """Lee un secreto del llavero. Devuelve "" si no existe."""
    result = subprocess.run(
        ["security", "find-generic-password", "-s", KEYCHAIN_SERVICE, "-a", name, "-w"],
        capture_output=True, text=True,
    )
    return result.stdout.strip() if result.returncode == 0 else ""


def keychain_set(name: str, value: str):
    """Guarda (o borra, si value está vacío) un secreto en el llavero."""
    if not value:
        subprocess.run(
            ["security", "delete-generic-password", "-s", KEYCHAIN_SERVICE, "-a", name],
            capture_output=True, text=True,
        )
        return
    # Pasar la clave por stdin (security -i) evita exponerla en la lista de procesos (ps).
    def _q(arg: str) -> str:
        return '"' + arg.replace('\\', '\\\\').replace('"', '\\"') + '"'

    cmd = f"add-generic-password -U -s {_q(KEYCHAIN_SERVICE)} -a {_q(name)} -w {_q(value)}\n"
    result = subprocess.run(
        ["security", "-i"],
        input=cmd, capture_output=True, text=True,
    )
    if result.returncode != 0:
        raise OSError(f"Llavero: {result.stderr.strip() or 'no se pudo guardar el secreto'}")
