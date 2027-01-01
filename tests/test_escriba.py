from unittest.mock import MagicMock, call, patch

import tkinter as tk

import pytest

from escriba import app as escriba
from escriba.app import EscribaApp


@pytest.fixture
def mock_escriba_deps():
    with patch("escriba.app.tb.Window") as mock_window:
        mock_window_instance = MagicMock()
        mock_window.return_value = mock_window_instance
        with patch("escriba.app.ConfigWindow"):
            with patch("escriba.app.FloatingMenu"):
                with patch("escriba.app.LauncherWindow"):
                    with patch("escriba.app.TooltipNotification"):
                        with patch("escriba.app.TrayIconManager"):
                            with (
                                patch("escriba.app.HotkeyManager", side_effect=lambda *a, **kw: MagicMock()),
                                patch("escriba.app.init_app"),
                                patch("escriba.app.configure_styles"),
                            ):
                                yield mock_window_instance


@pytest.fixture
def app(mock_escriba_deps):
    with (
        patch("escriba.app.pyperclip") as mock_pyperclip,
        patch("escriba.app.send_copy") as mock_send_ctrl_c,
        patch("escriba.app.time.sleep") as mock_sleep,
    ):
        eapp = EscribaApp()
        yield eapp, mock_pyperclip, mock_send_ctrl_c, mock_sleep


class TestAiWorkerThreadCallbacks:
    def test_retry_and_status_callbacks_are_scheduled_on_tk_thread(self, app):
        from escriba.assistant.result import _ResultSession, run_ai_action
        from escriba.core.config import tr

        eapp, *_ = app
        session = _ResultSession(eapp, "prompt", "texto", None, "Etiqueta")
        session.thinking = MagicMock()

        def fake_generate(*_args, on_retry=None, on_status=None, **_kwargs):
            on_retry(2, 3, 1.4, "temporal")
            on_status("Usando proveedor alternativo")
            return "respuesta", "gemini"

        with (
            patch("escriba.assistant.result.generate_text", side_effect=fake_generate),
            patch.object(eapp, "schedule") as schedule,
        ):
            run_ai_action(eapp, session)

        schedule.assert_any_call(
            session.thinking.update_status,
            tr("result.retrying", attempt=2, max_retries=3, sec=1),
        )
        schedule.assert_any_call(
            session.thinking.update_status,
            "Usando proveedor alternativo",
        )
        schedule.assert_any_call(session.finish, "respuesta", "gemini")


@pytest.mark.skipif(
    not isinstance(tk.TclError, type),
    reason="Tk simulado por conftest: `except tk.TclError` no puede evaluarse",
)
class TestSchedule:
    @pytest.mark.parametrize(
        "error",
        [tk.TclError("application has been destroyed"), RuntimeError("main thread is not in main loop")],
    )
    def test_schedule_ignores_callbacks_after_tk_shutdown(self, app, error):
        eapp, *_ = app
        eapp.root.after.side_effect = error
        assert eapp.schedule(lambda: None) is False

        eapp.root.after.side_effect = None
        assert eapp.schedule(lambda: None) is True


class TestSafePaste:
    def test_returns_clipboard_content(self, app):
        eapp, mock_pyperclip, _, _ = app
        mock_pyperclip.paste.return_value = "hello"
        assert eapp._safe_paste() == "hello"

    def test_handles_exception_gracefully(self, app):
        eapp, mock_pyperclip, _, _ = app
        mock_pyperclip.paste.side_effect = Exception("clipboard error")
        assert eapp._safe_paste() == ""


class TestSafeCopy:
    def test_calls_pyperclip_copy(self, app):
        eapp, mock_pyperclip, _, _ = app
        eapp._safe_copy("test text")
        mock_pyperclip.copy.assert_called_once_with("test text")

    def test_handles_exception_gracefully(self, app):
        eapp, mock_pyperclip, _, _ = app
        mock_pyperclip.copy.side_effect = Exception("copy error")
        eapp._safe_copy("test text")


class TestCaptureSelectedText:
    def test_captures_and_restores_clipboard(self, app):
        eapp, mock_pyperclip, mock_send, _ = app
        mock_pyperclip.paste.side_effect = ["original", "selected text"]

        result = eapp._capture_selected_text()

        assert result == "selected text"
        assert mock_pyperclip.copy.call_args_list == [call(""), call("original")]
        assert mock_send.call_count == 1

    def test_waits_until_clipboard_is_filled(self, app):
        eapp, mock_pyperclip, mock_send, _ = app
        mock_pyperclip.paste.side_effect = ["original", "", "", "selected"]

        result = eapp._capture_selected_text()

        assert result == "selected"
        assert mock_send.call_count == 1

    def test_no_selection_returns_empty_not_old_clipboard(self, app):
        eapp, mock_pyperclip, mock_send, _ = app
        mock_pyperclip.paste.side_effect = ["original"] + [""] * 100

        result = eapp._capture_selected_text()

        assert result == ""
        assert mock_send.call_count == 1
        assert mock_pyperclip.copy.call_args_list[-1] == call("original")

    def test_restores_empty_clipboard_after_capture(self, app):
        eapp, mock_pyperclip, mock_send, _ = app
        mock_pyperclip.paste.side_effect = ["", "selected text"]

        with patch("escriba.app.clipboard_has_non_text", return_value=False):
            result = eapp._capture_selected_text()

        assert result == "selected text"
        assert mock_pyperclip.copy.call_args_list == [call(""), call("")]

    def test_preserves_non_text_clipboard_when_image_present(self, app):
        eapp, mock_pyperclip, mock_send, _ = app
        mock_pyperclip.paste.return_value = ""
        with patch("escriba.app.clipboard_has_non_text", return_value=True):
            result = eapp._capture_selected_text()

        assert result == ""
        assert mock_send.call_count == 1
        mock_pyperclip.copy.assert_not_called()

    def test_restores_clipboard_when_copy_fails(self, app):
        eapp, mock_pyperclip, mock_send, _ = app
        mock_pyperclip.paste.return_value = "original"
        mock_send.side_effect = RuntimeError("copy failed")

        with pytest.raises(RuntimeError, match="copy failed"):
            eapp._capture_selected_text()

        assert mock_pyperclip.copy.call_args_list == [call(""), call("original")]


class TestOnHotkey:
    def test_error_flag_shows_tooltip(self, app):
        eapp, _, _, _ = app

        eapp._on_hotkey(error=True)

        eapp.root.after.assert_called_once()
        callback, message, level, duration = eapp.root.after.call_args[0][1:]
        assert callback == eapp.tooltip.show
        assert "Error" in message
        assert level == "danger" and duration == 6000

    def test_normal_flow_captures_and_shows_menu(self, app):
        eapp, mock_pyperclip, mock_send, mock_sleep = app
        mock_pyperclip.paste.side_effect = ["original", "selected text"]

        eapp._on_hotkey(error=False)

        assert mock_pyperclip.copy.call_args_list[-1] == call("original")
        eapp.root.after.assert_called_once_with(
            0, eapp.floating_menu.show, "selected text"
        )

    def test_lock_prevents_concurrent_execution(self, app):
        eapp, mock_pyperclip, mock_send, _ = app
        mock_pyperclip.paste.side_effect = ["original", "selected text"]
        eapp._lock.acquire(blocking=True)

        try:
            eapp._on_hotkey(error=False)
            assert mock_send.call_count == 0
            eapp.root.after.assert_not_called()
        finally:
            eapp._lock.release()

    def test_reload_hotkey_updates_tray(self, app):
        eapp, _, _, _ = app
        eapp.reload_hotkey("Ctrl+Alt+K", "Ctrl+Shift+R")
        eapp.hotkey.stop.assert_called_once()
        eapp.repeat_hotkey.stop.assert_called_once()
        eapp.tray.update_hotkey.assert_called_once()


class TestRepeatHotkeyAndWayland:
    def test_repeat_hotkey_runs_last_action_directly(self, app):
        eapp, mock_pyperclip, _, _ = app
        mock_pyperclip.paste.side_effect = ["orig", "texto nuevo"]
        eapp.remember_last_action(
            prompt="Resume para {app}",
            label="≡  Resumir",
            auto_replace=False,
            model="gemini-2.5-flash",
            temperature=0.3,
        )
        with (
            patch("escriba.app.get_foreground_window", return_value=42),
            patch("escriba.app.get_foreground_app_name", return_value="slack"),
        ):
            eapp._on_repeat_hotkey(error=False)

        eapp.root.after.assert_called_once()
        cb, prompt_arg, sel_arg, hwnd_arg, last_arg = eapp.root.after.call_args[0][1:]
        assert cb == eapp._launch_repeat
        assert prompt_arg == "Resume para slack"
        assert sel_arg == "texto nuevo"
        assert hwnd_arg == 42
        assert last_arg["label"] == "≡  Resumir"

    @pytest.mark.parametrize(
        "handler",
        [
            "_on_picker_hotkey",
            "_on_dictate_hotkey",
            "_on_launcher_hotkey",
            "_on_capture_hotkey",
        ],
    )
    def test_hotkey_error_notifications_are_scheduled(self, app, handler):
        eapp, *_ = app
        with patch("escriba.app.ConfigManager.get", return_value="Ctrl+Alt+K"):
            getattr(eapp, handler)(error=True)
        eapp.root.after.assert_called_once()
        callback, message, level, duration = eapp.root.after.call_args[0][1:]
        assert callback == eapp.tooltip.show
        assert "Error" in message
        assert level == "danger" and duration == 6000

    def test_repeat_hotkey_without_last_action_opens_menu(self, app):
        eapp, mock_pyperclip, _, _ = app
        mock_pyperclip.paste.side_effect = ["orig", "hola"]
        with patch("escriba.app.get_foreground_window", return_value=1):
            eapp._on_repeat_hotkey(error=False)
        eapp.root.after.assert_called_once_with(0, eapp.floating_menu.show, "hola")

    def test_repeat_hotkey_error_shows_tooltip(self, app):
        eapp, _, _, _ = app
        with patch("escriba.app.ConfigManager.get", return_value="Ctrl+Alt+R"):
            eapp._on_repeat_hotkey(error=True)
        eapp.root.after.assert_called_once()
        callback, message, level, duration = eapp.root.after.call_args[0][1:]
        assert callback == eapp.tooltip.show
        assert "Error" in message
        assert level == "danger" and duration == 6000

    def test_notify_wayland_shows_warning_tooltip(self, app):
        eapp, _, _, _ = app
        eapp._notify_wayland()
        eapp.tooltip.show.assert_called_once()
        msg, style, _ = eapp.tooltip.show.call_args[0]
        assert "Wayland" in msg
        assert style == "warning"


class TestQuitAppAndMain:
    def test_stops_all_components(self, app):
        eapp, _, _, _ = app

        with (
            patch("escriba.app.os._exit") as mock_exit,
            patch("escriba.app.release_single_instance") as mock_rel,
        ):
            eapp.quit_app()

            eapp.hotkey.stop.assert_called_once()
            eapp.repeat_hotkey.stop.assert_called_once()
            eapp.launcher_hotkey.stop.assert_called_once()
            eapp.tray.stop.assert_called_once()
            eapp.floating_menu.hide.assert_called_once()
            eapp.launcher.hide.assert_called_once()
            eapp.tooltip.hide.assert_called_once()
            mock_rel.assert_called_once()
            eapp.root.quit.assert_called_once()
            eapp.root.destroy.assert_called_once()
            mock_exit.assert_called_once_with(0)

    def test_quit_handles_root_destroy_exception(self, app):
        eapp, _, _, _ = app
        eapp.root.destroy.side_effect = Exception("destroy error")

        with (
            patch("escriba.app.os._exit") as mock_exit,
            patch("escriba.app.release_single_instance"),
        ):
            eapp.quit_app()
            mock_exit.assert_called_once_with(0)

    def test_main_aborts_when_already_running(self):
        import sys

        mock_tk = MagicMock()
        with (
            patch.dict(sys.modules, {"tkinter": mock_tk, "tkinter.messagebox": mock_tk.messagebox}),
            patch("escriba.app.acquire_single_instance", return_value=False),
            patch("escriba.app.EscribaApp") as mock_app_cls,
        ):
            escriba.main()
        mock_app_cls.assert_not_called()
        mock_tk.messagebox.showinfo.assert_called_once()

    def test_main_starts_app_when_lock_acquired(self):
        with (
            patch("escriba.app.acquire_single_instance", return_value=True),
            patch("escriba.app.setup_logging") as mock_setup,
            patch("escriba.app.install_tk_hook") as mock_tk_hook,
            patch("escriba.app.EscribaApp") as mock_app_cls,
        ):
            escriba.main()
        mock_setup.assert_called_once()
        mock_tk_hook.assert_called_once_with(mock_app_cls.return_value.root)
        mock_app_cls.return_value.run.assert_called_once()


class TestLauncherHotkey:
    def test_start_hotkeys_uses_alt_space_by_default(self, app):
        eapp, _, _, _ = app
        eapp._start_hotkeys({})
        eapp.launcher_hotkey.start.assert_called_once_with("Alt+Space")

    def test_start_hotkeys_respects_empty_string_to_disable(self, app):
        eapp, _, _, _ = app
        eapp._start_hotkeys({"launcher_hotkey": ""})
        eapp.launcher_hotkey.start.assert_not_called()

    def test_on_launcher_hotkey_toggles_without_clipboard_capture(self, app):
        eapp, mock_pyperclip, mock_send_ctrl_c, _ = app
        eapp._on_launcher_hotkey()
        mock_send_ctrl_c.assert_not_called()
        mock_pyperclip.copy.assert_not_called()
        eapp.root.after.assert_called_once_with(0, eapp.launcher.toggle)

    def test_on_launcher_hotkey_error_shows_danger_tooltip(self, app):
        eapp, _, _, _ = app
        eapp._on_launcher_hotkey(error=True)
        eapp.root.after.assert_called_once()
        callback, message, level, duration = eapp.root.after.call_args[0][1:]
        assert callback == eapp.tooltip.show
        assert "Error" in message
        assert level == "danger" and duration == 6000



class TestUpdateWithoutSha256:
    @staticmethod
    def _info(sha: str):
        return escriba.ReleaseInfo(
            version="9.9.9", tag="v9.9.9", html_url="https://example.com/release",
            asset_name="Escriba.exe", asset_url="https://example.com/Escriba.exe", asset_sha256=sha,
        )

    def test_start_update_without_sha256_opens_download_page(self, app):
        eapp, _, _, _ = app
        with (
            patch("escriba.core.updater.can_self_update", return_value=True),
            patch("escriba.app.webbrowser.open") as mock_open,
            patch("escriba.app.download_and_prepare") as mock_download,
            patch("escriba.app.ThinkingWindow") as mock_thinking,
        ):
            eapp.start_update(self._info(""))
        mock_open.assert_called_once_with("https://example.com/release")
        mock_download.assert_not_called()
        mock_thinking.assert_not_called()

    def test_update_progress_is_scheduled_on_tk_thread(self, app):
        from types import SimpleNamespace
        from escriba.core.config import tr

        eapp, _, _, _ = app
        info = self._info("ab" * 32)

        def fake_download(_info, on_progress, cancel_event):
            on_progress(42)
            return object()

        with (
            patch("escriba.core.updater.can_self_update", return_value=True),
            patch("escriba.app.download_and_prepare", side_effect=fake_download),
            patch("escriba.app.ThinkingWindow") as thinking_cls,
            patch("escriba.app.threading.Thread", side_effect=lambda target, daemon: SimpleNamespace(start=target)),
            patch.object(eapp, "schedule") as schedule,
        ):
            eapp.start_update(info)

        thinking = thinking_cls.return_value
        schedule.assert_any_call(
            thinking.update_status,
            tr("update.downloading_pct", app=escriba.APP_NAME, version=info.version, pct=42),
        )

    def test_start_update_with_sha256_downloads(self, app):
        eapp, _, _, _ = app
        with (
            patch("escriba.core.updater.can_self_update", return_value=True),
            patch("escriba.app.webbrowser.open") as mock_open,
            patch("escriba.app.ThinkingWindow"),
            patch("escriba.app.threading.Thread") as mock_thread,
        ):
            eapp.start_update(self._info("ab" * 32))
        mock_open.assert_not_called()
        mock_thread.return_value.start.assert_called_once()


class TestHotkeyResolution:
    @pytest.mark.parametrize(
        "value, default, expected",
        [
            (None, "Alt+Space", "Alt+Space"),
            ("", "Alt+Space", ""),
            ("  Ctrl+K  ", "Alt+Space", "Ctrl+K"),
            (None, "", ""),
        ],
    )
    def test_resolve_hotkey(self, value, default, expected):
        assert escriba.resolve_hotkey(value, default) == expected

    def test_start_hotkeys_applies_same_rule_to_all(self, app):
        eapp, _, _, _ = app
        with (
            patch.object(escriba, "_SECONDARY_HOTKEYS", (
                ("repeat_hotkey", "Ctrl+Shift+R"),
                ("launcher_hotkey", "Alt+Space"),
                ("capture_hotkey", "Alt+PrintScreen"),
            )),
        ):
            eapp._start_hotkeys({"repeat_hotkey": "", "capture_hotkey": " Ctrl+P "})
        # "" desactiva aunque haya un atajo por defecto (antes repeat_hotkey volvía al predeterminado).
        eapp.repeat_hotkey.start.assert_not_called()
        eapp.launcher_hotkey.start.assert_called_once_with("Alt+Space")
        eapp.capture_hotkey.start.assert_called_once_with("Ctrl+P")

    def test_reload_hotkey_uses_overrides_then_config(self, app):
        eapp, _, _, _ = app
        config = {"launcher_hotkey": "", "capture_hotkey": "Ctrl+Shift+S"}
        with patch.object(escriba.ConfigManager, "get", side_effect=lambda key, default=None: config.get(key, default)):
            eapp.reload_hotkey("Win+Alt+E", repeat_hotkey="Ctrl+Shift+R")
            for name in ("hotkey", "repeat_hotkey", "launcher_hotkey", "capture_hotkey"):
                getattr(eapp, name).stop.assert_called_once()
            delay, restart = eapp.root.after.call_args.args
            assert delay == 120
            restart()
        eapp.hotkey.start.assert_called_once_with("Win+Alt+E")
        eapp.repeat_hotkey.start.assert_called_once_with("Ctrl+Shift+R")
        eapp.launcher_hotkey.start.assert_not_called()
        eapp.capture_hotkey.start.assert_called_once_with("Ctrl+Shift+S")

    def test_capture_error_label_uses_default_when_unset(self, app):
        eapp, _, _, _ = app
        with patch.object(escriba.ConfigManager, "get", return_value=None):
            eapp._on_capture_hotkey(error=True)
        eapp.root.after.assert_called_once()
        callback, msg, level, duration = eapp.root.after.call_args[0][1:]
        assert callback == eapp.tooltip.show
        assert escriba.format_hotkey_label(escriba.DEFAULT_CAPTURE_HOTKEY) in msg
        assert level == "danger" and duration == 6000


class TestModuleLifecycle:
    def test_disabled_launcher_skips_hotkey_background_and_actions(self, app):
        eapp, _, _, _ = app
        cfg = {"module_launcher_enabled": False, "launcher_hotkey": "Alt+Space"}
        with patch.object(
            escriba.ConfigManager, "get", side_effect=lambda k, d=None: cfg.get(k, d)
        ):
            eapp._start_hotkeys(cfg)
            eapp.launcher_module.start_background(cfg)
            eapp._on_launcher_hotkey()
            eapp.open_launcher()

        eapp.launcher_hotkey.start.assert_not_called()
        eapp.root.after.assert_not_called()
        eapp.launcher.show.assert_not_called()
        assert eapp.launcher_module.is_clipboard_history_enabled(cfg) is False

    def test_disabled_capture_skips_hotkey_and_actions(self, app):
        eapp, _, _, _ = app
        cfg = {"module_capture_enabled": False, "capture_hotkey": "Alt+PrintScreen"}
        with (
            patch.object(escriba.ConfigManager, "get", side_effect=lambda k, d=None: cfg.get(k, d)),
            patch.object(eapp.image_editor, "show") as mock_editor_show,
        ):
            eapp._start_hotkeys(cfg)
            eapp._on_capture_hotkey()
            eapp.start_screen_capture()
            eapp.open_image_editor()

        eapp.capture_hotkey.start.assert_not_called()
        eapp.root.after.assert_not_called()
        mock_editor_show.assert_not_called()

    def test_disabled_clipboard_history_skips_polling_but_keeps_launcher(self, app):
        eapp, mock_pyperclip, _, _ = app
        cfg = {"module_launcher_enabled": True, "clipboard_history_enabled": False}
        mock_pyperclip.paste.return_value = "secreto"
        with patch.object(
            escriba.ConfigManager, "get", side_effect=lambda k, d=None: cfg.get(k, d)
        ):
            eapp.launcher_module.start_background(cfg)
            eapp._poll_clipboard()

        # Solo se programa preload_apps, no _poll_clipboard
        scheduled_cbs = [c.args[1] for c in eapp.root.after.call_args_list]
        assert eapp.launcher.preload_apps in scheduled_cbs
        assert eapp._poll_clipboard not in scheduled_cbs
        assert len(eapp.clipboard_history) == 0

    def test_reload_modules_disabling_cancels_timers_clears_clipboard_and_refreshes_tray(self, app):
        eapp, _, _, _ = app
        eapp.clipboard_history.record("dato previo")
        eapp.root.after.side_effect = ["preload-id", "poll-id", "restart-id"]
        cfg_on = {"module_launcher_enabled": True, "clipboard_history_enabled": True}
        eapp.launcher_module.start_background(cfg_on)

        cfg_off = {
            "module_launcher_enabled": False,
            "module_capture_enabled": False,
            "clipboard_history_enabled": False,
        }
        with (
            patch.object(escriba.ConfigManager, "get", side_effect=lambda k, d=None: cfg_off.get(k, d)),
            patch.object(eapp.capture_quick_bar, "hide") as mock_qbar_hide,
        ):
            eapp.reload_modules("Ctrl+Alt+E", "", "Alt+Space", "Alt+PrintScreen")
            restart = eapp.root.after.call_args.args[1]
            restart()

        cancelled = [c.args[0] for c in eapp.root.after_cancel.call_args_list]
        assert "preload-id" in cancelled
        assert "poll-id" in cancelled
        assert len(eapp.clipboard_history) == 0
        eapp.launcher.hide.assert_called_once()
        mock_qbar_hide.assert_called_once()
        eapp.launcher_hotkey.start.assert_not_called()
        eapp.capture_hotkey.start.assert_not_called()
        eapp.tray.update_hotkey.assert_called_once()

    def test_tray_hides_disabled_module_entries(self, app):
        from escriba.ui.tray import TrayIconManager

        eapp, _, _, _ = app
        tray = TrayIconManager(eapp)
        cfg = {"module_launcher_enabled": False, "module_capture_enabled": False}
        with patch.object(
            escriba.ConfigManager, "get", side_effect=lambda k, d=None: cfg.get(k, d)
        ):
            menu = tray._build_menu()
            visible_texts = [item.text for item in menu.items if item.visible]
        assert not any("Lanzador" in t or "Launcher" in t for t in visible_texts)
        assert not any("Captur" in t for t in visible_texts)
        assert not any("Editor" in t for t in visible_texts)

    def test_resolve_hotkey_conflicts_ignores_disabled_modules(self):
        from escriba.ui.settings import resolve_hotkey_conflicts

        hk, rep, lhk, chk, note = resolve_hotkey_conflicts(
            "Alt+Space", "", "Alt+Space", "Alt+Space",
            launcher_enabled=False, capture_enabled=False,
        )
        assert hk == "Alt+Space"
        assert lhk == "Alt+Space"
        assert chk == "Alt+Space"
        assert note == ""



class TestPollClipboardSensitive:
    """Fase 8: el historial `cb` omite lo marcado como privado por los gestores de contraseñas."""

    def _poll(self, eapp, text, sensitive):
        with (
            patch("escriba.app.clipboard_has_non_text", return_value=False),
            patch("escriba.app.clipboard_is_sensitive", return_value=sensitive) as m_sensitive,
            patch("escriba.app.clipboard_paste", return_value=text),
            patch.object(escriba.ConfigManager, "get", side_effect=lambda k, d=None: d),
        ):
            eapp._poll_clipboard()
        return m_sensitive

    def test_skips_sensitive_clipboard(self, app):
        eapp = app[0]
        self._poll(eapp, "contraseña-secreta", sensitive=True)
        assert len(eapp.clipboard_history) == 0

    def test_records_normal_clipboard(self, app):
        eapp = app[0]
        self._poll(eapp, "texto normal", sensitive=False)
        assert [e.text for e in eapp.clipboard_history.entries()] == ["texto normal"]

    def test_checks_sensitivity_only_when_text_changes(self, app):
        eapp = app[0]
        assert self._poll(eapp, "uno", sensitive=False).call_count == 1
        assert self._poll(eapp, "uno", sensitive=False).call_count == 0
        assert self._poll(eapp, "dos", sensitive=False).call_count == 1
        assert [e.text for e in eapp.clipboard_history.entries()] == ["dos", "uno"]

    def test_stop_background_forgets_last_text(self, app):
        eapp = app[0]
        self._poll(eapp, "uno", sensitive=False)
        eapp.launcher_module.stop_background(clear_clipboard=True)
        self._poll(eapp, "uno", sensitive=False)
        assert [e.text for e in eapp.clipboard_history.entries()] == ["uno"]


class TestLauncherAutoTranslate:
    @pytest.mark.parametrize(("lang", "native", "other"), [("es", "Spanish", "English"), ("en", "English", "Spanish")])
    def test_auto_target_follows_ui_language(self, monkeypatch, lang, native, other):
        from escriba.core.config import ConfigManager
        from escriba.launcher.inline_ai import build_ai_request

        monkeypatch.setattr(ConfigManager, "get_language", classmethod(lambda cls: lang))
        prompt, text, _, kwargs = build_ai_request({"kind": "ai_tr", "query": "Guten Tag", "target_lang": ""})
        assert f"is in {native}, translate it to {other}" in prompt
        assert f"Otherwise, translate it to {native}" in prompt
        assert text == "Guten Tag" and kwargs["apply_language"] is False

    @pytest.mark.parametrize("code", ["pt", "pt-br", "PT-BR"])
    def test_portuguese_target_is_brazilian(self, code):
        from escriba.launcher.inline_ai import build_ai_request
        from escriba.launcher.queries import parse_launcher_ai_query

        item = parse_launcher_ai_query(f"tr {code} buenos días")[0]
        prompt, text, _, _ = build_ai_request(item)
        assert "to Português (Brasil)" in prompt
        assert text == "buenos días"
