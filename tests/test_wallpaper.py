"""Fondo animado: encuadre, ondas, argumentos y (en Windows) sombreadores con Direct3D por software."""
import sys

import pytest
from escriba.plataforma import wallpaper as wp
from PIL import Image


def _mitades(ancho=40, alto=20):
    img = Image.new("RGB", (ancho, alto), (255, 0, 0))
    img.paste((0, 0, 255), (ancho // 2, 0, ancho, alto))
    return img


def test_encuadrar_rellenar_recorta_y_ajustar_deja_bandas():
    lleno = wp.encuadrar(_mitades(), 20, 20, wp.RELLENAR, (0, 255, 0))
    assert lleno.size == (20, 20)
    assert lleno.getpixel((1, 1))[:3] == (255, 0, 0) and lleno.getpixel((18, 18))[:3] == (0, 0, 255)

    bandas = wp.encuadrar(_mitades(), 20, 20, wp.AJUSTAR, (0, 255, 0))
    assert bandas.getpixel((1, 1))[:3] == (0, 255, 0)
    assert bandas.getpixel((1, 10))[:3] == (255, 0, 0)


@pytest.mark.parametrize("lado", [10, 60])
def test_encuadrar_centrar_con_imagen_menor_y_mayor(lado):
    img = wp.encuadrar(_mitades(), lado, lado, wp.CENTRAR, (0, 255, 0))
    assert img.size == (lado, lado)
    assert img.getpixel((lado // 2 - 3, lado // 2))[:3] == (255, 0, 0)
    assert img.getpixel((lado // 2 + 2, lado // 2))[:3] == (0, 0, 255)


def test_encuadrar_mosaico_y_extender():
    mosaico = wp.encuadrar(_mitades(), 80, 30, wp.MOSAICO)
    assert mosaico.getpixel((41, 25))[:3] == (255, 0, 0)
    # Dos monitores de 20 px: cada uno muestra su mitad.
    izq = wp.encuadrar(_mitades(), 20, 20, wp.EXTENDER, recorte=(0, 0, 40, 20))
    der = wp.encuadrar(_mitades(), 20, 20, wp.EXTENDER, recorte=(20, 0, 40, 20))
    assert izq.getpixel((10, 10))[:3] == (255, 0, 0) and der.getpixel((10, 10))[:3] == (0, 0, 255)


def test_ondas_solo_al_moverse_dentro_y_caducan():
    ondas = wp.Ondas()
    ondas.mover(0.5, 0.5, 0.0)
    ondas.mover(0.501, 0.5, 0.1)
    assert all(o[3] == 0 for o in ondas.datos(0.1))
    for i in range(30):
        ondas.mover(0.1 + i * 0.025, 0.5, 0.2)
    datos = ondas.datos(0.5)
    assert len(datos) == wp.MAX_ONDAS and all(o[3] > 0 for o in datos)
    assert datos[0][2] == pytest.approx(0.3)
    ondas.mover(1.5, 0.5, 0.6)       # otro monitor
    ondas.mover(0.1, 0.5, 0.7)       # al volver no se cuenta como un salto
    assert ondas.datos(0.7)[-1][2] == pytest.approx(0.5)
    assert all(o[3] == 0 for o in ondas.datos(0.2 + wp.VIDA_ONDA))


def test_hlsl_elige_el_efecto():
    for i, efecto in enumerate(wp.EFECTOS):
        assert wp.hlsl(efecto).startswith(f"#define EFECTO {i}\n")


def test_argumentos_invalidos(capsys):
    assert wp.main(["nieve"]) == 2
    assert "agua" in capsys.readouterr().err


class _Proceso:
    """Popen falso: termina a la `n`-ésima señal, como un proceso que aún está arrancando."""

    def __init__(self, senales=1):
        self.faltan, self.muerto = senales, False

    def poll(self):
        return 0 if self.faltan <= 0 or self.muerto else None

    def kill(self):
        self.muerto = True


@pytest.fixture
def lanzados(monkeypatch):
    from types import SimpleNamespace

    control = wp.ProcesoFondo()
    ordenes, procesos = [], []

    def popen(orden, **_kw):
        ordenes.append(orden)
        procesos.append(_Proceso(senales=3))
        return procesos[-1]

    def senal(_espera):
        for p in procesos:
            p.faltan -= 1
        return True

    monkeypatch.setattr(wp.subprocess, "Popen", popen)
    monkeypatch.setattr(wp.time, "sleep", lambda _s: None)
    monkeypatch.setattr(wp, "_plataforma", lambda: SimpleNamespace(detener=senal))
    return control, ordenes, procesos


def test_proceso_cambia_de_efecto_y_se_desactiva(lanzados):
    control, ordenes, procesos = lanzados
    control.aplicar("agua")
    assert control.activo() and ordenes[0][-4:-1] == ["--fondo", "agua", "--padre"]
    control.aplicar("lluvia")
    assert procesos[0].poll() == 0 and not procesos[0].muerto     # insistió hasta que terminó
    assert "lluvia" in ordenes[1]
    control.aplicar("")
    assert not control.activo() and len(ordenes) == 2


def test_proceso_que_no_responde_se_cierra(lanzados, monkeypatch):
    control, _, procesos = lanzados
    control.aplicar("agua")
    procesos[0].faltan = 10 ** 9
    monkeypatch.setattr(control, "ESPERA", 0.01)
    control.detener()
    assert procesos[0].muerto and not control.activo()


class TestModulo:
    @pytest.fixture
    def modulo(self, monkeypatch):
        from unittest.mock import MagicMock

        from escriba.app_modules import WallpaperModule
        from escriba.core.config import ConfigManager

        cfg = {}
        monkeypatch.setattr(ConfigManager, "get", lambda k, d=None: cfg.get(k, d))
        monkeypatch.setattr(ConfigManager, "set", lambda k, v: cfg.__setitem__(k, v))
        monkeypatch.setattr(WallpaperModule, "is_available", staticmethod(lambda: True))
        modulo = WallpaperModule(MagicMock())
        modulo.proceso = MagicMock()
        modulo.cfg = cfg
        return modulo

    def test_elegir_guarda_aplica_y_refresca_la_bandeja(self, modulo):
        modulo.set_effect("lluvia")
        modulo._hilo.shutdown()
        assert modulo.cfg["wallpaper_effect"] == "lluvia"
        modulo.proceso.aplicar.assert_called_once_with("lluvia")
        modulo.app.tray.refresh.assert_called_once()

    def test_al_arrancar_solo_si_hay_un_efecto_valido(self, modulo):
        modulo.start_background({})
        modulo.cfg["wallpaper_effect"] = "nieve"
        modulo.start_background({})
        modulo.app.root.after.assert_not_called()
        modulo.cfg["wallpaper_effect"] = "agua"
        modulo.start_background({})
        modulo.app.root.after.assert_called_once()

    def test_avisa_si_no_quedo_en_marcha(self, modulo):
        modulo.cfg["wallpaper_effect"] = "agua"
        modulo.proceso.activo.return_value = True
        modulo._check()
        modulo.app.tooltip.show.assert_not_called()
        modulo.app.root.after.assert_called_once()      # sigue vigilando durante los reintentos
        modulo._check(1)
        modulo.app.root.after.assert_called_once()
        modulo.proceso.activo.return_value = False
        modulo.proceso.sin_soporte.return_value = False
        modulo._check()
        modulo.app.tooltip.show.assert_called_once()
        assert modulo.cfg["wallpaper_effect"] == "agua"

    def test_se_desactiva_si_el_escritorio_no_lo_permite(self, modulo):
        modulo.cfg["wallpaper_effect"] = "agua"
        modulo.proceso.activo.return_value = False
        modulo.proceso.sin_soporte.return_value = True
        modulo._check()
        modulo.app.tooltip.show.assert_called_once()
        assert modulo.cfg["wallpaper_effect"] == ""

    def test_salir_detiene_la_animacion(self, modulo):
        modulo.shutdown()
        modulo.proceso.detener.assert_called_once()


@pytest.mark.skipif(sys.platform != "win32", reason="Direct3D solo existe en Windows")
@pytest.mark.parametrize("efecto", wp.EFECTOS)
def test_efecto_en_direct3d(efecto):
    """Compila y dibuja cada efecto con WARP: parte de la imagen, se mueve y funde a la nueva."""
    from escriba.plataforma import wallpaper_win as win

    ancho, alto = 320, 180
    degradado = Image.merge("RGB", (
        Image.linear_gradient("L").resize((ancho, alto)),
        Image.linear_gradient("L").rotate(90).resize((ancho, alto)),
        Image.new("L", (ancho, alto), 90)))
    esc = win.Escritorio()
    hwnd = esc.u.CreateWindowExW(
        0, "EscribaFondo", None, 0x80000000, 0, 0, ancho, alto, None, None, esc._instancia, None)
    disp = win.Dispositivo(efecto, warp=True)
    lienzo = win.Lienzo(disp, hwnd, ancho, alto)
    try:
        def cuadro(t, ahora):
            lienzo.pintar(t, ahora, (0.3, 0.4), [(0.5, 0.5, 0.4, 1.0)] + [(0.0, 0.0, 0.0, 0.0)] * 15)
            datos = lienzo.leer()
            lienzo.presentar()
            return Image.frombytes("RGBA", (ancho, alto), datos).convert("RGB")

        def color(img, x, y):
            return img.resize((8, 8), Image.BOX).getpixel((x, y))

        lienzo.poner_imagen((ancho, alto, degradado.convert("RGBA").tobytes()), 0.0)
        a, b = cuadro(1.0, 1.0), cuadro(2.0, 2.0)
        assert a.tobytes() != b.tobytes()
        # Conserva la orientación y los colores del fondo.
        for x, y in ((1, 1), (6, 1), (1, 6), (6, 6)):
            esperado = color(degradado, x, y)
            assert all(abs(p - q) < 60 for p, q in zip(color(a, x, y), esperado)), (color(a, x, y), esperado)

        lienzo.poner_imagen((ancho, alto, bytes((0, 0, 255, 255)) * ancho * alto), 10.0)
        assert lienzo.fundiendo(10.5)
        medio, final = color(cuadro(3.0, 10.75), 1, 6), color(cuadro(4.0, 12.0), 1, 6)
        assert not lienzo.fundiendo(12.0)
        assert final[2] > 180 and final[0] < 60
        assert final[0] < medio[0] < color(b, 1, 6)[0]
    finally:
        lienzo.cerrar()
        disp.cerrar()
        esc.u.DestroyWindow(hwnd)
