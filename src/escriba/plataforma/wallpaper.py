"""
Escriba — Fondo de escritorio animado (experimental, solo Windows).

Lee la imagen que Windows tiene puesta como fondo, la anima con un sombreador en una
ventana situada detrás de los iconos y nunca cambia el fondo del usuario: si Windows
rota la imagen (presentación, contenido destacado o cambio manual), la animación hace
un fundido a la nueva. Al detenerse queda el fondo original.

Este módulo es la parte pura (efectos, encuadre, ondas y argumentos). Lo que toca Win32
y Direct3D 11 está en `escriba.plataforma.wallpaper_win`.

Uso: ``python src/escriba --fondo agua`` y ``python src/escriba --fondo detener``.
"""

from __future__ import annotations

import subprocess
import sys
import time

from escriba.core.constants import MAIN_SCRIPT
from escriba.core.log import log_event, log_exception

EFECTOS = ("agua", "lluvia", "profundidad", "luciernagas")
DETENER = "detener"
MAX_ONDAS = 16
VIDA_ONDA = 3.0       # segundos hasta que una onda se disipa
_PASO_ONDA = 0.02     # recorrido mínimo del puntero (fracción del alto) entre ondas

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
# Control desde la app
# ─────────────────────────────────────────────────────────────
class ProcesoFondo:
    """Arranca, cambia y detiene la animación en su propio proceso. Los métodos bloquean."""

    ESPERA = 12.0     # margen para que un proceso recién lanzado llegue a escuchar la señal

    def __init__(self):
        self._proceso: subprocess.Popen | None = None

    def activo(self) -> bool:
        return self._proceso is not None and self._proceso.poll() is None

    def aplicar(self, efecto: str):
        """Deja en marcha `efecto`; con "" solo detiene lo que hubiera."""
        self.detener()
        if efecto not in EFECTOS:
            return
        import os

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
        from escriba.plataforma import wallpaper_win

        limite = time.monotonic() + self.ESPERA
        # Se repite: si el proceso aún está arrancando, la primera señal no la oye nadie.
        while self.activo() and time.monotonic() < limite:
            try:
                wallpaper_win.detener(1.0)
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
    if sys.platform != "win32":
        print("--fondo: Windows 10/11", file=sys.stderr)
        return 1
    from escriba.core.log import setup_logging
    from escriba.plataforma import wallpaper_win

    if orden == DETENER:
        return 0 if wallpaper_win.detener() else 1
    setup_logging()
    padre = int(args[args.index("--padre") + 1]) if "--padre" in args[:-1] else None
    return wallpaper_win.ejecutar(orden, siempre="--siempre" in args[1:], padre=padre)
