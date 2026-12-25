"""
Escriba — Persistencia de configuración (config.json).

- El archivo vive en %APPDATA%\\Escriba\\config.json (ver constants.CONFIG_DIR).
  Si existe un config.json en la ubicación anterior (junto al .exe) se migra.
- Los secretos (API Keys) se guardan:
    Windows → cifrados con DPAPI (CryptProtectData) dentro de config.json
    macOS   → en el Llavero (config.json no contiene la clave)
    Linux   → en el llavero de la sesión (Secret Service, vía `secret-tool`) si está
              disponible; si no, en texto plano en config.json con permisos 0600
"""

import base64
import ctypes
import json
import locale
import os
import shutil
import sys
import tempfile
import threading
import time

from escriba.core import constants
from escriba.core.constants import DEFAULT_LANGUAGE, GEMINI_DEFAULT_MODEL, SUPPORTED_LANGUAGES
from escriba.core.log import log_exception

# Alias a nivel de módulo (los tests los sustituyen con monkeypatch).
CONFIG_FILE = constants.CONFIG_FILE
LEGACY_CONFIG_FILE = constants.LEGACY_CONFIG_FILE



# ─────────────────────────────────────────────────────────────
# DPAPI (Windows) vía ctypes — sin dependencias externas
# ─────────────────────────────────────────────────────────────
def _dpapi_available() -> bool:
    return sys.platform == "win32"


def _keychain_available() -> bool:
    return sys.platform == "darwin"


def _secret_service_available() -> bool:
    if not sys.platform.startswith("linux"):
        return False
    from escriba.plataforma.linux import secret_service_available
    return secret_service_available()


def secret_service_get(name: str) -> str:
    from escriba.plataforma.linux import secret_service_get as _get
    return _get(name)


def secret_service_set(name: str, value: str):
    from escriba.plataforma.linux import secret_service_set as _set
    _set(name, value)


def keychain_get(name: str) -> str:
    from escriba.plataforma.macos import keychain_get as _get
    return _get(name)


def keychain_set(name: str, value: str):
    from escriba.plataforma.macos import keychain_set as _set
    _set(name, value)


def _dpapi(data: bytes, protect: bool) -> bytes:
    import ctypes.wintypes as wt

    class DATA_BLOB(ctypes.Structure):
        _fields_ = [("cbData", wt.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]

    buf = ctypes.create_string_buffer(data, len(data))
    blob_in = DATA_BLOB(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char)))
    blob_out = DATA_BLOB()
    crypt32 = ctypes.windll.crypt32
    func = crypt32.CryptProtectData if protect else crypt32.CryptUnprotectData
    if not func(ctypes.byref(blob_in), None, None, None, None, 0, ctypes.byref(blob_out)):
        raise OSError("DPAPI: no se pudo procesar la API Key.")
    try:
        return ctypes.string_at(blob_out.pbData, blob_out.cbData)
    finally:
        ctypes.windll.kernel32.LocalFree(blob_out.pbData)


def encrypt_secret(value: str) -> str:
    return base64.b64encode(_dpapi(value.encode("utf-8"), protect=True)).decode("ascii")


def decrypt_secret(value: str) -> str:
    return _dpapi(base64.b64decode(value), protect=False).decode("utf-8")


def _windows_ui_language() -> int | None:
    if sys.platform != "win32":
        return None
    try:
        return ctypes.windll.kernel32.GetUserDefaultUILanguage()
    except Exception:
        return None


def detect_system_language() -> str:
    """Detecta el idioma del sistema operativo ('es' o 'en'); fallback a DEFAULT_LANGUAGE."""
    lang_id = _windows_ui_language()
    if lang_id is not None:
        primary = lang_id & 0x3FF
        if primary == 0x0A:
            return "es"
        if primary == 0x09:
            return "en"
    candidates: list[str] = []
    try:
        loc = locale.getlocale()[0]
        if loc:
            candidates.append(loc)
    except Exception:
        pass
    for var in ("LC_ALL", "LC_MESSAGES", "LANG"):
        val = os.environ.get(var)
        if val:
            candidates.append(val)
    for raw in candidates:
        code = raw.split(".", 1)[0].split("_", 1)[0].split("-", 1)[0].strip().lower()
        if code in SUPPORTED_LANGUAGES:
            return code
    return DEFAULT_LANGUAGE


# ─────────────────────────────────────────────────────────────
# ConfigManager
# ─────────────────────────────────────────────────────────────
class ConfigManager:
    """Lee y escribe la configuración de la app en disco."""

    _cache: dict | None = None
    _secret_service_cache: dict[str, str] = {}  # secretos ya leídos de Secret Service (Linux)
    _migration_failed: set[str] = set()  # secretos que no se pudieron proteger en esta sesión
    _lock = threading.RLock()

    @staticmethod
    def _migrate_legacy_file():
        """Copia el config.json de la ubicación anterior (junto al .exe) si aplica."""
        if (
            not os.path.exists(CONFIG_FILE)
            and os.path.abspath(LEGACY_CONFIG_FILE) != os.path.abspath(CONFIG_FILE)
            and os.path.exists(LEGACY_CONFIG_FILE)
        ):
            try:
                os.makedirs(os.path.dirname(CONFIG_FILE), exist_ok=True)
                shutil.copy2(LEGACY_CONFIG_FILE, CONFIG_FILE)
                if os.name != "nt":
                    os.chmod(CONFIG_FILE, 0o600)
            except OSError:
                pass

    @staticmethod
    def _backup_unreadable_file():
        """Renombra un config.json ilegible a `config.json.corrupt-<fecha>` antes de recrearlo."""
        stamp = time.strftime("%Y%m%d-%H%M%S")
        try:
            backup_path = f"{CONFIG_FILE}.corrupt-{stamp}"
            os.replace(CONFIG_FILE, backup_path)
            if os.name != "nt":
                os.chmod(backup_path, 0o600)
        except OSError:
            pass

    @classmethod
    def load(cls) -> dict:
        with cls._lock:
            if cls._cache is not None:
                return dict(cls._cache)
            cls._migrate_legacy_file()
            if os.path.exists(CONFIG_FILE):
                try:
                    with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                        data = json.load(f)
                    if isinstance(data, dict):
                        if os.name != "nt":
                            try:
                                os.chmod(CONFIG_FILE, 0o600)
                            except OSError:
                                pass
                        cls._cache = data
                        return dict(cls._cache)
                except Exception:
                    log_exception()
                # Ilegible o no es un objeto JSON: se aparta para no perder claves ni ajustes.
                cls._backup_unreadable_file()
            # Primer arranque: crear config por defecto.
            # Escriba se integra al inicio por defecto en las tres plataformas.
            # El usuario puede desactivarlo desde Configuración.
            default_config = {
                "api_key": "",
                "model": GEMINI_DEFAULT_MODEL,
                "autostart": True,
                "language": detect_system_language(),
            }
            cls.save(default_config)
            return dict(default_config)

    @classmethod
    def save(cls, data: dict):
        with cls._lock:
            new_cache = dict(data)
            directory = os.path.dirname(CONFIG_FILE)
            if directory:
                os.makedirs(directory, exist_ok=True)
            fd, tmp_path = tempfile.mkstemp(
                prefix=".config_", suffix=".tmp", dir=directory or "."
            )
            try:
                with os.fdopen(fd, "w", encoding="utf-8") as f:
                    json.dump(new_cache, f, indent=2, ensure_ascii=False)
                if os.name != "nt":
                    os.chmod(tmp_path, 0o600)
                os.replace(tmp_path, CONFIG_FILE)
            except Exception:
                try:
                    os.unlink(tmp_path)
                except OSError:
                    pass
                raise
            # La caché solo refleja cambios que ya llegaron al archivo definitivo.
            cls._cache = new_cache

    @classmethod
    def get(cls, key: str, default=None):
        return cls.load().get(key, default)

    @classmethod
    def set(cls, key: str, value):
        with cls._lock:
            data = cls.load()
            data[key] = value
            cls.save(data)

    # ── Secretos (cifrados con DPAPI en Windows) ────────────
    # Cada secreto `name` se guarda como `name_enc` (DPAPI, Windows), en el
    # Llavero con la marca `name_keychain` (macOS), en Secret Service con la marca
    # `name_secret_service` (Linux) o como `name` en texto plano.
    @classmethod
    def get_secret(cls, name: str) -> str:
        with cls._lock:
            data = cls.load()
            if _keychain_available() and data.get(f"{name}_keychain"):
                try:
                    return keychain_get(name)
                except Exception:
                    log_exception()
                    return ""
            if data.get(f"{name}_secret_service"):
                # Se cachea en memoria: cada lectura lanzaría `secret-tool`.
                if name not in cls._secret_service_cache:
                    try:
                        value = secret_service_get(name) if _secret_service_available() else ""
                    except Exception:
                        log_exception()
                        return ""
                    cls._secret_service_cache[name] = value
                return cls._secret_service_cache[name]
            encrypted = data.get(f"{name}_enc")
            if encrypted:
                try:
                    return decrypt_secret(encrypted)
                except Exception:
                    log_exception()
                    return ""
            plain = data.get(name, "") or ""
            # Migración: un secreto guardado en texto plano se protege en cuanto se lee.
            # Si ya falló en esta sesión no se reintenta: cada intento lanzaría un proceso
            # (`secret-tool`/`security`) en cada lectura de la clave.
            if (
                plain
                and name not in cls._migration_failed
                and (_dpapi_available() or _keychain_available() or _secret_service_available())
            ):
                try:
                    cls.set_secret(name, plain)
                except Exception:
                    log_exception()
                    cls._migration_failed.add(name)
                else:
                    if cls.load().get(name):  # Secret Service falló y quedó en texto plano
                        cls._migration_failed.add(name)
            return plain

    @classmethod
    def set_secret(cls, name: str, value: str):
        with cls._lock:
            data = cls.load()
            value = (value or "").strip()
            data.pop(f"{name}_enc", None)
            data.pop(f"{name}_keychain", None)
            had_secret_service = bool(data.pop(f"{name}_secret_service", None))
            cls._secret_service_cache.pop(name, None)
            if _keychain_available():
                keychain_set(name, value)
                data[name] = ""
                if value:
                    data[f"{name}_keychain"] = True  # marca: el valor está en el Llavero
            elif value and _dpapi_available():
                data[f"{name}_enc"] = encrypt_secret(value)
                data[name] = ""
            elif _secret_service_available() and (value or had_secret_service):
                try:
                    secret_service_set(name, value)
                    data[name] = ""
                    if value:
                        data[f"{name}_secret_service"] = True  # marca: el valor está en Secret Service
                except Exception:
                    # Llavero bloqueado o sin demonio: respaldo en config.json (chmod 0600)
                    log_exception()
                    data[name] = value
            else:
                data[name] = value
            cls.save(data)

    @classmethod
    def get_api_key(cls) -> str:
        """API Key de Google Gemini."""
        return cls.get_secret("api_key")

    @classmethod
    def set_api_key(cls, key: str):
        cls.set_secret("api_key", key)

    @classmethod
    def get_openai_api_key(cls) -> str:
        """API Key del proveedor compatible con OpenAI (opcional para Ollama)."""
        return cls.get_secret("openai_api_key")

    @classmethod
    def set_openai_api_key(cls, key: str):
        cls.set_secret("openai_api_key", key)

    @classmethod
    def is_configured(cls) -> bool:
        return bool(cls.get_api_key().strip())

    @classmethod
    def get_model(cls) -> str:
        return cls.get("model", GEMINI_DEFAULT_MODEL)

    @classmethod
    def set_model(cls, model_name: str):
        cls.set("model", model_name)

    @classmethod
    def get_language(cls) -> str:
        lang = str(cls.get("language", "") or "").strip().lower()
        return lang if lang in SUPPORTED_LANGUAGES else DEFAULT_LANGUAGE

    @classmethod
    def set_language(cls, lang: str):
        clean = str(lang or "").strip().lower()
        cls.set("language", clean if clean in SUPPORTED_LANGUAGES else DEFAULT_LANGUAGE)


def tr(key: str, **kwargs) -> str:
    """Devuelve la cadena traducida según el idioma activo en ConfigManager."""
    return constants.translate(key, lang=ConfigManager.get_language(), **kwargs)

