"use client";

import { useRef, type KeyboardEvent } from "react";

import { Icon, type IconName } from "@/components/ui/icons";
import { ROOM_TAB_LABELS, ROOM_TABS, type RoomTab } from "@/lib/rooms/tab";

export const tabId = (base: string, tab: RoomTab) => `${base}-tab-${tab}`;
export const panelId = (base: string, tab: RoomTab) => `${base}-panel-${tab}`;

const TAB =
  "inline-flex min-h-11 items-center justify-center gap-2 border-b-[3px] border-transparent px-4 py-2 font-semibold text-slate-700 hover:bg-blue-100 aria-selected:border-blue-800 aria-selected:text-blue-800 max-sm:flex-1";

const TAB_ICONS: Record<RoomTab, IconName> = { objects: "cube", analyze: "sparkles" };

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
    <div role="tablist" aria-label="Secciones de la habitación" onKeyDown={onKeyDown} className="flex flex-wrap gap-1 border-b border-line">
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
          <Icon name={TAB_ICONS[tab]} className="h-5 w-5 shrink-0" />
          {ROOM_TAB_LABELS[tab]}
          {tab === "analyze" && proposalPending ? (
            <span className="rounded-full bg-warn-soft px-2 py-0.5 text-xs font-semibold text-warn">
              <span aria-hidden="true" className="mr-1.5 inline-block h-2 w-2 rounded-full bg-current align-middle" />propuesta sin guardar
            </span>
          ) : null}
        </button>
      ))}
    </div>
  );
}
