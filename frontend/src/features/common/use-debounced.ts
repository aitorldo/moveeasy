"use client";

import { useEffect, useState } from "react";

/** Valor que solo cambia cuando `value` lleva `ms` sin cambiar (búsquedas: una petición por pausa). */
export function useDebouncedValue<T>(value: T, ms: number): T {
  const [debounced, setDebounced] = useState(value);
  useEffect(() => {
    const timer = setTimeout(() => setDebounced(value), ms);
    return () => clearTimeout(timer);
  }, [value, ms]);
  return debounced;
}
