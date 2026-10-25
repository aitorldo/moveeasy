"""frontend/Dockerfile y .dockerignore (spec 04, RN-12): imagen multi-stage, no-root, standalone."""

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
DOCKERFILE = (ROOT / "frontend" / "Dockerfile").read_text("utf-8")
DOCKERIGNORE = (ROOT / "frontend" / ".dockerignore").read_text("utf-8").splitlines()
DEPENDABOT = (ROOT / ".github" / "dependabot.yml").read_text("utf-8")


def stage(name: str) -> str:
    match = re.search(rf"(?ms)^FROM .* AS {name}\b(.*?)(?=^FROM |\Z)", DOCKERFILE)
    assert match, name
    return match.group(1)


def test_base_image_is_node_lts_pinned_by_version_and_digest():
    assert re.search(r"ARG NODE_IMAGE=node:24\.\d+\.\d+-slim@sha256:[0-9a-f]{64}", DOCKERFILE)
    for line in re.findall(r"(?m)^FROM (.+)$", DOCKERFILE):
        assert line.startswith("${NODE_IMAGE}") or " AS " in line, line


def test_runtime_is_the_last_stage_so_a_plain_build_is_the_production_image():
    stages = re.findall(r"(?m)^FROM .* AS (\w+)$", DOCKERFILE)
    assert stages[-1] == "runtime" and {"deps", "dev", "build"} <= set(stages)


def test_every_stage_runs_as_the_non_root_node_user():
    for name in ("deps", "runtime"):
        assert "USER node" in stage(name), name
    assert "root" not in DOCKERFILE.lower().replace("non-root", "").replace("no-root", "")


def test_installs_use_the_lockfile_with_npm_ci():
    assert "npm ci" in stage("deps")
    code = "\n".join(line for line in DOCKERFILE.splitlines() if not line.lstrip().startswith("#"))
    assert "npm install" not in code
    assert "package-lock.json" in stage("deps")


def test_runtime_uses_the_standalone_output_and_has_no_npm():
    runtime = stage("runtime")
    assert ".next/standalone" in runtime and '"node", "server.js"' in runtime
    assert "/usr/local/bin/npm" in runtime and "rm -rf" in runtime  # sin npm ni npx en ejecución
    assert "node_modules" not in runtime.replace(
        "/usr/local/lib/node_modules", ""
    )  # solo lo del standalone


def test_runtime_upgrades_os_packages_and_cleans_the_apt_lists():
    runtime = stage("runtime")
    assert "apt-get -y --no-install-recommends upgrade" in runtime
    assert "rm -rf /var/lib/apt/lists/*" in runtime


def test_diagnostics_are_off_in_the_production_build_by_default():
    assert re.search(r'ARG NEXT_PUBLIC_ENABLE_DIAGNOSTICS=""', DOCKERFILE)


def test_maps_embed_key_is_an_optional_build_arg_empty_by_default():
    """Spec 11b: NEXT_PUBLIC_* se fija en el build; sin clave la imagen se construye igual."""
    assert re.search(r'ARG NEXT_PUBLIC_GOOGLE_MAPS_EMBED_KEY=""', stage("build"))
    env_line = "ENV NEXT_PUBLIC_GOOGLE_MAPS_EMBED_KEY=${NEXT_PUBLIC_GOOGLE_MAPS_EMBED_KEY}"
    assert env_line in stage("build")


def test_runtime_preloads_the_client_ip_hook_and_listens_on_3001():
    runtime = stage("runtime")
    assert "--require /app/server-hooks/client-ip.cjs" in runtime
    assert "PORT=3001" in runtime and "EXPOSE 3001" in runtime
    assert "server-hooks/client-ip.cjs" in runtime


def test_no_secrets_in_env_or_arg():
    for line in re.findall(r"(?m)^\s*(?:ENV|ARG)\s+(.+)$", DOCKERFILE):
        assert not re.search(r"(?i)(password|secret|token|api_key)", line), line


@pytest.mark.parametrize(
    "pattern",
    [".env", ".env.*", "node_modules", ".next", "coverage", "**/*.test.ts", "**/*.test.tsx", "e2e"],
)
def test_dockerignore_excludes(pattern):
    assert pattern in DOCKERIGNORE


def test_dockerignore_never_re_includes_env_files():
    assert not any(line.startswith("!") for line in DOCKERIGNORE)


def test_dependabot_watches_npm_and_the_frontend_dockerfile():
    assert re.search(r"package-ecosystem: npm\s+directory: \"/frontend\"", DEPENDABOT)
    assert re.search(r"package-ecosystem: docker\s+directory: \"/frontend\"", DEPENDABOT)


# --- La URL de la API es de ejecución, no de build (spec 05b D-08, CA-22) -------------------------

HANDLER = (ROOT / "frontend" / "src" / "lib" / "proxy" / "handler.ts").read_text("utf-8")


def test_api_url_is_not_a_build_arg_so_one_image_serves_any_api():
    args = set(re.findall(r"(?m)^ARG (\w+)", DOCKERFILE))
    assert args == {
        "NODE_IMAGE",
        "NEXT_PUBLIC_ENABLE_DIAGNOSTICS",
        "NEXT_PUBLIC_GOOGLE_MAPS_EMBED_KEY",
    }
    assert "API_INTERNAL_URL" not in DOCKERFILE  # tampoco como ENV fijo en la imagen


def test_proxy_reads_the_api_url_on_every_request_not_at_module_load():
    start = HANDLER.index("export function proxyConfig")
    assert HANDLER.index("process.env.API_INTERNAL_URL") > start  # dentro de la función
    assert "const API" not in HANDLER[:start] and "process.env" not in HANDLER[:start]


def test_web_smoke_proves_the_image_reads_the_api_url_at_runtime():
    smoke = (ROOT / "scripts" / "web_smoke.sh").read_text("utf-8")
    assert smoke.count("API_INTERNAL_URL=") >= 2  # API caída + la comprobación con APIs de prueba
    assert len(re.findall(r"(?m)^check_runtime_url [ab] ", smoke)) == 2  # dos APIs distintas
    assert "x-stub" in smoke.lower()  # cada API de prueba se identifica con su cabecera
    assert "strict-transport-security" in smoke.lower()  # CA-21 sobre la imagen real
