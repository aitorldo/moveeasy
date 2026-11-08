"""La documentación no se desincroniza del código (spec deployment CA-10, RN-5)."""

import re
from pathlib import Path

import pytest

from moveeasy.infrastructure.config import Settings

ROOT = Path(__file__).resolve().parents[2]
README = (ROOT / "README.md").read_text("utf-8")
COSTES = (ROOT / "docs" / "controles-de-coste.md").read_text("utf-8")
SPEC_01 = (ROOT / "specs" / "01-room-analysis.md").read_text("utf-8")
ENV_EXAMPLE = (ROOT / ".env.example").read_text("utf-8")
COMPOSE = (ROOT / "docker-compose.yml").read_text("utf-8")
GITIGNORE = (ROOT / ".gitignore").read_text("utf-8").splitlines()
PUBLIC_TARGETS = [
    "help",
    "dev",
    "pro",
    "seed-demo",
    "set-quota",
    "web-lint",
    "web-test",
    "e2e",
    "api-types",
    "catalog-types",
    "down",
    "logs",
    "test",
    "lint",
    "clean",
    "pro-supabase",
    "gcp-deploy",
]


def env_example_keys() -> dict[str, str]:
    values = {}
    for line in ENV_EXAMPLE.splitlines():
        if line.strip() and not line.lstrip().startswith("#") and "=" in line:
            key, _, value = line.partition("=")
            values[key.strip()] = value.strip()
    return values


def commented_keys() -> set[str]:
    return set(re.findall(r"^#\s*([A-Z][A-Z0-9_]+)=", ENV_EXAMPLE, flags=re.MULTILINE))


# --- README ------------------------------------------------------------------------------------


@pytest.mark.parametrize("target", PUBLIC_TARGETS)
def test_readme_documents_every_makefile_target(target):
    assert f"make {target}" in README, target


def test_readme_explains_dev_and_pro_ports_and_health_endpoints():
    for needle in ("8000", "8080", "/health/live", "/health/ready", ".env.pro", ".env.dev"):
        assert needle in README, needle


def test_readme_points_to_the_complete_variable_reference():
    """El README lista las principales y remite a .env.example y al runbook (spec 15 §1)."""
    assert ".env.example" in README and "docs/despliegue-gcp.md" in README


def test_the_runbook_documents_every_environment_variable_the_app_reads():
    runbook = (ROOT / "docs" / "despliegue-gcp.md").read_text("utf-8")
    missing = [f.upper() for f in Settings.model_fields if f.upper() not in runbook]
    assert not missing, missing


@pytest.mark.parametrize(
    "name", ["POSTGRES_PASSWORD", "POSTGRES_USER", "POSTGRES_DB", "DEV_DB_PORT"]
)
def test_env_example_documents_the_compose_variables(name):
    assert name in ENV_EXAMPLE


def test_readme_warns_about_the_postgres_password_and_the_volume():
    assert "make clean" in README and "volumen" in README.lower()


def test_readme_states_where_it_has_been_tested():
    assert re.search(r"(?i)probad[oa] en linux", README)
    not_tested = r"(no se ha(n)? probado|sin probar)"
    assert re.search(rf"(?i)macos.{{0,80}}{not_tested}|{not_tested}.{{0,80}}macos", README)


def test_the_label_escaping_risk_stays_recorded_in_the_room_analysis_spec():
    assert "R-01" in SPEC_01


# --- .env.example ------------------------------------------------------------------------------


def test_env_example_has_every_variable_settings_reads_except_app_env():
    keys = set(env_example_keys())
    for field in Settings.model_fields:
        if field != "app_env":
            assert field.upper() in keys, field.upper()


def test_env_example_has_every_variable_the_compose_file_interpolates():
    code = "\n".join(
        re.sub(r"\s#.*$", "", line)
        for line in COMPOSE.splitlines()
        if not line.lstrip().startswith("#")
    )
    referenced = set(re.findall(r"\$\{(\w+)[:}-]", code))
    keys = set(env_example_keys())
    missing = {name for name in referenced if name not in keys}
    assert missing == set(), missing


def test_env_example_does_not_set_app_env_compose_pins_it_per_service():
    assert "APP_ENV" not in env_example_keys()
    assert "APP_ENV" in ENV_EXAMPLE  # pero lo explica en un comentario


@pytest.mark.parametrize("secret", ["GEMINI_API_KEY", "POSTGRES_PASSWORD", "DATABASE_URL"])
def test_env_example_secrets_are_empty(secret):
    assert env_example_keys()[secret] == ""


def test_env_example_contains_no_real_looking_secrets():
    assert not re.search(r"AIza[0-9A-Za-z_-]{10,}", ENV_EXAMPLE)  # claves de Google
    assert not re.search(r"postgres(ql)?://[^\s:@]+:[^\s@<]+@", ENV_EXAMPLE)  # URL con contraseña
    assert not re.search(r"(?i)(sk|ghp|xox[bp])[-_][0-9A-Za-z]{10,}", ENV_EXAMPLE)


def test_env_example_suggests_a_localhost_origin_for_pro():
    # dev (3000) y pro (3001): el navegador envía su Origin al refresh y al logout (spec 03 RN-13)
    assert env_example_keys()["ALLOWED_ORIGINS"] == "http://localhost:3000,http://localhost:3001"


# --- .gitignore --------------------------------------------------------------------------------


@pytest.mark.parametrize("pattern", [".env", ".env.*"])
def test_gitignore_ignores_the_env_files(pattern):
    assert pattern in GITIGNORE


def test_gitignore_only_re_includes_the_example():
    assert [line for line in GITIGNORE if line.startswith("!.env")] == ["!.env.example"]


# --- Puerta de la Fase B: no se despliega sin auth ni rate limiting (RN-15) ----

SPEC = (ROOT / "specs" / "deployment.md").read_text("utf-8")
MAKEFILE = (ROOT / "Makefile").read_text("utf-8")


def test_spec_records_the_phase_b_gate_as_rn_15():
    rn15 = re.search(r"^\d+\. \*\*RN-15[^\n]*", SPEC, flags=re.MULTILINE)  # su definición
    assert rn15, "falta RN-15"
    text = rn15.group(0)
    for needle in ("Cloud Run", "autenticación", "rate limiting", "análisis", "Gemini"):
        assert needle in text, needle


def test_spec_explains_why_the_gate_exists_the_endpoints_spend_the_gemini_quota():
    assert re.search(r"(?i)cuota|dinero", SPEC)
    assert re.search(r"(?i)en memoria.{0,80}instancia|instancia.{0,80}en memoria", SPEC)


def test_spec_has_a_phase_b_acceptance_criterion_for_the_gate():
    assert re.search(r"CA-14[^\n]*\(Fase B\)[^\n]*(autenticación|auth)", SPEC)


def test_spec_lists_the_gate_as_an_open_risk_and_in_the_owasp_table():
    assert re.search(r"(A01|API4)[^\n]*R-01|R-01[^\n]*(A01|API4)", SPEC)
    assert re.search(r"(?i)riesgos abiertos", SPEC)


def test_cd_success_criterion_depends_on_the_gate():
    ca7 = re.search(r"CA-7 \(Fase B\)[^\n]*", SPEC).group(0)
    assert "RN-15" in ca7


def test_make_deploy_message_states_the_gate():
    block = MAKEFILE.split("deploy:", 1)[1].split("\n\n", 1)[0]
    assert "autenticación" in block and "rate limiting" in block and "RN-15" in block


# --- Spec 03b: controles de coste documentados en docs/controles-de-coste.md --------------------


def test_cost_doc_gives_the_daily_budget_formula_and_says_costs_must_be_measured():
    assert "(ANALYSIS_GLOBAL_DAILY_CAP + suma de overrides) × coste por análisis" in COSTES
    assert "coste por análisis" in COSTES and "Gemini real" in COSTES


def test_cost_doc_explains_the_emergency_mode_with_both_variables_at_zero():
    assert "modo de emergencia" in COSTES.lower()
    assert "ANALYSIS_DAILY_QUOTA_PER_USER=0" in COSTES and "ANALYSIS_GLOBAL_DAILY_CAP=0" in COSTES
    assert "ANALYSIS_NOT_ENABLED" in COSTES


def test_cost_doc_documents_make_set_quota_with_limit_and_clear():
    assert "make set-quota EMAIL=" in COSTES and "LIMIT=" in COSTES and "CLEAR=1" in COSTES
    assert "0..1000" in COSTES or "0 a 1000" in COSTES
    assert "quota_override_changed" in COSTES


def test_cost_doc_documents_the_new_error_codes_and_that_pro_requires_both_variables():
    for code in ("ANALYSIS_NOT_ENABLED", "ANALYSIS_CAPACITY_REACHED"):
        assert code in COSTES, code
    for name in ("ANALYSIS_DAILY_QUOTA_PER_USER", "ANALYSIS_GLOBAL_DAILY_CAP"):
        row = next(line for line in COSTES.splitlines() if line.startswith(f"| `{name}`"))
        assert "obligatoria en pro" in row.lower(), name


def test_cost_doc_states_the_accepted_risks_of_the_cost_controls():
    text = COSTES.lower()
    assert "no hay endpoints http de administración" in text and "user_id" in COSTES
    assert "acceso a la bd" in text or "acceso a la base de datos" in text


# --- Supabase (spec 05a) ---------------------------------------------------------------------


def test_env_example_documents_supabase_variables_with_placeholders_only():
    """CA-11: `.env.supabase` y sus variables, con placeholders y sin ningún valor real."""
    assert ".env.supabase" in ENV_EXAMPLE and "session pooler" in ENV_EXAMPLE.lower()
    assert "sslmode=require" in ENV_EXAMPLE
    assert "<contraseña-codificada>" in ENV_EXAMPLE and "<ref>" in ENV_EXAMPLE
    # ninguna línea activa (sin `#`) lleva una URL real
    for line in ENV_EXAMPLE.splitlines():
        if line.startswith("DATABASE_URL=") or line.startswith("MIGRATION_DATABASE_URL="):
            assert line.endswith("="), line


def test_supabase_env_file_is_ignored_by_git_and_docker():
    for name in (".gitignore", ".dockerignore"):
        lines = (ROOT / name).read_text("utf-8").splitlines()
        assert ".env.*" in lines, name
