"""Workflow de despliegue (spec 05b RN-01..RN-04, RN-12; CA-01, CA-04, CA-08; CL-01, CL-02)."""

import re
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
WORKFLOWS = ROOT / ".github" / "workflows"
DEPLOY_TEXT = (WORKFLOWS / "deploy.yml").read_text("utf-8")
DEPLOY = yaml.safe_load(DEPLOY_TEXT)
CI = yaml.safe_load((WORKFLOWS / "ci.yml").read_text("utf-8"))
JOBS = DEPLOY["jobs"]
DEPLOY_JOBS = ("build", "deploy")
SHA_PIN = re.compile(r"[\w./-]+@[0-9a-f]{40}")


def triggers(workflow: dict) -> dict:
    return workflow.get("on", workflow.get(True))  # PyYAML lee la clave `on` como True


def all_workflows() -> list[tuple[str, dict, str]]:
    return [
        (path.name, yaml.safe_load(path.read_text("utf-8")), path.read_text("utf-8"))
        for path in sorted(WORKFLOWS.glob("*.yml"))
    ]


def steps_of(job: str) -> list[dict]:
    return JOBS[job]["steps"]


# --- RN-01: cuándo se dispara -------------------------------------------------------------------


def test_deploy_only_triggers_on_push_to_main():
    assert set(triggers(DEPLOY)) == {"push"}
    assert triggers(DEPLOY)["push"]["branches"] == ["main"]


@pytest.mark.parametrize("forbidden", ["pull_request_target", "workflow_run"])
def test_no_workflow_uses_event_triggers_that_run_with_credentials_on_foreign_code(forbidden):
    for name, workflow, _ in all_workflows():
        assert forbidden not in triggers(workflow), name


def test_pull_requests_never_reach_the_deploy_jobs_ca08_cl01():
    assert "pull_request" not in triggers(DEPLOY)
    ci_triggers = triggers(CI)
    assert "pull_request" in ci_triggers  # el CI sí valida los PR...
    assert "workflow_call" in ci_triggers  # ...y se reutiliza desde deploy.yml
    assert "push" not in ci_triggers  # en main lo lanza deploy.yml: no corre dos veces


def test_deploy_waits_for_the_whole_ci_with_needs_not_workflow_run():
    assert JOBS["ci"]["uses"] == "./.github/workflows/ci.yml"
    assert "ci" in JOBS["build"]["needs"]
    assert set(JOBS["deploy"]["needs"]) == {"ci", "build"}


def test_deploy_jobs_only_run_when_the_wif_provider_variable_exists():
    for job in DEPLOY_JOBS:
        assert "vars.GCP_WIF_PROVIDER" in str(JOBS[job]["if"]), job
    assert "if" not in JOBS["ci"]  # el CI siempre corre


# --- RN-02: acciones por SHA y permisos mínimos --------------------------------------------------


def test_every_third_party_action_in_the_deploy_workflow_is_pinned_by_commit_sha():
    uses = [s["uses"] for job in DEPLOY_JOBS for s in steps_of(job) if "uses" in s]
    assert uses
    for ref in uses:
        assert SHA_PIN.fullmatch(ref), ref
    for line in DEPLOY_TEXT.splitlines():
        if re.search(r"uses: [\w./-]+@[0-9a-f]{40}", line):
            assert re.search(r"#\s*v\d", line), f"falta el comentario con la versión: {line}"


def test_permissions_are_read_only_and_id_token_is_only_in_the_deploy_jobs():
    assert DEPLOY["permissions"] == {"contents": "read"}
    assert "permissions" not in JOBS["ci"]
    for job in DEPLOY_JOBS:
        assert JOBS[job]["permissions"] == {"contents": "read", "id-token": "write"}, job
    assert "id-token" not in str(CI)


# --- RN-01/CA-01: autenticación sin claves --------------------------------------------------------


def test_authentication_uses_workload_identity_federation_with_github_variables():
    for job in DEPLOY_JOBS:
        auth = next(s for s in steps_of(job) if "google-github-actions/auth" in s.get("uses", ""))
        assert auth["with"]["workload_identity_provider"] == "${{ vars.GCP_WIF_PROVIDER }}"
        assert auth["with"]["service_account"] == "${{ vars.GCP_DEPLOY_SA }}"
        assert "credentials_json" not in auth["with"]


def test_the_workflows_use_no_secrets_and_no_service_account_keys_ca01():
    for name, _, text in all_workflows():
        assert "secrets." not in text, name
        assert "credentials_json" not in text and "GOOGLE_APPLICATION_CREDENTIALS" not in text, name
        assert "GCP_SA_KEY" not in text, name


# --- RN-03/D-22: qué hace ---------------------------------------------------------------------


def test_images_are_tagged_with_the_short_sha_never_latest():
    build = next(s for s in steps_of("build") if "build-push-action" in s.get("uses", ""))
    assert "steps.sha.outputs.short" in build["with"]["tags"]
    assert ":latest" not in DEPLOY_TEXT  # ninguna imagen se despliega por etiqueta flotante
    assert str(build["with"]["push"]).lower() == "true"
    assert build["with"]["cache-from"].startswith("type=gha")


def test_the_build_matrix_builds_api_and_web_in_parallel():
    include = JOBS["build"]["strategy"]["matrix"]["include"]
    assert {i["image"] for i in include} == {"moveeasy-api", "moveeasy-web"}
    assert {i["context"] for i in include} == {".", "frontend"}


def test_ca24_only_the_web_image_gets_the_public_maps_key_as_a_build_arg_from_a_variable():
    """CA-24 (spec 05b D-28): la clave de Maps Embed es pública: variable de GitHub, no secret."""
    include = {i["image"]: i for i in JOBS["build"]["strategy"]["matrix"]["include"]}
    assert include["moveeasy-api"]["build_args"] == ""
    assert include["moveeasy-web"]["build_args"] == (
        "NEXT_PUBLIC_GOOGLE_MAPS_EMBED_KEY=${{ vars.GCP_MAPS_EMBED_KEY }}"
    )
    build = next(s for s in steps_of("build") if "build-push-action" in s.get("uses", ""))
    assert build["with"]["build-args"] == "${{ matrix.build_args }}"
    assert "secrets." not in DEPLOY_TEXT


def test_deploy_is_by_digest_through_the_shared_script_and_does_not_repeat_e2e():
    runs = "\n".join(s.get("run", "") for s in steps_of("deploy"))
    assert "image_summary.digest" in runs
    assert "scripts/gcp/deploy.sh" in runs
    assert "playwright" not in DEPLOY_TEXT.lower() and "e2e" not in DEPLOY_TEXT.lower().replace(
        "no repite los e2e", ""
    )


def test_deploy_job_is_sequential_in_a_protected_environment_and_never_cancelled_midway():
    job = JOBS["deploy"]
    assert job["environment"] == "production"
    assert job["concurrency"] == {"group": "deploy-production", "cancel-in-progress": False}


def test_build_also_runs_in_the_protected_environment_so_no_image_is_pushed_unapproved():
    assert JOBS["build"]["environment"] == "production"


def test_the_workflow_never_grants_public_access_that_needs_run_admin():
    assert "--allow-unauthenticated" not in DEPLOY_TEXT


def test_no_run_script_interpolates_expressions_so_there_is_no_script_injection():
    for job in JOBS.values():
        for step in job.get("steps", []):
            assert "${{" not in step.get("run", ""), step


def test_values_reach_the_scripts_through_env_not_inline():
    deploy_step = next(s for s in steps_of("deploy") if s.get("name") == "Desplegar")
    assert {"API_IMAGE", "WEB_IMAGE", "SHA"} <= set(deploy_step["env"])
    assert '"$API_IMAGE" "$WEB_IMAGE" "$SHA"' in deploy_step["run"]


def test_the_workflow_does_not_read_github_variables_for_the_api_url():
    # La URL de la API sale de `gcloud run services describe` dentro de deploy.sh (D-23)
    assert "API_URL" not in DEPLOY_TEXT
    assert "vars.API_URL" not in DEPLOY_TEXT
