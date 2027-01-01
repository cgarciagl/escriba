"""
Escriba — Lanzador: consultas con prefijo (IA `?`/`cmd`/`clip`/`tr`/`/`, web `g`/`yt`/`gh`/`w`/URLs
y portapapeles `cb`).
"""

from __future__ import annotations

import re
from urllib.parse import quote_plus

from escriba.assistant.actions import action_icon, action_name, filter_actions
from escriba.core.config import ConfigManager, tr
from escriba.core.constants import APP_NAME
from escriba.launcher.text import _truncate
from escriba.plataforma import IS_MAC, IS_WINDOWS


_TR_LANG_NAMES = {
    "es": "Español",
    "en": "English",
    "fr": "Français",
    "de": "Deutsch",
    "pt": "Português (Brasil)",
    "pt-br": "Português (Brasil)",
    "it": "Italiano",
}


def _shell_label() -> str:
    if IS_WINDOWS:
        return "PowerShell / CMD / Git"
    if IS_MAC:
        return "macOS zsh / Git"
    return "Linux bash / Git"


def _make_ai_ask_item(text: str) -> dict:
    return {
        "id": "ai:ask",
        "kind": "ai_ask",
        "icon": "⚡",
        "name": tr("launcher.ai_ask", app=APP_NAME, query=_truncate(text, 40)),
        "subtitle": tr("launcher.ai_ask_sub"),
        "query": text,
        "inline": True,
        "keywords": "",
    }


def parse_launcher_ai_query(query: str, actions: list[dict] | None = None) -> list[dict]:
    """Interpreta prefijos de IA en el lanzador: `?`, `ai `, `cmd `, `> `, `clip `, `tr `, `/`."""
    clean = (query or "").strip()
    if not clean:
        return []
    low = clean.lower()

    # 1. Pregunta rápida a la IA: `? ...` o `ai ...`
    if clean.startswith("?"):
        body = clean[1:].strip()
        return [_make_ai_ask_item(body)] if body else []
    if low.startswith("ai "):
        body = clean[3:].strip()
        return [_make_ai_ask_item(body)] if body else []

    # 2. Generador de comandos de terminal: `cmd ...` o `> ...`
    if clean.startswith(">"):
        body = clean[1:].strip()
        if body:
            return [{
                "id": "ai:cmd",
                "kind": "ai_cmd",
                "icon": "❯",
                "name": tr("launcher.ai_cmd", query=_truncate(body, 40)),
                "subtitle": tr("launcher.ai_cmd_sub", shell=_shell_label()),
                "query": body,
                "inline": True,
                "keywords": "",
            }]
        return []
    if low.startswith("cmd "):
        body = clean[4:].strip()
        if body:
            return [{
                "id": "ai:cmd",
                "kind": "ai_cmd",
                "icon": "❯",
                "name": tr("launcher.ai_cmd", query=_truncate(body, 40)),
                "subtitle": tr("launcher.ai_cmd_sub", shell=_shell_label()),
                "query": body,
                "inline": True,
                "keywords": "",
            }]
        return []

    # 3. Procesar portapapeles con IA: `clip ...`
    if low.startswith("clip "):
        body = clean[5:].strip()
        if body:
            return [{
                "id": "ai:clip",
                "kind": "ai_clip",
                "icon": "▤",
                "name": tr("launcher.ai_clip", query=_truncate(body, 40)),
                "subtitle": tr("launcher.ai_clip_sub"),
                "query": body,
                "inline": False,
                "keywords": "",
            }]
        return []

    # 3b. Diccionario y sinónimos: `def palabra`, `syn palabra`
    for pref, kind, icon in (
        ("def ", "ai_def", "📖"), ("define ", "ai_def", "📖"),
        ("syn ", "ai_syn", "≈"), ("sin ", "ai_syn", "≈"),
    ):
        if low.startswith(pref):
            body = clean[len(pref):].strip()
            if not body or (kind == "ai_syn" and pref == "sin " and not body[:1].isalpha()):
                break  # `sin (30)` sigue siendo la función seno de la calculadora
            return [{
                "id": f"ai:{kind[3:]}",
                "kind": kind,
                "icon": icon,
                "name": tr(f"launcher.{kind}", query=_truncate(body, 40)),
                "subtitle": tr(f"launcher.{kind}_sub"),
                "query": body,
                "inline": True,
                "keywords": "",
            }]

    # 3c. Resumir una página web: `sum <url>`
    for pref in ("sum ", "resume ", "resumir "):
        if low.startswith(pref):
            url = clean[len(pref):].strip()
            if not url:
                return []
            if not url.lower().startswith(("http://", "https://")):
                if not _DOMAIN_RE.match(url):
                    return []
                url = f"https://{url}"
            return [{
                "id": "ai:sum",
                "kind": "ai_sum",
                "icon": "🌐",
                "name": tr("launcher.ai_sum", url=_truncate(url, 44)),
                "subtitle": tr("launcher.ai_sum_sub"),
                "url": url,
                "inline": False,
                "keywords": "",
            }]

    # 4. Traducción rápida al vuelo: `tr ...` o `trad ...`
    for pref in ("tr ", "trad "):
        if low.startswith(pref):
            body = clean[len(pref):].strip()
            if not body:
                return []
            parts = body.split(None, 1)
            target_lang = ""
            text_to_tr = body
            if len(parts) == 2 and parts[0].lower() in _TR_LANG_NAMES:
                target_lang = parts[0].lower()
                text_to_tr = parts[1].strip()
            target_lbl = _TR_LANG_NAMES.get(target_lang) or tr("launcher.ai_tr_auto")
            return [{
                "id": "ai:tr",
                "kind": "ai_tr",
                "icon": "◐",
                "name": tr("launcher.ai_tr", target=target_lbl, query=_truncate(text_to_tr, 34)),
                "subtitle": tr("launcher.ai_tr_sub"),
                "query": text_to_tr,
                "target_lang": target_lang,
                "inline": True,
                "keywords": "",
            }]

    # 5. Acciones de redacción de actions.json: `/...`
    if clean.startswith("/"):
        sub_q = clean[1:].strip()
        eligible = [a for a in (actions or []) if (a.get("mode") or "selection") in ("compose", "both")]
        matched = filter_actions(eligible, sub_q) if sub_q else eligible
        return [
            {
                "id": f"ai_action:{a['label']}",
                "kind": "ai_action",
                "icon": action_icon(a),
                "name": action_name(a),
                "subtitle": a.get("section", ""),
                "action": a,
                "keywords": "",
            }
            for a in matched
        ]

    return []


_DOMAIN_RE = re.compile(
    r"^(?:[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?\.)+[a-zA-Z]{2,24}(?::\d{1,5})?(?:/[^\s]*)?$"
)


_LOCALHOST_RE = re.compile(r"^localhost(?::\d{1,5})?(?:/[^\s]*)?$", re.IGNORECASE)


_NON_WEB_TLDS = {"exe", "lnk", "bat", "cmd", "msi", "app", "py", "js", "ts", "json", "txt", "md", "pdf", "zip"}


def parse_launcher_web_query(query: str) -> list[dict]:
    """Interpreta búsquedas web (`g `, `yt `, `gh `, `w `) y URLs directas."""
    clean = (query or "").strip()
    if not clean:
        return []
    low = clean.lower()

    engines = (
        ("g ", "Google", "https://www.google.com/search?q={q}"),
        ("yt ", "YouTube", "https://www.youtube.com/results?search_query={q}"),
        ("gh ", "GitHub", "https://github.com/search?q={q}"),
    )
    for pref, engine, tpl in engines:
        if low.startswith(pref):
            body = clean[len(pref):].strip()
            if not body:
                return []
            return [{
                "id": f"web:{engine.lower()}",
                "kind": "web",
                "icon": "↗",
                "name": tr("launcher.web_search", engine=engine, query=_truncate(body, 38)),
                "subtitle": tr("launcher.web_sub"),
                "url": tpl.format(q=quote_plus(body)),
                "keywords": "",
            }]

    if low.startswith("w "):
        body = clean[2:].strip()
        if body:
            lang = ConfigManager.get_language()
            return [{
                "id": "web:wikipedia",
                "kind": "web",
                "icon": "↗",
                "name": tr("launcher.web_search", engine="Wikipedia", query=_truncate(body, 38)),
                "subtitle": tr("launcher.web_sub"),
                "url": f"https://{lang}.wikipedia.org/wiki/Special:Search?search={quote_plus(body)}",
                "keywords": "",
            }]
        return []

    if " " not in clean:
        if low.startswith(("http://", "https://")):
            return [{
                "id": "web:url",
                "kind": "web",
                "icon": "↗",
                "name": tr("launcher.web_open", url=_truncate(clean, 44)),
                "subtitle": tr("launcher.web_sub"),
                "url": clean,
                "keywords": "",
            }]
        if _LOCALHOST_RE.match(clean):
            return [{
                "id": "web:url",
                "kind": "web",
                "icon": "↗",
                "name": tr("launcher.web_open", url=_truncate(clean, 44)),
                "subtitle": tr("launcher.web_sub"),
                "url": f"http://{clean}",
                "keywords": "",
            }]
        if _DOMAIN_RE.match(clean):
            host = clean.split("/", 1)[0].split(":", 1)[0]
            tld = host.rsplit(".", 1)[-1].lower()
            if tld not in _NON_WEB_TLDS:
                return [{
                    "id": "web:url",
                    "kind": "web",
                    "icon": "↗",
                    "name": tr("launcher.web_open", url=_truncate(clean, 44)),
                    "subtitle": tr("launcher.web_sub"),
                    "url": f"https://{clean}",
                    "keywords": "",
                }]
    return []


def parse_launcher_clipboard_query(query: str, clipboard_history=None) -> list[dict]:
    """Historial de portapapeles buscable: `cb` o `cb <filtro>`."""
    clean = (query or "").strip()
    if not clean:
        return []
    low = clean.lower()
    if low != "cb" and not low.startswith("cb "):
        return []
    sub_q = clean[3:].strip() if len(clean) > 2 else ""
    entries = clipboard_history.entries(sub_q) if clipboard_history is not None else []
    if not entries:
        return [{
            "id": "cb:empty",
            "kind": "cb_empty",
            "icon": "▤",
            "name": tr("launcher.cb_empty"),
            "subtitle": tr("launcher.cb_empty_sub"),
            "keywords": "",
        }]
    out: list[dict] = []
    for idx, entry in enumerate(entries):
        preview = " ".join(entry.text.split())
        out.append({
            "id": f"cb:{idx}",
            "kind": "cb",
            "icon": "▤",
            "name": _truncate(preview, 48),
            "value": entry.text,
            "subtitle": tr(
                "launcher.cb_sub",
                time=entry.timestamp.strftime("%H:%M"),
                chars=len(entry.text),
            ),
            "keywords": "",
        })
    return out


def parse_launcher_tools_query(query: str, history=None, snippets: list[dict] | None = None) -> list[dict]:
    """Herramientas con prefijo: historial de IA (`hist`), snippets (`;`, `;+nombre`) y notas (`note`)."""
    clean = (query or "").strip()
    if not clean:
        return []
    low = clean.lower()

    # Catálogo de ayuda integrado: `help` / `ayuda`, con filtro opcional.
    if low == "help" or low == "ayuda" or low.startswith(("help ", "ayuda ")):
        body = clean.split(None, 1)[1].strip().lower() if len(clean.split(None, 1)) > 1 else ""
        commands = (
            ("?", "launcher.help.ask"),
            ("cmd / >", "launcher.help.cmd"),
            ("tr [idioma]", "launcher.help.translate"),
            ("def / syn", "launcher.help.dictionary"),
            ("clip", "launcher.help.clip"),
            ("/", "launcher.help.actions"),
            ("g / yt / gh / w", "launcher.help.web"),
            ("cb", "launcher.help.clipboard"),
            ("; / ;+nombre", "launcher.help.snippets"),
            ("hist", "launcher.help.history"),
            ("note", "launcher.help.notes"),
            ("sum", "launcher.help.summarize"),
            ("json / json min", "launcher.help.json"),
            ("2 + 2", "launcher.help.calc"),
        )
        return [
            {
                "id": f"help:{syntax}",
                "kind": "help",
                "icon": "ⓘ",
                "name": syntax,
                "subtitle": tr(description_key),
                "keywords": f"{syntax} {tr(description_key)}",
            }
            for syntax, description_key in commands
            if not body or body in syntax.lower() or body in tr(description_key).lower()
        ]

    # Snippets: `;` lista, `;texto` filtra y `;+nombre` guarda el portapapeles como snippet.
    if clean.startswith(";"):
        body = clean[1:].strip()
        if body.startswith("+"):
            name = body[1:].strip()
            if not name:
                return [{
                    "id": "sn:new_hint", "kind": "noop", "icon": "✚",
                    "name": tr("launcher.sn_new_hint"), "subtitle": tr("launcher.sn_new_hint_sub"),
                    "keywords": "",
                }]
            return [{
                "id": "sn:new", "kind": "snippet_new", "icon": "✚",
                "name": tr("launcher.sn_new", name=_truncate(name, 36)),
                "subtitle": tr("launcher.sn_new_sub"), "snippet_name": name, "keywords": "",
            }]
        items = list(snippets or [])
        if body:
            words = body.lower().split()
            starts = [s for s in items if s["name"].lower().startswith(body.lower())]
            rest = [
                s for s in items
                if s not in starts and all(w in f"{s['name']} {s['text']}".lower() for w in words)
            ]
            items = starts + rest
        if not items:
            return [{
                "id": "sn:empty", "kind": "noop", "icon": "✂",
                "name": tr("launcher.sn_empty"), "subtitle": tr("launcher.sn_new_hint_sub"),
                "keywords": "",
            }]
        return [{
            "id": f"sn:{s['name']}",
            "kind": "snippet",
            "icon": "✂",
            "name": s["name"],
            "subtitle": _truncate(" ".join(s["text"].split()), 60),
            "value": s["text"],
            "keywords": "",
        } for s in items]

    # Nota rápida: `note texto` / `nota texto`
    for pref in ("note ", "nota "):
        if low.startswith(pref):
            body = clean[len(pref):].strip()
            if not body:
                return []
            return [{
                "id": "note:add", "kind": "note", "icon": "🗒",
                "name": tr("launcher.note_add", text=_truncate(body, 40)),
                "subtitle": tr("launcher.note_add_sub"), "value": body, "keywords": "",
            }]

    # Historial de respuestas de IA: `hist` o `hist <filtro>`
    if low == "hist" or low.startswith("hist "):
        sub_q = clean[4:].strip().lower()
        entries = history.entries() if history is not None else []
        out: list[dict] = []
        for idx, entry in enumerate(entries):
            label = entry.label.split("  ", 1)[-1].strip()
            hay = f"{label} {entry.result} {entry.selected_text}".lower()
            if sub_q and not all(w in hay for w in sub_q.split()):
                continue
            out.append({
                "id": f"hist:{idx}",
                "kind": "history",
                "icon": "🕘",
                "name": _truncate(" ".join(entry.result.split()), 52),
                "subtitle": f"{entry.timestamp:%d/%m %H:%M} · {label}",
                "entry": entry,
                "keywords": "",
            })
        if not out:
            return [{
                "id": "hist:empty", "kind": "noop", "icon": "🕘",
                "name": tr("launcher.hist_empty"), "subtitle": tr("launcher.hist_empty_sub"),
                "keywords": "",
            }]
        return out
    return []
