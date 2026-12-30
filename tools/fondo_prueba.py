"""Prueba de extremo a extremo del fondo animado en el escritorio del runner de Windows (CI).

Cambia el fondo de la máquina, así que solo corre en la CI. Comprueba que la animación se ve
en el escritorio, que sigue los cambios de imagen hechos por Windows y que al detenerla queda
el fondo original. Guarda capturas en la carpeta indicada:

    python tools/fondo_prueba.py shots/fondo [dist/Escriba.exe]

Con el EXE comprueba además que Escriba arranca la animación guardada en la configuración y
que esta termina si Escriba se cierra de golpe.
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


def presentacion(carpeta):
    """Pone una presentación de Windows con las imágenes de `carpeta`; devuelve cómo avanzarla."""
    from escriba.plataforma import wallpaper_win as win

    H, P = ctypes.HRESULT, ctypes.c_void_p
    shell = ctypes.WinDLL("shell32")
    shell.SHCreateItemFromParsingName.argtypes = (ctypes.c_wchar_p, P, P, P)
    shell.SHCreateShellItemArrayFromShellItem.argtypes = (P, P, P)
    item, lista, fondo = P(), P(), win.FondoWindows()
    win._hresult(shell.SHCreateItemFromParsingName(
        os.path.abspath(carpeta), None, ctypes.byref(win._guid("43826d1e-e718-42ee-bc55-a1e261c37bfe")),
        ctypes.byref(item)))
    win._hresult(shell.SHCreateShellItemArrayFromShellItem(
        item, ctypes.byref(win._guid("b63ea76d-1f85-456f-a19c-48159efa858b")), ctypes.byref(lista)))
    win._metodo(fondo._com, 12, H, P)(lista)
    return lambda: win._metodo(fondo._com, 16, H, ctypes.c_wchar_p, ctypes.c_int)(None, 0), fondo


def foto(salida, nombre):
    img = ImageGrab.grab().convert("RGB")
    img.save(os.path.join(salida, nombre + ".png"))
    # Zona central, lejos de los iconos y de la barra de tareas.
    an, al = img.size
    return img.crop((an // 3, al // 4, an * 2 // 3, al * 3 // 4))


def media(img):
    return [round(v) for v in ImageStat.Stat(img).mean]


def franja_se_mueve(salida, nombre):
    """Diferencia entre dos fotos en una franja que no tapan las ventanas de Escriba."""
    fotos = []
    for i in range(2):
        img = ImageGrab.grab().convert("RGB")
        img.save(os.path.join(salida, f"{nombre}-{i}.png"))
        fotos.append(img.crop((90, 100, 170, img.height - 150)))
        time.sleep(0.7)
    return sum(ImageStat.Stat(ImageChops.difference(*fotos)).mean)


def procesos_escriba():
    """{pid: línea de comandos} de los Escriba.exe vivos."""
    texto = subprocess.run(
        ["powershell", "-NoProfile", "-Command",
         "Get-CimInstance Win32_Process -Filter \"Name='Escriba.exe'\" | % { \"$($_.ProcessId)|$($_.CommandLine)\" }"],
        capture_output=True, text=True, timeout=60).stdout
    return {int(pid): linea for pid, _, linea in (f.partition("|") for f in texto.splitlines() if "|" in f)}


def cerrar_app():
    """Cierra de golpe Escriba, pero no la animación: debe terminar por sí sola."""
    for pid, linea in procesos_escriba().items():
        if "--fondo" not in linea:
            subprocess.run(["taskkill", "/F", "/PID", str(pid)], check=False)


def probar_app(exe, salida):
    import json

    from escriba.core.constants import CONFIG_DIR

    # La prueba de humo de la CI puede dejar viva otra instancia, que impediría abrir esta.
    cerrar_app()
    poner_fondo(os.path.join(salida, "imagen-a.png"))
    os.makedirs(CONFIG_DIR, exist_ok=True)
    with open(os.path.join(CONFIG_DIR, "config.json"), "w", encoding="utf-8") as fh:
        json.dump({"wallpaper_effect": "lluvia", "auto_update_check": False}, fh)
    subprocess.Popen([exe])
    time.sleep(16)
    vivos = procesos_escriba()
    print("procesos", vivos)
    movimiento = franja_se_mueve(salida, "8-desde-la-app")
    cerrar_app()
    time.sleep(4)
    quedan, quieto = procesos_escriba(), franja_se_mueve(salida, "9-app-cerrada")
    print("movimiento", movimiento, "tras cerrar", quieto, quedan)
    assert movimiento > 0, "Escriba no animó el fondo guardado en la configuración"
    assert not quedan and quieto == 0, "la animación quedó huérfana"


def main(salida, exe=None):
    os.makedirs(salida, exist_ok=True)
    from escriba.plataforma import wallpaper_win as win

    print("Windows", sys.getwindowsversion())
    for nombre, color in (("a", (200, 90, 40)), ("b", (30, 90, 200))):
        img = Image.new("RGB", (1920, 1080), color)
        for i in range(0, 1920, 80):
            img.paste(tuple(c // 2 for c in color), (i, 0, i + 40, 1080))
        img.save(os.path.join(salida, f"imagen-{nombre}.png"))
    carpeta = os.path.join(salida, "presentacion")
    os.makedirs(carpeta, exist_ok=True)
    Image.linear_gradient("L").resize((1280, 720)).convert("RGB").save(os.path.join(carpeta, "gris.png"))
    Image.merge("RGB", [Image.linear_gradient("L").resize((1280, 720)), Image.new("L", (1280, 720), 20),
                        Image.new("L", (1280, 720), 160)]).save(os.path.join(carpeta, "morada.png"))
    ctypes.windll.user32.keybd_event(0x5B, 0, 0, 0)      # Win+D: mostrar el escritorio
    ctypes.windll.user32.keybd_event(0x44, 0, 0, 0)
    ctypes.windll.user32.keybd_event(0x44, 0, 2, 0)
    ctypes.windll.user32.keybd_event(0x5B, 0, 2, 0)
    poner_fondo(os.path.join(salida, "imagen-a.png"))
    time.sleep(3)
    quieto = foto(salida, "1-sin-animar")
    print("escenas", win.FondoWindows().escenas())
    print("capa", win.Escritorio().buscar_capa())

    orden = [exe] if exe else [sys.executable, os.path.join(RAIZ, "src", "escriba")]
    orden.append("--fondo")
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
        avanzar, fondo = presentacion(carpeta)
        vistas = {}
        for i in range(2):
            time.sleep(6)
            ruta = os.path.basename(fondo.escenas()[0].ruta)
            img = foto(salida, f"5-presentacion-{i}")
            time.sleep(0.7)
            otra = foto(salida, f"5-presentacion-{i}b")
            vistas[ruta] = (media(img), sum(ImageStat.Stat(ImageChops.difference(img, otra)).mean))
            if i == 0:
                avanzar()
        print("presentación", vistas)
        assert proceso.poll() is None, "se cayó al cambiar la imagen"
    finally:
        subprocess.run([*orden, "detener"], check=True, timeout=30)
        codigo = proceso.wait(15)
        from escriba.core.constants import CONFIG_DIR

        registro = os.path.join(CONFIG_DIR, "escriba.log")
        if os.path.exists(registro):
            print(open(registro, encoding="utf-8").read())
    time.sleep(2)
    final = foto(salida, "6-detenido")

    movimiento = sum(media(ImageChops.difference(uno, dos)))
    print("medias", media(quieto), media(uno), media(dos), media(tres), media(final), "movimiento", movimiento)
    assert codigo == 0
    assert movimiento > 0, "la animación no se ve en el escritorio"
    assert media(uno)[0] > media(uno)[2], "la animación no parte de la imagen de Windows"
    assert media(tres)[2] > media(tres)[0], "no siguió el cambio de imagen"
    assert set(vistas) == {"gris.png", "morada.png"}, "la presentación no avanzó"
    assert all(cambio > 0 for _, cambio in vistas.values()), "dejó de animarse con la presentación"
    assert vistas["morada.png"][0][1] < 60 < vistas["gris.png"][0][1], "no mostró la imagen de la presentación"
    ultima = list(vistas.values())[-1][0]
    assert all(abs(a - b) < 12 for a, b in zip(media(final), ultima)), "al detenerse no quedó el fondo de Windows"
    assert sum(media(ImageChops.difference(final, foto(salida, "7-detenido")))) == 0, "sigue animándose"
    if exe:
        probar_app(exe, salida)


if __name__ == "__main__":
    if not os.environ.get("CI"):
        sys.exit("Cambia el fondo de escritorio: solo para la CI.")
    main(*sys.argv[1:3])
