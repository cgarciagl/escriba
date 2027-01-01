"""
Escriba — Constantes globales y definiciones de acciones IA.
"""

import os
import sys

# Re-exportado desde escriba.core.i18n por compatibilidad con imports existentes
from escriba.core.i18n import (  # noqa: F401
    AI_LANGUAGE_INSTRUCTIONS,
    DEFAULT_LANGUAGE,
    LANGUAGE_LABELS,
    SUPPORTED_LANGUAGES,
    TRANSLATIONS,
    translate,
)


# ─────────────────────────────────────────────────────────────
# Rutas base — funciona tanto en .py como en .exe compilado
# ─────────────────────────────────────────────────────────────
# Paquete `escriba` (src/escriba) y script de arranque en desarrollo (python src/escriba)
PACKAGE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MAIN_SCRIPT = os.path.join(PACKAGE_DIR, "__main__.py")

if getattr(sys, "frozen", False):
    BASE_DIR = os.path.dirname(sys.executable)
    RESOURCE_DIR = getattr(sys, "_MEIPASS", BASE_DIR)
else:
    # Raíz del repositorio (src/escriba/core → raíz) y recursos gráficos en assets/
    BASE_DIR = os.path.dirname(os.path.dirname(PACKAGE_DIR))
    RESOURCE_DIR = os.path.join(BASE_DIR, "assets")


# ─────────────────────────────────────────────────────────────
# Constantes de la aplicación
# ─────────────────────────────────────────────────────────────
APP_NAME              = "Escriba"
APP_VERSION           = "1.8.0"
GITHUB_REPO           = "cgarciagl/escriba"
UPDATE_CHECK_INTERVAL = 86400  # 24 horas en segundos
STARTUP_KEY           = r"Software\Microsoft\Windows\CurrentVersion\Run"
if sys.platform == "darwin":
    DEFAULT_HOTKEY = "Ctrl+Cmd+E"
    HOTKEY_PRESETS = ["Ctrl+Cmd+E", "Ctrl+Cmd+Space", "Ctrl+Shift+E", "Ctrl+Alt+E"]
    DEFAULT_REPEAT_HOTKEY = ""
    REPEAT_HOTKEY_PRESETS = ["", "Ctrl+Cmd+R", "Ctrl+Shift+R", "Ctrl+Alt+R"]
    DEFAULT_LAUNCHER_HOTKEY = "Alt+Space"
    LAUNCHER_HOTKEY_PRESETS = ["Alt+Space", "Ctrl+Shift+Space", "Cmd+Shift+Space", "Ctrl+Space", ""]
    DEFAULT_CAPTURE_HOTKEY = "Ctrl+Shift+4"
    CAPTURE_HOTKEY_PRESETS = ["Ctrl+Shift+4", "Ctrl+Cmd+4", "Ctrl+Alt+S", ""]
    PICKER_HOTKEY_PRESETS = ["", "Ctrl+Cmd+C", "Ctrl+Alt+C", "Ctrl+Shift+C"]
    DICTATE_HOTKEY_PRESETS = ["", "Ctrl+Cmd+D", "Ctrl+Alt+D", "Ctrl+Shift+D"]
elif sys.platform == "win32":
    DEFAULT_HOTKEY = "Win+Alt+E"
    HOTKEY_PRESETS = ["Win+Alt+E", "Ctrl+Alt+E", "Ctrl+Shift+E", "Win+Shift+E"]
    DEFAULT_REPEAT_HOTKEY = ""
    REPEAT_HOTKEY_PRESETS = ["", "Ctrl+Alt+R", "Ctrl+Shift+R", "Win+Shift+R"]
    DEFAULT_LAUNCHER_HOTKEY = "Alt+Space"
    LAUNCHER_HOTKEY_PRESETS = ["Alt+Space", "Ctrl+Space", "Win+Space", ""]
    DEFAULT_CAPTURE_HOTKEY = "Alt+PrintScreen"
    CAPTURE_HOTKEY_PRESETS = ["Alt+PrintScreen", "PrintScreen", "Ctrl+PrintScreen", "Ctrl+Shift+S", ""]
    PICKER_HOTKEY_PRESETS = ["", "Win+Shift+C", "Ctrl+Alt+C", "Ctrl+Shift+C"]
    DICTATE_HOTKEY_PRESETS = ["", "Win+Alt+D", "Ctrl+Alt+D", "Ctrl+Shift+D"]
else:
    DEFAULT_HOTKEY = "Ctrl+Alt+E"
    HOTKEY_PRESETS = ["Ctrl+Alt+E", "Ctrl+Shift+E", "Super+Alt+E", "Ctrl+Alt+Space"]
    DEFAULT_REPEAT_HOTKEY = ""
    REPEAT_HOTKEY_PRESETS = ["", "Ctrl+Alt+R", "Ctrl+Shift+R", "Super+Alt+R"]
    DEFAULT_LAUNCHER_HOTKEY = "Alt+Space"
    LAUNCHER_HOTKEY_PRESETS = ["Alt+Space", "Ctrl+Space", "Super+Space", ""]
    DEFAULT_CAPTURE_HOTKEY = "Alt+PrintScreen"
    CAPTURE_HOTKEY_PRESETS = ["Alt+PrintScreen", "PrintScreen", "Ctrl+PrintScreen", "Ctrl+Alt+S", ""]
    PICKER_HOTKEY_PRESETS = ["", "Super+Shift+C", "Ctrl+Alt+C", "Ctrl+Shift+C"]
    DICTATE_HOTKEY_PRESETS = ["", "Super+Alt+D", "Ctrl+Alt+D", "Ctrl+Shift+D"]

# Atajos opcionales de herramientas (desactivados por defecto: "" = sin atajo).
DEFAULT_PICKER_HOTKEY = ""
DEFAULT_DICTATE_HOTKEY = ""

DEFAULT_CAPTURE_ACTION = "menu"  # "menu" | "copy" | "editor"

# Carpeta de configuración (escribible aunque la app esté en Program Files,
# /Applications o /usr/local/bin):
#   Windows → %APPDATA%\Escriba
#   macOS   → ~/Library/Application Support/Escriba
#   Linux   → $XDG_CONFIG_HOME/Escriba (o ~/.config/Escriba)
def _config_dir() -> str:
    if sys.platform == "darwin":
        return os.path.join(os.path.expanduser("~/Library/Application Support"), APP_NAME)
    if os.environ.get("APPDATA"):
        return os.path.join(os.environ["APPDATA"], APP_NAME)
    if sys.platform.startswith("linux"):
        xdg = os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")
        return os.path.join(xdg, APP_NAME)
    return BASE_DIR


CONFIG_DIR          = _config_dir()
CONFIG_FILE         = os.path.join(CONFIG_DIR, "config.json")
LEGACY_CONFIG_FILE  = os.path.join(BASE_DIR, "config.json")  # ubicación usada hasta v1.0.0
HISTORY_FILE        = os.path.join(CONFIG_DIR, "history.json")
LAUNCHER_CACHE_FILE = os.path.join(CONFIG_DIR, "launcher_cache.json")


# ─────────────────────────────────────────────────────────────
# Google Gemini API
# ─────────────────────────────────────────────────────────────
GEMINI_BASE            = "https://generativelanguage.googleapis.com/v1beta/models"
GEMINI_DEFAULT_MODEL   = "gemini-3.5-flash-lite"
GEMINI_FALLBACK_MODELS = [
    "gemini-3.5-flash-lite",
    "gemini-3.5-flash",
    "gemini-2.5-flash",
    "gemini-2.5-flash-lite",
    "gemini-2.5-pro",
    "gemini-2.0-flash",
]


# ─────────────────────────────────────────────────────────────
# Proveedor alternativo compatible con la API de OpenAI
# (Ollama local, OpenAI, OpenRouter, LM Studio, etc.)
# ─────────────────────────────────────────────────────────────
OPENAI_DEFAULT_BASE_URL = "http://localhost:11434/v1"   # Ollama
OPENAI_DEFAULT_MODEL    = "llama3.2"

HISTORY_MAX_ITEMS = 10


# ─────────────────────────────────────────────────────────────
# Acciones de IA PREDETERMINADAS del menú flotante.
# El usuario puede reemplazarlas con %APPDATA%\Escriba\actions.json
# (ver escriba/assistant/actions.py). Los atajos evitan Ctrl+X/S/F por su significado habitual.
# ─────────────────────────────────────────────────────────────
AI_ACTIONS = [
    {
        "label":        "✎  Reescribir",
        "prompt":       "Reescribe el siguiente texto para mejorar su claridad y fluidez. "
                        "Devuelve ÚNICAMENTE el texto reescrito, sin explicaciones ni comentarios.",
        "bootstyle":    "info-outline",
        "section":      "Texto y Contenido",
        "shortcut":     "Ctrl+R",
    },
    {
        "label":        "◉  Explicar",
        "prompt":       "Explica de forma detallada pero concisa el siguiente texto. "
                        "Sé claro y estructurado.",
        "bootstyle":    "info-outline",
        "section":      "Texto y Contenido",
        "shortcut":     "Ctrl+E",
    },
    {
        "label":        "⇲  Extender",
        "prompt":       "Amplía el siguiente texto de forma coherente. Pero sin alucinar ni inventar información. Solo extiende lo que ya está, sin cambiar el sentido original. "
                        "Devuelve ÚNICAMENTE el texto extendido.",
        "bootstyle":    "info-outline",
        "section":      "Texto y Contenido",
        "shortcut":     "Ctrl+L",
    },
    {
        "label":        "≡  Resumir",
        "prompt":       "Genera un resumen ejecutivo del siguiente texto destacando los puntos clave.",
        "bootstyle":    "info-outline",
        "section":      "Texto y Contenido",
        "shortcut":     "Ctrl+B",
    },
    {
        "label":        "✉  Mejorar Correo",
        "prompt":       "Mejora el siguiente correo electrónico enfocándote en claridad, profesionalismo y tono adecuado. "
                        "Mantén el contenido esencial y la intención original. "
                        "Devuelve ÚNICAMENTE el correo mejorado, sin explicaciones ni comentarios.",
        "bootstyle":    "info-outline",
        "section":      "Texto y Contenido",
        "shortcut":     "Ctrl+M",
    },
    {
        "label":        "◐  Traducir al español",
        "prompt":       "Tu tarea es traducir el siguiente texto al español. "
                        "Devuelve ÚNICAMENTE el texto traducido, sin explicaciones, sin comentarios, sin aclaraciones. "
                        "Solo la traducción exacta:\n\n",
        "bootstyle":    "warning-outline",
        "section":      "Idiomas",
        "shortcut":     "Ctrl+1",
        "temperature":  0.2,
        "preserve_target_language": True,
    },
    {
        "label":        "◑  Traducir al inglés",
        "prompt":       "Your task is to translate the following text to English. "
                        "Return ONLY the translated text, without explanations, without comments, without clarifications. "
                        "Only the exact translation:\n\n",
        "bootstyle":    "warning-outline",
        "section":      "Idiomas",
        "shortcut":     "Ctrl+2",
        "temperature":  0.2,
        "preserve_target_language": True,
    },
    {
        "label":        "◒  Traducir al portugués (Brasil)",
        "prompt":       "Tu tarea es traducir el siguiente texto al portugués de Brasil, con su vocabulario y ortografía (no los de Portugal). "
                        "Devuelve ÚNICAMENTE el texto traducido, sin explicaciones, sin comentarios, sin aclaraciones. "
                        "Solo la traducción exacta:\n\n",
        "bootstyle":    "warning-outline",
        "section":      "Idiomas",
        "shortcut":     "Ctrl+5",
        "temperature":  0.2,
        "preserve_target_language": True,
    },
    {
        "label":        "▤  Fix SQL",
        "prompt":       "Actúa como experto en bases de datos. Formatea la consulta, tratando de mantenerla compacta, pero separando bien las secciones de la consulta. Con un Formato Compacto Estructurado y Seccionado. Solo devuelve el código SQL. No lo devuelvas en formato markdown.",
        "bootstyle":    "danger-outline",
        "section":      "Para desarrolladores",
        "shortcut":     "Ctrl+D",
        "temperature":  0.2,
        "strip_markdown": True,
    },
    {
        "label":        "✦  Refactorizar Código",
        "prompt":       "Reescribe el siguiente código para aplicar principios de Clean Code. Mejora el nombrado de variables, reduce la anidación y optimiza la lógica sin alterar su funcionamiento original. Solo devuelve el código. No lo devuelvas en formato markdown.",
        "bootstyle":    "secondary-outline",
        "section":      "Para desarrolladores",
        "shortcut":     "Ctrl+K",
        "temperature":  0.2,
        "strip_markdown": True,
    },
    {
        "label":        "⊙  Explicar Código",
        "prompt":       "Analiza el siguiente código y explica su lógica paso a paso.",
        "bootstyle":    "secondary-outline",
        "section":      "Para desarrolladores",
        "shortcut":     "Ctrl+P",
    },
    {
        "label":        "✉  Redactar correo",
        "prompt":       "Redacta un correo electrónico claro, cordial y profesional sobre: {input:Asunto o idea principal}. "
                        "Devuelve ÚNICAMENTE el texto del correo.",
        "bootstyle":    "info-outline",
        "section":      "Redacción",
        "shortcut":     "Ctrl+3",
        "mode":         "compose",
    },
    {
        "label":        "☑  Lista de tareas",
        "prompt":       "Genera una lista de tareas clara y accionable en formato viñetas sobre: {input:Objetivo o tema}. "
                        "Devuelve ÚNICAMENTE la lista.",
        "bootstyle":    "info-outline",
        "section":      "Redacción",
        "shortcut":     "Ctrl+4",
        "mode":         "compose",
    },
]

AI_ACTIONS_EN = [
    {
        "label":        "✎  Rewrite",
        "prompt":       "Rewrite the following text to improve clarity and flow. "
                        "Return ONLY the rewritten text, without explanations or comments.",
        "bootstyle":    "info-outline",
        "section":      "Text & Content",
        "shortcut":     "Ctrl+R",
    },
    {
        "label":        "◉  Explain",
        "prompt":       "Explain the following text in a detailed yet concise way. "
                        "Be clear and well structured.",
        "bootstyle":    "info-outline",
        "section":      "Text & Content",
        "shortcut":     "Ctrl+E",
    },
    {
        "label":        "⇲  Expand",
        "prompt":       "Expand the following text coherently without hallucinating or inventing information. "
                        "Only elaborate on what is already there without changing the original meaning. "
                        "Return ONLY the expanded text.",
        "bootstyle":    "info-outline",
        "section":      "Text & Content",
        "shortcut":     "Ctrl+L",
    },
    {
        "label":        "≡  Summarize",
        "prompt":       "Generate an executive summary of the following text highlighting the key points.",
        "bootstyle":    "info-outline",
        "section":      "Text & Content",
        "shortcut":     "Ctrl+B",
    },
    {
        "label":        "✉  Improve Email",
        "prompt":       "Improve the following email focusing on clarity, professionalism, and appropriate tone. "
                        "Keep the essential content and original intent. "
                        "Return ONLY the improved email, without explanations or comments.",
        "bootstyle":    "info-outline",
        "section":      "Text & Content",
        "shortcut":     "Ctrl+M",
    },
    {
        "label":        "◐  Translate to Spanish",
        "prompt":       "Your task is to translate the following text to Spanish. "
                        "Return ONLY the translated text, without explanations, without comments, without clarifications. "
                        "Only the exact translation:\n\n",
        "bootstyle":    "warning-outline",
        "section":      "Languages",
        "shortcut":     "Ctrl+1",
        "temperature":  0.2,
        "preserve_target_language": True,
    },
    {
        "label":        "◑  Translate to English",
        "prompt":       "Your task is to translate the following text to English. "
                        "Return ONLY the translated text, without explanations, without comments, without clarifications. "
                        "Only the exact translation:\n\n",
        "bootstyle":    "warning-outline",
        "section":      "Languages",
        "shortcut":     "Ctrl+2",
        "temperature":  0.2,
        "preserve_target_language": True,
    },
    {
        "label":        "◒  Translate to Portuguese (Brazil)",
        "prompt":       "Your task is to translate the following text to Brazilian Portuguese, with its vocabulary and spelling (not those of Portugal). "
                        "Return ONLY the translated text, without explanations, without comments, without clarifications. "
                        "Only the exact translation:\n\n",
        "bootstyle":    "warning-outline",
        "section":      "Languages",
        "shortcut":     "Ctrl+5",
        "temperature":  0.2,
        "preserve_target_language": True,
    },
    {
        "label":        "▤  Fix SQL",
        "prompt":       "Act as a database expert. Format the query keeping it compact while clearly separating its sections "
                        "with a Structured Compact Sectioned Format. Return ONLY the SQL code. Do not wrap it in markdown.",
        "bootstyle":    "danger-outline",
        "section":      "For Developers",
        "shortcut":     "Ctrl+D",
        "temperature":  0.2,
        "strip_markdown": True,
    },
    {
        "label":        "✦  Refactor Code",
        "prompt":       "Rewrite the following code applying Clean Code principles. Improve variable naming, reduce nesting, "
                        "and optimize logic without changing its original behavior. Return ONLY the code. Do not wrap it in markdown.",
        "bootstyle":    "secondary-outline",
        "section":      "For Developers",
        "shortcut":     "Ctrl+K",
        "temperature":  0.2,
        "strip_markdown": True,
    },
    {
        "label":        "⊙  Explain Code",
        "prompt":       "Analyze the following code and explain its logic step by step.",
        "bootstyle":    "secondary-outline",
        "section":      "For Developers",
        "shortcut":     "Ctrl+P",
    },
    {
        "label":        "✉  Draft Email",
        "prompt":       "Write a clear, polite, and professional email about: {input:Subject or main idea}. "
                        "Return ONLY the email text.",
        "bootstyle":    "info-outline",
        "section":      "Writing",
        "shortcut":     "Ctrl+3",
        "mode":         "compose",
    },
    {
        "label":        "☑  Task List",
        "prompt":       "Generate a clear, actionable bullet-point task list about: {input:Goal or topic}. "
                        "Return ONLY the list.",
        "bootstyle":    "info-outline",
        "section":      "Writing",
        "shortcut":     "Ctrl+4",
        "mode":         "compose",
    },
]
