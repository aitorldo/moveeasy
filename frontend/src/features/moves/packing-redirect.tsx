"use client";

import { useRouter } from "next/navigation";
import { useEffect } from "react";

import { useApp } from "@/features/auth/session-context";
import { createLastMove, resolveActiveMove } from "@/lib/navigation/last-move";
import { stepPath } from "@/lib/navigation/steps";

/**
 * `/packing` suelto (spec 12, §4.1; AC-01): ya no existe como pantalla. Lleva a Cajas y materiales
 * de la última mudanza abierta y, si no hay ninguna válida (CL1, CL2), a la lista de mudanzas. El id
 * guardado no es de confianza: solo vale si figura en la lista del propio usuario (A01) y el
 * destino se construye con `stepPath` (UUID + paso fijo), nunca con input sin validar.
 */
export function PackingRedirect() {
  const { api } = useApp();
  const router = useRouter();

  useEffect(() => {
    const controller = new AbortController();
    api
      .listMoves(controller.signal)
      .then((list) => {
        if (controller.signal.aborted) return;
        const moves = list.map((m) => ({ id: m.id, name: m.name }));
        // AC-01: solo la última abierta VÁLIDA; la mudanza por defecto (R5.12) no cuenta aquí
        const { active, isDefault } = resolveActiveMove({ moves, urlMoveId: null, store: createLastMove() });
        router.replace((active && !isDefault && stepPath(active.id, "packing")) || "/moves");
      })
      .catch(() => {
        // Sin poder validar, no se fía del id guardado: a la lista (y no se borra nada)
        if (!controller.signal.aborted) router.replace("/moves");
      });
    return () => controller.abort();
  }, [api, router]);

  return (
    <p role="status" className="text-slate-700">
      Redirigiendo…
    </p>
  );
}
