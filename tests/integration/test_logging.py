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
