# Revisión de la fase 1 del despliegue (spec 05b)

> **Estado: decisiones tomadas (spec 05b v0.2).** El cuerpo de este documento es el análisis original; cada hallazgo [A] tiene su resolución en la tabla siguiente y en la spec (D-13 a D-24). Los ajustes [B] están aplicados en la spec y en `docs/despliegue-gcp.md`.

| Hallazgo | Decisión | Spec |
|---|---|---|
| 1. IP del cliente | **Opción C**: limitación documentada; la opción A queda como mejora opcional. CA-15 pasa a «limitación documentada». **El bloqueo de login no es por cuenta** (ver §4.3 bis). | D-13, RN-07, CA-15 |
| 2. Memoria | API a 2 GiB y concurrencia 4; `MAX_IMAGE_PIXELS` no se toca | D-14, RN-16 |
| 3. Pool | `DB_POOL_SIZE=2`, `DB_MAX_OVERFLOW=1`, `max-instances=2` | D-15, RN-06 |
| 4. SA | `sa-moveeasy-web` sin roles; `serviceAccountUser` de deploy sobre ella | D-02, D-16, CA-02 |
| 5. Presupuesto | `BUDGET_ALLOW_SYNTHETIC=true` con aviso en la UI y en el README | D-17, CA-23 |
| 6. HTTPS y HSTS | **Implementado** con tests: validación de orígenes al arrancar en pro y `Strict-Transport-Security` en la web de producción | D-18, RN-13, RN-14, CA-20, CA-21 |
| 7. Cookie | `SameSite=Lax`; 05b y CA-11 corregidas | D-19, CA-11 |
| 8. Roles de BD | Aplazados; documentado que RLS no protege con el usuario del pooler | D-20, R-13 |

> Solo lectura del repo y mediciones locales. No se ha ejecutado ningún comando `gcloud` ni se ha tocado GCP, Supabase ni la configuración de GitHub.
>
> **Leyenda:** **[A]** = necesita tu aprobación (decisión, riesgo o cambio de comportamiento). **[B]** = ajuste mecánico (nombres, orden, texto) que aplicaré sin más.
>
> Inventario de variables: [despliegue-gcp.md](despliegue-gcp.md).

## 1. Resumen

| # | Hallazgo | Tipo | Gravedad |
|---|---|---|---|
| 1 | La IP del cliente que verá el rate limiter en Cloud Run no es la que asume la configuración local, y con la API pública cualquiera puede falsearla llamando directo a la API | [A] | **Alta** |
| 2 | Una foto de 40 Mpx (el máximo aceptado) lleva la API a ~870 MiB: dos a la vez superan 1 GiB | [A] | Media |
| 3 | El pool real es 3+2 = 5 por instancia (la 05b supone 4). El presupuesto de 15 conexiones se rompe en el solape de un rollout | [A] | Media |
| 4 | Dos servicios con la misma SA de runtime (05b CA-02) contradice el mínimo privilegio de la 05 (la web no debe leer secretos) | [A] | Media |
| 5 | El tarifario y los municipios del repo son ficticios: en pro el presupuesto queda no disponible | [A] | Media |
| 6 | La 05b descarta, sin decirlo, RN-13 (orígenes `https` obligatorios) y RN-14 (HSTS) de la 05; el código no implementa ninguna de las dos | [A] | Media |
| 7 | La 05b fija la cookie de refresh en `SameSite=Strict`; la spec 03, la 05 y el código usan `Lax` | [A] | Baja |
| 8 | Roles de BD (`moveeasy_app`/`moveeasy_migrator`) aplazados: la app se conectará con el usuario del pooler | [A] | Media (aceptada por ti) |
| 9 | Varias discrepancias de nombres, orden y texto | [B] | — |

## 2. Reconciliación 05b ↔ 05 ↔ repo

La 05b dice que, ante contradicción, gana ella y se marca [A].

| ID | 05 (existente) | 05b | Repo | Tipo | Propuesta |
|---|---|---|---|---|---|
| C-01 | RN-3: tres identidades; la de la web **sin acceso a secretos** | D-02 y CA-02: una `sa-moveeasy-runtime` para ambos servicios | — | **[A]** | Crear `sa-moveeasy-web` sin roles. La web no usa ningún secreto (inventario §2). Reformular CA-02: «cada servicio corre con su SA dedicada; ninguno con la SA por defecto de Compute». |
| C-02 | DC-3 / spec 04 §8: proxy como handler en runtime o `build-arg` | D-08, RN-03, CL-08: la URL de la API entra como `build-arg`; la web se construye después de la API | `API_INTERNAL_URL` es una variable de **ejecución** (`frontend/src/lib/proxy/handler.ts`); el Dockerfile no tiene `ARG` para ella | [B] | La imagen web es independiente de la API: se construye en paralelo, y `API_INTERNAL_URL` se pasa con `--set-env-vars`. El orden API → web se mantiene por el smoke. CL-08 pasa a: «la web sin `API_INTERNAL_URL` falla el smoke» (el proxy apunta a `localhost` y responde 503). |
| C-03 | CA-9: cookie `SameSite=Lax` | D-08 y CA-11: `SameSite=Strict` | `cookies.py`: `samesite="lax"` (spec 03 RN-13) | **[A]** | Mantener `Lax`. Cambiarlo a `Strict` toca la spec 03 y código de auth sin necesidad (el proxy ya es mismo origen). Reformular CA-11. |
| C-04 | RN-13: en pro `ALLOWED_ORIGINS` solo `https://` (salvo localhost), arranque falla si no; RN-14: HSTS en el frontend | no los incluye (se perdieron al reescribir) | `_valid_origins` acepta `http://` en pro; `SECURITY_HEADERS` no incluye `Strict-Transport-Security` | **[A]** | Recuperarlos: validador en `Settings` y cabecera HSTS, con sus tests (el plan de la 05 §13 ya los lista). Son cambios de código pequeños; los incluiría en la fase 2. |
| C-05 | RN-15: roles `moveeasy_app` (DML) y `moveeasy_migrator` (DDL), esquema no expuesto, RLS | §1 «Fuera»: endurecimiento de roles y RLS **aplazado por decisión tuya** | Migración `0004_pgvector_rls` ya activa RLS sin políticas en todo el esquema `moveeasy` | **[A]** | Dejar constancia como **riesgo aceptado**: la app se conecta con el usuario del pooler (`postgres.<ref>`), que es privilegiado. RLS ya está activo; lo que falta son los dos roles. Reabrir tras el TFM. |
| C-06 | RN-16: pooler en modo transacción en runtime; sesión/directa para migrar | D-05: session pooler para ambos | Código compatible con ambos (`statement_cache_size=0`); 05a y 07a decidieron session pooler; `MigrationSettings` rechaza el puerto 6543 | [B] | Gana 05b/05a/07a: session pooler (5432) en runtime y migraciones. |
| C-07 | Job `moveeasy-admin` (set-quota, usuario demo `seed-demo-prod`, DC-2) | Solo `moveeasy-migrate`; las cuentas se crean **desde local** con la 03c (RN-10) | Existen `create-user-supabase` e `ingest-supabase` como perfiles de compose | [B] | Solo `moveeasy-migrate` en la nube. `set-quota` sobre Supabase se haría desde local. La 05b no cubre la **cuenta demo para evaluadores** que sí exige el requisito 7 del TFM (CA-19 la menciona): hay que decidir si es una cuenta creada a mano y publicada en el README. |
| C-08 | RN-18 y CA-13: interruptor de emergencia (`ANALYSIS_DAILY_QUOTA_PER_USER=0` y `ANALYSIS_GLOBAL_DAILY_CAP=0`) | no aparece | El código admite `0` (modo emergencia) | [B] | Añadirlo al runbook (`gcloud run services update … --update-env-vars`). |
| C-09 | RN-8 y RN-9: imagen única por commit, desplegada por **digest**, con Trivy antes del push | D-11: tag por SHA, nunca `latest`; no menciona digest ni Trivy en el deploy | El CI ya ejecuta Trivy sobre imágenes de la API y la web | [B] | Desplegar por `imagen@sha256:…` (el digest que devuelve el push). Trivy sigue en el CI; el deploy reconstruye con caché de capas, así que la imagen desplegada comparte Dockerfile y commit con la escaneada, no es el mismo artefacto. Lo documento. |
| C-10 | RN-5/RN-7: `environment: production`, concurrencia `deploy-production` sin cancelar | solo «tras CI verde» y D-12 | — | [B] | Añadir ambos al workflow. |
| C-11 | §7 paso 8: web → `GET /api/v1/users/me` sin token = 401; `/diagnostics` 404 en la web | RN-04: web `/api/health/live` vía rewrite = 200; API `/diagnostics` 404 | La API sirve `/health/live` y `/health/ready` (no existe `/api/health/live`). `/diagnostics` y `/health/*` son rutas **del frontend** y en la imagen de producción devuelven 404 (`web_smoke.sh`) | [B] | Smoke web: `/` 200, `/login` 200, `/diagnostics` 404, `/api/v1/users/me` 401 (prueba que el proxy llega a la API con auth activa), cabeceras y CSP. Smoke API: `/health/live` 200, `/health/ready` 200, `/docs` y `/openapi.json` 404, endpoint privado sin token 401. |
| C-12 | — | §5 y RN-03 omiten variables | `ASSISTANT_GLOBAL_DAILY_CAP` es obligatoria en pro (la API no arranca sin ella) | [B] | Añadida al inventario como obligatoria. |
| C-13 | — | Lista `captcha-secret` como secreto necesario | Solo se necesita con `CAPTCHA_PROVIDER=turnstile`; con registro cerrado no se lee | [B] | Secreto opcional, creado al abrir el registro. Nombre alineado: `captcha-secret-key`. |
| C-14 | RN-11: smoke «si falla, rollback automático tras verificación final» | RN-03: smoke antes de promover; no hay verificación posterior | — | [B] | Mantener la 05b (promoción solo tras smoke) y añadir una comprobación final ligera tras promover, con `rollback.sh` si falla. |
| C-15 | Riesgo aceptado: rate limiting en memoria por instancia (el límite efectivo crece con las instancias) | no lo menciona | `limits.py` usa almacenamiento en memoria | [B] | Documentarlo como riesgo aceptado, acotado por `max-instances`. |
| C-16 | §3 G-1 a G-7 (puerta de entrada) | sustituidas por los pasos manuales de §10 | — | [B] | Mantener G-2 (guía manual completa) y G-3 (03b ya implementada) como condiciones. |
| C-17 | `make deploy` / `infra/bootstrap-gcp.sh` / `infra/deploy.sh` | `scripts/gcp/{first-deploy,smoke,rollback}.sh` y `make gcp-deploy` | `make deploy` existe y falla a propósito; `test_makefile.py:557` lo exige | [B] | Gana la 05b. `make deploy` se queda como está (el test sigue válido); `gcp-deploy` es nuevo. |
| C-18 | `infra/` y runbook | `docs/despliegue-gcp.md` | — | [B] | Sin `infra/`; todo en `scripts/gcp/`. |
| C-19 | D-12 de la 05b: «el CI ya tarda ~40 min» | — | Los ~40 min eran el E2E local; el CI no ejecuta Playwright (ver `ci/acelerar-pipeline`) | [B] | Corregir el texto de D-12; la decisión de no repetir E2E se mantiene. |

## 3. Presupuesto de conexiones (RN-06)

**Valores reales:** `DB_POOL_SIZE=3` y `DB_MAX_OVERFLOW=2` (`settings.py`, spec 07a D13), es decir **5 por instancia**, no 4. La 05b supone 2 × 4 = 8.

| Escenario | Cálculo | Conexiones | ¿≤ 15? |
|---|---|---|---|
| Régimen normal, `max-instances=2` | 2 × 5 + 3 de reserva | 13 | Sí |
| Solape de rollout: revisión anterior (2 instancias) + nueva (2 instancias) | 4 × 5 + 3 | 23 | **No** |
| Solape realista de bajo tráfico (1 + 1) | 2 × 5 + 3 | 13 | Sí |

El solape es el caso que la propia RN-06 pide cubrir («incluso con la revisión nueva solapada durante el rollout»). Con 5 por instancia, el pico teórico lo supera.

**Dos matices:**
- La sonda de salud (`readiness.py`) abre su propia conexión puntual y las migraciones usan 1; están dentro de la «reserva de 3».
- El pool abre conexiones bajo demanda y el chat no retiene conexión durante el streaming (07a RN-22), por lo que el pico real es menor que el teórico.

**Propuesta [A]:** `DB_POOL_SIZE=2`, `DB_MAX_OVERFLOW=1` (3 por instancia) en pro, como variables de entorno; sin cambio de código.

| Escenario | Cálculo | Conexiones |
|---|---|---|
| Solape en el peor caso (4 instancias) | 4 × 3 + 3 | 15 |
| Régimen normal (2 instancias) | 2 × 3 + 3 | 9 |

Cumple RN-06 hasta en el peor caso, con margen cero. Si prefieres margen, `max-instances=2` con `--concurrency` bajo ya limita la demanda real, o se baja a `DB_MAX_OVERFLOW=0` (2 por instancia; peor caso 11). CA-17 (≤ 10 conexiones tras un despliegue) se mide en estado estable, con 1–2 instancias activas.

## 4. IP del cliente y flags de proxy (RN-07)

### 4.1 Cómo la obtiene hoy el rate limiter

1. **API** (`interfaces/api/client_ip.py`, `limits.py`): con `TRUSTED_PROXY_HOPS = N` toma la entrada N-ésima **empezando por la derecha** de `X-Forwarded-For`. Con N=0 ignora la cabecera y usa la IP del socket. Si hay menos de N entradas, vuelve a la IP del socket. Sin esa lógica un cliente no podría falsear la IP.
2. **Frontend** (`server-hooks/client-ip.cjs` + `lib/proxy/proxy.ts`): el hook copia `req.socket.remoteAddress` a `x-real-client-ip`, descartando el del cliente. El proxy reconstruye `X-Forwarded-For` como: las últimas `WEB_TRUSTED_PROXY_HOPS` entradas del XFF entrante + la IP del socket.
3. **Local** (compose): navegador → web (socket = navegador) → API. XFF llega con 1 entrada (la del navegador) y `TRUSTED_PROXY_HOPS=1`. Por eso 1 es correcto **en local**.

### 4.2 Qué cambia en Cloud Run (hipótesis, sin verificar)

La cadena es **navegador → GFE → `moveeasy-web` → GFE → `moveeasy-api`**: la web llama a la API por su URL pública `*.run.app`, así que el tráfico pasa por el Google Front End dos veces.

- `moveeasy-web` ve como socket una IP interna de Google, **no el navegador**. Su XFF entrante lo escribe el GFE (la IP real debería ir como última entrada).
- Por tanto `WEB_TRUSTED_PROXY_HOPS` debe ser **1** en la web (hoy 0 por defecto): si se queda en 0, la IP del navegador se pierde y todos los usuarios comparten la misma.
- La API recibe `XFF = <cliente>, <IP interna GFE vista por la web>, <IP de salida de la web>`, es decir, el cliente queda **tercero por la derecha**: `TRUSTED_PROXY_HOPS=3`, no 1.

Son valores plausibles, pero dependen de cómo escribe el GFE el XFF. Para eso existe CA-15: se calibran enviando una cabecera falsa y comprobando qué IP ve el limiter. El primer despliegue debe incluir un modo de diagnóstico (log de la IP resuelta y del XFF recibido, sin datos personales) hasta fijar el valor; lo propondré en la fase 2.

### 4.3 Riesgo [A]: la API pública permite falsear la IP llamando directamente

Con `TRUSTED_PROXY_HOPS=3` en la API, un atacante que llame **directamente** a la URL pública de la API (sin pasar por la web) solo pasa por un GFE. Si envía `X-Forwarded-For: 1.1.1.1, 2.2.2.2`, la API recibe `1.1.1.1, 2.2.2.2, <IP real del atacante>` y toma `1.1.1.1` como cliente. Rotando ese valor, cada petición cae en un bucket distinto.

Consecuencia: los límites **por IP** (login por IP y por (email, IP), registro, refresh, análisis por IP) se pueden evadir. Los límites por usuario y las cuotas de la 03b siguen aplicando. La combinación (email, IP) deja de frenar la fuerza bruta de contraseñas (queda el coste de Argon2id).

Con `TRUSTED_PROXY_HOPS=1` el efecto es el inverso: todos los usuarios de la web comparten un único bucket (la IP de salida de la web) y 30 intentos de login fallidos bloquearían a todos.

**No existe un valor de `TRUSTED_PROXY_HOPS` correcto para ambas rutas a la vez.** Opciones:

| Opción | Qué implica | Coste |
|---|---|---|
| **A) La API deja de ser pública**: `roles/run.invoker` solo para la SA de la web; la web firma un ID token y lo envía en `X-Serverless-Authorization` (cabecera que Cloud Run admite para no pisar el `Authorization: Bearer` de la app) | Sin acceso directo no hay XFF falseable. Rompe D-09 («API pública a nivel de red») y la decisión de la 05 de evitar la colisión de cabeceras (se evita con esa cabecera) | Cambio en el proxy de la web (obtener el token del servidor de metadatos), un rol más y el smoke con token. La spec 04/05 lo tratan como riesgo aceptado hoy |
| **B) Secreto compartido web → API** (`X-Proxy-Token`): la API solo confía en la cadena larga si el token es válido; si no, usa la IP del socket | Mismo efecto con menos infraestructura, pero **la web pasaría a leer un secreto** (contradice C-01 si se quiere mínimo privilegio) | Código nuevo en API y web, un secreto más |
| **C) Aceptar el riesgo** con `TRUSTED_PROXY_HOPS=3`, documentado | Los límites por IP son orientativos; protegen los de usuario y las cuotas | Ninguno; la 05 ya acepta «API accesible sin pasar por el frontend». Pero la 05 no contemplaba que el limiter fuese evadible |

Recomiendo **A** si se quiere un despliegue defendible en el TFM, o **C** con el riesgo escrito en el README si se prioriza llegar. En ambos casos no se despliega con `TRUSTED_PROXY_HOPS=1` ni con el valor por defecto.

### 4.3 bis ¿El bloqueo de login es por cuenta?

**No.** Comprobado en `interfaces/api/routers/auth.py`: el login consulta dos contadores de fallos, `login_email_throttle` con clave `hash(email)|IP` (`RATE_LIMIT_LOGIN`, 5 fallos / 15 min) y `login_ip_throttle` con clave `IP` (`RATE_LIMIT_LOGIN_IP`, 30 fallos / 15 min). **No hay un contador solo por cuenta.** Consecuencias:
- Con una IP falseada (§4.3) o rotada, un atacante evade ambos contadores y puede probar contraseñas contra una cuenta sin bloqueo. Lo que lo frena es el coste de Argon2id (y que cada intento ocupa CPU de la instancia).
- Un bloqueo por cuenta evitaría ese escenario, pero permitiría a un atacante bloquear la cuenta de otra persona. Es una decisión de producto que enmienda la spec 03 RN-9; no se ha implementado.

### 4.4 Flags de proxy del servidor (RN-11)

- **Uvicorn:** no se usa `--proxy-headers`, `--forwarded-allow-ips` ni `FORWARDED_ALLOW_IPS`. El comportamiento por defecto de uvicorn solo reescribe la IP si el par es `127.0.0.1`, lo que en Cloud Run no ocurre. Poner `--forwarded-allow-ips='*'` sería un error: uvicorn sustituiría la IP del scope por la primera entrada del XFF (la escribe el cliente) **antes** de que la lógica de la app la evalúe. [B] Propongo añadir `--no-proxy-headers` al `CMD` para que ninguna variable de entorno pueda activarlo; no cambia el comportamiento actual.
- **Next:** `output: "standalone"`, `HOSTNAME=0.0.0.0` y `PORT` (Cloud Run lo inyecta) correctos. No hay flags de proxy en Next: la lógica es el hook y `WEB_TRUSTED_PROXY_HOPS`.

## 5. Dockerfile frente a RN-11

| Requisito | API (`Dockerfile`) | Web (`frontend/Dockerfile`) |
|---|---|---|
| No-root | `USER 10001` ✔ | `USER node` ✔ |
| Escucha en `$PORT` | `${PORT:-8080}` con `exec` (recibe SIGTERM) ✔ | `ENV PORT=3001`; Cloud Run lo sobrescribe y `server.js` lo lee ✔ |
| `output: standalone` | — | `next.config.ts` ✔; el runtime copia `.next/standalone`, `static` y `public` ✔ |
| Flags de proxy | Sin flags; ver §4.4 ([B]: `--no-proxy-headers`) | Hook `client-ip.cjs` en `NODE_OPTIONS` ✔ |
| Sin herramientas de empaquetado / sin npm | `pip`, `setuptools`, `wheel` desinstalados ✔ | `npm`, `npx`, `corepack`, `yarn` eliminados ✔ |
| Base fijada por digest y parches del SO | ✔ | ✔ |
| Datos en la imagen | `data/` incluido (tarifario, catálogo, base de conocimiento) ✔ | `public/` (imágenes del login) ✔ |

Detalles a tener en cuenta en Cloud Run:
- **Sistema de ficheros de solo memoria:** `/tmp` cuenta contra la memoria. Los volcados de multipart (>1 MiB) y los PDF viven ahí unos instantes.
- **Compose usa `read_only: true` con `tmpfs`;** Cloud Run no necesita esa configuración, pero la app no escribe fuera de `/tmp` (en pro).
- **`API_INTERNAL_URL` sin valor** no hace fallar el arranque de la web: el proxy apunta a `localhost:8000` y devuelve 503. Lo detecta el smoke (`/api/v1/users/me`). [B] Propongo que la web falle al arrancar en pro si falta; es un cambio de código opcional.
- **Timeouts:** el proxy de la web corta a los 120 s (`PROXY_TIMEOUT_MS`); la 05b pide `--timeout=300` en Cloud Run. El corte efectivo del chat SSE es el menor (120 s en la web), muy por encima de los 30 s del asistente (`ASSISTANT_REQUEST_TIMEOUT_S`). Sin problema.
- **SSE:** el proxy devuelve `upstream.body` como stream y el API fija `_SSE_HEADERS`; no hay `compress` en `next.config.ts`. La fase 2 no necesita `compress: false`, y CA-13 se verifica a mano en la nube.

## 6. Memoria: subida de fotos y PDF en 1 GiB

Mediciones locales en este equipo (Python 3.11, Pillow 12.3, reportlab 5.0; pico de RSS del proceso):

| Caso | Medición |
|---|---|
| API cargada, sin BD | **207 MiB** de base |
| Sanitizar una foto de **39,9 Mpx** (7000 × 5700, JPEG de 4,4 MiB) — el máximo que acepta `MAX_IMAGE_PIXELS=40_000_000` | pico **698 MiB** (+668 MiB sobre la base del proceso de prueba) |
| PDF de **200 etiquetas** (25 páginas, el máximo `MAX_BOXES_PER_PDF`) | pico **54 MiB** (+3 MiB) |

**PDF:** sin problema. Las fuentes (Vera/VeraBd) vienen **dentro del paquete `reportlab`**, y el QR se dibuja con `reportlab.graphics`. No hacen falta paquetes del sistema (ni `apt`) en la imagen `slim`. Las ruedas de Pillow incluyen sus bibliotecas de JPEG/zlib.

**Fotos:** una foto legítima ya llega reducida (el cliente la baja a 1600 px, spec 10) y consume poco. El caso límite es una subida **directa a la API** de una imagen de 40 Mpx: 207 MiB de base + ~670 MiB = **~870 MiB** para una sola petición, bajo 1 GiB. **Dos a la vez superan 1 GiB** y Cloud Run reinicia la instancia, tirando también las peticiones en curso. El cuerpo (hasta 11 MiB) se vuelca además a `/tmp`, que cuenta como memoria.

**Opciones [A]:**

| Opción | Efecto |
|---|---|
| **Memoria de la API a 2 GiB** y `--concurrency` bajo (por ejemplo 4) | Admite 1–2 imágenes máximas a la vez. Cambia el 1 GiB de la 05 §10; el coste con `min-instances=0` es mínimo |
| Bajar `MAX_IMAGE_PIXELS` (p. ej. 24 Mpx) | Reduce el pico a ~400 MiB. Cambia una regla de negocio de la spec 01 (R-03): requiere cerrar la spec |
| Decodificar con `Image.draft()` antes de cargar los píxeles | Reduce el pico un orden de magnitud sin tocar reglas. Es un cambio de código de infraestructura; no lo hago sin tu OK |

Recomiendo **2 GiB + concurrencia 4** de inmediato (solo configuración) y dejar `draft()` como mejora posterior.

## 7. Preguntas resueltas

Todas las preguntas de esta sección se resolvieron en la spec 05b v0.2 (ver la tabla del inicio). Quedan abiertas dos decisiones que **no** se han tomado y que no bloquean la fase 2: un tope de fallos de login **por cuenta** (§4.3 bis) y la mejora opcional A de la IP (API privada con ID token).

## 8. Riesgos OWASP de esta fase

Esta fase solo añade documentación y no cambia código ni infraestructura. Los riesgos relevantes son los hallazgos de arriba:

| Riesgo | Hallazgo | Mitigación propuesta |
|---|---|---|
| A04 (diseño inseguro) / A07 (autenticación) | Rate limit por IP evadible llamando directo a la API (§4.3) | Opción A o B, o riesgo aceptado documentado |
| A04 / disponibilidad | Agotamiento de memoria con fotos de 40 Mpx concurrentes (§6) | 2 GiB + concurrencia baja |
| A04 / disponibilidad | Agotamiento del pooler de 15 conexiones durante un rollout (§3) | Pool 2+1 |
| A02 / A05 | Orígenes `http://` aceptados en pro y sin HSTS (C-04) | Recuperar RN-13 y RN-14 |
| A01 / A05 | SA única con acceso a todos los secretos para la web (C-01) | SA dedicada sin roles |
| A05 | Usuario privilegiado de BD en runtime (C-05) | Riesgo aceptado; RLS ya activo |
| A09 | Los logs de diagnóstico de IP podrían contener datos personales | Registrar solo la IP resuelta canónica (ya es seguro en `resolve_client_ip`) y desactivarlo tras calibrar |
