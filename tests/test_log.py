"""Registro de errores: privacidad, rotación, deduplicación y diagnóstico."""

import logging
import os
import sys
import threading
from unittest.mock import MagicMock

import pytest
import requests

from escriba.core import log


@pytest.fixture
def log_file(tmp_path, monkeypatch):
    path = tmp_path / "cfg" / "escriba.log"
    monkeypatch.setattr(log, "CONFIG_DIR", str(path.parent))
    monkeypatch.setattr(log, "LOG_FILE", str(path))
    monkeypatch.setattr(log, "CRASH_FILE", str(path.parent / "crash.log"))
    monkeypatch.setattr(log, "_enable_crash_log", lambda: None)
    monkeypatch.setattr(sys, "excepthook", sys.excepthook)
    monkeypatch.setattr(threading, "excepthook", threading.excepthook)
    log._recent.clear()
    before = list(log._logger.handlers)
    log.setup_logging()
    yield path
    for handler in log._logger.handlers[:]:
        if handler not in before:
            handler.close()
            log._logger.removeHandler(handler)
    log._recent.clear()


def _raise_and_log(exc, cause=None):
    try:
        raise exc from cause
    except Exception:
        log.log_exception()


def test_log_never_contains_messages_that_may_quote_user_text(log_file):
    response = MagicMock(status_code=400, text="mi texto privado")
    http = requests.exceptions.HTTPError("mi texto privado", response=response)
    _raise_and_log(RuntimeError("HTTP 400: mi texto privado, clave AIzaSecreta"), cause=http)
    _raise_and_log(FileNotFoundError(2, "No such file", "/home/carlos/privado.txt"))

    content = log_file.read_text(encoding="utf-8")
    assert "privado" not in content and "AIza" not in content and "carlos" not in content
    assert "RuntimeError" in content
    assert "HTTPError (HTTP 400)" in content  # la causa sí ayuda a diagnosticar
    assert "FileNotFoundError (errno 2)" in content
    assert "test_log.py:" in content and "_raise_and_log" in content


def test_technical_messages_are_kept_but_quoted_values_are_hidden(log_file):
    _raise_and_log(AttributeError("module 'AppKit' has no attribute 'NSFoo'"))
    TclError = type("TclError", (Exception,), {})
    _raise_and_log(TclError('expected integer but got "lo que escribí"'))
    _raise_and_log(TclError('bad window path name ".!toplevel.!frame"'))

    content = log_file.read_text(encoding="utf-8")
    assert "NSFoo" in content
    assert "lo que escribí" not in content
    assert ".!toplevel.!frame" in content


def test_repeated_error_is_logged_once_per_window(log_file, monkeypatch):
    now = [1000.0]
    monkeypatch.setattr(log.time, "monotonic", lambda: now[0])
    for _ in range(5):
        _raise_and_log(ValueError("x"))
    assert log_file.read_text(encoding="utf-8").count("ValueError") == 1
    now[0] += log._REPEAT_WINDOW_S + 1
    _raise_and_log(ValueError("x"))
    assert log_file.read_text(encoding="utf-8").count("ValueError") == 2


@pytest.mark.skipif(os.name == "nt", reason="Permisos POSIX")
def test_log_file_is_private(log_file):
    assert os.stat(log_file).st_mode & 0o777 == 0o600


def test_uncaught_thread_and_tk_errors_are_logged(log_file, monkeypatch):
    monkeypatch.setattr(threading, "__excepthook__", lambda args: None)

    def boom():
        raise KeyError("dato del usuario")

    thread = threading.Thread(target=boom)
    thread.start()
    thread.join()

    previous = MagicMock()
    root = MagicMock(report_callback_exception=previous)
    log.install_tk_hook(root)
    exc = ZeroDivisionError("x")
    root.report_callback_exception(type(exc), exc, None)

    content = log_file.read_text(encoding="utf-8")
    assert "ERROR KeyError" in content and "dato del usuario" not in content
    assert "ERROR ZeroDivisionError" in content
    previous.assert_called_once()


def test_unwritable_folder_does_not_break_the_app(tmp_path, monkeypatch):
    blocker = tmp_path / "archivo"
    blocker.write_text("x")
    monkeypatch.setattr(log, "CONFIG_DIR", str(blocker / "sub"))
    monkeypatch.setattr(log, "LOG_FILE", str(blocker / "sub" / "escriba.log"))
    monkeypatch.setattr(sys, "excepthook", sys.excepthook)
    monkeypatch.setattr(threading, "excepthook", threading.excepthook)
    log.setup_logging()
    log.log_event("sigue viva")


def test_diagnostic_report_hides_home_folder(log_file, monkeypatch):
    home = str(log_file.parent)
    monkeypatch.setattr(log.os.path, "expanduser", lambda p: home)
    log.log_event("prueba", logging.INFO)
    log_file.with_name("crash.log").write_text(f'File "{home}/x.py", line 1', encoding="utf-8")

    report = log.diagnostic_report({"Provider": "gemini"})
    assert log.APP_VERSION in report and "Provider: gemini" in report
    assert "INFO prueba" in report
    assert home not in report and '"~/x.py"' in report


def test_every_escriba_module_is_bundled():
    spec = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "Escriba.spec")
    with open(spec, encoding="utf-8") as f:
        assert "'escriba.core.log'" in f.read()
