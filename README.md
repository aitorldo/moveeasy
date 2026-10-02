# MoveEasy

Planificador inteligente de mudanzas. TFM del Máster de Desarrollo con IA (Big School).
Estado: plataforma (spec `specs/00-platform.md`) y análisis de habitaciones por foto
(spec `specs/01-room-analysis.md`) y cálculo de cajas y materiales (spec `specs/02-box-calculation.md`):
API FastAPI con `/health`, `POST /api/v1/rooms/analyze` y `POST /api/v1/packing/estimate`.

## Stack
Python 3.11, FastAPI, pydantic-settings, Uvicorn, Pillow, google-genai (Gemini vía Google AI Studio),
limits, pytest, ruff, pip-audit, Docker, GitHub Actions.
Clean Architecture: `domain` ← `application` ← `infrastructure` / `interfaces/api`.

## Instalación y ejecución en local
```bash
python3.11 -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
APP_ENV=dev PYTHONPATH=src uvicorn moveeasy.main:app --reload   # http://localhost:8000
curl http://localhost:8000/health
```
La aplicación solo lee variables de entorno (ningún fichero `.env*`): `APP_ENV` es obligatoria.
Con Docker: `docker build -t moveeasy . && docker run --rm -e APP_ENV=dev -p 8000:8000 moveeasy`
(el puerto se toma de `$PORT`, 8000 por defecto).

## Configuración
Variables en `.env.example` (nunca subas `.env`; en producción, Secret Manager).

| Variable | Por defecto | Notas |
|---|---|---|
| `APP_ENV` | — (obligatoria) | `dev` \| `pro`. Si falta o tiene otro valor, la app no arranca. En `pro` no se admite `*` en CORS y `/docs` queda desactivado. |
| `LOG_LEVEL` | `INFO` | |
| `ALLOWED_ORIGINS` | vacío | Lista separada por comas. |
| `APP_VERSION` | `0.1.0` | |
| `GEMINI_API_KEY` | — | Clave de Google AI Studio. Sin ella la app arranca, pero el análisis responde 503 `VISION_UNAVAILABLE`. |
| `GEMINI_VISION_MODEL` | `gemini-2.5-flash` | Modelo de visión. |
| `RATE_LIMIT_ANALYZE` | `10/minute` | Peticiones por IP al endpoint de análisis (formato de `limits`: `5/second`, `100/hour`...). |
| `MAX_BODY_BYTES` | `11534336` (11 MB) | Tope del cuerpo HTTP; se corta antes de leer el fichero. |
| `RATE_LIMIT_PACKING` | `30/minute` | Peticiones por IP al endpoint de cajas (mismo formato que `RATE_LIMIT_ANALYZE`). El contador es independiente del de análisis. |
| `MAX_BODY_BYTES_PACKING` | `262144` (256 KB) | Tope del cuerpo JSON del endpoint de cajas. |
| `TRUSTED_PROXY_HOPS` | `0` | Proxies de confianza delante de la app. `0` ignora `X-Forwarded-For` (IP del socket). En Cloud Run con URL directa, `1`. |

El catálogo de volúmenes está en `data/volume_catalog.json` y las reglas de embalaje en
`data/packing_rules.json`; si alguno es inválido, o las reglas usan una clave que no está en el
catálogo, la app no arranca (el motivo queda en el log).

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

### `POST /api/v1/packing/estimate`
Calcula las cajas (por habitación y a comprar), los materiales de embalaje y el volumen total de la
mudanza a partir del inventario de cada habitación. Es determinista, sin estado y no usa ningún LLM.
Los volúmenes de los muebles salen **siempre del catálogo**: solo el objeto `otro` admite un volumen
enviado por el cliente (`estimated_volume_m3`, entre 0,01 y 3,00 m³).

```bash
curl -X POST http://localhost:8000/api/v1/packing/estimate \
  -H "Content-Type: application/json" \
  -d '{
    "content_level": "normal",
    "rooms": [{
      "label": "Dormitorio principal",
      "room_type": "dormitorio",
      "items": [
        {"catalog_key": "armario_2_puertas", "quantity": 1},
        {"catalog_key": "mesita_noche", "quantity": 2},
        {"catalog_key": "otro", "quantity": 1, "estimated_volume_m3": "0.40"}
      ]
    }]
  }'
```
`content_level`: `minimalista`, `normal` o `abundante` (se aplica a toda la mudanza). Entre 1 y 30
habitaciones, hasta 100 objetos por habitación y cantidades enteras de 1 a 50. Las etiquetas deben ser
únicas sin distinguir mayúsculas ni espacios extremos. Se rechazan los campos desconocidos.
Respuesta 200 (extracto; todos los volúmenes son strings con 2 decimales y `boxes` siempre trae los
tres tamaños):

```json
{
  "content_level": "normal", "rules_version": "1.0.0", "catalog_version": "1.0.0",
  "rooms": [{"label": "Dormitorio principal", "room_type": "dormitorio",
             "boxes": {"pequena": 0, "mediana": 2, "grande": 5}, "fragile_boxes": 0,
             "content_volume_m3": "0.46", "furniture_volume_m3": "3.80"}],
  "boxes_to_buy": {"pequena": 0, "mediana": 3, "grande": 6},
  "fragile_boxes": 0,
  "materials": [{"material": "cinta_adhesiva", "quantity": 1, "unit": "rollo"}],
  "furniture_volume_m3": "3.80", "boxed_volume_m3": "0.60", "total_volume_m3": "4.40",
  "warnings": []
}
```
`boxes` son las cajas de cada habitación (las que se etiquetarán); `boxes_to_buy` suma las
habitaciones y añade un margen de seguridad. Errores, con el mismo formato común:

| HTTP | `code` | Cuándo |
|---|---|---|
| 413 | `PAYLOAD_TOO_LARGE` | Cuerpo por encima de `MAX_BODY_BYTES_PACKING` |
| 422 | `VALIDATION_ERROR` | Schema inválido (campo extra, tipo, enum, límites de listas), etiqueta o cantidad inválida, volumen de `otro` ausente o fuera de rango |
| 422 | `UNKNOWN_CATALOG_KEY` | `catalog_key` que no existe en el catálogo |
| 422 | `DUPLICATE_ROOM_LABEL` | Dos habitaciones con la misma etiqueta |
| 429 | `RATE_LIMITED` | Supera `RATE_LIMIT_PACKING`; cabecera `Retry-After` |

**Fichero de reglas versionado.** Todos los coeficientes del cálculo (tamaños de caja, factor de
llenado, margen de seguridad, multiplicadores por nivel, contenido de cada mueble y de cada tipo de
habitación, y los coeficientes de materiales) viven en `data/packing_rules.json`, con su `version`
(semver). Cada respuesta incluye `rules_version` y `catalog_version`, así que un resultado es
reproducible. Ajustar un coeficiente es un cambio de datos (un PR) sin tocar código; el fichero se
valida estrictamente al arrancar. **Seguridad:** las etiquetas de habitación son texto del usuario y se
devuelven tal cual (p. ej. `<script>` no se altera): quien las pinte (frontend, PDF) debe escaparlas.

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
