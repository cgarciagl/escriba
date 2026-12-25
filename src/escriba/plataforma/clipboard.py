"""
Escriba — Capa de plataforma: portapapeles enriquecido (HTML) e imágenes.

Submódulo interno re-exportado por `escriba.plataforma`.
"""

from __future__ import annotations

import html
import os
import re
import shutil
import subprocess
import sys
import time

from escriba.core.log import log_exception


def _plat():
    return sys.modules["escriba.plataforma"]


def _inline_md_to_html(line: str) -> str:
    escaped = html.escape(line)
    escaped = re.sub(r"`([^`\n]+)`", r"<code>\1</code>", escaped)
    escaped = re.sub(r"\*\*([^*\n]+)\*\*", r"<strong>\1</strong>", escaped)
    escaped = re.sub(r"(?<!\*)\*([^*\n]+)\*(?!\*)", r"<em>\1</em>", escaped)
    return escaped


def markdown_to_html(text: str) -> str:
    """Convierte Markdown básico (encabezados, listas, negritas, código) a HTML limpio."""
    lines = (text or "").splitlines()
    out: list[str] = []
    in_code = False
    list_tag: str | None = None

    def _close_list():
        nonlocal list_tag
        if list_tag:
            out.append(f"</{list_tag}>")
            list_tag = None

    for line in lines:
        if line.strip().startswith("```"):
            _close_list()
            if in_code:
                out.append("</code></pre>")
                in_code = False
            else:
                out.append("<pre><code>")
                in_code = True
            continue
        if in_code:
            out.append(html.escape(line) + "\n")
            continue

        heading = re.match(r"^(#{1,3})\s+(.+)$", line)
        if heading:
            _close_list()
            lvl = len(heading.group(1))
            out.append(f"<h{lvl}>{_inline_md_to_html(heading.group(2).strip())}</h{lvl}>")
            continue

        ul = re.match(r"^\s*[-*•]\s+(.+)$", line)
        if ul:
            if list_tag != "ul":
                _close_list()
                list_tag = "ul"
                out.append("<ul>")
            out.append(f"<li>{_inline_md_to_html(ul.group(1))}</li>")
            continue

        ol = re.match(r"^\s*\d+[.)]\s+(.+)$", line)
        if ol:
            if list_tag != "ol":
                _close_list()
                list_tag = "ol"
                out.append("<ol>")
            out.append(f"<li>{_inline_md_to_html(ol.group(1))}</li>")
            continue

        _close_list()
        if line.strip():
            out.append(f"<p>{_inline_md_to_html(line)}</p>")

    _close_list()
    if in_code:
        out.append("</code></pre>")
    return "\n".join(out)


def _build_win_cf_html(fragment: str) -> bytes:
    header_tpl = (
        "Version:0.9\r\n"
        "StartHTML:{start_html:08d}\r\n"
        "EndHTML:{end_html:08d}\r\n"
        "StartFragment:{start_frag:08d}\r\n"
        "EndFragment:{end_frag:08d}\r\n"
    )
    prefix = "<html>\r\n<body>\r\n<!--StartFragment-->"
    suffix = "<!--EndFragment-->\r\n</body>\r\n</html>"
    frag_bytes = fragment.encode("utf-8")
    dummy = header_tpl.format(start_html=0, end_html=0, start_frag=0, end_frag=0).encode("utf-8")
    start_html = len(dummy)
    start_frag = start_html + len(prefix.encode("utf-8"))
    end_frag = start_frag + len(frag_bytes)
    end_html = end_frag + len(suffix.encode("utf-8"))
    header = header_tpl.format(
        start_html=start_html, end_html=end_html,
        start_frag=start_frag, end_frag=end_frag,
    ).encode("utf-8")
    return header + prefix.encode("utf-8") + frag_bytes + suffix.encode("utf-8") + b"\x00"


_CF_UNICODETEXT = 13
_CF_DIB = 8
_GMEM_MOVEABLE = 0x0002


def _win_clipboard_api():
    """Devuelve (ctypes, user32, kernel32) con los tipos de 64 bits declarados.

    Sin `restype`, ctypes trata los HGLOBAL y punteros como `int` de 32 bits y los
    trunca en Windows de 64 bits.
    """
    import ctypes as _ctypes

    user32 = _ctypes.windll.user32
    kernel32 = _ctypes.windll.kernel32
    kernel32.GlobalAlloc.argtypes = [_ctypes.c_uint, _ctypes.c_size_t]
    kernel32.GlobalAlloc.restype = _ctypes.c_void_p
    kernel32.GlobalLock.argtypes = [_ctypes.c_void_p]
    kernel32.GlobalLock.restype = _ctypes.c_void_p
    kernel32.GlobalUnlock.argtypes = [_ctypes.c_void_p]
    kernel32.GlobalUnlock.restype = _ctypes.c_int
    kernel32.GlobalFree.argtypes = [_ctypes.c_void_p]
    kernel32.GlobalFree.restype = _ctypes.c_void_p
    user32.SetClipboardData.argtypes = [_ctypes.c_uint, _ctypes.c_void_p]
    user32.SetClipboardData.restype = _ctypes.c_void_p
    return _ctypes, user32, kernel32


def _win_set_clipboard(items: list[tuple[int | str, bytes]], required: int = 1, retries: int = 5) -> bool:
    """Sustituye el contenido del portapapeles de Windows por los formatos dados.

    `items` es una lista de (formato, bytes); el formato puede ser un id (`CF_*`)
    o el nombre de un formato registrado (p. ej. "HTML Format"). Los `required`
    primeros son obligatorios: si alguno falla devuelve False. Reintenta abrir el
    portapapeles si otra aplicación lo tiene ocupado.
    """
    _ctypes, user32, kernel32 = _plat()._win_clipboard_api()

    def _alloc(raw: bytes):
        h = kernel32.GlobalAlloc(_GMEM_MOVEABLE, len(raw))
        if not h:
            return None
        ptr = kernel32.GlobalLock(h)
        if not ptr:
            kernel32.GlobalFree(h)
            return None
        _ctypes.memmove(ptr, raw, len(raw))
        kernel32.GlobalUnlock(h)
        return h

    for attempt in range(retries):
        if user32.OpenClipboard(None):
            break
        if attempt < retries - 1:
            time.sleep(0.03)
    else:
        return False
    try:
        if not user32.EmptyClipboard():
            return False
        for index, (fmt, raw) in enumerate(items):
            if isinstance(fmt, str):
                fmt = user32.RegisterClipboardFormatW(fmt)
            stored = False
            if fmt:
                handle = _alloc(raw)
                if handle:
                    # Si SetClipboardData acepta el bloque, pasa a ser del sistema; si no, se libera.
                    stored = bool(user32.SetClipboardData(fmt, handle))
                    if not stored:
                        kernel32.GlobalFree(handle)
            if not stored and index < required:
                return False
        return True
    finally:
        user32.CloseClipboard()


def copy_rich_text(plain_text: str, html_text: str | None = None) -> bool:
    """Copia texto plano y HTML simultáneamente al portapapeles; vuelve a texto plano si falla."""
    fragment = markdown_to_html(plain_text) if html_text is None else html_text
    if _plat().IS_WINDOWS:
        try:
            uni_bytes = (plain_text or "").encode("utf-16-le") + b"\x00\x00"
            # El texto plano es obligatorio; el HTML es un extra opcional.
            if _plat()._win_set_clipboard([(_CF_UNICODETEXT, uni_bytes), ("HTML Format", _build_win_cf_html(fragment))]):
                return True
        except Exception:
            log_exception()
    elif _plat().IS_MAC:
        try:
            from AppKit import NSPasteboard, NSPasteboardTypeHTML, NSPasteboardTypeString

            pb = NSPasteboard.generalPasteboard()
            pb.clearContents()
            if not pb.declareTypes_owner_([NSPasteboardTypeHTML, NSPasteboardTypeString], None):
                raise RuntimeError("No se pudieron declarar los formatos del portapapeles")
            html_written = pb.setString_forType_(fragment, NSPasteboardTypeHTML)
            plain_written = pb.setString_forType_(plain_text, NSPasteboardTypeString)
            if not html_written or not plain_written:
                raise RuntimeError("No se pudo escribir el contenido enriquecido del portapapeles")
            return True
        except Exception:
            log_exception()

    elif _plat().IS_LINUX and _plat().is_wayland():
        if _plat()._wl_copy(plain_text, html_text=fragment):
            return True

    if _plat().clipboard_copy(plain_text):
        return False
    import pyperclip
    pyperclip.copy(plain_text)
    return False



_IMAGE_EXTS = (".png", ".jpg", ".jpeg", ".bmp", ".webp", ".gif", ".tif", ".tiff")


def copy_image_to_clipboard(image) -> bool:
    """Copia una imagen PIL al portapapeles del sistema (CF_DIB + PNG en Windows)."""
    import io

    if image is None:
        return False

    if _plat().IS_WINDOWS:
        try:
            rgb = image.convert("RGB")
            bmp_buf = io.BytesIO()
            rgb.save(bmp_buf, "BMP")
            dib_bytes = bmp_buf.getvalue()[14:]  # quitar cabecera BITMAPFILEHEADER (14 bytes)

            png_buf = io.BytesIO()
            image.save(png_buf, "PNG")
            # CF_DIB es obligatorio; PNG es un extra opcional para apps que lo prefieren.
            return _plat()._win_set_clipboard([(_CF_DIB, dib_bytes), ("PNG", png_buf.getvalue())])
        except Exception:
            log_exception()
            return False

    if _plat().IS_MAC:
        try:
            from AppKit import NSData, NSPasteboard, NSPasteboardTypePNG

            png_buf = io.BytesIO()
            image.save(png_buf, "PNG")
            data = NSData.dataWithBytes_length_(png_buf.getvalue(), len(png_buf.getvalue()))
            pb = NSPasteboard.generalPasteboard()
            pb.clearContents()
            return bool(pb.setData_forType_(data, NSPasteboardTypePNG))
        except Exception:
            log_exception()
            return False

    # Linux (Wayland / X11)
    try:
        png_buf = io.BytesIO()
        image.save(png_buf, "PNG")
        raw = png_buf.getvalue()
        if _plat().is_wayland() and shutil.which("wl-copy"):
            # Sin capturar la salida: wl-copy/xclip siguen en segundo plano sirviendo la
            # imagen y `run` esperaría a que cerraran el pipe (bloqueo hasta el timeout).
            subprocess.run(
                ["wl-copy", "--type", "image/png"],
                input=raw, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=3, check=True,
            )
            return True
        if shutil.which("xclip"):
            subprocess.run(
                ["xclip", "-selection", "clipboard", "-t", "image/png", "-i"],
                input=raw, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=3, check=True,
            )
            return True
    except Exception:
        log_exception()
    return False


def get_clipboard_image():
    """Lee una imagen del portapapeles (o primer archivo de imagen copiado) como PIL RGBA."""
    import io
    from PIL import Image, ImageGrab

    if _plat().IS_LINUX:
        try:
            if _plat().is_wayland() and shutil.which("wl-paste"):
                res = subprocess.run(
                    ["wl-paste", "--type", "image/png"],
                    capture_output=True, timeout=3,
                )
                if res.returncode == 0 and res.stdout:
                    return Image.open(io.BytesIO(res.stdout)).convert("RGBA")
            elif shutil.which("xclip"):
                res = subprocess.run(
                    ["xclip", "-selection", "clipboard", "-t", "image/png", "-o"],
                    capture_output=True, timeout=3,
                )
                if res.returncode == 0 and res.stdout:
                    return Image.open(io.BytesIO(res.stdout)).convert("RGBA")
        except Exception:
            log_exception()
        return None

    try:
        clip = ImageGrab.grabclipboard()
        if isinstance(clip, Image.Image):
            return clip.convert("RGBA")
        if isinstance(clip, list):
            for path in clip:
                if (
                    isinstance(path, str)
                    and os.path.isfile(path)
                    and path.lower().endswith(_IMAGE_EXTS)
                ):
                    with Image.open(path) as opened:
                        return opened.convert("RGBA")
    except Exception:
        log_exception()
    return None



