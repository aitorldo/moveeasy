# CLAUDE.md — MoveEasy (instrucciones permanentes para Claude Code)

Proyecto: planificador inteligente de mudanzas (TFM Máster Desarrollo con IA, Big School).

## Reglas SIEMPRE
1. **SDD**: no escribir código de una funcionalidad sin su spec en `/specs`. Si falta o está incompleta, proponer la spec primero. Código y tests derivan de los criterios de aceptación (AC-xx) de la spec; citar el AC en el nombre/docstring del test.
2. **Clean Architecture**: `domain` ← `application` ← `infrastructure` / `interfaces`. `domain` y `application` NO importan FastAPI, SQLAlchemy, LangGraph, google-genai ni nada de red/IO. Las dependencias externas se abstraen con puertos (`Protocol`/ABC) definidos en `application/ports`.
3. **Tests junto al código** (pytest). Unitarios en domain/application (objetivo ≥80% cobertura), integración en api/infrastructure.
4. **OWASP**: al final de cada tarea, añadir sección "Riesgos OWASP" con los riesgos relevantes y cómo se mitigan.
5. Cambios pequeños, un commit por tarea (Conventional Commits: `feat(checklist): ...`). CI verde antes de pasar a la siguiente. El texto de lo que hace el commit en castellano. Ej. "feat(checlist): Funcionalidad de login."
6. Secretos nunca en el repo. Config vía variables de entorno (`pydantic-settings`).

## Stack
Backend: Python 3.11, FastAPI, Pydantic v2, SQLAlchemy 2 (async) + Alembic, PostgreSQL (Supabase), LangGraph, google-genai (Gemini vía Google Studio IA), reportlab, slowapi, argon2-cffi, pytest, ruff, mypy.
Frontend: Next.js (App Router) + React + TypeScript + Tailwind, eslint, vitest, playwright (mínimo), axe.
Infra: Docker, GitHub Actions, Artifact Registry, Cloud Run, Secret Manager.

## Estructura
```
src/moveeasy/{domain,application,infrastructure,interfaces/api}
tests/{unit,integration,architecture}
frontend/
specs/
docs/
```

## Flujo de trabajo por tarea
1. Leer la spec indicada. 2. Listar los AC. 3. Escribir tests (rojos). 4. Implementar. 5. Ejecutar `make lint && make test` (ruff, lint-imports, mypy, pytest). 6. Resumen + riesgos OWASP. 7. Marcar el check en `specs/PLAN_MOVEEASY.md`.

Nota: la spec `room-analysis` ya existe (v0.3, cerrada) en el repo; respetarla tal cual y no reescribirla.
