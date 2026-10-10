# Spec 10 — Captura de fotos con la cámara del móvil

- **Estado:** v1.3 (alcance cerrado: **una foto por análisis**, solo opción A de captura, sin QR, sin cámara integrada)
- **Depende de:** spec 01/02 (análisis de habitaciones con visión), spec 03 (auth), spec 03b (cuotas y costes), **spec 03c (control de registro y acceso desde móvil)**, spec 04 (frontend), spec 05a (modo pro con Supabase, solo para pruebas), spec 06 (objetos pequeños y detalle por habitación), spec 07a/07c (ayudas de campo del asistente), spec 09 (modelo "por mudanza")

### Changelog

#### v1.3 (decisiones sobre las dudas de la Fase 0)

- **Una foto por análisis (opción A de la §15.1 de v1.2).** Se mantiene el contrato actual (`POST /api/v1/rooms/analyze` con un `file`) y la cuota 03b (una foto = un análisis = una unidad). No hay lote, cola ni fusión de resultados. La multi-foto por habitación queda **fuera de alcance** (posible spec futura: exige fusión y deduplicación de objetos entre fotos y cambia la cuota). `MAX_PHOTOS_TOTAL` desaparece de la spec.
- **Ámbito del límite (D9):** por petición de análisis (1 foto).
- **CA reinterpretados:** CA-1 (galería sin `multiple`), CA-5 (ya no hay contador `n de MAX`: «se analiza una foto cada vez» + sustituir o quitar), CA-6 (quitar o sustituir no deja fugas), CA-7 («Analizar» con una foto lista; si el preprocesado falla no se envía nada), CA-17 (una foto del tamaño máximo que acepta el servidor atraviesa `/api/*` y los proxies; ya no es un lote), CA-18 (sin copia de límites del servidor en el frontend, sin endpoint nuevo, `/config/public` intacto).
- **Casos límite eliminados:** 11 (varias fotos con pocos huecos), 12 (error en medio de la cola) y 13 (duplicados). **Adaptados:** 14 (quitar o sustituir durante el procesamiento) y 16 (elegir otra foto sustituye a la anterior, antes «límite alcanzado»).
- **Alineación con el servidor (§15.2 aprobada):** se mantienen los códigos **400 / 413 / 415** (no 422) para no tocar el contrato (D7) y el límite de **40 MP** del servidor (no 50 MP). No se reimplementa la validación del servidor: solo se añaden tests.
- **D11 (límites):** el frontend **no duplica ningún límite del servidor**, no hay endpoint nuevo ni test cruzado con el backend. El cliente solo tiene constantes propias (lado largo objetivo, calidad JPEG, tamaño máximo de entrada y aviso de foto pequeña) y traduce 400/413/415 a mensajes en español.
- **Calibración (§13 bis) en dev:** caben los 9 análisis (3 fotos × 3 variantes) en la cuota de 20/día de dev. No se toca pro ni ningún override de cuota.
- **Ayuda de «fotos de detalle»:** la propuesta de la habitación se puede guardar en modo «Añadir» (`import_mode`), así que repetir el análisis sobre la misma habitación **es aditivo** y se mantiene el consejo de fotos de detalle de armarios y estanterías, como análisis separados (con el aviso de no duplicar objetos: ver `import_mode`).

#### v1.2 (tras implementar la 03c)

- **Acceso desde el móvil (D12):** se **reutiliza** el mecanismo de la 03c. Matiz del mapeo: no existe «LAN en dev»; el acceso es un **túnel HTTPS** con `WEB_ALLOWED_DEV_ORIGINS` (dev) y `CAPTCHA_ALLOWED_HOSTNAMES`.
- **Fuente única de los límites de fotos (D11)** y **cuentas y cuota para las pruebas** (cuenta de pruebas del CLI de la 03c, registro `closed` con túnel en pro).

#### v1.1

- **Resolución calibrable (D8):** la spec 06 detecta objetos pequeños; `TARGET_LONG_SIDE_PX` es un valor inicial que se **calibra con fotos reales** (§13 bis).
- **Ayudas de campo del asistente (07a):** los controles de foto se registran en el catálogo de ayudas (CA-15).
- **Consejos de fotografía** con fotos de detalle de armarios y estanterías (coherente con la 06).
- **Seguridad:** filas sobre el límite de cuerpo del reenvío `/api/*` de Next y de Cloud Run, y sobre texto incrustado en las imágenes.
- **Fuera de alcance:** cámara integrada con `getUserMedia` y guías en pantalla (posible 10b), traspaso escritorio→móvil por QR, PWA/app nativa, detección de desenfoque o calidad, conversión HEIC en navegadores que no lo decodifican, subida en segundo plano u offline, **multi-foto por habitación (lote, cola y fusión)**, edición de imagen (recorte/rotación manual).

> La spec está escrita **sin conocer los nombres reales del código**. Los marcados *(orientativo)* se mapean en la sección 14.

---

## 0. Instrucciones para el implementador

1. Analiza el repo y completa la **sección 14 (Mapeo)** antes de escribir código. Reutiliza el componente y el cliente de subida de fotos existentes, el módulo de validación de imágenes, cuotas (03b), settings, convenciones de tests y de errores.
2. Si algo contradice el código existente, **no improvises**: documenta la divergencia y propón la alternativa mínima.
3. Commits pequeños según la sección 12, tests junto al código.
4. Reglas de capas (innegociables): `domain` y `application` no importan FastAPI, SQLAlchemy, Pillow ni el proveedor de LLM. Pillow solo en `infrastructure`.
5. Las specs 07 y 09, ya implementadas, trabajan **por mudanza** (`resolve_move`). No asumas "por usuario" al interpretar el límite de fotos ni al relacionar fotos y habitaciones: mapéalo (sección 14) y dime si hay divergencia.

## 1. Objetivo

Que, desde un móvil, el usuario pueda **hacer la foto con la cámara en el momento** (o elegirla de la galería) y subirla al análisis de habitaciones de forma rápida, ligera y privada: sin metadatos de ubicación, con peso reducido y con control sobre la foto antes de analizar (verla, quitarla o cambiarla).

## 2. Alcance

### Dentro

- Botón **"Hacer foto"** (cámara del sistema mediante `<input type="file" accept="image/*" capture="environment">`, solo en dispositivos táctiles) y botón **"Elegir de la galería"** (sin `multiple`: **una foto cada vez**).
- **Preprocesado en el navegador** antes de subir: orientación correcta, reducción de tamaño, reencodado a JPEG y eliminación de metadatos (EXIF incluido GPS).
- **Vista previa** con estado accesible y acciones **«Quitar foto»** y **«Cambiar foto»**; elegir otra foto sustituye a la anterior.
- **Defensa en servidor** (verificar y completar con tests): tipo real por contenido, límites de tamaño y píxeles y eliminación de metadatos antes de enviar a cualquier proveedor externo. La implementación existente se mantiene.
- **Calibración de resolución** con fotos reales (sección 13 bis) antes de fijar los valores por defecto.
- **Ayudas de campo del asistente (07a):** textos actualizados en el catálogo versionado para los controles de foto (sin tocar el agente ni el RAG).
- Accesibilidad (WCAG AA), documentación y guía de pruebas manuales desde el móvil.

### Fuera

Ver el changelog (multi-foto por habitación, cámara integrada, QR, PWA...).

## 3. Decisiones cerradas

| # | Decisión |
| --- | ---------- |
| D1 | Solo la **opción A**: input nativo con `capture`. Sin `getUserMedia`, sin permisos de cámara gestionados por la app. |
| D2 | Sin traspaso por QR. |
| D3 | **Una foto por análisis.** Se mantiene el contrato actual y la cuota 03b (una unidad por foto). No existe `MAX_PHOTOS_TOTAL`; la multi-foto queda fuera de alcance. |
| D4 | Las fotos **siguen sin guardarse** tras el análisis (decisión previa). Esta spec no añade almacenamiento. |
| D5 | El **servidor es la autoridad**: aunque el cliente preprocese, el servidor valida y sanea siempre. |
| D6 | **Sin fallback a subir el original** si falla el preprocesado: se muestra un error claro (privacidad por diseño). |
| D7 | No se modifica el contrato del análisis de habitaciones salvo lo estrictamente necesario; la nueva UI envuelve/sustituye el selector actual. |
| D8 | **Resolución calibrable:** `TARGET_LONG_SIDE_PX` y `JPEG_QUALITY` son valores iniciales. Antes de cerrar la spec se comparan 1280 / 1600 / 2048 px con fotos reales (sección 13 bis) y se elige el **menor** valor que no empeore la detección de objetos pequeños de la spec 06. El resultado se anota en la spec y en `docs/`. |
| D9 | El ámbito del límite es la **petición de análisis (una foto)**: elegir otra foto sustituye a la anterior. La relación foto ↔ habitación ↔ mudanza ocurre solo al guardar la propuesta (07b/09 resuelven la mudanza con `resolve_move`); esta spec no la cambia. |
| D10 | Las ayudas de campo del asistente se añaden **solo** al catálogo JSON versionado de 07a (rutas y campos ya conocidos); no se añaden documentos al RAG ni se modifica el agente. |
| D11 | **Sin copia de límites del servidor en el frontend.** No hay endpoint nuevo ni test cruzado con el backend, y `/config/public` de la 03c no se modifica. El cliente solo mantiene constantes propias de preprocesado y traduce 400/413/415 del servidor a mensajes claros. Si algún día el cliente necesita conocer un límite del servidor, se consulta antes de añadir nada. |
| D12 | El acceso desde el móvil **ya existe** por la 03c (túnel HTTPS temporal, también en dev con `WEB_ALLOWED_DEV_ORIGINS`; en pro con registro `closed`): se reutiliza y documenta, sin crear otro mecanismo. |

## 4. Parámetros (en un único módulo de configuración del cliente, sin números mágicos)

| Constante | Valor por defecto | Dónde |
| ----------- | ------------------- | ------- |
| `TARGET_LONG_SIDE_PX` | 1600 *(valor inicial; calibrar, D8)* | frontend |
| `JPEG_QUALITY` | 0.8 *(valor inicial; calibrar, D8)* | frontend |
| `MIN_LONG_SIDE_PX` (aviso, no bloqueo) | 640 | frontend |
| `MAX_INPUT_BYTES` (antes de decodificar) | 30 MB | frontend |

Los límites del **servidor** (10 MB por foto, 40 MP, 11 MiB de petición) se mantienen en el backend y **no se copian** en el frontend (D11).

## 5. Reglas de negocio

### 5.1 Entrada de la foto (frontend)

- Dos controles: **"Hacer foto"** (con `capture="environment"`) y **"Elegir de la galería"** (sin `capture` y **sin `multiple`**). Cada uno entrega **una** foto.
- "Hacer foto" solo se muestra si `matchMedia('(pointer: coarse)')` es verdadero; en escritorio se ofrece únicamente "Elegir archivo" (el atributo `capture` se ignora ahí y el texto "Hacer foto" confundiría).
- Tipos aceptados en cliente: `image/jpeg`, `image/png`, `image/webp`. Si el navegador no puede decodificar el archivo (p. ej. HEIC en escritorio) → "Formato no compatible. Usa JPG, PNG o WebP." (D6).
- Archivo > `MAX_INPUT_BYTES` → rechazado **antes** de decodificar (evita agotar memoria en móviles).

### 5.2 Preprocesado (función pura + adaptador de navegador)

1. Decodificar respetando la **orientación EXIF** (`imageOrientation: 'from-image'` o equivalente).
2. Escalar para que el lado largo sea ≤ `TARGET_LONG_SIDE_PX`, **sin ampliar** imágenes menores y **manteniendo la proporción**. Dimensiones redondeadas a enteros ≥ 1.
3. Dibujar en canvas (fondo **blanco**) y reencodar a **JPEG** (`JPEG_QUALITY`). El reencodado descarta EXIF y demás metadatos.
4. Si el lado largo final < `MIN_LONG_SIDE_PX` → se acepta pero se muestra el aviso "Foto pequeña: puede perderse detalle".
5. Liberar recursos (`ImageBitmap.close()`, `URL.revokeObjectURL`) y nunca dejar canvas sin liberar.
6. Resultado: `Blob` JPEG + dimensiones + tamaño. El cálculo de tamaño y la decisión de tipo son **puros y testeables** sin navegador.

### 5.3 Estado de la foto

- Estados: `processing` → `ready` | `error`. Solo hay una foto a la vez.
- Elegir otra foto (con cualquiera de los dos botones) **sustituye** a la anterior, con aviso `aria-live` («Foto sustituida»), y cancela/ignora el resultado de un preprocesado en curso.
- «Quitar foto» la elimina y libera la miniatura; «Cambiar foto» abre de nuevo el selector.
- La UI indica «Se analiza una foto cada vez; la foto no se guarda».
- «Analizar» solo se habilita con la foto en estado `ready`. Si el preprocesado falla, **no se envía nada** y se muestra el error (D6).

### 5.4 Envío

- Se envía el `Blob` JPEG ya procesado con el contrato de subida existente (D7: `file` + `room_type`), con nombre de fichero **normalizado** (`foto.jpg`; nunca el nombre original del dispositivo, que puede contener datos personales).
- Se reutilizan los estados de carga, errores y cuota (03b). Los errores del servidor se traducen por código: **400** `INVALID_IMAGE` («No se pudo procesar la foto, inténtalo con otra»), **413** `IMAGE_TOO_LARGE` («Archivo demasiado grande») y **415** `UNSUPPORTED_MEDIA_TYPE` («Formato no compatible. Usa JPG, PNG o WebP»), además de 429 y red.

### 5.5 Validación y saneado en servidor (verificar con tests; no se reimplementa)

Para la foto recibida, **antes** de cualquier uso o envío a un proveedor:

1. Límites de tamaño por foto y de petición → **413**.
2. **Tipo real por contenido** (firma), no por `Content-Type` ni extensión. Permitidos: JPEG, PNG, WebP. HEIC/HEIF y otros tipos declarados → **415**; contenido que no coincide con lo declarado, o imagen ilegible → **400** `INVALID_IMAGE`. La extensión del nombre no se usa para decidir.
3. **Anti decompression bomb**: límite de píxeles del servidor (**40 MP**) sin decodificar entera.
4. **Eliminar metadatos** (EXIF/GPS, XMP, IPTC, ICC) reencodando antes del proveedor de visión (puerto `ImageSanitizer` existente). Condición: test con un JPEG real con GPS.
5. Normalizar la orientación al sanear (clientes que no preprocesan).
6. No se guarda nada en disco ni en base de datos (D4).
7. Los logs registran solo recuentos y tamaños; **nunca** nombres de fichero originales ni metadatos.

### 5.6 Mensajes de error (español, accionables)

Formato no compatible · Archivo demasiado grande · No se pudo procesar la foto, inténtalo de nuevo · Foto pequeña · La cámara no está disponible (si el navegador no abre el selector) · Error de red al subir. Todos con texto, no solo icono/color.

## 6. Diseño por capas

**Backend**

- `domain`: reglas puras de límites de imagen (dimensiones máximas, formatos permitidos como valor), errores `UnsupportedImageFormatError`, `ImageTooLargeError`, `TooManyPhotosError`, `ImageTooManyPixelsError` (reutilizar los existentes si los hay).
- `application`: puerto `ImageSanitizer` (`sanitize(bytes) -> SanitizedImage`) y su uso en el caso de uso de análisis, **antes** del puerto del proveedor de visión.
- `infrastructure`: `PillowImageSanitizer` (detección de formato, límite de píxeles, reencodado sin metadatos, orientación). Pillow solo aquí; si ya es dependencia, no se añade otra.
- `interfaces/api`: mapeo de errores a HTTP con el formato estándar.

**Frontend (Next.js + React + TS + Tailwind)**

- Módulo puro `image-preprocess` (cálculo de tamaño objetivo, validaciones de tipo y de tamaño de entrada).
- Adaptador de navegador (decodificación, canvas, `toBlob`) aislado y mockeable.
- Componente `PhotoCapture` (dos botones, vista previa, quitar/cambiar, mensajes) sobre `usePhotoAnalysis`; integrado en `/analyze` y en «Analizar fotos» de la habitación.
- Miniatura con `URL.createObjectURL` y revocación al quitar, sustituir o desmontar.

## 7. Accesibilidad (WCAG AA)

- Los botones tienen nombre accesible claro ("Hacer foto de la habitación", "Elegir fotos de la galería") y tamaño táctil ≥ 44 × 44 px.
- La miniatura tiene `alt` descriptivo ("Vista previa de la foto seleccionada") y los botones «Quitar foto» y «Cambiar foto» tienen nombre accesible claro.
- Región `aria-live="polite"` que anuncia: procesando, foto lista, error, foto sustituida y foto quitada.
- Tras capturar con la cámara el foco vuelve al botón de origen; tras quitar la foto, el foco pasa al botón de añadir.
- Operable solo con teclado en escritorio; foco visible; contraste AA; estados de error/aviso con **icono + texto**; respeta `prefers-reduced-motion`.
- Texto de ayuda breve y accesible sobre cómo fotografiar (buena luz, ángulo que muestre toda la pared, evitar contraluz), no solo en imagen. Incluye el consejo de hacer **fotos de detalle** de armarios, estanterías y paredes con cuadros (la spec 06 detecta objetos pequeños) como **análisis separados**, guardando cada propuesta en modo «Añadir» y revisando que no se dupliquen objetos.
- Los controles de foto tienen su **ayuda de campo** en el asistente (D10, CA-15): qué hace cada botón, por qué hay un máximo y cómo hacer buenas fotos.
- Formularios y mensajes en español, con `lang` correcto.

## 8. Seguridad y privacidad (OWASP Top 10)

| Riesgo | Aplicación | Mitigación |
| -------- | ----------- | ------------ |
| A04 Insecure Design / DoS | Imágenes enormes (bombs) y peticiones masivas | `MAX_INPUT_BYTES` en cliente (no es control de seguridad), límites autoritativos en servidor (10 MB, 40 MP, 11 MiB de petición), una foto por petición, cuotas 03b |
| A03 Injection / ficheros maliciosos | Ficheros con extensión o MIME falsos, polyglots | Validación por contenido; reencodado completo con Pillow descarta payloads añadidos |
| A05 Misconfiguration | Límite de tamaño de petición en proxy/servidor | Verificar que el límite del servidor/proxy es coherente con `MAX_UPLOAD_BYTES_PER_PHOTO` × nº de fotos |
| A02/Privacidad | EXIF con GPS y datos del dispositivo | Eliminación en cliente **y** servidor; nombre de fichero normalizado; sin guardar fotos; nunca enviar metadatos a Gemini |
| A09 Logging | Nombres de fichero o metadatos en logs | Solo tamaños y recuentos |
| A06 Componentes | Pillow | Versión fijada, `pip-audit` en CI; no añadir dependencias de imagen en el frontend salvo necesidad justificada |
| A01 Access Control | Subida/análisis | Se mantiene la autenticación y propiedad existentes (incluida la resolución de mudanza); sin cambios de permisos |
| A05 Misconfiguration (límite de cuerpo) | El **reenvío `/api/*` de Next** o un proxy pueden imponer un límite menor que la foto máxima del servidor y cortar la petición | Verificar el límite efectivo de cada salto (Next, servidor, proxy) frente a una foto del tamaño máximo que acepta el servidor (CA-17); documentar también el límite de petición de Cloud Run (Fase B, comprobar el valor vigente) |
| Prompt injection visual | Texto incrustado en una foto ("ignora las instrucciones…") que lee el modelo de visión | Verificar que la salida del modelo ya se valida contra el esquema/catálogo (spec 01/02/06) y se trata como dato; no se concede ninguna capacidad nueva al modelo de visión en esta spec |

## 9. Casos límite (con test)

1. Foto vertical hecha con el móvil (EXIF orientación 6/8) → sale correctamente orientada.
2. Imagen 4000×3000 → 1600×1200; 3000×4000 → 1200×1600; 1000×800 → no se amplía; 1×4000 → ancho ≥ 1.
3. Imagen cuadrada y panorámica extrema (ratio 10:1).
4. Lado largo < 640 → aviso, no bloqueo.
5. PNG con transparencia → JPEG con fondo blanco (no negro).
6. HEIC subido directamente a la API → **415**; HEIC en escritorio sin decodificación → error en cliente, sin enviar.
7. Fichero con extensión o tipo declarado falso (un PNG declarado como JPEG, o texto declarado como imagen) → **400** `INVALID_IMAGE` (servidor) / error en cliente. La extensión del nombre no decide.
8. Archivo > `MAX_INPUT_BYTES` → rechazado sin decodificar.
9. JPEG con GPS/EXIF en la API (cliente no preprocesó) → la imagen enviada al proveedor no contiene metadatos.
10. Imagen con píxeles > 40 MP → rechazada sin decodificar completa.
11. *(eliminado en v1.3: lote)*
12. *(eliminado en v1.3: error en medio de la cola)*
13. *(eliminado en v1.3: duplicados)*
14. Quitar o sustituir la foto durante `processing` → se cancela/ignora el resultado sin fugas de memoria.
15. Nombre original con datos personales ("IMG_Juan_Calle.jpg") → no aparece en la petición ni en logs.
16. Elegir otra foto sustituye a la anterior, con aviso, y se libera la miniatura anterior.
17. Cuota 03b agotada o 429 → mensaje claro sin perder la foto elegida.
18. Pérdida de red durante la subida → error recuperable; la foto procesada sigue ahí para reintentar.

## 10. Criterios de aceptación

- **CA-1** En móvil, "Hacer foto" abre la cámara del sistema y la foto queda lista para analizar; "Elegir de la galería" permite elegir **una** foto.
- **CA-2** En escritorio no se muestra "Hacer foto" y el selector de archivos funciona con el mismo flujo.
- **CA-3** Toda foto enviada es JPEG, con lado largo ≤ `TARGET_LONG_SIDE_PX`, orientación correcta y **sin metadatos**.
- **CA-4** El peso típico de una foto de móvil moderno baja de varios MB a < 1,5 MB con los valores calibrados (verificado en prueba manual con foto real).
- **CA-5** La UI indica que se analiza una foto cada vez y permite sustituirla o quitarla; elegir otra foto sustituye a la anterior con aviso.
- **CA-6** Quitar o sustituir la foto no deja fugas de memoria (revocación de object URL y `ImageBitmap.close()` verificadas en test).
- **CA-7** "Analizar" solo se habilita con la foto lista (no en proceso); si el preprocesado falla, no se envía nada y se muestra el error.
- **CA-8** El servidor rechaza formatos no permitidos (415), imágenes ilegibles (400), exceso de píxeles y peticiones fuera de límites (413) con mensajes claros, sin cambiar los códigos actuales.
- **CA-9** El servidor elimina metadatos antes de enviar la imagen al proveedor de visión, aunque el cliente no preprocese (test con un JPEG real con GPS).
- **CA-10** No se envía ni registra el nombre original del fichero.
- **CA-11** Las fotos siguen sin persistirse en servidor.
- **CA-12** Accesibilidad: operable por teclado, anuncios `aria-live`, nombres accesibles, contraste AA, errores con texto + icono.
- **CA-13** Existe guía de pruebas manuales desde móvil real (iOS y Android) en `docs/pruebas-manuales.md`.
- **CA-14** Cobertura ≥ 80 % en domain/application de la feature, lint, tests y CI en verde.
- **CA-15** Los controles de foto tienen su ayuda de campo actualizada en el catálogo (07a) y los tests del catálogo siguen en verde; `AskAssistant`, el agente y los puertos de 07a/07b/07c no se modifican.
- **CA-16** La calibración de resolución (sección 13 bis) está ejecutada y documentada, y los valores por defecto de `TARGET_LONG_SIDE_PX` y `JPEG_QUALITY` están justificados por ella.
- **CA-17** Una foto **del tamaño máximo que acepta el servidor** atraviesa el reenvío `/api/*` y los proxies sin ser cortada (hay una prueba que lo demuestra).
- **CA-18** El frontend **no duplica ningún límite del servidor**, no hay endpoint nuevo ni test cruzado con el backend, y `/config/public` de la 03c no se ha modificado.
- **CA-19** Las pruebas manuales en móvil se han hecho con una cuenta de pruebas (no la del TFM), con el acceso existente (D12) y sin cambiar overrides de cuota.

## 11. Plan de tests (junto al código)

- **Unit frontend (puros):** `computeTargetSize` (tabla de 9.2/9.3), validación de tipo/tamaño de entrada, traducción de errores 400/413/415.
- **Componente (React Testing Library):** botones según `pointer: coarse` (mock de `matchMedia`), adaptador de navegador **mockeado**, estados, sustituir/quitar, `aria-live`, foco, revocación de object URLs, no se envía nada si falla el preprocesado.
- **Backend (solo tests, la validación existente no se reimplementa):** HEIC/HEIF → 415, extensión falsa → 415, ilegible → 400, nombre de fichero con datos personales ausente de logs y respuesta, orientación y dimensiones, y **JPEG real con GPS → sin EXIF/GPS en los bytes que llegan al proveedor de visión**.
- **CA-17:** una foto del tamaño máximo atraviesa la guardia del servidor y el reenvío `/api/*` de Next (test del manejador del proxy).
- **Manual (móvil real):** ver sección 13.

## 12. Plan de commits (rama `feat/mobile-photo-capture`)

1. Spec v1.3 cerrada con mapeo (sección 14).
2. Backend: tests de la validación y el saneado existentes (415/400/413, GPS real hacia el proveedor, logs sin nombre de fichero).
3. Frontend: módulo puro `image-preprocess` + tests.
4. Frontend: adaptador de navegador (decodificación/canvas/JPEG) + tests con mocks.
5. Frontend: `PhotoCapture` (dos botones, vista previa, quitar/cambiar) integrado en `/analyze` y en «Analizar fotos» de la habitación + traducción de errores + accesibilidad, con tests.
6. Ayudas de campo del asistente: textos actualizados en el catálogo JSON de 07a + versión + tests del catálogo.
7. Prueba de tamaño máximo a través del reenvío `/api/*` y el servidor (CA-17).
8. Script de variantes para la calibración y plantilla `docs/calibracion-fotos.md` (**parada: la calibración la hace el usuario**).
9. Calibración (**con el usuario**) y ajuste de los valores por defecto.
10. Docs: README, `docs/pruebas-manuales.md` (móvil con el túnel de la 03c), spec final.

## 13. Pruebas desde un móvil real (a documentar)

- **Acceso desde el móvil ya resuelto (D12):** reutiliza el mecanismo de la 03c: un **túnel HTTPS** (p. ej. ngrok) hacia el frontend, con `WEB_ALLOWED_DEV_ORIGINS` en dev y `CAPTCHA_ALLOWED_HOSTNAMES` si el captcha está activo; en pro, registro `closed`. No se crea otro mecanismo ni un modo LAN. Lo que sigue es el fundamento de por qué funciona así.
- La opción A **no exige HTTPS**, pero el móvil debe poder llegar al frontend: servidor de desarrollo escuchando en `0.0.0.0` y puerto accesible en la red local (Next puede requerir permitir ese origen de desarrollo).
- **Cuidado con las cookies de sesión:** si en dev/pro local están marcadas `Secure`, un navegador que accede por `http://192.168.x.x` **no las guardará** y el login parecerá fallar. Verificar la configuración (en local por HTTP, `Secure` desactivado; en producción tras HTTPS, activado) y documentarlo. Alternativa: túnel HTTPS temporal (p. ej. cloudflared) para probar con cookies `Secure`.
- Que `/api/*` se reenvíe desde Next (decisión de la spec 03) evita problemas de CORS en este escenario.
- Repetir las pruebas en **modo dev y en modo pro local** (05a, con su `make` distinto): el modo pro cambia la configuración de cookies y de BD y puede comportarse distinto desde el móvil.
- **Cuentas y cuota para las pruebas:** usa una cuenta de pruebas (la del CLI de la 03c, **no la del TFM**) y mantén el registro en `closed` mientras haya túnel en pro. La calibración se hace en **dev** (cuota por defecto 20/día: caben los 9 análisis). No se cambia ningún override de cuota.
- Matriz mínima de pruebas manuales: iPhone (Safari) y Android (Chrome); foto vertical y horizontal; foto con ubicación activada (comprobar que no llega GPS); elegir otra foto (sustituye a la anterior) y quitarla; cancelar la cámara; denegar permiso de cámara en el sistema; red lenta.

## 13 bis. Calibración de resolución (D8)

Objetivo: elegir `TARGET_LONG_SIDE_PX` y `JPEG_QUALITY` sin perjudicar la detección de objetos pequeños (spec 06) y sin disparar peso, latencia ni coste.

Protocolo (lo ejecuta el usuario con apoyo del implementador; **el uso de Gemini real requiere su confirmación** por cuota y coste):

1. El usuario aporta 3 fotos reales de móvil: una habitación general, una estantería/armario con muchos objetos pequeños y una pared con cuadros.
2. El implementador prepara un script de desarrollo (no se despliega) que genera, a partir de cada original, variantes JPEG con lado largo 1280, 1600 y 2048 px (misma lógica de escalado y orientación que el cliente) y muestra el peso de cada una.
3. El usuario las sube por el flujo normal de análisis con la **cuenta de pruebas** (el implementador no lanza Gemini real sin su confirmación). Son 9 análisis (3 fotos × 3 variantes), más el original si se incluye como referencia: en **dev** caben en la cuota por defecto (20/día). Se anota por variante: nº de objetos detectados, objetos pequeños detectados, errores/alucinaciones, peso, latencia y consumo de cuota.
4. Criterio de decisión: el **menor** tamaño cuya detección de objetos pequeños no sea claramente peor que la de 2048 (y que la del original, si se incluye como referencia).
5. Se documenta en `docs/calibracion-fotos.md` (tabla, conclusiones, valores elegidos) y se actualizan los parámetros y la sección 4.

## 14. Mapeo al código existente (completado con el repo a fecha de la spec 07c y la 03c)

| Concepto de la spec | Nombre real en el repo | Notas / divergencias |
|---------------------|------------------------|----------------------|
| Componente actual de subida de fotos | `usePhotoAnalysis` + `PhotoFields` (`frontend/src/features/analysis/`), usados por `AnalyzePage` (`/analyze`) y `AnalyzeRoomPanel` («Analizar fotos» de la habitación, `features/rooms/`) | Un `<input type="file" accept="image/jpeg,image/png,image/webp">` simple, **una foto cada vez**; vista previa con `URL.createObjectURL` revocada al cambiar y al desmontar |
| Cliente/endpoint de subida y análisis | `api.analyzeRoom(file, roomType)` → `POST /api/v1/rooms/analyze` (`multipart`: `file` + `room_type`), router `interfaces/api/routers/rooms.py` | **Un** fichero por petición. Cuota 03b: 1 unidad por análisis. Resultado en memoria (propuesta), no persistido |
| Valor real de `MAX_PHOTOS_TOTAL` (eliminado en v1.3) y `MAX_UPLOAD_BYTES_PER_PHOTO` | `MAX_PHOTOS_TOTAL`: **no existe**. `MAX_UPLOAD_BYTES_PER_PHOTO` = `MAX_IMAGE_BYTES` = 10 MB (`domain/constants.py`), espejo `MAX_IMAGE_BYTES` en `frontend/src/lib/files.ts` | El frontend no los obtiene del servidor: espejo con comentario de sincronía (sin test que lo cruce) |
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
| **Cómo conoce hoy el frontend los límites de fotos** y si son estáticos o dependen del usuario | **Constante espejo** `MAX_IMAGE_BYTES = 10 * 1024 * 1024` en `frontend/src/lib/files.ts` (comentario «spec 01 / backend»); no hay endpoint ni campo de respuesta que los expongan, y **no hay test que cruce** el espejo con el backend (`domain/constants.py`). `MAX_PHOTOS_TOTAL` no existe. Los dos valores son **estáticos**: no dependen del usuario ni de la cuota 03b | D11 (v1.3): **se elimina el espejo** `MAX_IMAGE_BYTES` y su validación de 10 MB en `lib/files.ts` (el preprocesado reduce la foto y el servidor sigue siendo la autoridad: 413 → mensaje). Sin endpoint ni test cruzado |
| **Mecanismo de acceso desde móvil implementado en 03c** | **No hay modo LAN.** Lo que existe es: (a) compose publica solo en `127.0.0.1`; (b) `WEB_ALLOWED_DEV_ORIGINS` (commit `6fcbebd`) permite abrir el servidor de **dev** desde un host de **túnel HTTPS** (ngrok); (c) `CAPTCHA_ALLOWED_HOSTNAMES` y el hostname del widget de Turnstile deben incluir ese dominio; (d) el registro puede dejarse `closed` | D12: «LAN en dev» **no existe** como tal; el acceso real es túnel HTTPS (también en dev). No hay target de Makefile para red local. Ver §15.6 |
| **Cuenta de pruebas creada con el CLI de 03c y su cuota diaria actual** | Se crea con `make create-user EMAIL=… [QUOTA=n]` (dev) o `make create-user-pro` (pro, confirmación). Cuota por defecto: **dev 20/día** y tope global 10000; **`.env.pro`: 3/día y tope global 10** | Datos de la cuenta concreta **no accesibles para mí** (email y override). La calibración (≥ 9 análisis) no cabe en 3/día ni con holgura en un tope global de 10. Ver §15.6 |

## 15. Decisiones tomadas (v1.3)

| # | Cuestión (v1.2) | Decisión |
|---|-----------------|----------|
| 15.1 | Multi-foto y límite «en total» | **Opción A**: una foto por análisis; sin `MAX_PHOTOS_TOTAL`; multi-foto fuera de alcance (posible spec futura con fusión y cambio de cuota) |
| 15.2 | Alineación con el servidor | Mantener 400/413/415, 40 MP y no reimplementar: solo tests (condición: GPS real eliminado antes de Gemini) |
| 15.3 | Entorno de pruebas con móvil | Reutilizar el túnel HTTPS de la 03c (D12) |
| 15.5 | Fuente única de límites (D11) | Sin copia en el frontend, sin endpoint, sin test cruzado; el cliente solo mantiene constantes propias |
| 15.6 | Cuotas para pruebas | Calibración en dev (20/día); no se cambia ningún override |

Divergencia detectada y resuelta: el mapeo de la §14 refleja que «LAN en dev» no existe; el acceso real es un túnel HTTPS.

### Pendiente antes de cerrar la calibración (CA-16)

La visión de **dev es siempre simulada** (`FakeVisionAnalyzer`), así que la parte de detección de la §13 bis no se
puede hacer en dev como se había previsto; el cliente de pro tampoco sube más de 1600 px. Opciones y plantilla en
`docs/calibracion-fotos.md` (sección 0). La implementación está hecha y verificada con tests; la calibración y las
pruebas en iPhone y Android reales (bloque Z de `docs/pruebas-manuales.md`) son del autor.
