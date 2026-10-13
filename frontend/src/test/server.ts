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

// Respuesta por defecto (perfil completo): cualquier pantalla dentro de una mudanza carga el perfil en el
// `MoveFlowProvider` (spec 13 §7.5). Las pruebas que lo miran la sustituyen con `server.use`.
/** Perfil completo (fecha, origen y destino): el paso «Datos de la mudanza» queda completado. */
export const completeProfile = (moveId: string) => ({
  ...emptyProfile(moveId),
  move_date: "2099-12-01",
  origin: { municipality: { ine_code: "28079", name: "Madrid", province_name: "Madrid", autonomous_community: "Comunidad de Madrid" }, floor: 0, elevator: "unknown" },
  destination: { municipality: { ine_code: "08019", name: "Barcelona", province_name: "Barcelona", autonomous_community: "Cataluña" }, floor: 0, elevator: "unknown" },
  municipality_changed: true,
});

const notYet = (code: string) => HttpResponse.json({ error: { code, message: "texto crudo del servidor" } }, { status: 404 });

// También el «aún no existe» (404 esperado) de presupuesto y planificador, que el provider pide siempre.
export const server = setupServer(
  http.get(`${ORIGIN}/api/v1/moves/:id/profile`, ({ params }) => HttpResponse.json(completeProfile(String(params.id)))),
  http.get(`${ORIGIN}/api/v1/moves/:id/budget/inputs`, () => notYet("BUDGET_INPUTS_NOT_FOUND")),
  http.get(`${ORIGIN}/api/v1/moves/:id/planner`, () => notYet("PLANNER_NOT_FOUND")),
);
