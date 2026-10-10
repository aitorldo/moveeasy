import json
import logging

from moveeasy.infrastructure.logging import JsonFormatter


def test_json_formatter_outputs_json_with_basic_fields():
    rec = logging.LogRecord("moveeasy", logging.INFO, __file__, 1, "hola %s", ("mundo",), None)
    data = json.loads(JsonFormatter().format(rec))
    assert data["level"] == "INFO"
    assert data["message"] == "hola mundo"
    assert data["logger"] == "moveeasy"
    assert "timestamp" in data


def test_json_formatter_does_not_leak_traceback_args_or_secrets():
    try:
        raise ValueError("boom")
    except ValueError:
        import sys

        rec = logging.LogRecord("x", logging.ERROR, __file__, 1, "fallo", None, sys.exc_info())
    data = json.loads(JsonFormatter().format(rec))
    assert data["exc_type"] == "ValueError"
    assert "Traceback" not in json.dumps(data)


def test_plain_formatter_is_human_readable_and_not_json():
    import json as _json

    from moveeasy.infrastructure.logging import PlainFormatter

    rec = logging.LogRecord("moveeasy.x", logging.WARNING, __file__, 1, "hola %s", ("dev",), None)
    line = PlainFormatter().format(rec)
    assert "WARNING" in line and "moveeasy.x" in line and "hola dev" in line
    with __import__("pytest").raises(_json.JSONDecodeError):
        _json.loads(line)


def test_plain_formatter_does_not_leak_tracebacks():
    import sys

    from moveeasy.infrastructure.logging import PlainFormatter

    try:
        raise ValueError("boom con secreto")
    except ValueError:
        rec = logging.LogRecord("x", logging.ERROR, __file__, 1, "fallo", None, sys.exc_info())
    line = PlainFormatter().format(rec)
    assert "ValueError" in line
    assert "Traceback" not in line and "boom con secreto" not in line


def test_dev_logs_plain_at_debug_and_pro_logs_json_at_info(capsys):
    from moveeasy.infrastructure.config import Settings
    from moveeasy.main import create_app
    from tests.settings_helpers import pro_settings

    create_app(Settings(app_env="dev"))
    assert logging.getLogger().level == logging.DEBUG
    logging.getLogger("moveeasy.test").debug("linea de dev")
    out = capsys.readouterr().out.strip().splitlines()[-1]
    assert "linea de dev" in out and not out.startswith("{")

    create_app(pro_settings())
    assert logging.getLogger().level == logging.INFO
    logging.getLogger("moveeasy.test").info("linea de pro")
    out = capsys.readouterr().out.strip().splitlines()[-1]
    assert json.loads(out)["message"] == "linea de pro"
    logging.getLogger("moveeasy.test").debug("no sale en pro")
    assert "no sale en pro" not in capsys.readouterr().out


def test_uvicorn_lifecycle_lines_use_the_app_json_format_in_pro(capsys):
    # uvicorn configura su propio logger `uvicorn` (handler plano, propagate=False) antes de
    # importar la app: sin tocarlo, "Started server process" saldría en texto plano en pro.
    import logging.config

    from uvicorn.config import LOGGING_CONFIG

    from moveeasy.infrastructure.logging import configure_logging

    logging.config.dictConfig(LOGGING_CONFIG)
    configure_logging("INFO", json_format=True)
    logging.getLogger("uvicorn.error").info("Application startup complete.")
    lines = [line for line in capsys.readouterr().out.splitlines() if line.strip()]
    assert json.loads(lines[-1])["message"] == "Application startup complete."


def test_uvicorn_lifecycle_lines_are_plain_in_dev(capsys):
    import logging.config

    from uvicorn.config import LOGGING_CONFIG

    from moveeasy.infrastructure.logging import configure_logging

    logging.config.dictConfig(LOGGING_CONFIG)
    configure_logging("DEBUG", json_format=False)
    logging.getLogger("uvicorn.error").info("Started server process")
    line = capsys.readouterr().out.strip().splitlines()[-1]
    assert "Started server process" in line and not line.startswith("{")


def test_uvicorn_access_log_stays_disabled():
    from moveeasy.infrastructure.logging import configure_logging

    configure_logging("INFO", json_format=True)
    assert logging.getLogger("uvicorn.access").disabled is True  # rutas y query strings


def test_third_party_http_clients_do_not_log_request_urls(capsys):
    # httpx registra "HTTP Request: POST <url>" en INFO: una URL con secretos acabaría en el log
    from moveeasy.infrastructure.logging import configure_logging

    configure_logging("DEBUG", json_format=True)
    for name in ("httpx", "httpcore", "google_genai"):
        assert logging.getLogger(name).getEffectiveLevel() >= logging.WARNING, name
    logging.getLogger("httpx").info('HTTP Request: POST https://x.example/?key=SECRETO "200 OK"')
    logging.getLogger("httpcore.http11").debug("send_request_headers authorization=SECRETO")
    assert "SECRETO" not in capsys.readouterr().out


def test_third_party_warnings_still_get_through(capsys):
    from moveeasy.infrastructure.logging import configure_logging

    configure_logging("INFO", json_format=True)
    logging.getLogger("httpx").warning("algo va mal")
    assert "algo va mal" in capsys.readouterr().out


def test_pillow_debug_logs_are_silenced_because_they_dump_exif_values():
    """Spec 10 §5.5.7: Pillow en DEBUG vuelca cada etiqueta EXIF (marca, GPS...) al decodificar."""
    from moveeasy.infrastructure.logging import configure_logging

    configure_logging("DEBUG", json_format=False)
    assert logging.getLogger("PIL").getEffectiveLevel() >= logging.WARNING
    assert not logging.getLogger("PIL.TiffImagePlugin").isEnabledFor(logging.DEBUG)
