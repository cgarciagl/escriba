"""
Escriba — Fachada de la interfaz gráfica.

La UI está repartida en varios módulos; este archivo los reexporta para que
el resto de la app (y código existente) pueda seguir importando desde aquí:

- escriba.ui.common          → paleta _FM_*, helpers, TooltipNotification, ThinkingWindow, SplashBanner
- escriba.ui.settings        → ConfigWindow
- escriba.assistant.menu     → FloatingMenu (paleta de comandos con instrucción libre integrada)
- escriba.launcher.window    → LauncherWindow (lanzador universal)
- escriba.capture.overlay    → ScreenCaptureOverlay, CaptureQuickBar
- escriba.capture.editor     → ImageEditorWindow (editor de anotaciones)
- escriba.assistant.result   → ResultWindow, run_ai_action, start_ai_action
"""

from escriba.ui.common import (  # noqa: F401
    AboutWindow,
    SplashBanner,
    ThinkingWindow,
    TooltipNotification,
    UpdateDialog,
    apply_dark_style,
    center_window,
    fade_window,
    place_near_pointer,
    position_bottom_right,
)
from escriba.capture.overlay import CaptureQuickBar, ScreenCaptureOverlay  # noqa: F401
from escriba.ui.settings import ConfigWindow  # noqa: F401
from escriba.capture.editor import ImageEditorWindow  # noqa: F401
from escriba.launcher.window import LauncherWindow  # noqa: F401
from escriba.assistant.menu import FloatingMenu  # noqa: F401
from escriba.assistant.result import ResultWindow, run_ai_action, start_ai_action  # noqa: F401
