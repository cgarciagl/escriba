"""
Escriba — Transformaciones locales de texto (sin IA).

Funciones puras e instantáneas que se ofrecen en el menú del asistente junto a
las acciones de IA: cambian mayúsculas, convierten a `snake_case`/`camelCase`,
unen, ordenan o deduplican líneas y cuentan palabras. No gastan API y
funcionan sin conexión.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Callable

from escriba.core.config import tr

_WORD_SPLIT_RE = re.compile(r"[^0-9A-Za-zÀ-ÖØ-öø-ÿ]+")
_CAMEL_BOUNDARY_RE = re.compile(r"(?<=[a-zà-ÿ0-9])(?=[A-ZÀ-Ö])")


def _words(text: str) -> list[str]:
    """Separa en palabras respetando `camelCase`, guiones y guiones bajos."""
    spaced = _CAMEL_BOUNDARY_RE.sub(" ", text or "")
    return [w for w in _WORD_SPLIT_RE.split(spaced) if w]


def _per_line(fn: Callable[[str], str], text: str) -> str:
    return "\n".join(fn(line) for line in (text or "").split("\n"))


def to_upper(text: str) -> str:
    return (text or "").upper()


def to_lower(text: str) -> str:
    return (text or "").lower()


def to_title(text: str) -> str:
    """Cada palabra con inicial mayúscula (sin el problema de `str.title()` con apóstrofos)."""
    return re.sub(
        r"[^\W\d_]+(?:['’][^\W\d_]+)?",
        lambda m: m.group(0)[0].upper() + m.group(0)[1:].lower(),
        text or "",
    )


def to_sentence(text: str) -> str:
    """Tipo oración: minúsculas con mayúscula tras punto, cierre de pregunta o salto de línea."""
    low = (text or "").lower()
    return re.sub(
        r"(^|[.!?]\s+|\n\s*)([¿¡\"«(]*)([^\W\d_])",
        lambda m: m.group(1) + m.group(2) + m.group(3).upper(),
        low,
    )


def to_snake(text: str) -> str:
    return _per_line(lambda line: "_".join(w.lower() for w in _words(line)), text)


def to_kebab(text: str) -> str:
    return _per_line(lambda line: "-".join(w.lower() for w in _words(line)), text)


def to_camel(text: str) -> str:
    def conv(line: str) -> str:
        words = _words(line)
        if not words:
            return ""
        return words[0].lower() + "".join(w[:1].upper() + w[1:].lower() for w in words[1:])
    return _per_line(conv, text)


def to_pascal(text: str) -> str:
    return _per_line(lambda line: "".join(w[:1].upper() + w[1:].lower() for w in _words(line)), text)


def strip_accents(text: str) -> str:
    norm = unicodedata.normalize("NFKD", text or "")
    return "".join(ch for ch in norm if not unicodedata.combining(ch))


def to_slug(text: str) -> str:
    return _per_line(lambda line: "-".join(w.lower() for w in _words(strip_accents(line))), text)


def join_lines(text: str) -> str:
    """Une las líneas en un solo párrafo (útil al copiar de PDF)."""
    return " ".join((text or "").split())


def clean_spaces(text: str) -> str:
    """Quita espacios sobrantes de cada línea y colapsa las líneas vacías repetidas."""
    lines = [" ".join(line.split()) for line in (text or "").split("\n")]
    out: list[str] = []
    for line in lines:
        if not line and out and not out[-1]:
            continue
        out.append(line)
    return "\n".join(out).strip("\n")


def sort_lines(text: str) -> str:
    lines = (text or "").split("\n")
    return "\n".join(sorted(lines, key=lambda s: strip_accents(s).lower()))


def unique_lines(text: str) -> str:
    seen: set[str] = set()
    out: list[str] = []
    for line in (text or "").split("\n"):
        if line not in seen:
            seen.add(line)
            out.append(line)
    return "\n".join(out)


def reverse_lines(text: str) -> str:
    return "\n".join(reversed((text or "").split("\n")))


def text_stats(text: str) -> dict:
    """Palabras, caracteres (con y sin espacios), líneas y minutos de lectura (~200 ppm)."""
    raw = text or ""
    words = len(raw.split())
    return {
        "words": words,
        "chars": len(raw),
        "chars_no_spaces": len("".join(raw.split())),
        "lines": raw.count("\n") + 1 if raw else 0,
        "minutes": max(1, round(words / 200)) if words else 0,
    }


# (id, icono, clave de traducción, función). `stats` no transforma: solo informa.
_TRANSFORMS: list[tuple[str, str, str, Callable[[str], str] | None]] = [
    ("upper", "AA", "transform.upper", to_upper),
    ("lower", "aa", "transform.lower", to_lower),
    ("title", "Aa", "transform.title", to_title),
    ("sentence", "A.", "transform.sentence", to_sentence),
    ("snake", "_", "transform.snake", to_snake),
    ("camel", "cC", "transform.camel", to_camel),
    ("pascal", "PC", "transform.pascal", to_pascal),
    ("kebab", "-", "transform.kebab", to_kebab),
    ("slug", "/", "transform.slug", to_slug),
    ("accents", "á", "transform.accents", strip_accents),
    ("join", "⇥", "transform.join", join_lines),
    ("spaces", "␣", "transform.spaces", clean_spaces),
    ("sort", "↓", "transform.sort", sort_lines),
    ("unique", "≠", "transform.unique", unique_lines),
    ("reverse", "⇅", "transform.reverse", reverse_lines),
    ("stats", "#", "transform.stats", None),
]

TRANSFORM_IDS = tuple(t[0] for t in _TRANSFORMS)


def local_actions() -> list[dict]:
    """Transformaciones como pseudoacciones del menú (`local` = id de la transformación)."""
    section = tr("menu.section_local")
    return [
        {"label": f"{icon}  {tr(key)}", "prompt": "", "section": section, "local": tid}
        for tid, icon, key, _fn in _TRANSFORMS
    ]


def apply_transform(transform_id: str, text: str) -> str:
    """Aplica la transformación `transform_id` (KeyError si no existe o es `stats`)."""
    for tid, _icon, _key, fn in _TRANSFORMS:
        if tid == transform_id and fn is not None:
            return fn(text)
    raise KeyError(transform_id)
