# MoveEasy

Planificador inteligente de mudanzas. TFM del Máster de Desarrollo con IA (Big School).
Estado: plataforma (spec `specs/00-platform.md`) y análisis de habitaciones por foto
(spec `specs/01-room-analysis.md`): API FastAPI con `/health` y `POST /api/v1/rooms/analyze`.

## Stack
Python 3.11, FastAPI, pydantic-settings, Uvicorn, Pillow, google-genai (Gemini vía Google AI Studio),
limits, pytest, ruff, pip-audit, Docker, GitHub Actions.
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
Variables en `.env.example` (nunca subas `.env`; en producción, Secret Manager).

| Variable | Por defecto | Notas |
|---|---|---|
| `APP_ENV` | `local` | `local` \| `test` \| `production`. En `production` no se admite `*` en CORS y `/docs` queda desactivado. |
| `LOG_LEVEL` | `INFO` | |
| `ALLOWED_ORIGINS` | vacío | Lista separada por comas. |
| `APP_VERSION` | `0.1.0` | |
| `GEMINI_API_KEY` | — | Clave de Google AI Studio. Sin ella la app arranca, pero el análisis responde 503 `VISION_UNAVAILABLE`. |
| `GEMINI_VISION_MODEL` | `gemini-2.5-flash` | Modelo de visión. |
| `RATE_LIMIT_ANALYZE` | `10/minute` | Peticiones por IP al endpoint de análisis (formato de `limits`: `5/second`, `100/hour`...). |
| `MAX_BODY_BYTES` | `11534336` (11 MB) | Tope del cuerpo HTTP; se corta antes de leer el fichero. |
| `TRUSTED_PROXY_HOPS` | `0` | Proxies de confianza delante de la app. `0` ignora `X-Forwarded-For` (IP del socket). En Cloud Run con URL directa, `1`. |

El catálogo de volúmenes está en `data/volume_catalog.json`; si es inválido la app no arranca.

## API

### `POST /api/v1/rooms/analyze`
Recibe una foto de una habitación (JPEG, PNG o WEBP, máx. 10 MB) y devuelve los objetos detectados
y el volumen estimado en m³. La foto se sanea (sin EXIF) y se descarta tras el análisis.

```bash
curl -X POST http://localhost:8000/api/v1/rooms/analyze \
  -F "file=@salon.jpg;type=image/jpeg" \
  -F "room_type=salon"
```
`room_type`: `salon`, `dormitorio`, `cocina`, `bano`, `comedor`, `despacho`, `infantil`, `trastero`,
`terraza`, `otro`. Respuesta 200 (volúmenes como string decimal):

```json
{
  "room_type": "salon",
  "catalog_version": "1.0.0",
  "total_volume_m3": "2.00",
  "items": [
    {"catalog_key": "sofa_3_plazas", "name": "Sofá 3 plazas", "quantity": 1,
     "unit_volume_m3": "2.00", "total_volume_m3": "2.00", "confidence": 0.92,
     "confidence_level": "alta", "is_estimated": false, "fragile": false}
  ],
  "warnings": []
}
```

Errores, siempre como `{"error": {"code": "...", "message": "..."}}` (en toda la API):

| HTTP | `code` | Cuándo |
|---|---|---|
| 400 | `INVALID_IMAGE` | Vacía, firma que no corresponde al tipo, o corrupta |
| 413 | `IMAGE_TOO_LARGE` | Más de 10 MB (o cuerpo por encima de `MAX_BODY_BYTES`) |
| 415 | `UNSUPPORTED_MEDIA_TYPE` | No es JPEG/PNG/WEBP (p. ej. HEIC) |
| 422 | `VALIDATION_ERROR` | `room_type` inválido o falta `file` |
| 429 | `RATE_LIMITED` | Supera `RATE_LIMIT_ANALYZE`; cabecera `Retry-After` |
| 502 / 503 / 504 | `VISION_BAD_RESPONSE` / `VISION_UNAVAILABLE` / `VISION_TIMEOUT` | Fallo del proveedor de visión |

Limitaciones conocidas: el contador del rate limit es **en memoria por instancia** (con N instancias
en Cloud Run el límite efectivo es N veces mayor) y el endpoint **no tiene autenticación** todavía
(riesgo R-01 de la spec 01, pendiente de la spec de auth).

## Tests y calidad
```bash
ruff check . && ruff format --check .
pytest          # incluye tests de arquitectura; falla si domain/application < 90%
PYTHONPATH=src lint-imports
pip-audit -r requirements.txt
pytest -m external --no-cov   # opcional: llama a Gemini de verdad (necesita GEMINI_API_KEY)
```
Los tests nunca llaman a la API real de Gemini: el test marcado `external` está excluido por defecto.

## Estructura
```
src/moveeasy/
  domain/          # reglas de negocio puras
  application/     # casos de uso y puertos
  infrastructure/  # adaptadores (config, logging, catálogo JSON, Pillow, Gemini)
  interfaces/api/  # FastAPI: routers, schemas, errores, guardia de tamaño y rate limit
  main.py          # composition root
data/              # catálogo de volúmenes versionado
specs/             # especificaciones SDD
tests/unit, tests/integration, tests/architecture
```
