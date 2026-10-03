# SPEC-03b: Controles de coste del análisis (cuota por defecto, override por usuario y tope global)

- **Estado:** Implementada v0.2 (v0.2: ruta real del CLI en §7, `moveeasy.interfaces.cli.set_quota`; códigos añadidos a la spec 00 v1.3)
- **Extiende:** 03-auth (RN-17, cuota diaria)
- **Desbloquea:** Fase B (resuelve DC-1 de la spec 05)

## 1. Objetivo

Acotar el gasto máximo diario en Gemini con **registro abierto**: una cuota por defecto pequeña, un **tope global diario** y **cuotas personalizadas por usuario** (cuentas de confianza), con un modo de emergencia que reduce todo a cero sin tocar código.

## 2. Alcance

**Incluye:** cuota efectiva por usuario (override o valor por defecto), tope global diario, códigos de error nuevos, comando de administración para fijar overrides, migración, configuración, tests y ajuste de mensajes en el frontend.
**Excluye:** endpoints HTTP de administración, roles de administrador, panel web, verificación de email, facturación.

## 3. Decisiones de diseño

| Tema | Decisión | Motivo |
|---|---|---|
| Privilegios | Override numérico por `user_id` en `users.analysis_quota_override` (nulo = usa el valor por defecto) | Un privilegio ligado al email permitiría suplantación con registro abierto y sin verificación |
| Gestión | Solo mediante comando de administración (CLI), ejecutable en local y como Cloud Run Job | Sin superficie HTTP nueva (A01) |
| Tope global | Contador diario global que solo consumen los usuarios **sin** override | Los usuarios de confianza no quedan bloqueados por el agotamiento del tope |
| Modo emergencia | `ANALYSIS_DAILY_QUOTA_PER_USER=0` y `ANALYSIS_GLOBAL_DAILY_CAP=0` | Solo analizan los usuarios con override |
| Obligatoriedad | Ambos valores son obligatorios en pro | Un olvido no puede dejar el gasto sin límite |

## 4. Reglas de negocio

1. **RN-1 Cuota efectiva:** `override` si no es nulo, si no `ANALYSIS_DAILY_QUOTA_PER_USER`. Entero ≥ 0.
2. **RN-2 Cuota efectiva 0:** la petición se rechaza con `403` y código `ANALYSIS_NOT_ENABLED` sin tocar ningún contador ni llamar a Gemini.
3. **RN-3 Reserva atómica:** se hace en una única transacción. Usuario **sin** override: primero el contador global (`count < cap`) y luego el del usuario; si cualquiera falla, no queda nada reservado. Usuario **con** override: solo su contador.
4. **RN-4 Tope global agotado:** `429` con código `ANALYSIS_CAPACITY_REACHED` y `Retry-After` hasta la medianoche UTC. La respuesta no revela el valor del tope.
5. **RN-5 Devolución:** si el proveedor falla con `VISION_UNAVAILABLE`, se devuelven las unidades reservadas (usuario y, si procede, global). `VISION_TIMEOUT` y `VISION_BAD_RESPONSE` siguen consumiendo (decisión de la spec 03).
6. **RN-6 Cuota agotada del usuario:** sigue siendo `429` con `QUOTA_EXCEEDED` (spec 03).
7. **RN-7 Cambio de valores en caliente:** si baja el límite por debajo del consumo del día, se rechazan nuevas peticiones sin errores ni contadores negativos.
8. **RN-8 Administración:** el comando `set-quota --email <email> --limit <n>` resuelve el email a `user_id` en el momento de ejecutarse y escribe el override por id. `--clear` lo elimina. Rango permitido 0..1000. En runtime ninguna decisión de privilegio usa el email.
9. **RN-9 Auditoría:** cada cambio genera un evento de seguridad (`quota_override_changed`) con `user_id`, valor anterior y nuevo; sin contraseñas ni emails en claro.
10. **RN-10 Borrado de cuenta:** elimina el override (está en la propia fila del usuario).
11. **RN-11 `/users/me`:** `analysis_quota` informa de la cuota efectiva (`limit`, `used`, `resets_at`); no expone el tope global ni si existe override.
12. **RN-12 Presupuesto máximo diario:** `(ANALYSIS_GLOBAL_DAILY_CAP + suma de overrides) × coste por análisis`. Los valores iniciales se calibran con el coste real medido en pruebas con Gemini real; se documenta la fórmula en el README y en el runbook.
13. **RN-13 Frontend:** mapea `ANALYSIS_NOT_ENABLED` ("El análisis no está habilitado para tu cuenta") y `ANALYSIS_CAPACITY_REACHED` ("El servicio de análisis está al máximo por hoy, vuelve mañana") y deshabilita la acción.

## 5. Modelo de datos

- `users.analysis_quota_override` (entero, nulo por defecto, con restricción `>= 0`).
- `global_usage_counters`: `usage_date` (UTC), `kind`, `count`; clave primaria (`usage_date`, `kind`). Alta con *upsert* atómico.

Migración compatible con la revisión anterior (columna nula y tabla nueva; *expand/contract*).

## 6. Configuración

| Variable | pro | dev |
|---|---|---|
| `ANALYSIS_DAILY_QUOTA_PER_USER` | Obligatoria (valor inicial sugerido: 3) | Opcional |
| `ANALYSIS_GLOBAL_DAILY_CAP` | Obligatoria, entero ≥ 0 (0 = ningún análisis para usuarios sin override) | Opcional, alto |

## 7. Comando de administración

`python -m moveeasy.interfaces.cli.set_quota --email <email> --limit <n>` y `--clear`; `make set-quota EMAIL=... LIMIT=...` en local. En producción se ejecuta como Cloud Run Job de administración (misma imagen y mismos secretos de BD que la API). Falla con mensaje claro si el email no existe. Es idempotente.

## 8. Casos límite

| Caso | Comportamiento esperado |
|---|---|
| Override 0 en un usuario concreto | Bloqueado individualmente (`ANALYSIS_NOT_ENABLED`); útil ante abuso |
| Dos análisis simultáneos con una sola unidad global restante | Solo uno se ejecuta; el otro recibe `ANALYSIS_CAPACITY_REACHED` |
| Tope global agotado y usuario con override | Puede seguir analizando hasta su propia cuota |
| Fallo del segundo contador tras reservar el primero | Transacción revertida; nada consumido |
| Cambio de día UTC | Ambos contadores arrancan de cero sin tareas programadas |
| `set-quota` con email inexistente | Error, sin cambios |
| Dos `set-quota` simultáneos sobre el mismo usuario | Gana el último; ambos auditados |
| Modo emergencia con usuario sin override | `403 ANALYSIS_NOT_ENABLED` |
| `GET /users/me` con límite efectivo 0 | `limit: 0`; el frontend muestra "no habilitado" |

## 9. Seguridad (OWASP Top 10)

| Riesgo | Mitigación |
|---|---|
| A01 Control de acceso | Privilegio por `user_id`, sin endpoints de administración, sin decisión por email en runtime |
| A04 Diseño inseguro | Tope global y configuración obligatoria en pro; presupuesto máximo calculable |
| A05 Misconfiguration | Fallo de arranque si falta cualquiera de los dos valores en pro |
| A09 Logging | Evento auditable en cada cambio de override |

**Riesgo aceptado:** quien tenga acceso a la BD o al Job de administración puede cambiar overrides; el acceso se limita a tu cuenta de GCP. El usuario demo público (spec 05, DC-2) queda acotado por su propia cuota.

## 10. Criterios de aceptación

- [x] **CA-1** Un usuario sin override usa `ANALYSIS_DAILY_QUOTA_PER_USER` y uno con override usa el suyo.
- [x] **CA-2** Con cuota efectiva 0 se devuelve `403 ANALYSIS_NOT_ENABLED` y no se llama a Gemini.
- [x] **CA-3** El tope global no se puede superar ni con peticiones concurrentes.
- [x] **CA-4** Un usuario con override no consume ni se ve afectado por el tope global.
- [x] **CA-5** Con `ANALYSIS_DAILY_QUOTA_PER_USER=0` y `ANALYSIS_GLOBAL_DAILY_CAP=0`, solo analizan los usuarios con override.
- [x] **CA-6** Con `APP_ENV=pro` y sin alguna de las dos variables, la app no arranca y el error nombra la variable.
- [x] **CA-7** `set-quota` fija, cambia y elimina overrides, genera el evento de auditoría y rechaza emails inexistentes y valores fuera de rango.
- [x] **CA-8** `/users/me` muestra la cuota efectiva y no expone el tope global.
- [x] **CA-9** El frontend muestra los mensajes nuevos y deshabilita el botón de análisis.
- [x] **CA-10** `domain` y `application` siguen sin importar librerías de infraestructura (`lint-imports` en verde) y la cobertura se mantiene.

## 11. Plan de tests derivados

| Test | Tipo | Valida |
|---|---|---|
| `test_effective_quota_uses_override_else_default` | Unitario | RN-1, CA-1 |
| `test_zero_effective_quota_returns_not_enabled_without_touching_counters` | Unitario | RN-2, CA-2 |
| `test_reservation_user_without_override_takes_global_and_user` | Unitario (fakes) | RN-3 |
| `test_reservation_user_with_override_skips_global` | Unitario | RN-3, CA-4 |
| `test_refund_returns_both_counters_on_provider_unavailable` | Unitario | RN-5 |
| `test_global_cap_is_atomic_under_concurrency` | Integración (Postgres real) | RN-3, CA-3 |
| `test_second_counter_failure_rolls_back_first` | Integración | RN-3 |
| `test_capacity_reached_returns_429_with_retry_after_and_hides_cap` | Integración | RN-4, CA-8 |
| `test_lowering_limit_below_usage_rejects_without_negative_counters` | Integración | RN-7 |
| `test_emergency_mode_only_override_users_can_analyze` | Integración | CA-5 |
| `test_pro_settings_require_quota_and_global_cap` | Unitario | CA-6 |
| `test_set_quota_cli_set_clear_validation_and_audit_event` | Integración | RN-8, RN-9, CA-7 |
| `test_privilege_never_resolved_by_email_at_runtime` | Arquitectura | RN-8 |
| `test_users_me_reports_effective_limit` | Integración | RN-11 |
| `test_frontend_maps_new_error_codes` | Componente | RN-13, CA-9 |

## 12. Plan de implementación (un commit pequeño por paso)

1. Migración (columna y tabla) y repositorios, con tests de integración.
2. Cuota efectiva y reserva atómica en dos contadores, con devolución (tests primero).
3. Códigos de error nuevos y ajuste de `/users/me`.
4. Configuración obligatoria en pro y validaciones.
5. CLI `set-quota`, auditoría y `make set-quota`.
6. Mapeo de mensajes en el frontend y actualización de la guía de pruebas manuales (casos de cuota, tope global y modo emergencia).
7. README: fórmula de presupuesto máximo y modo emergencia.

## 13. Preguntas abiertas

1. Valores iniciales de cuota por defecto y tope global: calibrar con el coste real por análisis medido con Gemini real en `make pro`.
