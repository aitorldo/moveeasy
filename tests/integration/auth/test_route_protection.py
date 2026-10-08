"""RN-7 y CA-2: privado por defecto. Un test recorre las rutas de la app."""

import io
from collections.abc import Iterable

import pytest
from fastapi import FastAPI
from fastapi.dependencies.models import Dependant
from PIL import Image

from moveeasy.infrastructure.config import Settings
from moveeasy.interfaces.api.dependencies import get_current_user_id
from moveeasy.main import create_app
from tests.settings_helpers import pro_settings

# Lista EXPLÍCITA de rutas públicas (spec 03, RN-7). Todo lo demás exige autenticación.
PUBLIC_ALWAYS = {
    ("POST", "/api/v1/auth/register"),
    ("POST", "/api/v1/auth/login"),
    ("POST", "/api/v1/auth/refresh"),
    ("POST", "/api/v1/auth/logout"),
    ("GET", "/api/v1/config/public"),  # spec 03c: modo de registro y site key del captcha
    ("GET", "/health"),
    ("GET", "/health/live"),
    ("GET", "/health/ready"),
}
# Solo existen en dev (en pro, /docs y /openapi.json están deshabilitados)
PUBLIC_DEV_ONLY = {
    ("GET", "/docs"),
    ("GET", "/docs/oauth2-redirect"),
    ("GET", "/redoc"),
    ("GET", "/openapi.json"),
}


def _calls(dependant: Dependant) -> Iterable[object]:
    for sub in dependant.dependencies:
        yield sub.call
        yield from _calls(sub)


def flatten(routes: Iterable[object]) -> Iterable[object]:
    """Rutas finales (con prefijo y dependencias del router ya aplicados).

    FastAPI reciente anida los routers incluidos (`_IncludedRouter`) en vez de aplanarlos.
    """
    for route in routes:
        if hasattr(route, "effective_candidates"):  # router incluido
            yield from flatten(route.effective_candidates())  # type: ignore[attr-defined]
            yield from flatten(route.effective_low_priority_routes())  # type: ignore[attr-defined]
        elif hasattr(route, "original_route"):  # ruta ya resuelta: lleva path, methods, dependant
            yield getattr(route, "starlette_route", None) or route
        else:
            yield route


def unprotected_routes(app: FastAPI, public: set[tuple[str, str]]) -> list[tuple[str, str]]:
    """Rutas (método, ruta) que no son públicas y no dependen de `get_current_user_id`."""
    offenders = []
    for route in flatten(app.routes):
        methods = sorted(getattr(route, "methods", None) or {"*"} - {"HEAD", "OPTIONS"})
        methods = [m for m in methods if m not in ("HEAD", "OPTIONS")]
        for method in methods:
            if (method, route.path) in public:  # type: ignore[attr-defined]
                continue
            dependant = getattr(route, "dependant", None)
            protected = dependant is not None and get_current_user_id in set(_calls(dependant))
            if not protected:
                offenders.append((method, route.path))  # type: ignore[attr-defined]
    return offenders


def test_the_walk_sees_the_real_routes():
    """Sin esto, un recorrido que no ve nada pasaría en verde."""
    seen = {
        (m, r.path)  # type: ignore[attr-defined]
        for r in flatten(create_app(Settings(app_env="dev")).routes)
        for m in (getattr(r, "methods", None) or ())
        if m not in ("HEAD", "OPTIONS")
    }
    assert {
        ("POST", "/api/v1/rooms/analyze"),
        ("POST", "/api/v1/packing/estimate"),
        ("GET", "/api/v1/users/me"),
        ("POST", "/api/v1/auth/login"),
        ("GET", "/health/ready"),
        ("GET", "/docs"),
    } <= seen


def test_all_non_public_routes_require_auth():
    app = create_app(Settings(app_env="dev"))
    assert unprotected_routes(app, PUBLIC_ALWAYS | PUBLIC_DEV_ONLY) == []


def test_all_non_public_routes_require_auth_in_pro():
    app = create_app(pro_settings())
    assert unprotected_routes(app, PUBLIC_ALWAYS) == []  # en pro no existe nada de la doc


def test_the_route_walk_actually_detects_an_unprotected_route():
    app = create_app(Settings(app_env="dev"))

    @app.get("/api/v1/leak")
    async def leak() -> dict:  # una ruta nueva olvidada sin autenticación
        return {}

    @app.post("/api/v1/also-leak")
    async def also_leak() -> dict:
        return {}

    assert unprotected_routes(app, PUBLIC_ALWAYS | PUBLIC_DEV_ONLY) == [
        ("GET", "/api/v1/leak"),
        ("POST", "/api/v1/also-leak"),
    ]


def test_docs_do_not_exist_in_pro():
    paths = {r.path for r in flatten(create_app(pro_settings()).routes)}
    assert not ({"/docs", "/redoc", "/openapi.json"} & paths)


def test_no_route_takes_a_user_id_parameter():
    """RN-8/CA-3: ninguna ruta recibe el id de un usuario; solo se opera sobre el `sub`."""
    app = create_app(Settings(app_env="dev"))
    for route in flatten(app.routes):
        path = getattr(route, "path", "")
        assert "{user" not in path and "{owner" not in path, path


# --- CA-2: los endpoints de las specs 01 y 02 devuelven 401 sin token -------------------------

pytestmark_anyio = pytest.mark.anyio


def jpeg() -> bytes:
    buf = io.BytesIO()
    Image.effect_noise((64, 48), 60).convert("RGB").save(buf, "JPEG")
    return buf.getvalue()


PROTECTED_CALLS = {
    "analyze": lambda c, h: c.post(
        "/api/v1/rooms/analyze",
        files={"file": ("f.jpg", jpeg(), "image/jpeg")},
        data={"room_type": "salon"},
        headers=h,
    ),
    "packing": lambda c, h: c.post(
        "/api/v1/packing/estimate",
        json={
            "content_level": "normal",
            "rooms": [
                {
                    "label": "Salón",
                    "room_type": "salon",
                    "items": [{"catalog_key": "silla", "quantity": 1}],
                }
            ],
        },
        headers=h,
    ),
}


@pytest.mark.anyio
@pytest.mark.parametrize("name", PROTECTED_CALLS)
async def test_specs_01_and_02_endpoints_return_401_without_a_valid_token(env, name):
    async with env.client() as c:
        for headers in (
            {},
            {"Authorization": "Bearer basura"},
            {"Authorization": "Basic YTpi"},
        ):
            r = await PROTECTED_CALLS[name](c, headers)
            assert r.status_code == 401, (name, headers)
            assert r.headers["www-authenticate"] == "Bearer"
            assert r.json()["error"]["code"] == "UNAUTHORIZED"


@pytest.mark.anyio
async def test_auth_is_checked_before_the_body_is_validated(env):
    async with env.client() as c:  # sin fichero ni campos: sin token es 401, no 422
        assert (await c.post("/api/v1/rooms/analyze")).status_code == 401
        assert (await c.post("/api/v1/packing/estimate", json={})).status_code == 401


@pytest.mark.anyio
@pytest.mark.parametrize("name", PROTECTED_CALLS)
async def test_specs_01_and_02_endpoints_work_with_a_valid_token(env, name):
    from tests.integration.auth.conftest import bearer, register_and_login

    async with env.client() as c:
        token = await register_and_login(c)
        r = await PROTECTED_CALLS[name](c, bearer(token))
        assert r.status_code == 200, r.text
