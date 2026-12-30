"""
Escriba — Controladores de ciclo de vida de módulos de la suite y actualizaciones.

Encapsula el ciclo de vida explícito de cada pilar (asistente de texto, lanzador
universal + historial de portapapeles, captura/editor de pantalla) y del
comprobador de actualizaciones para mantener `EscribaApp` ligero.
"""

from __future__ import annotations

import sys
from concurrent.futures import ThreadPoolExecutor
from typing import TYPE_CHECKING

from escriba.assistant.actions import expand_prompt_vars
from escriba.core.config import ConfigManager, tr
from escriba.core.constants import (
    APP_NAME,
    APP_VERSION,
    DEFAULT_CAPTURE_ACTION,
    DEFAULT_CAPTURE_HOTKEY,
    DEFAULT_DICTATE_HOTKEY,
    DEFAULT_LAUNCHER_HOTKEY,
    DEFAULT_PICKER_HOTKEY,
    DEFAULT_REPEAT_HOTKEY,
)
from escriba.core.log import log_event, log_exception

if TYPE_CHECKING:
    from escriba.app import EscribaApp
    from escriba.core.updater import ReleaseInfo

# La app vive días en la bandeja: cada hora revisa si ya tocan las 24 h de la comprobación.
_UPDATE_RECHECK_MS = 60 * 60 * 1000
_LAUNCHER_PRELOAD_MS = 2500
_CLIPBOARD_POLL_MS = 1500
_WALLPAPER_START_MS = 3000
_WALLPAPER_CHECK_MS = 3000    # entre comprobaciones de que la animación sigue en marcha
_WALLPAPER_CHECKS = 9         # hasta después de agotar los reintentos de `wallpaper.ejecutar`

# Prompts de las herramientas de imagen (la respuesta respeta el idioma salvo en OCR).
OCR_PROMPT = (
    "Extract all the text visible in the image exactly as written, in its original language. "
    "Preserve line breaks, lists and paragraph order; render tables as Markdown tables. "
    "Return ONLY the extracted text, with no introduction or comments."
)
ASK_IMAGE_PROMPT = (
    "Analiza la imagen adjunta (una captura de pantalla) y responde a la petición del usuario "
    "de forma clara, directa y concisa."
)


def _escriba():
    """Devuelve el módulo `escriba.app` para respetar parches de tests sobre `escriba.app.*`."""
    mod = sys.modules.get("escriba.app")
    if mod is None:
        from escriba import app as mod
    return mod


def _hotkey_error_text(label: str) -> str:
    """Aviso de atajo no registrado; en macOS explica el permiso si es la causa."""
    from escriba.plataforma import hotkey_error_message

    log_event(f"No se pudo registrar el atajo global: {label}")
    return hotkey_error_message(label)


def resolve_hotkey(value, default: str) -> str:
    """Normaliza un atajo configurado: `None` (sin configurar) usa el predeterminado y `""` lo desactiva."""
    if value is None:
        value = default
    return str(value).strip()


def configured_hotkey(key: str, default: str) -> str:
    """Atajo vigente de `config.json` para `key`, ya normalizado con `resolve_hotkey`."""
    return resolve_hotkey(_escriba().ConfigManager.get(key), default)


def is_module_enabled(config: dict | None, key: str, default: bool = True) -> bool:
    """Indica si un módulo o función opcional está activado en `config` o `ConfigManager`."""
    if config is None:
        mod = sys.modules.get("escriba.app")
        cfg_mgr = mod.ConfigManager if mod is not None else ConfigManager
        val = cfg_mgr.get(key, default)
    else:
        val = config.get(key, default)
    return default if val is None else bool(val)


def _optional_hotkey(config: dict | None, key: str, default: str, override=None) -> str:
    """Atajo opcional (cuentagotas, dictado): override > config > predeterminado."""
    if override is not None:
        return resolve_hotkey(override, default)
    raw = config.get(key) if config is not None else _escriba().ConfigManager.get(key)
    return resolve_hotkey(raw, default)


def _secondary_default(key: str, fallback: str) -> str:
    """Lee el atajo predeterminado desde `escriba._SECONDARY_HOTKEYS` (respetando parches)."""
    for sec_key, sec_default in _escriba()._SECONDARY_HOTKEYS:
        if sec_key == key:
            return sec_default
    return fallback


class SuiteModule:
    """Interfaz base de ciclo de vida para un módulo de la suite Escriba."""

    name: str = ""
    config_key: str | None = None

    def __init__(self, app: EscribaApp):
        self.app = app

    def is_enabled(self, config: dict | None = None) -> bool:
        if not self.config_key:
            return True
        return is_module_enabled(config, self.config_key, True)

    def start_hotkeys(self, config: dict, **overrides):
        """Registra los atajos globales del módulo si está activo."""

    def stop_hotkeys(self):
        """Detiene los listeners de atajos globales del módulo."""

    def start_background(self, config: dict):
        """Inicia tareas en segundo plano del módulo si está activo."""

    def stop_background(self):
        """Detiene y cancela tareas en segundo plano del módulo."""

    def reload(self, config: dict | None = None):
        """Aplica cambios de configuración en caliente."""

    def shutdown(self):
        """Limpieza completa al cerrar la aplicación."""
        self.stop_hotkeys()
        self.stop_background()


class TextAssistantModule(SuiteModule):
    """Pilar 1: asistente de texto con IA (atajo principal + repetir última acción)."""

    name = "text_assistant"
    config_key = None

    def __init__(self, app: EscribaApp):
        super().__init__(app)
        self.last_action: dict | None = None

    def start_hotkeys(
        self, config: dict | None, hotkey_override=None, repeat_override=None, dictate_override=None,
    ):
        if hotkey_override is None:
            primary = config.get("hotkey") if config is not None else _escriba().ConfigManager.get("hotkey")
        else:
            primary = hotkey_override
        self.app.hotkey.start(primary)
        default_rep = _secondary_default("repeat_hotkey", DEFAULT_REPEAT_HOTKEY)
        if repeat_override is None:
            raw_rep = config.get("repeat_hotkey") if config is not None else _escriba().ConfigManager.get("repeat_hotkey")
            combo = resolve_hotkey(raw_rep, default_rep)
        else:
            combo = resolve_hotkey(repeat_override, default_rep)
        if combo:
            self.app.repeat_hotkey.start(combo)
        dictate = _optional_hotkey(config, "dictate_hotkey", DEFAULT_DICTATE_HOTKEY, dictate_override)
        if dictate and hasattr(self.app, "dictate_hotkey"):
            self.app.dictate_hotkey.start(dictate)

    def stop_hotkeys(self):
        self.app.hotkey.stop()
        self.app.repeat_hotkey.stop()
        if hasattr(self.app, "dictate_hotkey"):
            self.app.dictate_hotkey.stop()

    def on_dictate_hotkey(self, error: bool = False):
        """Atajo de dictado: empieza a grabar o, si ya graba, detiene y transcribe."""
        if error:
            chk = configured_hotkey("dictate_hotkey", DEFAULT_DICTATE_HOTKEY)
            lbl = _escriba().format_hotkey_label(chk) if chk else chk
            self.app.schedule(self.app.tooltip.show, _hotkey_error_text(lbl), "danger", 6000)
            return
        dictation = getattr(self.app, "dictation", None)
        if dictation is not None and dictation.recorder is not None and dictation.recorder.recording:
            self.app.schedule(dictation.finish)
            return
        hwnd = _escriba().get_foreground_window()
        self.app.schedule(self.app.start_dictation, hwnd)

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
        """Guarda la última acción ejecutada para el atajo de repetición rápida."""
        self.last_action = {
            "prompt": prompt,
            "label": label,
            "auto_replace": auto_replace,
            "model": model,
            "temperature": temperature,
            "strip_markdown": strip_markdown,
            "apply_language": apply_language,
        }

    def on_hotkey(self, error: bool = False):
        """Ejecutado al detectar el atajo global principal."""
        if error:
            self.notify_hotkey_error()
            return
        if not self.app._lock.acquire(blocking=False):
            return
        try:
            selected = self.app._capture_selected_text()
            self.app.schedule(self.app.floating_menu.show, selected)
        finally:
            self.app._lock.release()

    def launch_repeat(self, prompt: str, selected: str, hwnd, last: dict):
        kwargs = {}
        if last.get("model"):
            kwargs["model"] = last["model"]
        if last.get("temperature") is not None:
            kwargs["temperature"] = last["temperature"]
        if last.get("strip_markdown"):
            kwargs["strip_markdown"] = True
        if "apply_language" in last:
            kwargs["apply_language"] = last["apply_language"]
        _escriba().start_ai_action(
            self.app,
            prompt,
            selected,
            hwnd,
            last["label"],
            auto_replace=bool(last.get("auto_replace")),
            **kwargs,
        )

    def on_repeat_hotkey(self, error: bool = False):
        """Reejecuta la última acción sobre la selección actual sin abrir el menú."""
        mod = _escriba()
        if error:
            rep_hk = configured_hotkey("repeat_hotkey", DEFAULT_REPEAT_HOTKEY)
            lbl = mod.format_hotkey_label(rep_hk) if rep_hk else tr("hotkey.repeat_fallback")
            self.app.schedule(self.app.tooltip.show, _hotkey_error_text(lbl), "danger", 6000)
            return
        if not self.app._lock.acquire(blocking=False):
            return
        try:
            hwnd = mod.get_foreground_window()
            selected = self.app._capture_selected_text()
            last = self.last_action
            if not last:
                self.app.schedule(self.app.floating_menu.show, selected)
                return
            app_name = mod.get_foreground_app_name(hwnd)
            expanded = expand_prompt_vars(last["prompt"], extra_vars={"app": app_name})
            self.app.schedule(self.app._launch_repeat, expanded, selected, hwnd, last)
        finally:
            self.app._lock.release()

    def notify_hotkey_error(self):
        hk = _escriba().active_hotkey_label()
        self.app.schedule(self.app.tooltip.show, _hotkey_error_text(hk), "danger", 6000)

    def shutdown(self):
        super().shutdown()
        self.app.floating_menu.hide()


class LauncherModule(SuiteModule):
    """Pilar 2: lanzador universal + precarga de apps + historial de portapapeles (`cb`)."""

    name = "launcher"
    config_key = "module_launcher_enabled"

    def __init__(self, app: EscribaApp):
        super().__init__(app)
        self._preload_after_id = None
        self._poll_after_id = None

    def is_clipboard_history_enabled(self, config: dict | None = None) -> bool:
        """El historial del portapapeles solo corre si el lanzador y el historial están activos."""
        return self.is_enabled(config) and is_module_enabled(config, "clipboard_history_enabled", True)

    def start_hotkeys(self, config: dict, hotkey_override=None):
        if not self.is_enabled(config):
            return
        default_lhk = _secondary_default("launcher_hotkey", DEFAULT_LAUNCHER_HOTKEY)
        if hotkey_override is None:
            raw = config.get("launcher_hotkey") if config is not None else _escriba().ConfigManager.get("launcher_hotkey")
            combo = resolve_hotkey(raw, default_lhk)
        else:
            combo = resolve_hotkey(hotkey_override, default_lhk)
        if combo:
            self.app.launcher_hotkey.start(combo)

    def stop_hotkeys(self):
        self.app.launcher_hotkey.stop()

    def start_background(self, config: dict | None = None):
        self.stop_background()
        if self.is_enabled(config):
            self._preload_after_id = self.app.root.after(
                _LAUNCHER_PRELOAD_MS, self.app.launcher.preload_apps
            )
        if self.is_clipboard_history_enabled(config):
            self._poll_after_id = self.app.root.after(
                _CLIPBOARD_POLL_MS, self.app._poll_clipboard
            )

    def stop_background(self, clear_clipboard: bool = False):
        for attr in ("_preload_after_id", "_poll_after_id"):
            after_id = getattr(self, attr, None)
            setattr(self, attr, None)
            if after_id is not None:
                try:
                    self.app.root.after_cancel(after_id)
                except Exception:
                    pass
        self._last_clip_text = None
        if clear_clipboard:
            self.app.clipboard_history.clear()

    def poll_clipboard(self):
        """Registra periódicamente el texto copiado en el historial en memoria (`cb`).

        Omite lo que los gestores de contraseñas marcan como privado. La marca solo se
        comprueba cuando cambia el texto copiado (en Linux supone lanzar un proceso).
        """
        self._poll_after_id = None
        if not self.is_clipboard_history_enabled():
            return
        mod = _escriba()
        try:
            if not self.app._lock.locked() and not mod.clipboard_has_non_text():
                current = mod.clipboard_paste()
                if current is None:
                    current = mod.pyperclip.paste()
                if (
                    isinstance(current, str)
                    and current.strip()
                    and current != getattr(self, "_last_clip_text", None)
                ):
                    self._last_clip_text = current
                    if not mod.clipboard_is_sensitive():
                        self.app.clipboard_history.record(current)
        except Exception:
            log_exception()
        try:
            self._poll_after_id = self.app.root.after(
                _CLIPBOARD_POLL_MS, self.app._poll_clipboard
            )
        except Exception:
            pass

    def open_launcher(self):
        if not self.is_enabled():
            return
        self.app.launcher.show()

    def on_hotkey(self, error: bool = False):
        """Ejecutado al detectar el atajo del lanzador."""
        mod = _escriba()
        if error:
            lhk = configured_hotkey("launcher_hotkey", DEFAULT_LAUNCHER_HOTKEY)
            lbl = mod.format_hotkey_label(lhk) if lhk else tr("hotkey.launcher_fallback")
            self.app.schedule(self.app.tooltip.show, _hotkey_error_text(lbl), "danger", 6000)
            return
        if not self.is_enabled():
            return
        self.app.schedule(self.app.launcher.toggle)

    def reload(self, config: dict | None = None):
        enabled = self.is_enabled(config)
        clip_enabled = self.is_clipboard_history_enabled(config)
        self.stop_background(clear_clipboard=not clip_enabled)
        if not enabled:
            self.app.launcher.hide()
            return
        self.start_background(config)

    def shutdown(self):
        super().shutdown()
        self.app.launcher.hide()


class CaptureModule(SuiteModule):
    """Pilar 3: captura de región de pantalla y editor de anotaciones."""

    name = "capture"
    config_key = "module_capture_enabled"

    def start_hotkeys(self, config: dict, hotkey_override=None, picker_override=None):
        if not self.is_enabled(config):
            return
        picker = _optional_hotkey(config, "picker_hotkey", DEFAULT_PICKER_HOTKEY, picker_override)
        if picker and hasattr(self.app, "picker_hotkey"):
            self.app.picker_hotkey.start(picker)
        default_chk = _secondary_default("capture_hotkey", DEFAULT_CAPTURE_HOTKEY)
        if hotkey_override is None:
            raw = config.get("capture_hotkey") if config is not None else _escriba().ConfigManager.get("capture_hotkey")
            combo = resolve_hotkey(raw, default_chk)
        else:
            combo = resolve_hotkey(hotkey_override, default_chk)
        if combo:
            self.app.capture_hotkey.start(combo)

    def stop_hotkeys(self):
        self.app.capture_hotkey.stop()
        if hasattr(self.app, "picker_hotkey"):
            self.app.picker_hotkey.stop()

    def on_picker_hotkey(self, error: bool = False):
        """Atajo del cuentagotas de color."""
        if error:
            chk = configured_hotkey("picker_hotkey", DEFAULT_PICKER_HOTKEY)
            lbl = _escriba().format_hotkey_label(chk) if chk else chk
            self.app.schedule(self.app.tooltip.show, _hotkey_error_text(lbl), "danger", 6000)
            return
        if self.is_enabled():
            self.app.schedule(self.app.start_color_picker)

    def start_screen_capture(self):
        """Inicia la captura de región de pantalla estilo Greenshot."""
        if not self.is_enabled():
            return
        mod = _escriba()
        self.app.capture_quick_bar.hide()
        if self.app._capture_overlay and self.app._capture_overlay.window:
            return
        self.app._capture_overlay = mod.ScreenCaptureOverlay(
            self.app.root,
            on_captured=self.app._on_region_captured,
            on_error=lambda err: self.app.tooltip.show(tr("capture.error", error=err), "danger", 5000),
        )
        self.app._capture_overlay.start()

    def on_region_captured(self, image, anchor_x: int, anchor_y: int):
        mod = _escriba()
        mod.copy_image_to_clipboard(image)
        mode = str(mod.ConfigManager.get("capture_after_action", DEFAULT_CAPTURE_ACTION) or "menu")
        w, h = image.size
        if mode == "editor":
            self.app.image_editor.show(image)
            self.app.tooltip.show(tr("capture.copied", w=w, h=h), "success", 3000)
        elif mode == "copy":
            self.app.tooltip.show(
                tr("capture.copied", w=w, h=h),
                "success",
                5500,
                action=(tr("capture.edit_btn"), lambda: self.app.open_image_editor(image)),
            )
        else:
            self.app.capture_quick_bar.show(image, anchor_x, anchor_y)

    def open_image_editor(self, image=None):
        """Abre el editor de anotaciones de imágenes."""
        if not self.is_enabled():
            return
        self.app.image_editor.show(image)

    # ── Herramientas sobre una captura ──────────────────────
    def _ai_ready(self) -> bool:
        from escriba.assistant.ai_clients import is_ready

        if is_ready():
            return True
        self.app.tooltip.show(
            tr("menu.not_configured"), "warning", duration=None,
            action=(tr("menu.open_config"), self.app.open_config),
        )
        return False

    def extract_text(self, image):
        """OCR con el modelo de IA (multimodal): el texto de la imagen en `ResultWindow`."""
        if image is None or not self._ai_ready():
            return
        from escriba.assistant.ai_clients import image_attachment
        from escriba.assistant.result import start_ai_action

        start_ai_action(
            self.app, OCR_PROMPT, tr("capture.ocr_user"), None, tr("capture.ocr_label"),
            status=tr("capture.ocr_status"), attachments=[image_attachment(image)],
            temperature=0.0, apply_language=False,
        )

    def ask_about_image(self, image, question: str | None = None):
        """Pregunta libre sobre la imagen (pide la pregunta si no se pasa)."""
        if image is None or not self._ai_ready():
            return
        if question is None:
            values = self.app.floating_menu._ask_prompt_inputs(
                tr("capture.ask_title"), [tr("capture.ask_field")],
            )
            question = (values or {}).get(tr("capture.ask_field"), "")
        question = (question or "").strip()
        if not question:
            return
        from escriba.assistant.ai_clients import image_attachment
        from escriba.assistant.result import start_ai_action

        start_ai_action(
            self.app, ASK_IMAGE_PROMPT, question, None, f"🖼  {question[:40]}",
            attachments=[image_attachment(image)],
        )

    def pin_image(self, image, x: int | None = None, y: int | None = None):
        """Fija la imagen en pantalla como ventana flotante siempre visible."""
        if image is None:
            return
        from escriba.capture.tools import PinnedImageWindow

        self.app.pinned_images.append(PinnedImageWindow(self.app, image, x, y))

    def start_color_picker(self):
        """Cuentagotas: copia el color en HEX del píxel elegido."""
        if not self.is_enabled():
            # Desde el lanzador se puede pedir con el módulo apagado: avisar en vez de no hacer nada.
            self.app.tooltip.show(tr("picker.capture_disabled"), "warning", 4000)
            return
        current = getattr(self.app, "_color_picker", None)
        if current is not None and getattr(current, "is_active", lambda: False)():
            return  # ya hay un cuentagotas abierto (o a punto de abrirse)
        from escriba.capture.tools import ColorPickerOverlay

        def picked(hex_code: str, rgb: tuple[int, int, int]):
            self.app._safe_copy(hex_code)
            r, g, b = rgb
            self.app.tooltip.show(
                tr("picker.copied", hex=hex_code, rgb=f"rgb({r}, {g}, {b})"), "success", 4500,
            )

        self.app._color_picker = ColorPickerOverlay(
            self.app.root, picked,
            on_error=lambda err: self.app.tooltip.show(tr("capture.error", error=err), "danger", 5000),
        )
        self.app.root.after(150, self.app._color_picker.start)

    def on_hotkey(self, error: bool = False):
        """Ejecutado al detectar el atajo de captura de pantalla."""
        mod = _escriba()
        if error:
            chk = configured_hotkey("capture_hotkey", DEFAULT_CAPTURE_HOTKEY)
            lbl = mod.format_hotkey_label(chk) if chk else tr("hotkey.capture_fallback")
            self.app.schedule(self.app.tooltip.show, _hotkey_error_text(lbl), "danger", 6000)
            return
        if not self.is_enabled():
            return
        self.app.schedule(self.app.start_screen_capture)

    def reload(self, config: dict | None = None):
        if not self.is_enabled(config):
            self.app.capture_quick_bar.hide()

    def shutdown(self):
        super().shutdown()
        self.app.capture_quick_bar.hide()


class WallpaperModule(SuiteModule):
    """Fondo de escritorio animado (experimental): efecto elegido en `wallpaper_effect`."""

    name = "wallpaper"

    def __init__(self, app: EscribaApp):
        super().__init__(app)
        from escriba.plataforma.wallpaper import ProcesoFondo

        self.proceso = ProcesoFondo()
        self._after_id = self._lanzado = None
        # Un solo hilo: los cambios seguidos se aplican en orden y sin bloquear la UI.
        self._hilo = ThreadPoolExecutor(1, thread_name_prefix="fondo")

    @staticmethod
    def is_available() -> bool:
        from escriba.plataforma.wallpaper import motivo_sin_soporte

        return not motivo_sin_soporte()

    @staticmethod
    def effect() -> str:
        """Efecto guardado, o "" si está desactivado."""
        from escriba.plataforma.wallpaper import EFECTOS

        value = _escriba().ConfigManager.get("wallpaper_effect", "")
        return value if value in EFECTOS else ""

    def set_effect(self, effect: str):
        """Guarda y aplica el efecto (desde Configuración o la bandeja)."""
        _escriba().ConfigManager.set("wallpaper_effect", effect)
        self._apply(effect)
        self.app.tray.refresh()

    def start_background(self, config: dict):
        if self.is_available() and self.effect():
            self._after_id = self.app.root.after(_WALLPAPER_START_MS, lambda: self._apply(self.effect()))

    def stop_background(self):
        self._cancel()

    def _cancel(self):
        after_id, self._after_id = self._after_id, None
        if after_id is not None:
            try:
                self.app.root.after_cancel(after_id)
            except Exception:
                pass

    def _apply(self, effect: str):
        if not self.is_available():
            return
        self._cancel()
        self._lanzado = self._hilo.submit(self._run, effect)
        if effect:
            self._after_id = self.app.root.after(_WALLPAPER_CHECK_MS, self._check)

    def _run(self, effect: str):
        try:
            self.proceso.aplicar(effect)
        except Exception:
            log_exception()

    def _check(self, restantes: int = _WALLPAPER_CHECKS):
        """Avisa si la animación no llegó a quedarse en marcha (sin GPU compatible, sin Explorador…)."""
        self._after_id = None
        if not self.effect():
            return
        cambiando = self._lanzado is not None and not self._lanzado.done()
        if cambiando or self.proceso.activo():
            if restantes > 1:
                self._after_id = self.app.root.after(_WALLPAPER_CHECK_MS, lambda: self._check(restantes - 1))
        elif self.proceso.sin_soporte():
            # Este escritorio no lo permite: se desactiva para no volver a avisar en cada arranque.
            _escriba().ConfigManager.set("wallpaper_effect", "")
            self.app.tray.refresh()
            self.app.tooltip.show(tr("wallpaper.unsupported"), "danger", 8000)
        else:
            self.app.tooltip.show(tr("wallpaper.error"), "danger", 6000)

    def shutdown(self):
        """Detiene la animación antes de salir: al actualizar, un proceso vivo bloquearía el .exe."""
        super().shutdown()
        if self.is_available():
            try:
                self._hilo.submit(self.proceso.detener).result(timeout=15)
            except Exception:
                log_exception()


class UpdateController:
    """Gestiona la comprobación periódica/manual y descarga de actualizaciones."""

    def __init__(self, app: EscribaApp):
        self.app = app

    def maybe_check_updates(self):
        """Comprueba si hay una nueva versión en GitHub (como máximo cada 24 h)."""
        mod = _escriba()
        self.app.root.after(_UPDATE_RECHECK_MS, self.app._maybe_check_updates)
        if not mod.should_auto_check():
            return

        def task():
            info, _ = mod.check_for_update()
            if info:
                self.app.schedule(self.app._notify_update, info)

        mod.threading.Thread(target=task, daemon=True).start()

    def check_updates_now(self):
        """Comprobación manual desde la bandeja: siempre informa del resultado."""
        mod = _escriba()

        def task():
            info, error = mod.check_for_update()
            if info:
                self.app.schedule(self.app._notify_update, info)
            elif error:
                self.app.schedule(self.app.tooltip.show, tr("update.check_failed", error=error), "danger")
            else:
                self.app.schedule(
                    self.app.tooltip.show,
                    tr("update.up_to_date", app=APP_NAME, version=APP_VERSION),
                    "success",
                )

        mod.threading.Thread(target=task, daemon=True).start()

    def show_update_dialog(self, info: ReleaseInfo | None = None):
        """Abre el diálogo con las novedades y el botón de instalar."""
        mod = _escriba()
        info = info or self.app.pending_update
        if not info:
            return
        mod.UpdateDialog(
            self.app.root,
            info,
            on_confirm=lambda: self.app.start_update(info),
            can_install=mod.can_auto_install(info),
        ).show()

    def notify_update(self, info: ReleaseInfo):
        """Avisa de la versión nueva y deja la opción de instalarla en la bandeja."""
        mod = _escriba()
        self.app.pending_update = info
        self.app.tray.refresh()
        msg = tr("update.available_notify", app=APP_NAME, version=info.version, current=APP_VERSION)
        if mod.can_auto_install(info):
            action = (tr("update.now"), lambda: self.app.start_update(info))
        else:
            action = (tr("update.view_notes"), lambda: self.app.show_update_dialog(info))
        self.app.tooltip.show(msg, "info", duration=None, action=action)

    def start_update(self, info: ReleaseInfo):
        """Descarga la actualización con barra de progreso y reinicia la app."""
        mod = _escriba()
        if not mod.can_auto_install(info):
            mod.webbrowser.open(info.html_url)
            return

        cancel_event = mod.threading.Event()
        thinking = mod.ThinkingWindow(
            self.app.root,
            tr("update.downloading", app=APP_NAME, version=info.version),
            on_cancel=cancel_event.set,
        )

        def on_progress(pct: int | None):
            if pct is not None:
                self.app.schedule(
                    thinking.update_status,
                    tr("update.downloading_pct", app=APP_NAME, version=info.version, pct=pct),
                )

        def task():
            try:
                prepared = mod.download_and_prepare(
                    info, on_progress=on_progress, cancel_event=cancel_event
                )
            except mod.UpdateCancelled:
                self.app.schedule(thinking.close)
                return
            except Exception as exc:
                log_exception()
                self.app.schedule(self._on_update_error, thinking, info, str(exc))
                return

            def finish():
                thinking.close()
                try:
                    mod.apply_update_and_restart(prepared, on_quit=self.app.quit_app)
                except Exception as exc:
                    log_exception()
                    self._on_update_error(None, info, str(exc))

            self.app.schedule(finish)

        mod.threading.Thread(target=task, daemon=True).start()

    def _on_update_error(self, thinking, info: ReleaseInfo, error: str):
        mod = _escriba()
        if thinking:
            thinking.close()
        self.app.tooltip.show(
            tr("update.error", error=error),
            "danger",
            action=(tr("update.open_download"), lambda: mod.webbrowser.open(info.html_url)),
        )
