# MoveEasy — Plan de octubre 2026

Supuesto de horas: **lun–jue 1,5 h**, **sáb 3 h**, viernes y domingos libres (salvo indicación). Total ≈ 42 h, frente a ~15-18 h estimadas: el resto es margen. Si vas más rápido, adelanta la sesión siguiente.

## Ritual de cada sesión (Definition of Done por spec)

- [ ] Spec en `/specs` (entradas, salidas, reglas, casos límite, criterios de aceptación)
- [ ] Tests derivados de la spec (primero unitarios domain/application, luego integración)
- [ ] Implementación con Claude Code, respetando capas (domain sin FastAPI/SQLAlchemy/Gemini)
- [ ] Riesgos OWASP de la spec revisados y anotados
- [ ] Commit → CI en verde (lint + tests + build) → se despliega solo desde `main`
- [ ] Prueba manual en la URL de Cloud Run

---

## Semana 0 — Cimientos con CI/CD

**Jue 1 oct (1,5 h) — Walking skeleton + CI**

- [ ] Spec `00-platform`: /health, config, estructura de capas
- [ ] FastAPI con `/health`, `pydantic-settings` (una sola carga con `@lru_cache`), `.env.example`
- [ ] Python 3.11+ en Dockerfile y workflow; `requirements.txt` y `requirements-dev.txt` con versiones fijadas
- [ ] GitHub Actions: ruff + pytest + cobertura + docker build en push/PR
- [ ] Secretos solo en GitHub Secrets, nunca en el repo

**Vie 2 oct (1 h) — CD a Cloud Run**

- [ ] Artifact Registry + servicio Cloud Run
- [ ] Autenticación de GitHub Actions con Workload Identity Federation (sin claves JSON)
- [ ] Despliegue automático desde `main`; `/health` responde en la URL pública

**Sáb 3 oct (3 h) — Persistencia**

- [ ] Spec `01-persistence`; Supabase (PostgreSQL) + SQLAlchemy + Alembic en `infrastructure`
- [ ] Repositorios como puertos en domain/application
- [ ] Tests de integración con Postgres como service container en CI
- [ ] Migraciones ejecutadas en el despliegue

## Semana 1 — Auth y análisis de habitaciones

**Lun 5 oct (1,5 h) — Auth I**

- [ ] Spec `02-auth`: registro, login, roles, casos límite
- [ ] Hash de contraseñas (argon2/bcrypt), entidad User en domain

**Mar 6 oct (1,5 h) — Auth II**

- [ ] JWT con expiración, control de acceso por usuario (A01), rate limiting en login (A07)
- [ ] Tests de seguridad: acceso a recursos ajenos, fuerza bruta, validación de entrada
- [ ] Usuario de prueba para el README
- [x] Controles de coste del análisis (spec `03b`): cuota por defecto, override por `user_id`, tope global y modo de emergencia

**Mié 7 oct (1,5 h) — room-analysis I**

- [ ] Revisar spec v0.3; entidades y catálogo JSON de volúmenes versionado
- [ ] Puerto `VisionProvider` en application (sin acoplar a Gemini)

**Jue 8 oct (1,5 h) — room-analysis II**

- [ ] Adaptador Gemini en infrastructure; endpoint de subida (validar tipo/tamaño, A03/A04)
- [ ] Las fotos se descartan tras el análisis; tests con proveedor simulado

**Sáb 10 oct (3 h) — room-analysis III**

- [ ] Pruebas con fotos reales y ajuste de prompt/esquema de salida
- [ ] Manejo de fallos y timeouts de Gemini; test de integración
- [ ] Cierre de la spec y cobertura ≥80% en domain/application

## Semana 2 — Lógica de negocio

**Lun 12 oct (festivo, opcional 1,5–3 h) — Cajas y materiales**

- [ ] Spec `04-boxes-materials`; cálculo de cajas grandes/medianas/pequeñas y materiales
- [ ] Tests con casos límite (0 objetos, volumen enorme)

**Mar 13 oct (1,5 h) — Checklist I**

- [ ] Spec `05-checklist`: fases 2 meses / 1 mes / 1 semana / día D
- [ ] Generación según fecha de mudanza

**Mié 14 oct (1,5 h) — Checklist II**

- [ ] Casos límite: mudanza en menos de 2 meses, fecha pasada, fecha hoy
- [ ] Endpoint y tests de integración

**Jue 15 oct (1,5 h) — Presupuesto**

- [ ] Spec de presupuesto (el número `06` lo ocupa `06-inventario-y-cajas`); estimación orientativa (volumen, distancia, materiales)
- [ ] Endpoint y tests

**Sáb 17 oct (3 h) — Flujo completo**

- [ ] Orquestar fotos → volumen → cajas → checklist → presupuesto (LangGraph si aporta)
- [ ] Test end-to-end del flujo; revisar cobertura y limpiar deuda

## Semana 3 — Frontend y PDF

**Lun 19 oct (1,5 h) — Frontend base**

- [ ] Spec `07-frontend`; Next.js + TypeScript + Tailwind
- [ ] Job de CI para frontend (lint, build) y despliegue en Cloud Run

**Mar 20 oct (1,5 h) — Subida y resultados**

- [ ] Pantalla de subida de fotos por habitación y de resultados (objetos, m³, cajas)

**Mié 21 oct (1,5 h) — Checklist y presupuesto**

- [ ] Pantallas de checklist por fases y presupuesto

**Jue 22 oct (1,5 h) — Login y accesibilidad**

- [ ] Login/registro conectado a la API
- [ ] WCAG AA: contraste, ARIA, navegación por teclado, foco visible

**Sáb 24 oct (3 h) — PDF**

- [ ] Spec `08-pdf`; PDF con checklist y etiquetas de cajas
- [ ] Endpoint de descarga con control de acceso; tests

## Semana 4 — RAG, hardening y entrega

**Lun 26 oct (1,5 h) — RAG I**

- [ ] Spec `09-rag-chat`; corpus de guías de embalaje, embeddings, pgvector
- [ ] Puertos para embeddings y vector store

**Mar 27 oct (1,5 h) — RAG II**

- [ ] Endpoint de chat con recuperación y respuesta; defensa ante prompt injection
- [ ] Tests con preguntas tipo "¿cómo empaqueto la vajilla?"

**Mié 28 oct (1,5 h) — Chat en frontend**

- [ ] Interfaz de chat accesible y conectada

**Jue 29 oct (1,5 h) — Hardening OWASP**

- [ ] `pip-audit` y `npm audit` en CI, Dependabot
- [ ] Cabeceras de seguridad, CORS restrictivo, logs sin datos sensibles, revisión de secretos
- [ ] Rate limiting en endpoints costosos (Gemini)

**Vie 30 oct (1 h) — Documentación**

- [ ] README: descripción, stack, instalación, estructura, funcionalidades, credenciales de prueba
- [ ] Diagrama de arquitectura; enlace a la URL desplegada

**Sáb 31 oct (3 h) — Buffer y entrega**

- [ ] Repaso final, pruebas completas en producción, demo/memoria
- [ ] Repo público y limpio

## Spec 06 — Inventario por habitación, análisis ampliado y detalle de cajas (backend)

- [x] Paso 0: reconciliar la spec con el repo (hecho, decisiones en la spec 06 v0.2)
- [x] Paso 1: catálogo ampliado, validación al arranque y `GET /catalog`
- [x] Paso 2: dominio (entidades, volumen, reparto en cajas con tests de propiedades)
- [x] Paso 3: persistencia (migración aditiva, repositorios, control de acceso)
- [x] Paso 4: API de mudanzas, habitaciones y objetos (importación atómica, límites, rate limiting)
- [x] Paso 5: visión (esquema ampliado, validación hostil, proveedor fake RN-7)
- [x] Paso 6: plan de cajas y reutilización del cálculo en `/packing/estimate` (decisión [A])

## Spec 06 — Inventario por habitación (frontend)

- [x] Paso 0: reconciliación del frontend con la spec 06 (decisiones aprobadas)
- [x] Paso 7: mudanzas y habitaciones (lista, alta, renombrar, borrar, tarjetas)
- [x] Paso 8: detalle de habitación (objetos por categoría, filtros, alta, edición, borrado)
- [x] Paso 9: análisis integrado, propuesta en memoria, «sin catalogar» y guardado añadir/reemplazar
- [x] Paso 10: plan de cajas (resumen, materiales, filtros, detalle, fuera de cajas)
- [x] Paso 11: e2e, accesibilidad y `make seed-demo` ampliado

## Spec 06 — Cierre de la documentación

- [x] Paso 12: guía manual (bloques M a R, 43 casos nuevos ejecutados salvo 3 pendientes del autor), plantilla de evaluación de calidad, procedimiento de coste, trazabilidad y README
- [ ] Paso 12 (pendiente del autor): ejecutar PM-M06, PM-M07 y PM-R05 y rellenar la evaluación de calidad con fotos reales (guía §7)
- [ ] Paso 13: recalibrar `ANALYSIS_DAILY_QUOTA_PER_USER` y `ANALYSIS_GLOBAL_DAILY_CAP` con el coste medido (guía §8)

## Spec 05a — `make pro` contra Supabase en local

- [x] Configuración de BD en pro (TLS, URL codificada, puerto 6543), errores controlados, migración 0004 (pgvector y RLS), `db-check`, perfil `supabase` y documentación
- [x] Verificado con el Supabase del autor (PM-S04 a PM-S06)
- [ ] PM-S07: fallos reales (contraseña errónea, `sslmode=disable`, pooler 6543, proyecto en pausa)
- [ ] Fase B: `verify-full` con el CA de Supabase y roles `moveeasy_app` / `moveeasy_migrator`

## Spec 07a — Asistente de chat base (RAG, SSE, ayuda de campos)

- [x] Pasos 1 a 6: configuración, dominio, aplicación, migración pgvector con RLS, ingesta y adaptadores de Gemini
- [x] Paso 6b: migración e ingesta aplicadas en Supabase (verificado por el autor: 18 documentos, 95 *chunks*)
- [x] Paso 7: catálogo de ayuda de campos, `data-help-id` en el frontend y test de consistencia
- [x] Paso 8: cliente Gemini en streaming y agente LangGraph con tests de LLM falso
- [x] Paso 9: cuota 03b, tope global, límite por minuto e interruptor `ASSISTANT_ENABLED`
- [x] Paso 10: `POST /assistant/chat` (SSE) y `/assistant/feedback`, tests con Postgres real
- [x] Paso 11: frontend del chat (panel accesible, citas, feedback, Markdown seguro, e2e y axe)
- [x] Paso 12: set de evaluación y `make eval-assistant`
- [x] Paso 13: README («Privacidad y uso de IA») y guía de pruebas manuales (bloque T)
- [ ] Paso 14: revisión OWASP final y CI en verde (**falta confirmación del autor**)
- [ ] Pendiente del autor: PM-T10 a PM-T13 (Gemini real, calibrar `ASSISTANT_MIN_SIMILARITY` con `make eval-assistant`, proveedor caído, Supabase en pausa)

## Spec 07b — Herramientas de lectura del asistente

- [x] Pasos 1 a 14: puertos de lectura, utilidades, seis herramientas, registro, bucle del agente con *function calling*, prompt, `tool_status`, tests de integración, frontend y documentación
- [x] Paso 15: verificación en pro (PM-U03 a PM-U05) por el autor; PM-U06 (evaluación con herramientas) pendiente de cuota de Gemini
- [x] Paso 16: revisión OWASP final y CI en verde (local; GitHub Actions al abrir la PR)

## Spec 08 — Etiquetas de cajas y exportación a PDF

- [x] Paso 0 y 1: mapeo del repo y spec cerrada (v1.0; v1.1 añade `content_level`). Sin estado «desactualizadas», peso ni notas por caja
- [x] Dominio: `BoxLabel`, `LabelContentPolicy`, numeración global, saneado de texto y código de referencia
- [x] Aplicación: `GenerateBoxLabels` y puerto `LabelRenderer` (propiedad, filtros, límites, tiempo y tamaño máximos)
- [x] Infraestructura: `ReportLabLabelRenderer` (QR nativo, fuente embebida, icono vectorial, `sheet_a4` y `single_a6`)
- [x] API: `GET /moves/{id}/box-labels.pdf` (200/401/404/422/429/500), cabeceras de descarga y límite por usuario
- [x] Frontend: «Descargar etiquetas (PDF)» con formato, filtro por habitación, aria-live, teclado y axe
- [x] Documentación: README, bloque V de la guía de pruebas manuales y trazabilidad
- [ ] Pendiente del autor: PM-V01 a PM-V08 (revisión visual del PDF impreso, lector de pantalla) y CI en verde en GitHub Actions al abrir la PR

## Spec 09 — Planificador de mudanza (checklist por fases)

- [x] Paso 0 y 1: mapeo del repo y spec cerrada (v1.0). Un planificador por mudanza; fecha independiente de `Move.move_date`
- [x] Catálogo versionado de 44 tareas (`data/planner/task_catalog.v1.json`) y validador con carga fail-fast
- [x] Dominio: condiciones, fechas (día hábil y compresión), saneado, urgencia, progreso y `reconcile` idempotente
- [x] Aplicación: casos de uso y puertos (`ChecklistReader` de solo lectura), versión optimista y vista previa
- [x] Infraestructura: migración 0007, repositorios SQL y `PlanFactsProvider` sobre el plan de cajas
- [x] API: `/moves/{id}/planner` (PUT, GET, DELETE, items, regenerate, progress) con límites y errores
- [x] Frontend: formulario, lista por fases, progreso, filtros, tareas propias, confirmación con vista previa y 409
- [x] Integración con el chat (pregunta precargada sin enviar) y ayudas de campo (catálogo 1.1.0)
- [x] Documentación: README, bloque W de la guía de pruebas manuales y trazabilidad
- [ ] Pendiente del autor: PM-W01 a PM-W14 (revisión visual, lector de pantalla) y CI en verde en GitHub Actions al abrir la PR

## Spec 07c — Herramientas del asistente sobre el checklist

- [x] Spec cerrada en v1.1 (alcance por mudanza, lista blanca de puertos, 2 chips, tamaño de resultados) y mapeo completado
- [x] Lectura: `PlannerReader`, `LocalCalendar.local_date`, `profile_reasons` y `depends_on_facts` (sin tocar el agente ni los puertos de 07a/07b)
- [x] Cinco herramientas de solo lectura (`get_move_overview`, `list_checklist_tasks`, `get_upcoming_tasks`, `get_task_details`, `search_checklist_tasks`) registradas en el composition root
- [x] Tests de arquitectura con lista blanca explícita, de seguridad (IDOR, homogeneidad, inyección, logs, recursos) y del bucle del agente con Postgres real
- [x] Frontend: dos preguntas sugeridas (seis chips) y etiquetas de `tool_status` (las etiquetas viven en el servidor)
- [x] Documentación: README, bloque X de la guía de pruebas manuales y `docs/evaluacion-asistente-checklist.md`
- [ ] Pendiente del autor: verificación en pro (smoke IDOR con dos usuarios y dos mudanzas del mismo usuario, PM-X02 a PM-X09) y evaluación manual con Gemini real


## Spec 03c — Control de registro y captcha

- [x] Spec 03c cerrada en v1.1 con el mapeo al repo
- [x] Dominio y aplicación: `RegistrationMode`, errores, puertos `RegistrationSettings` y `CaptchaVerifier`, `RegisterUserPublic` y `GetPublicConfig`
- [x] Ajustes de arranque con validaciones fail-fast (modo, captcha, claves)
- [x] `TurnstileCaptchaVerifier` y `DisabledCaptchaVerifier` probados con servidor simulado
- [x] API: guarda de modo cerrado, límite por email, `captcha_token`, `/api/v1/config/public` y mapeo de errores
- [x] CLI `create_user` y targets `make create-user` / `make create-user-pro`
- [x] Frontend: pantalla cerrada/abierta, cargador propio de Turnstile, accesibilidad y CSP solo en `/register`
- [x] Documentación: README, bloque Y de la guía de pruebas manuales, runbook y checklist
- [ ] Pendiente del autor: verificación manual con claves de prueba y reales (PM-Y01 a PM-Y12), creación de sus dos cuentas en dev y pro

## Spec 11 — Presupuesto orientativo de mudanza

- [x] Spec v1.2 con mapeo al repo y decisiones de la Fase 0 (materiales con una única fuente de verdad, escenario C monótono, datos sintéticos)
- [x] Catálogo de municipios: script desde fichero plano, validación fail-fast, buscador sin diacríticos, lista desplegable de municipios catalogados y catálogo del TFM desde fichero plano (`data/geo/municipalities.csv`)
- [x] Dominio: cálculo determinista en céntimos, haversine, bandas, escenarios A/B/C, materiales por categoría y tests de propiedades con el Anexo C
- [x] Tarifario: formato, validador (incluye monotonía), tarifario ficticio de tests y plantilla vacía
- [x] Aplicación e infraestructura: casos de uso, `BudgetInputsReader` de solo lectura, migración 0008 y adaptador del plan de cajas
- [x] API: entradas, cálculo bajo demanda y buscador de municipios con límites y errores
- [x] Frontend: formulario, combobox ARIA, tabla comparativa accesible y estados
- [x] Ayudas de campo (catálogo 1.3.0) y `app_link: budget` (catálogo de tareas v2)
- [x] Documentación: README, bloque AA de la guía de pruebas, plantilla del tarifario y calibración
- [ ] **Paso 11 (con el autor):** tarifario real, catálogo real de municipios (licencia CNIG/IGN) y calibración con presupuestos de contraste (AC-18)

## Spec 11b — Mapa de empresas cercanas en el presupuesto

- [x] Spec v1.0 copiada a `specs/11b-mapa-proveedores.md`; decisiones: selector en la tarjeta (los 3 escenarios se muestran a la vez) y excepción de RN-11 para la clave pública de la Embed API
- [x] `buildProviderSearch` (función pura) y `ProvidersMapCard` con iframe bajo demanda y enlace «Abrir en Google Maps»
- [x] Integración en la pantalla del presupuesto sin tocar cálculos; aviso de privacidad matizado
- [x] `NEXT_PUBLIC_GOOGLE_MAPS_EMBED_KEY` opcional (Dockerfile, compose, `.env.example`) y `frame-src` de Google solo en el presupuesto
- [x] Documentación: README, bloque AB de la guía de pruebas y trazabilidad
- [ ] **Pendiente del autor:** crear la clave (Maps Embed API, restringida por referrer) y ejecutar PM-AB01 a PM-AB06

## Spec 13 — Datos de la mudanza unificados y decisión de escenario

- [x] Spec v0.1 copiada a `specs/13-datos-mudanza-decision.md` y análisis previo (§0) en la descripción de la rama
- [x] Dominio: `MoveProfile`, `Place`, `ProfileFields`, cambio parcial validado y resolución con fuentes antiguas (§4.2)
- [x] Persistencia: migración `0009` (columnas opcionales en `moves`, sin tabla nueva ni relleno) y `save_profile`
- [x] Aplicación y API: `GET/PATCH /moves/{id}/profile`, presupuesto y planificador leen y reenvían al perfil, campos antiguos obsoletos en OpenAPI
- [x] Frontend: pantalla «Datos de la mudanza», perfil en `MoveFlowProvider` y `?next=` seguro
- [x] D6 revisada por el autor: «Datos de la mudanza» es el **primer paso** (5 pasos); crear una mudanza aterriza ahí
- [x] Presupuesto con resumen, estado vacío y elegir/quitar escenario; planificador sin preguntas duplicadas, modo derivado y aviso de datos cambiados; Inicio con «Elegido»
- [x] Pruebas: unitarias, integración (Postgres), vitest, axe y E2E; regresión de importes
- [x] Documentación: README, bloque AG de la guía de pruebas, trazabilidad y OWASP
- [ ] **Pendiente del autor:** ejecutar PM-AG00 a PM-AG07 y revisar la limitación del respaldo antiguo (§4.2)
