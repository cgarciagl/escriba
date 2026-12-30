"""Prueba de extremo a extremo del fondo animado en Linux (Openbox con feh) y macOS (CI).

Cambia el fondo de la máquina, así que solo corre en la CI. Comprueba que la animación se ve en
el escritorio, que sigue los cambios de imagen hechos fuera de Escriba y que al detenerla queda
el fondo original. Guarda capturas en la carpeta indicada:

    python tools/fondo_prueba_posix.py shots/fondo [ruta de Escriba compilado]

Con el ejecutable comprueba además que Escriba arranca la animación guardada en la configuración
y que esta termina si Escriba se cierra de golpe.
"""
import json
import os
import subprocess
import sys
import time

from PIL import Image, ImageChops, ImageStat

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RAIZ, "src"))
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


def foto(salida, nombre, zona=(0.25, 0.2, 0.5, 0.8)):
    ruta = os.path.join(salida, nombre + ".png")
    if MAC:
        subprocess.run(["screencapture", "-x", ruta], check=True, timeout=30)
        img = Image.open(ruta).convert("RGB")
    else:
        from PIL import ImageGrab

        img = ImageGrab.grab(xdisplay=os.environ["DISPLAY"]).convert("RGB")
        img.save(ruta)
    an, al = img.size
    return img.crop((int(an * zona[0]), int(al * zona[1]), int(an * zona[2]), int(al * zona[3])))


def media(img):
    return [round(v, 1) for v in ImageStat.Stat(img).mean]


def diferencia(a, b):
    return sum(ImageStat.Stat(ImageChops.difference(a, b)).mean)


def movimiento(salida, nombre):
    """Cuánto cambia una franja que no tapan las ventanas de Escriba."""
    fotos = []
    for i in range(2):
        fotos.append(foto(salida, f"{nombre}-{i}", (0.01, 0.15, 0.09, 0.75)))
        time.sleep(0.7)
    return diferencia(*fotos)


def esperar(que, condicion, limite=60):
    """Espera a que se cumpla: sin GPU, algunos runners tardan mucho en cada paso."""
    inicio = time.monotonic()
    while not (cumplida := condicion()) and time.monotonic() - inicio < limite:
        time.sleep(1)
    print(f"{que}: {'sí' if cumplida else 'NO'} a los {time.monotonic() - inicio:.1f} s", flush=True)
    return cumplida


def probar_efecto(orden, efecto, salida):
    proceso = subprocess.Popen([*orden, efecto, "--siempre"])
    movido = esperar(efecto, lambda: movimiento(salida, f"7-{efecto}") > 0)
    subprocess.run([*orden, "detener"], check=True, timeout=60)
    assert proceso.wait(15) == 0 and movido


def probar_app(app, salida):
    from escriba.core.constants import CONFIG_DIR

    # La prueba de humo de la CI puede dejar viva otra instancia, que impediría abrir esta.
    subprocess.run(["pkill", "-9", "-x", "Escriba"], check=False)
    os.makedirs(CONFIG_DIR, exist_ok=True)
    with open(os.path.join(CONFIG_DIR, "config.json"), "w", encoding="utf-8") as fh:
        json.dump({"wallpaper_effect": "lluvia", "auto_update_check": False}, fh)
    escriba = subprocess.Popen([app])
    animado = esperar("desde la app", lambda: movimiento(salida, "8-desde-la-app") > 0, 120)
    if not animado:
        print("Escriba terminó con", escriba.poll())
        if MAC and escriba.poll() is None:
            subprocess.run(["sample", str(escriba.pid), "2", "-mayDie"], check=False, timeout=60)
        registro = os.path.join(CONFIG_DIR, "escriba.log")
        if os.path.exists(registro):
            with open(registro, encoding="utf-8") as fh:
                print(fh.read()[-6000:])
    # El ejecutable de PyInstaller en Linux son dos procesos: el cargador y Escriba.
    subprocess.run(["pkill", "-9", "-P", str(escriba.pid)], check=False)
    escriba.kill()
    time.sleep(3)
    quieto = esperar("quieto al cerrarla", lambda: movimiento(salida, "9-app-cerrada") == 0, 15)
    assert animado, "Escriba no animó el fondo guardado en la configuración"
    assert quieto, "la animación quedó huérfana"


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
        esperar("animado", lambda: movimiento(salida, "2-espera") > 0)
        assert proceso.poll() is None, f"terminó con código {proceso.returncode}"
        uno = foto(salida, "2-animado")
        time.sleep(0.7)
        dos = foto(salida, "3-animado")
        poner_fondo(rutas[1])
        esperar("imagen nueva", lambda: (m := media(foto(salida, "4-espera")))[2] > m[0])
        time.sleep(2)      # que acabe el fundido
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
    for efecto in ("lluvia", "profundidad", "luciernagas"):
        probar_efecto(orden, efecto, salida)
    if app:
        probar_app(app, salida)


if __name__ == "__main__":
    if not os.environ.get("CI"):
        sys.exit("Cambia el fondo de escritorio: solo para la CI.")
    main(*sys.argv[1:3])
