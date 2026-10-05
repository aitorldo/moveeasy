"""Spec 05a CA-7, CA-9: `migrate` falla con una línea clara, sin traceback ni secretos."""

import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
SECRET = "Sup3r-S3cret-pw"


def run_migrate(url: str, **extra) -> subprocess.CompletedProcess:
    env = {
        "PATH": os.environ.get("PATH", ""),
        "PYTHONPATH": str(ROOT / "src"),
        "DATABASE_URL": url,
        **extra,
    }
    return subprocess.run(  # noqa: S603 - comando fijo del propio proyecto
        [sys.executable, "-m", "moveeasy.infrastructure.persistence.migrate"],
        capture_output=True,
        text=True,
        env=env,
        timeout=60,
        check=False,
    )


@pytest.mark.parametrize(
    ("url", "reason"),
    [
        (f"postgresql://postgres.abc:{SECRET}@nohost.invalid:5432/postgres?sslmode=require", "DNS"),
        (f"postgresql://postgres:{SECRET}@127.0.0.1:1/postgres", "UNREACHABLE"),
    ],
)
def test_migrate_cli_prints_one_line_and_exits_1_without_secrets(url, reason):
    result = run_migrate(url)
    assert result.returncode == 1
    output = result.stdout + result.stderr
    assert f"migration_failed reason={reason}" in output
    assert "Traceback" not in output
    assert SECRET not in output and "nohost.invalid" not in output
    assert len(result.stderr.strip().splitlines()) == 1


def test_migrate_cli_rejects_external_database_without_tls_without_echo():
    result = run_migrate(f"postgresql://u:{SECRET}@aws-0-eu.pooler.supabase.com:5432/postgres")
    assert result.returncode == 1
    assert "migration_failed reason=CONFIG" in result.stderr
    assert "se exige TLS" in result.stderr
    assert SECRET not in result.stderr and "supabase.com" not in result.stderr


def test_migrate_cli_rejects_the_transaction_pooler_port():
    result = run_migrate(
        f"postgresql://u:{SECRET}@aws-0-eu.pooler.supabase.com:6543/postgres?sslmode=require"
    )
    assert result.returncode == 1 and "puerto 6543" in result.stderr
    assert SECRET not in result.stderr
