"""Tests para la captura de pantalla, atajo ImprPant y motor de anotaciones."""

from PIL import Image

import sys

from escriba.core import constants
from escriba.plataforma import hotkey
from escriba.plataforma import linux as linux_platform
from escriba.plataforma import macos
from escriba import plataforma
from escriba.capture.overlay import (
    annotation_bbox,
    hit_test_annotation,
    move_annotation,
    render_annotated_image,
)


def test_default_capture_hotkey():
    if sys.platform != "darwin":
        assert constants.DEFAULT_CAPTURE_HOTKEY == "Alt+PrintScreen"
    assert constants.DEFAULT_CAPTURE_HOTKEY in constants.CAPTURE_HOTKEY_PRESETS


def test_parse_hotkey_printscreen_and_standalone():
    assert hotkey.parse_hotkey("PrintScreen") == (0, 0x2C)
    assert hotkey.parse_hotkey("ImprPant") == (0, 0x2C)
    assert hotkey.parse_hotkey("Alt+PrintScreen") == (hotkey._MOD_ALT, 0x2C)
    assert hotkey.parse_hotkey("Ctrl+PrintScreen") == (hotkey._MOD_CONTROL, 0x2C)
    assert hotkey.parse_hotkey("F12") == (0, 0x7B)
    # Espacio solo no debe registrarse sin modificador
    assert hotkey.parse_hotkey("Space") == (hotkey._MOD_WIN | hotkey._MOD_ALT, hotkey._VK_E)


def test_cross_platform_printscreen_parsing():
    assert linux_platform._to_pynput("PrintScreen") == "<print_screen>"
    assert linux_platform._to_pynput("Alt+PrintScreen") == "<alt>+<print_screen>"
    assert linux_platform._to_pynput("Ctrl+PrintScreen") == "<ctrl>+<print_screen>"
    assert macos._parse_hotkey("Alt+PrintScreen") == (macos._FLAG_ALTERNATE, macos._KVK_MAP["printscreen"])
    assert macos._parse_hotkey("Ctrl+PrintScreen") == (macos._FLAG_CONTROL, macos._KVK_MAP["printscreen"])
    assert plataforma.format_hotkey_label("PrintScreen") == "ImprPant"
    # macOS muestra los modificadores con símbolos (⌥), el resto con texto.
    alt = "⌥" if plataforma.IS_MAC else "Alt"
    assert plataforma.format_hotkey_label("Alt+PrintScreen") == f"{alt} + ImprPant"


def test_render_all_annotation_kinds():
    base = Image.new("RGBA", (240, 180), (30, 35, 45, 255))
    annotations = [
        {"kind": "arrow", "x1": 20, "y1": 20, "x2": 120, "y2": 60, "color": "#ef4444", "width": 4},
        {"kind": "rect", "x1": 10, "y1": 80, "x2": 90, "y2": 140, "color": "#ff5c16", "width": 3},
        {"kind": "ellipse", "x1": 110, "y1": 80, "x2": 190, "y2": 140, "color": "#22c55e", "width": 3},
        {"kind": "line", "x1": 10, "y1": 160, "x2": 200, "y2": 160, "color": "#38bdf8", "width": 4},
        {"kind": "highlight", "x1": 130, "y1": 10, "x2": 220, "y2": 45, "color": "#facc15", "width": 4},
        {"kind": "step", "x1": 50, "y1": 50, "color": "#ef4444", "width": 4, "font_size": 20, "text": "1"},
        {"kind": "text", "x1": 120, "y1": 100, "text": "Nota", "color": "#ff5c16", "font_size": 18, "fill_bg": True},
        {"kind": "text", "x1": 120, "y1": 135, "text": "Sin fondo", "color": "#ffffff", "font_size": 16, "fill_bg": False},
        {"kind": "freehand", "points": [(15, 15), (25, 30), (40, 20)], "color": "#a855f7", "width": 3},
    ]
    out = render_annotated_image(base, annotations)
    assert out.size == base.size
    assert out.mode == "RGBA"
    # La imagen base no debe mutarse
    assert base.getpixel((50, 50)) == (30, 35, 45, 255)
    # El resultado sí contiene píxeles modificados por las anotaciones
    assert out.getpixel((50, 50)) != base.getpixel((50, 50))


def test_render_blur_pixelates_only_target_region():
    base = Image.new("RGBA", (100, 100), (0, 0, 0, 255))
    # Patrón ajedrezado dentro de (10, 10, 60, 60) y color fijo fuera
    for y in range(10, 60):
        for x in range(10, 60):
            val = 255 if (x + y) % 2 == 0 else 0
            base.putpixel((x, y), (val, val, val, 255))
    base.putpixel((5, 5), (12, 34, 56, 255))

    out = render_annotated_image(
        base,
        [{"kind": "blur", "x1": 10, "y1": 10, "x2": 60, "y2": 60, "width": 4}],
    )
    # Fuera de la región queda intacto
    assert out.getpixel((5, 5)) == (12, 34, 56, 255)
    # Dentro de la región ya no es puro blanco/negro alternado
    mid = out.getpixel((30, 30))
    assert mid not in ((0, 0, 0, 255), (255, 255, 255, 255))


def test_hit_test_and_move_annotations():
    rect = {"kind": "rect", "x1": 20, "y1": 20, "x2": 80, "y2": 60, "width": 4}
    assert hit_test_annotation(rect, 50, 40)
    assert not hit_test_annotation(rect, 200, 200)
    move_annotation(rect, 10, -5)
    assert rect["x1"] == 30 and rect["y1"] == 15
    assert rect["x2"] == 90 and rect["y2"] == 55

    fh = {"kind": "freehand", "points": [(10, 10), (30, 30)], "width": 4}
    assert hit_test_annotation(fh, 20, 20)
    move_annotation(fh, 5, 10)
    assert fh["points"] == [(15, 20), (35, 40)]

    step = {"kind": "step", "x1": 100, "y1": 100, "font_size": 20, "text": "2"}
    x1, y1, x2, y2 = annotation_bbox(step)
    assert x1 < 100 < x2 and y1 < 100 < y2


def test_all_ui_capture_translation_keys_exist():
    import pathlib
    import re
    from escriba.core import constants

    root = pathlib.Path(__file__).resolve().parent.parent / "src" / "escriba" / "capture"
    text = "\n".join(
        (root / name).read_text(encoding="utf-8") for name in ("overlay.py", "editor.py", "editor_toolbar.py", "editor_canvas.py")
    )
    keys = set(re.findall(r'\btr\(\s*["\']([^"\']+)["\']', text))
    assert keys
    for key in keys:
        assert key in constants.TRANSLATIONS["es"], f"Falta clave ES: {key}"
        assert key in constants.TRANSLATIONS["en"], f"Falta clave EN: {key}"


def test_editor_vector_icons_and_swatches():
    from escriba.capture import engine as capture_engine

    names = [tid for tid, _, _ in capture_engine._TOOLS] + [
        "open", "paste", "capture", "undo", "redo", "clear", "save", "copy", "palette",
    ]
    for name in names:
        img = capture_engine._render_editor_icon(name, "#e2e5ea", size=16)
        assert img.size == (16, 16)
        assert img.mode == "RGBA"
        # Ningún icono debe quedar completamente transparente
        assert img.getbbox() is not None, f"Icono vacío: {name}"

    for selected in (False, True):
        sw = capture_engine._render_color_swatch("#ff5c16", selected=selected, bg_hex="#1b1e24", size=22)
        assert sw.size == (22, 22)

    dot = capture_engine._render_stroke_dot(6, "#ffffff", size=16)
    assert dot.size == (16, 16)
    assert dot.getbbox() is not None


def test_editor_show_without_image_starts_empty():
    from unittest.mock import MagicMock, patch
    from escriba.capture import editor as ui_editor

    ed = ui_editor.ImageEditorWindow(MagicMock())
    ed._base_image = Image.new("RGBA", (20, 20), (255, 0, 0, 255))
    ed._build_window = MagicMock()
    ed._refresh_canvas = MagicMock()

    with patch.object(ui_editor, "get_clipboard_image", return_value=Image.new("RGBA", (10, 10))) as m_clip:
        ed.show()

    assert ed._base_image is None
    m_clip.assert_not_called()
    ed._refresh_canvas.assert_called_once()





class TestEditorDiscardConfirmation:
    """El editor no pierde cambios sin copiar ni guardar sin preguntar."""

    @staticmethod
    def _editor(dirty: bool):
        from unittest.mock import MagicMock

        from escriba.capture import editor as ui_editor

        ed = ui_editor.ImageEditorWindow(MagicMock())
        ed.window = MagicMock()
        ed.window.winfo_exists.return_value = True
        ed._base_image = Image.new("RGBA", (20, 20))
        ed._dirty = dirty
        ed._fit_zoom = MagicMock()
        ed._refresh_canvas = MagicMock()
        return ed, ui_editor

    def test_new_image_while_dirty_asks_and_keeps_work_on_no(self):
        from unittest.mock import patch

        ed, ui_editor = self._editor(dirty=True)
        current = ed._base_image
        with patch.object(ui_editor.messagebox, "askyesno", return_value=False) as ask:
            ed.show(Image.new("RGBA", (5, 5)))
        ask.assert_called_once()
        assert ed._base_image is current

    def test_new_image_while_dirty_replaces_on_yes(self):
        from unittest.mock import patch

        ed, ui_editor = self._editor(dirty=True)
        with patch.object(ui_editor.messagebox, "askyesno", return_value=True):
            ed.show(Image.new("RGBA", (5, 5)))
        assert ed._base_image.size == (5, 5)

    def test_clean_editor_does_not_ask(self):
        from unittest.mock import patch

        ed, ui_editor = self._editor(dirty=False)
        with patch.object(ui_editor.messagebox, "askyesno") as ask:
            ed.show(Image.new("RGBA", (5, 5)))
            ed._close()
        ask.assert_not_called()

    def test_close_after_crop_only_asks(self):
        """Un recorte sin anotaciones también es un cambio sin guardar."""
        from unittest.mock import patch

        ed, ui_editor = self._editor(dirty=True)
        ed._annotations = []
        with patch.object(ui_editor.messagebox, "askyesno", return_value=False) as ask:
            ed._close()
        ask.assert_called_once()
        ed.window.destroy.assert_not_called()

    def test_paste_from_clipboard_while_dirty_asks(self):
        from unittest.mock import patch

        ed, ui_editor = self._editor(dirty=True)
        current = ed._base_image
        with (
            patch.object(ui_editor, "get_clipboard_image", return_value=Image.new("RGBA", (5, 5))),
            patch.object(ui_editor.messagebox, "askyesno", return_value=False),
        ):
            ed._paste_clipboard()
        assert ed._base_image is current


class TestEditorOutputAndHistoryActions:
    @staticmethod
    def _editor():
        from unittest.mock import MagicMock

        from escriba.capture.editor import ImageEditorWindow

        editor = ImageEditorWindow(MagicMock())
        editor.window = MagicMock()
        editor.window.winfo_exists.return_value = True
        editor._base_image = Image.new("RGBA", (24, 16), (255, 255, 255, 255))
        editor._dirty = True
        editor._refresh_canvas = MagicMock()
        return editor

    def test_copy_exports_composed_image_and_clears_modified_state(self):
        from unittest.mock import patch

        editor = self._editor()
        with patch("escriba.capture.editor.copy_image_to_clipboard", return_value=True) as copy:
            editor._copy_to_clipboard()

        copy.assert_called_once()
        assert copy.call_args.args[0].size == (24, 16)
        assert editor._dirty is False
        editor.app.tooltip.show.assert_called_once()

    def test_save_exports_composed_image_and_clears_modified_state(self):
        from unittest.mock import patch

        editor = self._editor()
        with patch(
            "escriba.capture.editor.save_image_dialog",
            return_value="/tmp/escriba-test.png",
        ) as save:
            editor._save_file()

        save.assert_called_once()
        assert save.call_args.args[1].size == (24, 16)
        assert editor._dirty is False
        editor.app.tooltip.show.assert_called_once()

    def test_undo_and_redo_restore_image_and_annotation_history(self):
        editor = self._editor()
        editor._base_image = Image.new("RGBA", (40, 30), (0, 0, 0, 255))
        previous = Image.new("RGBA", (20, 10), (255, 255, 255, 255))
        editor._undo_stack = [(previous, [{"kind": "step", "x1": 2, "y1": 2}], 2)]
        editor._refresh_canvas = lambda: None

        editor._undo()
        assert editor._base_image.size == (20, 10)
        assert len(editor._annotations) == 1
        assert len(editor._redo_stack) == 1

        editor._redo()
        assert editor._base_image.size == (40, 30)
        assert editor._annotations == []
        assert len(editor._undo_stack) == 1

    def test_undo_back_to_saved_state_clears_modified_state(self):
        editor = self._editor()
        editor._push_undo()
        editor._base_image = Image.new("RGBA", (30, 20), (0, 0, 0, 255))

        editor._undo()

        assert editor._dirty is False

    def test_undo_after_save_marks_document_modified(self):
        from unittest.mock import patch

        editor = self._editor()
        editor._push_undo()
        editor._base_image = Image.new("RGBA", (30, 20), (0, 0, 0, 255))
        with patch("escriba.capture.editor.save_image_dialog", return_value="/tmp/saved.png"):
            editor._save_file()
        assert editor._dirty is False

        editor._undo()

        assert editor._dirty is True

    def test_redo_after_undoing_to_saved_state_marks_document_modified(self):
        editor = self._editor()
        editor._push_undo()
        editor._base_image = Image.new("RGBA", (30, 20), (0, 0, 0, 255))
        editor._undo()
        assert editor._dirty is False

        editor._redo()

        assert editor._dirty is True

    def test_clear_annotations_is_undoable(self):
        editor = self._editor()
        editor._annotations = [{"kind": "rect", "x1": 1, "y1": 1, "x2": 8, "y2": 8}]
        editor._refresh_canvas = lambda: None

        editor._clear_annotations()

        assert editor._annotations == []
        assert editor._dirty is True
        assert len(editor._undo_stack) == 1
