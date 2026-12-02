"""
Escriba — Captura de pantalla (ImprPant) y editor de anotaciones estilo Greenshot.

Incluye:
- render_annotated_image(): motor vectorial puro sobre PIL (alta resolución y testeable).
- ScreenCaptureOverlay: selector de región multi-monitor con pantalla congelada.
- CaptureQuickBar: barra flotante rápida tras capturar (Copiar / Editar / Guardar).
- ImageEditorWindow: editor de imágenes con flechas, recuadros, elipses, líneas,
  resaltador, texto, pasos numerados, difuminado/pixelado, lápiz y recorte.
"""

from __future__ import annotations

import copy
import datetime
import math
import os
import tkinter as tk
from tkinter import colorchooser, filedialog, messagebox
from typing import TYPE_CHECKING

import ttkbootstrap as tb
from PIL import Image, ImageDraw, ImageEnhance, ImageFont, ImageTk
from ttkbootstrap.constants import BOTH, BOTTOM, LEFT, RIGHT, TOP, W, X, Y

from config import tr
from constants import APP_NAME
from plataforma import (
    IS_MAC,
    capture_screen,
    clamp_to_area,
    copy_image_to_clipboard,
    get_clipboard_image,
    monitor_workarea,
    tk_shortcut,
)
from ui_common import (
    _FM_ACCENT,
    _FM_ACCENT_FG,
    _FM_BADGE,
    _FM_BG,
    _FM_BORDER,
    _FM_CARD,
    _FM_HOVER,
    _FM_MUTED,
    _FM_SEP,
    _FM_SUCCESS,
    _FM_TEXT,
    MONO_FONT,
    UI_FONT,
    apply_dark_style,
    center_window,
    scaled,
)

if TYPE_CHECKING:
    from escriba import EscribaApp


# ─────────────────────────────────────────────────────────────
# Constantes visuales del editor
# ─────────────────────────────────────────────────────────────
EDITOR_COLORS = [
    "#ef4444",  # rojo vibrante
    "#ff5c16",  # naranja Escriba
    "#facc15",  # amarillo resaltador
    "#22c55e",  # verde
    "#38bdf8",  # azul/cian
    "#a855f7",  # morado
    "#ffffff",  # blanco
    "#111827",  # negro
]
STROKE_WIDTHS = [2, 4, 6, 10]
FONT_SIZES = [16, 22, 30, 42]

_TOOLS = [
    ("select", "editor.tool_select", "v"),
    ("arrow", "editor.tool_arrow", "a"),
    ("rect", "editor.tool_rect", "r"),
    ("ellipse", "editor.tool_ellipse", "e"),
    ("line", "editor.tool_line", "l"),
    ("highlight", "editor.tool_highlight", "h"),
    ("text", "editor.tool_text", "t"),
    ("step", "editor.tool_step", "n"),
    ("blur", "editor.tool_blur", "b"),
    ("freehand", "editor.tool_freehand", "p"),
    ("crop", "editor.tool_crop", "c"),
]


# ─────────────────────────────────────────────────────────────
# Motor de renderizado vectorial (PIL puro, sin Tk)
# ─────────────────────────────────────────────────────────────
def _hex_to_rgb(color: str) -> tuple[int, int, int]:
    raw = (color or "#ef4444").strip().lstrip("#")
    if len(raw) == 3:
        raw = "".join(c * 2 for c in raw)
    if len(raw) != 6:
        return (239, 68, 68)
    try:
        return (int(raw[0:2], 16), int(raw[2:4], 16), int(raw[4:6], 16))
    except ValueError:
        return (239, 68, 68)


def _contrast_fg(color: str) -> tuple[int, int, int, int]:
    """Devuelve texto blanco o negro según la luminancia del fondo."""
    r, g, b = _hex_to_rgb(color)
    lum = 0.299 * r + 0.587 * g + 0.114 * b
    return (17, 24, 39, 255) if lum > 165 else (255, 255, 255, 255)


def _load_font(size: int, bold: bool = True) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    size = max(10, int(size))
    candidates: list[str] = []
    if bold:
        candidates.extend([
            "segoeuib.ttf",
            "arialbd.ttf",
            "DejaVuSans-Bold.ttf",
            "/System/Library/Fonts/Helvetica.ttc",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        ])
    else:
        candidates.extend([
            "segoeui.ttf",
            "arial.ttf",
            "DejaVuSans.ttf",
            "/System/Library/Fonts/Helvetica.ttc",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        ])
    for name in candidates:
        try:
            return ImageFont.truetype(name, size)
        except Exception:
            continue
    try:
        return ImageFont.load_default(size=size)
    except TypeError:
        return ImageFont.load_default()


def _norm_box(x1: float, y1: float, x2: float, y2: float) -> tuple[int, int, int, int]:
    left = int(round(min(x1, x2)))
    top = int(round(min(y1, y2)))
    right = int(round(max(x1, x2)))
    bottom = int(round(max(y1, y2)))
    return left, top, right, bottom


def _draw_arrow(
    draw: ImageDraw.ImageDraw,
    x1: float,
    y1: float,
    x2: float,
    y2: float,
    color: tuple[int, int, int, int],
    width: int,
) -> None:
    dx, dy = x2 - x1, y2 - y1
    length = math.hypot(dx, dy)
    if length < 2:
        return
    angle = math.atan2(dy, dx)
    head_len = min(length * 0.65, max(16.0, width * 4.2))
    head_angle = math.radians(27)

    # Acortar el cuerpo para que no sobresalga por la punta
    shaft_x2 = x2 - math.cos(angle) * (head_len * 0.72)
    shaft_y2 = y2 - math.sin(angle) * (head_len * 0.72)

    p_left = (
        x2 - head_len * math.cos(angle - head_angle),
        y2 - head_len * math.sin(angle - head_angle),
    )
    p_right = (
        x2 - head_len * math.cos(angle + head_angle),
        y2 - head_len * math.sin(angle + head_angle),
    )

    draw.line([(x1, y1), (shaft_x2, shaft_y2)], fill=color, width=max(1, width))
    if width >= 3:
        r = width / 2.0
        draw.ellipse([x1 - r, y1 - r, x1 + r, y1 + r], fill=color)
    draw.polygon([(x2, y2), p_left, p_right], fill=color)


def annotation_bbox(ann: dict) -> tuple[float, float, float, float]:
    """Devuelve la caja envolvente (x1, y1, x2, y2) en coordenadas de imagen."""
    kind = ann.get("kind", "")
    if kind == "freehand":
        pts = ann.get("points") or []
        if not pts:
            return (0, 0, 0, 0)
        xs = [p[0] for p in pts]
        ys = [p[1] for p in pts]
        pad = max(6, ann.get("width", 4))
        return (min(xs) - pad, min(ys) - pad, max(xs) + pad, max(ys) + pad)
    if kind == "step":
        cx, cy = float(ann.get("x1", 0)), float(ann.get("y1", 0))
        r = max(14.0, float(ann.get("font_size", 22)) * 0.85)
        return (cx - r, cy - r, cx + r, cy + r)
    if kind == "text":
        x1, y1 = float(ann.get("x1", 0)), float(ann.get("y1", 0))
        txt = str(ann.get("text") or "")
        fs = max(12, int(ann.get("font_size", 22)))
        try:
            probe = ImageDraw.Draw(Image.new("L", (1, 1)))
            bx = probe.multiline_textbbox((x1, y1), txt or " ", font=_load_font(fs), spacing=4)
            return (bx[0] - 10, bx[1] - 6, bx[2] + 10, bx[3] + 6)
        except Exception:
            lines = txt.splitlines() or [""]
            est_w = max(len(line) for line in lines) * fs * 0.62 + 20
            est_h = len(lines) * fs * 1.35 + 14
            return (x1, y1, x1 + max(40.0, est_w), y1 + max(28.0, est_h))
    x1, y1 = float(ann.get("x1", 0)), float(ann.get("y1", 0))
    x2, y2 = float(ann.get("x2", x1)), float(ann.get("y2", y1))
    pad = max(6, ann.get("width", 4))
    return (min(x1, x2) - pad, min(y1, y2) - pad, max(x1, x2) + pad, max(y1, y2) + pad)


def hit_test_annotation(ann: dict, ix: float, iy: float, tolerance: float = 8.0) -> bool:
    """Comprueba si el punto (ix, iy) cae sobre la anotación."""
    x1, y1, x2, y2 = annotation_bbox(ann)
    return (x1 - tolerance) <= ix <= (x2 + tolerance) and (y1 - tolerance) <= iy <= (y2 + tolerance)


def move_annotation(ann: dict, dx: float, dy: float) -> None:
    """Desplaza una anotación en (dx, dy) píxeles de imagen."""
    if ann.get("kind") == "freehand":
        ann["points"] = [(px + dx, py + dy) for px, py in (ann.get("points") or [])]
        return
    if "x1" in ann:
        ann["x1"] = float(ann["x1"]) + dx
    if "y1" in ann:
        ann["y1"] = float(ann["y1"]) + dy
    if "x2" in ann:
        ann["x2"] = float(ann["x2"]) + dx
    if "y2" in ann:
        ann["y2"] = float(ann["y2"]) + dy


def render_annotated_image(base_image: Image.Image, annotations: list[dict]) -> Image.Image:
    """Compone todas las anotaciones sobre una copia RGBA de `base_image`."""
    img = base_image.convert("RGBA").copy()
    w, h = img.size

    for ann in annotations:
        kind = ann.get("kind")
        color_hex = ann.get("color", "#ef4444")
        rgb = _hex_to_rgb(color_hex)
        rgba = (*rgb, 255)
        stroke = max(1, int(ann.get("width", 4)))

        if kind == "blur":
            left, top, right, bottom = _norm_box(
                ann.get("x1", 0), ann.get("y1", 0), ann.get("x2", 0), ann.get("y2", 0)
            )
            left = max(0, min(left, w))
            right = max(0, min(right, w))
            top = max(0, min(top, h))
            bottom = max(0, min(bottom, h))
            bw, bh = right - left, bottom - top
            if bw >= 4 and bh >= 4:
                block = max(8, stroke * 3)
                region = img.crop((left, top, right, bottom))
                small = region.resize(
                    (max(1, bw // block), max(1, bh // block)),
                    Image.Resampling.BILINEAR,
                )
                pixelated = small.resize((bw, bh), Image.Resampling.NEAREST)
                img.paste(pixelated, (left, top))
            continue

        if kind == "highlight":
            left, top, right, bottom = _norm_box(
                ann.get("x1", 0), ann.get("y1", 0), ann.get("x2", 0), ann.get("y2", 0)
            )
            if right > left and bottom > top:
                overlay = Image.new("RGBA", img.size, (0, 0, 0, 0))
                od = ImageDraw.Draw(overlay)
                od.rectangle([left, top, right, bottom], fill=(*rgb, 96))
                img = Image.alpha_composite(img, overlay)
            continue

        draw = ImageDraw.Draw(img)

        if kind == "rect":
            left, top, right, bottom = _norm_box(
                ann.get("x1", 0), ann.get("y1", 0), ann.get("x2", 0), ann.get("y2", 0)
            )
            if right > left and bottom > top:
                draw.rectangle([left, top, right, bottom], outline=rgba, width=stroke)

        elif kind == "ellipse":
            left, top, right, bottom = _norm_box(
                ann.get("x1", 0), ann.get("y1", 0), ann.get("x2", 0), ann.get("y2", 0)
            )
            if right > left and bottom > top:
                draw.ellipse([left, top, right, bottom], outline=rgba, width=stroke)

        elif kind == "line":
            x1, y1 = float(ann.get("x1", 0)), float(ann.get("y1", 0))
            x2, y2 = float(ann.get("x2", 0)), float(ann.get("y2", 0))
            draw.line([(x1, y1), (x2, y2)], fill=rgba, width=stroke)
            if stroke >= 3:
                r = stroke / 2.0
                draw.ellipse([x1 - r, y1 - r, x1 + r, y1 + r], fill=rgba)
                draw.ellipse([x2 - r, y2 - r, x2 + r, y2 + r], fill=rgba)

        elif kind == "arrow":
            _draw_arrow(
                draw,
                float(ann.get("x1", 0)),
                float(ann.get("y1", 0)),
                float(ann.get("x2", 0)),
                float(ann.get("y2", 0)),
                rgba,
                stroke,
            )

        elif kind == "freehand":
            pts = ann.get("points") or []
            if len(pts) >= 2:
                draw.line(pts, fill=rgba, width=stroke, joint="curve")
            elif len(pts) == 1:
                px, py = pts[0]
                r = max(1.0, stroke / 2.0)
                draw.ellipse([px - r, py - r, px + r, py + r], fill=rgba)

        elif kind == "step":
            cx, cy = float(ann.get("x1", 0)), float(ann.get("y1", 0))
            fs = max(12, int(ann.get("font_size", 22)))
            r = max(14.0, fs * 0.85)
            label = str(ann.get("text") or "1")
            # Sombra suave
            draw.ellipse([cx - r + 2, cy - r + 2, cx + r + 2, cy + r + 2], fill=(0, 0, 0, 110))
            draw.ellipse(
                [cx - r, cy - r, cx + r, cy + r],
                fill=rgba,
                outline=(255, 255, 255, 240),
                width=max(2, stroke // 2),
            )
            font = _load_font(int(fs * 0.9), bold=True)
            fg = _contrast_fg(color_hex)
            draw.text((cx, cy), label, font=font, fill=fg, anchor="mm")

        elif kind == "text":
            txt = str(ann.get("text") or "").strip()
            if not txt:
                continue
            x1, y1 = float(ann.get("x1", 0)), float(ann.get("y1", 0))
            fs = max(12, int(ann.get("font_size", 22)))
            font = _load_font(fs, bold=True)
            bbox = draw.multiline_textbbox((x1, y1), txt, font=font, spacing=4)
            if ann.get("fill_bg", True):
                pad_x, pad_y = 10, 6
                box = [bbox[0] - pad_x, bbox[1] - pad_y, bbox[2] + pad_x, bbox[3] + pad_y]
                draw.rounded_rectangle(
                    [box[0] + 2, box[1] + 2, box[2] + 2, box[3] + 2],
                    radius=8,
                    fill=(0, 0, 0, 100),
                )
                draw.rounded_rectangle(box, radius=8, fill=rgba)
                fg = _contrast_fg(color_hex)
                draw.multiline_text((x1, y1), txt, font=font, fill=fg, spacing=4)
            else:
                # Sombra sutil para legibilidad sobre cualquier fondo
                draw.multiline_text((x1 + 2, y1 + 2), txt, font=font, fill=(0, 0, 0, 170), spacing=4)
                draw.multiline_text((x1, y1), txt, font=font, fill=rgba, spacing=4)

    return img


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
        win.focus_force()

        self._auto_close_id = win.after(9000, self.hide)

    def _edit(self):
        img = self._image
        self.hide()
        if img is not None:
            self.app.open_image_editor(img)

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


# ─────────────────────────────────────────────────────────────
# Editor de imágenes (estilo Greenshot)
# ─────────────────────────────────────────────────────────────
class ImageEditorWindow:
    """Editor vectorial de capturas e imágenes del portapapeles o disco."""

    WIDTH, HEIGHT = 1040, 720

    def __init__(self, app: EscribaApp):
        self.app = app
        self.window: tk.Toplevel | None = None
        self._base_image: Image.Image | None = None
        self._rendered_image: Image.Image | None = None
        self._photo = None
        self._canvas_img_id = None

        self._annotations: list[dict] = []
        self._undo_stack: list[tuple[Image.Image | None, list[dict], int]] = []
        self._redo_stack: list[tuple[Image.Image | None, list[dict], int]] = []
        self._selected_idx: int | None = None
        self._step_counter = 1
        self._dirty = False

        self._tool = "arrow"
        self._color = EDITOR_COLORS[0]
        self._stroke_width = 4
        self._font_size = 22
        self._zoom = 1.0

        self._drag_start: tuple[float, float] | None = None
        self._drag_last: tuple[float, float] | None = None
        self._freehand_pts: list[tuple[float, float]] = []
        self._preview_ids: list[int] = []
        self._tool_buttons: dict[str, tk.Button] = {}
        self._color_buttons: dict[str, tk.Button] = {}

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
            self._build_window()
        else:
            self.window.deiconify()
            self.window.lift()
            self.window.focus_force()

        if image is not None:
            self.load_image(image)
        elif self._base_image is None:
            clip = get_clipboard_image()
            if clip is not None:
                self.load_image(clip)
                w, h = clip.size
                self._set_status(tr("capture.loaded_clipboard", w=w, h=h))
            else:
                self._refresh_canvas()

    def load_image(self, image: Image.Image, status_msg: str | None = None):
        self._base_image = image.convert("RGBA").copy()
        self._annotations = []
        self._undo_stack.clear()
        self._redo_stack.clear()
        self._selected_idx = None
        self._step_counter = 1
        self._dirty = False
        self._fit_zoom()
        self._refresh_canvas()
        if status_msg:
            self._set_status(status_msg)

    # ── Construcción de la ventana ──────────────────────────
    def _build_window(self):
        win = tb.Toplevel(self.app.root)
        self.window = win
        win.title(tr("editor.title", app=APP_NAME))
        win.minsize(scaled(win, 780), scaled(win, 520))
        apply_dark_style(win)
        center_window(win, self.WIDTH, self.HEIGHT)
        win.protocol("WM_DELETE_WINDOW", self._close)

        # ── Barra superior: Archivo / Portapapeles / Acciones ──
        top_bar = tk.Frame(win, bg=_FM_CARD, padx=10, pady=7)
        top_bar.pack(side=TOP, fill=X)

        tb.Button(
            top_bar, text=tr("editor.btn_open"), style="Escriba.TButton",
            command=self._open_file,
        ).pack(side=LEFT, padx=(0, 5), ipady=2)
        tb.Button(
            top_bar, text=tr("editor.btn_paste"), style="Escriba.TButton",
            command=self._paste_clipboard,
        ).pack(side=LEFT, padx=(0, 5), ipady=2)
        tb.Button(
            top_bar, text=tr("editor.btn_capture"), style="Escriba.TButton",
            command=self._capture_new,
        ).pack(side=LEFT, padx=(0, 10), ipady=2)

        tk.Frame(top_bar, bg=_FM_SEP, width=1, height=22).pack(side=LEFT, padx=(0, 10))

        tb.Button(
            top_bar, text=tr("editor.btn_undo"), style="Escriba.TButton",
            command=self._undo,
        ).pack(side=LEFT, padx=(0, 5), ipady=2)
        tb.Button(
            top_bar, text=tr("editor.btn_redo"), style="Escriba.TButton",
            command=self._redo,
        ).pack(side=LEFT, padx=(0, 5), ipady=2)
        tb.Button(
            top_bar, text=tr("editor.btn_clear"), style="Escriba.TButton",
            command=self._clear_annotations,
        ).pack(side=LEFT, ipady=2)

        tb.Button(
            top_bar, text=tr("editor.btn_copy"), bootstyle="warning",
            command=self._copy_to_clipboard,
        ).pack(side=RIGHT, padx=(6, 0), ipady=2)
        tb.Button(
            top_bar, text=tr("editor.btn_save"), style="Escriba.TButton",
            command=self._save_file,
        ).pack(side=RIGHT, ipady=2)

        tk.Frame(win, bg=_FM_SEP, height=1).pack(side=TOP, fill=X)

        # ── Barra de propiedades: Colores, Grosor, Fuente, Zoom ──
        prop_bar = tk.Frame(win, bg=_FM_BG, padx=10, pady=6)
        prop_bar.pack(side=TOP, fill=X)

        tk.Label(
            prop_bar, text=tr("editor.color_label"), font=(UI_FONT, 8, "bold"),
            bg=_FM_BG, fg=_FM_MUTED,
        ).pack(side=LEFT, padx=(0, 6))

        self._color_buttons.clear()
        for hex_col in EDITOR_COLORS:
            btn = tk.Button(
                prop_bar, text="", width=2, height=1, bg=hex_col, activebackground=hex_col,
                relief="flat", bd=0, cursor="hand2",
                highlightthickness=2,
                highlightbackground=_FM_ACCENT if hex_col == self._color else _FM_BORDER,
                command=lambda c=hex_col: self._set_color(c),
            )
            btn.pack(side=LEFT, padx=2)
            self._color_buttons[hex_col] = btn

        self._custom_color_btn = tk.Button(
            prop_bar, text="🎨", font=(UI_FONT, 9), bg=_FM_CARD, fg=_FM_TEXT,
            activebackground=_FM_HOVER, relief="flat", bd=0, padx=5, cursor="hand2",
            highlightthickness=1, highlightbackground=_FM_BORDER,
            command=self._pick_custom_color,
        )
        self._custom_color_btn.pack(side=LEFT, padx=(4, 14))

        tk.Label(
            prop_bar, text=tr("editor.width_label"), font=(UI_FONT, 8, "bold"),
            bg=_FM_BG, fg=_FM_MUTED,
        ).pack(side=LEFT, padx=(0, 5))
        self._width_var = tk.StringVar(value=f"{self._stroke_width} px")
        w_combo = tb.Combobox(
            prop_bar, textvariable=self._width_var,
            values=[f"{w} px" for w in STROKE_WIDTHS],
            state="readonly", style="Escriba.TCombobox", width=6, font=(MONO_FONT, 9),
        )
        w_combo.pack(side=LEFT, padx=(0, 14))
        w_combo.bind("<<ComboboxSelected>>", self._on_width_changed)

        tk.Label(
            prop_bar, text=tr("editor.font_label"), font=(UI_FONT, 8, "bold"),
            bg=_FM_BG, fg=_FM_MUTED,
        ).pack(side=LEFT, padx=(0, 5))
        self._font_var = tk.StringVar(value=f"{self._font_size} pt")
        f_combo = tb.Combobox(
            prop_bar, textvariable=self._font_var,
            values=[f"{s} pt" for s in FONT_SIZES],
            state="readonly", style="Escriba.TCombobox", width=6, font=(MONO_FONT, 9),
        )
        f_combo.pack(side=LEFT, padx=(0, 14))
        f_combo.bind("<<ComboboxSelected>>", self._on_font_changed)

        # Controles de zoom a la derecha
        tb.Button(
            prop_bar, text="+", style="Escriba.TButton", width=3,
            command=lambda: self._adjust_zoom(1.2),
        ).pack(side=RIGHT, padx=(3, 0))
        tb.Button(
            prop_bar, text="100%", style="Escriba.TButton", width=5,
            command=lambda: self._set_zoom(1.0),
        ).pack(side=RIGHT, padx=(3, 0))
        tb.Button(
            prop_bar, text=tr("editor.zoom_fit"), style="Escriba.TButton",
            command=self._fit_and_refresh,
        ).pack(side=RIGHT, padx=(3, 0))
        tb.Button(
            prop_bar, text="−", style="Escriba.TButton", width=3,
            command=lambda: self._adjust_zoom(1 / 1.2),
        ).pack(side=RIGHT)

        tk.Frame(win, bg=_FM_SEP, height=1).pack(side=TOP, fill=X)

        # ── Barra de estado inferior ──
        status_bar = tk.Frame(win, bg=_FM_BADGE, padx=12, pady=5)
        status_bar.pack(side=BOTTOM, fill=X)
        self._status_var = tk.StringVar(value=tr("editor.status_empty"))
        tk.Label(
            status_bar, textvariable=self._status_var, font=(UI_FONT, 8),
            bg=_FM_BADGE, fg=_FM_MUTED, anchor=W,
        ).pack(side=LEFT, fill=X, expand=True)

        # ── Área principal: Paleta izquierda + Lienzo con scroll ──
        main = tk.Frame(win, bg=_FM_BG)
        main.pack(fill=BOTH, expand=True)

        left_panel = tk.Frame(main, bg=_FM_CARD, padx=6, pady=8, width=scaled(win, 148))
        left_panel.pack(side=LEFT, fill=Y)
        left_panel.pack_propagate(False)

        self._tool_buttons.clear()
        for tool_id, label_key, _shortcut in _TOOLS:
            btn = tk.Button(
                left_panel,
                text=tr(label_key),
                font=(UI_FONT, 9),
                anchor=W,
                padx=8,
                pady=6,
                relief="flat",
                bd=0,
                cursor="hand2",
                command=lambda t=tool_id: self._select_tool(t),
            )
            btn.pack(fill=X, pady=2)
            self._tool_buttons[tool_id] = btn
        self._update_tool_buttons()

        tk.Frame(main, bg=_FM_SEP, width=1).pack(side=LEFT, fill=Y)

        canvas_wrap = tk.Frame(main, bg="#111318")
        canvas_wrap.pack(side=LEFT, fill=BOTH, expand=True)

        self.v_scroll = tb.Scrollbar(canvas_wrap, orient="vertical", style="Escriba.Vertical.TScrollbar")
        self.h_scroll = tb.Scrollbar(canvas_wrap, orient="horizontal")
        self.canvas = tk.Canvas(
            canvas_wrap, bg="#111318", highlightthickness=0, bd=0,
            xscrollcommand=self.h_scroll.set, yscrollcommand=self.v_scroll.set,
        )
        self.v_scroll.configure(command=self.canvas.yview)
        self.h_scroll.configure(command=self.canvas.xview)
        self.v_scroll.pack(side=RIGHT, fill=Y)
        self.h_scroll.pack(side=BOTTOM, fill=X)
        self.canvas.pack(side=LEFT, fill=BOTH, expand=True)

        # Eventos de dibujo en el lienzo
        self.canvas.bind("<ButtonPress-1>", self._on_canvas_press)
        self.canvas.bind("<B1-Motion>", self._on_canvas_drag)
        self.canvas.bind("<ButtonRelease-1>", self._on_canvas_release)
        self.canvas.bind("<MouseWheel>", self._on_mouse_wheel)
        self.canvas.bind("<Control-MouseWheel>", self._on_ctrl_wheel)
        # Linux (X11) emite Button-4/5 en lugar de MouseWheel
        self.canvas.bind("<Button-4>", lambda e: self._on_mouse_wheel(e, 1))
        self.canvas.bind("<Button-5>", lambda e: self._on_mouse_wheel(e, -1))
        self.canvas.bind("<Control-Button-4>", lambda e: self._on_ctrl_wheel(e, 1))
        self.canvas.bind("<Control-Button-5>", lambda e: self._on_ctrl_wheel(e, -1))

        # Atajos de teclado
        win.bind(tk_shortcut("c"), lambda e: self._copy_to_clipboard())
        win.bind(tk_shortcut("s"), lambda e: self._save_file())
        win.bind(tk_shortcut("o"), lambda e: self._open_file())
        win.bind(tk_shortcut("v"), lambda e: self._paste_clipboard())
        win.bind(tk_shortcut("z"), lambda e: self._undo())
        win.bind(tk_shortcut("y"), lambda e: self._redo())
        win.bind(tk_shortcut("plus"), lambda e: self._adjust_zoom(1.2))
        win.bind(tk_shortcut("equal"), lambda e: self._adjust_zoom(1.2))
        win.bind(tk_shortcut("minus"), lambda e: self._adjust_zoom(1 / 1.2))
        win.bind(tk_shortcut("0"), lambda e: self._fit_and_refresh())
        win.bind("<Delete>", lambda e: self._delete_selected())
        win.bind("<BackSpace>", lambda e: self._delete_selected())
        win.bind("<Escape>", self._on_escape)

        for tool_id, _lbl, key in _TOOLS:
            win.bind(key, lambda e, t=tool_id: self._on_tool_key(e, t))
            win.bind(key.upper(), lambda e, t=tool_id: self._on_tool_key(e, t))

        self._select_tool(self._tool)

    # ── Selección de herramienta y propiedades ──────────────
    def _on_tool_key(self, event, tool_id: str):
        # Ignorar si hay modificadores (Ctrl+C, Ctrl+V, etc.) o foco en Entry
        if event.state & (0x0004 | 0x0008 | 0x0010 if IS_MAC else 0x0004):
            return
        if isinstance(event.widget, (tk.Entry, tk.Text)):
            return
        self._select_tool(tool_id)

    def _select_tool(self, tool_id: str):
        self._tool = tool_id
        if tool_id != "select":
            self._selected_idx = None
        self._update_tool_buttons()
        if hasattr(self, "canvas"):
            cursor = "fleur" if tool_id == "select" else "xterm" if tool_id == "text" else "crosshair"
            self.canvas.configure(cursor=cursor)
            self._refresh_canvas()

    def _update_tool_buttons(self):
        for tid, btn in self._tool_buttons.items():
            active = tid == self._tool
            btn.configure(
                bg=_FM_ACCENT if active else _FM_CARD,
                fg=_FM_ACCENT_FG if active else _FM_TEXT,
                activebackground=_FM_ACCENT if active else _FM_HOVER,
                activeforeground=_FM_ACCENT_FG if active else _FM_TEXT,
                font=(UI_FONT, 9, "bold" if active else "normal"),
            )

    def _set_color(self, hex_col: str):
        self._color = hex_col
        for col, btn in self._color_buttons.items():
            btn.configure(highlightbackground=_FM_ACCENT if col == hex_col else _FM_BORDER)
        if self._selected_idx is not None and 0 <= self._selected_idx < len(self._annotations):
            self._push_undo()
            self._annotations[self._selected_idx]["color"] = hex_col
            self._refresh_canvas()

    def _pick_custom_color(self):
        _, hex_col = colorchooser.askcolor(color=self._color, parent=self.window)
        if hex_col:
            self._set_color(hex_col)

    def _on_width_changed(self, _event=None):
        try:
            self._stroke_width = int(self._width_var.get().split()[0])
        except Exception:
            pass
        if self._selected_idx is not None and 0 <= self._selected_idx < len(self._annotations):
            self._push_undo()
            self._annotations[self._selected_idx]["width"] = self._stroke_width
            self._refresh_canvas()

    def _on_font_changed(self, _event=None):
        try:
            self._font_size = int(self._font_var.get().split()[0])
        except Exception:
            pass
        if self._selected_idx is not None and 0 <= self._selected_idx < len(self._annotations):
            self._push_undo()
            self._annotations[self._selected_idx]["font_size"] = self._font_size
            self._refresh_canvas()

    # ── Zoom y renderizado en lienzo ────────────────────────
    def _fit_zoom(self):
        if not self._base_image or not self._alive():
            self._zoom = 1.0
            return
        self.window.update_idletasks()
        cw = max(400, self.canvas.winfo_width() - 32)
        ch = max(300, self.canvas.winfo_height() - 32)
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
        return cx / self._zoom, cy / self._zoom

    def _img_to_canvas(self, ix: float, iy: float) -> tuple[float, float]:
        return ix * self._zoom, iy * self._zoom

    def _refresh_canvas(self):
        if not self._alive():
            return
        self.canvas.delete("all")
        self._preview_ids.clear()

        if self._base_image is None:
            cw = max(400, self.canvas.winfo_width())
            ch = max(300, self.canvas.winfo_height())
            self.canvas.create_text(
                cw // 2, ch // 2,
                text=tr("editor.empty_hint"),
                fill=_FM_MUTED,
                font=(UI_FONT, 11),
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
        self._photo = ImageTk.PhotoImage(display_img, master=self.window)
        self._canvas_img_id = self.canvas.create_image(0, 0, anchor="nw", image=self._photo)
        self.canvas.configure(scrollregion=(0, 0, dw + 24, dh + 24))

        # Dibujar marco de selección si hay una anotación seleccionada
        if self._selected_idx is not None and 0 <= self._selected_idx < len(self._annotations):
            x1, y1, x2, y2 = annotation_bbox(self._annotations[self._selected_idx])
            cx1, cy1 = self._img_to_canvas(x1, y1)
            cx2, cy2 = self._img_to_canvas(x2, y2)
            self.canvas.create_rectangle(
                cx1, cy1, cx2, cy2, outline=_FM_ACCENT, width=2, dash=(5, 3)
            )

        tool_lbl = next((tr(k) for tid, k, _ in _TOOLS if tid == self._tool), self._tool)
        self._set_status(
            tr(
                "editor.status",
                w=iw,
                h=ih,
                zoom=int(round(self._zoom * 100)),
                tool=tool_lbl,
                count=len(self._annotations),
            )
        )

    def _set_status(self, text: str):
        if self._alive() and hasattr(self, "_status_var"):
            self._status_var.set(text)

    # ── Undo / Redo ─────────────────────────────────────────
    def _push_undo(self):
        self._dirty = True
        snap_img = self._base_image.copy() if self._base_image is not None else None
        self._undo_stack.append((snap_img, copy.deepcopy(self._annotations), self._step_counter))
        if len(self._undo_stack) > 40:
            self._undo_stack.pop(0)
        self._redo_stack.clear()

    def _undo(self):
        if not self._undo_stack:
            return
        cur_img = self._base_image.copy() if self._base_image is not None else None
        self._redo_stack.append((cur_img, copy.deepcopy(self._annotations), self._step_counter))
        self._base_image, self._annotations, self._step_counter = self._undo_stack.pop()
        self._selected_idx = None
        self._refresh_canvas()

    def _redo(self):
        if not self._redo_stack:
            return
        cur_img = self._base_image.copy() if self._base_image is not None else None
        self._undo_stack.append((cur_img, copy.deepcopy(self._annotations), self._step_counter))
        self._base_image, self._annotations, self._step_counter = self._redo_stack.pop()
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

    # ── Acciones de archivo y portapapeles ──────────────────
    def _open_file(self):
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
            self._set_status(tr("capture.open_error", error=exc))

    def _paste_clipboard(self):
        clip = get_clipboard_image()
        if clip is None:
            self._set_status(tr("capture.no_clipboard_img"))
            return
        self.load_image(
            clip,
            status_msg=tr("capture.loaded_clipboard", w=clip.width, h=clip.height),
        )

    def _capture_new(self):
        """Oculta momentáneamente el editor, captura una región y la carga aquí."""
        if not self._alive():
            return
        self.window.withdraw()

        def _launch():
            def _on_done(img, _x, _y):
                copy_image_to_clipboard(img)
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
                self._dirty = False
                msg = tr("capture.saved", file=os.path.basename(saved))
                self._set_status(msg)
                self.app.tooltip.show(msg, "success", 3000)
        except Exception as exc:
            self._set_status(tr("capture.save_error", error=exc))

    def _close(self):
        if self._alive() and self._dirty and self._annotations:
            if not messagebox.askyesno(
                tr("editor.discard_title"), tr("editor.discard_msg"), parent=self.window
            ):
                return
        if self._alive():
            self.window.destroy()
        self.window = None
