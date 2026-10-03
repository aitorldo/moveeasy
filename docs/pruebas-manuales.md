# Guía de pruebas manuales — MoveEasy (frontend + API en local)

> Entregable de `specs/04-frontend.md` (§9), ampliado con el bloque L de `specs/03b-cost-controls.md`. Redactada a partir de **lo realmente implementado** (rama
> `feat/frontend-spec-04`) y con cada caso **ejecutado por quien la redacta** el 2026-10-03: con Playwright
> (Chrome real, mismos pasos y textos que se describen aquí), `curl` o `psql`, según el caso. La línea
> «Verificado por el autor» de cada caso dice cómo. Lo que no se pudo comprobar en local está marcado como
> **no verificable en local**, con el motivo.

## 1. Requisitos previos

| Qué | Detalle |
|---|---|
| Herramientas | Docker (Compose v2) y `make`. Para `make e2e` y las pruebas con Playwright: Node.js 24 y Google Chrome (el e2e usa el Chrome del sistema). `curl` y `python3` para algunos casos |
| Navegador recomendado | **Chrome** o **Firefox** recientes. Safari puede rechazar cookies `Secure` sobre `http://localhost` (en pro la cookie de refresh es `Secure`) |
| Puertos (todos solo en `127.0.0.1`) | dev: frontend **3000**, API **8000**, Postgres **15432**. pro: frontend **3001**, API **8080**. dev y pro pueden convivir |
| Repositorio | `git clone <repo> && cd moveeasy` y estar en la rama a probar. Anota el commit: `git rev-parse --short HEAD` |
| DevTools | `F12` (Chrome/Firefox). Pestañas que se usan: **Network** (activa *Preserve log*, filtro *Fetch/XHR*), **Application** (Chrome: *Storage → Local storage / Session storage / Cookies*; Firefox: *Storage*), **Console** y **Elements** |

**Arrancar dev** (frontend con recarga, API con proveedor de visión *fake*, Postgres):

```bash
make dev                  # crea .env.dev (contraseña de Postgres y JWT_SECRET aleatorios), migra y levanta todo
make seed-demo            # usuario de prueba: demo@moveeasy.dev / Demo-Mudanza-2026
docker compose -p moveeasy-dev ps          # api-dev, db-dev y web-dev deben estar «healthy»
```

Atajo para los comandos de este documento (cámbialo a `moveeasy-pro` y `.env.pro` / `--profile pro` en pro):

```bash
DC="docker compose -f docker-compose.yml -p moveeasy-dev --env-file .env.dev --profile dev"
PSQL="$DC exec -T db-dev psql -U moveeasy -d moveeasy"
```

**Arrancar pro** (imágenes de producción; sin diagnóstico, sin `/docs`, logs JSON, CSP estricta):

```bash
cp .env.example .env.pro && chmod 600 .env.pro
# Rellena en .env.pro: POSTGRES_PASSWORD (inventa una), JWT_SECRET (>= 32 caracteres:
#   python3 -c "import secrets; print(secrets.token_urlsafe(48))"), GEMINI_API_KEY y
#   DATABASE_URL=postgresql://moveeasy:<POSTGRES_PASSWORD>@db-pro:5432/moveeasy
# ALLOWED_ORIGINS ya trae http://localhost:3000,http://localhost:3001 (no lo cambies).
make pro                  # frontend http://localhost:3001, API http://localhost:8080
```

**Dónde poner la `GEMINI_API_KEY`** (solo pro; en dev no hace falta, se usa el *fake*): crea una clave en
Google AI Studio (<https://aistudio.google.com/apikey>) y ponla en `.env.pro` (`GEMINI_API_KEY=...`). Ese
fichero no se versiona. Para los casos que **no** necesitan Gemini real puedes poner una clave falsa
(`GEMINI_API_KEY=AIza-falsa`): la API arranca igual y el análisis falla con `VISION_UNAVAILABLE`, que es justo
lo que prueba PM-E06. Los casos con Gemini real solo se pueden ejecutar con una clave válida (PM-E07).

Parar: `make down` (no borra datos). Empezar de cero: `make clean` (borra el volumen de Postgres y `.env.dev`).

## 2. Datos de prueba

| Dato | Valor |
|---|---|
| Usuario demo de dev | `demo@moveeasy.dev` / `Demo-Mudanza-2026` (lo crea `make seed-demo`; **solo dev**, nunca existe en pro) |
| Usuarios a crear | Cada caso indica el email. Usa `nombre+caso@example.com` (p. ej. `ana.b01@example.com`). Contraseña válida de ejemplo: `una-contraseña-larga-123` (12-128 caracteres) |
| Foto válida | `docs/ejemplos/habitacion-valida.jpg` (JPEG, 22 KB, dibujo sintético de un salón). **Con el proveedor *fake* el resultado no depende de la imagen**: siempre devuelve lo mismo para cada tipo de habitación (salón: 5 objetos, **3,20 m³**) |
| Tipo no permitido | `docs/ejemplos/tipo-no-permitido.gif` (GIF) |
| Que no es una habitación | `docs/ejemplos/no-es-habitacion.jpg` (ruido de colores). Con el *fake* da lo mismo que cualquier foto; con Gemini real debe devolver pocos o ningún objeto |
| Demasiado grande (> 10 MB) | No se versiona (pesa 11 MB). Genéralo: `head -c 11000000 /dev/zero > /tmp/grande.jpg` (Chrome le asigna `image/jpeg` por la extensión) |
| Contenido que no es imagen | `printf 'esto no es una imagen' > /tmp/falsa.jpg` |
| Foto real de una habitación | Solo para PM-E07 (Gemini real): una foto JPEG propia, de un salón o dormitorio, de menos de 10 MB |

## 3. Preparaciones por escenario

Cada preparación cambia `.env.dev` (o `.env.pro`) y se aplica con `make dev` (`make pro`), que recrea solo el
contenedor afectado. **Antes de empezar haz una copia** (`cp .env.dev .env.dev.bak`) y **al terminar
restáurala** (`cp .env.dev.bak .env.dev && make dev`). Un cambio de `.env.dev` no toca la base de datos.

| ID | Para qué | Valores en `.env.dev` (añádelos al final) | Aplicar |
|---|---|---|---|
| **P-00** | Estándar: nada que cambiar | (los de `.env.example`) | `make dev` |
| **P-01** | Ver caducar el access token (PM-C02) | `ACCESS_TOKEN_TTL_MINUTES=1` | `make dev` |
| **P-02** | Agotar la cuota con 2 análisis (PM-G02, G03, G05) | `ANALYSIS_DAILY_QUOTA_PER_USER=2` | `make dev` |
| **P-03** | Límite por minuto del análisis (PM-G04) | `RATE_LIMIT_ANALYZE_USER=2/minute` | `make dev` |
| **P-04** | BD parada / API parada (PM-A03, A04) | (sin cambios) | `$DC stop db-dev` · `$DC stop api-dev` |
| **P-05** | Login con límite bajo (alternativa a PM-B06) | `RATE_LIMIT_LOGIN=2/15 minutes` | `make dev` |
| **P-06** | pro con clave de Gemini falsa (PM-E06 y casos de pro) | `.env.pro` con `GEMINI_API_KEY=AIza-falsa` | `make pro` |
| **P-07** | pro con Gemini real (PM-E07) | `.env.pro` con tu `GEMINI_API_KEY` | `make pro` |
| **P-08** | Cuota por defecto pequeña y tope global holgado (PM-L01, PM-L05) | `ANALYSIS_DAILY_QUOTA_PER_USER=2` y `ANALYSIS_GLOBAL_DAILY_CAP=100` | `make dev` |
| **P-09** | Tope global bajo (PM-L02, PM-L03) | `ANALYSIS_DAILY_QUOTA_PER_USER=5` y `ANALYSIS_GLOBAL_DAILY_CAP=2` | `make dev` |
| **P-10** | Modo emergencia (PM-L04) | `ANALYSIS_DAILY_QUOTA_PER_USER=0` y `ANALYSIS_GLOBAL_DAILY_CAP=0` | `make dev` |

Para P-08…P-10 parte siempre de la copia: `cp .env.dev.bak .env.dev`, añade las dos líneas al final (la última gana
sobre la línea vacía de `.env.example`) y ejecuta `make dev`.

**Comandos para restablecer estado** (en la BD local de dev; en pro usa `-p moveeasy-pro`, `--profile pro`,
`db-pro` y `--env-file .env.pro`):

```bash
# Ver la cuota de cada usuario
$PSQL -c "SELECT u.email, c.usage_date, c.kind, c.count FROM moveeasy.usage_counters c JOIN moveeasy.users u ON u.id = c.user_id ORDER BY 1;"
# Restablecer la cuota de TODOS los usuarios
$PSQL -c "DELETE FROM moveeasy.usage_counters;"
# Spec 03b: restablecer también el contador GLOBAL del día, y verlo
$PSQL -c "DELETE FROM moveeasy.usage_counters; DELETE FROM moveeasy.global_usage_counters;"
$PSQL -c "SELECT usage_date, kind, count FROM moveeasy.global_usage_counters;"
# Spec 03b: ver los overrides de cuota (privilegio por id; NULL = usa el valor por defecto)
$PSQL -c "SELECT email, analysis_quota_override FROM moveeasy.users ORDER BY created_at;"
# Spec 03b: fijar / cambiar / quitar el override de un usuario (BD local de dev; ver PM-L02)
make set-quota EMAIL=ana.l02b@example.com LIMIT=8
make set-quota EMAIL=ana.l02b@example.com CLEAR=1
# Restablecer la cuota de UN usuario
$PSQL -c "DELETE FROM moveeasy.usage_counters WHERE user_id = (SELECT id FROM moveeasy.users WHERE email = 'ana.g02@example.com');"
# Simular que ha pasado un día UTC (la cuota se calcula por fecha, no hay tarea programada)
$PSQL -c "UPDATE moveeasy.usage_counters SET usage_date = usage_date - 1;"
# Desbloquear el límite de login / registro (viven en memoria de la API)
$DC restart api-dev
# Ver usuarios y sesiones
$PSQL -c "SELECT email, is_active, created_at FROM moveeasy.users ORDER BY created_at;"
$PSQL -c "SELECT count(*) FILTER (WHERE used_at IS NULL AND revoked_at IS NULL) AS vivos, count(*) AS total FROM moveeasy.refresh_tokens;"
# Borrar un usuario concreto (cascada: sus sesiones y su cuota)
$PSQL -c "DELETE FROM moveeasy.users WHERE email = 'ana.b01@example.com';"
```

## 4. Casos de prueba

Convenciones: `/ruta` es del frontend (`http://localhost:3000` en dev, `:3001` en pro). «DevTools → Network»
significa abrir `F12` **antes** de hacer la acción y activar *Preserve log*. Cada caso termina con
`☐ OK  ☐ KO` y un hueco para notas.

---
### Bloque A — Arranque y salud

#### PM-A01 · Arranque limpio en menos de 2 minutos
- **Valida:** CA-1 (spec 04), CA-11 (spec 03), CA-1 y CA-2 (deployment).
- **Precondiciones:** imágenes de Docker ya descargadas. Nada corriendo (`make down`).
- **Pasos:**
  1. `make clean FORCE=1` (borra el volumen y `.env.dev`).
  2. Lanza `time make dev` y espera al mensaje `dev listo -> frontend http://localhost:3000 ...`.
  3. `docker compose -p moveeasy-dev ps`: comprueba que `db-dev`, `api-dev` y `web-dev` están `healthy` y que `migrate-dev` salió con 0.
  4. Abre <http://localhost:3000>: te lleva a `/login?next=%2F`. Abre <http://localhost:8000/health/ready>.
  5. `make seed-demo`.
- **Esperado:** `time` marca < 2 min (referencia en el equipo del autor: ~1 min 20 s con `npm ci` incluido); en el paso 4 `/health/ready` devuelve `{"status":"ready"}`; el paso 5 imprime `Usuario de prueba created: demo@moveeasy.dev ...` (`exists` si ya estaba).
- **Verificado por el autor:** ✔ ejecutado (`make clean` + `make dev`: 1 min 20 s; healthchecks y seed OK).
- ☐ OK  ☐ KO  Notas: ______

#### PM-A02 · Estado de salud desde el diagnóstico
- **Valida:** spec 00 A1; deployment RN-6.
- **Precondiciones:** dev arrancado, P-00. Sesión iniciada con el usuario demo (`/login`).
- **Pasos:** 1. Ve a `/diagnostics`. 2. En la tarjeta **Estado de salud** pulsa **Consultar salud**. 3. DevTools → Network: verás `GET /health/live` y `GET /health/ready` (sin `Authorization`).
- **Esperado:** aparece `/health/live → { "status": "ok", "version": "0.1.0", "environment": "dev" }` y `/health/ready → { "status": "ready" }`. Ambas peticiones son `200`.
- **Verificado por el autor:** ✔ Playwright.
- ☐ OK  ☐ KO  Notas: ______

#### PM-A03 · Base de datos parada
- **Valida:** deployment §8 (BD no disponible → 503 sin detalles); spec 03 «BD no disponible durante login».
- **Precondiciones:** P-04. Sesión iniciada y en `/diagnostics`.
- **Pasos:**
  1. `$DC stop db-dev`. Espera 3 s (la sonda cachea el fallo 1,5 s).
  2. En `/diagnostics` pulsa **Consultar salud**.
  3. En una ventana de incógnito abre `/login`, escribe `demo@moveeasy.dev` / `Demo-Mudanza-2026` y pulsa **Entrar**.
  4. `$DC start db-dev`, espera ~10 s, vuelve a **Consultar salud** y repite el login.
- **Esperado:** paso 2: `/health/live` sigue en `ok` y `/health/ready → HTTP 503 · NOT_READY`. Paso 3: mensaje «El servicio no está disponible ahora mismo. Inténtalo más tarde.»; en Network `POST /api/v1/auth/login` → `503` con `{"error":{"code":"SERVICE_UNAVAILABLE",...}}` **sin** host, usuario ni mensaje del servidor. Paso 4: `ready` y el login entra.
- **Verificado por el autor:** ✔ Playwright + `docker compose stop/start`.
- ☐ OK  ☐ KO  Notas: ______

#### PM-A04 · API caída (el frontend sigue vivo)
- **Valida:** spec 04 §10 («API caída»); RN-8 (proxy sin detalles internos).
- **Precondiciones:** P-04.
- **Pasos:** 1. `$DC stop api-dev`. 2. En incógnito abre `/login` e intenta entrar. 3. `curl -s -w ' %{http_code}\n' http://localhost:3000/api/v1/users/me`. 4. `$DC start api-dev`.
- **Esperado:** paso 2: «El servicio no está disponible ahora mismo...»; paso 3: `{"error":{"code":"SERVICE_UNAVAILABLE","message":"La API no está disponible."}} 503` (sin `ECONNREFUSED`, host ni puerto). La página `/login` carga.
- **Verificado por el autor:** ✔ Playwright + curl.
- ☐ OK  ☐ KO  Notas: ______

---
### Bloque B — Registro y login

#### PM-B01 · Alta correcta
- **Valida:** CA-2 (spec 04); spec 03 CA-1.
- **Precondiciones:** P-00.
- **Pasos:** 1. Abre `/register`. 2. **Email:** `ana.b01@example.com`. 3. **Contraseña:** `una-contraseña-larga-123`. 4. Pulsa **Crear cuenta**. 5. DevTools → Network: `POST /api/v1/auth/register` y `POST /api/v1/auth/login`.
- **Esperado:** pasas a `/` con el título **Inicio** y «Has iniciado sesión como **ana.b01@example.com**»; la cuota dice «0 de 20 análisis usados hoy». `register` → `201` `{"id": "...", "email": "ana.b01@example.com"}` (sin contraseña ni hash); `login` → `200` con `access_token` y `Set-Cookie: refresh_token=...; HttpOnly; Path=/api/v1/auth; SameSite=lax`.
- **Verificado por el autor:** ✔ Playwright (e2e `auth.spec.ts`).
- ☐ OK  ☐ KO  Notas: ______

#### PM-B02 · Email duplicado
- **Valida:** spec 03 RN-2 y «email en mayúsculas de uno existente → 409».
- **Precondiciones:** existe `ana.b01@example.com` (PM-B01). Sin sesión (`Cerrar sesión`).
- **Pasos:** 1. `/register`. 2. Email `ANA.B01@Example.com` (mayúsculas), contraseña `una-contraseña-larga-123`. 3. **Crear cuenta**.
- **Esperado:** alerta «Ya existe una cuenta con ese email.»; Network: `POST /auth/register` → `409` `EMAIL_ALREADY_REGISTERED`. No se crea ninguna cuenta nueva.
- **Verificado por el autor:** ✔ Playwright.
- ☐ OK  ☐ KO  Notas: ______

#### PM-B03 · Contraseña corta, solo espacios y contraseña común
- **Valida:** spec 03 RN-1; spec 04 RN-5/RN-7.
- **Precondiciones:** sin sesión.
- **Pasos:** en `/register`, con email `ana.b03@example.com`, prueba una a una estas contraseñas y pulsa **Crear cuenta**:
  1. `corta` · 2. (20 espacios) · 3. `password1234` (12 caracteres, de la lista de comunes del servidor).
  Después prueba el email `a@b` con una contraseña válida.
- **Esperado:** 1 → «La contraseña debe tener al menos 12 caracteres.» (**sin** petición en Network); 2 → «La contraseña no puede estar formada solo por espacios.» (sin petición); 3 → pasa la validación del cliente y el servidor responde `422 VALIDATION_ERROR`: «Revisa el email y elige una contraseña menos común y sencilla...» (mensaje genérico: el servidor no distingue email inválido de contraseña común, ver hallazgo H-02); email `a@b` → «Escribe un email válido, por ejemplo nombre@ejemplo.com.» (sin petición). El campo erróneo queda con `aria-invalid="true"` (pestaña Elements).
- **Verificado por el autor:** ✔ Playwright.
- ☐ OK  ☐ KO  Notas: ______

#### PM-B04 · Login correcto
- **Valida:** spec 03 CA-1.
- **Pasos:** 1. `/login`. 2. Email `demo@moveeasy.dev`, contraseña `Demo-Mudanza-2026`. 3. **Entrar**.
- **Esperado:** vas a `/` (**Inicio**). Network: `login` `200` con `token_type: "bearer"`, `expires_in: 900`; el cuerpo **no** contiene el refresh token (solo viaja en la cookie).
- **Verificado por el autor:** ✔ Playwright.
- ☐ OK  ☐ KO  Notas: ______

#### PM-B05 · Login incorrecto: mismo mensaje con email inexistente y con contraseña errónea
- **Valida:** spec 03 RN-3 (sin filtrar existencia); spec 04 CA-10/RN-5.
- **Pasos:** 1. `/login`, `demo@moveeasy.dev` con contraseña `contraseña-equivocada-1` → **Entrar**; anota el mensaje. 2. Email `nadie.b05@example.com` con la misma contraseña → **Entrar**; anota el mensaje. 3. Network: compara los dos cuerpos de respuesta.
- **Esperado:** en ambos «El email o la contraseña no son correctos.»; ambos `401` con el **mismo** cuerpo `{"error":{"code":"INVALID_CREDENTIALS","message":"Email o contraseña incorrectos."}}`; ningún `Set-Cookie`.
- **Verificado por el autor:** ✔ Playwright.
- ☐ OK  ☐ KO  Notas: ______

#### PM-B06 · Límite de intentos: 429 con cuenta atrás
- **Valida:** CA-10 (spec 04), CA-7 y RN-9 (spec 03), RN-6 (spec 04).
- **Precondiciones:** P-00. Si ya fallaste logins con ese email en los últimos 15 min: `$DC restart api-dev`. Crea `ana.b06@example.com` (PM-B01) y cierra sesión.
- **Pasos:** 1. En `/login` intenta entrar **5 veces** con `ana.b06@example.com` y una contraseña incorrecta (cada vez: «...no son correctos»). 2. 6.º intento con la contraseña **correcta** `una-contraseña-larga-123`. 3. Observa el botón; espera unos segundos. 4. Network: la respuesta del 6.º.
- **Esperado:** el 6.º intento da «Demasiados intentos. Espera un poco antes de volver a probar.» y el botón pasa a **«Espera N s»** (deshabilitado) con N bajando cada segundo; el `429` lleva `Retry-After` (~900 s) y `{"error":{"code":"RATE_LIMITED",...}}`. Tampoco entra con la contraseña correcta mientras dure el bloqueo. Otro email desde la misma IP sí puede entrar. Para desbloquear sin esperar: `$DC restart api-dev`.
- **Verificado por el autor:** ✔ Playwright (e2e `auth.spec.ts`, comprueba que la cuenta atrás avanza).
- ☐ OK  ☐ KO  Notas: ______

#### PM-B07 · Doble clic en «Entrar»
- **Valida:** spec 04 RN-14.
- **Pasos:** 1. DevTools → Network → throttling **Slow 3G** (para que la petición tarde). 2. `/login` con credenciales válidas. 3. Haz **doble clic** rápido en **Entrar**. 4. Cuenta las peticiones `login`.
- **Esperado:** una sola `POST /api/v1/auth/login`; el botón pasa a «Entrando…» y queda deshabilitado mientras dura.
- **Verificado por el autor:** ✔ Playwright (e2e, doble clic con la respuesta retrasada).
- ☐ OK  ☐ KO  Notas: ______

---
### Bloque C — Sesión

#### PM-C01 · Recarga con la sesión viva
- **Valida:** CA-4 (spec 04).
- **Pasos:** 1. Inicia sesión (`demo`). 2. En `/analyze` pulsa `F5`. 3. DevTools → Network (con *Preserve log*): busca `POST /api/v1/auth/refresh`.
- **Esperado:** tras la recarga sigues dentro (pantalla **Analizar habitación**, sin pasar por `/login`); hay **un** `POST /auth/refresh` → `200` (restaura la sesión desde la cookie) y a continuación `GET /users/me`.
- **Verificado por el autor:** ✔ Playwright.
- ☐ OK  ☐ KO  Notas: ______

#### PM-C02 · Caducidad del access token y refresh transparente
- **Valida:** spec 04 RN-4; spec 03 RN-4/RN-5.
- **Precondiciones:** **P-01** (`ACCESS_TOKEN_TTL_MINUTES=1`) y `make dev`. Sesión iniciada.
- **Pasos:** 1. Ve a `/diagnostics`; en **Sesión** anota «Caduca en N s» (~60). 2. Espera ~65 s hasta ver «Caduca en 0 s». 3. DevTools → Network, *Preserve log*, borra el log. 4. En la tarjeta **Cuota** pulsa **Refrescar cuota**.
- **Esperado:** en Network, en este orden: `GET /api/v1/users/me` → **401**; `POST /api/v1/auth/refresh` → **200**; `GET /api/v1/users/me` → **200**. La pantalla sigue en `/diagnostics`, sin mensajes de error, y «Caduca en» vuelve a ~58-60 s. Un solo refresh y un solo reintento.
- **Verificado por el autor:** ✔ Playwright (66 s de espera; secuencia 401 → refresh 200 → 200).
- ☐ OK  ☐ KO  Notas: ______

#### PM-C03 · Logout y recarga
- **Valida:** CA-2 y CA-4 (spec 04).
- **Pasos:** 1. Con sesión, en la cabecera pulsa **Cerrar sesión**. 2. Pulsa `F5`. 3. Intenta abrir `/account`.
- **Esperado:** tras el paso 1 vas a `/login`; Network: `POST /auth/logout` → `204` con `Set-Cookie: refresh_token=; Max-Age=0; Path=/api/v1/auth` (la cookie se borra). En la recarga hay un `POST /auth/refresh` → **401** (esperado: no hay cookie) y sigues en `/login`. `/account` redirige a `/login?next=%2Faccount`.
- **Verificado por el autor:** ✔ Playwright.
- ☐ OK  ☐ KO  Notas: ______

#### PM-C04 · Logout propagado a otra pestaña
- **Valida:** spec 04 §5 (BroadcastChannel); CA-11.
- **Pasos:** 1. Inicia sesión en la pestaña A. 2. Abre la pestaña B en `/account` (mismo navegador). 3. En A pulsa **Cerrar sesión**. 4. Mira B sin tocarla.
- **Esperado:** B pasa sola a `/login?next=%2Faccount` (sin recargar) en menos de 1 s.
- **Verificado por el autor:** ✔ Playwright.
- ☐ OK  ☐ KO  Notas: ______

#### PM-C05 · Dos pestañas recargando a la vez no pierden la sesión
- **Valida:** CA-5 (spec 04); spec 03 RN-18; spec 04 RN-2/RN-3.
- **Precondiciones:** P-00. Sesión iniciada.
- **Pasos:**
  1. Pestaña A en `/` y pestaña B en `/account` (mismo navegador, misma sesión).
  2. En la consola (`F12 → Console`) de **cada** pestaña pega: `const c = new BroadcastChannel('qa'); c.onmessage = () => location.reload();` y pulsa Intro (responde `undefined`).
  3. En la consola de la pestaña A pega: `new BroadcastChannel('qa').postMessage('go'); location.reload()` y pulsa Intro. Las dos pestañas recargan a la vez.
  4. Repite 2 y 3 tres veces más. DevTools → Network en ambas: busca `POST /auth/refresh`.
- **Esperado:** ambas pestañas siguen dentro (**Inicio** y **Cuenta**) tras cada recarga; en Network cada pestaña hace un `POST /auth/refresh` → **200** (los dos se encolan con `navigator.locks`, no se solapan); ninguna acaba en `/login`. (Con `npm run dev` y React `StrictMode` el efecto de arranque se ejecuta dos veces: sigue habiendo **un** refresh por pestaña.)
- **Verificado por el autor:** ✔ Playwright (e2e `tabs.spec.ts`, 4 recargas simultáneas + este mismo procedimiento con `BroadcastChannel`: `200,200`).
- ☐ OK  ☐ KO  Notas: ______

#### PM-C06 · Refresh doble concurrente (un 200, un 401, sesión cerrada)
- **Valida:** CA-6 (spec 04); spec 03 RN-5/RN-18; spec 04 RN-2.
- **Precondiciones:** P-00. Sesión iniciada; estás en `/diagnostics`.
- **Pasos:** 1. En la tarjeta **Refresh doble concurrente** pulsa el botón del mismo nombre. 2. Lee el resultado. 3. Pulsa **Forzar refresh** (tarjeta **Sesión**). 4. Pulsa `F5`.
- **Esperado:** paso 2: «Petición 1: HTTP 200 / Petición 2: HTTP 401» (en cualquier orden: exactamente un 200 y un 401) y «familia revocada tras el 401». Paso 3: el refresh normal falla y la app te lleva a `/login`. Paso 4: sigues en `/login`. En la BD, la familia está revocada: `$PSQL -c "SELECT count(*) FILTER (WHERE used_at IS NULL AND revoked_at IS NULL) AS vivos FROM moveeasy.refresh_tokens;"` no cuenta tokens vivos de ese usuario.
- **Verificado por el autor:** ✔ Playwright.
- ☐ OK  ☐ KO  Notas: ______

#### PM-C07 · Cookie de refresh borrada: se muestra anónimo, sin bucles
- **Valida:** spec 04 §10 («recarga con refresh revocado»).
- **Pasos:** 1. Con sesión, `F12 → Application → Cookies → http://localhost:3000` y borra `refresh_token`. 2. Pulsa `F5`. 3. Network: cuenta los `POST /auth/refresh`.
- **Esperado:** terminas en `/login?next=%2F`; exactamente **un** `POST /auth/refresh` → `401 INVALID_REFRESH_TOKEN`; sin peticiones repetidas.
- **Verificado por el autor:** ✔ Playwright.
- ☐ OK  ☐ KO  Notas: ______

---
### Bloque D — Control de acceso

#### PM-D01 · Rutas privadas redirigen a /login
- **Valida:** CA-12 (spec 04); spec 03 RN-7.
- **Precondiciones:** sin sesión (ventana de incógnito).
- **Pasos:** abre una a una `/`, `/analyze`, `/packing`, `/account`, `/diagnostics`.
- **Esperado:** cada una termina en `/login?next=<ruta codificada>` (p. ej. `/login?next=%2Fanalyze`). Tras iniciar sesión vuelves a la ruta pedida. (`/diagnostics` en dev redirige igual; en pro da 404, ver PM-I04.)
- **Verificado por el autor:** ✔ Playwright.
- ☐ OK  ☐ KO  Notas: ______

#### PM-D02 · `next` externo se ignora
- **Valida:** CA-12 (spec 04); riesgo *open redirect* (A01).
- **Pasos:** sin sesión, para cada URL abre `http://localhost:3000/login?next=<URL>`, inicia sesión y mira dónde terminas: 1. `https://otro-sitio.com` · 2. `//otro-sitio.com` · 3. `/\otro-sitio.com` · 4. `javascript:alert(1)`. (Cierra sesión entre una y otra.)
- **Esperado:** en los 4 casos terminas en `http://localhost:3000/` (nunca en otro sitio); no salta ningún `alert`. Control positivo: `?next=%2Fpacking` te lleva a `/packing`.
- **Verificado por el autor:** ✔ Playwright.
- ☐ OK  ☐ KO  Notas: ______

#### PM-D03 · Los endpoints de análisis y packing exigen token (curl)
- **Valida:** CA-2 (spec 03); R-01 de las specs 01 y 02.
- **Pasos:**
  ```bash
  curl -s -i -X POST http://localhost:3000/api/v1/rooms/analyze
  curl -s -i -X POST http://localhost:3000/api/v1/packing/estimate -H 'Content-Type: application/json' -d '{}'
  curl -s -i http://localhost:3000/api/v1/users/me -H 'Authorization: Bearer basura'
  ```
- **Esperado:** las tres: `HTTP/1.1 401`, cabecera `www-authenticate: Bearer` y `{"error":{"code":"UNAUTHORIZED","message":"Autenticación requerida."}}` (también sin cuerpo válido: la autenticación se comprueba antes de validar).
- **Verificado por el autor:** ✔ curl.
- ☐ OK  ☐ KO  Notas: ______

#### PM-D04 · /docs y /openapi.json: dev frente a pro
- **Valida:** spec 00 A3; deployment CA-3.
- **Precondiciones:** dev y pro arrancados a la vez.
- **Pasos:** `for u in 8000/docs 8000/openapi.json 8080/docs 8080/openapi.json 3000/docs 3001/docs; do echo "$u -> $(curl -s -o /dev/null -w '%{http_code}' http://localhost:$u)"; done`
- **Esperado:** `8000/docs` y `8000/openapi.json` → **200**; `8080/docs`, `8080/openapi.json` → **404**; `3000/docs` y `3001/docs` → 404 (el frontend no los sirve).
- **Verificado por el autor:** ✔ curl.
- ☐ OK  ☐ KO  Notas: ______

#### PM-D05 · Refresh y logout rechazan un `Origin` ajeno (CSRF, defensa extra)
- **Valida:** spec 03 RN-13; spec 04 RN-8 (el proxy conserva `Origin`).
- **Pasos:** `curl -s -i -X POST http://localhost:3000/api/v1/auth/refresh -H 'Origin: https://evil.example'` y lo mismo con `/auth/logout`. Después con `-H 'Origin: http://localhost:3000'` (sin cookie).
- **Esperado:** con el origen ajeno: `403` `{"error":{"code":"FORBIDDEN",...}}`. Con el origen propio y sin cookie: `refresh` → `401 INVALID_REFRESH_TOKEN` y `logout` → `204` (pasan el control de origen). Esto demuestra además que el `Origin` atraviesa el proxy de Next.
- **Verificado por el autor:** ✔ curl.
- ☐ OK  ☐ KO  Notas: ______

---
### Bloque E — Análisis de habitación

#### PM-E01 · Foto válida con el proveedor *fake* (dev)
- **Valida:** CA-7 (spec 04); spec 01 CA-21; deployment (proveedor *fake* en dev).
- **Precondiciones:** P-00, sesión (`demo`).
- **Pasos:** 1. Ve a `/analyze`. 2. **Tipo de habitación:** `Salón`. 3. **Foto de la habitación:** elige `docs/ejemplos/habitacion-valida.jpg`. 4. Comprueba la vista previa y pulsa **Analizar foto**. 5. Pulsa **Ver respuesta cruda (JSON)**. 6. DevTools → Network: `POST /api/v1/rooms/analyze` (pestaña *Payload*).
- **Esperado:** aparece una vista previa con texto alternativo «Vista previa de la foto seleccionada: habitacion-valida.jpg» (la URL de la imagen es `blob:...`); el botón pasa a «Analizando…» y tras un instante sale **Resultado**: «Volumen total estimado: **3.20 m³** · 5 tipos de objeto» y la tabla **Objetos detectados** con: Sofá 3 plazas (1 · 2.00 m³), Mueble de TV (1 · 0.60), Mesa de centro (1 · 0.30), Televisor (1 · 0.20, frágil), Lámpara de pie (1 · 0.10, frágil), todos con confianza `alta`. El JSON crudo se ve como texto, con `"catalog_version": "1.0.0"`. En Network: petición `multipart/form-data` con `file` y `room_type=salon` → `200`. La cuota sube en 1 (ver PM-G01).
- **Verificado por el autor:** ✔ Playwright y curl (totales de 3.20 m³ y 5 objetos comprobados).
- ☐ OK  ☐ KO  Notas: ______

#### PM-E02 · Fichero de tipo no permitido
- **Valida:** CA-7 y RN-7 (spec 04); spec 01 CA-13.
- **Pasos:** en `/analyze` elige `docs/ejemplos/tipo-no-permitido.gif`. (Si el selector de ficheros no te deja elegirlo, cambia el filtro a «Todos los archivos».) Mira Network.
- **Esperado:** alerta «Formato no admitido. Usa una foto JPEG, PNG o WEBP.»; el botón **Analizar foto** queda deshabilitado; **no** hay ninguna petición `POST /rooms/analyze`.
- **Verificado por el autor:** ✔ Playwright.
- ☐ OK  ☐ KO  Notas: ______

#### PM-E03 · Fichero demasiado grande
- **Valida:** RN-7 (spec 04); spec 01 (límite 10 MB).
- **Pasos:** genera `head -c 11000000 /dev/zero > /tmp/grande.jpg` y elígelo en `/analyze`. Mira Network.
- **Esperado:** alerta «La foto pesa más de 10 MB. Elige una más pequeña...»; sin petición. (Prueba complementaria del servidor, con curl: `curl -s -i -X POST http://localhost:3000/api/v1/rooms/analyze -H "Authorization: Bearer <token>" -F room_type=salon -F file=@/tmp/grande.jpg` → `413 IMAGE_TOO_LARGE`; con un fichero de 12 MB (`head -c 12000000 /dev/zero > /tmp/enorme.jpg`) el propio proxy de Next lo corta antes con `413 PAYLOAD_TOO_LARGE`; en ambos casos sin traza.)
- **Verificado por el autor:** ✔ Playwright (cliente, con 10 MB + 1 byte) y curl (413 del servidor; también el 413 propio del proxy de Next por encima de 11 MB).
- ☐ OK  ☐ KO  Notas: ______

#### PM-E04 · Foto que no es una habitación
- **Valida:** spec 01 (comportamiento ante imágenes sin objetos).
- **Pasos:** elige `docs/ejemplos/no-es-habitacion.jpg` y analiza.
- **Esperado:** **dev (*fake*):** el mismo resultado que con cualquier foto (el *fake* no mira la imagen: limitación esperada, ver §6 H-07). **pro con Gemini real (P-07):** pocos o ningún objeto; si no hay ninguno, «No se ha detectado ningún objeto en la foto.» y el aviso `NO_ITEMS_DETECTED`.
- **Verificado por el autor:** ✔ dev (resultado idéntico, confirmado). **No verificable en local** la parte de Gemini real: requiere una `GEMINI_API_KEY` válida.
- ☐ OK  ☐ KO  Notas: ______

#### PM-E05 · Contenido que no es imagen con extensión válida
- **Valida:** spec 04 §10; spec 01 CA-13 (firma que no coincide).
- **Pasos:** `printf 'esto no es una imagen' > /tmp/falsa.jpg`, elígelo en `/analyze` y pulsa **Analizar foto**.
- **Esperado:** el cliente lo deja pasar (cumple tipo y tamaño) y el servidor lo rechaza: alerta «La imagen no es válida o está dañada.»; Network: `400 INVALID_IMAGE` (sin traza ni nombres de clase). La cuota **no** baja y el botón sigue activo.
- **Verificado por el autor:** ✔ Playwright.
- ☐ OK  ☐ KO  Notas: ______

#### PM-E06 · Fallo del proveedor (clave de Gemini inválida)
- **Valida:** CA-7 (errores del proveedor por código); spec 03 RN-17 (se devuelve la unidad si el proveedor no está disponible).
- **Precondiciones:** **P-06** (`make pro` con `GEMINI_API_KEY=AIza-falsa`). Crea un usuario nuevo en <http://localhost:3001/register>.
- **Pasos:** 1. En `http://localhost:3001/analyze` elige `habitacion-valida.jpg` y pulsa **Analizar foto**. 2. Network: la respuesta. 3. Mira la cuota (cabecera de la página).
- **Esperado:** alerta «El servicio de análisis no está disponible ahora mismo. Inténtalo más tarde.»; `POST /rooms/analyze` → `503` `{"error":{"code":"VISION_UNAVAILABLE",...}}` en < 1 s; la cuota sigue en **0 de 20** (unidad devuelta). En los logs de la API (JSON): `docker logs moveeasy-pro-api-pro-1 | grep vision_error` → `code=http_400`, **sin** la clave. (`VISION_TIMEOUT` y `VISION_BAD_RESPONSE` consumen cuota por diseño; no se pueden provocar de forma fiable en local.)
- **Verificado por el autor:** ✔ Playwright contra `make pro` con clave falsa (503 `VISION_UNAVAILABLE`, cuota 0 de 20).
- ☐ OK  ☐ KO  Notas: ______

#### PM-E07 · Gemini real (pro)
- **Valida:** CA-7 (spec 04, parte pro); deployment CA-13 (Fase B).
- **Precondiciones:** **P-07** (tu `GEMINI_API_KEY` en `.env.pro`, `make pro`), una foto real de una habitación.
- **Pasos:** en `http://localhost:3001/analyze` elige tu foto y el tipo de habitación y pulsa **Analizar foto**.
- **Esperado:** objetos plausibles con nombres del catálogo, volúmenes y confianza `alta`/`media`; la cuota baja en 1. Ninguna petición sale a Google desde el navegador (CSP `connect-src 'self'`).
- **Verificado por el autor:** **No verificable en local por el autor:** no dispone de una `GEMINI_API_KEY` válida. Debe ejecutarlo quien la tenga.
- ☐ OK  ☐ KO  Notas: ______

#### PM-E08 · Los nombres que devuelve el modelo se muestran como texto
- **Valida:** spec 04 RN-11, §10 («respuesta con texto que parece HTML»); OWASP A03.
- **Pasos:** el backend real no devuelve nombres hostiles (salen del catálogo), así que la respuesta se simula en el navegador: `cd frontend && npx playwright test --project=dev -g "parece HTML"` (usa el mismo flujo de pantalla con una respuesta interceptada que trae `<img src=x onerror="window.__pwned=1">` como nombre). Para verlo con tus ojos: `npx playwright test --project=dev -g "parece HTML" --headed --debug`.
- **Esperado:** la tabla muestra el texto literal `<img src=x onerror="window.__pwned=1">`; no hay ninguna `<img>` dentro de la tabla; `window.__pwned` sigue sin definir. Además `grep -rn dangerouslySetInnerHTML frontend/src` no devuelve nada fuera de comentarios y ESLint (`make web-lint`) lo prohíbe.
- **Verificado por el autor:** ✔ Playwright (respuesta simulada) y Vitest (`test_model_text_is_rendered_as_text`).
- ☐ OK  ☐ KO  Notas: ______

---
### Bloque F — Packing

Valores de referencia (dev, salón del *fake*: sofá 3 plazas, mueble de TV, mesa de centro, televisor, lámpara de
pie; calculados con la API real).

| Nivel | Cajas del salón (peq./med./gr.) | Cajas a comprar (med./gr.) | Frágiles | Volumen muebles / en cajas / total |
|---|---|---|---|---|
| minimalista | 0 / 4 / 1 | 5 / 2 | 1 | 3.20 / 0.34 / **3.54** m³ |
| normal | 0 / 5 / 1 | 6 / 2 | 1 | 3.20 / 0.40 / **3.60** m³ |
| abundante | 0 / 8 / 1 | 9 / 2 | 2 | 3.20 / 0.58 / **3.78** m³ |

#### PM-F01 · Estimación a partir del análisis
- **Valida:** CA-8 (spec 04); spec 02 CA-22.
- **Precondiciones:** P-00. Sesión (`demo`).
- **Pasos:** 1. `/analyze`, salón, `habitacion-valida.jpg`, **Analizar foto**. 2. En **Añadir a mi mudanza** deja el nombre propuesto «Salón» y pulsa **Añadir a mi mudanza**. 3. Pulsa el enlace **Calcular cajas y materiales**. 4. En `/packing` comprueba **Habitaciones de tu mudanza**: «Salón · Salón · 5 objetos». 5. **Nivel de contenido:** `Normal`; pulsa **Calcular cajas y materiales**. 6. DevTools → Network: `POST /api/v1/packing/estimate` (pestaña *Payload*).
- **Esperado:** la petición es `{"content_level":"normal","rooms":[{"label":"Salón","room_type":"salon","items":[{"catalog_key":"sofa_3_plazas","quantity":1},...]}]}`. Resultado: tabla **Cajas a comprar** (Pequeñas 0, Medianas 6, Grandes 2), «De las cuales frágiles: 1», tabla **Cajas por habitación** (Salón: 0/5/1), **Materiales de embalaje** (Cinta adhesiva: 1 rollo(s); Rotuladores: 1 unidad(es); Etiquetas: 8; Plástico de burbuja: 1 rollo(s); Papel de embalar: 1 kg; Film estirable: 1 rollo(s); Mantas de protección: 2; Cantoneras: 8) y volúmenes **Volumen total: 3.60 m³**, Muebles: 3.20 m³, Contenido en cajas: 0.40 m³.
- **Verificado por el autor:** ✔ Playwright (flujo completo) y curl (cifras).
- ☐ OK  ☐ KO  Notas: ______

#### PM-F02 · Entrada manual
- **Valida:** CA-8 (spec 04); spec 02 CA-15/CA-17/CA-18.
- **Precondiciones:** PM-F01 hecho (Salón en la lista).
- **Pasos:** 1. En el formulario **Añadir una habitación a mano**: **Nombre de la habitación** `Garaje`; **Tipo de habitación** `Trastero`; **Objeto 1** `Otro objeto`; aparece **Volumen estimado del objeto 1 (m³)**: escribe `0,40`; **Cantidad** `1`. 2. **Añadir habitación**. 3. **Nivel de contenido** `Normal` → **Calcular cajas y materiales**.
- **Esperado:** «Garaje · Trastero · 1 objeto» en la lista. La petición incluye `{"catalog_key":"otro","quantity":1,"estimated_volume_m3":"0.40"}` (la coma se normaliza a punto). Resultado: tabla por habitación con Salón 0/5/1 y Garaje 0/6/0; a comprar medianas **13**, grandes **2**; aviso `ESTIMATED_ITEMS_INCLUDED`; **Volumen total: 4.37 m³** (muebles 3.60 + contenido 0.77).
- **Verificado por el autor:** ✔ Playwright y curl.
- ☐ OK  ☐ KO  Notas: ______

#### PM-F03 · Entradas inválidas
- **Valida:** spec 02 CA-17/CA-18/CA-19; RN-5/RN-7 (spec 04).
- **Pasos:** en el formulario manual: a) nombre vacío; b) `Objeto 1` sin elegir; c) cantidad `0`, `51` y `1.5`; d) `Otro objeto` con volumen `5` y con volumen vacío; e) nombre ` salón ` (con espacios y minúscula) cuando ya existe «Salón». Pulsa **Añadir habitación** en cada caso.
- **Esperado:** a) «Escribe un nombre para la habitación.»; b) «Objeto 1: Elige un objeto de la lista.»; c) «Objeto 1: La cantidad debe ser un número entero entre 1 y 50.»; d) «...El volumen de «Otro objeto» debe estar entre 0,01 y 3,00 m³.»; e) «Ya hay una habitación con ese nombre. Elige otro.». En ningún caso hay petición a la API ni se añade nada.
- **Verificado por el autor:** ✔ Playwright y Vitest.
- ☐ OK  ☐ KO  Notas: ______

#### PM-F04 · Coherencia entre volumen y número de cajas
- **Valida:** spec 02 (reglas de cajas y volúmenes); CA-8 (spec 04).
- **Pasos:** con solo el Salón en la lista, calcula con `Minimalista`, `Normal` y `Abundante` y compara con la tabla de referencia de este bloque.
- **Esperado:** las cifras coinciden con la tabla. El número de cajas y el volumen en cajas **crecen** con el nivel (medianas 4 → 5 → 8; en cajas 0.34 → 0.40 → 0.58 m³); los muebles no cambian (3.20 m³); y siempre **muebles + cajas = total**.
- **Verificado por el autor:** ✔ curl (los tres niveles).
- ☐ OK  ☐ KO  Notas: ______

#### PM-F05 · Clave de catálogo desconocida (rechazo del servidor)
- **Valida:** spec 02 CA-16/CA-23; RN-5 (spec 04, `UNKNOWN_CATALOG_KEY`).
- **Pasos:** el formulario no permite claves inexistentes, así que se prueba la API: `TOK=$(curl -s -X POST http://localhost:3000/api/v1/auth/login -H 'Content-Type: application/json' -d '{"email":"demo@moveeasy.dev","password":"Demo-Mudanza-2026"}' | python3 -c "import sys,json;print(json.load(sys.stdin)['access_token'])")` y luego `curl -s -X POST http://localhost:3000/api/v1/packing/estimate -H "Authorization: Bearer $TOK" -H 'Content-Type: application/json' -d '{"content_level":"normal","rooms":[{"label":"A","room_type":"salon","items":[{"catalog_key":"no_existe","quantity":1}]}]}'`
- **Esperado:** `422` `{"error":{"code":"UNKNOWN_CATALOG_KEY","message":"Hay un objeto con una clave desconocida."}}` (sin la clave enviada ni trazas). La UI traduce ese código a «Hay un objeto que no existe en el catálogo.».
- **Verificado por el autor:** ✔ curl.
- ☐ OK  ☐ KO  Notas: ______

---
### Bloque G — Cuota y límites

#### PM-G01 · La cuota se ve y baja con cada análisis
- **Valida:** CA-9 (spec 04); spec 03 CA-15.
- **Precondiciones:** P-00, usuario nuevo `ana.g01@example.com`.
- **Pasos:** 1. En `/` anota «0 de 20». 2. `/analyze`: analiza una foto. 3. Mira la cabecera de la página y vuelve a `/`.
- **Esperado:** «1 de 20 análisis usados hoy. Quedan 19.» y la barra avanza; «Se renueva el <fecha> (hora local) · 00:00 UTC.». `GET /api/v1/users/me` incluye `"analysis_quota": {"limit": 20, "used": 1, "resets_at": "...T00:00:00Z"}`.
- **Verificado por el autor:** ✔ Playwright.
- ☐ OK  ☐ KO  Notas: ______

#### PM-G02 · Agotar la cuota
- **Valida:** CA-9 (spec 04), CA-14 (spec 03), RN-6.
- **Precondiciones:** **P-02** (`ANALYSIS_DAILY_QUOTA_PER_USER=2`), usuario nuevo `ana.g02@example.com`.
- **Pasos:** 1. En `/analyze` analiza dos veces la foto válida (el botón **Analizar foto** sigue igual entre las dos). 2. Observa el botón y la cabecera. 3. Para ver la respuesta del servidor con la cuota agotada: `TOK=...` (login por curl con ese usuario) y `curl -s -i -X POST http://localhost:3000/api/v1/rooms/analyze -H "Authorization: Bearer $TOK" -F room_type=salon -F file=@docs/ejemplos/habitacion-valida.jpg`.
- **Esperado:** tras el 2.º análisis la cabecera dice «2 de 2... Has agotado la cuota de hoy.» y el botón pasa a **«Cuota agotada»** (deshabilitado) con la hora de reinicio «Se renueva el ... · 00:00 UTC.». La API responde `429` con `Retry-After` (segundos hasta medianoche UTC) y `{"error":{"code":"QUOTA_EXCEEDED","message":"...","details":{"limit":2,"used":2,"resets_at":"2026-10-04T00:00:00Z"}}}` (`details` solo con esos tres campos) y **no se llama a Gemini**. Para volver a probar: restablece la cuota (§3).
- **Verificado por el autor:** ✔ Playwright + curl (cuerpo 429 comprobado).
- ☐ OK  ☐ KO  Notas: ______

#### PM-G03 · La cuota de un usuario no afecta a la de otro
- **Valida:** spec 03 CA-15.
- **Precondiciones:** P-02. Dos usuarios: `ana.g03a@example.com` y `ana.g03b@example.com`.
- **Pasos:** 1. Con A (ventana normal) agota la cuota. 2. Con B (ventana de incógnito) entra en `/analyze`. 3. `$PSQL -c "SELECT u.email, c.count FROM moveeasy.usage_counters c JOIN moveeasy.users u ON u.id = c.user_id ORDER BY 1;"`.
- **Esperado:** B ve «0 de 2» y puede analizar; la consulta muestra `count = 2` solo para A.
- **Verificado por el autor:** ✔ Playwright (e2e) y psql.
- ☐ OK  ☐ KO  Notas: ______

#### PM-G04 · Límite por minuto en el análisis
- **Valida:** spec 03 RN-9 (`RATE_LIMIT_ANALYZE_USER`); RN-6 (spec 04).
- **Precondiciones:** **P-03** (`RATE_LIMIT_ANALYZE_USER=2/minute`), sesión demo.
- **Pasos:** en `/analyze` con la foto elegida pulsa **Analizar foto** tres veces seguidas (espera a cada resultado).
- **Esperado:** el 3.er intento: «Demasiados intentos. Espera un poco antes de volver a probar.» y el botón **«Espera N s»** (N ≈ 56, bajando) deshabilitado; Network: `429` `RATE_LIMITED` con `Retry-After`. Pasado ese tiempo vuelve a **Analizar foto**. Este `429` es distinto del de cuota (`QUOTA_EXCEEDED`).
- **Verificado por el autor:** ✔ Playwright (`Espera 56 s` → `Espera 54 s` a los 2 s).
- ☐ OK  ☐ KO  Notas: ______

#### PM-G05 · Reinicio de la cuota al cambiar de día UTC
- **Valida:** spec 03 RN-17 («reinicio por fecha UTC»).
- **Precondiciones:** P-02 y una cuota agotada (PM-G02).
- **Pasos:** 1. `$PSQL -c "UPDATE moveeasy.usage_counters SET usage_date = usage_date - 1;"` (simula el día siguiente). 2. Recarga `/analyze` (o **Refrescar cuota** en el diagnóstico).
- **Esperado:** «0 de 2» y el botón vuelve a **Analizar foto**; sin ninguna tarea programada.
- **Verificado por el autor:** ✔ curl + psql (`used: 1` → `used: 0`).
- ☐ OK  ☐ KO  Notas: ______

---
### Bloque H — Cuenta

#### PM-H01 · Borrado con contraseña incorrecta
- **Valida:** CA-11 (spec 04); spec 03 RN-14 («403, no se borra nada»).
- **Precondiciones:** usuario `ana.h01@example.com` con sesión. (Si repites muchas veces: `$DC restart api-dev`.)
- **Pasos:** 1. `/account` → **Borrar mi cuenta**. 2. En el diálogo «Borrar la cuenta» (el foco está en **Contraseña**) escribe `contraseña-equivocada-1` → **Borrar cuenta**. 3. Network. 4. `$PSQL -c "SELECT email FROM moveeasy.users WHERE email = 'ana.h01@example.com';"`.
- **Esperado:** alerta «La contraseña no es correcta. No se ha borrado nada.»; `DELETE /api/v1/users/me` → `403` `FORBIDDEN`; el diálogo sigue abierto; la fila del usuario sigue en la BD. Tras 5 intentos fallidos, el 6.º (aunque lleve la contraseña correcta) da `429` con `Retry-After` y el botón pasa a «Espera N s»: la contraseña no se puede adivinar con un token robado. Se desbloquea con `$DC restart api-dev`.
- **Verificado por el autor:** ✔ Playwright + psql.
- ☐ OK  ☐ KO  Notas: ______

#### PM-H02 · Borrado correcto: no se puede volver a entrar
- **Valida:** CA-11 (spec 04); spec 03 RN-14.
- **Pasos:** 1. Con `ana.h01@example.com` en `/account` → **Borrar mi cuenta**, contraseña `una-contraseña-larga-123` → **Borrar cuenta**. 2. Intenta entrar de nuevo en `/login` con esas credenciales. 3. `$PSQL -c "SELECT (SELECT count(*) FROM moveeasy.users WHERE email='ana.h01@example.com') AS usuarios;"`.
- **Esperado:** `DELETE` → `204` (con `Set-Cookie` que borra el refresh) y vas a `/login`; el login da «El email o la contraseña no son correctos.»; `usuarios = 0` (sus sesiones y cuota caen en cascada). Puedes volver a registrar ese email.
- **Verificado por el autor:** ✔ Playwright + psql.
- ☐ OK  ☐ KO  Notas: ______

#### PM-H03 · La otra pestaña es expulsada
- **Valida:** CA-11 (spec 04); §10 («usuario borrado con otra pestaña abierta»).
- **Pasos:** 1. Pestaña A y pestaña B con la misma sesión (B en `/`). 2. En A borra la cuenta (PM-H02). 3. Mira B.
- **Esperado:** B pasa a `/login` sola (BroadcastChannel). Variante sin aviso: borra la cuenta por la API (no por la UI) y en B abre `/analyze`: el `refresh` da `401` y la pestaña pasa a `/login`.
- **Verificado por el autor:** ✔ Playwright (ambas variantes).
- ☐ OK  ☐ KO  Notas: ______

---
### Bloque I — Seguridad en el navegador

#### PM-I01 · Flags de la cookie de refresh
- **Valida:** spec 03 RN-13; spec 04 §3.
- **Pasos:** inicia sesión; `F12 → Application → Cookies → http://localhost:3000` (dev) y luego `:3001` (pro).
- **Esperado:** una sola cookie, `refresh_token`: **HttpOnly ✔**, **Path** `/api/v1/auth`, **SameSite** `Lax`, **Max-Age** 604800 (7 días); **Secure**: ✘ en dev, **✔ en pro**. No hay ninguna otra cookie.
- **Verificado por el autor:** ✔ Playwright (dev y pro).
- ☐ OK  ☐ KO  Notas: ______

#### PM-I02 · Ni token ni datos de sesión en el almacenamiento, la URL o `document.cookie`
- **Valida:** CA-3 (spec 04); RN-1.
- **Pasos:** con sesión viva, visita `/`, `/analyze`, `/packing`, `/account`. En cada una: `F12 → Console` → `JSON.stringify({l:{...localStorage}, s:{...sessionStorage}, c:document.cookie, u:location.href})`. Mira también *Application → Local storage / Session storage / IndexedDB*.
- **Esperado:** `{"l":{},"s":{},"c":"","u":"http://localhost:3000/..."}` siempre (la cookie de refresh es HttpOnly: JavaScript no la ve); la URL no contiene `token` ni `eyJ`. El HTML servido tampoco lleva ningún JWT (`curl -s http://localhost:3000/ | grep -c eyJ` → `0`).
- **Verificado por el autor:** ✔ Playwright (5 rutas) y curl.
- ☐ OK  ☐ KO  Notas: ______

#### PM-I03 · Cabeceras de seguridad y CSP (pro)
- **Valida:** CA-13 (spec 04); spec 04 RN-10; spec 00 A4.
- **Precondiciones:** pro arrancado.
- **Pasos:** `curl -s -I http://localhost:3001/login`. En el navegador: `F12 → Network → login (documento) → Headers`.
- **Esperado:** `X-Content-Type-Options: nosniff`; `Referrer-Policy: no-referrer`; `X-Frame-Options: DENY`; `Permissions-Policy: camera=(), microphone=(), geolocation=(), payment=(), usb=(), interest-cohort=()`; `Cross-Origin-Opener-Policy: same-origin`; `Content-Security-Policy: default-src 'self'; script-src 'self' 'nonce-<aleatorio distinto en cada petición>'; style-src 'self'; img-src 'self' blob:; font-src 'self'; connect-src 'self'; object-src 'none'; base-uri 'self'; form-action 'self'; frame-ancestors 'none'` **sin** `unsafe-inline` ni `unsafe-eval`; sin `X-Powered-By`. En la consola del navegador no aparece ninguna violación de CSP al usar la app. En **dev** la CSP añade solo `'unsafe-eval'` y `ws:/wss:` (recarga en caliente).
- **Verificado por el autor:** ✔ curl y Playwright (sin violaciones al iniciar sesión).
- ☐ OK  ☐ KO  Notas: ______

#### PM-I04 · /diagnostics y /health/* no existen en pro
- **Valida:** CA-13 (spec 04).
- **Pasos:** `for p in 3001/diagnostics 3001/health/live 3001/health/ready 3000/diagnostics 3000/health/live; do echo "$p -> $(curl -s -o /dev/null -w '%{http_code}' http://localhost:$p)"; done`. Abre también <http://localhost:3001/diagnostics> en el navegador.
- **Esperado:** `3001/...` → **404** (404 real, no una página «blanda» con 200); `3000/diagnostics` → 200 (redirige a login si no hay sesión) y `3000/health/live` → 200. Con sesión en dev, el menú muestra el enlace **Diagnóstico**; en pro no.
- **Verificado por el autor:** ✔ curl y Playwright (proyecto `pro`).
- ☐ OK  ☐ KO  Notas: ______

#### PM-I05 · Sin source maps públicos en pro
- **Valida:** CA-13 (spec 04); RN-11.
- **Pasos:** en pro, `F12 → Network → JS`: toma la URL de cualquier `_next/static/chunks/*.js` y pide `<url>.map` con `curl -s -o /dev/null -w '%{http_code}' <url>.map`. En *Sources* del navegador no debe verse el árbol de ficheros TypeScript.
- **Esperado:** `404`; los `.js` no terminan en `//# sourceMappingURL=`; `docker run --rm --entrypoint sh moveeasy-web:runtime -c 'find /app/.next/static -name "*.map" | wc -l'` → `0`.
- **Verificado por el autor:** ✔ Playwright y `scripts/web_smoke.sh`.
- ☐ OK  ☐ KO  Notas: ______

#### PM-I06 · El diagnóstico nunca muestra el token completo
- **Valida:** spec 04 §6; OWASP A09.
- **Pasos:** en dev, `/diagnostics` → tarjeta **Sesión**. Selecciona todo el texto de la página (`Ctrl+A`) y compáralo; busca en *Elements* (`Ctrl+F` «eyJ»).
- **Esperado:** se ven `sub`, `exp` (ISO), «Caduca en N s» y el token **enmascarado** (`eyJhbG…xxxx`); no aparece ninguna cadena `eyJ...` de más de 15 caracteres ni la firma.
- **Verificado por el autor:** ✔ Playwright (comprueba el cuerpo de la página) y Vitest.
- ☐ OK  ☐ KO  Notas: ______

#### PM-I07 · El proxy de Next conserva Origin, Cookie y Set-Cookie y la IP real llega a la API
- **Valida:** RN-8 y RN-9 (spec 04); spec 03 RN-10.
- **Pasos:** 1. `curl -s -i -c /tmp/jar -X POST http://localhost:3000/api/v1/auth/login -H 'Origin: http://localhost:3000' -H 'Content-Type: application/json' -d '{"email":"demo@moveeasy.dev","password":"Demo-Mudanza-2026"}'` y mira `set-cookie`. 2. `curl -s -b /tmp/jar -c /tmp/jar -X POST http://localhost:3000/api/v1/auth/refresh -H 'Origin: http://localhost:3000' -o /dev/null -w '%{http_code}\n'`. 3. Intenta falsear tu IP: `curl -s -o /dev/null -X POST http://localhost:3000/api/v1/auth/login -H 'Content-Type: application/json' -H 'X-Forwarded-For: 6.6.6.6' -d '{"email":"demo@moveeasy.dev","password":"mala-contraseña-1"}'` y `docker logs --since 10s moveeasy-dev-api-dev-1 | grep security_event`.
- **Esperado:** 1: `set-cookie: refresh_token=...; HttpOnly; Max-Age=604800; Path=/api/v1/auth; SameSite=lax` (varios `Set-Cookie` se conservan); 2: `200` (la cookie con `Path=/api/v1/auth` viaja de vuelta y el `Origin` pasa el control); 3: la línea `login_failed` muestra `ip=172.18.0.1` (la IP del socket que ve Next: la pasarela de Docker), **no** `6.6.6.6`. Con `TRUSTED_PROXY_HOPS=0` en la API saldría `ip=172.18.0.4` (el contenedor web), es decir, todos los usuarios compartirían IP: por eso compose usa `1`. Un cliente que llame a la API **directamente** (`:8000`) con `X-Forwarded-For: 6.6.6.6` sí aparece como `6.6.6.6` (ver hallazgo H-03, entrada para la Fase B).
- **Verificado por el autor:** ✔ curl y `docker logs` (con hops = 1 y con hops = 0).
- ☐ OK  ☐ KO  Notas: ______

---
### Bloque J — Accesibilidad

#### PM-J01 · Recorrido completo solo con teclado
- **Valida:** CA-14 (spec 04); RN-13.
- **Pasos (sin ratón):** 1. Abre `/login` y recarga. 2. `Tab`: el primer elemento enfocable es el enlace **Saltar al contenido** (en dev, antes puede salir el indicador de Next.js: pulsa `Tab` otra vez; en pro no existe). `Intro` en él: el foco pasa al contenido. 3. `Tab` hasta **Email**, escribe el email; `Tab` → **Contraseña**; `Intro` envía. 4. En **Inicio**, `Tab` por el menú: **Inicio, Analizar habitación, Cajas y materiales, Cuenta** y **Cerrar sesión**. `Intro` en **Cuenta**. 5. En `/account` abre **Borrar mi cuenta** con `Intro`: el foco entra en **Contraseña**, `Tab` y `Mays+Tab` no salen del diálogo, `Esc` lo cierra y el foco vuelve al botón. 6. En `/analyze` elige archivo con teclado (`Intro` en el campo de fichero), el tipo con las flechas del selector y envía con `Intro`.
- **Esperado:** todo se puede hacer sin ratón, en orden lógico; el foco siempre se ve (contorno azul grueso); tras cambiar de página el foco queda en el contenido principal (`<main>`).
- **Verificado por el autor:** ✔ Playwright (skip link, login, navegación, foco en `main`, contorno ≥ 2 px); el diálogo con Vitest y e2e.
- ☐ OK  ☐ KO  Notas: ______

#### PM-J02 · Foco visible
- **Valida:** RN-13 (WCAG 2.4.7).
- **Pasos:** recorre `/login`, `/analyze`, `/packing` con `Tab` y mira cada control (campos, botones, enlaces, `<select>`, `<summary>` de «Ver respuesta cruda»).
- **Esperado:** cada uno muestra un contorno azul de 3 px con separación; ninguno queda sin indicador.
- **Verificado por el autor:** ✔ Playwright (contorno computado `outline-width ≥ 2px` en el elemento enfocado); revisión visual **no verificable** por el autor (requiere ojos humanos en todos los controles).
- ☐ OK  ☐ KO  Notas: ______

#### PM-J03 · Lector de pantalla en login y análisis
- **Valida:** RN-13 (etiquetas, `aria-live`, anuncios).
- **Pasos:** con NVDA (Windows), VoiceOver (macOS) u Orca (Linux): 1. En `/login`, enfoca cada campo: debe leer «Email, campo de edición» / «Contraseña...». 2. Envía el formulario vacío y con credenciales erróneas: el error se anuncia solo. 3. En `/analyze`: al elegir un fichero no permitido se anuncia el error; tras analizar, navega la tabla **Objetos detectados** por celdas (cabeceras de columna y de fila); la vista previa se anuncia como «Vista previa de la foto seleccionada: ...».
- **Esperado:** etiquetas asociadas, errores anunciados (región `aria-live`), tabla con cabeceras, imagen con texto alternativo.
- **Verificado por el autor:** **No verificable por el autor** (no dispone de lector de pantalla). Se verifican los atributos que lo hacen posible: etiquetas (`getByLabel`), `aria-live`, `aria-invalid`, `scope` de cabeceras y `alt` (Playwright/axe).
- ☐ OK  ☐ KO  Notas: ______

#### PM-J04 · Contraste
- **Valida:** CA-14 (contraste AA ≥ 4,5:1).
- **Pasos:** Chrome → `F12 → Lighthouse → Accessibility` en `/login`, `/`, `/analyze` (con resultados), `/packing`, `/account` y `/diagnostics`; o la extensión **axe DevTools**.
- **Esperado:** puntuación de accesibilidad 100 y cero fallos de «Contrast».
- **Verificado por el autor:** ✔ `@axe-core/playwright` con las etiquetas WCAG 2 A/AA (incluye contraste) en todas las pantallas: 0 violaciones *serious/critical*. Lighthouse no se ejecutó.
- ☐ OK  ☐ KO  Notas: ______

#### PM-J05 · Zoom al 200 %
- **Valida:** RN-13.
- **Pasos:** en `/login`, `/analyze` y `/packing`: `Ctrl +` hasta el 200 % (o ventana de 640 px de ancho).
- **Esperado:** sin scroll horizontal de página (las tablas largas hacen scroll dentro de su caja); nada se solapa; los botones siguen alcanzables.
- **Verificado por el autor:** ✔ Playwright (login a 640 px: sin desbordamiento); `/analyze` y `/packing` por revisión del CSS (tablas en contenedores con `overflow-x-auto`), no medidos en navegador.
- ☐ OK  ☐ KO  Notas: ______

#### PM-J06 · Resultados de axe por pantalla
- **Valida:** CA-14 (spec 04).
- **Pasos:** con dev arrancado: `make e2e ARGS="e2e/a11y.spec.ts"` (o, sin tocar límites, `cd frontend && npx playwright test --project=dev e2e/a11y.spec.ts`). Los tests de componente: `make web-test ARGS="src/features --coverage.enabled=false"` (una ejecución filtrada incumpliría el umbral de cobertura, por eso se desactiva).
- **Esperado:** pasan todos; ninguna pantalla (`/login`, `/register`, `/`, `/account` también con el diálogo abierto, `/packing`, `/diagnostics`, `/analyze` con vista previa y con resultados) tiene violaciones *serious* o *critical*.
- **Verificado por el autor:** ✔ ejecutado (6 pruebas e2e + axe en cada test de componente).
- ☐ OK  ☐ KO  Notas: ______

#### PM-J07 · `prefers-reduced-motion`
- **Valida:** RN-13.
- **Pasos:** DevTools → `Ctrl+Shift+P` → «Show Rendering» → *Emulate CSS media feature prefers-reduced-motion: reduce*; recarga `/login`. En *Elements* selecciona `<body>` → *Computed* → `animation-duration`.
- **Esperado:** `0.01ms` (la hoja de estilos anula animaciones y transiciones).
- **Verificado por el autor:** ✔ Playwright.
- ☐ OK  ☐ KO  Notas: ______

---
### Bloque K — Dev frente a pro

#### PM-K01 · Diferencias dev / pro
- **Valida:** spec 04 RN-15; deployment §3 y CA-3.
- **Precondiciones:** dev y pro arrancados (P-06 para pro).
- **Pasos y esperado** (comprueba cada fila):

| Qué | Cómo comprobarlo | dev (3000 / 8000) | pro (3001 / 8080) |
|---|---|---|---|
| Frontend | Abrir la URL | `next dev` con recarga | imagen de producción (`standalone`) |
| Proveedor de visión | PM-E01 / PM-E06 | *fake*: siempre 5 objetos / 3.20 m³ en el salón | Gemini real (con clave válida); con clave falsa, `VISION_UNAVAILABLE` |
| `/diagnostics` | `curl -s -o /dev/null -w '%{http_code}' <url>/diagnostics` | 200 (privada) | **404** |
| `/health/*` en el frontend | `curl <url>/health/live` | 200 | **404** |
| `/docs` y `/openapi.json` de la API | `curl :8000/docs` / `:8080/docs` | 200 | **404** |
| Logs de la API | `docker logs moveeasy-dev-api-dev-1 \| tail -3` y `moveeasy-pro-api-pro-1` | legibles (`07:39:24 INFO moveeasy.security: ...`) | JSON (`{"timestamp": ..., "level": ...}`) |
| CSP | `curl -sI <url>/login \| grep -i content-security` | + `'unsafe-eval'` y `ws:` | estricta, sin `unsafe-*` |
| Cookie de refresh | PM-I01 | sin `Secure` | `Secure` |
| Usuario demo | `make seed-demo` | existe | **no existe** (el comando se niega: `make seed-demo ENV=pro` falla) |
| Contenedor | `docker inspect -f '{{.Config.User}} {{.HostConfig.ReadonlyRootfs}}' moveeasy-pro-web-pro-1` | — | `node true` (no-root, sistema de ficheros de solo lectura) |

- **Verificado por el autor:** ✔ cada fila (curl, docker, Playwright).
- ☐ OK  ☐ KO  Notas: ______

### Bloque L — Controles de coste del análisis (spec 03b)

**Ayudas del bloque** (pégalas una vez en la terminal; usan `$DC` y `$PSQL` de §1). Cada análisis consume
cuota de **usuario** y, si el usuario no tiene override, también del contador **global**:

```bash
API=http://localhost:3000/api/v1; PW='una-contraseña-larga-123'
reg()  { curl -s -o /dev/null -w 'registro %{http_code}\n' -X POST $API/auth/register -H 'Content-Type: application/json' -d "{\"email\":\"$1\",\"password\":\"$PW\"}"; }
tok()  { curl -s -X POST $API/auth/login -H 'Content-Type: application/json' -d "{\"email\":\"$1\",\"password\":\"$PW\"}" | python3 -c "import sys,json;print(json.load(sys.stdin)['access_token'])"; }
an()   { curl -s -i -X POST $API/rooms/analyze -H "Authorization: Bearer $(tok $1)" -F room_type=salon -F file=@docs/ejemplos/habitacion-valida.jpg | tr -d '\r' | grep -iE '^HTTP|^retry-after|^\{' | cut -c1-300; }
me()   { curl -s $API/users/me -H "Authorization: Bearer $(tok $1)" | python3 -c "import sys,json;d=json.load(sys.stdin)['analysis_quota'];print('cuota', d['used'],'de',d['limit'])"; }
counters() { $PSQL -At -c "SELECT 'usuario '||u.email||' '||c.count FROM moveeasy.usage_counters c JOIN moveeasy.users u ON u.id=c.user_id ORDER BY 1;" -c "SELECT 'global '||usage_date||' '||count FROM moveeasy.global_usage_counters;"; }
```

> **Aviso:** el límite por IP de `POST /rooms/analyze` (10 por minuto, `RATE_LIMIT_ANALYZE`) también aplica aquí. Si
> una petición da `429` con `{"code":"RATE_LIMITED"}` (y no `ANALYSIS_CAPACITY_REACHED` ni `QUOTA_EXCEEDED`)
> espera 60 s: no es un fallo del caso. Entre casos, restablece los contadores (§3) y usa emails distintos.

#### PM-L01 · Cuota por defecto
- **Valida:** spec 03b RN-1, RN-6, CA-1.
- **Precondiciones:** **P-08** (cuota por defecto 2, tope global 100). Contadores a cero.
- **Pasos:** 1. `reg ana.l01@example.com; me ana.l01@example.com`. 2. `an ana.l01@example.com` dos veces. 3. `me ana.l01@example.com; an ana.l01@example.com`. 4. `counters`. 5. En el navegador, entra con ese usuario y abre `/analyze`.
- **Esperado:** `cuota 0 de 2`; los dos análisis dan `200`; después `cuota 2 de 2` y el tercero `429` con `Retry-After` (segundos hasta medianoche UTC) y `{"error":{"code":"QUOTA_EXCEEDED","message":"...","details":{"limit":2,"used":2,"resets_at":"2026-10-04T00:00:00Z"}}}`. `counters`: `usuario ana.l01@example.com 2` y `global <hoy> 2` (el usuario sin override también consume el tope global). En la web: «2 de 2 análisis usados hoy. Has agotado la cuota de hoy.» y el botón **Cuota agotada** deshabilitado.
- **Verificado por el autor:** ✔ curl + psql + Playwright.
- ☐ OK  ☐ KO  Notas: ______

#### PM-L02 · Override de un usuario (y bajar el límite por debajo de lo usado)
- **Valida:** spec 03b RN-1, RN-7, RN-8, RN-9, CA-1, CA-4, CA-7.
- **Precondiciones:** **P-09** (cuota por defecto 5, tope global 2). Contadores a cero. Usuarios `ana.l02a@example.com` (sin override) y `ana.l02b@example.com`.
- **Pasos:** 1. `reg` de los dos. 2. `make set-quota EMAIL=ana.l02b@example.com LIMIT=8`. 3. `me ana.l02b@example.com` y tres veces `an ana.l02b@example.com`; luego `me` y `counters`. 4. `me ana.l02a@example.com`. 5. `make set-quota EMAIL=ana.l02b@example.com LIMIT=2`; `me ana.l02b@example.com; an ana.l02b@example.com; counters`. 6. En la web, entra con B y mira la cuota. 7. `make set-quota EMAIL=ana.l02b@example.com CLEAR=1; me ana.l02b@example.com`. 8. `$PSQL -c "SELECT email, analysis_quota_override FROM moveeasy.users ORDER BY created_at;"`.
- **Esperado:** el comando imprime «Override de cuota del usuario <uuid>: anterior=ninguno, nuevo=8» (sin el email) y, en el mismo terminal, una línea JSON `security_event event=quota_override_changed ip=cli user_id=<uuid> previous=none new=8` (cada cambio deja una así: `previous=8 new=2`, `previous=2 new=none`; nunca el email ni contraseñas). B: `cuota 0 de 8`, tres `200`, `cuota 3 de 8`; `counters` solo muestra `usuario ana.l02b@example.com 3` y **ninguna fila global** (con override no se consume el tope). A: `cuota 0 de 5` (valor por defecto). Con `LIMIT=2`: `cuota 3 de 2`, el análisis da `429 QUOTA_EXCEEDED` con `details` `limit 2, used 3` y los contadores no cambian ni son negativos; la web muestra «3 de 2 análisis usados hoy. Has agotado la cuota de hoy.». Con `CLEAR=1`: «anterior=2, nuevo=eliminado (usa el valor por defecto)» y `cuota 3 de 5`. Fuera de rango o email inexistente: `make set-quota EMAIL=ana.l02b@example.com LIMIT=5000` → `set-quota: el límite debe estar entre 0 y 1000`; `make set-quota EMAIL=nadie@example.com LIMIT=1` → `set-quota: no existe ningún usuario con ese email (no se ha cambiado nada)` (ambos con código de salida 1 y sin eco del email).
- **Verificado por el autor:** ✔ curl + psql + `make set-quota` + Playwright.
- ☐ OK  ☐ KO  Notas: ______

#### PM-L03 · Tope global agotado
- **Valida:** spec 03b RN-3, RN-4, RN-13, CA-3, CA-4, CA-8, CA-9.
- **Precondiciones:** **P-09** (cuota por defecto 5, tope global 2). Contadores a cero (incluido el global). Usuarios `ana.l03a`, `ana.l03b` y `ana.l03c@example.com`.
- **Pasos:** 1. `reg` de los tres. 2. `an ana.l03a@example.com; an ana.l03b@example.com; counters`. 3. `me ana.l03c@example.com; an ana.l03c@example.com`. 4. Comprueba que la respuesta no revela el tope: `curl -s -X POST $API/rooms/analyze -H "Authorization: Bearer $(tok ana.l03c@example.com)" -F room_type=salon -F file=@docs/ejemplos/habitacion-valida.jpg` y mira las claves de `error`. 5. `counters`. 6. En la web, entra con C, `/analyze`, elige `docs/ejemplos/habitacion-valida.jpg` y pulsa **Analizar foto**; después recarga la página. 7. `an ana.l03a@example.com` (A aún tiene cuota propia). 8. `make set-quota EMAIL=ana.l03c@example.com LIMIT=3; an ana.l03c@example.com; me ana.l03c@example.com; counters` (si sale `RATE_LIMITED`, espera 60 s y repite solo el `an`).
- **Esperado:** A y B dan `200` y `counters` muestra `global <hoy> 2`. C ve `cuota 0 de 5` pero su análisis da `429` con `Retry-After` y `{"error":{"code":"ANALYSIS_CAPACITY_REACHED","message":"El servicio de análisis está al máximo por hoy. Vuelve mañana."}}`: el objeto `error` solo tiene `code` y `message` (ni `details` ni el valor del tope) y `counters` no cambia (C sin consumir). En la web aparece la alerta «El servicio de análisis está al máximo por hoy, vuelve mañana» y el botón pasa a **No disponible hoy** (deshabilitado, **sin** cuenta atrás «Espera N s»); tras recargar vuelve **Analizar foto** (el tope puede liberarse si otro análisis se devuelve). A también recibe `ANALYSIS_CAPACITY_REACHED`. Con el override de C (`LIMIT=3`): su análisis da `200`, `cuota 1 de 3` y el contador global **sigue en 2**.
- **Verificado por el autor:** ✔ curl + psql + `make set-quota` + Playwright.
- ☐ OK  ☐ KO  Notas: ______

#### PM-L04 · Modo emergencia (ambas variables a 0)
- **Valida:** spec 03b RN-2, RN-11, RN-13, CA-2, CA-5, CA-8, CA-9.
- **Precondiciones:** **P-10** (`ANALYSIS_DAILY_QUOTA_PER_USER=0`, `ANALYSIS_GLOBAL_DAILY_CAP=0`). Contadores a cero. Usuarios `ana.l04a@example.com` (sin override) y `ana.l04b@example.com`.
- **Pasos:** 1. `reg` de los dos. 2. `me ana.l04a@example.com; an ana.l04a@example.com; counters`. 3. En la web, entra con A: mira `/` y `/analyze`. 4. `make set-quota EMAIL=ana.l04b@example.com LIMIT=2; me ana.l04b@example.com; an ana.l04b@example.com | head -1; counters`. 5. `an ana.l04a@example.com | head -1`. 6. `make set-quota EMAIL=ana.l04b@example.com CLEAR=1; an ana.l04b@example.com | head -1`.
- **Esperado:** A: `cuota 0 de 0` y el análisis da `403` con `{"error":{"code":"ANALYSIS_NOT_ENABLED","message":"El análisis no está habilitado para tu cuenta."}}` (sin `Retry-After` ni `details`); `counters` no devuelve ninguna fila y no se llama a Gemini. En la web, `/` y `/analyze` dicen «El análisis no está habilitado para tu cuenta.» **sin** «0 de 0» ni barra de progreso, y el botón es **Análisis no habilitado** (deshabilitado). B con override 2: `cuota 0 de 2`, `200`, y `counters` solo muestra su fila de usuario (el tope global ni se toca). A sigue con `403`. Tras `CLEAR=1`, B vuelve a `403`. No hace falta reiniciar nada: el override se lee en cada petición.
- **Verificado por el autor:** ✔ curl + psql + `make set-quota` + Playwright.
- ☐ OK  ☐ KO  Notas: ______

#### PM-L05 · Bloqueo individual (override 0)
- **Valida:** spec 03b RN-2, RN-8, caso límite «override 0», CA-2.
- **Precondiciones:** **P-08** (cuota por defecto 2, tope global 100). Contadores a cero. Usuarios `ana.l05a@example.com` (normal) y `ana.l05b@example.com` (a bloquear).
- **Pasos:** 1. `reg` de los dos. 2. `make set-quota EMAIL=ana.l05b@example.com LIMIT=0`. 3. `me ana.l05b@example.com; an ana.l05b@example.com; counters`. 4. En la web, entra con B y abre `/analyze`. 5. `me ana.l05a@example.com; an ana.l05a@example.com | head -1; me ana.l05a@example.com`. 6. `make set-quota EMAIL=ana.l05b@example.com CLEAR=1; me ana.l05b@example.com; an ana.l05b@example.com | head -1`.
- **Esperado:** el evento de auditoría trae `previous=none new=0`. B: `cuota 0 de 0` y `403 ANALYSIS_NOT_ENABLED`; `counters` sin filas (nada consumido, sin llamar a Gemini); en la web «El análisis no está habilitado para tu cuenta.» y botón **Análisis no habilitado** deshabilitado. A no se ve afectada (`0 de 2` → `200` → `1 de 2`). Con `CLEAR=1` el evento trae `previous=0 new=none` y B vuelve a `0 de 2` y analiza (`200`).
- **Verificado por el autor:** ✔ curl + psql + `make set-quota` + Playwright.
- ☐ OK  ☐ KO  Notas: ______

#### PM-L06 · Pro no arranca sin las dos variables de coste
- **Valida:** spec 03b CA-6.
- **Precondiciones:** no hace falta levantar pro. Si ya tienes un `.env.pro` tuyo, **no lo toques**: trabaja con una copia (`cp .env.pro /tmp/env.pro.mio`) y restáuralo al final. Usa solo valores falsos.
- **Pasos:** 1. Crea `.env.pro` con `POSTGRES_PASSWORD`, `DATABASE_URL`, `GEMINI_API_KEY`, `ALLOWED_ORIGINS` y `JWT_SECRET` (falsos) y **sin** `ANALYSIS_*`; `chmod 600 .env.pro; make pro`. 2. Añade `ANALYSIS_DAILY_QUOTA_PER_USER=0` y repite `make pro`. 3. Añade `ANALYSIS_GLOBAL_DAILY_CAP=0`: el chequeo previo ya pasa (para no levantar pro de verdad: `make pro DOCKER=true`). 4. Borra el `.env.pro` de prueba. 5. Sin Make, la imagen de pro (`docker build -t moveeasy:ci .`): `docker run --rm -e APP_ENV=pro -e DATABASE_URL=postgresql://u:pw-falsa@db.invalid:5432/x -e GEMINI_API_KEY=AIza-falsa -e ALLOWED_ORIGINS=http://localhost:3000 -e JWT_SECRET=un-secreto-falso-de-al-menos-treinta-y-dos-bytes-0123456789 moveeasy:ci; echo "codigo=$?"`; repítelo añadiendo `-e ANALYSIS_DAILY_QUOTA_PER_USER=-1 -e ANALYSIS_GLOBAL_DAILY_CAP=abc`.
- **Esperado:** 1. `Faltan en .env.pro: ANALYSIS_DAILY_QUOTA_PER_USER ANALYSIS_GLOBAL_DAILY_CAP` y salida distinta de 0. 2. `Faltan en .env.pro: ANALYSIS_GLOBAL_DAILY_CAP`. 3. Pasa el chequeo (`0` es un valor válido: modo emergencia). 5. La app termina con `codigo=1` y `ConfigurationError: Configuración inválida: con APP_ENV=pro son obligatorias: ANALYSIS_DAILY_QUOTA_PER_USER, ANALYSIS_GLOBAL_DAILY_CAP`; con los valores inválidos, `ANALYSIS_DAILY_QUOTA_PER_USER: valor inválido (greater_than_equal); ANALYSIS_GLOBAL_DAILY_CAP: valor inválido (int_parsing)`. Ningún mensaje contiene los valores introducidos. (El CI repite la prueba con `scripts/docker_smoke.sh`, paso 4/5.)
- **Verificado por el autor:** ✔ `make pro` con un `.env.pro` temporal falso (ya borrado) y `docker run` con la imagen runtime.
- ☐ OK  ☐ KO  Notas: ______

---
## 5. Registro de resultados y hallazgos

### 5.1 Plantilla de registro (copia esta tabla en tu informe)

| Campo | Valor |
|---|---|
| Fecha | ____-__-__ |
| Probador | ______ |
| Entorno | ☐ dev  ☐ pro (☐ Gemini fake  ☐ Gemini real) |
| Navegador y versión | ______ |
| Sistema operativo | ______ |
| Commit (`git rev-parse --short HEAD`) | ______ |
| Preparaciones aplicadas (P-xx) | ______ |

| Caso | Resultado | Notas |
|---|---|---|
| PM-A01 … PM-L06 | ☐ OK  ☐ KO  ☐ N/A  ☐ No ejecutable | |

### 5.2 Tabla de hallazgos

Los hallazgos H-01 … H-09 los encontró el autor al ejecutar la guía y ya están registrados. Añade debajo los
tuyos.

| ID | Descripción | Gravedad | Caso asociado | Estado |
|---|---|---|---|---|
| H-01 | **Bug del frontend (corregido):** con React `StrictMode` (dev) el efecto de «foco al navegar» se ejecutaba dos veces al cargar y movía el foco a `<main>` sin que nadie navegara: la primera pulsación de `Tab` no llegaba al *skip link*. Lo detectó el e2e de teclado. Corregido comparando con la ruta anterior; hay test de componente | Media (accesibilidad) | PM-J01 | **Corregido** (commit del e2e) |
| H-02 | **Backend:** `POST /auth/register` devuelve el mismo `422 VALIDATION_ERROR` para un email inválido y para una contraseña común o débil. La lista de contraseñas comunes solo la conoce el servidor, así que el cliente no puede explicar el motivo exacto («revisa el email y elige una contraseña menos común»). Mejora posible: un código o `details.reason` por motivo, sin datos del usuario | Baja (UX) | PM-B03 | Abierto (decidir si se cambia el contrato) |
| H-03 | **Riesgo para la Fase B:** con `TRUSTED_PROXY_HOPS=1` la API toma la **última** entrada de `X-Forwarded-For`; quien llame a la API **directamente** (`:8000`/`:8080`, sin pasar por Next) puede falsear su IP y esquivar los límites por IP (se comprobó con `curl` y `X-Forwarded-For: 6.6.6.6`). Local: aceptable (puertos solo en `127.0.0.1`). En la nube, la API no debe ser alcanzable desde fuera salvo a través del frontend (o hay que fijar los saltos según la cadena real: Google Front End añade una entrada más, así que con Next en Cloud Run habrá que revisar `WEB_TRUSTED_PROXY_HOPS` y `TRUSTED_PROXY_HOPS`) | Alta para Fase B | PM-I07 | Abierto (Fase B) |
| H-04 | **Hallazgo de diseño:** Next.js **no añade** la IP del cliente a `X-Forwarded-For` (ni con *route handler* ni con `rewrites`) y reenvía el que mande el navegador, falsificable. Se resolvió con un hook de precarga (`server-hooks/client-ip.cjs`) y reconstruyendo la cabecera en el proxy | Alta (resuelto) | PM-I07 | **Resuelto** |
| H-05 | **Cadena de suministro:** `npm audit` marca `braces` (vía `eslint-config-next`, solo herramientas de lint, no va en la imagen) como *high* en **todas** sus versiones y no existe parche; `npm audit fix --force` propone bajar a `eslint-config-next@14`. El CI bloquea por dependencias de producción (`--omit=dev`, 0 vulnerabilidades) y audita las de desarrollo sin bloquear. Revisar cuando haya versión corregida | Media (aceptado) | — | Aceptado |
| H-06 | **Backend:** el OpenAPI de la API documenta el `422` como `HTTPValidationError` (el esquema por defecto de FastAPI), pero la API devuelve el sobre común `{"error":{"code","message"}}`. Los tipos generados con `openapi-typescript` no reflejan esos errores; el cliente no depende de ellos (lee el sobre real) | Baja | PM-B03 | Abierto |
| H-07 | El proveedor *fake* de dev ignora la imagen: cualquier foto da el mismo resultado por tipo de habitación; no sirve para probar «foto que no es una habitación» (solo con Gemini real) | Baja (limitación conocida) | PM-E04 | Aceptado |
| H-08 | **Limitación:** la interfaz se renderiza en el cliente: el HTML inicial solo trae «Cargando…» hasta que React hidrata (la sesión necesita el navegador). Sin JavaScript no hay contenido; las pantallas son privadas, así que se acepta | Baja | PM-J01 | Aceptado |
| H-09 | **Solo dev:** el indicador de Next.js (`<nextjs-portal>`) recibe el foco antes del *skip link* con la primera tecla `Tab`; no existe en la imagen de producción | Informativa | PM-J01 | Aceptado |
| H-11 | **Spec 03b:** si el tope global y la cuota propia del usuario están agotados a la vez, el servidor responde `ANALYSIS_CAPACITY_REACHED` (se reserva primero el global), no `QUOTA_EXCEEDED`. Es coherente con la spec (orden global y luego usuario) pero conviene saberlo al interpretar un `429` | Informativa | PM-L03 | Aceptado |
| H-12 | **Spec 03b:** con `ANALYSIS_GLOBAL_DAILY_CAP=0` y una cuota por defecto mayor que 0, los usuarios sin override reciben `429 ANALYSIS_CAPACITY_REACHED` (no `403`): el `403` se reserva a la cuota efectiva 0 de la cuenta. El modo emergencia (ambas a 0) da `403` | Informativa | PM-L04 | Aceptado (decisión de diseño) |
| H-13 | **UX:** tras bajar un override por debajo del uso (RN-7) el panel muestra «3 de 2 análisis usados hoy»: es correcto (no hay negativos) pero poco elegante. Mejora posible: acotar el texto a «límite alcanzado» | Baja | PM-L02 | Abierto (cosmético) |
| H-14 | **Guía:** el límite por IP (10 análisis por minuto) puede dar un `RATE_LIMITED` ajeno al caso al encadenar varios análisis seguidos desde la misma terminal; se avisa en el bloque L | Informativa | PM-L03 | Aceptado |
| H-10 | `make e2e` deja la API de dev con los límites relajados (registro, refresh, análisis; cuota 3) hasta que se ejecute `make dev`. Está documentado en el propio objetivo y en el README | Informativa | — | Aceptado |

## 6. Trazabilidad

Leyenda: **PM-xx** = caso manual de esta guía; **Auto** = lo cubren los tests automáticos del repo (`pytest`,
`vitest`, `e2e`), sin paso manual útil; **NVL** = no verificable en local (queda para la Fase B).

### Spec 03b — Controles de coste

| Criterio | Casos / cobertura |
|---|---|
| CA-1 cuota por defecto y override por usuario | PM-L01, PM-L02; Auto (pytest) |
| CA-2 cuota efectiva 0: `403 ANALYSIS_NOT_ENABLED` sin llamar a Gemini | PM-L04, PM-L05; Auto (pytest) |
| CA-3 el tope global no se supera ni con concurrencia | PM-L03; Auto (concurrencia con Postgres real, pytest) |
| CA-4 un usuario con override no consume ni sufre el tope | PM-L02, PM-L03, PM-L04 |
| CA-5 modo emergencia: solo analizan los usuarios con override | PM-L04 |
| CA-6 pro sin alguna de las dos variables no arranca y la nombra | PM-L06; Auto (pytest, `docker_smoke.sh`) |
| CA-7 `set-quota` fija, cambia y elimina; auditoría; rechaza email inexistente y valores fuera de rango | PM-L02, PM-L05; Auto (pytest) |
| CA-8 `/users/me` muestra la cuota efectiva sin exponer el tope | PM-L02, PM-L03, PM-L04; Auto (pytest) |
| CA-9 el frontend muestra los mensajes nuevos y deshabilita el botón | PM-L03, PM-L04, PM-L05; Auto (vitest) |
| CA-10 `lint-imports` y cobertura | Auto (`make lint`, `make test`) |

### Spec 04 — Frontend

| Criterio | Casos / cobertura |
|---|---|
| CA-1 `make dev` y `make pro` operativos | PM-A01, PM-K01 |
| CA-2 registro, login, página privada y logout | PM-B01, PM-B04, PM-C03, PM-D01 |
| CA-3 sin token/datos de sesión en almacenamiento | PM-I02, PM-I01 |
| CA-4 recarga restaura la sesión; tras logout, anónimo | PM-C01, PM-C03 |
| CA-5 dos pestañas recargadas a la vez | PM-C05 |
| CA-6 refresh doble del diagnóstico | PM-C06 |
| CA-7 análisis fake (dev) y Gemini real (pro); errores por código | PM-E01…E06; Gemini real: PM-E07 (**NVL**: sin clave) |
| CA-8 packing desde análisis y manual | PM-F01, PM-F02, PM-F03, PM-F04 |
| CA-9 cuota visible, baja y agotada | PM-G01, PM-G02 |
| CA-10 cuenta atrás tras los intentos de login | PM-B06 |
| CA-11 borrado de cuenta (contraseña, no volver a entrar, otras pestañas) | PM-H01, PM-H02, PM-H03, PM-C04 |
| CA-12 rutas privadas y `next` externo | PM-D01, PM-D02 |
| CA-13 pro: `/diagnostics` 404, cabeceras, CSP, sin *source maps* | PM-I03, PM-I04, PM-I05 |
| CA-14 axe, teclado, contraste | PM-J01…J07 (lector de pantalla PM-J03: **NVL** por el autor) |
| CA-15 lint, tsc, cobertura ≥ 80 % en `lib/`, build, `npm audit`, `docker build`, Trivy en el CI | Auto (job `web`). Trivy: **NVL** local (se ejecuta en GitHub Actions) |
| CA-16 imagen web no-root y `standalone` | PM-K01; Auto (`scripts/web_smoke.sh`) |
| CA-17 esta guía | este documento |
| CA-18 README | Auto (`tests/architecture`) |

### Spec 03 — Autenticación

| Criterio | Casos / cobertura |
|---|---|
| CA-1 flujo extremo a extremo | PM-B01, PM-B04, PM-C01, PM-C03 |
| CA-2 los endpoints de las specs 01/02 devuelven 401 sin token | PM-D03 |
| CA-3 aislamiento por usuario | PM-G03, PM-H01 |
| CA-4 reutilización de refresh revoca la familia | PM-C06 |
| CA-5 token con `alg=none`, firma alterada, `aud`/`iss` erróneos o caducado | Auto (pytest). Manual parcial: PM-D03 (token basura → 401) |
| CA-6 sin contraseñas ni tokens en logs | Auto (pytest). Manual parcial: PM-I07 (`docker logs`), PM-E06 |
| CA-7 el 6.º login fallido da 429 con `Retry-After` | PM-B06 |
| CA-8 pro sin `JWT_SECRET` no arranca | Auto (pytest, `docker_smoke.sh`) |
| CA-9 `lint-imports` | Auto (`make lint`) |
| CA-10 cobertura y CI | Auto |
| CA-11 `make dev` en limpio < 2 min con migraciones | PM-A01 |
| CA-12 README y usuario de prueba solo en dev | PM-A01, PM-K01 |
| CA-13 tablas en esquema no expuesto con RLS (Supabase) | **NVL**: es de Supabase; en el Postgres local solo se comprueba que el RLS está activado (`$PSQL -c "SELECT relname, relrowsecurity FROM pg_class WHERE relnamespace = 'moveeasy'::regnamespace AND relkind = 'r';"`). Pendiente a mano antes de la Fase B |
| CA-14 la cuota diaria no se supera (ni en concurrencia) | PM-G02; Auto (concurrencia, pytest) |
| CA-15 `/users/me` informa de la cuota; independiente por usuario | PM-G01, PM-G03 |

### Spec 02 — Cajas y materiales

| Criterio | Casos / cobertura |
|---|---|
| CA-01…CA-14, CA-20, CA-21 (dominio, reglas y datos) | Auto (pytest). Manual: PM-F04 comprueba coherencia de cifras |
| CA-15 el volumen del catálogo manda | Auto (pytest). Manual: PM-F01 |
| CA-16 clave inexistente | PM-F05 |
| CA-17 `otro` fuera de [0,01, 3,00] o ausente | PM-F03 (cliente), Auto (servidor) |
| CA-18 claves repetidas se fusionan; > 50 error | PM-F03 (cantidad), Auto |
| CA-19 etiquetas duplicadas | PM-F03 (cliente), Auto (servidor) |
| CA-22 respuesta con esquema §8 | PM-F01, PM-F02 |
| CA-23 códigos HTTP de los casos límite | PM-F03, PM-F05, Auto |
| CA-24 ningún error con trazas ni clases internas | PM-F05, PM-E05, PM-A03 |

### Spec 01 — Análisis de habitación

| Criterio | Casos / cobertura |
|---|---|
| CA-01…CA-12 (dominio) | Auto (pytest). Manual: PM-E01 (totales y niveles) |
| CA-13 `ImageInput` rechaza vacío, > 10 MB, MIME no permitido, firma distinta | PM-E02, PM-E03, PM-E05 |
| CA-14, CA-18 catálogo y arranque | Auto (pytest) |
| CA-15…CA-17 caso de uso | Auto (pytest). PM-E06 muestra que el error del proveedor se propaga por código |
| CA-19 el saneador quita EXIF y limita a 2048 px | Auto (pytest). Manual opcional: subir una foto con GPS y comprobar que no sale |
| CA-20 adaptador de Gemini | Auto (pytest). Con Gemini real: PM-E07 (**NVL**) |
| CA-21 petición válida con *fake* → 200 | PM-E01 |
| CA-22 códigos de los casos límite | PM-E02, PM-E03, PM-E05 |
| CA-23 ningún error con trazas ni mensajes del proveedor | PM-E05, PM-E06 |
| CA-24 ningún log con bytes de imagen ni API key | Auto (pytest). Manual parcial: PM-E06 (`docker logs`) |

### Spec 00 — Plataforma

| Criterio | Casos / cobertura |
|---|---|
| A1 `GET /health` | PM-A02 |
| A2 `ALLOWED_ORIGINS=*` no arranca | Auto (pytest) |
| A3 `/docs` 404 en pro | PM-D04, PM-K01 |
| A4 cabeceras de seguridad | PM-I03 |
| A5 `get_settings()` una sola vez | Auto (pytest) |
| A6 test de arquitectura | Auto (`lint-imports`) |
| A7 push ejecuta lint + tests + build en verde | **NVL**: requiere GitHub Actions |
| A8 merge a `main` despliega a Cloud Run | **NVL**: Fase B |
| A9 sin claves JSON ni `.env` en el repo ni en los secretos | **NVL** para los secretos de GitHub; el repo se comprueba con `git ls-files \| grep -E '(^\|/)\.env'` (solo debe salir `.env.example`) |

### Deployment

| Criterio | Casos / cobertura |
|---|---|
| CA-1 `make dev` < 2 min | PM-A01 |
| CA-2 `make dev` sin conexión (fake) | PM-E01 (con la red desconectada tras descargar las imágenes) |
| CA-3 `make pro`: sin reload, `/docs` 404, logs JSON, no-root | PM-D04, PM-K01 |
| CA-4 pro sin variable obligatoria sale con código ≠ 0 y la nombra | Auto (`docker_smoke.sh`). Manual: quita `JWT_SECRET` de `.env.pro` y `make pro` |
| CA-5 `make test` y umbral de cobertura | Auto |
| CA-6 CI | **NVL** (GitHub Actions) |
| CA-7, CA-8, CA-11, CA-13, CA-14 (Fase B) | **NVL**: despliegue a Cloud Run, WIF, regiones, Gemini real |
| CA-9 `lint-imports` | Auto (`make lint`) |
| CA-10 README | Auto |
| CA-12 pgvector (diferido) | Diferido a la spec de RAG |

**Criterios no verificables en local (para la Fase B):** RLS y esquema no expuesto en Supabase (spec 03 CA-13);
GitHub Actions y Trivy (CI); despliegue a Cloud Run, Workload Identity Federation y regiones (deployment
CA-7, CA-8, CA-11); Gemini real (PM-E07, deployment CA-13); lector de pantalla (PM-J03); y los
`TRUSTED_PROXY_HOPS`/`WEB_TRUSTED_PROXY_HOPS` reales de la cadena de proxies de Cloud Run (H-03).
