import json
import logging
import sys
from datetime import UTC, datetime


class JsonFormatter(logging.Formatter):
    """Una línea JSON por registro. Nunca vuelca trazas ni argumentos de excepción."""

    def format(self, record: logging.LogRecord) -> str:
        data = {
            "timestamp": datetime.fromtimestamp(record.created, UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        if record.exc_info and record.exc_info[0] is not None:
            data["exc_type"] = record.exc_info[0].__name__
        return json.dumps(data, ensure_ascii=False)


class PlainFormatter(logging.Formatter):
    """Legible para desarrollo. Igual que el JSON: nunca vuelca trazas ni argumentos."""

    def format(self, record: logging.LogRecord) -> str:
        line = (
            f"{self.formatTime(record, '%H:%M:%S')} {record.levelname:<8} "
            f"{record.name}: {record.getMessage()}"
        )
        if record.exc_info and record.exc_info[0] is not None:
            line += f" [{record.exc_info[0].__name__}]"
        return line


def configure_logging(level: str, json_format: bool = True) -> None:
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter() if json_format else PlainFormatter())
    root = logging.getLogger()
    root.handlers = [handler]
    root.setLevel(level)
    # Los clientes HTTP de terceros registran cada petición saliente con su URL en INFO: una URL
    # con secretos acabaría en el log. Solo se dejan pasar sus avisos y errores.
    # SQLAlchemy registra cada sentencia CON sus parámetros (emails, hashes) si el nivel es INFO.
    # Pillow, en DEBUG, vuelca cada etiqueta EXIF que lee (marca del móvil, coordenadas GPS...) al
    # decodificar una foto (spec 10 §5.5.7): los metadatos nunca deben llegar a un log.
    for name in ("httpx", "httpcore", "google_genai", "sqlalchemy", "asyncpg", "PIL"):
        logging.getLogger(name).setLevel(logging.WARNING)
    # uvicorn.access registra rutas y query strings; se silencia.
    logging.getLogger("uvicorn.access").disabled = True
    # uvicorn trae su propio handler en `uvicorn` (propagate=False): se quita para que las líneas
    # del ciclo de vida (uvicorn.error) pasen por el formato de la app (JSON en pro).
    for name in ("uvicorn", "uvicorn.error"):
        uvicorn_logger = logging.getLogger(name)
        uvicorn_logger.handlers = []
        uvicorn_logger.propagate = True
