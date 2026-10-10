"""Spec 11 §8: `JsonMunicipalityCatalog` carga `data/geo/municipalities.v1.json`, lo valida al
arrancar (fail-fast) y construye el índice en memoria. Sin SQL, sin red."""

import json
from pathlib import Path

from moveeasy.application.budget.ports import MunicipalityCatalog
from moveeasy.domain.exceptions import BudgetUnavailableError, InvalidMunicipalityCatalogError
from moveeasy.domain.geo import Municipality, MunicipalityIndex, validate_municipality_catalog

DEFAULT_MUNICIPALITIES_PATH = (
    Path(__file__).resolve().parents[3] / "data" / "geo" / "municipalities.v1.json"
)
MAX_CATALOG_BYTES = 8 * 1024 * 1024  # ~8 100 municipios con variantes caben de sobra


class MunicipalityCatalogLoadError(Exception):
    """No se pudo cargar el catálogo. El mensaje nombra el municipio y el campo."""


class JsonMunicipalityCatalog(MunicipalityCatalog):
    def __init__(self, path: Path = DEFAULT_MUNICIPALITIES_PATH) -> None:
        try:
            if path.stat().st_size > MAX_CATALOG_BYTES:
                raise MunicipalityCatalogLoadError(
                    f"{path.name}: supera {MAX_CATALOG_BYTES // 1024} KB"
                )
            data = validate_municipality_catalog(json.loads(path.read_text("utf-8")))
        except (OSError, ValueError) as error:  # JSON roto, fichero ausente o regla incumplida
            if isinstance(error, InvalidMunicipalityCatalogError | MunicipalityCatalogLoadError):
                raise MunicipalityCatalogLoadError(f"{path.name}: {error}") from error
            raise MunicipalityCatalogLoadError(
                f"{path.name}: no se pudo leer ({type(error).__name__})"
            ) from error
        self._data = data
        self._index = MunicipalityIndex(data.municipalities)

    @property
    def synthetic(self) -> bool:
        return self._data.synthetic

    @property
    def version(self) -> int:
        return self._data.catalog_version

    @property
    def attribution(self) -> str:
        return self._data.attribution

    def __len__(self) -> int:
        return len(self._index)

    def get(self, ine_code: str) -> Municipality:
        return self._index.get(ine_code)

    def browse(self, limit: int) -> list[Municipality]:
        return self._index.browse(limit)

    def search(self, query: str, limit: int) -> list[Municipality]:
        return self._index.search(query, limit)


class UnavailableMunicipalityCatalog(MunicipalityCatalog):
    """Sin catálogo utilizable (de prueba en pro): el presupuesto no está disponible."""

    @property
    def synthetic(self) -> bool:
        return False

    @property
    def attribution(self) -> str:
        return ""

    def browse(self, limit: int) -> list[Municipality]:
        raise BudgetUnavailableError("Catálogo de municipios no disponible")

    def get(self, ine_code: str) -> Municipality:
        raise BudgetUnavailableError("Catálogo de municipios no disponible")

    def search(self, query: str, limit: int) -> list[Municipality]:
        raise BudgetUnavailableError("Catálogo de municipios no disponible")
