"use client";

import { useId, useRef, useState } from "react";

import { useApp } from "@/features/auth/session-context";
import type { ContentLevel, LabelLayout } from "@/lib/api/types";
import { FILENAMES, LAYOUT_OPTIONS, labelsErrorMessage, REPRINT_NOTE, saveBlob, STATUS } from "@/lib/labels/labels";

interface Props {
  moveId: string;
  rooms: readonly { room_id: string; name: string }[];
  /** El mismo nivel de contenido que el plan que se está viendo: así las etiquetas coinciden. */
  contentLevel: ContentLevel;
}

type State = { kind: "idle" } | { kind: "loading" } | { kind: "done" } | { kind: "error"; message: string };

/** «Descargar etiquetas (PDF)»: formato, filtro por habitación y estado anunciado con aria-live. */
export function BoxLabelsDownload({ moveId, rooms, contentLevel }: Props) {
  const { api } = useApp();
  const uid = useId();
  const [layout, setLayout] = useState<LabelLayout>("sheet_a4");
  const [roomId, setRoomId] = useState("all");
  const [state, setState] = useState<State>({ kind: "idle" });
  const busy = useRef(false); // una descarga a la vez; el botón sigue enfocable (aria-disabled)

  async function download() {
    if (busy.current) return;
    busy.current = true;
    setState({ kind: "loading" });
    try {
      const blob = await api.boxLabelsPdf(moveId, { layout, contentLevel, roomId: roomId === "all" ? undefined : roomId });
      saveBlob(blob, FILENAMES[layout]);
      setState({ kind: "done" });
    } catch (error) {
      setState({ kind: "error", message: labelsErrorMessage(error) });
    } finally {
      busy.current = false;
    }
  }

  const loading = state.kind === "loading";
  const message = state.kind === "loading" ? STATUS.generating : state.kind === "done" ? STATUS.done : state.kind === "error" ? state.message : "";

  return (
    <section aria-labelledby={`${uid}-titulo`} className="space-y-3 rounded border border-slate-300 bg-white p-4">
      <h2 id={`${uid}-titulo`} className="text-xl font-bold">
        Etiquetas de las cajas
      </h2>
      <p className="text-sm text-slate-700">{REPRINT_NOTE}</p>
      <div className="grid gap-3 sm:grid-cols-2">
        <div className="space-y-1">
          <label htmlFor={`${uid}-formato`} className="block text-sm font-medium">
            Formato de las etiquetas
          </label>
          <select
            id={`${uid}-formato`}
            value={layout}
            onChange={(e) => setLayout(e.target.value as LabelLayout)}
            className="block w-full rounded border border-slate-500 bg-white px-3 py-2"
          >
            {LAYOUT_OPTIONS.map((o) => (
              <option key={o.value} value={o.value}>
                {o.label}
              </option>
            ))}
          </select>
        </div>
        <div className="space-y-1">
          <label htmlFor={`${uid}-habitacion`} className="block text-sm font-medium">
            Habitación de las etiquetas
          </label>
          <select
            id={`${uid}-habitacion`}
            value={roomId}
            onChange={(e) => setRoomId(e.target.value)}
            className="block w-full rounded border border-slate-500 bg-white px-3 py-2"
          >
            <option value="all">Todas</option>
            {rooms.map((r) => (
              <option key={r.room_id} value={r.room_id}>
                {r.name}
              </option>
            ))}
          </select>
        </div>
      </div>
      <p className="text-sm text-slate-700">Cada etiqueta conserva su número dentro de toda la mudanza (por ejemplo, 07 / 32), aunque filtres por habitación.</p>
      <button
        type="button"
        onClick={download}
        aria-disabled={loading}
        aria-describedby={`${uid}-estado`}
        className="rounded bg-blue-800 px-4 py-2 font-medium text-white hover:bg-blue-900 aria-disabled:cursor-wait aria-disabled:bg-slate-600"
      >
        Descargar etiquetas (PDF)
      </button>
      <p id={`${uid}-estado`} role="status" aria-live="polite" className={state.kind === "error" ? "text-sm font-medium text-red-800" : message ? "text-sm font-medium text-green-900" : "sr-only"}>
        {message}
      </p>
    </section>
  );
}
