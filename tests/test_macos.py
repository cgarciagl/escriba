"""Pruebas de escriba/plataforma/macos.py con las APIs del sistema simuladas (corren en cualquier SO)."""

import plistlib
import sys
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from escriba.plataforma import macos


class TestStartupManager:
    @pytest.fixture(autouse=True)
    def agents_dir(self, tmp_path, monkeypatch):
        monkeypatch.setattr("escriba.plataforma.macos.LAUNCH_AGENTS_DIR", str(tmp_path / "LaunchAgents"))
        return tmp_path / "LaunchAgents"

    def test_enable_writes_plist(self, agents_dir):
        macos.StartupManager.enable()

        assert macos.StartupManager.is_enabled()
        with open(macos.StartupManager.plist_path(), "rb") as f:
            data = plistlib.load(f)
        assert data["Label"] == macos.LAUNCH_AGENT_LABEL
        assert data["RunAtLoad"] is True
        assert data["ProgramArguments"][0] == sys.executable
        assert data["ProgramArguments"][1].endswith("__main__.py")

    def test_frozen_app_uses_executable_only(self, monkeypatch):
        monkeypatch.setattr(sys, "frozen", True, raising=False)
        assert macos.StartupManager._program_arguments() == [sys.executable]

    def test_disable_removes_plist_and_is_idempotent(self):
        macos.StartupManager.enable()
        macos.StartupManager.disable()
        macos.StartupManager.disable()
        assert not macos.StartupManager.is_enabled()


class TestKeychain:
    def test_get_returns_password(self):
        with patch("escriba.plataforma.macos.subprocess.run", return_value=SimpleNamespace(returncode=0, stdout="clave\n", stderr="")) as run:
            assert macos.keychain_get("api_key") == "clave"
        args = run.call_args[0][0]
        assert args[:2] == ["security", "find-generic-password"]
        assert ["-s", "Escriba"] == args[2:4] and ["-a", "api_key"] == args[4:6]

    def test_get_missing_returns_empty(self):
        with patch("escriba.plataforma.macos.subprocess.run", return_value=SimpleNamespace(returncode=44, stdout="", stderr="")):
            assert macos.keychain_get("api_key") == ""

    def test_set_updates_entry(self):
        with patch("escriba.plataforma.macos.subprocess.run", return_value=SimpleNamespace(returncode=0, stdout="", stderr="")) as run:
            macos.keychain_set("api_key", "nueva")
        args = run.call_args[0][0]
        assert args == ["security", "-i"]
        stdin_cmd = run.call_args[1]["input"]
        assert "add-generic-password -U" in stdin_cmd
        assert '"api_key"' in stdin_cmd
        assert '"nueva"' in stdin_cmd

    def test_set_empty_deletes_entry(self):
        with patch("escriba.plataforma.macos.subprocess.run", return_value=SimpleNamespace(returncode=0, stdout="", stderr="")) as run:
            macos.keychain_set("api_key", "")
        assert run.call_args[0][0][1] == "delete-generic-password"

    def test_set_failure_raises(self):
        with patch("escriba.plataforma.macos.subprocess.run", return_value=SimpleNamespace(returncode=1, stdout="", stderr="denegado")):
            with pytest.raises(OSError, match="denegado"):
                macos.keychain_set("api_key", "x")


class TestKeyboard:
    def test_copy_posts_cmd_c_with_explicit_flags(self):
        quartz = MagicMock()
        with patch.dict(sys.modules, {"Quartz": quartz}), patch("escriba.plataforma.macos.time.sleep"):
            macos.send_copy()

        keycodes = [c.args[1] for c in quartz.CGEventCreateKeyboardEvent.call_args_list]
        downs = [c.args[2] for c in quartz.CGEventCreateKeyboardEvent.call_args_list]
        assert keycodes == [macos._KVK_ANSI_C] * 2
        assert downs == [True, False]
        assert all(c.args[1] == macos._FLAG_COMMAND for c in quartz.CGEventSetFlags.call_args_list)
        assert quartz.CGEventPost.call_count == 2

    def test_paste_posts_cmd_v(self):
        quartz = MagicMock()
        with patch.dict(sys.modules, {"Quartz": quartz}), patch("escriba.plataforma.macos.time.sleep"):
            macos.send_paste()
        assert quartz.CGEventCreateKeyboardEvent.call_args_list[0].args[1] == macos._KVK_ANSI_V


class TestForegroundApp:
    def test_get_and_activate(self):
        appkit = MagicMock()
        front = MagicMock()
        appkit.NSWorkspace.sharedWorkspace.return_value.frontmostApplication.return_value = front
        with patch.dict(sys.modules, {"AppKit": appkit}), patch("escriba.plataforma.macos.time.sleep"):
            handle = macos.get_foreground_window()
            macos.activate_window(handle)
        assert handle is front
        front.activateWithOptions_.assert_called_once_with(appkit.NSApplicationActivateIgnoringOtherApps)

    def test_activate_confirms_frontmost_pid(self):
        appkit = MagicMock()
        handle, other = MagicMock(), MagicMock()
        handle.processIdentifier.return_value = 100
        other.processIdentifier.return_value = 200
        handle.activateWithOptions_.return_value = True
        appkit.NSWorkspace.sharedWorkspace.return_value.frontmostApplication.return_value = other
        with patch.dict(sys.modules, {"AppKit": appkit}), patch("escriba.plataforma.macos.time.sleep"):
            # macOS aceptó la petición pero otra app sigue al frente: no se debe pegar.
            assert macos.activate_window(handle) is False
            appkit.NSWorkspace.sharedWorkspace.return_value.frontmostApplication.return_value = handle
            handle.activateWithOptions_.return_value = False  # retorno deprecado poco fiable
            assert macos.activate_window(handle) is True

    def test_activate_none_is_noop(self):
        macos.activate_window(None)

    def test_get_without_appkit_returns_none(self):
        with patch.dict(sys.modules, {"AppKit": None}):
            assert macos.get_foreground_window() is None

    def test_get_foreground_app_name_reads_localized_name(self):
        front = MagicMock()
        front.localizedName.return_value = "Visual Studio Code"
        assert macos.get_foreground_app_name(front) == "visual studio code"
        with patch("escriba.plataforma.macos.get_foreground_window", return_value=front):
            assert macos.get_foreground_app_name(None) == "visual studio code"
        with patch("escriba.plataforma.macos.get_foreground_window", return_value=None):
            assert macos.get_foreground_app_name(None) == ""


class TestHotkeyManager:
    @pytest.fixture(autouse=True)
    def reset_tap(self):
        macos._HOTKEY_TAP._entries.clear()
        macos._HOTKEY_TAP._by_combo.clear()
        macos._HOTKEY_TAP._tap = None
        macos._HOTKEY_TAP._source = None
        macos._HOTKEY_TAP._run_loop = None
        macos._HOTKEY_TAP._quartz = None
        macos._HOTKEY_TAP.permission_denied = False
        yield
        macos._HOTKEY_TAP.permission_denied = False
        macos._HOTKEY_TAP._entries.clear()
        macos._HOTKEY_TAP._by_combo.clear()
        macos._HOTKEY_TAP._tap = None
        macos._HOTKEY_TAP._source = None
        macos._HOTKEY_TAP._run_loop = None
        macos._HOTKEY_TAP._quartz = None

    @staticmethod
    def _fake_quartz(tap_obj=None):
        q = MagicMock()
        q.kCGSessionEventTap = 1
        q.kCGHeadInsertEventTap = 0
        q.kCGEventTapOptionListenOnly = 1
        q.kCGEventKeyDown = 10
        q.kCGEventTapDisabledByTimeout = 0xFFFFFFFE
        q.kCGEventTapDisabledByUserInput = 0xFFFFFFFF
        q.kCGKeyboardEventAutorepeat = 8
        q.kCGKeyboardEventKeycode = 9
        q.kCFRunLoopCommonModes = "common"
        q.CGEventTapCreate.return_value = tap_obj if tap_obj is not None else MagicMock()
        return q

    def test_parse_hotkey_defaults_and_combos(self):
        assert macos._parse_hotkey(None) == macos._DEFAULT_HOTKEY_COMBO
        assert macos._parse_hotkey("") == macos._DEFAULT_HOTKEY_COMBO
        # Inválidos: None (no se cae en Ctrl+Cmd+E para no robar el atajo principal).
        assert macos._parse_hotkey("E") is None
        assert macos._parse_hotkey("Ctrl+Unknown") is None
        assert macos._parse_hotkey("Hyper+E") is None
        # Teclas sueltas admitidas como en Windows y Linux.
        assert macos._parse_hotkey("F5") == (0, macos._KVK_MAP["f5"])
        assert macos._parse_hotkey("PrintScreen") == (0, macos._KVK_MAP["printscreen"])
        assert macos._parse_hotkey("Ctrl+Cmd+E") == (
            macos._FLAG_CONTROL | macos._FLAG_COMMAND, macos._KVK_MAP["e"],
        )
        assert macos._parse_hotkey("Alt+Space") == (macos._FLAG_ALTERNATE, macos._KVK_MAP["space"])
        assert macos._parse_hotkey("Ctrl+Shift+4") == (
            macos._FLAG_CONTROL | macos._FLAG_SHIFT, macos._KVK_MAP["4"],
        )
        assert macos._parse_hotkey("Option+Command+F5") == (
            macos._FLAG_ALTERNATE | macos._FLAG_COMMAND, macos._KVK_MAP["f5"],
        )

    def test_invalid_hotkey_reports_error_instead_of_using_default(self):
        quartz = self._fake_quartz()
        main_cb, other_cb = MagicMock(), MagicMock()
        root = MagicMock()
        with patch.dict(sys.modules, {"Quartz": quartz}):
            main = macos.HotkeyManager(MagicMock(), main_cb, "Ctrl+Cmd+E")
            main.start()
            bad = macos.HotkeyManager(root, other_cb, "Ctrl+Cmd+Ñ", hotkey_id=2)
            bad.start()
        # El atajo principal sigue apuntando a su callback.
        assert macos._HOTKEY_TAP._by_combo[macos._DEFAULT_HOTKEY_COMBO] == main._fire
        root.after.call_args.args[1]()
        other_cb.assert_called_once_with(error=True)

    def test_duplicate_combo_reports_error_and_keeps_first(self):
        quartz = self._fake_quartz()
        first_cb, second_cb = MagicMock(), MagicMock()
        root = MagicMock()
        with patch.dict(sys.modules, {"Quartz": quartz}):
            first = macos.HotkeyManager(MagicMock(), first_cb, "Ctrl+Shift+C")
            first.start()
            second = macos.HotkeyManager(root, second_cb, "ctrl+shift+c", hotkey_id=2)
            second.start()
            assert second._active is False
            second.stop()  # no debe quitar el atajo del primero
        assert macos._HOTKEY_TAP._by_combo[macos._parse_hotkey("Ctrl+Shift+C")] == first._fire
        root.after.call_args.args[1]()
        second_cb.assert_called_once_with(error=True)

    def test_permission_flag_drives_specific_error_message(self):
        from escriba.core.config import tr

        quartz = self._fake_quartz()
        quartz.CGEventTapCreate.return_value = None
        with patch.dict(sys.modules, {"Quartz": quartz}):
            macos.HotkeyManager(MagicMock(), MagicMock(), "Ctrl+Cmd+E").start()
        assert macos.hotkey_permission_denied() is True
        with patch("escriba.plataforma.hotkey_permission_denied", macos.hotkey_permission_denied):
            from escriba import plataforma

            msg = plataforma.hotkey_error_message("⌃ + ⌘ + E")
        assert msg == tr("hotkey.error_permission_mac", hotkey="⌃ + ⌘ + E")
        macos._HOTKEY_TAP.permission_denied = False

    def test_registers_and_dispatches_via_quartz_main_runloop(self):
        quartz = self._fake_quartz()
        cb1, cb2 = MagicMock(), MagicMock()
        with patch.dict(sys.modules, {"Quartz": quartz}), \
             patch("escriba.plataforma.macos.threading.Thread") as thread:
            hm1 = macos.HotkeyManager(MagicMock(), cb1, "Ctrl+Cmd+E")
            hm2 = macos.HotkeyManager(MagicMock(), cb2, "Alt+Space", hotkey_id=3)
            hm1.start()
            hm2.start()

            # Un solo tap compartido en CFRunLoopGetMain
            quartz.CGEventTapCreate.assert_called_once()
            quartz.CFRunLoopAddSource.assert_called_once()

            tap_cb = quartz.CGEventTapCreate.call_args.args[4]
            event = object()
            quartz.CGEventGetIntegerValueField.side_effect = (
                lambda ev, field: 0 if field == quartz.kCGKeyboardEventAutorepeat else macos._KVK_MAP["space"]
            )
            quartz.CGEventGetFlags.return_value = macos._FLAG_ALTERNATE | (1 << 16)  # con CapsLock ignorado
            assert tap_cb(None, quartz.kCGEventKeyDown, event, None) is event

            # Autorrepetición se ignora
            quartz.CGEventGetIntegerValueField.side_effect = (
                lambda ev, field: 1 if field == quartz.kCGKeyboardEventAutorepeat else macos._KVK_MAP["space"]
            )
            tap_cb(None, quartz.kCGEventKeyDown, event, None)

            # Timeout reactiva el tap
            tap_cb(None, quartz.kCGEventTapDisabledByTimeout, event, None)
            assert quartz.CGEventTapEnable.call_count == 2

            # Al detener el primero sigue activo; al detener el último se invalida
            hm1.stop()
            quartz.CFMachPortInvalidate.assert_not_called()
            hm2.stop()
            quartz.CFMachPortInvalidate.assert_called_once()

        thread.assert_called_once_with(target=cb2, daemon=True)

    def test_missing_input_monitoring_permission_reports_error_without_crashing(self):
        quartz = self._fake_quartz()
        quartz.CGEventTapCreate.return_value = None
        root, callback = MagicMock(), MagicMock()
        with patch.dict(sys.modules, {"Quartz": quartz}):
            hm = macos.HotkeyManager(root, callback)
            hm.start()
            hm.stop()
        quartz.CFRunLoopAddSource.assert_not_called()
        # El atajo no quedó activo: se avisa en lugar de fallar en silencio.
        root.after.assert_called_once()
        root.after.call_args.args[1]()
        callback.assert_called_once_with(error=True)

    def test_fire_runs_callback_in_thread(self):
        callback = MagicMock()
        hm = macos.HotkeyManager(MagicMock(), callback)
        with patch("escriba.plataforma.macos.threading.Thread") as thread:
            hm._fire()
        thread.assert_called_once_with(target=callback, daemon=True)

    def test_start_failure_reports_error(self):
        root = MagicMock()
        callback = MagicMock()
        with patch.dict(sys.modules, {"Quartz": None}):
            macos.HotkeyManager(root, callback).start()
        root.after.assert_called_once()
        root.after.call_args[0][1]()
        callback.assert_called_once_with(error=True)
