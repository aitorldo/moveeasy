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
