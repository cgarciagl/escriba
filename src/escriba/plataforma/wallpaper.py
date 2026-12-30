"""
Escriba — Fondo de escritorio animado (experimental): Windows, macOS y Linux con X11.

Lee la imagen que el sistema tiene puesta como fondo, la anima con un sombreador en una
ventana situada detrás de los iconos y nunca cambia el fondo del usuario: si el sistema
rota la imagen (presentación o cambio manual), la animación hace un fundido a la nueva. Al
detenerse queda el fondo original.

Aquí está lo común: efectos, encuadre, ondas, bucle principal, control desde la app y línea
de comandos. Cada sistema aporta un módulo con `preparar()`, `detener()`, `Control` y `Motor`:
`wallpaper_win` (Direct3D 11), `wallpaper_x11` y `wallpaper_mac` (OpenGL, con `wallpaper_gl`).

Uso: ``python src/escriba --fondo agua`` y ``python src/escriba --fondo detener``.
"""

from __future__ import annotations

import logging
import os
import subprocess
import sys
import time
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass

from escriba.core.constants import MAIN_SCRIPT
from escriba.core.log import log_event, log_exception

EFECTOS = ("agua", "lluvia", "profundidad", "luciernagas")
DETENER = "detener"
MAX_ONDAS = 16
VIDA_ONDA = 3.0       # segundos hasta que una onda se disipa
_PASO_ONDA = 0.02     # recorrido mínimo del puntero (fracción del alto) entre ondas

FPS = 30
_SEG_IMAGEN = 2.0      # cada cuánto se mira si el sistema cambió la imagen
_SEG_PAUSA = 0.5       # cada cuánto se mira si el monitor está tapado o hay batería
_SEG_FUNDIDO = 1.5
_SEG_REINTENTO = 3.0
SALIDA_SIN_SOPORTE = 3

# IDesktopWallpaper: DESKTOP_WALLPAPER_POSITION
CENTRAR, MOSAICO, ESTIRAR, AJUSTAR, RELLENAR, EXTENDER = range(6)

# ─────────────────────────────────────────────────────────────
# Sombreadores
# ─────────────────────────────────────────────────────────────
# `SHADER_EFECTOS` usa el subconjunto común de GLSL y HLSL (con los alias de `_HLSL`), así
# el mismo código sirve para Direct3D y para una vista previa WebGL2. Reglas para editarlo:
# nada de vecN(escalar), mod(), matrices ni arrays constantes.
# Entradas: RES (px), T (s), RATON (0..1), ONDA(i) = (x, y, edad, fuerza), IMG(uv, nivel).
SHADER_EFECTOS = """
float azar(vec2 p) {
    vec3 q = fract(vec3(p.x, p.y, p.x) * 0.1031);
    q += dot(q, q.yzx + 33.33);
    return fract((q.x + q.y) * q.z);
}

vec3 efecto_agua(vec2 uv, vec2 asp) {
    vec2 p = uv * asp;
    vec2 d = vec2(0.0, 0.0);
    // Oleaje de fondo: cuatro ondas suaves en direcciones distintas.
    d += vec2(0.80, 0.60) * cos(dot(p, vec2(0.80, 0.60)) * 17.0 + T * 0.90) * 0.110;
    d += vec2(-0.55, 0.83) * cos(dot(p, vec2(-0.55, 0.83)) * 23.0 + T * 1.10) * 0.085;
    d += vec2(0.17, -0.98) * cos(dot(p, vec2(0.17, -0.98)) * 31.0 + T * 1.35) * 0.060;
    d += vec2(-0.94, -0.34) * cos(dot(p, vec2(-0.94, -0.34)) * 41.0 + T * 1.60) * 0.040;
    // Anillos que deja el puntero.
    for (int i = 0; i < 16; i++) {
        vec4 o = ONDA(i);
        if (o.w > 0.0) {
            vec2 r = p - o.xy * asp;
            float dist = max(length(r), 0.0005);
            float x = dist - o.z * 0.32;
            float amp = o.w * exp(-x * x * 420.0) * exp(-o.z * 1.7);
            d += r / dist * cos(x * 95.0) * amp;
        }
    }
    vec3 c = IMG(uv + d * 0.011 / asp, 0.0);
    float luz = dot(d, vec2(-0.6, -0.8));
    return c * (1.0 + luz * 0.22) + max(luz - 0.28, 0.0) * 0.30 * vec3(0.9, 0.97, 1.0);
}

// Gotas de una capa: xy = desvío de la refracción, z = nitidez (1 dentro de una gota).
vec3 capa_gotas(vec2 p, float escala, float semilla) {
    vec2 g = p * vec2(escala, escala * 0.42);
    float col = floor(g.x);
    float ac = azar(vec2(col, semilla));
    g.y += ac * 17.0 - T * (0.05 + 0.09 * ac);
    vec2 id = vec2(col, floor(g.y));
    vec2 f = fract(g) - vec2(0.5, 0.5);
    float n = azar(id + vec2(semilla, semilla * 1.7));
    if (n < 0.45) { return vec3(0.0, 0.0, 0.0); }
    vec2 centro = vec2((n - 0.72) * 0.9, sin(T * (0.35 + n) + n * 40.0) * 0.16 + 0.14);
    vec2 r = (f - centro) * vec2(1.0, 2.38);
    r.x += sin(f.y * 9.0 + n * 20.0) * 0.03;
    float radio = 0.13 + 0.13 * fract(n * 7.3);
    float gota = smoothstep(radio, radio * 0.72, length(r));
    // Estela limpia que deja la gota al bajar.
    float estela = smoothstep(radio * 0.75, radio * 0.25, abs(r.x))
                 * smoothstep(-0.48, 0.0, f.y) * smoothstep(centro.y + 0.02, centro.y - 0.05, f.y);
    return vec3(r / radio * gota, max(gota, estela * 0.65));
}

vec3 efecto_lluvia(vec2 uv, vec2 asp) {
    vec2 p = uv * asp;
    vec3 a = capa_gotas(p, 11.0, 3.0);
    vec3 b = capa_gotas(p + vec2(0.37, 0.11), 21.0, 8.0);
    vec3 q = capa_gotas(p + vec2(0.13, 0.71), 38.0, 15.0);
    vec2 desvio = a.xy * 0.060 + b.xy * 0.034 + q.xy * 0.018;
    float nitido = clamp(a.z + b.z + q.z, 0.0, 1.0);
    vec3 c = IMG(uv - desvio / asp, 2.6 * (1.0 - nitido));
    float brillo = dot(a.xy + b.xy + q.xy, vec2(-0.5, -0.8));
    c *= mix(0.86, 1.04, nitido);
    return c + max(brillo - 0.35, 0.0) * 0.38;
}

vec3 efecto_profundidad(vec2 uv, vec2 asp) {
    // Sin mapa de profundidad: lo bajo de la imagen y lo que contrasta con su entorno va delante.
    vec2 giro = (RATON - vec2(0.5, 0.5)) + vec2(sin(T * 0.21), cos(T * 0.17)) * 0.22;
    vec2 z = (uv - vec2(0.5, 0.5)) * (0.945 - 0.012 * sin(T * 0.13)) + vec2(0.5, 0.5);
    vec3 gris = vec3(0.30, 0.59, 0.11);
    float prof = 0.0;
    vec2 s = z;
    for (int i = 0; i < 3; i++) {
        float local = abs(dot(IMG(s, 4.5), gris) - dot(IMG(s, 7.0), gris));
        prof = clamp(s.y * 0.75 + local * 0.9, 0.0, 1.0);
        s = z - giro * (prof - 0.45) * 0.045;
    }
    return IMG(s, 0.0);
}

vec3 efecto_luciernagas(vec2 uv, vec2 asp) {
    vec2 p = uv * asp;
    vec3 c = IMG(uv, 0.0) * 0.90;
    for (int k = 0; k < 4; k++) {
        float fk = float(k);
        float escala = 5.0 + fk * 2.6;
        vec2 g = p * escala + vec2(T * (0.05 + 0.02 * fk), T * (0.10 - 0.015 * fk)) + vec2(fk * 7.3, fk * 3.1);
        vec2 id = floor(g);
        float n = azar(id + vec2(fk * 19.0, fk * 5.0));
        float m = fract(n * 57.31);
        // La trayectoria no sale de la celda, así basta con mirar una por capa.
        vec2 pos = vec2(0.5, 0.5) + vec2(sin(T * (0.3 + n * 0.5) + n * 40.0), cos(T * (0.25 + m * 0.5) + m * 40.0)) * 0.24;
        vec2 mundo = (id + pos - (g - p * escala)) / escala;
        float cerca = smoothstep(0.30, 0.0, length(mundo - RATON * asp));
        float r = length(g - id - pos);
        float pulso = 0.35 + 0.65 * pow(0.5 + 0.5 * sin(T * (0.7 + m) + n * 60.0), 2.0);
        float borde = smoothstep(0.26, 0.0, r);
        float luz = (borde * borde * 0.42 + smoothstep(0.035, 0.012, r)) * pulso * (0.8 + cerca * 1.6);
        // El color sale de la propia imagen, avivado.
        vec3 tono = IMG(mundo / asp, 5.0);
        tono = tono / max(max(tono.r, max(tono.g, tono.b)), 0.08);
        c += mix(tono, vec3(1.0, 0.86, 0.55), 0.45) * luz * step(0.70, n);
    }
    return c;
}

vec3 pintar(vec2 uv) {
    vec2 asp = vec2(RES.x / RES.y, 1.0);
#if EFECTO == 0
    vec3 c = efecto_agua(uv, asp);
#elif EFECTO == 1
    vec3 c = efecto_lluvia(uv, asp);
#elif EFECTO == 2
    vec3 c = efecto_profundidad(uv, asp);
#else
    vec3 c = efecto_luciernagas(uv, asp);
#endif
    return clamp(c, 0.0, 1.0);
}
"""

_HLSL = """
#define vec2 float2
#define vec3 float3
#define vec4 float4
#define mix lerp
#define fract frac
cbuffer Datos : register(b0) { float4 u_a; float4 u_b; float4 u_ondas[16]; };
Texture2D imagenVieja : register(t0);
Texture2D imagenNueva : register(t1);
SamplerState muestra : register(s0);
#define RES (u_a.xy)
#define T (u_a.z)
#define RATON (u_b.xy)
#define ONDA(i) (u_ondas[i])
float3 IMG(float2 uv, float nivel) {
    float3 nueva = imagenNueva.SampleLevel(muestra, uv, nivel).rgb;
    if (u_a.w >= 1.0) { return nueva; }
    return lerp(imagenVieja.SampleLevel(muestra, uv, nivel).rgb, nueva, u_a.w);
}
"""

_HLSL_ENTRADAS = """
float4 vs(uint i : SV_VertexID) : SV_Position {
    return float4(float((i << 1) & 2) * 2.0 - 1.0, 1.0 - float(i & 2) * 2.0, 0.0, 1.0);
}
float4 ps(float4 pos : SV_Position) : SV_Target { return float4(pintar(pos.xy / u_a.xy), 1.0); }
"""


_GLSL = """#version 330 core
uniform vec4 u_a, u_b, u_ondas[16];
uniform sampler2D u_vieja, u_nueva;
out vec4 salida;
#define RES (u_a.xy)
#define T (u_a.z)
#define RATON (u_b.xy)
#define ONDA(i) (u_ondas[i])
vec3 IMG(vec2 uv, float nivel) {
    vec3 nueva = textureLod(u_nueva, uv, nivel).rgb;
    if (u_a.w >= 1.0) { return nueva; }
    return mix(textureLod(u_vieja, uv, nivel).rgb, nueva, u_a.w);
}
"""


def glsl(efecto: str) -> str:
    """Sombreador de fragmentos GLSL 3.30 de un efecto."""
    cabecera = _GLSL.replace("core\n", f"core\n#define EFECTO {EFECTOS.index(efecto)}\n", 1)
    return (f"{cabecera}{SHADER_EFECTOS}"
            "void main() { salida = vec4(pintar(vec2(gl_FragCoord.x, u_a.y - gl_FragCoord.y) / u_a.xy), 1.0); }\n")


def hlsl(efecto: str) -> str:
    """Código HLSL completo de un efecto, con las entradas `vs` y `ps`."""
    return f"#define EFECTO {EFECTOS.index(efecto)}\n{_HLSL}{SHADER_EFECTOS}{_HLSL_ENTRADAS}"


# ─────────────────────────────────────────────────────────────
# Encuadre: reproduce cómo coloca Windows la imagen en el monitor
# ─────────────────────────────────────────────────────────────
def encuadrar(imagen, ancho: int, alto: int, posicion: int = RELLENAR, fondo=(0, 0, 0), recorte=None):
    """Devuelve la imagen RGBA de `ancho`×`alto` tal como la mostraría Windows.

    `recorte` = (dx, dy, ancho_total, alto_total) solo se usa con EXTENDER: posición del
    monitor dentro del escritorio virtual.
    """
    from PIL import Image

    if posicion == EXTENDER and recorte:
        dx, dy, total_w, total_h = recorte
        entero = encuadrar(imagen, total_w, total_h, RELLENAR, fondo)
        return entero.crop((dx, dy, dx + ancho, dy + alto))

    img = imagen.convert("RGBA")
    if posicion == ESTIRAR:
        return img.resize((ancho, alto), Image.LANCZOS)
    lienzo = Image.new("RGBA", (ancho, alto), (*fondo, 255))
    if posicion == MOSAICO:
        for y in range(0, alto, img.height):
            for x in range(0, ancho, img.width):
                lienzo.alpha_composite(img, (x, y))
        return lienzo
    if posicion != CENTRAR:
        razones = (ancho / img.width, alto / img.height)
        escala = min(razones) if posicion == AJUSTAR else max(razones)
        img = img.resize((max(1, round(img.width * escala)), max(1, round(img.height * escala))), Image.LANCZOS)
    x, y = (ancho - img.width) // 2, (alto - img.height) // 2
    visible = img.crop((max(0, -x), max(0, -y), max(0, -x) + min(ancho, img.width), max(0, -y) + min(alto, img.height)))
    lienzo.alpha_composite(visible, (max(0, x), max(0, y)))
    return lienzo


class SinSoporte(Exception):
    """Este escritorio no permite dibujar detrás de los iconos o leer su imagen: no se reintenta."""


@dataclass(frozen=True)
class Escena:
    """Lo que el sistema muestra en un monitor; si cambia, hay que volver a cargar la imagen."""

    rect: tuple[int, int, int, int]
    ruta: str             # "" = color liso
    marca: int            # mtime u otro valor que cambia si cambia el contenido y no la ruta
    posicion: int
    fondo: tuple[int, int, int]
    virtual: tuple[int, int, int, int]
    copia: str = ""       # alternativa si la imagen no se puede abrir
    escala: float = 1.0   # píxeles por unidad de `rect` (Retina)
    indice: int = 0       # imagen que toca dentro de un HEIC dinámico de macOS


def abrir_imagen(escena: Escena):
    from PIL import Image, UnidentifiedImageError

    try:
        return Image.open(escena.ruta)
    except UnidentifiedImageError:
        if not escena.copia:
            raise
        return Image.open(escena.copia)     # HEIC, AVIF…: Windows guarda su copia en JPEG


def cargar(escena: Escena, abrir=abrir_imagen) -> tuple[int, int, bytes]:
    """Píxeles RGBA de la escena, ya encuadrados al tamaño del monitor."""
    x0, y0, x1, y1 = (round(v * escena.escala) for v in escena.rect)
    ancho, alto = x1 - x0, y1 - y0
    if not escena.ruta:
        return ancho, alto, bytes((*escena.fondo, 255)) * (ancho * alto)
    vx0, vy0, vx1, vy1 = (round(v * escena.escala) for v in escena.virtual)
    with abrir(escena) as img:
        img = encuadrar(img, ancho, alto, escena.posicion, escena.fondo, (x0 - vx0, y0 - vy0, vx1 - vx0, vy1 - vy0))
    return ancho, alto, img.tobytes()


# ─────────────────────────────────────────────────────────────
# Ondas del puntero
# ─────────────────────────────────────────────────────────────
class Ondas:
    """Últimas ondas que dejó el puntero en un monitor, en coordenadas 0..1."""

    def __init__(self):
        self._ondas: list[tuple[float, float, float, float]] = []
        self._ultimo: tuple[float, float] | None = None

    def mover(self, x: float, y: float, ahora: float, aspecto: float = 1.0):
        """Registra la posición del puntero; añade una onda si avanzó lo suficiente."""
        dentro = 0.0 <= x <= 1.0 and 0.0 <= y <= 1.0
        if dentro and self._ultimo is not None:
            paso = (((x - self._ultimo[0]) * aspecto) ** 2 + (y - self._ultimo[1]) ** 2) ** 0.5
            if paso < _PASO_ONDA:
                return
            self._ondas.append((x, y, ahora, min(1.0, 0.35 + paso * 4)))
            del self._ondas[:-MAX_ONDAS]
        self._ultimo = (x, y) if dentro else None

    def datos(self, ahora: float) -> list[tuple[float, float, float, float]]:
        """Siempre `MAX_ONDAS` tuplas (x, y, edad, fuerza); fuerza 0 = hueco libre."""
        self._ondas = [o for o in self._ondas if ahora - o[2] < VIDA_ONDA]
        vivas = [(x, y, ahora - nacida, fuerza) for x, y, nacida, fuerza in self._ondas]
        return vivas + [(0.0, 0.0, 0.0, 0.0)] * (MAX_ONDAS - len(vivas))


# ─────────────────────────────────────────────────────────────
# Bucle principal
# ─────────────────────────────────────────────────────────────
class LienzoBase:
    """Superficie de un monitor: imagen vigente y fundido. Cada sistema crea texturas y dibuja."""

    def __init__(self, ancho: int, alto: int):
        self.ancho, self.alto = ancho, alto
        self._vieja = self._nueva = None
        self._cambio = 0.0

    def _crear_textura(self, pixeles):
        raise NotImplementedError

    def _soltar_textura(self, textura):
        raise NotImplementedError

    def _dibujar(self, vieja, nueva, datos: list[float]):
        raise NotImplementedError

    def presentar(self):
        raise NotImplementedError

    def poner_imagen(self, pixeles: tuple[int, int, bytes], ahora: float):
        nueva = self._crear_textura(pixeles)
        if self._vieja is not None:
            self._soltar_textura(self._vieja)
        self._vieja, self._nueva, self._cambio = self._nueva, nueva, ahora

    def fundiendo(self, ahora: float) -> bool:
        return self._vieja is not None and ahora - self._cambio < _SEG_FUNDIDO

    def pintar(self, t: float, ahora: float, raton: tuple[float, float], ondas):
        if self._vieja is not None and not self.fundiendo(ahora):
            self._soltar_textura(self._vieja)
            self._vieja = None
        avance = (ahora - self._cambio) / _SEG_FUNDIDO if self._vieja is not None else 1.0
        mezcla = avance * avance * (3 - 2 * avance)
        self._dibujar(
            self._nueva if self._vieja is None else self._vieja, self._nueva,
            [self.ancho, self.alto, t, mezcla, *raton, 0, 0, *(v for onda in ondas for v in onda)])

    def soltar_imagenes(self):
        for textura in (self._vieja, self._nueva):
            if textura is not None:
                self._soltar_textura(textura)
        self._vieja = self._nueva = None


class _Pantalla:
    """Un monitor animado."""

    def __init__(self, motor, escena: Escena):
        self.escena, self.ondas = escena, Ondas()
        self.tapada, self.pendiente = False, True
        self.carga: Future | None = None
        self.raton = (0.5, 0.5)
        # Se carga antes de crear la ventana: así nunca se ve un fotograma negro.
        pixeles = motor.cargar(escena)
        self.lienzo = motor.lienzo(escena)
        try:
            self.lienzo.poner_imagen(pixeles, 0.0)
        except Exception:
            motor.soltar(self.lienzo)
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


def _sesion(motor, efecto: str, siempre: bool, parar, hilo: ThreadPoolExecutor):
    """Anima hasta que `parar()` sea cierto, o lanza OSError si hay que montar todo otra vez."""
    pantallas: list[_Pantalla] = []
    try:
        escenas = motor.escenas()
        if not escenas:
            raise OSError("Sin monitores")
        for escena in escenas:
            pantallas.append(_Pantalla(motor, escena))
        log_event(f"Fondo animado: {efecto}, {len(pantallas)} monitor(es), {motor.descripcion}", logging.INFO)
        inicio = time.perf_counter()
        sig_imagen, sig_pausa, sin_corriente = inicio + _SEG_IMAGEN, 0.0, False
        while not parar():
            ahora = time.perf_counter()
            motor.atender_mensajes()
            if ahora >= sig_pausa:
                sig_pausa = ahora + _SEG_PAUSA
                sin_corriente = not siempre and motor.con_bateria()
                tapadas = motor.tapados([p.lienzo for p in pantallas], [p.escena.rect for p in pantallas])
                for p, tapada in zip(pantallas, tapadas):
                    p.tapada = tapada and not siempre
                    motor.revisar(p.lienzo, p.escena)
            if ahora >= sig_imagen:
                sig_imagen = ahora + _SEG_IMAGEN
                try:
                    actuales = motor.escenas()
                except OSError:
                    continue      # justo mientras el sistema cambia el archivo
                if [(e.rect, e.escala) for e in actuales] != [(p.escena.rect, p.escena.escala) for p in pantallas]:
                    raise OSError("Cambiaron los monitores")
                for p, escena in zip(pantallas, actuales):
                    if escena != p.escena and p.carga is None:
                        p.escena, p.carga = escena, hilo.submit(motor.cargar, escena)
            activa = False
            puntero = motor.puntero()
            for p in pantallas:
                if p.carga and p.carga.done():
                    carga, p.carga = p.carga, None
                    if carga.exception():
                        # Ilegible o a medio escribir: sigue la anterior hasta que cambie el archivo.
                        log_exception(carga.exception())
                    else:
                        p.lienzo.poner_imagen(carga.result(), ahora)
                        p.pendiente = True
                # Con batería se congela, pero el cambio de imagen del sistema se sigue viendo.
                if not p.tapada and (p.pendiente or not sin_corriente):
                    p.cuadro((ahora - inicio) % 7200.0, ahora, puntero)
                    activa = True
            sobra = 1 / FPS - (time.perf_counter() - ahora)
            time.sleep(max(0.001, sobra) if activa else 0.2)
    finally:
        for p in pantallas:
            motor.soltar(p.lienzo)


def ejecutar(plataforma, efecto: str, siempre: bool = False, padre: int | None = None) -> int:
    """Anima el fondo hasta `plataforma.detener()` o hasta que termine el proceso `padre`.

    Sustituye a la instancia anterior. Devuelve el código de salida.
    """
    plataforma.preparar()
    if not plataforma.detener():
        return 1
    control = plataforma.Control(padre)
    fallos = 0
    hilo = ThreadPoolExecutor(1)
    try:
        if not control.tomado():
            return 1
        while not control.parar():
            empezo, motor = time.monotonic(), None
            try:
                motor = plataforma.Motor(efecto)
                _sesion(motor, efecto, siempre, control.parar, hilo)
            except SinSoporte as motivo:
                log_event(f"Fondo animado sin soporte: {motivo}")
                return SALIDA_SIN_SOPORTE
            except OSError as error:
                # Escritorio reiniciado, GPU restablecida o monitores nuevos: montar otra vez.
                log_exception(error)
                fallos = 1 if time.monotonic() - empezo > 60 else fallos + 1
                if fallos >= 5:
                    return 1
                control.parar(_SEG_REINTENTO)
            finally:
                if motor:
                    motor.cerrar()
        return 0
    except KeyboardInterrupt:
        return 0
    finally:
        hilo.shutdown(wait=False, cancel_futures=True)
        control.cerrar()


# ─────────────────────────────────────────────────────────────
# Qué admite este equipo
# ─────────────────────────────────────────────────────────────
def motivo_sin_soporte() -> str:
    """"" si se puede ofrecer la opción; si no, "wayland" o "kde" (claves `wallpaper.no_*`)."""
    if not sys.platform.startswith("linux"):
        return ""
    if os.environ.get("XDG_SESSION_TYPE", "").lower() == "wayland" or os.environ.get("WAYLAND_DISPLAY"):
        return "wayland"
    if "KDE" in os.environ.get("XDG_CURRENT_DESKTOP", "").upper().split(":"):
        return "kde"
    return ""


def _plataforma():
    """Módulo con el motor de este sistema."""
    if sys.platform == "win32":
        from escriba.plataforma import wallpaper_win as modulo
    elif sys.platform == "darwin":
        from escriba.plataforma import wallpaper_mac as modulo
    else:
        from escriba.plataforma import wallpaper_x11 as modulo
    return modulo


# ─────────────────────────────────────────────────────────────
# Control desde la app
# ─────────────────────────────────────────────────────────────
class ProcesoFondo:
    """Arranca, cambia y detiene la animación en su propio proceso. Los métodos bloquean."""

    ESPERA = 12.0     # margen para que un proceso recién lanzado llegue a escuchar la señal

    def __init__(self):
        self._proceso: subprocess.Popen | None = None

    def activo(self) -> bool:
        return self._proceso is not None and self._proceso.poll() is None

    def sin_soporte(self) -> bool:
        """El proceso terminó porque este escritorio no lo permite."""
        return self._proceso is not None and self._proceso.poll() == SALIDA_SIN_SOPORTE

    def aplicar(self, efecto: str):
        """Deja en marcha `efecto`; con "" solo detiene lo que hubiera."""
        self.detener()
        if efecto not in EFECTOS:
            return
        from escriba.core.updater import _clean_pyinstaller_env

        orden = [sys.executable] if getattr(sys, "frozen", False) else [sys.executable, MAIN_SCRIPT]
        self._proceso = subprocess.Popen(
            [*orden, "--fondo", efecto, "--padre", str(os.getpid())],
            env=_clean_pyinstaller_env(), close_fds=True,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )

    def detener(self):
        if not self.activo():
            self._proceso = None
            return
        plataforma = _plataforma()
        limite = time.monotonic() + self.ESPERA
        # Se repite: si el proceso aún está arrancando, la primera señal no la oye nadie.
        while self.activo() and time.monotonic() < limite:
            try:
                plataforma.detener(1.0)
            except OSError as error:
                log_exception(error)
            time.sleep(0.1)
        if self.activo():
            log_event("El fondo animado no respondió y se cerró a la fuerza")
            self._proceso.kill()
        self._proceso = None


# ─────────────────────────────────────────────────────────────
# Línea de comandos
# ─────────────────────────────────────────────────────────────
def main(args: list[str]) -> int:
    """`--fondo <efecto|detener> [--siempre] [--padre PID]`. Devuelve el código de salida."""
    orden = args[0].lower() if args else EFECTOS[0]
    if orden not in (*EFECTOS, DETENER):
        print(f"--fondo {{{'|'.join((*EFECTOS, DETENER))}}} [--siempre]", file=sys.stderr)
        return 2
    from escriba.core.log import setup_logging

    plataforma = _plataforma()
    if orden == DETENER:
        return 0 if plataforma.detener() else 1
    if motivo_sin_soporte():
        print(f"--fondo: {motivo_sin_soporte()}", file=sys.stderr)
        return SALIDA_SIN_SOPORTE
    setup_logging()
    padre = int(args[args.index("--padre") + 1]) if "--padre" in args[:-1] else None
    return ejecutar(plataforma, orden, siempre="--siempre" in args[1:], padre=padre)
