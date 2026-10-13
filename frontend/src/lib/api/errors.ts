/** Errores de la API (spec 00 §6, spec 04 RN-5/RN-6). Sin React. */

export const GENERIC_MESSAGE = "Algo ha ido mal. Inténtalo de nuevo en unos instantes.";
export const DEFAULT_RETRY_AFTER_SECONDS = 30;

// `CATALOG_KEY_UNKNOWN` (inventario) y `UNKNOWN_CATALOG_KEY` (packing, spec 02) se muestran igual
const UNKNOWN_KEY_MESSAGE = "Hay un objeto que no existe en el catálogo.";

const MESSAGES: Record<string, string> = {
  UNAUTHORIZED: "Tu sesión no es válida o ha caducado. Inicia sesión de nuevo.",
  FORBIDDEN: "No tienes permiso para hacer esto o la contraseña no es correcta.",
  NOT_FOUND: "No se ha encontrado lo que buscabas.",
  METHOD_NOT_ALLOWED: "Esta operación no está permitida.",
  VALIDATION_ERROR: "Revisa los datos: alguno no es válido.",
  INVALID_CREDENTIALS: "El email o la contraseña no son correctos.",
  INVALID_REFRESH_TOKEN: "Tu sesión ha caducado. Inicia sesión de nuevo.",
  EMAIL_ALREADY_REGISTERED: "Ya existe una cuenta con ese email.",
  BUDGET_INPUTS_NOT_FOUND: "Todavía no has indicado los datos del presupuesto.",
  NO_INVENTORY: "Aún no hay inventario del que calcular el presupuesto. Analiza o añade habitaciones.",
  ESTIMATE_NOT_SUPPORTED:
    "No podemos estimar esta mudanza (islas, Ceuta, Melilla o fuera de la península). Pide presupuestos a empresas de mudanzas.",
  UNKNOWN_MUNICIPALITY: "Elige un municipio de la lista de sugerencias.",
  BUDGET_UNAVAILABLE: "El presupuesto no está disponible ahora mismo. Inténtalo más tarde.",
  REGISTRATION_CLOSED: "El registro está cerrado por ahora.",
  CAPTCHA_REQUIRED: "Completa la verificación para crear la cuenta.",
  CAPTCHA_FAILED: "No se pudo validar la verificación. Vuelve a completar la verificación.",
  CAPTCHA_UNAVAILABLE: "El servicio de verificación no está disponible. Inténtalo más tarde.",
  RATE_LIMITED: "Demasiados intentos. Espera un poco antes de volver a probar.",
  QUOTA_EXCEEDED: "Has agotado tu cuota diaria de análisis.",
  ANALYSIS_NOT_ENABLED: "El análisis no está habilitado para tu cuenta",
  ANALYSIS_CAPACITY_REACHED: "El servicio de análisis está al máximo por hoy, vuelve mañana",
  INVALID_IMAGE: "No se pudo procesar la foto. Inténtalo con otra.",
  IMAGE_TOO_LARGE: "Archivo demasiado grande. Elige una foto más pequeña.",
  PAYLOAD_TOO_LARGE: "Los datos enviados son demasiado grandes.",
  UNSUPPORTED_MEDIA_TYPE: "Formato no compatible. Usa JPG, PNG o WebP.",
  VISION_UNAVAILABLE: "El servicio de análisis no está disponible ahora mismo. Inténtalo más tarde.",
  VISION_TIMEOUT: "El análisis ha tardado demasiado. Inténtalo de nuevo.",
  VISION_BAD_RESPONSE: "El servicio de análisis ha devuelto una respuesta inesperada.",
  UNKNOWN_CATALOG_KEY: UNKNOWN_KEY_MESSAGE,
  CATALOG_KEY_UNKNOWN: UNKNOWN_KEY_MESSAGE,
  RESOURCE_LIMIT_REACHED: "Has alcanzado el límite permitido. Borra algo para poder añadir más.",
  PLANNER_NOT_FOUND: "Esta mudanza todavía no tiene planificador.",
  VERSION_CONFLICT: "El planificador ha cambiado en otra pestaña o dispositivo. Hemos recargado los datos: revísalos y vuelve a intentarlo.",
  LIMIT_REACHED: "Has alcanzado el máximo de tareas del planificador. Borra alguna tarea propia para añadir más.",
  INVALID_MOVE_DATE: "La fecha de mudanza debe estar entre hoy y los próximos dos años.",
  INVALID_SCENARIO: "El escenario elegido no es válido. Elige uno de los tres del presupuesto.",
  INVALID_DUE_DATE: "La fecha límite debe estar entre hoy y 60 días después de la mudanza.",
  TEMPLATE_ITEM_NOT_DELETABLE: "Esta tarea no se puede borrar. Puedes omitirla.",
  NO_BOXES_MATCH: "No hay cajas que etiquetar con ese filtro.",
  TOO_MANY_BOXES: "Hay demasiadas cajas para un solo PDF. Elige una habitación.",
  LABEL_RENDER_FAILED: "No se pudieron generar las etiquetas. Inténtalo de nuevo.",
  ITEM_NOT_RESOLVABLE: "Este objeto no se puede resolver así. Revisa los datos.",
  DUPLICATE_ROOM_LABEL: "Hay dos habitaciones con el mismo nombre. Cada una debe tener uno distinto.",
  SERVICE_UNAVAILABLE: "El servicio no está disponible ahora mismo. Inténtalo más tarde.",
  GATEWAY_TIMEOUT: "El servidor ha tardado demasiado en responder. Inténtalo de nuevo.",
  NOT_READY: "El servicio aún no está listo (la base de datos no responde).",
  INTERNAL_ERROR: "Error interno del servidor. Inténtalo más tarde.",
  NETWORK_ERROR: "No se puede conectar con el servidor. Comprueba tu conexión e inténtalo de nuevo.",
};

export function messageFor(code: string): string {
  return MESSAGES[code] ?? GENERIC_MESSAGE;
}

export interface QuotaDetails {
  limit: number;
  used: number;
  resets_at: string;
}

export class ApiError extends Error {
  constructor(
    readonly status: number,
    readonly code: string,
    readonly details?: QuotaDetails,
    readonly retryAfterSeconds?: number,
  ) {
    super(code); // el texto crudo del servidor nunca se guarda ni se muestra
    this.name = "ApiError";
  }

  /** Mensaje en español para mostrar al usuario. */
  get userMessage(): string {
    return messageFor(this.code);
  }
}

export function networkError(): ApiError {
  return new ApiError(0, "NETWORK_ERROR");
}

/** `Retry-After` en segundos o fecha HTTP. Siempre >= 1; valor ausente o raro = espera por defecto. */
export function parseRetryAfter(value: string | null, now: Date = new Date()): number {
  const text = (value ?? "").trim();
  if (/^\d{1,7}$/.test(text)) return Math.max(1, Number(text));
  if (text !== "" && !/^[-+\d.eE]+$/.test(text)) {
    const at = Date.parse(text);
    if (!Number.isNaN(at)) return Math.max(1, Math.ceil((at - now.getTime()) / 1000));
  }
  return DEFAULT_RETRY_AFTER_SECONDS;
}

function parseQuota(raw: unknown): QuotaDetails | undefined {
  if (typeof raw !== "object" || raw === null) return undefined;
  const { limit, used, resets_at } = raw as Record<string, unknown>;
  if (typeof limit !== "number" || typeof used !== "number" || typeof resets_at !== "string") {
    return undefined;
  }
  return { limit, used, resets_at }; // solo estos campos: nada más del servidor
}

export async function toApiError(response: Response): Promise<ApiError> {
  let code = "HTTP_ERROR";
  let details: QuotaDetails | undefined;
  try {
    const body: unknown = await response.json();
    const error = (body as { error?: { code?: unknown; details?: unknown } })?.error;
    if (typeof error?.code === "string") {
      code = error.code;
      if (code === "QUOTA_EXCEEDED") details = parseQuota(error.details);
    }
  } catch {
    // cuerpo vacío o que no es JSON: código genérico
  }
  const retryAfter =
    response.status === 429 ? parseRetryAfter(response.headers.get("retry-after")) : undefined;
  return new ApiError(response.status, code, details, retryAfter);
}
