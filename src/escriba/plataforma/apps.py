"""
Escriba — Capa de plataforma: descubrimiento y lanzamiento de apps, carpetas y comandos del sistema.

Submódulo interno re-exportado por `escriba.plataforma`.
"""

from __future__ import annotations

import json
import os
import re
import shlex
import shutil
import subprocess
import sys

from escriba.core.log import log_exception


def _plat():
    return sys.modules["escriba.plataforma"]


def _tr(key: str, **kwargs) -> str:
    from escriba.core.config import tr

    return tr(key, **kwargs)


# ─────────────────────────────────────────────────────────────
# Lanzador de aplicaciones y comandos del sistema (estilo Ueli)
# ─────────────────────────────────────────────────────────────
_CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
_DESKTOP_FIELD_RE = re.compile(r"%[fFuUdDnNickvm]")
_IGNORED_APP_PREFIXES = ("uninstall", "desinstalar", "remove ", "eliminar ")


def _is_ignored_app_name(name: str) -> bool:
    low = (name or "").strip().lower()
    if not low:
        return True
    if low.startswith(_IGNORED_APP_PREFIXES):
        return True
    if low.endswith(" uninstall") or low.endswith(" uninstaller"):
        return True
    return False


def _discover_windows_start_menu(dirs: list[str] | None = None) -> list[dict]:
    """Escanea accesos directos del Menú Inicio de Windows (.lnk, .url, .appref-ms, .exe)."""
    if dirs is None:
        dirs = []
        for env_var in ("PROGRAMDATA", "APPDATA"):
            base = os.environ.get(env_var)
            if base:
                dirs.append(os.path.join(base, "Microsoft", "Windows", "Start Menu", "Programs"))
    valid_exts = {".lnk", ".url", ".appref-ms", ".exe"}
    found: list[dict] = []
    seen: set[str] = set()
    for root_dir in dirs:
        if not root_dir or not os.path.isdir(root_dir):
            continue
        for cur_root, _, files in os.walk(root_dir):
            rel = os.path.relpath(cur_root, root_dir)
            folder_hint = "" if rel == "." else rel.replace("\\", " / ")
            for fname in files:
                stem, ext = os.path.splitext(fname)
                if ext.lower() not in valid_exts:
                    continue
                if _is_ignored_app_name(stem):
                    continue
                key = stem.strip().lower()
                if key in seen:
                    continue
                seen.add(key)
                full_path = os.path.join(cur_root, fname)
                found.append({
                    "id": f"app:{key}",
                    "name": stem.strip(),
                    "target": full_path,
                    "kind": "app",
                    "subtitle": folder_hint or full_path,
                    "keywords": folder_hint,
                })
    return found


def _parse_windows_start_apps_json(raw_json: str) -> list[dict]:
    """Convierte la salida JSON de `Get-StartApps` en entradas del lanzador."""
    text = (raw_json or "").strip()
    if not text:
        return []
    try:
        data = json.loads(text)
    except Exception:
        return []
    if isinstance(data, dict):
        data = [data]
    if not isinstance(data, list):
        return []
    out: list[dict] = []
    for entry in data:
        if not isinstance(entry, dict):
            continue
        name = str(entry.get("Name") or "").strip()
        app_id = str(entry.get("AppID") or "").strip()
        if not name or not app_id or _is_ignored_app_name(name):
            continue
        out.append({
            "id": f"uwp:{app_id.lower()}",
            "name": name,
            "target": app_id,
            "kind": "uwp",
            "subtitle": "Windows App",
            "keywords": app_id,
        })
    return out


def _discover_windows_uwp_apps() -> list[dict]:
    """Obtiene aplicaciones UWP/MSIX/Store vía PowerShell `Get-StartApps`."""
    try:
        res = subprocess.run(
            [
                "powershell", "-NoProfile", "-NonInteractive", "-Command",
                "[Console]::OutputEncoding = [System.Text.Encoding]::UTF8; "
                "Get-StartApps | ConvertTo-Json -Compress",
            ],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            timeout=6, creationflags=_CREATE_NO_WINDOW,
        )
        if res.returncode == 0 and res.stdout:
            return _parse_windows_start_apps_json(res.stdout)
    except Exception:
        log_exception()
    return []


def _discover_windows_app_paths() -> list[dict]:
    """Lee ejecutables registrados en HKLM/HKCU App Paths de Windows."""
    try:
        import winreg
    except Exception:
        return []
    out: list[dict] = []
    subkey_path = r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths"
    for hive in (getattr(winreg, "HKEY_LOCAL_MACHINE", None), getattr(winreg, "HKEY_CURRENT_USER", None)):
        if hive is None:
            continue
        try:
            with winreg.OpenKey(hive, subkey_path) as root_key:
                idx = 0
                while True:
                    try:
                        exe_name = winreg.EnumKey(root_key, idx)
                        idx += 1
                    except OSError:
                        break
                    try:
                        with winreg.OpenKey(root_key, exe_name) as app_key:
                            val, _ = winreg.QueryValueEx(app_key, "")
                    except OSError:
                        continue
                    target = os.path.expandvars(str(val or "").strip().strip('"'))
                    if not target or not os.path.isfile(target):
                        continue
                    stem = os.path.splitext(exe_name)[0].strip()
                    if _is_ignored_app_name(stem):
                        continue
                    out.append({
                        "id": f"app:{stem.lower()}",
                        "name": stem,
                        "target": target,
                        "kind": "app",
                        "subtitle": target,
                        "keywords": exe_name,
                    })
        except OSError:
            continue
    return out


def _discover_windows_apps() -> list[dict]:
    merged: dict[str, dict] = {}
    for entry in _discover_windows_start_menu():
        merged[entry["name"].lower()] = entry
    for entry in _discover_windows_uwp_apps():
        merged.setdefault(entry["name"].lower(), entry)
    for entry in _discover_windows_app_paths():
        merged.setdefault(entry["name"].lower(), entry)
    return sorted(merged.values(), key=lambda a: a["name"].lower())


def _discover_macos_apps(dirs: list[str] | None = None) -> list[dict]:
    """Escanea paquetes .app en las carpetas estándar de macOS."""
    if dirs is None:
        dirs = [
            "/Applications",
            "/System/Applications",
            "/System/Applications/Utilities",
            os.path.expanduser("~/Applications"),
        ]
    found: dict[str, dict] = {}
    for base in dirs:
        if not base or not os.path.isdir(base):
            continue
        try:
            entries = os.listdir(base)
        except OSError:
            continue
        for item in entries:
            full = os.path.join(base, item)
            if item.endswith(".app") and os.path.isdir(full):
                name = item[:-4].strip()
                if name and name.lower() not in found:
                    found[name.lower()] = {
                        "id": f"app:{name.lower()}",
                        "name": name,
                        "target": full,
                        "kind": "app",
                        "subtitle": base,
                        "keywords": "",
                    }
            elif os.path.isdir(full) and not item.startswith("."):
                try:
                    sub_entries = os.listdir(full)
                except OSError:
                    continue
                for sub in sub_entries:
                    if sub.endswith(".app"):
                        sub_full = os.path.join(full, sub)
                        name = sub[:-4].strip()
                        if name and name.lower() not in found:
                            found[name.lower()] = {
                                "id": f"app:{name.lower()}",
                                "name": name,
                                "target": sub_full,
                                "kind": "app",
                                "subtitle": full,
                                "keywords": item,
                            }
    return sorted(found.values(), key=lambda a: a["name"].lower())


def _parse_desktop_file(path: str) -> dict | None:
    """Extrae Name y Exec de un archivo .desktop de Linux (XDG)."""
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            lines = fh.readlines()
    except OSError:
        return None
    in_section = False
    fields: dict[str, str] = {}
    for raw in lines:
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("["):
            if in_section:
                break
            in_section = line == "[Desktop Entry]"
            continue
        if not in_section or "=" not in line:
            continue
        k, v = line.split("=", 1)
        fields.setdefault(k.strip(), v.strip())
    if fields.get("Type") != "Application":
        return None
    if fields.get("NoDisplay", "").lower() == "true" or fields.get("Hidden", "").lower() == "true":
        return None
    name = fields.get("Name", "").strip()
    exec_cmd = fields.get("Exec", "").strip()
    if not name or not exec_cmd:
        return None
    generic = fields.get("GenericName", "").strip()
    keywords = fields.get("Keywords", "").replace(";", " ").strip()
    return {
        "id": f"app:{name.lower()}",
        "name": name,
        "target": exec_cmd,
        "kind": "app",
        "subtitle": generic or os.path.basename(path),
        "keywords": f"{generic} {keywords}".strip(),
    }


def _discover_linux_apps(dirs: list[str] | None = None) -> list[dict]:
    """Escanea archivos .desktop en directorios estándar de aplicaciones XDG."""
    if dirs is None:
        dirs = [
            os.path.expanduser("~/.local/share/applications"),
            "/usr/local/share/applications",
            "/usr/share/applications",
            "/var/lib/flatpak/exports/share/applications",
            "/var/lib/snapd/desktop/applications",
        ]
    found: dict[str, dict] = {}
    for base in dirs:
        if not base or not os.path.isdir(base):
            continue
        for cur_root, _, files in os.walk(base):
            for fname in files:
                if not fname.endswith(".desktop"):
                    continue
                entry = _parse_desktop_file(os.path.join(cur_root, fname))
                if entry and entry["name"].lower() not in found:
                    found[entry["name"].lower()] = entry
    return sorted(found.values(), key=lambda a: a["name"].lower())


def discover_installed_apps() -> list[dict]:
    """Devuelve las aplicaciones instaladas en el sistema operativo actual."""
    if _plat().IS_WINDOWS:
        return _discover_windows_apps()
    if _plat().IS_MAC:
        return _discover_macos_apps()
    return _discover_linux_apps()


def _split_windows_args(raw_args: str) -> list[str]:
    """Separa argumentos al estilo de Windows quitando las comillas que los agrupan.

    `shlex.split(posix=False)` respeta `"C:/Mi carpeta/a.txt"` como un solo argumento pero
    conserva las comillas; `subprocess` las volvería a escapar y el programa recibiría `"…"`.
    """
    out = []
    for arg in shlex.split(raw_args, posix=False):
        if len(arg) >= 2 and arg[0] == arg[-1] == '"':
            arg = arg[1:-1]
        out.append(arg)
    return out


def launch_app(app_entry: dict, as_admin: bool = False) -> None:
    """Abre una aplicación descubierta o un programa portable/personalizado."""
    target = str(app_entry.get("target") or "").strip()
    if not target:
        raise ValueError(_tr("apps.err.no_target"))
    kind = app_entry.get("kind", "app")
    raw_args = str(app_entry.get("args") or "").strip()
    if _plat().IS_WINDOWS:
        if kind == "uwp":
            subprocess.Popen(
                ["explorer.exe", f"shell:AppsFolder\\{target}"],
                creationflags=_CREATE_NO_WINDOW,
            )
            return
        cwd = os.path.dirname(target) if os.path.isfile(target) else None
        if as_admin:
            import ctypes as _ctypes

            ret = _ctypes.windll.shell32.ShellExecuteW(
                None, "runas", target, raw_args or None, cwd or None, 1
            )
            if isinstance(ret, int) and ret <= 32 and ret != 5:
                raise OSError(_tr("apps.err.shell_exec", verb="runas", code=ret))
            return
        if raw_args:
            if target.lower().endswith(".lnk"):
                import ctypes as _ctypes

                ret = _ctypes.windll.shell32.ShellExecuteW(
                    None, "open", target, raw_args, cwd or None, 1
                )
                if isinstance(ret, int) and ret <= 32:
                    raise OSError(_tr("apps.err.shell_exec", verb="open", code=ret))
                return
            extra_args = _split_windows_args(raw_args)
            subprocess.Popen([target, *extra_args], cwd=cwd or None)
        elif kind == "custom" and target.lower().endswith(".exe") and os.path.isfile(target):
            subprocess.Popen([target], cwd=cwd or None)
        else:
            os.startfile(target)  # type: ignore[attr-defined]
    elif _plat().IS_MAC:
        cmd = ["open", "-a", target]
        if raw_args:
            cmd.extend(["--args", *shlex.split(raw_args)])
        subprocess.Popen(cmd, start_new_session=True)
    else:
        cleaned = _DESKTOP_FIELD_RE.sub("", target).strip()
        cmd = shlex.split(cleaned)
        if not cmd:
            raise ValueError(_tr("apps.err.empty_exec"))
        if raw_args:
            cmd.extend(shlex.split(raw_args))
        cwd = os.path.dirname(cmd[0]) if kind == "custom" and os.path.isfile(cmd[0]) else None
        subprocess.Popen(cmd, cwd=cwd or None, start_new_session=True)


def run_system_command(command_id: str) -> None:
    """Ejecuta un comando de energía/sesión del sistema (shutdown, restart, sleep, lock, sign_out)."""
    if _plat().IS_WINDOWS:
        if command_id == "shutdown":
            subprocess.Popen(["shutdown", "/s", "/t", "0"], creationflags=_CREATE_NO_WINDOW)
        elif command_id == "restart":
            subprocess.Popen(["shutdown", "/r", "/t", "0"], creationflags=_CREATE_NO_WINDOW)
        elif command_id == "sleep":
            import ctypes as _ctypes

            _ctypes.windll.powrprof.SetSuspendState(False, False, False)
        elif command_id == "lock":
            import ctypes as _ctypes

            _ctypes.windll.user32.LockWorkStation()
        elif command_id == "sign_out":
            subprocess.Popen(["shutdown", "/l"], creationflags=_CREATE_NO_WINDOW)
        else:
            raise ValueError(_tr("apps.err.unknown_cmd", cmd=command_id))
        return

    if _plat().IS_MAC:
        mac_cmds = {
            "shutdown": ["osascript", "-e", 'tell application "System Events" to shut down'],
            "restart": ["osascript", "-e", 'tell application "System Events" to restart'],
            "sleep": ["pmset", "sleepnow"],
            "lock": ["pmset", "displaysleepnow"],
            "sign_out": ["osascript", "-e", 'tell application "System Events" to log out'],
        }
        cmd = mac_cmds.get(command_id)
        if not cmd:
            raise ValueError(_tr("apps.err.unknown_cmd", cmd=command_id))
        subprocess.Popen(cmd, start_new_session=True)
        return

    # Linux
    if command_id == "shutdown":
        cmd = ["systemctl", "poweroff"] if shutil.which("systemctl") else ["shutdown", "-h", "now"]
    elif command_id == "restart":
        cmd = ["systemctl", "reboot"] if shutil.which("systemctl") else ["reboot"]
    elif command_id == "sleep":
        cmd = ["systemctl", "suspend"]
    elif command_id == "lock":
        cmd = ["loginctl", "lock-session"] if shutil.which("loginctl") else ["xdg-screensaver", "lock"]
    elif command_id == "sign_out":
        user = os.environ.get("USER") or ""
        cmd = ["loginctl", "terminate-user", user] if user else ["loginctl", "terminate-session", "self"]
    else:
        raise ValueError(_tr("apps.err.unknown_cmd", cmd=command_id))
    subprocess.Popen(cmd, start_new_session=True)


def _find_editor_executable(editor_id: str) -> str | None:
    """Localiza el ejecutable de editores soportados (`vscode`, `zed`)."""
    editor_id = (editor_id or "").strip().lower()
    if editor_id == "vscode":
        found = shutil.which("code")
        if found:
            return found
        if _plat().IS_WINDOWS:
            candidates = [
                os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs", "Microsoft VS Code", "bin", "code.cmd"),
                os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs", "Microsoft VS Code", "Code.exe"),
                os.path.join(os.environ.get("PROGRAMFILES", ""), "Microsoft VS Code", "bin", "code.cmd"),
                os.path.join(os.environ.get("PROGRAMFILES", ""), "Microsoft VS Code", "Code.exe"),
            ]
            for c in candidates:
                if c and os.path.isfile(c):
                    return c
        elif _plat().IS_MAC and os.path.isdir("/Applications/Visual Studio Code.app"):
            return "/Applications/Visual Studio Code.app"
        return None

    if editor_id == "zed":
        found = shutil.which("zed")
        if found:
            return found
        if _plat().IS_WINDOWS:
            candidates = [
                os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs", "Zed", "Zed.exe"),
                os.path.join(os.environ.get("LOCALAPPDATA", ""), "Zed", "Zed.exe"),
                os.path.join(os.environ.get("PROGRAMFILES", ""), "Zed", "Zed.exe"),
            ]
            for c in candidates:
                if c and os.path.isfile(c):
                    return c
        elif _plat().IS_MAC and os.path.isdir("/Applications/Zed.app"):
            return "/Applications/Zed.app"
        return None

    return None


def open_path(path: str) -> None:
    """Abre un archivo o carpeta con la aplicación predeterminada del sistema."""
    target = os.path.expanduser(str(path or "").strip())
    if not target or not os.path.exists(target):
        raise FileNotFoundError(target or path)
    if _plat().IS_WINDOWS:
        os.startfile(target)  # type: ignore[attr-defined]
    elif _plat().IS_MAC:
        subprocess.Popen(["open", target], start_new_session=True)
    else:
        subprocess.Popen(["xdg-open", target], start_new_session=True)


def open_folder(path: str, mode: str = "explorer", custom_cmd: str = "") -> None:
    """Abre una carpeta en el explorador, la terminal, VS Code, Zed o un programa personalizado."""
    folder = os.path.expandvars(os.path.expanduser(str(path or "").strip().strip('"')))
    if not folder or not os.path.isdir(folder):
        raise FileNotFoundError(_tr("apps.err.folder_not_found", folder=folder or path))

    mode = (mode or "explorer").strip().lower()
    if mode == "explorer":
        if _plat().IS_WINDOWS:
            os.startfile(folder)  # type: ignore[attr-defined]
        elif _plat().IS_MAC:
            subprocess.Popen(["open", folder], start_new_session=True)
        else:
            subprocess.Popen(["xdg-open", folder], start_new_session=True)
        return

    if mode == "terminal":
        if _plat().IS_WINDOWS:
            if shutil.which("wt"):
                subprocess.Popen(["wt", "-d", folder])
                return
            shell = shutil.which("pwsh") or shutil.which("powershell") or "cmd.exe"
            new_console = getattr(subprocess, "CREATE_NEW_CONSOLE", 0)
            if os.path.basename(shell).lower().startswith("cmd"):
                subprocess.Popen([shell, "/k"], cwd=folder, creationflags=new_console)
            else:
                subprocess.Popen([shell, "-NoExit"], cwd=folder, creationflags=new_console)
            return
        if _plat().IS_MAC:
            subprocess.Popen(["open", "-a", "Terminal", folder], start_new_session=True)
            return
        for term in ("x-terminal-emulator", "gnome-terminal", "konsole", "alacritty", "kitty", "xterm"):
            exe = shutil.which(term)
            if exe:
                subprocess.Popen([exe], cwd=folder, start_new_session=True)
                return
        raise FileNotFoundError(_tr("apps.err.no_terminal"))

    if mode in ("vscode", "zed"):
        exe = _plat()._find_editor_executable(mode)
        if not exe:
            label = "VS Code" if mode == "vscode" else "Zed"
            raise FileNotFoundError(_tr("apps.err.editor_not_found", editor=label))
        if _plat().IS_MAC and exe.endswith(".app"):
            subprocess.Popen(["open", "-a", exe, folder], start_new_session=True)
        elif _plat().IS_WINDOWS and exe.lower().endswith((".cmd", ".bat")):
            subprocess.Popen([exe, folder], creationflags=_CREATE_NO_WINDOW)
        else:
            kwargs = {} if _plat().IS_WINDOWS else {"start_new_session": True}
            subprocess.Popen([exe, folder], **kwargs)
        return

    # Programa personalizado (ruta o comando)
    raw_cmd = str(custom_cmd or "").strip()
    if not raw_cmd:
        raise ValueError(_tr("apps.err.no_custom_editor"))
    if os.path.exists(raw_cmd.strip('"')):
        parts = [raw_cmd.strip('"')]
    else:
        parts = [p.strip('"') for p in shlex.split(raw_cmd, posix=not _plat().IS_WINDOWS)]
    if not parts:
        raise ValueError(_tr("apps.err.empty_custom_cmd"))
    if _plat().IS_MAC and len(parts) == 1 and parts[0].endswith(".app"):
        subprocess.Popen(["open", "-a", parts[0], folder], start_new_session=True)
    elif _plat().IS_WINDOWS and parts[0].lower().endswith((".cmd", ".bat")):
        subprocess.Popen([*parts, folder], creationflags=_CREATE_NO_WINDOW)
    else:
        kwargs = {} if _plat().IS_WINDOWS else {"start_new_session": True}
        subprocess.Popen([*parts, folder], **kwargs)


