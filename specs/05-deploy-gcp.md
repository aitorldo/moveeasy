# SPEC-05: Fase B, despliegue a Supabase y GCP

- **Estado:** Borrador v0.1
- **Depende de:** deployment (Fase A), 03 (auth), 04 (frontend y guía de pruebas manuales)
- **Cierra:** requisitos 6 (despliegue automático desde `main`) y 7 (credenciales de prueba) del TFM
- **Entregables:** workflow de despliegue, `infra/` (bootstrap y despliegue), `docs/despliegue-gcp.md`, README actualizado

## 1. Objetivo

Publicar MoveEasy en internet con el **mismo artefacto que ya se prueba en local** (`make pro`): API y frontend en Cloud Run (Madrid), PostgreSQL con pgvector en Supabase, secretos en Secret Manager y despliegue automático a cada merge en `main`, sin claves de larga duración y con rollback inmediato.

Principio rector: **un artefacto, dos destinos**. Lo que cambia entre `make pro` y la nube son variables de entorno y secretos, nunca el código ni la imagen.

## 2. Alcance

**Incluye:** proyecto GCP y recursos base, Artifact Registry, Cloud Run (API y web), Cloud Run Job de migraciones, Secret Manager, Workload Identity Federation, proyecto Supabase y roles de BD, workflow de GitHub Actions, smoke tests post-despliegue, rollback, control de costes, alertas básicas, usuario demo para evaluadores, runbook y README.

**Excluye:** dominio propio (se usan las URLs que asigna Cloud Run), staging (decisión ya tomada), Terraform completo, balanceador con WAF/Cloud Armor, VPC privada hacia Supabase, RAG y pgvector en uso (siguen diferidos a su spec; solo se habilita la extensión si su migración existe), alta disponibilidad multirregión.

## 3. Puerta de entrada (no se despliega hasta que se cumpla)

| # | Condición | Cómo se comprueba |
|---|---|---|
| G-1 | Spec 04 implementada con CA-1 a CA-18 verificados | Resumen de la rama del frontend |
| G-2 | `docs/pruebas-manuales.md` ejecutada completa en dev **y** en pro con Gemini real, sin hallazgos de gravedad alta abiertos | Tabla de hallazgos y registro de resultados |
| G-3 | Spec 03b (controles de coste) implementada y fusionada | PR de la spec 03b |
| G-4 | Valor de `TRUSTED_PROXY_HOPS` con Next.js delante determinado en local | Documentado en spec 04 o README |
| G-5 | Decisión del proxy `/api/*` (handler en runtime o `build-arg`) cerrada en la spec 04 | Spec 04 §8 |
| G-6 | Proyecto GCP **personal** con facturación y alerta de presupuesto creada | Consola de GCP |
| G-7 | Cuenta de Supabase creada y región elegida | Panel de Supabase |

## 4. Arquitectura de despliegue

| Componente | Servicio | Notas |
|---|---|---|
| Frontend | Cloud Run, servicio web (público) | Next.js standalone, proxy `/api/*` hacia la API |
| API | Cloud Run, servicio de la API (público, protegida por la propia app) | FastAPI; autenticación, cuota y rate limiting en la aplicación |
| Migraciones | Cloud Run Job de migración | Misma imagen que la API; ejecuta `alembic upgrade head` |
| Administración | Cloud Run Job `moveeasy-admin` | Misma imagen que la API; ejecuta el CLI de gestión (`set-quota`, y el alta del usuario demo) |
| Imágenes | Artifact Registry (Madrid) | Etiquetadas por SHA; despliegue por *digest* |
| Secretos | Secret Manager | `DATABASE_URL`, `MIGRATION_DATABASE_URL`, `GEMINI_API_KEY`, `JWT_SECRET` |
| Base de datos | Supabase PostgreSQL (UE) | Esquema `moveeasy`, RLS activo, extensión pgvector disponible |
| IA | Gemini vía Google AI Studio (API key) | La clave se restringe y se limita su cuota |
| Identidad CI | Workload Identity Federation | Sin claves JSON de service account |
| Observabilidad | Cloud Logging (JSON), alertas y *uptime checks* | Eventos de seguridad de la spec 03 RN-12 |

Región de GCP: una región de Europa. Región de Supabase: la UE más cercana disponible; se mide la latencia API a BD tras el primer despliegue.

## 5. Decisiones de diseño

| Tema | Decisión | Motivo |
|---|---|---|
| Aprovisionamiento | Script idempotente `infra/bootstrap-gcp.sh` (`gcloud`) y runbook; sin Terraform | Decisión previa de evitar infraestructura compleja |
| Una sola vía de despliegue | `infra/deploy.sh` lo usan el workflow y `make deploy` | Paridad entre CI y manual |
| Orden de despliegue | Construir, escanear, publicar, migrar, desplegar sin tráfico, *smoke test*, repartir tráfico | Un fallo nunca llega a usuarios |
| Migraciones | Cloud Run Job con el secreto en GCP, ejecutado desde el workflow | La URL con permisos de DDL no sale de GCP |
| Compatibilidad de migraciones | Patrón *expand/contract*: cada migración debe funcionar con la revisión anterior | Las migraciones corren antes de que la nueva revisión reciba tráfico |
| Tráfico | Revisión nueva con `--no-traffic` y etiqueta; solo se promociona si pasa el smoke | Rollback implícito |
| API pública | Sin restricción de invocador; la protección es de aplicación (auth, cuota, rate limit) | Evita colisión de cabeceras `Authorization` y complejidad de red; riesgo aceptado, ver 11 |
| Mínimo de instancias | `min-instances=0` normal; `1` durante la ventana de evaluación | Coste frente a arranque en frío |
| Máximo de instancias | Bajo (API y web), configurable | El rate limiting es en memoria por instancia; acota coste |
| Despliegue por digest | La revisión referencia `imagen@sha256:...` | Inmutabilidad |

### Decisiones a confirmar (DC)

- **DC-1 Abuso de coste con registro abierto (resuelta).** Registro abierto, cuota por defecto pequeña, tope global diario y overrides por `user_id` para las cuentas de confianza (la del autor y la del TFM), con modo de emergencia que pone por defecto y tope a 0. Detalle en la spec 03b.
- **DC-2 Usuario demo para evaluadores.** El requisito pide credenciales de prueba en el README, y la spec 03 prohíbe usuarios demo en pro. Recomendado: usuario demo **creado a mano** mediante un Job explícito (`seed-demo-prod`) con una contraseña propia de ese usuario, sin privilegios especiales y sujeto a la misma cuota. Se acepta que la contraseña sea pública.
- **DC-3 Proxy del frontend.** Según lo decidido en la spec 04: si es *handler* en runtime, la imagen web es portable; si es `build-arg`, la imagen web se reconstruye con la URL de la API y se despliega **después** de la API.
- **DC-4 Región de Supabase.** Recomendado la UE más cercana a Madrid con soporte de pooler; verificar en el panel.

## 6. Reglas de negocio y técnicas

1. **RN-1 Sin claves de larga duración:** el CI se autentica con Workload Identity Federation. Prohibido subir o guardar claves JSON de service account.
2. **RN-2 Confianza acotada:** el proveedor de identidad solo acepta tokens del repositorio exacto y de la rama `main` (condición de atributos sobre `repository` y `ref`).
3. **RN-3 Mínimo privilegio:** tres identidades distintas: (a) *deployer* del CI, (b) cuenta de ejecución de la API y del Job, (c) cuenta de ejecución de la web. La de la web **no** accede a ningún secreto. La de la API accede solo a sus secretos. Ninguna tiene roles de propietario o editor.
4. **RN-4 Secretos en Secret Manager:** se montan como variables de entorno desde Secret Manager con versión explícita. Ninguno aparece en el repositorio, en la imagen, en logs ni en variables de Actions en texto plano.
5. **RN-5 Disparo del despliegue:** solo en `push` a `main` y solo si lint, tests, build y escaneos pasan, en el **mismo workflow** (`needs`), con `environment: production`. No se usa `workflow_run` ni `pull_request_target`. Los PR desde forks nunca acceden a credenciales.
6. **RN-6 Acciones fijadas:** todas las *actions* de terceros se fijan por SHA. `permissions` por defecto `contents: read`; `id-token: write` solo en el job de despliegue.
7. **RN-7 Concurrencia:** grupo `deploy-production` con `cancel-in-progress: false` para no interrumpir un despliegue a medias.
8. **RN-8 Inmutabilidad:** se construye una vez por commit; la misma imagen que pasó los tests y Trivy es la que se despliega, por digest.
9. **RN-9 Escaneo previo a publicar:** Trivy (misma política que en CI) sobre API y web antes del push a Artifact Registry.
10. **RN-10 Migraciones primero y compatibles:** el Job se ejecuta antes del despliegue. Si falla, el flujo se detiene y el tráfico sigue en la revisión anterior. No hay *downgrade* automático.
11. **RN-11 Smoke test no destructivo** contra la URL etiquetada de la revisión nueva (ver 7). Si falla, la revisión no recibe tráfico.
12. **RN-12 Rollback:** documentado y probado una vez: devolver el 100 % del tráfico a la revisión anterior con un comando.
13. **RN-13 Configuración de pro validada:** en pro, `ALLOWED_ORIGINS` solo admite `https://` salvo `localhost`; las cookies de sesión son `Secure`; el arranque falla si no se cumple.
14. **RN-14 HSTS:** el frontend envía `Strict-Transport-Security` en pro.
15. **RN-15 BD con rol propio:** la aplicación no se conecta como superusuario. Roles separados: `moveeasy_app` (solo DML sobre el esquema `moveeasy`) y `moveeasy_migrator` (propietario del esquema, DDL). El esquema `moveeasy` no se expone en la API REST de Supabase y las tablas tienen RLS activo sin políticas.
16. **RN-16 Conexión a la BD:** TLS obligatorio. En runtime se usa el pooler en modo transacción con caché de sentencias preparadas desactivada. Las migraciones usan una conexión apta para DDL (conexión directa o *pooler* en modo sesión, según el soporte de IPv4/IPv6 que ofrezca el plan; **verificar en el panel de Supabase** porque el runner de GitHub y Cloud Run salen por IPv4).
17. **RN-17 Control de costes:** alerta de presupuesto en GCP con umbrales (por ejemplo 50 %, 90 %, 100 %), `max-instances` bajo, política de limpieza en Artifact Registry (conservar las últimas N imágenes), clave de Gemini restringida a la API necesaria y con cuota limitada.
18. **RN-18 Interruptor de emergencia:** documentado un comando que pone `ANALYSIS_DAILY_QUOTA_PER_USER=0` y `ANALYSIS_GLOBAL_DAILY_CAP=0` (solo podrán analizar los usuarios con override) en la revisión activa para frenar el gasto sin redeploy de código.
19. **RN-19 Proyecto personal:** los recursos viven en un proyecto de GCP y una cuenta de facturación propios del TFM, separados de cualquier entorno profesional.
20. **RN-20 Repositorio público seguro:** *secret scanning* y *push protection* activados, Dependabot activo (pip, npm, docker, github-actions), protección de `main` con los checks obligatorios.

## 7. Pipeline de despliegue (`main`)

1. **Checks** (existentes): lint, mypy, import-linter, tests con Postgres, job `web`, `pip-audit`, `npm audit`.
2. **Build** de las imágenes API y web etiquetadas con el SHA.
3. **Trivy** sobre ambas imágenes (bloquea en CRITICAL y HIGH con `--ignore-unfixed`).
4. **Autenticación** en GCP mediante WIF (RN-1, RN-2).
5. **Push** a Artifact Registry y obtención de los *digests*.
6. **Migraciones:** actualizar y ejecutar el Job con el digest nuevo; esperar a que termine con éxito.
7. **Despliegue de la API** con `--no-traffic` y etiqueta; **despliegue de la web** con `--no-traffic` y etiqueta (si el proxy es de build, usando la URL definitiva de la API).
8. **Smoke tests** (no destructivos) sobre las URLs etiquetadas:
   - API: `/health/live` y `/health/ready` devuelven 200; `/docs` y `/openapi.json` devuelven 404; endpoint protegido sin token devuelve 401; cabeceras de seguridad presentes.
   - Web: `/` devuelve 200 con cabeceras de seguridad y CSP; `/diagnostics` devuelve 404.
   - A través de la web: `GET /api/v1/users/me` sin token devuelve 401 (demuestra que el proxy alcanza la API con la autenticación activa).
   - Opcional: login con el usuario demo y `GET /users/me` (solo lectura).
9. **Promoción de tráfico:** 100 % a la revisión nueva, primero API y luego web.
10. **Verificación final** repitiendo los puntos clave sobre las URLs públicas. Si falla, rollback automático a la revisión anterior.
11. **Resumen** en el *job summary*: commit, digests, revisiones y URLs.

## 8. Identidades, secretos y permisos

| Identidad | Para qué | Permisos (mínimos) |
|---|---|---|
| `deployer` (CI vía WIF) | Publicar imágenes y desplegar | Escritura en el repositorio de Artifact Registry; desplegar y actualizar los servicios y el Job; usar (`serviceAccountUser`) las cuentas de ejecución; ejecutar el Job |
| `api-runtime` | Ejecutar API y Job | Lector de los secretos concretos (`DATABASE_URL`, `GEMINI_API_KEY`, `JWT_SECRET`; `MIGRATION_DATABASE_URL` solo el Job) |
| `web-runtime` | Ejecutar la web | Ninguno sobre secretos |

| Secreto | Consumidor |
|---|---|
| `DATABASE_URL` (rol `moveeasy_app`, pooler de transacción) | API |
| `MIGRATION_DATABASE_URL` (rol `moveeasy_migrator`) | Job de migraciones |
| `GEMINI_API_KEY` | API |
| `JWT_SECRET` | API |

Variables no secretas de la API: `APP_ENV=pro`, `ALLOWED_ORIGINS` (URL pública de la web), `TRUSTED_PROXY_HOPS` (valor de G-4 confirmado en nube), `REFRESH_COOKIE_PATH=/api/v1/auth`, límites de tasa, `ANALYSIS_DAILY_QUOTA_PER_USER` y `ANALYSIS_GLOBAL_DAILY_CAP` (ambas obligatorias, spec 03b).

## 9. Casos límite

| Caso | Comportamiento esperado |
|---|---|
| Primer despliegue (no existe revisión anterior) | Se despliega con tráfico tras pasar el smoke; sin rollback posible, se documenta |
| La migración falla | El flujo se detiene; tráfico intacto; el Job deja el error visible |
| Migración incompatible con la revisión anterior | Prohibido por RN-10; revisión de PR lo comprueba |
| Smoke test falla | La revisión nueva no recibe tráfico; el workflow termina en error |
| Dos merges seguidos a `main` | El segundo espera al primero (RN-7) |
| La URL de la API cambia (si el proxy es de build) | La web se reconstruye y redespliega; el orden API, luego web lo garantiza |
| Proyecto de Supabase pausado por inactividad (plan gratuito) | `/health/ready` devuelve 503; runbook para reactivarlo; comprobar antes de la evaluación |
| Rotación de `JWT_SECRET` | Invalida todas las sesiones; procedimiento documentado |
| Cuenta de facturación sin crédito o API deshabilitada | Alerta y runbook de recuperación |
| `TRUSTED_PROXY_HOPS` incorrecto en nube | Todos los usuarios comparten IP o se puede suplantar; el criterio CA-8 lo detecta |
| Arranque en frío durante una subida de imagen | El timeout de la solicitud supera el del análisis; la primera petición puede tardar más |
| Clave de Gemini revocada o sin cuota | La API devuelve el error por código del proveedor; las alertas lo reflejan |

## 10. Configuración de recursos (valores iniciales, ajustables)

| Servicio | CPU | Memoria | Concurrencia | Timeout | Instancias |
|---|---|---|---|---|---|
| API | 1 | 1 GiB | baja (procesa imágenes) | Mayor que el timeout del proveedor de visión | máx. 2-3, mín. 0 (1 en evaluación) |
| Web | 1 | 512 MiB | por defecto | por defecto | máx. 2, mín. 0 (1 en evaluación) |
| Job de migraciones | 1 | 512 MiB | n/a | Corto | n/a |

## 11. Seguridad (OWASP Top 10)

| Riesgo | Mitigación |
|---|---|
| A01 Control de acceso | Autenticación en la aplicación, DB con roles mínimos, esquema no expuesto y RLS |
| A02 Fallos criptográficos | HTTPS gestionado por Cloud Run, HSTS, TLS a la BD, secretos en Secret Manager |
| A04 Diseño inseguro | Despliegue sin tráfico y promoción tras smoke, *expand/contract*, tope de coste |
| A05 Misconfiguration | Validación de configuración en pro (RN-13), CSP y cabeceras, `/docs` y `/diagnostics` ausentes |
| A06 Componentes vulnerables | Trivy, `pip-audit`, `npm audit`, Dependabot |
| A07 Fallos de autenticación | Rate limiting, cuota, refresh estricto, mensajes genéricos |
| A08 Integridad | WIF acotado a repo y rama, acciones por SHA, despliegue por digest, sin `workflow_run` |
| A09 Logging y monitorización | Logs JSON, alertas sobre 5xx, reutilización de refresh y picos de 401/429 |
| A10 SSRF | El proxy del frontend usa una URL base fija y no acepta destinos del cliente |

**Riesgos aceptados y documentados:**
- **API accesible sin pasar por el frontend:** está protegida por autenticación, cuota y rate limiting de aplicación, no por red.
- **Rate limiting en memoria por instancia:** el límite efectivo crece con las instancias; por eso `max-instances` es bajo.
- **BD de Supabase accesible desde internet** (credenciales y TLS), sin restricción por IP porque la salida de Cloud Run no tiene IP fija.
- **Sin staging:** la primera validación en infraestructura real es producción, mitigada por el despliegue sin tráfico y el smoke test.
- **Copias de seguridad:** dependen del plan de Supabase; se documenta un procedimiento manual de volcado.
- **Contraseña del usuario demo pública** (DC-2), acotada por la cuota.
- **Sin dominio propio:** las URLs que asigna Cloud Run no son reconocibles; aceptable para un TFM.

## 12. Criterios de aceptación

- [ ] **CA-1** Todas las condiciones de la sección 3 se cumplen antes del primer despliegue.
- [ ] **CA-2** `infra/bootstrap-gcp.sh` crea los recursos base desde cero y se puede volver a ejecutar sin errores ni duplicados.
- [ ] **CA-3** Un merge a `main` con checks en verde despliega API y web y la web carga en su URL pública.
- [ ] **CA-4** Un PR, o un push a otra rama, nunca despliega ni accede a credenciales de GCP.
- [ ] **CA-5** No existe ninguna clave JSON de service account en el repo, en Actions ni en GCP (comprobado).
- [ ] **CA-6** Un smoke test fallido deja la revisión sin tráfico y el servicio sigue sirviendo la anterior (probado provocando un fallo).
- [ ] **CA-7** El rollback manual devuelve el tráfico a la revisión previa en menos de 2 minutos (probado una vez).
- [ ] **CA-8** Dos usuarios desde redes distintas no comparten límite de tasa por IP, y repetidos fallos de login desde una IP no bloquean a la otra.
- [ ] **CA-9** En nube: `/docs`, `/openapi.json` y `/diagnostics` devuelven 404; hay cabeceras de seguridad, CSP y HSTS; la cookie de refresh es `HttpOnly`, `Secure`, `SameSite=Lax` con el `Path` esperado.
- [ ] **CA-10** El flujo registro, login, análisis con Gemini real, packing, cuota y logout funciona en la URL pública.
- [ ] **CA-11** La aplicación se conecta con el rol `moveeasy_app` (no superusuario); las tablas están en el esquema `moveeasy`, con RLS activo, y no son accesibles por la API REST de Supabase (comprobación manual documentada).
- [ ] **CA-12** Las migraciones se aplican desde el Job y una migración que falla detiene el despliegue.
- [ ] **CA-13** El interruptor de emergencia (RN-18) corta el análisis sin redeploy de código (probado).
- [ ] **CA-14** Existen la alerta de presupuesto, las alertas de errores y un *uptime check*; la clave de Gemini está restringida.
- [ ] **CA-15** Los casos de `docs/pruebas-manuales.md` marcados `[prod]` se ejecutan en la URL pública sin hallazgos de gravedad alta. Incluyen los bloques O (inventario), P (plan de cajas) y Q (control de acceso) de la spec 06, además del smoke test que comprueba el `401` de las rutas nuevas.
- [ ] **CA-16** Con una BD de Supabase en pausa, `/health/ready` da 503 y el runbook explica cómo recuperarla.
- [ ] **CA-17** El README incluye URL pública, credenciales del usuario demo, arquitectura de despliegue y riesgos aceptados.
- [ ] **CA-18** `docs/despliegue-gcp.md` permite a otra persona reproducir el despliegue desde cero.

## 13. Plan de tests derivados

| Test | Tipo | Valida |
|---|---|---|
| `test_deploy_job_runs_only_on_push_to_main` | Arquitectura (lee el YAML) | RN-5, CA-4 |
| `test_workflows_pin_third_party_actions_by_sha` | Arquitectura | RN-6 |
| `test_workflows_do_not_use_workflow_run_or_pull_request_target` | Arquitectura | RN-5 |
| `test_deploy_job_needs_all_check_jobs` | Arquitectura | RN-5 |
| `test_id_token_permission_only_in_deploy_job` | Arquitectura | RN-6 |
| `test_repo_has_no_service_account_key_files` | Arquitectura | RN-1, CA-5 |
| `test_pro_settings_reject_non_https_origins_except_localhost` | Unitario | RN-13 |
| `test_pro_cookies_are_secure` | Integración | RN-13, CA-9 |
| `test_web_sends_hsts_in_pro` | Componente o e2e | RN-14 |
| `test_deploy_script_fails_if_smoke_fails` (con comandos simulados) | Script | RN-11, CA-6 |
| `test_bootstrap_script_is_idempotent` (modo `--dry-run`) | Script | CA-2 |
| `actionlint` sobre los workflows | CI | RN-5, RN-6 |
| Smoke post-despliegue (sección 7, paso 8) | CI en nube | RN-11, CA-9 |
| Casos `[prod]` de la guía manual | Manual | CA-10, CA-15 |

## 14. Plan de implementación (un commit pequeño por paso)

1. Implementar la spec 03b (controles de coste) y resolver DC-2 (usuario demo en pro) con el Job `moveeasy-admin`. Crear las cuentas de confianza **antes de publicar la URL**.
2. Validaciones de pro en la configuración (`ALLOWED_ORIGINS` https, cookies `Secure`) y HSTS en la web, con tests.
3. `infra/bootstrap-gcp.sh` idempotente: APIs, Artifact Registry, cuentas de servicio, WIF, secretos vacíos, Job de migraciones, alertas, política de limpieza.
4. Preparación manual de Supabase: proyecto, roles `moveeasy_app` y `moveeasy_migrator`, esquema `moveeasy` no expuesto, RLS, extensión pgvector si procede; volcar las cadenas de conexión a Secret Manager.
5. `infra/deploy.sh` (build por digest, migración, despliegue sin tráfico, smoke, promoción, rollback) y `make deploy` apuntando a él.
6. Job de despliegue en el workflow con `environment: production`, WIF y concurrencia, más los tests de arquitectura del workflow.
7. Primer despliegue manual guiado con `make deploy`, ajustando `TRUSTED_PROXY_HOPS` y comprobando CA-8.
8. Activar el despliegue automático desde `main` y probar los casos de fallo (smoke roto, migración rota) y el rollback.
9. Alertas, *uptime checks*, restricción y cuota de la clave de Gemini, interruptor de emergencia probado.
10. Ejecutar los casos `[prod]` de la guía manual y registrar resultados.
11. `docs/despliegue-gcp.md` (bootstrap, secretos, despliegue, rollback, interruptor de emergencia, modo evaluación con `min-instances=1`, reactivar Supabase, copia de seguridad, desmontaje) y README.

## 15. Preguntas abiertas

1. ¿Qué plan de Supabase se usará y qué ofrece de IPv4/IPv6 y copias de seguridad? Determina la conexión de migraciones (RN-16).
2. ¿Se mantiene `min-instances=0` salvo en la ventana de evaluación? Afecta a la experiencia en la defensa.
3. ¿El Job de usuario demo (DC-2) se ejecuta una sola vez a mano o se integra en el despliegue de forma idempotente?
