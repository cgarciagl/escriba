"""
Escriba — Motor gráfico y de anotaciones vectoriales sobre Pillow (sin Tkinter).

Incluye:
- Paleta, grosores y definición de herramientas del editor.
- Renderizado vectorial antialiaseado de iconos, swatches y puntos de grosor.
- Geometría (annotation_bbox, hit_test_annotation, move_annotation) y renderizado
  de anotaciones en alta resolución (render_annotated_image).
"""

from __future__ import annotations

import math

from PIL import Image, ImageDraw, ImageFont

_DEFAULT_ACCENT = "#ff5c16"
_DEFAULT_BORDER = "#3c424e"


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

_TOOL_BY_ID = {tid: (lbl, key) for tid, lbl, key in _TOOLS}

_TOOL_GROUPS = [
    ("editor.group_select", ["select"]),
    ("editor.group_draw", ["arrow", "rect", "ellipse", "line", "freehand"]),
    ("editor.group_annotate", ["highlight", "text", "step", "blur"]),
    ("editor.group_transform", ["crop"]),
]


def _render_editor_icon(name: str, color: str, size: int = 16) -> Image.Image:
    """Dibuja un icono vectorial minimalista super-muestreado 4× con antialiasing."""
    scale = 4
    s = max(12, int(size)) * scale
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    r, g, b = _hex_to_rgb(color)
    fg = (r, g, b, 255)
    soft = (r, g, b, 95)
    sw = max(2, round(s * 0.095))
    u = s / 16.0  # unidad en rejilla 16×16

    def pt(x: float, y: float) -> tuple[float, float]:
        return (x * u, y * u)

    if name == "select":
        # Puntero de cursor vectorial clásico
        poly = [pt(3.5, 2.0), pt(3.5, 13.0), pt(6.7, 10.2), pt(9.0, 14.2),
                pt(10.8, 13.3), pt(8.5, 9.3), pt(12.5, 9.3)]
        d.polygon(poly, outline=fg, fill=soft)
        d.line(poly + [poly[0]], fill=fg, width=max(2, round(sw * 0.85)), joint="curve")
    elif name == "arrow":
        d.line([pt(3.0, 13.0), pt(12.2, 3.8)], fill=fg, width=sw)
        d.polygon([pt(13.5, 2.5), pt(8.2, 3.2), pt(12.8, 7.8)], fill=fg)
    elif name == "rect":
        d.rounded_rectangle([pt(2.2, 3.4), pt(13.8, 12.6)], radius=1.8 * u, outline=fg, width=sw)
    elif name == "ellipse":
        d.ellipse([pt(2.2, 3.0), pt(13.8, 13.0)], outline=fg, width=sw)
    elif name == "line":
        d.line([pt(3.0, 13.0), pt(13.0, 3.0)], fill=fg, width=sw)
        for cx, cy in ((3.0, 13.0), (13.0, 3.0)):
            d.ellipse([pt(cx - 1.1, cy - 1.1), pt(cx + 1.1, cy + 1.1)], fill=fg)
    elif name == "highlight":
        # Rotulador diagonal + banda resaltada debajo
        d.rectangle([pt(2.0, 12.6), pt(14.0, 14.4)], fill=soft)
        d.line([pt(2.0, 13.5), pt(14.0, 13.5)], fill=fg, width=max(2, round(sw * 0.75)))
        body = [pt(5.5, 10.5), pt(11.2, 4.8), pt(13.6, 7.2), pt(7.9, 12.9)]
        d.polygon(body, fill=soft, outline=fg)
        d.line(body + [body[0]], fill=fg, width=max(2, round(sw * 0.85)))
        d.polygon([pt(4.0, 12.0), pt(5.5, 10.5), pt(7.9, 12.9), pt(5.4, 13.1)], fill=fg)
    elif name == "text":
        d.line([pt(3.0, 3.2), pt(13.0, 3.2)], fill=fg, width=sw)
        d.line([pt(8.0, 3.2), pt(8.0, 13.2)], fill=fg, width=sw)
        d.line([pt(5.8, 13.2), pt(10.2, 13.2)], fill=fg, width=max(2, round(sw * 0.85)))
        d.line([pt(3.0, 3.2), pt(3.0, 4.8)], fill=fg, width=max(2, round(sw * 0.85)))
        d.line([pt(13.0, 3.2), pt(13.0, 4.8)], fill=fg, width=max(2, round(sw * 0.85)))
    elif name == "step":
        d.ellipse([pt(2.0, 2.0), pt(14.0, 14.0)], outline=fg, width=sw)
        d.line([pt(8.2, 5.2), pt(8.2, 11.2)], fill=fg, width=sw)
        d.line([pt(6.5, 6.6), pt(8.2, 5.2)], fill=fg, width=max(2, round(sw * 0.85)))
        d.line([pt(6.5, 11.2), pt(9.9, 11.2)], fill=fg, width=max(2, round(sw * 0.85)))
    elif name == "blur":
        # Mosaico 3×3 ajedrezado
        cell = 3.4
        gap = 0.6
        start = 2.3
        for row in range(3):
            for col in range(3):
                x0 = start + col * (cell + gap)
                y0 = start + row * (cell + gap)
                fill = fg if (row + col) % 2 == 0 else soft
                d.rounded_rectangle(
                    [pt(x0, y0), pt(x0 + cell, y0 + cell)], radius=0.6 * u, fill=fill
                )
    elif name == "freehand":
        pts = [pt(2.5, 12.2), pt(5.0, 6.0), pt(7.8, 11.2), pt(10.6, 5.2), pt(13.5, 8.8)]
        d.line(pts, fill=fg, width=sw, joint="curve")
        for px, py in (pts[0], pts[-1]):
            rad = sw * 0.45
            d.ellipse([px - rad, py - rad, px + rad, py + rad], fill=fg)
    elif name == "crop":
        # Escuadras de recorte entrelazadas
        d.line([pt(4.8, 1.8), pt(4.8, 11.2), pt(14.2, 11.2)], fill=fg, width=sw)
        d.line([pt(1.8, 4.8), pt(11.2, 4.8), pt(11.2, 14.2)], fill=fg, width=sw)
    elif name == "open":
        # Carpeta minimalista
        d.rounded_rectangle([pt(2.0, 4.5), pt(14.0, 13.0)], radius=1.4 * u, outline=fg, width=sw)
        d.polygon([pt(2.0, 5.2), pt(2.0, 3.2), pt(6.5, 3.2), pt(8.0, 4.8)], fill=fg)
    elif name == "paste":
        # Portapapeles minimalista
        d.rounded_rectangle([pt(3.2, 3.5), pt(12.8, 14.0)], radius=1.4 * u, outline=fg, width=sw)
        d.rounded_rectangle([pt(5.8, 2.0), pt(10.2, 4.5)], radius=0.9 * u, fill=fg)
        d.line([pt(5.5, 7.6), pt(10.5, 7.6)], fill=fg, width=max(2, round(sw * 0.75)))
        d.line([pt(5.5, 10.4), pt(9.5, 10.4)], fill=fg, width=max(2, round(sw * 0.75)))
    elif name == "capture":
        # Visor de cámara / captura de región
        d.rounded_rectangle([pt(2.0, 4.2), pt(14.0, 12.8)], radius=1.6 * u, outline=fg, width=sw)
        d.polygon([pt(5.5, 4.2), pt(6.6, 2.5), pt(9.4, 2.5), pt(10.5, 4.2)], fill=fg)
        d.ellipse([pt(5.8, 6.2), pt(10.2, 10.6)], outline=fg, width=sw)
    elif name == "undo":
        d.arc([pt(4.0, 5.5), pt(13.2, 13.5)], start=250, end=85, fill=fg, width=sw)
        d.line([pt(4.0, 6.2), pt(8.8, 6.2)], fill=fg, width=sw)
        d.polygon([pt(2.2, 6.2), pt(5.8, 3.4), pt(5.8, 9.0)], fill=fg)
    elif name == "redo":
        d.arc([pt(2.8, 5.5), pt(12.0, 13.5)], start=95, end=290, fill=fg, width=sw)
        d.line([pt(7.2, 6.2), pt(12.0, 6.2)], fill=fg, width=sw)
        d.polygon([pt(13.8, 6.2), pt(10.2, 3.4), pt(10.2, 9.0)], fill=fg)
    elif name == "clear":
        # Papelera minimalista
        d.line([pt(2.8, 4.5), pt(13.2, 4.5)], fill=fg, width=sw)
        d.line([pt(6.0, 2.8), pt(10.0, 2.8)], fill=fg, width=sw)
        d.rounded_rectangle([pt(4.0, 4.5), pt(12.0, 13.5)], radius=1.2 * u, outline=fg, width=sw)
        d.line([pt(6.6, 7.0), pt(6.6, 11.2)], fill=fg, width=max(2, round(sw * 0.75)))
        d.line([pt(9.4, 7.0), pt(9.4, 11.2)], fill=fg, width=max(2, round(sw * 0.75)))
    elif name == "save":
        # Disquete minimalista
        d.rounded_rectangle([pt(2.4, 2.4), pt(13.6, 13.6)], radius=1.2 * u, outline=fg, width=sw)
        d.rectangle([pt(5.0, 2.6), pt(10.5, 6.4)], outline=fg, width=max(2, round(sw * 0.8)))
        d.rectangle([pt(5.0, 9.2), pt(11.0, 13.4)], outline=fg, width=max(2, round(sw * 0.8)))
    elif name == "copy":
        # Dos hojas superpuestas
        d.rounded_rectangle([pt(5.2, 2.4), pt(13.4, 10.8)], radius=1.2 * u, outline=fg, width=sw)
        d.rounded_rectangle([pt(2.6, 5.2), pt(10.8, 13.6)], radius=1.2 * u, fill=soft, outline=fg, width=sw)
    elif name == "palette":
        # Círculo cromático minimalista
        d.ellipse([pt(2.0, 2.0), pt(14.0, 14.0)], outline=fg, width=sw)
        dots = [(6.0, 5.8), (10.2, 5.8), (5.5, 9.6), (10.2, 9.8)]
        dot_colors = [
            (239, 68, 68, 255),
            (250, 204, 21, 255),
            (56, 189, 248, 255),
            (168, 85, 247, 255),
        ]
        for (cx, cy), dc in zip(dots, dot_colors):
            d.ellipse([pt(cx - 1.3, cy - 1.3), pt(cx + 1.3, cy + 1.3)], fill=dc)

    return img.resize((max(12, int(size)), max(12, int(size))), Image.Resampling.LANCZOS)


def _render_color_swatch(
    hex_col: str,
    selected: bool,
    bg_hex: str,
    size: int = 22,
    border_hex: str = _DEFAULT_BORDER,
) -> Image.Image:
    """Dibuja un swatch circular antialiaseado con anillo exterior cuando está activo."""
    scale = 4
    s = max(16, int(size)) * scale
    bg_rgb = (*_hex_to_rgb(bg_hex), 255)
    img = Image.new("RGBA", (s, s), bg_rgb)
    d = ImageDraw.Draw(img)
    col_rgb = (*_hex_to_rgb(hex_col), 255)

    if selected:
        # Anillo exterior en blanco/acento según contraste con el propio color
        ring = (255, 255, 255, 255) if hex_col.lower() == _DEFAULT_ACCENT.lower() else (*_hex_to_rgb(_DEFAULT_ACCENT), 255)
        pad_ring = 2
        d.ellipse([pad_ring, pad_ring, s - pad_ring, s - pad_ring], outline=ring, width=round(scale * 1.9))
        inner = round(scale * 4.0)
        d.ellipse([inner, inner, s - inner, s - inner], fill=col_rgb)
    else:
        inner = round(scale * 2.5)
        d.ellipse(
            [inner, inner, s - inner, s - inner],
            fill=col_rgb,
            outline=(*_hex_to_rgb(border_hex), 255),
            width=max(2, round(scale * 1.1)),
        )

    return img.resize((max(16, int(size)), max(16, int(size))), Image.Resampling.LANCZOS)


def _render_stroke_dot(diameter: int, color: str, size: int = 16) -> Image.Image:
    """Dibuja un punto circular centrado para representar el grosor de trazo."""
    scale = 4
    s = max(12, int(size)) * scale
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    r_px = min((s // 2) - scale, max(scale * 1.5, (diameter * scale) / 2.0))
    cx = cy = s / 2.0
    d.ellipse([cx - r_px, cy - r_px, cx + r_px, cy + r_px], fill=(*_hex_to_rgb(color), 255))
    return img.resize((max(12, int(size)), max(12, int(size))), Image.Resampling.LANCZOS)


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

