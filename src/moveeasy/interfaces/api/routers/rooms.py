from typing import Annotated, Any

from fastapi import APIRouter, Depends, File, Form, UploadFile

from moveeasy.application.analyze_room import AnalyzeRoom
from moveeasy.application.dto import AnalyzeRoomCommand
from moveeasy.domain.constants import MAX_IMAGE_BYTES
from moveeasy.domain.enums import RoomType
from moveeasy.interfaces.api.dependencies import (
    enforce_analyze_user_limit,
    get_analyze_room,
    get_current_user_id,
)
from moveeasy.interfaces.api.schemas import ErrorResponse, RoomAnalysisResponse

# Privado por defecto (spec 03, RN-7): la autenticación se resuelve ANTES que el cuerpo
router = APIRouter(
    prefix="/api/v1/rooms", tags=["rooms"], dependencies=[Depends(get_current_user_id)]
)

_ERRORS: dict[int | str, dict[str, Any]] = {
    code: {"model": ErrorResponse, "description": text}
    for code, text in {
        400: "INVALID_IMAGE",
        413: "IMAGE_TOO_LARGE",
        401: "UNAUTHORIZED",
        415: "UNSUPPORTED_MEDIA_TYPE",
        422: "VALIDATION_ERROR",
        429: "RATE_LIMITED",
        502: "VISION_BAD_RESPONSE",
        503: "VISION_UNAVAILABLE",
        504: "VISION_TIMEOUT",
    }.items()
}


@router.post(
    "/analyze",
    response_model=RoomAnalysisResponse,
    responses=_ERRORS,
    dependencies=[Depends(enforce_analyze_user_limit)],  # 20/min por usuario (RN-9)
)
async def analyze_room(
    file: Annotated[UploadFile, File()],
    room_type: Annotated[RoomType, Form()],
    use_case: Annotated[AnalyzeRoom, Depends(get_analyze_room)],
) -> RoomAnalysisResponse:
    # Un byte de más basta para que el dominio detecte TOO_LARGE sin cargar el resto.
    data = await file.read(MAX_IMAGE_BYTES + 1)
    mime = (file.content_type or "").split(";")[0].strip().lower()
    result = await use_case.execute(AnalyzeRoomCommand(data, mime, room_type))
    return RoomAnalysisResponse.from_result(result)
