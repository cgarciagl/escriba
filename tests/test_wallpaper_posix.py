"""Fondo animado en Linux y macOS: qué se admite, lectura del fondo e instancia única."""
import os
import subprocess
import sys

import pytest
from escriba.plataforma import wallpaper as wp

_RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
solo_posix = pytest.mark.skipif(sys.platform == "win32", reason="Bloqueo de archivos y señales POSIX")
solo_mac = pytest.mark.skipif(sys.platform != "darwin", reason="Usa AppKit")


@pytest.mark.parametrize("sistema,entorno,motivo", [
    ("win32", {}, ""),
    ("darwin", {}, ""),
    ("linux", {"XDG_SESSION_TYPE": "x11", "XDG_CURRENT_DESKTOP": "ubuntu:GNOME"}, ""),
    ("linux", {"XDG_SESSION_TYPE": "wayland", "XDG_CURRENT_DESKTOP": "GNOME"}, "wayland"),
    ("linux", {"WAYLAND_DISPLAY": "wayland-0"}, "wayland"),
    ("linux", {"XDG_SESSION_TYPE": "x11", "XDG_CURRENT_DESKTOP": "KDE"}, "kde"),
])
def test_motivo_sin_soporte(monkeypatch, sistema, entorno, motivo):
    for clave in ("XDG_SESSION_TYPE", "WAYLAND_DISPLAY", "XDG_CURRENT_DESKTOP"):
        monkeypatch.delenv(clave, raising=False)
    for clave, valor in entorno.items():
        monkeypatch.setenv(clave, valor)
    monkeypatch.setattr(wp.sys, "platform", sistema)
    assert wp.motivo_sin_soporte() == motivo
    if motivo:
        from escriba.core.i18n import TRANSLATIONS

        assert all(f"wallpaper.no_{motivo}" in TRANSLATIONS[i] for i in ("es", "en"))


def test_escritorio_sin_soporte_no_se_reintenta():
    from types import SimpleNamespace
    from unittest.mock import MagicMock

    motor = MagicMock(side_effect=wp.SinSoporte("prueba"))
    control = MagicMock()
    control.parar.return_value = False
    plataforma = SimpleNamespace(preparar=lambda: None, detener=lambda: True, Control=lambda _p: control, Motor=motor)
    assert wp.ejecutar(plataforma, "agua") == wp.SALIDA_SIN_SOPORTE
    motor.assert_called_once()
    control.cerrar.assert_called_once()


class TestX11:
    def test_esquema_segun_el_escritorio(self):
        from escriba.plataforma.wallpaper_x11 import esquema_gsettings

        assert esquema_gsettings("ubuntu:GNOME") == "org.gnome.desktop.background"
        assert esquema_gsettings("X-Cinnamon") == "org.cinnamon.desktop.background"
        assert esquema_gsettings("XFCE") == "" and esquema_gsettings("") == ""

    def test_ajustes_y_color(self):
        from escriba.plataforma.wallpaper_x11 import color_hex, leer_ajustes

        ajustes = leer_ajustes("org.x picture-uri 'file:///a%20b c.png'\norg.x primary-color '#023c88'\n")
        assert ajustes["picture-uri"] == "file:///a%20b c.png"
        assert color_hex(ajustes["primary-color"]) == (2, 60, 136)
        assert color_hex("#fff") == (255, 255, 255) and color_hex("#ffff00008080") == (255, 0, 128)
        assert color_hex("rgb(1,2,3)") == (1, 2, 3) and color_hex("raro") == (0, 0, 0)

    def test_presentacion_de_gnome(self, tmp_path):
        import time

        from escriba.plataforma.wallpaper_x11 import imagen_de_presentacion

        xml = tmp_path / "p.xml"
        xml.write_text(
            "<background><starttime><year>2020</year><month>1</month><day>1</day><hour>0</hour><minute>0</minute>"
            "<second>0</second></starttime>"
            "<static><duration>100</duration><file>/a.png</file></static>"
            "<transition><duration>10</duration><from>/a.png</from><to>/b.png</to></transition>"
            "<static><duration>100</duration><file><size width='1' height='1'>/x.png</size>"
            "<size width='9' height='9'>/b.png</size></file></static></background>", encoding="utf-8")
        t0 = time.mktime((2020, 1, 1, 0, 0, 0, 0, 0, -1))
        vistas = [imagen_de_presentacion(str(xml), t0 + s) for s in (5, 105, 150, 215)]
        assert vistas == ["/a.png", "/b.png", "/b.png", "/a.png"]


@solo_posix
def test_instancia_unica_y_parada(tmp_path, monkeypatch):
    """Otro proceso toma el control; desde aquí se detecta y se detiene."""
    from escriba.plataforma import wallpaper_gl as gl

    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))
    assert gl.detener(0.1)
    codigo = ("import sys; sys.path.insert(0, sys.argv[1])\n"
              "from escriba.plataforma.wallpaper_gl import Control\n"
              "c = Control(); print(c.tomado(), flush=True); print(c.parar(20)); c.cerrar()")
    otro = subprocess.Popen([sys.executable, "-c", codigo, os.path.join(_RAIZ, "src")],
                            stdout=subprocess.PIPE, text=True)
    try:
        assert otro.stdout.readline().strip() == "True"
        rival = gl.Control()
        assert not rival.tomado()
        rival.cerrar()
        assert gl.detener(10)
        assert otro.stdout.readline().strip() == "True" and otro.wait(5) == 0
    finally:
        otro.kill()


@solo_posix
def test_termina_si_muere_la_app(tmp_path, monkeypatch):
    from escriba.plataforma import wallpaper_gl as gl

    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))
    muerto = subprocess.Popen([sys.executable, "-c", ""])
    muerto.wait()
    control = gl.Control.__new__(gl.Control)
    control._padre, control._parar = muerto.pid, False
    assert control.parar()
    control._padre = os.getpid()
    assert not control.parar()


@solo_mac
class TestMac:
    def test_fondo_dinamico(self):
        from escriba.plataforma.wallpaper_mac import indice_dinamico

        aspecto = {"l": 1, "d": 4}
        assert indice_dinamico("apr", aspecto, 0.5, False) == 1
        assert indice_dinamico("solar", {"ap": aspecto, "si": []}, 0.5, True) == 4
        horas = {"ap": aspecto, "ti": [{"i": 0, "t": 0.25}, {"i": 2, "t": 0.75}]}
        assert [indice_dinamico("h24", horas, h, False) for h in (0.1, 0.3, 0.9)] == [2, 0, 2]

    def test_imagen_abierta_de_la_carpeta(self, tmp_path):
        from escriba.plataforma.wallpaper_mac import imagen_de_carpeta

        a, otra = str(tmp_path / "a.png"), "/System/x.heic"
        assert imagen_de_carpeta(str(tmp_path), f"p12\nn{a}\nn{a}\nn{otra}\n") == a
        assert imagen_de_carpeta(str(tmp_path), f"n{a}\nn{tmp_path}/b.png\n") == ""
        assert imagen_de_carpeta(str(tmp_path), "") == ""

    def test_lee_la_imagen_sin_voltearla(self, tmp_path):
        from escriba.plataforma.wallpaper_mac import leer_imagen
        from PIL import Image

        img = Image.new("RGB", (40, 20), (255, 0, 0))
        img.paste((0, 0, 255), (0, 10, 40, 20))
        img.save(tmp_path / "i.png")
        leida = leer_imagen(str(tmp_path / "i.png"))
        assert leida.size == (40, 20)
        assert leida.getpixel((5, 2))[0] > 200 and leida.getpixel((5, 17))[2] > 200
