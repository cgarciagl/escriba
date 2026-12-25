import json
import threading
from unittest.mock import MagicMock, patch

import pytest
import requests

from escriba.core.constants import GEMINI_DEFAULT_MODEL, GEMINI_FALLBACK_MODELS
from escriba.assistant.ai_clients import (
    CancelledByUser,
    GeminiClient,
    OpenAICompatibleClient,
    generate_text,
    is_ready,
    is_retryable_error,
    needs_configuration,
    provider_order,
)


class TestGeminiClient:
    def test_generate_success(self):
        with (
            patch("escriba.assistant.ai_clients.ConfigManager.get_api_key", return_value="fake_gemini_key"),
            patch("escriba.assistant.ai_clients.ConfigManager.get", return_value="gemini-3.5-flash-lite"),
            patch("escriba.assistant.ai_clients.requests.post") as mock_post,
        ):
            mock_response = MagicMock()
            mock_response.json.return_value = {
                "candidates": [
                    {
                        "content": {
                            "parts": [{"text": "  Texto generado por Gemini  "}]
                        }
                    }
                ]
            }
            mock_response.raise_for_status.return_value = None
            mock_post.return_value = mock_response

            result = GeminiClient.generate("traduce", "hello")

            assert result == "Texto generado por Gemini"
            mock_post.assert_called_once()
            args, kwargs = mock_post.call_args
            assert "gemini-3.5-flash-lite" in args[0]
            assert kwargs["headers"]["x-goog-api-key"] == "fake_gemini_key"
            # Las instrucciones viajan como system instruction, separadas del texto
            assert kwargs["json"]["systemInstruction"]["parts"][0]["text"] == "traduce"
            assert kwargs["json"]["contents"][0]["parts"][0]["text"] == "hello"

    def test_generate_no_api_key(self):
        with patch("escriba.assistant.ai_clients.ConfigManager.get_api_key", return_value=""):
            with pytest.raises(ValueError, match="API Key de Google Gemini no configurada"):
                GeminiClient.generate("prompt", "text")

    def test_generate_empty_candidates(self):
        with (
            patch("escriba.assistant.ai_clients.ConfigManager.get_api_key", return_value="key"),
            patch("escriba.assistant.ai_clients.requests.post") as mock_post,
        ):
            mock_response = MagicMock()
            mock_response.json.return_value = {"candidates": []}
            mock_response.raise_for_status.return_value = None
            mock_post.return_value = mock_response

            with pytest.raises(RuntimeError, match="no contiene contenido válido"):
                GeminiClient.generate("prompt", "text")

    def test_generate_empty_text_part(self):
        with (
            patch("escriba.assistant.ai_clients.ConfigManager.get_api_key", return_value="key"),
            patch("escriba.assistant.ai_clients.requests.post") as mock_post,
        ):
            mock_response = MagicMock()
            mock_response.json.return_value = {
                "candidates": [{"content": {"parts": []}}]
            }
            mock_response.raise_for_status.return_value = None
            mock_post.return_value = mock_response

            with pytest.raises(RuntimeError, match="vino vacía"):
                GeminiClient.generate("prompt", "text")

    def test_generate_http_error_with_json_message(self):
        with (
            patch("escriba.assistant.ai_clients.ConfigManager.get_api_key", return_value="bad_key"),
            patch("escriba.assistant.ai_clients.requests.post") as mock_post,
        ):
            response = requests.Response()
            response.status_code = 400
            response.json = MagicMock(return_value={"error": {"message": "API key not valid"}})
            exc = requests.exceptions.HTTPError(response=response)
            mock_post.side_effect = exc

            with pytest.raises(RuntimeError, match="Gemini HTTP 400: API key not valid"):
                GeminiClient.generate("prompt", "text")

    def test_generate_retry_on_429_then_succeed(self):
        with (
            patch("escriba.assistant.ai_clients.ConfigManager.get_api_key", return_value="key"),
            patch("escriba.assistant.ai_clients.time.sleep") as mock_sleep,
            patch("escriba.assistant.ai_clients.requests.post") as mock_post,
        ):
            resp_429 = requests.Response()
            resp_429.status_code = 429
            resp_429.json = MagicMock(return_value={"error": {"message": "Resource has been exhausted"}})
            err_429 = requests.exceptions.HTTPError(response=resp_429)

            resp_ok = MagicMock()
            resp_ok.raise_for_status.return_value = None
            resp_ok.json.return_value = {
                "candidates": [{"content": {"parts": [{"text": "Respuesta tras reintento"}]}}]
            }

            mock_post.side_effect = [err_429, resp_ok]
            retry_callback = MagicMock()

            result = GeminiClient.generate("prompt", "text", max_retries=3, initial_delay=0.1, on_retry=retry_callback)

            assert result == "Respuesta tras reintento"
            assert mock_post.call_count == 2
            mock_sleep.assert_called_once()
            retry_callback.assert_called_once()
            assert retry_callback.call_args[0][0] == 1  # attempt 1
            assert retry_callback.call_args[0][1] == 3  # max retries

    def test_generate_retry_on_503_overloaded_then_succeed(self):
        with (
            patch("escriba.assistant.ai_clients.ConfigManager.get_api_key", return_value="key"),
            patch("escriba.assistant.ai_clients.time.sleep"),
            patch("escriba.assistant.ai_clients.requests.post") as mock_post,
        ):
            resp_503 = requests.Response()
            resp_503.status_code = 503
            resp_503.json = MagicMock(return_value={"error": {"message": "The model is overloaded. Please try again later."}})
            err_503 = requests.exceptions.HTTPError(response=resp_503)

            resp_ok = MagicMock()
            resp_ok.raise_for_status.return_value = None
            resp_ok.json.return_value = {
                "candidates": [{"content": {"parts": [{"text": "Éxito al tercer intento"}]}}]
            }

            mock_post.side_effect = [err_503, err_503, resp_ok]

            result = GeminiClient.generate("prompt", "text", max_retries=3, initial_delay=0.1)
            assert result == "Éxito al tercer intento"
            assert mock_post.call_count == 3

    def test_generate_retry_exhausted_on_429(self):
        with (
            patch("escriba.assistant.ai_clients.ConfigManager.get_api_key", return_value="key"),
            patch("escriba.assistant.ai_clients.time.sleep"),
            patch("escriba.assistant.ai_clients.requests.post") as mock_post,
        ):
            resp_429 = requests.Response()
            resp_429.status_code = 429
            resp_429.json = MagicMock(return_value={"error": {"message": "Resource has been exhausted"}})
            err_429 = requests.exceptions.HTTPError(response=resp_429)
            mock_post.side_effect = err_429

            with pytest.raises(RuntimeError, match="ocupado o con límite de uso excedido.*Reintentos agotados"):
                GeminiClient.generate("prompt", "text", max_retries=2, initial_delay=0.01)

            assert mock_post.call_count == 2

    def test_generate_retry_on_text_overloaded_message(self):
        with (
            patch("escriba.assistant.ai_clients.ConfigManager.get_api_key", return_value="key"),
            patch("escriba.assistant.ai_clients.time.sleep"),
            patch("escriba.assistant.ai_clients.requests.post") as mock_post,
        ):
            resp_busy = MagicMock()
            resp_busy.raise_for_status.return_value = None
            resp_busy.json.return_value = {
                "candidates": [{"content": {"parts": [{"text": "El modelo está ocupado en este momento por mucho uso"}]}}]
            }

            resp_ok = MagicMock()
            resp_ok.raise_for_status.return_value = None
            resp_ok.json.return_value = {
                "candidates": [{"content": {"parts": [{"text": "Texto generado correctamente"}]}}]
            }

            mock_post.side_effect = [resp_busy, resp_ok]

            result = GeminiClient.generate("prompt", "text", max_retries=2, initial_delay=0.01)
            assert result == "Texto generado correctamente"
            assert mock_post.call_count == 2

    def test_generate_connection_error_exhausted(self):
        with (
            patch("escriba.assistant.ai_clients.ConfigManager.get_api_key", return_value="key"),
            patch("escriba.assistant.ai_clients.time.sleep"),
            patch(
                "escriba.assistant.ai_clients.requests.post",
                side_effect=requests.exceptions.ConnectionError,
            ) as mock_post,
        ):
            with pytest.raises(RuntimeError, match="Error de red"):
                GeminiClient.generate("prompt", "text", max_retries=2, initial_delay=0.01)
            assert mock_post.call_count == 2

    def test_fetch_available_models_success(self):
        with patch("escriba.assistant.ai_clients.requests.get") as mock_get:
            mock_response = MagicMock()
            mock_response.json.return_value = {
                "models": [
                    {
                        "name": "models/gemini-2.5-flash",
                        "supportedGenerationMethods": ["generateContent"],
                    },
                    {
                        "name": "models/gemini-3.5-flash-lite",
                        "supportedGenerationMethods": ["generateContent"],
                    },
                    {
                        "name": "models/gemini-3.1-flash-tts-preview",
                        "supportedGenerationMethods": ["generateContent"],
                    },
                    {
                        "name": "models/embedding-001",
                        "supportedGenerationMethods": ["embedContent"],
                    },
                ]
            }
            mock_response.raise_for_status.return_value = None
            mock_get.return_value = mock_response

            models = GeminiClient.fetch_available_models("test_key")

            # gemini-3.5-flash-lite must be first, tts excluded, embedding excluded
            assert models[0] == GEMINI_DEFAULT_MODEL
            assert "gemini-2.5-flash" in models
            assert "gemini-3.1-flash-tts-preview" not in models
            assert "embedding-001" not in models

    def test_fetch_available_models_does_not_insert_unavailable_default(self):
        with patch("escriba.assistant.ai_clients.requests.get") as mock_get:
            mock_response = MagicMock()
            mock_response.json.return_value = {
                "models": [
                    {"name": "models/gemini-2.5-flash", "supportedGenerationMethods": ["generateContent"]},
                    {"name": "models/gemini-2.5-pro", "supportedGenerationMethods": ["generateContent"]},
                ]
            }
            mock_response.raise_for_status.return_value = None
            mock_get.return_value = mock_response

            assert GeminiClient.fetch_available_models("test_key") == [
                "gemini-2.5-flash", "gemini-2.5-pro"
            ]

    def test_fetch_available_models_empty_api_response_returns_empty(self):
        with patch("escriba.assistant.ai_clients.requests.get") as mock_get:
            mock_response = MagicMock()
            mock_response.json.return_value = {"models": []}
            mock_response.raise_for_status.return_value = None
            mock_get.return_value = mock_response

            assert GeminiClient.fetch_available_models("test_key") == []

    def test_fetch_available_models_no_key_returns_fallback(self):
        models = GeminiClient.fetch_available_models("")
        assert models == GEMINI_FALLBACK_MODELS

    def test_fetch_available_models_network_failure_returns_fallback(self):
        with patch("escriba.assistant.ai_clients.requests.get", side_effect=requests.exceptions.ConnectionError):
            models = GeminiClient.fetch_available_models("test_key")
            assert models == GEMINI_FALLBACK_MODELS


    def test_connection_uses_unsaved_credentials_and_model(self):
        with patch("escriba.assistant.ai_clients.requests.post") as mock_post:
            response = MagicMock()
            response.raise_for_status.return_value = None
            response.json.return_value = {
                "candidates": [{"content": {"parts": [{"text": "OK"}]}}]
            }
            mock_post.return_value = response
            assert GeminiClient.test_connection("new-key", "gemini-test") == "OK"
            args, kwargs = mock_post.call_args
            assert "gemini-test" in args[0]
            assert kwargs["headers"]["x-goog-api-key"] == "new-key"
            assert kwargs["json"]["generationConfig"]["temperature"] == 0

    def test_connection_does_not_expose_http_response_body_or_api_key(self):
        with patch("escriba.assistant.ai_clients.requests.post") as mock_post:
            response = requests.Response()
            response.status_code = 403
            response._content = b'{"error":"secret-value"}'
            mock_post.side_effect = requests.exceptions.HTTPError(response=response)
            with pytest.raises(RuntimeError, match="Autenticación rechazada") as exc:
                GeminiClient.test_connection("secret-value", "gemini-test")
            assert "secret-value" not in str(exc.value)


class TestIsRetryableError:
    def test_connection_and_timeout(self):
        is_ret, reason = is_retryable_error(requests.exceptions.ConnectionError())
        assert is_ret is True

        is_ret, reason = is_retryable_error(requests.exceptions.Timeout())
        assert is_ret is True

    def test_http_status_codes(self):
        resp_429 = requests.Response()
        resp_429.status_code = 429
        is_ret, reason = is_retryable_error(requests.exceptions.HTTPError(response=resp_429))
        assert is_ret is True

        resp_503 = requests.Response()
        resp_503.status_code = 503
        is_ret, reason = is_retryable_error(requests.exceptions.HTTPError(response=resp_503))
        assert is_ret is True

        resp_400 = requests.Response()
        resp_400.status_code = 400
        is_ret, reason = is_retryable_error(requests.exceptions.HTTPError(response=resp_400))
        assert is_ret is False


class TestGenerateText:
    def test_uses_gemini_with_callback(self):
        callback = MagicMock()
        with patch("escriba.assistant.ai_clients.GeminiClient.generate", return_value="gemini result") as mock_gemini:
            result, provider = generate_text("prompt", "text", on_retry=callback)

            assert result == "gemini result"
            assert provider == "gemini"
            mock_gemini.assert_called_once_with(
                "prompt\n\nIMPORTANTE: Responde siempre en español.",
                "text",
                on_retry=callback,
                on_chunk=None,
            )

    def test_injects_english_instruction_when_language_is_en(self):
        from escriba.core.config import ConfigManager

        ConfigManager.set_language("en")
        with patch("escriba.assistant.ai_clients.GeminiClient.generate", return_value="ok") as mock_gemini:
            generate_text("Rewrite this", "hola")
            mock_gemini.assert_called_once_with(
                "Rewrite this\n\nIMPORTANT: Always respond in English.",
                "hola",
                on_retry=None,
                on_chunk=None,
            )

    def test_skips_language_instruction_when_apply_language_false(self):
        from escriba.core.config import ConfigManager

        ConfigManager.set_language("en")
        with patch("escriba.assistant.ai_clients.GeminiClient.generate", return_value="ok") as mock_gemini:
            generate_text("Translate to Spanish", "hello", apply_language=False)
            mock_gemini.assert_called_once_with(
                "Translate to Spanish",
                "hello",
                on_retry=None,
                on_chunk=None,
            )


class TestErrorMessages:
    def test_own_runtime_errors_are_not_double_wrapped(self):
        with (
            patch("escriba.assistant.ai_clients.ConfigManager.get_api_key", return_value="key"),
            patch("escriba.assistant.ai_clients.requests.post") as mock_post,
        ):
            mock_response = MagicMock()
            mock_response.json.return_value = {"candidates": []}
            mock_response.raise_for_status.return_value = None
            mock_post.return_value = mock_response

            with pytest.raises(RuntimeError) as exc_info:
                GeminiClient.generate("prompt", "text")
            assert not str(exc_info.value).startswith("Gemini:")


# ─────────────────────────────────────────────────────────────
# Streaming, proveedor alternativo y fallback
# ─────────────────────────────────────────────────────────────
def _sse_response(lines):
    resp = MagicMock()
    resp.raise_for_status.return_value = None
    resp.iter_lines.return_value = iter(lines)
    return resp


def _gemini_chunk(text):
    return "data: " + json.dumps({"candidates": [{"content": {"parts": [{"text": text}]}}]})


def _openai_chunk(text):
    return "data: " + json.dumps({"choices": [{"delta": {"content": text}}]})


class TestGeminiStreaming:
    def test_streams_chunks_and_returns_full_text(self):
        chunks = []
        with (
            patch("escriba.assistant.ai_clients.ConfigManager.get_api_key", return_value="key"),
            patch("escriba.assistant.ai_clients.ConfigManager.get", return_value="gemini-x"),
            patch("escriba.assistant.ai_clients.requests.post",
                  return_value=_sse_response(["", _gemini_chunk("Hola "), _gemini_chunk("mundo ")])) as mock_post,
        ):
            result = GeminiClient.generate("p", "t", on_chunk=chunks.append)

        assert result == "Hola mundo"
        assert chunks == ["Hola ", "mundo "]
        url = mock_post.call_args[0][0]
        assert url.endswith("gemini-x:streamGenerateContent?alt=sse")
        assert mock_post.call_args[1]["stream"] is True

    def test_no_retry_after_chunks_were_emitted(self):
        def broken_stream():
            yield _gemini_chunk("parcial")
            raise requests.exceptions.ConnectionError()

        resp = MagicMock()
        resp.raise_for_status.return_value = None
        resp.iter_lines.return_value = broken_stream()
        with (
            patch("escriba.assistant.ai_clients.ConfigManager.get_api_key", return_value="key"),
            patch("escriba.assistant.ai_clients.time.sleep"),
            patch("escriba.assistant.ai_clients.requests.post", return_value=resp) as mock_post,
        ):
            with pytest.raises(RuntimeError, match="Error de red"):
                GeminiClient.generate("p", "t", on_chunk=lambda _: None)
        assert mock_post.call_count == 1

    def test_retries_before_first_chunk(self):
        resp_err = MagicMock()
        http_resp = requests.Response()
        http_resp.status_code = 503
        resp_err.raise_for_status.side_effect = requests.exceptions.HTTPError(response=http_resp)
        with (
            patch("escriba.assistant.ai_clients.ConfigManager.get_api_key", return_value="key"),
            patch("escriba.assistant.ai_clients.time.sleep"),
            patch("escriba.assistant.ai_clients.requests.post",
                  side_effect=[resp_err, _sse_response([_gemini_chunk("ok")])]) as mock_post,
        ):
            assert GeminiClient.generate("p", "t", on_chunk=lambda _: None) == "ok"
        assert mock_post.call_count == 2

    def test_empty_stream_raises(self):
        with (
            patch("escriba.assistant.ai_clients.ConfigManager.get_api_key", return_value="key"),
            patch("escriba.assistant.ai_clients.requests.post", return_value=_sse_response([])),
        ):
            with pytest.raises(RuntimeError, match="vino vacía"):
                GeminiClient.generate("p", "t", on_chunk=lambda _: None, max_retries=1)


def _openai_settings(base="http://localhost:11434/v1", model="llama", key=""):
    return patch("escriba.assistant.ai_clients.OpenAICompatibleClient.settings", return_value=(base, model, key))


class TestOpenAICompatibleClient:
    def test_non_stream_request(self):
        resp = MagicMock()
        resp.raise_for_status.return_value = None
        resp.json.return_value = {"choices": [{"message": {"content": "  respuesta  "}}]}
        with _openai_settings(key="sk-1"), patch("escriba.assistant.ai_clients.requests.post", return_value=resp) as mock_post:
            assert OpenAICompatibleClient.generate("instr", "texto") == "respuesta"

        args, kwargs = mock_post.call_args
        assert args[0] == "http://localhost:11434/v1/chat/completions"
        assert kwargs["headers"]["Authorization"] == "Bearer sk-1"
        assert kwargs["json"]["messages"] == [
            {"role": "system", "content": "instr"},
            {"role": "user", "content": "texto"},
        ]
        assert kwargs["json"]["stream"] is False

    def test_no_auth_header_without_key(self):
        resp = MagicMock()
        resp.raise_for_status.return_value = None
        resp.json.return_value = {"choices": [{"message": {"content": "x"}}]}
        with _openai_settings(), patch("escriba.assistant.ai_clients.requests.post", return_value=resp) as mock_post:
            OpenAICompatibleClient.generate("p", "t")
        assert "Authorization" not in mock_post.call_args[1]["headers"]

    def test_streaming(self):
        chunks = []
        lines = [_openai_chunk("Ho"), _openai_chunk("la"), "data: [DONE]", _openai_chunk("ignorado")]
        with _openai_settings(), patch("escriba.assistant.ai_clients.requests.post", return_value=_sse_response(lines)) as mock_post:
            assert OpenAICompatibleClient.generate("p", "t", on_chunk=chunks.append) == "Hola"
        assert chunks == ["Ho", "la"]
        assert mock_post.call_args[1]["json"]["stream"] is True

    def test_not_configured_raises_value_error(self):
        with _openai_settings(base="", model=""):
            with pytest.raises(ValueError, match="no configurado"):
                OpenAICompatibleClient.generate("p", "t")

    def test_connection_error_message_mentions_provider(self):
        with (
            _openai_settings(),
            patch("escriba.assistant.ai_clients.time.sleep"),
            patch("escriba.assistant.ai_clients.requests.post", side_effect=requests.exceptions.ConnectionError),
        ):
            with pytest.raises(RuntimeError, match="proveedor alternativo"):
                OpenAICompatibleClient.generate("p", "t", max_retries=2)

    def test_fetch_models(self):
        resp = MagicMock()
        resp.raise_for_status.return_value = None
        resp.json.return_value = {"data": [{"id": "b"}, {"id": "a"}]}
        with patch("escriba.assistant.ai_clients.requests.get", return_value=resp):
            assert OpenAICompatibleClient.fetch_available_models("http://x/v1/") == ["a", "b"]

    def test_fetch_models_failure_returns_empty(self):
        with patch("escriba.assistant.ai_clients.requests.get", side_effect=requests.exceptions.ConnectionError):
            assert OpenAICompatibleClient.fetch_available_models("http://x/v1") == []

    def test_fetch_models_diagnoses_invalid_url(self):
        with patch(
            "escriba.assistant.ai_clients.requests.get",
            side_effect=requests.exceptions.MissingSchema("invalid"),
        ):
            models, error = OpenAICompatibleClient.fetch_models_with_status("not-a-url")
        assert models == []
        assert "URL" in error

    @pytest.mark.parametrize(
        ("status", "expected"),
        [(401, "autenticación"), (403, "autenticación"), (404, "/models"), (500, "HTTP 500")],
    )
    def test_fetch_models_diagnoses_http_status(self, status, expected):
        response = requests.Response()
        response.status_code = status
        error_response = MagicMock()
        error_response.status_code = status
        error_response.raise_for_status.side_effect = requests.exceptions.HTTPError(response=response)
        with patch("escriba.assistant.ai_clients.requests.get", return_value=error_response):
            models, error = OpenAICompatibleClient.fetch_models_with_status(
                "http://x/v1", "secret-that-must-not-leak"
            )
        assert models == []
        assert expected in error
        assert "secret-that-must-not-leak" not in error

    def test_fetch_models_diagnoses_timeout_and_connection(self):
        for exception, expected in (
            (requests.exceptions.Timeout(), "demasiado"),
            (requests.exceptions.ConnectionError(), "conectar"),
        ):
            with patch("escriba.assistant.ai_clients.requests.get", side_effect=exception):
                models, error = OpenAICompatibleClient.fetch_models_with_status("http://x/v1")
            assert models == []
            assert expected in error

    def test_fetch_models_diagnoses_invalid_response_and_empty_catalog(self):
        malformed = MagicMock()
        malformed.raise_for_status.return_value = None
        malformed.json.return_value = {"unexpected": []}
        empty = MagicMock()
        empty.raise_for_status.return_value = None
        empty.json.return_value = {"data": []}
        with patch("escriba.assistant.ai_clients.requests.get", side_effect=[malformed, empty]):
            _, malformed_error = OpenAICompatibleClient.fetch_models_with_status("http://x/v1")
            _, empty_error = OpenAICompatibleClient.fetch_models_with_status("http://x/v1")
        assert "formato" in malformed_error
        assert "no devolvió modelos" in empty_error


def _config(values):
    return patch("escriba.assistant.ai_clients.ConfigManager.get", side_effect=lambda k, d=None: values.get(k, d))


    def test_connection_uses_unsaved_endpoint_model_and_key(self):
        with patch("escriba.assistant.ai_clients.requests.post") as mock_post:
            response = MagicMock()
            response.raise_for_status.return_value = None
            response.json.return_value = {"choices": [{"message": {"content": "OK"}}]}
            mock_post.return_value = response
            result = OpenAICompatibleClient.test_connection(
                "http://localhost:11434/v1", "llama3.2", "optional-key"
            )
            assert result == "OK"
            args, kwargs = mock_post.call_args
            assert args[0] == "http://localhost:11434/v1/chat/completions"
            assert kwargs["json"]["model"] == "llama3.2"
            assert kwargs["headers"]["Authorization"] == "Bearer optional-key"

    def test_connection_reports_auth_failure_without_echoing_credentials(self):
        with patch("escriba.assistant.ai_clients.requests.post") as mock_post:
            response = requests.Response()
            response.status_code = 401
            response._content = b'{"error":"secret-value"}'
            mock_post.side_effect = requests.exceptions.HTTPError(response=response)
            with pytest.raises(RuntimeError, match="Autenticación rechazada") as exc:
                OpenAICompatibleClient.test_connection(
                    "http://localhost:11434/v1", "llama3.2", "secret-value"
                )
            assert "secret-value" not in str(exc.value)


class TestProviderSelection:
    def test_default_order_is_gemini_only(self):
        with _config({}):
            assert provider_order() == ["gemini"]

    def test_fallback_added_only_when_configured(self):
        with _config({"provider": "gemini", "fallback_enabled": True}):
            with patch("escriba.assistant.ai_clients.OpenAICompatibleClient.is_configured", return_value=True):
                assert provider_order() == ["gemini", "openai"]
            with patch("escriba.assistant.ai_clients.OpenAICompatibleClient.is_configured", return_value=False):
                assert provider_order() == ["gemini"]

    def test_unknown_provider_defaults_to_gemini(self):
        with _config({"provider": "otro"}):
            assert provider_order() == ["gemini"]

    def test_fallback_on_failure(self):
        status = MagicMock()
        with (
            patch("escriba.assistant.ai_clients.provider_order", return_value=["gemini", "openai"]),
            patch("escriba.assistant.ai_clients.GeminiClient.generate", side_effect=RuntimeError("caído")),
            patch("escriba.assistant.ai_clients.OpenAICompatibleClient.generate", return_value="respaldo"),
        ):
            assert generate_text("p", "t", on_status=status) == ("respaldo", "openai")
        status.assert_called_once()

    def test_no_fallback_after_partial_stream(self):
        def partial(prompt, text, on_retry=None, on_chunk=None):
            on_chunk("medio texto")
            raise RuntimeError("cortado")

        with (
            patch("escriba.assistant.ai_clients.provider_order", return_value=["gemini", "openai"]),
            patch("escriba.assistant.ai_clients.GeminiClient.generate", side_effect=partial),
            patch("escriba.assistant.ai_clients.OpenAICompatibleClient.generate") as mock_openai,
        ):
            with pytest.raises(RuntimeError, match="cortado"):
                generate_text("p", "t", on_chunk=lambda _: None)
        mock_openai.assert_not_called()

    def test_last_error_is_raised(self):
        with (
            patch("escriba.assistant.ai_clients.provider_order", return_value=["gemini", "openai"]),
            patch("escriba.assistant.ai_clients.GeminiClient.generate", side_effect=RuntimeError("uno")),
            patch("escriba.assistant.ai_clients.OpenAICompatibleClient.generate", side_effect=RuntimeError("dos")),
        ):
            with pytest.raises(RuntimeError, match="dos"):
                generate_text("p", "t")


# ─────────────────────────────────────────────────────────────
# Cancelación y disponibilidad
# ─────────────────────────────────────────────────────────────


class TestCancellation:
    def test_cancel_before_request(self):
        ev = threading.Event()
        ev.set()
        with (
            patch("escriba.assistant.ai_clients.ConfigManager.get_api_key", return_value="key"),
            patch("escriba.assistant.ai_clients.requests.post") as mock_post,
        ):
            with pytest.raises(CancelledByUser):
                GeminiClient.generate("p", "t", cancel_event=ev)
        mock_post.assert_not_called()

    def test_cancel_during_stream_stops_and_does_not_retry(self):
        ev = threading.Event()
        chunks = []

        def on_chunk(piece):
            chunks.append(piece)
            ev.set()  # el usuario pulsa Detener tras el primer fragmento

        lines = [_gemini_chunk("uno"), _gemini_chunk("dos"), _gemini_chunk("tres")]
        with (
            patch("escriba.assistant.ai_clients.ConfigManager.get_api_key", return_value="key"),
            patch("escriba.assistant.ai_clients.requests.post", return_value=_sse_response(lines)) as mock_post,
        ):
            with pytest.raises(CancelledByUser):
                GeminiClient.generate("p", "t", on_chunk=on_chunk, cancel_event=ev)
        assert chunks == ["uno"]
        assert mock_post.call_count == 1

    def test_cancel_during_backoff_wait(self):
        ev = threading.Event()
        http_resp = requests.Response()
        http_resp.status_code = 503
        err = MagicMock()
        err.raise_for_status.side_effect = requests.exceptions.HTTPError(response=http_resp)

        def on_retry(*_):
            ev.set()

        with (
            patch("escriba.assistant.ai_clients.ConfigManager.get_api_key", return_value="key"),
            patch("escriba.assistant.ai_clients.requests.post", return_value=err) as mock_post,
        ):
            with pytest.raises(CancelledByUser):
                GeminiClient.generate("p", "t", on_retry=on_retry, cancel_event=ev, initial_delay=5)
        assert mock_post.call_count == 1

    def test_result_discarded_if_cancelled_while_waiting(self):
        ev = threading.Event()
        resp = MagicMock()
        resp.raise_for_status.return_value = None

        def fake_json():
            ev.set()  # se canceló mientras llegaba la respuesta
            return {"candidates": [{"content": {"parts": [{"text": "x"}]}}]}

        resp.json.side_effect = fake_json
        with (
            patch("escriba.assistant.ai_clients.ConfigManager.get_api_key", return_value="key"),
            patch("escriba.assistant.ai_clients.requests.post", return_value=resp),
        ):
            with pytest.raises(CancelledByUser):
                GeminiClient.generate("p", "t", cancel_event=ev)

    def test_no_fallback_after_cancel(self):
        with (
            patch("escriba.assistant.ai_clients.provider_order", return_value=["gemini", "openai"]),
            patch("escriba.assistant.ai_clients.GeminiClient.generate", side_effect=CancelledByUser()),
            patch("escriba.assistant.ai_clients.OpenAICompatibleClient.generate") as mock_openai,
        ):
            with pytest.raises(CancelledByUser):
                generate_text("p", "t", cancel_event=threading.Event())
        mock_openai.assert_not_called()


class TestIsReady:
    def test_ready_when_primary_configured(self):
        with patch("escriba.assistant.ai_clients.provider_order", return_value=["gemini"]), \
             patch("escriba.assistant.ai_clients.GeminiClient.is_configured", return_value=True):
            assert is_ready()

    def test_not_ready_without_any_provider(self):
        with patch("escriba.assistant.ai_clients.provider_order", return_value=["gemini"]), \
             patch("escriba.assistant.ai_clients.GeminiClient.is_configured", return_value=False):
            assert not is_ready()


class TestNeedsConfiguration:
    @pytest.mark.parametrize("exc", [
        ValueError("API Key de Google Gemini no configurada."),
        RuntimeError("Gemini HTTP 400: API key not valid. Please pass a valid API key."),
        RuntimeError("Proveedor alternativo HTTP 404: model 'x' not found"),
        RuntimeError("Gemini HTTP 403: Permission denied"),
    ])
    def test_config_errors(self, exc):
        assert needs_configuration(exc)

    @pytest.mark.parametrize("exc", [
        RuntimeError("Error de red: No se pudo conectar a Google Gemini."),
        RuntimeError("El modelo de Gemini está ocupado (HTTP 503)."),
    ])
    def test_transient_errors(self, exc):
        assert not needs_configuration(exc)


def test_iter_sse_data_preserves_utf8_accents():
    import io
    from escriba.assistant.ai_clients import iter_sse_data

    r = requests.Response()
    r.headers["content-type"] = "text/event-stream"
    r.status_code = 200
    r.encoding = requests.utils.get_encoding_from_headers(r.headers)
    assert r.encoding == "ISO-8859-1"

    payload = json.dumps({"text": "Número promedio en el Índice"}, ensure_ascii=False)
    raw = f"data: {payload}\n\n".encode("utf-8")
    r.raw = io.BytesIO(raw)

    lines = list(iter_sse_data(r))
    assert len(lines) == 1
    data = json.loads(lines[0])
    assert data["text"] == "Número promedio en el Índice"


class TestPayloadsAndActionOverrides:
    def test_gemini_payload_supports_temperature_and_history(self):
        payload = GeminiClient.build_payload(
            "sys", "segundo ajuste", temperature=0.2, history=[("hola", "respuesta 1")]
        )
        assert payload["generationConfig"]["temperature"] == 0.2
        assert [c["role"] for c in payload["contents"]] == ["user", "model", "user"]
        assert payload["contents"][0]["parts"][0]["text"] == "hola"
        assert payload["contents"][1]["parts"][0]["text"] == "respuesta 1"
        assert payload["contents"][2]["parts"][0]["text"] == "segundo ajuste"

    def test_openai_payload_supports_temperature_and_history(self):
        payload = OpenAICompatibleClient.build_payload(
            "gpt-4o", "sys", "más corto", False, temperature=0.3, history=[("texto", "v1")]
        )
        assert payload["temperature"] == 0.3
        assert [(m["role"], m["content"]) for m in payload["messages"]] == [
            ("system", "sys"),
            ("user", "texto"),
            ("assistant", "v1"),
            ("user", "más corto"),
        ]

    def test_generate_text_sends_model_only_to_primary_on_fallback(self):
        with (
            patch("escriba.assistant.ai_clients.provider_order", return_value=["gemini", "openai"]),
            patch("escriba.assistant.ai_clients.GeminiClient.generate", side_effect=RuntimeError("fallo")) as mock_gem,
            patch("escriba.assistant.ai_clients.OpenAICompatibleClient.generate", return_value="ok") as mock_oai,
        ):
            res, prov = generate_text(
                "p", "t", model="gemini-2.5-pro", temperature=0.2, history=[("u", "a")]
            )

        assert res == "ok" and prov == "openai"
        assert mock_gem.call_args.kwargs["model"] == "gemini-2.5-pro"
        assert mock_gem.call_args.kwargs["temperature"] == 0.2
        assert mock_gem.call_args.kwargs["history"] == [("u", "a")]
        assert "model" not in mock_oai.call_args.kwargs
        assert mock_oai.call_args.kwargs["temperature"] == 0.2
        assert mock_oai.call_args.kwargs["history"] == [("u", "a")]


class TestErrorMessagesFollowLanguage:
    """Los errores que ve el usuario respetan el idioma de la interfaz."""

    def test_english_errors(self, monkeypatch):
        from escriba.assistant import ai_clients
        from escriba.core.config import ConfigManager

        monkeypatch.setattr(ConfigManager, "get_language", classmethod(lambda cls: "en"))
        err = ai_clients.to_user_error(requests.exceptions.ConnectionError(), 3, "Google Gemini", "Gemini")
        assert str(err).startswith("Network error")
        with patch.object(ConfigManager, "get_api_key", return_value=""):
            with pytest.raises(ValueError, match="not configured"):
                ai_clients.GeminiClient.generate("p", "t")
        assert str(ai_clients.CancelledByUser()) == "Request cancelled."

    def test_english_action_warnings(self, monkeypatch):
        from escriba.assistant import actions
        from escriba.core.config import ConfigManager

        monkeypatch.setattr(ConfigManager, "get_language", classmethod(lambda cls: "en"))
        _, warnings = actions._normalize([{"label": "A", "prompt": "p", "temperature": 9}, "x"])
        assert warnings == ["'A': temperature out of range (0.0–2.0); ignored.", "Action 2: not an object; skipped."]


# ─────────────────────────────────────────────────────────────
# Respuestas cortadas por el proveedor
# ─────────────────────────────────────────────────────────────
def _response(payload=None, lines=None):
    response = MagicMock()
    response.json.return_value = payload
    response.iter_lines.return_value = lines or []
    return response


class TestIncompleteResponses:
    @pytest.mark.parametrize("reason, incomplete", [
        ("MAX_TOKENS", True), ("SAFETY", True), ("STOP", False), (None, False),
    ])
    @pytest.mark.parametrize("stream", [True, False])
    def test_gemini(self, reason, incomplete, stream):
        from escriba.assistant.ai_clients import GeminiClient, is_incomplete

        last = {"candidates": [{"content": {"parts": [{"text": "a medias"}]}, "finishReason": reason}]}
        first = {"candidates": [{"content": {"parts": [{"text": "Texto "}]}}]}
        lines = [f"data: {json.dumps(first)}", f"data: {json.dumps(last)}"]
        with patch("escriba.assistant.ai_clients.requests.post", return_value=_response(last, lines)):
            if stream:
                result = GeminiClient._stream_once("m", {}, {}, lambda _: None)
                assert result == "Texto a medias"
            else:
                result = GeminiClient._request_once("m", {}, {})
        assert is_incomplete(result) is incomplete

    def test_gemini_reason_in_final_chunk_without_text(self):
        from escriba.assistant.ai_clients import GeminiClient, is_incomplete

        lines = [
            'data: {"candidates": [{"content": {"parts": [{"text": "Hola"}]}}]}',
            'data: {"candidates": [{"finishReason": "MAX_TOKENS"}]}',
            'data: {"usageMetadata": {}}',
        ]
        with patch("escriba.assistant.ai_clients.requests.post", return_value=_response(lines=lines)):
            assert is_incomplete(GeminiClient._stream_once("m", {}, {}, lambda _: None))

    @pytest.mark.parametrize("reason, incomplete", [
        ("length", True), ("content_filter", True), ("stop", False), (None, False),
    ])
    @pytest.mark.parametrize("stream", [True, False])
    def test_openai(self, reason, incomplete, stream):
        from escriba.assistant.ai_clients import OpenAICompatibleClient, is_incomplete

        payload = {"choices": [{"message": {"content": "a medias"}, "finish_reason": reason}]}
        lines = [
            'data: {"choices": [{"delta": {"content": "a medias"}, "finish_reason": null}]}',
            "data: " + json.dumps({"choices": [{"delta": {}, "finish_reason": reason}]}),
            'data: {"choices": []}',
            "data: [DONE]",
        ]
        with patch("escriba.assistant.ai_clients.requests.post", return_value=_response(payload, lines)):
            if stream:
                result = OpenAICompatibleClient._stream_once("u", {}, {}, lambda _: None)
            else:
                result = OpenAICompatibleClient._request_once("u", {}, {})
        assert result == "a medias"
        assert is_incomplete(result) is incomplete

    def test_mark_survives_generate_text(self):
        from escriba.assistant.ai_clients import GeminiClient, IncompleteText, generate_text, is_incomplete

        with patch.object(GeminiClient, "generate", return_value=IncompleteText("x")):
            result, _provider = generate_text("p", "t")
        assert is_incomplete(result)
