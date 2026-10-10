"""Catálogo de municipios y buscador (spec 11 §8). Puro: el JSON ya viene parseado.

La única información de ubicación del presupuesto es el municipio (código INE). Sin SQL, sin
direcciones y sin servicios externos: el índice vive en memoria. Falla con un mensaje que nombra el
municipio y el campo (fail-fast al arrancar y en CI).
"""

import math
import re
import unicodedata
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from moveeasy.domain.exceptions import (
    InvalidMunicipalityCatalogError,
    InvalidSearchQueryError,
    UnknownMunicipalityError,
)

INE_CODE = re.compile(r"[0-9]{5}")
PROVINCE_CODES = frozenset(f"{n:02d}" for n in range(1, 53))
# Límites de España incluyendo Baleares, Canarias, Ceuta y Melilla (grados)
LAT_RANGE = (27.4, 44.0)
LON_RANGE = (-18.5, 4.6)
MAX_NAME, MAX_VARIANTS, MAX_POPULATION = 120, 5, 20_000_000
MIN_QUERY, MAX_QUERY, MIN_LIMIT, MAX_LIMIT = 2, 60, 1, 10
MAX_BROWSE = 50  # lista desplegable sin texto: los más poblados primero
MAX_RAW_QUERY = 200  # antes de normalizar: acota el trabajo de normalización
EARTH_RADIUS_KM = 6371.0088

_KEYS = {
    "ine_code", "name", "name_variants", "province_code", "province_name",
    "autonomous_community", "lat", "lon", "population",
}  # fmt: skip
_SEPARATORS = re.compile(r"[\s\-_'’`´·.,;:/()]+")


def normalize(text: str) -> str:
    """NFKD, minúsculas, sin diacríticos y sin signos: «Ávila» y «avila» coinciden."""
    decomposed = unicodedata.normalize("NFKD", text.casefold())
    letters = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    return _SEPARATORS.sub(" ", letters).strip()


@dataclass(frozen=True)
class Municipality:
    ine_code: str
    name: str
    name_variants: tuple[str, ...]
    province_code: str
    province_name: str
    autonomous_community: str
    lat: float
    lon: float
    population: int


@dataclass(frozen=True)
class MunicipalityCatalogData:
    catalog_version: int
    synthetic: bool
    source: str
    attribution: str
    municipalities: tuple[Municipality, ...]


def _text(where: str, value: Any, limit: int = MAX_NAME) -> str:
    if not isinstance(value, str) or not value.strip() or len(value) > limit:
        raise InvalidMunicipalityCatalogError(
            f"{where}: texto no vacío de hasta {limit} caracteres"
        )
    if any(ord(ch) < 32 for ch in value):
        raise InvalidMunicipalityCatalogError(f"{where}: sin caracteres de control")
    return value.strip()


def _number(where: str, value: Any, low: float, high: float) -> float:
    ok = isinstance(value, int | float) and not isinstance(value, bool) and math.isfinite(value)
    if not ok or not low <= value <= high:
        raise InvalidMunicipalityCatalogError(f"{where}: número en [{low}, {high}]")
    return float(value)


def _municipality(raw: Any, position: int) -> Municipality:
    where = f"municipio #{position}"
    if not isinstance(raw, dict) or set(raw) != _KEYS:
        raise InvalidMunicipalityCatalogError(f"{where}: campos exactos {sorted(_KEYS)}")
    code = raw["ine_code"]
    if not isinstance(code, str) or not INE_CODE.fullmatch(code):
        raise InvalidMunicipalityCatalogError(f"{where}: ine_code debe tener 5 dígitos")
    where = f"municipio {code}"
    province = raw["province_code"]
    if province not in PROVINCE_CODES or province != code[:2]:
        raise InvalidMunicipalityCatalogError(f"{where}: province_code debe ser {code[:2]} (01-52)")
    variants = raw["name_variants"]
    if not isinstance(variants, list) or len(variants) > MAX_VARIANTS:
        raise InvalidMunicipalityCatalogError(f"{where}: name_variants, hasta {MAX_VARIANTS}")
    population = raw["population"]
    if not isinstance(population, int) or isinstance(population, bool):
        raise InvalidMunicipalityCatalogError(f"{where}: population entero")
    if not 0 <= population <= MAX_POPULATION:
        raise InvalidMunicipalityCatalogError(f"{where}: population fuera de rango")
    return Municipality(
        ine_code=code,
        name=_text(f"{where}.name", raw["name"]),
        name_variants=tuple(_text(f"{where}.name_variants", v) for v in variants),
        province_code=province,
        province_name=_text(f"{where}.province_name", raw["province_name"]),
        autonomous_community=_text(f"{where}.autonomous_community", raw["autonomous_community"]),
        lat=_number(f"{where}.lat", raw["lat"], *LAT_RANGE),
        lon=_number(f"{where}.lon", raw["lon"], *LON_RANGE),
        population=population,
    )


def validate_municipality_catalog(raw: Any) -> MunicipalityCatalogData:
    expected = {"catalog_version", "synthetic", "source", "attribution", "municipalities"}
    if not isinstance(raw, dict) or set(raw) != expected:
        raise InvalidMunicipalityCatalogError(f"el catálogo lleva solo {sorted(expected)}")
    version = raw["catalog_version"]
    if not isinstance(version, int) or isinstance(version, bool) or version < 1:
        raise InvalidMunicipalityCatalogError("catalog_version: entero >= 1")
    if not isinstance(raw["synthetic"], bool):
        raise InvalidMunicipalityCatalogError("synthetic: booleano")
    entries = raw["municipalities"]
    if not isinstance(entries, list) or not entries:
        raise InvalidMunicipalityCatalogError("municipalities: lista no vacía")
    municipalities = tuple(_municipality(e, i) for i, e in enumerate(entries))
    seen: set[str] = set()
    for m in municipalities:
        if m.ine_code in seen:
            raise InvalidMunicipalityCatalogError(f"municipio {m.ine_code}: código duplicado")
        seen.add(m.ine_code)
    return MunicipalityCatalogData(
        catalog_version=version,
        synthetic=raw["synthetic"],
        source=_text("source", raw["source"], 300),
        attribution=_text("attribution", raw["attribution"], 400),
        municipalities=municipalities,
    )


class MunicipalityIndex:
    """Índice en memoria. Orden de las sugerencias: coincidencia por prefijo del nombre (o de una
    denominación cooficial) primero, luego por texto que empieza en una palabra (por ejemplo
    «la coruña» en «A Coruña»); en cada grupo, población
    descendente y después orden alfabético estable."""

    def __init__(self, municipalities: Sequence[Municipality]) -> None:
        self._by_code: Mapping[str, Municipality] = {m.ine_code: m for m in municipalities}
        self._entries = tuple(
            (m, tuple(normalize(n) for n in (m.name, *m.name_variants))) for m in municipalities
        )

    def __len__(self) -> int:
        return len(self._by_code)

    def get(self, ine_code: str) -> Municipality:
        found = self._by_code.get(ine_code) if isinstance(ine_code, str) else None
        if found is None:
            raise UnknownMunicipalityError("Municipio desconocido")
        return found

    def browse(self, limit: int) -> list[Municipality]:
        """Lista desplegable sin texto: los más poblados primero, luego alfabético."""
        if not isinstance(limit, int) or isinstance(limit, bool) or not 1 <= limit <= MAX_BROWSE:
            raise InvalidSearchQueryError("Límite no válido")
        ordered = sorted(
            (m for m, _ in self._entries),
            key=lambda m: (-m.population, normalize(m.name), m.ine_code),
        )
        return ordered[:limit]

    def search(self, query: str, limit: int) -> list[Municipality]:
        if not isinstance(query, str) or len(query) > MAX_RAW_QUERY:
            raise InvalidSearchQueryError("Texto de búsqueda no válido")
        if (
            not isinstance(limit, int)
            or isinstance(limit, bool)
            or not MIN_LIMIT <= limit <= MAX_LIMIT
        ):
            raise InvalidSearchQueryError("Límite no válido")
        needle = normalize(query)
        if not MIN_QUERY <= len(needle) <= MAX_QUERY:
            raise InvalidSearchQueryError("Texto de búsqueda no válido")
        ranked: list[tuple[int, int, str, str, Municipality]] = []
        for m, names in self._entries:
            tier = _tier(needle, names)
            if tier is not None:
                ranked.append((tier, -m.population, normalize(m.name), m.ine_code, m))
        ranked.sort(key=lambda r: r[:4])
        return [r[4] for r in ranked[:limit]]


def _tier(needle: str, names: Sequence[str]) -> int | None:
    best: int | None = None
    for name in names:
        if name.startswith(needle):
            return 0
        if best is None and f" {needle}" in f" {name}":  # empieza en el límite de una palabra
            best = 1
    return best


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Distancia en línea recta (círculo máximo) en km. Sin librerías geográficas."""
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dphi, dlambda = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dlambda / 2) ** 2
    return 2 * EARTH_RADIUS_KM * math.asin(math.sqrt(min(1.0, a)))
