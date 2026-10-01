# MoveEasy

Planificador inteligente de mudanzas. TFM del Máster de Desarrollo con IA (Big School).
Estado: esqueleto de plataforma (spec `specs/00-platform.md`): API FastAPI con `/health`,
configuración segura, CI y Dockerfile.

## Stack
Python 3.11, FastAPI, pydantic-settings, Uvicorn, pytest, ruff, pip-audit, Docker, GitHub Actions.
Clean Architecture: `domain` ← `application` ← `infrastructure` / `interfaces/api`.

## Instalación y ejecución en local
```bash
python3.11 -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env
PYTHONPATH=src uvicorn moveeasy.main:app --reload   # http://localhost:8000
curl http://localhost:8000/health
```
Con Docker: `docker build -t moveeasy . && docker run --rm -p 8000:8000 moveeasy`
(el puerto se toma de `$PORT`, 8000 por defecto).

## Configuración
Variables en `.env.example`. `ALLOWED_ORIGINS` es una lista separada por comas.
Con `APP_ENV=production` no se admite `*` y `/docs` queda desactivado.

## Tests y calidad
```bash
ruff check . && ruff format --check .
pytest          # incluye tests de arquitectura; falla si domain/application < 80%
pip-audit -r requirements.txt
```

## Estructura
```
src/moveeasy/
  domain/          # reglas de negocio puras
  application/     # casos de uso y puertos
  infrastructure/  # adaptadores (config, logging, BD, LLM)
  interfaces/api/  # FastAPI
  main.py          # composition root
specs/             # especificaciones SDD
tests/unit, tests/integration, tests/architecture
```
