"""Spec 09 D6: "hoy" según la zona horaria configurada, a partir del `Clock` inyectado."""

from datetime import date, datetime, tzinfo

from moveeasy.application.ports import Clock


class LocalCalendar:
    def __init__(self, clock: Clock, timezone: tzinfo) -> None:
        self._clock, self._timezone = clock, timezone

    def today(self) -> date:
        return self._clock.now().astimezone(self._timezone).date()

    def local_date(self, moment: datetime) -> date:
        """Fecha de calendario de un instante (p. ej. `completed_at`, que se guarda en UTC)."""
        return moment.astimezone(self._timezone).date()
