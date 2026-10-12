/**
 * Aviso «la lista de mudanzas cambió» (crear, renombrar, borrar). La cabecera valida la mudanza
 * activa contra esa lista y la vuelve a pedir en cada cambio de ruta; estas operaciones ocurren sin
 * cambiar de ruta, así que avisan por aquí. Sin datos: solo dice «vuelve a mirar».
 */

const listeners = new Set<() => void>();

export function onMovesChanged(listener: () => void): () => void {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

export function notifyMovesChanged(): void {
  for (const listener of [...listeners]) listener();
}
