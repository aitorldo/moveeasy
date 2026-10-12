"use client";

import { useRef, type KeyboardEvent } from "react";

import { ROOM_TAB_LABELS, ROOM_TABS, type RoomTab } from "@/lib/rooms/tab";

export const tabId = (base: string, tab: RoomTab) => `${base}-tab-${tab}`;
export const panelId = (base: string, tab: RoomTab) => `${base}-panel-${tab}`;

const TAB =
  "min-h-11 border-b-4 px-4 py-2 font-medium aria-selected:border-blue-800 aria-selected:text-blue-900 border-transparent text-slate-800 hover:bg-slate-100";

/**
 * Pestañas «Objetos» / «Analizar con IA» (spec 12 §8, R8.2) con el patrón WAI-ARIA de pestañas:
 * `tablist`/`tab`/`tabpanel`, `aria-selected`, tabindex itinerante y flechas, Inicio y Fin (activación
 * automática: son paneles de la misma página y cambiar no tiene coste). Una propuesta pendiente se
 * indica con TEXTO en la pestaña de análisis, no solo con color.
 */
export function RoomTabs({
  base,
  active,
  onSelect,
  proposalPending,
}: {
  base: string;
  active: RoomTab;
  onSelect: (tab: RoomTab) => void;
  proposalPending: boolean;
}) {
  const refs = useRef<Partial<Record<RoomTab, HTMLButtonElement | null>>>({});

  function move(to: RoomTab) {
    onSelect(to);
    refs.current[to]?.focus();
  }

  function onKeyDown(event: KeyboardEvent<HTMLDivElement>) {
    const index = ROOM_TABS.indexOf(active);
    const last = ROOM_TABS.length - 1;
    const target =
      event.key === "ArrowRight" ? ROOM_TABS[index === last ? 0 : index + 1]
      : event.key === "ArrowLeft" ? ROOM_TABS[index === 0 ? last : index - 1]
      : event.key === "Home" ? ROOM_TABS[0]
      : event.key === "End" ? ROOM_TABS[last]
      : undefined; // prettier-ignore
    if (!target) return;
    event.preventDefault();
    move(target);
  }

  return (
    <div role="tablist" aria-label="Secciones de la habitación" onKeyDown={onKeyDown} className="flex flex-wrap gap-1 border-b border-slate-300">
      {ROOM_TABS.map((tab) => (
        <button
          key={tab}
          ref={(el) => {
            refs.current[tab] = el;
          }}
          type="button"
          role="tab"
          id={tabId(base, tab)}
          aria-selected={tab === active}
          aria-controls={panelId(base, tab)}
          tabIndex={tab === active ? 0 : -1}
          onClick={() => onSelect(tab)}
          className={TAB}
        >
          {ROOM_TAB_LABELS[tab]}
          {tab === "analyze" && proposalPending ? (
            <span className="ml-2 rounded border border-amber-800 bg-amber-50 px-1.5 py-0.5 text-xs font-medium text-amber-950">
              <span aria-hidden="true">● </span>propuesta sin guardar
            </span>
          ) : null}
        </button>
      ))}
    </div>
  );
}
