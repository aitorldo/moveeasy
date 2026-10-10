"""Spec 11 §9: `JsonTariffProvider` carga el tarifario, lo valida al arrancar (fail-fast) y lo
sirve de solo lectura. Sin carga remota, sin `eval`, sin red.

Si el fichero NO existe, el presupuesto queda no disponible (la app arranca); si existe y es
inválido, la aplicación no arranca. Los números se leen como `Decimal` (sin coma flotante).
"""

import json
from datetime import date
from decimal import Decimal
from pathlib import Path

from moveeasy.application.budget.ports import TariffProvider
from moveeasy.domain.budget_tariff import Tariff, parse_tariff
from moveeasy.domain.exceptions import BudgetUnavailableError, InvalidTariffError

DEFAULT_TARIFF_PATH = Path(__file__).resolve().parents[3] / "data" / "budget" / "tariff.v1.json"
MAX_TARIFF_BYTES = 256 * 1024


class TariffLoadError(Exception):
    """No se pudo cargar el tarifario. El mensaje nombra el parámetro, sin contenido ajeno."""


class JsonTariffProvider(TariffProvider):
    def __init__(self, path: Path = DEFAULT_TARIFF_PATH, *, today: date) -> None:
        self._tariff: Tariff | None = None
        if not path.exists():
            return  # sin tarifario: presupuesto no disponible, la app arranca
        try:
            if path.stat().st_size > MAX_TARIFF_BYTES:
                raise TariffLoadError(f"{path.name}: supera {MAX_TARIFF_BYTES // 1024} KB")
            raw = json.loads(path.read_text("utf-8"), parse_float=Decimal)
            self._tariff = parse_tariff(raw, today)
        except (OSError, ValueError) as error:  # JSON roto o regla incumplida
            if isinstance(error, InvalidTariffError | TariffLoadError):
                raise TariffLoadError(f"{path.name}: {error}") from error
            raise TariffLoadError(
                f"{path.name}: no se pudo leer ({type(error).__name__})"
            ) from error

    @property
    def available(self) -> bool:
        return self._tariff is not None

    @property
    def synthetic(self) -> bool:
        return self._tariff is not None and self._tariff.synthetic

    def get_tariff(self) -> Tariff:
        if self._tariff is None:
            raise BudgetUnavailableError("Tarifario no disponible")
        return self._tariff


class UnavailableTariffProvider(TariffProvider):
    """Sin tarifario utilizable (ausente, o de prueba en pro): el presupuesto no está disponible."""

    def get_tariff(self) -> Tariff:
        raise BudgetUnavailableError("Tarifario no disponible")
