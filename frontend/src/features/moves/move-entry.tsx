"use client";

import { useRouter } from "next/navigation";
import { useEffect } from "react";

import { MoveNotFound } from "@/features/navigation/move-not-found";
import { useMoveFlow } from "@/features/navigation/move-flow-provider";
import { recommendedStep, stepPath } from "@/lib/navigation/steps";
import { ErrorBlock, LoadingBlock } from "@/components/state-blocks";

/**
 * `/moves/[id]` (spec 12, §6.4; AC-04): no tiene contenido, redirige al primer paso no completado.
 * Solo actúa con datos cargados para ESTA ruta y construye el destino con `stepPath` (UUID + paso
 * de una lista cerrada): nunca con input sin validar.
 */
export function MoveEntry({ moveId }: { moveId: string }) {
  const router = useRouter();
  const flow = useMoveFlow();
  const target = flow.status === "ready" && flow.data ? stepPath(moveId, recommendedStep(flow.data)) : null;

  useEffect(() => {
    if (target) router.replace(target);
  }, [target, router]);

  if (flow.status === "notFound") return <MoveNotFound />;
  if (flow.status === "error") {
    return (
      <ErrorBlock message="No se ha podido cargar la mudanza. Comprueba tu conexión e inténtalo de nuevo." onRetry={flow.reload} />
    );
  }
  return (
    <LoadingBlock>Cargando la mudanza…</LoadingBlock>
  );
}
