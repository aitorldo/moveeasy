"""`SubmitAssistantFeedback` (spec 07a §6.2): solo metadatos, nunca contenido (D8)."""

from uuid import UUID

from moveeasy.application.assistant.ports import FeedbackRepository, FieldHelpCatalog
from moveeasy.application.ports import Clock
from moveeasy.domain.assistant import AssistantFeedback


class SubmitAssistantFeedback:
    def __init__(
        self, repository: FeedbackRepository, catalog: FieldHelpCatalog, clock: Clock
    ) -> None:
        self._repository, self._catalog, self._clock = repository, catalog, clock

    async def execute(self, user_id: UUID, message_id: str, rating: str, route: str) -> None:
        feedback = AssistantFeedback.create(
            user_id,
            message_id,
            rating,
            route,
            self._clock.now(),
            known_routes=self._catalog.known_routes(),
        )
        await self._repository.add(feedback)
