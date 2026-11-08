# Spec 00 — Platform (esqueleto, configuración, CI/CD)

**Estado:** cerrada v1.5 (códigos del asistente, spec 07a; v1.4: códigos `RESOURCE_LIMIT_REACHED`, `CATALOG_KEY_UNKNOWN` e `ITEM_NOT_RESOLVABLE`, spec 06; v1.3: códigos `ANALYSIS_NOT_ENABLED` y `ANALYSIS_CAPACITY_REACHED`, spec 03b; formato común de errores, §6; `APP_ENV` = `dev` | `pro`, obligatoria, §5) · **Sesión:** 1 y 2 oct 2026 · **Proveedor LLM:** Google AI Studio (Gemini API con API key), no Vertex AI

## 1. Objetivo

Tener un servicio FastAPI mínimo, con Clean Architecture, configuración segura, tests, CI y despliegue automático a Cloud Run desde `main`. Toda spec posterior se apoya en esta base.

## 2. Alcance

**Dentro:** estructura de capas, endpoint `/health`, carga de configuración, logging, cabeceras de seguridad, CORS, Dockerfile, workflow de CI, workflow de CD.
**Fuera:** análisis de habitaciones con Gemini (spec 01), cálculo de cajas (spec 02), autenticación y persistencia mínima (spec 03), despliegue (spec deployment), frontend (spec posterior).

## 3. Estructura de capas

```
src/moveeasy/
  domain/            # entidades y reglas puras. Sin FastAPI, SQLAlchemy ni Gemini
  application/       # casos de uso y puertos (interfaces)
  infrastructure/    # adaptadores: config, BD, Gemini, etc.
  interfaces/api/    # FastAPI: routers, esquemas, dependencias
  main.py            # composition root: aquí se cablean las dependencias
tests/
  unit/              # domain + application
  integration/       # api + infrastructure
specs/
```

**Regla de dependencias:** `interfaces → application → domain` e `infrastructure → application → domain`. `domain` no importa nada externo. Se comprueba en CI (ver criterio A6).

## 4. Interfaz

### `GET /health` (liveness)

- Entrada: ninguna. No requiere autenticación.
- Salida `200`:
  ```json
  { "status": "ok", "version": "0.1.0", "environment": "pro" }
  ```
- No devuelve secretos, rutas internas ni versiones de dependencias.
- `/health/ready` (readiness con BD) queda para la spec 01.

## 5. Configuración

Cargada **una sola vez** (`pydantic-settings` + `@lru_cache`) en `infrastructure/config`.

| Variable | Obligatoria | Por defecto | Notas |
|---|---|---|---|
| `APP_ENV` | **sí** | — (sin valor por defecto) | `dev` \| `pro` |
| `LOG_LEVEL` | no | `DEBUG` en `dev`, `INFO` en `pro` | |
| `ALLOWED_ORIGINS` | en `pro` | `[]` | lista de orígenes `http(s)://host[:puerto]`; se rechazan `*`, rutas y valores sin esquema en cualquier entorno |
| `APP_VERSION` | no | `0.1.0` | inyectada en el build |
| `GEMINI_API_KEY` | en `pro` | — | clave de Google AI Studio (`SecretStr`); en producción solo desde Secret Manager; nunca en logs. En `dev` se usa un fake y no hace falta |
| `DATABASE_URL` | en `pro` | — | URL `postgresql://...` (`SecretStr`) |

Reglas:
- Un `.env.example` sin valores reales está en el repo; `.env` está en `.gitignore`.
- En producción los secretos vienen de Secret Manager/variables de Cloud Run, nunca de archivos.
- Si `APP_ENV=pro` y falta `DATABASE_URL`, `GEMINI_API_KEY` o `ALLOWED_ORIGINS`, o si `ALLOWED_ORIGINS` contiene `*` o un valor sin esquema, la app **no arranca**; el error nombra la variable y nunca imprime valores (spec deployment, RN-4).
- La aplicación solo lee variables de entorno: ningún fichero `.env*` (Docker compose los inyecta). Así los tests no pueden heredar el fichero de quien los ejecuta; fijan `APP_ENV=dev` explícitamente y se niegan a ejecutarse con `APP_ENV=pro` heredado.
- Valores inválidos (p. ej. `LOG_LEVEL=foo`) hacen fallar el arranque con un error claro.

## 6. Reglas transversales

- Cabeceras: `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`.
- `/docs` y `/openapi.json` deshabilitados cuando `APP_ENV=pro`.
- Logs en JSON a stdout; nunca se registran cabeceras `Authorization`, cuerpos con datos personales ni secretos.
- Errores no controlados devuelven `500` genérico, sin traza.
- **Formato común de errores** (fijado al implementar la spec 01, fase 4): toda respuesta de error de la API es `{"error": {"code": "...", "message": "..."}}`, incluidos 404, 405, 422 y 500 (`code`: `NOT_FOUND`, `METHOD_NOT_ALLOWED`, `VALIDATION_ERROR`, `INTERNAL_ERROR`). Sin trazas, nombres de clase ni mensajes de proveedores.
  Códigos añadidos por la spec 03: `UNAUTHORIZED`, `FORBIDDEN`, `INVALID_CREDENTIALS`, `INVALID_REFRESH_TOKEN`, `EMAIL_ALREADY_REGISTERED`, `QUOTA_EXCEEDED`, `SERVICE_UNAVAILABLE`.
  Códigos añadidos por la spec 06 (inventario): `RESOURCE_LIMIT_REACHED` (`409`, límite por usuario de mudanzas, habitaciones u objetos; sin guardado parcial), `CATALOG_KEY_UNKNOWN` (`422`, clave de catálogo inexistente en los endpoints de inventario) e `ITEM_NOT_RESOLVABLE` (`422`, el objeto no se puede resolver con la acción pedida). `NOT_FOUND` también cubre los recursos ajenos (nunca `403`). `CATALOG_KEY_UNKNOWN` y el `UNKNOWN_CATALOG_KEY` de la spec 02 se distinguen solo por endpoint: el frontend muestra el mismo mensaje para ambos.
  Códigos añadidos por la spec 03b: `ANALYSIS_NOT_ENABLED` (`403`, cuota efectiva 0: sin `details` ni `Retry-After`) y `ANALYSIS_CAPACITY_REACHED` (`429`, tope global diario agotado: con `Retry-After` hasta la medianoche UTC y sin `details`, para no revelar el valor del tope). El objeto `error` admite un campo opcional `details`, **solo con datos de cuota** (`limit`, `used`, `resets_at`) en `QUOTA_EXCEEDED`; nunca información interna.
  Códigos añadidos por la spec 07a (asistente): `ASSISTANT_RATE_LIMITED` (`429`, con `Retry-After`; distinto de `QUOTA_EXCEEDED` para que el frontend distinga esperar de cuota agotada), `ASSISTANT_CAPACITY_REACHED` (`429`, tope global diario del chat: con `Retry-After` y sin `details`), `ASSISTANT_NOT_ENABLED` (`403`, cuota efectiva 0 o `ASSISTANT_ENABLED=false`) y `ASSISTANT_UNAVAILABLE` (`503`, proveedor LLM o de embeddings caído, con timeout o con límite de peticiones, o BD vectorial inalcanzable). `QUOTA_EXCEEDED` también lo emite el chat (cuota diaria de mensajes). Los errores previos al *stream* SSE usan este formato; los posteriores salen como evento `error` con el mismo `code`.
- Con `APP_ENV=pro` también es obligatoria `JWT_SECRET` (spec 03, RN-11).

## 7. CI (GitHub Actions, en cada push y PR)

1. Python 3.11 (misma versión que el Dockerfile), con caché de pip e instalación desde `requirements-dev.txt`.
2. `ruff check` y `ruff format --check`.
3. `pytest` con cobertura; falla si domain/application < 80%.
4. Test de arquitectura: `domain` no importa `fastapi`, `sqlalchemy` ni `google`.
5. `pip-audit -r requirements.txt`.
6. `docker build` (sin publicar en PR).

## 8. CD (solo `main`, tras CI verde)

1. Autenticación con **Workload Identity Federation** (sin claves JSON en GitHub).
2. Build y push de la imagen a Artifact Registry, etiquetada con el SHA del commit.
3. Despliegue a Cloud Run con secretos desde Secret Manager.
4. Smoke test: `GET /health` en la URL desplegada debe devolver `200`; si falla, el job falla.

Imagen: usuario no root, sin herramientas de build en la capa final, puerto tomado de `$PORT`.

## 9. Riesgos OWASP

| Riesgo | Mitigación en esta spec |
|---|---|
| A02 Fallos criptográficos / secretos | Sin secretos en repo; Secret Manager; WIF sin claves JSON; la API key de AI Studio vive solo en Secret Manager, con restricciones de uso y cuota en la consola de AI Studio |
| A05 Mala configuración | Docs off en prod, CORS explícito, cabeceras, fallo al arrancar con config insegura |
| A06 Componentes vulnerables | `pip-audit` en CI, Dependabot |
| A09 Logging insuficiente | Logs JSON estructurados sin datos sensibles |
| A08 Integridad de software/datos | Imágenes etiquetadas por SHA, despliegue solo desde `main` |

## 10. Casos límite

- Variable de entorno ausente o vacía → valor por defecto o error de arranque según tabla.
- `PORT` no definido en local → 8000.
- Petición a ruta inexistente → `404` JSON sin traza.
- Método no permitido en `/health` → `405`.
- Despliegue con `/health` roto → el pipeline falla y no se da por bueno.

## 11. Criterios de aceptación

- [ ] A1. `GET /health` devuelve 200 con `status`, `version` y `environment`.
- [ ] A2. Con `APP_ENV=pro` y `ALLOWED_ORIGINS=*` la app no arranca (test unitario de settings).
- [ ] A3. Con `APP_ENV=pro`, `/docs` devuelve 404.
- [ ] A4. Las respuestas incluyen las cabeceras de seguridad de la sección 6.
- [ ] A5. `Settings()` se instancia una sola vez por proceso (test con `get_settings() is get_settings()`).
- [ ] A6. El test de arquitectura falla si `domain` importa FastAPI o SQLAlchemy.
- [ ] A7. Un push a una rama ejecuta lint + tests + build en verde en GitHub Actions.
- [ ] A8. Un merge a `main` despliega a Cloud Run y el smoke test pasa.
- [ ] A9. No hay claves JSON de GCP ni `.env` en el repo ni en los secretos de GitHub.

## 12. Tests a escribir junto con el código

**Unit:** validación de `Settings` (defecto, inválido, producción con `*`), `get_settings` cacheado.
**Integration:** `/health` 200 y forma del JSON; 404 y 405; cabeceras; `/docs` según entorno.
**Arquitectura:** análisis de imports de `domain` (con `pytest` + `ast` o `import-linter`).

## 13. Decisiones

- **Decidido:** gestor de dependencias `pip` con `requirements.txt` (runtime) y `requirements-dev.txt` (desarrollo, incluye `-r requirements.txt`), todas las versiones fijadas con `==`. `pyproject.toml` solo configura ruff, pytest y coverage, sin dependencias.
- **Decidido:** Gemini se usa vía Google AI Studio (Gemini API con API key), no Vertex AI. No se usan credenciales de servicio ni `GOOGLE_APPLICATION_CREDENTIALS` para el LLM. El SDK se aísla en `infrastructure` detrás del puerto `VisionProvider`.

### Por confirmar

- Región de Cloud Run y nombre del proyecto GCP: una región de Europa (el valor por defecto lo fija el Makefile).
