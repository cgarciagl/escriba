"""
Escriba — Icono del System Tray.
"""

from __future__ import annotations

import os
import threading
from typing import TYPE_CHECKING

import pystray
from PIL import Image, ImageDraw

from escriba.core.config import ConfigManager, tr
from escriba.core.constants import (
    APP_NAME, APP_VERSION, BASE_DIR, DEFAULT_CAPTURE_HOTKEY, DEFAULT_LAUNCHER_HOTKEY,
    RESOURCE_DIR,
)
from escriba.core.log import log_exception
from escriba.plataforma import IS_MAC, active_hotkey_label, format_hotkey_label
from escriba.plataforma.wallpaper import EFECTOS, motivo_sin_soporte

if TYPE_CHECKING:
    from escriba.app import EscribaApp


class TrayIconManager:
    """Crea y gestiona el ícono en la bandeja del sistema."""

    def __init__(self, app: EscribaApp):
        self.app = app
        self.icon = None

    @staticmethod
    def _build_image() -> Image.Image:
        search_dirs = (RESOURCE_DIR,) if RESOURCE_DIR == BASE_DIR else (RESOURCE_DIR, BASE_DIR)
        for directory in search_dirs:
            for name in ("escriba_logo.png", "escriba.ico"):
                path = os.path.join(directory, name)
                if os.path.exists(path):
                    try:
                        img = Image.open(path)
                        return img.convert("RGBA").resize((64, 64), Image.LANCZOS)
                    except Exception:
                        pass
        # Fallback generado
        size = 64
        img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
        draw = ImageDraw.Draw(img)
        draw.rounded_rectangle(
            [4, 4, 60, 60], radius=14,
            fill=(27, 30, 36, 255),
            outline=(255, 92, 22, 255), width=3,
        )
        draw.ellipse([20, 20, 44, 44], fill=(255, 92, 22, 230))
        return img

    def _history_items(self):
        """Genera el submenú de historial cada vez que se abre el menú."""
        entries = self.app.history.entries()
        if not entries:
            yield pystray.MenuItem(tr("tray.no_history"), None, enabled=False)
            return
        def _make_action(entry):
            return lambda icon, item: self.app.schedule(self.app.open_history_entry, entry)

        for entry in entries:
            yield pystray.MenuItem(
                entry.menu_title(),
                _make_action(entry),
            )
        yield pystray.Menu.SEPARATOR
        yield pystray.MenuItem(
            tr("tray.clear_history"), lambda icon, item: self.app.history.clear()
        )

    def _wallpaper_items(self):
        """Opciones excluyentes del fondo animado, con la vigente marcada."""
        def _item(effect):
            return pystray.MenuItem(
                tr(f"wallpaper.{effect or 'off'}"),
                lambda icon, item: self.app.schedule(self.app.set_wallpaper_effect, effect),
                checked=lambda item: (ConfigManager.get("wallpaper_effect", "") or "") == effect,
                radio=True,
            )

        return [_item(effect) for effect in ("", *EFECTOS)]

    @staticmethod
    def _launcher_label() -> str:
        lhk = ConfigManager.get("launcher_hotkey", DEFAULT_LAUNCHER_HOTKEY)
        if lhk is None:
            lhk = DEFAULT_LAUNCHER_HOTKEY
        lhk = str(lhk).strip()
        if lhk:
            return tr("tray.launcher", hotkey=format_hotkey_label(lhk))
        return tr("tray.launcher_plain")

    @staticmethod
    def _capture_label() -> str:
        chk = ConfigManager.get("capture_hotkey", DEFAULT_CAPTURE_HOTKEY)
        if chk is None:
            chk = DEFAULT_CAPTURE_HOTKEY
        chk = str(chk).strip()
        if chk:
            return tr("tray.capture_region", hotkey=format_hotkey_label(chk))
        return tr("tray.capture_region_plain")

    @staticmethod
    def _tool_label(key: str, hotkey_key: str) -> str:
        """Etiqueta de una herramienta con su atajo opcional entre paréntesis."""
        hk = str(ConfigManager.get(hotkey_key, "") or "").strip()
        label = tr(key)
        return f"{label} ({format_hotkey_label(hk)})" if hk else label

    def _is_launcher_enabled(self) -> bool:
        fn = getattr(self.app, "is_launcher_enabled", None)
        if callable(fn):
            return bool(fn())
        val = ConfigManager.get("module_launcher_enabled", True)
        return True if val is None else bool(val)

    def _is_capture_enabled(self) -> bool:
        fn = getattr(self.app, "is_capture_enabled", None)
        if callable(fn):
            return bool(fn())
        val = ConfigManager.get("module_capture_enabled", True)
        return True if val is None else bool(val)

    def _build_menu(self) -> pystray.Menu:
        return pystray.Menu(
            pystray.MenuItem(f"{APP_NAME} v{APP_VERSION}", None, enabled=False),
            pystray.MenuItem(
                lambda item: tr(
                    "tray.install_update",
                    version=self.app.pending_update.version if self.app.pending_update else "",
                ),
                lambda icon, item: self.app.schedule(self.app.show_update_dialog),
                visible=lambda item: self.app.pending_update is not None,
            ),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem(
                lambda item: self._launcher_label(),
                lambda icon, item: self.app.schedule(self.app.open_launcher),
                visible=lambda item: self._is_launcher_enabled(),
            ),
            pystray.MenuItem(
                lambda item: self._capture_label(),
                lambda icon, item: self.app.schedule(self.app.start_screen_capture),
                visible=lambda item: self._is_capture_enabled(),
            ),
            pystray.MenuItem(
                tr("tray.image_editor"),
                lambda icon, item: self.app.schedule(self.app.open_image_editor),
                visible=lambda item: self._is_capture_enabled(),
            ),
            pystray.MenuItem(
                lambda item: self._tool_label("tray.color_picker", "picker_hotkey"),
                lambda icon, item: self.app.schedule(self.app.start_color_picker),
                visible=lambda item: self._is_capture_enabled(),
            ),
            pystray.MenuItem(
                lambda item: self._tool_label("tray.dictate", "dictate_hotkey"),
                # Desde la bandeja no hay ventana de origen: el texto se muestra en una ventana.
                lambda icon, item: self.app.schedule(self.app.start_dictation, 0),
            ),
            pystray.MenuItem(
                tr("tray.wallpaper"), pystray.Menu(*self._wallpaper_items()),
                visible=not motivo_sin_soporte(),
            ),
            pystray.MenuItem(tr("tray.history"), pystray.Menu(self._history_items)),
            pystray.MenuItem(
                tr("tray.config"),
                lambda icon, item: self.app.schedule(self.app.open_config),
                default=True,
            ),
            pystray.MenuItem(
                tr("tray.check_updates"),
                lambda icon, item: self.app.schedule(self.app.check_updates_now),
            ),
            pystray.MenuItem(
                tr("tray.about"),
                lambda icon, item: self.app.schedule(self.app.open_about),
            ),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem(
                tr("tray.quit"),
                lambda icon, item: self.app.schedule(self.app.quit_app),
            ),
        )

    def start(self):
        image = self._build_image()
        self.icon = pystray.Icon(
            APP_NAME, image,
            tr("tray.tooltip", app=APP_NAME, hotkey=active_hotkey_label()),
            self._build_menu(),
        )
        if IS_MAC:
            # En macOS el ícono debe vivir en el hilo principal; run_detached lo
            # integra con el bucle de eventos de Cocoa que ya mueve Tk.
            self.icon.run_detached()
        else:
            threading.Thread(target=self.icon.run, daemon=True).start()

    def update_hotkey(self):
        """Actualiza el tooltip del ícono cuando cambia el atajo global."""
        if self.icon:
            try:
                self.icon.title = tr("tray.tooltip", app=APP_NAME, hotkey=active_hotkey_label())
                self.refresh()
            except Exception:
                log_exception()

    def update_language(self):
        """Reconstruye el menú y el tooltip cuando cambia el idioma."""
        if self.icon:
            try:
                self.icon.menu = self._build_menu()
                self.update_hotkey()
                self.refresh()
            except Exception:
                log_exception()

    def refresh(self):
        """Reconstruye el menú (necesario en Windows para el submenú dinámico)."""
        if self.icon:
            try:
                self.icon.update_menu()
            except Exception:
                log_exception()

    def stop(self):
        if self.icon:
            try:
                self.icon.stop()
            except Exception:
                pass

