import { useQuery } from "@tanstack/react-query";
import { ArrowRightLeft, Minus, Printer, SlidersHorizontal, Trash2, Undo2 } from "lucide-react";
import { useState } from "react";
import { Link, useParams } from "react-router";
import { api } from "../api/client";
import { useStockOperation } from "../api/hooks";
import { useAuth } from "../auth/AuthProvider";
import { CategoryTile, MountingBadge } from "../components/badges";
import { ExpiryBadge, PartPhoto, partTitle } from "../components/parts";
import { MovementList } from "../components/stock/MovementList";
import { StockDialog, type StockAction } from "../components/stock/StockDialog";
import { Button, Card, EmptyState, Spinner } from "../components/ui";
import { date, money, qtyUnit, SOURCE_LABEL } from "../lib/format";

/** Vista de un lote: es a donde lleva el QR de la etiqueta. Pensada para el celular. */
export function LotPage() {
  const id = Number(useParams().id);
  const { can } = useAuth();
  const op = useStockOperation();
  const [dialog, setDialog] = useState<StockAction | null>(null);
  const lot = useQuery({
    queryKey: ["lot", id],
    queryFn: async () => (await api.GET("/api/lots/{lot_id}", { params: { path: { lot_id: id } } })).data!,
  });
  const movements = useQuery({
    queryKey: ["movements", "lot", id],
    queryFn: async () => (await api.GET("/api/movements", { params: { query: { lot_id: id, limit: 20 } } })).data!,
  });

  if (lot.isLoading) return <Spinner />;
  if (!lot.data) return <EmptyState title="Lote no encontrado" />;
  const l = lot.data;
  const p = l.part;
  const available = Number(l.quantity);

  const quick = (n: number) =>
    op.mutate(() => api.POST("/api/stock/consume", { body: { lot_id: l.id, quantity: String(n), note: "" } }));

  return (
    <>
      <Link to={`/piezas/${p.id}`} className="mb-4 flex items-center gap-3">
        <PartPhoto url={p.photo_url} className="h-16 w-16 shrink-0" />
        <CategoryTile letter={p.category.ref_prefix} color={p.category.color} size="lg" />
        <div className="min-w-0">
          <h1 className="truncate text-xl font-bold">{partTitle(p)}</h1>
          <p className="truncate text-sm text-muted">
            {p.value && `${p.name} · `}
            {p.mpn}
          </p>
          {p.package && (
            <span className="mt-1 inline-flex items-center gap-2 text-sm">
              <MountingBadge mounting={p.package.mounting} /> {p.package.name}
            </span>
          )}
        </div>
      </Link>

      <Card className="mb-4">
        <p className="font-mono text-sm text-muted">Lote {l.code}</p>
        <p className="text-4xl font-bold">
          {qtyUnit(l.quantity, p.unit)}
          {l.approximate && <span title="Cantidad aproximada"> ≈</span>}
        </p>
        <p className="mt-1 text-sm">
          {l.location_path ? (
            <Link to={`/ubicaciones/${l.location_id}`} className="underline decoration-dotted underline-offset-2">
              📍 {l.location_path}
            </Link>
          ) : (
            <span className="text-muted">Sin ubicación</span>
          )}
        </p>
        <div className="mt-2 flex flex-wrap items-center gap-2 text-xs text-muted">
          <span>
            {SOURCE_LABEL[l.source]} · {date(l.purchase_date)}
            {l.supplier_name && ` · ${l.supplier_name}`}
            {l.unit_price && ` · ${money(l.unit_price, l.currency)} c/u`}
          </span>
          <ExpiryBadge date={l.expires_on} />
        </div>
      </Card>

      {can("stock.consume") && (
        <>
          <p className="mb-2 text-sm font-semibold">Sacar piezas</p>
          <div className="mb-3 grid grid-cols-4 gap-2">
            {[1, 2, 5, 10].map((n) => (
              <Button key={n} className="py-4 text-lg" disabled={available < n || op.isPending} onClick={() => quick(n)}>
                −{n}
              </Button>
            ))}
          </div>
          <div className="mb-6 grid grid-cols-2 gap-2">
            <Button variant="secondary" className="py-3" onClick={() => setDialog("consume")} disabled={available <= 0}>
              <Minus size={18} /> Otra cantidad
            </Button>
            <Button variant="secondary" className="py-3" onClick={() => setDialog("return")}>
              <Undo2 size={18} /> Devolver
            </Button>
          </div>
        </>
      )}
      <div className="mb-6 flex flex-wrap gap-2">
        {can("stock.transfer") && (
          <Button variant="ghost" onClick={() => setDialog("transfer")}>
            <ArrowRightLeft size={16} /> Trasladar
          </Button>
        )}
        {can("stock.adjust") && (
          <>
            <Button variant="ghost" onClick={() => setDialog("adjust")}>
              <SlidersHorizontal size={16} /> Ajustar conteo
            </Button>
            <Button variant="ghost" onClick={() => setDialog("scrap")} disabled={available <= 0}>
              <Trash2 size={16} /> Baja
            </Button>
          </>
        )}
        <Link to={`/etiquetas?lots=${l.id}`}>
          <Button variant="ghost">
            <Printer size={16} /> Etiqueta
          </Button>
        </Link>
      </div>

      <h2 className="mb-2 font-semibold">Movimientos</h2>
      <Card className="p-0">{movements.data ? <MovementList movements={movements.data} /> : <Spinner />}</Card>

      {dialog && <StockDialog action={dialog} lot={l} unit={p.unit} available={l.quantity} onClose={() => setDialog(null)} />}
    </>
  );
}
