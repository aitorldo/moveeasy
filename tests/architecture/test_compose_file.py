"""docker-compose.yml (spec deployment RN-5, RN-9): dev y pro aislados y endurecidos."""

import re
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
COMPOSE_TEXT = (ROOT / "docker-compose.yml").read_text("utf-8")
COMPOSE = yaml.safe_load(COMPOSE_TEXT)
SERVICES = COMPOSE["services"]
ENVS = {"dev": ("db-dev", "api-dev"), "pro": ("db-pro", "api-pro")}
SECRET_VARS = {"POSTGRES_PASSWORD", "DATABASE_URL", "GEMINI_API_KEY", "JWT_SECRET"}


def env_of(service: str) -> dict[str, str]:
    environment = SERVICES[service].get("environment", {})
    if isinstance(environment, list):
        environment = dict(item.split("=", 1) for item in environment)
    return {key: str(value) for key, value in environment.items()}


def ports_of(service: str) -> list[str]:
    return [str(p) for p in SERVICES[service].get("ports", [])]


def test_every_service_belongs_to_exactly_one_profile_so_a_bare_up_starts_nothing():
    assert set(SERVICES) == {
        "db-dev",
        "api-dev",
        "migrate-dev",
        "web-dev",
        "db-pro",
        "api-pro",
        "migrate-pro",
        "web-pro",
        "migrate-supabase",
        "api-supabase",
        "web-supabase",
        "ingest-supabase",
        "create-user-supabase",
    }
    for name, service in SERVICES.items():
        assert len(service["profiles"]) == 1, name
    for env, names in ENVS.items():
        for name in names:
            assert SERVICES[name]["profiles"] == [env]


def test_dev_and_pro_use_different_named_volumes():
    volumes = {env: SERVICES[db]["volumes"] for env, (db, _) in ENVS.items()}
    names = {env: {v.split(":")[0] for v in vols} for env, vols in volumes.items()}
    assert names["dev"] == {"pgdata-dev"} and names["pro"] == {"pgdata-pro"}
    assert names["dev"].isdisjoint(names["pro"])
    assert {"pgdata-dev", "pgdata-pro"} <= set(COMPOSE["volumes"])


def test_database_data_is_on_a_named_volume_not_a_bind_mount():
    for db in ("db-dev", "db-pro"):
        for volume in SERVICES[db]["volumes"]:
            assert not volume.startswith((".", "/", "~")), volume


@pytest.mark.parametrize("service", list(SERVICES))
def test_every_published_port_is_bound_to_localhost_only(service):
    for port in ports_of(service):
        assert port.startswith("127.0.0.1:"), (service, port)


def test_api_ports_are_8000_for_dev_and_8080_for_pro():
    assert any(p.endswith(":8000") and "8000:" in p for p in ports_of("api-dev"))
    assert any(p.endswith(":8080") and "8080:" in p for p in ports_of("api-pro"))


def test_pro_database_is_not_published_and_dev_database_only_on_localhost():
    assert ports_of("db-pro") == []
    assert ports_of("db-dev") and all(p.startswith("127.0.0.1:") for p in ports_of("db-dev"))


def test_the_database_image_is_pgvector_pinned_by_digest():
    for db in ("db-dev", "db-pro"):
        image = SERVICES[db]["image"]
        assert image.startswith("pgvector/pgvector:pg"), image
        assert re.search(r"@sha256:[0-9a-f]{64}$", image), image
    assert SERVICES["db-dev"]["image"] == SERVICES["db-pro"]["image"]  # paridad


def test_api_dev_builds_the_dev_stage_and_api_pro_the_runtime_stage_of_the_same_dockerfile():
    for name, target in (("api-dev", "dev"), ("api-pro", "runtime")):
        build = SERVICES[name]["build"]
        assert build["target"] == target
        assert build["context"] == "." and build.get("dockerfile", "Dockerfile") == "Dockerfile"
    assert SERVICES["api-dev"]["image"] != SERVICES["api-pro"]["image"]


def test_dev_mounts_the_source_for_hot_reload_and_pro_mounts_nothing():
    assert any(v.startswith(".:") for v in SERVICES["api-dev"]["volumes"])
    assert "volumes" not in SERVICES["api-pro"]


def test_app_env_is_pinned_per_service_and_never_taken_from_the_env_file():
    assert env_of("api-dev")["APP_ENV"] == "dev"
    assert env_of("api-pro")["APP_ENV"] == "pro"


@pytest.mark.parametrize("service", list(SERVICES))
def test_no_service_uses_a_blanket_env_file(service):
    # cada servicio recibe una lista explícita de variables (mínimo privilegio)
    assert "env_file" not in SERVICES[service]


def test_secrets_are_never_literals_in_the_compose_file():
    for service in SERVICES:
        for name, value in env_of(service).items():
            if name in SECRET_VARS or "PASSWORD" in name or "KEY" in name:
                assert "${" in value, (service, name)
    scrubbed = re.sub(r"\$\{[^}]*\}", "${}", COMPOSE_TEXT)  # quita ${VAR:?mensaje}
    assert not re.search(r"(?i)password\s*[:=]\s*[^$\s]", scrubbed)
    assert "postgres:postgres" not in COMPOSE_TEXT


def test_the_database_password_is_required_with_a_clear_message():
    for db in ("db-dev", "db-pro"):
        assert env_of(db)["POSTGRES_PASSWORD"].startswith("${POSTGRES_PASSWORD:?")


def test_least_privilege_each_service_only_sees_the_variables_it_needs():
    assert "POSTGRES_PASSWORD" not in env_of("api-pro")  # la API usa DATABASE_URL
    assert "GEMINI_API_KEY" not in env_of("api-dev")  # dev usa el fake
    assert "GEMINI_API_KEY" in env_of("api-pro")
    for db in ("db-dev", "db-pro"):
        assert not (set(env_of(db)) & {"GEMINI_API_KEY", "DATABASE_URL"})


def test_dev_database_url_points_at_the_dev_database_service():
    url = env_of("api-dev")["DATABASE_URL"]
    assert "@db-dev:5432/" in url and "${POSTGRES_PASSWORD" in url


def test_pro_variables_are_passed_through_and_validated_by_the_app_not_by_compose():
    # Compose interpola todos los servicios aunque su perfil no esté activo: un `:?` en api-pro
    # rompería `make dev`. El fallo rápido (RN-4) lo da la app, nombrando la variable.
    environment = env_of("api-pro")
    for name in (
        "DATABASE_URL",
        "GEMINI_API_KEY",
        "ALLOWED_ORIGINS",
        "JWT_SECRET",
        "ANALYSIS_DAILY_QUOTA_PER_USER",
        "ANALYSIS_GLOBAL_DAILY_CAP",
    ):
        assert environment[name] == "${" + name + ":-}", name


def test_the_only_required_compose_variable_is_the_one_both_environments_share():
    required = set(re.findall(r"\$\{(\w+):\?", COMPOSE_TEXT))
    assert required == {"POSTGRES_PASSWORD"}  # existe en .env.dev y en .env.pro


@pytest.mark.parametrize("db", ["db-dev", "db-pro"])
def test_databases_have_a_healthcheck_with_pg_isready(db):
    check = SERVICES[db]["healthcheck"]
    assert "pg_isready" in " ".join(check["test"])
    assert check["retries"] >= 5


@pytest.mark.parametrize(
    ("api", "db", "port"), [("api-dev", "db-dev", 8000), ("api-pro", "db-pro", 8080)]
)
def test_apis_wait_for_a_healthy_database_and_check_ready_themselves(api, db, port):
    assert SERVICES[api]["depends_on"][db]["condition"] == "service_healthy"
    test = " ".join(SERVICES[api]["healthcheck"]["test"])
    assert f"127.0.0.1:{port}/health/ready" in test


def test_pro_is_hardened_read_only_no_capabilities_no_new_privileges():
    pro = SERVICES["api-pro"]
    assert pro["read_only"] is True
    assert pro["cap_drop"] == ["ALL"]
    assert "no-new-privileges:true" in pro["security_opt"]
    assert any(t.startswith("/tmp") for t in pro["tmpfs"])  # noqa: S108  # uploads grandes (multipart)


@pytest.mark.parametrize("service", ["api-dev", "api-pro", "db-dev", "db-pro"])
def test_no_new_privileges_everywhere(service):
    assert "no-new-privileges:true" in SERVICES[service]["security_opt"]


def test_pro_restarts_on_failure_dev_does_not():
    assert SERVICES["api-pro"]["restart"] == "unless-stopped"
    assert SERVICES["api-dev"].get("restart", "no") == "no"


def test_dev_tools_do_not_write_caches_into_the_bind_mount():
    environment = env_of("api-dev")
    for name in (
        "COVERAGE_FILE",
        "RUFF_CACHE_DIR",
        "MYPY_CACHE_DIR",
        "HYPOTHESIS_STORAGE_DIRECTORY",
    ):
        assert environment[name].startswith("/tmp"), name  # noqa: S108 - es config, no un fichero
    assert "no:cacheprovider" in environment["PYTEST_ADDOPTS"]


def test_dependabot_watches_docker_compose():
    text = (ROOT / ".github" / "dependabot.yml").read_text("utf-8")
    assert "package-ecosystem: docker-compose" in text


# --- Migraciones automáticas (spec 03, CA-11) ----------------------------------------------------


@pytest.mark.parametrize(
    "migrate,api,db", [("migrate-dev", "api-dev", "db-dev"), ("migrate-pro", "api-pro", "db-pro")]
)
def test_migrations_run_before_the_api_as_a_one_shot_service(migrate, api, db):
    services = SERVICES
    service = services[migrate]
    assert service["command"] == ["python", "-m", "moveeasy.infrastructure.persistence.migrate"]
    assert service["restart"] == "no"
    assert service["depends_on"][db]["condition"] == "service_healthy"
    assert services[api]["depends_on"][migrate]["condition"] == "service_completed_successfully"
    assert service["profiles"] == services[api]["profiles"]
    assert service["image"] == services[api]["image"]  # misma imagen que la API


def test_migration_services_see_the_database_but_no_other_secret():
    services = SERVICES
    for name in ("migrate-dev", "migrate-pro"):
        env = services[name]["environment"]
        assert "DATABASE_URL" in env
        assert not ({"GEMINI_API_KEY", "JWT_SECRET", "POSTGRES_PASSWORD"} & set(env)), name
    assert "MIGRATION_DATABASE_URL" in services["migrate-pro"]["environment"]


# --- Frontend (spec 04 §8) ----------------------------------------------------------------


def test_web_services_publish_3000_dev_and_3001_pro_on_localhost_only():
    assert ports_of("web-dev") == ["127.0.0.1:3000:3000"]
    assert ports_of("web-pro") == ["127.0.0.1:3001:3001"]


@pytest.mark.parametrize("web,api", [("web-dev", "api-dev"), ("web-pro", "api-pro")])
def test_web_waits_for_a_healthy_api_and_proxies_to_it_by_internal_name(web, api):
    assert SERVICES[web]["depends_on"][api]["condition"] == "service_healthy"
    port = "8000" if api == "api-dev" else "8080"
    assert env_of(web)["API_INTERNAL_URL"] == f"http://{api}:{port}"
    assert "NEXT_PUBLIC_API_INTERNAL_URL" not in env_of(
        web
    )  # nunca con prefijo NEXT_PUBLIC_ (RN-11)


def test_no_next_public_variable_carries_a_secret_or_an_internal_url():
    # Spec 10 §13 bis: dos parámetros de calibración de las fotos, SOLO en dev (números)
    photo_tuning = {"NEXT_PUBLIC_PHOTO_TARGET_LONG_SIDE_PX", "NEXT_PUBLIC_PHOTO_JPEG_QUALITY"}
    # Spec 11b: clave PÚBLICA de Google Maps Embed (restringida por referrer y a esa API), opcional
    maps_key = "NEXT_PUBLIC_GOOGLE_MAPS_EMBED_KEY"
    for name in ("web-dev", "web-pro"):
        for key, value in env_of(name).items():
            if key.startswith("NEXT_PUBLIC_"):
                allowed = {"NEXT_PUBLIC_ENABLE_DIAGNOSTICS", maps_key} | photo_tuning
                assert key in allowed, key
                assert "http" not in value and (key == maps_key or "KEY" not in value)
    assert not photo_tuning & set(env_of("web-pro"))  # producción usa los valores por defecto


def test_maps_embed_key_is_optional_and_reaches_the_web_build():
    """Spec 11b: NEXT_PUBLIC_* se fija en el build, así que web-pro la recibe como build arg."""
    key = "NEXT_PUBLIC_GOOGLE_MAPS_EMBED_KEY"
    assert SERVICES["web-pro"]["build"]["args"][key] == "${NEXT_PUBLIC_GOOGLE_MAPS_EMBED_KEY:-}"
    assert key in env_of("web-dev")


def test_diagnostics_are_enabled_in_dev_and_excluded_from_the_pro_image_build():
    assert env_of("web-dev")["NEXT_PUBLIC_ENABLE_DIAGNOSTICS"] == "true"
    build = SERVICES["web-pro"]["build"]
    assert build["target"] == "runtime"
    assert build["args"]["NEXT_PUBLIC_ENABLE_DIAGNOSTICS"] in ("", None)
    assert "NEXT_PUBLIC_ENABLE_DIAGNOSTICS" not in env_of("web-pro")


def test_web_pro_is_hardened_like_api_pro():
    pro = SERVICES["web-pro"]
    assert pro["read_only"] is True and pro["cap_drop"] == ["ALL"]
    assert "no-new-privileges:true" in pro["security_opt"]
    assert pro["restart"] == "unless-stopped"
    assert any(t.startswith("/app/.next/cache") for t in pro["tmpfs"])


def test_web_dev_mounts_the_frontend_but_keeps_node_modules_and_next_in_the_container():
    volumes = SERVICES["web-dev"]["volumes"]
    assert (
        "./frontend:/app" in volumes and "/app/node_modules" in volumes and "/app/.next" in volumes
    )
    assert (
        "./data:/data:ro" in volumes
    )  # el test de sincronía del catálogo lee data/ (solo lectura)


def test_api_trusts_one_proxy_by_default_because_next_sends_the_socket_ip():
    # Spec 04 RN-9: con el frontend delante, la API ve la IP del servidor web; Next envía el
    # X-Forwarded-For con la IP del socket del navegador y la API toma la última entrada.
    assert "TRUSTED_PROXY_HOPS:-1}" in COMPOSE_TEXT
    assert env_of("web-dev")["WEB_TRUSTED_PROXY_HOPS"].endswith(
        ":-0}"
    )  # sin proxies delante de Next


# --- pro contra Supabase (spec 05a) --------------------------------------------------------------


def test_supabase_profiles_have_no_local_postgres_and_dev_and_pro_are_unchanged():
    """CA-1, RN-10: el perfil `supabase` no depende de ninguna BD del compose."""
    assert SERVICES["api-supabase"]["profiles"] == ["supabase"]
    assert SERVICES["web-supabase"]["profiles"] == ["supabase"]
    assert SERVICES["migrate-supabase"]["profiles"] == ["supabase-migrate"]  # nunca en `up`
    assert not SERVICES["api-supabase"].get("depends_on")
    assert not SERVICES["migrate-supabase"].get("depends_on")
    assert "db-pro" not in str(SERVICES["web-supabase"]["depends_on"])
    # pro sigue igual: depende de db-pro y de su migración
    assert "db-pro" in SERVICES["api-pro"]["depends_on"]
    assert "migrate-pro" in SERVICES["api-pro"]["depends_on"]


def test_supabase_services_reuse_the_pro_image_hardening_and_localhost_ports():
    for name, base in (("api-supabase", "api-pro"), ("web-supabase", "web-pro")):
        service, ref = SERVICES[name], SERVICES[base]
        assert service["image"] == ref["image"] and service["build"] == ref["build"]
        for key in ("read_only", "cap_drop", "security_opt", "tmpfs", "restart"):
            assert service[key] == ref[key], (name, key)
        assert all(str(p).startswith("127.0.0.1:") for p in service["ports"])
    assert env_of("api-supabase")["APP_ENV"] == "pro"
    assert env_of("web-supabase")["API_INTERNAL_URL"] == "http://api-supabase:8080"


def test_supabase_services_take_the_database_urls_from_the_environment_only():
    assert env_of("api-supabase")["DATABASE_URL"] == "${DATABASE_URL:-}"
    migrate = env_of("migrate-supabase")
    assert {"DATABASE_URL", "MIGRATION_DATABASE_URL"} <= set(migrate)
    assert not ({"GEMINI_API_KEY", "JWT_SECRET", "POSTGRES_PASSWORD"} & set(migrate))
    assert "supabase.co" not in COMPOSE_TEXT  # sin hosts reales


def test_ingest_service_is_a_one_shot_that_sees_only_the_database_and_the_gemini_key():
    """Spec 07a D10: un solo uso, perfil propio, sin JWT ni cuotas ni BD local."""
    service = SERVICES["ingest-supabase"]
    assert service["profiles"] == ["supabase-ingest"] and service["restart"] == "no"
    assert not service.get("depends_on")
    assert set(env_of("ingest-supabase")) == {
        "APP_ENV",
        "DATABASE_URL",
        "GEMINI_API_KEY",
        "ASSISTANT_EMBEDDING_MODEL",
        "ASSISTANT_EMBEDDING_DIM",
    }
    assert env_of("ingest-supabase")["APP_ENV"] == "pro"  # embedder real, nunca el fake
    assert service["command"][-1] == "moveeasy.interfaces.cli.ingest_knowledge"
    assert service["read_only"] is True and service["cap_drop"] == ["ALL"]
