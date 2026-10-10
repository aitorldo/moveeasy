"""Tarifario del presupuesto orientativo (spec 11 §9 y Anexo A). Puro: el JSON ya viene parseado.

Los precios son DATOS, no código: este módulo solo define el formato y las reglas de validación
(fail-fast al arrancar y en CI). Falla con un mensaje que nombra el parámetro. Las tarifas
unitarias son `Decimal` en euros con hasta 4 decimales; las partidas se calculan en céntimos
enteros (`domain/budget.py`, D13).
"""

import re
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Any

from moveeasy.domain.exceptions import InvalidTariffError

MATERIAL_CATEGORIES = ("packing_materials", "furniture_protection")
# Códigos que se VALORAN (9): cajas por tamaño y los materiales del plan de 02/06 con precio.
REQUIRED_MATERIALS = (
    "caja_pequena", "caja_mediana", "caja_grande", "papel_embalar", "cinta_adhesiva",
    "plastico_burbuja", "film_estirable", "manta_proteccion", "cantonera",
)  # fmt: skip
# Rotulador y etiquetas no se valoran, pero un tarifario puede incluirlos.
OPTIONAL_MATERIALS = ("rotulador", "etiqueta")
BAND_IDS_FIRST = "local"
MAX_DECIMALS = 4
MAX_TEXT = 200
_ID = re.compile(r"[A-Za-z][A-Za-z0-9_]{0,29}")
_PROVINCE = re.compile(r"[0-9]{2}")

TOP_KEYS = {"tariff_version", "synthetic", "currency", "prices_include_vat", "sources", "params"}
PARAM_KEYS = {"volume_uncertainty_pct", "distance", "materials", "company", "diy", "zones"}


@dataclass(frozen=True)
class PriceRange:
    """Tarifa unitaria con rango. Siempre `min ≤ typical ≤ max`."""

    min: Decimal
    typical: Decimal
    max: Decimal

    def series(self, name: str) -> Decimal:
        return {"min": self.min, "typical": self.typical, "max": self.max}[name]


@dataclass(frozen=True)
class Source:
    id: str
    kind: str
    collected_at: date
    note: str


@dataclass(frozen=True)
class Scalar:
    value: Decimal
    assumption: bool
    source_ids: tuple[str, ...]


@dataclass(frozen=True)
class Priced:
    """Una tarifa con su unidad, fuentes y marca de supuesto."""

    price: PriceRange
    unit: str
    source_ids: tuple[str, ...]
    assumption: bool


@dataclass(frozen=True)
class MaterialPrice:
    code: str
    category: str
    unit: str
    reference_product: str
    price: PriceRange
    source_ids: tuple[str, ...]
    assumption: bool


@dataclass(frozen=True)
class DistanceBand:
    id: str
    max_km: int | None  # None: sin tope (última banda)


@dataclass(frozen=True)
class BandPrices:
    min_job: Priced
    fixed: Priced
    per_m3: Priced


@dataclass(frozen=True)
class CompanyParams:
    per_band: Mapping[str, BandPrices]
    packing_per_m3: Priced
    assembly_per_m3: Priced
    stairs_per_floor_per_m3: Priced


@dataclass(frozen=True)
class Van:
    id: str
    capacity_m3: Decimal
    daily_rate: Priced
    km_included_per_day: int
    extra_km: Priced


@dataclass(frozen=True)
class DiyParams:
    vans: tuple[Van, ...]
    fill_factor: Scalar
    productivity_m3_per_person_hour: Scalar
    hours_per_day: Scalar
    avg_speed_kmh: Scalar
    local_km_default: Scalar
    fuel_price_l: Priced
    consumption_l100: Priced
    helper_hourly_rate: Priced
    helper_min_hours: Scalar
    max_loads: Scalar


@dataclass(frozen=True)
class Tariff:
    version: int
    synthetic: bool
    sources: Mapping[str, Source]
    volume_uncertainty_pct: Decimal
    road_factor: Scalar
    local_max_km: int
    bands: tuple[DistanceBand, ...]
    materials: Mapping[str, MaterialPrice]
    company: CompanyParams
    diy: DiyParams
    zone_default: PriceRange
    zones_by_province: Mapping[str, PriceRange]
    used_source_ids: frozenset[str]

    @property
    def collected_from(self) -> date:
        return min(self._dates())

    @property
    def collected_to(self) -> date:
        return max(self._dates())

    def oldest_used(self) -> date:
        """Fecha del dato más antiguo USADO (5.10); sin fuentes usadas, la más antigua."""
        return min(self._dates())

    def _dates(self) -> list[date]:
        used = [self.sources[i].collected_at for i in self.used_source_ids if i in self.sources]
        return used or [s.collected_at for s in self.sources.values()]


# --- ayudas de validación ---------------------------------------------------------------------


def _fail(where: str, message: str) -> InvalidTariffError:
    return InvalidTariffError(f"{where}: {message}")


def _dict(
    where: str, raw: Any, keys: set[str] | None = None, optional: set[str] | None = None
) -> dict[str, Any]:
    if not isinstance(raw, dict):
        raise _fail(where, "debe ser un objeto")
    if keys is not None:
        allowed = keys | (optional or set())
        if not keys <= set(raw) or not set(raw) <= allowed:
            raise _fail(where, f"campos esperados {sorted(keys)}")
    return raw


def _decimal(
    where: str,
    raw: Any,
    *,
    low: Decimal | None = Decimal(0),
    high: Decimal | None = None,
    strict_low: bool = False,
) -> Decimal:
    if (
        isinstance(raw, bool)
        or not isinstance(raw, int | float | Decimal | str)
        or isinstance(raw, str)
    ):
        raise _fail(where, "debe ser un número")
    try:
        value = Decimal(str(raw))
    except InvalidOperation:
        raise _fail(where, "debe ser un número") from None
    if not value.is_finite():
        raise _fail(where, "debe ser un número finito")
    exponent = value.as_tuple().exponent
    if isinstance(exponent, int) and -exponent > MAX_DECIMALS:
        raise _fail(where, f"hasta {MAX_DECIMALS} decimales")
    if low is not None and (value <= low if strict_low else value < low):
        raise _fail(where, f"debe ser {'mayor que' if strict_low else 'al menos'} {low}")
    if high is not None and value > high:
        raise _fail(where, f"debe ser como máximo {high}")
    return value


def _int(where: str, raw: Any, low: int, high: int) -> int:
    if isinstance(raw, bool) or not isinstance(raw, int) or not low <= raw <= high:
        raise _fail(where, f"entero entre {low} y {high}")
    return raw


def _text(where: str, raw: Any) -> str:
    if not isinstance(raw, str) or not raw.strip() or len(raw) > MAX_TEXT:
        raise _fail(where, f"texto no vacío de hasta {MAX_TEXT} caracteres")
    if any(ord(ch) < 32 for ch in raw):
        raise _fail(where, "sin caracteres de control")
    return raw.strip()


def _range(
    where: str, raw: Any, *, low: Decimal = Decimal(0), strict_low: bool = False
) -> PriceRange:
    data = _dict(where, raw)
    for key in ("min", "typical", "max"):
        if key not in data:
            raise _fail(where, f"falta {key}")
    low_v, typical, high_v = (
        _decimal(f"{where}.{k}", data[k], low=low, strict_low=strict_low)
        for k in ("min", "typical", "max")
    )
    if not low_v <= typical <= high_v:
        raise _fail(where, "debe cumplirse min ≤ typical ≤ max")
    return PriceRange(low_v, typical, high_v)


def _source_ids(
    where: str, raw: Any, sources: Mapping[str, Source], used: set[str], *, required: bool
) -> tuple[str, ...]:
    if raw is None:
        raw = []
    if not isinstance(raw, list) or any(not isinstance(i, str) for i in raw):
        raise _fail(where, "source_ids debe ser una lista de ids")
    if required and not raw:
        raise _fail(where, "source_ids obligatorio cuando no es un supuesto")
    for source_id in raw:
        if source_id not in sources:
            raise _fail(where, f"fuente inexistente {source_id!r}")
        used.add(source_id)
    return tuple(raw)


def _priced(where: str, raw: Any, sources: Mapping[str, Source], used: set[str]) -> Priced:
    data = _dict(where, raw)
    assumption = data.get("assumption", False)
    if not isinstance(assumption, bool):
        raise _fail(f"{where}.assumption", "booleano")
    return Priced(
        price=_range(where, data),
        unit=_text(f"{where}.unit", data.get("unit")),
        source_ids=_source_ids(
            f"{where}.source_ids", data.get("source_ids"), sources, used, required=not assumption
        ),
        assumption=assumption,
    )


def _scalar(
    where: str, raw: Any, sources: Mapping[str, Source], used: set[str], **limits: Any
) -> Scalar:
    data = _dict(where, raw)
    if "value" not in data:
        raise _fail(where, "falta value")
    assumption = data.get("assumption", False)
    if not isinstance(assumption, bool):
        raise _fail(f"{where}.assumption", "booleano")
    return Scalar(
        value=_decimal(f"{where}.value", data["value"], **limits),
        assumption=assumption,
        source_ids=_source_ids(
            f"{where}.source_ids", data.get("source_ids"), sources, used, required=not assumption
        ),
    )


def _date(where: str, raw: Any, today: date) -> date:
    try:
        parsed = date.fromisoformat(raw) if isinstance(raw, str) else None
    except ValueError:
        parsed = None
    if parsed is None:
        raise _fail(where, "fecha AAAA-MM-DD válida")
    if parsed > today:
        raise _fail(where, "la fecha no puede ser futura")
    return parsed


# --- bloques ------------------------------------------------------------------------------------


def _sources(raw: Any, today: date) -> dict[str, Source]:
    if not isinstance(raw, list) or not raw:
        raise _fail("sources", "lista no vacía")
    found: dict[str, Source] = {}
    for position, item in enumerate(raw):
        where = f"sources[{position}]"
        data = _dict(where, item, {"id", "kind", "collected_at", "note"})
        source_id = data["id"]
        if not isinstance(source_id, str) or not _ID.fullmatch(source_id):
            raise _fail(f"{where}.id", "identificador simple (letras, dígitos, _)")
        if source_id in found:
            raise _fail(where, f"id duplicado {source_id!r}")
        found[source_id] = Source(
            source_id,
            _text(f"{where}.kind", data["kind"]),
            _date(f"{where}.collected_at", data["collected_at"], today),
            _text(f"{where}.note", data["note"]),
        )
    return found


def _distance(
    raw: Any, sources: Mapping[str, Source], used: set[str]
) -> tuple[Scalar, int, tuple[DistanceBand, ...]]:
    data = _dict("distance", raw, {"road_factor", "local_max_km", "bands"})
    road = _scalar("distance.road_factor", data["road_factor"], sources, used, low=Decimal(1))
    local_max = _int("distance.local_max_km", data["local_max_km"], 1, 200)
    bands_raw = data["bands"]
    if not isinstance(bands_raw, list) or len(bands_raw) < 2:
        raise _fail("distance.bands", "al menos dos bandas")
    bands: list[DistanceBand] = []
    previous = 0
    for position, item in enumerate(bands_raw):
        where = f"distance.bands[{position}]"
        band = _dict(where, item, {"id", "max_km"})
        band_id = band["id"]
        if (
            not isinstance(band_id, str)
            or not _ID.fullmatch(band_id)
            or band_id in {b.id for b in bands}
        ):
            raise _fail(f"{where}.id", "identificador simple y único")
        last = position == len(bands_raw) - 1
        max_km = band["max_km"]
        if last:
            if max_km is not None:
                raise _fail(where, "la última banda no tiene tope (max_km null)")
        else:
            max_km = _int(f"{where}.max_km", max_km, 1, 100_000)
            if max_km <= previous:
                raise _fail(where, "las bandas deben ser contiguas y crecientes")
            previous = max_km
        bands.append(DistanceBand(band_id, max_km))
    if bands[0].id != BAND_IDS_FIRST or bands[0].max_km != local_max:
        raise _fail(
            "distance.bands", f"la primera banda es '{BAND_IDS_FIRST}' y su max_km es local_max_km"
        )
    return road, local_max, tuple(bands)


def _materials(raw: Any, sources: Mapping[str, Source], used: set[str]) -> dict[str, MaterialPrice]:
    data = _dict("materials", raw)
    unknown = set(data) - set(REQUIRED_MATERIALS) - set(OPTIONAL_MATERIALS)
    if unknown:
        raise _fail("materials", f"códigos desconocidos {sorted(unknown)}")
    missing = [c for c in REQUIRED_MATERIALS if c not in data]
    if missing:
        raise _fail("materials", f"faltan precios de {missing}")
    result: dict[str, MaterialPrice] = {}
    for code, item in data.items():
        where = f"materials.{code}"
        entry = _dict(where, item)
        category = entry.get("category")
        if category not in MATERIAL_CATEGORIES:
            raise _fail(f"{where}.category", f"debe ser uno de {list(MATERIAL_CATEGORIES)}")
        priced = _priced(where, entry, sources, used)
        result[code] = MaterialPrice(
            code,
            category,
            priced.unit,
            _text(f"{where}.reference_product", entry.get("reference_product")),
            priced.price,
            priced.source_ids,
            priced.assumption,
        )
    return result


def _company(
    raw: Any, band_ids: tuple[str, ...], sources: Mapping[str, Source], used: set[str]
) -> CompanyParams:
    data = _dict(
        "company", raw, {"per_band", "packing_per_m3", "assembly_per_m3", "stairs_per_floor_per_m3"}
    )
    per_band_raw = _dict("company.per_band", data["per_band"])
    if set(per_band_raw) != set(band_ids):
        raise _fail("company.per_band", f"debe tener exactamente las bandas {list(band_ids)}")
    per_band = {
        band: BandPrices(
            **{
                key: _priced(
                    f"company.per_band.{band}.{key}",
                    _dict(
                        f"company.per_band.{band}",
                        per_band_raw[band],
                        {"min_job", "fixed", "per_m3"},
                    )[key],
                    sources,
                    used,
                )
                for key in ("min_job", "fixed", "per_m3")
            }
        )
        for band in band_ids
    }
    # Monotonía con la distancia (v1.1): ningún parámetro decrece de una banda a la siguiente
    for key in ("min_job", "fixed", "per_m3"):
        for series in ("min", "typical", "max"):
            values = [getattr(per_band[b], key).price.series(series) for b in band_ids]
            if any(later < earlier for earlier, later in zip(values, values[1:], strict=False)):
                raise _fail(f"company.per_band.*.{key}", f"{series} no puede decrecer entre bandas")
    return CompanyParams(
        per_band,
        _priced("company.packing_per_m3", data["packing_per_m3"], sources, used),
        _priced("company.assembly_per_m3", data["assembly_per_m3"], sources, used),
        _priced("company.stairs_per_floor_per_m3", data["stairs_per_floor_per_m3"], sources, used),
    )


def _vans(raw: Any, sources: Mapping[str, Source], used: set[str]) -> tuple[Van, ...]:
    if not isinstance(raw, list) or not raw:
        raise _fail("diy.vans", "al menos una furgoneta")
    vans: list[Van] = []
    for position, item in enumerate(raw):
        where = f"diy.vans[{position}]"
        data = _dict(
            where, item, {"id", "capacity_m3", "daily_rate", "km_included_per_day", "extra_km"}
        )
        van_id = data["id"]
        if (
            not isinstance(van_id, str)
            or not _ID.fullmatch(van_id)
            or van_id in {v.id for v in vans}
        ):
            raise _fail(f"{where}.id", "identificador simple y único")
        vans.append(
            Van(
                van_id,
                _decimal(
                    f"{where}.capacity_m3", data["capacity_m3"], low=Decimal(0), strict_low=True
                ),
                _priced(f"{where}.daily_rate", data["daily_rate"], sources, used),
                _int(f"{where}.km_included_per_day", data["km_included_per_day"], 0, 5000),
                _priced(f"{where}.extra_km", data["extra_km"], sources, used),
            )
        )
    return tuple(vans)


def _diy(raw: Any, local_max_km: int, sources: Mapping[str, Source], used: set[str]) -> DiyParams:
    keys = {
        "vans", "fill_factor", "productivity_m3_per_person_hour", "hours_per_day", "avg_speed_kmh",
        "local_km_default", "fuel_price_l", "consumption_l100", "helper_hourly_rate",
        "helper_min_hours", "max_loads",
    }  # fmt: skip
    data = _dict("diy", raw, keys)
    one = Decimal(1)
    params = DiyParams(
        vans=_vans(data["vans"], sources, used),
        fill_factor=_scalar(
            "diy.fill_factor",
            data["fill_factor"],
            sources,
            used,
            low=Decimal(0),
            high=one,
            strict_low=True,
        ),
        productivity_m3_per_person_hour=_scalar(
            "diy.productivity_m3_per_person_hour",
            data["productivity_m3_per_person_hour"],
            sources,
            used,
            low=Decimal(0),
            strict_low=True,
        ),
        hours_per_day=_scalar(
            "diy.hours_per_day",
            data["hours_per_day"],
            sources,
            used,
            low=Decimal(0),
            high=Decimal(24),
            strict_low=True,
        ),
        avg_speed_kmh=_scalar(
            "diy.avg_speed_kmh",
            data["avg_speed_kmh"],
            sources,
            used,
            low=Decimal(0),
            strict_low=True,
        ),
        local_km_default=_scalar(
            "diy.local_km_default", data["local_km_default"], sources, used, low=one
        ),
        fuel_price_l=_priced("diy.fuel_price_l", data["fuel_price_l"], sources, used),
        consumption_l100=_priced("diy.consumption_l100", data["consumption_l100"], sources, used),
        helper_hourly_rate=_priced(
            "diy.helper_hourly_rate", data["helper_hourly_rate"], sources, used
        ),
        helper_min_hours=_scalar("diy.helper_min_hours", data["helper_min_hours"], sources, used),
        max_loads=_scalar(
            "diy.max_loads", data["max_loads"], sources, used, low=one, high=Decimal(50)
        ),
    )
    if params.local_km_default.value != params.local_km_default.value.to_integral_value():
        raise _fail("diy.local_km_default", "debe ser un número entero de km")
    if params.local_km_default.value > local_max_km:
        raise _fail("diy.local_km_default", "no puede superar distance.local_max_km (monotonía)")
    if params.max_loads.value != params.max_loads.value.to_integral_value():
        raise _fail("diy.max_loads", "debe ser un número entero")
    return params


def _zones(raw: Any) -> tuple[PriceRange, dict[str, PriceRange]]:
    data = _dict("zones", raw, {"default", "by_province"})
    default = _range("zones.default", data["default"], low=Decimal(0), strict_low=True)
    by_province_raw = _dict("zones.by_province", data["by_province"])
    by_province: dict[str, PriceRange] = {}
    for code, item in by_province_raw.items():
        if not _PROVINCE.fullmatch(code) or not 1 <= int(code) <= 52:
            raise _fail("zones.by_province", f"provincia {code!r} no válida (01-52)")
        by_province[code] = _range(
            f"zones.by_province.{code}", item, low=Decimal(0), strict_low=True
        )
    return default, by_province


def parse_tariff(raw: Any, today: date) -> Tariff:
    """Valida el tarifario y lo convierte en objetos de dominio. `today` viene del `Clock`."""
    data = _dict("tarifario", raw, TOP_KEYS)
    version = _int("tariff_version", data["tariff_version"], 1, 10_000)
    if not isinstance(data["synthetic"], bool):
        raise _fail("synthetic", "booleano")
    if data["currency"] != "EUR":
        raise _fail("currency", "debe ser EUR")
    if data["prices_include_vat"] is not True:
        raise _fail("prices_include_vat", "debe ser true (importes con IVA, D11)")
    sources = _sources(data["sources"], today)
    used: set[str] = set()
    params = _dict("params", data["params"], PARAM_KEYS)
    uncertainty = _decimal(
        "params.volume_uncertainty_pct", params["volume_uncertainty_pct"], high=Decimal(50)
    )
    road, local_max, bands = _distance(params["distance"], sources, used)
    band_ids = tuple(b.id for b in bands)
    zone_default, zones = _zones(params["zones"])
    return Tariff(
        version=version,
        synthetic=data["synthetic"],
        sources=sources,
        volume_uncertainty_pct=uncertainty,
        road_factor=road,
        local_max_km=local_max,
        bands=bands,
        materials=_materials(params["materials"], sources, used),
        company=_company(params["company"], band_ids, sources, used),
        diy=_diy(params["diy"], local_max, sources, used),
        zone_default=zone_default,
        zones_by_province=zones,
        used_source_ids=frozenset(used),
    )
