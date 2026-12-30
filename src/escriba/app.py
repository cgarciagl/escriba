"""
Escriba - Suite de Productividad con IA para Windows, macOS y Linux
===================================================================
Asistente de texto con IA, lanzador universal y captura/editor de pantalla.
Atajos configurables vía escriba.plataforma (hotkey.py en Windows, macos.py en
macOS, linux.py en Linux).

Stack: ttkbootstrap, pystray, Pillow, pyperclip, ctypes, requests
"""

import os
import threading
import time
import tkinter as tk
import webbrowser  # noqa: F401 (usado vía app_modules para mantener parches de tests)

import pyperclip
import ttkbootstrap as tb

from escriba.assistant.ai_clients import is_ready
from escriba.app_modules import (
    CaptureModule, LauncherModule, TextAssistantModule, UpdateController, WallpaperModule,
    configured_hotkey, is_module_enabled, resolve_hotkey,  # noqa: F401
)
from escriba.core.config import ConfigManager, tr
from escriba.core.constants import (
    APP_NAME, APP_VERSION, DEFAULT_CAPTURE_ACTION, DEFAULT_CAPTURE_HOTKEY,  # noqa: F401
    DEFAULT_LAUNCHER_HOTKEY, DEFAULT_REPEAT_HOTKEY, HISTORY_FILE,
)
from escriba.core.log import install_tk_hook, log_exception, setup_logging
from escriba.core.history import ClipboardHistory, History
from escriba.plataforma import (
    HotkeyManager, StartupManager, acquire_single_instance, active_hotkey_label,  # noqa: F401
    clipboard_copy, clipboard_has_non_text, clipboard_is_sensitive, clipboard_paste, copy_image_to_clipboard,  # noqa: F401
    enable_dpi_awareness, format_hotkey_label, get_foreground_app_name,  # noqa: F401
    get_foreground_window, has_wayland_tools, init_app, is_wayland,  # noqa: F401
    release_single_instance, send_copy,
)
from escriba.ui.tray import TrayIconManager
from escriba.ui.common import configure_styles
from escriba.ui.windows import (
    AboutWindow, CaptureQuickBar, ConfigWindow, FloatingMenu, ImageEditorWindow,
    LauncherWindow, ResultWindow, ScreenCaptureOverlay, SplashBanner, ThinkingWindow,  # noqa: F401
    TooltipNotification, UpdateDialog, start_ai_action,  # noqa: F401
)
from escriba.core.updater import (
    ReleaseInfo, UpdateCancelled, apply_update_and_restart, can_auto_install,  # noqa: F401
    check_for_update, download_and_prepare, should_auto_check,  # noqa: F401
)

# ─────────────────────────────────────────────────────────────
# Aplicación Principal
# ─────────────────────────────────────────────────────────────
# Atajos secundarios: (nombre del atributo HotkeyManager = clave en config.json, atajo por defecto)
_SECONDARY_HOTKEYS = (
    ("repeat_hotkey", DEFAULT_REPEAT_HOTKEY),
    ("launcher_hotkey", DEFAULT_LAUNCHER_HOTKEY),
    ("capture_hotkey", DEFAULT_CAPTURE_HOTKEY),
)


class EscribaApp:
    """Orquestador principal: conecta módulos, bandeja del sistema y ventanas UI."""

    def __init__(self):
        enable_dpi_awareness()  # Windows: texto nítido con escalado (antes de crear Tk)
        self.root = tb.Window(themename="vapor")
        init_app()  # macOS: sin ícono en el Dock
        configure_styles(self.root)
        self.root.title(APP_NAME)
        self.root.withdraw()

        persist_hist = bool(ConfigManager.get("persist_history", True))
        self.history = History(storage_path=HISTORY_FILE if persist_hist else None)
        self.clipboard_history = ClipboardHistory()
        self.config_window = ConfigWindow(self)
        self.about_window = AboutWindow(self.root)
        self.floating_menu = FloatingMenu(self)
        self.launcher = LauncherWindow(self)
        self.capture_quick_bar = CaptureQuickBar(self)
        self.image_editor = ImageEditorWindow(self)
        self._capture_overlay: ScreenCaptureOverlay | None = None
        self._color_picker = None
        self.pinned_images: list = []
        self.dictation = None
        self.tooltip = TooltipNotification(self.root)
        self.tray = TrayIconManager(self)
        # El refresco del menú se hace en el hilo principal (obligatorio en macOS).
        self.history.on_change = lambda: self.schedule(self.tray.refresh)
        self.hotkey = HotkeyManager(self.root, self._on_hotkey)
        self.repeat_hotkey = HotkeyManager(self.root, self._on_repeat_hotkey, hotkey_id=2)
        self.launcher_hotkey = HotkeyManager(self.root, self._on_launcher_hotkey, hotkey_id=3)
        self.capture_hotkey = HotkeyManager(self.root, self._on_capture_hotkey, hotkey_id=4)
        self.picker_hotkey = HotkeyManager(self.root, self._on_picker_hotkey, hotkey_id=5)
        self.dictate_hotkey = HotkeyManager(self.root, self._on_dictate_hotkey, hotkey_id=6)
        self.pending_update: ReleaseInfo | None = None
        self._lock = threading.Lock()

        # Controladores de ciclo de vida por módulo
        self.text_module = TextAssistantModule(self)
        self.launcher_module = LauncherModule(self)
        self.capture_module = CaptureModule(self)
        self.wallpaper_module = WallpaperModule(self)
        self.modules = (self.text_module, self.launcher_module, self.capture_module, self.wallpaper_module)
        self.updater = UpdateController(self)

    @property
    def _last_action(self) -> dict | None:
        return self.text_module.last_action

    @_last_action.setter
    def _last_action(self, value: dict | None):
        self.text_module.last_action = value

    # ── Estado de módulos ───────────────────────────────────
    def is_launcher_enabled(self) -> bool:
        return self.launcher_module.is_enabled()

    def is_capture_enabled(self) -> bool:
        return self.capture_module.is_enabled()

    def is_clipboard_history_enabled(self) -> bool:
        return self.launcher_module.is_clipboard_history_enabled()

    # ── Ciclo de vida ───────────────────────────────────────
    def run(self):
        """Inicia la app: carga config, tray, módulos activos y entra al mainloop."""
        config = ConfigManager.load()

        if config.get("autostart"):
            try:
                StartupManager.enable()  # refresca la ruta si el ejecutable cambió de sitio
            except OSError:
                pass  # sin permisos o sin Registro/LaunchAgents: la app arranca igual

        self.tray.start()
        SplashBanner(self.root)
        self.root.after(500, lambda: self._start_hotkeys(config))
        for module in self.modules:
            module.start_background(config)
        if is_wayland():
            self.root.after(2200, self._notify_wayland)
        # Primer arranque: sin proveedor configurado, guiar al usuario a Configuración.
        if not is_ready():
            self.root.after(1800, lambda: self.config_window.show(welcome=True))
        self.root.after(3500, self._maybe_check_updates)
        self.root.protocol("WM_DELETE_WINDOW", self.quit_app)
        self.root.mainloop()

    def _start_hotkeys(self, config: dict):
        self.text_module.start_hotkeys(config)
        self.launcher_module.start_hotkeys(config)
        self.capture_module.start_hotkeys(config)

    def _poll_clipboard(self):
        self.launcher_module.poll_clipboard()

    def _notify_wayland(self):
        has_wl_copy, has_wtype = has_wayland_tools()
        if has_wl_copy and has_wtype:
            return
        missing = [
            name for ok, name in ((has_wl_copy, "wl-clipboard"), (has_wtype, "wtype")) if not ok
        ]
        self.tooltip.show(
            tr("wayland.warning", missing=tr("wayland.and").join(missing)),
            "warning",
            8000,
        )

    def reload_hotkey(
        self,
        hotkey: str | None = None,
        repeat_hotkey: str | None = None,
        launcher_hotkey: str | None = None,
        capture_hotkey: str | None = None,
        picker_hotkey: str | None = None,
        dictate_hotkey: str | None = None,
    ):
        """Reinicia los listeners de atajos globales respetando los módulos activos."""
        restart_id = getattr(self, "_hotkey_restart_id", None)
        if restart_id is not None:
            self._hotkey_restart_id = None
            try:
                self.root.after_cancel(restart_id)
            except Exception:
                pass
        for module in self.modules:
            module.stop_hotkeys()
        self.tray.update_hotkey()

        def _restart():
            self._hotkey_restart_id = None
            self.text_module.start_hotkeys(
                None, hotkey_override=hotkey, repeat_override=repeat_hotkey,
                dictate_override=dictate_hotkey,
            )
            self.launcher_module.start_hotkeys(None, hotkey_override=launcher_hotkey)
            self.capture_module.start_hotkeys(
                None, hotkey_override=capture_hotkey, picker_override=picker_hotkey,
            )

        self._hotkey_restart_id = self.root.after(120, _restart)

    def reload_modules(
        self,
        hotkey: str | None = None,
        repeat_hotkey: str | None = None,
        launcher_hotkey: str | None = None,
        capture_hotkey: str | None = None,
        picker_hotkey: str | None = None,
        dictate_hotkey: str | None = None,
    ):
        """Aplica en caliente la activación/desactivación de módulos, tareas y bandeja."""
        for module in self.modules:
            module.reload()
        self.reload_hotkey(
            hotkey, repeat_hotkey, launcher_hotkey, capture_hotkey,
            picker_hotkey=picker_hotkey, dictate_hotkey=dictate_hotkey,
        )

    def on_language_changed(self):
        """Actualiza el menú de la bandeja y su tooltip tras cambiar el idioma."""
        self.tray.update_language()

    # ── Actualizaciones (delegadas a UpdateController, WallpaperModule) ──────
    def _maybe_check_updates(self):
        self.updater.maybe_check_updates()

    def check_updates_now(self):
        self.updater.check_updates_now()

    def show_update_dialog(self, info: ReleaseInfo | None = None):
        self.updater.show_update_dialog(info)

    def _notify_update(self, info: ReleaseInfo):
        self.updater.notify_update(info)

    def start_update(self, info: ReleaseInfo):
        self.updater.start_update(info)

    # ── Acciones de ventana y módulos ───────────────────────
    def remember_last_action(
        self,
        prompt: str,
        label: str,
        auto_replace: bool = False,
        model: str = "",
        temperature: float | None = None,
        strip_markdown: bool = False,
        apply_language: bool = True,
    ):
        self.text_module.remember_last_action(
            prompt, label, auto_replace, model, temperature, strip_markdown, apply_language
        )

    def open_config(self):
        self.config_window.show()

    def open_launcher(self):
        self.launcher_module.open_launcher()

    def start_screen_capture(self):
        self.capture_module.start_screen_capture()

    def _on_region_captured(self, image, anchor_x: int, anchor_y: int):
        self.capture_module.on_region_captured(image, anchor_x, anchor_y)

    def open_image_editor(self, image=None):
        self.capture_module.open_image_editor(image)

    def extract_text_from_image(self, image):
        self.capture_module.extract_text(image)

    def ask_about_image(self, image, question: str | None = None):
        self.capture_module.ask_about_image(image, question)

    def pin_image(self, image, x: int | None = None, y: int | None = None):
        self.capture_module.pin_image(image, x, y)

    def set_wallpaper_effect(self, effect: str):
        self.wallpaper_module.set_effect(effect)

    def start_color_picker(self):
        self.capture_module.start_color_picker()

    def open_snippets_manager(self):
        from escriba.ui.settings_dialogs import open_snippets_dialog

        open_snippets_dialog(self.root)

    def start_dictation(self, prev_hwnd=None):
        """Dictado por voz: graba, transcribe con IA y pega en la ventana de origen."""

        if self.dictation is None:
            from escriba.assistant.dictation import DictationWindow

            self.dictation = DictationWindow(self)
        hwnd = prev_hwnd if prev_hwnd is not None else get_foreground_window()
        self.dictation.start(hwnd)

    def open_about(self):
        self.about_window.show()

    def open_history_entry(self, entry):
        """Reabre una respuesta del historial (sin ventana de origen: no se puede sustituir)."""
        ResultWindow(
            self,
            entry.result,
            None,
            prompt=entry.prompt,
            selected_text=entry.selected_text,
            provider=entry.provider,
            label=entry.label,
            model=entry.model,
            media_missing=getattr(entry, "media", False),
            incomplete=getattr(entry, "incomplete", False),
        )

    def schedule(self, callback, *args) -> bool:
        """Programa una tarea en Tk; devuelve False si el bucle ya está cerrado."""
        try:
            self.root.after(0, callback, *args)
        except (tk.TclError, RuntimeError):
            # Los workers pueden terminar después de cerrar la ventana raíz.
            return False
        return True

    def quit_app(self):
        for module in self.modules:
            module.shutdown()
        self.tray.stop()
        self.tooltip.hide()
        release_single_instance()
        try:
            self.root.quit()
            self.root.destroy()
        except Exception:
            pass
        os._exit(0)

    # ── Callbacks de atajos globales ────────────────────────
    def _on_capture_hotkey(self, error=False):
        self.capture_module.on_hotkey(error=error)

    def _on_picker_hotkey(self, error=False):
        self.capture_module.on_picker_hotkey(error=error)

    def _on_dictate_hotkey(self, error=False):
        self.text_module.on_dictate_hotkey(error=error)

    def _on_launcher_hotkey(self, error=False):
        self.launcher_module.on_hotkey(error=error)

    def _on_hotkey(self, error=False):
        self.text_module.on_hotkey(error=error)

    def _launch_repeat(self, prompt: str, selected: str, hwnd, last: dict):
        self.text_module.launch_repeat(prompt, selected, hwnd, last)

    def _on_repeat_hotkey(self, error=False):
        self.text_module.on_repeat_hotkey(error=error)

    def _notify_hotkey_error(self):
        self.text_module.notify_hotkey_error()

    # ── Portapapeles para captura de selección ──────────────
    def _capture_selected_text(self) -> str:
        """Copia el texto seleccionado y restaura el portapapeles original.

        Se vacía el portapapeles antes de enviar Ctrl+C: así, si no hay
        selección, el resultado es "" en lugar del contenido previo del
        portapapeles. Si el portapapeles contiene datos no textuales
        (p. ej. una imagen), no se borra.
        """
        original_clip = self._safe_paste()
        preserve_non_text = not original_clip and clipboard_has_non_text()
        if not preserve_non_text:
            self._safe_copy("")

        try:
            send_copy()
            return self._wait_for_clipboard(timeout=0.35)
        finally:
            if not preserve_non_text:
                self._safe_copy(original_clip)

    def _wait_for_clipboard(self, timeout: float = 0.35, step: float = 0.05) -> str:
        """Espera (sondeando) a que el portapapeles tenga contenido."""
        for _ in range(max(1, int(timeout / step))):
            time.sleep(step)
            text = self._safe_paste()
            if text:
                return text
        return ""

    def _safe_paste(self) -> str:
        try:
            native = clipboard_paste()
            if native is not None:
                return native
            return pyperclip.paste()
        except Exception:
            log_exception()
            return ""

    def _safe_copy(self, text: str):
        try:
            if clipboard_copy(text):
                return
            pyperclip.copy(text)
        except Exception:
            log_exception()


# ─────────────────────────────────────────────────────────────
# Punto de entrada
# ─────────────────────────────────────────────────────────────
def main():
    """Punto de entrada único con protección de instancia duplicada."""
    if not acquire_single_instance():
        try:
            import tkinter as tk
            from tkinter import messagebox

            tmp = tk.Tk()
            tmp.withdraw()
            messagebox.showinfo(
                APP_NAME, tr("app.already_running", app=APP_NAME)
            )
            tmp.destroy()
        except Exception:
            pass
        return
    setup_logging()
    app = EscribaApp()
    install_tk_hook(app.root)
    app.run()


if __name__ == "__main__":
    main()
