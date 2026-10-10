# Calibración de la resolución de las fotos (spec 10 §13 bis, D8)

**Objetivo:** elegir `TARGET_LONG_SIDE_PX` y `JPEG_QUALITY` (hoy 1600 y 0,8, valores *iniciales*) sin empeorar
la detección de objetos pequeños de la spec 06 (libros, cuadros, ropa por armario) y sin disparar peso,
latencia ni cuota. **Criterio:** el **menor** lado largo cuya detección de objetos pequeños no sea claramente peor
que la de 2048 px (y que la del original, si se incluye como referencia).

> **Estado: plantilla por rellenar.** Nada de esto se ha ejecutado todavía. **No se lanza Gemini real sin la
> confirmación expresa del autor** (gasta cuota y dinero). Las fotos son personales: no se versionan
> (`calibracion-fotos/` está en `.gitignore`) y no se suben a ningún sitio salvo al análisis.

## 0. Qué se puede medir y dónde (leer antes de empezar)

| Qué | Dónde | Detalle |
|---|---|---|
| Peso y dimensiones de cada variante | Cualquier sitio, offline | `scripts/photo_variants.py` (sección 2) |
| Que el cliente produce ese tamaño y ese peso | `make dev` (visión **simulada**) | Con `PHOTO_TARGET_LONG_SIDE_PX` en `.env.dev` (sección 3). La visión de **dev es siempre la simulada** (`FakeVisionAnalyzer`): sus "detecciones" no dependen de la foto |
| **Calidad de la detección** (objetos pequeños, errores, latencia, cuota) | **Solo con Gemini real**, es decir, en el modo `pro` (`make pro`) | Ver "Decisión pendiente" más abajo: la cuota de `.env.pro` hoy es 3/día y el tope global, 10 |

### Decisión pendiente (conflicto detectado antes de calibrar)

El plan decía "calibrar en dev: caben los 9 análisis en la cuota de 20/día". **En dev no hay Gemini real**, así que
la detección no se puede comparar allí. Opciones para la parte de detección (a decidir por el autor):

1. **`make pro` local con la clave real** subiendo las variantes generadas por el script. La cuota de `.env.pro`
   (`ANALYSIS_DAILY_QUOTA_PER_USER`, hoy 3) y el tope global (`ANALYSIS_GLOBAL_DAILY_CAP`, hoy 10) son variables de
   entorno, **no** overrides de usuario: habría que subirlas temporalmente (p. ej. 12 y 30) y restaurarlas después.
   El cliente de pro reduce todo a 1600 px, así que 2048 no se puede probar subiendo por la interfaz (sección 4).
2. **Repartir los 9 análisis en tres días** con la cuota actual de 3/día (sin tocar nada).
3. **Añadir un parámetro de build** para el lado largo en la imagen de pro (cambio de código/compose no hecho).

## 1. Qué aportar y qué anotar

**Fotos (las aporta el autor, de su móvil, sin editar):**

1. Una **habitación general** (salón o dormitorio, buena luz).
2. Una **estantería o armario** con muchos objetos pequeños (libros, menaje, ropa).
3. Una **pared con cuadros**.

Conserva la **original** para compararla (si pesa ≤ 10 MB, que es lo que acepta el servidor).

**Por cada análisis, anota** en la tabla de la sección 5: objetos detectados, objetos pequeños detectados
(libros, cuadros, ropa...), errores o alucinaciones, peso subido, latencia percibida y cuota consumida.

## 2. Generar las variantes y ver su peso

```bash
python scripts/photo_variants.py foto1.jpg foto2.jpg foto3.jpg --sizes 1280 1600 2048 --quality 0.8
```

Crea `calibracion-fotos/<nombre>_<lado>.jpg` (orientación aplicada, sin metadatos, sin ampliar) y muestra una
tabla de pesos. El reescalado de Pillow no es idéntico al del canvas del navegador; para la prueba fiel por la
interfaz usa la sección 3.

| Foto | Original (px / MB) | 1280 (KB) | 1600 (KB) | 2048 (KB) |
|---|---|---|---|---|
| Habitación general | | | | |
| Estantería / armario | | | | |
| Pared con cuadros | | | | |

## 3. Probar el preprocesado real del navegador a cada tamaño (dev, visión simulada)

En `.env.dev` (valores solo de dev; vacío = por defecto):

```
PHOTO_TARGET_LONG_SIDE_PX=1280    # luego 1600 y 2048
PHOTO_JPEG_QUALITY=0.8            # opcional
```

Reinicia el frontend de dev (`make dev` o `docker compose -p moveeasy-dev restart web-dev`), entra en `/analyze`
y elige la foto **original**: el navegador la reduce con el valor indicado. En DevTools → Network, el cuerpo de
`POST /api/v1/rooms/analyze` da el **peso real** subido. Anótalo en la sección 5. Al terminar, **vacía las dos
variables** y reinicia (producción no las recibe nunca).

## 4. Detección con Gemini real (solo tras confirmar la decisión pendiente)

Sube cada variante (o, en dev con visión real, cada tamaño) por el flujo normal de **«Analizar»** con la **cuenta
de pruebas** (nunca la del TFM). Importante: el cliente de `make pro` **no sube más de 1600 px** (reduce lo que lo
supere y no amplía), así que por la interfaz de pro solo se comparan 1280 y 1600 (+ el original reducido a 1600).
No cambies ningún override de cuota; si hace falta más cupo, solo las variables de entorno de la opción 1 y se restauran.

## 5. Resultados

| Foto | Variante | Peso subido | Objetos | Objetos pequeños | Errores / alucinaciones | Latencia | Cuota |
|---|---|---|---|---|---|---|---|
| Habitación | 1280 | | | | | | |
| Habitación | 1600 | | | | | | |
| Habitación | 2048 | | | | | | |
| Estantería | 1280 | | | | | | |
| Estantería | 1600 | | | | | | |
| Estantería | 2048 | | | | | | |
| Cuadros | 1280 | | | | | | |
| Cuadros | 1600 | | | | | | |
| Cuadros | 2048 | | | | | | |

## 6. Conclusión (rellenar al terminar)

- Valor elegido de `TARGET_LONG_SIDE_PX`: ______ — `JPEG_QUALITY`: ______
- Justificación (objetos pequeños, peso y latencia): ______
- Peso típico de una foto de móvil con los valores elegidos (CA-4, < 1,5 MB): ______
- Acciones: actualizar `frontend/src/lib/photo/config.ts`, la tabla de la sección 4 de la spec 10 y este documento;
  vaciar `PHOTO_TARGET_LONG_SIDE_PX` / `PHOTO_JPEG_QUALITY`; restaurar cualquier variable de cuota tocada.
