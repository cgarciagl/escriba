"""
Escriba — Hotkey global y helpers de teclado.
"""

import time
import threading
import ctypes
import ctypes.wintypes

import keyboard


# ─────────────────────────────────────────────────────────────
# Helpers de teclado (API nativa Windows)
# ─────────────────────────────────────────────────────────────
_KEYEVENTF_KEYUP = 0x0002


def _release_modifiers():
    """Suelta Win y Alt via keybd_event (API nativa Windows).
    Más fiable que keyboard.release() porque no pasa por el hook de la librería.
    """
    for virtual_key in (0x5B, 0x5C, 0x12):  # VK_LWIN, VK_RWIN, VK_MENU (Alt)
        ctypes.windll.user32.keybd_event(virtual_key, 0, _KEYEVENTF_KEYUP, 0)


def send_ctrl_c():
    """Suelta los modificadores del hotkey y envía Ctrl+C limpio."""
    _release_modifiers()
    time.sleep(0.08)
    keyboard.send('ctrl+c')


def send_ctrl_v():
    """Envía Ctrl+V."""
    keyboard.send('ctrl+v')


# ─────────────────────────────────────────────────────────────
# Hotkey Manager — RegisterHotKey (Win API)
# ─────────────────────────────────────────────────────────────
_MOD_ALT     = 0x0001
_MOD_CONTROL = 0x0002
_MOD_SHIFT   = 0x0004
_MOD_WIN     = 0x0008
_VK_E        = 0x45
_WM_HOTKEY   = 0x0312
_WM_QUIT     = 0x0012
_HOTKEY_ID   = 1

_MOD_MAP = {
    "alt": _MOD_ALT,
    "ctrl": _MOD_CONTROL,
    "control": _MOD_CONTROL,
    "shift": _MOD_SHIFT,
    "win": _MOD_WIN,
    "super": _MOD_WIN,
}
_SPECIAL_VKS = {
    "space": 0x20,
    "espacio": 0x20,
    "printscreen": 0x2C,
    "print_screen": 0x2C,
    "prtsc": 0x2C,
    "prtscn": 0x2C,
    "imprpant": 0x2C,
    "snapshot": 0x2C,
    **{f"f{i}": 0x6F + i for i in range(1, 13)},
}
_STANDALONE_VKS = {
    k: v for k, v in _SPECIAL_VKS.items() if k not in ("space", "espacio")
}


def parse_hotkey(hotkey: str | None) -> tuple[int, int]:
    """Convierte 'Win+Alt+E' o 'PrintScreen' → (mods, vk). Si no es válido, devuelve Win+Alt+E."""
    default = (_MOD_WIN | _MOD_ALT, _VK_E)
    if not hotkey or not isinstance(hotkey, str):
        return default
    parts = [p.strip().lower() for p in hotkey.split("+") if p.strip()]
    if not parts:
        return default
    if len(parts) == 1:
        vk = _STANDALONE_VKS.get(parts[0])
        return (0, vk) if vk is not None else default
    mods = 0
    for p in parts[:-1]:
        flag = _MOD_MAP.get(p)
        if not flag:
            return default
        mods |= flag
    key = parts[-1]
    if len(key) == 1 and key.isalnum():
        vk = ord(key.upper())
    elif key in _SPECIAL_VKS:
        vk = _SPECIAL_VKS[key]
    else:
        return default
    return mods, vk


class HotkeyManager:
    """
    Registra el atajo global usando RegisterHotKey (Windows API).
    Más fiable que la librería `keyboard` para combinaciones con la tecla Win.
    """

    def __init__(self, root, callback, hotkey: str | None = None, hotkey_id: int = _HOTKEY_ID):
        self.root      = root
        self.callback  = callback
        self.hotkey    = hotkey
        self._hotkey_id = hotkey_id
        self._thread   = None
        self._tid      = None  # thread id para PostThreadMessage
        self._ready    = threading.Event()  # el hilo ya intentó registrar (y tiene cola de mensajes)

    def start(self, hotkey: str | None = None):
        if hotkey is not None:
            self.hotkey = hotkey
        self._ready.clear()
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def _loop(self):
        self._tid = ctypes.windll.kernel32.GetCurrentThreadId()
        try:
            mods, vk = parse_hotkey(self.hotkey)
            ok = ctypes.windll.user32.RegisterHotKey(None, self._hotkey_id, mods, vk)
        finally:
            # RegisterHotKey crea la cola de mensajes del hilo: a partir de aquí WM_QUIT llega.
            self._ready.set()
        if not ok:
            # Notificar error de registro (ej. puerto ocupado o combinación en uso)
            if self.callback:
                self.root.after(0, lambda: self.callback(error=True))
            return

        msg = ctypes.wintypes.MSG()
        while ctypes.windll.user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            if msg.message == _WM_HOTKEY and msg.wParam == self._hotkey_id:
                _release_modifiers()
                threading.Thread(target=self.callback, daemon=True).start()
            ctypes.windll.user32.TranslateMessage(ctypes.byref(msg))
            ctypes.windll.user32.DispatchMessageW(ctypes.byref(msg))

        ctypes.windll.user32.UnregisterHotKey(None, self._hotkey_id)

    def stop(self):
        """Detiene el bucle y libera el atajo.

        Si se llama justo después de `start()` espera a que el hilo registre el atajo:
        antes no tiene `_tid` ni cola de mensajes y el WM_QUIT se perdería, dejando el
        atajo registrado (y el siguiente `start()` fallaría con «combinación en uso»).
        """
        thread = self._thread
        if thread is None:
            return
        self._ready.wait(timeout=2)
        if self._tid:
            ctypes.windll.user32.PostThreadMessageW(self._tid, _WM_QUIT, 0, 0)
        if thread is not threading.current_thread():
            thread.join(timeout=1)
        self._tid = None
        self._thread = None
