import os
import subprocess
import sys
import types
from unittest.mock import MagicMock

import pytest

from escriba.plataforma import linux as linux_platform


class TestToPynput:
    def test_default_on_empty_or_invalid(self):
        assert linux_platform._to_pynput(None) == linux_platform.HOTKEY_PYNPUT
        assert linux_platform._to_pynput("") == linux_platform.HOTKEY_PYNPUT
        assert linux_platform._to_pynput("E") == linux_platform.HOTKEY_PYNPUT
        assert linux_platform._to_pynput("Ctrl+UnknownKeyName") == linux_platform.HOTKEY_PYNPUT

    def test_valid_combinations(self):
        assert linux_platform._to_pynput("Ctrl+Alt+E") == "<ctrl>+<alt>+e"
        assert linux_platform._to_pynput("Super+Alt+E") == "<cmd>+<alt>+e"
        assert linux_platform._to_pynput("Ctrl+Alt+Space") == "<ctrl>+<alt>+<space>"
        assert linux_platform._to_pynput("Ctrl+Shift+F5") == "<ctrl>+<shift>+<f5>"


class TestWindowFocus:
    def test_get_foreground_window_returns_id(self, monkeypatch):
        res = subprocess.CompletedProcess(["xdotool", "getactivewindow"], 0, stdout="123456\n", stderr="")
        monkeypatch.setattr(subprocess, "run", lambda *a, **kw: res)
        assert linux_platform.get_foreground_window() == "123456"

    def test_get_foreground_window_missing_xdotool_returns_none(self, monkeypatch):
        def raise_fnf(*a, **kw):
            raise FileNotFoundError("xdotool")

        monkeypatch.setattr(subprocess, "run", raise_fnf)
        assert linux_platform.get_foreground_window() is None

    def test_activate_window_calls_xdotool(self, monkeypatch):
        calls = []

        def fake_run(cmd, **kw):
            calls.append(cmd)
            return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

        monkeypatch.setattr(subprocess, "run", fake_run)
        monkeypatch.setattr(linux_platform.time, "sleep", lambda _s: None)
        linux_platform.activate_window("999")
        assert calls == [["xdotool", "windowactivate", "--sync", "999"]]

    def test_activate_window_noop_when_none(self, monkeypatch):
        called = False

        def fake_run(*a, **kw):
            nonlocal called
            called = True

        monkeypatch.setattr(subprocess, "run", fake_run)
        linux_platform.activate_window(None)
        assert not called


class TestClipboardShortcuts:
    def test_send_copy_and_paste_use_pynput(self, monkeypatch):
        pressed_ctx = MagicMock()
        ctrl_instance = MagicMock()
        ctrl_instance.pressed.return_value = pressed_ctx

        fake_keyboard = types.SimpleNamespace(
            Controller=lambda: ctrl_instance,
            Key=types.SimpleNamespace(
                ctrl="CTRL", alt="ALT", alt_l="ALTL", alt_r="ALTR",
                ctrl_l="CTRLL", ctrl_r="CTRLR", shift="SHIFT", shift_l="SHIFTL",
                shift_r="SHIFTR", cmd="CMD", cmd_l="CMDL", cmd_r="CMDR",
            ),
        )
        fake_pynput = types.SimpleNamespace(keyboard=fake_keyboard)
        monkeypatch.setitem(sys.modules, "pynput", fake_pynput)
        monkeypatch.setattr(linux_platform.time, "sleep", lambda _s: None)

        linux_platform.send_copy()
        ctrl_instance.pressed.assert_called_with("CTRL")
        ctrl_instance.press.assert_called_with("c")
        ctrl_instance.release.assert_any_call("c")

        ctrl_instance.reset_mock()
        linux_platform.send_paste()
        ctrl_instance.pressed.assert_called_with("CTRL")
        ctrl_instance.press.assert_called_with("v")
        ctrl_instance.release.assert_any_call("v")


class TestHotkeyManager:
    def test_start_and_stop(self, monkeypatch):
        listener = MagicMock()
        captured = {}

        def fake_global_hotkeys(mapping):
            captured.update(mapping)
            return listener

        fake_keyboard = types.SimpleNamespace(GlobalHotKeys=fake_global_hotkeys)
        monkeypatch.setitem(sys.modules, "pynput", types.SimpleNamespace(keyboard=fake_keyboard))

        root = MagicMock()
        mgr = linux_platform.HotkeyManager(root, lambda: None, "Ctrl+Alt+E")
        mgr.start()
        assert "<ctrl>+<alt>+e" in captured
        listener.start.assert_called_once()

        mgr.stop()
        listener.stop.assert_called_once()

    def test_start_error_notifies_callback(self, monkeypatch):
        def fail(*_a, **_kw):
            raise RuntimeError("no X display")

        fake_keyboard = types.SimpleNamespace(GlobalHotKeys=fail)
        monkeypatch.setitem(sys.modules, "pynput", types.SimpleNamespace(keyboard=fake_keyboard))

        root = MagicMock()
        root.after = lambda _ms, fn: fn()
        errors = []
        mgr = linux_platform.HotkeyManager(root, lambda error=False: errors.append(error))
        mgr.start()
        assert errors == [True]


class TestStartupManager:
    def test_exec_line_uses_desktop_entry_quoting_for_frozen_app(self, monkeypatch):
        monkeypatch.setattr(linux_platform.sys, "frozen", True, raising=False)
        monkeypatch.setattr(linux_platform.sys, "executable", "/opt/Escriba App/Escriba")
        assert linux_platform.StartupManager._exec_line() == '"/opt/Escriba App/Escriba"'

    def test_exec_line_quotes_python_and_script_separately(self, monkeypatch):
        monkeypatch.setattr(linux_platform.sys, "frozen", False, raising=False)
        monkeypatch.setattr(linux_platform.sys, "executable", "/opt/Python Runtime/python")
        monkeypatch.setattr(linux_platform, "MAIN_SCRIPT", "/home/user/Escriba App/__main__.py")
        assert linux_platform.StartupManager._exec_line() == (
            '"/opt/Python Runtime/python" "/home/user/Escriba App/__main__.py"'
        )

    def test_desktop_quote_escapes_percent_and_exec_metacharacters(self):
        quote = linux_platform.StartupManager._desktop_quote
        assert quote("/opt/Escriba 100%") == '"/opt/Escriba 100%%"'
        assert quote('/opt/a"b') == '"/opt/a\\"b"'

    def test_enable_is_enabled_and_disable(self, tmp_path, monkeypatch):
        monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
        mgr = linux_platform.StartupManager

        assert mgr.is_enabled() is False
        mgr.enable()
        assert mgr.is_enabled() is True

        path = mgr.desktop_path()
        assert os.path.exists(path)
        content = open(path, encoding="utf-8").read()
        assert "[Desktop Entry]" in content
        assert "Name=Escriba" in content
        assert "Exec=" in content

        mgr.disable()
        assert mgr.is_enabled() is False
        # disable idempotente
        mgr.disable()


class TestWaylandAndForegroundApp:
    def test_is_wayland_checks_session_env(self, monkeypatch):
        monkeypatch.setenv("XDG_SESSION_TYPE", "wayland")
        assert linux_platform.is_wayland() is True
        monkeypatch.setenv("XDG_SESSION_TYPE", "x11")
        monkeypatch.delenv("WAYLAND_DISPLAY", raising=False)
        assert linux_platform.is_wayland() is False
        # Sin DISPLAY (XWayland ausente), WAYLAND_DISPLAY basta. Hay que borrarla: con xvfb
        # o en un escritorio X11 está definida y la comprobación daría False.
        monkeypatch.setenv("XDG_SESSION_TYPE", "")
        monkeypatch.delenv("DISPLAY", raising=False)
        monkeypatch.setenv("WAYLAND_DISPLAY", "wayland-0")
        assert linux_platform.is_wayland() is True
        monkeypatch.setenv("DISPLAY", ":0")
        assert linux_platform.is_wayland() is False

    def test_get_foreground_app_name_returns_lowercase_wm_class(self, monkeypatch):
        res = subprocess.CompletedProcess(
            ["xdotool", "getwindowclassname", "123"], 0, stdout="Code\n", stderr=""
        )
        monkeypatch.setattr(subprocess, "run", lambda *a, **kw: res)
        assert linux_platform.get_foreground_app_name("123") == "code"

    def test_wtype_fallback_on_pure_wayland(self, monkeypatch):
        monkeypatch.setenv("XDG_SESSION_TYPE", "wayland")
        monkeypatch.delenv("DISPLAY", raising=False)
        monkeypatch.setattr(linux_platform.shutil, "which", lambda cmd: "/usr/bin/wtype" if cmd == "wtype" else None)
        calls = []
        monkeypatch.setattr(
            subprocess, "run",
            lambda cmd, **kw: calls.append(cmd) or subprocess.CompletedProcess(cmd, 0),
        )
        monkeypatch.setattr(linux_platform.time, "sleep", lambda _s: None)
        linux_platform.send_paste()
        assert calls == [["wtype", "-M", "ctrl", "-k", "v", "-m", "ctrl"]]

    def test_wl_copy_and_wl_paste(self, monkeypatch):
        monkeypatch.setenv("XDG_SESSION_TYPE", "wayland")
        monkeypatch.setattr(
            linux_platform.shutil, "which",
            lambda cmd: f"/usr/bin/{cmd}" if cmd in ("wl-copy", "wl-paste") else None,
        )
        calls = []

        def fake_run(cmd, **kw):
            calls.append((cmd, kw.get("input")))
            if cmd[0] == "wl-paste":
                return subprocess.CompletedProcess(cmd, 0, stdout="pegado", stderr="")
            return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

        monkeypatch.setattr(subprocess, "run", fake_run)
        assert linux_platform.wl_copy("hola") is True
        assert linux_platform.wl_copy("hola", html_text="<p>hola</p>") is True
        assert linux_platform.wl_paste() == "pegado"
        assert calls[0] == (["wl-copy"], "hola")
        assert calls[1] == (["wl-copy", "--type", "text/html"], "<p>hola</p>")

    def test_hyprland_active_window_and_activate(self, monkeypatch):
        monkeypatch.setenv("XDG_SESSION_TYPE", "wayland")
        monkeypatch.setenv("HYPRLAND_INSTANCE_SIGNATURE", "abc123")
        monkeypatch.delenv("SWAYSOCK", raising=False)
        monkeypatch.setattr(linux_platform.shutil, "which", lambda cmd: "/usr/bin/hyprctl" if cmd == "hyprctl" else None)
        monkeypatch.setattr(linux_platform.time, "sleep", lambda _s: None)
        calls = []

        def fake_run(cmd, **kw):
            calls.append(cmd)
            if cmd[:2] == ["hyprctl", "activewindow"]:
                return subprocess.CompletedProcess(
                    cmd, 0, stdout='{"address": "0xdeadbeef", "class": "Code"}', stderr=""
                )
            return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

        monkeypatch.setattr(subprocess, "run", fake_run)
        handle = linux_platform.get_foreground_window()
        assert handle == "hyprland:0xdeadbeef"
        assert linux_platform.get_foreground_app_name(handle) == "code"
        linux_platform.activate_window(handle)
        assert ["hyprctl", "dispatch", "focuswindow", "address:0xdeadbeef"] in calls

    def test_sway_active_window_and_activate(self, monkeypatch):
        monkeypatch.setenv("XDG_SESSION_TYPE", "wayland")
        monkeypatch.delenv("HYPRLAND_INSTANCE_SIGNATURE", raising=False)
        monkeypatch.setenv("SWAYSOCK", "/tmp/sway.sock")
        monkeypatch.setattr(linux_platform.shutil, "which", lambda cmd: "/usr/bin/swaymsg" if cmd == "swaymsg" else None)
        monkeypatch.setattr(linux_platform.time, "sleep", lambda _s: None)
        tree = '{"nodes": [{"focused": false, "nodes": [{"id": 77, "focused": true, "app_id": "Firefox"}]}]}'
        calls = []

        def fake_run(cmd, **kw):
            calls.append(cmd)
            if "-t" in cmd:
                return subprocess.CompletedProcess(cmd, 0, stdout=tree, stderr="")
            return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

        monkeypatch.setattr(subprocess, "run", fake_run)
        handle = linux_platform.get_foreground_window()
        assert handle == "sway:77"
        assert linux_platform.get_foreground_app_name(handle) == "firefox"
        linux_platform.activate_window(handle)
        assert ["swaymsg", "[con_id=77]", "focus"] in calls



class TestClipboardIsSensitive:
    def test_has_sensitive_type(self):
        assert linux_platform.has_sensitive_type(["text/plain", "x-kde-passwordManagerHint"]) is True
        assert linux_platform.has_sensitive_type(["TARGETS", "UTF8_STRING", "text/plain"]) is False
        assert linux_platform.has_sensitive_type(None) is False

    def test_uses_wl_paste_list_types_on_wayland(self, monkeypatch):
        calls = []

        def fake_run(cmd, **kwargs):
            calls.append(cmd)
            return subprocess.CompletedProcess(cmd, 0, stdout="text/plain\nx-kde-passwordManagerHint\n")

        monkeypatch.setattr(linux_platform, "is_wayland", lambda: True)
        monkeypatch.setattr(linux_platform.shutil, "which", lambda name: f"/usr/bin/{name}")
        monkeypatch.setattr(linux_platform.subprocess, "run", fake_run)
        assert linux_platform.clipboard_is_sensitive() is True
        assert calls == [["wl-paste", "--list-types"]]

    def test_uses_xclip_targets_on_x11(self, monkeypatch):
        calls = []

        def fake_run(cmd, **kwargs):
            calls.append(cmd)
            return subprocess.CompletedProcess(cmd, 0, stdout="TARGETS\nUTF8_STRING\n")

        monkeypatch.setattr(linux_platform, "is_wayland", lambda: False)
        monkeypatch.setattr(linux_platform.shutil, "which", lambda name: f"/usr/bin/{name}")
        monkeypatch.setattr(linux_platform.subprocess, "run", fake_run)
        assert linux_platform.clipboard_is_sensitive() is False
        assert calls == [["xclip", "-selection", "clipboard", "-t", "TARGETS", "-o"]]

    def test_without_tools_or_on_error_is_not_sensitive(self, monkeypatch):
        monkeypatch.setattr(linux_platform, "is_wayland", lambda: False)
        monkeypatch.setattr(linux_platform.shutil, "which", lambda name: None)
        assert linux_platform.clipboard_is_sensitive() is False

        def boom(*a, **kw):
            raise subprocess.TimeoutExpired("xclip", 1)

        monkeypatch.setattr(linux_platform.shutil, "which", lambda name: f"/usr/bin/{name}")
        monkeypatch.setattr(linux_platform.subprocess, "run", boom)
        assert linux_platform.clipboard_is_sensitive() is False


class TestSecretService:
    def test_available_needs_secret_tool_and_session_bus(self, monkeypatch):
        monkeypatch.setattr(linux_platform.shutil, "which", lambda name: "/usr/bin/secret-tool")
        monkeypatch.setenv("DBUS_SESSION_BUS_ADDRESS", "unix:path=/run/user/1000/bus")
        assert linux_platform.secret_service_available() is True
        monkeypatch.delenv("DBUS_SESSION_BUS_ADDRESS")
        assert linux_platform.secret_service_available() is False
        monkeypatch.setenv("DBUS_SESSION_BUS_ADDRESS", "unix:path=/run/user/1000/bus")
        monkeypatch.setattr(linux_platform.shutil, "which", lambda name: None)
        assert linux_platform.secret_service_available() is False

    def test_store_passes_secret_by_stdin(self, monkeypatch):
        calls = []

        def fake_run(cmd, **kwargs):
            calls.append((cmd, kwargs.get("input")))
            return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

        monkeypatch.setattr(linux_platform.subprocess, "run", fake_run)
        linux_platform.secret_service_set("api_key", "s3cr3t")
        cmd, stdin = calls[0]
        assert cmd[:2] == ["secret-tool", "store"]
        assert cmd[-4:] == ["service", "Escriba", "account", "api_key"]
        assert "s3cr3t" not in " ".join(cmd)
        assert stdin == "s3cr3t"

    def test_store_failure_raises(self, monkeypatch):
        monkeypatch.setattr(
            linux_platform.subprocess, "run",
            lambda cmd, **kw: subprocess.CompletedProcess(cmd, 1, stdout="", stderr="locked"),
        )
        try:
            linux_platform.secret_service_set("api_key", "x")
        except OSError as e:
            assert "locked" in str(e)
        else:
            raise AssertionError("se esperaba OSError")

    def test_lookup_and_clear(self, monkeypatch):
        calls = []

        def fake_run(cmd, **kwargs):
            calls.append(cmd)
            return subprocess.CompletedProcess(cmd, 0, stdout="valor\n", stderr="")

        monkeypatch.setattr(linux_platform.subprocess, "run", fake_run)
        assert linux_platform.secret_service_get("api_key") == "valor"
        linux_platform.secret_service_set("api_key", "")
        assert calls[0][:2] == ["secret-tool", "lookup"]
        assert calls[1][:2] == ["secret-tool", "clear"]

    def test_lookup_missing_returns_empty(self, monkeypatch):
        monkeypatch.setattr(
            linux_platform.subprocess, "run",
            lambda cmd, **kw: subprocess.CompletedProcess(cmd, 1, stdout="", stderr=""),
        )
        assert linux_platform.secret_service_get("api_key") == ""


@pytest.mark.skipif(sys.platform == "win32", reason="requiere ejecutar un script POSIX como comando")
def test_wl_copy_does_not_wait_for_background_server(tmp_path, monkeypatch):
    """wl-copy queda en segundo plano con la salida heredada: no hay que esperar a que la cierre."""
    import time

    fake = tmp_path / "wl-copy"
    fake.write_text("#!/bin/sh\ncat >/dev/null\n(sleep 5) &\nexit 0\n", encoding="utf-8")
    fake.chmod(0o755)
    monkeypatch.setenv("PATH", f"{tmp_path}{os.pathsep}{os.environ.get('PATH', '')}")
    monkeypatch.setattr(linux_platform, "is_wayland", lambda: True)

    start = time.monotonic()
    assert linux_platform.wl_copy("hola") is True
    assert time.monotonic() - start < 1.5
) == '"/opt/a\\"b\\\\c\\$"'

    def test_enable_is_enabled_and_disable(self, tmp_path, monkeypatch):
        monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
        mgr = linux_platform.StartupManager

        assert mgr.is_enabled() is False
        mgr.enable()
        assert mgr.is_enabled() is True

        path = mgr.desktop_path()
        assert os.path.exists(path)
        content = open(path, encoding="utf-8").read()
        assert "[Desktop Entry]" in content
        assert "Name=Escriba" in content
        assert "Exec=" in content

        mgr.disable()
        assert mgr.is_enabled() is False
        # disable idempotente
        mgr.disable()


class TestWaylandAndForegroundApp:
    def test_is_wayland_checks_session_env(self, monkeypatch):
        monkeypatch.setenv("XDG_SESSION_TYPE", "wayland")
        assert linux_platform.is_wayland() is True
        monkeypatch.setenv("XDG_SESSION_TYPE", "x11")
        monkeypatch.delenv("WAYLAND_DISPLAY", raising=False)
        assert linux_platform.is_wayland() is False
        # Sin DISPLAY (XWayland ausente), WAYLAND_DISPLAY basta. Hay que borrarla: con xvfb
        # o en un escritorio X11 está definida y la comprobación daría False.
        monkeypatch.setenv("XDG_SESSION_TYPE", "")
        monkeypatch.delenv("DISPLAY", raising=False)
        monkeypatch.setenv("WAYLAND_DISPLAY", "wayland-0")
        assert linux_platform.is_wayland() is True
        monkeypatch.setenv("DISPLAY", ":0")
        assert linux_platform.is_wayland() is False

    def test_get_foreground_app_name_returns_lowercase_wm_class(self, monkeypatch):
        res = subprocess.CompletedProcess(
            ["xdotool", "getwindowclassname", "123"], 0, stdout="Code\n", stderr=""
        )
        monkeypatch.setattr(subprocess, "run", lambda *a, **kw: res)
        assert linux_platform.get_foreground_app_name("123") == "code"

    def test_wtype_fallback_on_pure_wayland(self, monkeypatch):
        monkeypatch.setenv("XDG_SESSION_TYPE", "wayland")
        monkeypatch.delenv("DISPLAY", raising=False)
        monkeypatch.setattr(linux_platform.shutil, "which", lambda cmd: "/usr/bin/wtype" if cmd == "wtype" else None)
        calls = []
        monkeypatch.setattr(
            subprocess, "run",
            lambda cmd, **kw: calls.append(cmd) or subprocess.CompletedProcess(cmd, 0),
        )
        monkeypatch.setattr(linux_platform.time, "sleep", lambda _s: None)
        linux_platform.send_paste()
        assert calls == [["wtype", "-M", "ctrl", "-k", "v", "-m", "ctrl"]]

    def test_wl_copy_and_wl_paste(self, monkeypatch):
        monkeypatch.setenv("XDG_SESSION_TYPE", "wayland")
        monkeypatch.setattr(
            linux_platform.shutil, "which",
            lambda cmd: f"/usr/bin/{cmd}" if cmd in ("wl-copy", "wl-paste") else None,
        )
        calls = []

        def fake_run(cmd, **kw):
            calls.append((cmd, kw.get("input")))
            if cmd[0] == "wl-paste":
                return subprocess.CompletedProcess(cmd, 0, stdout="pegado", stderr="")
            return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

        monkeypatch.setattr(subprocess, "run", fake_run)
        assert linux_platform.wl_copy("hola") is True
        assert linux_platform.wl_copy("hola", html_text="<p>hola</p>") is True
        assert linux_platform.wl_paste() == "pegado"
        assert calls[0] == (["wl-copy"], "hola")
        assert calls[1] == (["wl-copy", "--type", "text/html"], "<p>hola</p>")

    def test_hyprland_active_window_and_activate(self, monkeypatch):
        monkeypatch.setenv("XDG_SESSION_TYPE", "wayland")
        monkeypatch.setenv("HYPRLAND_INSTANCE_SIGNATURE", "abc123")
        monkeypatch.delenv("SWAYSOCK", raising=False)
        monkeypatch.setattr(linux_platform.shutil, "which", lambda cmd: "/usr/bin/hyprctl" if cmd == "hyprctl" else None)
        monkeypatch.setattr(linux_platform.time, "sleep", lambda _s: None)
        calls = []

        def fake_run(cmd, **kw):
            calls.append(cmd)
            if cmd[:2] == ["hyprctl", "activewindow"]:
                return subprocess.CompletedProcess(
                    cmd, 0, stdout='{"address": "0xdeadbeef", "class": "Code"}', stderr=""
                )
            return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

        monkeypatch.setattr(subprocess, "run", fake_run)
        handle = linux_platform.get_foreground_window()
        assert handle == "hyprland:0xdeadbeef"
        assert linux_platform.get_foreground_app_name(handle) == "code"
        linux_platform.activate_window(handle)
        assert ["hyprctl", "dispatch", "focuswindow", "address:0xdeadbeef"] in calls

    def test_sway_active_window_and_activate(self, monkeypatch):
        monkeypatch.setenv("XDG_SESSION_TYPE", "wayland")
        monkeypatch.delenv("HYPRLAND_INSTANCE_SIGNATURE", raising=False)
        monkeypatch.setenv("SWAYSOCK", "/tmp/sway.sock")
        monkeypatch.setattr(linux_platform.shutil, "which", lambda cmd: "/usr/bin/swaymsg" if cmd == "swaymsg" else None)
        monkeypatch.setattr(linux_platform.time, "sleep", lambda _s: None)
        tree = '{"nodes": [{"focused": false, "nodes": [{"id": 77, "focused": true, "app_id": "Firefox"}]}]}'
        calls = []

        def fake_run(cmd, **kw):
            calls.append(cmd)
            if "-t" in cmd:
                return subprocess.CompletedProcess(cmd, 0, stdout=tree, stderr="")
            return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

        monkeypatch.setattr(subprocess, "run", fake_run)
        handle = linux_platform.get_foreground_window()
        assert handle == "sway:77"
        assert linux_platform.get_foreground_app_name(handle) == "firefox"
        linux_platform.activate_window(handle)
        assert ["swaymsg", "[con_id=77]", "focus"] in calls



class TestClipboardIsSensitive:
    def test_has_sensitive_type(self):
        assert linux_platform.has_sensitive_type(["text/plain", "x-kde-passwordManagerHint"]) is True
        assert linux_platform.has_sensitive_type(["TARGETS", "UTF8_STRING", "text/plain"]) is False
        assert linux_platform.has_sensitive_type(None) is False

    def test_uses_wl_paste_list_types_on_wayland(self, monkeypatch):
        calls = []

        def fake_run(cmd, **kwargs):
            calls.append(cmd)
            return subprocess.CompletedProcess(cmd, 0, stdout="text/plain\nx-kde-passwordManagerHint\n")

        monkeypatch.setattr(linux_platform, "is_wayland", lambda: True)
        monkeypatch.setattr(linux_platform.shutil, "which", lambda name: f"/usr/bin/{name}")
        monkeypatch.setattr(linux_platform.subprocess, "run", fake_run)
        assert linux_platform.clipboard_is_sensitive() is True
        assert calls == [["wl-paste", "--list-types"]]

    def test_uses_xclip_targets_on_x11(self, monkeypatch):
        calls = []

        def fake_run(cmd, **kwargs):
            calls.append(cmd)
            return subprocess.CompletedProcess(cmd, 0, stdout="TARGETS\nUTF8_STRING\n")

        monkeypatch.setattr(linux_platform, "is_wayland", lambda: False)
        monkeypatch.setattr(linux_platform.shutil, "which", lambda name: f"/usr/bin/{name}")
        monkeypatch.setattr(linux_platform.subprocess, "run", fake_run)
        assert linux_platform.clipboard_is_sensitive() is False
        assert calls == [["xclip", "-selection", "clipboard", "-t", "TARGETS", "-o"]]

    def test_without_tools_or_on_error_is_not_sensitive(self, monkeypatch):
        monkeypatch.setattr(linux_platform, "is_wayland", lambda: False)
        monkeypatch.setattr(linux_platform.shutil, "which", lambda name: None)
        assert linux_platform.clipboard_is_sensitive() is False

        def boom(*a, **kw):
            raise subprocess.TimeoutExpired("xclip", 1)

        monkeypatch.setattr(linux_platform.shutil, "which", lambda name: f"/usr/bin/{name}")
        monkeypatch.setattr(linux_platform.subprocess, "run", boom)
        assert linux_platform.clipboard_is_sensitive() is False


class TestSecretService:
    def test_available_needs_secret_tool_and_session_bus(self, monkeypatch):
        monkeypatch.setattr(linux_platform.shutil, "which", lambda name: "/usr/bin/secret-tool")
        monkeypatch.setenv("DBUS_SESSION_BUS_ADDRESS", "unix:path=/run/user/1000/bus")
        assert linux_platform.secret_service_available() is True
        monkeypatch.delenv("DBUS_SESSION_BUS_ADDRESS")
        assert linux_platform.secret_service_available() is False
        monkeypatch.setenv("DBUS_SESSION_BUS_ADDRESS", "unix:path=/run/user/1000/bus")
        monkeypatch.setattr(linux_platform.shutil, "which", lambda name: None)
        assert linux_platform.secret_service_available() is False

    def test_store_passes_secret_by_stdin(self, monkeypatch):
        calls = []

        def fake_run(cmd, **kwargs):
            calls.append((cmd, kwargs.get("input")))
            return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

        monkeypatch.setattr(linux_platform.subprocess, "run", fake_run)
        linux_platform.secret_service_set("api_key", "s3cr3t")
        cmd, stdin = calls[0]
        assert cmd[:2] == ["secret-tool", "store"]
        assert cmd[-4:] == ["service", "Escriba", "account", "api_key"]
        assert "s3cr3t" not in " ".join(cmd)
        assert stdin == "s3cr3t"

    def test_store_failure_raises(self, monkeypatch):
        monkeypatch.setattr(
            linux_platform.subprocess, "run",
            lambda cmd, **kw: subprocess.CompletedProcess(cmd, 1, stdout="", stderr="locked"),
        )
        try:
            linux_platform.secret_service_set("api_key", "x")
        except OSError as e:
            assert "locked" in str(e)
        else:
            raise AssertionError("se esperaba OSError")

    def test_lookup_and_clear(self, monkeypatch):
        calls = []

        def fake_run(cmd, **kwargs):
            calls.append(cmd)
            return subprocess.CompletedProcess(cmd, 0, stdout="valor\n", stderr="")

        monkeypatch.setattr(linux_platform.subprocess, "run", fake_run)
        assert linux_platform.secret_service_get("api_key") == "valor"
        linux_platform.secret_service_set("api_key", "")
        assert calls[0][:2] == ["secret-tool", "lookup"]
        assert calls[1][:2] == ["secret-tool", "clear"]

    def test_lookup_missing_returns_empty(self, monkeypatch):
        monkeypatch.setattr(
            linux_platform.subprocess, "run",
            lambda cmd, **kw: subprocess.CompletedProcess(cmd, 1, stdout="", stderr=""),
        )
        assert linux_platform.secret_service_get("api_key") == ""


@pytest.mark.skipif(sys.platform == "win32", reason="requiere ejecutar un script POSIX como comando")
def test_wl_copy_does_not_wait_for_background_server(tmp_path, monkeypatch):
    """wl-copy queda en segundo plano con la salida heredada: no hay que esperar a que la cierre."""
    import time

    fake = tmp_path / "wl-copy"
    fake.write_text("#!/bin/sh\ncat >/dev/null\n(sleep 5) &\nexit 0\n", encoding="utf-8")
    fake.chmod(0o755)
    monkeypatch.setenv("PATH", f"{tmp_path}{os.pathsep}{os.environ.get('PATH', '')}")
    monkeypatch.setattr(linux_platform, "is_wayland", lambda: True)

    start = time.monotonic()
    assert linux_platform.wl_copy("hola") is True
    assert time.monotonic() - start < 1.5
