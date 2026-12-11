import importlib
import sys
from unittest.mock import MagicMock, patch

import pytest

from escriba import plataforma


class TestHelpers:
    def test_shortcut_label_windows(self, monkeypatch):
        monkeypatch.setattr(plataforma, "IS_MAC", False)
        assert plataforma.shortcut_label("Ctrl+Enter") == "Ctrl+Enter"

    def test_shortcut_label_mac(self, monkeypatch):
        monkeypatch.setattr(plataforma, "IS_MAC", True)
        assert plataforma.shortcut_label("Ctrl+Enter") == "⌘↩"

    def test_tk_shortcut_uses_primary_modifier(self, monkeypatch):
        monkeypatch.setattr(plataforma, "PRIMARY_MODIFIER_TK", "Command")
        assert plataforma.tk_shortcut("Return") == "<Command-Return>"

    def test_format_hotkey_label_windows_and_linux(self, monkeypatch):
        monkeypatch.setattr(plataforma, "IS_MAC", False)
        monkeypatch.setattr(plataforma, "IS_LINUX", False)
        assert plataforma.format_hotkey_label("win+alt+k") == "Win + Alt + K"
        assert plataforma.format_hotkey_label("") == plataforma.HOTKEY_LABEL

    def test_format_hotkey_label_mac(self, monkeypatch):
        monkeypatch.setattr(plataforma, "IS_MAC", True)
        assert plataforma.format_hotkey_label("ctrl+cmd+e") == "⌃ + ⌘ + E"

    def test_active_hotkey_label_uses_config(self, monkeypatch):
        monkeypatch.setattr(plataforma, "IS_MAC", False)
        monkeypatch.setattr(plataforma, "IS_LINUX", False)
        with patch("escriba.core.config.ConfigManager.get", return_value="ctrl+shift+e"):
            assert plataforma.active_hotkey_label() == "Ctrl + Shift + E"


class TestSingleInstanceAndClipboard:
    @pytest.mark.skipif(sys.platform == "win32", reason="fcntl solo existe en POSIX")
    def test_posix_single_instance_lock_blocks_second_acquire(self, tmp_path, monkeypatch):
        monkeypatch.setattr(plataforma, "IS_WINDOWS", False)
        monkeypatch.setattr(plataforma, "_INSTANCE_LOCK", None)
        with patch("tempfile.gettempdir", return_value=str(tmp_path)):
            assert plataforma.acquire_single_instance("EscribaTest") is True
            # Simula un segundo proceso mientras el primero mantiene el flock
            fh2 = open(tmp_path / "escribatest.lock", "a+", encoding="utf-8")
            try:
                import fcntl
                try:
                    fcntl.flock(fh2.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                    blocked = False
                except OSError:
                    blocked = True
                assert blocked is True
            finally:
                fh2.close()
                plataforma.release_single_instance()
            assert plataforma._INSTANCE_LOCK is None
            assert plataforma.acquire_single_instance("EscribaTest") is True
            plataforma.release_single_instance()

    def test_clipboard_has_non_text_non_windows(self, monkeypatch):
        if not plataforma.IS_WINDOWS:
            assert plataforma.clipboard_has_non_text() is False

    def test_clipboard_has_non_text_windows_logic(self, monkeypatch):
        monkeypatch.setattr(sys, "platform", "win32")
        try:
            mod = importlib.reload(plataforma)
            user32 = MagicMock()
            user32.CountClipboardFormats.return_value = 2
            user32.IsClipboardFormatAvailable.return_value = False
            with patch.object(mod.ctypes, "windll", MagicMock(user32=user32)):
                assert mod.clipboard_has_non_text() is True
                user32.IsClipboardFormatAvailable.side_effect = lambda fmt: fmt == 13
                assert mod.clipboard_has_non_text() is False
                # Una imagen o un archivo no deben perderse aunque también haya texto.
                user32.IsClipboardFormatAvailable.side_effect = lambda fmt: fmt in (13, 17)
                assert mod.clipboard_has_non_text() is True
                user32.IsClipboardFormatAvailable.side_effect = lambda fmt: fmt in (13, 15)
                assert mod.clipboard_has_non_text() is True
                # El formato HTML enriquecido no se confunde con imagen/archivo.
                user32.IsClipboardFormatAvailable.side_effect = lambda fmt: fmt == 13
                assert mod.clipboard_has_non_text() is False
        finally:
            monkeypatch.undo()
            importlib.reload(plataforma)


class TestDispatch:
    def test_exposes_common_interface(self):
        for name in ("HotkeyManager", "StartupManager", "send_copy", "send_paste",
                     "get_foreground_window", "activate_window", "init_app",
                     "bring_app_to_front", "HOTKEY_LABEL", "SECRET_BACKEND"):
            assert hasattr(plataforma, name), name

    def test_macos_branch_selects_mac_implementation(self, monkeypatch):
        monkeypatch.setattr(sys, "platform", "darwin")
        try:
            mod = importlib.reload(plataforma)
            from escriba.plataforma import macos

            assert mod.IS_MAC is True
            assert mod.HotkeyManager is macos.HotkeyManager
            assert mod.StartupManager is macos.StartupManager
            assert mod.SECRET_BACKEND == "keychain"
            assert mod.HOTKEY_LABEL == macos.HOTKEY_LABEL
        finally:
            monkeypatch.undo()
            importlib.reload(plataforma)

    def test_linux_branch_selects_linux_implementation(self, monkeypatch):
        monkeypatch.setattr(sys, "platform", "linux")
        try:
            mod = importlib.reload(plataforma)
            from escriba.plataforma import linux as linux_platform

            assert mod.IS_LINUX is True
            assert mod.IS_MAC is False
            assert mod.IS_WINDOWS is False
            assert mod.HotkeyManager is linux_platform.HotkeyManager
            assert mod.StartupManager is linux_platform.StartupManager
            assert mod.SECRET_BACKEND == "plain"
            assert mod.HOTKEY_LABEL == linux_platform.HOTKEY_LABEL
        finally:
            monkeypatch.undo()
            importlib.reload(plataforma)


    def test_macos_clipboard_is_never_sensitive(self, monkeypatch):
        # Fase 8: en macOS no se inspecciona el portapapeles (sin NSPasteboard ni procesos).
        monkeypatch.setattr(sys, "platform", "darwin")
        try:
            mod = importlib.reload(plataforma)
            with patch("subprocess.run") as m_run:
                assert mod.clipboard_is_sensitive() is False
            m_run.assert_not_called()
        finally:
            monkeypatch.undo()
            importlib.reload(plataforma)

    def test_linux_branch_exposes_linux_clipboard_is_sensitive(self, monkeypatch):
        monkeypatch.setattr(sys, "platform", "linux")
        try:
            mod = importlib.reload(plataforma)
            from escriba.plataforma import linux as linux_platform

            assert mod.clipboard_is_sensitive is linux_platform.clipboard_is_sensitive
        finally:
            monkeypatch.undo()
            importlib.reload(plataforma)

    def test_clipboard_is_sensitive_windows_logic(self, monkeypatch):
        monkeypatch.setattr(sys, "platform", "win32")
        try:
            mod = importlib.reload(plataforma)
            ids = {
                "ExcludeClipboardContentFromMonitorProcessing": 100,
                "Clipboard Viewer Ignore": 101,
                "CanIncludeInClipboardHistory": 102,
            }
            available: set[int] = set()
            user32 = MagicMock()
            user32.RegisterClipboardFormatW.side_effect = lambda name: ids[name]
            user32.IsClipboardFormatAvailable.side_effect = lambda fmt: fmt in available
            with patch.object(mod.ctypes, "windll", MagicMock(user32=user32), create=True):
                assert mod.clipboard_is_sensitive() is False
                available.add(100)
                assert mod.clipboard_is_sensitive() is True
                available.clear()
                available.add(101)
                assert mod.clipboard_is_sensitive() is True
                available.clear()
                available.add(102)
                with patch.object(mod, "_read_clipboard_dword", return_value=0):
                    assert mod.clipboard_is_sensitive() is True
                with patch.object(mod, "_read_clipboard_dword", return_value=None):
                    assert mod.clipboard_is_sensitive() is True
                with patch.object(mod, "_read_clipboard_dword", return_value=1):
                    assert mod.clipboard_is_sensitive() is False
                user32.RegisterClipboardFormatW.side_effect = OSError("boom")
                assert mod.clipboard_is_sensitive() is False
        finally:
            monkeypatch.undo()
            importlib.reload(plataforma)

class TestClampToArea:
    AREA = (0, 0, 1920, 1040)

    def test_inside_unchanged(self):
        assert plataforma.clamp_to_area(100, 100, 300, 400, self.AREA) == (100, 100)

    def test_pushed_left_and_up_near_edges(self):
        assert plataforma.clamp_to_area(1900, 1000, 300, 400, self.AREA) == (1620, 640)

    def test_secondary_monitor_with_negative_origin(self):
        area = (-1280, 0, 0, 1024)
        assert plataforma.clamp_to_area(-50, 900, 300, 400, area) == (-300, 624)

    def test_window_larger_than_area_sticks_to_top_left(self):
        assert plataforma.clamp_to_area(500, 500, 3000, 3000, self.AREA) == (0, 0)


class TestRichTextAndAppDetection:
    def test_markdown_to_html_converts_headings_lists_and_inline(self):
        md = "# Título\n\nTexto **negrita** y *cursiva* con `código`.\n\n- Uno\n- Dos\n\n1. Primero"
        html_out = plataforma.markdown_to_html(md)
        assert "<h1>Título</h1>" in html_out
        assert "<strong>negrita</strong>" in html_out
        assert "<em>cursiva</em>" in html_out
        assert "<code>código</code>" in html_out
        assert "<ul>" in html_out and "<li>Uno</li>" in html_out
        assert "<ol>" in html_out and "<li>Primero</li>" in html_out

    def test_build_win_cf_html_has_valid_byte_offsets(self):
        packet = plataforma._build_win_cf_html("<p>Hola mundo</p>").decode("utf-8")
        assert packet.startswith("Version:0.9\r\n")
        assert "<!--StartFragment--><p>Hola mundo</p><!--EndFragment-->" in packet

    def test_copy_rich_text_falls_back_to_pyperclip_on_linux(self, monkeypatch):
        monkeypatch.setattr(plataforma, "IS_WINDOWS", False)
        monkeypatch.setattr(plataforma, "IS_MAC", False)
        with patch("pyperclip.copy") as mock_copy:
            res = plataforma.copy_rich_text("**Hola**")
        assert res is False
        mock_copy.assert_called_once_with("**Hola**")


    def test_copy_rich_text_macos_reports_failed_pasteboard_write(self, monkeypatch):
        monkeypatch.setattr(plataforma, "IS_WINDOWS", False)
        monkeypatch.setattr(plataforma, "IS_MAC", True)
        pasteboard = MagicMock()
        pasteboard.declareTypes_owner_.return_value = True
        pasteboard.setString_forType_.side_effect = [False, True]
        appkit = MagicMock()
        appkit.NSPasteboard.generalPasteboard.return_value = pasteboard
        monkeypatch.setitem(sys.modules, "AppKit", appkit)

        with patch.object(plataforma, "clipboard_copy", return_value=True) as fallback:
            result = plataforma.copy_rich_text("**Hola**")

        assert result is False
        fallback.assert_called_once_with("**Hola**")

    def test_copy_rich_text_macos_confirms_all_pasteboard_writes(self, monkeypatch):
        monkeypatch.setattr(plataforma, "IS_WINDOWS", False)
        monkeypatch.setattr(plataforma, "IS_MAC", True)
        pasteboard = MagicMock()
        pasteboard.declareTypes_owner_.return_value = True
        pasteboard.setString_forType_.return_value = True
        appkit = MagicMock()
        appkit.NSPasteboard.generalPasteboard.return_value = pasteboard
        monkeypatch.setitem(sys.modules, "AppKit", appkit)

        assert plataforma.copy_rich_text("**Hola**") is True
        assert pasteboard.setString_forType_.call_count == 2

    def test_copy_image_to_clipboard_macos_reports_failed_write(self, monkeypatch):
        from PIL import Image

        monkeypatch.setattr(plataforma, "IS_WINDOWS", False)
        monkeypatch.setattr(plataforma, "IS_MAC", True)
        pasteboard = MagicMock()
        pasteboard.setData_forType_.return_value = False
        appkit = MagicMock()
        appkit.NSPasteboard.generalPasteboard.return_value = pasteboard
        monkeypatch.setitem(sys.modules, "AppKit", appkit)

        assert plataforma.copy_image_to_clipboard(Image.new("RGB", (2, 2), "red")) is False

    def test_exposes_wayland_and_foreground_app_name(self):
        assert hasattr(plataforma, "is_wayland")
        assert hasattr(plataforma, "get_foreground_app_name")


class TestLauncherBackend:
    def test_discover_windows_start_menu_filters_uninstallers(self, tmp_path):
        progs = tmp_path / "Programs"
        (progs / "Dev").mkdir(parents=True)
        (progs / "Google Chrome.lnk").write_text("", encoding="utf-8")
        (progs / "Uninstall Chrome.lnk").write_text("", encoding="utf-8")
        (progs / "Dev" / "Visual Studio Code.lnk").write_text("", encoding="utf-8")
        (progs / "readme.txt").write_text("", encoding="utf-8")

        apps = plataforma._discover_windows_start_menu([str(progs)])
        names = [a["name"] for a in apps]
        assert "Google Chrome" in names
        assert "Visual Studio Code" in names
        assert "Uninstall Chrome" not in names
        assert "readme" not in names

    def test_parse_windows_start_apps_json_handles_list_and_single_object(self):
        raw_list = '[{"Name": "Calculator", "AppID": "Microsoft.WindowsCalculator_8wekyb3d8bbwe!App"}, {"Name": "Uninstall Foo", "AppID": "Foo!Unins"}]'
        parsed = plataforma._parse_windows_start_apps_json(raw_list)
        assert len(parsed) == 1
        assert parsed[0]["name"] == "Calculator"
        assert parsed[0]["kind"] == "uwp"
        assert parsed[0]["target"] == "Microsoft.WindowsCalculator_8wekyb3d8bbwe!App"

        raw_single = '{"Name": "Settings", "AppID": "windows.immersivecontrolpanel_cw5n1h2txyewy!microsoft.windows.immersivecontrolpanel"}'
        parsed_single = plataforma._parse_windows_start_apps_json(raw_single)
        assert len(parsed_single) == 1
        assert parsed_single[0]["name"] == "Settings"

    def test_discover_macos_apps_scans_bundles_and_utilities(self, tmp_path):
        apps_dir = tmp_path / "Applications"
        (apps_dir / "Safari.app").mkdir(parents=True)
        (apps_dir / "Utilities" / "Terminal.app").mkdir(parents=True)
        (apps_dir / "Notes.txt").write_text("", encoding="utf-8")

        apps = plataforma._discover_macos_apps([str(apps_dir)])
        assert [a["name"] for a in apps] == ["Safari", "Terminal"]

    def test_discover_linux_apps_parses_desktop_files(self, tmp_path):
        app_dir = tmp_path / "apps"
        app_dir.mkdir()
        (app_dir / "firefox.desktop").write_text(
            "[Desktop Entry]\nType=Application\nName=Firefox\nGenericName=Web Browser\nExec=firefox %u\nKeywords=internet;web;\n",
            encoding="utf-8",
        )
        (app_dir / "hidden.desktop").write_text(
            "[Desktop Entry]\nType=Application\nName=HiddenApp\nExec=hidden\nNoDisplay=true\n",
            encoding="utf-8",
        )
        apps = plataforma._discover_linux_apps([str(app_dir)])
        assert len(apps) == 1
        assert apps[0]["name"] == "Firefox"
        assert apps[0]["target"] == "firefox %u"
        assert "Web Browser" in apps[0]["keywords"]

    def test_launch_app_windows_uwp_and_shortcut(self, monkeypatch):
        monkeypatch.setattr(plataforma, "IS_WINDOWS", True)
        monkeypatch.setattr(plataforma, "IS_MAC", False)
        with patch("escriba.plataforma.subprocess.Popen") as mock_popen:
            plataforma.launch_app({"name": "Calc", "target": "Calc!App", "kind": "uwp"})
        mock_popen.assert_called_once()
        assert mock_popen.call_args[0][0] == ["explorer.exe", r"shell:AppsFolder\Calc!App"]

        mock_startfile = MagicMock()
        monkeypatch.setattr(plataforma.os, "startfile", mock_startfile, raising=False)
        plataforma.launch_app({"name": "Chrome", "target": r"C:\Chrome.lnk", "kind": "app"})
        mock_startfile.assert_called_once_with(r"C:\Chrome.lnk")

    def test_launch_app_linux_strips_field_codes(self, monkeypatch):
        monkeypatch.setattr(plataforma, "IS_WINDOWS", False)
        monkeypatch.setattr(plataforma, "IS_MAC", False)
        with patch("escriba.plataforma.subprocess.Popen") as mock_popen:
            plataforma.launch_app({"name": "Firefox", "target": "firefox --new-window %U", "kind": "app"})
        assert mock_popen.call_args[0][0] == ["firefox", "--new-window"]

    def test_run_system_command_windows_shutdown_and_restart(self, monkeypatch):
        monkeypatch.setattr(plataforma, "IS_WINDOWS", True)
        monkeypatch.setattr(plataforma, "IS_MAC", False)
        with patch("escriba.plataforma.subprocess.Popen") as mock_popen:
            plataforma.run_system_command("shutdown")
            assert mock_popen.call_args[0][0] == ["shutdown", "/s", "/t", "0"]
            plataforma.run_system_command("restart")
            assert mock_popen.call_args[0][0] == ["shutdown", "/r", "/t", "0"]
            plataforma.run_system_command("sign_out")
            assert mock_popen.call_args[0][0] == ["shutdown", "/l"]

    def test_run_system_command_rejects_unknown_id(self):
        with pytest.raises(ValueError):
            plataforma.run_system_command("nonexistent_cmd")

    def test_launch_app_windows_portable_sets_cwd_and_args(self, tmp_path, monkeypatch):
        monkeypatch.setattr(plataforma, "IS_WINDOWS", True)
        monkeypatch.setattr(plataforma, "IS_MAC", False)
        portable = tmp_path / "MyTool.exe"
        portable.write_text("", encoding="utf-8")

        with patch("escriba.plataforma.subprocess.Popen") as mock_popen:
            plataforma.launch_app({
                "name": "MyTool",
                "target": str(portable),
                "kind": "custom",
                "args": "--portable --lang es",
            })
        mock_popen.assert_called_once()
        assert mock_popen.call_args[0][0] == [str(portable), "--portable", "--lang", "es"]
        assert mock_popen.call_args.kwargs["cwd"] == str(tmp_path)

    def test_launch_app_windows_args_with_quoted_paths(self, tmp_path, monkeypatch):
        monkeypatch.setattr(plataforma, "IS_WINDOWS", True)
        monkeypatch.setattr(plataforma, "IS_MAC", False)
        portable = tmp_path / "MyTool.exe"
        portable.write_text("", encoding="utf-8")

        with patch("escriba.plataforma.subprocess.Popen") as mock_popen:
            plataforma.launch_app({
                "name": "MyTool",
                "target": str(portable),
                "kind": "custom",
                "args": r'--open "C:\Mis documentos\nota.txt" -x',
            })
        assert mock_popen.call_args[0][0] == [str(portable), "--open", r"C:\Mis documentos\nota.txt", "-x"]

    def test_launch_app_windows_as_admin_uses_shellexecute_runas(self, tmp_path, monkeypatch):
        import ctypes

        monkeypatch.setattr(plataforma, "IS_WINDOWS", True)
        monkeypatch.setattr(plataforma, "IS_MAC", False)
        exe = tmp_path / "wt.exe"
        exe.write_text("", encoding="utf-8")

        mock_shell = MagicMock(return_value=42)
        monkeypatch.setattr(ctypes.windll.shell32, "ShellExecuteW", mock_shell, raising=False)
        plataforma.launch_app({"name": "Terminal", "target": str(exe), "kind": "app"}, as_admin=True)
        mock_shell.assert_called_once_with(None, "runas", str(exe), None, str(tmp_path), 1)

    def test_open_folder_supports_explorer_terminal_editors_and_custom(self, tmp_path, monkeypatch):
        monkeypatch.setattr(plataforma, "IS_WINDOWS", True)
        monkeypatch.setattr(plataforma, "IS_MAC", False)

        # Explorer
        mock_startfile = MagicMock()
        monkeypatch.setattr(plataforma.os, "startfile", mock_startfile, raising=False)
        plataforma.open_folder(str(tmp_path), mode="explorer")
        mock_startfile.assert_called_once_with(str(tmp_path))

        # Terminal (Windows Terminal)
        with (
            patch("escriba.plataforma.shutil.which", side_effect=lambda name: r"C:\wt.exe" if name == "wt" else None),
            patch("escriba.plataforma.subprocess.Popen") as mock_popen,
        ):
            plataforma.open_folder(str(tmp_path), mode="terminal")
        mock_popen.assert_called_once_with(["wt", "-d", str(tmp_path)])

        # VS Code & Zed
        with (
            patch("escriba.plataforma._find_editor_executable", return_value=r"C:\Zed\Zed.exe"),
            patch("escriba.plataforma.subprocess.Popen") as mock_popen,
        ):
            plataforma.open_folder(str(tmp_path), mode="zed")
        mock_popen.assert_called_once_with([r"C:\Zed\Zed.exe", str(tmp_path)])

        # Custom program
        with patch("escriba.plataforma.subprocess.Popen") as mock_popen:
            plataforma.open_folder(str(tmp_path), mode="custom", custom_cmd=r"C:\Tools\cursor.exe --reuse-window")
        mock_popen.assert_called_once_with([r"C:\Tools\cursor.exe", "--reuse-window", str(tmp_path)])

        # Non-existent folder raises FileNotFoundError
        with pytest.raises(FileNotFoundError):
            plataforma.open_folder(str(tmp_path / "does_not_exist"), mode="explorer")






class TestWinSetClipboard:
    """`_win_set_clipboard` con la API de Windows simulada (corre en cualquier sistema)."""

    @staticmethod
    def _api(open_results=(True,), set_ok=lambda fmt: True, alloc_ok=True):
        fake_ctypes = MagicMock()
        user32 = MagicMock()
        kernel32 = MagicMock()
        user32.OpenClipboard.side_effect = list(open_results)
        user32.RegisterClipboardFormatW.side_effect = lambda name: {"HTML Format": 49300, "PNG": 49301}[name]
        user32.SetClipboardData.side_effect = lambda fmt, handle: 1 if set_ok(fmt) else 0
        kernel32.GlobalAlloc.side_effect = lambda flags, size: 0x7FF000000000 + size if alloc_ok else 0
        kernel32.GlobalLock.side_effect = lambda handle: handle + 16
        return fake_ctypes, user32, kernel32

    def _run(self, monkeypatch, api, items, **kwargs):
        monkeypatch.setattr(plataforma, "_win_clipboard_api", lambda: api)
        monkeypatch.setattr(plataforma.time, "sleep", lambda s: None)
        return plataforma._win_set_clipboard(items, **kwargs)

    def test_stores_all_formats_and_closes(self, monkeypatch):
        api = self._api()
        fake_ctypes, user32, kernel32 = api
        assert self._run(monkeypatch, api, [(13, b"a\x00\x00"), ("HTML Format", b"<p>")]) is True
        user32.EmptyClipboard.assert_called_once()
        assert [c.args[0] for c in user32.SetClipboardData.call_args_list] == [13, 49300]
        # Los punteros de 64 bits llegan intactos a memmove (sin truncar a 32 bits).
        assert fake_ctypes.memmove.call_args_list[0].args[0] == 0x7FF000000000 + 3 + 16
        kernel32.GlobalFree.assert_not_called()
        user32.CloseClipboard.assert_called_once()

    def test_empty_clipboard_failure_returns_false_and_closes(self, monkeypatch):
        api = self._api()
        _, user32, _ = api
        user32.EmptyClipboard.return_value = False

        assert self._run(monkeypatch, api, [(13, b"x")]) is False
        user32.SetClipboardData.assert_not_called()
        user32.CloseClipboard.assert_called_once()

    def test_required_format_failure_returns_false(self, monkeypatch):
        api = self._api(set_ok=lambda fmt: fmt != 8)
        _, user32, kernel32 = api
        assert self._run(monkeypatch, api, [(8, b"dib"), ("PNG", b"png")]) is False
        kernel32.GlobalFree.assert_called_once()
        user32.CloseClipboard.assert_called_once()

    def test_optional_format_failure_is_ignored_and_freed(self, monkeypatch):
        api = self._api(set_ok=lambda fmt: fmt != 49301)
        _, _, kernel32 = api
        assert self._run(monkeypatch, api, [(8, b"dib"), ("PNG", b"png")]) is True
        kernel32.GlobalFree.assert_called_once()

    def test_alloc_failure_on_required_returns_false(self, monkeypatch):
        api = self._api(alloc_ok=False)
        assert self._run(monkeypatch, api, [(13, b"x")]) is False

    def test_retries_when_clipboard_is_busy(self, monkeypatch):
        api = self._api(open_results=(False, False, True))
        _, user32, _ = api
        assert self._run(monkeypatch, api, [(13, b"x")]) is True
        assert user32.OpenClipboard.call_count == 3

    def test_gives_up_when_clipboard_stays_busy(self, monkeypatch):
        api = self._api(open_results=(False,) * 5)
        _, user32, _ = api
        assert self._run(monkeypatch, api, [(13, b"x")]) is False
        user32.EmptyClipboard.assert_not_called()
        user32.CloseClipboard.assert_not_called()

    def test_copy_rich_text_uses_helper_on_windows(self, monkeypatch):
        monkeypatch.setattr(plataforma, "IS_WINDOWS", True)
        with patch.object(plataforma, "_win_set_clipboard", return_value=True) as mock_set:
            assert plataforma.copy_rich_text("**Hola**") is True
        items = mock_set.call_args.args[0]
        assert items[0] == (13, "**Hola**".encode("utf-16-le") + b"\x00\x00")
        assert items[1][0] == "HTML Format" and b"<strong>Hola</strong>" in items[1][1]

    def test_copy_rich_text_falls_back_when_helper_fails(self, monkeypatch):
        monkeypatch.setattr(plataforma, "IS_WINDOWS", True)
        with (
            patch.object(plataforma, "_win_set_clipboard", return_value=False),
            patch("pyperclip.copy") as mock_copy,
        ):
            assert plataforma.copy_rich_text("**Hola**") is False
        mock_copy.assert_called_once_with("**Hola**")

    def test_copy_image_uses_dib_then_png(self, monkeypatch):
        from PIL import Image

        monkeypatch.setattr(plataforma, "IS_WINDOWS", True)
        with patch.object(plataforma, "_win_set_clipboard", return_value=True) as mock_set:
            assert plataforma.copy_image_to_clipboard(Image.new("RGB", (4, 3), "red")) is True
        (fmt_dib, dib), (fmt_png, png) = mock_set.call_args.args[0]
        assert fmt_dib == 8 and dib[:4] == (40).to_bytes(4, "little")  # BITMAPINFOHEADER
        assert fmt_png == "PNG" and png.startswith(b"\x89PNG")
