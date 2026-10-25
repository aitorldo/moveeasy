"""Makefile (spec deployment §5): se ejecuta con un `docker` falso que registra las llamadas."""

import os
import re
import shutil
import stat
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
PUBLIC_TARGETS = [
    "help",
    "dev",
    "pro",
    "pro-supabase",
    "migrate-supabase",
    "db-check-supabase",
    "ingest",
    "ingest-supabase",
    "eval-assistant",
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
    "deploy",
    "gcp-deploy",
]

pytestmark = pytest.mark.skipif(shutil.which("make") is None, reason="make no está instalado")

FAKE_DOCKER = """#!/bin/sh
echo "docker $*" >> "$FAKE_DOCKER_LOG"
case "$*" in
  *"-p moveeasy-dev"*" ps "*) [ -n "$FAKE_RUNNING_DEV" ] && echo dev-container-id ;;
  *"-p moveeasy-pro"*" ps "*) [ -n "$FAKE_RUNNING_PRO" ] && echo pro-container-id ;;
  *"-p moveeasy-supabase"*" ps "*) [ -n "$FAKE_RUNNING_SUPABASE" ] && echo supabase-container-id ;;
esac
exit ${FAKE_DOCKER_EXIT:-0}
"""

ENV_EXAMPLE = (ROOT / ".env.example").read_text("utf-8")


class Project:
    """Copia mínima del proyecto en tmp con un `docker` falso delante en el PATH."""

    def __init__(self, tmp_path: Path):
        self.dir = tmp_path / "proj"
        self.dir.mkdir()
        shutil.copy(ROOT / "Makefile", self.dir / "Makefile")
        shutil.copy(ROOT / ".env.example", self.dir / ".env.example")
        bin_dir = tmp_path / "bin"
        bin_dir.mkdir()
        fake = bin_dir / "docker"
        fake.write_text(FAKE_DOCKER)
        fake.chmod(0o755)
        self.log = tmp_path / "docker.log"
        self.bin = bin_dir

    def calls(self) -> list[str]:
        return self.log.read_text().splitlines() if self.log.exists() else []

    def make(self, *args: str, env: dict[str, str] | None = None, stdin: str = ""):
        full_env = {
            **os.environ,
            "PATH": f"{self.bin}:{os.environ['PATH']}",
            "FAKE_DOCKER_LOG": str(self.log),
            "FAKE_DOCKER_EXIT": "0",
            **(env or {}),
        }
        return subprocess.run(  # noqa: S603 - make del sistema, argumentos del propio test
            ["make", *args],  # noqa: S607 - se busca `make` en el PATH a propósito
            cwd=self.dir,
            env=full_env,
            input=stdin,
            capture_output=True,
            text=True,
            timeout=60,
        )

    def write_env(self, name: str, **values: str) -> Path:
        lines = [f"{key}={value}" for key, value in values.items()]
        path = self.dir / name
        path.write_text("\n".join(lines) + "\n")
        path.chmod(0o600)
        return path


@pytest.fixture
def project(tmp_path) -> Project:
    return Project(tmp_path)


DEV_VALUES = {"POSTGRES_PASSWORD": "x"}
EXISTING_DEV_VALUES = {"POSTGRES_PASSWORD": "mi-clave-existente"}
PRO_VALUES = {
    "POSTGRES_PASSWORD": "pw-pro-SECRET1",
    "DATABASE_URL": "postgresql://u:pw-pro-SECRET1@db-pro:5432/moveeasy",
    "GEMINI_API_KEY": "AIza-SECRET2",
    "ALLOWED_ORIGINS": "http://localhost:3000",
    "JWT_SECRET": "jwt-pro-SECRET3-0123456789-0123456789-ab",
    "ANALYSIS_DAILY_QUOTA_PER_USER": "3",
    "ANALYSIS_GLOBAL_DAILY_CAP": "100",
    "ASSISTANT_GLOBAL_DAILY_CAP": "200",
}


# --- help y contrato de targets ----------------------------------------------------------------


def test_default_goal_is_help_and_lists_every_target(project):
    result = project.make()
    assert result.returncode == 0
    for target in PUBLIC_TARGETS:
        assert re.search(rf"\b{target}\b", result.stdout), target
    assert project.calls() == []  # help no toca docker


def test_every_public_target_has_a_help_line():
    text = (ROOT / "Makefile").read_text("utf-8")
    for target in PUBLIC_TARGETS:
        assert re.search(rf"^{target}:.*## .+", text, flags=re.MULTILINE), target


def test_phony_targets_and_default_goal_are_declared():
    text = (ROOT / "Makefile").read_text("utf-8")
    assert ".DEFAULT_GOAL := help" in text
    phony = " ".join(re.findall(r"^\.PHONY:(.*)$", text, flags=re.MULTILINE))
    for target in PUBLIC_TARGETS:
        assert target in phony.split(), target


def test_dev_and_pro_use_different_compose_project_names():
    text = (ROOT / "Makefile").read_text("utf-8")
    assert "-p moveeasy-dev" in text and "-p moveeasy-pro" in text


# --- make dev ----------------------------------------------------------------------------------


def test_dev_creates_env_dev_from_the_example_with_a_random_password_and_mode_600(project):
    result = project.make("dev")
    assert result.returncode == 0, result.stderr
    env_dev = project.dir / ".env.dev"
    assert env_dev.exists()
    assert stat.S_IMODE(env_dev.stat().st_mode) == 0o600
    lines = env_dev.read_text().splitlines()
    password = next(
        line.split("=", 1)[1] for line in lines if line.startswith("POSTGRES_PASSWORD=")
    )
    assert re.fullmatch(r"[A-Za-z0-9]{32}", password), "URL-safe y de 32 caracteres"
    # JWT_SECRET (spec 03, RN-11) se genera junto a la contraseña: aleatorio, >= 32 bytes
    secret = next(line.split("=", 1)[1] for line in lines if line.startswith("JWT_SECRET="))
    assert re.fullmatch(r"[A-Za-z0-9]{64}", secret)
    generated = ("POSTGRES_PASSWORD=", "JWT_SECRET=")
    others = [line for line in lines if not line.startswith(generated)]
    expected = [line for line in ENV_EXAMPLE.splitlines() if not line.startswith(generated)]
    assert others == expected


def test_dev_generates_a_different_password_each_time(tmp_path):
    passwords = set()
    for index in range(3):
        (tmp_path / str(index)).mkdir()
        project = Project(tmp_path / str(index))
        project.make("dev")
        text = (project.dir / ".env.dev").read_text()
        passwords.add(re.search(r"^POSTGRES_PASSWORD=(.+)$", text, flags=re.MULTILINE).group(1))
    assert len(passwords) == 3


def test_dev_never_overwrites_an_existing_env_dev(project):
    original = project.write_env("env-dev-tmp", **EXISTING_DEV_VALUES)
    shutil.move(original, project.dir / ".env.dev")
    os.utime(project.dir / ".env.example")  # el ejemplo es más nuevo: make no debe regenerar
    assert project.make("dev").returncode == 0
    text = (project.dir / ".env.dev").read_text()
    # Lo que había se conserva tal cual (la contraseña de Postgres está fijada en el volumen)...
    assert text.startswith("POSTGRES_PASSWORD=mi-clave-existente\n")
    # ...y solo se AÑADE el JWT_SECRET que le faltaba
    assert re.fullmatch(r"POSTGRES_PASSWORD=mi-clave-existente\nJWT_SECRET=[A-Za-z0-9]{64}\n", text)


def test_dev_jwt_secret_is_different_each_time_and_never_printed(tmp_path):
    secrets = set()
    for index in range(3):
        (tmp_path / str(index)).mkdir()
        project = Project(tmp_path / str(index))
        result = project.make("dev")
        text = (project.dir / ".env.dev").read_text()
        secret = re.search(r"^JWT_SECRET=(.+)$", text, flags=re.MULTILINE).group(1)
        assert secret not in result.stdout + result.stderr
        secrets.add(secret)
    assert len(secrets) == 3


def test_dev_keeps_an_existing_jwt_secret_and_fills_an_empty_one(project):
    path = project.write_env("env-dev-tmp", POSTGRES_PASSWORD="pw", JWT_SECRET="ya-existente")
    shutil.move(path, project.dir / ".env.dev")
    project.make("dev")
    assert (
        project.dir / ".env.dev"
    ).read_text() == "POSTGRES_PASSWORD=pw\nJWT_SECRET=ya-existente\n"

    path = project.write_env("env-dev-tmp", POSTGRES_PASSWORD="pw", JWT_SECRET="", OTRA="x")
    shutil.move(path, project.dir / ".env.dev")
    project.make("dev")
    text = (project.dir / ".env.dev").read_text().splitlines()
    assert text[0] == "POSTGRES_PASSWORD=pw" and text[2] == "OTRA=x"  # el resto, en su sitio
    assert re.fullmatch(r"JWT_SECRET=[A-Za-z0-9]{64}", text[1])
    assert stat.S_IMODE((project.dir / ".env.dev").stat().st_mode) == 0o600


def test_dev_starts_the_dev_profile_with_its_own_project_and_waits_for_health(project):
    project.make("dev")
    (call,) = [c for c in project.calls() if " up " in c]
    assert "compose" in call and "-p moveeasy-dev" in call
    assert "--env-file .env.dev" in call and "--profile dev" in call
    assert call.endswith("up -d --build --wait")
    assert "moveeasy-pro" not in call and "--profile pro" not in call


def test_dev_prints_the_url_and_does_not_leak_the_password(project):
    result = project.make("dev")
    assert "http://localhost:8000" in result.stdout
    password = re.search(
        r"^POSTGRES_PASSWORD=(.+)$", (project.dir / ".env.dev").read_text(), flags=re.MULTILINE
    ).group(1)
    assert password not in result.stdout + result.stderr


def test_dev_failure_exits_nonzero_and_points_to_the_logs(project):
    result = project.make("dev", env={"FAKE_DOCKER_EXIT": "1"})
    assert result.returncode != 0
    assert "make logs ENV=dev" in result.stdout + result.stderr


def test_a_missing_docker_gives_a_clear_message_before_creating_anything(project):
    result = project.make("dev", env={"DOCKER": "docker-que-no-existe"})
    assert result.returncode != 0
    assert "docker" in (result.stdout + result.stderr).lower()
    assert not (project.dir / ".env.dev").exists()


# --- make pro ----------------------------------------------------------------------------------


def test_pro_without_env_pro_fails_with_instructions_and_never_generates_it(project):
    result = project.make("pro")
    out = result.stdout + result.stderr
    assert result.returncode != 0
    assert "cp .env.example .env.pro" in out
    assert not (project.dir / ".env.pro").exists()
    assert project.calls() == []


def test_pro_with_missing_variables_names_them_but_never_prints_any_value(project):
    project.write_env(
        "env-tmp", POSTGRES_PASSWORD=PRO_VALUES["POSTGRES_PASSWORD"], GEMINI_API_KEY=""
    )
    shutil.move(project.dir / "env-tmp", project.dir / ".env.pro")
    result = project.make("pro")
    out = result.stdout + result.stderr
    assert result.returncode != 0
    for name in (
        "DATABASE_URL",
        "GEMINI_API_KEY",
        "ALLOWED_ORIGINS",
        "JWT_SECRET",
        "ANALYSIS_DAILY_QUOTA_PER_USER",
        "ANALYSIS_GLOBAL_DAILY_CAP",
    ):
        assert name in out
    assert "POSTGRES_PASSWORD" not in out.split("Faltan")[-1]  # esa sí está
    assert "pw-pro-SECRET1" not in out
    assert project.calls() == []


def test_pro_with_everything_starts_the_pro_profile(project):
    project.write_env("env-tmp", **PRO_VALUES)
    shutil.move(project.dir / "env-tmp", project.dir / ".env.pro")
    result = project.make("pro")
    assert result.returncode == 0, result.stderr
    (call,) = [c for c in project.calls() if " up " in c]
    assert "-p moveeasy-pro" in call and "--env-file .env.pro" in call and "--profile pro" in call
    assert call.endswith("up -d --build --wait")
    assert "http://localhost:8080" in result.stdout
    for secret in ("pw-pro-SECRET1", "AIza-SECRET2"):
        assert secret not in result.stdout + result.stderr


def test_pro_tightens_env_pro_to_600_when_it_is_readable_by_others(project):
    path = project.write_env("env-tmp", **PRO_VALUES)
    shutil.move(path, project.dir / ".env.pro")
    (project.dir / ".env.pro").chmod(0o644)
    result = project.make("pro")
    assert result.returncode == 0
    assert stat.S_IMODE((project.dir / ".env.pro").stat().st_mode) == 0o600
    assert ".env.pro" in result.stdout and "600" in result.stdout  # lo dice


def test_pro_tightens_even_a_world_writable_env_pro(project):
    path = project.write_env("env-tmp", **PRO_VALUES)
    shutil.move(path, project.dir / ".env.pro")
    (project.dir / ".env.pro").chmod(0o666)
    project.make("pro")
    assert stat.S_IMODE((project.dir / ".env.pro").stat().st_mode) == 0o600


def test_pro_does_not_touch_the_content_when_tightening_permissions(project):
    path = project.write_env("env-tmp", **PRO_VALUES)
    shutil.move(path, project.dir / ".env.pro")
    before = (project.dir / ".env.pro").read_text()
    (project.dir / ".env.pro").chmod(0o644)
    project.make("pro")
    assert (project.dir / ".env.pro").read_text() == before


def test_pro_is_quiet_about_permissions_when_env_pro_is_already_600(project):
    path = project.write_env("env-tmp", **PRO_VALUES)
    shutil.move(path, project.dir / ".env.pro")
    out = project.make("pro").stdout
    assert "permisos" not in out and "chmod" not in out


# --- make down / logs / clean ------------------------------------------------------------------


def test_down_never_removes_volumes(project):
    project.make("down", env={"FAKE_RUNNING_DEV": "1", "FAKE_RUNNING_PRO": "1"})
    downs = [c for c in project.calls() if " down" in c]
    assert len(downs) == 2
    for call in downs:
        assert " -v" not in call and "--volumes" not in call


def test_down_only_touches_environments_that_are_running(project):
    project.make("down", env={"FAKE_RUNNING_DEV": "1"})
    downs = [c for c in project.calls() if " down" in c]
    assert len(downs) == 1 and "-p moveeasy-dev" in downs[0]


def test_down_with_env_limits_it_to_that_environment(project):
    project.make("down", "ENV=pro", env={"FAKE_RUNNING_DEV": "1", "FAKE_RUNNING_PRO": "1"})
    downs = [c for c in project.calls() if " down" in c]
    assert len(downs) == 1 and "-p moveeasy-pro" in downs[0]


def test_down_with_nothing_running_is_a_friendly_no_op(project):
    result = project.make("down")
    assert result.returncode == 0
    assert [c for c in project.calls() if " down" in c] == []


def test_down_does_not_need_any_env_file(project):
    assert project.make("down", env={"FAKE_RUNNING_DEV": "1"}).returncode == 0
    assert not (project.dir / ".env.dev").exists()


def test_logs_follows_the_only_running_environment(project):
    project.make("logs", env={"FAKE_RUNNING_PRO": "1"})
    (call,) = [c for c in project.calls() if " logs" in c]
    assert "-p moveeasy-pro" in call and "-f" in call


def test_logs_with_both_running_asks_for_env(project):
    result = project.make("logs", env={"FAKE_RUNNING_DEV": "1", "FAKE_RUNNING_PRO": "1"})
    assert result.returncode != 0 and "ENV=" in result.stdout + result.stderr
    assert [c for c in project.calls() if " logs" in c] == []


def test_logs_with_nothing_running_says_so(project):
    result = project.make("logs")
    assert result.returncode != 0
    assert "make dev" in result.stdout + result.stderr


def test_logs_with_explicit_env(project):
    project.make("logs", "ENV=dev", env={"FAKE_RUNNING_DEV": "1", "FAKE_RUNNING_PRO": "1"})
    (call,) = [c for c in project.calls() if " logs" in c]
    assert "-p moveeasy-dev" in call


def test_clean_asks_for_confirmation_and_aborts_by_default(project):
    path = project.write_env("env-tmp", **DEV_VALUES)
    shutil.move(path, project.dir / ".env.dev")
    result = project.make("clean", stdin="")
    assert result.returncode != 0
    assert (project.dir / ".env.dev").exists()
    assert [c for c in project.calls() if " down" in c] == []


def test_clean_aborts_when_the_answer_is_no(project):
    path = project.write_env("env-tmp", **DEV_VALUES)
    shutil.move(path, project.dir / ".env.dev")
    result = project.make("clean", stdin="n\n")
    assert result.returncode != 0 and (project.dir / ".env.dev").exists()


def test_clean_removes_the_dev_volume_and_env_dev_together(project):
    path = project.write_env("env-tmp", **DEV_VALUES)
    shutil.move(path, project.dir / ".env.dev")
    result = project.make("clean", "FORCE=1")
    assert result.returncode == 0, result.stderr
    (call,) = [c for c in project.calls() if " down" in c]
    assert "-p moveeasy-dev" in call and "down -v" in call
    assert not (project.dir / ".env.dev").exists()


def test_clean_accepts_an_interactive_yes(project):
    path = project.write_env("env-tmp", **DEV_VALUES)
    shutil.move(path, project.dir / ".env.dev")
    assert project.make("clean", stdin="y\n").returncode == 0
    assert not (project.dir / ".env.dev").exists()


def test_clean_pro_removes_the_pro_volume_but_never_env_pro(project):
    path = project.write_env("env-tmp", **PRO_VALUES)
    shutil.move(path, project.dir / ".env.pro")
    result = project.make("clean", "ENV=pro", "FORCE=1")
    assert result.returncode == 0
    (call,) = [c for c in project.calls() if " down" in c]
    assert "-p moveeasy-pro" in call and "down -v" in call
    assert (project.dir / ".env.pro").exists()  # tus secretos: nunca se borran solos


# --- make seed-demo (spec 03): usuario de prueba, SOLO en dev -----------------------------------


def test_seed_demo_runs_the_seed_in_the_dev_project_only(project):
    result = project.make("seed-demo")
    assert result.returncode == 0, result.stderr
    (call,) = [c for c in project.calls() if " run " in c]
    assert "-p moveeasy-dev" in call and "--profile dev" in call and "api-dev" in call
    assert "python -m moveeasy.interfaces.cli.seed_demo" in call
    assert "--no-deps" not in call  # necesita la BD y las migraciones
    assert not any("moveeasy-pro" in c or "--profile pro" in c for c in project.calls())


def test_seed_demo_refuses_env_pro_and_never_touches_docker(project):
    result = project.make("seed-demo", "ENV=pro")
    assert result.returncode != 0
    assert (
        "solo" in (result.stdout + result.stderr).lower() and "dev" in result.stdout + result.stderr
    )
    assert project.calls() == []


def test_seed_demo_is_not_run_by_any_other_target():
    text = (ROOT / "Makefile").read_text("utf-8")
    assert len(re.findall(r"seed_demo", text)) == 1  # solo la receta de seed-demo la invoca


# --- targets del frontend (spec 04 §8) ---------------------------------------------------------


@pytest.mark.parametrize(
    "target,command",
    [
        ("web-lint", "npm run lint"),
        ("web-test", "npm test --"),
        ("api-types", "env OPENAPI_URL=http://api-dev:8000/openapi.json npm run api-types"),
        ("catalog-types", "npm run catalog-types"),
    ],
)
def test_web_targets_run_in_the_web_dev_container_without_starting_the_api(
    project, target, command
):
    result = project.make(target)
    assert result.returncode == 0, result.stderr
    (call,) = [c for c in project.calls() if " run " in c]
    assert "-p moveeasy-dev" in call and "--profile dev" in call
    assert "run --rm --no-deps -T web-dev " + command in call
    assert not any("moveeasy-pro" in c for c in project.calls())


def test_web_test_passes_extra_arguments(project):
    project.make("web-test", "ARGS=src/lib -t proxy")
    (call,) = [c for c in project.calls() if " run " in c]
    assert call.endswith("npm test -- src/lib -t proxy")


def test_e2e_relaxes_only_the_api_limits_that_a_suite_would_exhaust_and_runs_playwright(project):
    (project.dir / "frontend").mkdir()
    result = project.make("e2e", "NPX=echo npx")
    assert result.returncode == 0, result.stderr
    assert "npx playwright test" in result.stdout  # corre dentro de frontend/
    (up,) = [c for c in project.calls() if " up " in c]
    assert "-p moveeasy-dev" in up and up.endswith("up -d --build --wait")
    text = (ROOT / "Makefile").read_text("utf-8")
    block = text[text.index("\ne2e:") :].split("\n\n")[0]
    for name in (
        "RATE_LIMIT_REGISTER",
        "RATE_LIMIT_REFRESH",
        "RATE_LIMIT_ANALYZE_USER",
        "RATE_LIMIT_WRITE_USER",  # spec 06: las escrituras del inventario también se relajan
        "RATE_LIMIT_WRITE_IP",
        "ANALYSIS_DAILY_QUOTA_PER_USER=3",
        "REGISTRATION_MODE=open",  # spec 03c: por defecto el registro está cerrado
        "CAPTCHA_PROVIDER=disabled",
    ):
        assert name in block
    assert (
        "RATE_LIMIT_LOGIN=" not in block
    )  # el límite de login por (email, IP) se prueba en el e2e
    assert "make dev" in result.stdout  # avisa de cómo restablecer los límites


def test_e2e_without_node_fails_with_a_clear_message(project):
    result = project.make("e2e", "NPX=no-existe-npx")
    assert result.returncode != 0
    assert "Node.js" in result.stdout + result.stderr
    assert project.calls() == []


# --- make test / lint / deploy -----------------------------------------------------------------


def test_test_runs_pytest_in_the_dev_container_starting_the_database(project):
    project.make("test")
    (call,) = [c for c in project.calls() if " run " in c]
    assert "-p moveeasy-dev" in call and "--profile dev" in call
    # Sin --no-deps: db-dev debe arrancar (tests de integración con Postgres real, spec 03)
    assert "run --rm --build -T api-dev pytest" in call
    assert "--no-deps" not in call
    assert (project.dir / ".env.dev").exists()  # lo genera si falta


def test_test_passes_extra_arguments_to_pytest(project):
    project.make("test", "ARGS=tests/unit -k settings")
    (call,) = [c for c in project.calls() if " run " in c]
    assert call.endswith("pytest tests/unit -k settings")


def test_test_propagates_a_failure_exit_code(project):
    assert project.make("test", env={"FAKE_DOCKER_EXIT": "1"}).returncode != 0


def test_lint_runs_ruff_format_import_linter_and_mypy_in_the_container(project):
    project.make("lint")
    (call,) = [c for c in project.calls() if " run " in c]
    for command in ("ruff check .", "ruff format --check .", "lint-imports", "mypy"):
        assert command in call, command
    assert "--cache-dir /tmp" in call  # el repo montado no es escribible por el usuario no-root
    assert "&&" in call  # falla al primer error


def test_deploy_is_not_used_and_points_to_gcp_deploy(project):
    result = project.make("deploy")
    out = result.stdout + result.stderr
    assert result.returncode != 0
    assert "Fase B" in out and "specs/deployment.md" in out and "make gcp-deploy" in out
    assert project.calls() == []


def test_gcp_deploy_runs_the_local_script_with_the_region_and_nothing_from_github(project):
    """Spec 05b D-23: el fallback manual no lee variables de GitHub ni toca docker por su cuenta."""
    dry = project.make("-n", "gcp-deploy")
    assert dry.returncode == 0
    assert "scripts/gcp/local-deploy.sh" in dry.stdout
    assert 'REGION="europe-southwest1"' in dry.stdout
    override = project.make("-n", "gcp-deploy", "GCP_REGION=europe-west1")
    assert 'REGION="europe-west1"' in override.stdout
    text = (ROOT / "Makefile").read_text("utf-8")
    recipe = text.split("\ngcp-deploy:", 1)[1].split("\n\n", 1)[0]
    assert "GITHUB" not in recipe.upper() and "API_URL" not in recipe
    assert project.calls() == []


def test_the_makefile_never_uses_sudo_or_privileged_flags():
    text = (ROOT / "Makefile").read_text("utf-8")
    assert "sudo" not in text and "--privileged" not in text


def test_the_generated_password_is_never_passed_as_a_command_line_argument():
    # los argumentos de un proceso son visibles para otros usuarios (ps); el entorno, no
    text = (ROOT / "Makefile").read_text("utf-8")
    assert "awk -v" not in text
    assert 'ENVIRON["PW"]' in text


GNU_ONLY = [
    r"\bsed\s+-i\b",  # BSD exige un argumento tras -i
    r"\bstat\s+-c\b",  # BSD usa -f
    r"\bgrep\s+-\w*P",  # grep -P no existe en BSD
    r"\breadlink\s+-f\b",
    r"\bdate\s+-d\b",
    r"\bxargs\s+-r\b",
    r"-printf\b",
    r"\bcp\s+-a\b",
    r"\binstall\s+-D\b",
    r"\bmktemp\s+--",
]


@pytest.mark.parametrize("path", ["Makefile", "scripts/docker_smoke.sh"])
def test_no_gnu_only_constructs_so_the_scripts_do_not_depend_on_linux(path):
    text = (ROOT / path).read_text("utf-8")
    code = "\n".join(line for line in text.splitlines() if not line.lstrip().startswith("#"))
    for pattern in GNU_ONLY:
        assert not re.search(pattern, code), (path, pattern)


def test_the_makefile_does_not_use_stat_at_all():
    text = (ROOT / "Makefile").read_text("utf-8")
    code = "\n".join(line for line in text.splitlines() if not line.lstrip().startswith("#"))
    assert not re.search(r"\bstat\b", code)


def test_permissions_are_checked_with_posix_find_perm_and_files_are_created_with_umask_077():
    text = (ROOT / "Makefile").read_text("utf-8")
    assert "find .env.pro -perm 600" in text
    assert "umask 077" in text  # .env.dev nace en 600, sin ventana en la que otros lo lean


# --- bash con -e, -u y pipefail (make usa dash por defecto, que no tiene pipefail) -------------


def header_lines() -> list[str]:
    text = (ROOT / "Makefile").read_text("utf-8")
    return [line for line in text.splitlines() if line.startswith(("SHELL", ".SHELLFLAGS"))]


def test_makefile_runs_recipes_with_bash_and_errexit_nounset_pipefail():
    assert header_lines() == ["SHELL := /bin/bash", ".SHELLFLAGS := -eu -o pipefail -c"]


def test_the_shell_settings_come_before_the_first_target():
    text = (ROOT / "Makefile").read_text("utf-8").splitlines()
    first_target = next(i for i, line in enumerate(text) if re.match(r"^[A-Za-z.][\w.-]*:", line))
    assert (
        max(i for i, line in enumerate(text) if line.startswith(("SHELL", ".SHELLFLAGS")))
        < first_target
    )


def run_probe(tmp_path, recipe: str):
    makefile = tmp_path / "Probe.mk"
    makefile.write_text("\n".join([*header_lines(), "", "probe:", f"\t@{recipe}", ""]))
    return subprocess.run(  # noqa: S603 - make del sistema, Makefile generado por el propio test
        ["make", "-f", str(makefile), "probe"],  # noqa: S607
        cwd=tmp_path,
        capture_output=True,
        text=True,
        timeout=30,
    )


def test_a_failing_command_in_a_pipeline_fails_the_recipe(tmp_path):
    # con `sh` (dash) sin pipefail esto saldría 0: así se escondían los fallos de `pytest | grep`
    assert run_probe(tmp_path, "false | true").returncode != 0


def test_an_unset_variable_fails_the_recipe(tmp_path):
    assert run_probe(tmp_path, 'echo "$$VARIABLE_QUE_NO_EXISTE"').returncode != 0


def test_a_failing_command_aborts_the_recipe_without_running_the_next_one(tmp_path):
    result = run_probe(tmp_path, "false; echo SIGUE")
    assert result.returncode != 0 and "SIGUE" not in result.stdout


def test_a_healthy_pipeline_still_works(tmp_path):
    assert run_probe(tmp_path, "echo hola | grep -q hola").returncode == 0


def test_the_password_generation_survives_pipefail(project):
    # `tr ... < /dev/urandom | head -c 32` recibe SIGPIPE (141): con pipefail hay que protegerlo
    project.make("dev")
    text = (project.dir / ".env.dev").read_text()
    assert re.search(r"^POSTGRES_PASSWORD=[A-Za-z0-9]{32}$", text, flags=re.MULTILINE)


def test_the_password_generation_checks_its_length_and_never_writes_a_short_one():
    text = (ROOT / "Makefile").read_text("utf-8")
    assert "${#pw}" in text and "-eq 32" in text


@pytest.mark.parametrize("missing", ["ANALYSIS_DAILY_QUOTA_PER_USER", "ANALYSIS_GLOBAL_DAILY_CAP"])
def test_pro_without_one_cost_control_variable_names_only_that_one(project, missing):
    """Spec 03b CA-6: `make pro` no arranca sin las variables de coste y nombra la que falta."""
    values = {k: v for k, v in PRO_VALUES.items() if k != missing}
    project.write_env("env-tmp", **values)
    shutil.move(project.dir / "env-tmp", project.dir / ".env.pro")
    result = project.make("pro")
    out = result.stdout + result.stderr
    assert result.returncode != 0 and missing in out
    assert project.calls() == []


def test_pro_accepts_zero_as_a_value_for_both_cost_variables(project):
    """Modo emergencia: `0` es un valor válido (la comprobación solo mira que no esté vacía)."""
    values = {**PRO_VALUES, "ANALYSIS_DAILY_QUOTA_PER_USER": "0", "ANALYSIS_GLOBAL_DAILY_CAP": "0"}
    project.write_env("env-tmp", **values)
    shutil.move(project.dir / "env-tmp", project.dir / ".env.pro")
    assert project.make("pro").returncode == 0


# --- make set-quota (spec 03b §7): overrides de cuota en local ------------------------------------


def set_quota_call(project, *args):
    result = project.make("set-quota", *args)
    return result, [c for c in project.calls() if " run " in c]


def test_set_quota_runs_the_cli_in_the_dev_project_with_the_limit(project):
    result, (call,) = set_quota_call(project, "EMAIL=ana@example.com", "LIMIT=25")
    assert result.returncode == 0, result.stderr
    assert "-p moveeasy-dev" in call and "--profile dev" in call and "api-dev" in call
    assert "python -m moveeasy.interfaces.cli.set_quota" in call
    assert "--email ana@example.com" in call and "--limit 25" in call and "--clear" not in call
    assert "--no-deps" not in call  # necesita la BD y las migraciones
    assert not any("moveeasy-pro" in c or "--profile pro" in c for c in project.calls())


def test_set_quota_clear_uses_the_clear_flag(project):
    result, (call,) = set_quota_call(project, "EMAIL=ana@example.com", "CLEAR=1")
    assert result.returncode == 0, result.stderr
    assert "--clear" in call and "--limit" not in call


def test_set_quota_zero_is_a_valid_limit(project):
    result, (call,) = set_quota_call(project, "EMAIL=ana@example.com", "LIMIT=0")
    assert result.returncode == 0 and "--limit 0" in call


@pytest.mark.parametrize(
    "args",
    [
        [],
        ["LIMIT=5"],
        ["EMAIL=ana@example.com"],
        ["EMAIL=ana@example.com", "LIMIT=5", "CLEAR=1"],
    ],
)
def test_set_quota_without_enough_or_with_conflicting_arguments_explains_the_usage(project, args):
    result, calls = set_quota_call(project, *args)
    assert result.returncode != 0 and "make set-quota" in result.stdout + result.stderr
    assert calls == []


def test_set_quota_refuses_pro_because_the_production_path_is_the_admin_job(project):
    result, calls = set_quota_call(project, "EMAIL=ana@example.com", "LIMIT=5", "ENV=pro")
    assert result.returncode != 0 and calls == []


def test_set_quota_does_not_let_the_email_inject_shell_commands(project, tmp_path):
    marker = tmp_path / "pwned"
    result, calls = set_quota_call(project, f"EMAIL=a@b.c; touch {marker}", "LIMIT=1")
    assert not marker.exists()


def test_e2e_write_limit_relaxation_is_only_in_the_e2e_target():
    """Las relajaciones de límites de escritura solo viven en el target e2e."""
    text = (ROOT / "Makefile").read_text("utf-8")
    start = text.index("\ne2e:")
    end = text.index("\n\n", start)
    outside = text[:start] + text[end:]
    assert "RATE_LIMIT_WRITE_USER" not in outside and "RATE_LIMIT_WRITE_IP" not in outside
    compose = (ROOT / "docker-compose.yml").read_text("utf-8")
    assert "1000/minute" not in compose


# --- Supabase (spec 05a) -------------------------------------------------------------------------
SUPABASE_URL = (
    "postgresql://postgres.abc:pw-supa-SECRET4@aws-0-eu.pooler.supabase.com:5432/postgres"
)


def write_supabase_env(project, **overrides):
    project.write_env("env-tmp", **PRO_VALUES)
    shutil.move(project.dir / "env-tmp", project.dir / ".env.pro")
    values = {"DATABASE_URL": SUPABASE_URL + "?sslmode=require", **overrides}
    project.write_env("env-tmp", **values)
    shutil.move(project.dir / "env-tmp", project.dir / ".env.supabase")


def test_supabase_targets_without_env_supabase_fail_with_instructions_and_never_touch_docker(
    project,
):
    project.write_env("env-tmp", **PRO_VALUES)
    shutil.move(project.dir / "env-tmp", project.dir / ".env.pro")
    for target in ("pro-supabase", "migrate-supabase", "db-check-supabase"):
        result = project.make(target, "CONFIRM=yes")
        assert result.returncode != 0
        assert ".env.supabase" in result.stdout + result.stderr
    assert project.calls() == []


def test_supabase_targets_without_env_pro_fail(project):
    result = project.make("pro-supabase")
    assert result.returncode != 0 and ".env.pro" in result.stdout + result.stderr
    assert project.calls() == []


def test_supabase_with_missing_database_url_names_it_without_values(project):
    write_supabase_env(project, DATABASE_URL="")
    result = project.make("db-check-supabase")
    out = result.stdout + result.stderr
    assert result.returncode != 0 and "DATABASE_URL" in out
    assert "pw-pro-SECRET1" not in out and project.calls() == []


def test_pro_supabase_checks_migrations_then_starts_only_the_supabase_profile(project):
    """CA-1: sin Postgres local; carga .env.pro y luego .env.supabase."""
    write_supabase_env(project)
    result = project.make("pro-supabase")
    assert result.returncode == 0, result.stderr
    calls = project.calls()
    check, up = calls[0], calls[-1]
    assert "-p moveeasy-supabase --env-file .env.pro --env-file .env.supabase" in check
    assert "--profile supabase-migrate run --rm --build -T migrate-supabase" in check
    assert check.endswith("persistence.migrate --check")
    assert "--profile supabase" in up and up.endswith("up -d --build --wait")
    assert all("db-pro" not in c and "--profile pro" not in c for c in calls)
    assert "http://localhost:3001" in result.stdout
    for secret in ("pw-supa-SECRET4", "pw-pro-SECRET1", "AIza-SECRET2"):
        assert secret not in result.stdout + result.stderr


def test_pro_supabase_does_not_start_anything_when_migrations_are_pending(project):
    write_supabase_env(project)
    result = project.make("pro-supabase", env={"FAKE_DOCKER_EXIT": "2"})
    assert result.returncode != 0
    assert "make migrate-supabase CONFIRM=yes" in result.stdout + result.stderr
    assert not any(" up " in c for c in project.calls())


def test_migrate_supabase_requires_confirm_and_only_shows_the_target_without_it(project):
    """CA-2: sin CONFIRM=yes no ejecuta nada."""
    write_supabase_env(project)
    result = project.make("migrate-supabase")
    assert result.returncode != 0
    assert "CONFIRM=yes" in result.stdout + result.stderr
    (call,) = project.calls()
    assert call.endswith("persistence.migrate --show-target")


def test_migrate_supabase_with_confirm_migrates_and_never_prints_secrets(project):
    write_supabase_env(project)
    result = project.make("migrate-supabase", "CONFIRM=yes")
    assert result.returncode == 0, result.stderr
    show, migrate = project.calls()
    assert show.endswith("--show-target") and migrate.endswith("persistence.migrate")
    assert "-p moveeasy-supabase" in migrate and "--profile supabase-migrate" in migrate
    assert "pw-supa-SECRET4" not in result.stdout + result.stderr


def test_db_check_supabase_runs_the_read_only_check_module(project):
    write_supabase_env(project)
    result = project.make("db-check-supabase")
    assert result.returncode == 0, result.stderr
    (call,) = project.calls()
    assert call.endswith("python -m moveeasy.infrastructure.persistence.check")


def test_supabase_env_permissions_are_tightened_to_600(project):
    write_supabase_env(project)
    (project.dir / ".env.supabase").chmod(0o644)
    result = project.make("db-check-supabase")
    assert result.returncode == 0
    assert stat.S_IMODE((project.dir / ".env.supabase").stat().st_mode) == 0o600


def test_down_and_clean_with_env_supabase(project):
    result = project.make("down", "ENV=supabase", env={"FAKE_RUNNING_SUPABASE": "1"})
    assert result.returncode == 0
    clean = project.make("clean", "ENV=supabase", "FORCE=1")
    assert clean.returncode != 0 and "Supabase" in clean.stdout + clean.stderr
    assert not any("down -v" in c for c in project.calls())


def test_the_supabase_targets_do_not_change_dev_and_pro_targets():
    lines = (ROOT / "Makefile").read_text("utf-8").splitlines()
    start = next(i for i, line in enumerate(lines) if line.startswith("pro:"))
    recipe = [lines[start]]
    for line in lines[start + 1 :]:
        if not line.startswith("\t"):
            break
        recipe.append(line)
    block = "\n".join(recipe)
    assert "$(PRO) up -d --build --wait" in block and "supabase" not in block


def test_set_quota_kind_assistant_passes_the_flag(project):
    """Spec 07a RN-18: cuota propia del chat."""
    result, (call,) = set_quota_call(project, "EMAIL=ana@example.com", "LIMIT=5", "KIND=assistant")
    assert result.returncode == 0 and call.endswith("--limit 5 --kind assistant")


def test_set_quota_clear_with_kind_assistant(project):
    result, (call,) = set_quota_call(project, "EMAIL=ana@example.com", "CLEAR=1", "KIND=assistant")
    assert result.returncode == 0 and call.endswith("--clear --kind assistant")


def test_set_quota_rejects_other_kinds_before_reaching_the_shell(project, tmp_path):
    marker = tmp_path / "pwned"
    result, calls = set_quota_call(
        project, "EMAIL=ana@example.com", "LIMIT=5", f"KIND=x; touch {marker}"
    )
    assert result.returncode != 0 and calls == [] and not marker.exists()


def test_set_quota_without_kind_is_the_analysis_command_as_always(project):
    result, (call,) = set_quota_call(project, "EMAIL=ana@example.com", "LIMIT=5")
    assert result.returncode == 0 and "--kind" not in call


# --- Ingesta del conocimiento del asistente (spec 07a D10) ---------------------------------------


def test_ingest_runs_the_cli_in_the_dev_project_only(project):
    result = project.make("ingest")
    assert result.returncode == 0, result.stderr
    (call,) = project.calls()
    assert "-p moveeasy-dev" in call and "--profile dev" in call and "api-dev" in call
    assert call.endswith("python -m moveeasy.interfaces.cli.ingest_knowledge")
    assert "--prune" not in call and "--require-real-embedder" not in call


def test_ingest_prune_is_an_explicit_flag(project):
    result = project.make("ingest", "PRUNE=1")
    assert result.returncode == 0 and project.calls()[0].endswith("ingest_knowledge --prune")


def test_ingest_refuses_env_pro_and_never_touches_docker(project):
    result = project.make("ingest", "ENV=pro")
    assert result.returncode != 0 and "ingest-supabase" in result.stdout + result.stderr
    assert project.calls() == []


def test_ingest_supabase_shows_the_target_first_and_needs_confirm(project):
    write_supabase_env(project)
    result = project.make("ingest-supabase")
    assert result.returncode != 0 and "CONFIRM=yes" in result.stdout + result.stderr
    (call,) = project.calls()
    assert "--profile supabase-ingest" in call and "ingest-supabase" in call
    assert call.endswith("--require-real-embedder --show-target")


def test_ingest_supabase_with_confirm_runs_with_the_real_embedder_requirement(project):
    write_supabase_env(project)
    result = project.make("ingest-supabase", "CONFIRM=yes")
    assert result.returncode == 0, result.stderr
    show, run = project.calls()
    assert show.endswith("--show-target") and run.endswith("--require-real-embedder")
    assert "-p moveeasy-supabase --env-file .env.pro --env-file .env.supabase" in run
    assert "pw-supa-SECRET4" not in result.stdout + result.stderr


def test_eval_assistant_runs_in_memory_with_the_ingest_service_and_mounts_the_questions(project):
    write_supabase_env(project)
    result = project.make("eval-assistant")
    assert result.returncode == 0, result.stderr
    (call,) = project.calls()
    assert "--profile supabase-ingest" in call and "ingest-supabase" in call
    assert "-p moveeasy-supabase --env-file .env.pro --env-file .env.supabase" in call
    assert "tests/eval:/app/tests/eval:ro" in call and "--with-llm" not in call
    assert call.endswith("python -m moveeasy.interfaces.cli.evaluate_assistant")
    assert "pw-supa-SECRET4" not in result.stdout + result.stderr
    assert "--require-real-embedder" not in call  # no escribe en ninguna BD


def test_eval_assistant_with_llm_adds_the_flag(project):
    write_supabase_env(project)
    result = project.make("eval-assistant", "WITH_LLM=1")
    assert result.returncode == 0, result.stderr
    assert project.calls()[0].rstrip().endswith("evaluate_assistant --with-llm")


def test_eval_assistant_with_tools_adds_the_flag(project):
    write_supabase_env(project)
    result = project.make("eval-assistant", "WITH_TOOLS=1")
    assert result.returncode == 0, result.stderr
    call = project.calls()[0].rstrip()
    assert call.endswith("evaluate_assistant --with-tools") and "--with-llm" not in call


def test_eval_assistant_needs_both_env_files_and_never_touches_docker_without_them(project):
    result = project.make("eval-assistant")
    assert result.returncode != 0 and project.calls() == []


def test_ingest_supabase_needs_both_env_files_and_never_touches_docker_without_them(project):
    result = project.make("ingest-supabase", "CONFIRM=yes")
    assert result.returncode != 0 and project.calls() == []
