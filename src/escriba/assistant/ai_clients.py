"""
Escriba — Clientes de IA.

- GeminiClient: API oficial de Google Gemini.
- OpenAICompatibleClient: cualquier servidor con la API de OpenAI
  (Ollama local, OpenAI, OpenRouter, LM Studio…).
- generate_text(): punto de entrada único para la UI. Usa el proveedor
  configurado y, si está habilitado, recurre al otro cuando el primero falla.

Ambos clientes:
- Envían las instrucciones de la acción como *system instruction*, separadas
  del texto del usuario (reduce la inyección de prompt desde el texto).
- Admiten streaming: si se pasa `on_chunk`, cada fragmento se entrega en cuanto
  llega y la función devuelve el texto completo al final.
- Reintentan errores transitorios con retroceso exponencial y jitter. Con
  streaming solo se reintenta si todavía no se entregó ningún fragmento.
"""

from __future__ import annotations

import base64
import io
import json
import random
import threading
import time
from typing import Callable, Iterator

import requests

from escriba.core.constants import (
    AI_LANGUAGE_INSTRUCTIONS,
    GEMINI_BASE,
    GEMINI_DEFAULT_MODEL,
    GEMINI_FALLBACK_MODELS,
    OPENAI_DEFAULT_BASE_URL,
    OPENAI_DEFAULT_MODEL,
)
from escriba.core.config import ConfigManager, tr
from escriba.core.log import log_exception

RetryCallback = Callable[[int, int, float, str], None]
ChunkCallback = Callable[[str], None]

RETRYABLE_STATUS_CODES = {429, 500, 502, 503, 504}
RETRYABLE_KEYWORDS = (
    "overloaded",
    "busy",
    "ocupado",
    "resource has been exhausted",
    "resource_exhausted",
    "quota",
    "rate limit",
    "demasiadas solicitudes",
    "temporarily unavailable",
    "try again later",
    "high traffic",
    "capacity",
    "servicio temporalmente no disponible",
)
BUSY_MARKERS = ("el modelo está ocupado", "the model is overloaded")

BACKOFF_MULTIPLIER = 2.0


class CancelledByUser(Exception):
    """El usuario canceló la petición (botón Cancelar / Detener)."""

    def __init__(self):
        super().__init__(tr("ai.err.cancelled"))


def _check_cancel(cancel_event: threading.Event | None):
    if cancel_event is not None and cancel_event.is_set():
        raise CancelledByUser()


def is_retryable_error(exc: Exception) -> tuple[bool, str]:
    """Determina si una excepción corresponde a un fallo transitorio o de saturación."""
    if isinstance(exc, (requests.exceptions.ConnectionError, requests.exceptions.Timeout)):
        return True, tr("ai.err.conn_temp")

    if isinstance(exc, requests.exceptions.HTTPError):
        status_code = getattr(exc.response, "status_code", 0)
        if status_code in RETRYABLE_STATUS_CODES:
            err_msg = ""
            try:
                err_json = exc.response.json()
                err_msg = err_json.get("error", {}).get("message", "")
            except Exception:
                err_msg = exc.response.text if exc.response is not None else ""
            return True, err_msg or f"HTTP {status_code}"

        body_text = (exc.response.text or "").lower() if exc.response is not None else ""
        if any(kw in body_text for kw in RETRYABLE_KEYWORDS):
            return True, tr("ai.err.model_busy")

    if isinstance(exc, RuntimeError):
        msg_lower = str(exc).lower()
        if any(kw in msg_lower for kw in RETRYABLE_KEYWORDS):
            return True, str(exc)

    return False, ""


# ─────────────────────────────────────────────────────────────
# Utilidades compartidas
# ─────────────────────────────────────────────────────────────
def backoff_delay(base_delay: float, attempt: int) -> float:
    """Retroceso exponencial con jitter."""
    return base_delay * (BACKOFF_MULTIPLIER ** (attempt - 1)) + random.uniform(0.1, 0.4)


def iter_sse_data(response) -> Iterator[str]:
    """Itera los campos `data:` de una respuesta Server-Sent Events.

    Fuerza UTF-8: según la especificación SSE el flujo siempre es UTF-8, pero
    `requests` asume ISO-8859-1 para `text/event-stream` si no hay charset explícito,
    lo que corrompe acentos y caracteres especiales (mojibake).
    """
    response.encoding = "utf-8"
    for line in response.iter_lines(decode_unicode=True):
        if isinstance(line, bytes):
            line = line.decode("utf-8", errors="replace")
        if line and line.startswith("data:"):
            yield line[5:].strip()


def to_user_error(exc: Exception, retries: int, name: str, short: str) -> Exception:
    """Convierte la excepción final en un mensaje legible para el usuario."""
    if isinstance(exc, requests.exceptions.HTTPError):
        status_code = getattr(exc.response, "status_code", 0)
        error_details = ""
        try:
            err_json = exc.response.json()
            if "error" in err_json and "message" in err_json["error"]:
                error_details = f": {err_json['error']['message']}"
        except Exception:
            text = getattr(exc.response, "text", "") or ""
            error_details = f": {text[:200]}" if text else ""

        low = error_details.lower()
        if status_code in (429, 503) or "overload" in low or "exhaust" in low:
            return RuntimeError(
                tr("ai.err.busy", provider=short, status=status_code, details=error_details, retries=retries)
            )
        return RuntimeError(f"{short} HTTP {status_code}{error_details}")

    if isinstance(exc, requests.exceptions.ConnectionError):
        return RuntimeError(tr("ai.err.network", name=name))
    if isinstance(exc, requests.exceptions.Timeout):
        return RuntimeError(tr("ai.err.timeout", name=name))
    if isinstance(exc, (RuntimeError, ValueError, CancelledByUser)):
        # Errores propios (respuesta vacía, modelo ocupado…): ya son legibles.
        return exc
    return RuntimeError(f"{short}: {exc}")


def run_with_retries(
    attempt_fn: Callable[[ChunkCallback | None], str],
    retries: int,
    base_delay: float,
    on_retry: RetryCallback | None,
    on_chunk: ChunkCallback | None,
    name: str,
    short: str,
    cancel_event: threading.Event | None = None,
) -> str:
    """Ejecuta `attempt_fn` con reintentos. No reintenta si ya se emitió streaming.

    Si `cancel_event` se activa, se lanza CancelledByUser antes del siguiente
    intento, durante la espera entre reintentos o al llegar el siguiente fragmento.
    """
    emitted = False

    def chunk_proxy(piece: str):
        nonlocal emitted
        _check_cancel(cancel_event)
        if piece:
            emitted = True
            on_chunk(piece)

    for attempt in range(1, retries + 1):
        _check_cancel(cancel_event)
        try:
            result = attempt_fn(chunk_proxy if on_chunk else None)
            _check_cancel(cancel_event)
            return result
        except CancelledByUser:
            raise
        except Exception as exc:
            retryable, reason = is_retryable_error(exc)
            if retryable and not emitted and attempt < retries:
                log_exception()
                delay = backoff_delay(base_delay, attempt)
                if on_retry:
                    on_retry(attempt, retries, delay, reason)
                if cancel_event is not None:
                    if cancel_event.wait(delay):
                        raise CancelledByUser()
                else:
                    time.sleep(delay)
                continue
            raise to_user_error(exc, retries, name, short) from exc

    raise RuntimeError(f"{short}: max_retries < 1")


class IncompleteText(str):
    """Respuesta con texto útil pero cortada por el proveedor antes de terminar.

    Es un `str` normal, así que quien no distinga el caso la usa igual. Ojo: `strip()`
    y similares devuelven un `str` corriente; hay que consultar `is_incomplete()` antes.
    """


def is_incomplete(text: str) -> bool:
    """¿El proveedor cortó la respuesta (límite de longitud, filtro de contenido…)?"""
    return isinstance(text, IncompleteText)


# Motivos de fin que significan «terminó bien» (o que el servidor no lo informa). Cualquier
# otro (MAX_TOKENS, SAFETY, length, content_filter…) deja el texto a medias.
_COMPLETE_REASONS = {"", "stop", "finish_reason_unspecified", "eos", "end_turn", "tool_calls", "function_call"}


def _mark_if_incomplete(text: str, finish_reason) -> str:
    """Marca `text` como `IncompleteText` según el motivo de fin del proveedor."""
    reason = str(finish_reason or "").strip().lower()
    return text if reason in _COMPLETE_REASONS else IncompleteText(text)


def _check_not_busy(text: str):
    if any(kw in text.lower() for kw in BUSY_MARKERS):
        raise RuntimeError(text)


# Adjuntos binarios (imágenes de captura, audio de dictado) que acompañan al
# primer mensaje del usuario: {"mime": "image/png", "data": "<base64>"}.
Attachment = dict


def make_attachment(data: bytes, mime: str) -> Attachment:
    """Crea un adjunto a partir de bytes crudos (se codifica en Base64)."""
    return {"mime": mime, "data": base64.b64encode(data).decode("ascii")}


def image_attachment(image, max_side: int = 2048) -> Attachment:
    """Convierte una imagen de Pillow en un adjunto PNG (reducida si es enorme)."""
    img = image
    if max(img.size) > max_side:
        img = img.copy()
        img.thumbnail((max_side, max_side))
    if img.mode not in ("RGB", "RGBA", "L"):
        img = img.convert("RGBA")
    buf = io.BytesIO()
    img.save(buf, format="PNG", optimize=True)
    return make_attachment(buf.getvalue(), "image/png")


def _connection_test_error(exc: Exception) -> RuntimeError:
    """Normaliza errores de conexión de ambos proveedores para la UI de configuración."""
    if isinstance(exc, requests.exceptions.HTTPError):
        status = getattr(exc.response, "status_code", 0)
        if status in (401, 403):
            return RuntimeError(tr("config.test_auth_error"))
        if status == 404:
            return RuntimeError(tr("config.test_model_not_found"))
        return RuntimeError(tr("config.test_http_error", status=status))
    if isinstance(exc, requests.exceptions.Timeout):
        return RuntimeError(tr("config.test_timeout"))
    if isinstance(exc, requests.exceptions.ConnectionError):
        return RuntimeError(tr("config.test_connection_error"))
    if isinstance(exc, (ValueError, json.JSONDecodeError)):
        return RuntimeError(tr("config.test_invalid_response"))
    return RuntimeError(str(exc))


# ─────────────────────────────────────────────────────────────
# Cliente Google Gemini — API oficial
# ─────────────────────────────────────────────────────────────
class GeminiClient:
    """Llama a la API oficial de Google Gemini con gestión de modelos y reintentos automáticos."""

    NAME = "Google Gemini"
    SHORT = "Gemini"
    MAX_RETRIES = 3
    INITIAL_BACKOFF = 2.0

    @staticmethod
    def is_configured() -> bool:
        return bool(ConfigManager.get_api_key().strip())

    @classmethod
    def fetch_models_with_status(cls, api_key: str | None = None) -> tuple[list[str], str | None]:
        """Descarga la lista de modelos Gemini válidos y devuelve (modelos, error_o_None)."""
        key = api_key or ConfigManager.get_api_key()
        if not key:
            return list(GEMINI_FALLBACK_MODELS), None

        try:
            response = requests.get(GEMINI_BASE, headers={"x-goog-api-key": key}, timeout=10)
            response.raise_for_status()
            raw_models = response.json().get("models", [])
            valid_models = []

            # Excluir modelos especializados que no son de generación de texto general
            excluded_keywords = [
                "tts", "image", "transcribe", "robotics", "computer-use", "customtools"
            ]

            for m in raw_models:
                methods = m.get("supportedGenerationMethods", [])
                name = m.get("name", "").replace("models/", "").strip()
                if "generateContent" in methods and name.startswith("gemini"):
                    if not any(kw in name.lower() for kw in excluded_keywords):
                        valid_models.append(name)

            # Solo ofrecer modelos que la API confirmó como compatibles.
            # El predeterminado se prioriza únicamente si está disponible.
            valid_models = sorted(set(valid_models))
            if GEMINI_DEFAULT_MODEL in valid_models:
                valid_models.remove(GEMINI_DEFAULT_MODEL)
                valid_models.insert(0, GEMINI_DEFAULT_MODEL)
            return valid_models, None
        except Exception as exc:
            err = to_user_error(exc, 1, cls.NAME, cls.SHORT)
            return list(GEMINI_FALLBACK_MODELS), str(err)

    @classmethod
    def fetch_available_models(cls, api_key: str | None = None) -> list[str]:
        """Descarga la lista de modelos Gemini válidos para generateContent."""
        models, _ = cls.fetch_models_with_status(api_key)
        return models

    @staticmethod
    def build_payload(
        prompt: str,
        text: str,
        temperature: float | None = 0.7,
        history: list[tuple[str, str]] | None = None,
        attachments: list[Attachment] | None = None,
    ) -> dict:
        media = [
            {"inline_data": {"mime_type": a["mime"], "data": a["data"]}}
            for a in attachments or ()
        ]
        contents = []
        for user_msg, model_msg in history or ():
            if user_msg:
                parts = [{"text": user_msg}]
                if media and not contents:
                    parts = media + parts
                contents.append({"role": "user", "parts": parts})
            if model_msg:
                contents.append({"role": "model", "parts": [{"text": model_msg}]})
        last_parts = [{"text": text}]
        if media and not contents:
            last_parts = media + last_parts
        contents.append({"role": "user", "parts": last_parts})
        temp = 0.7 if temperature is None else temperature
        return {
            "systemInstruction": {"parts": [{"text": prompt}]},
            "contents": contents,
            "generationConfig": {"temperature": temp, "maxOutputTokens": 4096},
        }

    @classmethod
    def generate(
        cls,
        prompt: str,
        text: str,
        max_retries: int | None = None,
        initial_delay: float | None = None,
        on_retry: RetryCallback | None = None,
        on_chunk: ChunkCallback | None = None,
        cancel_event: threading.Event | None = None,
        model: str | None = None,
        temperature: float | None = None,
        history: list[tuple[str, str]] | None = None,
        attachments: list[Attachment] | None = None,
    ) -> str:
        """Genera texto con Google Gemini, aplicando reintentos si el modelo está ocupado."""
        api_key = ConfigManager.get_api_key()
        if not api_key:
            raise ValueError(tr("ai.err.gemini_no_key"))

        selected_model = (model or "").strip() or ConfigManager.get("model") or GEMINI_DEFAULT_MODEL
        payload = cls.build_payload(
            prompt, text, temperature=temperature, history=history, attachments=attachments,
        )
        headers = {"Content-Type": "application/json", "x-goog-api-key": api_key}

        def attempt(chunk_cb: ChunkCallback | None) -> str:
            if chunk_cb:
                return cls._stream_once(selected_model, payload, headers, chunk_cb)
            return cls._request_once(selected_model, payload, headers)

        return run_with_retries(
            attempt,
            max_retries if max_retries is not None else cls.MAX_RETRIES,
            initial_delay if initial_delay is not None else cls.INITIAL_BACKOFF,
            on_retry, on_chunk, cls.NAME, cls.SHORT, cancel_event,
        )

    @classmethod
    def test_connection(cls, api_key: str, model: str) -> str:
        """Realiza una generación mínima con credenciales y modelo aún no guardados."""
        key = (api_key or "").strip()
        selected_model = (model or "").strip()
        if not key:
            raise ValueError(tr("config.test_missing_gemini_key"))
        if not selected_model:
            raise ValueError(tr("config.test_missing_model"))
        payload = cls.build_payload(
            "Responde únicamente con OK.", "Responde únicamente con OK.",
            temperature=0,
        )
        headers = {"Content-Type": "application/json", "x-goog-api-key": key}
        try:
            return cls._request_once(selected_model, payload, headers)
        except (
            requests.exceptions.HTTPError,
            requests.exceptions.Timeout,
            requests.exceptions.ConnectionError,
            ValueError,
            json.JSONDecodeError,
        ) as exc:
            raise _connection_test_error(exc) from exc

    @staticmethod
    def _extract_text(data: dict) -> str:
        candidates = data.get("candidates", [])
        if not candidates or "content" not in candidates[0]:
            return ""
        parts = candidates[0]["content"].get("parts", [])
        return "".join(p.get("text", "") for p in parts)

    @staticmethod
    def _finish_reason(data: dict) -> str:
        candidates = data.get("candidates") or [{}]
        return candidates[0].get("finishReason") or ""

    @classmethod
    def _request_once(cls, model: str, payload: dict, headers: dict) -> str:
        response = requests.post(
            f"{GEMINI_BASE}/{model}:generateContent",
            json=payload, headers=headers, timeout=60,
        )
        response.encoding = "utf-8"
        response.raise_for_status()
        data = response.json()
        candidates = data.get("candidates", [])
        if not candidates or "content" not in candidates[0]:
            raise RuntimeError(tr("ai.err.invalid_response", provider=cls.SHORT))
        parts = candidates[0]["content"].get("parts", [])
        if not parts or "text" not in parts[0]:
            raise RuntimeError(tr("ai.err.empty_response", provider=cls.SHORT))

        content_text = cls._extract_text(data).strip()
        _check_not_busy(content_text)
        return _mark_if_incomplete(content_text, cls._finish_reason(data))

    @classmethod
    def _stream_once(cls, model: str, payload: dict, headers: dict, on_chunk: ChunkCallback) -> str:
        response = requests.post(
            f"{GEMINI_BASE}/{model}:streamGenerateContent?alt=sse",
            json=payload, headers=headers, timeout=60, stream=True,
        )
        try:
            response.raise_for_status()
            pieces: list[str] = []
            finish_reason = ""
            for raw in iter_sse_data(response):
                try:
                    data = json.loads(raw)
                except ValueError:
                    continue
                finish_reason = cls._finish_reason(data) or finish_reason
                piece = cls._extract_text(data)
                if piece:
                    if not pieces:
                        _check_not_busy(piece)
                    pieces.append(piece)
                    on_chunk(piece)
        finally:
            response.close()

        full = "".join(pieces).strip()
        if not full:
            raise RuntimeError(tr("ai.err.empty_response", provider=cls.SHORT))
        return _mark_if_incomplete(full, finish_reason)


# ─────────────────────────────────────────────────────────────
# Cliente compatible con la API de OpenAI (Ollama, OpenAI, OpenRouter…)
# ─────────────────────────────────────────────────────────────
class OpenAICompatibleClient:
    """Cliente para servidores con el endpoint /chat/completions de OpenAI."""

    NAME = "el proveedor alternativo"
    SHORT = "Proveedor alternativo"
    MAX_RETRIES = 3
    INITIAL_BACKOFF = 1.0

    @staticmethod
    def settings() -> tuple[str, str, str]:
        base = (ConfigManager.get("openai_base_url", OPENAI_DEFAULT_BASE_URL) or "").strip().rstrip("/")
        model = (ConfigManager.get("openai_model", OPENAI_DEFAULT_MODEL) or "").strip()
        return base, model, ConfigManager.get_openai_api_key()

    @classmethod
    def is_configured(cls) -> bool:
        base, model, _ = cls.settings()
        return bool(base and model)

    @staticmethod
    def supports_audio(model: str) -> bool:
        """¿Acepta `input_audio`? Solo los modelos de audio de OpenAI y Gemini por su API compatible."""
        low = (model or "").lower()
        return "audio" in low or low.startswith(("gemini", "models/gemini"))

    @staticmethod
    def _headers(api_key: str) -> dict:
        headers = {"Content-Type": "application/json"}
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"
        return headers

    @classmethod
    def fetch_models_with_status(
        cls, base_url: str, api_key: str = ""
    ) -> tuple[list[str], str | None]:
        """Lista modelos y devuelve un diagnóstico seguro, sin incluir credenciales."""
        base = (base_url or "").strip().rstrip("/")
        if not base:
            return [], tr("config.need_alt_url")
        try:
            response = requests.get(f"{base}/models", headers=cls._headers(api_key), timeout=10)
            response.raise_for_status()
            payload = response.json()
            if not isinstance(payload, dict) or not isinstance(payload.get("data"), list):
                return [], tr("config.alt_models_invalid_response")
            models = sorted({
                item["id"].strip()
                for item in payload["data"]
                if isinstance(item, dict) and isinstance(item.get("id"), str) and item["id"].strip()
            })
            if not models:
                return [], tr("config.alt_models_empty")
            return models, None
        except (requests.exceptions.MissingSchema, requests.exceptions.InvalidSchema, requests.exceptions.InvalidURL):
            return [], tr("config.alt_models_invalid_url")
        except requests.exceptions.Timeout:
            return [], tr("config.alt_models_timeout")
        except requests.exceptions.ConnectionError:
            return [], tr("config.alt_models_connection")
        except requests.exceptions.HTTPError as exc:
            status = getattr(exc.response, "status_code", 0)
            if status in (401, 403):
                return [], tr("config.alt_models_unauthorized")
            if status == 404:
                return [], tr("config.alt_models_not_found")
            return [], tr("config.alt_models_http", status=status)
        except (ValueError, TypeError, KeyError):
            return [], tr("config.alt_models_invalid_response")
        except requests.exceptions.RequestException:
            return [], tr("config.alt_models_connection")

    @classmethod
    def fetch_available_models(cls, base_url: str, api_key: str = "") -> list[str]:
        """Compatibilidad: devuelve solo la lista, sin el diagnóstico."""
        models, _error = cls.fetch_models_with_status(base_url, api_key)
        return models

    @staticmethod
    def build_payload(
        model: str,
        prompt: str,
        text: str,
        stream: bool,
        temperature: float | None = 0.7,
        history: list[tuple[str, str]] | None = None,
        attachments: list[Attachment] | None = None,
    ) -> dict:
        messages = [{"role": "system", "content": prompt}]
        pending = list(attachments or ())

        def user_content(msg: str):
            # Los adjuntos van solo en el primer mensaje del usuario.
            if not pending:
                return msg
            parts = [OpenAICompatibleClient._media_part(a) for a in pending]
            pending.clear()
            return parts + [{"type": "text", "text": msg}]

        for user_msg, assistant_msg in history or ():
            if user_msg:
                messages.append({"role": "user", "content": user_content(user_msg)})
            if assistant_msg:
                messages.append({"role": "assistant", "content": assistant_msg})
        messages.append({"role": "user", "content": user_content(text)})
        temp = 0.7 if temperature is None else temperature
        return {
            "model": model,
            "messages": messages,
            "temperature": temp,
            "stream": stream,
        }

    @staticmethod
    def _media_part(attachment: Attachment) -> dict:
        mime = attachment["mime"]
        if mime.startswith("audio/"):
            fmt = mime.split("/", 1)[1].replace("x-", "")
            return {"type": "input_audio", "input_audio": {"data": attachment["data"], "format": fmt}}
        return {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{attachment['data']}"}}

    @classmethod
    def generate(
        cls,
        prompt: str,
        text: str,
        max_retries: int | None = None,
        initial_delay: float | None = None,
        on_retry: RetryCallback | None = None,
        on_chunk: ChunkCallback | None = None,
        cancel_event: threading.Event | None = None,
        model: str | None = None,
        temperature: float | None = None,
        history: list[tuple[str, str]] | None = None,
        attachments: list[Attachment] | None = None,
    ) -> str:
        base, default_model, api_key = cls.settings()
        selected_model = (model or "").strip() or default_model
        if not base or not selected_model:
            raise ValueError(tr("ai.err.alt_not_configured"))

        url = f"{base}/chat/completions"
        headers = cls._headers(api_key)
        name = f"{tr('ai.alt_provider')} ({base})"

        def attempt(chunk_cb: ChunkCallback | None) -> str:
            payload = cls.build_payload(
                selected_model, prompt, text, stream=bool(chunk_cb),
                temperature=temperature, history=history, attachments=attachments,
            )
            if chunk_cb:
                return cls._stream_once(url, payload, headers, chunk_cb)
            return cls._request_once(url, payload, headers)

        return run_with_retries(
            attempt,
            max_retries if max_retries is not None else cls.MAX_RETRIES,
            initial_delay if initial_delay is not None else cls.INITIAL_BACKOFF,
            on_retry, on_chunk, name, tr("ai.alt_provider_short"), cancel_event,
        )

    @classmethod
    def test_connection(cls, base_url: str, model: str, api_key: str = "") -> str:
        """Prueba el endpoint y modelo alternativo sin depender de la configuración guardada."""
        base = (base_url or "").strip().rstrip("/")
        selected_model = (model or "").strip()
        if not base:
            raise ValueError(tr("config.need_alt_url"))
        if not selected_model:
            raise ValueError(tr("config.test_missing_model"))
        payload = cls.build_payload(
            selected_model, "Responde únicamente con OK.",
            "Responde únicamente con OK.", stream=False, temperature=0,
        )
        try:
            return cls._request_once(
                f"{base}/chat/completions", payload, cls._headers((api_key or "").strip())
            )
        except (
            requests.exceptions.HTTPError,
            requests.exceptions.Timeout,
            requests.exceptions.ConnectionError,
            ValueError,
            json.JSONDecodeError,
        ) as exc:
            raise _connection_test_error(exc) from exc

    @staticmethod
    def _request_once(url: str, payload: dict, headers: dict) -> str:
        response = requests.post(url, json=payload, headers=headers, timeout=120)
        response.encoding = "utf-8"
        response.raise_for_status()
        choices = response.json().get("choices", [])
        content = ""
        finish_reason = None
        if choices:
            content = (choices[0].get("message") or {}).get("content") or ""
            finish_reason = choices[0].get("finish_reason")
        content = content.strip()
        if not content:
            raise RuntimeError(tr("ai.err.empty_response", provider=tr("ai.alt_provider")))
        _check_not_busy(content)
        return _mark_if_incomplete(content, finish_reason)

    @staticmethod
    def _stream_once(url: str, payload: dict, headers: dict, on_chunk: ChunkCallback) -> str:
        response = requests.post(url, json=payload, headers=headers, timeout=120, stream=True)
        try:
            response.raise_for_status()
            pieces: list[str] = []
            finish_reason = ""
            for raw in iter_sse_data(response):
                if raw == "[DONE]":
                    break
                try:
                    data = json.loads(raw)
                except ValueError:
                    continue
                choices = data.get("choices") or [{}]
                finish_reason = choices[0].get("finish_reason") or finish_reason
                piece = (choices[0].get("delta") or {}).get("content") or ""
                if piece:
                    if not pieces:
                        _check_not_busy(piece)
                    pieces.append(piece)
                    on_chunk(piece)
        finally:
            response.close()

        full = "".join(pieces).strip()
        if not full:
            raise RuntimeError(tr("ai.err.empty_response", provider=tr("ai.alt_provider")))
        return _mark_if_incomplete(full, finish_reason)


# ─────────────────────────────────────────────────────────────
# Entrada unificada
# ─────────────────────────────────────────────────────────────
PROVIDERS = {
    "gemini": GeminiClient,
    "openai": OpenAICompatibleClient,
}
PROVIDER_LABELS = {
    "gemini": "Gemini",
    "openai": "OpenAI-compatible",
}


def is_ready() -> bool:
    """¿Hay al menos un proveedor configurado para atender peticiones?"""
    return any(PROVIDERS[name].is_configured() for name in provider_order())


def provider_order() -> list[str]:
    """Proveedores a intentar, en orden, según la configuración."""
    primary = ConfigManager.get("provider", "gemini")
    if primary not in PROVIDERS:
        primary = "gemini"
    order = [primary]
    if ConfigManager.get("fallback_enabled", False):
        other = "openai" if primary == "gemini" else "gemini"
        if PROVIDERS[other].is_configured():
            order.append(other)
    return order


def apply_language_instruction(prompt: str, lang: str | None = None) -> str:
    """Añade la instrucción de idioma al system prompt si no está ya presente."""
    selected = lang or ConfigManager.get_language()
    instr = AI_LANGUAGE_INSTRUCTIONS.get(selected)
    if not instr:
        return prompt
    base = (prompt or "").rstrip()
    if not base:
        return instr
    if instr in base:
        return prompt
    return f"{base}\n\n{instr}"


def generate_text(
    prompt: str,
    text: str,
    on_retry: RetryCallback | None = None,
    on_chunk: ChunkCallback | None = None,
    on_status: Callable[[str], None] | None = None,
    cancel_event: threading.Event | None = None,
    model: str | None = None,
    temperature: float | None = None,
    history: list[tuple[str, str]] | None = None,
    apply_language: bool = True,
    attachments: list[Attachment] | None = None,
) -> tuple[str, str]:
    """Genera la respuesta con el proveedor configurado (y el alternativo si falla).

    El fallback solo ocurre si el primer proveedor no llegó a emitir texto en
    streaming, para no mezclar respuestas de dos modelos.

    Returns:
        (resultado, proveedor)  donde proveedor es "gemini" u "openai". Si el modelo cortó
        la respuesta, el resultado es un `IncompleteText` (ver `is_incomplete()`).
    """
    effective_prompt = apply_language_instruction(prompt) if apply_language else prompt
    order = provider_order()
    primary = order[0] if order else ""
    emitted = False
    if any(str(a.get("mime", "")).startswith("audio/") for a in attachments or ()):
        # `input_audio` solo lo aceptan algunos modelos OpenAI-compatibles: no intentarlo con
        # los demás (darían un HTTP 400 confuso) y avisar si no queda ningún proveedor.
        def _audio_ok(name: str) -> bool:
            if name != "openai":
                return True
            alt_model = (model if name == primary else "") or OpenAICompatibleClient.settings()[1]
            return OpenAICompatibleClient.supports_audio(alt_model)

        order = [n for n in order if _audio_ok(n)]
        if not order:
            raise ValueError(tr("ai.err.audio_unsupported"))

    def chunk_proxy(piece: str):
        nonlocal emitted
        emitted = True
        on_chunk(piece)

    for i, name in enumerate(order):
        try:
            kwargs = {"on_retry": on_retry, "on_chunk": chunk_proxy if on_chunk else None}
            if cancel_event is not None:
                kwargs["cancel_event"] = cancel_event
            if model and name == primary:
                kwargs["model"] = model
            if temperature is not None:
                kwargs["temperature"] = temperature
            if history:
                kwargs["history"] = history
            if attachments:
                kwargs["attachments"] = attachments
            result = PROVIDERS[name].generate(effective_prompt, text, **kwargs)
            return result, name
        except CancelledByUser:
            raise
        except Exception as exc:
            if emitted or i == len(order) - 1:
                if attachments and name == "openai" and "HTTP 400" in str(exc):
                    alt_model = (model if name == primary else "") or OpenAICompatibleClient.settings()[1]
                    raise ValueError(
                        tr("ai.err.media_unsupported", model=alt_model, details=exc)
                    ) from exc
                raise
            log_exception()  # el respaldo puede tapar el fallo del proveedor principal
            if on_status:
                on_status(
                    tr(
                        "ai.fallback_status",
                        primary=PROVIDER_LABELS[name],
                        secondary=PROVIDER_LABELS[order[i + 1]],
                    )
                )
    raise RuntimeError(tr("ai.no_providers"))


def needs_configuration(exc: Exception) -> bool:
    """¿El error se arregla en la ventana de Configuración (clave, URL, modelo)?"""
    if isinstance(exc, ValueError):
        return True
    text = str(exc).lower()
    return any(marker in text for marker in (
        "http 400", "http 401", "http 403", "http 404",
        "api key", "api_key", "permission", "not found", "no configurad", "not configured",
    ))
