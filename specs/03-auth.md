# SPEC-03: Autenticación y control de acceso

- **Estado:** Borrador v0.3 (reconciliada con el repo: rutas `/api/v1`, puertos en `application`, `TRUSTED_PROXY_HOPS`, cuota sobre `VisionAnalyzer`)
- **Depende de:** 00-platform, deployment (Fase A), 01 y 02 (endpoints a proteger)
- **Desbloquea:** Fase B (despliegue a GCP) y frontend
- **Cierra:** R-01 (endpoints de análisis y cajas sin autenticación)

## 1. Objetivo

Que solo usuarios registrados puedan usar los endpoints que consumen recursos (análisis con Gemini, cálculo de cajas), con autenticación propia (email + contraseña), sesiones revocables, control de acceso por propietario y límites de uso. Es la **puerta obligatoria antes de desplegar**: sin esta spec, un despliegue público permitiría gastar la cuota de Gemini a cualquiera.

## 2. Alcance

**Incluye:** registro, login, refresh con rotación, logout, perfil (`/api/v1/users/me`), borrado de cuenta, protección de los endpoints existentes, rate limiting, cuota diaria de análisis por usuario, persistencia mínima (usuarios, refresh tokens y contadores de uso), configuración y tests.
**Excluye:** verificación de email y recuperación de contraseña (requieren envío de correo), OAuth/login social, MFA, roles de administrador, rotación de claves de firma, Supabase Auth (se descarta: el requisito pide hashing propio y control de la seguridad).

## 3. Decisiones de diseño

| Tema | Decisión | Motivo |
|---|---|---|
| Hash de contraseñas | **Argon2id** (`argon2-cffi`), parámetros configurables | Recomendación OWASP vigente |
| Access token | **JWT HS256**, TTL 15 min, vida corta y sin estado | Evita consulta a BD en cada petición |
| Refresh token | **Opaco** (aleatorio, 256 bits), guardado **hasheado** (SHA-256) en BD, TTL 7 días, **rotatorio** con detección de reutilización | Sesiones revocables |
| Transporte del refresh | Cookie `HttpOnly`, `Secure` (en pro), `SameSite=Lax`, `Path=/api/v1/auth` | No accesible desde JS (XSS) |
| Transporte del access | Cuerpo JSON; el frontend lo guarda en memoria | Evita persistirlo en `localStorage` |
| Acceso desde el frontend | Next.js reenvía `/api/*` a la API **sin reescribir la ruta**, así el navegador ve un único origen y las mismas rutas que la API; el `Path` de la cookie de refresh (`/api/v1/auth` por defecto) es configurable | `SameSite=Lax` no enviaría la cookie entre dominios distintos |
| Reutilización de refresh | **Estricta**, sin periodo de gracia | Máxima seguridad; el frontend serializa el refresh |
| Control de coste | Límite por minuto y **cuota diaria** por usuario en el análisis | Protege la cuota de Gemini |
| Identidad | `sub` = UUID del usuario; email normalizado (minúsculas, sin espacios) con índice único | Evita duplicados por mayúsculas |
| Persistencia | SQLAlchemy 2 async + Alembic + `asyncpg` sobre Postgres | Coherente con el stack (Supabase en pro) |

## 4. Arquitectura (Clean Architecture)

| Capa | Contenido |
|---|---|
| `domain` | Entidad `User`, value object `Email` (normalización, longitud y regex conservadora, sin librerías externas), `PasswordPolicy`, errores de dominio |
| `application` | **Puertos** (en `application/ports.py`, como el resto del repo): `PasswordHasher`, `TokenService`, `UserRepository`, `RefreshTokenRepository`, `UsageQuotaRepository`, `Clock`, `IdGenerator`. Casos de uso: `RegisterUser`, `AuthenticateUser`, `RefreshSession`, `Logout`, `GetCurrentUser`, `DeleteAccount`. Decorador `QuotaMeteredVisionAnalyzer` del puerto `VisionAnalyzer` (RN-17) |
| `infrastructure` | `Argon2PasswordHasher`, `JwtTokenService` (PyJWT), repositorios SQLAlchemy, modelos ORM, migraciones Alembic |
| `interfaces/api` | Routers `/api/v1/auth` y `/api/v1/users`, dependencia `get_current_user`, manejo de cookies, rate limiter, mapeo de errores, *composition root* |

Regla: `domain` y `application` **no importan** `jwt`, `argon2`, `alembic`, `email_validator`, `sqlalchemy`, `fastapi` ni el SDK de Gemini. Se amplían los contratos de `lint-imports` para cubrirlos. `email-validator` solo se usa en la capa de interfaz (`EmailStr` de los esquemas Pydantic).

## 5. Endpoints

Todas las rutas de auth y usuario cuelgan de `/api/v1`, como las de las specs 01 y 02. Los `/health*` no cambian.

| Método y ruta | Auth | Éxito | Errores |
|---|---|---|---|
| `POST /api/v1/auth/register` | No | `201` `{id, email}` | `409` email ya registrado, `422` validación, `429` |
| `POST /api/v1/auth/login` | No | `200` `{access_token, token_type, expires_in}` + cookie refresh | `401` credenciales inválidas (mensaje genérico), `429` |
| `POST /api/v1/auth/refresh` | Cookie | `200` nuevo access + cookie rotada | `401` token inválido, caducado o reutilizado, `429` |
| `POST /api/v1/auth/logout` | Cookie | `204`, cookie borrada, familia de tokens revocada | Idempotente: siempre `204` |
| `GET /api/v1/users/me` | Bearer | `200` `{id, email, created_at, analysis_quota: {limit, used, resets_at}}` | `401` |
| `DELETE /api/v1/users/me` | Bearer | `204` (requiere contraseña actual en el cuerpo) | `401`, `403` contraseña incorrecta |
| Endpoints de specs 01 y 02 | **Bearer** | Sin cambios de contrato | `401` sin token válido; `429` por límite por minuto o cuota diaria (endpoints de análisis) |
| `GET /health/*` | No | Sin cambios | |

Los errores usan el formato definido en la spec 00 §6, con los códigos nuevos `UNAUTHORIZED` (401), `FORBIDDEN` (403), `INVALID_CREDENTIALS` (401 de login), `INVALID_REFRESH_TOKEN` (401 de refresh), `EMAIL_ALREADY_REGISTERED` (409), `QUOTA_EXCEEDED` (429 de cuota; el 429 por ritmo sigue siendo `RATE_LIMITED`) y `SERVICE_UNAVAILABLE` (503). El campo opcional `error.details` solo lo lleva `QUOTA_EXCEEDED`, con `{limit, used, resets_at}`; nunca información interna. Ningún mensaje de error revela si el email existe (salvo el `409` del registro, ver riesgos).

## 6. Reglas de negocio

1. **RN-1 Contraseña:** mínimo 12 y máximo 128 caracteres, sin reglas de composición forzadas; se rechaza una lista pequeña de contraseñas comunes y que coincida con el email. Nunca se almacena, loguea ni devuelve en claro.
2. **RN-2 Email:** se normaliza antes de validar y guardar; formato válido (`email-validator`); longitud máxima 254.
3. **RN-3 Login sin filtrar existencia:** si el email no existe, se verifica igualmente contra un hash ficticio para igualar tiempos; respuesta idéntica a la de contraseña incorrecta.
4. **RN-4 Access token:** claims `sub`, `iat`, `exp`, `iss`, `aud`, `type=access`. Al validar se **fija el algoritmo** (no se acepta el indicado en la cabecera), se comprueban `exp`, `iss` y `aud`, y se rechazan tokens `alg=none`.
5. **RN-5 Refresh rotatorio:** cada uso emite un refresh nuevo y marca el anterior como usado. Los refresh pertenecen a una **familia**; si se presenta uno ya usado (posible robo), se **revoca toda la familia** y se exige login.
6. **RN-6 Revocación:** logout, cambio a cuenta inactiva y borrado de cuenta revocan los refresh. El access token vive como máximo 15 min tras la revocación (limitación aceptada y documentada).
7. **RN-7 Control de acceso por defecto:** todo endpoint es privado salvo una lista explícita de públicos (`/api/v1/auth/register`, `/api/v1/auth/login`, `/api/v1/auth/refresh`, `/api/v1/auth/logout`, y `/health`, `/health/live`, `/health/ready`; en dev también `/docs`, `/redoc` y `/openapi.json`, que en pro no existen y un test lo comprueba). Un test recorre las rutas de la app y falla si aparece una ruta no listada como pública y sin dependencia de autenticación.
8. **RN-8 Propiedad de recursos:** cualquier recurso persistido asociado a un usuario lleva `owner_id`, y las consultas filtran siempre por el usuario autenticado. Acceder al recurso de otro usuario devuelve `404` (no `403`, para no revelar existencia). **Hoy no existe ningún recurso persistido por usuario** (el análisis no se guarda y el cálculo de cajas no tiene estado), así que la regla se cumple por construcción: `/api/v1/users/me`, la cuota y el borrado operan solo sobre el `sub` del token y ninguna ruta lleva `{user_id}`. **Toda spec futura que persista recursos por usuario debe incluir su test IDOR (el usuario B no accede al recurso de A, `404`) como criterio de aceptación.**
9. **RN-9 Rate limiting:** límites configurables, por defecto: login 5 intentos fallidos / 15 min por (email, IP) con `Retry-After`; registro 5 / hora por IP; refresh 30 / min por IP; endpoints de análisis 20 / min por usuario (`RATE_LIMIT_ANALYZE_USER`). Además, **límite agregado de fallos de login por IP** (`RATE_LIMIT_LOGIN_IP`, 30 / 15 min) contra la rotación de emails desde una IP. El 6.º intento de login seguido para un (email, IP) recibe `429` aunque la contraseña sea correcta. La clave del email se **hashea** antes de usarla como clave del contador. El guard por IP de las specs 01 y 02 (`RATE_LIMIT_ANALYZE`, `RATE_LIMIT_PACKING`) se mantiene como capa exterior, antes de autenticar y con sus valores por defecto; el límite por usuario se aplica después. Los límites se comprueban **antes** de calcular un hash Argon2. Respuesta `429`.
10. **RN-10 IP real:** solo se confía en `X-Forwarded-For` si `TRUSTED_PROXY_HOPS` (ya existente, specs 01 y 02) es mayor que 0; con 0 se usa la IP del socket, para evitar suplantación. Se reutiliza la misma función que el guard por IP.
11. **RN-11 Secretos:** `JWT_SECRET` es `SecretStr`, mínimo 32 bytes de longitud (la entropía no es comprobable), **obligatorio en pro** (fallo rápido, RN-4 de deployment). `make dev` lo genera aleatorio en `.env.dev` (si el fichero ya existía sin él, lo añade sin tocar la contraseña de Postgres). En dev, si falta, se genera uno **efímero** con un aviso en el log: solo vale con un único proceso (con varios workers los tokens no se validarían entre sí) y no sobrevive a un reinicio.
12. **RN-12 Logging de seguridad:** se registran eventos (registro, login correcto/fallido, refresh reutilizado, logout, borrado) con `user_id` o email hasheado (HMAC-SHA256 con clave derivada de `JWT_SECRET`; rotar el secreto rompe la correlación con logs antiguos, aceptado), IP y marca de tiempo. **Nunca** contraseñas, tokens ni cabeceras `Authorization`.
13. **RN-13 Cookies:** `Secure` obligatorio en pro, `HttpOnly` siempre. `/api/v1/auth/refresh` y `/api/v1/auth/logout` comprueban la cabecera `Origin` contra `ALLOWED_ORIGINS` (más localhost en dev): presente y no permitido da `403`; ausente se permite (curl, tests). Es defensa extra: `SameSite=Lax` ya cubre el CSRF entre sitios. CORS permite `DELETE` y credenciales. El `Path` de la cookie es configurable (`REFRESH_COOKIE_PATH`, por defecto `/api/v1/auth`) para poder ajustarlo a la ruta que ve el navegador si el reenvío de Next.js la cambiara.
14. **RN-14 Borrado de cuenta:** elimina el usuario y sus refresh tokens y datos asociados. Las fotos ya se descartan tras el análisis, así que no hay nada que purgar en almacenamiento.
15. **RN-15 Datos en Supabase:** las tablas viven en un esquema propio no expuesto por la API REST de Supabase y con RLS activado y sin políticas (acceso denegado salvo para el rol de conexión del backend). El backend nunca usa la clave `service_role` en el cliente.
16. **RN-16 Cabeceras:** respuestas de `/api/v1/auth/*` con `Cache-Control: no-store`.
17. **RN-17 Cuota diaria de análisis:** cada usuario dispone de `ANALYSIS_DAILY_QUOTA_PER_USER` análisis por día UTC (por defecto 20). La cuota se aplica con un decorador del puerto `VisionAnalyzer` (`QuotaMeteredVisionAnalyzer`), sin tocar el caso de uso `AnalyzeRoom` (spec 01): la validación y el saneado de la imagen ocurren antes, así que no consumen cuota. La unidad se **reserva de forma atómica antes de llamar a Gemini** (`INSERT ... ON CONFLICT DO UPDATE ... WHERE count < límite RETURNING`), de modo que peticiones concurrentes no pueden superar el límite. La unidad se **devuelve solo** si el proveedor no está disponible (`VISION_UNAVAILABLE`). `VISION_TIMEOUT` y `VISION_BAD_RESPONSE` **consumen** cuota: un timeout puede haberse facturado y la cuota existe para acotar el coste, así que no se devuelve nada que pudo costar. Si el usuario ya no existe o está inactivo, la reserva responde `401`. Al agotarse: `429` con `Retry-After` hasta la medianoche UTC y el estado de la cuota en `error.details` (`QUOTA_EXCEEDED`). Las peticiones rechazadas por validación no consumen cuota.
18. **RN-18 Refresh estricto y frontend:** al no haber periodo de gracia, dos refresh simultáneos con el mismo token (p. ej. varias pestañas) revocan la familia y cierran la sesión. Requisito para la spec del frontend: una sola petición de refresh en vuelo, compartida entre pestañas.

## 7. Modelo de datos

**`users`**: `id` (UUID, PK), `email` (único, normalizado), `password_hash`, `is_active` (bool), `created_at`, `updated_at`.
**`refresh_tokens`**: `id` (UUID, PK), `user_id` (FK con borrado en cascada), `family_id` (UUID, indexado), `token_hash` (único), `expires_at`, `used_at` (nullable), `revoked_at` (nullable), `created_at`.
**`usage_counters`**: `user_id` (FK con borrado en cascada), `usage_date` (fecha UTC), `kind` (p. ej. `analysis`), `count`; clave primaria compuesta (`user_id`, `usage_date`, `kind`).

Las tablas viven en el esquema `moveeasy`. Migraciones con Alembic, ejecutadas con conexión directa a Postgres (`MIGRATION_DATABASE_URL`, opcional; si falta se usa `DATABASE_URL`), no a través del pooler de transacciones de Supabase. `DATABASE_URL` sigue siendo `postgresql://`; la infraestructura la convierte a `postgresql+asyncpg://` y traduce `sslmode` a `ssl`. En runtime, caché de sentencias preparadas desactivada. Las migraciones de pgvector y del RAG siguen diferidas a su spec.

## 8. Configuración (variables nuevas)

| Variable | pro | dev |
|---|---|---|
| `JWT_SECRET` | Obligatoria (≥ 32 bytes) | Generada por `make dev`; si falta, efímera |
| `ACCESS_TOKEN_TTL_MINUTES` | Opcional (15) | Opcional |
| `REFRESH_TOKEN_TTL_DAYS` | Opcional (7) | Opcional |
| `JWT_ISSUER` / `JWT_AUDIENCE` | Opcionales (valores por defecto fijos) | Opcionales |
| `TRUSTED_PROXY_HOPS` (existente) | Valor a fijar en la Fase B según la cadena de proxies con Next.js | 0 |
| `RATE_LIMIT_LOGIN`, `RATE_LIMIT_LOGIN_IP`, `RATE_LIMIT_REGISTER`, `RATE_LIMIT_REFRESH`, `RATE_LIMIT_ANALYZE_USER` | Opcionales con valores por defecto de RN-9 | Relajables |
| `MIGRATION_DATABASE_URL` | Opcional (conexión directa para Alembic) | Opcional |
| `ANALYSIS_DAILY_QUOTA_PER_USER` | Opcional (20) | Opcional |
| `REFRESH_COOKIE_PATH` | Opcional (`/api/v1/auth`) | `/api/v1/auth` |
| `ARGON2_*` | Opcionales | Reducibles para tests |

## 9. Casos límite

| Caso | Comportamiento esperado |
|---|---|
| Registro con email en mayúsculas de un email ya existente | `409` (normalización) |
| Dos registros simultáneos con el mismo email | Uno `201`, otro `409` (índice único, sin `500`) |
| Contraseña de 129 caracteres o solo espacios | `422` |
| Token con firma válida pero `aud` o `iss` incorrectos | `401` |
| Token con `alg=none` o con algoritmo distinto al fijado | `401` |
| Access token caducado | `401`, el cliente llama a `/api/v1/auth/refresh` |
| Refresh caducado, revocado o inexistente | `401`, cookie borrada |
| Refresh ya usado (reutilización) | `401`, familia entera revocada |
| Dos `/api/v1/auth/refresh` concurrentes con el mismo token | Reutilización estricta: solo uno tiene éxito, el otro recibe `401` y la familia queda revocada (RN-5, RN-18) |
| Usuario con `is_active=false` | Login y refresh rechazados con `401` |
| `DELETE /api/v1/users/me` con contraseña incorrecta | `403`, no se borra nada |
| Acceso al recurso de otro usuario | `404` (hoy sin recursos que lo ejerzan; ver RN-8) |
| Access token válido de un usuario ya borrado o inactivo | `/api/v1/users/me` y la reserva de cuota responden `401` (nunca `500` por la FK) |
| Petición sin cabecera `Authorization` a endpoint privado | `401` con `WWW-Authenticate: Bearer` |
| Cookie de refresh enviada desde un `Origin` no permitido | `403` |
| BD no disponible durante login | `503`, sin detalles internos |
| 6.º intento de login para el (email, IP) en la ventana, aunque la contraseña sea correcta | `429` con `Retry-After` |
| Más de 30 fallos de login desde una IP en 15 min (con emails distintos) | `429` con `Retry-After` |
| Cuota agotada | `429` con `Retry-After` hasta medianoche UTC; no se llama a Gemini |
| Dos análisis simultáneos con una sola unidad restante | Solo uno se ejecuta; el otro recibe `429` |
| Gemini no disponible (`VISION_UNAVAILABLE`) | La unidad de cuota se devuelve |
| Gemini agota el tiempo o responde mal (`VISION_TIMEOUT`, `VISION_BAD_RESPONSE`) | La unidad **no** se devuelve |
| Cambio de día UTC | La cuota se reinicia sin tarea programada (contador por fecha) |

## 10. Seguridad (OWASP Top 10)

| Riesgo | Mitigación |
|---|---|
| A01 Control de acceso | Privado por defecto (RN-7), propiedad de recursos (RN-8), test que recorre las rutas |
| A02 Fallos criptográficos | Argon2id, tokens aleatorios de 256 bits guardados hasheados, JWT con algoritmo fijado, HTTPS terminado en Cloud Run |
| A04 Diseño inseguro | Rotación y detección de reutilización, límites de uso, familia de tokens |
| A05 Misconfiguration | Fallo rápido sin `JWT_SECRET`, RLS y esquema no expuesto en Supabase, cookies seguras |
| A06 Componentes vulnerables | `pip-audit` y Trivy en CI cubren `argon2-cffi`, `PyJWT`, `SQLAlchemy`, `alembic` |
| A07 Fallos de autenticación | Política de contraseña, hash ficticio, throttling por (email, IP) y agregado por IP, mensajes genéricos, límites antes de calcular el hash |
| A08 Integridad | Dependencias fijadas, actions por versión |
| A09 Logging y monitorización | Eventos de seguridad sin datos sensibles (RN-12) |
| A10 SSRF | No aplica a esta spec |

**Riesgos aceptados y documentados:**
- **Enumeración de emails en `/api/v1/auth/register`** (`409`): sin verificación por correo no se puede evitar sin romper la usabilidad; se mitiga con rate limiting.
- **IDOR sin recurso real:** al no haber recursos persistidos por usuario, RN-8 no se puede probar con un recurso; se cubre con tests de aislamiento (CA-3, CA-15) y la obligación de que las specs futuras traigan su test IDOR. Se documenta en el README.
- **Rate limiting en memoria por instancia:** en Cloud Run con varias instancias el límite efectivo se multiplica. Se mitiga fijando un máximo de instancias bajo en la Fase B; migrar a contadores en Postgres si hiciera falta.
- **Access token no revocable** durante sus 15 min de vida.
- **Sin verificación de email:** cualquiera puede registrar cuentas con correos ajenos, y la cuota diaria es por cuenta, no por persona: se mitiga con el rate limiting de registro por IP.
- **Reutilización estricta del refresh:** varias pestañas pueden cerrar la sesión si refrescan a la vez; se resuelve en el frontend (RN-18).

## 11. Criterios de aceptación

- [ ] **CA-1** Registro, login, uso de un endpoint protegido, refresh y logout funcionan de extremo a extremo contra Postgres real.
- [ ] **CA-2** Todo endpoint de las specs 01 y 02 devuelve `401` sin token, y el test de RN-7 pasa.
- [ ] **CA-3** Ningún endpoint opera sobre datos de un usuario distinto del `sub` del token: `/api/v1/users/me`, la cuota y el borrado están aislados por usuario y no existe ninguna ruta con `{user_id}` (aún no hay recursos persistidos por usuario; RN-8).
- [ ] **CA-4** Reutilizar un refresh ya usado revoca la familia y obliga a nuevo login.
- [ ] **CA-5** Un token con `alg=none`, firma alterada, `aud`/`iss` erróneos o caducado es rechazado.
- [ ] **CA-6** Ninguna contraseña, hash, token ni `Authorization` aparece en logs ni respuestas de error (test sobre logs capturados).
- [ ] **CA-7** El 6.º login fallido seguido devuelve `429` con `Retry-After`.
- [ ] **CA-8** Con `APP_ENV=pro` y sin `JWT_SECRET` (o con menos de 32 bytes), la app no arranca y el error nombra la variable sin mostrar valor.
- [ ] **CA-9** `lint-imports` confirma que `domain` y `application` no importan `jwt`, `argon2`, `alembic`, `email_validator`, `sqlalchemy` ni `fastapi`.
- [ ] **CA-10** Cobertura ≥ 80 % en `domain` y `application`; `make lint`, `make test` y el CI en verde.
- [ ] **CA-11** `make dev` en un clon limpio sigue levantando la API en menos de 2 minutos, con migraciones aplicadas automáticamente.
- [ ] **CA-12** El README documenta los endpoints de auth, el usuario de prueba de dev (creado por `make seed-demo`, **solo en dev**, nunca en pro) y los riesgos aceptados.
- [ ] **CA-13** Las tablas existen en un esquema no expuesto, con RLS activado (verificado manualmente en Supabase antes de la Fase B).
- [ ] **CA-14** Un usuario no puede superar `ANALYSIS_DAILY_QUOTA_PER_USER` análisis al día, ni con peticiones concurrentes; al agotarse recibe `429` y no se llama a Gemini.
- [ ] **CA-15** `GET /api/v1/users/me` informa de `limit`, `used` y `resets_at`, y la cuota de un usuario no afecta a la de otro.

## 12. Plan de tests derivados

| Test | Tipo | Valida |
|---|---|---|
| `test_email_normalization_and_validation` | Unitario | RN-2 |
| `test_password_policy_rejects_short_common_or_email_equal` | Unitario | RN-1 |
| `test_register_duplicate_email_case_insensitive` | Unitario (fakes) | RN-2 |
| `test_authenticate_unknown_email_runs_dummy_verify` | Unitario | RN-3 |
| `test_refresh_rotation_marks_previous_as_used` | Unitario | RN-5 |
| `test_refresh_reuse_revokes_family` | Unitario | RN-5, CA-4 |
| `test_jwt_rejects_none_alg_wrong_alg_aud_iss_expired` | Unitario (infra) | RN-4, CA-5 |
| `test_argon2_hash_and_verify_roundtrip` | Unitario (infra) | RN-1 |
| `test_settings_pro_requires_strong_jwt_secret` | Unitario | RN-11, CA-8 |
| `test_all_non_public_routes_require_auth` | Integración | RN-7, CA-2 |
| `test_user_data_is_isolated_and_no_route_takes_user_id` | Integración | RN-8, CA-3 |
| `test_register_concurrent_same_email_one_201_one_409` | Integración (Postgres real) | caso límite |
| `test_login_refresh_logout_flow` | Integración | CA-1 |
| `test_concurrent_refresh_with_same_token_revokes_family` | Integración | RN-5, RN-18 |
| `test_login_rate_limit_returns_429_with_retry_after` | Integración | RN-9, CA-7 |
| `test_untrusted_x_forwarded_for_is_ignored` | Integración | RN-10 |
| `test_refresh_rejects_disallowed_origin` | Integración | RN-13 |
| `test_logs_never_contain_password_or_tokens` | Integración | RN-12, CA-6 |
| `test_auth_responses_have_no_store_cache_control` | Integración | RN-16 |
| `test_delete_account_requires_password_and_cascades` | Integración | RN-14 |
| `test_quota_reserve_is_atomic_under_concurrency` | Integración (Postgres real) | RN-17, CA-14 |
| `test_quota_exhausted_returns_429_and_skips_provider` | Integración | RN-17, CA-14 |
| `test_quota_refunded_only_when_provider_unavailable` | Unitario (fakes) | RN-17 |
| `test_quota_not_refunded_on_timeout_or_bad_response` | Unitario (fakes) | RN-17 |
| `test_login_ip_aggregate_limit_blocks_rotating_emails` | Integración | RN-9 |
| `test_deleted_user_token_gets_401_not_500` | Integración | caso límite |
| `test_validation_error_does_not_consume_quota` | Unitario | RN-17 |
| `test_quota_resets_on_new_utc_day` | Unitario (`Clock` falso) | RN-17 |
| `test_quota_is_per_user` | Integración | CA-15 |
| `test_users_me_reports_quota` | Integración | CA-15 |
| `test_refresh_cookie_path_is_configurable` | Integración | RN-13 |
| `test_domain_and_application_have_no_framework_imports` | Arquitectura | CA-9 |

## 13. Plan de implementación (un commit pequeño por paso)

1. Persistencia base: SQLAlchemy async, Alembic, esquema `moveeasy`, modelos y migración de `users`, `refresh_tokens` y `usage_counters`, repositorios con tests de integración (Postgres real: base `moveeasy_test` y `TEST_DATABASE_URL`; `make test` la fija siempre, en CI es obligatoria y en local, sin ella, se saltan).
2. Dominio y aplicación: `Email`, `PasswordPolicy`, puertos, `RegisterUser`, `AuthenticateUser` (tests unitarios primero).
3. Infraestructura de seguridad: `Argon2PasswordHasher`, `JwtTokenService`, ajustes y validación de `JWT_SECRET`.
4. Sesiones: `RefreshSession`, `Logout`, rotación y reutilización.
5. Interfaces: routers `/api/v1/auth` y `/api/v1/users`, `get_current_user`, cookies, manejo de errores.
6. Proteger los endpoints de specs 01 y 02 y añadir el test de rutas (RN-7).
7. Rate limiting, IP de confianza y logging de seguridad.
8. Cuota diaria de análisis: `usage_counters`, reserva atómica, devolución si falla el proveedor y campo en `/api/v1/users/me`.
9. `DELETE /api/v1/users/me`, `make seed-demo`, `make dev` con migraciones y secretos generados, README.

## 14. Decisiones cerradas

1. La persistencia mínima (SQLAlchemy, Alembic, tablas) se incluye en esta spec (paso 1 del plan).
2. La cuota diaria de análisis por usuario se incluye aquí (RN-17).
3. Reutilización del refresh **estricta**, sin periodo de gracia (RN-5, RN-18).
4. Next.js reenvía `/api/*` a la API; la cookie de refresh usa un `Path` configurable (RN-13).

## 15. Pendiente para otras specs

- **Frontend:** serializar el refresh entre pestañas (RN-18) y configurar el reenvío `/api/*`.
- **Fase B:** fijar `TRUSTED_PROXY_HOPS` según la cadena de proxies (navegador, Next.js, API): si queda mal, todos los usuarios compartirán la IP del frontend y el límite por IP (guard de las specs 01 y 02) los frenará a todos a la vez; decidir si la API restringe su acceso a través del frontend, y fijar un máximo de instancias bajo por el rate limiting en memoria.
