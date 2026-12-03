import ctypes
import os
import sys
from unittest.mock import MagicMock

# ─────────────────────────────────────────────────────────────
# Permite ejecutar la suite fuera de Windows (CI en Linux, etc.):
# se simulan los módulos exclusivos de Windows ANTES de importar la app.
# ─────────────────────────────────────────────────────────────
if sys.platform != "win32":
    sys.modules.setdefault("winreg", MagicMock())
    if not hasattr(ctypes, "windll"):
        ctypes.windll = MagicMock()
    sys.modules.setdefault("keyboard", MagicMock())
    try:
        import pystray  # noqa: F401
    except Exception:
        sys.modules.setdefault("pystray", MagicMock())

# Algunas imágenes de CI traen Python sin Tk: en ese caso se simula la capa de UI
# (los tests de lógica no la necesitan; la UI se prueba en el runner de Windows).
try:
    import tkinter  # noqa: F401
except ImportError:
    for _mod in ("tkinter", "ttkbootstrap", "ttkbootstrap.constants", "escriba.ui.windows"):
        sys.modules.setdefault(_mod, MagicMock())

# El código vive en src/escriba (paquete `escriba`).
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src"))

import pytest  # noqa: E402
from escriba.core.config import ConfigManager  # noqa: E402


@pytest.fixture(autouse=True)
def reset_config_cache(tmp_path, monkeypatch):
    # Ningún test debe leer ni escribir el config.json real del usuario.
    monkeypatch.setattr("escriba.core.config.CONFIG_FILE", str(tmp_path / "isolated" / "config.json"))
    monkeypatch.setattr("escriba.core.config.LEGACY_CONFIG_FILE", str(tmp_path / "no-legacy" / "config.json"))
    # Nunca tocar el Llavero ni DPAPI reales; los tests que lo necesitan lo simulan.
    monkeypatch.setattr("escriba.core.config._keychain_available", lambda: False)
    monkeypatch.setattr("escriba.core.config._dpapi_available", lambda: False)
    monkeypatch.setattr("escriba.core.config._secret_service_available", lambda: False)
    # Fijar idioma base en tests existentes (independiente del locale del runner).
    monkeypatch.setattr("escriba.core.config._windows_ui_language", lambda: None)
    monkeypatch.setattr("escriba.core.config.locale.getlocale", lambda: ("es_ES", "UTF-8"))
    monkeypatch.setenv("LANG", "es_ES.UTF-8")
    monkeypatch.delenv("LC_ALL", raising=False)
    monkeypatch.delenv("LC_MESSAGES", raising=False)
    ConfigManager._cache = None
    ConfigManager._secret_service_cache = {}
    ConfigManager._migration_failed = set()
    yield
    ConfigManager._cache = None
    ConfigManager._secret_service_cache = {}
    ConfigManager._migration_failed = set()
