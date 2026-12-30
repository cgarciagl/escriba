"""Prueba de extremo a extremo del fondo animado en el escritorio del runner de Windows (CI).

Cambia el fondo de la máquina, así que solo corre en la CI. Comprueba que la animación se ve
en el escritorio, que sigue los cambios de imagen hechos por Windows y que al detenerla queda
el fondo original. Guarda capturas en la carpeta indicada: python tools/fondo_prueba.py shots/fondo
"""
import ctypes
import os
import subprocess
import sys
import time

from PIL import Image, ImageChops, ImageGrab, ImageStat

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RAIZ, "src"))


def poner_fondo(ruta):
    assert ctypes.windll.user32.SystemParametersInfoW(20, 0, os.path.abspath(ruta), 3)


def foto(salida, nombre):
    img = ImageGrab.grab().convert("RGB")
    img.save(os.path.join(salida, nombre + ".png"))
    # Zona central, lejos de los iconos y de la barra de tareas.
    an, al = img.size
    return img.crop((an // 3, al // 4, an * 2 // 3, al * 3 // 4))


def media(img):
    return [round(v) for v in ImageStat.Stat(img).mean]


def main(salida):
    os.makedirs(salida, exist_ok=True)
    from escriba.plataforma import wallpaper_win as win

    print("Windows", sys.getwindowsversion())
    for nombre, color in (("a", (200, 90, 40)), ("b", (30, 90, 200))):
        img = Image.new("RGB", (1920, 1080), color)
        for i in range(0, 1920, 80):
            img.paste(tuple(c // 2 for c in color), (i, 0, i + 40, 1080))
        img.save(os.path.join(salida, f"imagen-{nombre}.png"))
    ctypes.windll.user32.keybd_event(0x5B, 0, 0, 0)      # Win+D: mostrar el escritorio
    ctypes.windll.user32.keybd_event(0x44, 0, 0, 0)
    ctypes.windll.user32.keybd_event(0x44, 0, 2, 0)
    ctypes.windll.user32.keybd_event(0x5B, 0, 2, 0)
    poner_fondo(os.path.join(salida, "imagen-a.png"))
    time.sleep(3)
    quieto = foto(salida, "1-sin-animar")
    print("escenas", win.FondoWindows().escenas())
    print("capa", win.Escritorio().buscar_capa())

    orden = [sys.executable, os.path.join(RAIZ, "src", "escriba"), "--fondo"]
    proceso = subprocess.Popen([*orden, "agua", "--siempre"])
    try:
        time.sleep(6)
        assert proceso.poll() is None, f"terminó con código {proceso.returncode}"
        uno = foto(salida, "2-animado")
        time.sleep(0.7)
        dos = foto(salida, "3-animado")
        poner_fondo(os.path.join(salida, "imagen-b.png"))
        time.sleep(6)
        tres = foto(salida, "4-imagen-nueva")
        assert proceso.poll() is None, "se cayó al cambiar la imagen"
    finally:
        subprocess.run([*orden, "detener"], check=True, timeout=30)
        codigo = proceso.wait(15)
        from escriba.core.constants import CONFIG_DIR

        registro = os.path.join(CONFIG_DIR, "escriba.log")
        if os.path.exists(registro):
            print(open(registro, encoding="utf-8").read())
    time.sleep(2)
    final = foto(salida, "5-detenido")

    movimiento = sum(media(ImageChops.difference(uno, dos)))
    print("medias", media(quieto), media(uno), media(dos), media(tres), media(final), "movimiento", movimiento)
    assert codigo == 0
    assert movimiento > 0, "la animación no se ve en el escritorio"
    assert media(uno)[0] > media(uno)[2], "la animación no parte de la imagen de Windows"
    assert media(tres)[2] > media(tres)[0], "no siguió el cambio de imagen"
    assert media(final)[2] > media(final)[0], "al detenerse no quedó el fondo de Windows"
    assert sum(media(ImageChops.difference(final, foto(salida, "6-detenido")))) == 0, "sigue animándose"


if __name__ == "__main__":
    if not os.environ.get("CI"):
        sys.exit("Cambia el fondo de escritorio: solo para la CI.")
    main(sys.argv[1])
