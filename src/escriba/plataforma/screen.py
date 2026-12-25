"""
Escriba — Capa de plataforma: geometría de escritorio virtual y captura de pantalla.

Submódulo interno re-exportado por `escriba.plataforma`.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys

from escriba.core.log import log_exception


def _plat():
    return sys.modules["escriba.plataforma"]


# ─────────────────────────────────────────────────────────────
# Captura de pantalla y portapapeles de imágenes (estilo Greenshot)
# ─────────────────────────────────────────────────────────────
def virtual_screen_geometry() -> tuple[int, int, int, int] | None:
    """Devuelve (x, y, ancho, alto) del escritorio virtual completo (multi-monitor)."""
    if _plat().IS_WINDOWS:
        try:
            import ctypes as _ctypes

            user32 = _ctypes.windll.user32
            x = int(user32.GetSystemMetrics(76))   # SM_XVIRTUALSCREEN
            y = int(user32.GetSystemMetrics(77))   # SM_YVIRTUALSCREEN
            w = int(user32.GetSystemMetrics(78))   # SM_CXVIRTUALSCREEN
            h = int(user32.GetSystemMetrics(79))   # SM_CYVIRTUALSCREEN
            if w > 0 and h > 0:
                return (x, y, w, h)
        except Exception:
            log_exception()
    return None


def capture_screen():
    """Captura el escritorio completo y devuelve (PIL.Image RGBA, origen_x, origen_y)."""
    from PIL import Image, ImageGrab

    if _plat().IS_WINDOWS:
        geom = virtual_screen_geometry()
        ox, oy = (geom[0], geom[1]) if geom else (0, 0)
        img = ImageGrab.grab(all_screens=True)
        return img.convert("RGBA"), ox, oy

    if _plat().IS_MAC:
        try:
            img = ImageGrab.grab()
            return img.convert("RGBA"), 0, 0
        except Exception:
            log_exception()
            import tempfile

            with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as tmp:
                tmp_path = tmp.name
            try:
                subprocess.run(["screencapture", "-x", tmp_path], check=True, timeout=5)
                with Image.open(tmp_path) as opened:
                    return opened.convert("RGBA"), 0, 0
            finally:
                try:
                    os.remove(tmp_path)
                except OSError:
                    pass

    # Linux (Wayland / X11)
    if _plat().IS_LINUX and _plat().is_wayland() and shutil.which("grim"):
        import io

        res = subprocess.run(["grim", "-"], capture_output=True, timeout=5, check=True)
        return Image.open(io.BytesIO(res.stdout)).convert("RGBA"), 0, 0

    try:
        img = ImageGrab.grab()
        return img.convert("RGBA"), 0, 0
    except Exception:
        log_exception()
        import tempfile

        with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as tmp:
            tmp_path = tmp.name
        try:
            for cmd in (["scrot", tmp_path], ["gnome-screenshot", "-f", tmp_path]):
                if shutil.which(cmd[0]):
                    subprocess.run(cmd, check=True, timeout=5)
                    with Image.open(tmp_path) as opened:
                        return opened.convert("RGBA"), 0, 0
            raise RuntimeError("No screen capture backend available.")
        finally:
            try:
                os.remove(tmp_path)
            except OSError:
                pass


