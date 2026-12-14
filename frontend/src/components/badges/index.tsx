/**
 * Insignias diseñadas para deuteranopia: cada una se distingue por forma,
 * letra, textura o texto; el color es solo una pista secundaria.
 */
import clsx from "clsx";

/** Texto negro o blanco según la luminosidad del fondo. */
function readableText(hex: string): string {
  const n = parseInt(hex.replace("#", ""), 16);
  const [r, g, b] = [(n >> 16) & 255, (n >> 8) & 255, n & 255].map((c) => {
    const s = c / 255;
    return s <= 0.03928 ? s / 12.92 : ((s + 0.055) / 1.055) ** 2.4;
  });
  const lum = 0.2126 * r + 0.7152 * g + 0.0722 * b;
  return lum > 0.35 ? "#111111" : "#FFFFFF";
}

/** Cuadro con la letra de la categoría sobre el color de su familia (como la bandeja física). */
export function CategoryTile({
  letter,
  color,
  size = "md",
  title,
}: {
  letter: string;
  color: string;
  size?: "sm" | "md" | "lg";
  title?: string;
}) {
  return (
    <span
      title={title}
      className={clsx(
        "inline-flex shrink-0 items-center justify-center rounded-md border border-white/25 font-mono font-bold",
        size === "sm" && "h-6 min-w-6 px-1 text-xs",
        size === "md" && "h-9 min-w-9 px-1.5 text-base",
        size === "lg" && "h-14 min-w-14 px-2 text-2xl",
      )}
      style={{ backgroundColor: color, color: readableText(color) }}
    >
      {letter || "·"}
    </span>
  );
}

/** SMD: relleno sólido + chip plano. THT: solo contorno + rayas + patitas. */
export function MountingBadge({ mounting }: { mounting: "smd" | "tht" | "other" }) {
  if (mounting === "smd") {
    return (
      <span className="inline-flex items-center gap-1.5 rounded-md bg-smd px-2 py-0.5 text-xs font-bold text-black">
        <svg aria-hidden width="14" height="10" viewBox="0 0 14 10">
          <rect x="3" y="2" width="8" height="6" fill="currentColor" />
          <rect x="0" y="4" width="3" height="2" fill="currentColor" />
          <rect x="11" y="4" width="3" height="2" fill="currentColor" />
        </svg>
        SMD
      </span>
    );
  }
  if (mounting === "tht") {
    return (
      <span className="pattern-stripes inline-flex items-center gap-1.5 rounded-md border-2 border-dashed border-tht px-2 py-0.5 text-xs font-bold text-tht">
        <svg aria-hidden width="12" height="12" viewBox="0 0 12 12">
          <rect x="2" y="0" width="8" height="6" fill="none" stroke="currentColor" strokeWidth="1.5" />
          <path d="M4 6v6M8 6v6" stroke="currentColor" strokeWidth="1.5" />
        </svg>
        THT
      </span>
    );
  }
  return (
    <span className="inline-flex items-center rounded-md border border-border px-2 py-0.5 text-xs font-semibold text-muted">
      Otro
    </span>
  );
}

type StockLevel = "ok" | "low" | "out";

const STOCK_LABEL: Record<StockLevel, string> = { ok: "En stock", low: "Stock bajo", out: "Agotado" };

/** ✓ en círculo, ! en triángulo, ✕ en octágono. */
export function StockStatus({ level, showLabel = true }: { level: StockLevel; showLabel?: boolean }) {
  return (
    <span className="inline-flex items-center gap-1.5 text-sm" title={STOCK_LABEL[level]}>
      <svg aria-hidden width="18" height="18" viewBox="0 0 20 20">
        {level === "ok" && (
          <>
            <circle cx="10" cy="10" r="9" fill="var(--color-ok)" />
            <path d="M5.5 10.5l3 3 6-6.5" stroke="#000" strokeWidth="2.2" fill="none" strokeLinecap="round" />
          </>
        )}
        {level === "low" && (
          <>
            <path d="M10 1.5L19 18H1z" fill="var(--color-warn)" />
            <path d="M10 7v5" stroke="#000" strokeWidth="2.2" strokeLinecap="round" />
            <circle cx="10" cy="15" r="1.3" fill="#000" />
          </>
        )}
        {level === "out" && (
          <>
            <path d="M6.3 1h7.4L19 6.3v7.4L13.7 19H6.3L1 13.7V6.3z" fill="var(--color-danger)" />
            <path d="M6.5 6.5l7 7M13.5 6.5l-7 7" stroke="#fff" strokeWidth="2.2" strokeLinecap="round" />
          </>
        )}
      </svg>
      {showLabel && <span>{STOCK_LABEL[level]}</span>}
    </span>
  );
}
