"""Spec 06 §14 / spec 03 RN-7: las rutas nuevas existen y son PRIVADAS (no están en la lista de
públicas). Si alguien añade una ruta de inventario sin autenticación, falla el test de rutas de la
spec 03; este además fija el conjunto esperado."""

from fastapi import FastAPI

from moveeasy.infrastructure.config import Settings
from moveeasy.main import create_app
from tests.integration.auth.test_route_protection import (
    PUBLIC_ALWAYS,
    PUBLIC_DEV_ONLY,
    flatten,
    unprotected_routes,
)

EXPECTED = {
    ("GET", "/api/v1/catalog"),
    ("GET", "/api/v1/moves"),
    ("POST", "/api/v1/moves"),
    ("GET", "/api/v1/moves/{move_id}"),
    ("PATCH", "/api/v1/moves/{move_id}"),
    ("DELETE", "/api/v1/moves/{move_id}"),
    ("POST", "/api/v1/moves/{move_id}/rooms"),
    ("GET", "/api/v1/moves/{move_id}/packing-plan"),
    ("GET", "/api/v1/rooms/{room_id}"),
    ("PATCH", "/api/v1/rooms/{room_id}"),
    ("DELETE", "/api/v1/rooms/{room_id}"),
    ("POST", "/api/v1/rooms/{room_id}/items"),
    ("POST", "/api/v1/rooms/{room_id}/items/import"),
    ("PATCH", "/api/v1/items/{item_id}"),
    ("DELETE", "/api/v1/items/{item_id}"),
}


def _routes(app: FastAPI) -> set[tuple[str, str]]:
    found = set()
    for route in flatten(app.routes):
        for method in getattr(route, "methods", None) or ():
            if method not in ("HEAD", "OPTIONS"):
                found.add((method, route.path.replace(":uuid", "")))  # type: ignore[attr-defined]
    return found


def test_new_routes_are_listed_as_private():
    app = create_app(Settings(_env_file=None, app_env="dev"))
    assert EXPECTED <= _routes(app)
    assert not (EXPECTED & (PUBLIC_ALWAYS | PUBLIC_DEV_ONLY))  # ninguna está en la lista pública
    assert unprotected_routes(app, PUBLIC_ALWAYS | PUBLIC_DEV_ONLY) == []


def test_no_inventory_route_takes_a_user_id():
    """RN-11: ningún endpoint recibe el id de un usuario; el propietario sale siempre del token."""
    app = create_app(Settings(_env_file=None, app_env="dev"))
    for _, path in _routes(app):
        assert "user_id" not in path and "owner" not in path, path
