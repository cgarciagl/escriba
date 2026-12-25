"""
Escriba — Captura de pantalla (Alt+ImprPant) y barra flotante rápida.

Incluye:
- save_image_dialog(): diálogo para guardar imágenes (PNG/JPEG/WebP/BMP).
- ScreenCaptureOverlay: selector de región multi-monitor con pantalla congelada.
- CaptureQuickBar: barra flotante rápida tras capturar (Editar / Guardar / Texto / Preguntar / Fijar).

El motor gráfico puro vive en `escriba.capture.engine` (re-exportado aquí por compatibilidad)
y el editor de anotaciones completo vive en `escriba.capture.editor`.
"""

from __future__ import annotations

import datetime
import os
import tkinter as tk
from tkinter import filedialog
from typing import TYPE_CHECKING

import ttkbootstrap as tb
from PIL import Image, ImageEnhance, ImageTk
from ttkbootstrap.constants import BOTH, LEFT

from escriba.capture.engine import (  # noqa: F401
    EDITOR_COLORS,
    FONT_SIZES,
    STROKE_WIDTHS,
    _TOOL_BY_ID,
    _TOOL_GROUPS,
    _TOOLS,
    _contrast_fg,
    _draw_arrow,
    _hex_to_rgb,
    _load_font,
    _norm_box,
    _render_color_swatch,
    _render_editor_icon,
    _render_stroke_dot,
    annotation_bbox,
    hit_test_annotation,
    move_annotation,
    render_annotated_image,
)
from escriba.core.config import tr
from escriba.core.log import log_exception
from escriba.plataforma import capture_screen, clamp_to_area, monitor_workarea
from escriba.ui.common import (
    _FM_ACCENT,
    _FM_ACCENT_FG,
    _FM_BG,
    _FM_BORDER,
    _FM_SUCCESS,
    _FM_TEXT,
    MONO_FONT,
    UI_FONT,
    apply_dark_style,
)

if TYPE_CHECKING:
    from escriba.app import EscribaApp


def save_image_dialog(parent, image: Image.Image) -> str | None:
    """Abre el diálogo para guardar la imagen como PNG o JPEG y devuelve la ruta o None."""
    stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    path = filedialog.asksaveasfilename(
        parent=parent,
        title=tr("capture.save_title"),
        defaultextension=".png",
        initialfile=f"escriba_{stamp}.png",
        filetypes=[
            ("PNG", "*.png"),
            ("JPEG", "*.jpg *.jpeg"),
            ("WebP", "*.webp"),
            ("BMP", "*.bmp"),
        ],
    )
    if not path:
        return None
    ext = os.path.splitext(path)[1].lower()
    if ext in (".jpg", ".jpeg", ".bmp"):
        image.convert("RGB").save(path, quality=95)
    else:
        image.save(path)
    return path


# ─────────────────────────────────────────────────────────────
# Overlay de captura de región (multi-monitor, pantalla congelada)
# ─────────────────────────────────────────────────────────────
class ScreenCaptureOverlay:
    """Ventana fullscreen sin bordes para recortar una región de la pantalla."""

    def __init__(self, root: tk.Tk, on_captured, on_error=None, on_cancel=None):
        self.root = root
        self.on_captured = on_captured
        self.on_error = on_error
        self.on_cancel = on_cancel
        self.window: tk.Toplevel | None = None
        self._full_img: Image.Image | None = None
        self._dim_photo = None
        self._crop_photo = None
        self._origin_x = 0
        self._origin_y = 0
        self._start: tuple[int, int] | None = None
        self._cur: tuple[int, int] | None = None
        self._rect_id = None
        self._crop_id = None
        self._badge_bg = None
        self._badge_txt = None
        self._guide_h = None
        self._guide_v = None

    def start(self):
        if self.window and self.window.winfo_exists():
            return
        try:
            self._full_img, self._origin_x, self._origin_y = capture_screen()
        except Exception as exc:
            log_exception()
            if self.on_error:
                self.on_error(str(exc))
            return

        w, h = self._full_img.size
        dimmed = ImageEnhance.Brightness(self._full_img.convert("RGB")).enhance(0.42)

        win = tk.Toplevel(self.root)
        self.window = win
        win.overrideredirect(True)
        win.attributes("-topmost", True)
        win.geometry(f"{w}x{h}+{self._origin_x}+{self._origin_y}")
        win.configure(bg="#000000", cursor="crosshair")

        self.canvas = tk.Canvas(
            win, width=w, height=h, highlightthickness=0, bd=0, bg="#000000", cursor="crosshair"
        )
        self.canvas.pack(fill=BOTH, expand=True)

        self._dim_photo = ImageTk.PhotoImage(dimmed, master=win)
        self.canvas.create_image(0, 0, anchor="nw", image=self._dim_photo)

        # Guías de mira suaves
        self._guide_h = self.canvas.create_line(0, -10, w, -10, fill="#ffffff", dash=(4, 4), width=1)
        self._guide_v = self.canvas.create_line(-10, 0, -10, h, fill="#ffffff", dash=(4, 4), width=1)

        # Aviso superior centrado en el monitor principal
        hint_x = max(240, (-self._origin_x) + self.root.winfo_screenwidth() // 2)
        hint_y = max(28, (-self._origin_y) + 28)
        hint_text = tr("capture.overlay_hint")
        txt_id = self.canvas.create_text(
            hint_x, hint_y, text=hint_text, fill=_FM_TEXT, font=(UI_FONT, 10, "bold")
        )
        tbbox = self.canvas.bbox(txt_id)
        if tbbox:
            bg_id = self.canvas.create_rectangle(
                tbbox[0] - 14, tbbox[1] - 7, tbbox[2] + 14, tbbox[3] + 7,
                fill=_FM_BG, outline=_FM_BORDER, width=1,
            )
            self.canvas.tag_lower(bg_id, txt_id)

        self.canvas.bind("<Motion>", self._on_motion)
        self.canvas.bind("<ButtonPress-1>", self._on_press)
        self.canvas.bind("<B1-Motion>", self._on_drag)
        self.canvas.bind("<ButtonRelease-1>", self._on_release)
        self.canvas.bind("<ButtonPress-3>", lambda e: self.cancel())
        win.bind("<Escape>", lambda e: self.cancel())
        win.bind("<Return>", self._capture_full)

        win.focus_force()
        win.grab_set()

    def _on_motion(self, event):
        if not self._full_img:
            return
        w, h = self._full_img.size
        self.canvas.coords(self._guide_h, 0, event.y, w, event.y)
        self.canvas.coords(self._guide_v, event.x, 0, event.x, h)

    def _on_press(self, event):
        self._start = (event.x, event.y)
        self._cur = (event.x, event.y)
        self.canvas.coords(self._guide_h, 0, -10, 0, -10)
        self.canvas.coords(self._guide_v, -10, 0, -10, 0)

    def _on_drag(self, event):
        if not self._start or not self._full_img:
            return
        x1, y1 = self._start
        x2, y2 = event.x, event.y
        # Shift bloquea relación 1:1
        if event.state & 0x0001:
            side = max(abs(x2 - x1), abs(y2 - y1))
            x2 = x1 + (side if x2 >= x1 else -side)
            y2 = y1 + (side if y2 >= y1 else -side)
        self._cur = (x2, y2)

        w, h = self._full_img.size
        left = max(0, min(x1, x2))
        top = max(0, min(y1, y2))
        right = min(w, max(x1, x2))
        bottom = min(h, max(y1, y2))

        if right - left >= 2 and bottom - top >= 2:
            crop = self._full_img.crop((left, top, right, bottom))
            self._crop_photo = ImageTk.PhotoImage(crop, master=self.window)
            if self._crop_id is None:
                self._crop_id = self.canvas.create_image(left, top, anchor="nw", image=self._crop_photo)
            else:
                self.canvas.coords(self._crop_id, left, top)
                self.canvas.itemconfigure(self._crop_id, image=self._crop_photo)

        if self._rect_id is None:
            self._rect_id = self.canvas.create_rectangle(
                left, top, right, bottom, outline=_FM_ACCENT, width=2
            )
        else:
            self.canvas.coords(self._rect_id, left, top, right, bottom)
        self.canvas.tag_raise(self._rect_id)

        # Insignia de dimensiones en vivo
        label = f"{right - left} × {bottom - top} px"
        by = top - 20 if top > 32 else bottom + 16
        bx = left + 52
        if self._badge_txt is None:
            self._badge_txt = self.canvas.create_text(
                bx, by, text=label, fill=_FM_ACCENT_FG, font=(MONO_FONT, 9, "bold")
            )
            bb = self.canvas.bbox(self._badge_txt)
            self._badge_bg = self.canvas.create_rectangle(
                bb[0] - 8, bb[1] - 3, bb[2] + 8, bb[3] + 3,
                fill=_FM_ACCENT, outline="",
            )
            self.canvas.tag_lower(self._badge_bg, self._badge_txt)
        else:
            self.canvas.coords(self._badge_txt, bx, by)
            self.canvas.itemconfigure(self._badge_txt, text=label)
            bb = self.canvas.bbox(self._badge_txt)
            if bb:
                self.canvas.coords(self._badge_bg, bb[0] - 8, bb[1] - 3, bb[2] + 8, bb[3] + 3)
            self.canvas.tag_raise(self._badge_bg)
            self.canvas.tag_raise(self._badge_txt)

    def _on_release(self, event):
        if not self._start or not self._full_img:
            self.close()
            return
        x1, y1 = self._start
        x2, y2 = self._cur or (event.x, event.y)
        w, h = self._full_img.size
        left = max(0, min(x1, x2))
        top = max(0, min(y1, y2))
        right = min(w, max(x1, x2))
        bottom = min(h, max(y1, y2))

        full = self._full_img
        ox, oy = self._origin_x, self._origin_y
        self.close()

        if right - left < 4 or bottom - top < 4:
            if self.on_cancel:
                self.on_cancel()
            return
        cropped = full.crop((left, top, right, bottom))
        if self.on_captured:
            self.on_captured(cropped, ox + right, oy + bottom)

    def _capture_full(self, _event=None):
        if not self._full_img:
            self.close()
            return
        full = self._full_img.copy()
        ox, oy = self._origin_x, self._origin_y
        self.close()
        if self.on_captured:
            self.on_captured(full, ox + full.width // 2, oy + full.height // 2)

    def cancel(self):
        self.close()
        if self.on_cancel:
            self.on_cancel()

    def close(self):
        if self.window and self.window.winfo_exists():
            try:
                self.window.grab_release()
                self.window.destroy()
            except Exception:
                pass
        self.window = None
        self._full_img = None
        self._dim_photo = None
        self._crop_photo = None


# ─────────────────────────────────────────────────────────────
# Barra rápida post-captura (estilo menú dinámico de Greenshot)
# ─────────────────────────────────────────────────────────────
class CaptureQuickBar:
    """Pequeña barra flotante tras capturar: Copiado + Editar / Guardar."""

    def __init__(self, app: EscribaApp):
        self.app = app
        self.window: tk.Toplevel | None = None
        self._image: Image.Image | None = None
        self._auto_close_id = None

    def show(self, image: Image.Image, anchor_x: int, anchor_y: int):
        self.hide()
        self._image = image

        win = tk.Toplevel(self.app.root)
        self.window = win
        win.overrideredirect(True)
        win.attributes("-topmost", True)
        apply_dark_style(win)

        outer = tk.Frame(win, bg=_FM_BORDER, padx=1, pady=1)
        outer.pack(fill=BOTH, expand=True)
        body = tk.Frame(outer, bg=_FM_BG, padx=10, pady=8)
        body.pack(fill=BOTH, expand=True)

        w, h = image.size
        tk.Label(
            body,
            text=f"✓ {tr('capture.quick_copied', w=w, h=h)}",
            font=(UI_FONT, 9, "bold"),
            bg=_FM_BG,
            fg=_FM_SUCCESS,
        ).pack(side=LEFT, padx=(0, 10))

        tb.Button(
            body, text=tr("capture.quick_edit"), bootstyle="warning",
            command=self._edit,
        ).pack(side=LEFT, padx=(0, 6), ipady=2)

        tb.Button(
            body, text=tr("capture.quick_save"), style="Escriba.TButton",
            command=self._save,
        ).pack(side=LEFT, padx=(0, 6), ipady=2)

        for key, cmd in (
            ("capture.quick_ocr", self._ocr),
            ("capture.quick_ask", self._ask),
            ("capture.quick_pin", self._pin),
        ):
            tb.Button(body, text=tr(key), style="Escriba.TButton", command=cmd).pack(
                side=LEFT, padx=(0, 6), ipady=2,
            )

        tb.Button(
            body, text=tr("capture.quick_close"), style="Escriba.TButton",
            command=self.hide,
        ).pack(side=LEFT, ipady=2)

        win.update_idletasks()
        bw = win.winfo_reqwidth()
        bh = win.winfo_reqheight()
        area = monitor_workarea(anchor_x, anchor_y)
        if area:
            x, y = clamp_to_area(anchor_x - bw, anchor_y + 10, bw, bh, area)
        else:
            sw, sh = win.winfo_screenwidth(), win.winfo_screenheight()
            x, y = clamp_to_area(anchor_x - bw, anchor_y + 10, bw, bh, (0, 0, sw, sh))
        win.geometry(f"+{x}+{y}")

        win.bind("<Escape>", lambda e: self.hide())
        win.bind("<Return>", lambda e: self._edit())
        win.bind("e", lambda e: self._edit())
        win.bind("E", lambda e: self._edit())
        win.bind("s", lambda e: self._save())
        win.bind("S", lambda e: self._save())
        for keys, handler in (("tT", self._ocr), ("aA", self._ask), ("pP", self._pin)):
            for k in keys:
                win.bind(k, lambda e, h=handler: h())
        win.focus_force()

        self._auto_close_id = win.after(9000, self.hide)

    def _edit(self):
        img = self._image
        self.hide()
        if img is not None:
            self.app.open_image_editor(img)

    def _take_image(self):
        img = self._image
        self.hide()
        return img

    def _ocr(self):
        img = self._take_image()
        if img is not None:
            self.app.extract_text_from_image(img)

    def _ask(self):
        img = self._take_image()
        if img is not None:
            self.app.ask_about_image(img)

    def _pin(self):
        img = self._take_image()
        if img is not None:
            self.app.pin_image(img)

    def _save(self):
        img = self._image
        self.hide()
        if img is None:
            return
        try:
            saved = save_image_dialog(self.app.root, img)
            if saved:
                self.app.tooltip.show(
                    tr("capture.saved", file=os.path.basename(saved)), "success", 3500
                )
        except Exception as exc:
            log_exception()
            self.app.tooltip.show(tr("capture.save_error", error=exc), "danger", 5000)

    def hide(self):
        if self.window and self.window.winfo_exists():
            if self._auto_close_id:
                try:
                    self.window.after_cancel(self._auto_close_id)
                except Exception:
                    pass
            try:
                self.window.destroy()
            except Exception:
                pass
        self.window = None
        self._auto_close_id = None


