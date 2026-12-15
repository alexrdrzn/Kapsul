import clsx from "clsx";
import { ArrowRightLeft, History, Minus, PackagePlus, SlidersHorizontal, Trash2, Undo2 } from "lucide-react";
import { Link } from "react-router";
import { api, type Schemas } from "../../api/client";
import { useStockOperation } from "../../api/hooks";
import { useAuth } from "../../auth/AuthProvider";
import { dateTime, MOVEMENT_LABEL, qty } from "../../lib/format";

const ICONS = {
  intake: PackagePlus,
  consume: Minus,
  return: Undo2,
  adjust: SlidersHorizontal,
  transfer: ArrowRightLeft,
  scrap: Trash2,
};

export function MovementList({ movements, showPart = false }: { movements: Schemas["MovementOut"][]; showPart?: boolean }) {
  const op = useStockOperation();
  const { can } = useAuth();
  if (movements.length === 0) return <p className="p-4 text-sm text-muted">Sin movimientos.</p>;

  // Una fila por operación: los consumos FIFO de varios lotes se agrupan.
  const batches: Schemas["MovementOut"][][] = [];
  for (const m of movements) {
    const last = batches[batches.length - 1];
    if (last && last[0].batch_id === m.batch_id) last.push(m);
    else batches.push([m]);
  }

  return (
    <ul className="divide-y divide-border">
      {batches.map((group) => {
        const m = group[0];
        const delta = group.reduce((acc, x) => acc + Number(x.delta), 0);
        const isUndo = m.reverses_id !== null;
        const Icon = isUndo ? History : ICONS[m.kind];
        const undone = group.every((x) => x.reversed);
        return (
          <li key={m.id} className={clsx("flex items-start gap-3 px-4 py-3 text-sm", undone && "opacity-60")}>
            <Icon size={18} className="mt-0.5 shrink-0 text-muted" aria-hidden />
            <div className="min-w-0 flex-1">
              <p>
                <span className="font-semibold">{isUndo ? `Deshacer ${MOVEMENT_LABEL[m.kind].toLowerCase()}` : MOVEMENT_LABEL[m.kind]}</span>
                {m.kind !== "transfer" && (
                  <span className="ml-2 font-mono font-bold">
                    {delta > 0 ? "+" : "−"}
                    {qty(Math.abs(delta))}
                  </span>
                )}
                {showPart && (
                  <Link to={`/piezas/${m.part_id}`} className="ml-2 underline decoration-dotted underline-offset-2">
                    {m.part_value || m.part_name}
                  </Link>
                )}
                {undone && <span className="ml-2 text-xs">(deshecho)</span>}
              </p>
              <p className="text-xs text-muted">
                {dateTime(m.created_at)} · {m.user_name ?? "—"} · {group.map((x) => x.lot_code).join(", ")}
                {m.kind === "transfer" && ` · ${m.from_location ?? "sin ubicación"} → ${m.to_location ?? "sin ubicación"}`}
              </p>
              {m.note && !isUndo && <p className="text-xs">{m.note}</p>}
            </div>
            {!isUndo && !undone && can("stock.consume") && (
              <button
                className="shrink-0 rounded-md px-2 py-1 text-xs text-muted hover:bg-surface-2 hover:text-text"
                onClick={() => op.mutate(() => api.POST("/api/stock/undo", { body: { batch_id: m.batch_id } }))}
                title="Deshacer esta operación"
              >
                Deshacer
              </button>
            )}
          </li>
        );
      })}
    </ul>
  );
}
