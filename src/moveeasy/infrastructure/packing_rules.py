import json
from decimal import Decimal
from pathlib import Path
from typing import Annotated, Any

from pydantic import (
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    StrictBool,
    StrictStr,
    ValidationError,
)

from moveeasy.application.ports import PackingRulesRepository
from moveeasy.domain.catalog import Catalog
from moveeasy.domain.enums import BoxSize, ContentKind, ContentLevel, ItemCategory, RoomType
from moveeasy.domain.exceptions import InvalidPackingRulesError
from moveeasy.domain.packing import (
    BoxSpec,
    ContentRule,
    KindPacking,
    MaterialRules,
    PackingRules,
)
from moveeasy.infrastructure.catalog import DEFAULT_CATALOG_PATH

DEFAULT_PACKING_RULES_PATH = DEFAULT_CATALOG_PATH.parent / "packing_rules.json"
_MAX_KEYS_IN_MESSAGE = 20


class PackingRulesLoadError(Exception):
    """Las reglas no se pudieron cargar o son inconsistentes: la aplicación no debe arrancar."""


class RulesCatalogMismatchError(PackingRulesLoadError):
    """Las reglas referencian claves que no existen en el catálogo de la spec 01."""


def _json_number(value: object) -> object:
    # Solo números JSON: ni cadenas ("0.85"), ni booleanos, ni NaN/Infinity (llegan como float).
    if isinstance(value, bool) or not isinstance(value, int | Decimal):
        raise ValueError("debe ser un número JSON")
    return value


Number = Annotated[Decimal, BeforeValidator(_json_number)]
Side = Annotated[int, Field(strict=True, gt=0)]


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")  # un campo desconocido invalida el fichero


class _BoxModel(_Strict):
    volume_m3: Number
    dimensions_cm: Annotated[list[Side], Field(min_length=3, max_length=3)]  # informativo


class _KindModel(_Strict):
    box: BoxSize
    fragile: StrictBool


class _ContentModel(_Strict):
    kind: ContentKind
    volume_m3: Number


class _MaterialsModel(_Strict):
    cinta_adhesiva_boxes_per_roll: Number
    rotulador_boxes_per_unit: Number
    etiqueta_per_box: Number
    plastico_burbuja_units_per_roll: Number
    papel_embalar_kg_per_fragile_box: Number
    film_estirable_furniture_units_per_roll: Number
    manta_proteccion_min_unit_volume_m3: Number
    manta_proteccion_per_item: Number
    cantonera_per_fragile_item: Number


class _RulesFileModel(_Strict):
    version: StrictStr
    fill_factor: Number
    safety_margin: Number
    boxes: dict[BoxSize, _BoxModel]
    level_multipliers: dict[ContentLevel, Number]
    kind_packing: dict[ContentKind, _KindModel]
    item_contents: dict[str, list[_ContentModel]]
    room_base_contents: dict[RoomType, list[_ContentModel]]
    materials: _MaterialsModel
    # Spec 06 RN-19 (opcional: las reglas de la spec 02 v1.0.0 no lo llevan)
    category_content_kinds: dict[ItemCategory, ContentKind] = Field(default_factory=dict)


def _no_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:  # json.loads se quedaría en silencio con la última
            raise ValueError(f"clave duplicada en el JSON: {key!r}")
        result[key] = value
    return result


def _reject_constant(name: str) -> Any:
    raise ValueError(f"constante no permitida en el JSON: {name}")


def _to_domain(file: _RulesFileModel) -> PackingRules:
    m = file.materials
    return PackingRules(
        version=file.version,
        boxes={size: BoxSpec(size, box.volume_m3) for size, box in file.boxes.items()},
        fill_factor=file.fill_factor,
        safety_margin=file.safety_margin,
        level_multipliers=dict(file.level_multipliers),
        kind_packing={k: KindPacking(v.box, v.fragile) for k, v in file.kind_packing.items()},
        item_contents={
            key: tuple(ContentRule(c.kind, c.volume_m3) for c in rules)
            for key, rules in file.item_contents.items()
        },
        room_base_contents={
            room: tuple(ContentRule(c.kind, c.volume_m3) for c in rules)
            for room, rules in file.room_base_contents.items()
        },
        category_content_kinds=dict(file.category_content_kinds),
        material_rules=MaterialRules(
            cinta_boxes_per_roll=m.cinta_adhesiva_boxes_per_roll,
            rotulador_boxes_per_unit=m.rotulador_boxes_per_unit,
            etiquetas_per_box=m.etiqueta_per_box,
            burbuja_units_per_roll=m.plastico_burbuja_units_per_roll,
            papel_kg_per_fragile_box=m.papel_embalar_kg_per_fragile_box,
            film_furniture_units_per_roll=m.film_estirable_furniture_units_per_roll,
            manta_min_unit_volume_m3=m.manta_proteccion_min_unit_volume_m3,
            mantas_per_item=m.manta_proteccion_per_item,
            cantoneras_per_fragile_item=m.cantonera_per_fragile_item,
        ),
    )


def _describe(exc: Exception) -> str:
    """Qué falló, sin volcar valores del fichero (solo rutas de campos y tipos de error)."""
    if isinstance(exc, ValidationError):
        problems = [
            f"{'.'.join(str(part) for part in e['loc']) or '<raíz>'} ({e['type']})"
            for e in exc.errors(include_input=False, include_url=False)
        ]
        shown = "; ".join(problems[:5]) + ("; ..." if len(problems) > 5 else "")
        return f"campos inválidos: {shown}"
    if isinstance(exc, json.JSONDecodeError):
        return f"JSON mal formado (línea {exc.lineno})"
    if isinstance(exc, OSError):
        return "no se pudo leer el fichero"
    return str(exc)  # ValueError de dominio o del hook de claves duplicadas: ya es descriptivo


class JsonPackingRulesRepository(PackingRulesRepository):
    """Carga y valida las reglas una sola vez (en el constructor) y las sirve desde memoria."""

    def __init__(self, path: Path = DEFAULT_PACKING_RULES_PATH) -> None:
        self._rules = self._load(Path(path))

    def get_rules(self) -> PackingRules:
        return self._rules

    @staticmethod
    def _load(path: Path) -> PackingRules:
        try:
            raw = json.loads(
                path.read_text(encoding="utf-8"),
                parse_float=Decimal,  # los decimales no pasan nunca por float
                parse_constant=_reject_constant,
                object_pairs_hook=_no_duplicate_keys,
            )
            return _to_domain(_RulesFileModel.model_validate(raw))
        except (
            OSError,
            ValueError,
            InvalidPackingRulesError,
        ) as exc:  # ValidationError es ValueError
            raise PackingRulesLoadError(
                f"Reglas de embalaje inválidas o ilegibles ({path.name}): {_describe(exc)}"
            ) from exc


def ensure_rules_match_catalog(rules: PackingRules, catalog: Catalog) -> None:
    """Validación cruzada de arranque: toda clave de `item_contents` existe en el catálogo."""
    unknown = sorted(key for key in rules.item_contents if key not in catalog)
    if unknown:
        shown = ", ".join(repr(k) for k in unknown[:_MAX_KEYS_IN_MESSAGE])
        extra = f" (y {len(unknown) - _MAX_KEYS_IN_MESSAGE} más)" if len(unknown) > 20 else ""
        raise RulesCatalogMismatchError(
            f"item_contents referencia claves que no existen en el catálogo "
            f"{catalog.version}: [{shown}]{extra}"
        )
