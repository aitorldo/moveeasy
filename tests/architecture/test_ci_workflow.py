"""CI (spec deployment CA-6, Fase A): lint, tests, seguridad y build sin desplegar."""

import re
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
WORKFLOW_TEXT = (ROOT / ".github" / "workflows" / "ci.yml").read_text("utf-8")
WORKFLOW = yaml.safe_load(WORKFLOW_TEXT)
JOBS = WORKFLOW["jobs"]
SMOKE = ROOT / "scripts" / "docker_smoke.sh"


def commands(job: str) -> list[str]:
    return [step["run"] for step in JOBS[job]["steps"] if "run" in step]


def all_commands() -> str:
    return "\n".join(c for job in JOBS for c in commands(job))


def test_the_existing_jobs_are_still_there():
    assert {"lint", "test", "security", "docker"} <= set(JOBS)


def test_lint_job_runs_ruff_format_import_linter_and_mypy():
    text = "\n".join(commands("lint"))
    for command in ("ruff check .", "ruff format --check .", "lint-imports", "mypy"):
        assert command in text, command


def test_test_job_runs_pytest_and_security_job_runs_pip_audit():
    assert any(c.strip() == "pytest" for c in commands("test"))
    assert any("pip-audit -r requirements.txt" in c for c in commands("security"))


def test_docker_job_runs_after_lint_test_and_security():
    assert set(JOBS["docker"]["needs"]) == {"lint", "test", "security"}


def test_docker_job_builds_the_dev_stage_and_the_default_runtime_image():
    text = "\n".join(commands("docker"))
    assert re.search(r"docker build --target dev .* \.", text)
    assert re.search(r"docker build -t \S+ \.", text)  # sin --target: el último stage = runtime


def test_docker_job_validates_the_compose_profiles():
    text = "\n".join(commands("docker"))
    assert "--profile dev config -q" in text and "--profile pro config -q" in text


def test_docker_job_runs_the_smoke_test_on_the_runtime_image():
    text = "\n".join(commands("docker"))
    assert "scripts/docker_smoke.sh" in text


def test_there_is_no_deployment_in_phase_a():
    text = all_commands() + WORKFLOW_TEXT
    for forbidden in ("docker push", "gcloud", "run deploy", "artifact-registry", "kubectl"):
        assert forbidden not in text.lower(), forbidden
    assert "deploy" not in " ".join(JOBS)


def test_the_workflow_uses_no_secrets_and_only_read_permissions():
    assert "secrets." not in WORKFLOW_TEXT
    assert WORKFLOW["permissions"] == {"contents": "read"}
    for job in JOBS.values():
        assert "permissions" not in job or "write" not in str(job["permissions"])


def test_actions_are_pinned_to_a_version():
    for job in JOBS.values():
        for step in job["steps"]:
            if "uses" in step:
                assert re.fullmatch(r"[\w./-]+@(v\d+(\.\d+)*|[0-9a-f]{40})", step["uses"]), step


def test_workflow_python_matches_the_dockerfile_python():
    dockerfile = (ROOT / "Dockerfile").read_text("utf-8")
    docker_version = re.search(r"python:(3\.\d+)\.", dockerfile).group(1)
    versions = {
        str(step["with"]["python-version"])
        for job in JOBS.values()
        for step in job["steps"]
        if "with" in step and "python-version" in step["with"]
    }
    assert versions == {docker_version}


@pytest.fixture(scope="module")
def smoke_text() -> str:
    return SMOKE.read_text("utf-8")


def test_smoke_script_exists_is_executable_and_fails_fast(smoke_text):
    assert SMOKE.exists() and SMOKE.stat().st_mode & 0o111
    assert smoke_text.startswith("#!/usr/bin/env bash")
    assert "set -euo pipefail" in smoke_text


def test_smoke_checks_what_the_spec_demands(smoke_text):
    for needle in (
        "for module in pip setuptools wheel",  # sin herramientas de empaquetado (CVE en setuptools)
        "--entrypoint id",  # no-root
        "import pytest",  # sin dependencias de desarrollo
        "GEMINI_API_KEY",  # CA-4: nombra la variable
        "/docs",  # CA-3
        "/health/ready",  # 503 sin BD
        "grep -v '^{'",  # logs JSON
    ):
        assert needle in smoke_text, needle


def test_smoke_only_uses_obviously_fake_values_and_cleans_up(smoke_text):
    assert "trap cleanup EXIT" in smoke_text
    assert "AIza" not in smoke_text.replace("AIza-fake", "")
    assert re.search(r"fake|ci-secret|not-real", smoke_text)


# --- Trivy (OWASP A06/A08) ---------------------------------------------------------------------

TRIVYIGNORE = ROOT / ".trivyignore"
TRIVY_SHA = re.compile(r"aquasecurity/trivy-action@[0-9a-f]{40}")


def trivy_step() -> dict:
    steps = [s for s in JOBS["docker"]["steps"] if "trivy-action" in s.get("uses", "")]
    assert len(steps) == 1, "debe haber exactamente un paso de Trivy en el job docker"
    return steps[0]


def test_trivy_action_is_pinned_by_commit_sha_with_the_version_in_a_comment():
    assert TRIVY_SHA.search(WORKFLOW_TEXT)
    line = next(line for line in WORKFLOW_TEXT.splitlines() if "trivy-action" in line)
    assert re.search(r"#\s*v\d+\.\d+\.\d+", line), "falta el comentario con la versión"


def test_trivy_scans_the_built_runtime_image_before_the_smoke_test():
    steps = JOBS["docker"]["steps"]
    uses = [s.get("uses", "") for s in steps]
    runs = [s.get("run", "") for s in steps]
    trivy_at = next(i for i, u in enumerate(uses) if "trivy-action" in u)
    build_at = next(
        i for i, r in enumerate(runs) if re.search(r"docker build -t moveeasy:ci \.", r)
    )
    smoke_at = next(i for i, r in enumerate(runs) if "docker_smoke.sh" in r)
    assert build_at < trivy_at < smoke_at
    assert trivy_step()["with"]["image-ref"] == "moveeasy:ci"


def test_trivy_blocks_only_on_high_and_critical_with_a_fix_available():
    options = trivy_step()["with"]
    assert options["severity"] == "CRITICAL,HIGH"
    assert str(options["ignore-unfixed"]).lower() == "true"
    assert str(options["exit-code"]) == "1"


def test_trivy_also_scans_for_secrets_in_the_image_layers():
    assert "secret" in trivy_step()["with"]["scanners"].split(",")
    assert "vuln" in trivy_step()["with"]["scanners"].split(",")


def test_trivy_reads_the_ignore_file_and_it_exists():
    assert trivy_step()["with"]["trivyignores"] == ".trivyignore"
    assert TRIVYIGNORE.exists()


def test_every_trivyignore_entry_is_justified_by_a_comment_right_above_it():
    lines = TRIVYIGNORE.read_text("utf-8").splitlines()
    for index, line in enumerate(lines):
        if line.strip() and not line.lstrip().startswith("#"):
            previous = lines[index - 1].strip() if index else ""
            assert previous.startswith("#") and len(previous) > 15, f"CVE sin justificar: {line}"


def test_trivy_is_not_used_to_hide_findings_nothing_is_ignored_today():
    entries = [
        line
        for line in TRIVYIGNORE.read_text("utf-8").splitlines()
        if line.strip() and not line.startswith("#")
    ]
    assert (
        entries == []
    )  # los 2 CVE de setuptools y los 3 de openssl/pcre2 se CORRIGEN, no se ignoran


def test_the_trivy_job_still_does_not_deploy_or_push():
    steps = " ".join(str(s) for s in JOBS["docker"]["steps"])
    assert "docker push" not in steps and "gcloud" not in steps


# --- bash con pipefail en Actions (un `run:` sin `shell:` no lo activa) ------------------------


def test_workflow_defaults_every_run_step_to_bash_so_pipefail_is_on():
    # `shell: bash` explícito => `bash --noprofile --norc -eo pipefail {0}`
    assert WORKFLOW["defaults"]["run"]["shell"] == "bash"


def test_no_step_or_job_overrides_the_shell_with_something_weaker():
    for job in JOBS.values():
        assert job.get("defaults", {}).get("run", {}).get("shell", "bash") == "bash"
        for step in job["steps"]:
            assert step.get("shell", "bash") == "bash"


# --- Job `web` (spec 04 §8) ------------------------------------------------------------


def test_web_job_is_new_independent_and_leaves_the_existing_ones_untouched():
    assert "web" in JOBS
    assert "needs" not in JOBS["web"]  # un fallo del frontend no oculta los de la API ni al revés
    assert JOBS["docker"]["needs"] == ["lint", "test", "security"]


def test_web_job_runs_the_whole_frontend_pipeline():
    text = "\n".join(commands("web"))
    for command in (
        "npm ci",
        "npm run lint",  # ESLint + tsc --noEmit
        "npm test",  # Vitest con cobertura y test de sincronía del catálogo
        "npm run build",
        "npm audit --omit=dev --audit-level=high",  # bloquea por lo que se envía
        "docker build -t moveeasy-web:ci .",
        "scripts/web_smoke.sh",
    ):
        assert command in text, command


def test_web_job_dev_dependency_audit_is_informative_only():
    steps = [
        s
        for s in JOBS["web"]["steps"]
        if s.get("run", "").strip() == "npm audit --audit-level=high"
    ]
    assert len(steps) == 1 and steps[0]["continue-on-error"] is True
    blocking = [s for s in JOBS["web"]["steps"] if "--omit=dev" in s.get("run", "")]
    assert len(blocking) == 1 and "continue-on-error" not in blocking[0]


def test_web_job_scans_the_web_image_with_the_same_trivy_policy_as_the_api():
    web = [s for s in JOBS["web"]["steps"] if "trivy-action" in s.get("uses", "")]
    api = [s for s in JOBS["docker"]["steps"] if "trivy-action" in s.get("uses", "")]
    assert len(web) == 1 and len(api) == 1
    for key in ("severity", "ignore-unfixed", "exit-code", "trivyignores", "scanners"):
        assert web[0]["with"][key] == api[0]["with"][key], key
    assert web[0]["with"]["image-ref"] == "moveeasy-web:ci"
    assert web[0]["uses"] == api[0]["uses"]  # misma versión fijada


def test_web_job_uses_the_same_node_as_the_web_dockerfile_and_the_lockfile_cache():
    dockerfile = (ROOT / "frontend" / "Dockerfile").read_text("utf-8")
    docker_version = re.search(r"node:(\d+\.\d+\.\d+)-slim", dockerfile).group(1)
    setup = [s for s in JOBS["web"]["steps"] if "setup-node" in s.get("uses", "")][0]
    assert str(setup["with"]["node-version"]) == docker_version
    assert setup["with"]["cache"] == "npm"
    assert setup["with"]["cache-dependency-path"] == "frontend/package-lock.json"


def test_web_job_runs_in_frontend_with_pipefail_bash_and_ci_set_so_the_catalog_test_cannot_skip():
    job = JOBS["web"]
    assert job["defaults"]["run"] == {"shell": "bash", "working-directory": "frontend"}
    assert str(job["env"]["CI"]).lower() == "true"


def test_web_smoke_script_checks_the_spec_requirements():
    smoke = (ROOT / "scripts" / "web_smoke.sh").read_text("utf-8")
    assert smoke.startswith("#!/usr/bin/env bash") and "set -euo pipefail" in smoke
    for needle in (
        "--entrypoint id",  # no-root (CA-16)
        "server.js",  # salida standalone
        "*.map",  # sin source maps (CA-13)
        "/diagnostics",  # 404 en pro (CA-13)
        "frame-ancestors",
        "nonce",
        "unsafe-inline",
    ):
        assert needle in smoke, needle
