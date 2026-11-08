# Controles de coste y abuso del análisis y del chat

Procedimiento operativo de la [spec 03b](../specs/03b-cost-controls.md) (análisis de fotos) y de la [spec 07a](../specs/07a-assistant-chat-base.md) (chat). Cada análisis y cada mensaje del chat llaman a Gemini y cuestan dinero, así que el gasto está acotado por mandos de configuración, sin tocar código.

## Análisis de fotos (spec 03b)

Con el registro abierto, el gasto en Gemini está acotado por tres mandos:

| Mando | Qué hace |
|---|---|
| `ANALYSIS_DAILY_QUOTA_PER_USER` | Cuota diaria de cada usuario **sin** override. Obligatoria en pro. |
| `ANALYSIS_GLOBAL_DAILY_CAP` | Tope global diario que consumen solo los usuarios **sin** override. Obligatoria en pro. |
| Override por usuario | Cuota propia (0..1000) guardada por `user_id` en `users.analysis_quota_override`. El usuario con override queda fuera del tope global. |

Obligatoria en pro significa que la API no arranca sin las dos variables. Los valores iniciales del despliegue son `5` por usuario y `40` globales ([spec 05b](../specs/05b-despliegue-gcp-fase-b.md), D-21); se recalibran con el coste real.

**Presupuesto máximo diario** = `(ANALYSIS_GLOBAL_DAILY_CAP + suma de overrides) × coste por análisis`. Ejemplo: tope 100 y dos cuentas de confianza con 50 y 20 dan `(100 + 70) × coste por análisis`. El coste por análisis se mide con Gemini real en `make pro` (procedimiento y recalibración en [pruebas-manuales.md](pruebas-manuales.md), §8). El análisis ampliado de la spec 06 puede costar más por análisis.

Cada análisis reserva, en una sola transacción, una unidad del usuario y, si no tiene override, otra global. Si falla cualquiera, no queda nada reservado. Solo `VISION_UNAVAILABLE` devuelve las dos. Errores que introduce:

- `403 ANALYSIS_NOT_ENABLED`: cuota efectiva 0. No toca contadores ni llama a Gemini.
- `429 ANALYSIS_CAPACITY_REACHED`: tope global agotado. Lleva `Retry-After` hasta la medianoche UTC y no revela el valor del tope.

`GET /api/v1/users/me` informa de la cuota efectiva del usuario, sin el tope ni si tiene override.

### Modo de emergencia

Si el gasto se dispara, se ponen las dos variables a cero: `ANALYSIS_DAILY_QUOTA_PER_USER=0` y `ANALYSIS_GLOBAL_DAILY_CAP=0`. Solo analizan los usuarios con override; el resto recibe `403 ANALYSIS_NOT_ENABLED`. Un override `0` bloquea a un usuario concreto (abuso). Volver a la normalidad es restaurar los dos valores.

En Cloud Run las variables se cambian en el servicio de la API y hay que mover el tráfico a la revisión nueva: ver la sección «Cambios manuales de configuración» de [despliegue-gcp.md](despliegue-gcp.md).

### Gestionar overrides

- **En local (dev):** `make set-quota EMAIL=<email> LIMIT=<0..1000>` o `make set-quota EMAIL=<email> CLEAR=1`. Con `KIND=assistant` actúa sobre la cuota del chat. El comando resuelve el email a `user_id` al ejecutarse, es idempotente, no imprime el email y deja un evento de seguridad `quota_override_changed` con `user_id`, valor anterior y nuevo. En ejecución ninguna decisión usa el email.
- **En producción:** el override se fija al crear la cuenta, con `make create-user-pro EMAIL=<email> QUOTA=<0..1000>`. `make set-quota` solo actúa sobre dev, y el despliegue no incluye un Job de administración, así que cambiar después el override de una cuenta de producción exige acceso directo a la base de datos.

**No hay endpoints HTTP de administración.**

## Chat del asistente (spec 07a)

El chat tiene sus propios mandos, con la misma lógica de cuota por usuario y tope global: `ASSISTANT_DAILY_MESSAGE_QUOTA`, `ASSISTANT_GLOBAL_DAILY_CAP` (obligatoria en pro; valor inicial `100`, con `30` mensajes por usuario y día) y `ASSISTANT_RATE_LIMIT_PER_MINUTE`. `ASSISTANT_ENABLED=false` lo desactiva. Detalle de cada variable en [despliegue-gcp.md](despliegue-gcp.md).

## Riesgos aceptados

- Quien tenga acceso a la base de datos puede cambiar overrides. El acceso se limita a la cuenta de GCP y al proyecto de Supabase del autor.
- Los límites por IP no son una barrera frente a quien llame directamente a la API (ver la sección de limitaciones del README). Lo que acota el gasto son la cuota por usuario y el tope global, que no dependen de la IP.
- El registro de la API queda cerrado por defecto: ningún usuario nuevo puede gastar cuota sin que el operador lo cree.
