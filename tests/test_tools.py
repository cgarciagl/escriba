"""Pruebas de las herramientas nuevas: adjuntos de IA, transformaciones locales, snippets,
notas, historial y consultas del lanzador, lectura de páginas web, cuentagotas y dictado."""

import os
from datetime import datetime
from unittest.mock import MagicMock, patch

import pytest
from PIL import Image

from escriba.assistant.ai_clients import (
    GeminiClient,
    OpenAICompatibleClient,
    generate_text,
    image_attachment,
    make_attachment,
)
from escriba.assistant.transforms import (
    TRANSFORM_IDS,
    apply_transform,
    local_actions,
    text_stats,
)
from escriba.core.config import ConfigManager, tr
from escriba.core.history import History
from escriba.launcher.queries import parse_launcher_ai_query, parse_launcher_tools_query
from escriba.launcher.search import filter_launcher_items, get_system_commands, launcher_empty_suggestions
from escriba.launcher.storage import (
    append_note,
    delete_snippet,
    load_snippets,
    notes_path,
    save_snippet,
)
from escriba.launcher.web import html_to_text


# ─────────────────────────────────────────────────────────────
# Adjuntos (imagen / audio) en los clientes de IA
# ─────────────────────────────────────────────────────────────
class TestAttachments:
    def test_make_attachment_encodes_base64(self):
        att = make_attachment(b"hola", "audio/wav")
        assert att == {"mime": "audio/wav", "data": "aG9sYQ=="}

    def test_image_attachment_is_png_and_downscaled(self):
        img = Image.new("RGB", (5000, 100), (255, 0, 0))
        att = image_attachment(img, max_side=1000)
        assert att["mime"] == "image/png"
        import base64
        import io

        decoded = Image.open(io.BytesIO(base64.b64decode(att["data"])))
        assert max(decoded.size) == 1000

    def test_gemini_payload_puts_media_in_first_user_message(self):
        att = {"mime": "image/png", "data": "AAAA"}
        payload = GeminiClient.build_payload("sys", "pregunta", attachments=[att])
        parts = payload["contents"][0]["parts"]
        assert parts[0] == {"inline_data": {"mime_type": "image/png", "data": "AAAA"}}
        assert parts[-1] == {"text": "pregunta"}

    def test_gemini_payload_media_stays_on_first_turn_with_history(self):
        att = {"mime": "image/png", "data": "AAAA"}
        payload = GeminiClient.build_payload(
            "sys", "ajuste", history=[("primera", "respuesta")], attachments=[att],
        )
        first, _model, last = payload["contents"]
        assert "inline_data" in first["parts"][0]
        assert last["parts"] == [{"text": "ajuste"}]

    def test_openai_payload_image_and_audio_parts(self):
        atts = [{"mime": "image/png", "data": "IMG"}, {"mime": "audio/wav", "data": "AUD"}]
        payload = OpenAICompatibleClient.build_payload("m", "sys", "texto", stream=False, attachments=atts)
        content = payload["messages"][-1]["content"]
        assert content[0] == {"type": "image_url", "image_url": {"url": "data:image/png;base64,IMG"}}
        assert content[1] == {"type": "input_audio", "input_audio": {"data": "AUD", "format": "wav"}}
        assert content[2] == {"type": "text", "text": "texto"}

    def test_openai_payload_without_attachments_keeps_plain_string(self):
        payload = OpenAICompatibleClient.build_payload("m", "sys", "texto", stream=False)
        assert payload["messages"][-1]["content"] == "texto"

    def test_generate_text_forwards_attachments(self, monkeypatch):
        ConfigManager.set("provider", "gemini")
        fake = MagicMock(return_value="ok")
        monkeypatch.setattr(GeminiClient, "generate", fake)
        att = {"mime": "image/png", "data": "X"}
        generate_text("p", "t", attachments=[att])
        assert fake.call_args.kwargs["attachments"] == [att]

    def test_audio_skips_openai_models_without_audio_input(self, monkeypatch):
        ConfigManager.set("provider", "openai")
        ConfigManager.set("openai_model", "gpt-4o-mini")
        ConfigManager.set("fallback_enabled", True)
        gem = MagicMock(return_value="transcripción")
        alt = MagicMock(return_value="no")
        monkeypatch.setattr(GeminiClient, "generate", gem)
        monkeypatch.setattr(GeminiClient, "is_configured", classmethod(lambda cls: True))
        monkeypatch.setattr(OpenAICompatibleClient, "generate", alt)
        result, provider = generate_text("p", "t", attachments=[{"mime": "audio/wav", "data": "A"}])
        assert (result, provider) == ("transcripción", "gemini")
        alt.assert_not_called()

    def test_audio_without_capable_provider_explains(self, monkeypatch):
        ConfigManager.set("provider", "openai")
        ConfigManager.set("openai_model", "llama3")
        ConfigManager.set("fallback_enabled", False)
        alt = MagicMock(return_value="no")
        monkeypatch.setattr(OpenAICompatibleClient, "generate", alt)
        with pytest.raises(ValueError):
            generate_text("p", "t", attachments=[{"mime": "audio/wav", "data": "A"}])
        alt.assert_not_called()

    def test_audio_capable_openai_models(self):
        assert OpenAICompatibleClient.supports_audio("gpt-4o-audio-preview")
        assert OpenAICompatibleClient.supports_audio("gemini-2.5-flash")
        assert not OpenAICompatibleClient.supports_audio("gpt-4o-mini")

    def test_image_rejected_by_openai_model_gets_clear_message(self, monkeypatch):
        ConfigManager.set("provider", "openai")
        ConfigManager.set("openai_model", "llama3")
        ConfigManager.set("fallback_enabled", False)
        monkeypatch.setattr(
            OpenAICompatibleClient, "generate",
            MagicMock(side_effect=RuntimeError("Alt HTTP 400: image_url not supported")),
        )
        with pytest.raises(ValueError, match="llama3"):
            generate_text("p", "t", attachments=[{"mime": "image/png", "data": "X"}])

    def test_generate_text_omits_attachments_when_empty(self, monkeypatch):
        ConfigManager.set("provider", "gemini")
        fake = MagicMock(return_value="ok")
        monkeypatch.setattr(GeminiClient, "generate", fake)
        generate_text("p", "t")
        assert "attachments" not in fake.call_args.kwargs


# ─────────────────────────────────────────────────────────────
# Transformaciones locales
# ─────────────────────────────────────────────────────────────
class TestTransforms:
    @pytest.mark.parametrize("tid,text,expected", [
        ("upper", "hola Mundo", "HOLA MUNDO"),
        ("lower", "HOLA", "hola"),
        ("title", "el niño's día", "El Niño's Día"),
        ("sentence", "HOLA. ¿QUÉ TAL? bien", "Hola. ¿Qué tal? Bien"),
        ("snake", "Nombre de Usuario", "nombre_de_usuario"),
        ("snake", "userNameId", "user_name_id"),
        ("camel", "nombre de usuario", "nombreDeUsuario"),
        ("pascal", "nombre_de_usuario", "NombreDeUsuario"),
        ("kebab", "Hola Mundo", "hola-mundo"),
        ("slug", "¡Árbol de Navidad!", "arbol-de-navidad"),
        ("accents", "canción", "cancion"),
        ("join", "uno\ndos\n\ntres", "uno dos tres"),
        ("spaces", "  a   b \n\n\n c ", "a b\n\nc"),
        ("sort", "pera\nÁrbol\nmanzana", "Árbol\nmanzana\npera"),
        ("unique", "a\nb\na\nc", "a\nb\nc"),
        ("reverse", "1\n2\n3", "3\n2\n1"),
    ])
    def test_apply_transform(self, tid, text, expected):
        assert apply_transform(tid, text) == expected

    @pytest.mark.parametrize("tid,text,expected", [
        ("snake", "Łódź Straße żółw", "łódź_straße_żółw"),
        ("camel", "привет мир", "приветМир"),
        ("kebab", "Ωμέγα Άλφα", "ωμέγα-άλφα"),
        ("slug", "Œuvre — Łódź café", "oeuvre-lodz-cafe"),
        ("snake", "HTTPServer parseURL", "httpserver_parse_url"),
        ("snake", "a÷b", "a_b"),
    ])
    def test_case_conversion_keeps_any_alphabet(self, tid, text, expected):
        assert apply_transform(tid, text) == expected

    @pytest.mark.parametrize("tid,text,expected", [
        ("unique", "pera\r\nmanzana\r\npera", "pera\r\nmanzana"),
        ("sort", "pera\r\nmanzana\r\npera", "manzana\r\npera\r\npera"),
        ("reverse", "a\r\nb\r\nc", "c\r\nb\r\na"),
        ("sort", "b\na\nc\n", "a\nb\nc\n"),
        ("reverse", "1\n2\n", "2\n1\n"),
        ("unique", "x\r\nx\r\n", "x\r\n"),
        ("upper", "a\r\nb\r\n", "A\r\nB\r\n"),
    ])
    def test_line_transforms_keep_line_endings(self, tid, text, expected):
        assert apply_transform(tid, text) == expected

    def test_stats_ignore_windows_line_endings(self):
        assert text_stats("ab\r\ncd")["chars"] == 5

    def test_multiline_case_conversion_is_per_line(self):
        assert apply_transform("snake", "Hola Mundo\nOtra Línea") == "hola_mundo\notra_línea"

    def test_stats(self):
        st = text_stats("uno dos\ntres")
        assert st["words"] == 3 and st["lines"] == 2 and st["chars_no_spaces"] == 10
        assert text_stats("")["words"] == 0

    def test_unknown_or_stats_raise(self):
        with pytest.raises(KeyError):
            apply_transform("stats", "x")
        with pytest.raises(KeyError):
            apply_transform("nope", "x")

    def test_local_actions_cover_every_transform(self):
        acts = local_actions()
        assert [a["local"] for a in acts] == list(TRANSFORM_IDS)
        assert all("  " in a["label"] and a["section"] for a in acts)

    def test_menu_shows_local_transforms_only_when_filtering_a_selection(self):
        from escriba.assistant.menu import build_items

        local = local_actions()
        assert all(not i["action"].get("local") for i in build_items([], "", True, local=local))
        upper = build_items([], "mayus", True, local=local)
        assert any(i["kind"] == "action" and i["action"].get("local") == "upper" for i in upper)
        assert not any(
            i["kind"] == "action" and i["action"].get("local")
            for i in build_items([], "mayus", False, local=local)
        )


# ─────────────────────────────────────────────────────────────
# Snippets y notas
# ─────────────────────────────────────────────────────────────
class TestSnippetsAndNotes:
    def test_save_load_replace_delete(self):
        assert save_snippet(";Firma", "Saludos,\nCarlos")
        assert save_snippet("dir", "Calle 1")
        assert save_snippet("FIRMA", "Atentamente")  # reemplaza sin distinguir mayúsculas
        names = [s["name"] for s in load_snippets()]
        assert names == ["dir", "FIRMA"]
        assert delete_snippet("firma")
        assert not delete_snippet("firma")
        assert [s["name"] for s in load_snippets()] == ["dir"]

    def test_save_rejects_empty(self):
        assert not save_snippet("", "x")
        assert not save_snippet("a", "")

    def test_load_ignores_invalid_entries(self):
        ConfigManager.set("snippets", [{"name": "ok", "text": "t"}, {"name": ""}, "x", {"name": "OK", "text": "dup"}])
        assert load_snippets() == [{"name": "ok", "text": "t"}]

    def test_append_note(self, tmp_path):
        path = str(tmp_path / "sub" / "notas.md")
        ts = datetime(2026, 12, 4, 10, 30).timestamp()
        append_note("primera", path=path, now=ts)
        append_note("línea 1\nlínea 2", path=path, now=ts)
        content = open(path, encoding="utf-8").read()
        assert content == (
            "- **2026-12-04 10:30** — primera\n"
            "- **2026-12-04 10:30** — línea 1\n  línea 2\n"
        )
        with pytest.raises(ValueError):
            append_note("   ", path=path)

    def test_notes_path_custom(self, tmp_path):
        ConfigManager.set("notes_file", str(tmp_path / "mis.md"))
        assert notes_path() == str(tmp_path / "mis.md")


# ─────────────────────────────────────────────────────────────
# Consultas nuevas del lanzador
# ─────────────────────────────────────────────────────────────
class TestLauncherTools:
    def test_help_catalog_is_available_in_both_languages_and_filterable(self):
        all_items = parse_launcher_tools_query("help")
        assert len(all_items) >= 10
        assert all(item["kind"] == "help" for item in all_items)
        assert any(item["name"] == "cmd / >" for item in all_items)
        assert [item["name"] for item in parse_launcher_tools_query("ayuda cmd")] == ["cmd / >"]
        assert parse_launcher_tools_query("help inexistente") == []

    def test_snippet_listing_and_filter(self):
        snips = [{"name": "firma", "text": "Saludos"}, {"name": "dir", "text": "Calle firme"}]
        all_items = parse_launcher_tools_query(";", snippets=snips)
        assert [i["name"] for i in all_items] == ["firma", "dir"]
        assert all(i["kind"] == "snippet" for i in all_items)
        filtered = parse_launcher_tools_query(";fir", snippets=snips)
        assert [i["name"] for i in filtered] == ["firma", "dir"]  # prefijo primero
        assert parse_launcher_tools_query(";zzz", snippets=snips)[0]["kind"] == "noop"

    def test_snippet_new(self):
        item = parse_launcher_tools_query(";+saludo")[0]
        assert item["kind"] == "snippet_new" and item["snippet_name"] == "saludo"
        assert parse_launcher_tools_query(";+")[0]["kind"] == "noop"

    def test_note(self):
        item = parse_launcher_tools_query("note comprar pan")[0]
        assert item["kind"] == "note" and item["value"] == "comprar pan"
        assert parse_launcher_tools_query("note") == []

    def test_history_search(self):
        hist = History()
        hist.add("✎  Reescribir", "p", "orig", "Texto sobre gatos", "gemini")
        hist.add("≡  Resumir", "p", "orig", "Resumen de perros", "gemini")
        items = parse_launcher_tools_query("hist", history=hist)
        assert len(items) == 2 and items[0]["kind"] == "history"
        only = parse_launcher_tools_query("hist gatos", history=hist)
        assert len(only) == 1 and "gatos" in only[0]["name"]
        assert parse_launcher_tools_query("hist zzz", history=hist)[0]["kind"] == "noop"

    def test_history_prefix_does_not_hijack_app_names(self):
        assert parse_launcher_tools_query("historia") == []

    @pytest.mark.parametrize("query,kind,body", [
        ("def efímero", "ai_def", "efímero"),
        ("define serendipity", "ai_def", "serendipity"),
        ("syn rápido", "ai_syn", "rápido"),
        ("sin feliz", "ai_syn", "feliz"),
    ])
    def test_dictionary_queries(self, query, kind, body):
        item = parse_launcher_ai_query(query)[0]
        assert item["kind"] == kind and item["query"] == body and item["inline"]

    def test_sin_with_number_is_left_to_calculator(self):
        assert parse_launcher_ai_query("sin (30)") == []
        assert parse_launcher_ai_query("sin 30") == []

    def test_summarize_url(self):
        item = parse_launcher_ai_query("sum example.com/articulo")[0]
        assert item["kind"] == "ai_sum" and item["url"] == "https://example.com/articulo"
        assert parse_launcher_ai_query("sum https://a.org")[0]["url"] == "https://a.org"
        assert parse_launcher_ai_query("sum no es url") == []

    def test_build_ai_request_for_dictionary(self):
        from escriba.launcher.inline_ai import build_ai_request

        prompt, text, label, kwargs = build_ai_request({"kind": "ai_syn", "query": "rápido"})
        assert "sinónimos" in prompt.lower() and text == "rápido" and kwargs["apply_language"]

    def test_filter_launcher_routes_tools_first(self):
        items = filter_launcher_items([], get_system_commands(), ";", snippets=[{"name": "a", "text": "b"}])
        assert items[0]["kind"] == "snippet"

    def test_launcher_result_presentation_covers_supported_result_types(self):
        from escriba.launcher.search import launcher_result_presentation

        expected_badges = {
            "app": "launcher.badge_app",
            "custom": "launcher.badge_custom",
            "system": "launcher.badge_system",
            "calc": "launcher.badge_calc",
            "util": "launcher.badge_util",
            "util_json": "launcher.badge_util",
            "web": "launcher.badge_web",
            "folder": "launcher.badge_folder",
            "cb": "launcher.badge_cb",
            "cb_empty": "launcher.badge_cb",
            "snippet": "launcher.badge_snippet",
            "snippet_new": "launcher.badge_snippet",
            "note": "launcher.badge_note",
            "history": "launcher.badge_history",
            "help": "launcher.badge_help",
            "ai_ask": "launcher.badge_ai",
            "ai_cmd": "launcher.badge_cmd",
            "ai_clip": "launcher.badge_ai",
            "ai_tr": "launcher.badge_tr",
            "ai_action": "launcher.badge_action",
            "ai_def": "launcher.badge_ai",
            "ai_syn": "launcher.badge_ai",
            "ai_sum": "launcher.badge_ai",
        }
        for kind, translation_key in expected_badges.items():
            assert launcher_result_presentation(kind)["badge"] == tr(translation_key)

        assert launcher_result_presentation("unknown") == launcher_result_presentation("app")
        assert launcher_result_presentation("calc")["monospace"] is True
        assert launcher_result_presentation("system")["emphasized"] is True
        assert launcher_result_presentation("system")["accent"] is True
        assert launcher_result_presentation("app")["accent"] is False


    def test_empty_state_suggestions_follow_query_context(self):
        assert launcher_empty_suggestions("cmd") == [
            tr("launcher.example.cmd_files"), tr("launcher.example.cmd_archive")
        ]
        assert launcher_empty_suggestions("tr") == [
            tr("launcher.example.translate_en"), tr("launcher.example.translate_fr")
        ]
        assert launcher_empty_suggestions("hist gatos") == [
            tr("launcher.example.history"), tr("launcher.example.help")
        ]
        assert launcher_empty_suggestions("aplicacion inexistente") == [
            tr("launcher.example.help"), tr("launcher.example.ask"),
            tr("launcher.example.cmd_files"), tr("launcher.example.translate_en")
        ]

    def test_extra_system_commands_hidden_from_default_list_but_searchable(self):
        cmds = get_system_commands()
        default = filter_launcher_items([], cmds, "")
        assert not any(i.get("extra") for i in default)
        found = filter_launcher_items([], cmds, "cuentagotas")
        assert found and found[0]["command_id"] == "color_picker"
        assert filter_launcher_items([], cmds, "dictar")[0]["command_id"] == "dictate"


# ─────────────────────────────────────────────────────────────
# Lectura de páginas web
# ─────────────────────────────────────────────────────────────
class TestWebText:
    def test_html_to_text_skips_noise(self):
        html = (
            "<html><head><title> Mi  página </title><style>.x{}</style></head><body>"
            "<nav>Menú</nav><h1>Título</h1><p>Hola&nbsp;mundo.</p>"
            "<script>alert(1)</script><ul><li>uno</li><li>dos</li></ul><footer>pie</footer>"
            "</body></html>"
        )
        title, text = html_to_text(html)
        assert title == "Mi página"
        assert "Hola mundo." in text and "• uno" in text and "• dos" in text
        for noise in ("Menú", "alert", "pie", ".x{}"):
            assert noise not in text

    def test_fetch_page_text_truncates(self, monkeypatch):
        from escriba.launcher import web

        resp = MagicMock()
        resp.__enter__.return_value = resp
        resp.headers = {"Content-Type": "text/html; charset=utf-8"}
        resp.encoding = "utf-8"
        resp.iter_content.return_value = [("<p>" + "palabra " * 20000 + "</p>").encode()]
        monkeypatch.setattr(web.requests, "get", MagicMock(return_value=resp))
        _title, text = web.fetch_page_text("https://example.com")
        assert len(text) <= web.MAX_TEXT_CHARS + 2 and text.endswith("…")

    @staticmethod
    def _streamed_response(body: bytes, ctype: str):
        """Respuesta en modo stream: tocar `content`/`apparent_encoding` tras leerla falla."""
        resp = MagicMock()
        resp.__enter__.return_value = resp
        resp.headers = {"Content-Type": ctype}
        resp.encoding = "ISO-8859-1"  # lo que Requests supone para text/* sin charset
        resp.iter_content.return_value = [body]
        type(resp).apparent_encoding = property(
            lambda self: (_ for _ in ()).throw(RuntimeError("content already consumed"))
        )
        return resp

    @pytest.mark.parametrize("body,ctype", [
        ("<html><title>Café</title><p>Año</p></html>".encode(), "text/html"),
        ('<html><meta charset="windows-1252"><p>Año</p></html>'.encode("cp1252"), "text/html"),
        ("Año nuevo".encode(), "text/plain"),
        ("Año nuevo".encode("cp1252"), ""),
    ])
    def test_fetch_page_text_without_charset_header(self, monkeypatch, body, ctype):
        from escriba.launcher import web

        monkeypatch.setattr(
            web.requests, "get", MagicMock(return_value=self._streamed_response(body, ctype)),
        )
        _title, text = web.fetch_page_text("https://example.com")
        assert "Año" in text

    def test_detect_encoding_tolerates_cut_utf8_char(self):
        from escriba.launcher.web import detect_encoding

        assert detect_encoding("añoñ".encode()[:-1]) == "utf-8"
        assert detect_encoding(b"\xef\xbb\xbfhola") == "utf-8-sig"


# ─────────────────────────────────────────────────────────────
# Cuentagotas y dictado (lógica pura)
# ─────────────────────────────────────────────────────────────
class TestPickerAndDictation:
    def test_pixel_color_and_hex(self):
        pytest.importorskip("tkinter")
        from escriba.capture.tools import magnify, pixel_color, rgb_to_hex

        img = Image.new("RGB", (10, 10), (1, 2, 3))
        img.putpixel((4, 5), (255, 128, 0))
        assert rgb_to_hex(pixel_color(img, 4, 5)) == "#FF8000"
        assert pixel_color(img, 99, -5) == (1, 2, 3)  # coordenadas recortadas
        lens = magnify(img, 4, 5, radius=2, zoom=4)
        assert lens.size == (20, 20)

    def test_display_scale(self):
        pytest.importorskip("tkinter")
        from escriba.capture.tools import display_scale

        assert display_scale((2880, 1800), (1440, 900)) == 2.0
        assert display_scale((1920, 1080), (1920, 1080)) == 1.0
        assert display_scale((1920, 1080), (0, 0)) == 1.0

    def test_color_picker_is_not_opened_twice(self):
        pytest.importorskip("tkinter")
        from escriba.app_modules import CaptureModule

        app = MagicMock()
        app._color_picker = None
        module = CaptureModule(app)
        with patch.object(module, "is_enabled", return_value=True):
            module.start_color_picker()
            first = app._color_picker
            assert first.is_active()  # pendiente de abrirse: un segundo atajo no crea otra capa
            module.start_color_picker()
        assert app._color_picker is first
        assert app.root.after.call_count == 1

    def test_color_picker_with_capture_disabled_explains(self):
        pytest.importorskip("tkinter")
        from escriba.app_modules import CaptureModule

        app = MagicMock()
        module = CaptureModule(app)
        with patch.object(module, "is_enabled", return_value=False):
            module.start_color_picker()
        app.tooltip.show.assert_called_once()
        app.root.after.assert_not_called()

    def test_unix_recorder_command_preference(self, monkeypatch):
        from escriba.plataforma import audio

        monkeypatch.setattr(audio.shutil, "which", lambda name: f"/usr/bin/{name}" if name in ("pw-record", "parecord") else None)
        cmd = audio._unix_command("/tmp/x.wav", is_mac=False)
        assert cmd[0] == "pw-record" and cmd[-1] == "/tmp/x.wav"
        monkeypatch.setattr(audio.shutil, "which", lambda name: None)
        assert audio._unix_command("/tmp/x.wav", is_mac=True) is None

    def test_recorder_without_tools_raises(self, monkeypatch):
        from escriba.plataforma import audio

        monkeypatch.setattr(audio, "_unix_command", lambda path, is_mac: None)
        rec = audio.AudioRecorder()
        rec._is_windows = False
        with pytest.raises(audio.AudioUnavailableError):
            rec.start()
        assert not rec.recording and not rec._path

    def test_recorder_stop_returns_bytes_and_cleans_up(self, monkeypatch, tmp_path):
        from escriba.plataforma import audio

        def fake_cmd(path, is_mac):
            return ["fake", path]

        class FakeProc:
            def __init__(self, cmd, **kw):
                self.path = cmd[-1]

            def poll(self):
                return None

            def send_signal(self, sig):
                with open(self.path, "wb") as f:
                    f.write(b"RIFFdata")

            def wait(self, timeout=None):
                return 0

        monkeypatch.setattr(audio, "_unix_command", fake_cmd)
        monkeypatch.setattr(audio.subprocess, "Popen", FakeProc)
        monkeypatch.setattr(audio.time, "sleep", lambda s: None)
        rec = audio.AudioRecorder()
        rec._is_windows = False
        rec.start()
        path = rec._path
        assert rec.recording
        assert rec.stop() == b"RIFFdata"
        assert not os.path.exists(path)

    def test_recorder_stderr_goes_to_file_not_pipe(self, monkeypatch):
        from escriba.plataforma import audio

        seen = {}

        class FakeProc:
            def __init__(self, cmd, **kw):
                seen.update(kw)

            def poll(self):
                return None

            def kill(self):
                pass

            def wait(self, timeout=None):
                return 0

        monkeypatch.setattr(audio, "_unix_command", lambda path, is_mac: ["fake", path])
        monkeypatch.setattr(audio.subprocess, "Popen", FakeProc)
        monkeypatch.setattr(audio.time, "sleep", lambda s: None)
        rec = audio.AudioRecorder()
        rec._is_windows = False
        rec.start()
        assert seen["stderr"] is not audio.subprocess.PIPE and hasattr(seen["stderr"], "write")
        rec.cancel()
        assert rec._stderr is None and not rec._path

    def test_recorder_reports_stderr_when_tool_exits(self, monkeypatch):
        from escriba.plataforma import audio

        class FakeProc:
            def __init__(self, cmd, stderr=None, **kw):
                stderr.write(b"no such device")

            def poll(self):
                return 1

        monkeypatch.setattr(audio, "_unix_command", lambda path, is_mac: ["fake", path])
        monkeypatch.setattr(audio.subprocess, "Popen", FakeProc)
        monkeypatch.setattr(audio.time, "sleep", lambda s: None)
        rec = audio.AudioRecorder()
        rec._is_windows = False
        with pytest.raises(audio.AudioUnavailableError, match="no such device"):
            rec.start()
        assert not rec._path

    def test_windows_mci_failure_removes_temp_file(self, monkeypatch):
        from escriba.plataforma import audio

        rec = audio.AudioRecorder()
        rec._is_windows = True
        paths = []

        def fake_mci(command):
            paths.append(rec._path)
            if command.startswith("open"):
                raise audio.AudioUnavailableError("no device")

        monkeypatch.setattr(rec, "_mci", fake_mci)
        with pytest.raises(audio.AudioUnavailableError):
            rec.start()
        assert paths and paths[0] and not os.path.exists(paths[0]) and not rec._path

    def test_format_elapsed(self):
        pytest.importorskip("tkinter")
        from escriba.assistant.dictation import format_elapsed

        assert format_elapsed(0) == "0:00" and format_elapsed(75.9) == "1:15"


@patch("escriba.assistant.result.generate_text")
def test_run_ai_action_passes_attachments(mock_gen):
    pytest.importorskip("tkinter")
    from escriba.assistant.result import _ResultSession, run_ai_action

    mock_gen.return_value = ("hola", "gemini")
    app = MagicMock()
    att = {"mime": "image/png", "data": "X"}
    session = _ResultSession(app, "p", "t", None, "lbl", attachments=[att])
    run_ai_action(app, session)
    assert mock_gen.call_args.kwargs["attachments"] == [att]


@patch("escriba.assistant.result.generate_text")
def test_history_marks_entries_with_attachments(mock_gen, tmp_path):
    pytest.importorskip("tkinter")
    from escriba.assistant.result import _ResultSession, run_ai_action

    mock_gen.return_value = ("texto de la imagen", "gemini")
    app = MagicMock()
    app.history = History(storage_path=str(tmp_path / "history.json"))
    session = _ResultSession(app, "p", "t", None, "OCR", attachments=[{"mime": "image/png", "data": "X"}])
    run_ai_action(app, session)
    assert app.history.entries()[0].media is True
    reloaded = History(storage_path=str(tmp_path / "history.json"))
    assert reloaded.entries()[0].media is True


@patch("escriba.assistant.result.generate_text")
def test_empty_result_is_not_pasted_nor_saved(mock_gen):
    pytest.importorskip("tkinter")
    from escriba.assistant.result import _ResultSession, run_ai_action

    mock_gen.return_value = ("  \n", "gemini")
    app = MagicMock()
    app.schedule.side_effect = lambda fn, *a: fn(*a)
    session = _ResultSession(app, "p", "t", 42, "lbl", auto_replace=True, empty_message="sin voz")
    with patch("escriba.assistant.result._paste_to_origin") as paste:
        run_ai_action(app, session)
    paste.assert_not_called()
    app.history.add.assert_not_called()
    assert app.tooltip.show.call_args.args[0] == "sin voz"


def test_dictation_finish_sends_audio_and_pastes_to_origin():
    pytest.importorskip("tkinter")
    from escriba.assistant import dictation

    app = MagicMock()
    win = dictation.DictationWindow(app)
    rec = MagicMock()
    rec.stop.return_value = b"RIFF" + b"\0" * 4000
    win.recorder = rec
    win._prev_hwnd = 42
    with patch.object(dictation, "start_ai_action") as start:
        win.finish()
    kwargs = start.call_args.kwargs
    assert start.call_args.args[3] == 42 and kwargs["auto_replace"] is True
    assert kwargs["attachments"][0]["mime"] == "audio/wav"
    assert kwargs["apply_language"] is False
    assert kwargs["empty_message"]


def test_dictation_too_short_does_not_call_ai():
    pytest.importorskip("tkinter")
    from escriba.assistant import dictation

    app = MagicMock()
    win = dictation.DictationWindow(app)
    win.recorder = MagicMock(stop=MagicMock(return_value=b"RIFF"))
    with patch.object(dictation, "start_ai_action") as start:
        win.finish()
    start.assert_not_called()
    app.tooltip.show.assert_called_once()


# ─────────────────────────────────────────────────────────────
# Atajos opcionales del cuentagotas y del dictado
# ─────────────────────────────────────────────────────────────
class TestToolHotkeys:
    def test_resolve_tool_hotkeys_skips_conflicts(self):
        pytest.importorskip("tkinter")
        from escriba.ui.settings_modules import resolve_tool_hotkeys

        assert resolve_tool_hotkeys(["Ctrl+Alt+E"], " Ctrl+Alt+C ", "Ctrl+Alt+D")[:2] == ("Ctrl+Alt+C", "Ctrl+Alt+D")
        picker, dictate, note = resolve_tool_hotkeys(["ctrl+alt+c"], "Ctrl+Alt+C", "Ctrl+Alt+D")
        assert picker == "" and dictate == "Ctrl+Alt+D" and note
        picker, dictate, note = resolve_tool_hotkeys([], "Ctrl+Alt+X", "ctrl+alt+x")
        assert picker == "Ctrl+Alt+X" and dictate == "" and note

    def test_picker_ignored_for_conflicts_when_capture_disabled(self):
        pytest.importorskip("tkinter")
        from escriba.ui.settings_modules import resolve_tool_hotkeys

        picker, dictate, _ = resolve_tool_hotkeys([], "Ctrl+Alt+X", "Ctrl+Alt+X", picker_enabled=False)
        assert dictate == "Ctrl+Alt+X"

    def test_modules_start_tool_hotkeys_from_config(self):
        from escriba.app_modules import CaptureModule, TextAssistantModule

        app = MagicMock()
        TextAssistantModule(app).start_hotkeys({"hotkey": "Ctrl+Alt+E", "dictate_hotkey": " Ctrl+Alt+D "})
        app.dictate_hotkey.start.assert_called_once_with("Ctrl+Alt+D")
        CaptureModule(app).start_hotkeys({"picker_hotkey": "Ctrl+Alt+C", "module_capture_enabled": True})
        app.picker_hotkey.start.assert_called_once_with("Ctrl+Alt+C")

    def test_tool_hotkeys_disabled_by_default_and_by_override(self):
        from escriba.app_modules import CaptureModule, TextAssistantModule

        app = MagicMock()
        TextAssistantModule(app).start_hotkeys({"hotkey": "Ctrl+Alt+E"})
        app.dictate_hotkey.start.assert_not_called()
        CaptureModule(app).start_hotkeys({"picker_hotkey": "Ctrl+Alt+C"}, picker_override="")
        app.picker_hotkey.start.assert_not_called()
        CaptureModule(app).start_hotkeys({"picker_hotkey": "Ctrl+Alt+C", "module_capture_enabled": False})
        app.picker_hotkey.start.assert_not_called()

    def test_dictate_hotkey_toggles_recording(self, monkeypatch):
        from escriba import app_modules
        from escriba.app_modules import TextAssistantModule

        fake_app_mod = MagicMock()
        fake_app_mod.get_foreground_window.return_value = 77
        monkeypatch.setattr(app_modules, "_escriba", lambda: fake_app_mod)
        app = MagicMock()
        app.dictation = None
        TextAssistantModule(app).on_dictate_hotkey()
        app.schedule.assert_called_once_with(app.start_dictation, 77)

        app.schedule.reset_mock()
        app.dictation = MagicMock()
        app.dictation.recorder.recording = True
        TextAssistantModule(app).on_dictate_hotkey()
        app.schedule.assert_called_once_with(app.dictation.finish)

    def test_picker_hotkey_schedules_picker(self):
        from escriba.app_modules import CaptureModule

        app = MagicMock()
        ConfigManager.set("module_capture_enabled", True)
        CaptureModule(app).on_picker_hotkey()
        app.schedule.assert_called_once_with(app.start_color_picker)
