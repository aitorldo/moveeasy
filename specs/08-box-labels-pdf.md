# Spec 08 — Etiquetas de cajas y exportación a PDF

- **Estado:** Cerrada v1.1
- **Depende de:** spec 02 (cálculo de cajas), spec 04 (frontend), spec 06 (plan de cajas y detalle de contenido), spec 03 (auth)
- **Fuera de alcance:** checklist por fases en PDF (módulo posterior; este diseño debe poder reutilizar el mismo adaptador de PDF), impresión directa, envío por email, presupuesto en PDF, peso estimado por caja, notas por caja, habitación de destino, deep link en el QR, layout térmico 100 × 150 mm.

## Historial de cambios

| Versión | Cambio |
|---------|--------|
| 0.1 | Borrador. |
| 1.1 | Detectado al implementar el frontend: la pantalla del plan permite elegir el **nivel de contenido** (minimalista, normal, abundante), que cambia las cajas. Se añade el parámetro opcional `content_level` (defecto `normal`) para que las etiquetas coincidan con el plan que se está viendo (§5.1, §6, §7). Sin cambios de dominio. |
| 1.0 | Cierre tras mapear el repo (Paso 0). Las cajas **no se persisten** (el plan se calcula bajo demanda), por lo que desaparece el estado «desactualizadas» y el 409 `BOXES_OUTDATED` (§5.2, CA-8). Peso y notas por caja se omiten en v1 (§3). Numeración global derivada del orden del plan (§5.1). Nombres reales del repo (§7). Preguntas abiertas resueltas con la propuesta por defecto (§12). |

---

## 1. Objetivo

Generar automáticamente, a partir del plan de cajas ya calculado, un **PDF descargable con una etiqueta imprimible por caja**, con la información útil para empaquetar, transportar y desembalar sin abrir la caja.

## 2. Historias de usuario

1. Como usuario, quiero descargar un PDF con las etiquetas de todas mis cajas para imprimirlas y pegarlas.
2. Como usuario, quiero poder descargar solo las etiquetas de una habitación o de cajas concretas (p. ej. reimprimir una que se ha estropeado).
3. Como usuario, quiero identificar de un vistazo las cajas frágiles y saber cómo colocarlas.
4. Como usuario, quiero un código de referencia (con QR) en la etiqueta para identificar la caja en la app (ver 5.4).

## 3. Contenido de la etiqueta

Cada etiqueta es **autosuficiente** y legible de lejos. Campos, por orden de prioridad visual:

| # | Campo | Regla |
|---|-------|-------|
| 1 | **Número de caja** | Formato `07 / 32` (nº de caja / total de cajas **de la mudanza**, no del filtro). Tipografía muy grande. |
| 2 | **Habitación de origen** | Nombre de la habitación (p. ej. "Cocina"). Las cajas del plan nunca mezclan habitaciones. |
| 3 | **Tamaño de caja** | Grande / Mediana / Pequeña (texto). |
| 4 | **Contenido resumido** | Hasta `MAX_ITEMS_PER_LABEL` (por defecto 8) líneas `cantidad × objeto`. Si hay más: `+ N objetos más (ver app)`. Ordenado por: frágiles primero, luego por cantidad desc, luego por nombre. Las líneas de contenido estimado (spec 02) se muestran con su etiqueta en español (p. ej. «Libros (estimado)»). |
| 5 | **Frágil** | Si la caja es frágil (`PlanBox.fragile`; las cajas frágiles nunca se mezclan con las normales, por lo que equivale a «contiene algún objeto frágil»): banda con icono de copa rota + texto **FRÁGIL**, y texto "ESTE LADO ARRIBA" + flechas ↑. No depende solo del color. |
| 6 | **Código de referencia / QR** | Código corto opaco (ver 5.4). |
| 7 | **Nombre de la mudanza / fecha** | Pie pequeño: nombre de la mudanza y fecha de mudanza (si existe). |

**Omitido en v1** (decisión v1.0): peso estimado y aviso «PESADA», notas del usuario por caja, habitación de destino y prioridad de apertura. El dominio actual no tiene peso por caja ni objeto, ni notas por caja (`RoomItem.notes` no llega a `BoxLine`); añadirlos exigiría cambiar el dominio y el cálculo del plan. Mejora futura. **No se inventa ningún dato.**

## 4. Formatos de salida (layouts)

| `layout` | Descripción | Etiquetas por página |
|----------|-------------|----------------------|
| `sheet_a4` *(por defecto)* | Hoja A4 vertical, rejilla 2 columnas × 4 filas (≈ 99 × 67 mm por etiqueta, con márgenes de corte) | 8 |
| `single_a6` | Una etiqueta por página A6 horizontal (impresoras de etiquetas / pegar grande) | 1 |

- Marcas de corte discretas en `sheet_a4`.
- Impresión pensada para **blanco y negro**: sin depender de color ni de fondos oscuros extensos; contraste texto/fondo ≥ 7:1 (negro sobre blanco).
- Tipografía embebida con soporte de caracteres españoles (á, é, ñ, ¿, ¡…): Bitstream Vera, incluida en ReportLab (licencia libre). Tamaño mínimo de texto 9 pt; número de caja ≥ 48 pt (en `sheet_a4` la altura de la etiqueta lo permite).
- Idioma de las etiquetas: español. Todos los textos fijos viven en **una única tabla de constantes** (`LABEL_TEXTS`) para poder internacionalizar después.
- Sin emojis: los iconos (copa rota, flechas) se dibujan con primitivas vectoriales.

## 5. Reglas de negocio

### 5.1 Selección y numeración de cajas
- El caso de uso calcula **siempre el plan completo** de la mudanza (`BuildPackingPlan` sin `room_id`) y después filtra. Así la numeración no depende del filtro.
- El plan se calcula con el `content_level` pedido (el mismo que ve el usuario en la pantalla del plan). Cambiarlo cambia las cajas y, por tanto, la numeración.
- **Orden global** (y número de caja): por `Room.position` (orden en que el plan devuelve las habitaciones), luego tamaño (pequeña, mediana, grande: `BOX_ORDER`) y luego `n` del id. El total es el número de cajas del plan completo. La numeración es determinista: mismo inventario, misma numeración. Si el usuario cambia el inventario, el plan y los números se recalculan (las etiquetas ya impresas dejan de corresponder; el frontend lo advierte, ver §7).
- Por defecto: todas las cajas de la mudanza del usuario.
- Filtros opcionales y combinables (intersección): `room_id`, `box_ids[]` (ids de caja del plan, formato `{room_id}-{tamaño}-{n}`; se deduplican).
- Orden de impresión: por número de caja ascendente.
- Si la mudanza no tiene cajas, o un filtro no devuelve cajas → error de negocio `NO_BOXES_MATCH` (422). Nunca un PDF vacío.
- Una habitación o una caja inexistente, de otra mudanza o de otro usuario → 404 uniforme.

### 5.2 Estado previo (sustituye al «cajas desactualizadas» del borrador)
- Las cajas **no se persisten**: el plan se calcula en cada petición a partir del inventario actual. Por tanto las etiquetas reflejan siempre el inventario vigente y no existe el estado «desactualizadas» ni el error 409.
- Consecuencia a documentar para el usuario: tras editar el inventario, hay que **reimprimir** las etiquetas afectadas (la numeración y el contenido pueden cambiar).

### 5.3 Truncado y saneado de texto
- Todo texto de usuario (nombre de habitación, nombres de objeto, nombre de mudanza) se trata como **no confiable**: se normaliza (Unicode NFC), se eliminan caracteres de control (los saltos de línea pasan a espacio), se eliminan los caracteres que la fuente no cubre (sin excepción), se **escapa** para el motor de PDF y se trunca a longitud máxima por campo con "…".
- Un objeto con nombre muy largo se ajusta a 2 líneas máximo y se trunca.
- No se debe romper el layout con textos extremos (probado con casos límite).

### 5.4 Código de referencia / QR
- Cada etiqueta lleva un QR y su texto equivalente legible `ME-<move_short>-<box_no>` (ej. `ME-7K3Q-07`). `move_short` son 4 caracteres derivados de forma determinista del `move_id` (hash, alfabeto sin ambiguos); no permite reconstruir el id.
- El QR **no contiene datos personales ni contenido**: solo ese código opaco. **Nunca** emails, direcciones, ni listado de objetos. Sin deep link en v1.
- El QR **no concede acceso**.
- Se usa el generador QR integrado de ReportLab (sin dependencia extra).

### 5.5 Límites de recursos
- `MAX_BOXES_PER_PDF` (por defecto 200). Si se excede → 422 `TOO_MANY_BOXES` con mensaje de usar filtros. También limita la longitud de `box_ids`.
- Tiempo máximo de generación (por defecto 15 s) y tamaño máximo del PDF (por defecto 10 MB); si se superan → 500 genérico `LABEL_RENDER_FAILED` sin detalles.
- La generación (CPU) se ejecuta fuera del bucle de eventos (hilo), para no bloquear la API.
- Rate limiting específico del endpoint (por defecto 10 peticiones/min por usuario).

### 5.6 Privacidad y datos
- El PDF se genera **en memoria y no se persiste**. Se devuelve en una respuesta directa.
- No se registran en logs contenidos de las cajas ni nombres: solo ids, nº de etiquetas, layout y duración.
- Cabeceras: `Content-Type: application/pdf`, `Content-Disposition: attachment; filename="moveeasy-etiquetas-<slug>.pdf"` (slug saneado a `[a-z0-9-]`, sin nombre de mudanza: `<slug>` es el layout), `Cache-Control: no-store`, `X-Content-Type-Options: nosniff`.

## 6. Interfaz (API)

`GET /api/v1/moves/{move_id}/box-labels.pdf` (router de mudanzas, autenticado como el resto).

Query params (todos opcionales, validados con Pydantic):
- `layout`: `sheet_a4` | `single_a6` (defecto `sheet_a4`)
- `content_level`: `minimalista` | `normal` | `abundante` (defecto `normal`): el mismo que el del plan de cajas
- `room_id`: UUID de habitación
- `box_ids`: lista de ids de caja (máx. `MAX_BOXES_PER_PDF`; parámetro repetido `box_ids=a&box_ids=b`)

Respuestas:

| Código | Caso |
|--------|------|
| 200 | PDF generado (`application/pdf`) |
| 401 | No autenticado |
| 404 | Mudanza/habitación/caja inexistente **o de otro usuario** (mismo 404) |
| 422 | Parámetros inválidos, `layout` desconocido (`VALIDATION_ERROR`), demasiadas cajas (`TOO_MANY_BOXES`), sin cajas o filtro sin resultados (`NO_BOXES_MATCH`) |
| 429 | Rate limit (`RATE_LIMITED`, con `Retry-After`) |
| 500 | Error de generación (`LABEL_RENDER_FAILED`, mensaje genérico) |

Errores con el formato estándar `{"error": {"code", "message"}}`.

## 7. Diseño por capas (Clean Architecture)

**domain** (Python puro, sin ReportLab ni frameworks): `moveeasy/domain/labels.py`
- `LabelLayout` (enum), `BoxLabel` (value object inmutable: `number`, `total`, `room_name`, `size`, `lines` ya saneadas y truncadas, `hidden_count`, `is_fragile`, `reference_code`, `move_name`, `move_date`).
- `LabelContentPolicy`: construye un `BoxLabel` desde un `PlanBox` + nombres (ordenación 3, saneado/truncado 5.3, fragilidad).
- `ReferenceCode`: generación determinista del código de referencia.
- Errores de dominio: `NoBoxesMatchError`, `TooManyBoxesError`.

**application**: `moveeasy/application/generate_box_labels.py`
- `GenerateBoxLabelsUseCase(moves, rooms, plan_builder, renderer, max_boxes)` con `execute(owner_id, move_id, filters, layout) -> bytes`. Reutiliza `BuildPackingPlan` (no hay `BoxRepository`) y verifica la propiedad (404 vía `ResourceNotFoundError`) en el caso de uso.
- Puerto `LabelRenderer` (ABC en `application/ports.py`): `render(labels: Sequence[BoxLabel], layout: LabelLayout) -> bytes`.

**infrastructure**: `moveeasy/infrastructure/pdf/`
- `ReportLabLabelRenderer` implementa `LabelRenderer`: QR nativo, fuente embebida, icono frágil vectorial, layouts `sheet_a4` y `single_a6`, escape, metadatos (título, idioma `es`), `LABEL_TEXTS`.
- Configuración (límites, rate limit) vía `Settings`, sin valores mágicos.

**interfaces/api**: ruta en `routers/moves.py`, esquema de query, mapeo de errores de dominio → HTTP, dependencia `get_current_user_id`, rate limit propio por usuario.

**Frontend** (spec 04): en la vista del plan de cajas.
- Botón «Descargar etiquetas (PDF)» con selector de formato y filtro por habitación; envía el `content_level` del plan que se está viendo.
- Estado de carga y error con `aria-live="polite"`; operable por teclado, foco visible, nombre accesible claro; contraste AA; la descarga usa la sesión existente (cliente de la API con Bearer; el token no va en la URL) y descarga el `Blob`.
- Aviso permanente: «Si cambias el inventario, vuelve a imprimir las etiquetas».
- Mensaje claro ante 429 (esperar), 422 `NO_BOXES_MATCH` y error genérico.

## 8. Seguridad (OWASP Top 10) — riesgos a vigilar

| Riesgo | Aplicación en esta feature | Mitigación |
|--------|----------------------------|------------|
| A01 Broken Access Control | IDOR sobre `move_id`/`box_ids`/`room_id` | Verificación de propiedad en el caso de uso; 404 uniforme; test con dos usuarios |
| A03 Injection | Texto de usuario dentro de PDF (marcado tipo XML en `Paragraph` de ReportLab) y en `Content-Disposition` | No se usa `Paragraph` con texto de usuario: se dibuja con `drawString` y, donde se use marcado, se escapa; saneado NFC/control; filename fijo `[a-z0-9-]` |
| A04 Insecure Design / DoS | PDFs enormes, peticiones repetidas | Límites 5.5, timeout, hilo aparte, rate limit |
| A05 Misconfiguration | Cabeceras de descarga | Cabeceras 5.6 |
| A06 Vulnerable Components | ReportLab (y pypdf en dev) | Versiones fijadas en requirements, `pip-audit` ya en CI, fuente con licencia libre |
| A09 Logging Failures | Fuga de contenido en logs | No loguear contenido; solo metadatos |
| Privacidad | QR/PDF con datos personales | QR opaco; PDF no persistido |

## 9. Casos límite (deben tener test)

1. Mudanza sin cajas calculadas → `NO_BOXES_MATCH` (422), no PDF vacío.
2. *(Sustituye al «cajas desactualizadas»)* Tras modificar el inventario, la siguiente petición refleja el inventario nuevo (no hay estado obsoleto).
3. 1 sola caja; exactamente 8 cajas (página completa); 9 cajas (segunda página con 1 etiqueta).
4. Caja con 0 líneas → etiqueta válida con texto "Contenido variado".
5. Caja con > 8 líneas → truncado con "+ N más".
6. Nombre de objeto/habitación/mudanza de 300 caracteres, con acentos, ñ, comillas, `<b>`, `&`, `%`, saltos de línea y caracteres de control.
7. Emojis o caracteres fuera de la fuente → se eliminan/sustituyen por `?`, sin excepción.
8. Caja frágil con un solo objeto frágil entre varios → marcada frágil y objeto frágil visible en las líneas (frágiles primero).
9. *(Sustituye al caso de peso)* La etiqueta no contiene peso ni aviso «PESADA».
10. `box_ids` con ids de otro usuario o inexistentes → 404 sin PDF parcial.
11. `box_ids` duplicados → se deduplican.
12. Más de `MAX_BOXES_PER_PDF` → 422.
13. `layout` inválido → 422.
14. Numeración al filtrar: la caja 07 sigue siendo `07 / 32`.
15. Rate limit excedido → 429.
16. Fecha de mudanza ausente → pie sin fecha.
17. `box_ids` mal formado (no `{uuid}-{tamaño}-{n}`) → 422.

## 10. Criterios de aceptación

- **CA-1** Dado un usuario con cajas en su plan, cuando pide `GET .../box-labels.pdf`, entonces recibe 200, `application/pdf`, un PDF válido con una etiqueta por caja y número de páginas = ⌈cajas/8⌉ en `sheet_a4`.
- **CA-2** Cada etiqueta contiene nº `N / total`, habitación, tamaño, contenido (máx. 8 líneas + resumen), código de referencia y QR.
- **CA-3** Toda caja frágil muestra la marca FRÁGIL (icono + texto) y "ESTE LADO ARRIBA".
- **CA-4** Con `layout=single_a6` se genera exactamente una etiqueta por página.
- **CA-5** Con `room_id` o `box_ids` solo se imprimen esas cajas, conservando su numeración global.
- **CA-6** Un usuario no puede obtener etiquetas de cajas ajenas (404) ni sin autenticar (401).
- **CA-7** Textos con marcado/caracteres especiales no rompen el PDF ni se interpretan como marcado.
- **CA-8** *(Reformulado en v1.0)* Las etiquetas se generan siempre desde el plan recalculado con el inventario actual; no hay datos obsoletos ni 409. Una mudanza sin cajas devuelve 422 `NO_BOXES_MATCH` y no se genera PDF.
- **CA-9** El PDF no se almacena en servidor; los logs no contienen contenido de cajas.
- **CA-10** El PDF tiene metadatos (título, idioma `es`), texto seleccionable y contraste AA/AAA; la UI de descarga es operable por teclado y anuncia estado con ARIA.
- **CA-11** Tests: cobertura de domain/application de esta feature ≥ 80 % (el proyecto exige 90 % global); tests de integración de API e infraestructura en verde; lint y CI en verde.

## 11. Plan de tests (junto al código)

- **Unit domain:** `LabelContentPolicy` (orden, truncado, fragilidad, saneado), `ReferenceCode` (determinista, sin PII), numeración.
- **Unit application:** caso de uso con fakes de repositorios y `FakeLabelRenderer` (propiedad, filtros, límites, deduplicación, errores, numeración global).
- **Integración infrastructure:** `ReportLabLabelRenderer` genera bytes `%PDF`; con `pypdf` se verifica nº de páginas, textos clave ("FRÁGIL", "07 / 32"), metadatos y que el texto malicioso aparece literal. Pruebas con 1, 8, 9 y 200 etiquetas (tiempo razonable).
- **Integración API:** 200/401/404/422/429, cabeceras de descarga, aislamiento entre dos usuarios.
- **Frontend:** test de componente del botón (estados, aria-live, teclado) con vitest y MSW.

## 12. Decisiones tomadas

- ReportLab como librería de PDF, detrás del puerto `LabelRenderer` (sin libs de sistema en Docker, QR nativo, reutilizable para el checklist PDF). `pypdf` solo en `requirements-dev.txt`.
- PDF generado en memoria, no persistido.
- Layouts v1: `sheet_a4` (8/página) y `single_a6`.
- QR opaco (solo identificador), sin datos personales. Sin deep link (se revisará tras la Fase B de despliegue).
- Sin layout térmico 100 × 150 mm en v1.
- Sin estado «desactualizadas»/409, sin peso y sin notas por caja (ver cambios v1.0).
