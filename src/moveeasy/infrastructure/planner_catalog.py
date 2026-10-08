"""Spec 09 §7: `JsonTaskCatalog` carga `data/planner/task_catalog.v1.json` y lo valida al arrancar
(fail-fast, CA-12). `guide_topic` se comprueba contra los ids reales del corpus del asistente."""

import json
from pathlib import Path

from moveeasy.application.ports import TaskCatalogRepository
from moveeasy.domain.exceptions import InvalidTaskCatalogError
from moveeasy.domain.planner import TaskCatalog
from moveeasy.domain.planner_catalog import validate_task_catalog
from moveeasy.infrastructure.knowledge_files import FileKnowledgeSource

DEFAULT_TASK_CATALOG_PATH = (
    Path(__file__).resolve().parents[3] / "data" / "planner" / "task_catalog.v1.json"
)
MAX_CATALOG_BYTES = 512 * 1024


class TaskCatalogLoadError(Exception):
    """No se pudo cargar el catálogo. El mensaje nombra la tarea y el campo, sin contenido ajeno."""


class JsonTaskCatalog(TaskCatalogRepository):
    def __init__(
        self,
        path: Path = DEFAULT_TASK_CATALOG_PATH,
        knowledge_source: FileKnowledgeSource | None = None,
    ) -> None:
        topics = {d.document_id for d in (knowledge_source or FileKnowledgeSource()).load_all()}
        try:
            if path.stat().st_size > MAX_CATALOG_BYTES:
                raise TaskCatalogLoadError(f"{path.name}: supera {MAX_CATALOG_BYTES // 1024} KB")
            raw = json.loads(path.read_text("utf-8"))
            self._catalog = validate_task_catalog(raw, topics)
        except (OSError, ValueError) as error:  # JSON roto, fichero ausente o regla incumplida
            if isinstance(error, InvalidTaskCatalogError | TaskCatalogLoadError):
                raise TaskCatalogLoadError(f"{path.name}: {error}") from error
            raise TaskCatalogLoadError(
                f"{path.name}: no se pudo leer ({type(error).__name__})"
            ) from error

    def get_catalog(self) -> TaskCatalog:
        return self._catalog
