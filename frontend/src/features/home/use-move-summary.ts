"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import { useApp } from "@/features/auth/session-context";
import { useOptionalMoveFlow } from "@/features/navigation/move-flow-provider";
import { ApiError } from "@/lib/api/errors";
import type { MoveDetail, MoveProfile } from "@/lib/api/types";
import type { SummaryRaw, Block } from "@/lib/home/summary";
import { toFlowData, withProfile } from "@/lib/navigation/steps";

/**
 * Carga el resumen de UNA mudanza (spec 12 §7; decisión abierta nº 1: llamadas existentes, sin
 * endpoint nuevo). Cuatro peticiones paralelas e independientes: mudanza, plan de cajas, presupuesto
 * y progreso del checklist. Cada bloque falla por separado (CL12) y se reintenta por separado.
 * «Aún no existe» (404 esperado de presupuesto / planificador) no es un error. Solo si el
 * presupuesto o el progreso fallan de verdad se hace UNA petición más para saber si hay datos
 * guardados (alimenta el CTA). Nada se guarda en el navegador. Se remonta con `key={moveId}`.
 */

function useBlock<T>(load: ((signal: AbortSignal) => Promise<T>) | null, missingCode: string | null) {
  const [block, setBlock] = useState<Block<T>>({ status: "loading" });
  const [version, setVersion] = useState(0);
  const loadRef = useRef(load);
  useEffect(() => {
    loadRef.current = load;
  });
  const enabled = load !== null;

  useEffect(() => {
    const run = loadRef.current;
    if (!enabled) return;
    const controller = new AbortController();
    run!(controller.signal)
      .then((data) => {
        if (!controller.signal.aborted) setBlock({ status: "ok", data });
      })
      .catch((error: unknown) => {
        if (controller.signal.aborted) return;
        const missing = error instanceof ApiError && missingCode !== null && error.code === missingCode;
        setBlock(missing ? { status: "missing" } : { status: "error" });
      });
    return () => controller.abort();
  }, [version, missingCode, enabled]);

  const reload = useCallback(() => {
    setBlock({ status: "loading" });
    setVersion((v) => v + 1);
  }, []);
  return { block, reload };
}

export interface MoveSummaryState {
  raw: SummaryRaw;
  /** La mudanza no existe o no es del usuario (404, CL9): Inicio descarta `lastMove` */
  notFound: boolean;
  hasFailures: boolean;
  busy: boolean;
  retry: () => void;
}

export function useMoveSummary(moveId: string): MoveSummaryState {
  const { api } = useApp();
  const flow = useOptionalMoveFlow();

  // Si el flujo del shell ya carga ESTA mudanza (spec 14d §2.3), su detalle y su perfil se reutilizan: sin
  // peticiones duplicadas al abrir Inicio. Si no la cubre, se piden aquí como antes.
  const covered = flow !== null && flow.moveId === moveId && flow.status !== "idle";
  // `NOT_FOUND` de la mudanza se trata como «missing» para distinguirlo de un fallo transitorio
  const ownMove = useBlock(covered ? null : (signal) => api.getMove(moveId, signal), "NOT_FOUND");
  const move = useMemo(() => ({
    block: (covered
      ? flow.move
        ? { status: "ok", data: flow.move }
        : flow.status === "notFound"
          ? { status: "missing" }
          : flow.status === "error"
            ? { status: "error" }
            : { status: "loading" }
      : ownMove.block) as Block<MoveDetail>,
    reload: covered ? flow.reload : ownMove.reload,
  }), [covered, flow, ownMove.block, ownMove.reload]);
  const plan = useBlock((signal) => api.packingPlan(moveId, "normal", signal), null);
  const budget = useBlock((signal) => api.budget(moveId, signal), "BUDGET_INPUTS_NOT_FOUND");
  const progress = useBlock((signal) => api.plannerProgress(moveId, signal), "PLANNER_NOT_FOUND");

  // Perfil (spec 13 §7.5): si el flujo lo carga para ESTA mudanza se usa (también mientras llega); si no, se pide aquí
  const fromFlow = flow?.profile?.move_id === moveId ? flow.profile : null;
  const ownProfile = useBlock(covered ? null : (signal) => api.moveProfile(moveId, signal), null);
  const profileBlock: Block<MoveProfile> = covered
    ? fromFlow
      ? { status: "ok", data: fromFlow }
      : flow.profileStatus === "error"
        ? { status: "error" }
        : { status: "loading" }
    : ownProfile.block;

  // 5.ª y 6.ª petición, solo si el bloque cayó por un error real: ¿hay datos guardados?
  // Si el flujo ya sabe si hay presupuesto guardado y planificador, no se vuelve a preguntar (spec 14d §2.3)
  const flowKnows = covered && flow.data !== null;
  const inputs = useBlock(budget.block.status === "error" && !flowKnows ? (signal) => api.budgetInputs(moveId, signal) : null, "BUDGET_INPUTS_NOT_FOUND");
  const planner = useBlock(progress.block.status === "error" && !flowKnows ? (signal) => api.planner(moveId, signal) : null, "PLANNER_NOT_FOUND");

  const known = (primary: Block<unknown>, probe: Block<unknown>, fromFlowData: boolean | null): boolean | null => {
    if (primary.status === "ok") return true;
    if (primary.status === "missing") return false;
    if (fromFlowData !== null) return fromFlowData;
    if (probe.status === "ok") return true;
    if (probe.status === "missing") return false;
    return null;
  };

  const notFound = move.block.status === "missing";
  const moveBlock: Block<never> | typeof move.block = notFound ? { status: "error" } : move.block;
  const raw: SummaryRaw = {
    move: moveBlock,
    plan: plan.block,
    budget: budget.block,
    progress: progress.block,
    profile: profileBlock,
    hasBudgetInputs: known(budget.block, inputs.block, flowKnows ? flow.data!.hasBudgetInputs : null),
    hasPlanner: known(progress.block, planner.block, flowKnows ? flow.data!.hasPlanner : null),
  };

  // Inicio acaba de leer lo más reciente: la barra lateral (flujo compartido) adopta ese estado de los pasos
  // sin pedir nada más, así los dos dicen lo mismo aunque se vuelva de un paso sin recargar la caché
  const seedData =
    move.block.status === "ok" && raw.hasBudgetInputs !== null && raw.hasPlanner !== null
      ? withProfile(toFlowData(move.block.data, raw.hasBudgetInputs, raw.hasPlanner), profileBlock.status === "ok" ? profileBlock.data : null)
      : null;
  const seedKey = seedData ? JSON.stringify(seedData) : null;
  const seed = flow?.seed;
  useEffect(() => {
    if (seed && seedData && seedKey !== null) seed(moveId, seedData);
    // eslint-disable-next-line react-hooks/exhaustive-deps -- `seedKey` resume `seedData`
  }, [seed, moveId, seedKey]);

  const blocks = [move.block, plan.block, budget.block, progress.block];
  const hasFailures = !notFound && blocks.some((b) => b.status === "error");
  const busy = blocks.some((b) => b.status === "loading");

  const retry = useCallback(() => {
    for (const [block, reload] of [
      [move.block, move.reload],
      [plan.block, plan.reload],
      [budget.block, budget.reload],
      [progress.block, progress.reload],
    ] as const) {
      if (block.status === "error") reload();
    }
  }, [move, plan, budget, progress]);

  return { raw, notFound, hasFailures, busy, retry };
}
