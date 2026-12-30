"""
Pruebas de la interfaz. Requieren Tk real: se omiten donde no está disponible
(p. ej. contenedores Linux sin tkinter) y corren en el runner de Windows de la CI.
"""

from unittest.mock import MagicMock, patch

import pytest

try:
    import tkinter
    _HAS_TK = not isinstance(tkinter, MagicMock)
except ImportError:
    _HAS_TK = False

pytestmark = pytest.mark.skipif(not _HAS_TK, reason="Tk no disponible")


@pytest.fixture(scope="module")
def tk_root():
    import ttkbootstrap as tb

    try:
        root = tb.Window(themename="vapor")
    except tkinter.TclError as exc:  # sin pantalla
        pytest.skip(f"No se pudo crear la ventana Tk: {exc}")
    root.withdraw()
    from escriba.ui.common import configure_styles

    configure_styles(root)
    yield root
    root.destroy()


@pytest.fixture
def app(tk_root):
    from escriba.core.history import History

    app = MagicMock()
    app.root = tk_root
    app.history = History()
    # Ejecuta de inmediato lo programado (en los tests ya estamos en el hilo de Tk).
    app.schedule.side_effect = lambda cb, *args: cb(*args)
    return app


def _pump(root):
    for _ in range(5):
        root.update()


class TestPureHelpers:
    def test_group_by_section_keeps_order(self):
        from escriba.assistant.menu import group_by_section

        actions = [{"section": "B", "label": "1"}, {"section": "A", "label": "2"},
                   {"section": "B", "label": "3"}]
        assert [(s, [a["label"] for a in acts]) for s, acts in group_by_section(actions)] == [
            ("B", ["1", "3"]), ("A", ["2"]),
        ]

    def test_button_text_shows_only_valid_shortcuts(self):
        from escriba.assistant.actions import display_shortcut
        from escriba.assistant.menu import button_text

        # "Ctrl+J" en Windows, "⌘J" en macOS
        expected = display_shortcut("Ctrl+J")
        assert button_text({"label": "X", "shortcut": "Ctrl+J", "shortcut_key": "<Control-j>"}).endswith(expected)
        assert button_text({"label": "X", "shortcut": "malo", "shortcut_key": None}) == "X"

    def test_word_count_text(self):
        from escriba.assistant.result import _word_count_text

        assert _word_count_text("uno dos tres", "cuatro cinco") == "3 → 2 palabras"
        assert _word_count_text("uno dos tres", "cuatro cinco", 1.25) == "3 → 2 palabras · 1.2 s"
        assert _word_count_text("", "una") == "1 palabra"
        assert _word_count_text("", "uno dos") == "2 palabras"


class TestBuildItems:
    def test_custom_row_only_with_query(self):
        from escriba.assistant.menu import build_items

        actions = [{"label": "✎  Reescribir", "section": "T"}]
        assert [i["kind"] for i in build_items(actions, "")] == ["action"]
        assert [i["kind"] for i in build_items(actions, "rees")] == ["action", "custom"]
        items = build_items(actions, "hazlo poético")
        assert [i["kind"] for i in items] == ["custom"]
        assert items[0]["prompt"] == "hazlo poético"

    def test_compose_mode_without_selection_filters_by_action_mode(self):
        from escriba.assistant.menu import build_items

        actions = [
            {"label": "✎  Reescribir", "section": "T"},
            {"label": "✉  Redactar", "section": "T", "mode": "compose"},
            {"label": "✨  Asistente", "section": "T", "mode": "both"},
        ]
        without_sel = build_items(actions, "", has_selection=False)
        assert [i["action"]["label"] for i in without_sel] == ["✉  Redactar", "✨  Asistente"]

        with_sel = build_items(actions, "", has_selection=True)
        assert [i["action"]["label"] for i in with_sel] == ["✎  Reescribir", "✨  Asistente"]

        items = build_items(actions[:1], "redacta un correo", has_selection=False)
        assert items == [{"kind": "custom", "prompt": "redacta un correo"}]

    def test_app_name_filters_and_promotes_and_shows_recent_prompts(self):
        from escriba.assistant.menu import build_items

        actions = [
            {"label": "✎  General", "section": "T"},
            {"label": "💻  Solo Code", "section": "T", "apps": ["code"]},
            {"label": "✉  Solo Outlook", "section": "T", "apps": ["outlook"]},
        ]
        items = build_items(actions, "", app_name="code", recent_prompts=["hazlo corto", "traduce"])
        action_labels = [i["action"]["label"] for i in items if i["kind"] == "action"]
        assert action_labels == ["💻  Solo Code", "✎  General"]
        assert items[0]["action"]["section"] == "★ Para code"
        recent = [i["prompt"] for i in items if i["kind"] == "recent"]
        assert recent == ["hazlo corto", "traduce"]


def _make_result(app, **kwargs):
    from escriba.assistant.result import ResultWindow

    result = kwargs.pop("result", "")
    prev = kwargs.pop("prev", 1234)
    options = dict(prompt="p", selected_text="original del usuario")
    options.update(kwargs)
    return ResultWindow(app, result, prev, **options)


class TestResultWindow:
    def test_streaming_lifecycle(self, app):
        stop = MagicMock()
        win = _make_result(app, streaming=True, on_stop=stop)
        assert str(win._copy_btn["state"]) == "disabled"
        assert win._stop_btn.winfo_manager() == "pack"

        win.append_chunk("Hola ")
        win.append_chunk("mundo")
        assert win.text_widget.get("1.0", "end").strip() == "Hola mundo"

        win.finish("Hola mundo.", "gemini")
        assert win.text_widget.get("1.0", "end").strip() == "Hola mundo."
        assert str(win._copy_btn["state"]) == "normal"
        assert str(win._replace_btn["state"]) == "normal"
        assert win._stop_btn.winfo_manager() == ""
        win.window.destroy()

    def test_stop_calls_callback_and_marks_stopped(self, app):
        stop = MagicMock()
        win = _make_result(app, streaming=True, on_stop=stop)
        win.append_chunk("parcial")
        win._stop()
        stop.assert_called_once()
        win.mark_stopped()
        assert "Detenido" in win._badge["text"]
        assert str(win._copy_btn["state"]) == "normal"
        assert win.text_widget.get("1.0", "end").strip() == "parcial"
        win.window.destroy()

    def test_toggle_original_view(self, app):
        win = _make_result(app, result="resultado")
        _pump(app.root)
        assert win.text_widget.winfo_manager() == "pack"
        win._toggle_view()
        assert win.original_widget.winfo_manager() == "pack"
        assert win.text_widget.winfo_manager() == ""
        assert win.original_widget.get("1.0", "end").strip() == "original del usuario"
        win._toggle_view()
        assert win.text_widget.winfo_manager() == "pack"
        win.window.destroy()

    def test_replace_hidden_without_source_window(self, app):
        win = _make_result(app, result="texto", prev=None)
        assert win._replace_btn.winfo_manager() == ""
        assert str(win._regen_btn["state"]) == "normal"
        win.window.destroy()

    def test_shortcuts_bound(self, app):

        win = _make_result(app, result="texto")
        bound = " ".join(win.window.bind())
        assert "Return" in bound and "Key-o" in bound and "Escape" in bound
        win.window.destroy()

    def test_append_after_close_is_ignored(self, app):
        win = _make_result(app, streaming=True)
        win.window.destroy()
        win.append_chunk("x")
        win.finish("x", "gemini")

    def test_compose_uses_insert_verb_and_refine_keeps_original(self, app):
        win_compose = _make_result(app, result="nuevo", selected_text="")
        assert "Insertar texto" in win_compose._replace_btn["text"]
        assert win_compose._original_rb.winfo_manager() == ""
        assert win_compose._diff_rb.winfo_manager() == ""
        win_compose._toggle_view()
        assert win_compose.view_var.get() == "result"
        win_compose.window.destroy()

        win = _make_result(app, result="v1", selected_text="original del usuario", prompt="mejora")
        assert "Sustituir texto" in win._replace_btn["text"]
        assert win._original_rb.winfo_manager() == "pack"
        assert win._diff_rb.winfo_manager() == "pack"
        win._refine_var.set("más breve")
        with patch("escriba.assistant.result.start_ai_action") as mock_start:
            win._refine()
        kwargs = mock_start.call_args.kwargs
        args = mock_start.call_args.args
        assert args[2] == "original del usuario"
        assert kwargs["history_turns"] == [("original del usuario", "v1")]
        assert kwargs["user_input"] == "más breve"

    def test_history_navigation_steps_between_entries(self, app):
        app.history.add("Primera", "p1", "orig1", "res1", "gemini")
        app.history.add("Segunda", "p2", "orig2", "res2", "gemini")
        win = _make_result(app, result="res2", selected_text="orig2")
        win._step_history(1)
        assert win.text_widget.get("1.0", "end").strip() == "res1"
        win._step_history(-1)
        assert win.text_widget.get("1.0", "end").strip() == "res2"
        win.window.destroy()

    def test_chain_action_feeds_current_result_to_next_action(self, app):
        win = _make_result(app, result="texto generado", selected_text="orig", elapsed_s=0.8)
        assert "0.8 s" in win._words_lbl["text"]
        with (
            patch("escriba.assistant.result.get_foreground_app_name", return_value="word"),
            patch("escriba.assistant.result.start_ai_action") as mock_start,
        ):
            win._chain_action({"label": "🌐  Traducir", "prompt": "Traduce para {app}"})
        args = mock_start.call_args.args
        assert args[1] == "Traduce para word"
        assert args[2] == "texto generado"

    def test_paste_to_origin_uses_rich_paste_when_enabled(self, app):
        from escriba.assistant.result import _paste_to_origin

        with (
            patch("escriba.assistant.result.ConfigManager.get", return_value=True),
            patch("escriba.assistant.result.copy_rich_text") as mock_rich,
            patch("escriba.assistant.result.activate_window"),
            patch("escriba.assistant.result.send_paste"),
            patch("escriba.assistant.result.time.sleep"),
            patch("escriba.assistant.result.pyperclip.paste", return_value="prev"),
            patch("escriba.assistant.result.pyperclip.copy"),
        ):
            _paste_to_origin(app, 123, "**Negrita**")
        mock_rich.assert_called_once_with("**Negrita**")

    @pytest.mark.parametrize(("previous", "non_text", "restored"), [
        ("texto previo", False, "texto previo"),
        ("", False, ""),          # portapapeles vacío: se vuelve a dejar vacío
        ("", True, None),         # había una imagen: no se borra con ""
    ])
    def test_paste_to_origin_restores_clipboard_without_wiping_images(self, app, previous, non_text, restored):
        from escriba.assistant.result import _paste_to_origin

        with (
            patch("escriba.assistant.result.ConfigManager.get", return_value=False),
            patch("escriba.assistant.result.activate_window"),
            patch("escriba.assistant.result.send_paste"),
            patch("escriba.assistant.result.time.sleep"),
            patch("escriba.assistant.result.clipboard_has_non_text", return_value=non_text),
            patch("escriba.assistant.result.pyperclip.paste", return_value=previous),
            patch("escriba.assistant.result.pyperclip.copy") as mock_copy,
        ):
            _paste_to_origin(app, 123, "resultado")
        copies = [c.args[0] for c in mock_copy.call_args_list]
        assert copies[0] == "resultado"
        assert copies[1:] == ([] if restored is None else [restored])

    def test_paste_to_origin_aborts_when_source_window_cannot_be_activated(self, app):
        from escriba.assistant.result import _paste_to_origin

        with (
            patch("escriba.assistant.result.ConfigManager.get", return_value=False),
            patch("escriba.assistant.result.activate_window", return_value=False),
            patch("escriba.assistant.result.send_paste") as mock_paste,
            patch("escriba.assistant.result.clipboard_has_non_text", return_value=False),
            patch("escriba.assistant.result.pyperclip.paste", return_value="portapapeles previo"),
            patch("escriba.assistant.result.pyperclip.copy") as mock_copy,
            patch("escriba.assistant.result.time.sleep"),
        ):
            _paste_to_origin(app, 123, "resultado")

        mock_paste.assert_not_called()
        # No se modifica el portapapeles antes de confirmar que la app de origen está activa.
        assert [call.args[0] for call in mock_copy.call_args_list] == [
            "portapapeles previo"
        ]


class TestRunAiAction:
    def _session(self, app, prompt="p", text="t", prev=99, label="≡  Resumir", **kwargs):
        from escriba.assistant.result import _ResultSession

        session = _ResultSession(app, prompt, text, prev, label, **kwargs)
        session.thinking = MagicMock()
        return session

    def test_streaming_opens_window_and_records_history(self, app):
        from escriba.assistant import result as ui_result

        session = self._session(app)

        def fake_generate(prompt, text, on_retry=None, on_chunk=None, on_status=None, cancel_event=None):
            assert cancel_event is session.cancel_event
            on_chunk("Ho")
            on_chunk("la")
            return "Hola", "gemini"

        with (
            patch("escriba.assistant.result.generate_text", side_effect=fake_generate),
            patch("escriba.assistant.result.ConfigManager.get", return_value=True),
            patch("escriba.assistant.result.ResultWindow") as mock_window,
        ):
            ui_result.run_ai_action(app, session)

        mock_window.assert_called_once()
        mock_window.return_value.append_chunk.assert_any_call("Ho")
        mock_window.return_value.finish.assert_called_once_with("Hola", "gemini")
        assert app.history.entries()[0].label == "≡  Resumir"

    def test_strip_markdown_removes_outer_code_fences(self, app):
        from escriba.assistant import result as ui_result

        session = self._session(app, strip_markdown=True)
        with (
            patch("escriba.assistant.result.generate_text", return_value=("```sql\nSELECT 1;\n```", "gemini")),
            patch("escriba.assistant.result.ConfigManager.get", return_value=False),
            patch("escriba.assistant.result.ResultWindow") as mock_window,
        ):
            ui_result.run_ai_action(app, session)
        assert mock_window.call_args.args[1] == "SELECT 1;"

    def test_config_error_offers_settings(self, app):
        from escriba.assistant import result as ui_result

        with (
            patch("escriba.assistant.result.generate_text", side_effect=ValueError("API Key de Google Gemini no configurada.")),
            patch("escriba.assistant.result.ConfigManager.get", return_value=False),
        ):
            ui_result.run_ai_action(app, self._session(app))

        args, kwargs = app.tooltip.show.call_args
        assert "API Key" in args[0] and args[1] == "danger"
        assert kwargs["action"][0] == "Abrir configuración"
        assert len(app.history) == 0

    def test_transient_error_offers_retry(self, app):
        from escriba.assistant import result as ui_result

        with (
            patch("escriba.assistant.result.generate_text", side_effect=RuntimeError("Error de red: sin conexión")),
            patch("escriba.assistant.result.ConfigManager.get", return_value=False),
        ):
            ui_result.run_ai_action(app, self._session(app))
        assert app.tooltip.show.call_args.kwargs["action"][0] == "Reintentar"

    def test_cancel_is_quiet(self, app):
        from escriba.assistant import result as ui_result
        from escriba.assistant.ai_clients import CancelledByUser

        with (
            patch("escriba.assistant.result.generate_text", side_effect=CancelledByUser()),
            patch("escriba.assistant.result.ConfigManager.get", return_value=False),
        ):
            ui_result.run_ai_action(app, self._session(app))
        args, _ = app.tooltip.show.call_args
        assert args[1] == "info" and "cancelada" in args[0]


class TestTooltip:
    def test_error_stays_and_runs_action(self, app):
        from escriba.ui.common import TooltipNotification

        action = MagicMock()
        tip = TooltipNotification(app.root)
        tip.show("Algo falló", "danger", action=("Abrir configuración", action))
        _pump(app.root)
        assert tip.window.winfo_exists()
        buttons = [w for w in tip.window.winfo_children()[0].winfo_children()[0].winfo_children()
                   if w.winfo_class() == "TButton"]
        assert len(buttons) == 1
        buttons[0].invoke()
        action.assert_called_once()
        assert tip.window is None


class TestWindowsBuild:
    def test_autostart_checkbox_uses_saved_first_run_preference(self, app, monkeypatch):
        from escriba.ui.settings import ConfigWindow
        from escriba.core.config import ConfigManager

        ConfigManager.load()  # La configuración nueva incluye autostart=True.
        monkeypatch.setattr(
            "escriba.ui.settings_general.StartupManager.is_enabled",
            lambda: (_ for _ in ()).throw(AssertionError("No debe consultar el sistema si existe preferencia")),
        )
        cw = ConfigWindow(app)
        cw.show()
        _pump(app.root)

        assert cw.autostart_var.get() is True
        cw._close()

    def test_autostart_checkbox_uses_system_state_for_legacy_config(self, app, monkeypatch):
        from escriba.ui.settings import ConfigWindow
        from escriba.core.config import ConfigManager

        ConfigManager.load()
        ConfigManager._cache.pop("autostart", None)  # Configuración anterior a la preferencia.
        monkeypatch.setattr("escriba.ui.settings_general.StartupManager.is_enabled", lambda: False)
        cw = ConfigWindow(app)
        cw.show()
        _pump(app.root)

        assert cw.autostart_var.get() is False
        cw._close()

    def test_config_window_builds_with_welcome(self, app, monkeypatch):
        from escriba.ui.settings import ConfigWindow

        monkeypatch.setattr("escriba.ui.settings_general.StartupManager.is_enabled", lambda: False)
        cw = ConfigWindow(app)
        cw.show(welcome=True)
        _pump(app.root)
        assert cw.window.winfo_exists()
        assert "bienvenida" in cw.status_var.get()
        assert cw._welcome_window.winfo_exists()
        guide = cw._welcome_window
        cw._show_welcome_guide()
        assert cw._welcome_window is guide  # No abre ventanas duplicadas.
        cw._close_welcome_guide()
        assert cw._welcome_window is None
        cw._show_welcome_guide()  # La guía se puede volver a abrir.
        assert cw._welcome_window.winfo_exists()
        cw._close()

    def test_async_model_fetch_does_not_access_tk_from_worker(self, app, monkeypatch):
        from escriba.ui.settings import ConfigWindow

        monkeypatch.setattr("escriba.ui.settings_general.StartupManager.is_enabled", lambda: False)
        cw = ConfigWindow(app)
        cw.show()
        _pump(app.root)
        with (
            patch("escriba.ui.settings_ai.GeminiClient.fetch_available_models", return_value=["modelo-a"]) as fetch,
            patch.object(cw, "_alive", side_effect=AssertionError("Tk access from worker")),
            patch.object(app, "schedule") as schedule,
        ):
            cw._async_fetch_models("temporary-key")
        fetch.assert_called_once_with("temporary-key")
        schedule.assert_called_once_with(cw._update_model_combobox, ["modelo-a"])
        cw._close()

    def test_config_can_test_both_ai_providers_without_saving(self, app, monkeypatch):
        from escriba.ui.settings import ConfigWindow
        from escriba.core.config import tr

        monkeypatch.setattr("escriba.ui.settings_general.StartupManager.is_enabled", lambda: False)
        cw = ConfigWindow(app)
        cw.show()
        _pump(app.root)

        assert cw.test_gemini_btn.winfo_exists()
        assert cw.test_alt_btn.winfo_exists()
        cw.api_key_var.set("temporary-gemini-key")
        cw.model_var.set("gemini-test-model")
        with (
            patch("escriba.ui.settings_ai.GeminiClient.test_connection", return_value="OK") as gemini_test,
            patch("escriba.ui.settings_ai.threading.Thread",
                  side_effect=lambda target, daemon: MagicMock(start=target)),
        ):
            cw._test_ai_connection("gemini")
        gemini_test.assert_called_once_with("temporary-gemini-key", "gemini-test-model")
        assert tr("config.test_success", provider="Gemini") in cw.status_var.get()

        cw.alt_url_var.set("http://localhost:11434/v1")
        cw.alt_model_var.set("llama3.2")
        cw.alt_key_var.set("temporary-alt-key")
        with (
            patch("escriba.ui.settings_ai.OpenAICompatibleClient.test_connection", return_value="OK") as alt_test,
            patch("escriba.ui.settings_ai.threading.Thread",
                  side_effect=lambda target, daemon: MagicMock(start=target)),
        ):
            cw._test_ai_connection("openai")
        alt_test.assert_called_once_with(
            "http://localhost:11434/v1", "llama3.2", "temporary-alt-key"
        )
        assert tr("config.test_success", provider=tr("config.openai_compatible")) in cw.status_var.get()
        assert cw._settings_dirty is True  # Solo por las ediciones manuales, no por ejecutar la prueba.
        cw._close()

    def test_config_module_toggles_sync_and_reload(self, app, monkeypatch):
        from escriba.ui.settings import ConfigWindow

        saved = {}
        monkeypatch.setattr("escriba.ui.settings_general.StartupManager.is_enabled", lambda: False)
        monkeypatch.setattr("escriba.ui.settings_general.StartupManager.disable", lambda: None)
        monkeypatch.setattr("escriba.ui.settings_general.StartupManager.enable", lambda: None)
        monkeypatch.setattr("escriba.core.config.ConfigManager.set", lambda k, v: saved.__setitem__(k, v))
        monkeypatch.setattr("escriba.core.config.ConfigManager.set_api_key", lambda *a, **kw: None)
        monkeypatch.setattr("escriba.core.config.ConfigManager.set_openai_api_key", lambda *a, **kw: None)
        cw = ConfigWindow(app)
        cw.show()
        _pump(app.root)
        cw.module_launcher_var.set(False)
        cw._sync_module_controls()
        assert str(cw._launcher_hotkey_cb.cget("state")) == "disabled"
        assert str(cw._clipboard_hist_chk.cget("state")) == "disabled"
        cw.module_capture_var.set(False)
        cw._sync_module_controls()
        assert str(cw._capture_hotkey_cb.cget("state")) == "disabled"
        cw._save()
        assert saved["module_launcher_enabled"] is False
        assert saved["module_capture_enabled"] is False
        app.reload_modules.assert_called_once()
        cw._close()

    def test_config_wallpaper_effect_applies_only_when_changed(self, app, monkeypatch):
        from escriba.core.config import tr
        from escriba.ui.settings import ConfigWindow

        monkeypatch.setattr("escriba.ui.settings_general.StartupManager.is_enabled", lambda: False)
        monkeypatch.setattr("escriba.ui.settings_general.motivo_sin_soporte", lambda: "")
        cw = ConfigWindow(app)
        cw.show()
        _pump(app.root)
        assert cw.wallpaper_var.get() == tr("wallpaper.off")
        app.set_wallpaper_effect.reset_mock()
        cw._save_wallpaper()
        app.set_wallpaper_effect.assert_not_called()
        cw.wallpaper_var.set(tr("wallpaper.luciernagas"))
        cw._save_wallpaper()
        app.set_wallpaper_effect.assert_called_once_with("luciernagas")
        cw._close()

    def test_config_wallpaper_explains_unsupported_session(self, app, monkeypatch):
        from escriba.ui.settings import ConfigWindow

        monkeypatch.setattr("escriba.ui.settings_general.StartupManager.is_enabled", lambda: False)
        monkeypatch.setattr("escriba.ui.settings_general.motivo_sin_soporte", lambda: "wayland")
        cw = ConfigWindow(app)
        cw.show()
        _pump(app.root)
        app.set_wallpaper_effect.reset_mock()
        assert cw.wallpaper_var is None
        cw._save_wallpaper()
        app.set_wallpaper_effect.assert_not_called()
        cw._close()

    def test_config_save_reports_secret_store_error(self, app, monkeypatch):
        from escriba.ui.settings import ConfigWindow

        def locked(*_a, **_kw):
            raise OSError("Llavero bloqueado")

        monkeypatch.setattr("escriba.ui.settings_general.StartupManager.is_enabled", lambda: False)
        monkeypatch.setattr("escriba.core.config.ConfigManager.set_api_key", locked)
        cw = ConfigWindow(app)
        cw.show()
        _pump(app.root)
        cw.api_key_var.set("clave")
        cw._save()  # no debe propagar la excepción a Tk
        assert "Llavero bloqueado" in cw.status_var.get()
        assert cw.window.winfo_exists()  # se queda abierta para leer el error
        cw._close()

    @pytest.fixture
    def menu(self, app):
        from escriba.assistant.menu import FloatingMenu

        menu = FloatingMenu(app)
        with patch("escriba.assistant.menu.get_foreground_window", return_value=1), \
             patch("escriba.assistant.menu.bring_app_to_front"), \
             patch("escriba.assistant.menu.is_ready", return_value=True):
            menu.show("Un texto de prueba")
        # El fixture verifica widgets y atajos, no el comportamiento real de
        # cierre por pérdida de foco. Evita que el FocusOut del runner macOS
        # destruya la ventana durante el bombeo del event loop.
        with patch.object(menu, "_check_focus"):
            _pump(app.root)
        yield menu
        menu.hide()

    def test_menu_binds_action_shortcuts(self, menu):
        bound = menu.window.bind()
        assert any(b.endswith("Key-r>") for b in bound), bound

    def _type(self, menu, text):
        menu.input.delete("1.0", "end")
        menu.input.insert("1.0", text)
        menu._on_query_change()

    def test_typing_filters_and_offers_custom_prompt(self, menu):
        self._type(menu, "espanol")
        kinds = [(i["kind"], i.get("action", {}).get("label", "")) for i in menu._items]
        assert kinds[0][1].endswith("Traducir al español")
        assert kinds[-1][0] == "custom"
        assert len(menu._rows) == 2

    def test_arrows_and_enter_run_selected(self, menu):
        self._type(menu, "hazlo más formal")
        assert [i["kind"] for i in menu._items] == ["custom"]
        with patch("escriba.assistant.menu.start_ai_action") as start:
            menu._run_selected()
        args = start.call_args[0]
        assert args[1] == "hazlo más formal" and args[2] == "Un texto de prueba"

    def test_repeat_remembers_prompt_with_filled_inputs(self, menu):
        action = {"label": "✎  Redactar", "prompt": "Escribe sobre {input:Tema} para {app}"}
        with (
            patch.object(menu, "_ask_prompt_inputs", return_value={"Tema": "IA"}),
            patch("escriba.assistant.menu.start_ai_action") as start,
        ):
            menu._on_action(action)
        remembered = menu.app.remember_last_action.call_args.kwargs["prompt"]
        assert remembered == "Escribe sobre IA para {app}"  # {app} se resuelve al repetir
        assert "{input:" not in start.call_args[0][1]

    def test_move_wraps_around(self, menu):
        n = len(menu._rows)
        menu._move(-1)
        assert menu._sel == n - 1
        menu._move(1)
        assert menu._sel == 0

    def test_not_ready_shows_settings_hint(self, app):
        from escriba.assistant.menu import FloatingMenu

        menu = FloatingMenu(app)
        with patch("escriba.assistant.menu.is_ready", return_value=False):
            menu.show("texto")
        assert menu.window is None
        assert app.tooltip.show.call_args.kwargs["action"][0] == "Abrir configuración"

    def test_placeholder_centered_and_hides_on_input(self, menu):
        place_info = menu._placeholder.place_info()
        assert float(place_info["rely"]) == 0.5
        assert place_info["anchor"] == "w"
        self._type(menu, "algo")
        assert not menu._placeholder.winfo_ismapped()
        self._type(menu, "")
        assert menu._placeholder.winfo_ismapped()

    def test_save_custom_prompt_adds_action_and_reloads(self, menu):
        with (
            patch("escriba.assistant.menu.add_custom_action") as mock_add,
            patch("escriba.assistant.menu.load_actions", return_value=([{"label": "✨  Mi prompt", "prompt": "Mi prompt", "section": "Personalizadas"}], [])),
        ):
            menu._save_custom_prompt("Mi prompt")
        mock_add.assert_called_once()
        assert any(a["label"] == "✨  Mi prompt" for a in menu._actions)

    def test_config_window_is_resizable_and_tabs_have_scrollable_content(self, app, monkeypatch):
        from escriba.ui.settings import ConfigWindow

        monkeypatch.setattr("escriba.ui.settings_general.StartupManager.is_enabled", lambda: False)
        cw = ConfigWindow(app)
        cw.show()
        _pump(app.root)

        assert cw.window.resizable() == (1, 1)
        assert cw.window.minsize() == (600, 480)
        assert len(cw._tab_scrollables) == 6
        for tab in cw._tab_scrollables:
            assert tab["canvas"].winfo_exists()
            assert tab["content"].winfo_exists()
            assert tab["scrollbar"].winfo_exists()
            assert tab["canvas"].cget("yscrollcommand")

        cw._close()

    def test_config_window_tabs_scroll_with_mouse_wheel(self, app, monkeypatch):
        from types import SimpleNamespace

        from escriba.ui.settings import ConfigWindow

        monkeypatch.setattr("escriba.ui.settings_general.StartupManager.is_enabled", lambda: False)
        cw = ConfigWindow(app)
        cw.show()
        cw.window.geometry("600x480")
        _pump(app.root)

        tab = next(t for t in cw._tab_scrollables if t["canvas"].yview()[1] < 1.0)
        canvas, content = tab["canvas"], tab["content"]
        child = content.winfo_children()[0]
        assert canvas.yview()[0] == 0.0

        # Rueda en Windows/macOS (delta) sobre un widget hijo de la pestaña.
        assert cw._on_settings_wheel(SimpleNamespace(widget=child, delta=-120, num=None)) == "break"
        _pump(app.root)
        assert canvas.yview()[0] > 0.0
        # Rueda en X11 (Button-4 = arriba).
        cw._on_settings_wheel(SimpleNamespace(widget=child, delta=0, num=4))
        cw._on_settings_wheel(SimpleNamespace(widget=child, delta=0, num=4))
        cw._on_settings_wheel(SimpleNamespace(widget=child, delta=0, num=4))
        _pump(app.root)
        assert canvas.yview()[0] == 0.0

        # Los combos conservan su propio uso de la rueda.
        combo = SimpleNamespace(widget=cw.model_cb, delta=-120, num=None)
        assert cw._on_settings_wheel(combo) is None

        cw._close()

    def test_config_window_marks_pending_changes_without_dirtying_initial_state(self, app, monkeypatch):
        from escriba.ui.settings import ConfigWindow
        from escriba.core.config import tr

        monkeypatch.setattr("escriba.ui.settings_general.StartupManager.is_enabled", lambda: False)
        cw = ConfigWindow(app)
        cw.show()
        _pump(app.root)

        assert cw._settings_dirty is False
        assert cw.status_var.get() == ""
        # La selección automática tras descubrir modelos no es una edición del usuario.
        cw._update_model_combobox(["modelo-descubierto"])
        _pump(app.root)
        assert cw._settings_dirty is False
        assert cw.status_var.get() == ""
        cw.api_key_var.set("test-key")
        _pump(app.root)
        assert cw._settings_dirty is True
        assert cw.status_var.get() == tr("config.unsaved_changes")

        cw._close()


class TestTrayMenu:
    def test_history_items_with_and_without_entries(self, app):
        from escriba.ui.tray import TrayIconManager

        tray = TrayIconManager(app)
        # Sin historial
        items_empty = list(tray._history_items())
        assert len(items_empty) == 1
        assert "(sin respuestas todavía)" in items_empty[0].text

        # Con historial
        entry = app.history.add("Resumir", "p", "t", "Resultado de prueba", "gemini")
        items = list(tray._history_items())
        # Debe tener el item del historial, el separador y borrar historial
        assert len(items) == 3
        history_item = items[0]
        assert "Resumir" in history_item.text
        # Invocar la acción debe programar open_history_entry con la entrada correcta
        history_item(None)
        app.schedule.assert_called_with(app.open_history_entry, entry)


class TestLauncherWindow:
    SAMPLE_APPS = [
        {"id": "app:google chrome", "name": "Google Chrome", "target": "/bin/chrome", "kind": "app", "subtitle": "Browser", "keywords": "web"},
        {"id": "app:visual studio code", "name": "Visual Studio Code", "target": "/bin/code", "kind": "app", "subtitle": "Editor", "keywords": "ide"},
        {"id": "app:calculadora", "name": "Calculadora", "target": "/bin/calc", "kind": "app", "subtitle": "Utilidades", "keywords": "math"},
    ]

    def test_filter_launcher_items_matches_acronyms_and_bilingual_system_commands(self):
        from escriba.assistant.menu import filter_launcher_items, get_system_commands

        sys_cmds = get_system_commands()
        # Acrónimo
        res_vsc = filter_launcher_items(self.SAMPLE_APPS, sys_cmds, "vsc")
        assert res_vsc[0]["name"] == "Visual Studio Code"

        # Español e inglés encuentran apagar, reiniciar y bloquear (incluso si existe una app como "Clock")
        apps_with_clock = self.SAMPLE_APPS + [
            {"id": "app:clock", "name": "Clock", "target": "/bin/clock", "kind": "app", "subtitle": "App", "keywords": ""},
        ]
        for query, expected_cmd in (
            ("apagar", "shutdown"),
            ("Shutdown", "shutdown"),
            ("shut down", "shutdown"),
            ("reiniciar", "restart"),
            ("Restart", "restart"),
            ("reboot", "restart"),
            ("bloquear", "lock"),
            ("Lock", "lock"),
        ):
            res = filter_launcher_items(apps_with_clock, sys_cmds, query)
            assert res[0]["command_id"] == expected_cmd, f"Falló para '{query}'"

    def test_launcher_help_button_opens_catalog(self, app):
        from escriba.assistant.menu import LauncherWindow

        launcher = LauncherWindow(app)
        launcher._apps_cache = list(self.SAMPLE_APPS)
        launcher._apps_loaded_at = 10**12

        launcher.show()
        _pump(app.root)
        assert launcher._help_button is not None
        launcher._help_button.invoke()
        _pump(app.root)

        assert launcher.search_var.get() == "help"
        assert any(item.get("kind") == "help" for item in launcher._items)
        launcher.hide()

    def test_launcher_shows_indexing_and_retry_states(self, app):
        from escriba.assistant.menu import LauncherWindow
        from escriba.core.config import tr

        launcher = LauncherWindow(app)
        launcher._apps_cache = list(self.SAMPLE_APPS)
        launcher._apps_loaded_at = 10**12
        launcher.show()
        _pump(app.root)

        launcher._indexing = True
        launcher._render()
        labels = [
            widget.cget("text")
            for widget in launcher._inner_list.winfo_children()
            if isinstance(widget, tkinter.Label)
        ]
        assert tr("launcher.indexing_status") in labels

        launcher._indexing = False
        launcher._index_error = "discovery"
        launcher._render()
        retry_buttons = []
        pending = list(launcher._inner_list.winfo_children())
        while pending:
            widget = pending.pop()
            if hasattr(widget, "invoke") and str(widget.winfo_class()) == "TButton":
                retry_buttons.append(widget)
            pending.extend(widget.winfo_children())
        retry = next(button for button in retry_buttons if button.cget("text") == tr("launcher.retry"))
        with patch.object(launcher, "preload_apps") as preload:
            retry.invoke()
        preload.assert_called_once_with(force=True)
        launcher.hide()

    def test_launcher_index_failure_preserves_cache_and_success_clears_error(self, app):
        from escriba.assistant.menu import LauncherWindow

        launcher = LauncherWindow(app)
        original_cache = list(self.SAMPLE_APPS)
        launcher._apps_cache = original_cache
        launcher._apps_loaded_at = 123
        launcher._finish_app_indexing([], "discovery", False)

        assert launcher._indexing is False
        assert launcher._index_error == "discovery"
        assert launcher._apps_cache == original_cache
        assert launcher._apps_loaded_at == 123

        launcher._finish_app_indexing(list(self.SAMPLE_APPS), None, False)
        assert launcher._index_error is None
        assert launcher._apps_cache == self.SAMPLE_APPS
        assert launcher._apps_loaded_at > 123

    def test_launcher_initial_screen_shows_quick_suggestions(self, app):
        import tkinter
        from escriba.assistant.menu import LauncherWindow
        from escriba.core.config import tr

        launcher = LauncherWindow(app)
        launcher._apps_cache = list(self.SAMPLE_APPS)
        launcher._apps_loaded_at = 10**12

        launcher.show()
        _pump(app.root)

        labels = {}
        pending = list(launcher._inner_list.winfo_children())
        while pending:
            widget = pending.pop()
            if isinstance(widget, tkinter.Label):
                labels[widget.cget("text")] = widget
            pending.extend(widget.winfo_children())

        assert tr("launcher.quick_title") in labels
        suggestion = tr("launcher.example.ask")
        assert suggestion in labels
        link = labels[suggestion]
        assert str(link.cget("takefocus")).lower() in ("1", "true")
        first_link = launcher._quick_suggestions[0]
        launcher.input.focus_force()
        launcher.input.event_generate("<Tab>")
        _pump(app.root)
        assert str(app.root.focus_get()) == str(first_link)
        first_link.event_generate("<Shift-Tab>")
        _pump(app.root)
        assert str(app.root.focus_get()) == str(launcher.input)
        link.focus_force()
        _pump(app.root)
        link.event_generate("<Return>")
        _pump(app.root)
        assert launcher.search_var.get() == suggestion
        assert launcher._query == suggestion
        launcher.hide()

    def test_launcher_opens_filters_and_launches_app(self, app):
        from escriba.assistant.menu import LauncherWindow

        launcher = LauncherWindow(app)
        launcher._apps_cache = list(self.SAMPLE_APPS)
        launcher._apps_loaded_at = 10**12  # evita escaneo en segundo plano

        launcher.show()
        _pump(app.root)
        assert launcher.window is not None

        launcher.search_var.set("chrome")
        launcher._on_query_change()
        _pump(app.root)
        assert launcher._items[0]["name"] == "Google Chrome"

        with patch("escriba.launcher.window.launch_app") as mock_launch:
            launcher._on_enter()
        mock_launch.assert_called_once()
        assert mock_launch.call_args[0][0]["name"] == "Google Chrome"
        assert launcher.window is None

    def test_launcher_requires_confirmation_before_shutdown(self, app):
        from escriba.assistant.menu import LauncherWindow

        launcher = LauncherWindow(app)
        launcher._apps_cache = list(self.SAMPLE_APPS)
        launcher._apps_loaded_at = 10**12

        launcher.show()
        _pump(app.root)
        launcher.search_var.set("apagar")
        launcher._on_query_change()
        _pump(app.root)
        assert launcher._items[0]["command_id"] == "shutdown"

        with patch("escriba.launcher.window.run_system_command") as mock_run:
            # Primer Enter: solo pide confirmación
            launcher._on_enter()
            mock_run.assert_not_called()
            assert launcher._pending_confirm is not None
            assert launcher.window is not None

            # Esc cancela la confirmación sin cerrar la ventana
            launcher._on_escape()
            assert launcher._pending_confirm is None
            assert launcher.window is not None

            # Enter + Enter ejecuta el comando
            launcher._on_enter()
            launcher._on_enter()
            mock_run.assert_called_once_with("shutdown")
            assert launcher.window is None

    def test_launcher_toggle_closes_when_open(self, app):
        from escriba.assistant.menu import LauncherWindow

        launcher = LauncherWindow(app)
        launcher._apps_cache = list(self.SAMPLE_APPS)
        launcher._apps_loaded_at = 10**12

        launcher.toggle()
        _pump(app.root)
        assert launcher.window is not None
        launcher.toggle()
        assert launcher.window is None

    def test_launcher_reuses_fresh_disk_cache_without_rescanning(self, app, tmp_path):
        from escriba.assistant.menu import LauncherWindow, save_launcher_cache

        cache_file = str(tmp_path / "launcher_cache.json")
        save_launcher_cache(self.SAMPLE_APPS, cache_file)

        launcher = LauncherWindow(app, cache_path=cache_file)
        assert len(launcher._apps_cache) == 3

        with patch("escriba.launcher.window.discover_installed_apps") as mock_discover:
            launcher.preload_apps()
        mock_discover.assert_not_called()

    def test_launcher_includes_portable_custom_apps(self, app, tmp_path):
        from escriba.core.config import ConfigManager
        from escriba.assistant.menu import LauncherWindow

        ConfigManager.set("launcher_custom_apps", [
            {"name": "HeidiSQL Portable", "target": r"D:\Tools\heidisql.exe", "args": "--no-splash"},
        ])
        launcher = LauncherWindow(app, cache_path=str(tmp_path / "empty.json"))
        launcher._apps_cache = list(self.SAMPLE_APPS)
        launcher._apps_loaded_at = 10**12

        launcher.show()
        _pump(app.root)
        launcher.search_var.set("heidi")
        launcher._on_query_change()
        _pump(app.root)
        assert launcher._items[0]["name"] == "HeidiSQL Portable"
        assert launcher._items[0]["kind"] == "custom"
        assert launcher._items[0]["args"] == "--no-splash"
        launcher.hide()

    def test_evaluate_math_expression_safe_and_accurate(self):
        from escriba.assistant.menu import evaluate_math_expression

        assert evaluate_math_expression("2 + 2") == "4"
        assert evaluate_math_expression("0.1 + 0.2") == "0.3"
        assert evaluate_math_expression("1500 * 1.16") == "1740"
        assert evaluate_math_expression("(45 + 15) / 3") == "20"
        assert evaluate_math_expression("2^10") == "1024"
        assert evaluate_math_expression("sqrt(144)") == "12"
        assert evaluate_math_expression("= 42") == "42"
        # Porcentajes directos y conservación del módulo
        assert evaluate_math_expression("200 + 15%") == "230"
        assert evaluate_math_expression("500 - 20%") == "400"
        assert evaluate_math_expression("15% de 200") == "30"
        assert evaluate_math_expression("15% of 200") == "30"
        assert evaluate_math_expression("1000 - 20% + 16%") == "928"
        assert evaluate_math_expression("(200 + 15%) * 2") == "460"
        assert evaluate_math_expression("200 * 15%") == "30"
        assert evaluate_math_expression("15%") == "0.15"
        assert evaluate_math_expression("10 % 3") == "1"
        # No debe dispararse en números sueltos, nombres de apps ni expresiones inseguras
        assert evaluate_math_expression("42") is None
        assert evaluate_math_expression("7-zip") is None
        assert evaluate_math_expression("10 / 0") is None
        assert evaluate_math_expression("9^99999") is None
        assert evaluate_math_expression("pow(10, 99999)") is None
        assert evaluate_math_expression("__import__('os').system('echo hi')") is None

    def test_launcher_arithmetic_copies_result_on_enter(self, app, tmp_path):
        from escriba.assistant.menu import LauncherWindow

        launcher = LauncherWindow(app, cache_path=str(tmp_path / "empty.json"))
        launcher._apps_cache = list(self.SAMPLE_APPS)
        launcher._apps_loaded_at = 10**12

        launcher.show()
        _pump(app.root)
        launcher.search_var.set("125 * 4")
        launcher._on_query_change()
        _pump(app.root)
        assert launcher._items[0]["kind"] == "calc"
        assert launcher._items[0]["value"] == "500"

        with (
            patch("escriba.launcher.window.clipboard_copy", return_value=False),
            patch("escriba.launcher.window.pyperclip.copy") as mock_copy,
        ):
            launcher._on_enter()
        mock_copy.assert_called_once_with("500")
        assert launcher.window is None

    def test_launcher_portable_overrides_same_name_installed_app(self, app, tmp_path):
        from escriba.core.config import ConfigManager
        from escriba.assistant.menu import LauncherWindow

        ConfigManager.set("launcher_custom_apps", [
            {"name": "Google Chrome", "target": r"D:\Portables\Chrome\chrome.exe"},
        ])
        launcher = LauncherWindow(app, cache_path=str(tmp_path / "empty.json"))
        launcher._apps_cache = list(self.SAMPLE_APPS)
        launcher._apps_loaded_at = 10**12

        launcher.show()
        _pump(app.root)
        launcher.search_var.set("chrome")
        launcher._on_query_change()
        _pump(app.root)
        assert len(launcher._items) == 1
        assert launcher._items[0]["kind"] == "custom"
        assert launcher._items[0]["target"] == r"D:\Portables\Chrome\chrome.exe"
        launcher.hide()

    def test_parse_launcher_ai_prefixes_and_fallback(self):
        from escriba.assistant.menu import filter_launcher_items, get_system_commands, parse_launcher_ai_query

        actions = [
            {"label": "✉  Redactar correo", "prompt": "Redacta", "section": "Redacción", "mode": "compose"},
            {"label": "✎  Reescribir", "prompt": "Reescribe", "section": "Texto", "mode": "selection"},
        ]
        assert parse_launcher_ai_query("? capital de Islandia")[0]["kind"] == "ai_ask"
        assert parse_launcher_ai_query("ai explica REST")[0]["kind"] == "ai_ask"
        assert parse_launcher_ai_query("cmd buscar archivos grandes")[0]["kind"] == "ai_cmd"
        assert parse_launcher_ai_query("> git status")[0]["kind"] == "ai_cmd"
        assert parse_launcher_ai_query("clip resumir en 3 puntos")[0]["kind"] == "ai_clip"

        tr_auto = parse_launcher_ai_query("tr hola mundo")[0]
        assert tr_auto["kind"] == "ai_tr" and tr_auto["target_lang"] == ""
        tr_fr = parse_launcher_ai_query("tr fr buenos días")[0]
        assert tr_fr["kind"] == "ai_tr" and tr_fr["target_lang"] == "fr" and tr_fr["query"] == "buenos días"

        slash_items = parse_launcher_ai_query("/correo", actions=actions)
        assert len(slash_items) == 1
        assert slash_items[0]["kind"] == "ai_action"
        assert slash_items[0]["name"] == "Redactar correo"

        # Fallback automático cuando no coincide ninguna app y hay IA configurada
        fb = filter_launcher_items(
            self.SAMPLE_APPS, get_system_commands(), "que es un indice b-tree", allow_ai_fallback=True
        )
        assert len(fb) == 1 and fb[0]["kind"] == "ai_ask"

    def test_launcher_inline_ai_and_copy_on_enter(self, app, tmp_path):
        from escriba.assistant.menu import LauncherWindow

        launcher = LauncherWindow(app, cache_path=str(tmp_path / "empty.json"))
        launcher._apps_cache = list(self.SAMPLE_APPS)
        launcher._apps_loaded_at = 10**12

        with (
            patch("escriba.launcher.window.is_ready", return_value=True),
            patch("escriba.launcher.inline_ai.generate_text", return_value=("Reikiavik", "gemini")),
            patch("escriba.launcher.inline_ai.threading.Thread", side_effect=lambda target, daemon=True: MagicMock(start=target)),
        ):
            launcher.show()
            _pump(app.root)
            launcher.search_var.set("? capital de Islandia")
            launcher._on_query_change()
            _pump(app.root)
            assert launcher._items[0]["kind"] == "ai_ask"

            # Primer Enter muestra respuesta inline
            launcher._on_enter()
            _pump(app.root)
            assert launcher._inline_data is not None
            assert launcher._inline_data["text"] == "Reikiavik"
            assert launcher.window is not None

            # Segundo Enter copia y cierra
            with patch.object(launcher, "_copy_text") as mock_copy:
                launcher._on_enter()
            mock_copy.assert_called_once_with("Reikiavik")
            assert launcher.window is None

    def test_launcher_clip_and_shift_enter_open_full_window(self, app, tmp_path):
        from escriba.assistant.menu import LauncherWindow

        launcher = LauncherWindow(app, cache_path=str(tmp_path / "empty.json"))
        launcher._apps_cache = list(self.SAMPLE_APPS)
        launcher._apps_loaded_at = 10**12

        with (
            patch("escriba.launcher.window.is_ready", return_value=True),
            patch.object(launcher, "_read_clipboard", return_value="Texto copiado de prueba"),
            patch("escriba.launcher.window.start_ai_action") as mock_start,
        ):
            launcher.show()
            _pump(app.root)
            launcher.search_var.set("clip resumir")
            launcher._on_query_change()
            _pump(app.root)
            launcher._on_enter()
            mock_start.assert_called_once()
            assert mock_start.call_args[0][1] == "resumir"
            assert mock_start.call_args[0][2] == "Texto copiado de prueba"

        with (
            patch("escriba.launcher.window.is_ready", return_value=True),
            patch("escriba.launcher.window.start_ai_action") as mock_start,
        ):
            launcher.show()
            _pump(app.root)
            launcher.search_var.set("cmd listar archivos")
            launcher._on_query_change()
            _pump(app.root)
            launcher._on_shift_enter()
            mock_start.assert_called_once()
            assert mock_start.call_args[0][2] == "listar archivos"
            assert mock_start.call_args.kwargs.get("strip_markdown") is True

    def test_launcher_web_searches_and_urls(self, app, tmp_path):
        from escriba.assistant.menu import LauncherWindow, parse_launcher_web_query

        assert parse_launcher_web_query("g python asyncio")[0]["url"] == "https://www.google.com/search?q=python+asyncio"
        assert "youtube.com/results" in parse_launcher_web_query("yt lo-fi")[0]["url"]
        assert "github.com/search" in parse_launcher_web_query("gh escriba")[0]["url"]
        assert "wikipedia.org" in parse_launcher_web_query("w alan turing")[0]["url"]
        assert parse_launcher_web_query("github.com/cgarciagl")[0]["url"] == "https://github.com/cgarciagl"
        assert parse_launcher_web_query("localhost:3000")[0]["url"] == "http://localhost:3000"
        assert parse_launcher_web_query("notepad.exe") == []

        launcher = LauncherWindow(app, cache_path=str(tmp_path / "empty.json"))
        launcher._apps_cache = list(self.SAMPLE_APPS)
        launcher._apps_loaded_at = 10**12
        launcher.show()
        _pump(app.root)
        launcher.search_var.set("g python")
        launcher._on_query_change()
        _pump(app.root)
        with patch("escriba.launcher.window.webbrowser.open") as mock_open:
            launcher._on_enter()
        mock_open.assert_called_once_with("https://www.google.com/search?q=python")

    def test_launcher_offline_utilities_and_admin_enter(self, app, tmp_path):
        from escriba.assistant.menu import LauncherWindow, parse_launcher_utility_query

        u = parse_launcher_utility_query("uuid")[0]
        assert u["kind"] == "util" and len(u["value"]) == 36

        p = parse_launcher_utility_query("pass 20")[0]
        assert p["kind"] == "util" and len(p["value"]) == 20

        enc = parse_launcher_utility_query("b64 hola")[0]
        assert enc["value"] == "aG9sYQ=="
        dec = parse_launcher_utility_query("b64d aG9sYQ==")[0]
        assert dec["value"] == "hola"

        ts_now = parse_launcher_utility_query("ts")[0]
        assert ts_now["value"].isdigit()
        ts_conv = parse_launcher_utility_query("ts 1700000000")[0]
        assert len(ts_conv["value"]) == 19  # YYYY-MM-DD HH:MM:SS

        launcher = LauncherWindow(app, cache_path=str(tmp_path / "empty.json"))
        launcher._apps_cache = list(self.SAMPLE_APPS)
        launcher._apps_loaded_at = 10**12
        launcher.show()
        _pump(app.root)
        launcher.search_var.set("chrome")
        launcher._on_query_change()
        _pump(app.root)
        with patch("escriba.launcher.window.launch_app") as mock_launch:
            launcher._on_admin_enter()
        mock_launch.assert_called_once()
        assert mock_launch.call_args.kwargs["as_admin"] is True

    def test_launcher_execute_item_dispatch_table(self, app, tmp_path):
        from escriba.assistant.menu import LauncherWindow

        launcher = LauncherWindow(app, cache_path=str(tmp_path / "empty.json"))
        # Cada tipo apunta a un manejador existente; lo desconocido se lanza como app.
        for kind, handler in LauncherWindow._ITEM_HANDLERS.items():
            assert callable(getattr(launcher, handler, None)), (kind, handler)
            with patch.object(launcher, handler) as mock_handler:
                launcher._execute_item({"kind": kind, "id": "x"}, force_window=True)
            mock_handler.assert_called_once_with({"kind": kind, "id": "x"}, force_window=True, as_admin=False)
        with patch.object(launcher, "_exec_app") as mock_app:
            launcher._execute_item({"kind": "app", "id": "app:x"}, as_admin=True)
        mock_app.assert_called_once_with({"kind": "app", "id": "app:x"}, force_window=False, as_admin=True)

        # `json`: formatea el JSON del portapapeles, o avisa si no es válido
        with (
            patch.object(launcher, "_read_clipboard", return_value='{"b": [1, 2]}'),
            patch.object(launcher, "_copy_text") as mock_copy,
        ):
            launcher._execute_item({"kind": "util_json", "minify": True})
        mock_copy.assert_called_once_with('{"b":[1,2]}')
        with (
            patch.object(launcher, "_read_clipboard", return_value="no es json"),
            patch.object(launcher, "_copy_text") as mock_copy,
            patch.object(app.tooltip, "show") as mock_tip,
        ):
            launcher._execute_item({"kind": "util_json"})
        mock_copy.assert_not_called()
        assert mock_tip.call_args[0][1] == "warning"

        # Calculadora: copia el valor; `cb_empty` no hace nada
        with patch.object(launcher, "_copy_text") as mock_copy:
            launcher._execute_item({"kind": "calc", "value": "42"})
            launcher._execute_item({"kind": "cb_empty"})
        mock_copy.assert_called_once_with("42")

    def test_launcher_extended_offline_utilities(self, app, tmp_path):
        from escriba.assistant.menu import LauncherWindow, parse_launcher_utility_query

        # Unidades (longitud, masa, temperatura, datos)
        assert parse_launcher_utility_query("10 km a m")[0]["value"] == "10000 m"
        assert parse_launcher_utility_query("0 c a f")[0]["value"] == "32 °F"
        assert parse_launcher_utility_query("2048 mb a gb")[0]["value"] == "2 gb"

        # Colores HEX <-> RGB
        c_hex = parse_launcher_utility_query("#ff5c16")[0]
        assert c_hex["value"] == "rgb(255, 92, 22)"
        assert c_hex["icon_fg"] == "#ff5c16"
        c_rgb = parse_launcher_utility_query("rgb(255, 92, 22)")[0]
        assert c_rgb["value"] == "#ff5c16"

        # Hash, URL y zona horaria
        assert len(parse_launcher_utility_query("sha256 hola")[0]["value"]) == 64
        assert len(parse_launcher_utility_query("md5 hola")[0]["value"]) == 32
        assert parse_launcher_utility_query("url hola mundo")[0]["value"] == "hola%20mundo"
        assert parse_launcher_utility_query("urld hola%20mundo")[0]["value"] == "hola mundo"
        tz = parse_launcher_utility_query("hora tokyo")[0]
        assert tz["kind"] == "util" and "Tokio" in tz["subtitle"]

        # JSON pretty-print del portapapeles
        launcher = LauncherWindow(app, cache_path=str(tmp_path / "empty.json"))
        launcher._apps_cache = list(self.SAMPLE_APPS)
        launcher._apps_loaded_at = 10**12
        launcher.show()
        _pump(app.root)
        launcher.search_var.set("json")
        launcher._on_query_change()
        _pump(app.root)
        with (
            patch.object(launcher, "_read_clipboard", return_value='{"a":1,"b":[2,3]}'),
            patch.object(launcher, "_copy_text") as mock_copy,
        ):
            launcher._on_enter()
        mock_copy.assert_called_once_with('{\n  "a": 1,\n  "b": [\n    2,\n    3\n  ]\n}')

    def test_launcher_clipboard_history_and_favorite_folders(self, app, tmp_path):
        from escriba.core.config import ConfigManager
        from escriba.core.history import ClipboardHistory
        from escriba.assistant.menu import LauncherWindow

        cb = ClipboardHistory(max_items=5)
        cb.record("primer texto copiado")
        cb.record("SELECT * FROM usuarios")
        app.clipboard_history = cb
        app.floating_menu = MagicMock()

        repo_dir = tmp_path / "mi_repo"
        repo_dir.mkdir()
        ConfigManager.set("launcher_folders", [
            {"name": "Mi Repo", "path": str(repo_dir), "open_with": "explorer"},
        ])
        ConfigManager.set("launcher_folder_editor", "zed")

        launcher = LauncherWindow(app, cache_path=str(tmp_path / "empty.json"))
        launcher._apps_cache = list(self.SAMPLE_APPS)
        launcher._apps_loaded_at = 10**12
        launcher.show()
        _pump(app.root)

        # Historial de portapapeles `cb` + filtro + Shift+Enter envía a FloatingMenu
        launcher.search_var.set("cb select")
        launcher._on_query_change()
        _pump(app.root)
        assert launcher._items[0]["kind"] == "cb"
        assert launcher._items[0]["value"] == "SELECT * FROM usuarios"
        launcher._on_shift_enter()
        app.floating_menu.show.assert_called_once()
        assert app.floating_menu.show.call_args[0][0] == "SELECT * FROM usuarios"

        # Carpeta favorita: Enter -> explorer, Shift+Enter -> terminal, Ctrl+Shift+Enter -> zed
        launcher.show()
        _pump(app.root)
        launcher.search_var.set("mi repo")
        launcher._on_query_change()
        _pump(app.root)
        assert launcher._items[0]["kind"] == "folder"
        with patch("escriba.launcher.window.open_folder") as mock_open:
            launcher._on_admin_enter()
        mock_open.assert_called_once_with(str(repo_dir), mode="zed", custom_cmd="")







# ─────────────────────────────────────────────────────────────
# Gestor de snippets: cambios sin guardar y nombres repetidos
# ─────────────────────────────────────────────────────────────
def _walk(widget):
    for child in widget.winfo_children():
        yield child
        yield from _walk(child)


def _button(dlg, text):
    return next(w for w in _walk(dlg) if w.winfo_class() == "TButton" and w.cget("text") == text)


def test_snippets_dialog_confirms_overwrite_and_unsaved_close(tk_root):
    from escriba.core.config import tr
    from escriba.launcher.storage import load_snippets, save_snippet
    from escriba.ui.settings_dialogs import open_snippets_dialog

    save_snippet("firma", "Saludos")
    save_snippet("otro", "Texto")
    dlg = open_snippets_dialog(tk_root)
    _pump(tk_root)
    entry = next(w for w in _walk(dlg) if w.winfo_class() == "TEntry")
    text = next(w for w in _walk(dlg) if w.winfo_class() == "Text")
    save_btn = _button(dlg, tr("snippets.save"))

    # Snippet nuevo con el nombre de otro: el primer Guardar solo avisa.
    entry.delete(0, "end")
    entry.insert(0, "firma")
    text.insert("1.0", "Nueva firma")
    save_btn.invoke()
    assert {s["name"]: s["text"] for s in load_snippets()}["firma"] == "Saludos"
    save_btn.invoke()
    assert {s["name"]: s["text"] for s in load_snippets()}["firma"] == "Nueva firma"

    # Cambio sin guardar: el primer Cerrar avisa y el segundo cierra. (Se pulsa el botón y no
    # Esc: en Windows `event_generate` de teclado no llega si la ventana no tiene el foco.)
    text.insert("end", " editada")
    close_btn = _button(dlg, tr("common.close"))
    close_btn.invoke()
    _pump(tk_root)
    assert dlg.winfo_exists()
    close_btn.invoke()
    _pump(tk_root)
    assert not dlg.winfo_exists()
    assert {s["name"]: s["text"] for s in load_snippets()}["firma"] == "Nueva firma"


def test_result_window_from_media_history_cannot_regenerate():
    from escriba.assistant.result import ResultWindow

    win = ResultWindow.__new__(ResultWindow)
    win.prompt = "Extrae el texto"
    win.media_missing = True
    assert win.can_regenerate is False
    win.media_missing = False
    assert win.can_regenerate is True



def test_design_tokens_are_semantic_and_stable():
    from escriba.ui.common import DESIGN_TOKENS, design_token

    assert design_token("color", "accent") == "#ff5c16"
    assert design_token("color", "surface") == "#21252c"
    assert design_token("spacing", "md") == 8
    assert design_token("typography", "body") == 9
    assert design_token("control", "default_height") == 34
    with pytest.raises(TypeError):
        DESIGN_TOKENS["color"]["accent"] = "#000000"


def test_design_token_rejects_unknown_names():
    from escriba.ui.common import design_token

    with pytest.raises(KeyError):
        design_token("color", "not-a-token")


def test_shared_widget_helpers_validate_variants():
    from escriba.ui.common import create_action_button, create_status_label

    with pytest.raises(ValueError, match="Variante de botón"):
        create_action_button(None, "Acción", lambda: None, variant="tertiary")
    with pytest.raises(ValueError, match="Estado de interfaz"):
        create_status_label(None, "Estado", state="unknown")

def test_shared_action_button_variants_are_usable(tk_root):
    from escriba.ui.common import create_action_button

    calls = []
    primary = create_action_button(
        tk_root, "Copiar", lambda: calls.append("copy"), variant="primary"
    )
    secondary = create_action_button(
        tk_root, "Guardar", lambda: calls.append("save"), variant="secondary"
    )

    assert str(primary.cget("takefocus")).lower() in ("1", "true")
    assert str(secondary.cget("takefocus")).lower() in ("1", "true")
    primary.invoke()
    secondary.invoke()
    assert calls == ["copy", "save"]

def test_result_context_message_distinguishes_replace_and_insert(monkeypatch):
    import escriba.assistant.result as result_module

    def fake_tr(key, **kwargs):
        if key == "result.original_app":
            return key
        return key, kwargs.get("app")

    monkeypatch.setattr(result_module, "tr", fake_tr)

    assert result_module.result_context_message("texto original", "Editor") == (
        "result.context_replace", "Editor"
    )
    assert result_module.result_context_message("", "Editor") == (
        "result.context_insert", "Editor"
    )
    assert result_module.result_context_message("", "") == (
        "result.context_insert", "result.original_app"
    )



def test_confirm_replace_selection_is_opt_in_and_only_applies_to_selection(monkeypatch):
    import escriba.assistant.result as result_module

    monkeypatch.setattr(
        result_module.ConfigManager, "get",
        lambda key, default=None: key == "confirm_replace_selection",
    )
    with patch.object(result_module.messagebox, "askyesno", return_value=False) as ask:
        assert result_module._confirm_replace_selection(object(), "texto original") is False
        ask.assert_called_once()
        assert result_module._confirm_replace_selection(object(), "   ") is True
        ask.assert_called_once()

    monkeypatch.setattr(
        result_module.ConfigManager, "get", lambda key, default=None: default
    )
    with patch.object(result_module.messagebox, "askyesno") as ask:
        assert result_module._confirm_replace_selection(object(), "texto original") is True
        ask.assert_not_called()


def test_paste_to_origin_reports_failure_without_changing_clipboard(monkeypatch):
    import escriba.assistant.result as result_module

    app = MagicMock()
    app.schedule.side_effect = lambda callback, *args: callback(*args)
    monkeypatch.setattr(result_module.pyperclip, "paste", lambda: "clipboard previo")
    copied = []
    monkeypatch.setattr(result_module.pyperclip, "copy", copied.append)
    monkeypatch.setattr(result_module, "clipboard_has_non_text", lambda: False)
    monkeypatch.setattr(result_module, "activate_window", lambda hwnd: False)

    assert result_module._paste_to_origin(app, 123, "resultado") is False
    assert copied == ["clipboard previo"]
    args, _ = app.tooltip.show.call_args
    assert args[1] == "danger"
    assert "no se pegó" in args[0].lower()


def test_paste_to_origin_still_pastes_when_focus_cannot_be_verified(monkeypatch):
    import escriba.assistant.result as result_module

    app = MagicMock()
    app.schedule.side_effect = lambda callback, *args: callback(*args)
    monkeypatch.setattr(result_module.pyperclip, "paste", lambda: "clipboard previo")
    copied = []
    monkeypatch.setattr(result_module.pyperclip, "copy", copied.append)
    monkeypatch.setattr(result_module, "clipboard_has_non_text", lambda: False)
    # None = la plataforma no tiene herramienta para cambiar el foco (Linux sin xdotool).
    monkeypatch.setattr(result_module, "activate_window", lambda hwnd: None)
    pasted = []
    monkeypatch.setattr(result_module, "send_paste", lambda: pasted.append(True))
    monkeypatch.setattr(result_module.time, "sleep", lambda seconds: None)

    assert result_module._paste_to_origin(app, 123, "resultado") is True
    assert pasted == [True]
    assert copied == ["resultado", "clipboard previo"]


def test_paste_to_origin_reports_success_and_restores_clipboard(monkeypatch):
    import escriba.assistant.result as result_module

    app = MagicMock()
    app.schedule.side_effect = lambda callback, *args: callback(*args)
    monkeypatch.setattr(result_module.pyperclip, "paste", lambda: "clipboard previo")
    copied = []
    monkeypatch.setattr(result_module.pyperclip, "copy", copied.append)
    monkeypatch.setattr(result_module, "clipboard_has_non_text", lambda: False)
    monkeypatch.setattr(result_module, "activate_window", lambda hwnd: True)
    monkeypatch.setattr(result_module, "send_paste", lambda: None)
    monkeypatch.setattr(result_module.time, "sleep", lambda seconds: None)

    assert result_module._paste_to_origin(app, 123, "resultado") is True
    assert copied == ["resultado", "clipboard previo"]


def test_capture_editor_palette_supports_keyboard_and_modified_state(app, tk_root):
    from PIL import Image

    from escriba.capture.editor import ImageEditorWindow

    editor = ImageEditorWindow(app)
    editor.show(Image.new("RGBA", (160, 100), (255, 255, 255, 255)))
    editor.window.geometry("850x540")
    _pump(tk_root)

    palette = editor._tool_panel_canvas
    bounds = palette.bbox("all")
    assert bounds is not None
    assert bounds[3] > palette.winfo_height()
    assert editor._tool_panel_scrollbar.winfo_ismapped()
    palette.yview_moveto(0.0)

    row = editor._tool_buttons["select"]["row"]
    assert str(row.cget("takefocus")).lower() in ("1", "true")
    editor._tool_buttons["select"]["text_lbl"].event_generate("<Button-1>")
    _pump(tk_root)
    assert str(editor.window.focus_get()) == str(row)
    row.focus_force()
    _pump(tk_root)
    row.event_generate("<Return>")
    _pump(tk_root)
    assert editor._tool == "select"

    colors = list(editor._color_buttons)
    color_control = editor._color_buttons[colors[1]]
    assert str(color_control.cget("takefocus")).lower() in ("1", "true")
    color_control.focus_force()
    _pump(tk_root)
    color_control.event_generate("<space>")
    _pump(tk_root)
    assert editor._color == colors[1]

    # Un clic en una propiedad debe mover el foco al control pulsado:
    # la siguiente activación de teclado no debe quedarse en el control previo.
    mouse_color = colors[0] if editor._color != colors[0] else colors[2]
    mouse_color_control = editor._color_buttons[mouse_color]
    mouse_color_control.event_generate("<Button-1>")
    _pump(tk_root)
    assert editor._color == mouse_color
    assert str(editor.window.focus_get()) == str(mouse_color_control)

    stroke_control = editor._stroke_buttons[next(iter(editor._stroke_buttons))]["widget"]
    stroke_control.event_generate("<Button-1>")
    _pump(tk_root)
    assert str(editor.window.focus_get()) == str(stroke_control)

    zoom_controls = editor._zoom_controls
    assert len(zoom_controls) == 4
    for control in zoom_controls:
        assert str(control.cget("takefocus")).lower() in ("1", "true")
        assert control.bind("<Return>")
        assert control.bind("<space>")
    zoom_before = editor._zoom
    zoom_controls[1].event_generate("<Button-1>")
    _pump(tk_root)
    assert str(editor.window.focus_get()) == str(zoom_controls[1])
    zoom_controls[2].focus_force()
    _pump(tk_root)
    zoom_controls[2].event_generate("<space>")
    _pump(tk_root)
    assert editor._zoom > zoom_before
    zoom_controls[0].focus_force()
    _pump(tk_root)
    zoom_controls[0].event_generate("<Return>")
    _pump(tk_root)
    assert editor._zoom == pytest.approx(zoom_before)

    editor._dirty = True
    editor._refresh_canvas()
    assert "Modificado" in editor._status_var.get()

    editor._dirty = False
    editor._close()
    _pump(tk_root)

def test_capture_editor_keyboard_focus_scrolls_tool_into_view(app, tk_root):
    from PIL import Image

    from escriba.capture.editor import ImageEditorWindow

    editor = ImageEditorWindow(app)
    editor.show(Image.new("RGBA", (160, 100), (255, 255, 255, 255)))
    editor.window.geometry("820x540")
    _pump(tk_root)

    canvas = editor._tool_panel_canvas
    assert canvas.yview()[1] < 1.0
    last_tool = next(reversed(editor._tool_buttons.values()))["row"]
    last_tool.focus_force()
    _pump(tk_root)

    canvas_top = canvas.winfo_rooty()
    canvas_bottom = canvas_top + canvas.winfo_height()
    row_top = last_tool.winfo_rooty()
    row_bottom = row_top + last_tool.winfo_height()
    assert row_top >= canvas_top
    assert row_bottom <= canvas_bottom

    editor._close()
    _pump(tk_root)


def test_capture_editor_controls_have_bilingual_contextual_tooltips(app, tk_root):
    from PIL import Image

    from escriba.capture.editor import ImageEditorWindow
    from escriba.core.config import tr

    editor = ImageEditorWindow(app)
    editor.show(Image.new("RGBA", (160, 100), (255, 255, 255, 255)))
    _pump(tk_root)

    tool = editor._tool_buttons["select"]["row"]
    assert tool._escriba_tooltip_text.startswith(tr("editor.tool_select"))
    assert tool.bind("<Enter>")

    color = editor._color_buttons[next(iter(editor._color_buttons))]
    assert "COLOR" in color._escriba_tooltip_text
    assert color.bind("<Enter>")

    stroke = editor._stroke_buttons[next(iter(editor._stroke_buttons))]["widget"]
    assert tr("editor.width_label") in stroke._escriba_tooltip_text
    assert stroke.bind("<Enter>")

    undo = editor._history_buttons["undo"]["frame"]
    assert undo._escriba_tooltip_text == tr("editor.btn_undo")
    assert undo.bind("<Enter>")

    editor._close()
    _pump(tk_root)

def test_capture_editor_property_bar_uses_two_accessible_rows(app, tk_root):
    from PIL import Image

    from escriba.capture.editor import ImageEditorWindow

    editor = ImageEditorWindow(app)
    editor.show(Image.new("RGBA", (160, 100), (255, 255, 255, 255)))
    editor.window.geometry("820x540")
    _pump(tk_root)

    color_row = editor._prop_color_row
    options_row = editor._prop_options_row
    assert color_row.winfo_ismapped()
    assert options_row.winfo_ismapped()
    assert color_row.winfo_rooty() + color_row.winfo_height() <= options_row.winfo_rooty()

    for control in (*editor._color_buttons.values(), editor._custom_color_btn):
        assert control.winfo_ismapped()
        assert str(control.cget("takefocus")).lower() in ("1", "true")
    for item in editor._stroke_buttons.values():
        control = item["widget"]
        assert control.winfo_ismapped()
        assert str(control.cget("takefocus")).lower() in ("1", "true")

    editor._close()
    _pump(tk_root)

def test_capture_editor_discard_confirmation_protects_close_and_new_capture(app, tk_root):
    from unittest.mock import patch

    from PIL import Image

    from escriba.capture.editor import ImageEditorWindow

    editor = ImageEditorWindow(app)
    editor.show(Image.new("RGBA", (120, 80), (255, 255, 255, 255)))
    editor._dirty = True

    with patch("escriba.capture.editor.messagebox.askyesno", return_value=False) as ask:
        assert editor._confirm_discard(replace=True) is False
        ask.assert_called_once()
        assert ask.call_args.args[1]
        ask.reset_mock()

        window = editor.window
        editor._close()
        assert editor.window is window
        assert window.winfo_exists()
        ask.assert_called_once()

        ask.reset_mock()
        with patch.object(window, "withdraw") as withdraw:
            editor._capture_new()
            withdraw.assert_not_called()
        ask.assert_called_once()

    with patch("escriba.capture.editor.messagebox.askyesno", return_value=True) as ask:
        assert editor._confirm_discard() is True
        ask.assert_called_once()

    editor._dirty = False
    with patch("escriba.capture.editor.messagebox.askyesno") as ask:
        assert editor._confirm_discard() is True
        ask.assert_not_called()

    editor._close()
    _pump(tk_root)

def test_capture_editor_top_bar_groups_actions_by_workflow(app, tk_root):
    from PIL import Image

    from escriba.capture.editor import ImageEditorWindow
    from escriba.core.config import tr

    editor = ImageEditorWindow(app)
    editor.show(Image.new("RGBA", (120, 80), (255, 255, 255, 255)))
    _pump(tk_root)

    assert set(editor._top_groups) == {"input", "history", "output"}
    assert editor._top_groups["input"]["label"].cget("text") == tr("editor.group_input")
    assert editor._top_groups["history"]["label"].cget("text") == tr("editor.group_history")
    assert editor._top_groups["output"]["label"].cget("text") == tr("editor.group_output")
    for group in editor._top_groups.values():
        assert group["frame"].winfo_ismapped()
        assert group["label"].winfo_ismapped()
    assert set(editor._history_buttons) == {"undo", "redo", "clear"}
    for item in editor._history_buttons.values():
        assert str(item["frame"].cget("takefocus")).lower() in ("0", "false")

    editor._undo_stack.append((None, [], 1))
    editor._update_history_buttons()
    assert str(editor._history_buttons["undo"]["frame"].cget("takefocus")).lower() in ("1", "true")
    assert str(editor._history_buttons["redo"]["frame"].cget("takefocus")).lower() in ("0", "false")

    undo = editor._history_buttons["undo"]
    undo["lbl"].event_generate("<Button-1>")
    _pump(tk_root)
    assert str(editor.window.focus_get()) == str(undo["frame"])

    # Deshacer a un estado sin id guardado deja el documento modificado: sin este
    # parche, _close() abriría un askyesno modal real y la prueba se quedaría colgada.
    assert editor._dirty is True
    with patch("escriba.capture.editor.messagebox.askyesno", return_value=True) as ask:
        editor._close()
        ask.assert_called_once()
    _pump(tk_root)


def test_capture_editor_tool_shortcuts_do_not_override_font_combobox(app, tk_root):
    from types import SimpleNamespace
    from PIL import Image

    from escriba.capture.editor import ImageEditorWindow

    editor = ImageEditorWindow(app)
    editor.show(Image.new("RGBA", (160, 100), (255, 255, 255, 255)))
    _pump(tk_root)

    editor._select_tool("select")
    assert editor._font_combo.winfo_class() == "TCombobox"
    editor._on_tool_key(
        SimpleNamespace(state=0, widget=editor._font_combo),
        "pen",
    )
    assert editor._tool == "select"

    editor._close()
    _pump(tk_root)


def test_capture_editor_input_and_output_actions_are_keyboard_focusable(app, tk_root):
    from PIL import Image

    from escriba.capture.editor import ImageEditorWindow

    editor = ImageEditorWindow(app)
    editor.show(Image.new("RGBA", (160, 100), (255, 255, 255, 255)))
    _pump(tk_root)

    for key in ("open", "paste", "capture"):
        frame = editor._top_groups["input"]["actions"].winfo_children()
        action = next(
            child for child in frame
            if child.winfo_class() == "Frame" and child.cget("takefocus")
        )
        assert action.winfo_ismapped()
        assert str(action.cget("takefocus")).lower() in ("1", "true")
        frame.remove(action)

    assert set(editor._output_buttons) == {"copy", "save"}
    for button in editor._output_buttons.values():
        assert button.winfo_ismapped()
        assert str(button.cget("takefocus")).lower() in ("1", "true")

    editor._close()
    _pump(tk_root)


class TestIncompleteResponse:
    """Una respuesta cortada por el modelo no debe sustituir el original sin avisar."""

    def _run(self, app, result, auto_replace, streaming=False):
        from escriba.assistant import result as mod
        from escriba.core.config import ConfigManager

        ConfigManager.set("streaming", streaming)
        real_window = mod.ResultWindow
        session = mod._ResultSession(app, "p", "texto original", 123, "≡  Resumir", auto_replace=auto_replace)

        def fake_generate(*args, on_chunk=None, **kwargs):
            if on_chunk:
                on_chunk(str(result))
            return result, "gemini"

        with patch.object(mod, "generate_text", side_effect=fake_generate), \
             patch.object(mod, "get_foreground_app_name", return_value="word"), \
             patch.object(mod, "_paste_to_origin") as paste, \
             patch.object(mod, "ResultWindow") as window_cls:
            opened = []

            def open_window(*args, **kwargs):
                opened.append(real_window(*args, **kwargs))
                return opened[-1]

            window_cls.side_effect = open_window
            mod.run_ai_action(app, session)
            _pump(app.root)
        return paste, opened

    def test_auto_replace_opens_window_instead_of_pasting(self, app):
        from escriba.assistant.ai_clients import IncompleteText

        paste, opened = self._run(app, IncompleteText("a medias"), auto_replace=True)
        paste.assert_not_called()
        assert opened[0].incomplete and opened[0]._incomplete_lbl.winfo_manager() == "pack"
        assert app.history.entries()[0].incomplete is True
        opened[0].window.destroy()

    def test_auto_replace_still_pastes_complete_responses(self, app):
        paste, opened = self._run(app, "completa", auto_replace=True)
        paste.assert_called_once()
        assert opened == []

    def test_streaming_window_shows_notice_at_the_end(self, app):
        from escriba.assistant.ai_clients import IncompleteText

        _paste, opened = self._run(app, IncompleteText("a medias"), auto_replace=False, streaming=True)
        assert len(opened) == 1
        assert opened[0]._incomplete_lbl.winfo_manager() == "pack"
        opened[0].window.destroy()

    @pytest.mark.parametrize("answer", [True, False])
    def test_replace_asks_first(self, app, answer):
        from escriba.assistant import result as mod

        rw = mod.ResultWindow(app, "a medias", 1, prompt="p", selected_text="original", incomplete=True)
        with patch.object(mod.messagebox, "askyesno", return_value=answer) as ask, \
             patch.object(mod, "_paste_to_origin", return_value=True), \
             patch.object(mod.threading, "Thread") as thread:
            rw._replace()
        ask.assert_called_once()
        assert thread.called is answer
        rw.window.destroy()

    def test_history_navigation_toggles_notice(self, app):
        from escriba.assistant.result import ResultWindow

        app.history.add("l", "p", "t", "cortada", "gemini", incomplete=True)
        app.history.add("l", "p", "t", "completa", "gemini")
        rw = ResultWindow(app, "completa", None, prompt="p", selected_text="t")
        assert rw._incomplete_lbl.winfo_manager() == ""
        rw._step_history(1)
        assert rw._incomplete_lbl.winfo_manager() == "pack"
        rw._step_history(-1)
        assert rw._incomplete_lbl.winfo_manager() == ""
        rw.window.destroy()


def test_copy_diagnostic_excludes_secrets(app, monkeypatch):
    from escriba.core.config import ConfigManager
    from escriba.ui import settings_general
    from escriba.ui.settings import ConfigWindow

    monkeypatch.setattr("escriba.ui.settings_general.StartupManager.is_enabled", lambda: False)
    ConfigManager.set("api_key", "AIzaSecreta")
    ConfigManager.set("openai_base_url", "https://empresa-privada.example/v1")
    cw = ConfigWindow(app)
    cw.show()
    with patch.object(settings_general.pyperclip, "copy") as copy:
        cw._copy_diagnostic()
    report = copy.call_args.args[0]
    assert "AIzaSecreta" not in report and "empresa-privada" not in report
    assert "remote" in report and "configured=True" in report
    assert "Diagnóstico copiado" in cw.status_var.get()
    cw._close()


@pytest.fixture
def editor(app, tmp_path, monkeypatch):
    """Editor de acciones abierto sobre un actions.json temporal con dos secciones."""
    from escriba.assistant import actions as mod
    from escriba.ui.settings_actions import ActionsEditorWindow

    monkeypatch.setattr(mod, "ACTIONS_FILE", str(tmp_path / "actions.json"))
    mod.save_actions([
        {"label": "✎  Uno", "prompt": "prompt uno", "section": "A"},
        {"label": "◉  Dos", "prompt": "prompt dos", "section": "A"},
        {"label": "≡  Tres", "prompt": "prompt tres", "section": "B", "model": "m1"},
    ])
    ed = ActionsEditorWindow(app, on_saved=MagicMock())
    ed.show()
    _pump(app.root)
    yield ed
    if ed.alive():
        ed._destroy()


class TestActionsEditor:
    ASK = "escriba.ui.settings_actions.messagebox.askyesnocancel"

    def _saved(self):
        from escriba.assistant.actions import load_actions

        return load_actions()[0]

    def test_browsing_actions_is_not_a_change(self, editor):
        for idx in (1, 2, 0):
            editor._commit()
            editor._select(idx)
        assert not editor.has_changes()
        with patch(self.ASK) as ask:
            assert editor.close() is True
        ask.assert_not_called()

    @pytest.mark.parametrize("answer, closed, saved", [
        (None, False, "prompt uno"), (False, True, "prompt uno"), (True, True, "prompt nuevo"),
    ])
    def test_close_asks_when_there_are_changes(self, editor, answer, closed, saved):
        editor._prompt.delete("1.0", "end")
        editor._prompt.insert("1.0", "prompt nuevo")
        with patch(self.ASK, return_value=answer) as ask:
            assert editor.close() is closed
        ask.assert_called_once()
        assert editor.alive() is not closed
        assert self._saved()[0]["prompt"] == saved

    def test_edits_survive_switching_actions(self, editor):
        editor._temp_var.set("0,4")
        editor._listbox.selection_clear(0, "end")
        editor._listbox.selection_set(editor._rows.index(2))
        editor._on_select()
        assert editor._label_var.get() == "≡  Tres"
        assert editor._advanced_open  # usa un modelo propio
        assert editor.save() is True
        assert self._saved()[0]["temperature"] == 0.4
        assert self._saved()[2]["model"] == "m1"
        editor.on_saved.assert_called_once()

    def test_section_headers_are_skipped(self, editor):
        assert editor._rows == [None, 0, 1, None, 2]
        editor._select(1)
        editor._listbox.selection_clear(0, "end")
        editor._listbox.selection_set(3)
        editor._on_select()
        assert editor._idx == 2
        editor._listbox.selection_clear(0, "end")
        editor._listbox.selection_set(0)
        editor._on_select()
        assert editor._idx == 2  # sobre la primera sección no hay nada a lo que saltar

    def test_search_keeps_the_right_action(self, editor):
        editor._search_var.set("tres")
        assert editor._rows == [None, 2]
        editor._listbox.selection_set(1)
        editor._on_select()
        editor._label_var.set("≡  Tercera")
        editor.save()
        assert [a["label"] for a in self._saved()] == ["✎  Uno", "◉  Dos", "≡  Tercera"]

    def test_invalid_value_keeps_window_open_with_warning(self, editor):
        editor._temp_var.set("mucho")
        assert editor.save() is False
        assert editor.alive() and editor._status_lbl["text"].startswith("⚠️")

    def test_prompt_grows_with_the_window(self, editor):
        editor.window.deiconify()
        editor.window.geometry("900x540")
        _pump(editor.app.root)
        window, prompt = editor.window.winfo_height(), editor._prompt.winfo_height()
        editor.window.geometry("900x660")
        _pump(editor.app.root)
        # El sistema puede limitar el alto a la pantalla: se compara con lo que creció de verdad.
        grown = editor.window.winfo_height() - window
        assert grown > 40
        assert editor._prompt.winfo_height() - prompt >= grown - 5

    def test_prompt_stays_usable_in_a_short_window(self, editor):
        editor.window.deiconify()
        editor.window.geometry("900x530")
        _pump(editor.app.root)
        editor._show_test_output("respuesta")
        editor._toggle_advanced()
        _pump(editor.app.root)
        assert editor._prompt.winfo_height() >= 60
        editor._show_test_output("otra")
        _pump(editor.app.root)
        assert not editor._advanced_open and editor._prompt.winfo_height() >= 60

    def _run_test(self, editor, **generate):
        with patch("escriba.ui.settings_actions.generate_text", **generate) as gen, \
             patch("escriba.ui.settings_actions.threading.Thread",
                   side_effect=lambda target, daemon=True: MagicMock(start=target)):
            editor._run_test()
        return gen, editor._test_out.get("1.0", "end").strip()

    def test_try_uses_unsaved_prompt_and_does_not_save(self, editor):
        editor._prompt.delete("1.0", "end")
        editor._prompt.insert("1.0", "sin guardar")
        editor._model_var.set("otro-modelo")
        editor._sample_var.set("hola")
        gen, out = self._run_test(editor, return_value=("respuesta", "gemini"))
        assert gen.call_args.args == ("sin guardar", "hola")
        assert gen.call_args.kwargs["model"] == "otro-modelo"
        assert out == "respuesta"
        assert self._saved()[0]["prompt"] == "prompt uno"
        assert editor.app.history.entries() == []

    def test_try_reports_incomplete_errors_and_missing_text(self, editor):
        from escriba.assistant.ai_clients import IncompleteText
        from escriba.core.config import tr

        _gen, out = self._run_test(editor, return_value=(IncompleteText("a medias"), "gemini"))
        assert out.startswith(tr("result.incomplete_notice")) and out.endswith("a medias")
        _gen, out = self._run_test(editor, side_effect=RuntimeError("sin red"))
        assert out == "sin red" and editor._test_cancel is None
        editor._sample_var.set("")
        gen, out = self._run_test(editor)
        gen.assert_not_called()
        assert out == tr("actions_editor.test_no_text")

    def test_stopped_try_ignores_late_answer(self, editor):
        tasks = []
        with patch("escriba.ui.settings_actions.generate_text", return_value=("tarde", "gemini")), \
             patch("escriba.ui.settings_actions.threading.Thread",
                   side_effect=lambda target, daemon=True: MagicMock(start=lambda: tasks.append(target))):
            editor._toggle_test()
            editor._toggle_test()
            tasks[0]()
        assert editor._test_out.get("1.0", "end").strip() == ""

    def test_settings_stay_open_if_user_keeps_editing(self, app, tmp_path, monkeypatch):
        from escriba.assistant import actions as mod
        from escriba.ui.settings import ConfigWindow

        monkeypatch.setattr(mod, "ACTIONS_FILE", str(tmp_path / "actions.json"))
        monkeypatch.setattr("escriba.ui.settings_general.StartupManager.is_enabled", lambda: False)
        cw = ConfigWindow(app)
        cw.show()
        cw._open_actions_editor()
        cw._actions_editor._label_var.set("✎  Editada")
        with patch(self.ASK, return_value=None):
            cw._close()
        assert cw._alive() and cw._actions_editor.alive()
        with patch(self.ASK, return_value=True):
            cw._close()
        assert not cw._alive()
        assert mod.load_actions()[0][0]["label"] == "✎  Editada"


def test_move_action_within_and_across_sections():
    from escriba.ui.settings_actions import move_action

    def build():
        return [{"label": x, "section": s} for x, s in (("a", "1"), ("b", "2"), ("c", "1"))]

    actions = build()
    assert move_action(actions, 0, 1) == 1  # cambia de sitio con "c", su vecina en el menú
    assert [a["label"] for a in actions] == ["c", "a", "b"]
    actions = build()
    assert move_action(actions, 1, -1) == 0  # en el borde sube la sección entera
    assert [a["label"] for a in actions] == ["b", "a", "c"]
    actions = build()
    assert move_action(actions, 0, -1) == 0
    assert [a["label"] for a in actions] == ["a", "b", "c"]


class TestWordDiff:
    @staticmethod
    def _diff(a, b):
        from escriba.assistant.result import word_diff

        segments = word_diff(a, b)
        assert "".join(t for k, t in segments if k != "del") == b
        assert "".join(t for k, t in segments if k != "add") == a
        return segments

    def test_marks_only_the_changed_words(self):
        assert self._diff("Hola mundo cruel, hoy llueve", "Hola mundo bonito, hoy llueve") == [
            ("same", "Hola mundo "), ("del", "cruel"), ("add", "bonito"), ("same", ", hoy llueve"),
        ]
        assert self._diff("igual", "igual") == [("same", "igual")]
        assert self._diff("a las 10, creo", "a las 10:00, creo")[1:3] == [("del", "10"), ("add", "10:00")]
        assert self._diff("uno dos", "uno, dos") == [("same", "uno"), ("add", ","), ("same", " dos")]

    def test_joins_neighbours_and_rewritten_text(self):
        segments = self._diff("la reunión será el martes por la tarde", "la reunión fue un martes por la tarde")
        assert [t for k, t in segments if k == "del"] == ["será el"]
        assert self._diff("nada que ver aquí", "texto completamente distinto") == [
            ("del", "nada que ver aquí"), ("add", "texto completamente distinto"),
        ]

    def test_line_breaks_and_long_texts(self):
        self._diff("a\nb\n\nc", "a\nb c\n")
        self._diff("", "x\ny")
        words = [f"palabra{i % 700} de la" for i in range(4000)]
        changed = [w.upper() if i % 50 == 0 else w for i, w in enumerate(words)]
        import time

        start = time.monotonic()
        self._diff(" ".join(words), " ".join(changed))
        assert time.monotonic() - start < 5


class TestResultLayout:
    @pytest.mark.parametrize("lang", ["es", "en"])
    def test_bottom_row_fits(self, app, lang):
        from escriba.core.config import ConfigManager

        ConfigManager.set("language", lang)
        win = _make_result(app, result="texto")
        win.window.deiconify()
        _pump(app.root)
        left_end = win._more_btn.winfo_x() + win._more_btn.winfo_width()
        assert left_end <= win._copy_btn.winfo_x()
        assert win._copy_btn.winfo_width() >= win._copy_btn.winfo_reqwidth()
        win.window.destroy()

    def test_more_menu_and_refine_hint(self, app):
        from escriba.core.config import tr

        win = _make_result(app, result="texto")
        menu = win._build_more_menu()
        labels = [menu.entrycget(i, "label") for i in range(menu.index("end") + 1) if menu.type(i) != "separator"]
        assert labels == [tr("result.chain"), tr("result.toggle_original"), tr("result.close")]
        assert win._refine_hint.winfo_manager() == "place"
        win._refine_var.set("más breve")
        assert win._refine_hint.winfo_manager() == ""
        win.window.destroy()


def test_launcher_key_hints_match_the_result():
    from escriba.launcher import window as mod

    assert "copiar" in mod.launcher_key_hints({"kind": "calc"})
    assert "Shift+Enter copiar" in mod.launcher_key_hints({"kind": "snippet"}) or mod.IS_MAC
    assert mod.launcher_key_hints(None) == "Esc cerrar"
    with patch.object(mod, "IS_WINDOWS", True):
        assert "administrador" in mod.launcher_key_hints({"kind": "app"})
        assert "administrador" not in mod.launcher_key_hints({"kind": "uwp"})
    # Todo tipo con manejador propio tiene sus teclas: si se añade uno, hay que decidirlas aquí.
    asks = {"ai_ask", "ai_cmd", "ai_tr", "ai_def", "ai_syn"}
    assert set(mod.LauncherWindow._ITEM_HANDLERS) == asks | set(mod._KEY_HINTS)
