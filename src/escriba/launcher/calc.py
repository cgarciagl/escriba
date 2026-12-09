"""
Escriba — Lanzador: calculadora segura (AST), utilidades offline (UUID, contraseñas, Base64,
hash, URL, timestamps, JSON) y conversores de unidades, colores y zonas horarias.
"""

from __future__ import annotations

import ast
import base64
import colorsys
import hashlib
import math
import operator
import re
import secrets
import string
import time
import uuid
from datetime import datetime, timedelta, timezone
from urllib.parse import quote, unquote

from escriba.assistant.actions import normalize_text
from escriba.core.config import ConfigManager, tr
from escriba.launcher.text import _truncate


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
    "spain": ("Madrid", "Europe/Madrid", 1.0),
    "barcelona": ("Barcelona", "Europe/Madrid", 1.0),
    "londres": ("Londres", "Europe/London", 0.0),
    "london": ("Londres", "Europe/London", 0.0),
    "paris": ("París", "Europe/Paris", 1.0),
    "berlin": ("Berlín", "Europe/Berlin", 1.0),
    "roma": ("Roma", "Europe/Rome", 1.0),
    "rome": ("Roma", "Europe/Rome", 1.0),
    "tokio": ("Tokio", "Asia/Tokyo", 9.0),
    "tokyo": ("Tokio", "Asia/Tokyo", 9.0),
    "seul": ("Seúl", "Asia/Seoul", 9.0),
    "seoul": ("Seúl", "Asia/Seoul", 9.0),
    "sidney": ("Sídney", "Australia/Sydney", 10.0),
    "sydney": ("Sídney", "Australia/Sydney", 10.0),
}

_CITY_NAMES_EN: dict[str, str] = {
    "Ciudad de México": "Mexico City",
    "Nueva York": "New York",
    "Los Ángeles": "Los Angeles",
    "Londres": "London",
    "París": "Paris",
    "Berlín": "Berlin",
    "Roma": "Rome",
    "Tokio": "Tokyo",
    "Seúl": "Seoul",
    "Sídney": "Sydney",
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
    if ConfigManager.get_language() == "en":
        city_name = _CITY_NAMES_EN.get(city_name, city_name)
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
