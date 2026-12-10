"""
Escriba — Editor de imágenes: lienzo (zoom, render y coordenadas) e interacción con el ratón
(selección, dibujo con vista previa, recorte y texto).
"""

from __future__ import annotations

import math
import tkinter as tk

import ttkbootstrap as tb
from PIL import Image, ImageTk
from ttkbootstrap.constants import BOTH, RIGHT, W, X

from escriba.capture.engine import (
    _TOOL_BY_ID,
    _norm_box,
    annotation_bbox,
    hit_test_annotation,
    move_annotation,
    render_annotated_image,
)
from escriba.core.config import tr
from escriba.ui.common import (
    _FM_ACCENT,
    _FM_BG,
    _FM_MUTED,
    _FM_SEP,
    _FM_TEXT,
    UI_FONT,
    apply_dark_style,
    center_window,
    scaled,
)


class EditorCanvasMixin:
    """Lienzo e interacción de `ImageEditorWindow` (requiere el estado definido en su `__init__`)."""

    _CANVAS_BG = "#12141a"
    _CANVAS_PAD = 28

    # ── Zoom y renderizado en lienzo ────────────────────────
    def _on_canvas_configure(self, _event=None):
        if not self._alive():
            return
        if self._resize_after_id is not None:
            try:
                self.window.after_cancel(self._resize_after_id)
            except Exception:
                pass
        self._resize_after_id = self.window.after(45, self._refresh_canvas)

    def _fit_zoom(self):
        if not self._base_image or not self._alive():
            self._zoom = 1.0
            return
        self.window.update_idletasks()
        cw = max(400, self.canvas.winfo_width() - self._CANVAS_PAD * 2)
        ch = max(300, self.canvas.winfo_height() - self._CANVAS_PAD * 2)
        iw, ih = self._base_image.size
        ratio = min(cw / max(1, iw), ch / max(1, ih), 1.0)
        self._zoom = max(0.15, round(ratio, 3))

    def _fit_and_refresh(self):
        self._fit_zoom()
        self._refresh_canvas()

    def _set_zoom(self, value: float):
        self._zoom = max(0.15, min(4.0, value))
        self._refresh_canvas()

    def _adjust_zoom(self, factor: float):
        self._set_zoom(self._zoom * factor)

    def _on_mouse_wheel(self, event, direction: int | None = None):
        if direction is None:
            direction = 1 if event.delta > 0 else -1
        delta = -direction
        if event.state & 0x0001:  # Shift = scroll horizontal
            self.canvas.xview_scroll(delta * 3, "units")
        else:
            self.canvas.yview_scroll(delta * 3, "units")

    def _on_ctrl_wheel(self, event, direction: int | None = None):
        if direction is None:
            direction = 1 if event.delta > 0 else -1
        self._adjust_zoom(1.15 if direction > 0 else 1 / 1.15)
        return "break"

    def _canvas_to_img(self, cx: float, cy: float) -> tuple[float, float]:
        return (cx - self._img_offset_x) / self._zoom, (cy - self._img_offset_y) / self._zoom

    def _img_to_canvas(self, ix: float, iy: float) -> tuple[float, float]:
        return ix * self._zoom + self._img_offset_x, iy * self._zoom + self._img_offset_y

    def _refresh_canvas(self):
        if not self._alive():
            return
        self._resize_after_id = None
        self.canvas.delete("all")
        self._preview_ids.clear()
        self._update_history_buttons()

        cw = max(400, self.canvas.winfo_width())
        ch = max(300, self.canvas.winfo_height())

        if self._base_image is None:
            self._img_offset_x = 0.0
            self._img_offset_y = 0.0
            if hasattr(self, "_zoom_var"):
                self._zoom_var.set("100%")
            cx, cy = cw // 2, ch // 2
            bw, bh = scaled(self.window, 380), scaled(self.window, 120)
            self.canvas.create_rectangle(
                cx - bw // 2, cy - bh // 2, cx + bw // 2, cy + bh // 2,
                fill=_FM_BG, outline=_FM_SEP, width=1,
            )
            self.canvas.create_text(
                cx, cy,
                text=tr("editor.empty_hint"),
                fill=_FM_MUTED,
                font=(UI_FONT, 10),
                justify="center",
            )
            self._set_status(tr("editor.status_empty"))
            return

        self._rendered_image = render_annotated_image(self._base_image, self._annotations)
        iw, ih = self._rendered_image.size
        dw = max(1, int(round(iw * self._zoom)))
        dh = max(1, int(round(ih * self._zoom)))
        display_img = (
            self._rendered_image
            if (dw == iw and dh == ih)
            else self._rendered_image.resize((dw, dh), Image.Resampling.LANCZOS)
        )

        # Centrar la imagen en el lienzo manteniendo siempre un margen mínimo
        pad = self._CANVAS_PAD
        ox = max(pad, (cw - dw) // 2)
        oy = max(pad, (ch - dh) // 2)
        self._img_offset_x = float(ox)
        self._img_offset_y = float(oy)

        # Sombra sutil y borde de 1 px para separar la captura del fondo
        self.canvas.create_rectangle(
            ox + 4, oy + 5, ox + dw + 4, oy + dh + 5,
            fill="#090b0f", outline="",
        )
        self._photo = ImageTk.PhotoImage(display_img, master=self.window)
        self._canvas_img_id = self.canvas.create_image(ox, oy, anchor="nw", image=self._photo)
        self.canvas.create_rectangle(
            ox - 1, oy - 1, ox + dw, oy + dh,
            outline=_FM_SEP, width=1,
        )
        self.canvas.configure(scrollregion=(0, 0, max(cw, dw + ox + pad), max(ch, dh + oy + pad)))

        # Dibujar marco de selección si hay una anotación seleccionada
        if self._selected_idx is not None and 0 <= self._selected_idx < len(self._annotations):
            x1, y1, x2, y2 = annotation_bbox(self._annotations[self._selected_idx])
            cx1, cy1 = self._img_to_canvas(x1, y1)
            cx2, cy2 = self._img_to_canvas(x2, y2)
            self.canvas.create_rectangle(
                cx1, cy1, cx2, cy2, outline=_FM_ACCENT, width=2, dash=(5, 3)
            )

        zoom_pct = int(round(self._zoom * 100))
        if hasattr(self, "_zoom_var"):
            self._zoom_var.set(f"{zoom_pct}%")
        tool_lbl = tr(_TOOL_BY_ID[self._tool][0]) if self._tool in _TOOL_BY_ID else self._tool
        status = tr(
            "editor.status",
            w=iw,
            h=ih,
            zoom=zoom_pct,
            tool=tool_lbl,
            count=len(self._annotations),
        )
        if self._dirty:
            status = f"{status}  ·  {tr('editor.modified')}"
        self._set_status(status)

    def _set_status(self, text: str):
        if self._alive() and hasattr(self, "_status_var"):
            self._status_var.set(text)

    # ── Interacción con ratón en el lienzo ──────────────────
    def _clear_preview(self):
        for pid in self._preview_ids:
            self.canvas.delete(pid)
        self._preview_ids.clear()

    def _on_canvas_press(self, event):
        if self._base_image is None:
            return
        cx = self.canvas.canvasx(event.x)
        cy = self.canvas.canvasy(event.y)
        ix, iy = self._canvas_to_img(cx, cy)

        if self._tool == "select":
            found = None
            for idx in range(len(self._annotations) - 1, -1, -1):
                if hit_test_annotation(self._annotations[idx], ix, iy, tolerance=10 / self._zoom):
                    found = idx
                    break
            self._selected_idx = found
            self._drag_start = (ix, iy) if found is not None else None
            self._drag_last = self._drag_start
            self._drag_moved = False
            self._refresh_canvas()
            return

        if self._tool == "step":
            self._push_undo()
            self._annotations.append({
                "kind": "step",
                "x1": ix,
                "y1": iy,
                "color": self._color,
                "width": self._stroke_width,
                "font_size": self._font_size,
                "text": str(self._step_counter),
            })
            self._step_counter += 1
            self._refresh_canvas()
            return

        if self._tool == "text":
            self._prompt_text_annotation(ix, iy)
            return

        self._drag_start = (ix, iy)
        self._drag_last = (ix, iy)
        if self._tool == "freehand":
            self._freehand_pts = [(ix, iy)]

    def _on_canvas_drag(self, event):
        if self._base_image is None or self._drag_start is None:
            return
        cx = self.canvas.canvasx(event.x)
        cy = self.canvas.canvasy(event.y)
        ix, iy = self._canvas_to_img(cx, cy)

        if self._tool == "select" and self._selected_idx is not None and self._drag_last is not None:
            dx = ix - self._drag_last[0]
            dy = iy - self._drag_last[1]
            if not getattr(self, "_drag_moved", False):
                self._push_undo()
                self._drag_moved = True
            move_annotation(self._annotations[self._selected_idx], dx, dy)
            self._drag_last = (ix, iy)
            self._refresh_canvas()
            return

        x1, y1 = self._drag_start
        if event.state & 0x0001:
            ix, iy = self._constrain(x1, y1, ix, iy)
        cx1, cy1 = self._img_to_canvas(x1, y1)
        cx2, cy2 = self._img_to_canvas(ix, iy)
        lw = max(1, int(round(self._stroke_width * self._zoom)))

        if self._tool == "freehand":
            prev = self._freehand_pts[-1]
            px, py = self._img_to_canvas(prev[0], prev[1])
            pid = self.canvas.create_line(
                px, py, cx2, cy2, fill=self._color, width=lw, capstyle="round", smooth=True
            )
            self._preview_ids.append(pid)
            self._freehand_pts.append((ix, iy))
            return

        self._clear_preview()
        if self._tool == "arrow":
            pid = self.canvas.create_line(
                cx1, cy1, cx2, cy2, fill=self._color, width=lw, arrow="last",
                arrowshape=(max(12, lw * 3), max(14, lw * 3.5), max(5, lw * 1.4)),
            )
            self._preview_ids.append(pid)
        elif self._tool == "line":
            pid = self.canvas.create_line(cx1, cy1, cx2, cy2, fill=self._color, width=lw)
            self._preview_ids.append(pid)
        elif self._tool == "rect":
            pid = self.canvas.create_rectangle(cx1, cy1, cx2, cy2, outline=self._color, width=lw)
            self._preview_ids.append(pid)
        elif self._tool == "ellipse":
            pid = self.canvas.create_oval(cx1, cy1, cx2, cy2, outline=self._color, width=lw)
            self._preview_ids.append(pid)
        elif self._tool == "highlight":
            pid = self.canvas.create_rectangle(
                cx1, cy1, cx2, cy2, outline=self._color, width=2, stipple="gray25", fill=self._color
            )
            self._preview_ids.append(pid)
        elif self._tool == "blur":
            pid = self.canvas.create_rectangle(
                cx1, cy1, cx2, cy2, outline=_FM_TEXT, width=2, dash=(4, 3), stipple="gray50", fill="#111827"
            )
            self._preview_ids.append(pid)
        elif self._tool == "crop":
            pid = self.canvas.create_rectangle(
                cx1, cy1, cx2, cy2, outline=_FM_ACCENT, width=2, dash=(6, 3)
            )
            self._preview_ids.append(pid)

    def _constrain(self, x1: float, y1: float, x2: float, y2: float) -> tuple[float, float]:
        """Con Shift: líneas/flechas a múltiplos de 45° y formas con proporción 1:1."""
        dx, dy = x2 - x1, y2 - y1
        if self._tool in ("line", "arrow"):
            length = math.hypot(dx, dy)
            ang = round(math.atan2(dy, dx) / (math.pi / 4)) * (math.pi / 4)
            return x1 + length * math.cos(ang), y1 + length * math.sin(ang)
        side = max(abs(dx), abs(dy))
        return x1 + (side if dx >= 0 else -side), y1 + (side if dy >= 0 else -side)

    def _on_canvas_release(self, event):
        if self._base_image is None or self._drag_start is None:
            return
        cx = self.canvas.canvasx(event.x)
        cy = self.canvas.canvasy(event.y)
        ix, iy = self._canvas_to_img(cx, cy)
        x1, y1 = self._drag_start
        self._drag_start = None
        self._drag_last = None
        self._clear_preview()
        if event.state & 0x0001 and self._tool not in ("select", "freehand", "crop"):
            ix, iy = self._constrain(x1, y1, ix, iy)

        if self._tool == "select":
            return

        if self._tool == "freehand":
            if len(self._freehand_pts) >= 2:
                self._push_undo()
                self._annotations.append({
                    "kind": "freehand",
                    "points": list(self._freehand_pts),
                    "color": self._color,
                    "width": self._stroke_width,
                })
            self._freehand_pts = []
            self._refresh_canvas()
            return

        if self._tool == "crop":
            iw, ih = self._base_image.size
            left, top, right, bottom = _norm_box(x1, y1, ix, iy)
            left = max(0, min(left, iw))
            right = max(0, min(right, iw))
            top = max(0, min(top, ih))
            bottom = max(0, min(bottom, ih))
            if right - left >= 8 and bottom - top >= 8:
                self._push_undo()
                composed = render_annotated_image(self._base_image, self._annotations)
                self._base_image = composed.crop((left, top, right, bottom))
                self._annotations.clear()
                self._selected_idx = None
                self._fit_zoom()
                self._refresh_canvas()
                self._set_status(
                    tr("editor.cropped_ok", w=self._base_image.width, h=self._base_image.height)
                )
            return

        if math.hypot(ix - x1, iy - y1) < 4:
            return

        self._push_undo()
        self._annotations.append({
            "kind": self._tool,
            "x1": x1,
            "y1": y1,
            "x2": ix,
            "y2": iy,
            "color": self._color,
            "width": self._stroke_width,
        })
        self._refresh_canvas()

    def _prompt_text_annotation(self, ix: float, iy: float):
        """Pequeño diálogo modal para introducir el texto de la anotación."""
        dlg = tb.Toplevel(self.window)
        dlg.title(tr("editor.text_prompt_title"))
        dlg.resizable(False, False)
        dlg.attributes("-topmost", True)
        apply_dark_style(dlg)
        center_window(dlg, 380, 190)

        frame = tk.Frame(dlg, bg=_FM_BG, padx=16, pady=14)
        frame.pack(fill=BOTH, expand=True)

        tk.Label(
            frame, text=tr("editor.text_prompt_label"), font=(UI_FONT, 9, "bold"),
            bg=_FM_BG, fg=_FM_TEXT,
        ).pack(anchor=W, pady=(0, 6))

        txt_var = tk.StringVar()
        entry = tb.Entry(frame, textvariable=txt_var, style="Escriba.TEntry", font=(UI_FONT, 10))
        entry.pack(fill=X, ipady=4, pady=(0, 8))

        bg_var = tk.BooleanVar(value=True)
        tb.Checkbutton(
            frame, text=tr("editor.text_bg_check"), variable=bg_var, bootstyle="warning"
        ).pack(anchor=W, pady=(0, 12))

        def _accept(_e=None):
            val = txt_var.get().strip()
            dlg.destroy()
            if val:
                self._push_undo()
                self._annotations.append({
                    "kind": "text",
                    "x1": ix,
                    "y1": iy,
                    "text": val,
                    "color": self._color,
                    "font_size": self._font_size,
                    "fill_bg": bool(bg_var.get()),
                })
                self._refresh_canvas()

        btns = tk.Frame(frame, bg=_FM_BG)
        btns.pack(fill=X)
        tb.Button(btns, text=tr("common.cancel"), style="Escriba.TButton",
                  command=dlg.destroy).pack(side=RIGHT, padx=(6, 0))
        tb.Button(btns, text=tr("common.accept"), bootstyle="warning",
                  command=_accept).pack(side=RIGHT)

        entry.bind("<Return>", _accept)
        dlg.bind("<Escape>", lambda e: dlg.destroy())
        dlg.transient(self.window)
        dlg.grab_set()
        entry.focus_set()
