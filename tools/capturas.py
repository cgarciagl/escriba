"""Genera capturas PNG de las ventanas reales en shots/ para revisar la interfaz.

Lo ejecuta la CI de Windows (artefacto "capturas"); también puede correrse
localmente: python tools/capturas.py [--lang es|en]
"""
import argparse
import os
import sys
import tempfile
from unittest.mock import MagicMock, patch

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src"))

parser = argparse.ArgumentParser()
parser.add_argument("--lang", choices=("es", "en"), default="es")
parser.add_argument("--out", default="shots")
args, _ = parser.parse_known_args()

from escriba.core import config as cfg  # noqa: E402
_tmp_cfg_dir = tempfile.mkdtemp(prefix="escriba_shots_")
cfg.CONFIG_FILE = os.path.join(_tmp_cfg_dir, "config.json")
cfg.LEGACY_CONFIG_FILE = os.path.join(_tmp_cfg_dir, "legacy.json")
cfg.ConfigManager._cache = {"api_key": "", "model": "gemini-3.5-flash-lite", "autostart": False, "language": args.lang}

from escriba.assistant import actions as act  # noqa: E402
act.ACTIONS_FILE = os.path.join(_tmp_cfg_dir, "actions.json")

from PIL import ImageGrab  # noqa: E402
import ttkbootstrap as tb  # noqa: E402

from escriba.plataforma import enable_dpi_awareness  # noqa: E402

enable_dpi_awareness()
root = tb.Window(themename="vapor")
root.geometry("1x1+0+0")
from escriba.ui.common import configure_styles  # noqa: E402
configure_styles(root)

from escriba.core.history import History  # noqa: E402
from escriba.ui.common import ThinkingWindow, TooltipNotification  # noqa: E402
from escriba.ui.settings import ConfigWindow  # noqa: E402
from escriba.launcher.window import LauncherWindow  # noqa: E402
from escriba.assistant.menu import FloatingMenu  # noqa: E402
from escriba.assistant.result import ResultWindow  # noqa: E402

OUT_DIR = args.out
os.makedirs(OUT_DIR, exist_ok=True)
app = MagicMock()
app.root = root
app.history = History()
if args.lang == "en":
    app.history.add("≡  Summarize", "p", "text", "Thursday's meeting moved to Friday at 10 AM.", "gemini")
    app.history.add("✉  Improve Email", "p", "text", "Dear colleagues, I would like to inform you…", "gemini")
else:
    app.history.add("≡  Resumir", "p", "texto", "La reunión del jueves pasa al viernes a las 10.", "gemini")
    app.history.add("✉  Mejorar Correo", "p", "texto", "Estimados compañeros, les informo que…", "gemini")
app.schedule.side_effect = lambda cb, *a: cb(*a)
app.tooltip = TooltipNotification(root)


def pump():
    for _ in range(30):
        root.update()


def shot(win, name):
    pump()
    win.lift()
    win.attributes("-topmost", True)
    win.attributes("-alpha", 1.0)
    pump()
    x, y = win.winfo_rootx(), win.winfo_rooty()
    w, h = win.winfo_width(), win.winfo_height()
    ImageGrab.grab(bbox=(x - 2, y - 2, x + w + 2, y + h + 2), all_screens=True).save(
        os.path.join(OUT_DIR, f"{name}.png")
    )


if args.lang == "en":
    TEXT = ("Dear colleagues, I am writing to let you know that Thursday's meeting "
            "has been moved to Friday at 10 AM. Please confirm your attendance.")
    FILTER_Q = "trans"
    CUSTOM_Q = "make it shorter and friendlier"
    THINK_LBL = "≡  Summarize…"
    RES_LBL = "✉  Improve Email"
    CHUNK_PART = "Dear colleagues,\n\nI would like to inform you that Thursday's meeting"
    RES_FINAL = ("Dear colleagues,\n\nPlease note that Thursday's meeting has been moved "
                 "to Friday at 10:00 AM. Kindly confirm your attendance.\n\nBest regards.")
    ERR_ACTION = "Open settings"
    EDITOR_RES = "The Thursday meeting has been moved to Friday. Please let everyone know."
else:
    TEXT = ("Estimados colegas, les escribo para comentarles que la reunión del jueves "
            "se mueve al viernes a las 10, por favor confirmen su asistencia.")
    FILTER_Q = "trad"
    CUSTOM_Q = "hazlo más breve y en tono amable"
    THINK_LBL = "≡  Resumir…"
    RES_LBL = "✉  Mejorar Correo"
    CHUNK_PART = "Estimados colegas:\n\nLes informo que la reunión prevista para el jueves"
    RES_FINAL = ("Estimados colegas:\n\nLes informo que la reunión prevista para el jueves se ha "
                 "trasladado al viernes a las 10:00 h. Les agradeceré que confirmen su asistencia.\n\n"
                 "Saludos cordiales.")
    ERR_ACTION = "Abrir configuración"
    EDITOR_RES = "La reunión del jueves se pasa al viernes. Por favor, avisen a todos."

with patch("escriba.assistant.menu.get_foreground_window", return_value=1), \
     patch("escriba.assistant.menu.bring_app_to_front"), patch("escriba.assistant.menu.is_ready", return_value=True), \
     patch.object(root, "winfo_pointerx", return_value=300), \
     patch.object(root, "winfo_pointery", return_value=200):
    menu = FloatingMenu(app)
    menu.show(TEXT)
    menu.window.geometry("+300+40")
    shot(menu.window, "1_menu")
    menu.input.insert("1.0", FILTER_Q)
    menu._on_query_change()
    menu._move(1)
    shot(menu.window, "2_menu_filtrado")
    menu.input.delete("1.0", "end")
    menu.input.insert("1.0", CUSTOM_Q)
    menu._on_query_change()
    shot(menu.window, "3_menu_instruccion")
    menu.hide()
    menu.show("")
    menu.window.geometry("+300+40")
    shot(menu.window, "3b_menu_redaccion")
    menu.hide()

t = ThinkingWindow(root, THINK_LBL, on_cancel=lambda: None)
pump()
t.window.geometry("+300+300")
shot(t.window, "4_pensando")
t.close()

r = ResultWindow(app, "", 1, prompt="p", selected_text=TEXT, label=RES_LBL,
                 streaming=True, on_stop=lambda: None)
r.append_chunk(CHUNK_PART)
shot(r.window, "5_resultado_streaming")
r.finish(RES_FINAL, "gemini")
shot(r.window, "6_resultado")
r._toggle_view()
shot(r.window, "7_resultado_original")
r.view_var.set("diff")
r._switch_view()
shot(r.window, "7b_resultado_cambios")
r.window.destroy()

r = ResultWindow(app, CHUNK_PART, 1, prompt="p", selected_text=TEXT, label=RES_LBL, incomplete=True)
shot(r.window, "7c_resultado_incompleto")
r.window.destroy()

app.tooltip.show("Gemini HTTP 400: API key not valid. Please pass a valid API key.", "danger",
                 action=(ERR_ACTION, lambda: None))
shot(app.tooltip.window, "8_error")
app.tooltip.hide()

with patch("escriba.ui.settings_general.StartupManager.is_enabled", return_value=False):
    cw = ConfigWindow(app)
    cw.show(welcome=True)
    shot(cw.window, "9_config_bienvenida")
    cw.window.nametowidget(cw.window.winfo_children()[0]).update()
    nb = [w for w in cw.window.winfo_children()[0].winfo_children() if w.winfo_class() == "TNotebook"][0]
    nb.select(1)
    shot(cw.window, "10_config_asistente")
    nb.select(2)
    shot(cw.window, "11_config_acciones")
    cw._open_actions_editor()
    _ae = cw._actions_editor
    with patch("escriba.ui.settings_actions.generate_text", return_value=(EDITOR_RES, "gemini")), \
         patch("escriba.ui.settings_actions.threading.Thread",
               side_effect=lambda target, daemon=True: MagicMock(start=target)):
        _ae._run_test()
    shot(_ae.window, "11b_editor_acciones")
    _ae._toggle_advanced()
    shot(_ae.window, "11c_editor_avanzadas")
    _ae.close()
    nb.select(3)
    shot(cw.window, "12_config_lanzador")
    nb.select(4)
    shot(cw.window, "12b_config_captura")
    nb.select(5)
    shot(cw.window, "12c_config_general")
    cw._close()

# Lanzador rápido (Alt+Space)
cfg.ConfigManager._cache.update({
    "launcher_usage": {"app:visual studio code": 5, "custom:heidisql portable": 3, "app:google chrome": 2},
    "launcher_custom_apps": [
        {"name": "HeidiSQL Portable", "target": r"D:\Portables\HeidiSQL\heidisql.exe"},
    ],
})
_sample_apps = [
    {"id": "app:visual studio code", "name": "Visual Studio Code", "target": r"C:\VSCode\Code.exe", "kind": "app", "subtitle": "Visual Studio Code", "keywords": "ide editor"},
    {"id": "app:google chrome", "name": "Google Chrome", "target": r"C:\Chrome\chrome.exe", "kind": "app", "subtitle": "Google Chrome", "keywords": "browser"},
    {"id": "app:windows terminal", "name": "Windows Terminal", "target": "Microsoft.WindowsTerminal!App", "kind": "uwp", "subtitle": "Windows App", "keywords": "terminal"},
]
_cmd_query = "cmd find files larger than 100MB" if args.lang == "en" else "cmd buscar archivos mayores a 100MB"
_cmd_ans = "Get-ChildItem -Recurse -File | Where-Object { $_.Length -gt 100MB } | Select-Object FullName, Length"

with (
    patch("escriba.launcher.window.get_foreground_window", return_value=1),
    patch("escriba.launcher.window.get_foreground_app_name", return_value=""),
    patch("escriba.launcher.window.bring_app_to_front"),
    patch("escriba.launcher.window.is_ready", return_value=True),
    patch("escriba.launcher.inline_ai.generate_text", return_value=(_cmd_ans, "gemini")),
    patch("escriba.launcher.inline_ai.threading.Thread", side_effect=lambda target, daemon=True: MagicMock(start=target)),
):
    launcher = LauncherWindow(app, cache_path=os.path.join(_tmp_cfg_dir, "launcher_cache.json"))
    launcher._apps_cache = _sample_apps
    launcher._apps_loaded_at = 10**12
    launcher.show()
    launcher.window.geometry("+300+40")
    shot(launcher.window, "13_lanzador")
    launcher.search_var.set(_cmd_query)
    launcher._on_query_change()
    launcher._on_enter()
    shot(launcher.window, "14_lanzador_ia")

    # Utilidades del lanzador: calculadora, conversores, portapapeles y carpetas
    from escriba.core.history import ClipboardHistory
    app.clipboard_history = ClipboardHistory()
    for _t in ("SELECT name, email FROM users WHERE active = 1;", "https://github.com/cgarciagl/escriba",
               "Reunión del jueves movida al viernes a las 10:00" if args.lang == "es" else "Thursday's meeting moved to Friday 10 AM"):
        app.clipboard_history.record(_t)
    _fdir = os.path.join(tempfile.gettempdir(), "dev")
    _fl = []
    for _n in ("escriba", "proyectos", "documentos"):
        _d = os.path.join(_fdir, _n)
        os.makedirs(_d, exist_ok=True)
        _fl.append({"name": _n.capitalize(), "path": _d})
    cfg.ConfigManager._cache["launcher_folders"] = _fl
    cfg.ConfigManager._cache["snippets"] = (
        [{"name": "firma", "text": "Saludos cordiales,\nCarlos"},
         {"name": "fecha", "text": "{date}"}] if args.lang == "es" else
        [{"name": "signature", "text": "Best regards,\nCarlos"}, {"name": "today", "text": "{date}"}]
    )
    for _q, _name in (("200 + 15%", "15_lanzador_calculadora"), ("10 km to mi", "16_lanzador_conversor"),
                      ("#ff5c16", "17_lanzador_color"), ("cb", "18_lanzador_portapapeles"),
                      ("escr", "19_lanzador_carpetas"), ("uuid", "20_lanzador_utilidades"),
                      (";", "23_lanzador_snippets"), ("hist", "24_lanzador_historial"),
                      ("def efímero" if args.lang == "es" else "def ephemeral", "25_lanzador_diccionario")):
        launcher.search_var.set(_q)
        launcher._on_query_change()
        shot(launcher.window, _name)
    launcher.hide()

# Editor de imágenes y barra rápida de captura
from PIL import Image, ImageDraw  # noqa: E402
from escriba.capture.overlay import CaptureQuickBar  # noqa: E402
from escriba.capture.editor import ImageEditorWindow  # noqa: E402

_img = Image.new("RGB", (900, 520), "#f4f6fb")
_dr = ImageDraw.Draw(_img)
_dr.rectangle((0, 0, 900, 52), fill="#2b3350")
for _i in range(3):
    _dr.ellipse((18 + _i * 24, 18, 32 + _i * 24, 32), fill=("#ff5f57", "#febc2e", "#28c840")[_i])
_dr.rectangle((60, 110, 520, 440), fill="white", outline="#d5d9e6", width=2)
for _i in range(7):
    _dr.rectangle((84, 140 + _i * 40, 300 + (_i % 3) * 90, 158 + _i * 40), fill="#dfe3f0")
_dr.rectangle((580, 110, 840, 300), fill="#e8ecf8", outline="#d5d9e6", width=2)
ed = ImageEditorWindow(app)
ed.show(_img)
ed.window.geometry("+120+30")
pump()
_c = "#ef4444"
ed._annotations += [
    {"kind": "rect", "x1": 70, "y1": 120, "x2": 510, "y2": 215, "color": _c, "width": 4},
    {"kind": "arrow", "x1": 700, "y1": 400, "x2": 530, "y2": 180, "color": _c, "width": 5},
    {"kind": "text", "x1": 600, "y1": 405, "text": "Bug!" if args.lang == "en" else "¡Error!",
     "color": _c, "font_size": 30, "fill_bg": False},
    {"kind": "step", "x1": 50, "y1": 120, "color": "#f59e0b", "width": 4, "font_size": 22, "text": "1"},
    {"kind": "step", "x1": 560, "y1": 120, "color": "#f59e0b", "width": 4, "font_size": 22, "text": "2"},
]
ed._refresh_canvas()
shot(ed.window, "21_editor_imagen")
ed.window.destroy()

qb = CaptureQuickBar(app)
qb.show(_img, 400, 300)
shot(qb.window, "22_captura_barra")
qb.hide()

# Herramientas nuevas: snippets, captura fijada y dictado
from escriba.ui.settings_dialogs import open_snippets_dialog  # noqa: E402
from escriba.capture.tools import PinnedImageWindow  # noqa: E402
from escriba.assistant.dictation import DictationWindow  # noqa: E402

_sd = open_snippets_dialog(root)
shot(_sd, "26_snippets")
_sd.destroy()
_pin = PinnedImageWindow(app, _img.resize((450, 260)), 100, 100)
shot(_pin.window, "27_captura_fijada")
_pin.close()
_dw = DictationWindow(app)
_dw.recorder = MagicMock(recording=True, elapsed=7.0)
_dw._build()
shot(_dw.window, "28_dictado")
_dw.recorder = None
_dw._close_window()
print("ok")
