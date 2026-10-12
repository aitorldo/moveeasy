"use client";

import { useEffect, useId, useRef, useState } from "react";

import { GuardedLink as Link } from "@/features/navigation/navigation-guard";
import type { MoveRef } from "@/lib/navigation/last-move";

const ITEM = "block min-h-11 truncate px-3 py-2 text-blue-900 hover:bg-slate-100";

/**
 * Selector de mudanza activa (spec 12, R5.2 y R5.8). Sin mudanzas es el enlace «Crear mi primera
 * mudanza». Con ellas, un desplegable de enlaces: Escape lo cierra y devuelve el foco al botón,
 * y se cierra al elegir destino, al hacer clic fuera o al sacar el foco de él. Los nombres se
 * pintan como texto y se truncan con elipsis (el nombre completo va en `title`).
 */
export function MoveSelector({
  moves,
  active,
  onOpen,
}: {
  moves: MoveRef[] | null;
  active: MoveRef | null;
  onOpen: () => void;
}) {
  const [open, setOpen] = useState(false);
  const root = useRef<HTMLDivElement>(null);
  const button = useRef<HTMLButtonElement>(null);
  const panelId = useId();

  useEffect(() => {
    if (!open) return;
    function onPointerDown(event: MouseEvent) {
      if (!root.current?.contains(event.target as Node)) setOpen(false);
    }
    document.addEventListener("mousedown", onPointerDown);
    return () => document.removeEventListener("mousedown", onPointerDown);
  }, [open]);

  if (moves === null) {
    return <span className="min-h-11 px-3 py-2 text-sm text-slate-700">Cargando mudanzas…</span>;
  }
  if (moves.length === 0) {
    return (
      <Link href="/moves" className="inline-flex min-h-11 items-center px-3 text-sm font-medium text-blue-900 underline">
        Crear mi primera mudanza
      </Link>
    );
  }

  const label = active?.name ?? "Elegir mudanza";
  return (
    <div
      ref={root}
      className="relative min-w-0"
      onKeyDown={(event) => {
        if (event.key === "Escape" && open) {
          event.stopPropagation();
          setOpen(false);
          button.current?.focus();
        }
      }}
      onBlur={(event) => {
        if (open && !root.current?.contains(event.relatedTarget as Node | null)) setOpen(false);
      }}
    >
      <button
        ref={button}
        type="button"
        aria-expanded={open}
        aria-controls={open ? panelId : undefined}
        aria-label={active ? `Mudanza activa: ${active.name}` : "Elegir mudanza"}
        title={active?.name}
        onClick={() => {
          if (!open) onOpen();
          setOpen((v) => !v);
        }}
        className="flex min-h-11 max-w-full items-center gap-1 rounded border border-slate-600 px-3 py-2 text-sm font-medium text-slate-900 hover:bg-slate-100"
      >
        <span className="truncate md:max-w-xs">{label}</span>
        <span aria-hidden="true">▾</span>
      </button>
      {open ? (
        <ul
          id={panelId}
          aria-label="Tus mudanzas"
          onClick={() => setOpen(false)}
          className="absolute left-0 z-40 mt-1 w-72 max-w-[calc(100vw-2rem)] rounded border border-slate-400 bg-white py-1 text-sm shadow-lg"
        >
          {moves.map((move) => (
            <li key={move.id}>
              <Link
                href={`/moves/${move.id}`}
                title={move.name}
                aria-current={move.id === active?.id ? "true" : undefined}
                className={`${ITEM} aria-[current=true]:font-bold`}
              >
                {move.name}
              </Link>
            </li>
          ))}
          <li className="border-t border-slate-300">
            <Link href="/moves" className={ITEM}>
              Ver todas las mudanzas
            </Link>
          </li>
          <li>
            <Link href="/moves" className={ITEM}>
              Nueva mudanza
            </Link>
          </li>
        </ul>
      ) : null}
    </div>
  );
}
