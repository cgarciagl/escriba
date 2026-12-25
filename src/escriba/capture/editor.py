"""
Escriba — Editor de anotaciones de imágenes estilo Greenshot.

Permite anotar capturas de pantalla, imágenes del portapapeles o archivos locales
con flechas, recuadros, elipses, líneas, resaltador, texto, pasos numerados,
difuminado/pixelado, lápiz y recorte, con deshacer/rehacer y zoom.

Este módulo contiene el estado, el ciclo de vida, deshacer/rehacer y las acciones de
archivo/portapapeles; la UI está en `editor_toolbar.py` y el lienzo en `editor_canvas.py`.
"""

from __future__ import annotations

import copy
import os
import tkinter as tk
from tkinter import filedialog, messagebox
from typing import TYPE_CHECKING

from PIL import Image, ImageTk

from escriba.capture.engine import (
    EDITOR_COLORS,
    render_annotated_image,
)
from escriba.capture.editor_canvas import EditorCanvasMixin
from escriba.capture.editor_toolbar import EditorToolbarMixin
from escriba.core.config import tr
from escriba.core.log import log_exception
from escriba.plataforma import copy_image_to_clipboard, get_clipboard_image
from escriba.capture.overlay import ScreenCaptureOverlay, save_image_dialog

if TYPE_CHECKING:
    from escriba.app import EscribaApp


# ─────────────────────────────────────────────────────────────
# Editor de imágenes (estilo Greenshot)
# ─────────────────────────────────────────────────────────────
class ImageEditorWindow(EditorToolbarMixin, EditorCanvasMixin):
    """Editor vectorial de capturas e imágenes del portapapeles o disco.

    La construcción de la ventana y los controles vive en `EditorToolbarMixin`
    (`editor_toolbar.py`) y el lienzo e interacción con el ratón en `EditorCanvasMixin`
    (`editor_canvas.py`); aquí quedan el estado, el ciclo de vida, deshacer/rehacer
    y las acciones de archivo y portapapeles.
    """

    WIDTH, HEIGHT = 1080, 740

    def __init__(self, app: EscribaApp):
        self.app = app
        self.window: tk.Toplevel | None = None
        self._base_image: Image.Image | None = None
        self._rendered_image: Image.Image | None = None
        self._photo = None
        self._canvas_img_id = None
        self._img_offset_x = 0.0
        self._img_offset_y = 0.0
        self._resize_after_id = None

        self._annotations: list[dict] = []
        self._undo_stack: list[tuple[Image.Image | None, list[dict], int]] = []
        self._redo_stack: list[tuple[Image.Image | None, list[dict], int]] = []
        self._selected_idx: int | None = None
        self._step_counter = 1
        self._dirty = False
        self._state_id = 0
        self._saved_state_id = 0
        self._next_state_id = 1
        self._undo_state_ids: list[int] = []
        self._redo_state_ids: list[int] = []

        self._tool = "arrow"
        self._color = EDITOR_COLORS[0]
        self._stroke_width = 4
        self._font_size = 22
        self._zoom = 1.0

        self._drag_start: tuple[float, float] | None = None
        self._drag_last: tuple[float, float] | None = None
        self._freehand_pts: list[tuple[float, float]] = []
        self._preview_ids: list[int] = []
        self._icon_cache: dict[tuple, ImageTk.PhotoImage] = {}
        self._tool_buttons: dict[str, dict] = {}
        self._tool_panel_canvas: tk.Canvas | None = None
        self._tool_panel_scrollbar = None
        self._color_buttons: dict[str, tk.Label] = {}
        self._stroke_buttons: dict[int, dict] = {}
        self._history_buttons: dict[str, dict] = {}
        self._hovered_tool: str | None = None

    def _alive(self) -> bool:
        return bool(self.window and self.window.winfo_exists())

    def show(self, image: Image.Image | None = None):
        if not self._alive():
            # Ventana nueva: no arrastrar la imagen de la sesión anterior
            self._base_image = None
            self._rendered_image = None
            self._annotations = []
            self._undo_stack.clear()
            self._redo_stack.clear()
            self._selected_idx = None
            self._step_counter = 1
            self._dirty = False
            self._state_id = 0
            self._saved_state_id = 0
            self._next_state_id = 1
            self._undo_state_ids.clear()
            self._redo_state_ids.clear()
            self._icon_cache.clear()
            self._build_window()
        else:
            self.window.deiconify()
            self.window.lift()
            self.window.focus_force()
            if image is not None and not self._confirm_discard(replace=True):
                return  # se conserva el trabajo actual (la captura sigue en el portapapeles)

        if image is not None:
            self.load_image(image)
        elif self._base_image is None:
            self._refresh_canvas()

    def load_image(self, image: Image.Image, status_msg: str | None = None):
        self._base_image = image.convert("RGBA").copy()
        self._annotations = []
        self._undo_stack.clear()
        self._redo_stack.clear()
        self._selected_idx = None
        self._step_counter = 1
        self._dirty = False
        self._state_id = self._next_state_id
        self._next_state_id += 1
        self._saved_state_id = self._state_id
        self._undo_state_ids.clear()
        self._redo_state_ids.clear()
        self._fit_zoom()
        self._refresh_canvas()
        if status_msg:
            self._set_status(status_msg)

    # ── Undo / Redo ─────────────────────────────────────────
    def _push_undo(self):
        snap_img = self._base_image.copy() if self._base_image is not None else None
        self._undo_stack.append((snap_img, copy.deepcopy(self._annotations), self._step_counter))
        self._undo_state_ids.append(self._state_id)
        if len(self._undo_stack) > 40:
            self._undo_stack.pop(0)
            if self._undo_state_ids:
                self._undo_state_ids.pop(0)
        self._redo_stack.clear()
        self._redo_state_ids.clear()
        self._state_id = self._next_state_id
        self._next_state_id += 1
        self._dirty = self._state_id != self._saved_state_id

    def _undo(self):
        if not self._undo_stack:
            return
        cur_img = self._base_image.copy() if self._base_image is not None else None
        self._redo_stack.append((cur_img, copy.deepcopy(self._annotations), self._step_counter))
        self._redo_state_ids.append(self._state_id)
        self._base_image, self._annotations, self._step_counter = self._undo_stack.pop()
        self._state_id = (
            self._undo_state_ids.pop()
            if self._undo_state_ids
            else self._next_state_id
        )
        if not self._undo_state_ids and self._state_id == self._next_state_id:
            self._next_state_id += 1
        self._dirty = self._state_id != self._saved_state_id
        self._selected_idx = None
        self._refresh_canvas()

    def _redo(self):
        if not self._redo_stack:
            return
        cur_img = self._base_image.copy() if self._base_image is not None else None
        self._undo_stack.append((cur_img, copy.deepcopy(self._annotations), self._step_counter))
        self._undo_state_ids.append(self._state_id)
        self._base_image, self._annotations, self._step_counter = self._redo_stack.pop()
        self._state_id = (
            self._redo_state_ids.pop()
            if self._redo_state_ids
            else self._next_state_id
        )
        if not self._redo_state_ids and self._state_id == self._next_state_id:
            self._next_state_id += 1
        self._dirty = self._state_id != self._saved_state_id
        self._selected_idx = None
        self._refresh_canvas()

    def _clear_annotations(self):
        if not self._annotations:
            return
        self._push_undo()
        self._annotations.clear()
        self._selected_idx = None
        self._step_counter = 1
        self._refresh_canvas()

    def _delete_selected(self):
        if self._selected_idx is None or not (0 <= self._selected_idx < len(self._annotations)):
            return
        self._push_undo()
        self._annotations.pop(self._selected_idx)
        self._selected_idx = None
        self._refresh_canvas()

    def _on_escape(self, _event=None):
        if self._selected_idx is not None:
            self._selected_idx = None
            self._refresh_canvas()
        else:
            self._close()

    def _confirm_discard(self, replace: bool = False) -> bool:
        """Pregunta antes de perder cambios sin copiar ni guardar (anotaciones o recortes)."""
        if not (self._alive() and self._dirty):
            return True
        return messagebox.askyesno(
            tr("editor.discard_title"),
            tr("editor.replace_msg" if replace else "editor.discard_msg"),
            parent=self.window,
        )

    # ── Acciones de archivo y portapapeles ──────────────────
    def _open_file(self):
        if not self._confirm_discard(replace=True):
            return
        path = filedialog.askopenfilename(
            parent=self.window,
            title=tr("capture.open_title"),
            filetypes=[
                (tr("capture.img_files"), "*.png *.jpg *.jpeg *.bmp *.webp *.gif"),
                (tr("config.all_files"), "*.*"),
            ],
        )
        if not path:
            return
        try:
            with Image.open(path) as opened:
                img = opened.convert("RGBA")
            self.load_image(
                img,
                status_msg=tr(
                    "capture.loaded_file", file=os.path.basename(path), w=img.width, h=img.height
                ),
            )
        except Exception as exc:
            log_exception()
            self._set_status(tr("capture.open_error", error=exc))

    def _paste_clipboard(self):
        clip = get_clipboard_image()
        if clip is None:
            self._set_status(tr("capture.no_clipboard_img"))
            return
        if not self._confirm_discard(replace=True):
            return
        self.load_image(
            clip,
            status_msg=tr("capture.loaded_clipboard", w=clip.width, h=clip.height),
        )

    def _capture_new(self):
        """Oculta momentáneamente el editor, captura una región y la carga aquí."""
        if not self._alive() or not self._confirm_discard(replace=True):
            return
        self.window.withdraw()

        def _launch():
            def _on_done(img, _x, _y):
                copy_image_to_clipboard(img)
                if self._alive():  # ya se confirmó el descarte antes de capturar
                    self.window.deiconify()
                    self.window.lift()
                    self.window.focus_force()
                    self.load_image(img)
                else:
                    self.show(img)

            def _on_err(msg):
                if self._alive():
                    self.window.deiconify()
                self.app.tooltip.show(tr("capture.error", error=msg), "danger", 5000)

            def _on_cancel():
                if self._alive():
                    self.window.deiconify()

            overlay = ScreenCaptureOverlay(
                self.app.root, _on_done, on_error=_on_err, on_cancel=_on_cancel
            )
            overlay.start()

        self.app.root.after(220, _launch)

    def _copy_to_clipboard(self):
        if self._base_image is None:
            return
        composed = render_annotated_image(self._base_image, self._annotations)
        if copy_image_to_clipboard(composed):
            self._saved_state_id = self._state_id
            self._dirty = False
            self._set_status(tr("editor.copied_ok"))
            self.app.tooltip.show(tr("editor.copied_ok"), "success", 2500)
        else:
            self._set_status(tr("editor.copy_error"))

    def _save_file(self):
        if self._base_image is None:
            return
        composed = render_annotated_image(self._base_image, self._annotations)
        try:
            saved = save_image_dialog(self.window, composed)
            if saved:
                self._saved_state_id = self._state_id
                self._dirty = False
                msg = tr("capture.saved", file=os.path.basename(saved))
                self._set_status(msg)
                self.app.tooltip.show(msg, "success", 3000)
        except Exception as exc:
            log_exception()
            self._set_status(tr("capture.save_error", error=exc))

    def _close(self):
        if not self._confirm_discard():
            return
        if self._alive():
            self.window.destroy()
        self.window = None
