import { useState, type FormEvent } from "react";
import { api, type Schemas } from "../../api/client";
import { useStockOperation } from "../../api/hooks";
import { qtyUnit } from "../../lib/format";
import { LocationSelect } from "../selects";
import { Button, Field, Input, Modal } from "../ui";

export type StockAction = "consume" | "return" | "adjust" | "scrap" | "transfer";

const TITLES: Record<StockAction, string> = {
  consume: "Consumir",
  return: "Devolver al almacén",
  adjust: "Ajustar (conteo físico)",
  scrap: "Dar de baja",
  transfer: "Trasladar a otra ubicación",
};

const HINTS: Record<StockAction, string> = {
  consume: "Piezas que usaste en un proyecto o reparación.",
  return: "Piezas que sobraron y regresan a este lote.",
  adjust: "Escribe cuántas hay realmente; se registra la diferencia.",
  scrap: "Piezas dañadas o perdidas.",
  transfer: "Mueve el lote completo a otra ubicación.",
};

type Lot = Pick<Schemas["LotBrief"], "id" | "code" | "quantity" | "location_id">;

/**
 * Diálogo para una operación de stock.
 * Con `lot` actúa sobre ese lote; sin él (solo «consume») saca de la pieza en orden FIFO.
 */
export function StockDialog({
  action,
  lot,
  partId,
  unit,
  available,
  onClose,
}: {
  action: StockAction;
  lot?: Lot;
  partId?: number;
  unit: string;
  available: string;
  onClose: () => void;
}) {
  const op = useStockOperation();
  const [quantity, setQuantity] = useState(action === "adjust" ? String(Number(lot?.quantity ?? 0)) : "");
  const [location, setLocation] = useState<number | null>(lot?.location_id ?? null);
  const [note, setNote] = useState("");

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    const q = quantity.replace(",", ".");
    const run = () => {
      switch (action) {
        case "consume":
          return api.POST("/api/stock/consume", {
            body: { quantity: q, note, ...(lot ? { lot_id: lot.id } : { part_id: partId! }) },
          });
        case "return":
          return api.POST("/api/stock/return", { body: { lot_id: lot!.id, quantity: q, note } });
        case "scrap":
          return api.POST("/api/stock/scrap", { body: { lot_id: lot!.id, quantity: q, note } });
        case "adjust":
          return api.POST("/api/stock/adjust", { body: { lot_id: lot!.id, new_quantity: q, note } });
        case "transfer":
          return api.POST("/api/stock/transfer", { body: { lot_id: lot!.id, location_id: location, note } });
      }
    };
    await op.mutateAsync(run).then(onClose, () => {});
  };

  return (
    <Modal open title={TITLES[action]} onClose={onClose}>
      <p className="mb-4 text-sm text-muted">
        {HINTS[action]} {lot ? `Lote ${lot.code}` : "De los lotes más antiguos primero"} · disponible:{" "}
        <strong className="text-text">{qtyUnit(available, unit)}</strong>
      </p>
      <form onSubmit={submit} className="space-y-4">
        {action === "transfer" ? (
          <Field label="Nueva ubicación">
            <LocationSelect value={location} onChange={setLocation} autoFocus />
          </Field>
        ) : (
          <Field label={action === "adjust" ? "Cantidad real" : "Cantidad"}>
            <Input
              autoFocus
              inputMode="decimal"
              value={quantity}
              onChange={(e) => setQuantity(e.target.value)}
              pattern="[0-9]+([.,][0-9]{1,3})?"
              required
              className="text-lg"
            />
          </Field>
        )}
        {action === "consume" && (
          <div className="flex flex-wrap gap-2">
            {[1, 2, 5, 10, 20].map((n) => (
              <Button key={n} type="button" variant="secondary" onClick={() => setQuantity(String(n))}>
                {n}
              </Button>
            ))}
          </div>
        )}
        <Field label="Nota (opcional)" hint={action === "consume" ? "Por ejemplo, el proyecto" : undefined}>
          <Input value={note} onChange={(e) => setNote(e.target.value)} />
        </Field>
        <div className="flex gap-2">
          <Button type="submit" disabled={op.isPending} className="flex-1">
            {TITLES[action]}
          </Button>
          <Button type="button" variant="secondary" onClick={onClose}>
            Cancelar
          </Button>
        </div>
      </form>
    </Modal>
  );
}
