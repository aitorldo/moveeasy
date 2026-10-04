from dataclasses import replace
from decimal import Decimal

from moveeasy.application.dto import (
    EstimatePackingCommand,
    ItemInput,
    PackingPlanResult,
    RoomInput,
)
from moveeasy.application.errors import (
    DuplicateRoomLabelError,
    InvalidEstimatedVolumeError,
    UnknownCatalogKeyError,
)
from moveeasy.application.ports import CatalogRepository, PackingRulesRepository
from moveeasy.domain.catalog import Catalog
from moveeasy.domain.constants import (
    ESTIMATED_MAX_M3,
    ESTIMATED_MIN_M3,
    MAX_QUANTITY,
    MIN_QUANTITY,
    OTHER_KEY,
)
from moveeasy.domain.exceptions import InvalidInventoryError
from moveeasy.domain.packing import InventoryItem, RoomInventory
from moveeasy.domain.services import PackingCalculator
from moveeasy.domain.value_objects import Volume


class EstimatePacking:
    """Spec 02 §6.2. Cálculo puro y síncrono sobre datos en memoria."""

    def __init__(
        self,
        rules_repository: PackingRulesRepository,
        catalog_repository: CatalogRepository,
        calculator: PackingCalculator | None = None,
    ) -> None:
        self._rules_repository = rules_repository
        self._catalog_repository = catalog_repository
        self._calculator = calculator or PackingCalculator()

    def execute(self, command: EstimatePackingCommand) -> PackingPlanResult:
        catalog = self._catalog_repository.get_catalog()  # 1
        rules = self._rules_repository.get_rules()
        inventories = [self._build_room(room, catalog) for room in command.rooms]  # 2 y 3
        self._require_unique_labels(inventories)  # 4
        plan = self._calculator.calculate(  # 5
            inventories, command.content_level, rules, catalog.version
        )
        return PackingPlanResult.from_plan(plan)  # 6

    def _build_room(self, room: RoomInput, catalog: Catalog) -> RoomInventory:
        items: list[InventoryItem] = []
        position: dict[str, int] = {}  # catalog_key -> índice, para fusionar repetidas
        for entry in room.items:
            self._require_valid_quantity(entry.quantity)
            if entry.catalog_key not in catalog:
                raise UnknownCatalogKeyError(entry.catalog_key)  # no se reclasifica
            if entry.catalog_key == OTHER_KEY:  # `otro` nunca se fusiona
                items.append(self._estimated_item(entry, catalog))
            elif entry.catalog_key in position:
                idx = position[entry.catalog_key]  # la suma la revalida InventoryItem (≤ 50)
                items[idx] = replace(items[idx], quantity=items[idx].quantity + entry.quantity)
            else:
                position[entry.catalog_key] = len(items)
                items.append(self._catalog_item(entry, catalog))
        return RoomInventory(room.label, room.room_type, tuple(items))

    @staticmethod
    def _require_valid_quantity(quantity: int) -> None:
        # Cada cantidad de entrada se valida antes de fusionar: si no, 0 + 5 o -3 + 5 pasarían.
        valid = isinstance(quantity, int) and not isinstance(quantity, bool)
        if not valid or not MIN_QUANTITY <= quantity <= MAX_QUANTITY:
            raise InvalidInventoryError(f"cantidad fuera de [{MIN_QUANTITY}, {MAX_QUANTITY}]")

    @staticmethod
    def _catalog_item(entry: ItemInput, catalog: Catalog) -> InventoryItem:
        ref = catalog.get(entry.catalog_key)  # el volumen del cliente se ignora siempre
        return InventoryItem(
            catalog_key=ref.key,
            name=ref.name,
            quantity=entry.quantity,
            unit_volume=Volume(ref.volume_m3),
            category=ref.category,
            fragile=ref.fragile,
            is_estimated=False,
            boxable=ref.boxable,  # spec 06: los objetos embalables van en cajas
            preferred_box=ref.preferred_box,
        )

    @staticmethod
    def _estimated_item(entry: ItemInput, catalog: Catalog) -> InventoryItem:
        volume = entry.estimated_volume_m3
        if (
            not isinstance(volume, Decimal)
            or not volume.is_finite()  # NaN/Infinity no se pueden comparar con seguridad
            or not ESTIMATED_MIN_M3 <= volume <= ESTIMATED_MAX_M3
        ):
            raise InvalidEstimatedVolumeError("volumen estimado ausente o fuera de rango")
        ref = catalog.get(OTHER_KEY)
        return InventoryItem(
            catalog_key=OTHER_KEY,
            name=ref.name,
            quantity=entry.quantity,
            unit_volume=Volume(volume),
            category=ref.category,
            fragile=ref.fragile,
            is_estimated=True,
        )

    @staticmethod
    def _require_unique_labels(inventories: list[RoomInventory]) -> None:
        seen: set[str] = set()
        for inventory in inventories:  # la etiqueta ya viene recortada de RoomInventory
            key = inventory.label.casefold()
            if key in seen:
                raise DuplicateRoomLabelError("etiqueta de habitación duplicada")
            seen.add(key)
