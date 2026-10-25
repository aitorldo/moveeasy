"""Dockerfile y .dockerignore (spec deployment RN-1, RN-5): comprobaciones estáticas."""

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
PINNED_BASE = re.compile(r"python:3\.11\.\d+-slim-[a-z]+@sha256:[0-9a-f]{64}")


def instructions(text: str) -> list[tuple[str, str]]:
    """(INSTRUCCIÓN, argumentos) uniendo las continuaciones con `\\` y sin comentarios."""
    joined = re.sub(r"\\\n", " ", text)
    result = []
    for line in joined.splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            keyword, _, args = line.partition(" ")
            result.append((keyword.upper(), args.strip()))
    return result


@pytest.fixture(scope="module")
def dockerfile() -> list[tuple[str, str]]:
    return instructions((ROOT / "Dockerfile").read_text("utf-8"))


def stages(dockerfile) -> dict[str, list[tuple[str, str]]]:
    result: dict[str, list[tuple[str, str]]] = {}
    current = None
    for keyword, args in dockerfile:
        if keyword == "FROM":
            current = re.split(r"\s+as\s+", args, flags=re.IGNORECASE)[-1].strip()
            result[current] = []
        if current is not None:
            result[current].append((keyword, args))
    return result


def test_has_dev_and_runtime_stages(dockerfile):
    assert {"dev", "runtime"} <= set(stages(dockerfile))


def test_runtime_is_the_last_stage_so_a_plain_build_is_the_production_image(dockerfile):
    assert list(stages(dockerfile))[-1] == "runtime"


def test_base_image_is_pinned_by_version_and_digest(dockerfile):
    args = [a for k, a in dockerfile if k == "ARG" and a.startswith("PYTHON_IMAGE=")]
    assert len(args) == 1
    image = args[0].split("=", 1)[1]
    assert PINNED_BASE.fullmatch(image), image
    assert "latest" not in image


def test_every_stage_starts_from_the_pinned_base_or_from_another_stage(dockerfile):
    names = set(stages(dockerfile))
    for keyword, args in dockerfile:
        if keyword == "FROM":
            source = re.split(r"\s+as\s+", args, flags=re.IGNORECASE)[0].strip()
            assert source == "${PYTHON_IMAGE}" or source in names, args


@pytest.mark.parametrize("stage", ["dev", "runtime"])
def test_final_stages_run_as_a_numeric_non_root_user(dockerfile, stage):
    body = stages(dockerfile)[stage]
    users = [args for keyword, args in body if keyword == "USER"]
    assert users, "falta USER"
    assert users[-1] not in {"root", "0", "0:0"}
    assert re.fullmatch(r"\d{4,}(:\d{4,})?|appuser", users[-1])
    # USER va después del último COPY y antes del CMD
    keywords = [k for k, _ in body]
    assert keywords.index("USER") > max(i for i, k in enumerate(keywords) if k == "COPY")
    assert keywords.index("USER") < keywords.index("CMD")


def test_runtime_has_no_development_dependencies_nor_reload(dockerfile):
    body = stages(dockerfile)["runtime"]
    text = " ".join(f"{k} {a}" for k, a in body)
    assert "requirements-dev" not in text
    assert "--reload" not in text
    assert "--from=builder " in text + " " and "--from=builder-dev" not in text


def test_dev_installs_development_dependencies_and_reloads(dockerfile):
    everything = " ".join(f"{k} {a}" for k, a in dockerfile)
    assert "requirements-dev.txt" in everything
    dev = " ".join(f"{k} {a}" for k, a in stages(dockerfile)["dev"])
    assert "--reload" in dev
    assert "--from=builder-dev" in dev


def test_ports_runtime_8080_dev_8000(dockerfile):
    st = stages(dockerfile)
    assert ("EXPOSE", "8080") in st["runtime"]
    assert ("EXPOSE", "8000") in st["dev"]


def test_runtime_never_lets_uvicorn_rewrite_the_client_ip_from_forwarded_headers(dockerfile):
    """Spec 05b RN-11/RN-07: la IP del cliente la resuelve la aplicación (`resolve_client_ip`).

    Con `--forwarded-allow-ips` uvicorn sustituiría la IP por la primera entrada de
    `X-Forwarded-For`, que la escribe el cliente, antes de que la lógica de la app la evalúe.
    """
    cmd = [a for k, a in stages(dockerfile)["runtime"] if k == "CMD"][0]
    assert "--no-proxy-headers" in cmd
    assert "forwarded-allow-ips" not in cmd.lower()
    for keyword, args in (i for stage_items in stages(dockerfile).values() for i in stage_items):
        assert not (keyword == "ENV" and "forwarded_allow_ips" in args.lower()), args


def test_runtime_takes_the_port_from_PORT_like_cloud_run(dockerfile):
    cmd = [a for k, a in stages(dockerfile)["runtime"] if k == "CMD"][0]
    assert "${PORT:-8080}" in cmd and "exec uvicorn" in cmd  # exec: recibe SIGTERM


def test_pip_installs_do_not_keep_a_cache(dockerfile):
    installs = [a for k, a in dockerfile if k == "RUN" and re.search(r"\bpip\b.*\binstall\b", a)]
    assert len(installs) >= 2  # runtime y dev: si el patrón dejara de casar, el test no vería nada
    for args in installs:
        assert "--no-cache-dir" in args


def test_the_venv_is_created_without_pip_so_runtime_has_no_packaging_tools(dockerfile):
    builder = " ".join(a for k, a in stages(dockerfile)["builder"] if k == "RUN")
    assert "venv --without-pip" in builder
    assert "pip --python /opt/venv/bin/python install" in builder


def test_runtime_removes_pip_setuptools_and_wheel_from_the_system_python(dockerfile):
    # Su setuptools vendoriza jaraco.context y wheel (CVE-2026-23949, CVE-2026-24049): la app no
    # los necesita en ejecución y quitarlos reduce la superficie (no se puede hacer pip install)
    runtime = " ".join(a for k, a in stages(dockerfile)["runtime"] if k == "RUN")
    assert re.search(r"pip uninstall -y pip setuptools wheel", runtime)


def test_runtime_upgrades_os_packages_and_cleans_the_apt_lists(dockerfile):
    runtime = " ".join(a for k, a in stages(dockerfile)["runtime"] if k == "RUN")
    assert "apt-get update" in runtime and "apt-get -y --no-install-recommends upgrade" in runtime
    assert "rm -rf /var/lib/apt/lists/*" in runtime


def test_only_source_data_and_requirements_are_copied(dockerfile):
    for keyword, args in dockerfile:
        if keyword in {"COPY", "ADD"} and "--from=" not in args:
            assert keyword == "COPY"
            source = next(token for token in args.split() if not token.startswith("--"))
            assert source in {"requirements.txt", "requirements-dev.txt", "src", "data"}, args
            assert ".env" not in args


def test_no_secrets_in_env_or_arg(dockerfile):
    for keyword, args in dockerfile:
        if keyword in {"ENV", "ARG"}:
            for name in re.findall(r"([A-Za-z_]+)=", args):
                assert not re.search(r"KEY|SECRET|PASSWORD|TOKEN|DATABASE_URL", name.upper()), name


def test_app_env_is_not_baked_into_the_image(dockerfile):
    # APP_ENV es obligatoria y la pone quien ejecuta (compose o Cloud Run): nunca la imagen
    for keyword, args in dockerfile:
        if keyword in {"ENV", "ARG"}:
            assert "APP_ENV" not in args


@pytest.fixture(scope="module")
def dockerignore() -> list[str]:
    lines = (ROOT / ".dockerignore").read_text("utf-8").splitlines()
    return [line.strip() for line in lines if line.strip() and not line.startswith("#")]


@pytest.mark.parametrize("pattern", [".git", ".env", ".env.*", "tests", ".venv"])
def test_dockerignore_excludes(dockerignore, pattern):
    assert pattern in dockerignore


def test_dockerignore_never_re_includes_env_files(dockerignore):
    assert [p for p in dockerignore if p.startswith("!") and ".env" in p] == []


def test_dependabot_watches_docker():
    text = (ROOT / ".github" / "dependabot.yml").read_text("utf-8")
    assert "package-ecosystem: docker" in text


# --- Smoke de la imagen runtime con las variables de coste (spec 03b, CA-6) ---------------------


def test_smoke_pro_runs_pass_the_cost_variables_and_ca6_checks_they_are_required():
    text = (ROOT / "scripts" / "docker_smoke.sh").read_text("utf-8")
    # el arranque "con valores falsos", el de CA-4 y el de la BD externa sin TLS (spec 05a)
    # incluyen las dos variables (el de CA-6, no)
    assert text.count("-e ANALYSIS_DAILY_QUOTA_PER_USER=") == 4
    assert text.count("-e ANALYSIS_GLOBAL_DAILY_CAP=") == 4
    # y el tope del asistente (spec 07a RN-18) salvo en el paso que prueba que es obligatoria
    assert text.count("-e ASSISTANT_GLOBAL_DAILY_CAP=") == 3
    assert "pro sin ASSISTANT_GLOBAL_DAILY_CAP" in text
    # ...y hay un paso que prueba que sin ellas pro no arranca y las nombra
    assert "pro sin ANALYSIS_DAILY_QUOTA_PER_USER y ANALYSIS_GLOBAL_DAILY_CAP" in text
    assert 'grep -q "ANALYSIS_GLOBAL_DAILY_CAP"' in text


def test_smoke_database_urls_that_are_not_local_carry_tls_and_a_step_proves_it_is_required():
    """Spec 05a RN-1: las URLs externas del smoke piden TLS y un paso prueba que es obligatorio."""
    text = (ROOT / "scripts" / "docker_smoke.sh").read_text("utf-8")
    external = [line for line in text.splitlines() if "@db.invalid:5432/x" in line]
    assert sum("sslmode=require" in line for line in external) == 3  # CA-4, CA-6 y ASSISTANT
    assert sum("sslmode=require" not in line for line in external) == 1  # el paso de TLS requerido
    assert "BD externa sin TLS" in text


def test_copied_source_and_data_are_readable_by_the_non_root_user_whatever_the_host_umask(
    dockerfile,
):
    """Un fichero con modo 600 en el host (p. ej. tras `ruff format`) no debe quedar ilegible para
    el usuario no-root de la imagen: PermissionError al importar el módulo."""
    copies = [
        args
        for keyword, args in dockerfile
        if keyword == "COPY" and "--from=" not in args and args.split()[-2] in {"src", "data"}
    ]
    assert len(copies) == 4  # src y data, en los stages dev y runtime
    for args in copies:
        assert "--chmod=a+rX" in args, args
