"""Puerto de lectura del perfil resuelto (spec 13 §6): lo consumen presupuesto y planificador para
obtener los datos compartidos sin leerlos de sus propios repositorios."""

from abc import ABC, abstractmethod
from uuid import UUID

from moveeasy.domain.move_profile import MoveProfile


class ProfileReader(ABC):
    """SOLO LECTURA y filtrada por propietario en la consulta."""

    @abstractmethod
    async def get(self, owner_id: UUID, move_id: UUID) -> MoveProfile | None:
        """Perfil resuelto (§4.2) con las fuentes antiguas como respaldo. `None` si la mudanza no
        existe o es de otro usuario."""
