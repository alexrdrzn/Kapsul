import clsx from "clsx";
import { CalendarClock, ImageOff } from "lucide-react";
import { Link } from "react-router";
import type { Schemas } from "../api/client";
import { daysUntil, qtyUnit } from "../lib/format";
import { CategoryTile, MountingBadge, StockStatus } from "./badges";

type Summary = Schemas["PartSummary"];

export function PartPhoto({ url, className }: { url: string | null; className?: string }) {
  return url ? (
    <img src={url} alt="" loading="lazy" className={clsx("rounded-lg bg-white object-contain", className)} />
  ) : (
    <div className={clsx("flex items-center justify-center rounded-lg bg-surface-2 text-muted", className)}>
      <ImageOff size={20} aria-label="Sin foto" />
    </div>
  );
}

/** Título principal: el valor si existe ("10 kΩ"), si no el nombre. */
export function partTitle(p: Pick<Summary, "value" | "name">) {
  return p.value || p.name;
}

/** Tarjeta de pieza. Con `onPick` es un botón (para elegir); si no, enlaza a la ficha. */
export function PartCard({ part, onPick }: { part: Summary; onPick?: (id: number) => void }) {
  const className =
    "group flex w-full gap-3 rounded-xl border border-border bg-surface p-3 text-left transition-colors hover:border-copper";
  const body = (
    <>
      <PartPhoto url={part.photo_url} className="h-20 w-20 shrink-0" />
      <div className="min-w-0 flex-1">
        <div className="flex items-start gap-2">
          <CategoryTile letter={part.category.ref_prefix} color={part.category.color} size="sm" title={part.category.name} />
          <div className="min-w-0">
            <p className="truncate font-semibold leading-tight">{partTitle(part)}</p>
            <p className="truncate text-xs text-muted">{part.value ? part.name : part.category.name}</p>
          </div>
        </div>
        {part.mpn && <p className="mt-1 truncate font-mono text-xs text-muted">{part.mpn}</p>}
        <div className="mt-2 flex flex-wrap items-center gap-2">
          {part.package && (
            <>
              <MountingBadge mounting={part.package.mounting} />
              <span className="text-xs text-muted">{part.package.name}</span>
            </>
          )}
          <span className="ml-auto flex items-center gap-1.5 text-sm font-semibold">
            <StockStatus level={part.stock_status as "ok" | "low" | "out"} showLabel={false} />
            {qtyUnit(part.stock, part.unit)}
          </span>
        </div>
      </div>
    </>
  );
  return onPick ? (
    <button type="button" className={className} onClick={() => onPick(part.id)}>
      {body}
    </button>
  ) : (
    <Link to={`/piezas/${part.id}`} className={className}>
      {body}
    </Link>
  );
}

/** Caducidad con ícono de reloj y texto explícito (no depende del color). */
export function ExpiryBadge({ date }: { date: string | null | undefined }) {
  if (!date) return null;
  const days = daysUntil(date);
  const text = days < 0 ? `Caducó hace ${-days} d` : days === 0 ? "Caduca hoy" : `Caduca en ${days} d`;
  return (
    <span
      className={clsx(
        "inline-flex items-center gap-1 rounded-md border px-1.5 py-0.5 text-xs font-semibold",
        days < 0 ? "border-danger bg-danger/15" : days <= 60 ? "border-warn bg-warn/10" : "border-border text-muted",
      )}
    >
      <CalendarClock size={13} aria-hidden />
      {days < 0 && <span aria-hidden>✕</span>}
      {text}
    </span>
  );
}
