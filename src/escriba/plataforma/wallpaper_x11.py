"""
Escriba — Fondo animado en Linux con X11: ventana tras los iconos e imagen vigente.

Quién dibuja el fondo decide si se puede animar:
- GNOME, Cinnamon y derivados: lo pinta el compositor y los iconos van en una ventana de
  escritorio transparente (profundidad 32). La nuestra, también de tipo escritorio, va debajo.
- Gestores ligeros (Openbox, i3, Fluxbox…): el fondo es el pixmap de la ventana raíz. La
  nuestra no la administra el gestor (`override_redirect`) y se queda al fondo de la pila.
- Xfce, MATE, LXDE…: una ventana opaca pinta a la vez el fondo y los iconos, así que no hay un
  «detrás». Solo se admite Xfce con los iconos del escritorio desactivados.
- KDE (Plasma pinta todo en su ventana) y Wayland no llegan aquí: `wallpaper.motivo_sin_soporte`.
"""

from __future__ import annotations

import ctypes
import glob
import os
import subprocess
import sys
import time
import xml.etree.ElementTree as ET
from ctypes import byref
from urllib.parse import unquote, urlparse

from escriba.plataforma.wallpaper import (
    AJUSTAR,
    CENTRAR,
    ESTIRAR,
    EXTENDER,
    MOSAICO,
    RELLENAR,
    Escena,
    SinSoporte,
    cargar,
)
from escriba.plataforma.wallpaper_gl import GL, Control, LienzoGL, detener  # noqa: F401

_I, _U, _L, _UL, _P = ctypes.c_int, ctypes.c_uint, ctypes.c_long, ctypes.c_ulong, ctypes.c_void_p
_S = ctypes.c_char_p
_PIXMAP_RAIZ = "raiz"      # `Escena.ruta` cuando la imagen sale del pixmap de la ventana raíz

# picture-options de GNOME, Cinnamon y derivados
_POSICIONES = {"zoom": RELLENAR, "scaled": AJUSTAR, "stretched": ESTIRAR, "centered": CENTRAR,
               "wallpaper": MOSAICO, "spanned": EXTENDER}


def preparar():
    pass


# ─────────────────────────────────────────────────────────────
# Imagen vigente en GNOME, Cinnamon y derivados
# ─────────────────────────────────────────────────────────────
def esquema_gsettings(escritorio: str) -> str:
    """Esquema de GSettings donde este escritorio guarda su fondo, o ""."""
    nombres = escritorio.upper().split(":")
    if "X-CINNAMON" in nombres or "CINNAMON" in nombres:
        return "org.cinnamon.desktop.background"
    if any(n in nombres for n in ("GNOME", "UNITY", "PANTHEON", "BUDGIE")):
        return "org.gnome.desktop.background"
    return ""


def _entorno_del_sistema() -> dict[str, str]:
    """El binario de PyInstaller antepone sus bibliotecas y podría romper los programas del sistema."""
    env = os.environ.copy()
    original = env.pop("LD_LIBRARY_PATH_ORIG", None)
    if original:
        env["LD_LIBRARY_PATH"] = original
    elif getattr(sys, "frozen", False):
        env.pop("LD_LIBRARY_PATH", None)
    return env


def _consultar(*args) -> str:
    try:
        return subprocess.run(args, capture_output=True, text=True, timeout=5, env=_entorno_del_sistema()).stdout
    except (OSError, subprocess.SubprocessError):
        return ""


def leer_ajustes(texto: str) -> dict[str, str]:
    """Convierte la salida de `gsettings list-recursively` en {clave: valor sin comillas}."""
    ajustes = {}
    for linea in texto.splitlines():
        partes = linea.split(" ", 2)
        if len(partes) == 3:
            ajustes[partes[1]] = partes[2].strip().strip("'\"")
    return ajustes


def color_hex(texto: str) -> tuple[int, int, int]:
    """Color de GSettings: `#rgb`, `#rrggbb`, `#rrrrggggbbbb` o `rgb(r,g,b)`."""
    try:
        if texto.startswith("#"):
            n = (len(texto) - 1) // 3
            canales = [texto[1 + i * n:1 + (i + 1) * n] for i in range(3)]
            return tuple(int((c * 2)[:2], 16) for c in canales)
        if texto.startswith("rgb"):
            return tuple(int(float(v)) for v in texto[texto.index("(") + 1:texto.index(")")].split(",")[:3])
    except ValueError:
        pass
    return (0, 0, 0)


def imagen_de_presentacion(ruta: str, ahora: float) -> str:
    """Imagen que toca a la hora `ahora` en una presentación XML de GNOME."""
    raiz = ET.parse(ruta).getroot()
    inicio = raiz.find("starttime")
    t0 = 0.0
    if inicio is not None:
        campos = [int(float(inicio.findtext(c, "0"))) for c in ("year", "month", "day", "hour", "minute", "second")]
        t0 = time.mktime((*campos, 0, 0, -1))
    pasos = []
    for paso in raiz:
        if paso.tag in ("static", "transition"):
            archivo = paso.find("file" if paso.tag == "static" else "to")
            if archivo is None:
                continue
            tallas = archivo.findall("size")     # variantes por resolución: la mayor
            texto = max(tallas, key=lambda s: int(s.get("width", 0))).text if tallas else archivo.text
            pasos.append((float(paso.findtext("duration", "0")), (texto or "").strip()))
    total = sum(d for d, _ in pasos)
    if not pasos:
        return ""
    resto = (ahora - t0) % total if total > 0 else 0.0
    for duracion, archivo in pasos:
        if resto < duracion:
            return archivo
        resto -= duracion
    return pasos[-1][1]


class FondoGSettings:
    """Fondo de GNOME, Cinnamon y derivados. Solo lee."""

    def __init__(self, esquema: str):
        self.esquema = esquema
        self._marca = None
        self._ajustes: dict[str, str] = {}
        config = os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")
        self._dconf = os.path.join(config, "dconf", "user")

    def ajustes(self) -> dict[str, str]:
        # Preguntar cuesta un proceso: solo si dconf cambió, o cada 30 s por si usa otro almacén.
        try:
            marca = (os.stat(self._dconf).st_mtime_ns, int(time.monotonic() / 30))
        except OSError:
            marca = (0, int(time.monotonic() / 5))
        if marca != self._marca:
            nuevos = leer_ajustes(_consultar("gsettings", "list-recursively", self.esquema))
            if nuevos:
                tema = _consultar("gsettings", "get", "org.gnome.desktop.interface", "color-scheme")
                nuevos["_oscuro"] = "1" if "prefer-dark" in tema else ""
                self._ajustes, self._marca = nuevos, marca
        if not self._ajustes:
            raise SinSoporte("no se pudo leer el fondo con gsettings")
        return self._ajustes

    def vigente(self) -> tuple[str, int, tuple[int, int, int]]:
        """(ruta o "", posición, color de fondo)."""
        a = self.ajustes()
        color = color_hex(a.get("primary-color", ""))
        uri = (a.get("picture-uri-dark") if a["_oscuro"] else "") or a.get("picture-uri", "")
        if a.get("picture-options") == "none" or not uri:
            return "", RELLENAR, color
        ruta = unquote(urlparse(uri).path) if "://" in uri else uri
        if ruta.endswith(".xml"):
            try:
                ruta = imagen_de_presentacion(ruta, time.time())
            except (OSError, ET.ParseError, ValueError):
                ruta = ""
        return ruta, _POSICIONES.get(a.get("picture-options", ""), RELLENAR), color


# ─────────────────────────────────────────────────────────────
# Xlib
# ─────────────────────────────────────────────────────────────
class _Atributos(ctypes.Structure):       # XSetWindowAttributes
    _fields_ = [("fondo_pixmap", _UL), ("fondo", _UL), ("borde_pixmap", _UL), ("borde", _UL), ("gravedad_bit", _I),
                ("gravedad", _I), ("respaldo", _I), ("planos", _UL), ("pixel", _UL), ("bajo", _I), ("eventos", _L),
                ("no_propagar", _L), ("sin_gestor", _I), ("mapa", _UL), ("cursor", _UL)]


class _Visual(ctypes.Structure):          # XVisualInfo
    _fields_ = [("visual", _P), ("id", _UL), ("pantalla", _I), ("profundidad", _I), ("clase", _I), ("r", _UL),
                ("g", _UL), ("b", _UL), ("colores", _I), ("bits", _I)]


class _Imagen(ctypes.Structure):          # XImage (solo el principio)
    _fields_ = [("ancho", _I), ("alto", _I), ("xoffset", _I), ("formato", _I), ("datos", _P), ("orden", _I),
                ("unidad", _I), ("orden_bits", _I), ("relleno", _I), ("profundidad", _I), ("paso", _I), ("bpp", _I)]


class _Monitor(ctypes.Structure):         # XineramaScreenInfo
    _fields_ = [("n", _I), ("x", ctypes.c_short), ("y", ctypes.c_short), ("w", ctypes.c_short), ("h", ctypes.c_short)]


class _Mensaje(ctypes.Structure):         # XClientMessageEvent
    _fields_ = [("tipo", _I), ("serie", _UL), ("enviado", _I), ("pantalla", _P), ("ventana", _UL), ("clase", _UL),
                ("formato", _I), ("datos", _L * 5), ("relleno", _L * 12)]


class _Apilar(ctypes.Structure):          # XWindowChanges
    _fields_ = [("x", _I), ("y", _I), ("w", _I), ("h", _I), ("borde", _I), ("hermana", _UL), ("modo", _I)]


def _biblioteca(nombre: str):
    try:
        return ctypes.CDLL(nombre)
    except OSError as error:
        raise SinSoporte(f"falta {nombre}") from error


# Un error de X (p. ej. una ventana que se cerró mientras se consultaba) no debe acabar el proceso.
_ignorar_error = ctypes.CFUNCTYPE(_I, _P, _P)(lambda _d, _e: 0)


class Pantalla:
    """Conexión con el servidor X y lo poco de Xlib que hace falta."""

    def __init__(self):
        x = self.x = _biblioteca("libX11.so.6")
        for nombre, res, args in (
            ("XOpenDisplay", _P, (_S,)),
            ("XCloseDisplay", _I, (_P,)),
            ("XSetErrorHandler", _P, (_P,)),
            ("XDefaultRootWindow", _UL, (_P,)),
            ("XDefaultScreen", _I, (_P,)),
            ("XInternAtom", _UL, (_P, _S, _I)),
            ("XGetWindowProperty", _I, (_P, _UL, _UL, _L, _L, _I, _UL, _P, _P, _P, _P, _P)),
            ("XChangeProperty", _I, (_P, _UL, _UL, _UL, _I, _I, _P, _I)),
            ("XFree", _I, (_P,)),
            ("XGetGeometry", _I, (_P, _UL, _P, _P, _P, _P, _P, _P, _P)),
            ("XTranslateCoordinates", _I, (_P, _UL, _UL, _I, _I, _P, _P, _P)),
            ("XQueryTree", _I, (_P, _UL, _P, _P, _P, _P)),
            ("XQueryPointer", _I, (_P, _UL, _P, _P, _P, _P, _P, _P, _P)),
            ("XCreateColormap", _UL, (_P, _UL, _P, _I)),
            ("XCreateWindow", _UL, (_P, _UL, _I, _I, _U, _U, _U, _I, _U, _P, _UL, _P)),
            ("XDestroyWindow", _I, (_P, _UL)),
            ("XMapWindow", _I, (_P, _UL)),
            ("XLowerWindow", _I, (_P, _UL)),
            ("XSendEvent", _I, (_P, _UL, _I, _L, _P)),
            ("XConfigureWindow", _I, (_P, _UL, _U, _P)),
            ("XSync", _I, (_P, _I)),
            ("XPending", _I, (_P,)),
            ("XNextEvent", _I, (_P, _P)),
            ("XGetImage", ctypes.POINTER(_Imagen), (_P, _UL, _I, _I, _U, _U, _UL, _I)),
        ):
            funcion = getattr(x, nombre)
            funcion.restype, funcion.argtypes = res, args
        self.d = x.XOpenDisplay(None)
        if not self.d:
            raise SinSoporte("no hay servidor X")
        x.XSetErrorHandler(_ignorar_error)
        self.raiz = x.XDefaultRootWindow(self.d)
        self._atomos: dict[str, int] = {}

    def cerrar(self):
        self.x.XCloseDisplay(self.d)

    def atomo(self, nombre: str) -> int:
        if nombre not in self._atomos:
            self._atomos[nombre] = self.x.XInternAtom(self.d, nombre.encode(), False)
        return self._atomos[nombre]

    def propiedad(self, ventana: int, nombre: str) -> list[int]:
        """Valores de 32 bits de una propiedad (ventanas, átomos, números); [] si no existe."""
        tipo, formato, n, resto, datos = _UL(), _I(), _UL(), _UL(), _P()
        if self.x.XGetWindowProperty(self.d, ventana, self.atomo(nombre), 0, 4096, False, 0, byref(tipo),
                                     byref(formato), byref(n), byref(resto), byref(datos)) or not datos:
            return []
        try:
            return list(ctypes.cast(datos, ctypes.POINTER(_UL))[:n.value]) if formato.value == 32 else []
        finally:
            self.x.XFree(datos)

    def texto(self, ventana: int, nombre: str) -> bytes:
        tipo, formato, n, resto, datos = _UL(), _I(), _UL(), _UL(), _P()
        if self.x.XGetWindowProperty(self.d, ventana, self.atomo(nombre), 0, 256, False, 0, byref(tipo),
                                     byref(formato), byref(n), byref(resto), byref(datos)) or not datos:
            return b""
        try:
            return ctypes.string_at(datos, n.value) if formato.value == 8 else b""
        finally:
            self.x.XFree(datos)

    def poner(self, ventana: int, nombre: str, tipo: int, valores: list[int]):
        datos = (_UL * len(valores))(*valores)
        self.x.XChangeProperty(self.d, ventana, self.atomo(nombre), tipo, 32, 0, datos, len(valores))

    def geometria(self, dibujable: int) -> tuple[int, int, int] | None:
        """(ancho, alto, profundidad) o None si ya no existe."""
        raiz, x, y, w, h, b, p = _UL(), _I(), _I(), _U(), _U(), _U(), _U()
        ok = self.x.XGetGeometry(self.d, dibujable, byref(raiz), byref(x), byref(y), byref(w), byref(h), byref(b),
                                 byref(p))
        return (w.value, h.value, p.value) if ok else None

    def rect(self, ventana: int) -> tuple[int, int, int, int] | None:
        tam, x, y, hija = self.geometria(ventana), _I(), _I(), _UL()
        if not tam:
            return None
        self.x.XTranslateCoordinates(self.d, ventana, self.raiz, 0, 0, byref(x), byref(y), byref(hija))
        return x.value, y.value, x.value + tam[0], y.value + tam[1]

    def hijas(self, ventana: int) -> list[int]:
        """Ventanas hijas, de abajo arriba."""
        raiz, padre, lista, n = _UL(), _UL(), ctypes.POINTER(_UL)(), _U()
        if not self.x.XQueryTree(self.d, ventana, byref(raiz), byref(padre), byref(lista), byref(n)) or not lista:
            return []
        try:
            return list(lista[:n.value])
        finally:
            self.x.XFree(lista)

    def mensaje(self, ventana: int, tipo: str, datos):
        """Petición al gestor de ventanas (ClientMessage a la ventana raíz)."""
        m = _Mensaje(tipo=33, ventana=ventana, clase=self.atomo(tipo), formato=32, datos=(_L * 5)(*datos))
        self.x.XSendEvent(self.d, self.raiz, 0, (1 << 19) | (1 << 20), byref(m))

    def de_escritorio(self) -> list[int]:
        """Ventanas de tipo escritorio, estén o no dentro del marco del gestor, de abajo arriba."""
        tipo = self.atomo("_NET_WM_WINDOW_TYPE_DESKTOP")
        return [v for marco in self.hijas(self.raiz) for v in (marco, *self.hijas(marco))
                if tipo in self.propiedad(v, "_NET_WM_WINDOW_TYPE")]

    def monitores(self) -> list[tuple[int, int, int, int]]:
        try:
            xi = ctypes.CDLL("libXinerama.so.1")
            xi.XineramaQueryScreens.restype = ctypes.POINTER(_Monitor)
            xi.XineramaQueryScreens.argtypes = (_P, _P)
            n = _I()
            lista = xi.XineramaQueryScreens(self.d, byref(n))
            if lista:
                rects = [(m.x, m.y, m.x + m.w, m.y + m.h) for m in lista[:n.value]]
                self.x.XFree(lista)
                return list(dict.fromkeys(rects))      # en modo espejo se repiten
        except OSError:
            pass
        ancho, alto, _ = self.geometria(self.raiz)
        return [(0, 0, ancho, alto)]

    def leer_pixmap(self, pixmap: int):
        """Imagen de Pillow con el contenido de un pixmap, o None si ya no existe."""
        from PIL import Image

        tam = self.geometria(pixmap)
        if not tam:
            return None
        p = self.x.XGetImage(self.d, pixmap, 0, 0, tam[0], tam[1], 0xFFFFFFFF, 2)
        if not p:
            return None
        img = p.contents
        try:
            if img.bpp != 32 or img.profundidad not in (24, 32):
                raise SinSoporte(f"pantalla de {img.profundidad} bits")
            datos = ctypes.string_at(img.datos, img.paso * img.alto)
            return Image.frombuffer("RGB", (img.ancho, img.alto), datos, "raw", "BGRX", img.paso, 1).copy()
        finally:
            # XDestroyImage es una macro: libera los datos y la estructura.
            libc = ctypes.CDLL(None)
            libc.free.argtypes = (_P,)
            libc.free(img.datos)
            self.x.XFree(p)


# ─────────────────────────────────────────────────────────────
# Ventana y motor
# ─────────────────────────────────────────────────────────────
class LienzoX11(LienzoGL):
    def __init__(self, motor: Motor, rect):
        self.motor, self.pantalla = motor, motor.pantalla
        x, d, glx = self.pantalla.x, self.pantalla.d, motor.glx
        ancho, alto = rect[2] - rect[0], rect[3] - rect[1]
        info = motor.visual.contents
        atributos = _Atributos(fondo=0, borde=0, sin_gestor=motor.sin_gestor,
                               mapa=x.XCreateColormap(d, self.pantalla.raiz, info.visual, 0))
        # CWBackPixel | CWBorderPixel | CWOverrideRedirect | CWColormap
        self.ventana = x.XCreateWindow(d, self.pantalla.raiz, rect[0], rect[1], ancho, alto, 0, info.profundidad, 1,
                                       info.visual, 0x2 | 0x8 | 0x200 | 0x2000, byref(atributos))
        self.contexto = None
        try:
            motor.vestir(self.ventana, rect)
            self.contexto = motor.crear_contexto()
            self.activar()
            super().__init__(GL(lambda n: glx.glXGetProcAddressARB(n.encode())), motor.efecto, ancho, alto)
            x.XMapWindow(d, self.ventana)
            motor.colocar(self.ventana)
            x.XSync(d, False)
        except Exception:
            self.cerrar()
            raise

    def activar(self):
        if not self.motor.glx.glXMakeCurrent(self.pantalla.d, self.ventana, self.contexto):
            raise OSError("Se perdió la ventana del fondo")

    def presentar(self):
        self.motor.glx.glXSwapBuffers(self.pantalla.d, self.ventana)

    def cerrar(self):
        self.motor.glx.glXMakeCurrent(self.pantalla.d, 0, None)
        if self.contexto:
            self.motor.glx.glXDestroyContext(self.pantalla.d, self.contexto)     # y con él sus texturas
        self.pantalla.x.XDestroyWindow(self.pantalla.d, self.ventana)
        self.pantalla.x.XSync(self.pantalla.d, False)


class Motor:
    """Lo que necesita `wallpaper.ejecutar` en Linux con X11."""

    def __init__(self, efecto: str):
        self.efecto = efecto
        self.pantalla = Pantalla()
        try:
            self._elegir_escritorio()
            self._preparar_glx()
        except Exception:
            self.pantalla.cerrar()
            raise
        self._pixmap, self._raiz = 0, None
        self._renderizador = ""
        self._empujones: dict[int, int] = {}     # ventana del fondo → ventana de un píxel (0: ya no hace falta)

    # ── Dónde va la ventana ─────────────────────────────────
    def _elegir_escritorio(self):
        p = self.pantalla
        escritorio = os.environ.get("XDG_CURRENT_DESKTOP", "")
        esquema = esquema_gsettings(escritorio)
        self._es_cinnamon = "cinnamon" in escritorio.lower()
        self.fondo = FondoGSettings(esquema) if esquema else None
        self.encima_de = None         # ventana opaca sobre la que ponerse (Xfce sin iconos)
        for ventana in p.de_escritorio():
            tam = p.geometria(ventana)
            if not tam or tam[2] == 32:
                continue              # transparente: solo lleva los iconos
            if b"xfdesktop" in p.texto(ventana, "WM_CLASS") and self._xfce_sin_iconos():
                self.encima_de = ventana
                continue
            raise SinSoporte("una ventana opaca dibuja el fondo junto con los iconos")
        if not esquema and not p.propiedad(p.raiz, "_XROOTPMAP_ID"):
            raise SinSoporte("no se sabe qué imagen hay de fondo")
        # Un compositor como Mutter pone encima de todo las ventanas sin gestor: ahí hay que ser
        # una ventana de escritorio normal. En el resto, sin gestor nadie la mueve ni la enmarca.
        self.sin_gestor = not esquema

    @staticmethod
    def _xfce_sin_iconos() -> bool:
        return _consultar("xfconf-query", "-c", "xfce4-desktop", "-p", "/desktop-icons/style").strip() == "0"

    def vestir(self, ventana: int, rect):
        """Propiedades que piden al gestor una ventana de escritorio, fija y sin foco."""
        p, atomo, cardinal = self.pantalla, 4, 6
        p.poner(ventana, "_NET_WM_WINDOW_TYPE", atomo, [p.atomo("_NET_WM_WINDOW_TYPE_DESKTOP")])
        # Sin BELOW: Mutter pone esa capa por encima de la del escritorio y taparía los iconos.
        p.poner(ventana, "_NET_WM_STATE", atomo, [p.atomo(f"_NET_WM_STATE_{e}") for e in (
            "STICKY", "SKIP_TASKBAR", "SKIP_PAGER")])
        p.poner(ventana, "_NET_WM_DESKTOP", cardinal, [0xFFFFFFFF])
        p.poner(ventana, "_MOTIF_WM_HINTS", p.atomo("_MOTIF_WM_HINTS"), [2, 0, 0, 0, 0])      # sin marco
        p.poner(ventana, "WM_HINTS", p.atomo("WM_HINTS"), [1, 0, 0, 0, 0, 0, 0, 0, 0])        # no quiere foco
        # Posición y tamaño puestos por el usuario: el gestor no debe recolocarla.
        x0, y0, x1, y1 = rect
        w, h = x1 - x0, y1 - y0
        p.poner(ventana, "WM_NORMAL_HINTS", p.atomo("WM_SIZE_HINTS"), [0x3, x0, y0, w, h, *[0] * 13])
        p.x.XChangeProperty(p.d, ventana, p.atomo("WM_CLASS"), 31, 8, 0, b"escriba-fondo\0Escriba-fondo\0", 28)
        try:
            # Zona de entrada vacía: los clics llegan al escritorio.
            ext = ctypes.CDLL("libXext.so.6")
            ext.XShapeCombineRectangles.argtypes = (_P, _UL, _I, _I, _I, _P, _I, _I, _I)
            ext.XShapeCombineRectangles(p.d, ventana, 2, 0, 0, None, 0, 0, 0)
        except OSError:
            pass

    def colocar(self, ventana: int):
        p = self.pantalla
        if self.encima_de:
            cambios = _Apilar(hermana=self._marco(self.encima_de), modo=0)
            p.x.XConfigureWindow(p.d, ventana, 0x20 | 0x40, byref(cambios))      # CWSibling | CWStackMode
        else:
            p.x.XLowerWindow(p.d, ventana)
            # Mutter y Muffin ignoran lo anterior si otra ventana tiene el foco; esto no.
            p.mensaje(ventana, "_NET_RESTACK_WINDOW", (2, 0, 1, 0, 0))      # origen 2: paginador; 1: Below

    def _marco(self, ventana: int) -> int:
        """Ventana de primer nivel que contiene a `ventana`."""
        arriba = self.pantalla.hijas(self.pantalla.raiz)
        if ventana in arriba:
            return ventana
        return next((m for m in arriba if ventana in self.pantalla.hijas(m)), ventana)

    def revisar(self, lienzo: LienzoX11, escena: Escena):
        p = self.pantalla
        if not p.geometria(lienzo.ventana):
            raise OSError("Se cerró la ventana del fondo")
        orden = p.hijas(p.raiz)
        mia = self._marco(lienzo.ventana)
        otras = [self._marco(v) for v in p.de_escritorio()
                 if not p.texto(v, "WM_CLASS").startswith(b"escriba-fondo")]
        if self.encima_de:
            if not p.geometria(self.encima_de):
                raise OSError("Se reinició el escritorio")
            mal = orden.index(mia) < orden.index(self._marco(self.encima_de)) if mia in orden else False
        else:
            # Los iconos aparecieron después (o el gestor nos subió): volver al fondo.
            mal = any(v in orden and mia in orden and orden.index(v) < orden.index(mia) for v in otras)
            if self.sin_gestor and otras:
                raise OSError("Apareció un escritorio")     # se vuelve a elegir dónde ponerse
        if mal:
            self.colocar(lienzo.ventana)
            self._empujones.pop(lienzo.ventana, None)
        elif self._es_cinnamon and otras and mia in orden:
            self._empujar(lienzo.ventana)

    def _empujar(self, ventana: int):
        """Hace que Cinnamon dibuje las ventanas de escritorio en su orden real.

        Muffin las guarda en un grupo aparte y solo lo reordena si ve cambiar una ventana corriente: con
        el escritorio vacío, la última en llegar (la nuestra) taparía los iconos aunque en X esté debajo.
        Una ventana de un píxel que aparece y desaparece lo obliga a revisarlo.
        """
        p, estado = self.pantalla, self._empujones.get(ventana)
        if estado is None:
            # Ha de llevarla el gestor (sin él iría a otro grupo): sin marco, sin foco y fuera de la barra.
            atributos = _Atributos(eventos=0)
            pixel = p.x.XCreateWindow(p.d, p.raiz, 0, 0, 1, 1, 0, 0, 1, None, 0x2, byref(atributos))
            p.poner(pixel, "_NET_WM_WINDOW_TYPE", 4, [p.atomo("_NET_WM_WINDOW_TYPE_SPLASH")])
            p.poner(pixel, "_NET_WM_STATE", 4, [p.atomo("_NET_WM_STATE_SKIP_TASKBAR"),
                                                p.atomo("_NET_WM_STATE_SKIP_PAGER")])
            p.poner(pixel, "_NET_WM_USER_TIME", 6, [0])
            p.poner(pixel, "WM_HINTS", p.atomo("WM_HINTS"), [1, 0, 0, 0, 0, 0, 0, 0, 0])
            p.x.XMapWindow(p.d, pixel)
            self._empujones[ventana] = pixel
        elif estado:
            p.x.XDestroyWindow(p.d, estado)
            self._empujones[ventana] = 0
        p.x.XSync(p.d, False)

    # ── OpenGL ──────────────────────────────────────────────
    def _preparar_glx(self):
        glx = self.glx = _biblioteca("libGL.so.1")
        for nombre, res, args in (
            ("glXChooseFBConfig", ctypes.POINTER(_P), (_P, _I, _P, _P)),
            ("glXGetVisualFromFBConfig", ctypes.POINTER(_Visual), (_P, _P)),
            ("glXGetProcAddressARB", _P, (_S,)),
            ("glXMakeCurrent", _I, (_P, _UL, _P)),
            ("glXDestroyContext", None, (_P, _P)),
            ("glXSwapBuffers", None, (_P, _UL)),
        ):
            funcion = getattr(glx, nombre)
            funcion.restype, funcion.argtypes = res, args
        p, n = self.pantalla, _I()
        # RGBA de 8 bits, doble buffer, ventana TrueColor.
        pedido = (_I * 13)(0x8010, 1, 0x22, 0x8002, 8, 8, 9, 8, 10, 8, 5, 1, 0)
        lista = glx.glXChooseFBConfig(p.d, p.x.XDefaultScreen(p.d), pedido, byref(n))
        self.visual = None
        # Sin transparencia: con un visual de 32 bits el compositor mezclaría la ventana.
        for config in lista[:n.value] if lista else []:
            visual = glx.glXGetVisualFromFBConfig(p.d, config)
            if visual and visual.contents.profundidad == 24:
                self.config, self.visual = config, visual
                break
        if not self.visual:
            raise SinSoporte("sin OpenGL en esta pantalla")

    def crear_contexto(self):
        crear = self.glx.glXGetProcAddressARB(b"glXCreateContextAttribsARB")
        if not crear:
            raise SinSoporte("OpenGL demasiado antiguo")
        crear = ctypes.CFUNCTYPE(_P, _P, _P, _P, _I, _P)(crear)
        version = (_I * 7)(0x2091, 3, 0x2092, 3, 0x9126, 1, 0)       # 3.3 core
        contexto = crear(self.pantalla.d, self.config, None, True, version)
        self.pantalla.x.XSync(self.pantalla.d, False)
        if not contexto:
            raise SinSoporte("hace falta OpenGL 3.3")
        return contexto

    def lienzo(self, escena: Escena) -> LienzoX11:
        lienzo = LienzoX11(self, escena.rect)
        self._renderizador = (lienzo.gl.glGetString(0x1F01) or b"").decode(errors="replace")
        return lienzo

    def soltar(self, lienzo: LienzoX11):
        lienzo.cerrar()

    @property
    def descripcion(self) -> str:
        donde = "sobre xfdesktop" if self.encima_de else "ventana raíz" if self.sin_gestor else "bajo los iconos"
        return f"{donde}, {self._renderizador}"

    # ── Imagen ──────────────────────────────────────────────
    def escenas(self) -> list[Escena]:
        p = self.pantalla
        monitores = p.monitores()
        virtual = (min(m[0] for m in monitores), min(m[1] for m in monitores),
                   max(m[2] for m in monitores), max(m[3] for m in monitores))
        if self.fondo:
            ruta, posicion, color = self.fondo.vigente()
            try:
                marca = os.stat(ruta).st_mtime_ns if ruta else 0
            except OSError:
                ruta, marca = "", 0       # imagen borrada: el compositor deja el color
            return [Escena(m, ruta, marca, posicion, color, virtual) for m in monitores]
        pixmap = (p.propiedad(p.raiz, "_XROOTPMAP_ID") or [0])[0]
        if pixmap != self._pixmap:
            raiz = p.leer_pixmap(pixmap) if pixmap else None
            if raiz is None:
                raise OSError("El fondo está cambiando")
            self._pixmap, self._raiz = pixmap, raiz
        # El pixmap cubre todo el escritorio virtual, ya encuadrado.
        ancho, alto, _ = p.geometria(p.raiz)
        return [Escena(m, _PIXMAP_RAIZ, pixmap, EXTENDER, (0, 0, 0), (0, 0, ancho, alto)) for m in monitores]

    def cargar(self, escena: Escena) -> tuple[int, int, bytes]:
        if escena.ruta != _PIXMAP_RAIZ:
            return cargar(escena)
        raiz = self._raiz
        return cargar(escena, abrir=lambda _e: raiz.copy())

    # ── Estado del escritorio ───────────────────────────────
    def tapados(self, lienzos, rects) -> list[bool]:
        """Monitores cubiertos por una ventana maximizada, a pantalla completa o casi tan grande."""
        p = self.pantalla
        actual = p.propiedad(p.raiz, "_NET_CURRENT_DESKTOP")
        oculta, dock, fondo = (p.atomo(n) for n in (
            "_NET_WM_STATE_HIDDEN", "_NET_WM_WINDOW_TYPE_DOCK", "_NET_WM_WINDOW_TYPE_DESKTOP"))
        tapado = [False] * len(rects)
        for ventana in p.propiedad(p.raiz, "_NET_CLIENT_LIST_STACKING") or p.propiedad(p.raiz, "_NET_CLIENT_LIST"):
            tipos = p.propiedad(ventana, "_NET_WM_WINDOW_TYPE")
            if fondo in tipos or dock in tipos or oculta in p.propiedad(ventana, "_NET_WM_STATE"):
                continue
            suyo = p.propiedad(ventana, "_NET_WM_DESKTOP")
            if actual and suyo and (suyo[0] & 0xFFFFFFFF) not in (actual[0], 0xFFFFFFFF):
                continue
            r = p.rect(ventana)
            if not r:
                continue
            for i, m in enumerate(rects):
                ancho = min(r[2], m[2]) - max(r[0], m[0])
                alto = min(r[3], m[3]) - max(r[1], m[1])
                if ancho > 0 and alto > 0 and ancho * alto >= 0.88 * (m[2] - m[0]) * (m[3] - m[1]):
                    tapado[i] = True
        return tapado

    def puntero(self) -> tuple[int, int] | None:
        p = self.pantalla
        raiz, hija, x, y, wx, wy, teclas = _UL(), _UL(), _I(), _I(), _I(), _I(), _U()
        ok = p.x.XQueryPointer(p.d, p.raiz, byref(raiz), byref(hija), byref(x), byref(y), byref(wx), byref(wy),
                               byref(teclas))
        return (x.value, y.value) if ok else None

    def atender_mensajes(self):
        evento = (_L * 24)()
        while self.pantalla.x.XPending(self.pantalla.d):
            self.pantalla.x.XNextEvent(self.pantalla.d, evento)

    def con_bateria(self) -> bool:
        conectado = []
        for ruta in glob.glob("/sys/class/power_supply/*/online"):
            try:
                with open(ruta, encoding="ascii") as fh:
                    conectado.append(fh.read().strip() != "0")
            except OSError:
                pass
        return bool(conectado) and not any(conectado)

    def cerrar(self):
        self.pantalla.cerrar()
