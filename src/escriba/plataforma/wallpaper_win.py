"""
Escriba — Fondo animado en Windows: ventana tras los iconos, Direct3D 11 e imagen vigente.

Todo con `ctypes`, sin dependencias nuevas. Se ejecuta en un proceso propio (véase
`wallpaper.main`): ser hija de una ventana del Explorador une las colas de entrada de ambos
hilos, así que un bloqueo aquí no debe arrastrar a la app de la bandeja.

Jerarquía del escritorio (el mensaje 0x052C pide al Explorador que separe el fondo):
- Clásica (Windows 10 y 11 hasta 23H2): un `WorkerW` de primer nivel detrás del que contiene
  `SHELLDLL_DefView` (los iconos). La ventana va dentro de ese `WorkerW`.
- Elevada (Windows 11 24H2 en adelante): `SHELLDLL_DefView` y `WorkerW` cuelgan de `Progman`,
  que lleva WS_EX_NOREDIRECTIONBITMAP. La ventana debe ser hija de `Progman`, con
  WS_EX_LAYERED, justo debajo de los iconos y encima del `WorkerW`.
"""

from __future__ import annotations

import ctypes
import logging
import os
import time
from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor
from ctypes import wintypes as w
from dataclasses import dataclass
from functools import partial

from escriba.core.log import log_event, log_exception
from escriba.plataforma.wallpaper import MAX_ONDAS, Ondas, encuadrar, hlsl

FPS = 30
_SEG_IMAGEN = 2.0      # cada cuánto se mira si Windows cambió la imagen
_SEG_PAUSA = 0.5       # cada cuánto se mira si el monitor está tapado o hay batería
_SEG_FUNDIDO = 1.5
_SEG_REINTENTO = 3.0
_EVENTO = "Local\\Escriba.Fondo.Detener"
_MUTEX = "Local\\Escriba.Fondo.Activo"
_CLASE = "EscribaFondo"

_WS_CHILD = 0x40000000
_EX_LAYERED, _EX_TRANSPARENT, _EX_TOOLWINDOW, _EX_NOACTIVATE = 0x80000, 0x20, 0x80, 0x08000000
_EX_NOREDIRECTIONBITMAP = 0x00200000
_SWP_NOACTIVATE, _SWP_SHOWWINDOW = 0x10, 0x40
_P = ctypes.c_void_p


def _hresult(valor: int) -> int:
    """Comprueba un HRESULT devuelto por una función de DLL."""
    if valor < 0:
        raise ctypes.WinError(valor)
    return valor


def _user32():
    """user32 con los prototipos que usa este módulo (los HWND no caben en un int de 32 bits)."""
    u = ctypes.WinDLL("user32", use_last_error=True)
    for nombre, res, args in (
        ("FindWindowW", w.HWND, (w.LPCWSTR, w.LPCWSTR)),
        ("FindWindowExW", w.HWND, (w.HWND, w.HWND, w.LPCWSTR, w.LPCWSTR)),
        ("GetWindowLongPtrW", ctypes.c_ssize_t, (w.HWND, ctypes.c_int)),
        ("GetWindow", w.HWND, (w.HWND, w.UINT)),
        ("IsWindow", w.BOOL, (w.HWND,)),
        ("IsWindowVisible", w.BOOL, (w.HWND,)),
        ("IsIconic", w.BOOL, (w.HWND,)),
        ("DestroyWindow", w.BOOL, (w.HWND,)),
        ("GetWindowRect", w.BOOL, (w.HWND, _P)),
        ("GetClassNameW", ctypes.c_int, (w.HWND, w.LPWSTR, ctypes.c_int)),
        ("MapWindowPoints", ctypes.c_int, (w.HWND, w.HWND, _P, w.UINT)),
        ("SetWindowPos", w.BOOL, (w.HWND, w.HWND, *(ctypes.c_int,) * 4, w.UINT)),
        ("SetLayeredWindowAttributes", w.BOOL, (w.HWND, w.DWORD, w.BYTE, w.DWORD)),
        ("RedrawWindow", w.BOOL, (w.HWND, _P, _P, w.UINT)),
        ("DefWindowProcW", ctypes.c_ssize_t, (w.HWND, w.UINT, w.WPARAM, w.LPARAM)),
        ("SendMessageTimeoutW", ctypes.c_ssize_t, (w.HWND, w.UINT, w.WPARAM, w.LPARAM, w.UINT, w.UINT, _P)),
        ("CreateWindowExW", w.HWND,
         (w.DWORD, w.LPCWSTR, w.LPCWSTR, w.DWORD, *(ctypes.c_int,) * 4, w.HWND, _P, w.HINSTANCE, _P)),
        ("PeekMessageW", w.BOOL, (_P, w.HWND, w.UINT, w.UINT, w.UINT)),
        ("DispatchMessageW", ctypes.c_ssize_t, (_P,)),
        ("GetCursorPos", w.BOOL, (_P,)),
        ("MonitorFromRect", _P, (_P, w.DWORD)),
        ("GetMonitorInfoW", w.BOOL, (_P, _P)),
        ("SetProcessDpiAwarenessContext", w.BOOL, (_P,)),
    ):
        funcion = getattr(u, nombre)
        funcion.restype, funcion.argtypes = res, args
    return u


def _kernel32():
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.CreateMutexW.restype, k.CreateMutexW.argtypes = w.HANDLE, (_P, w.BOOL, w.LPCWSTR)
    k.CreateEventW.restype, k.CreateEventW.argtypes = w.HANDLE, (_P, w.BOOL, w.BOOL, w.LPCWSTR)
    k.WaitForSingleObject.argtypes = (w.HANDLE, w.DWORD)
    k.OpenEventW.restype, k.OpenEventW.argtypes = w.HANDLE, (w.DWORD, w.BOOL, w.LPCWSTR)
    k.OpenProcess.restype, k.OpenProcess.argtypes = w.HANDLE, (w.DWORD, w.BOOL, w.DWORD)
    for nombre in ("SetEvent", "ResetEvent", "ReleaseMutex", "CloseHandle"):
        getattr(k, nombre).argtypes = (w.HANDLE,)
    k.GetModuleHandleW.restype, k.GetModuleHandleW.argtypes = w.HMODULE, (w.LPCWSTR,)
    return k


# ─────────────────────────────────────────────────────────────
# COM mínimo
# ─────────────────────────────────────────────────────────────
class _GUID(ctypes.Structure):
    _fields_ = [("a", w.DWORD), ("b", w.WORD), ("c", w.WORD), ("d", ctypes.c_ubyte * 8)]


def _guid(texto: str) -> _GUID:
    from uuid import UUID

    return _GUID.from_buffer_copy(UUID(texto).bytes_le)


def _metodo(objeto, indice: int, res, *args) -> Callable:
    """Método `indice` de la vtable de `objeto`. Con `res=HRESULT` los fallos lanzan OSError."""
    tabla = ctypes.cast(objeto, ctypes.POINTER(ctypes.POINTER(_P))).contents
    return partial(ctypes.WINFUNCTYPE(res, _P, *args)(tabla[indice]), objeto)


def _liberar(objeto):
    if objeto:
        _metodo(objeto, 2, w.ULONG)()


# ─────────────────────────────────────────────────────────────
# Qué imagen muestra Windows
# ─────────────────────────────────────────────────────────────
@dataclass(frozen=True)
class Escena:
    """Lo que Windows muestra en un monitor; si cambia, hay que volver a cargar la imagen."""

    rect: tuple[int, int, int, int]
    ruta: str
    marca: int            # mtime: TranscodedWallpaper cambia de contenido sin cambiar de ruta
    posicion: int
    fondo: tuple[int, int, int]
    virtual: tuple[int, int, int, int]


def _copia_de_windows() -> str:
    return os.path.join(os.environ.get("APPDATA", ""), r"Microsoft\Windows\Themes\TranscodedWallpaper")


class FondoWindows:
    """Consulta `IDesktopWallpaper`. Solo lee: nunca modifica el fondo del usuario."""

    def __init__(self):
        ole = ctypes.WinDLL("ole32")
        ole.CoTaskMemFree.argtypes = (_P,)
        ole.CoCreateInstance.argtypes = (_P, _P, w.DWORD, _P, _P)
        ole.CoInitializeEx(None, 2)
        self._ole = ole
        self._com = _P()
        _hresult(ole.CoCreateInstance(
            ctypes.byref(_guid("C2CF3110-460E-4fc1-B9D0-8A1C0C9CC4BD")), None, 0x17,
            ctypes.byref(_guid("B92B56A9-8B55-4E14-9A89-0199BBB6F93B")), ctypes.byref(self._com)))

    def cerrar(self):
        _liberar(self._com)
        self._com = None

    def _texto(self, indice: int, tipo, valor) -> str:
        p = _P()
        _metodo(self._com, indice, ctypes.HRESULT, tipo, _P)(valor, ctypes.byref(p))
        try:
            return ctypes.wstring_at(p.value) if p.value else ""
        finally:
            self._ole.CoTaskMemFree(p)

    def _ruta(self, monitor: str) -> str:
        try:
            ruta = self._texto(4, w.LPCWSTR, monitor)
        except OSError:
            ruta = ""
        if ruta and os.path.isfile(ruta):
            return ruta
        # Imagen borrada o movida, o contenido destacado: Windows conserva su copia.
        import winreg

        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Control Panel\Desktop") as clave:
            try:
                configurada = winreg.QueryValueEx(clave, "WallPaper")[0]
            except OSError:
                configurada = ""
        copia = _copia_de_windows()
        return copia if (ruta or configurada) and os.path.isfile(copia) else ""   # "" = color liso

    def escenas(self) -> list[Escena]:
        """Una `Escena` por monitor conectado."""
        n, color, posicion = w.UINT(), w.DWORD(), ctypes.c_int()
        _metodo(self._com, 6, ctypes.HRESULT, _P)(ctypes.byref(n))
        _metodo(self._com, 9, ctypes.HRESULT, _P)(ctypes.byref(color))
        _metodo(self._com, 11, ctypes.HRESULT, _P)(ctypes.byref(posicion))
        fondo = (color.value & 255, color.value >> 8 & 255, color.value >> 16 & 255)
        monitores = []
        for i in range(n.value):
            monitor, r = self._texto(5, w.UINT, i), w.RECT()
            try:
                _metodo(self._com, 7, ctypes.HRESULT, w.LPCWSTR, _P)(monitor, ctypes.byref(r))
            except OSError:
                continue    # monitor recordado pero desconectado
            if r.right > r.left and r.bottom > r.top:
                monitores.append((monitor, (r.left, r.top, r.right, r.bottom)))
        if not monitores:
            return []
        rects = [r for _, r in monitores]
        virtual = (min(r[0] for r in rects), min(r[1] for r in rects),
                   max(r[2] for r in rects), max(r[3] for r in rects))
        escenas = []
        for monitor, rect in monitores:
            ruta = self._ruta(monitor)
            marca = os.stat(ruta).st_mtime_ns if ruta else 0
            escenas.append(Escena(rect, ruta, marca, posicion.value, fondo, virtual))
        return escenas


def cargar(escena: Escena) -> tuple[int, int, bytes]:
    """Píxeles RGBA de la escena, ya encuadrados al tamaño del monitor."""
    from PIL import Image, UnidentifiedImageError

    x0, y0, x1, y1 = escena.rect
    ancho, alto = x1 - x0, y1 - y0
    if not escena.ruta:
        return ancho, alto, bytes((*escena.fondo, 255)) * (ancho * alto)
    vx0, vy0, vx1, vy1 = escena.virtual
    try:
        img = Image.open(escena.ruta)
    except UnidentifiedImageError:
        img = Image.open(_copia_de_windows())     # HEIC, AVIF…: Windows guarda su copia en JPEG
    with img:
        img = encuadrar(img, ancho, alto, escena.posicion, escena.fondo, (x0 - vx0, y0 - vy0, vx1 - vx0, vy1 - vy0))
    return ancho, alto, img.tobytes()


# ─────────────────────────────────────────────────────────────
# Direct3D 11
# ─────────────────────────────────────────────────────────────
class _SwapDesc(ctypes.Structure):
    _fields_ = [("ancho", w.UINT), ("alto", w.UINT), ("num", w.UINT), ("den", w.UINT), ("formato", w.UINT),
                ("lineas", w.UINT), ("escalado", w.UINT), ("muestras", w.UINT), ("calidad", w.UINT),
                ("uso", w.UINT), ("buffers", w.UINT), ("hwnd", w.HWND), ("ventana", w.BOOL),
                ("efecto", w.UINT), ("flags", w.UINT)]


class _Mapeado(ctypes.Structure):
    _fields_ = [("datos", _P), ("paso", w.UINT), ("profundidad", w.UINT)]


_RGBA8 = 28
_DATOS = ctypes.c_float * (8 + 4 * MAX_ONDAS)


def _compilar(codigo: str, entrada: str, perfil: str):
    """Compila HLSL con d3dcompiler_47 (incluido en Windows 10/11). Devuelve un ID3DBlob."""
    dll = ctypes.WinDLL("d3dcompiler_47")
    dll.D3DCompile.argtypes = (ctypes.c_char_p, ctypes.c_size_t, ctypes.c_char_p, _P, _P, ctypes.c_char_p,
                               ctypes.c_char_p, w.UINT, w.UINT, _P, _P)
    fuente, blob, errores = codigo.encode("ascii", "replace"), _P(), _P()
    res = dll.D3DCompile(fuente, len(fuente), None, None, None, entrada.encode(), perfil.encode(), 1 << 15, 0,
                         ctypes.byref(blob), ctypes.byref(errores))
    detalle = ctypes.string_at(_metodo(errores, 3, _P)()).decode(errors="replace") if errores else ""
    _liberar(errores)
    if res < 0:
        raise RuntimeError(f"Sombreador: {detalle}")
    return blob


class Dispositivo:
    """Dispositivo D3D11 con el efecto compilado, compartido por todos los monitores."""

    def __init__(self, efecto: str, warp: bool = False):
        self._com: list = []
        d3d = ctypes.WinDLL("d3d11")
        d3d.D3D11CreateDevice.argtypes = (_P, w.UINT, _P, w.UINT, _P, w.UINT, w.UINT, _P, _P, _P)
        disp, ctx = _P(), _P()
        # 1 = GPU, 5 = WARP (por software; solo para máquinas sin GPU o pruebas).
        for tipo in (5,) if warp else (1, 5):
            res = d3d.D3D11CreateDevice(None, tipo, None, 0, None, 0, 7, ctypes.byref(disp), None, ctypes.byref(ctx))
            if res >= 0:
                break
        _hresult(res)
        self.por_software = tipo == 5
        self.disp, self.ctx = self._guardar(disp), self._guardar(ctx)
        try:
            self._preparar(efecto)
        except Exception:
            self.cerrar()
            raise

    def _guardar(self, objeto):
        self._com.append(objeto)
        return objeto

    def _preparar(self, efecto: str):
        H, U = ctypes.HRESULT, w.UINT
        codigo = hlsl(efecto)
        sombreadores = []
        for entrada, perfil, indice in (("vs", "vs_4_0", 12), ("ps", "ps_4_0", 15)):
            blob, sombreador = _compilar(codigo, entrada, perfil), _P()
            try:
                _metodo(self.disp, indice, H, _P, ctypes.c_size_t, _P, _P)(
                    _metodo(blob, 3, _P)(), _metodo(blob, 4, ctypes.c_size_t)(), None, ctypes.byref(sombreador))
            finally:
                _liberar(blob)
            sombreadores.append(self._guardar(sombreador))
        self.datos = self._guardar(_P())
        desc = (U * 6)(ctypes.sizeof(_DATOS), 0, 4, 0, 0, 0)     # D3D11_BIND_CONSTANT_BUFFER
        _metodo(self.disp, 3, H, _P, _P, _P)(ctypes.byref(desc), None, ctypes.byref(self.datos))
        # Filtro trilineal, espejo en los bordes: las ondas no dejan ver un marco negro.
        muestra = self._guardar(_P())
        desc = (U * 13)(0x15, 2, 2, 2, 0, 1, 1, 0, 0, 0, 0, 0, 0)
        ctypes.cast(ctypes.byref(desc, 48), ctypes.POINTER(ctypes.c_float))[0] = 1000.0    # MaxLOD
        _metodo(self.disp, 23, H, _P, _P)(ctypes.byref(desc), ctypes.byref(muestra))

        c = self.ctx
        _metodo(c, 24, None, U)(4)                                                  # lista de triángulos
        _metodo(c, 11, None, _P, _P, U)(sombreadores[0], None, 0)
        _metodo(c, 9, None, _P, _P, U)(sombreadores[1], None, 0)
        _metodo(c, 16, None, U, U, _P)(0, 1, ctypes.byref(self.datos))
        _metodo(c, 10, None, U, U, _P)(0, 1, ctypes.byref(muestra))
        self.actualizar = _metodo(c, 48, None, _P, U, _P, _P, U, U)
        self.texturas = _metodo(c, 8, None, U, U, _P)
        self.destino = _metodo(c, 33, None, U, _P, _P)
        self.vista = _metodo(c, 44, None, U, _P)
        self.dibujar = _metodo(c, 13, None, U, U)

    def textura(self, ancho: int, alto: int, rgba: bytes):
        """Textura con todos sus niveles de detalle; devuelve su ID3D11ShaderResourceView."""
        desc = (w.UINT * 11)(ancho, alto, 0, 1, _RGBA8, 1, 0, 0, 0x28, 0, 1)
        tex, vista = _P(), _P()
        _metodo(self.disp, 5, ctypes.HRESULT, _P, _P, _P)(ctypes.byref(desc), None, ctypes.byref(tex))
        try:
            self.actualizar(tex, 0, None, rgba, ancho * 4, 0)
            _metodo(self.disp, 7, ctypes.HRESULT, _P, _P, _P)(tex, None, ctypes.byref(vista))
        finally:
            _liberar(tex)
        _metodo(self.ctx, 54, None, _P)(vista)
        return vista

    def cerrar(self):
        while self._com:
            _liberar(self._com.pop())


class Lienzo:
    """Superficie de un monitor: cadena de intercambio, imagen vigente y fundido."""

    def __init__(self, d: Dispositivo, hwnd: int, ancho: int, alto: int):
        self.d, self.ancho, self.alto = d, ancho, alto
        self._cadena = self._buffer = self._rtv = None
        self._vieja = self._nueva = None
        self._cambio = 0.0
        H = ctypes.HRESULT
        dxgi, adaptador, fabrica = _P(), _P(), _P()
        try:
            _metodo(d.disp, 0, H, _P, _P)(
                ctypes.byref(_guid("54ec77fa-1377-44e6-8c32-88fd5f44c84c")), ctypes.byref(dxgi))
            _metodo(dxgi, 7, H, _P)(ctypes.byref(adaptador))
            _metodo(adaptador, 6, H, _P, _P)(
                ctypes.byref(_guid("7b7166ec-21c7-44ae-b21a-c9ae321ae369")), ctypes.byref(fabrica))
            # Presentación por copia (DISCARD): la de volteo no admite ventanas WS_EX_LAYERED.
            desc = _SwapDesc(ancho, alto, 0, 1, _RGBA8, 0, 0, 1, 0, 0x20, 1, hwnd, True, 0, 0)
            self._cadena = _P()
            _metodo(fabrica, 10, H, _P, _P, _P)(d.disp, ctypes.byref(desc), ctypes.byref(self._cadena))
            _metodo(fabrica, 8, H, w.HWND, w.UINT)(hwnd, 3)         # sin Alt+Intro
            self._buffer, self._rtv = _P(), _P()
            _metodo(self._cadena, 9, H, w.UINT, _P, _P)(
                0, ctypes.byref(_guid("6f15aaf2-d208-4e89-9ab4-489535d34f9c")), ctypes.byref(self._buffer))
            _metodo(d.disp, 9, H, _P, _P, _P)(self._buffer, None, ctypes.byref(self._rtv))
            self._presentar = _metodo(self._cadena, 8, H, w.UINT, w.UINT)
        except Exception:
            self.cerrar()
            raise
        finally:
            for objeto in (fabrica, adaptador, dxgi):
                _liberar(objeto)

    def poner_imagen(self, pixeles: tuple[int, int, bytes], ahora: float):
        nueva = self.d.textura(*pixeles)
        _liberar(self._vieja)
        self._vieja, self._nueva, self._cambio = self._nueva, nueva, ahora

    def fundiendo(self, ahora: float) -> bool:
        return self._vieja is not None and ahora - self._cambio < _SEG_FUNDIDO

    def pintar(self, t: float, ahora: float, raton: tuple[float, float], ondas) -> None:
        d = self.d
        avance = min(1.0, (ahora - self._cambio) / _SEG_FUNDIDO) if self._vieja else 1.0
        if avance >= 1.0 and self._vieja:
            _liberar(self._vieja)
            self._vieja = None
        mezcla = avance * avance * (3 - 2 * avance)
        datos = _DATOS(self.ancho, self.alto, t, mezcla, *raton, 0, 0, *(v for onda in ondas for v in onda))
        d.actualizar(d.datos, 0, None, ctypes.byref(datos), 0, 0)
        d.texturas(0, 2, ctypes.byref((_P * 2)(self._vieja or self._nueva, self._nueva)))
        d.destino(1, ctypes.byref(_P(self._rtv.value)), None)
        d.vista(1, ctypes.byref((ctypes.c_float * 6)(0, 0, self.ancho, self.alto, 0, 1)))
        d.dibujar(3, 0)

    def presentar(self):
        self._presentar(0, 0)

    def leer(self) -> bytes:
        """Copia RGBA de lo último pintado (antes de presentar). Para pruebas."""
        desc = (w.UINT * 11)(self.ancho, self.alto, 1, 1, _RGBA8, 1, 0, 3, 0, 0x20000, 0)
        copia, m, ctx = _P(), _Mapeado(), self.d.ctx
        _metodo(self.d.disp, 5, ctypes.HRESULT, _P, _P, _P)(ctypes.byref(desc), None, ctypes.byref(copia))
        try:
            _metodo(ctx, 47, None, _P, _P)(copia, self._buffer)
            _metodo(ctx, 14, ctypes.HRESULT, _P, w.UINT, w.UINT, w.UINT, _P)(copia, 0, 1, 0, ctypes.byref(m))
            filas = [ctypes.string_at(m.datos + y * m.paso, self.ancho * 4) for y in range(self.alto)]
            _metodo(ctx, 15, None, _P, w.UINT)(copia, 0)
            return b"".join(filas)
        finally:
            _liberar(copia)

    def cerrar(self):
        for nombre in ("_vieja", "_nueva", "_rtv", "_buffer", "_cadena"):
            _liberar(getattr(self, nombre))
            setattr(self, nombre, None)


# ─────────────────────────────────────────────────────────────
# Ventana detrás de los iconos
# ─────────────────────────────────────────────────────────────
_proc_ventana = None     # debe vivir tanto como la clase registrada, es decir, todo el proceso


def _registrar_clase(u, instancia):
    global _proc_ventana
    if _proc_ventana:
        return
    proc = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, w.HWND, w.UINT, w.WPARAM, w.LPARAM)

    class Clase(ctypes.Structure):
        _fields_ = [("style", w.UINT), ("proc", proc), ("extra", ctypes.c_int), ("extra2", ctypes.c_int),
                    ("inst", w.HINSTANCE), ("icono", _P), ("cursor", _P), ("pincel", _P),
                    ("menu", w.LPCWSTR), ("nombre", w.LPCWSTR)]

    # WM_ERASEBKGND: no borrar evita un parpadeo entre fotogramas.
    funcion = proc(lambda h, m, a, b: 1 if m == 0x14 else u.DefWindowProcW(h, m, a, b))
    if not u.RegisterClassW(ctypes.byref(Clase(proc=funcion, inst=instancia, nombre=_CLASE))):
        raise ctypes.WinError(ctypes.get_last_error())
    _proc_ventana = funcion


class Escritorio:
    """Localiza la capa del fondo y coloca en ella las ventanas de la animación."""

    def __init__(self):
        self.u = _user32()
        self._instancia = _kernel32().GetModuleHandleW(None)
        _registrar_clase(self.u, self._instancia)

    def buscar_capa(self) -> tuple[int, int | None]:
        """(ventana padre, ventana de iconos) con la jerarquía elevada; (WorkerW, None) con la clásica."""
        u = self.u
        progman = u.FindWindowW("Progman", None)
        if not progman:
            raise OSError("El Explorador no tiene escritorio")
        for intento in range(20):
            iconos = u.FindWindowExW(progman, None, "SHELLDLL_DefView", None)
            elevada = bool(u.GetWindowLongPtrW(progman, -20) & _EX_NOREDIRECTIONBITMAP)
            if iconos and elevada and u.FindWindowExW(progman, None, "WorkerW", None):
                return progman, iconos
            if not elevada:
                capa = self._workerw_clasico()
                if capa:
                    return capa, None
            if intento == 0:
                # Una sola vez: repetirlo puede deshacer la capa recién creada.
                u.SendMessageTimeoutW(progman, 0x052C, 0xD, 1, 0, 1000, None)
            time.sleep(0.1)
        raise OSError("No se encontró la capa del fondo de escritorio")

    def _workerw_clasico(self) -> int | None:
        """El WorkerW que sigue en orden Z a la ventana de primer nivel que contiene los iconos."""
        for hwnd in self._de_primer_nivel():
            if self.u.FindWindowExW(hwnd, None, "SHELLDLL_DefView", None):
                return self.u.FindWindowExW(None, hwnd, "WorkerW", None)
        return None

    def _de_primer_nivel(self) -> list[int]:
        ventanas: list[int] = []
        agregar = ctypes.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)(lambda hwnd, _: ventanas.append(hwnd) or True)
        self.u.EnumWindows(agregar, 0)
        return ventanas

    def crear(self, rect, padre: int, iconos: int | None) -> int:
        u = self.u
        x0, y0, x1, y1 = rect
        ex = _EX_LAYERED | _EX_TRANSPARENT | _EX_TOOLWINDOW | _EX_NOACTIVATE
        # Debe nacer como hija: en el escritorio elevado, una ventana creada suelta y adoptada
        # después con SetParent queda «visible» pero DWM no la compone (comprobado en 26100).
        hwnd = u.CreateWindowExW(ex, _CLASE, None, _WS_CHILD, 0, 0, x1 - x0, y1 - y0,
                                 padre, None, self._instancia, None)
        if not hwnd:
            raise ctypes.WinError(ctypes.get_last_error())
        u.SetLayeredWindowAttributes(hwnd, 0, 255, 2)
        self.colocar(hwnd, rect, padre, iconos)
        return hwnd

    def colocar(self, hwnd: int, rect, padre: int, iconos: int | None):
        p = w.POINT(rect[0], rect[1])
        self.u.MapWindowPoints(None, padre, ctypes.byref(p), 1)
        self.u.SetWindowPos(hwnd, iconos or 0, p.x, p.y, rect[2] - rect[0], rect[3] - rect[1],
                            _SWP_NOACTIVATE | _SWP_SHOWWINDOW)

    def bien_colocada(self, hwnd: int, iconos: int | None) -> bool:
        """El Explorador puede recrear su WorkerW por encima de la animación."""
        if iconos is None:
            return True
        anterior = self.u.GetWindow(hwnd, 3)      # GW_HWNDPREV
        while anterior and anterior != iconos and self._clase(anterior) == _CLASE:
            anterior = self.u.GetWindow(anterior, 3)
        return anterior == iconos

    def _clase(self, hwnd: int) -> str:
        buf = ctypes.create_unicode_buffer(64)
        self.u.GetClassNameW(hwnd, buf, 64)
        return buf.value

    def tapados(self, rects) -> list[bool]:
        """Por cada monitor, si una ventana maximizada o a pantalla completa cubre su área útil."""
        class Info(ctypes.Structure):
            _fields_ = [("tam", w.DWORD), ("monitor", w.RECT), ("util", w.RECT), ("flags", w.DWORD)]

        u, dwm = self.u, ctypes.WinDLL("dwmapi")
        dwm.DwmGetWindowAttribute.argtypes = (w.HWND, w.DWORD, _P, w.DWORD)
        utiles = []
        for rect in rects:
            info = Info(tam=ctypes.sizeof(Info))
            u.GetMonitorInfoW(u.MonitorFromRect(ctypes.byref(w.RECT(*rect)), 2), ctypes.byref(info))
            utiles.append(info.util)
        tapado = [False] * len(utiles)
        for hwnd in self._de_primer_nivel():
            if not u.IsWindowVisible(hwnd) or u.IsIconic(hwnd):
                continue
            # Superposiciones que dejan pasar los clics (FPS, grabadores) no tapan el fondo.
            if u.GetWindowLongPtrW(hwnd, -20) & (_EX_TRANSPARENT | _EX_TOOLWINDOW):
                continue
            r = w.RECT()
            u.GetWindowRect(hwnd, ctypes.byref(r))
            cubre = [r.left <= m.left and r.top <= m.top and r.right >= m.right and r.bottom >= m.bottom
                     for m in utiles]
            if not any(cubre) or self._clase(hwnd) in ("Progman", "WorkerW"):
                continue
            oculta = w.DWORD()     # DWMWA_CLOAKED: otro escritorio virtual o app suspendida
            dwm.DwmGetWindowAttribute(hwnd, 14, ctypes.byref(oculta), 4)
            if not oculta.value:
                tapado = [a or b for a, b in zip(tapado, cubre)]
        return tapado

    def puntero(self) -> tuple[int, int] | None:
        p = w.POINT()
        return (p.x, p.y) if self.u.GetCursorPos(ctypes.byref(p)) else None

    def atender_mensajes(self):
        msg = w.MSG()
        while self.u.PeekMessageW(ctypes.byref(msg), None, 0, 0, 1):
            self.u.DispatchMessageW(ctypes.byref(msg))


def con_bateria() -> bool:
    estado = (ctypes.c_ubyte * 12)()
    return bool(ctypes.WinDLL("kernel32").GetSystemPowerStatus(ctypes.byref(estado))) and estado[0] == 0


# ─────────────────────────────────────────────────────────────
# Bucle principal
# ─────────────────────────────────────────────────────────────
class _Pantalla:
    """Un monitor animado."""

    def __init__(self, esc: Escritorio, disp: Dispositivo, escena: Escena, padre: int, iconos: int | None):
        self.escena, self.ondas, self.lienzo = escena, Ondas(), None
        self.tapada, self.pendiente = False, True
        self.carga: Future | None = None
        self.raton = (0.5, 0.5)
        self.padre, self.iconos = padre, iconos
        x0, y0, x1, y1 = escena.rect
        # Se carga antes de crear la ventana: así nunca se ve un fotograma negro.
        pixeles = cargar(escena)
        self.hwnd = esc.crear(escena.rect, padre, iconos)
        try:
            self.lienzo = Lienzo(disp, self.hwnd, x1 - x0, y1 - y0)
            self.lienzo.poner_imagen(pixeles, 0.0)
        except Exception:
            self.cerrar(esc)
            raise

    def cuadro(self, t: float, ahora: float, puntero):
        if puntero:
            x0, y0, x1, y1 = self.escena.rect
            x, y = (puntero[0] - x0) / (x1 - x0), (puntero[1] - y0) / (y1 - y0)
            self.ondas.mover(x, y, ahora, (x1 - x0) / (y1 - y0))
            if 0 <= x <= 1 and 0 <= y <= 1:
                # Inercia: la profundidad y las luciérnagas siguen al puntero sin tirones.
                self.raton = tuple(a + (b - a) * 0.12 for a, b in zip(self.raton, (x, y)))
        self.pendiente = self.lienzo.fundiendo(ahora)
        self.lienzo.pintar(t, ahora, self.raton, self.ondas.datos(ahora))
        self.lienzo.presentar()

    def cerrar(self, esc: Escritorio):
        if self.lienzo:
            self.lienzo.cerrar()
        if esc.u.IsWindow(self.hwnd):
            esc.u.DestroyWindow(self.hwnd)


def _sesion(efecto: str, siempre: bool, parar: Callable[[], bool], hilo: ThreadPoolExecutor):
    """Anima hasta que `parar()` sea cierto, o lanza OSError si hay que montar todo otra vez."""
    esc, fondo = Escritorio(), FondoWindows()
    disp, pantallas = None, []
    padre = None
    try:
        escenas = fondo.escenas()
        if not escenas:
            raise OSError("Sin monitores")
        disp = Dispositivo(efecto)
        padre, iconos = esc.buscar_capa()
        for escena in escenas:
            pantallas.append(_Pantalla(esc, disp, escena, padre, iconos))
        log_event(f"Fondo animado: {efecto}, {len(pantallas)} monitor(es), "
                  f"escritorio {'elevado' if iconos else 'clásico'}, "
                  f"{'por software' if disp.por_software else 'con GPU'}", logging.INFO)
        inicio = time.perf_counter()
        sig_imagen, sig_pausa, sin_corriente = inicio + _SEG_IMAGEN, 0.0, False
        while not parar():
            ahora = time.perf_counter()
            esc.atender_mensajes()
            if ahora >= sig_pausa:
                sig_pausa = ahora + _SEG_PAUSA
                sin_corriente = not siempre and con_bateria()
                tapadas = esc.tapados([p.escena.rect for p in pantallas])
                for p, tapada in zip(pantallas, tapadas):
                    p.tapada = tapada and not siempre
                    if not esc.u.IsWindow(p.hwnd):
                        raise OSError("El Explorador se reinició")
                    if not esc.bien_colocada(p.hwnd, iconos):
                        esc.colocar(p.hwnd, p.escena.rect, padre, iconos)
            if ahora >= sig_imagen:
                sig_imagen = ahora + _SEG_IMAGEN
                try:
                    actuales = fondo.escenas()
                except OSError:
                    continue      # justo mientras Windows cambia el archivo
                if [e.rect for e in actuales] != [p.escena.rect for p in pantallas]:
                    raise OSError("Cambiaron los monitores")
                for p, escena in zip(pantallas, actuales):
                    if escena != p.escena and p.carga is None:
                        p.escena, p.carga = escena, hilo.submit(cargar, escena)
            activa = False
            puntero = esc.puntero()
            for p in pantallas:
                if p.carga and p.carga.done():
                    carga, p.carga = p.carga, None
                    if carga.exception():
                        # Ilegible o a medio escribir: sigue la anterior hasta que cambie el archivo.
                        log_exception(carga.exception())
                    else:
                        p.lienzo.poner_imagen(carga.result(), ahora)
                        p.pendiente = True
                # Con batería se congela, pero el cambio de imagen de Windows se sigue viendo.
                if not p.tapada and (p.pendiente or not sin_corriente):
                    p.cuadro((ahora - inicio) % 7200.0, ahora, puntero)
                    activa = True
            sobra = 1 / FPS - (time.perf_counter() - ahora)
            time.sleep(max(0.001, sobra) if activa else 0.2)
    finally:
        for p in pantallas:
            p.cerrar(esc)
        if disp:
            disp.cerrar()
        fondo.cerrar()
        if padre and esc.u.IsWindow(padre):
            # Que el Explorador repinte su fondo donde estaba la animación.
            esc.u.RedrawWindow(padre, None, None, 0x1 | 0x4 | 0x80)


def detener(espera: float = 5.0) -> bool:
    """Pide a la instancia en marcha que termine. True si ya no queda ninguna."""
    k = _kernel32()
    evento = k.OpenEventW(0x0002, False, _EVENTO)
    if not evento:
        return True
    k.SetEvent(evento)
    k.CloseHandle(evento)
    mutex = k.CreateMutexW(None, False, _MUTEX)
    try:
        libre = k.WaitForSingleObject(mutex, int(espera * 1000)) in (0, 0x80)
        if libre:
            k.ReleaseMutex(mutex)
        return libre
    finally:
        k.CloseHandle(mutex)


def ejecutar(efecto: str, siempre: bool = False, padre: int | None = None) -> int:
    """Anima el fondo hasta `detener()` o hasta que termine el proceso `padre`.

    Sustituye a la instancia anterior.
    """
    # Coordenadas físicas en todos los monitores aunque tengan distinto escalado.
    _user32().SetProcessDpiAwarenessContext(_P(-4))
    k = _kernel32()
    if not detener():
        return 1
    mutex = k.CreateMutexW(None, False, _MUTEX)
    if k.WaitForSingleObject(mutex, 0) not in (0, 0x80):
        return 1
    evento = k.CreateEventW(None, True, False, _EVENTO)
    k.ResetEvent(evento)
    # Si Escriba se cierra de golpe, la animación no debe quedarse huérfana (0x100000 = SYNCHRONIZE).
    app = k.OpenProcess(0x100000, False, padre) if padre else None

    def parar(ms: int = 0) -> bool:
        if padre and (not app or k.WaitForSingleObject(app, 0) == 0):
            return True
        return k.WaitForSingleObject(evento, ms) == 0

    fallos = 0
    hilo = ThreadPoolExecutor(1)
    try:
        while not parar():
            empezo = time.monotonic()
            try:
                _sesion(efecto, siempre, parar, hilo)
            except OSError as error:
                # Explorador reiniciado, GPU restablecida o monitores nuevos: montar otra vez.
                log_exception(error)
                fallos = 1 if time.monotonic() - empezo > 60 else fallos + 1
                if fallos >= 5:
                    return 1
                parar(int(_SEG_REINTENTO * 1000))
        return 0
    except KeyboardInterrupt:
        return 0
    finally:
        hilo.shutdown(wait=False, cancel_futures=True)
        k.CloseHandle(evento)
        k.ReleaseMutex(mutex)
        k.CloseHandle(mutex)
        if app:
            k.CloseHandle(app)
