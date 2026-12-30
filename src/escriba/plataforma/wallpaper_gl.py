"""
Escriba — Fondo animado: OpenGL 3.3 con `ctypes` e instancia única POSIX (Linux y macOS).

Cada ventana tiene su propio contexto y su `LienzoGL`; quien la crea aporta `activar()` (hacer
actual el contexto) y `presentar()` (intercambiar los buffers).
"""

from __future__ import annotations

import ctypes
import os
import signal
import time

from escriba.plataforma.wallpaper import LienzoBase, glsl

_I, _U, _P = ctypes.c_int, ctypes.c_uint, ctypes.c_void_p
_VERTICES = """#version 330 core
void main() {
    gl_Position = vec4(float((gl_VertexID << 1) & 2) * 2.0 - 1.0, float(gl_VertexID & 2) * 2.0 - 1.0, 0.0, 1.0);
}
"""
_FUNCIONES = {
    "glGetString": (ctypes.c_char_p, _U),
    "glGetError": (_U,),
    "glCreateShader": (_U, _U),
    "glShaderSource": (None, _U, _I, _P, _P),
    "glCompileShader": (None, _U),
    "glGetShaderiv": (None, _U, _U, _P),
    "glGetShaderInfoLog": (None, _U, _I, _P, _P),
    "glCreateProgram": (_U,),
    "glAttachShader": (None, _U, _U),
    "glLinkProgram": (None, _U),
    "glGetProgramiv": (None, _U, _U, _P),
    "glUseProgram": (None, _U),
    "glDeleteShader": (None, _U),
    "glGetUniformLocation": (_I, _U, ctypes.c_char_p),
    "glUniform1i": (None, _I, _I),
    "glUniform4fv": (None, _I, _I, _P),
    "glGenVertexArrays": (None, _I, _P),
    "glBindVertexArray": (None, _U),
    "glGenTextures": (None, _I, _P),
    "glDeleteTextures": (None, _I, _P),
    "glBindTexture": (None, _U, _U),
    "glActiveTexture": (None, _U),
    "glTexImage2D": (None, _U, _I, _I, _I, _I, _I, _U, _U, _P),
    "glTexParameteri": (None, _U, _U, _I),
    "glGenerateMipmap": (None, _U),
    "glViewport": (None, _I, _I, _I, _I),
    "glDrawArrays": (None, _U, _I, _I),
    "glReadPixels": (None, _I, _I, _I, _I, _U, _U, _P),
}
_TEX_2D, _RGBA, _UBYTE = 0x0DE1, 0x1908, 0x1401


class GL:
    """Funciones de OpenGL del contexto actual; `direccion(nombre)` da el puntero de cada una."""

    def __init__(self, direccion):
        for nombre, (res, *args) in _FUNCIONES.items():
            puntero = direccion(nombre)
            if not puntero:
                raise OSError(f"OpenGL sin {nombre}")
            setattr(self, nombre, ctypes.CFUNCTYPE(res, *args)(puntero))


class LienzoGL(LienzoBase):
    """Dibuja en una ventana con OpenGL. El contexto ya debe estar activo al crearlo."""

    def __init__(self, gl: GL, efecto: str, ancho: int, alto: int):
        super().__init__(ancho, alto)
        self.gl = gl
        self.programa = gl.glCreateProgram()
        for tipo, codigo in ((0x8B31, _VERTICES), (0x8B30, glsl(efecto))):
            sombreador = self._compilar(tipo, codigo)
            gl.glAttachShader(self.programa, sombreador)
            gl.glDeleteShader(sombreador)
        gl.glLinkProgram(self.programa)
        estado = _I()
        gl.glGetProgramiv(self.programa, 0x8B82, ctypes.byref(estado))
        if not estado.value:
            raise RuntimeError("El sombreador no enlaza")
        gl.glUseProgram(self.programa)
        self._uniforme = {n: gl.glGetUniformLocation(self.programa, n.encode())
                          for n in ("u_a", "u_b", "u_ondas", "u_vieja", "u_nueva")}
        gl.glUniform1i(self._uniforme["u_vieja"], 0)
        gl.glUniform1i(self._uniforme["u_nueva"], 1)
        vao = _U()
        gl.glGenVertexArrays(1, ctypes.byref(vao))     # el perfil core exige uno, aunque esté vacío
        gl.glBindVertexArray(vao)

    def activar(self):
        raise NotImplementedError

    def _compilar(self, tipo: int, codigo: str) -> int:
        gl = self.gl
        sombreador = gl.glCreateShader(tipo)
        # Los comentarios llevan acentos y GLSL solo admite ASCII.
        fuente = ctypes.c_char_p(codigo.encode("ascii", "replace"))
        gl.glShaderSource(sombreador, 1, ctypes.byref(fuente), None)
        gl.glCompileShader(sombreador)
        estado = _I()
        gl.glGetShaderiv(sombreador, 0x8B81, ctypes.byref(estado))
        if not estado.value:
            detalle = ctypes.create_string_buffer(2000)
            gl.glGetShaderInfoLog(sombreador, 2000, None, detalle)
            raise RuntimeError(f"Sombreador: {detalle.value.decode(errors='replace')}")
        return sombreador

    def _crear_textura(self, pixeles):
        self.activar()
        gl, (ancho, alto, rgba) = self.gl, pixeles
        textura = _U()
        gl.glGenTextures(1, ctypes.byref(textura))
        gl.glActiveTexture(0x84C0)
        gl.glBindTexture(_TEX_2D, textura)
        gl.glTexImage2D(_TEX_2D, 0, 0x8058, ancho, alto, 0, _RGBA, _UBYTE, rgba)
        gl.glGenerateMipmap(_TEX_2D)
        # Filtro trilineal y espejo en los bordes, como en Direct3D.
        for parametro, valor in ((0x2801, 0x2703), (0x2800, 0x2601), (0x2802, 0x8370), (0x2803, 0x8370)):
            gl.glTexParameteri(_TEX_2D, parametro, valor)
        if gl.glGetError():
            raise OSError("OpenGL no pudo crear la textura")
        return textura

    def _soltar_textura(self, textura):
        self.activar()
        self.gl.glDeleteTextures(1, ctypes.byref(textura))

    def _dibujar(self, vieja, nueva, datos):
        self.activar()
        gl = self.gl
        valores = (ctypes.c_float * len(datos))(*datos)
        for nombre, desde, cuantos in (("u_a", 0, 1), ("u_b", 4, 1), ("u_ondas", 8, 16)):
            gl.glUniform4fv(self._uniforme[nombre], cuantos, ctypes.byref(valores, desde * 4))
        for unidad, textura in enumerate((vieja, nueva)):
            gl.glActiveTexture(0x84C0 + unidad)
            gl.glBindTexture(_TEX_2D, textura)
        gl.glViewport(0, 0, self.ancho, self.alto)
        gl.glDrawArrays(4, 0, 3)

    def leer(self) -> bytes:
        """RGBA de lo último dibujado (antes de presentar), de arriba abajo. Para pruebas."""
        self.activar()
        datos = ctypes.create_string_buffer(self.ancho * self.alto * 4)
        self.gl.glReadPixels(0, 0, self.ancho, self.alto, _RGBA, _UBYTE, datos)
        fila = self.ancho * 4
        return b"".join(datos.raw[i * fila:(i + 1) * fila] for i in range(self.alto - 1, -1, -1))


# ─────────────────────────────────────────────────────────────
# Instancia única y señal de parada
# ─────────────────────────────────────────────────────────────
def _archivo() -> str:
    from escriba.core.constants import CONFIG_DIR

    carpeta = os.environ.get("XDG_RUNTIME_DIR") or CONFIG_DIR
    os.makedirs(carpeta, exist_ok=True)
    return os.path.join(carpeta, "escriba-fondo.pid")


def _bloquear(fd: int) -> bool:
    import fcntl

    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return True
    except OSError:
        return False


def detener(espera: float = 5.0) -> bool:
    """Pide a la instancia en marcha que termine. True si ya no queda ninguna."""
    fd = os.open(_archivo(), os.O_RDWR | os.O_CREAT, 0o600)
    try:
        limite, avisado = time.monotonic() + espera, None
        # El bloqueo está libre si no hay instancia: el PID guardado solo vale con él tomado.
        while not _bloquear(fd):
            pid = os.pread(fd, 20, 0).decode(errors="ignore").strip()
            if pid.isdigit() and pid != avisado:
                try:
                    os.kill(int(pid), signal.SIGTERM)
                except ProcessLookupError:
                    pass
                avisado = pid
            if time.monotonic() >= limite:
                return False
            time.sleep(0.05)
        return True
    finally:
        os.close(fd)


class Control:
    """Archivo bloqueado con el PID, SIGTERM como parada y vigilancia del proceso `padre`."""

    def __init__(self, padre: int | None = None):
        self._padre, self._parar = padre, False
        self._fd = os.open(_archivo(), os.O_RDWR | os.O_CREAT, 0o600)
        self._mio = _bloquear(self._fd)
        if self._mio:
            signal.signal(signal.SIGTERM, self._senal)
            os.ftruncate(self._fd, 0)
            os.pwrite(self._fd, str(os.getpid()).encode(), 0)

    def _senal(self, *_):
        self._parar = True

    def tomado(self) -> bool:
        return self._mio

    def _huerfano(self) -> bool:
        if not self._padre:
            return False
        try:
            os.kill(self._padre, 0)
            return False
        except ProcessLookupError:
            return True
        except PermissionError:
            return False

    def parar(self, segundos: float = 0.0) -> bool:
        """Espera hasta `segundos` por la señal de parada; True si hay que terminar."""
        limite = time.monotonic() + segundos
        while not (self._parar or self._huerfano()):
            if time.monotonic() >= limite:
                return False
            time.sleep(0.05)
        return True

    def cerrar(self):
        if self._mio:
            os.ftruncate(self._fd, 0)
        os.close(self._fd)      # suelta el bloqueo
