"""
Escriba — Lógica pura del lanzador universal (sin dependencia de Tkinter).

Incluye comandos del sistema, búsqueda difusa y ranking por uso, calculadora,
conversores (unidades, color, zonas horarias), utilidades (contraseñas, UUID,
hash, Base64), consultas rápidas de IA/web/portapapeles, caché y carpetas.
"""

from __future__ import annotations

import ast
import base64
import colorsys
import hashlib
import json
import math
import operator
import os
import re
import secrets
import string
import time
import uuid
from datetime import datetime, timedelta, timezone
from urllib.parse import quote, quote_plus, unquote

from escriba.assistant.actions import action_icon, action_name, filter_actions, normalize_text
from escriba.core.config import ConfigManager, tr
from escriba.core.constants import APP_NAME, LAUNCHER_CACHE_FILE
from escriba.plataforma import IS_MAC, IS_WINDOWS


def _truncate(text: str, width: int) -> str:
    text = " ".join(text.split())
    return text if len(text) <= width else text[: width - 1] + "…"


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


_MATH_BIN_OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
}
_MATH_UNARY_OPS = {
    ast.UAdd: operator.pos,
    ast.USub: operator.neg,
}
_MATH_FUNCS = {
    "abs": abs,
    "round": round,
    "sqrt": math.sqrt,
    "sin": math.sin,
    "cos": math.cos,
    "tan": math.tan,
    "log": math.log,
    "log10": math.log10,
    "pow": pow,
    "floor": math.floor,
    "ceil": math.ceil,
}
_MATH_CONSTS = {
    "pi": math.pi,
    "e": math.e,
}


_PCT_OF_RE = re.compile(r"(?i)(\d+(?:\.\d+)?)\s*%\s+(?:de|of)\s+")
_PCT_ADD_RE = re.compile(r"([+-])\s*(\d+(?:\.\d+)?)\s*%(?!\s*[\d\w(])")
_PCT_UNIT_RE = re.compile(r"(\d+(?:\.\d+)?)\s*%(?!\s*[\d\w(])")


def _rewrite_percentages(expr: str) -> str:
    """Reescribe porcentajes naturales (`200 + 15%`, `500 - 20%`, `15% de 200`, `200 * 15%`).

    Conserva el operador módulo (`10 % 3`) cuando `%` va seguido de otro operando.
    """
    if "%" not in expr:
        return expr
    expr = _PCT_OF_RE.sub(r"((\1)/100)*", expr)

    # Reescribir `base + N%` y `base - N%` de izquierda a derecha (soporta encadenados y paréntesis).
    for _ in range(16):
        m = _PCT_ADD_RE.search(expr)
        if not m:
            break
        op_pos = m.start()
        depth = 0
        start = 0
        for i in range(op_pos - 1, -1, -1):
            ch = expr[i]
            if ch == ")":
                depth += 1
            elif ch == "(":
                if depth == 0:
                    start = i + 1
                    break
                depth -= 1
        base = expr[start:op_pos].strip()
        if not base:
            break
        op, pct = m.group(1), m.group(2)
        expr = f"{expr[:start]}(({base})*(1{op}({pct})/100)){expr[m.end():]}"

    return _PCT_UNIT_RE.sub(r"((\1)/100)", expr)


def evaluate_math_expression(query: str) -> str | None:
    """Evalúa expresiones aritméticas de forma segura (AST) y devuelve el resultado formateado."""
    raw = (query or "").strip()
    if not raw or len(raw) > 120:
        return None
    explicit = raw.startswith("=")
    expr = raw[1:].strip() if explicit else raw
    if not expr:
        return None
    expr = expr.replace("×", "*").replace("÷", "/").replace("^", "**")
    expr = _rewrite_percentages(expr)

    try:
        tree = ast.parse(expr, mode="eval")
    except SyntaxError:
        return None

    has_operation = explicit

    def _eval_node(node) -> float | int:
        nonlocal has_operation
        if isinstance(node, ast.Expression):
            return _eval_node(node.body)
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
            return node.value
        if isinstance(node, ast.BinOp) and type(node.op) in _MATH_BIN_OPS:
            has_operation = True
            left = _eval_node(node.left)
            right = _eval_node(node.right)
            if isinstance(node.op, ast.Pow) and (abs(right) > 300 or abs(left) > 1e9):
                raise ValueError("Exponent too large")
            return _MATH_BIN_OPS[type(node.op)](left, right)
        if isinstance(node, ast.UnaryOp) and type(node.op) in _MATH_UNARY_OPS:
            return _MATH_UNARY_OPS[type(node.op)](_eval_node(node.operand))
        if isinstance(node, ast.Name) and node.id.lower() in _MATH_CONSTS:
            return _MATH_CONSTS[node.id.lower()]
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            fn = _MATH_FUNCS.get(node.func.id.lower())
            if fn is None or node.keywords:
                raise ValueError("Unsupported function")
            has_operation = True
            args = [_eval_node(a) for a in node.args]
            if fn is pow and len(args) >= 2 and (abs(args[1]) > 300 or abs(args[0]) > 1e9):
                raise ValueError("Exponent too large")
            return fn(*args)
        raise ValueError("Unsupported expression")

    try:
        value = _eval_node(tree)
        if not has_operation or isinstance(value, bool):
            return None
        if not isinstance(value, (int, float)) or not math.isfinite(value):
            return None
        if isinstance(value, float):
            if value.is_integer() and abs(value) < 1e15:
                return str(int(value))
            rounded = round(value, 10)
            if isinstance(rounded, float) and rounded.is_integer() and abs(rounded) < 1e15:
                return str(int(rounded))
            return f"{rounded:.10g}"
        return str(value)
    except Exception:
        return None


_TR_LANG_NAMES = {
    "es": "Español",
    "en": "English",
    "fr": "Français",
    "de": "Deutsch",
    "pt": "Português",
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


def _generate_secure_password(length: int = 16) -> str:
    length = max(8, min(64, int(length)))
    symbols = "!@#$%&*_-+=?"
    pools = (string.ascii_uppercase, string.ascii_lowercase, string.digits, symbols)
    chars = [secrets.choice(p) for p in pools]
    all_chars = "".join(pools)
    chars.extend(secrets.choice(all_chars) for _ in range(length - len(chars)))
    secrets.SystemRandom().shuffle(chars)
    return "".join(chars)


def parse_launcher_utility_query(query: str) -> list[dict]:
    """Utilerías rápidas 100 % offline: `uuid`, `pass [n]`, `b64 `, `b64d `, `ts [num]`."""
    clean = (query or "").strip()
    if not clean:
        return []
    low = clean.lower()

    if low == "uuid":
        val = str(uuid.uuid4())
        return [{
            "id": "util:uuid",
            "kind": "util",
            "icon": "✦",
            "name": val,
            "value": val,
            "subtitle": tr("launcher.util_uuid_sub"),
            "keywords": "",
        }]

    if low in ("pass", "pwd") or low.startswith(("pass ", "pwd ")):
        parts = clean.split()
        length = 16
        if len(parts) == 2 and parts[1].isdigit():
            length = max(8, min(64, int(parts[1])))
        elif len(parts) > 1:
            return []
        val = _generate_secure_password(length)
        return [{
            "id": "util:pass",
            "kind": "util",
            "icon": "✦",
            "name": val,
            "value": val,
            "subtitle": tr("launcher.util_pass_sub", length=length),
            "keywords": "",
        }]

    if low.startswith("b64 "):
        body = clean[4:]
        if body:
            val = base64.b64encode(body.encode("utf-8")).decode("ascii")
            return [{
                "id": "util:b64",
                "kind": "util",
                "icon": "✦",
                "name": _truncate(val, 48),
                "value": val,
                "subtitle": tr("launcher.util_b64_sub"),
                "keywords": "",
            }]
        return []

    if low.startswith("b64d "):
        body = clean[5:].strip()
        if body:
            try:
                pad = (-len(body)) % 4
                val = base64.b64decode(body + ("=" * pad), validate=True).decode("utf-8")
                return [{
                    "id": "util:b64d",
                    "kind": "util",
                    "icon": "✦",
                    "name": _truncate(val, 48),
                    "value": val,
                    "subtitle": tr("launcher.util_b64d_sub"),
                    "keywords": "",
                }]
            except Exception:
                return []
        return []

    if low in ("ts", "epoch") or low.startswith(("ts ", "epoch ")):
        parts = clean.split()
        if len(parts) == 1:
            now_ts = int(time.time())
            human = datetime.fromtimestamp(now_ts).strftime("%Y-%m-%d %H:%M:%S")
            return [{
                "id": "util:ts",
                "kind": "util",
                "icon": "✦",
                "name": str(now_ts),
                "value": str(now_ts),
                "subtitle": tr("launcher.util_ts_now_sub", human=human),
                "keywords": "",
            }]
        if len(parts) == 2:
            try:
                num = float(parts[1])
                sec = num / 1000.0 if abs(num) >= 1e12 else num
                human = datetime.fromtimestamp(sec).strftime("%Y-%m-%d %H:%M:%S")
                return [{
                    "id": "util:ts_conv",
                    "kind": "util",
                    "icon": "✦",
                    "name": human,
                    "value": human,
                    "subtitle": tr("launcher.util_ts_conv_sub", ts=parts[1]),
                    "keywords": "",
                }]
            except Exception:
                return []

    # Hash criptográfico rápido: `sha256 <texto>` / `md5 <texto>`
    for algo in ("sha256", "md5"):
        pref = f"{algo} "
        if low.startswith(pref):
            body = clean[len(pref):]
            if body:
                digest = hashlib.new(algo, body.encode("utf-8")).hexdigest()
                return [{
                    "id": f"util:{algo}",
                    "kind": "util",
                    "icon": "✦",
                    "name": _truncate(digest, 48),
                    "value": digest,
                    "subtitle": tr("launcher.util_hash_sub", algo=algo.upper()),
                    "keywords": "",
                }]
            return []

    # URL encode / decode: `url <texto>` / `urld <texto>`
    if low.startswith("url "):
        body = clean[4:]
        if body:
            val = quote(body, safe="")
            return [{
                "id": "util:url",
                "kind": "util",
                "icon": "✦",
                "name": _truncate(val, 48),
                "value": val,
                "subtitle": tr("launcher.util_url_enc_sub"),
                "keywords": "",
            }]
        return []
    if low.startswith("urld "):
        body = clean[5:].strip()
        if body:
            val = unquote(body)
            return [{
                "id": "util:urld",
                "kind": "util",
                "icon": "✦",
                "name": _truncate(val, 48),
                "value": val,
                "subtitle": tr("launcher.util_url_dec_sub"),
                "keywords": "",
            }]
        return []

    # Formatear / minificar JSON del portapapeles: `json` / `json min`
    if low in ("json", "json min", "json minify"):
        minify = low != "json"
        return [{
            "id": "util:json",
            "kind": "util_json",
            "icon": "✦",
            "name": tr("launcher.util_json_min") if minify else tr("launcher.util_json_pretty"),
            "subtitle": tr("launcher.util_json_sub"),
            "minify": minify,
            "keywords": "",
        }]

    # Zonas horarias rápidas: `hora <ciudad>` / `time <ciudad>`
    for pref in ("hora ", "time "):
        if low.startswith(pref):
            city_q = clean[len(pref):].strip()
            if city_q:
                tz_item = _lookup_timezone(city_q)
                return [tz_item] if tz_item else []
            return []

    # Conversor de colores: `#ff5c16`, `#f50`, `rgb(255, 92, 22)`
    color_item = _convert_color(clean)
    if color_item is not None:
        return [color_item]

    # Conversor de unidades: `10 km a mi`, `75 kg a lb`, `30 c a f`, `2048 mb a gb`
    unit_item = _convert_units(clean)
    if unit_item is not None:
        return [unit_item]

    return []


_UNIT_RE = re.compile(
    r"^(-?\d+(?:\.\d+)?)\s*([a-zA-Z°/]+)\s+(?:a|en|to|in)\s+([a-zA-Z°/]+)$",
    re.IGNORECASE,
)

# (categoría, factor hacia unidad base)
_LINEAR_UNITS: dict[str, tuple[str, float]] = {
    # Longitud (base: metro)
    "mm": ("len", 0.001), "cm": ("len", 0.01), "m": ("len", 1.0), "km": ("len", 1000.0),
    "in": ("len", 0.0254), "pulg": ("len", 0.0254), "ft": ("len", 0.3048), "pies": ("len", 0.3048),
    "yd": ("len", 0.9144), "mi": ("len", 1609.344),
    # Masa (base: gramo)
    "mg": ("mass", 0.001), "g": ("mass", 1.0), "kg": ("mass", 1000.0), "t": ("mass", 1_000_000.0),
    "ton": ("mass", 1_000_000.0), "oz": ("mass", 28.349523125), "lb": ("mass", 453.59237),
    "lbs": ("mass", 453.59237),
    # Datos digitales (base: byte, potencias de 1024)
    "b": ("data", 1.0), "kb": ("data", 1024.0), "mb": ("data", 1024.0 ** 2),
    "gb": ("data", 1024.0 ** 3), "tb": ("data", 1024.0 ** 4),
    # Velocidad (base: m/s)
    "m/s": ("speed", 1.0), "ms": ("speed", 1.0), "km/h": ("speed", 1000.0 / 3600.0),
    "kmh": ("speed", 1000.0 / 3600.0), "mph": ("speed", 1609.344 / 3600.0),
    "kn": ("speed", 1852.0 / 3600.0), "nudos": ("speed", 1852.0 / 3600.0),
    # Tiempo (base: segundo)
    "s": ("time", 1.0), "seg": ("time", 1.0), "min": ("time", 60.0),
    "h": ("time", 3600.0), "hr": ("time", 3600.0), "hrs": ("time", 3600.0),
    "d": ("time", 86400.0), "dia": ("time", 86400.0), "dias": ("time", 86400.0),
}
_TEMP_UNITS = {"c", "°c", "f", "°f", "k"}


def _format_num(value: float) -> str:
    if value.is_integer() and abs(value) < 1e15:
        return str(int(value))
    rounded = round(value, 6)
    if isinstance(rounded, float) and rounded.is_integer() and abs(rounded) < 1e15:
        return str(int(rounded))
    return f"{rounded:.6g}"


def _convert_units(query: str) -> dict | None:
    m = _UNIT_RE.match(query)
    if not m:
        return None
    val = float(m.group(1))
    src = m.group(2).lower()
    dst = m.group(3).lower()

    if src in _TEMP_UNITS and dst in _TEMP_UNITS:
        s, d = src.lstrip("°"), dst.lstrip("°")
        c = val if s == "c" else ((val - 32.0) * 5.0 / 9.0 if s == "f" else val - 273.15)
        out = c if d == "c" else (c * 9.0 / 5.0 + 32.0 if d == "f" else c + 273.15)
        unit_lbl = "K" if d == "k" else f"°{d.upper()}"
        formatted = f"{_format_num(out)} {unit_lbl}"
        return {
            "id": "util:unit",
            "kind": "util",
            "icon": "✦",
            "name": formatted,
            "value": formatted,
            "subtitle": tr("launcher.util_unit_sub", expr=query),
            "keywords": "",
        }

    src_info = _LINEAR_UNITS.get(src)
    dst_info = _LINEAR_UNITS.get(dst)
    if not src_info or not dst_info or src_info[0] != dst_info[0]:
        return None
    out = val * src_info[1] / dst_info[1]
    formatted = f"{_format_num(out)} {m.group(3)}"
    return {
        "id": "util:unit",
        "kind": "util",
        "icon": "✦",
        "name": formatted,
        "value": formatted,
        "subtitle": tr("launcher.util_unit_sub", expr=query),
        "keywords": "",
    }


_HEX_COLOR_RE = re.compile(r"^#([0-9a-fA-F]{3}|[0-9a-fA-F]{6})$")
_RGB_COLOR_RE = re.compile(r"^rgb\(\s*(\d{1,3})\s*,\s*(\d{1,3})\s*,\s*(\d{1,3})\s*\)$", re.IGNORECASE)


def _convert_color(query: str) -> dict | None:
    m_hex = _HEX_COLOR_RE.match(query)
    if m_hex:
        h = m_hex.group(1)
        if len(h) == 3:
            h = "".join(c * 2 for c in h)
        r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
        hex_str = f"#{h.lower()}"
        hue, lit, sat = colorsys.rgb_to_hls(r / 255.0, g / 255.0, b / 255.0)
        rgb_str = f"rgb({r}, {g}, {b})"
        hsl_str = f"hsl({round(hue * 360)}°, {round(sat * 100)}%, {round(lit * 100)}%)"
        return {
            "id": "util:color",
            "kind": "util",
            "icon": "■",
            "icon_fg": hex_str,
            "name": rgb_str,
            "value": rgb_str,
            "subtitle": tr("launcher.util_color_sub", alt=f"{hex_str}  ·  {hsl_str}"),
            "keywords": "",
        }

    m_rgb = _RGB_COLOR_RE.match(query)
    if m_rgb:
        r, g, b = int(m_rgb.group(1)), int(m_rgb.group(2)), int(m_rgb.group(3))
        if max(r, g, b) > 255:
            return None
        hex_str = f"#{r:02x}{g:02x}{b:02x}"
        hue, lit, sat = colorsys.rgb_to_hls(r / 255.0, g / 255.0, b / 255.0)
        hsl_str = f"hsl({round(hue * 360)}°, {round(sat * 100)}%, {round(lit * 100)}%)"
        return {
            "id": "util:color",
            "kind": "util",
            "icon": "■",
            "icon_fg": hex_str,
            "name": hex_str,
            "value": hex_str,
            "subtitle": tr("launcher.util_color_sub", alt=hsl_str),
            "keywords": "",
        }
    return None


# (Nombre visible, clave IANA, offset estándar en horas como respaldo si falta tzdata)
_CITY_TIMEZONES: dict[str, tuple[str, str, float]] = {
    "utc": ("UTC", "UTC", 0.0),
    "gmt": ("GMT", "UTC", 0.0),
    "cdmx": ("Ciudad de México", "America/Mexico_City", -6.0),
    "mexico": ("Ciudad de México", "America/Mexico_City", -6.0),
    "monterrey": ("Monterrey", "America/Monterrey", -6.0),
    "bogota": ("Bogotá", "America/Bogota", -5.0),
    "lima": ("Lima", "America/Lima", -5.0),
    "ny": ("Nueva York", "America/New_York", -5.0),
    "nyc": ("Nueva York", "America/New_York", -5.0),
    "nueva york": ("Nueva York", "America/New_York", -5.0),
    "new york": ("Nueva York", "America/New_York", -5.0),
    "miami": ("Miami", "America/New_York", -5.0),
    "la": ("Los Ángeles", "America/Los_Angeles", -8.0),
    "los angeles": ("Los Ángeles", "America/Los_Angeles", -8.0),
    "sf": ("San Francisco", "America/Los_Angeles", -8.0),
    "buenos aires": ("Buenos Aires", "America/Argentina/Buenos_Aires", -3.0),
    "santiago": ("Santiago", "America/Santiago", -4.0),
    "sao paulo": ("São Paulo", "America/Sao_Paulo", -3.0),
    "madrid": ("Madrid", "Europe/Madrid", 1.0),
    "espana": ("Madrid", "Europe/Madrid", 1.0),
    "barcelona": ("Barcelona", "Europe/Madrid", 1.0),
    "londres": ("Londres", "Europe/London", 0.0),
    "london": ("Londres", "Europe/London", 0.0),
    "paris": ("París", "Europe/Paris", 1.0),
    "berlin": ("Berlín", "Europe/Berlin", 1.0),
    "roma": ("Roma", "Europe/Rome", 1.0),
    "tokio": ("Tokio", "Asia/Tokyo", 9.0),
    "tokyo": ("Tokio", "Asia/Tokyo", 9.0),
    "seul": ("Seúl", "Asia/Seoul", 9.0),
    "seoul": ("Seúl", "Asia/Seoul", 9.0),
    "sidney": ("Sídney", "Australia/Sydney", 10.0),
    "sydney": ("Sídney", "Australia/Sydney", 10.0),
}


def _lookup_timezone(city_query: str) -> dict | None:
    key = normalize_text(city_query)
    if not key:
        return None
    match = _CITY_TIMEZONES.get(key)
    if not match:
        for k, val in _CITY_TIMEZONES.items():
            if k.startswith(key) or key in k:
                match = val
                break
    if not match:
        return None
    city_name, iana, fallback_hours = match
    now_utc = datetime.now(timezone.utc)
    tz_obj = None
    try:
        from zoneinfo import ZoneInfo

        tz_obj = ZoneInfo(iana)
    except Exception:
        tz_obj = timezone(timedelta(hours=fallback_hours))
    local_dt = now_utc.astimezone(tz_obj)
    time_str = local_dt.strftime("%H:%M  (%Y-%m-%d)")
    off = local_dt.utcoffset() or timedelta(0)
    total_min = int(off.total_seconds() // 60)
    sign = "+" if total_min >= 0 else "-"
    hh, mm = divmod(abs(total_min), 60)
    offset_lbl = f"UTC{sign}{hh:02d}:{mm:02d}"
    return {
        "id": f"util:tz:{iana}",
        "kind": "util",
        "icon": "◷",
        "name": time_str,
        "value": local_dt.strftime("%Y-%m-%d %H:%M"),
        "subtitle": tr("launcher.util_tz_sub", city=city_name, offset=offset_lbl),
        "keywords": "",
    }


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


def _folder_mode_label(mode: str, custom_cmd: str = "") -> str:
    mode = (mode or "explorer").strip().lower()
    if mode == "terminal":
        return tr("launcher.folder_opt_terminal")
    if mode == "vscode":
        return tr("launcher.folder_opt_vscode")
    if mode == "zed":
        return tr("launcher.folder_opt_zed")
    if mode == "custom":
        cmd = str(custom_cmd or "").strip().strip('"')
        return os.path.splitext(os.path.basename(cmd))[0] if cmd else tr("launcher.folder_opt_custom")
    return tr("launcher.folder_opt_explorer")


def load_favorite_folders() -> list[dict]:
    """Devuelve las carpetas favoritas configuradas en config.json."""
    try:
        raw = ConfigManager.get("launcher_folders", []) or []
        global_editor = str(ConfigManager.get("launcher_folder_editor", "vscode") or "vscode")
        global_custom = str(ConfigManager.get("launcher_folder_custom_editor", "") or "")
    except Exception:
        return []
    if not isinstance(raw, list):
        return []
    editor_lbl = _folder_mode_label(global_editor, global_custom)
    out: list[dict] = []
    seen: set[str] = set()
    for entry in raw:
        if not isinstance(entry, dict):
            continue
        name = str(entry.get("name") or "").strip()
        path = str(entry.get("path") or "").strip()
        if not name or not path:
            continue
        key = name.lower()
        if key in seen:
            continue
        seen.add(key)
        open_with = str(entry.get("open_with") or "explorer").strip().lower()
        custom_cmd = str(entry.get("custom_cmd") or "").strip()
        default_lbl = _folder_mode_label(open_with, custom_cmd or global_custom)
        out.append({
            "id": f"folder:{key}",
            "name": name,
            "path": path,
            "target": path,
            "open_with": open_with,
            "custom_cmd": custom_cmd,
            "kind": "folder",
            "icon": "▣",
            "subtitle": tr(
                "launcher.folder_sub",
                path=_truncate(path, 26),
                default=default_lbl,
                editor=editor_lbl,
            ),
            "keywords": f"carpeta folder dir {os.path.basename(path)} {path}".strip(),
        })
    return out


def filter_launcher_items(
    apps: list[dict],
    system_commands: list[dict],
    query: str,
    usage: dict | None = None,
    limit: int = 12,
    actions: list[dict] | None = None,
    allow_ai_fallback: bool = False,
    clipboard_history=None,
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
            if cmd["id"] not in used_ids and cmd.get("command_id") != "refresh_apps"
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


def load_launcher_cache(path: str | None = None) -> tuple[list[dict], float]:
    """Lee el índice en disco de apps instaladas (`launcher_cache.json`)."""
    target = path or LAUNCHER_CACHE_FILE
    try:
        with open(target, encoding="utf-8") as fh:
            data = json.load(fh)
        apps = data.get("apps")
        updated_at = float(data.get("updated_at") or 0.0)
        if isinstance(apps, list):
            clean = [a for a in apps if isinstance(a, dict) and a.get("name") and a.get("target")]
            return clean, updated_at
    except Exception:
        pass
    return [], 0.0


def save_launcher_cache(apps: list[dict], path: str | None = None) -> None:
    """Guarda en disco el índice de apps instaladas para evitar reescanear en cada arranque."""
    target = path or LAUNCHER_CACHE_FILE
    try:
        parent = os.path.dirname(target)
        if parent:
            os.makedirs(parent, exist_ok=True)
        tmp = f"{target}.tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump({"updated_at": time.time(), "apps": apps}, fh, ensure_ascii=False)
        os.replace(tmp, target)
    except Exception:
        pass


def load_custom_launcher_apps() -> list[dict]:
    """Devuelve los programas portables/personalizados definidos en config.json."""
    try:
        raw = ConfigManager.get("launcher_custom_apps", []) or []
    except Exception:
        return []
    if not isinstance(raw, list):
        return []
    out: list[dict] = []
    seen: set[str] = set()
    for entry in raw:
        if not isinstance(entry, dict):
            continue
        name = str(entry.get("name") or "").strip()
        target = str(entry.get("target") or "").strip()
        if not name or not target:
            continue
        key = name.lower()
        if key in seen:
            continue
        seen.add(key)
        args = str(entry.get("args") or "").strip()
        keywords = str(entry.get("keywords") or "").strip()
        out.append({
            "id": f"custom:{key}",
            "name": name,
            "target": target,
            "args": args,
            "kind": "custom",
            "icon": "◆",
            "subtitle": target,
            "keywords": f"portable {os.path.basename(target)} {keywords}".strip(),
        })
    return out


LAUNCHER_DISK_CACHE_TTL = 86400.0  # reutilizar índice en disco 24 horas entre arranques

