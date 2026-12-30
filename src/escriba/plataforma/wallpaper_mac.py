"""
Escriba — Fondo animado: ventana de escritorio en macOS (AppKit y OpenGL, con PyObjC).

La ventana queda sobre la imagen del sistema y bajo los iconos del Finder. Todo ocurre en el
hilo principal, salvo `cargar`, que solo usa Core Graphics.
"""

from __future__ import annotations

import base64
import ctypes
import os
import plistlib
import subprocess
from datetime import datetime

import objc
import Quartz
from AppKit import (
    NSApplication,
    NSBackingStoreBuffered,
    NSColor,
    NSColorSpace,
    NSEvent,
    NSOpenGLContext,
    NSOpenGLPixelFormat,
    NSOpenGLView,
    NSScreen,
    NSWindow,
    NSWorkspace,
)
from Foundation import NSURL, NSDefaultRunLoopMode, NSMakeRect, NSUserDefaults

from escriba.plataforma.wallpaper import AJUSTAR, CENTRAR, ESTIRAR, RELLENAR, Escena, SinSoporte, cargar
from escriba.plataforma.wallpaper_gl import GL, Control, LienzoGL, detener

__all__ = ["Control", "Motor", "detener", "preparar"]

_VIDEOS = (".mov", ".mp4", ".m4v")
_ATRIBUTOS_GL = [
    99, 0x4100,      # NSOpenGLPFAOpenGLProfile: 4.1 core, compatible con GLSL 3.30
    5, 8, 24,        # doble buffer y color de 24 bits
    96,              # admite la GPU integrada en los Mac con dos
    0,
]


def preparar():
    """Aplicación sin icono en el Dock ni menú."""
    NSApplication.sharedApplication().setActivationPolicy_(1)      # accesoria


# ─────────────────────────────────────────────────────────────
# Imagen vigente
# ─────────────────────────────────────────────────────────────
def indice_dinamico(tipo: str, datos: dict, hora: float, oscuro: bool) -> int:
    """Qué imagen de un fondo dinámico toca ahora. `hora` va de 0 a 1 (fracción del día)."""
    aspecto = datos if tipo == "apr" else datos.get("ap", {})
    if tipo == "h24" and datos.get("ti"):
        momentos = sorted(datos["ti"], key=lambda m: m["t"])
        pasados = [m for m in momentos if m["t"] <= hora]
        return int((pasados or momentos)[-1]["i"])
    # Los solares dependen de la posición del Sol donde está el equipo: basta con claro u oscuro.
    return int(aspecto.get("d" if oscuro else "l", 0))


def _leer_dinamico(fuente) -> tuple[str, dict] | None:
    """Tipo y tabla de un HEIC dinámico, o None si es una imagen corriente."""
    if Quartz.CGImageSourceGetCount(fuente) < 2:
        return None
    metadatos = Quartz.CGImageSourceCopyMetadataAtIndex(fuente, 0, None)
    for tipo in ("h24", "solar", "apr"):
        valor = metadatos and Quartz.CGImageMetadataCopyStringValueWithPath(metadatos, None, f"apple_desktop:{tipo}")
        if valor:
            return tipo, plistlib.loads(base64.b64decode(str(valor)))
    return None


def _fuente(ruta: str):
    return Quartz.CGImageSourceCreateWithURL(NSURL.fileURLWithPath_(ruta), None)


def leer_imagen(ruta: str, indice: int = 0):
    """Imagen de Pillow en sRGB leída con ImageIO (admite HEIC), ya girada según su orientación."""
    from PIL import Image

    fuente = _fuente(ruta)
    opciones = {
        Quartz.kCGImageSourceCreateThumbnailFromImageAlways: True,
        Quartz.kCGImageSourceCreateThumbnailWithTransform: True,
        Quartz.kCGImageSourceThumbnailMaxPixelSize: 8192,
    }
    imagen = fuente and Quartz.CGImageSourceCreateThumbnailAtIndex(fuente, indice, opciones)
    if not imagen:
        raise OSError("No se pudo leer la imagen del fondo")
    ancho, alto = Quartz.CGImageGetWidth(imagen), Quartz.CGImageGetHeight(imagen)
    datos = bytearray(ancho * alto * 4)
    lienzo = Quartz.CGBitmapContextCreate(
        datos, ancho, alto, 8, ancho * 4, Quartz.CGColorSpaceCreateWithName(Quartz.kCGColorSpaceSRGB),
        Quartz.kCGImageAlphaPremultipliedLast)
    Quartz.CGContextDrawImage(lienzo, Quartz.CGRectMake(0, 0, ancho, alto), imagen)
    del lienzo
    return Image.frombuffer("RGBA", (ancho, alto), bytes(datos), "raw", "RGBA", 0, 1)


def imagen_de_carpeta(carpeta: str, salida_lsof: str) -> str:
    """La única imagen de `carpeta` que tiene abierta el proceso del fondo, o "" si no está claro."""
    carpeta = os.path.realpath(carpeta).rstrip("/") + "/"
    abiertas = {linea[1:] for linea in salida_lsof.splitlines() if linea.startswith("n/")}
    dentro = {ruta for ruta in abiertas if os.path.realpath(ruta).startswith(carpeta)}
    return dentro.pop() if len(dentro) == 1 else ""


def _abiertas_por_el_fondo() -> str:
    try:
        return subprocess.run(
            ["/usr/sbin/lsof", "-Fn", "-c", "Wallpaper"], capture_output=True, text=True, timeout=5).stdout
    except (OSError, subprocess.TimeoutExpired):
        return ""


def _color(color) -> tuple[int, int, int]:
    color = color and color.colorUsingColorSpace_(NSColorSpace.sRGBColorSpace())
    if not color:
        return 0, 0, 0
    return tuple(round(255 * v) for v in (color.redComponent(), color.greenComponent(), color.blueComponent()))


# ─────────────────────────────────────────────────────────────
# Ventana y motor
# ─────────────────────────────────────────────────────────────
class LienzoMac(LienzoGL):
    def __init__(self, motor: Motor, escena: Escena):
        x0, y0, x1, y1 = escena.rect
        ancho, alto = x1 - x0, y1 - y0
        marco = NSMakeRect(x0, motor.altura - y1, ancho, alto)
        self.contexto = None
        ventana = self.ventana = NSWindow.alloc().initWithContentRect_styleMask_backing_defer_(
            marco, 0, NSBackingStoreBuffered, False)
        ventana.setReleasedWhenClosed_(False)
        # Uno por encima de la imagen del sistema; los iconos del Finder están veinte más arriba.
        ventana.setLevel_(Quartz.CGWindowLevelForKey(Quartz.kCGDesktopWindowLevelKey) + 1)
        ventana.setCollectionBehavior_((1 << 0) | (1 << 4) | (1 << 6))      # todos los espacios, fija, sin Cmd+`
        ventana.setIgnoresMouseEvents_(True)
        ventana.setHasShadow_(False)
        ventana.setBackgroundColor_(NSColor.blackColor())
        ventana.setColorSpace_(NSColorSpace.sRGBColorSpace())
        ventana.setAnimationBehavior_(2)       # sin animación al aparecer
        vista = NSOpenGLView.alloc().initWithFrame_pixelFormat_(NSMakeRect(0, 0, ancho, alto), motor.formato)
        vista.setWantsBestResolutionOpenGLSurface_(True)
        ventana.setContentView_(vista)
        try:
            self.contexto = NSOpenGLContext.alloc().initWithFormat_shareContext_(motor.formato, None)
            if not self.contexto:
                raise OSError("No se pudo crear el contexto de OpenGL")
            vista.setOpenGLContext_(self.contexto)
            self.contexto.setView_(vista)
            ventana.orderFrontRegardless()
            self.activar()
            super().__init__(GL(motor.direccion), motor.efecto,
                             round(ancho * escena.escala), round(alto * escena.escala))
            motor.renderizador = (self.gl.glGetString(0x1F01) or b"").decode(errors="replace")
        except Exception:
            self.cerrar()
            raise

    def activar(self):
        self.contexto.makeCurrentContext()

    def presentar(self):
        self.contexto.flushBuffer()

    def cerrar(self):
        NSOpenGLContext.clearCurrentContext()
        if self.contexto:
            self.contexto.clearDrawable()
        self.ventana.orderOut_(None)
        self.ventana.close()


class Motor:
    """Lo que necesita `wallpaper.ejecutar` en macOS."""

    def __init__(self, efecto: str):
        self.efecto, self.altura, self.renderizador = efecto, 0, ""
        self.formato = NSOpenGLPixelFormat.alloc().initWithAttributes_(_ATRIBUTOS_GL)
        if not self.formato:
            raise SinSoporte("sin OpenGL 4.1")
        self._gl = ctypes.CDLL("/System/Library/Frameworks/OpenGL.framework/OpenGL")
        self._dinamicos: dict[tuple[str, int], tuple[str, dict] | None] = {}
        self._carpetas: dict[str, str] = {}
        try:
            energia = ctypes.CDLL("/System/Library/Frameworks/IOKit.framework/IOKit")
            self._autonomia = energia.IOPSGetTimeRemainingEstimate
            self._autonomia.restype = ctypes.c_double
        except (OSError, AttributeError):
            self._autonomia = None

    @property
    def descripcion(self) -> str:
        return f"macOS, {self.renderizador}"

    def direccion(self, nombre: str):
        funcion = getattr(self._gl, nombre, None)
        return funcion and ctypes.cast(funcion, ctypes.c_void_p).value

    # ── Imágenes ────────────────────────────────────────────
    def escenas(self) -> list[Escena]:
        with objc.autorelease_pool():
            pantallas = list(NSScreen.screens())
            if not pantallas:
                return []
            # AppKit cuenta desde abajo a la izquierda de la pantalla principal, que es la primera.
            self.altura = round(pantallas[0].frame().size.height)
            marcos = []
            for pantalla in pantallas:
                f = pantalla.frame()
                x, y = round(f.origin.x), self.altura - round(f.origin.y + f.size.height)
                marcos.append((x, y, x + round(f.size.width), y + round(f.size.height)))
            virtual = (min(m[0] for m in marcos), min(m[1] for m in marcos),
                       max(m[2] for m in marcos), max(m[3] for m in marcos))
            return [self._escena(p, m, virtual) for p, m in zip(pantallas, marcos)]

    def _escena(self, pantalla, rect, virtual) -> Escena:
        espacio = NSWorkspace.sharedWorkspace()
        url = espacio.desktopImageURLForScreen_(pantalla)
        opciones = espacio.desktopImageOptionsForScreen_(pantalla) or {}
        ruta = str(url.path()) if url else ""
        if os.path.isdir(ruta):
            ruta = self._de_carpeta(ruta)
        if ruta.lower().endswith(_VIDEOS):
            raise SinSoporte("el fondo del sistema es un vídeo")
        marca = os.stat(ruta).st_mtime_ns if ruta else 0
        escalado = int(opciones.get("NSWorkspaceDesktopImageScalingKey", 3))
        posicion = {1: ESTIRAR, 2: CENTRAR}.get(escalado)
        if posicion is None:
            posicion = RELLENAR if opciones.get("NSWorkspaceDesktopImageAllowClippingKey", True) else AJUSTAR
        return Escena(rect, ruta, marca, posicion, _color(opciones.get("NSWorkspaceDesktopImageFillColorKey")), virtual,
                      escala=float(pantalla.backingScaleFactor()), indice=self._indice(ruta, marca))

    def _de_carpeta(self, carpeta: str) -> str:
        """Con la rotación automática macOS solo dice la carpeta: se mira qué imagen tiene abierta."""
        ruta = imagen_de_carpeta(carpeta, _abiertas_por_el_fondo())
        if ruta:
            self._carpetas[carpeta] = ruta
        elif carpeta not in self._carpetas:
            raise SinSoporte("macOS no dice qué imagen de la carpeta está mostrando")
        return self._carpetas[carpeta]

    def _indice(self, ruta: str, marca: int) -> int:
        """Imagen que toca dentro de un HEIC dinámico; 0 en los demás."""
        if not ruta:
            return 0
        if (ruta, marca) not in self._dinamicos:
            fuente = _fuente(ruta)
            self._dinamicos = {(ruta, marca): _leer_dinamico(fuente) if fuente else None}
        dinamico = self._dinamicos[ruta, marca]
        if not dinamico:
            return 0
        ahora = datetime.now()
        oscuro = NSUserDefaults.standardUserDefaults().stringForKey_("AppleInterfaceStyle") == "Dark"
        return indice_dinamico(*dinamico, (ahora.hour * 60 + ahora.minute) / 1440, oscuro)

    def cargar(self, escena: Escena):
        with objc.autorelease_pool():
            return cargar(escena, lambda e: leer_imagen(e.ruta, e.indice))

    # ── Ventanas ────────────────────────────────────────────
    def lienzo(self, escena: Escena) -> LienzoMac:
        return LienzoMac(self, escena)

    def soltar(self, lienzo: LienzoMac):
        lienzo.soltar_imagenes()
        lienzo.cerrar()

    def revisar(self, lienzo: LienzoMac, escena: Escena):
        pass      # el sistema mantiene la ventana en su nivel

    def tapados(self, lienzos, rects) -> list[bool]:
        return [not lienzo.ventana.occlusionState() & 2 for lienzo in lienzos]      # NSWindowOcclusionStateVisible

    def puntero(self) -> tuple[int, int]:
        with objc.autorelease_pool():
            punto = NSEvent.mouseLocation()
            return punto.x, self.altura - punto.y

    def atender_mensajes(self):
        with objc.autorelease_pool():
            app = NSApplication.sharedApplication()
            while evento := app.nextEventMatchingMask_untilDate_inMode_dequeue_(
                    0xFFFFFFFFFFFFFFFF, None, NSDefaultRunLoopMode, True):
                app.sendEvent_(evento)

    def con_bateria(self) -> bool:
        return self._autonomia is not None and self._autonomia() != -2.0      # -2: conectado a la corriente

    def cerrar(self):
        self._gl = None
