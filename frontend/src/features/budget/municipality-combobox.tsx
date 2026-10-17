"use client";

import { useEffect, useId, useRef, useState, type KeyboardEvent } from "react";

import { Icon } from "@/components/ui/icons";
import { useApp } from "@/features/auth/session-context";
import { ApiError } from "@/lib/api/errors";
import type { Municipality } from "@/lib/api/types";
import {
  BROWSE_LIMIT,
  BUDGET_MESSAGES,
  MAX_QUERY,
  moveActive,
  municipalityLabel,
  resultsAnnouncement,
  searchableQuery,
  SEARCH_DEBOUNCE_MS,
  SUGGESTION_LIMIT,
} from "@/lib/budget/budget";

/**
 * Selector de municipio con autocompletado (spec 11 §11): patrón ARIA *combobox* + *listbox*
 * (flechas, Intro, Esc, `aria-activedescendant`) y anuncio del número de resultados con
 * `aria-live="polite"`. Solo vale un municipio ELEGIDO de la lista: escribir de nuevo anula la
 * elección. La búsqueda se cancela al teclear, al elegir y al salir (sin respuestas tardías).
 */
export function MunicipalityCombobox({
  label,
  hint,
  error,
  selected,
  onSelect,
  inputId,
  helpId,
}: {
  label: string;
  hint?: string;
  error?: string | null;
  selected: Municipality | null;
  onSelect: (municipality: Municipality | null) => void;
  inputId?: string;
  helpId?: string;
}) {
  const { api } = useApp();
  const generated = useId();
  const id = inputId ?? generated;
  const listId = `${id}-list`;
  const hintId = `${id}-hint`;
  const errorId = `${id}-error`;
  const [text, setText] = useState(selected ? municipalityLabel(selected) : "");
  const [options, setOptions] = useState<Municipality[]>([]);
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(-1);
  const [announcement, setAnnouncement] = useState("");
  const [searchError, setSearchError] = useState(false);
  const abort = useRef<AbortController | null>(null);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);

  // Una elección que llega de fuera (cargar lo guardado) actualiza el texto visible
  const [previous, setPrevious] = useState(selected);
  if (selected !== previous) {
    setPrevious(selected);
    if (selected) setText(municipalityLabel(selected));
  }

  useEffect(
    () => () => {
      abort.current?.abort();
      if (timer.current) clearTimeout(timer.current);
    },
    [],
  );

  function cancelSearch() {
    abort.current?.abort();
    if (timer.current) clearTimeout(timer.current);
  }

  function close() {
    setOpen(false);
    setActive(-1);
  }

  /** Con 2 o más letras filtra; con menos (o vacío) muestra la lista desplegable del catálogo. */
  function search(value: string, immediate = false) {
    cancelSearch();
    if (value.trim().length > MAX_QUERY) {
      setOptions([]);
      setSearchError(false);
      setAnnouncement("");
      close();
      return;
    }
    const query = searchableQuery(value);
    const browse = query === null;
    const run = () => {
      const controller = new AbortController();
      abort.current = controller;
      const request = browse
        ? api.searchMunicipalities("", BROWSE_LIMIT, controller.signal)
        : api.searchMunicipalities(query, SUGGESTION_LIMIT, controller.signal);
      request.then(
        (found) => {
          if (controller.signal.aborted) return;
          setSearchError(false);
          setOptions(found);
          setOpen(true);
          setActive(-1);
          setAnnouncement(resultsAnnouncement(found.length, browse ? "" : query));
        },
        (e: unknown) => {
          if (controller.signal.aborted || (e instanceof DOMException && e.name === "AbortError")) return;
          setOptions([]);
          close();
          setSearchError(true);
          setAnnouncement(
            e instanceof ApiError && e.status === 429 ? "Demasiadas búsquedas. Espera un momento." : BUDGET_MESSAGES.searchFailed,
          );
        },
      );
    };
    timer.current = setTimeout(run, immediate ? 0 : SEARCH_DEBOUNCE_MS);
  }

  function choose(municipality: Municipality) {
    cancelSearch();
    setText(municipalityLabel(municipality));
    setOptions([]);
    close();
    setAnnouncement(`${municipalityLabel(municipality)} seleccionado.`);
    onSelect(municipality);
  }

  function onChange(value: string) {
    setText(value);
    if (selected) onSelect(null); // lo escrito ya no es una elección válida
    search(value);
  }

  function onKeyDown(event: KeyboardEvent<HTMLInputElement>) {
    if (event.key === "ArrowDown" || event.key === "ArrowUp") {
      if (options.length === 0) {
        event.preventDefault();
        search(selected ? "" : text, true); // sin lista todavía: se abre la del catálogo
        return;
      }
      event.preventDefault();
      setOpen(true);
      setActive((current) => moveActive(open ? current : -1, options.length, event.key as "ArrowDown" | "ArrowUp"));
    } else if (event.key === "Enter" && open && active >= 0 && options[active]) {
      event.preventDefault(); // no envía el formulario: elige la opción activa
      choose(options[active] as Municipality);
    } else if (event.key === "Escape") {
      if (open) {
        event.preventDefault();
        close();
      } else if (text !== "") {
        event.preventDefault();
        setText("");
        setOptions([]);
        onSelect(null);
      }
    }
  }

  const describedBy = [hint ? hintId : null, error ? errorId : null].filter(Boolean).join(" ") || undefined;
  return (
    <div className="relative space-y-1">
      <label htmlFor={id} className="block text-sm font-medium text-slate-900">
        {label}
      </label>
      <input
        id={id}
        type="text"
        role="combobox"
        aria-expanded={open}
        aria-controls={listId}
        aria-autocomplete="list"
        aria-activedescendant={open && active >= 0 ? `${id}-opt-${active}` : undefined}
        aria-describedby={describedBy}
        aria-invalid={error ? true : undefined}
        autoComplete="off"
        data-help-id={helpId}
        maxLength={80}
        value={text}
        onChange={(e) => onChange(e.target.value)}
        onKeyDown={onKeyDown}
        onFocus={() => {
          if (!selected) search(text, true); // al entrar se despliegan los municipios catalogados
        }}
        onClick={() => {
          if (!open && !selected) search(text, true);
        }}
        onBlur={() => window.setTimeout(close, 120)} // deja terminar el clic en una opción
        className="block min-h-12 w-full rounded-xl border border-control-border bg-white py-2 pl-10 pr-10 text-slate-900"
      />
      <Icon name="search" className="pointer-events-none absolute left-3 top-[2.375rem] h-5 w-5 text-slate-600" />
      <Icon name="chevron-down" className="pointer-events-none absolute right-3 top-[2.375rem] h-5 w-5 text-slate-600" />
      {hint ? (
        <p id={hintId} className="text-sm text-slate-700">
          {hint}
        </p>
      ) : null}
      {error ? (
        <p id={errorId} className="text-sm text-red-800">
          {error}
        </p>
      ) : null}
      <ul
        id={listId}
        role="listbox"
        aria-label={`Sugerencias de ${label.toLowerCase()}`}
        hidden={!open}
        className="absolute z-10 mt-1 max-h-72 w-full overflow-auto rounded border border-slate-500 bg-white shadow"
      >
        {options.map((option, index) => (
          <li
            key={option.ine_code}
            id={`${id}-opt-${index}`}
            role="option"
            aria-selected={index === active}
            onMouseDown={(e) => e.preventDefault()}
            onClick={() => choose(option)}
            className={`min-h-11 cursor-pointer px-3 py-2 ${index === active ? "bg-blue-800 text-white" : "text-slate-900 hover:bg-slate-100"}`}
          >
            <span className="font-medium">{option.name}</span>
            <span className={index === active ? "text-blue-100" : "text-slate-700"}> · {option.province_name}</span>
          </li>
        ))}
      </ul>
      <p aria-live="polite" className={searchError ? "text-sm font-medium text-red-800" : "sr-only"}>
        {announcement}
      </p>
    </div>
  );
}
