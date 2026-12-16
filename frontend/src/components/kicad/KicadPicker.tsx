import { useQuery } from "@tanstack/react-query";
import { useEffect, useId, useRef, useState } from "react";
import { api } from "../../api/client";
import { Input } from "../ui";
import { footprintSvgUrl, symbolSvgUrl } from "./KicadPreview";

function useDebounced<T>(value: T, ms = 250): T {
  const [v, setV] = useState(value);
  useEffect(() => {
    const t = setTimeout(() => setV(value), ms);
    return () => clearTimeout(t);
  }, [value, ms]);
  return v;
}

/**
 * Campo con autocompletado de las bibliotecas de KiCad. Permite escribir cualquier
 * nombre (bibliotecas propias), pero sugiere los existentes con su dibujo.
 */
export function KicadPicker({
  kind,
  value,
  onChange,
  placeholder,
  filters,
  id,
}: {
  kind: "symbol" | "footprint";
  value: string;
  onChange: (v: string) => void;
  placeholder?: string;
  /** Filtros de footprint del símbolo (ki_fp_filters), para sugerir primero los compatibles. */
  filters?: string;
  id?: string;
}) {
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(0);
  const q = useDebounced(value.trim());
  const listId = useId();
  const wrap = useRef<HTMLDivElement>(null);

  const results = useQuery({
    queryKey: ["kicad-search", kind, q, filters],
    enabled: open && q.length >= 2,
    staleTime: 60_000,
    queryFn: async () =>
      kind === "symbol"
        ? (await api.GET("/api/kicad/symbols", { params: { query: { q, limit: 8 } } })).data!
        : (await api.GET("/api/kicad/footprints", { params: { query: { q, limit: 8, filters: filters ?? "" } } })).data!,
  });
  const items = results.data ?? [];

  useEffect(() => {
    const close = (e: MouseEvent) => {
      if (wrap.current && !wrap.current.contains(e.target as Node)) setOpen(false);
    };
    document.addEventListener("mousedown", close);
    return () => document.removeEventListener("mousedown", close);
  }, []);

  const pick = (full: string) => {
    onChange(full);
    setOpen(false);
  };

  return (
    <div ref={wrap} className="relative">
      <Input
        id={id}
        value={value}
        placeholder={placeholder}
        className="font-mono"
        role="combobox"
        aria-expanded={open && items.length > 0}
        aria-controls={listId}
        aria-autocomplete="list"
        autoComplete="off"
        spellCheck={false}
        onFocus={() => setOpen(true)}
        onChange={(e) => {
          onChange(e.target.value);
          setOpen(true);
          setActive(0);
        }}
        onKeyDown={(e) => {
          if (!open || items.length === 0) return;
          if (e.key === "ArrowDown") {
            e.preventDefault();
            setActive((a) => Math.min(a + 1, items.length - 1));
          } else if (e.key === "ArrowUp") {
            e.preventDefault();
            setActive((a) => Math.max(a - 1, 0));
          } else if (e.key === "Enter") {
            e.preventDefault();
            pick(items[active].full_id);
          } else if (e.key === "Escape") {
            setOpen(false);
          }
        }}
      />
      {open && items.length > 0 && (
        <ul
          id={listId}
          role="listbox"
          className="absolute z-30 mt-1 max-h-80 w-full overflow-y-auto rounded-lg border border-border bg-surface-2 shadow-xl"
        >
          {items.map((it, i) => (
            <li
              key={it.full_id}
              role="option"
              aria-selected={i === active}
              onMouseDown={(e) => {
                e.preventDefault();
                pick(it.full_id);
              }}
              onMouseEnter={() => setActive(i)}
              className={`flex cursor-pointer items-center gap-3 px-3 py-2 ${i === active ? "bg-surface outline-2 -outline-offset-2 outline-copper" : ""}`}
            >
              <img
                src={kind === "symbol" ? symbolSvgUrl(it.full_id) : footprintSvgUrl(it.full_id)}
                alt=""
                loading="lazy"
                className="h-10 w-12 shrink-0 rounded bg-bg object-contain p-0.5"
              />
              <div className="min-w-0">
                <p className="truncate font-mono text-sm">{it.full_id}</p>
                <p className="truncate text-xs text-muted">
                  {"mounting" in it && it.mounting ? `${it.mounting.toUpperCase()} · ${it.pad_count} pads · ` : ""}
                  {"units" in it && it.units > 1 ? `${it.units} unidades · ` : ""}
                  {it.description}
                </p>
              </div>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
