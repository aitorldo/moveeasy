# MoveEasy

Planificador inteligente de mudanzas. TFM del Máster de Desarrollo con IA (Big School).

## Stack
Python 3.11+, FastAPI, Clean Architecture, pytest, ruff, GitHub Actions.

## Instalación
```bash
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
cp .env.example .env
```

## Comprobaciones
```bash
ruff check . && ruff format --check . && pytest
```

## Estructura
```
src/moveeasy/
  domain/          # reglas de negocio puras
  application/     # casos de uso y puertos
  infrastructure/  # adaptadores (BD, LLM, PDF)
  interfaces/api/  # FastAPI
specs/             # especificaciones SDD
tests/unit, tests/integration
```

> README en construcción: funcionalidades y credenciales de prueba se añadirán.
