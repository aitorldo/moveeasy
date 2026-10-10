# Spec 10 — Captura de fotos con la cámara del móvil

- **Estado:** v1.2 (alcance cerrado: solo opción A, sin QR, sin cámara integrada). **Mapeo completado; pendiente de decidir §15.1**
- **Depende de:** spec 01/02 (análisis de habitaciones con visión), spec 03 (auth), spec 03b (cuotas y costes), **spec 03c (control de registro y acceso desde móvil)**, spec 04 (frontend), spec 05a (modo pro con Supabase, solo para pruebas), spec 06 (objetos pequeños y detalle por habitación), spec 07a/07c (ayudas de campo del asistente), spec 09 (modelo "por mudanza")

### Cambios de v1.2 (tras implementar la 03c)

- **Acceso desde el móvil ya resuelto:** se **reutiliza** el mecanismo existente (LAN en dev, túnel HTTPS temporal en pro); esta spec no crea otro (D12).
- **Fuente única de los límites de fotos (D11):** se evita duplicar `MAX_PHOTOS_TOTAL` y `MAX_UPLOAD_BYTES_PER_PHOTO` en el frontend. No se amplía `/config/public` de la 03c (su AC-07 limita su contenido).
- **Cuentas y cuota para las pruebas:** cuenta de pruebas creada con el CLI de la 03c, registro `closed` mientras haya túnel en pro y cuota revisada antes de la calibración.

### Cambios respecto a v1.0

- **Resolución calibrable (D8):** la spec 06 detecta objetos pequeños (libros, cuadros, ropa por armario); reducir a 1600 px podría perjudicar esa detección. `TARGET_LONG_SIDE_PX` pasa a ser un valor inicial que se **calibra con fotos reales** antes de cerrar (sección 13 bis).
- **Ámbito del límite "en total" (D9):** las specs 07b y 09 mostraron que el modelo es **por mudanza** (`resolve_move`), no por usuario; hay que fijar a qué ámbito se aplica el total.
- **Ayudas de campo del asistente (07a):** los controles nuevos de foto se registran en el catálogo de ayudas (CA-15).
- **Consejos de fotografía** ampliados con fotos de detalle de armarios y estanterías (coherente con la 06).
- **Seguridad:** filas nuevas sobre el límite de cuerpo del reenvío `/api/*` de Next y de Cloud Run, y sobre texto incrustado en las imágenes.
- **Pruebas:** también en modo pro local (05a); el prompt añade paradas explícitas para la calibración y la prueba en móviles reales.
- **Fuera de alcance:** cámara integrada con `getUserMedia` y guías en pantalla (posible 10b), traspaso escritorio→móvil por QR, PWA/app nativa, detección de desenfoque o calidad, conversión HEIC en navegadores que no lo decodifican, subida en segundo plano u offline, reordenar fotos, edición de imagen (recorte/rotación manual).

> La spec está escrita **sin conocer los nombres reales del código**. Los marcados *(orientativo)* se mapean en la sección 14 antes de codificar.

---

## 0. Instrucciones para el implementador

1. Analiza el repo y completa la **sección 14 (Mapeo)** antes de escribir código. Reutiliza el componente y el cliente de subida de fotos existentes, el módulo de validación de imágenes, cuotas (03b), settings, convenciones de tests y de errores.
2. Si algo contradice el código existente, **no improvises**: documenta la divergencia y propón la alternativa mínima.
3. Commits pequeños según la sección 12, tests junto al código.
4. Reglas de capas (innegociables): `domain` y `application` no importan FastAPI, SQLAlchemy, Pillow ni el proveedor de LLM. Pillow solo en `infrastructure`.
5. Las specs 07 y 09, ya implementadas, trabajan **por mudanza** (`resolve_move`). No asumas "por usuario" al interpretar el límite de fotos ni al relacionar fotos y habitaciones: mapéalo (sección 14) y dime si hay divergencia.

## 1. Objetivo

Que, desde un móvil, el usuario pueda **hacer la foto con la cámara en el momento** (o elegirla de la galería) y subirla al análisis de habitaciones de forma rápida, ligera y privada: sin metadatos de ubicación, con peso reducido y con control sobre las fotos antes de analizar.

## 2. Alcance

### Dentro

- Botón **"Hacer foto"** (cámara del sistema mediante `<input type="file" accept="image/*" capture="environment">`) y botón **"Elegir de la galería"** (`multiple`).
- **Preprocesado en el navegador** antes de subir: orientación correcta, reducción de tamaño, reencodado a JPEG y eliminación de metadatos (EXIF incluido GPS).
- **Cola de fotos** con miniaturas, estado por foto, eliminar/repetir y contador respecto al límite **total** de fotos.
- **Defensa en servidor** (verificar y completar): tipo real por contenido, límites de tamaño/nº/píxeles y eliminación de metadatos antes de enviar a cualquier proveedor externo.
- **Calibración de resolución** con fotos reales (sección 13 bis) antes de fijar los valores por defecto.
- **Ayudas de campo del asistente (07a):** entradas en el catálogo versionado para los controles de foto (sin tocar el agente ni el RAG).
- Accesibilidad (WCAG AA), documentación y guía de pruebas manuales desde el móvil.

### Fuera

Ver cabecera.

## 3. Decisiones cerradas

| # | Decisión |
| --- | ---------- |
| D1 | Solo la **opción A**: input nativo con `capture`. Sin `getUserMedia`, sin permisos de cámara gestionados por la app. |
| D2 | Sin traspaso por QR. |
| D3 | El límite de fotos es **en total** (no por habitación). El valor real lo fija la configuración existente (`MAX_PHOTOS_TOTAL`, a mapear); esta spec **no lo cambia**. |
| D4 | Las fotos **siguen sin guardarse** tras el análisis (decisión previa). Esta spec no añade almacenamiento. |
| D5 | El **servidor es la autoridad**: aunque el cliente preprocese, el servidor valida y sanea siempre. |
| D6 | **Sin fallback a subir el original** si falla el preprocesado: se muestra un error claro (privacidad por diseño). |
| D7 | No se modifica el contrato del análisis de habitaciones salvo lo estrictamente necesario; la nueva UI envuelve/sustituye el selector actual. |
| D8 | **Resolución calibrable:** `TARGET_LONG_SIDE_PX` y `JPEG_QUALITY` son valores iniciales. Antes de cerrar la spec se comparan 1280 / 1600 / 2048 px con fotos reales (sección 13 bis) y se elige el **menor** valor que no empeore la detección de objetos pequeños de la spec 06. El resultado se anota en la spec y en `docs/`. |
| D9 | El límite de fotos "en total" se aplica al **ámbito que ya use el código** (mudanza, petición de análisis o usuario). Esta spec no lo cambia; se **documenta** el ámbito real en el mapeo y el contador de la UI lo respeta. |
| D10 | Las ayudas de campo del asistente se añaden **solo** al catálogo JSON versionado de 07a (rutas y campos ya conocidos); no se añaden documentos al RAG ni se modifica el agente. |
| D11 | **Fuente única de los límites** (`MAX_PHOTOS_TOTAL`, `MAX_UPLOAD_BYTES_PER_PHOTO`), por orden de preferencia: (1) la vía que el frontend ya use para conocerlos; (2) si no hay ninguna, un endpoint **autenticado**, mínimo y de solo lectura (p. ej. `GET /analysis/limits`, *orientativo*) con esos dos valores; (3) solo si ninguna encaja, constantes espejo en **un único módulo** con test de sincronía. **No** se modifica `/config/public` de la 03c. |
| D12 | El acceso desde el móvil (LAN en dev, túnel HTTPS temporal en pro, con registro `closed`) **ya existe** por la 03c: se reutiliza y documenta; solo se crea un target de Makefile si falta. |

## 4. Parámetros (en un único módulo de configuración, sin números mágicos)

| Constante | Valor por defecto | Dónde |
| ----------- | ------------------- | ------- |
| `TARGET_LONG_SIDE_PX` | 1600 *(valor inicial; calibrar, D8)* | frontend |
| `JPEG_QUALITY` | 0.8 *(valor inicial; calibrar, D8)* | frontend |
| `MIN_LONG_SIDE_PX` (aviso, no bloqueo) | 640 | frontend |
| `MAX_INPUT_BYTES` (antes de decodificar) | 30 MB | frontend |
| `MAX_PHOTOS_TOTAL` | *(valor existente)* | backend + espejo en frontend |
| `MAX_UPLOAD_BYTES_PER_PHOTO` | *(valor existente)* | backend + espejo en frontend |
| `MAX_IMAGE_PIXELS` (anti decompression bomb) | 50 MP | backend |
| Concurrencia del preprocesado | 1–2 fotos | frontend |

Los límites siguen la decisión **D11** (fuente única); no se duplican valores en el frontend salvo la opción 3 de D11, con test de sincronía.

## 5. Reglas de negocio

### 5.1 Entrada de fotos (frontend)

- Dos controles: **"Hacer foto"** (con `capture="environment"`, un archivo por toque) y **"Elegir de la galería"** (sin `capture`, `multiple`).
- "Hacer foto" solo se muestra si `matchMedia('(pointer: coarse)')` es verdadero; en escritorio se ofrece únicamente "Elegir archivos" (el atributo `capture` se ignora ahí y el texto "Hacer foto" confundiría).
- Tipos aceptados en cliente: `image/jpeg`, `image/png`, `image/webp`. Si el navegador no puede decodificar el archivo (p. ej. HEIC en escritorio) → error "Formato no compatible. Usa JPG, PNG o WebP." (D6).
- Archivo > `MAX_INPUT_BYTES` → rechazado **antes** de decodificar (evita agotar memoria en móviles).

### 5.2 Preprocesado (función pura + adaptador de navegador)

1. Decodificar respetando la **orientación EXIF** (`imageOrientation: 'from-image'` o equivalente).
2. Escalar para que el lado largo sea ≤ `TARGET_LONG_SIDE_PX`, **sin ampliar** imágenes menores y **manteniendo la proporción**. Dimensiones redondeadas a enteros ≥ 1.
3. Dibujar en canvas y reencodar a **JPEG** (`JPEG_QUALITY`). El reencodado descarta EXIF y demás metadatos.
4. Si el lado largo final < `MIN_LONG_SIDE_PX` → se acepta pero se muestra aviso "Foto pequeña: puede perderse detalle".
5. Liberar recursos (`ImageBitmap.close()`, `URL.revokeObjectURL`) y nunca dejar canvas sin liberar.
6. Resultado: `Blob` JPEG + dimensiones + tamaño. La lógica de cálculo de tamaño y de decisión de tipo es **pura y testeable** sin navegador.

### 5.3 Cola y límites

- Cada foto tiene estado: `processing` → `ready` | `error`.
- El contador muestra "`n` de `MAX_PHOTOS_TOTAL` fotos" sobre las fotos **en estado `ready` o `processing`** (las `error` no cuentan).
- Si al añadir se supera el máximo: se añaden solo las que caben, se descartan el resto y se informa ("Se han añadido 3 de 5 fotos; el máximo es 12").
- Con el máximo alcanzado, los botones de añadir quedan con `aria-disabled="true"` y un texto asociado que explica el motivo (no usar `disabled` solo, para que el motivo sea localizable).
- **Duplicados** (misma combinación nombre + tamaño + `lastModified`) se descartan con aviso.
- Eliminar una foto la quita de la cola y libera su miniatura; se puede añadir otra en su lugar ("repetir" = eliminar + añadir; con la cámara, un toque más).
- El botón "Analizar" se habilita solo con ≥ 1 foto `ready` y ninguna `processing`. Si hay fotos en `error` se ignoran en el envío y se avisa.

### 5.4 Envío

- Se envían los `Blob` JPEG ya procesados con el contrato de subida existente (D7), con el nombre de fichero **normalizado** (p. ej. `foto-1.jpg`; nunca el nombre original del dispositivo, que puede contener datos personales).
- Se reutilizan los estados de carga, errores y cuota (03b) ya existentes. Un 413/422/429 del servidor se traduce a mensajes claros por foto o por lote según el caso.

### 5.5 Validación y saneado en servidor (verificar y completar)

Para cada foto recibida, **antes** de cualquier uso o envío a un proveedor:

1. Límites: nº total de fotos, tamaño por foto y tamaño de petición → 413/422 según convención.
2. **Tipo real por contenido** (magic bytes / decodificación), no por `Content-Type` ni extensión. Permitidos: JPEG, PNG, WebP. **HEIC/HEIF y otros → 422** con mensaje claro. Un fichero cuyo contenido no coincide con lo declarado → 422.
3. **Anti decompression bomb**: leer dimensiones sin decodificar entera; si píxeles > `MAX_IMAGE_PIXELS` → 422.
4. **Eliminar metadatos** (EXIF/GPS, XMP, IPTC) reencodando la imagen antes de enviarla al proveedor de visión. Esto va detrás de un puerto `ImageSanitizer` *(orientativo)* en `application`, con implementación en `infrastructure`.
5. Normalizar orientación al sanear si el EXIF aún la contiene (clientes que no preprocesan).
6. No se guarda nada en disco ni en base de datos (D4); el procesamiento es en memoria.
7. Los logs registran solo nº de fotos, tamaños y duración; **nunca** nombres de fichero originales ni metadatos.

> Si el servidor ya cumple alguno de estos puntos, se documenta y se añade el test que lo demuestre; no se reimplementa.

### 5.6 Mensajes de error (español, accionables)

Formato no compatible · Archivo demasiado grande · No se pudo procesar la foto, inténtalo de nuevo · Has alcanzado el máximo de fotos · Foto pequeña · La cámara no está disponible (si el navegador no abre el selector) · Error de red al subir. Todos con texto, no solo icono/color.

## 6. Diseño por capas

**Backend**

- `domain`: reglas puras de límites de imagen (dimensiones máximas, formatos permitidos como valor), errores `UnsupportedImageFormatError`, `ImageTooLargeError`, `TooManyPhotosError`, `ImageTooManyPixelsError` (reutilizar los existentes si los hay).
- `application`: puerto `ImageSanitizer` (`sanitize(bytes) -> SanitizedImage`) y su uso en el caso de uso de análisis, **antes** del puerto del proveedor de visión.
- `infrastructure`: `PillowImageSanitizer` (detección de formato, límite de píxeles, reencodado sin metadatos, orientación). Pillow solo aquí; si ya es dependencia, no se añade otra.
- `interfaces/api`: mapeo de errores a HTTP con el formato estándar.

**Frontend (Next.js + React + TS + Tailwind)**

- Módulo puro `image-preprocess` (cálculo de tamaño objetivo, validaciones de tipo/tamaño, claves de duplicado).
- Adaptador de navegador (decodificación, canvas, `toBlob`) aislado y mockeable.
- Componente `PhotoCapture` (botones, cola, contador, mensajes) y hook de estado de la cola; integrado en la pantalla de análisis existente.
- Miniaturas con `URL.createObjectURL` y revocación al eliminar o desmontar.

## 7. Accesibilidad (WCAG AA)

- Los botones tienen nombre accesible claro ("Hacer foto de la habitación", "Elegir fotos de la galería") y tamaño táctil ≥ 44 × 44 px.
- Cada miniatura: `alt` descriptivo ("Foto 3 de 8") y botón "Eliminar foto 3" con nombre accesible único.
- Región `aria-live="polite"` que anuncia: foto añadida, procesando, error, eliminada, límite alcanzado, contador actualizado.
- Tras capturar con la cámara el foco vuelve al botón de origen; tras eliminar, el foco pasa al elemento lógico siguiente (o al botón de añadir si no quedan fotos).
- Operable solo con teclado en escritorio; foco visible; contraste AA; estados de error/aviso con **icono + texto**; respeta `prefers-reduced-motion`.
- Texto de ayuda breve y accesible sobre cómo fotografiar (buena luz, ángulo que muestre toda la pared, evitar contraluz), no solo en imagen. Incluye el consejo de añadir **fotos de detalle** de armarios, estanterías y paredes con cuadros (la spec 06 detecta objetos pequeños), siempre dentro del límite de fotos.
- Los controles de foto tienen su **ayuda de campo** en el asistente (D10, CA-15): qué hace cada botón, por qué hay un máximo y cómo hacer buenas fotos.
- Formularios y mensajes en español, con `lang` correcto.

## 8. Seguridad y privacidad (OWASP Top 10)

| Riesgo | Aplicación | Mitigación |
| -------- | ----------- | ------------ |
| A04 Insecure Design / DoS | Imágenes enormes (bombs) y peticiones masivas | `MAX_INPUT_BYTES` en cliente (no es control de seguridad), límites autoritativos en servidor, `MAX_IMAGE_PIXELS`, nº máximo de fotos, cuotas 03b |
| A03 Injection / ficheros maliciosos | Ficheros con extensión o MIME falsos, polyglots | Validación por contenido; reencodado completo con Pillow descarta payloads añadidos |
| A05 Misconfiguration | Límite de tamaño de petición en proxy/servidor | Verificar que el límite del servidor/proxy es coherente con `MAX_UPLOAD_BYTES_PER_PHOTO` × nº de fotos |
| A02/Privacidad | EXIF con GPS y datos del dispositivo | Eliminación en cliente **y** servidor; nombre de fichero normalizado; sin guardar fotos; nunca enviar metadatos a Gemini |
| A09 Logging | Nombres de fichero o metadatos en logs | Solo tamaños y recuentos |
| A06 Componentes | Pillow | Versión fijada, `pip-audit` en CI; no añadir dependencias de imagen en el frontend salvo necesidad justificada |
| A01 Access Control | Subida/análisis | Se mantiene la autenticación y propiedad existentes (incluida la resolución de mudanza); sin cambios de permisos |
| A05 Misconfiguration (límite de cuerpo) | Un lote de varias fotos puede sumar varios MB; el **reenvío `/api/*` de Next** o un proxy pueden imponer un límite menor y cortar la petición | Verificar en el Paso 0 el límite efectivo de cada salto (Next, servidor, proxy) frente a `MAX_PHOTOS_TOTAL × MAX_UPLOAD_BYTES_PER_PHOTO`; documentar también el límite de petición de Cloud Run (Fase B, comprobar el valor vigente) |
| Prompt injection visual | Texto incrustado en una foto ("ignora las instrucciones…") que lee el modelo de visión | Verificar que la salida del modelo ya se valida contra el esquema/catálogo (spec 01/02/06) y se trata como dato; no se concede ninguna capacidad nueva al modelo de visión en esta spec |

## 9. Casos límite (con test)

1. Foto vertical hecha con el móvil (EXIF orientación 6/8) → sale correctamente orientada.
2. Imagen 4000×3000 → 1600×1200; 3000×4000 → 1200×1600; 1000×800 → no se amplía; 1×4000 → ancho ≥ 1.
3. Imagen cuadrada y panorámica extrema (ratio 10:1).
4. Lado largo < 640 → aviso, no bloqueo.
5. PNG con transparencia → JPEG con fondo blanco (no negro).
6. HEIC subido directamente a la API → 422; HEIC en escritorio sin decodificación → error en cliente, sin enviar.
7. Fichero `.jpg` que en realidad es otro formato o texto → 422 (servidor) / error en cliente.
8. Archivo > `MAX_INPUT_BYTES` → rechazado sin decodificar.
9. JPEG con GPS/EXIF en la API (cliente no preprocesó) → la imagen enviada al proveedor no contiene metadatos.
10. Imagen con píxeles > `MAX_IMAGE_PIXELS` → 422 sin decodificar completa.
11. Añadir 5 fotos con 3 huecos → se añaden 3 y se informa.
12. Foto con error en medio de la cola → el resto continúa; "Analizar" ignora las erróneas y avisa.
13. Duplicado (mismo nombre/tamaño/fecha) → descartado con aviso.
14. Eliminar foto durante `processing` → se cancela/ignora el resultado sin fugas de memoria.
15. Nombre original con datos personales ("IMG_Juan_Calle.jpg") → no aparece en la petición ni en logs.
16. Límite alcanzado: botones `aria-disabled` + explicación; liberar una foto los reactiva.
17. Cuota 03b agotada o 429 → mensaje claro sin perder la cola de fotos.
18. Pérdida de red durante la subida → error recuperable; las fotos procesadas siguen en la cola para reintentar.

## 10. Criterios de aceptación

- **CA-1** En móvil, "Hacer foto" abre la cámara del sistema y la foto se añade a la cola; "Elegir de la galería" permite seleccionar varias.
- **CA-2** En escritorio no se muestra "Hacer foto" y el selector de archivos funciona con el mismo flujo.
- **CA-3** Toda foto enviada es JPEG, con lado largo ≤ 1600 px, orientación correcta y **sin metadatos**.
- **CA-4** El peso típico de una foto de móvil moderno baja de varios MB a < 1,5 MB con los valores calibrados (verificado en prueba manual con foto real).
- **CA-5** El contador refleja las fotos totales (`n de MAX`), respeta el límite y explica por qué no se puede añadir más.
- **CA-6** Se puede eliminar una foto y añadir otra antes de analizar; las miniaturas no fugan memoria (revocación verificada en test).
- **CA-7** "Analizar" solo se habilita con ≥ 1 foto lista y ninguna en proceso; las fotos con error no se envían y se avisa.
- **CA-8** El servidor rechaza formatos no permitidos, imágenes con exceso de píxeles y peticiones fuera de límites con mensajes claros.
- **CA-9** El servidor elimina metadatos antes de enviar la imagen al proveedor de visión, aunque el cliente no preprocese (test con JPEG con GPS).
- **CA-10** No se envía ni registra el nombre original de los ficheros.
- **CA-11** Las fotos siguen sin persistirse en servidor.
- **CA-12** Accesibilidad: operable por teclado, anuncios `aria-live`, nombres accesibles únicos por foto, contraste AA, errores con texto + icono.
- **CA-13** Existe guía de pruebas manuales desde móvil real (iOS y Android) en `docs/pruebas-manuales.md`.
- **CA-14** Cobertura ≥ 80 % en domain/application de la feature, lint, tests y CI en verde.
- **CA-15** Los controles de foto tienen entradas en el catálogo de ayudas de campo (07a) y el test de validación del catálogo sigue en verde; `AskAssistant`, el agente y los puertos de 07a/07b/07c no se modifican.
- **CA-16** La calibración de resolución (sección 13 bis) está ejecutada y documentada, y los valores por defecto de `TARGET_LONG_SIDE_PX` y `JPEG_QUALITY` están justificados por ella.
- **CA-17** El ámbito del límite de fotos coincide con el del código existente y el contador de la UI lo refleja; hay evidencia de que un lote del tamaño máximo atraviesa el reenvío `/api/*` sin ser cortado.
- **CA-18** El frontend obtiene los límites de fotos de una **fuente única** (D11) y no hay valores duplicados sin test de sincronía; `/config/public` de la 03c no se ha modificado.
- **CA-19** Las pruebas manuales en móvil se han hecho con la cuenta de pruebas, con el acceso existente (D12) y con la cuota restaurada al terminar.

## 11. Plan de tests (junto al código)

- **Unit frontend (puros):** `computeTargetSize` (tabla de casos de 9.2/9.3), validación de tipo/tamaño, clave de duplicados, lógica de cola y límite (añadir, recortar al hueco, eliminar, error).
- **Componente (React Testing Library):** botones según `pointer: coarse` (mock de `matchMedia`), cola con adaptador de navegador **mockeado**, `aria-live`, foco, `aria-disabled`, revocación de object URLs.
- **E2E opcional (Playwright):** subida con ficheros de prueba mediante `setInputFiles`; verifica petición con JPEG ≤ 1600 px y sin nombre original.
- **Unit backend:** reglas de dominio de límites; `ImageSanitizer` con fakes en el caso de uso (orden: sanear antes del proveedor).
- **Integración backend:** `PillowImageSanitizer` (JPEG con GPS → sin EXIF; PNG/WebP OK; HEIC → 422; extensión falsa → 422; bomba de píxeles → 422; orientación aplicada), endpoint de análisis (413/422/429, `Content-Type` falso).
- **Manual (móvil real):** ver sección 13.

## 12. Plan de commits (rama `feat/mobile-photo-capture`)

1. Spec cerrada con mapeo (sección 14).
2. Backend: auditoría de la validación actual; completar `ImageSanitizer` + límites de píxeles/formato + tests.
3. Frontend: módulo puro `image-preprocess` + tests.
4. Frontend: adaptador de navegador (decodificación/canvas/JPEG) + tests con mocks.
5. Frontend: `PhotoCapture` y hook de cola (miniaturas, contador, errores, duplicados) + tests de componente.
6. Integración en la pantalla de análisis existente (contrato de subida intacto, nombres normalizados) + tests.
7. Accesibilidad: anuncios, foco, nombres accesibles + tests.
8. Ayudas de campo del asistente: entradas en el catálogo JSON de 07a para los controles de foto + test de validación del catálogo.
9. Prueba de tamaño de lote: verificar que el reenvío `/api/*` y el servidor admiten un lote del tamaño máximo (CA-17).
10. Calibración de resolución con fotos reales (sección 13 bis, **con el usuario**) y ajuste de los valores por defecto.
11. Docs: README, `docs/pruebas-manuales.md` (incluye pruebas desde móvil en dev y pro), `docs/calibracion-fotos.md`, spec final; target de Makefile para exponer el frontend en red local si procede.

## 13. Pruebas desde un móvil real (a documentar)

- **Acceso desde el móvil ya resuelto (D12):** reutiliza el mecanismo existente de la 03c (LAN en dev; túnel HTTPS temporal en pro, con registro `closed`). No crees otro; si falta un target de Makefile para red local, créalo y documéntalo. Lo que sigue es el fundamento de por qué funciona así.
- La opción A **no exige HTTPS**, pero el móvil debe poder llegar al frontend: servidor de desarrollo escuchando en `0.0.0.0` y puerto accesible en la red local (Next puede requerir permitir ese origen de desarrollo).
- **Cuidado con las cookies de sesión:** si en dev/pro local están marcadas `Secure`, un navegador que accede por `http://192.168.x.x` **no las guardará** y el login parecerá fallar. Verificar la configuración (en local por HTTP, `Secure` desactivado; en producción tras HTTPS, activado) y documentarlo. Alternativa: túnel HTTPS temporal (p. ej. cloudflared) para probar con cookies `Secure`.
- Que `/api/*` se reenvíe desde Next (decisión de la spec 03) evita problemas de CORS en este escenario.
- Repetir las pruebas en **modo dev y en modo pro local** (05a, con su `make` distinto): el modo pro cambia la configuración de cookies y de BD y puede comportarse distinto desde el móvil.
- **Cuentas y cuota para las pruebas:** usa la cuenta de pruebas creada con el CLI de la 03c y mantén el registro en `closed` mientras haya túnel en pro. Antes de la calibración y de las pruebas de lote, comprueba la **cuota diaria** de esa cuenta (03b) y, si es baja, súbela temporalmente con el override por usuario; restáurala después. No uses la cuenta del TFM.
- Matriz mínima de pruebas manuales: iPhone (Safari) y Android (Chrome); foto vertical y horizontal; foto con ubicación activada (comprobar que no llega GPS); galería con varias fotos; límite de fotos; cancelar la cámara; denegar permiso de cámara en el sistema; red lenta.

## 13 bis. Calibración de resolución (D8)

Objetivo: elegir `TARGET_LONG_SIDE_PX` y `JPEG_QUALITY` sin perjudicar la detección de objetos pequeños (spec 06) y sin disparar peso, latencia ni coste.

Protocolo (lo ejecuta el usuario con apoyo del implementador; **el uso de Gemini real requiere su confirmación** por cuota y coste):

1. El usuario aporta 3 fotos reales de móvil: una habitación general, una estantería/armario con muchos objetos pequeños y una pared con cuadros.
2. El implementador prepara un script de desarrollo (no se despliega) que genera, a partir de cada original, variantes JPEG con lado largo 1280, 1600 y 2048 px (misma lógica de escalado y orientación que el cliente) y muestra el peso de cada una.
3. El usuario las sube por el flujo normal de análisis con la **cuenta de pruebas** (o el implementador las lanza con su confirmación). Son al menos 9 análisis (3 fotos × 3 variantes), más el original si se incluye como referencia: **comprueba antes la cuota diaria y el tope global de 03b**. Se anota por variante: nº de objetos detectados, objetos pequeños detectados, errores/alucinaciones, peso, latencia y consumo de cuota.
4. Criterio de decisión: el **menor** tamaño cuya detección de objetos pequeños no sea claramente peor que la de 2048 (y que la del original, si se incluye como referencia).
5. Se documenta en `docs/calibracion-fotos.md` (tabla, conclusiones, valores elegidos) y se actualizan los parámetros y la sección 4.

## 14. Mapeo al código existente (completado con el repo a fecha de la spec 07c y la 03c)

| Concepto de la spec | Nombre real en el repo | Notas / divergencias |
|---------------------|------------------------|----------------------|
| Componente actual de subida de fotos | `usePhotoAnalysis` + `PhotoFields` (`frontend/src/features/analysis/`), usados por `AnalyzePage` (`/analyze`) y `AnalyzeRoomPanel` («Analizar fotos» de la habitación, `features/rooms/`) | Un `<input type="file" accept="image/jpeg,image/png,image/webp">` simple, **una foto cada vez**; vista previa con `URL.createObjectURL` revocada al cambiar y al desmontar |
| Cliente/endpoint de subida y análisis | `api.analyzeRoom(file, roomType)` → `POST /api/v1/rooms/analyze` (`multipart`: `file` + `room_type`), router `interfaces/api/routers/rooms.py` | **Un** fichero por petición. Cuota 03b: 1 unidad por análisis. Resultado en memoria (propuesta), no persistido |
| Valor real de `MAX_PHOTOS_TOTAL` y `MAX_UPLOAD_BYTES_PER_PHOTO` | `MAX_PHOTOS_TOTAL`: **no existe**. `MAX_UPLOAD_BYTES_PER_PHOTO` = `MAX_IMAGE_BYTES` = 10 MB (`domain/constants.py`), espejo `MAX_IMAGE_BYTES` en `frontend/src/lib/files.ts` | El frontend no los obtiene del servidor: espejo con comentario de sincronía (sin test que lo cruce) |
| Validación de imágenes existente | `ImageInput` (dominio): vacío, tamaño, MIME permitido y **firma por contenido** (JPEG/PNG/WebP); `PillowImageSanitizer` (infraestructura): píxeles, reencodado | Errores: `InvalidImageError` → 400 `INVALID_IMAGE`, 413 `IMAGE_TOO_LARGE`, 415 `UNSUPPORTED_MEDIA_TYPE` (**no 422**) |
| ¿Se eliminan ya los metadatos antes del proveedor de visión? | **Sí.** `AnalyzeRoom` sanea **antes** de `VisionAnalyzer`; `PillowImageSanitizer` vuelca los píxeles a una imagen nueva y reencoda: sin EXIF/GPS/XMP/ICC; aplica la orientación EXIF; alfa sobre blanco; lado ≤ 2048 px; JPEG q85; en un hilo aparte | Tests existentes (`test_image_sanitizer.py`): GPS, XMP, orientación, alfa, truncadas, bombas, límite de píxeles. El nombre del fichero no se lee ni se registra (`UploadFile.filename` no se usa) |
| ¿Pillow u otra librería de imagen ya en dependencias? | Sí: Pillow 12.3.0 (`requirements.txt`), solo en `infrastructure`; el puerto `ImageSanitizer` está en `application/ports.py` | No se añade ninguna dependencia |
| Límite de tamaño de petición en proxy/servidor | Backend: `MAX_BODY_BYTES` 11 MiB (guardia de la ruta de análisis). Reenvío `/api/*` de Next: `limitBody` 11 MiB (`lib/proxy/proxy.ts`); `src/proxy.ts` excluye `/api/` del *matcher*, así que el tope de 10 MB de `proxyClientMaxBodySize` no aplica. Cloud Run: se comprobará en Fase B | Una foto de 10 MB + *multipart* cabe en 11 MiB. Tras el preprocesado (< 1,5 MB) hay margen amplio |
| Configuración de cookies de sesión en dev/pro local | `Settings.secure_cookies` = `app_env == "pro"`; `HttpOnly`, `SameSite=Lax`, path `/api/v1/auth` (`interfaces/api/cookies.py`) | Dev: sin `Secure` (funciona por `http://IP`). `make pro` / `pro-supabase`: `Secure` (no se guarda por HTTP en la LAN). Ver §13.1 |
| Convención de errores y mensajes en el frontend | `ApiError` + `MESSAGES` por código (`lib/api/errors.ts`), `FILE_MESSAGES` (`lib/files.ts`) | Mensajes en español por código; el texto del servidor nunca se muestra |
| Estructura de tests del frontend | Vitest + Testing Library + MSW (`src/test/helpers.tsx`, `server.ts`), axe (`src/test/axe.ts`), e2e Playwright con Chrome del sistema | jsdom no tiene `canvas` ni `createImageBitmap`: el adaptador de navegador debe poder simularse |
| Makefile (dev/pro) y exposición en red local | `make dev` (3000/8000), `make pro` (3001/8080), `make pro-supabase`; compose publica **solo en `127.0.0.1`** | No hay exposición en LAN hoy: haría falta un *bind* configurable. `next dev` ya escucha en `0.0.0.0` dentro del contenedor |
| **Ámbito real del límite «en total»** y relación foto ↔ habitación ↔ mudanza | **No hay límite total de fotos.** Una foto = un análisis; la «relación» con habitación/mudanza solo ocurre después, cuando el usuario guarda la propuesta (por habitación, dentro de una mudanza; 07b y 09 resuelven la mudanza con `resolve_move`) | D9: ámbito real = **por petición de análisis (1 foto)**. Ver §15 |
| Reenvío `/api/*` de Next: límite de cuerpo efectivo y comportamiento con lotes grandes | 11 MiB; el reenvío transmite en *streaming* y corta con 413 al superarlo | CA-17 (lote máximo) solo tiene sentido si se decide un lote multi-foto (§15) |
| Catálogo de ayudas de campo (07a) | `data/field_help.json` (versión 1.1.0 hoy; formato por ruta con `field_id`, `label`, `description`, `examples`, `common_mistakes`); validador `infrastructure/field_help.py`; un test cruza los `data-help-id` del frontend con el JSON | Rutas relevantes: `/analyze` (`analyze_room_type`, `analyze_photo`, `analyze_room_name`) y `/moves/[id]/rooms/[roomId]` (`room_photo`). Hay que registrar los ids nuevos en el JSON y en el código a la vez; subir la versión del catálogo |
| Validación de la salida del modelo de visión | `GeminiVisionAnalyzer`: esquema `pydantic` estricto, `catalog_key` de lista cerrada, enums tolerantes, tope de 300 detecciones; `RoomAnalysisBuilder` (dominio) revalida | Hay tests de texto malicioso inerte en una etiqueta. Esta spec no concede capacidades nuevas al modelo |
| Peso, latencia y consumo de cuota actuales por foto | Hoy el cliente sube el **original** (hasta 10 MB) y el servidor lo reduce a ≤ 2048 px q85. Cuota: 1 unidad por foto. Latencia y coste con Gemini real: **sin medidas en el repo** | Se medirán en la calibración (§13 bis) |
| **Cómo conoce hoy el frontend los límites de fotos** y si son estáticos o dependen del usuario | **Constante espejo** `MAX_IMAGE_BYTES = 10 * 1024 * 1024` en `frontend/src/lib/files.ts` (comentario «spec 01 / backend»); no hay endpoint ni campo de respuesta que los expongan, y **no hay test que cruce** el espejo con el backend (`domain/constants.py`). `MAX_PHOTOS_TOTAL` no existe. Los dos valores son **estáticos**: no dependen del usuario ni de la cuota 03b | D11: la opción 1 no existe; hace falta la 2 (endpoint, **requiere tu confirmación**) o la 3 (módulo único + test de sincronía). Ver §15.5 |
| **Mecanismo de acceso desde móvil implementado en 03c** | **No hay modo LAN.** Lo que existe es: (a) compose publica solo en `127.0.0.1`; (b) `WEB_ALLOWED_DEV_ORIGINS` (commit `6fcbebd`) permite abrir el servidor de **dev** desde un host de **túnel HTTPS** (ngrok); (c) `CAPTCHA_ALLOWED_HOSTNAMES` y el hostname del widget de Turnstile deben incluir ese dominio; (d) el registro puede dejarse `closed` | D12: «LAN en dev» **no existe** como tal; el acceso real es túnel HTTPS (también en dev). No hay target de Makefile para red local. Ver §15.6 |
| **Cuenta de pruebas creada con el CLI de 03c y su cuota diaria actual** | Se crea con `make create-user EMAIL=… [QUOTA=n]` (dev) o `make create-user-pro` (pro, confirmación). Cuota por defecto: **dev 20/día** y tope global 10000; **`.env.pro`: 3/día y tope global 10** | Datos de la cuenta concreta **no accesibles para mí** (email y override). La calibración (≥ 9 análisis) no cabe en 3/día ni con holgura en un tope global de 10. Ver §15.6 |

## 15. Divergencias y decisiones abiertas (v1.2)

Hallazgos del mapeo que **bloquean el cierre** de la spec. No se implementa nada hasta resolverlos.

### 15.1 Multi-foto y límite «en total» (afecta a D3, D9, CA-5, CA-7, CA-17) — DECISIÓN ABIERTA
El contrato actual es **una foto por análisis** y la spec 01 declara la fusión de varias fotos como «futura versión». No existe `MAX_PHOTOS_TOTAL`. Opciones:

| Opción | Qué implica |
|--------|-------------|
| **A. 1 foto por análisis (recomendada)** | Se mantiene el contrato y la cuota (1 unidad/foto). Dos botones (Hacer foto / Elegir de la galería, **sin** `multiple`), preprocesado en el navegador, miniatura, estado, eliminar y reemplazar. El límite «total» es 1 por petición de análisis (D9 documentado). CA-5/7/17 se reinterpretan; la multi-foto queda como spec futura |
| **B. Cola de varias fotos, análisis en secuencia** | Un `MAX_PHOTOS_TOTAL` nuevo solo en cliente (p. ej. 8) y N análisis independientes: N peticiones, N unidades de cuota 03b y N resultados **sin fusión**. Cambia la UX de las propuestas y el consumo de cuota |
| C. Endpoint de lote | Cambia el contrato y la fusión (spec 01): fuera de alcance |

### 15.2 Alineación con el servidor existente (propuesta, sin decisión pendiente)
- **Códigos HTTP:** se mantienen 400 / 413 / 415 (no 422) para no tocar el contrato (D7).
- **Píxeles:** se mantiene el límite de 40 MP del servidor.
- **Tests a añadir** (no reimplementar): imagen HEIC/HEIF y fichero con extensión falsa rechazados; nombre de fichero con datos personales ausente de logs y de la respuesta (caso 15); límites de orientación y dimensiones de la §9.
- **Parámetros del servidor** (2048 px, calidad 85) y del cliente (`TARGET_LONG_SIDE_PX`, `JPEG_QUALITY`) deben quedar coherentes tras la calibración (D8): reducir en el cliente por debajo de 2048 hace que el servidor no vuelva a escalar.

### 15.3 Entorno de pruebas con móvil — RESUELTO por D12 (matiz en §15.6)
Se reutiliza el acceso de la 03c (túnel HTTPS + registro `closed`).

### 15.5 Fuente única de límites (D11) — a confirmar antes de tocar código
Los límites son estáticos y hoy solo existe el espejo de `MAX_IMAGE_BYTES`. Propuesta: opción 3 (un único módulo del frontend + **test de sincronía** que lo cruza con `domain/constants.py`) mientras el límite total sea 1; opción 2 (`GET /analysis/limits`, autenticado) solo si se decide multi-foto con `MAX_PHOTOS_TOTAL` nuevo. **No se añade ningún endpoint sin tu confirmación.**

### 15.6 Divergencias nuevas por la 03c (v1.2)
- **«LAN en dev» no existe**: el acceso de la 03c es un túnel HTTPS (ngrok) con `WEB_ALLOWED_DEV_ORIGINS`. Se documenta tal cual; solo se crearía un target de red local si lo pides.
- **Cuotas de pro** (`.env.pro`: 3/día, tope global 10) no alcanzan para la calibración; dev (20/día, tope 10000) sí.

### 15.7 Estado
Pendiente de resolver **§15.1** (multi-foto y límite «en total») y confirmar §15.2 y §15.5 antes de implementar.
