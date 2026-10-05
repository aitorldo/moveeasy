# SPEC-05a: `make pro` contra Supabase en local (antes de la Fase B)

- **Estado:** Implementada v0.4 (verificada con un Postgres sustituto y con el Supabase del autor, PM-S01 a PM-S06; pendiente PM-S07, fallos reales)
- **Extiende:** 05-deploy-gcp (RN-15, RN-16: conexión y RLS), 03-auth (RN-15, §7), deployment (RN-11: pgvector por migración)
- **Depende de:** 03 (Alembic, `MIGRATION_DATABASE_URL`), 06 (tablas de inventario)
- **No es la Fase B:** no hay Cloud Run, Secret Manager ni roles `moveeasy_app` / `moveeasy_migrator`; se conecta con el rol que da Supabase (`postgres`) desde `docker compose` en local.

## 1. Objetivo

Poder arrancar la API y el frontend de producción en local (`pro`) usando como base de datos una instancia **Supabase** ya creada, en lugar del contenedor Postgres del compose, con TLS obligatorio, esquema creado por las **mismas migraciones Alembic**, pgvector asegurado, **RLS activo en todas las tablas** y errores de conexión claros que no filtran secretos. `make dev` y el CI no cambian ni necesitan credenciales de Supabase.

## 2. Alcance

**Dentro:** validación de la configuración de BD en `pro`; soporte del pooler de Supabase; perfil de compose y objetivos de Make para Supabase; migración `0004` (pgvector idempotente y RLS de la tabla de versiones); garantía de que ninguna tabla futura queda sin RLS; comando de comprobación de la BD; errores controlados; documentación y pruebas manuales.

**Fuera:** despliegue a GCP, roles de BD separados y esquema por rol (spec 05), Supabase Auth, PostgREST y la clave `anon`/`service_role` (no se usan), uso real de pgvector (RAG), copias de seguridad, verificación del certificado del servidor (ver §13, P-2).

## 3. Situación actual (Paso 0, resumen)

| Tema | Hoy |
|---|---|
| Esquema | Alembic async (`infrastructure/persistence/migrations`, `env.py`). Tres revisiones: `0001_auth_base` (`users`, `refresh_tokens`, `usage_counters`), `0002_cost_controls` (`users.analysis_quota_override`, `global_usage_counters`), `0003_inventory` (`moves`, `rooms`, `room_items`). Todas las tablas **y** `alembic_version` viven en el esquema **`moveeasy`** (no en `public`) |
| Conexión | `DATABASE_URL` (runtime) y `MIGRATION_DATABASE_URL` (migraciones; si falta, `DATABASE_URL`), ambas `SecretStr` validadas solo por el prefijo `postgresql://` o `postgres://`. Motor SQLAlchemy 2 **async** con `asyncpg`: `sslmode=` se traduce a `ssl=`, cachés de sentencias preparadas desactivadas (apto para el pooler en modo transacción) y `pool_pre_ping`. La sonda `/health/ready` usa `asyncpg.connect` con la caché desactivada |
| `make pro` | Perfil `pro`: `db-pro` (imagen `pgvector/pgvector:pg17`) + `migrate-pro` (un solo uso) + `api-pro` + `web-pro`. `api-pro` y `migrate-pro` **dependen de `db-pro`**, y `make pro` exige `POSTGRES_PASSWORD` y `DATABASE_URL` (que apunta a `db-pro`) |
| pgvector | Solo existe en la **imagen** del contenedor. **Ninguna migración ejecuta `CREATE EXTENSION`** (deployment RN-11 lo difirió a la spec de RAG) |
| RLS | Las migraciones 0001 y 0003 hacen `ENABLE ROW LEVEL SECURITY` en cada tabla y revocan `anon`/`authenticated` si existen. **Faltan**: `alembic_version` y una garantía para tablas futuras |
| Errores | Una BD inalcanzable en `migrate` termina con un *traceback* completo (no filtra la contraseña, pero no es un error claro). `/health/ready` da `503` y registra solo el tipo de excepción |

## 4. Decisiones de diseño

1. **Esquema `moveeasy`, no `public`.** El esquema `public` es el que Supabase expone por defecto a PostgREST; las tablas siguen en `moveeasy` (spec 03 RN-15) y **no** se añade `moveeasy` a *Exposed schemas* de la API de Supabase. RLS se mantiene activo igualmente (defensa en profundidad).
2. **Perfil de compose propio `supabase`** y un fichero **`.env.supabase`** (ignorado por git y por `.dockerignore`, permisos 600) que contiene **solo la BD**. El compose carga `--env-file .env.pro --env-file .env.supabase`: el segundo **sobrescribe** `DATABASE_URL` y `MIGRATION_DATABASE_URL` y el resto (Gemini, JWT, cuotas...) sale de `.env.pro`. Proyecto compose `moveeasy-supabase`. `make pro` queda tal cual (Postgres local).
3. **Las migraciones contra Supabase no se ejecutan solas.** `make pro-supabase` solo arranca los servicios y **comprueba** que la BD está en la última revisión; migrar es un paso explícito (`make migrate-supabase`) que muestra el destino (sin contraseña) y exige `CONFIRM=yes`.
4. **Conexión recomendada: session pooler (puerto 5432)** para `DATABASE_URL` **y** `MIGRATION_DATABASE_URL` (admite DDL y es IPv4; la conexión directa `db.<ref>.supabase.co` es solo IPv6 salvo el complemento de pago y suele fallar desde Docker). El *transaction pooler* (6543) se admite para `DATABASE_URL` porque el motor ya desactiva las sentencias preparadas.
5. **pgvector** se asegura con una migración idempotente que crea el esquema `extensions` si no existe e instala ahí la extensión (el que usa Supabase; evita el aviso de extensión en `public`). **No se fija `search_path` en la conexión** (un parámetro de arranque lo rechazan los poolers de Supabase): el código futuro califica `extensions.vector` y `OPERATOR(extensions.<->)`; un test de integración local lo prueba.
6. **Tablas futuras sin RLS** se evitan con una prueba de integración en el CI (cada tabla creada por las migraciones tiene `relrowsecurity`) más la comprobación en vivo de `make db-check-supabase`.

## 5. Interfaz

### Variables (en `.env.supabase`; plantilla en `.env.example`)

| Variable | Obligatoria | Notas |
|---|---|---|
| `DATABASE_URL` | sí | Session pooler: `postgresql://postgres.<ref>:<contraseña-codificada>@aws-0-<región>.pooler.supabase.com:5432/postgres?sslmode=require`. **No** la conexión directa `db.<ref>.supabase.co` (solo IPv6) |
| `MIGRATION_DATABASE_URL` | recomendada | Misma URL (session pooler, 5432). Nunca el pooler de transacción |
| El resto (`GEMINI_API_KEY`, `JWT_SECRET`, `ALLOWED_ORIGINS`, cuotas, `POSTGRES_PASSWORD`...) | en `.env.pro` | No se repiten en `.env.supabase` |

### Objetivos de Make

| Comando | Qué hace |
|---|---|
| `make db-check-supabase` | Solo lectura: conecta con TLS, muestra versión de servidor, extensión `vector`, revisión Alembic frente al *head* y las tablas **sin RLS** en `moveeasy` y `public`. Sale con código ≠ 0 si algo falla |
| `make migrate-supabase CONFIRM=yes` | Muestra host, puerto, base y usuario (nunca la contraseña) y aplica `alembic upgrade head` |
| `make pro-supabase` | Exige `.env.pro` y `.env.supabase`, ejecuta la comprobación de revisión y levanta `api-pro` + `web-pro` (frontend :3001, API :8080) sin `db-pro` |
| `make down ENV=supabase` | Para los servicios (no toca la BD) |

## 6. Reglas de negocio

1. **RN-1 TLS obligatorio.** Con `APP_ENV=pro`, `DATABASE_URL` y `MIGRATION_DATABASE_URL` deben pedir TLS (`sslmode=require`, `verify-ca` o `verify-full`; o `ssl=` equivalente) **salvo** que el host sea el Postgres local del compose (`db-pro`, `localhost`, `127.0.0.1`, `::1`). `disable`, `allow`, `prefer` o la ausencia de `sslmode` con un host externo hacen que la app **no arranque**; el error nombra la variable, nunca el valor.
2. **RN-2 Contraseña codificada.** Si la URL no se puede interpretar (por ejemplo, la contraseña lleva `@`, `/`, `#` o `?` sin codificar), el error dice «codifica la contraseña en URL» y cómo hacerlo (`python3 -c "import urllib.parse,getpass; print(urllib.parse.quote(getpass.getpass(), safe=''))"`), sin imprimir la URL.
3. **RN-3 Pooler.** El motor y la sonda mantienen las sentencias preparadas desactivadas con cualquier conexión; con puerto 6543 no hay otro tratamiento. Las migraciones se rechazan contra el puerto 6543 (transaction pooler): error claro que pide el session pooler o la conexión directa.
4. **RN-4 Sin secretos en logs ni errores.** Ningún mensaje, log, *traceback* ni salida de Make contiene la URL, el usuario con la contraseña ni la contraseña. Solo host, puerto, base y usuario cuando el operador lo pide expresamente (`migrate-supabase`, `db-check-supabase`).
5. **RN-5 Errores controlados.** `migrate`, `db-check` y `/health/ready` clasifican el fallo sin mostrar el mensaje del servidor: `DNS` (host no resuelve), `UNREACHABLE` (rechazada, sin ruta o timeout), `TLS` (fallo SSL), `AUTH` (usuario o contraseña) o `OTHER`. `migrate` y `db-check` terminan con una línea clara y código 1 (sin *traceback*); `/health/ready` responde **solo un `503` genérico** (sin clasificación en la respuesta); la clasificación va únicamente a `migrate`, `db-check` y al log (`readiness_failed reason=<tipo> hint=<clasificación>`).
6. **RN-6 pgvector idempotente.** La migración `0004` ejecuta `CREATE SCHEMA IF NOT EXISTS extensions` y `CREATE EXTENSION IF NOT EXISTS vector WITH SCHEMA extensions`. Si ya está instalada (por el panel de Supabase, en cualquier esquema) no hace nada. Si el rol no puede crearla, la migración falla con un mensaje que pide habilitarla en el panel (*Database → Extensions*). El `downgrade` no la elimina.
7. **RN-7 RLS en todas las tablas.** (`alembic_version` ya vive en `moveeasy` por `version_table_schema`; no se mueve nada.) La migración `0004` activa RLS en `moveeasy.alembic_version` y, de forma defensiva, en cualquier tabla del esquema `moveeasy` que no lo tenga. **No se crean políticas** (el backend usa el rol de conexión, que las ignora; no hay PostgREST ni clave `anon`). Los roles `anon` y `authenticated`, si existen, no tienen privilegios sobre `moveeasy` (se revocan, como en 0001 y 0003).
8. **RN-8 Tablas futuras.** Una prueba de integración con Postgres real aplica todas las migraciones y falla si alguna tabla de `moveeasy` queda con `relrowsecurity = false`. Regla para quien añada una migración: toda `op.create_table` en `moveeasy` va seguida de `ENABLE ROW LEVEL SECURITY`, y se corrobora con `make db-check-supabase`.
9. **RN-9 `public` no se toca.** La comprobación **informa** de las tablas de `public` sin RLS, pero la migración no las modifica (podrían ser de Supabase o de otras herramientas). Además **verifica y muestra** si `moveeasy` está en *Exposed schemas* de la API de Supabase (lee `pgrst.db_schemas` de la configuración del rol `authenticator`; si no se puede leer, lo dice y remite al panel *Settings → API → Exposed schemas*). Si lo estuviera, `db-check` falla.
10. **RN-10 `make dev` y CI intactos.** Ningún cambio exige variables nuevas en dev ni credenciales de Supabase en el CI. Las pruebas contra Supabase real llevan el marcador `supabase`, se excluyen por defecto y se saltan sin `SUPABASE_TEST_DATABASE_URL`; son de **solo lectura**.
11. **RN-11 Datos de prueba.** `make seed-demo` sigue siendo solo dev (nunca crea usuarios en Supabase).

## 7. Casos límite

| Caso | Comportamiento esperado |
|---|---|
| `DATABASE_URL` externa sin `sslmode` | La app no arranca: «DATABASE_URL: se exige TLS (sslmode=require) para hosts que no son el Postgres local» |
| `sslmode=disable` en `MIGRATION_DATABASE_URL` externa | Igual, nombrando `MIGRATION_DATABASE_URL` |
| Contraseña con `@` sin codificar | Error de URL con la pista de codificación, sin eco de la URL |
| Contraseña con `%40`, `%2F`, `%23` | Se decodifica correctamente (probado con la URL de ejemplo) |
| Puerto 6543 en `MIGRATION_DATABASE_URL` | Se rechaza (RN-3) |
| Host que no resuelve | `DNS`; `/health/ready` 503 |
| Proyecto de Supabase en pausa | `UNREACHABLE`; 503; la guía explica cómo reactivarlo |
| Contraseña incorrecta | `AUTH`; nunca se muestra el mensaje del servidor |
| Migraciones ya aplicadas | `migrate-supabase` es idempotente; `db-check` dice «en la última revisión» |
| BD con revisión anterior al *head* | `pro-supabase` no arranca y pide `make migrate-supabase CONFIRM=yes` |
| `vector` ya instalada en `public` | La migración es un no-op; `db-check` la reporta |
| IPv6 sin salida (conexión directa) | `UNREACHABLE`; la guía recomienda el session pooler |
| `make pro` (sin Supabase) | Sigue usando `db-pro`; no cambia |

## 8. Seguridad (OWASP Top 10)

| Riesgo | Mitigación |
|---|---|
| A02 Fallos criptográficos | TLS exigido a cualquier BD externa (RN-1); secretos solo en `.env.supabase` (600, fuera de git) y en variables de entorno de los contenedores. **Riesgo residual:** `sslmode=require` cifra pero **no verifica el certificado** (resiste la escucha, no un MITM activo); ver P-2 |
| A05 Misconfiguration | Validación fail-fast de la URL; esquema `moveeasy` no expuesto; RLS en todas las tablas y comprobación automática (RN-7, RN-8) |
| A01 Control de acceso | RLS sin políticas + revocación a `anon`/`authenticated`: aunque alguien exponga el esquema o use la clave `anon`, no lee nada. El backend sigue filtrando por `owner_id` |
| A09 Logging | Ninguna URL ni contraseña en logs, errores ni salida de Make (RN-4); solo clasificación del fallo |
| A04 Diseño inseguro | Migraciones solo con confirmación explícita y mostrando el destino (RN-3 de §4) |
| A06/A08 | La imagen y el código no cambian; las migraciones son aditivas |

**Riesgos aceptados de esta fase:** se usa el rol `postgres` de Supabase (privilegiado) hasta la spec 05 (roles mínimos); la BD queda accesible desde internet con credenciales y TLS; `require` sin verificación de certificado (salvo que se cierre P-2 con verificación).

## 9. Criterios de aceptación

- [ ] **CA-1** `make pro-supabase` levanta `api-pro` y `web-pro` contra Supabase **sin** crear `db-pro`; `make dev` y `make pro` se comportan como antes.
- [ ] **CA-2** `make migrate-supabase CONFIRM=yes` crea el esquema `moveeasy` con todas las tablas y la extensión `vector`; repetirlo no cambia nada; sin `CONFIRM=yes` no ejecuta nada.
- [ ] **CA-3** Con `APP_ENV=pro` y una URL externa sin TLS, la app no arranca y el error nombra la variable sin valores.
- [ ] **CA-4** Una contraseña con caracteres especiales funciona codificada en URL y, sin codificar, da un error claro sin eco de la URL.
- [ ] **CA-5** Todas las tablas de `moveeasy` (incluida `alembic_version`) tienen RLS activo y no hay privilegios para `anon`/`authenticated`; una prueba del CI falla si una migración nueva deja una tabla sin RLS.
- [ ] **CA-6** `make db-check-supabase` informa de conexión TLS, extensión, revisión y tablas sin RLS (en `moveeasy` y `public`), y falla si hay alguna en `moveeasy`.
- [ ] **CA-7** Con host inexistente, puerto cerrado, TLS fallido o contraseña incorrecta, `migrate` y `db-check` imprimen una línea clasificada y salen con 1, sin *traceback* ni secretos; `/health/ready` da 503 y el log lleva solo la clasificación.
- [ ] **CA-8** Registro, login, análisis (Gemini real), cuota y plan de cajas funcionan en `pro-supabase` y los datos se ven en el *Table Editor* de Supabase (esquema `moveeasy`).
- [ ] **CA-9** Ningún secreto aparece en logs, salida de Make ni mensajes de error (prueba automática de redacción).
- [ ] **CA-10** `make lint`, `make test` y el CI pasan sin credenciales de Supabase; `lint-imports` sigue en verde (nada de esto toca `domain` ni `application`).
- [ ] **CA-11** `docs/pruebas-manuales.md` incluye «Probar con Supabase» ejecutada de principio a fin y `.env.example` documenta las variables con placeholders.

## 10. Plan de tests derivados

| Test | Tipo | Valida |
|---|---|---|
| `test_external_database_url_requires_tls_in_pro` (require, verify-ca, verify-full ok; disable, allow, prefer y ausencia fallan) | Unitario | RN-1, CA-3 |
| `test_local_compose_hosts_are_exempt_from_tls_requirement` | Unitario | RN-1 |
| `test_dev_does_not_require_tls` | Unitario | RN-10 |
| `test_url_with_unencoded_special_characters_gives_encoding_hint_without_echo` | Unitario | RN-2, CA-4 |
| `test_percent_encoded_password_is_decoded_for_asyncpg` | Unitario | CA-4 |
| `test_configuration_errors_never_contain_the_url_or_password` | Unitario | RN-4, CA-9 |
| `test_migrations_reject_transaction_pooler_port` | Unitario | RN-3 |
| `test_connection_failure_classification` (DNS, refused, timeout, TLS, auth, other) | Unitario | RN-5 |
| `test_migrate_cli_prints_one_line_and_exits_1_without_secrets` | Integración (sin BD) | CA-7, CA-9 |
| `test_readiness_logs_only_classification` | Integración | RN-5 |
| `test_migration_0004_creates_vector_extension_idempotently` | Integración (Postgres real) | RN-6 |
| `test_every_table_in_moveeasy_has_rls_after_upgrade_head` | Integración (Postgres real) | RN-7, RN-8, CA-5 |
| `test_anon_and_authenticated_have_no_privileges_on_moveeasy` | Integración | RN-7 |
| `test_db_check_reports_tables_without_rls_in_public_without_touching_them` | Integración | RN-9, CA-6 |
| `test_compose_supabase_profile_has_no_local_postgres_and_dev_is_unchanged` | Arquitectura | CA-1, RN-10 |
| `test_makefile_migrate_supabase_requires_confirm_and_never_prints_secrets` | Arquitectura | CA-2, RN-4 |
| `test_env_example_documents_supabase_variables_with_placeholders` | Arquitectura | CA-11 |
| `test_pgvector_lives_in_extensions_schema_and_is_usable_with_qualified_names` | Integración (Postgres real) | RN-6 |
| `test_db_check_flags_moveeasy_exposed_in_postgrest_schemas` | Integración | RN-9 |
| `test_supabase_readonly_connection` (marcador `supabase`, requiere `SUPABASE_TEST_DATABASE_URL`) | Integración opcional | CA-8 |

## 11. Plan de implementación (un commit pequeño por paso)

1. Esta spec (cerrar §13).
2. Validación de la configuración de BD en `pro`: TLS, URL codificada, puerto 6543 en migraciones (+ tests unitarios).
3. Clasificación de fallos y errores controlados en `migrate` y `/health/ready` (+ tests).
4. Migración `0004`: pgvector idempotente y RLS de `alembic_version` (+ tests de integración con Postgres real, incluida la cobertura de RLS por tabla).
5. Comando `db-check` (`moveeasy.infrastructure.persistence.check`) y `migrate --check` (+ tests).
6. Compose (perfil `supabase`) y Makefile (`pro-supabase`, `migrate-supabase`, `db-check-supabase`, `down ENV=supabase`) con tests de arquitectura; `make dev` y `make pro` sin cambios.
7. `.env.example`, README y sección «Probar con Supabase» de la guía, ejecutada hasta donde se pueda sin credenciales (la parte contra Supabase real la ejecuta el autor).

## 12. Impacto en otras specs

- **05-deploy-gcp:** RN-15 y RN-16 quedan parcialmente adelantadas (TLS, pooler, RLS, pgvector); los roles `moveeasy_app` y `moveeasy_migrator` siguen siendo de la Fase B.
- **deployment RN-11:** la extensión pgvector pasa a habilitarse por migración (antes diferido).
- **03-auth §7 / CA-13:** esta spec aporta la comprobación automática de RLS que ese criterio pedía hacer a mano.

## 13. Decisiones cerradas (antes preguntas abiertas)

1. `.env.supabase` separado, solo con la BD; el compose carga `.env.pro` y luego `.env.supabase`.
2. `sslmode=require` por ahora (riesgo documentado: cifra pero no verifica el servidor); `verify-full` con el CA de Supabase, en la Fase B.
3. Esquema `moveeasy` con RLS; en `public` solo se informa. La tabla de versiones ya está en `moveeasy`.
4. Test de CI + `db-check`; sin *event trigger*.
5. Migraciones solo explícitas, con `CONFIRM=yes`.
6. pgvector en el esquema `extensions`, creado por la migración; probado en local.
7. Proyecto: BD vacía, PostgreSQL 17.11, **session pooler (5432)**. *Nota:* la cadena `db.<ref>.supabase.co:5432` que se aportó es la conexión **directa** (solo IPv6, sin ruta desde el equipo de desarrollo); hay que usar la del *session pooler* (panel *Connect*).

## 14. Historial

| Versión | Cambios |
|---|---|
| 0.1 | Borrador inicial tras el análisis del repo (Paso 0). |
| 0.2 | Decisiones de §13: `.env.pro` + `.env.supabase` en cascada, `require` sin verificación, pgvector en `extensions` sin `search_path` de conexión, `/health/ready` solo 503 genérico, comprobación de *Exposed schemas*. |
| 0.3 | Implementada: `migrate --show-target`/`--check`, `db-check`, migración `0004`, servicios `api-supabase`/`web-supabase`/`migrate-supabase` (YAML con anclas, un solo perfil cada uno), clasificación `UNREACHABLE` en lugar de `REFUSED/TIMEOUT`, `MIGRATION_VERBOSE=1` para depurar y SQLSTATE con pista (42501, 58P01). |
| 0.4 | Verificada con Supabase real (session pooler eu-west-1, PostgreSQL 17.11). `db-check` mide el TLS del lado del cliente (`pg_stat_ssl` describe el tramo pooler→BD) y lee los ajustes de `authenticator` por base de datos; en Supabase `pgrst.db_schemas` no está en la BD, así que Exposed schemas se comprueba en el panel y con el `406 PGRST106`. |
