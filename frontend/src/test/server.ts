import { http, HttpResponse } from "msw";
import { setupServer } from "msw/node";

export const ORIGIN = "http://localhost:3000";

/** Perfil vacío de una mudanza (spec 13): lo que devuelve la API cuando nunca se ha guardado nada. */
export const emptyProfile = (moveId: string) => ({
  move_id: moveId,
  move_date: null,
  origin: { municipality: null, floor: null, elevator: null },
  destination: { municipality: null, floor: null, elevator: null },
  chosen_scenario: null,
  moving_mode: null,
  effective_moving_mode: null,
  municipality_changed: null,
  updated_at: null,
});

// Única respuesta por defecto: cualquier pantalla dentro de una mudanza carga el perfil en el
// `MoveFlowProvider` (spec 13 §7.5). Las pruebas que lo miran la sustituyen con `server.use`.
const notYet = (code: string) => HttpResponse.json({ error: { code, message: "texto crudo del servidor" } }, { status: 404 });

// También el «aún no existe» (404 esperado) de presupuesto y planificador, que el provider pide siempre.
export const server = setupServer(
  http.get(`${ORIGIN}/api/v1/moves/:id/profile`, ({ params }) => HttpResponse.json(emptyProfile(String(params.id)))),
  http.get(`${ORIGIN}/api/v1/moves/:id/budget/inputs`, () => notYet("BUDGET_INPUTS_NOT_FOUND")),
  http.get(`${ORIGIN}/api/v1/moves/:id/planner`, () => notYet("PLANNER_NOT_FOUND")),
);
