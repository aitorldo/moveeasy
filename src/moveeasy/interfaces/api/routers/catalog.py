import hashlib
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, Request, Response

from moveeasy.application.list_catalog import ListCatalog
from moveeasy.domain.catalog import normalize_search_text
from moveeasy.interfaces.api.catalog_schemas import CatalogResponse
from moveeasy.interfaces.api.dependencies import get_current_user_id, get_list_catalog
from moveeasy.interfaces.api.schemas import ErrorResponse

# Privado por defecto (spec 03, RN-7): la autenticación se resuelve ANTES que el resto
router = APIRouter(
    prefix="/api/v1/catalog", tags=["catalog"], dependencies=[Depends(get_current_user_id)]
)

_ERRORS: dict[int | str, dict[str, Any]] = {
    code: {"model": ErrorResponse, "description": text}
    for code, text in {401: "UNAUTHORIZED", 422: "VALIDATION_ERROR"}.items()
}
_CACHE_CONTROL = "private, no-cache"  # autenticado: nunca en cachés compartidas; revalida con ETag
MAX_QUERY_LENGTH = 80


def _etag(content_hash: str, query: str | None) -> str:
    """Sin búsqueda, el hash del catálogo; con ella, un hash que también cubre la consulta."""
    normalized = normalize_search_text(query or "")
    if not normalized:
        return f'"{content_hash}"'
    digest = hashlib.sha256(f"{content_hash}|{normalized}".encode()).hexdigest()
    return f'"{digest}"'


def _matches(if_none_match: str | None, etag: str) -> bool:
    if if_none_match is None:
        return False
    candidates = [c.strip().removeprefix("W/") for c in if_none_match.split(",")]
    return "*" in candidates or etag in candidates


@router.get("", response_model=CatalogResponse, responses=_ERRORS)
async def get_catalog(
    request: Request,
    response: Response,
    use_case: Annotated[ListCatalog, Depends(get_list_catalog)],
    q: Annotated[str | None, Query(max_length=MAX_QUERY_LENGTH)] = None,
) -> Response | CatalogResponse:
    listing = use_case.execute(q)
    etag = _etag(listing.content_hash, q)
    headers = {"ETag": etag, "Cache-Control": _CACHE_CONTROL}
    if _matches(request.headers.get("if-none-match"), etag):
        return Response(status_code=304, headers=headers)
    response.headers.update(headers)
    return CatalogResponse.from_listing(listing)
