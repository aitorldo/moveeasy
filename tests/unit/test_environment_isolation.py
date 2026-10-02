"""Los tests no dependen del entorno de quien los ejecuta (ni de ficheros .env*)."""

import os
import subprocess
import sys
from pathlib import Path

from moveeasy.infrastructure.config import Settings

ROOT = Path(__file__).resolve().parents[2]


def test_every_test_runs_with_an_explicit_dev_env():
    assert os.environ["APP_ENV"] == "dev"
    assert Settings().app_env == "dev"


def test_settings_never_read_env_files():
    # Si Settings leyera .env/.env.dev/.env.pro, el de tu máquina cambiaría los resultados
    assert Settings.model_config.get("env_file") is None


def test_a_settings_built_in_tests_does_not_see_an_env_file(tmp_path, monkeypatch):
    (tmp_path / ".env").write_text("APP_ENV=pro\nGEMINI_VISION_MODEL=desde-fichero\n")
    (tmp_path / ".env.dev").write_text("GEMINI_VISION_MODEL=desde-fichero\n")
    monkeypatch.chdir(tmp_path)
    settings = Settings()
    assert settings.app_env == "dev"
    assert settings.gemini_vision_model != "desde-fichero"


def run_pytest_with_env(**env):
    return subprocess.run(
        [
            sys.executable,
            "-m",
            "pytest",
            "tests/unit/test_smoke.py",
            "-q",
            "--no-cov",
            "-p",
            "no:cacheprovider",
        ],
        cwd=ROOT,
        env={**os.environ, **env},
        capture_output=True,
        text=True,
        timeout=120,
    )


def test_no_test_session_starts_with_an_inherited_pro_env():
    result = run_pytest_with_env(APP_ENV="pro")
    assert result.returncode != 0
    assert "APP_ENV" in result.stdout + result.stderr
    assert "passed" not in result.stdout


def test_a_session_with_an_inherited_dev_env_is_fine():
    assert run_pytest_with_env(APP_ENV="dev").returncode == 0


def test_the_isolated_variables_cover_every_variable_settings_reads():
    # Dentro del contenedor de `make test` existen DATABASE_URL, ALLOWED_ORIGINS...: si una
    # variable de Settings no se aísla, el resultado de los tests dependería de dónde se ejecutan.
    from tests.conftest import _CONFIG_VARS

    read_by_settings = {name.upper() for name in Settings.model_fields} - {"APP_ENV"}
    assert read_by_settings <= set(_CONFIG_VARS)


def test_settings_ignore_database_url_from_the_surrounding_environment():
    # el autouse ya la borra: un Settings() de un test nunca la ve
    assert Settings().database_url is None
