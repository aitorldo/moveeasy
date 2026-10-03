from typing import Annotated, Any

from fastapi import APIRouter, Depends

from moveeasy.application.estimate_packing import EstimatePacking
from moveeasy.interfaces.api.dependencies import get_current_user_id, get_estimate_packing
from moveeasy.interfaces.api.packing_schemas import EstimatePackingRequest, EstimatePackingResponse
from moveeasy.interfaces.api.schemas import ErrorResponse

# Privado por defecto (spec 03, RN-7): la autenticación se resuelve ANTES que el cuerpo
router = APIRouter(
    prefix="/api/v1/packing", tags=["packing"], dependencies=[Depends(get_current_user_id)]
)

_ERRORS: dict[int | str, dict[str, Any]] = {
    code: {"model": ErrorResponse, "description": text}
    for code, text in {
        401: "UNAUTHORIZED",
        413: "PAYLOAD_TOO_LARGE",
        422: "VALIDATION_ERROR, UNKNOWN_CATALOG_KEY o DUPLICATE_ROOM_LABEL",
        429: "RATE_LIMITED",
    }.items()
}


@router.post("/estimate", response_model=EstimatePackingResponse, responses=_ERRORS)
async def estimate_packing(
    body: EstimatePackingRequest,
    use_case: Annotated[EstimatePacking, Depends(get_estimate_packing)],
) -> EstimatePackingResponse:
    # El caso de uso es síncrono: cálculo puro en memoria, acotado por los límites del schema.
    return EstimatePackingResponse.from_result(use_case.execute(body.to_command()))
