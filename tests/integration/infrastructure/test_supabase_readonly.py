"""Spec 05a CA-8: comprobación de SOLO LECTURA contra un Supabase real. Opcional.

Excluida por defecto (marcador `supabase`) y se salta sin `SUPABASE_TEST_DATABASE_URL`: el CI nunca
necesita credenciales de Supabase. Ejecutar: `SUPABASE_TEST_DATABASE_URL=... pytest -m supabase`.
No migra ni escribe nada.
"""

import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
URL = os.environ.get("SUPABASE_TEST_DATABASE_URL")

pytestmark = [
    pytest.mark.supabase,
    pytest.mark.skipif(not URL, reason="SUPABASE_TEST_DATABASE_URL no definida"),
]


def test_supabase_readonly_connection():
    result = subprocess.run(  # noqa: S603 - comando fijo del propio proyecto
        [sys.executable, "-m", "moveeasy.infrastructure.persistence.check"],
        capture_output=True,
        text=True,
        env={"PATH": os.environ["PATH"], "PYTHONPATH": str(ROOT / "src"), "DATABASE_URL": URL},
        timeout=60,
        check=False,
    )
    out = result.stdout + result.stderr
    assert "conexión: OK" in out and "TLS activo" in out, out
    assert "PROBLEMA" not in out, out
    password = (URL or "").split("@")[0].split(":")[-1]
    assert password and password not in out
