# Spec 03c — Control de registro (cerrado/abierto), captcha y alta de usuarios por script

| | |
|---|---|
| **Versión** | 1.1 (mapeada al repo, lista para implementar) |
| **Depende de** | 03 (auth y registro), 03b (cuotas por usuario, tope global y overrides), 04 (frontend), 05a (modo pro con Supabase) |
| **Habilita** | Pruebas con túnel HTTPS en pro con riesgo controlado, y la futura apertura pública (Fase B) |
| **Fuera de alcance** | Invitaciones por código, verificación de email, recuperación de contraseña, captcha en login, panel de administración, cambio de modo en caliente desde la API |
| **Metodología** | SDD: esta spec manda. Código y tests se derivan de ella. |

> Escrita **sin conocer los nombres reales del código**. Los marcados *(orientativo)* se mapean en la sección 16 antes de codificar.

---

## 0. Instrucciones para el implementador (Claude Code)

1. Verifica que 03, 03b y 05a están implementadas. Analiza el repo y completa la **sección 16 (Mapeo)** antes de escribir código.
2. **Reutiliza**: caso de uso de registro y hashing de 03, módulo de cuotas de 03b (default y override por usuario), rate limiting, settings, composition root, convención de errores, Makefile dev/pro de 05a.
3. Si algo contradice el código existente, **no improvises**: documenta la divergencia y propón la alternativa mínima.
4. Commits pequeños según la sección 14. Tests junto al código. **No uses el servicio real de captcha en tests ni en CI.**
5. Reglas de capas (innegociables): `domain` y `application` no importan FastAPI, SQLAlchemy, httpx ni ningún SDK de proveedor de captcha.

## 1. Objetivo

Controlar **quién puede crear cuenta** con un interruptor simple y seguro:

- **`closed`** (por defecto): el registro público no existe; las cuentas las crea el operador con un script.
- **`open`**: registro público protegido con **captcha**, rate limit y las cuotas de 03b.

Esto permite exponer la app (túnel o despliegue) sin que un tercero pueda crear cuentas y gastar cuota de Gemini, y abrir el registro más adelante cambiando un valor de configuración.

## 2. Alcance

### Dentro
- Ajuste `REGISTRATION_MODE` (`closed` | `open`) con comportamiento *fail-closed*.
- Endpoint de configuración pública para que el frontend sepa si mostrar el formulario y qué captcha usar.
- Verificación de captcha **en servidor** (Cloudflare Turnstile) detrás de un puerto, solo en modo `open`.
- Script/CLI para crear usuarios (con cuota asignada), que funciona aunque el registro esté cerrado.
- Frontend: pantalla de registro cerrada / abierta con widget de captcha accesible.
- Validaciones de arranque (fail-fast), runbook de cambio de modo y checklist previo a abrir.

### Fuera
Ver cabecera.

## 3. Decisiones cerradas

| # | Decisión |
|---|---|
| D1 | El modo se fija por **configuración de arranque** (variable de entorno); cambiarlo implica reiniciar/redesplegar. Sin API de administración ni flag en base de datos: menos superficie de ataque y sin roles de admin. |
| D2 | **Fail-closed:** si `REGISTRATION_MODE` falta → `closed`. Si tiene un valor no válido → la aplicación **no arranca** con un mensaje claro. |
| D3 | El script de creación de usuarios **no pasa por el endpoint público** ni por el captcha: usa directamente el caso de uso de registro de 03 (mismo hashing y política de contraseñas). |
| D4 | Captcha: **Cloudflare Turnstile**, verificado en servidor con la API `siteverify`. Se elige por ser gratuito, no basado en puzzles de imágenes (mejor para WCAG) y con buena postura de privacidad. Detrás del puerto `CaptchaVerifier`, sustituible. |
| D5 | **Captcha solo en el registro.** El login sigue protegido por rate limiting; no se añade captcha al login. |
| D6 | **Fail-closed también con el captcha:** si el servicio de captcha no responde o está mal configurado, el registro falla con 503; nunca se omite la verificación. |
| D7 | El frontend obtiene el modo y la `site_key` **en tiempo de ejecución** desde el backend, no en tiempo de build. Así cambiar de modo no obliga a reconstruir el frontend. |
| D8 | No se envía la IP del usuario a Cloudflare (`remoteip` es opcional): privacidad por defecto. |
| D9 | Los usuarios que se registran solos reciben la **cuota por defecto de 03b**; los creados por script pueden recibir una cuota distinta mediante el **override por usuario** de 03b. Esta spec no cambia el modelo de cuotas. |

## 4. Cómo se cambia el modo

**Principio:** el modo es un valor de configuración leído al arrancar. Cambiarlo = cambiar la variable y reiniciar.

| Entorno | Cómo cerrar / abrir | Efecto |
|---------|---------------------|--------|
| Local dev | Editar `REGISTRATION_MODE` en el fichero de entorno de dev y reiniciar (`make dev`) | Inmediato tras reiniciar |
| Local pro (05a) | Igual, en el fichero de entorno de pro y reiniciar con su `make` | Idem |
| Cloud Run (Fase B, cuando exista) | Actualizar la variable de entorno del servicio (se crea una revisión nueva) | Segundos; no requiere reconstruir imagen |

- No hay que tocar el frontend: consulta `GET /config/public` al cargar la pantalla de registro.
- **Cerrar** es siempre seguro y reversible: no borra cuentas ya creadas ni cierra sesiones existentes. El login sigue funcionando en ambos modos.
- Al arrancar, la aplicación **registra una línea** con el modo activo (sin secretos) para poder comprobarlo en los logs.
- Existe un procedimiento de emergencia documentado (sección 15): poner `closed` y reiniciar.

### 4.1 Variables de configuración *(nombres orientativos)*

| Variable | Valores | Defecto | Notas |
|----------|---------|---------|-------|
| `REGISTRATION_MODE` | `closed` \| `open` | `closed` | Inválido → no arranca |
| `CAPTCHA_PROVIDER` | `turnstile` \| `disabled` | `disabled` | `disabled` no permitido con `open` en pro (4.2) |
| `CAPTCHA_SITE_KEY` | texto | — | Pública; se sirve en `/config/public` |
| `CAPTCHA_SECRET_KEY` | texto | — | **Secreto**: nunca en el repo, logs ni respuestas; en pro, gestor de secretos o entorno |
| `CAPTCHA_ALLOWED_HOSTNAMES` | lista separada por comas | vacío | Si se informa, se exige que `hostname` de la respuesta coincida; vacío = sin comprobación (aviso en logs) |
| `CAPTCHA_TIMEOUT_SECONDS` | número | 3 | Tiempo máximo de la llamada a `siteverify` |

### 4.2 Validaciones de arranque (fail-fast)
1. `REGISTRATION_MODE` válido.
2. Con `REGISTRATION_MODE=open` y entorno **pro**: `CAPTCHA_PROVIDER=turnstile` y `CAPTCHA_SITE_KEY`/`CAPTCHA_SECRET_KEY` informados; si no, el arranque falla.
3. Con `CAPTCHA_PROVIDER=turnstile`: ambas claves informadas.
4. En dev se permite `open` con `disabled` (el endpoint omite el captcha) y se registra un **aviso** visible.
5. Nunca se imprimen las claves.

## 5. Reglas de negocio

### 5.1 Registro en modo `closed`
- `POST` de registro → **403** con código `REGISTRATION_CLOSED` y mensaje uniforme, **sin** comprobar captcha, **sin** consultar si el email existe y sin importar el cuerpo (el 403 prevalece sobre un 422 de validación).
- El frontend no muestra el formulario; muestra un aviso y el enlace a iniciar sesión.

### 5.2 Registro en modo `open`
Orden de comprobaciones (importa por coste y seguridad):
1. **Modo** (si `closed`, 5.1).
2. **Rate limit** por IP del cliente y por email normalizado (el mecanismo existente; ver mapeo del origen de la IP).
3. **Validación del cuerpo** local y barata (formato de email, política de contraseña, `captcha_token` presente y ≤ 2048 caracteres).
4. **Verificación de captcha** (llamada de red).
5. Lógica de registro existente (duplicados, hashing, alta, cuota por defecto).

Razones: el rate limit protege la llamada a Cloudflare de uso como amplificador; validar antes evita **gastar un token** (de un solo uso) en una petición que iba a fallar; y la comprobación de "email ya registrado" queda **detrás** del captcha para frenar la enumeración de cuentas.

### 5.3 Verificación de captcha
- Se llama a `POST https://challenges.cloudflare.com/turnstile/v0/siteverify` con `secret` y `response` (el token); **sin** `remoteip` (D8). La URL es una constante; **no** se construye con datos del usuario.
- Un token es válido **300 s** y de **un solo uso**; máximo 2048 caracteres. Reintentar con el mismo token fallará (`timeout-or-duplicate`): es esperado.
- Comprobaciones tras `success: true`: `action` debe ser el valor fijo del formulario (`register`); `hostname` debe estar en `CAPTCHA_ALLOWED_HOSTNAMES` si está configurada.
- Mapeo de resultados:

| Resultado de `siteverify` | Respuesta al cliente |
|---------------------------|----------------------|
| Token ausente | 422 `CAPTCHA_REQUIRED` |
| `success:false` con `invalid-input-response`, `timeout-or-duplicate`, `missing-input-response` | 422 `CAPTCHA_FAILED` |
| `action` o `hostname` no coinciden | 422 `CAPTCHA_FAILED` |
| `missing-input-secret`, `invalid-input-secret`, `bad-request` | 503 `CAPTCHA_UNAVAILABLE` + error de nivel alto en logs (mala configuración) |
| `internal-error`, timeout, error de red, 5xx, JSON inválido | 503 `CAPTCHA_UNAVAILABLE` |

- Los códigos de error de Cloudflare **no** se devuelven al cliente (solo los códigos propios).
- **Nunca** se registra el token, el secreto ni la respuesta completa; solo el resultado (ok/fail/unavailable) y la duración.
- Sin reintentos automáticos en v1 (un token solo vale una vez; el usuario reintenta con un token nuevo).

### 5.4 Configuración pública
`GET /config/public` *(ruta orientativa)*, sin autenticación, devuelve únicamente:
```json
{ "registration": { "open": true, "captcha": { "provider": "turnstile", "site_key": "…" } } }
```
- Con `closed`: `{"registration": {"open": false, "captcha": null}}`.
- **Nunca** incluye secretos ni otras variables. Cabecera `Cache-Control: no-store`.
- Con `CAPTCHA_PROVIDER=disabled`: `captcha: null` (solo posible en dev).

### 5.5 Cuotas al abrir (D9)
- El autoregistro usa la cuota por defecto de 03b y el tope global diario sigue vigente. **Antes de abrir** se recomienda bajar la cuota por defecto (ver checklist, sección 15). Esta spec no modifica 03b.

## 6. API

| Método y ruta *(orientativas)* | Descripción | Respuestas |
|--------------------------------|-------------|------------|
| `GET /config/public` | Modo de registro y datos públicos del captcha | 200 |
| `POST` registro (existente de 03) | Añade `captcha_token` (obligatorio en `open` con captcha activo) | 201 (como hoy), 403 `REGISTRATION_CLOSED`, 422 `CAPTCHA_REQUIRED`/`CAPTCHA_FAILED`/validación, 429, 503 `CAPTCHA_UNAVAILABLE` |

- Formato de error estándar del proyecto y códigos HTTP alineados con la convención de 03b.
- El resto de endpoints (login, refresh, análisis…) **no cambian** y funcionan igual en ambos modos.

## 7. Script de creación de usuarios (CLI)

- Comando de operador, **no** expuesto por HTTP: p. ej. `python -m moveeasy.interfaces.cli.create_user` *(orientativo)*, con envoltorios de Makefile para dev y pro (el de pro, con su `make` propio de 05a).
- **Argumentos:** `--email` (obligatorio), `--daily-quota N` (opcional; usa el override por usuario de 03b), `--yes` (omite la confirmación interactiva).
- **Contraseña:** se pide por **prompt oculto** (dos veces) o, para uso no interactivo, por variable de entorno (p. ej. `MOVEEASY_NEW_USER_PASSWORD`). **Nunca** como argumento de línea de comandos (quedaría en el historial y en `ps`) ni impresa.
- **Reutiliza** el caso de uso de registro de 03 (política de contraseñas, normalización de email, hashing). No escribe SQL directo.
- **Seguridad operativa en pro:** el target de pro exige una confirmación explícita (escribir el nombre del entorno) antes de crear nada, para evitar altas accidentales en Supabase.
- Si el email ya existe → salida con error claro (código de salida distinto de 0), sin revelar nada más. Si la cuota o el email no son válidos → error de validación.
- Salida: confirma el email creado y la cuota efectiva; **no** imprime contraseña ni hash. Los logs de aplicación no contienen la contraseña ni el email completo.
- **Funciona en ambos modos** (`closed` y `open`).
- Si 03b no ofrece una forma de fijar el override de cuota por usuario desde application, se define el caso de uso mínimo `SetUserQuotaOverride` (con tests) en lugar de escribir en la tabla directamente.

## 8. Diseño por capas

**domain**
- `RegistrationMode` (valor: `closed`/`open`) y regla pura `registration_allowed(mode)`.
- Errores: `RegistrationClosedError`, `CaptchaRequiredError`, `CaptchaFailedError`, `CaptchaUnavailableError`.

**application**
- Puertos: `RegistrationSettings` (lectura del modo y de si hay captcha activo) *(o ampliar el existente de settings)*, `CaptchaVerifier.verify(token, expected_action) -> CaptchaResult`.
- Caso de uso `RegisterUserPublic` *(orientativo)*: orquesta modo → captcha → `RegisterUser` existente. **No modifica** `RegisterUser` (el CLI lo usa directamente).
- Caso de uso `GetPublicConfig`.
- (Condicional) `SetUserQuotaOverride` si 03b no lo ofrece.

**infrastructure**
- `TurnstileCaptchaVerifier` (cliente HTTP asíncrono con timeout, sin reintentos, URL constante, mapeo de errores de 5.3, sin loguear token ni secreto).
- `DisabledCaptchaVerifier` (solo dev) y `FakeCaptchaVerifier` para tests.
- Lectura y validación de settings (4.1/4.2).

**interfaces/api**
- Dependencia de modo previa a la validación del cuerpo (para que el 403 prevalezca), router de `/config/public`, mapeo de errores a HTTP, ampliación del esquema de registro con `captcha_token`.

**interfaces/cli**
- Comando `create_user` y envoltorios de Makefile.

**Composition root:** único sitio donde se elige `Turnstile` / `Disabled` según configuración.

## 9. Frontend y accesibilidad (WCAG AA)

- Al cargar la pantalla de registro consulta `GET /config/public` (D7). Mientras carga, muestra estado de carga accesible. Si la consulta falla, muestra un error con opción de reintentar y **no** muestra el formulario (fail-closed).
- **`closed`:** mensaje claro "El registro está cerrado por ahora" con enlace a "Iniciar sesión"; sin formulario.
- **`open`:** formulario con etiquetas, errores asociados (`aria-describedby`), y el widget de Turnstile.
- **Carga del script:** solo en la pantalla de registro (no en toda la app), mediante renderizado explícito, desde la **URL oficial exacta** de Cloudflare (no copiarlo, cachearlo ni servirlo por proxy). **Sin dependencia npm nueva**: cargador propio con tipado mínimo.
- Ciclo de vida del widget: **resetearlo** tras cualquier respuesta de error del servidor (token de un solo uso) y cuando expire (300 s); retirarlo al desmontar la pantalla; deshabilitar el envío mientras no haya token, **explicando el motivo** con texto (no solo con el estado del botón).
- Si el script no carga (bloqueador, red): mensaje accionable ("No se pudo cargar la verificación. Desactiva el bloqueador o reintenta") y envío bloqueado.
- Mensajes distintos para `CAPTCHA_FAILED` ("Vuelve a completar la verificación"), `CAPTCHA_UNAVAILABLE` ("El servicio de verificación no está disponible; inténtalo más tarde") y `429`.
- Accesibilidad: región con nombre accesible para la verificación, estados anunciados con `aria-live="polite"`, operable por teclado, foco gestionado tras errores, contraste AA, información no solo por color; idioma `es` y tema acorde al de la app si el widget lo permite.
- **Content-Security-Policy:** si la app define CSP, permitir `https://challenges.cloudflare.com` según la documentación vigente de Turnstile (script y frames, y conexión si procede). Si no hay CSP, documentarlo.
- **Privacidad (RGPD):** informar en la pantalla de registro y en el README de que se usa un servicio de tercero (Cloudflare Turnstile) para evitar abusos.

## 10. Seguridad (OWASP Top 10)

| Riesgo | Aplicación | Mitigación |
|--------|-----------|------------|
| **A07 Identification & Authentication Failures** | Registro masivo por bots, credential stuffing con altas | Modo cerrado por defecto, captcha verificado en servidor, rate limit por IP y email, política de contraseñas de 03, hashing existente |
| **A04 Insecure Design / abuso de coste** | Cuentas falsas que consumen cuota de Gemini | Captcha, cuota por defecto baja, tope global diario de 03b, `closed` en cualquier exposición temporal |
| **A05 Security Misconfiguration** | Dejar `open` sin captcha por error; typo en el modo | Fail-closed (D2), validaciones de arranque (4.2), registro del modo al arrancar |
| **A01 Broken Access Control** | Tentación de añadir un endpoint admin para cambiar el modo | No existe (D1). El CLI es acceso de operador con acceso al entorno, no una API |
| **A02 Cryptographic Failures / secretos** | `CAPTCHA_SECRET_KEY` | Solo en entorno o gestor de secretos; nunca en repo, logs, respuestas ni `/config/public`; el secreto jamás en el frontend |
| **A04 Replay del token** | Reutilizar un token | `siteverify` lo invalida tras un uso; `timeout-or-duplicate` → 422 |
| **Enumeración de cuentas** | "Email ya registrado" en un registro abierto | La comprobación va tras captcha y rate limit; en modo cerrado no se consulta; revisar en el mapeo si el mensaje actual de duplicado es enumerable y proponer respuesta neutra si procede |
| **Rate limit eludible** | `X-Forwarded-For` falsificable | Determinar la IP cliente solo con proxies de confianza (mapeo); test con cabecera falsificada |
| **A10 SSRF** | Llamada saliente a `siteverify` | URL constante, sin entrada de usuario, timeout corto |
| **A08 / cadena de suministro** | Script de terceros en el navegador | Cargado solo en registro y desde la URL oficial exacta; CSP si existe; sin copias locales |
| **A09 Logging** | Fuga de tokens/secretos/contraseñas | Solo resultado y duración; ni token, ni secreto, ni contraseña, ni email completo |
| **A06 Componentes** | Cliente HTTP | Reutilizar el existente; `pip-audit` en CI |
| **Privacidad / RGPD** | Servicio de tercero en el registro | `remoteip` no enviado (D8); aviso informativo en UI y README |
| **Disponibilidad** | Caída de Cloudflare | Fail-closed: solo afecta al registro nuevo (503), no al login ni al uso |

## 11. Casos límite (con test)

1. `REGISTRATION_MODE` ausente → `closed`; valor `"Open"`/`" open "`: definir y testear la normalización (propuesta: insensible a mayúsculas y espacios) o rechazarlo con fail-fast; valor `"oppen"` → no arranca.
2. `open` en pro sin captcha configurado → no arranca; `open` en dev con `disabled` → arranca con aviso y el endpoint no pide token.
3. Registro en `closed` con cuerpo válido, inválido y vacío → siempre 403 idéntico; **no** se llama al verificador ni se consulta si el email existe.
4. `open`: token ausente, vacío, de 2049 caracteres, con caracteres extraños → `CAPTCHA_REQUIRED`/validación sin llamar a Cloudflare.
5. `open`: token válido → registro correcto; mismo token reutilizado → `CAPTCHA_FAILED`.
6. `siteverify` con `success:false` por cada código de error de 5.3 → respuesta mapeada correcta.
7. `success:true` con `action` distinto o `hostname` no permitido → `CAPTCHA_FAILED`.
8. Timeout, error de red, 500/502, cuerpo no JSON → 503 `CAPTCHA_UNAVAILABLE` sin registrar usuario.
9. Rate limit excedido → 429 **antes** de llamar a Cloudflare (verificado con un espía).
10. Cuerpo inválido (contraseña débil) → error de validación **sin** consumir el token (el verificador no es llamado).
11. Email ya registrado en `open` con captcha válido → comportamiento definido y no más enumerable que antes; sin captcha válido no se revela nada.
12. El login y el resto de endpoints funcionan igual en `closed` y `open`; usuarios existentes pueden iniciar sesión con el registro cerrado.
13. `GET /config/public` en cada combinación (closed, open+turnstile, open+disabled en dev) sin secretos y con `no-store`.
14. Cambiar el modo y reiniciar cambia el comportamiento sin reconstruir el frontend.
15. CLI: crea usuario con y sin `--daily-quota`; email duplicado; email inválido; cuota fuera de rango; contraseña por prompt y por variable de entorno; **ninguna** contraseña en argv ni en la salida; funciona con registro `closed`; en pro exige confirmación.
16. Logs: ni token, ni secreto, ni contraseña, ni email completo (test que captura logs en los flujos de éxito y error).
17. Frontend: widget que no carga, token que expira, reset tras error del servidor, fallo de `/config/public`, modo cerrado, navegación solo con teclado.

## 12. Criterios de aceptación

- **AC-01** Con `REGISTRATION_MODE=closed` (o ausente) el registro devuelve 403 `REGISTRATION_CLOSED` de forma uniforme y no revela si un email existe.
- **AC-02** Un valor de modo inválido o `open` en pro sin captcha configurado impide arrancar con un mensaje claro.
- **AC-03** Con `open`, el registro exige token de captcha verificado en servidor; sin token → `CAPTCHA_REQUIRED`; token inválido/usado/caducado → `CAPTCHA_FAILED`.
- **AC-04** Si el servicio de captcha falla o está mal configurado, el registro responde 503 `CAPTCHA_UNAVAILABLE` y no se crea ningún usuario (fail-closed).
- **AC-05** `action` y `hostname` (si hay allowlist) se validan; los códigos de error de Cloudflare no llegan al cliente.
- **AC-06** El orden de comprobaciones es modo → rate limit → validación local → captcha → registro (verificado con espías).
- **AC-07** `GET /config/public` solo expone `open`, `provider` y `site_key`; nunca secretos; `no-store`.
- **AC-08** El frontend obtiene el modo en ejecución: cambiar la variable y reiniciar el backend cambia la pantalla sin reconstruir el frontend.
- **AC-09** El widget solo se carga en la pantalla de registro desde la URL oficial, se resetea tras errores y expiración, y no añade dependencias npm.
- **AC-10** La pantalla de registro es accesible (teclado, `aria-live`, contraste, mensajes accionables, motivo del botón deshabilitado en texto) y muestra el aviso de privacidad del servicio de tercero.
- **AC-11** El CLI crea usuarios con cuota opcional reutilizando el caso de uso de registro, sin contraseña en argv/salida/logs, también con el registro cerrado.
- **AC-12** El CLI en pro exige confirmación explícita y no escribe SQL directo.
- **AC-13** Login, refresh y el resto de endpoints no cambian en ningún modo.
- **AC-14** Ningún secreto ni token aparece en logs, respuestas, tests ni commits; el secreto no llega nunca al frontend.
- **AC-15** Existen el runbook de cierre/apertura y el checklist previo a abrir (sección 15), y el README documenta los modos y las variables.
- **AC-16** Verificación manual con **claves de prueba** de Turnstile y con **claves reales** en un navegador (incluido móvil), en dev y en pro local.
- **AC-17** Cobertura ≥ 80 % en domain/application de la feature; lint, tests y CI en verde sin llamar al servicio real de captcha.

## 13. Plan de tests (junto al código)

- **Unitarios (domain/application):** `registration_allowed`, `RegisterUserPublic` con `FakeCaptchaVerifier` y fakes de rate limit/settings (matriz de modos y resultados de captcha, orden de llamadas con espías), `GetPublicConfig`, validación de settings (4.2).
- **Integración infrastructure:** `TurnstileCaptchaVerifier` contra un servidor HTTP **simulado** (cada respuesta de 5.3, timeout, 5xx, JSON inválido, `action`/`hostname`), comprobando que el token y el secreto no aparecen en logs ni en excepciones.
- **Integración API:** matriz closed/open, 403 que prevalece sobre 422, rate limit, `captcha_token`, `/config/public`, login intacto, IP falsificada por cabecera.
- **CLI:** tests del comando (prompt y variable de entorno, duplicados, cuota, confirmación en pro, ausencia de contraseña en salida/logs).
- **Frontend:** modos, widget (carga fallida, expiración, reset tras error), fallo de config, teclado y anuncios.
- **Manual:** claves de prueba oficiales de Turnstile (siempre pasa / siempre falla / interactiva / token ya usado) en dev; claves reales con un navegador de escritorio y un móvil; prueba de cambio de modo con reinicio. Las claves y tokens de prueba se toman de la documentación vigente de Cloudflare (los secretos de prueba solo aceptan el token de prueba, y los de producción lo rechazan).

## 14. Plan de commits (rama `feat/registration-control`)

1. Spec cerrada con mapeo (sección 16) y verificación de dependencias.
2. domain + application: modo, errores, puertos y `RegisterUserPublic` con fakes + tests.
3. infrastructure: lectura y validación de settings (fail-fast) + tests.
4. infrastructure: `TurnstileCaptchaVerifier` + `DisabledCaptchaVerifier` + tests con servidor simulado.
5. interfaces/api: dependencia de modo, esquema de registro con `captcha_token`, `/config/public`, mapeo de errores, orden de comprobaciones + tests.
6. CLI `create_user` + envoltorios de Makefile (dev y pro con confirmación) + tests (y `SetUserQuotaOverride` si hace falta).
7. frontend: carga de config, pantalla cerrada/abierta, cargador del widget, ciclo de vida y accesibilidad + tests.
8. Docs: README (modos, variables, CLI), `docs/pruebas-manuales.md`, runbook y checklist previo a abrir.
9. Verificación manual con claves de prueba y reales (**con el usuario**), y en pro local.

## 15. Runbook y checklist

### 15.1 Crear las cuentas iniciales (registro cerrado)
1. Crear la **cuenta de pruebas** y la **cuenta del TFM** con el CLI (en dev y, tras confirmar, en pro), asignando cuota con `--daily-quota`.
2. La cuenta del TFM aparecerá en el README público: tratarla como **semipública** (cuota baja, sin datos personales reales, rotar la contraseña al terminar la evaluación).

### 15.2 Cerrar (también es el procedimiento de emergencia)
1. Poner `REGISTRATION_MODE=closed` en el entorno correspondiente.
2. Reiniciar/redesplegar y comprobar en el log el modo activo y en `/config/public` que `open` es `false`.
3. Las cuentas ya creadas siguen funcionando. Si hace falta frenar el gasto, bajar además la cuota por defecto o el tope global de 03b.

### 15.3 Abrir
Checklist previo (todo hecho **antes** de cambiar el valor):
1. Widget de Turnstile creado en Cloudflare para el/los hostnames reales; `CAPTCHA_SITE_KEY` y `CAPTCHA_SECRET_KEY` en el entorno o gestor de secretos; `CAPTCHA_ALLOWED_HOSTNAMES` informado.
2. Cuota por defecto de 03b **baja** (p. ej. 2–3 análisis/día) y tope global ajustado a lo que aceptas gastar.
3. Rate limit del registro verificado y origen de la IP del cliente correcto detrás del proxy.
4. Aviso de privacidad y README actualizados (uso de Turnstile).
5. Prueba completa con claves reales en escritorio y móvil, en pro local.
6. Decisión consciente sobre **verificación de email** (fuera de esta spec): sin ella, las altas con emails falsos son posibles aunque pasen el captcha; el límite real lo ponen las cuotas.
7. Plan de seguimiento de coste/uso los primeros días y procedimiento 15.2 a mano.

Después: `REGISTRATION_MODE=open`, reiniciar, comprobar log y `/config/public`, y hacer un registro de prueba con una cuenta nueva.

### 15.4 Exposición temporal (túnel en pro)
Dejar `closed`, crear antes las cuentas necesarias con el CLI y cerrar el túnel al terminar. Con este modo el túnel no permite crear cuentas.

## 16. Mapeo al código existente

Verificado en Fase 0: 03, 03b y 05a están implementadas.

| Concepto de la spec | Nombre real en el repo | Notas / divergencias |
|---------------------|------------------------|----------------------|
| Caso de uso de registro (03) y su endpoint/esquema | `application/register_user.py` (`RegisterUser.execute(email, password)`); `POST /api/v1/auth/register` en `interfaces/api/routers/auth.py`; `RegisterRequest{email: EmailStr, password ≤256}` en `auth_schemas.py`; 201 `{id,email}` | Rutas con prefijo `/api/v1` |
| Política de contraseñas, normalización y hashing | `domain/password.PasswordPolicy`, `domain/user.Email`, puerto `PasswordHasher` (Argon2) | Sin cambios |
| Respuesta actual ante email duplicado (¿enumerable?) | `EmailAlreadyRegisteredError` → 409 `EMAIL_ALREADY_REGISTERED` | Enumerable. Decisión: se mantiene en `open` (queda tras captcha y rate limit) y se documenta como riesgo residual |
| Cuota por defecto, override por usuario y tope global (03b) | `SetQuotaOverride` (`application/set_quota_override.py`), `UserRepository.set_quota_override(user_id, limit, kind)`, CLI `set_quota` | Ya existe: **no** se crea `SetUserQuotaOverride`; `create_user --daily-quota` reutiliza `SetQuotaOverride` (kind `analysis`) |
| Mecanismo de rate limiting y cómo obtiene la IP del cliente | `RequestGuardMiddleware` (`interfaces/api/limits.py`, ventana móvil en memoria) con `rate_limit_register`; `interfaces/api/client_ip.resolve_client_ip` + `trusted_proxy_hops` | Con 0 saltos se usa la IP del socket (no falsificable); con N saltos solo cuenta el N-ésimo valor desde la derecha de `X-Forwarded-For`. El límite por email normalizado se añade en el router tras la validación local y antes del captcha |
| Settings/configuración y distinción dev/pro | `infrastructure/config/settings.py`: `Settings.app_env: Literal["dev","pro"]`, `model_validator`s, `ConfigurationError` | Los ajustes nuevos se añaden a `Settings`, `.env.example`, tabla del README y aislamiento de `tests/conftest.py` |
| Composition root | `interfaces/api/composition.py` (`build_adapters`) y `main.py` (`create_app`, `app.state.*`) | Único sitio donde se elige Turnstile / Disabled |
| Convención de errores y códigos HTTP | `{"error":{"code","message"}}`; handlers en `interfaces/api/errors.py` | Se añaden los cuatro errores nuevos |
| Cliente HTTP ya usado en el backend | `httpx==0.28.1` (`infrastructure/gemini_vision.py`) | Sin dependencias nuevas |
| Makefile dev/pro (05a) y ficheros de entorno | `Makefile`: `dev`, `pro`, `pro-supabase`, `dev-env`, `check-env-pro`, `no-*-in-pro`; `.env.dev`, `.env.pro`, `.env.supabase` | Envoltorios `create-user` (dev) y `create-user-pro` (pro, con confirmación) |
| Pantalla y componentes de registro/login en el frontend | `frontend/src/app/register/page.tsx`, `features/auth/register-form.tsx`, `components/form`, `lib/api/auth.ts` (`rawRegister`) | |
| ¿Existe un endpoint de configuración pública? | No | Nuevo `GET /api/v1/config/public` (con prefijo del repo) |
| ¿Existe CSP en el frontend? | Sí: `frontend/src/lib/security/csp.ts` (nonce, `connect-src 'self'`) | Hay que permitir `https://challenges.cloudflare.com` (script y frame) |
| Estructura de comandos CLI/scripts del repo | `interfaces/cli/*.py` (`argparse`, `python -m`) | Nuevo `create_user.py` |
| Tests de arquitectura y de logs existentes | `tests/architecture/*`; logs con `caplog` (`tests/unit/interfaces/test_security_log_quota.py`) | |

### Divergencias resueltas (v1.1)
1. **403 sobre 422:** FastAPI valida el cuerpo antes de ejecutar el endpoint, incluso un JSON mal formado falla antes de las dependencias. El modo `closed` se aplica por tanto en un middleware ASGI propio, previo al rate limit y al parseo, para que el 403 sea uniforme con cualquier cuerpo.
2. **Ruta pública:** `/api/v1/config/public`.
3. **Cuota por script:** se reutiliza `SetQuotaOverride` existente.
4. **Email duplicado:** se mantiene el 409 (riesgo residual documentado).
5. **CLI en pro:** confirmación interactiva (escribir `pro`) o `--yes`.

## 17. Changelog
- **1.1** — Mapeo al repo (sección 16) y divergencias resueltas.
- **1.0** — Versión inicial.
