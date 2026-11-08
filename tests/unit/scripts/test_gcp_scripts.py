# ruff: noqa: E501, S603, S607  (los ejecutables falsos son scripts de shell incrustados)
"""scripts/gcp/* con `curl`, `gcloud`, `docker`, `make` y `git` simulados (spec 05b RN-03, RN-04, RN-08, D-23).

Ningún test toca la red ni GCP: los ejecutables falsos van delante en el PATH y registran cada llamada en
un fichero común, para comprobar también el ORDEN de las operaciones.
"""

import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
SCRIPTS = ROOT / "scripts" / "gcp"

pytestmark = pytest.mark.skipif(shutil.which("bash") is None, reason="bash no está instalado")

SHA = "abc1234"
API_IMG = "europe-southwest1-docker.pkg.dev/test-project/moveeasy/moveeasy-api@sha256:" + "a" * 64
WEB_IMG = "europe-southwest1-docker.pkg.dev/test-project/moveeasy/moveeasy-web@sha256:" + "b" * 64
REGISTRY = "europe-southwest1-docker.pkg.dev/test-project/moveeasy"
API_HOST = "https://moveeasy-api-xyz.a.run.app"
WEB_HOST = "https://moveeasy-web-xyz.a.run.app"

FAKE_CURL = r"""#!/bin/bash
# Respuestas desde $FAKE_CURL_DIR/<api|web>__<ruta con / -> _>: 1ª línea = código, resto = cabeceras.
echo "curl $*" >> "$FAKE_LOG"
url="" hfile=""
while [ $# -gt 0 ]; do
  case "$1" in
    -D) hfile="$2"; shift 2 ;;
    -o | -w | --max-time) shift 2 ;;
    -*) shift ;;
    *) url="$1"; shift ;;
  esac
done
kind=any
case "$url" in *moveeasy-api*) kind=api ;; *moveeasy-web*) kind=web ;; esac
rest="${url#*://}"
path="/${rest#*/}"
key="${kind}_$(printf '%s' "$path" | tr '/' '_')"
# URL pública (sin etiqueta de revisión): simula que falla la verificación final
case "$url" in *---*) ;; *) [ -n "${FAKE_CURL_FAIL_PUBLIC:-}" ] && { echo 503; exit 0; } ;; esac
# Respuestas que fallan las N primeras veces (arranque en frío)
if [ -f "$FAKE_CURL_DIR/$key.flaky" ]; then
  n="$(cat "$FAKE_CURL_DIR/$key.flaky")"
  if [ "$n" -gt 0 ]; then echo $((n - 1)) > "$FAKE_CURL_DIR/$key.flaky"; echo 503; exit 0; fi
fi
if [ ! -f "$FAKE_CURL_DIR/$key" ]; then echo 000; exit 0; fi
code="$(head -n1 "$FAKE_CURL_DIR/$key")"
[ -n "$hfile" ] && tail -n +2 "$FAKE_CURL_DIR/$key" > "$hfile"
printf '%s' "$code"
"""

FAKE_GCLOUD = r"""#!/bin/bash
echo "gcloud $*" >> "$FAKE_LOG"
args="$*"
if [ -n "${FAKE_FAIL:-}" ]; then
  IFS='|' read -ra pats <<< "$FAKE_FAIL"
  for p in "${pats[@]}"; do [[ "$args" == *"$p"* ]] && exit 1; done
fi
svc=""
for a in "$@"; do case "$a" in moveeasy-api | moveeasy-web) svc="$a" ;; esac; done
case "$args" in
  "config get-value project"*) echo "${FAKE_PROJECT:-test-project}"; exit 0 ;;
  *"services describe"*"--format=json"*)
    serving="${FAKE_SERVING:-$svc-00002-bbb}"
    echo "{\"status\":{\"traffic\":[{\"tag\":\"sha-abc1234\",\"url\":\"https://sha-abc1234---$svc-xyz.a.run.app\",\"percent\":0},{\"revisionName\":\"$serving\",\"percent\":100}]}}"
    exit 0 ;;
  *"services describe"*"value(status.url)"*) echo "https://$svc-xyz.a.run.app"; exit 0 ;;
  *"services describe"*"value(metadata.name)"*)
    [[ "${FAKE_MISSING:-}" == *"$svc"* ]] && exit 1
    echo "$svc"; exit 0 ;;
  *"services describe"*)
    [[ ",${FAKE_EXISTING:-}," == *",$svc,"* ]] && exit 0 || exit 1 ;;
  *"jobs describe"*)
    [[ ",${FAKE_EXISTING:-}," == *",job,"* ]] && exit 0 || exit 1 ;;
  *"revisions list"*)
    echo "[{\"metadata\":{\"name\":\"$svc-00001-aaa\",\"creationTimestamp\":\"2026-10-01T00:00:00Z\"}},{\"metadata\":{\"name\":\"$svc-00003-ccc\",\"creationTimestamp\":\"2026-10-03T00:00:00Z\"}},{\"metadata\":{\"name\":\"$svc-00002-bbb\",\"creationTimestamp\":\"2026-10-02T00:00:00Z\"}}]"
    exit 0 ;;
  "iam service-accounts describe"* | "secrets describe"* | "artifacts repositories describe"*) echo ok; exit 0 ;;
esac
exit 0
"""

FAKE_DOCKER = r"""#!/bin/bash
echo "docker $*" >> "$FAKE_LOG"
case "$1" in
  inspect)
    tag="${@: -1}"
    if [[ "$tag" == *moveeasy-api* ]]; then echo "${tag%%:*}@sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
    else echo "${tag%%:*}@sha256:bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb"; fi ;;
esac
exit 0
"""

FAKE_MAKE = r"""#!/bin/bash
echo "make $*" >> "$FAKE_LOG"
[[ "${FAKE_FAIL:-}" == *"make $1"* ]] && exit 1
exit 0
"""

FAKE_GIT = r"""#!/bin/bash
case "$*" in
  "status --porcelain") [ -n "${FAKE_GIT_DIRTY:-}" ] && echo " M fichero.py" ;;
  "rev-parse --short=7 HEAD") echo abc1234 ;;
esac
exit 0
"""

API_GOOD = {
    "/health/live": (200, ["X-Content-Type-Options: nosniff", "X-Frame-Options: DENY"]),
    "/health/ready": (200, []),
    "/api/v1/users/me": (401, []),
    "/docs": (404, []),
    "/openapi.json": (404, []),
}
WEB_GOOD = {
    "/": (200, []),
    "/login": (
        200,
        [
            "X-Content-Type-Options: nosniff",
            "Content-Security-Policy: default-src 'self'; frame-ancestors 'none'",
            "Strict-Transport-Security: max-age=31536000; includeSubDomains",
        ],
    ),
    "/diagnostics": (404, []),
    "/api/v1/users/me": (401, []),
}


class Sandbox:
    def __init__(self, tmp_path: Path):
        self.bin = tmp_path / "bin"
        self.curl_dir = tmp_path / "curl"
        self.log = tmp_path / "calls.log"
        self.bin.mkdir()
        self.curl_dir.mkdir()
        self.log.write_text("")
        for name, body in (
            ("curl", FAKE_CURL),
            ("gcloud", FAKE_GCLOUD),
            ("docker", FAKE_DOCKER),
            ("make", FAKE_MAKE),
            ("git", FAKE_GIT),
        ):
            path = self.bin / name
            path.write_text(body)
            path.chmod(0o755)
        self.responses("api", API_GOOD)
        self.responses("web", WEB_GOOD)

    def responses(self, kind: str, table: dict, replace: dict | None = None) -> None:
        merged = {**table, **(replace or {})}
        for path, entry in merged.items():
            key = f"{kind}_{path.replace('/', '_')}"
            target = self.curl_dir / key
            if entry is None:
                target.unlink(missing_ok=True)
                continue
            code, headers = entry
            target.write_text("\n".join([str(code), *headers]) + "\n")

    def flaky(self, kind: str, path: str, times: int) -> None:
        (self.curl_dir / f"{kind}_{path.replace('/', '_')}.flaky").write_text(str(times))

    def run(self, script: str, *args: str, env: dict | None = None, stdin: str = ""):
        full_env = {
            "PATH": f"{self.bin}:{os.environ['PATH']}",
            "HOME": str(self.bin),
            "FAKE_LOG": str(self.log),
            "FAKE_CURL_DIR": str(self.curl_dir),
            "SMOKE_SLEEP": "0",
            "SMOKE_RETRIES": "3",
            "LC_ALL": "C.UTF-8",
        }
        full_env.update(env or {})
        return subprocess.run(  # noqa: S603
            ["bash", str(SCRIPTS / script), *args],  # noqa: S607
            input=stdin,
            capture_output=True,
            text=True,
            env=full_env,
            cwd=ROOT,
            timeout=60,
            check=False,
        )

    def calls(self) -> list[str]:
        return [line for line in self.log.read_text().splitlines() if line]

    def gcloud(self) -> list[str]:
        return [c for c in self.calls() if c.startswith("gcloud ")]

    def index(self, needle: str, start: int = 0) -> int:
        for i, call in enumerate(self.calls()[start:], start):
            if needle in call:
                return i
        raise AssertionError(f"no se llamó a: {needle}\n" + "\n".join(self.calls()))

    def any(self, needle: str) -> bool:
        return any(needle in call for call in self.calls())


@pytest.fixture
def box(tmp_path) -> Sandbox:
    return Sandbox(tmp_path)


def out(result) -> str:
    return result.stdout + result.stderr


# --- smoke.sh (RN-04) ---------------------------------------------------------------------------


def test_smoke_api_passes_with_the_expected_responses(box):
    result = box.run("smoke.sh", "api", API_HOST)
    assert result.returncode == 0, out(result)
    assert "SMOKE OK (api)" in result.stdout


def test_smoke_web_passes_with_the_expected_responses(box):
    result = box.run("smoke.sh", "web", WEB_HOST)
    assert result.returncode == 0, out(result)


@pytest.mark.parametrize(
    ("path", "bad", "expected_in_message"),
    [
        ("/health/live", (503, []), "/health/live"),
        ("/health/ready", (503, []), "/health/ready"),  # BD inalcanzable
        ("/api/v1/users/me", (200, []), "/api/v1/users/me"),  # endpoint privado sin token
        ("/docs", (200, []), "/docs"),
        ("/openapi.json", (200, []), "/openapi.json"),
    ],
)
def test_ca06_smoke_api_fails_on_each_broken_check_and_says_which(
    box, path, bad, expected_in_message
):
    box.responses("api", {}, {path: bad})
    result = box.run("smoke.sh", "api", API_HOST)
    assert result.returncode == 1
    assert "SMOKE FALLÓ" in result.stderr and expected_in_message in result.stderr


@pytest.mark.parametrize(
    ("path", "bad"),
    [
        ("/login", (500, [])),
        ("/", (500, [])),
        ("/diagnostics", (200, [])),  # el diagnóstico no debe existir en pro
        ("/api/v1/users/me", (503, [])),  # el proxy no llega a la API
    ],
)
def test_smoke_web_fails_on_each_broken_check(box, path, bad):
    box.responses("web", {}, {path: bad})
    result = box.run("smoke.sh", "web", WEB_HOST)
    assert result.returncode == 1 and "SMOKE FALLÓ" in result.stderr


@pytest.mark.parametrize(
    ("header", "removed"),
    [
        (
            "Strict-Transport-Security",
            "Strict-Transport-Security: max-age=31536000; includeSubDomains",
        ),
        (
            "Content-Security-Policy",
            "Content-Security-Policy: default-src 'self'; frame-ancestors 'none'",
        ),
        ("X-Content-Type-Options", "X-Content-Type-Options: nosniff"),
    ],
)
def test_smoke_web_fails_when_a_security_header_is_missing(box, header, removed):
    headers = [h for h in WEB_GOOD["/login"][1] if h != removed]
    box.responses("web", {}, {"/login": (200, headers)})
    result = box.run("smoke.sh", "web", WEB_HOST)
    assert result.returncode == 1 and header.lower() in result.stderr.lower()


def test_smoke_api_fails_when_nosniff_is_missing(box):
    box.responses("api", {}, {"/health/live": (200, ["X-Frame-Options: DENY"])})
    result = box.run("smoke.sh", "api", API_HOST)
    assert result.returncode == 1 and "nosniff" in result.stderr


def test_smoke_retries_a_cold_start_before_failing(box):
    box.flaky("api", "/health/ready", 2)  # 503, 503 y luego 200
    result = box.run("smoke.sh", "api", API_HOST)
    assert result.returncode == 0, out(result)
    box.flaky("api", "/health/ready", 5)  # más fallos que reintentos
    assert box.run("smoke.sh", "api", API_HOST).returncode == 1


def test_smoke_quick_skips_the_expensive_checks_but_not_the_essential_ones(box):
    box.responses(
        "api", {}, {"/docs": (200, [])}
    )  # /docs expuesto: solo lo ve la comprobación completa
    assert box.run("smoke.sh", "api", API_HOST, "--quick").returncode == 0
    assert box.run("smoke.sh", "api", API_HOST).returncode == 1
    box.responses("api", {}, {"/health/ready": (503, [])})
    assert box.run("smoke.sh", "api", API_HOST, "--quick").returncode == 1


def test_smoke_only_sends_get_requests_and_no_credentials(box):
    box.run("smoke.sh", "api", API_HOST)
    box.run("smoke.sh", "web", WEB_HOST)
    for call in box.calls():
        assert not any(
            flag in call for flag in (" -X ", "--data", " -d ", " -F ", "Authorization", "-u ")
        )


@pytest.mark.parametrize("url", ["http://evil.example.com", "ftp://x", "moveeasy.run.app", ""])
def test_smoke_refuses_non_https_urls(box, url):
    result = box.run("smoke.sh", "api", url)
    assert result.returncode != 0
    assert box.calls() == []  # ni una petición


def test_smoke_rejects_an_unknown_service_kind(box):
    assert box.run("smoke.sh", "db", API_HOST).returncode == 2


# --- rollback.sh (RN-08, CA-07) -----------------------------------------------------------------


def test_rollback_returns_100_percent_to_the_revision_before_the_serving_one(box):
    result = box.run("rollback.sh", "moveeasy-api", "--yes", env={"REGION": "europe-southwest1"})
    assert result.returncode == 0, out(result)
    call = next(c for c in box.gcloud() if "update-traffic" in c)
    # sirve 00002-bbb; la anterior en el tiempo es 00001-aaa (00003-ccc es POSTERIOR)
    assert "--to-revisions=moveeasy-api-00001-aaa=100" in call
    assert "--project test-project --region europe-southwest1" in call
    assert "ROLLBACK OK" in result.stdout and " s." in result.stdout  # imprime el tiempo (CA-07)


def test_rollback_to_an_explicit_revision(box):
    result = box.run("rollback.sh", "moveeasy-web", "moveeasy-web-00003-ccc", "--yes")
    assert result.returncode == 0, out(result)
    assert any("--to-revisions=moveeasy-web-00003-ccc=100" in c for c in box.gcloud())


def test_rollback_asks_for_confirmation_and_cancels_without_it(box):
    result = box.run("rollback.sh", "moveeasy-api", stdin="n\n")
    assert result.returncode != 0 and "cancelado" in out(result)
    assert not box.any("update-traffic")
    assert box.run("rollback.sh", "moveeasy-api", stdin="y\n").returncode == 0
    assert box.any("update-traffic")


def test_rollback_refuses_when_there_is_nowhere_to_go_back_to(box):
    result = box.run(
        "rollback.sh", "moveeasy-api", "--yes", env={"FAKE_SERVING": "moveeasy-api-00001-aaa"}
    )
    assert result.returncode != 0 and "no hay una revisión anterior" in out(result)
    assert not box.any("update-traffic")


def test_rollback_refuses_the_revision_that_already_serves(box):
    result = box.run("rollback.sh", "moveeasy-api", "moveeasy-api-00002-bbb", "--yes")
    assert result.returncode != 0 and "ya recibe" in out(result)


@pytest.mark.parametrize("service", ["otro-servicio", "", "moveeasy-db"])
def test_rollback_only_accepts_the_two_services(box, service):
    args = (service,) if service else ()
    assert box.run("rollback.sh", *args, "--yes").returncode != 0
    assert box.calls() == [] or not box.any("update-traffic")


# --- deploy.sh (RN-03, CL-03, CL-04, CA-06) -----------------------------------------------------


def deploy(box: Sandbox, **env):
    return box.run("deploy.sh", API_IMG, WEB_IMG, SHA, env=env)


def test_deploy_follows_the_order_of_rn03(box):
    result = deploy(box)
    assert result.returncode == 0, out(result)
    steps = [
        "run jobs deploy moveeasy-migrate",
        "run jobs execute moveeasy-migrate --wait",
        "run deploy moveeasy-api",
        "curl -s -L --max-time 30 -o /dev/null -D",  # smoke de la API etiquetada
        "update-traffic moveeasy-api",
        "run deploy moveeasy-web",
        "update-traffic moveeasy-web",
    ]
    last = -1
    for step in steps:
        last = box.index(step, last + 1)
    # el smoke de la API etiquetada va ANTES de promoverla; el de la web, antes de promover la web
    api_promote = box.index("update-traffic moveeasy-api")
    assert any("---moveeasy-api" in c for c in box.calls()[:api_promote] if c.startswith("curl"))
    web_promote = box.index("update-traffic moveeasy-web")
    assert any(
        "---moveeasy-web" in c for c in box.calls()[api_promote:web_promote] if c.startswith("curl")
    )


def test_deploy_uses_the_digest_the_tag_the_sizes_and_the_right_service_accounts(box):
    deploy(box)
    api = next(c for c in box.gcloud() if "run deploy moveeasy-api" in c)
    web = next(c for c in box.gcloud() if "run deploy moveeasy-web" in c)
    for call in (api, web):
        assert "--no-traffic" in call and f"--tag sha-{SHA}" in call
    assert f"--image {API_IMG}" in api and f"--image {WEB_IMG}" in web
    assert "--service-account sa-moveeasy-runtime@test-project.iam.gserviceaccount.com" in api
    assert "--service-account sa-moveeasy-web@test-project.iam.gserviceaccount.com" in web
    assert "--memory 2Gi" in api and "--concurrency 4" in api and "--max-instances 2" in api
    assert "--memory 512Mi" in web and "--max-instances 2" in web
    assert f"APP_VERSION={SHA}" in api


def test_d23_the_api_url_comes_from_gcloud_describe_and_reaches_the_web(box):
    deploy(box)
    assert box.any("run services describe moveeasy-api")
    web = next(c for c in box.gcloud() if "run deploy moveeasy-web" in c)
    assert "API_INTERNAL_URL=https://moveeasy-api-xyz.a.run.app" in web
    assert "WEB_TRUSTED_PROXY_HOPS=1" in web
    api = next(c for c in box.gcloud() if "run deploy moveeasy-api" in c)
    assert "ALLOWED_ORIGINS=https://moveeasy-web-xyz.a.run.app" in api


def test_deploy_never_asks_for_public_access_nor_touches_secrets_or_quotas(box):
    deploy(box)
    text = "\n".join(box.gcloud())
    assert "--allow-unauthenticated" not in text
    for forbidden in (
        "ANALYSIS_",
        "ASSISTANT_",
        "TRUSTED_PROXY_HOPS=3",
        "--set-env-vars",
        "GEMINI",
        "JWT",
    ):
        assert forbidden not in text.replace("WEB_TRUSTED_PROXY_HOPS=1", ""), forbidden


def test_ca06_a_failed_api_smoke_does_not_promote_and_does_not_touch_the_web(box):
    box.responses("api", {}, {"/health/ready": (503, [])})
    result = deploy(box)
    assert result.returncode != 0
    assert "NO recibe tráfico" in out(result)
    assert not box.any("update-traffic")
    assert not box.any("run deploy moveeasy-web")


def test_a_failed_web_smoke_keeps_the_new_api_but_does_not_promote_the_web(box):
    box.responses("web", {}, {"/diagnostics": (200, [])})
    result = deploy(box)
    assert result.returncode != 0
    assert box.any("update-traffic moveeasy-api")
    assert not box.any("update-traffic moveeasy-web")


def test_cl04_a_failed_migration_deploys_nothing(box):
    result = deploy(box, FAKE_FAIL="jobs execute")
    assert result.returncode != 0 and "No se despliega nada" in out(result)
    assert not box.any("run deploy moveeasy-api")
    assert not box.any("update-traffic")


def test_a_failed_job_update_deploys_nothing(box):
    assert deploy(box, FAKE_FAIL="jobs deploy").returncode != 0
    assert not box.any("run deploy moveeasy-api")


def test_a_failed_final_verification_rolls_the_service_back(box):
    result = deploy(box, FAKE_CURL_FAIL_PUBLIC="1")
    assert result.returncode != 0 and "rollback hecho" in out(result)
    assert any("--to-revisions=moveeasy-api-00001-aaa=100" in c for c in box.gcloud())


def test_deploy_refuses_images_that_are_not_pinned_by_digest(box):
    result = box.run("deploy.sh", "repo/moveeasy-api:latest", WEB_IMG, SHA)
    assert result.returncode != 0 and "digest" in out(result)
    assert box.calls() == []


@pytest.mark.parametrize("sha", ["", "XYZ", "abc; rm -rf /", "abc 1234"])
def test_deploy_refuses_an_invalid_sha(box, sha):
    result = box.run("deploy.sh", API_IMG, WEB_IMG, sha)
    assert result.returncode != 0
    assert not box.any("run deploy")


def test_cl06_deploy_without_the_services_points_to_first_deploy(box):
    result = deploy(box, FAKE_MISSING="moveeasy-web")
    assert result.returncode != 0 and "first-deploy.sh" in out(result)
    assert not box.any("jobs deploy")


def test_deploy_fails_clearly_without_a_gcp_project(box):
    result = deploy(box, FAKE_PROJECT="(unset)")
    assert result.returncode != 0 and "PROJECT_ID" in out(result)


def test_the_region_comes_from_the_environment_with_madrid_as_default(box):
    deploy(box)
    assert all("--region europe-southwest1" in c for c in box.gcloud() if "run " in c)
    box.log.write_text("")
    deploy(box, REGION="europe-west1")
    assert all("--region europe-west1" in c for c in box.gcloud() if " run " in f" {c}")


# --- local-deploy.sh / make gcp-deploy (D-23) ---------------------------------------------------


def local(box: Sandbox, **env):
    return box.run("local-deploy.sh", env=env)


def test_d23_local_deploy_requires_a_clean_git_tree_before_doing_anything(box):
    result = local(box, FAKE_GIT_DIRTY="1")
    assert result.returncode != 0 and "git status no está limpio" in out(result)
    assert not box.any("make ") and not box.any("docker ") and not box.any("run ")


def test_d23_local_deploy_runs_lint_and_tests_before_building_then_deploys(box):
    result = local(box)
    assert result.returncode == 0, out(result)
    order = [
        "make lint",
        "make test",
        f"docker build -t {REGISTRY}/moveeasy-api:{SHA} .",
        f"docker build --build-arg NEXT_PUBLIC_GOOGLE_MAPS_EMBED_KEY= -t {REGISTRY}/moveeasy-web:{SHA} frontend",
        f"docker push {REGISTRY}/moveeasy-api:{SHA}",
        "run jobs deploy moveeasy-migrate",
        "run deploy moveeasy-api",
        "run deploy moveeasy-web",
    ]
    last = -1
    for step in order:
        last = box.index(step, last + 1)


def test_ca24_local_deploy_passes_the_maps_key_to_the_web_build_only(box):
    """CA-24: la clave pública de Maps Embed llega solo al build del frontend, desde el entorno."""
    result = local(box, NEXT_PUBLIC_GOOGLE_MAPS_EMBED_KEY="clave-publica-ficticia")
    assert result.returncode == 0, out(result)
    web = next(c for c in box.calls() if f"moveeasy-web:{SHA}" in c and "docker build" in c)
    api = next(c for c in box.calls() if f"moveeasy-api:{SHA}" in c and "docker build" in c)
    assert "--build-arg NEXT_PUBLIC_GOOGLE_MAPS_EMBED_KEY=clave-publica-ficticia" in web
    assert "--build-arg" not in api


def test_d23_local_deploy_deploys_by_digest_with_the_short_sha_tag(box):
    local(box)
    api = next(c for c in box.gcloud() if "run deploy moveeasy-api" in c)
    assert "@sha256:" + "a" * 64 in api and f"--tag sha-{SHA}" in api


@pytest.mark.parametrize("failing", ["make lint", "make test"])
def test_d23_a_failing_lint_or_test_stops_before_building(box, failing):
    result = local(box, FAKE_FAIL=failing)
    assert result.returncode != 0
    assert not box.any("docker build") and not box.any("run deploy")


def test_d23_local_deploy_ignores_any_github_variable(box):
    result = local(
        box,
        GCP_PROJECT_ID="from-github",
        GCP_WIF_PROVIDER="from-github",
        GCP_DEPLOY_SA="from-github",
        API_URL="https://from-github.example.com",
    )
    assert result.returncode == 0, out(result)
    assert "from-github" not in "\n".join(box.calls())
    web = next(c for c in box.gcloud() if "run deploy moveeasy-web" in c)
    assert "https://moveeasy-api-xyz.a.run.app" in web  # la URL sale de `gcloud describe`


# --- first-deploy.sh (CL-06) --------------------------------------------------------------------

YES = "y\n" * 30


def first(box: Sandbox, stdin: str = YES, **env):
    return box.run("first-deploy.sh", env=env, stdin=stdin)


def mutating(box: Sandbox) -> list[str]:
    return [
        c
        for c in box.gcloud()
        if any(k in c for k in ("jobs create", "jobs execute", "run deploy", "services update"))
    ]


def test_first_deploy_creates_everything_in_order_and_makes_the_services_public(box):
    result = first(box)
    assert result.returncode == 0, out(result)
    assert "PRIMER DESPLIEGUE OK" in result.stdout
    last = -1
    for step in (
        "make lint",
        "make test",
        "docker build",
        "run jobs create moveeasy-migrate",
        "run jobs execute moveeasy-migrate",
        "run deploy moveeasy-api",
        "run deploy moveeasy-web",
        "run services update moveeasy-api",
    ):
        last = box.index(step, last + 1)
    api = next(c for c in box.gcloud() if "run deploy moveeasy-api" in c)
    web = next(c for c in box.gcloud() if "run deploy moveeasy-web" in c)
    assert "--allow-unauthenticated" in api and "--allow-unauthenticated" in web
    assert "ALLOWED_ORIGINS=https://pendiente.invalid" in api  # provisional: la web aún no existe
    assert (
        "REGISTRATION_MODE=closed" in api and "DB_POOL_SIZE=2" in api
    )  # registro cerrado al inicio
    assert (
        "--set-secrets DATABASE_URL=database-url:latest,GEMINI_API_KEY=gemini-api-key:latest" in api
    )
    update = next(c for c in box.gcloud() if "services update moveeasy-api" in c)
    assert "ALLOWED_ORIGINS=https://moveeasy-web-xyz.a.run.app" in update


def test_ca25_first_deploy_pins_the_vision_model_because_the_default_one_is_retired(box):
    """CA-25 (spec 05b D-29): un despliegue desde cero no vuelve al modelo `gemini-2.5-flash`."""
    result = first(box)
    assert result.returncode == 0, out(result)
    api = next(c for c in box.gcloud() if "run deploy moveeasy-api" in c)
    assert "GEMINI_VISION_MODEL=gemini-3.5-flash-lite" in api
    web = next(c for c in box.gcloud() if "run deploy moveeasy-web" in c)
    assert "GEMINI_VISION_MODEL" not in web  # solo la API habla con Gemini


def test_first_deploy_prints_every_command_before_running_it_and_asks_each_time(box):
    result = first(box)
    for call in mutating(box):
        assert f"$ {call}" in result.stdout, call  # impreso tal cual se ejecuta
    assert result.stdout.count("¿Ejecutar? [y/N]") == 5  # job create, execute, api, web, origins
    assert "(lectura) $ gcloud" in result.stderr


def test_first_deploy_cancelled_at_the_first_prompt_changes_nothing(box):
    result = first(box, stdin="n\n")
    assert result.returncode != 0 and "cancelado" in out(result)
    assert mutating(box) == []


def test_first_deploy_is_idempotent_it_skips_what_already_exists(box):
    result = first(box, FAKE_EXISTING="job,moveeasy-api,moveeasy-web")
    assert result.returncode == 0, out(result)
    assert "ya existe" in result.stdout
    assert not box.any("jobs create") and not box.any("run deploy")
    assert box.any("jobs execute")  # la migración sí se (re)ejecuta: es idempotente


def test_first_deploy_requires_a_clean_tree_and_the_prerequisites(box):
    dirty = first(box, FAKE_GIT_DIRTY="1")
    assert dirty.returncode != 0 and "git status no está limpio" in out(dirty)
    assert box.gcloud() == [] or mutating(box) == []
    missing = first(box, FAKE_FAIL="secrets describe jwt-secret")
    assert missing.returncode != 0 and "jwt-secret" in out(missing)
    assert mutating(box) == []


def test_d23_first_deploy_ignores_github_variables_and_runs_checks_first(box):
    result = first(box, GCP_WIF_PROVIDER="from-github", API_URL="https://from-github.example.com")
    assert result.returncode == 0, out(result)
    assert "from-github" not in "\n".join(box.calls())
    assert box.index("make lint") < box.index("docker build")


def test_first_deploy_runs_the_smoke_on_both_public_urls_at_the_end(box):
    first(box)
    curls = [c for c in box.calls() if c.startswith("curl")]
    assert any("moveeasy-api-xyz" in c for c in curls) and any(
        "moveeasy-web-xyz" in c for c in curls
    )


# --- Contrato común de los scripts ---------------------------------------------------------------

ALL_SCRIPTS = [
    "lib.sh",
    "smoke.sh",
    "rollback.sh",
    "deploy.sh",
    "local-deploy.sh",
    "first-deploy.sh",
]


@pytest.mark.parametrize("name", ALL_SCRIPTS)
def test_scripts_are_valid_bash(name):
    result = subprocess.run(
        ["bash", "-n", str(SCRIPTS / name)], capture_output=True, text=True, check=False
    )  # noqa: S603, S607
    assert result.returncode == 0, result.stderr


@pytest.mark.parametrize("name", [n for n in ALL_SCRIPTS if n != "lib.sh"])
def test_executable_scripts_fail_fast_and_are_executable(name):
    path = SCRIPTS / name
    text = path.read_text("utf-8")
    assert text.startswith("#!/usr/bin/env bash") and "set -euo pipefail" in text
    assert path.stat().st_mode & 0o111, f"{name} no es ejecutable"


@pytest.mark.parametrize("name", ALL_SCRIPTS)
def test_no_script_reads_github_variables_or_embeds_secrets(name):
    text = (SCRIPTS / name).read_text("utf-8")
    for forbidden in (
        "GITHUB_",
        "vars.",
        "GCP_WIF_PROVIDER",
        "GCP_DEPLOY_SA",
        "GCP_PROJECT_ID",
        "secrets.",
    ):
        assert forbidden not in text.replace("GCP_REGION", ""), (name, forbidden)
    assert "AIza" not in text and "PRIVATE KEY" not in text


@pytest.mark.parametrize("name", ALL_SCRIPTS)
def test_d23_every_api_url_assignment_comes_from_gcloud_describe(name):
    for line in (SCRIPTS / name).read_text("utf-8").splitlines():
        if re.match(r"\s*API_URL=", line):
            assert "services describe" in line or "service_url" in line, line
            assert "${API_URL" not in line and "$API_URL" not in line.split("=", 1)[1], line
