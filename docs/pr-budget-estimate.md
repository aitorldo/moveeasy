## feat(budget): Presupuesto orientativo de mudanza (spec 11)

### Qué hace
- Cálculo **determinista** (sin LLM) de tres escenarios: empresa completa, solo transporte y por tu cuenta (furgoneta), con rango mínimo/típico/máximo en céntimos enteros y redondeo de presentación (totales a 10 €).
- Reutiliza el plan de cajas (`BuildPackingPlan`) para volumen y materiales; distancia por haversine × factor de carretera, con km manuales opcionales.
- API: `PUT/GET/DELETE /moves/{id}/budget/inputs`, `GET /moves/{id}/budget`, `GET /geo/municipalities` (buscador sin acentos y lista desplegable con `q` vacío). Migración 0008 `budget_inputs` (RLS activada).
- Frontend: formulario por secciones, combobox ARIA de municipios, tabla comparativa accesible, enlace desde la mudanza y desde las tareas del planificador (`app_link: budget`, catálogo de tareas v2, ayudas de campo 1.3.0).
- Catálogo de municipios del TFM desde fichero plano (`data/geo/municipalities.csv`).

### Datos ficticios (importante)
- `data/budget/tariff.v1.json` es **ficticio y pendiente de revisión** (`synthetic: true`); la pantalla avisa «Datos de prueba».
- En pro un tarifario sintético deja el presupuesto no disponible (503 `BUDGET_UNAVAILABLE`) salvo `BUDGET_ALLOW_SYNTHETIC=true` (solo pruebas).
- Pendiente (paso 11): tarifario real, contraste del catálogo (INE/coordenadas) y calibración AC-18.

### Despliegue
- Requiere aplicar la migración **0008** antes de usar el presupuesto (`make migrate-supabase CONFIRM=yes` para Supabase).
- Nuevas variables (todas opcionales): `BUDGET_TARIFF_PATH`, `MUNICIPALITIES_PATH`, `BUDGET_ALLOW_SYNTHETIC`, `TARIFF_MAX_AGE_DAYS`, `RATE_LIMIT_BUDGET`, `RATE_LIMIT_MUNICIPALITIES`.

### Verificación
`make lint` OK · pytest unit+arquitectura 3022 · integración (Postgres) OK · vitest 837 · tsc/eslint limpios · `next build` OK. Casos manuales: bloque AA de `docs/pruebas-manuales.md` (pendientes de ejecución).

### Riesgos OWASP
- Control de acceso: 404 uniforme para mudanzas ajenas, clave compuesta (move_id, owner_id), RLS activada.
- Inyección/validación: esquemas Pydantic estrictos, límites de consulta, SQL parametrizado.
- Abuso: límites por usuario en cálculo y buscador.
- Datos sensibles: logs sin municipios, plantas ni importes; respuesta `no-store`.
- Configuración insegura: datos sintéticos no disponibles en pro por defecto; `BUDGET_ALLOW_SYNTHETIC` opt-in.
- Integridad de datos: tarifario y catálogo validados fail-fast al arrancar.

Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>
