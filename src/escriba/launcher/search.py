"""
Escriba — Lanzador: comandos del sistema, puntuación difusa y ranking de resultados.
"""

from __future__ import annotations

from escriba.assistant.actions import normalize_text
from escriba.core.config import tr
from escriba.launcher.calc import evaluate_math_expression, parse_launcher_utility_query
from escriba.launcher.queries import (
    _make_ai_ask_item,
    parse_launcher_ai_query,
    parse_launcher_clipboard_query,
    parse_launcher_tools_query,
    parse_launcher_web_query,
)


def get_system_commands() -> list[dict]:
    """Devuelve los comandos del sistema disponibles en el lanzador (bilingües)."""
    return [
        {
            "id": "sys:shutdown",
            "command_id": "shutdown",
            "kind": "system",
            "icon": "⏻",
            "name": tr("launcher.sys_shutdown"),
            "subtitle": tr("launcher.sys_shutdown_sub"),
            "keywords": "apagar shutdown shut down power off poweroff halt equipo computadora pc",
            "confirm": True,
        },
        {
            "id": "sys:restart",
            "command_id": "restart",
            "kind": "system",
            "icon": "↻",
            "name": tr("launcher.sys_restart"),
            "subtitle": tr("launcher.sys_restart_sub"),
            "keywords": "reiniciar restart reboot equipo computadora pc",
            "confirm": True,
        },
        {
            "id": "sys:sleep",
            "command_id": "sleep",
            "kind": "system",
            "icon": "☾",
            "name": tr("launcher.sys_sleep"),
            "subtitle": tr("launcher.sys_sleep_sub"),
            "keywords": "suspender sleep suspend reposo hibernar",
            "confirm": False,
        },
        {
            "id": "sys:lock",
            "command_id": "lock",
            "kind": "system",
            "icon": "⊘",
            "name": tr("launcher.sys_lock"),
            "subtitle": tr("launcher.sys_lock_sub"),
            "keywords": "bloquear lock pantalla screen sesion",
            "confirm": False,
        },
        {
            "id": "sys:sign_out",
            "command_id": "sign_out",
            "kind": "system",
            "icon": "↪",
            "name": tr("launcher.sys_sign_out"),
            "subtitle": tr("launcher.sys_sign_out_sub"),
            "keywords": "cerrar sesion sign out signout logout log off salir usuario",
            "confirm": True,
        },
        {
            "id": "sys:color_picker",
            "command_id": "color_picker",
            "kind": "system",
            "icon": "🎨",
            "name": tr("launcher.sys_picker"),
            "subtitle": tr("launcher.sys_picker_sub"),
            "keywords": "cuentagotas color picker eyedropper pipeta hex rgb pixel",
            "confirm": False,
            "extra": True,
        },
        {
            "id": "sys:dictate",
            "command_id": "dictate",
            "kind": "system",
            "icon": "🎤",
            "name": tr("launcher.sys_dictate"),
            "subtitle": tr("launcher.sys_dictate_sub"),
            "keywords": "dictar dictado voz microfono dictate dictation voice microphone speech",
            "confirm": False,
            "extra": True,
        },
        {
            "id": "sys:notes",
            "command_id": "open_notes",
            "kind": "system",
            "icon": "🗒",
            "name": tr("launcher.sys_notes"),
            "subtitle": tr("launcher.sys_notes_sub"),
            "keywords": "notas notes apuntes nota note",
            "confirm": False,
            "extra": True,
        },
        {
            "id": "sys:snippets",
            "command_id": "manage_snippets",
            "kind": "system",
            "icon": "✂",
            "name": tr("launcher.sys_snippets"),
            "subtitle": tr("launcher.sys_snippets_sub"),
            "keywords": "snippets plantillas fragmentos textos templates",
            "confirm": False,
            "extra": True,
        },
        {
            "id": "sys:refresh_apps",
            "command_id": "refresh_apps",
            "kind": "system",
            "icon": "↺",
            "name": tr("launcher.sys_refresh"),
            "subtitle": tr("launcher.sys_refresh_sub"),
            "keywords": "recargar actualizar refrescar refresh reload apps aplicaciones programas",
            "confirm": False,
        },
    ]


def _is_subsequence(needle: str, haystack: str) -> bool:
    it = iter(haystack)
    return all(ch in it for ch in needle)


def score_launcher_item(item: dict, query: str, usage: dict | None = None) -> int:
    """Puntúa la relevancia de una app o comando frente a `query` (0 = sin coincidencia)."""
    q = normalize_text(query)
    if not q:
        return 0

    name = normalize_text(item.get("name", ""))
    keywords = normalize_text(item.get("keywords", ""))
    subtitle = normalize_text(item.get("subtitle", ""))
    words = [w for w in name.split() if w]
    kw_words = [w for w in keywords.split() if w]
    q_tokens = q.split()

    score = 0
    if name == q:
        score = 1000
    elif item.get("kind") == "system" and (q in kw_words or (len(q_tokens) > 1 and q in keywords)):
        score = 950
    elif name.startswith(q):
        score = max(750, 900 - len(name))
    elif item.get("kind") == "system" and len(q_tokens) == 1 and any(kw.startswith(q) for kw in kw_words):
        score = 820
    elif words and all(any(w.startswith(tok) for w in words) for tok in q_tokens):
        score = 720
    elif len(q_tokens) == 1 and len(words) >= 2:
        initials = "".join(w[0] for w in words if w)
        if initials.startswith(q):
            score = 660
    if score == 0:
        if q in name:
            score = max(450, 580 - name.index(q) * 3)
        elif all(tok in f"{name} {keywords}" for tok in q_tokens):
            score = 480
        elif all(tok in f"{name} {keywords} {subtitle}" for tok in q_tokens):
            score = 380
        elif len(q_tokens) == 1 and len(q) >= 2 and _is_subsequence(q, name):
            score = 260

    if score <= 0:
        return 0
    if usage:
        uses = int(usage.get(item.get("id", ""), 0) or 0)
        score += min(120, uses * 15)
    return score



# kind -> (translation key, accent icon, monospace name, emphasized name)
_LAUNCHER_RESULT_PRESENTATION = {
    "app": ("launcher.badge_app", False, False, False),
    "custom": ("launcher.badge_custom", False, False, False),
    "system": ("launcher.badge_system", True, False, True),
    "calc": ("launcher.badge_calc", True, True, True),
    "util": ("launcher.badge_util", True, True, False),
    "util_json": ("launcher.badge_util", True, False, False),
    "web": ("launcher.badge_web", True, False, True),
    "folder": ("launcher.badge_folder", True, False, False),
    "cb": ("launcher.badge_cb", True, False, False),
    "cb_empty": ("launcher.badge_cb", True, False, False),
    "snippet": ("launcher.badge_snippet", True, False, False),
    "snippet_new": ("launcher.badge_snippet", True, False, False),
    "note": ("launcher.badge_note", True, False, False),
    "history": ("launcher.badge_history", True, False, False),
    "noop": (None, True, False, False),
    "help": ("launcher.badge_help", True, False, False),
    "ai_ask": ("launcher.badge_ai", True, False, True),
    "ai_cmd": ("launcher.badge_cmd", True, False, True),
    "ai_clip": ("launcher.badge_ai", True, False, True),
    "ai_tr": ("launcher.badge_tr", True, False, True),
    "ai_action": ("launcher.badge_action", True, False, True),
    "ai_def": ("launcher.badge_ai", True, False, True),
    "ai_syn": ("launcher.badge_ai", True, False, True),
    "ai_sum": ("launcher.badge_ai", True, False, True),
}


def launcher_result_presentation(kind: str | None) -> dict:
    """Devuelve la presentación coherente de un tipo de resultado del lanzador."""
    badge_key, accent, monospace, emphasized = _LAUNCHER_RESULT_PRESENTATION.get(
        kind or "", _LAUNCHER_RESULT_PRESENTATION["app"]
    )
    return {
        "badge": tr(badge_key) if badge_key else "·",
        "accent": accent,
        "monospace": monospace,
        "emphasized": emphasized,
    }


def launcher_empty_suggestions(query: str) -> list[str]:
    """Devuelve consultas de ejemplo según el prefijo que produjo un estado sin resultados."""
    clean = (query or "").strip().lower()
    if clean in ("cmd", ">") or clean.startswith(("cmd ", ">")):
        keys = ("launcher.example.cmd_files", "launcher.example.cmd_archive")
    elif clean == "tr" or clean.startswith("tr "):
        keys = ("launcher.example.translate_en", "launcher.example.translate_fr")
    elif clean == "hist" or clean.startswith("hist "):
        keys = ("launcher.example.history", "launcher.example.help")
    elif clean in ("help", "ayuda") or clean.startswith(("help ", "ayuda ")):
        keys = ("launcher.example.help", "launcher.example.ask")
    else:
        keys = (
            "launcher.example.help",
            "launcher.example.ask",
            "launcher.example.cmd_files",
            "launcher.example.translate_en",
        )
    return [tr(key) for key in keys]


def filter_launcher_items(
    apps: list[dict],
    system_commands: list[dict],
    query: str,
    usage: dict | None = None,
    limit: int = 12,
    actions: list[dict] | None = None,
    allow_ai_fallback: bool = False,
    clipboard_history=None,
    history=None,
    snippets: list[dict] | None = None,
) -> list[dict]:
    """Filtra y ordena apps, carpetas, comandos del sistema, calculadora, web, utilerías, portapapeles e IA."""
    usage = usage if isinstance(usage, dict) else {}
    clean = (query or "").strip()
    if not clean:
        all_by_id = {item["id"]: item for item in (*apps, *system_commands)}
        frequent_ids = sorted(
            (item_id for item_id, count in usage.items() if count and item_id in all_by_id),
            key=lambda item_id: int(usage.get(item_id, 0) or 0),
            reverse=True,
        )[:5]
        frequent = [
            {**all_by_id[i], "section": tr("launcher.section_frequent")}
            for i in frequent_ids
        ]
        used_ids = set(frequent_ids)
        sys_items = [
            {**cmd, "section": tr("launcher.section_system")}
            for cmd in system_commands
            if cmd["id"] not in used_ids and cmd.get("command_id") != "refresh_apps" and not cmd.get("extra")
        ]
        result = frequent + sys_items
        if len(result) < 8:
            extra_apps = [
                {**a, "section": tr("launcher.section_apps")}
                for a in apps
                if a["id"] not in used_ids
            ][: max(0, 8 - len(result))]
            result.extend(extra_apps)
        return result

    cb_items = parse_launcher_clipboard_query(clean, clipboard_history=clipboard_history)
    if cb_items:
        return cb_items[:limit]

    tool_items = parse_launcher_tools_query(clean, history=history, snippets=snippets)
    if tool_items:
        return tool_items[:limit]

    ai_items = parse_launcher_ai_query(clean, actions=actions)
    if ai_items:
        return ai_items[:limit]

    web_items = parse_launcher_web_query(clean)
    if web_items:
        return web_items[:limit]

    util_items = parse_launcher_utility_query(clean)
    if util_items:
        return util_items[:limit]

    calc_val = evaluate_math_expression(clean)
    prefix_items: list[dict] = []
    if calc_val is not None:
        prefix_items.append({
            "id": "calc:result",
            "kind": "calc",
            "icon": "=",
            "name": f"= {calc_val}",
            "value": calc_val,
            "subtitle": tr("launcher.calc_sub", expr=clean.lstrip("=").strip()),
            "keywords": "",
        })

    scored: list[tuple[int, str, dict]] = []
    for item in (*system_commands, *apps):
        sc = score_launcher_item(item, clean, usage=usage)
        if sc > 0:
            scored.append((sc, item.get("name", "").lower(), item))
    scored.sort(key=lambda t: (-t[0], t[1]))
    results = prefix_items + [item for _, _, item in scored[: max(0, limit - len(prefix_items))]]
    if not results and allow_ai_fallback and len(clean) >= 3:
        results = [_make_ai_ask_item(clean)]
    return results
