"""Prueba de extremo a extremo del fondo animado en Linux (Openbox con feh) y macOS (CI).

Cambia el fondo de la máquina, así que solo corre en la CI. Comprueba que la animación se ve en
el escritorio, que sigue los cambios de imagen hechos fuera de Escriba y que al detenerla queda
el fondo original. Guarda capturas en la carpeta indicada:

    python tools/fondo_prueba_posix.py shots/fondo [ruta de Escriba compilado]
"""
import os
import subprocess
import sys
import time

from PIL import Image, ImageChops, ImageStat

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MAC = sys.platform == "darwin"
_PONER_MAC = """
import sys
from AppKit import NSScreen, NSURL, NSWorkspace
for p in NSScreen.screens():
    r = NSWorkspace.sharedWorkspace().setDesktopImageURL_forScreen_options_error_(
        NSURL.fileURLWithPath_(sys.argv[1]), p, {}, None)
    print("fondo", r)
"""


def poner_fondo(ruta):
    # En otro proceso, como lo haría el usuario o el propio sistema.
    if MAC:
        subprocess.run([sys.executable, "-c", _PONER_MAC, os.path.abspath(ruta)], check=True, timeout=30)
    else:
        subprocess.run(["feh", "--no-fehbg", "--bg-fill", ruta], check=True, timeout=30)


def foto(salida, nombre):
    ruta = os.path.join(salida, nombre + ".png")
    if MAC:
        subprocess.run(["screencapture", "-x", ruta], check=True, timeout=30)
        img = Image.open(ruta).convert("RGB")
    else:
        from PIL import ImageGrab

        img = ImageGrab.grab(xdisplay=os.environ["DISPLAY"]).convert("RGB")
        img.save(ruta)
    an, al = img.size
    return img.crop((an // 4, al // 5, an // 2, al * 4 // 5))


def media(img):
    return [round(v, 1) for v in ImageStat.Stat(img).mean]


def diferencia(a, b):
    return sum(ImageStat.Stat(ImageChops.difference(a, b)).mean)


def main(salida, app=None):
    os.makedirs(salida, exist_ok=True)
    rutas = []
    for nombre, color in (("a", (200, 90, 40)), ("b", (30, 90, 200))):
        img = Image.new("RGB", (1920, 1080), color)
        for i in range(0, 1920, 80):
            img.paste(tuple(c // 2 for c in color), (i, 0, i + 40, 1080))
        rutas.append(os.path.join(salida, f"imagen-{nombre}.png"))
        img.save(rutas[-1])
    poner_fondo(rutas[0])
    time.sleep(4)
    quieto = foto(salida, "1-sin-animar")
    orden = [app] if app else [sys.executable, os.path.join(RAIZ, "src", "escriba")]
    orden.append("--fondo")
    proceso = subprocess.Popen([*orden, "agua", "--siempre"])
    try:
        time.sleep(8)
        assert proceso.poll() is None, f"terminó con código {proceso.returncode}"
        uno = foto(salida, "2-animado")
        time.sleep(0.7)
        dos = foto(salida, "3-animado")
        poner_fondo(rutas[1])
        time.sleep(7)
        tres = foto(salida, "4-imagen-nueva")
        assert proceso.poll() is None, "se cayó al cambiar la imagen"
    finally:
        subprocess.run([*orden, "detener"], check=True, timeout=60)
        codigo = proceso.wait(15)
    time.sleep(2)
    final = foto(salida, "5-detenido")
    time.sleep(1)
    otra = foto(salida, "6-detenido")
    print("medias", *(media(i) for i in (quieto, uno, dos, tres, final)),
          "movimiento", diferencia(uno, dos), "detenido", diferencia(final, otra), "código", codigo)
    assert codigo == 0
    assert diferencia(uno, dos) > 0, "la animación no se ve en el escritorio"
    assert all(abs(a - b) < 15 for a, b in zip(media(quieto), media(uno))), "no parte de la imagen del sistema"
    assert media(tres)[2] > media(tres)[0], "no siguió el cambio de imagen"
    assert diferencia(final, otra) == 0, "sigue animándose"
    assert all(abs(a - b) < 15 for a, b in zip(media(final), media(tres))), "no quedó el fondo del sistema"


if __name__ == "__main__":
    if not os.environ.get("CI"):
        sys.exit("Cambia el fondo de escritorio: solo para la CI.")
    main(*sys.argv[1:3])
