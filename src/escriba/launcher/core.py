"""
Escriba — Lógica pura del lanzador universal (sin dependencia de Tkinter).

Fachada que re-exporta los submódulos por dominio para mantener los imports existentes:

- `text`    → `_truncate`
- `queries` → consultas con prefijo de IA, web y portapapeles
- `calc`    → calculadora, utilidades offline y conversores (unidades, color, zonas horarias)
- `search`  → comandos del sistema, puntuación difusa y `filter_launcher_items`
- `storage` → caché de apps en disco, apps personalizadas y carpetas favoritas
"""

from escriba.launcher.calc import (  # noqa: F401
    _convert_color,
    _convert_units,
    _format_num,
    _generate_secure_password,
    _lookup_timezone,
    _rewrite_percentages,
    evaluate_math_expression,
    parse_launcher_utility_query,
)
from escriba.launcher.queries import (  # noqa: F401
    _TR_LANG_NAMES,
    _make_ai_ask_item,
    _shell_label,
    parse_launcher_ai_query,
    parse_launcher_clipboard_query,
    parse_launcher_tools_query,
    parse_launcher_web_query,
)
from escriba.launcher.search import (  # noqa: F401
    _is_subsequence,
    filter_launcher_items,
    get_system_commands,
    launcher_empty_suggestions,
    launcher_result_presentation,
    score_launcher_item,
)
from escriba.launcher.storage import (  # noqa: F401
    LAUNCHER_DISK_CACHE_TTL,
    _folder_mode_label,
    append_note,
    delete_snippet,
    load_snippets,
    notes_path,
    save_snippet,
    load_custom_launcher_apps,
    load_favorite_folders,
    load_launcher_cache,
    save_launcher_cache,
)
from escriba.launcher.text import _truncate  # noqa: F401
