"""
Escriba — Lanzador: persistencia (caché de apps en disco, apps personalizadas y carpetas favoritas).
"""

from __future__ import annotations

import json
import os
import time

from escriba.core.config import ConfigManager, tr
from escriba.core.constants import LAUNCHER_CACHE_FILE
from escriba.core.log import log_exception
from escriba.launcher.text import _truncate


LAUNCHER_DISK_CACHE_TTL = 86400.0  # reutilizar índice en disco 24 horas entre arranques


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
        log_exception()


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


# ─────────────────────────────────────────────────────────────
# Snippets (plantillas de texto) y notas rápidas
# ─────────────────────────────────────────────────────────────
def load_snippets() -> list[dict]:
    """Snippets de `config.json` (`snippets`: lista de {"name", "text"}), ya validados."""
    raw = ConfigManager.get("snippets", []) or []
    out: list[dict] = []
    seen: set[str] = set()
    if not isinstance(raw, list):
        return out
    for entry in raw:
        if not isinstance(entry, dict):
            continue
        name = str(entry.get("name", "")).strip()
        text = str(entry.get("text", ""))
        key = name.lower()
        if not name or not text or key in seen:
            continue
        seen.add(key)
        out.append({"name": name, "text": text})
    return out


def save_snippet(name: str, text: str) -> bool:
    """Crea o reemplaza (sin distinguir mayúsculas) el snippet `name`. False si falta algo."""
    clean = (name or "").strip().lstrip(";").strip()
    if not clean or not text:
        return False
    snippets = [s for s in load_snippets() if s["name"].lower() != clean.lower()]
    snippets.append({"name": clean, "text": text})
    snippets.sort(key=lambda s: s["name"].lower())
    ConfigManager.set("snippets", snippets)
    return True


def delete_snippet(name: str) -> bool:
    snippets = load_snippets()
    kept = [s for s in snippets if s["name"].lower() != (name or "").strip().lower()]
    if len(kept) == len(snippets):
        return False
    ConfigManager.set("snippets", kept)
    return True


def notes_path() -> str:
    """Archivo Markdown de notas rápidas (`notes_file` en config o `notes.md` junto a config.json)."""
    from escriba.core.constants import CONFIG_DIR

    custom = str(ConfigManager.get("notes_file", "") or "").strip()
    return os.path.expanduser(custom) if custom else os.path.join(CONFIG_DIR, "notes.md")


def append_note(text: str, path: str | None = None, now: float | None = None) -> str:
    """Añade `text` como viñeta con fecha y hora al final del archivo de notas. Devuelve la ruta."""
    target = path or notes_path()
    body = (text or "").strip()
    if not body:
        raise ValueError("empty note")
    directory = os.path.dirname(os.path.abspath(target))
    if directory:
        os.makedirs(directory, exist_ok=True)
    stamp = time.strftime("%Y-%m-%d %H:%M", time.localtime(now))
    lines = body.splitlines()
    entry = f"- **{stamp}** — {lines[0]}"
    if len(lines) > 1:
        entry += "".join(f"\n  {line}" for line in lines[1:])
    needs_newline = False
    if os.path.exists(target) and os.path.getsize(target) > 0:
        with open(target, "rb") as f:
            f.seek(-1, os.SEEK_END)
            needs_newline = f.read(1) != b"\n"
    with open(target, "a", encoding="utf-8") as f:
        f.write(("\n" if needs_newline else "") + entry + "\n")
    return target
