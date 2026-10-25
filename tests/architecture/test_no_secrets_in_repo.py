"""Ningún fichero versionado contiene claves de service account ni secretos (05b CA-01)."""

import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
THIS_FILE = Path(__file__).resolve().relative_to(ROOT).as_posix()

# Los patrones se construyen por partes para que este fichero no se detecte a sí mismo.
BEGIN = "-----" + "BEGIN"
PATTERNS = {
    "clave privada PEM": re.compile(BEGIN + r" (?:[A-Z]+ )?PRIVATE KEY-----"),
    "clave JSON de service account": re.compile(r'"type"\s*:\s*"service_' + r'account"'),
    "private_key_id de GCP": re.compile(r'"private_key_' + r'id"\s*:'),
    "clave de API de Google": re.compile(r"AIza[0-9A-Za-z_-]{35}"),
    "token de GitHub": re.compile(r"gh[pousr]_[A-Za-z0-9]{36,}|github_pat_[A-Za-z0-9_]{40,}"),
    "clave de acceso de AWS": re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    # Contraseña real en una cadena a Supabase (los marcadores de las guías llevan <...> o ejemplo)
    "contraseña dentro de una URL de conexión a Supabase": re.compile(
        r"postgres(?:ql)?://[\w.-]+:(?![^@\s]*(?:<|\{|\$|%|contrase|password|xxx|fake|Sup3r|secret|s3cret|pw-|\*))"
        r"[^\s@/]{6,}@[\w.-]*supabase\.(?:com|co)",
        re.IGNORECASE,
    ),
}
FORBIDDEN_NAMES = re.compile(
    r"(?:^|/)(?:\.env(?:\.(?!example$)[\w.-]+)?|[\w.-]*\.(?:pem|p12|pfx|key)|"
    r"(?:credentials|service[-_]?account|sa[-_]key)[\w.-]*\.json)$"
)


def tracked_files() -> list[str]:
    """Ficheros versionados. Sin git (p. ej. el contenedor de `make test`) no hay forma fiable de
    saber qué está versionado y qué es local e ignorado (.env.dev...), así que se omite."""
    if shutil.which("git") is None:
        pytest.skip("git no está instalado: el escaneo corre en el CI y en local")
    result = subprocess.run(  # noqa: S603
        ["git", "ls-files", "-z"],  # noqa: S607
        cwd=ROOT,
        capture_output=True,
        check=False,
    )
    if result.returncode != 0:
        pytest.skip("el directorio no es un repositorio git accesible")
    return [f for f in result.stdout.decode("utf-8").split("\0") if f]


@pytest.fixture(scope="module")
def files() -> list[str]:
    return tracked_files()


def test_no_tracked_file_has_a_name_typical_of_credentials(files):
    offenders = [f for f in files if FORBIDDEN_NAMES.search(f)]
    assert offenders == []


@pytest.mark.parametrize("label", sorted(PATTERNS))
def test_no_tracked_text_file_contains_a_secret_pattern(files, label):
    pattern = PATTERNS[label]
    offenders = []
    for name in files:
        if name == THIS_FILE:
            continue
        path = ROOT / name
        if not path.is_file() or path.stat().st_size > 2_000_000:
            continue
        try:
            text = path.read_text("utf-8")
        except UnicodeDecodeError:
            continue  # binarios (imágenes...)
        if pattern.search(text):
            offenders.append(name)
    assert offenders == [], label


def test_the_patterns_do_detect_what_they_claim_to_detect():
    """Prueba negativa: si un patrón dejara de detectar su caso, los demás tests no valdrían."""
    samples = {
        "clave privada PEM": BEGIN + " PRIVATE KEY-----",
        "clave JSON de service account": '{"type": "service_' + 'account"}',
        "private_key_id de GCP": '"private_key_' + 'id": "abc"',
        "clave de API de Google": "AIza" + "A" * 35,
        "token de GitHub": "ghp_" + "a" * 36,
        "clave de acceso de AWS": "AKIA" + "A" * 16,
        "contraseña dentro de una URL de conexión a Supabase": "postgresql://postgres.abcd:Tr0ub4dorReal@aws-0-eu-west-1.pooler.supabase.com:5432/postgres",
    }
    assert set(samples) == set(PATTERNS)
    for label, sample in samples.items():
        assert PATTERNS[label].search(sample), label
    assert FORBIDDEN_NAMES.search("config/.env.pro")
    assert FORBIDDEN_NAMES.search("gcp/sa-key.json") and FORBIDDEN_NAMES.search("x/server.pem")
    assert not FORBIDDEN_NAMES.search(".env.example")


def test_gitignore_keeps_env_files_and_keys_out_of_git():
    text = (ROOT / ".gitignore").read_text("utf-8")
    assert re.search(r"(?m)^\.env\*?$|^\.env\.\*$", text) or ".env" in text
