"use client";

import { useEffect, useMemo, useState } from "react";

import { useProposals } from "@/features/proposals/proposal-context";
import { createProposalDraft, type RoomProposalDraft } from "@/lib/rooms/proposal-draft";

/** Cómo está la habitación respecto a esta mudanza: solo `ok` autoriza a ofrecer o guardar el borrador. */
export type RoomState = "loading" | "ok" | "invalid";

/**
 * Persistencia de la propuesta de IA de una habitación (spec 12 R6.4; AC-16, AC-17; CL7). La fuente
 * de verdad sigue siendo `ProposalProvider` (memoria); esto solo la guarda en `sessionStorage` y
 * ofrece recuperarla tras recargar. Recuperar NO vuelve a llamar al análisis (no gasta cuota).
 *
 * - Al montar, si no hay propuesta en memoria y existe un borrador válido, se OFRECE (no se aplica).
 * - Mientras se ofrece, no se toca el borrador (no se pisa ni se borra por estar la memoria vacía).
 * - Si la habitación ya no existe o no es de esta mudanza (`invalid`), el borrador se descarta y no
 *   se ofrece (propuesta obsoleta, A01).
 * - Aceptar, descartar o dejar la propuesta vacía borra el borrador. Si el almacenamiento falla,
 *   todo sigue funcionando sin persistencia.
 */
export function useRoomDraft(moveId: string, roomId: string, state: RoomState) {
  const proposals = useProposals();
  const proposal = proposals.get(roomId);
  const store = useMemo(() => createProposalDraft(), []);
  const [offer, setOffer] = useState<RoomProposalDraft | null>(() =>
    proposals.get(roomId).entries.length === 0 ? store.load(moveId, roomId) : null,
  );
  const offering = offer !== null && state === "ok";

  useEffect(() => {
    if (state === "invalid") store.clear(moveId, roomId);
  }, [state, store, moveId, roomId]);

  useEffect(() => {
    if (state !== "ok" || offer !== null) return;
    store.save(moveId, roomId, { entries: proposal.entries, warnings: proposal.warnings });
  }, [state, offer, store, moveId, roomId, proposal.entries, proposal.warnings]);

  return {
    /** Borrador pendiente de recuperar (o `null`) */
    offer: offering ? offer : null,
    recover() {
      if (!offer) return;
      proposals.append(roomId, offer.entries, offer.warnings);
      setOffer(null);
    },
    discard() {
      store.clear(moveId, roomId);
      setOffer(null);
    },
  };
}
