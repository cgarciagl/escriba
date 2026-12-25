"""
Escriba — Herramientas de pantalla complementarias a la captura.

- PinnedImageWindow: fija una captura en pantalla como ventana flotante siempre visible
  (arrastrar para mover, rueda para zoom, doble clic o Esc para cerrar, clic derecho
  para copiar, editar, cambiar la opacidad o cerrar).
- ColorPickerOverlay: cuentagotas a pantalla completa con lupa; al hacer clic copia el
  color en HEX y lo comunica con `on_picked(hex, (r, g, b))`.
"""

from __future__ import annotations

import tkinter as tk
from typing import TYPE_CHECKING, Callable

from PIL import Image, ImageDraw, ImageTk

from escriba.core.config import tr
from escriba.core.log import log_exception
from escriba.plataforma import IS_MAC, capture_screen
from escriba.ui.common import (
    _FM_ACCENT, _FM_BG, _FM_BORDER, _FM_HOVER, _FM_TEXT, MONO_FONT, UI_FONT,
)

if TYPE_CHECKING:
    from escriba.app import EscribaApp


def rgb_to_hex(rgb: tuple[int, int, int]) -> str:
    return "#{:02X}{:02X}{:02X}".format(*rgb[:3])


def pixel_color(image: Image.Image, x: int, y: int) -> tuple[int, int, int]:
    """Color RGB del píxel (x, y), recortando las coordenadas a la imagen."""
    w, h = image.size
    x = max(0, min(w - 1, int(x)))
    y = max(0, min(h - 1, int(y)))
    px = image.getpixel((x, y))
    if isinstance(px, int):
        return (px, px, px)
    return tuple(px[:3])  # type: ignore[return-value]


def display_scale(image_size: tuple[int, int], screen_size: tuple[int, int]) -> float:
    """Píxeles de la captura por punto de pantalla (2.0 en una pantalla Retina, si no 1.0).

    En macOS la captura viene en píxeles físicos y Tk trabaja en puntos.
    """
    iw, _ih = image_size
    sw, _sh = screen_size
    if sw <= 0 or iw <= sw:
        return 1.0
    scale = iw / sw
    return scale if scale > 1.05 else 1.0


def magnify(image: Image.Image, x: int, y: int, radius: int = 6, zoom: int = 10) -> Image.Image:
    """Lupa: recorte de (2·radius+1)² píxeles ampliado `zoom` veces con el píxel central marcado."""
    size = radius * 2 + 1
    crop = Image.new("RGB", (size, size), (0, 0, 0))
    region = image.convert("RGB").crop((x - radius, y - radius, x + radius + 1, y + radius + 1))
    crop.paste(region, (0, 0))
    big = crop.resize((size * zoom, size * zoom), Image.NEAREST)
    draw = ImageDraw.Draw(big)
    c0 = radius * zoom
    draw.rectangle((c0, c0, c0 + zoom - 1, c0 + zoom - 1), outline=(255, 255, 255))
    draw.rectangle((c0 - 1, c0 - 1, c0 + zoom, c0 + zoom), outline=(0, 0, 0))
    return big


# ─────────────────────────────────────────────────────────────
# Captura fijada en pantalla
# ─────────────────────────────────────────────────────────────
class PinnedImageWindow:
    """Ventana flotante sin bordes que muestra una imagen siempre encima."""

    MIN_ZOOM = 0.2
    MAX_ZOOM = 4.0

    def __init__(self, app: EscribaApp, image: Image.Image, x: int | None = None, y: int | None = None):
        self.app = app
        self.image = image
        self.zoom = 1.0
        self.alpha = 1.0
        self._photo = None
        self._drag: tuple[int, int] | None = None

        win = tk.Toplevel(app.root)
        self.window = win
        win.overrideredirect(True)
        win.attributes("-topmost", True)
        win.configure(bg=_FM_ACCENT)
        # Si la imagen es más grande que media pantalla, empezar reducida.
        sw, sh = win.winfo_screenwidth(), win.winfo_screenheight()
        iw, ih = image.size
        fit = min(1.0, (sw * 0.6) / max(1, iw), (sh * 0.6) / max(1, ih))
        self.zoom = max(self.MIN_ZOOM, fit)

        self.label = tk.Label(win, bd=0, bg=_FM_BG, cursor="fleur")
        self.label.pack(padx=1, pady=1)
        self._render()

        if x is None or y is None:
            x = max(0, (sw - int(iw * self.zoom)) // 2)
            y = max(0, (sh - int(ih * self.zoom)) // 2)
        win.geometry(f"+{int(x)}+{int(y)}")

        for widget in (win, self.label):
            widget.bind("<ButtonPress-1>", self._on_press)
            widget.bind("<B1-Motion>", self._on_drag)
            widget.bind("<Double-Button-1>", lambda e: self.close())
            widget.bind("<ButtonPress-3>", self._show_menu)
            widget.bind("<MouseWheel>", self._on_wheel)
            widget.bind("<Button-4>", lambda e: self._zoom_by(1.1))
            widget.bind("<Button-5>", lambda e: self._zoom_by(1 / 1.1))
        win.bind("<Escape>", lambda e: self.close())
        win.bind("<Control-c>", lambda e: self._copy())
        win.focus_force()

    def _render(self):
        iw, ih = self.image.size
        w = max(16, int(iw * self.zoom))
        h = max(16, int(ih * self.zoom))
        shown = self.image if (w, h) == (iw, ih) else self.image.resize((w, h), Image.LANCZOS)
        self._photo = ImageTk.PhotoImage(shown, master=self.window)
        self.label.configure(image=self._photo)

    def _zoom_by(self, factor: float):
        new = max(self.MIN_ZOOM, min(self.MAX_ZOOM, self.zoom * factor))
        if abs(new - self.zoom) > 1e-3:
            self.zoom = new
            self._render()

    def _on_wheel(self, event):
        self._zoom_by(1.1 if event.delta > 0 else 1 / 1.1)

    def _on_press(self, event):
        self._drag = (event.x_root - self.window.winfo_x(), event.y_root - self.window.winfo_y())

    def _on_drag(self, event):
        if self._drag:
            dx, dy = self._drag
            self.window.geometry(f"+{event.x_root - dx}+{event.y_root - dy}")

    def _set_alpha(self, value: float):
        self.alpha = value
        try:
            self.window.attributes("-alpha", value)
        except tk.TclError:
            pass

    def _copy(self):
        from escriba.plataforma.clipboard import copy_image_to_clipboard

        try:
            copy_image_to_clipboard(self.image)
            self.app.tooltip.show(tr("pin.copied"), "success", 2000)
        except Exception as exc:
            log_exception()
            self.app.tooltip.show(str(exc), "danger", 4000)

    def _edit(self):
        image = self.image
        self.close()
        self.app.open_image_editor(image)

    def _show_menu(self, event):
        menu = tk.Menu(self.window, tearoff=0, bg=_FM_BG, fg=_FM_TEXT,
                       activebackground=_FM_HOVER, activeforeground=_FM_TEXT, font=(UI_FONT, 9))
        menu.add_command(label=tr("pin.copy"), command=self._copy)
        menu.add_command(label=tr("pin.edit"), command=self._edit)
        menu.add_command(label=tr("pin.zoom_reset"), command=lambda: (setattr(self, "zoom", 1.0), self._render()))
        opacity = tk.Menu(menu, tearoff=0, bg=_FM_BG, fg=_FM_TEXT,
                          activebackground=_FM_HOVER, activeforeground=_FM_TEXT, font=(UI_FONT, 9))
        for pct in (100, 80, 60, 40):
            opacity.add_command(label=f"{pct} %", command=lambda p=pct: self._set_alpha(p / 100))
        menu.add_cascade(label=tr("pin.opacity"), menu=opacity)
        menu.add_separator()
        menu.add_command(label=tr("pin.close"), command=self.close)
        try:
            menu.tk_popup(event.x_root, event.y_root)
        finally:
            menu.grab_release()

    def close(self):
        pins = getattr(self.app, "pinned_images", None)
        if isinstance(pins, list) and self in pins:
            pins.remove(self)
        try:
            if self.window.winfo_exists():
                self.window.destroy()
        except tk.TclError:
            pass


# ─────────────────────────────────────────────────────────────
# Cuentagotas de color
# ─────────────────────────────────────────────────────────────
class ColorPickerOverlay:
    """Pantalla congelada con lupa: clic para copiar el color, Esc o clic derecho para salir."""

    LENS = 6     # radio de la lupa en píxeles de pantalla
    ZOOM = 10    # aumento de la lupa

    def __init__(self, root: tk.Tk, on_picked: Callable[[str, tuple[int, int, int]], None],
                 on_error: Callable[[str], None] | None = None):
        self.root = root
        self.on_picked = on_picked
        self.on_error = on_error
        self.window: tk.Toplevel | None = None
        self._img: Image.Image | None = None
        self._photo = None
        self._lens_photo = None
        self._scale = 1.0
        # True desde que se crea hasta que `start()` termina: evita abrir otra capa si el
        # atajo se pulsa dos veces antes de que aparezca la primera.
        self.pending = True

    def is_active(self) -> bool:
        if self.pending:
            return True
        try:
            return bool(self.window is not None and self.window.winfo_exists())
        except tk.TclError:
            return False

    def start(self):
        if self.window and self.window.winfo_exists():
            return
        try:
            img, ox, oy = capture_screen()
        except Exception as exc:
            log_exception()
            self.pending = False
            if self.on_error:
                self.on_error(str(exc))
            return
        self.pending = False
        self._img = img.convert("RGB")
        shown = self._img
        if IS_MAC:
            self._scale = display_scale(
                self._img.size, (self.root.winfo_screenwidth(), self.root.winfo_screenheight()),
            )
            if self._scale != 1.0:
                iw, ih = self._img.size
                shown = self._img.resize(
                    (round(iw / self._scale), round(ih / self._scale)), Image.LANCZOS,
                )
        w, h = shown.size
        win = tk.Toplevel(self.root)
        self.window = win
        win.overrideredirect(True)
        win.attributes("-topmost", True)
        win.geometry(f"{w}x{h}+{ox}+{oy}")
        self.canvas = tk.Canvas(win, width=w, height=h, highlightthickness=0, bd=0,
                                bg="#000000", cursor="crosshair")
        self.canvas.pack(fill="both", expand=True)
        self._photo = ImageTk.PhotoImage(shown, master=win)
        self.canvas.create_image(0, 0, anchor="nw", image=self._photo)

        lens_px = (self.LENS * 2 + 1) * self.ZOOM
        self._lens_id = self.canvas.create_image(-500, -500, anchor="nw")
        self._lens_border = self.canvas.create_rectangle(
            -500, -500, -500 + lens_px, -500 + lens_px, outline=_FM_BORDER, width=2,
        )
        self._info_bg = self.canvas.create_rectangle(-500, -500, -400, -480, fill=_FM_BG, outline=_FM_BORDER)
        self._info_txt = self.canvas.create_text(-500, -500, anchor="nw", fill=_FM_TEXT, font=(MONO_FONT, 10, "bold"))
        hint = self.canvas.create_text(
            max(200, -ox + root_center(self.root)), max(24, -oy + 24),
            text=tr("picker.hint"), fill=_FM_TEXT, font=(UI_FONT, 10, "bold"),
        )
        bb = self.canvas.bbox(hint)
        if bb:
            bg = self.canvas.create_rectangle(bb[0] - 12, bb[1] - 6, bb[2] + 12, bb[3] + 6,
                                              fill=_FM_BG, outline=_FM_BORDER)
            self.canvas.tag_lower(bg, hint)

        self.canvas.bind("<Motion>", self._on_motion)
        self.canvas.bind("<ButtonPress-1>", self._on_click)
        self.canvas.bind("<ButtonPress-3>", lambda e: self.close())
        win.bind("<Escape>", lambda e: self.close())
        win.focus_force()
        win.grab_set()

    def _on_motion(self, event):
        if self._img is None:
            return
        x, y = event.x, event.y
        px, py = self._image_xy(x, y)
        lens = magnify(self._img, px, py, self.LENS, self.ZOOM)
        self._lens_photo = ImageTk.PhotoImage(lens, master=self.window)
        lens_px = lens.size[0]
        w = int(self.canvas.winfo_width()) or self._img.size[0]
        h = int(self.canvas.winfo_height()) or self._img.size[1]
        lx = x + 24 if x + 24 + lens_px < w else x - 24 - lens_px
        ly = y + 24 if y + 24 + lens_px + 30 < h else y - 24 - lens_px - 30
        self.canvas.itemconfigure(self._lens_id, image=self._lens_photo)
        self.canvas.coords(self._lens_id, lx, ly)
        self.canvas.coords(self._lens_border, lx, ly, lx + lens_px, ly + lens_px)
        hex_code = rgb_to_hex(pixel_color(self._img, px, py))
        self.canvas.itemconfigure(self._info_txt, text=hex_code)
        self.canvas.coords(self._info_txt, lx + 8, ly + lens_px + 6)
        self.canvas.coords(self._info_bg, lx, ly + lens_px + 2, lx + lens_px, ly + lens_px + 28)
        for item in (self._lens_id, self._lens_border, self._info_bg, self._info_txt):
            self.canvas.tag_raise(item)

    def _on_click(self, event):
        if self._img is None:
            return
        rgb = pixel_color(self._img, *self._image_xy(event.x, event.y))
        self.close()
        self.on_picked(rgb_to_hex(rgb), rgb)

    def _image_xy(self, x: int, y: int) -> tuple[int, int]:
        """Coordenadas del lienzo (puntos) → píxel de la captura."""
        return int(x * self._scale), int(y * self._scale)

    def close(self):
        self.pending = False
        if self.window is not None:
            try:
                self.window.grab_release()
                self.window.destroy()
            except tk.TclError:
                pass
        self.window = None
        self._img = None
        self._photo = None
        self._lens_photo = None


def root_center(root: tk.Misc) -> int:
    """Centro horizontal del monitor principal (para el aviso superior)."""
    return root.winfo_screenwidth() // 2
