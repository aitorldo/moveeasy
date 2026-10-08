/**
 * Preguntas sugeridas del panel vacío (spec 07b §11, 07c §6). Texto fijo del cliente: se envían como
 * un mensaje cualquiera, sin llamar a ningún endpoint nuevo ni conocer los datos del usuario. Las dos
 * últimas son del checklist y se muestran siempre: si no hay planificador, el asistente lo dice y
 * sugiere crearlo.
 */
export const SUGGESTED_QUESTIONS = [
  "¿Qué habitaciones tengo?",
  "¿Por qué salen tantas cajas?",
  "¿Qué tengo de frágil?",
  "¿Cómo empaqueto la vajilla?",
  "¿Qué me toca hacer esta semana?",
  "¿Cuánto llevo hecho de mi checklist?",
] as const;
