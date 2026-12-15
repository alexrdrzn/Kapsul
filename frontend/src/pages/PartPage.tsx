import { useQuery } from "@tanstack/react-query";
import { Copy, Minus, MoreHorizontal, PackagePlus, Pencil, Printer, Trash2, Undo2 } from "lucide-react";
import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router";
import { api, errorMessage, type Schemas } from "../api/client";
import { useCategories, usePart } from "../api/hooks";
import { useAuth } from "../auth/AuthProvider";
import { Attachments } from "../components/Attachments";
import { CategoryTile, MountingBadge, StockStatus } from "../components/badges";
import { ExpiryBadge, PartPhoto, partTitle } from "../components/parts";
import { MovementList } from "../components/stock/MovementList";
import { StockDialog, type StockAction } from "../components/stock/StockDialog";
import { useToast } from "../components/Toast";
import { Button, Card, EmptyState, Spinner, Tabs } from "../components/ui";
import { date, LIFECYCLE_LABEL, money, qtyUnit, SOURCE_LABEL } from "../lib/format";

type Tab = "lots" | "files" | "history" | "kicad";

export function PartPage() {
  const id = Number(useParams().id);
  const { data: part, isLoading, error } = usePart(id);
  const categories = useCategories();
  const [tab, setTab] = useState<Tab>("lots");
  const [dialog, setDialog] = useState<{ action: StockAction; lot?: Schemas["LotBrief"] } | null>(null);
  const { can } = useAuth();
  const navigate = useNavigate();
  const toast = useToast();

  const movements = useQuery({
    queryKey: ["movements", "part", id],
    enabled: tab === "history",
    queryFn: async () => (await api.GET("/api/movements", { params: { query: { part_id: id, limit: 200 } } })).data!,
  });

  if (isLoading) return <Spinner />;
  if (error || !part) return <EmptyState title="Pieza no encontrada" />;

  const activeLots = part.lots.filter((l) => Number(l.quantity) > 0);
  const emptyLots = part.lots.filter((l) => Number(l.quantity) === 0);
  // JSONB no conserva el orden: se ordena según la plantilla de la categoría.
  const template = categories.data?.find((c) => c.id === part.category_id)?.param_template ?? [];
  const order = (key: string) => {
    const i = template.findIndex((t) => t.key === key);
    return i === -1 ? template.length : i;
  };
  const paramEntries = Object.entries(part.params as Record<string, { display: string }>).sort(
    ([a], [b]) => order(a) - order(b),
  );

  const remove = async () => {
    if (!confirm(`¿Borrar ${part.name}? Esta acción no se puede deshacer.`)) return;
    try {
      await api.DELETE("/api/parts/{part_id}", { params: { path: { part_id: id } } });
      navigate("/inventario");
    } catch (e) {
      toast({ kind: "error", message: errorMessage(e) });
    }
  };

  return (
    <>
      {/* Encabezado */}
      <div className="mb-6 flex flex-col gap-5 sm:flex-row">
        <PartPhoto url={part.photo_url} className="h-40 w-full shrink-0 sm:w-40" />
        <div className="min-w-0 flex-1">
          <div className="flex items-start gap-3">
            <CategoryTile letter={part.category.ref_prefix} color={part.category.color} size="lg" title={part.category.family_name} />
            <div className="min-w-0">
              <h1 className="text-2xl leading-tight font-bold break-words">{partTitle(part)}</h1>
              <p className="text-sm text-muted">
                {part.value && `${part.name} · `}
                {part.category.name} · <span className="font-mono">{part.code}</span>
              </p>
            </div>
          </div>
          <div className="mt-3 flex flex-wrap items-center gap-2 text-sm">
            {part.package && (
              <>
                <MountingBadge mounting={part.package.mounting} />
                <span className="font-semibold">{part.package.name}</span>
              </>
            )}
            {part.mpn && <span className="font-mono text-muted">{part.mpn}</span>}
            {part.manufacturer && <span className="text-muted">· {part.manufacturer}</span>}
          </div>
          <div className="mt-3 flex flex-wrap items-center gap-4">
            <span className="flex items-center gap-2 text-lg font-bold">
              <StockStatus level={part.stock_status as "ok" | "low" | "out"} showLabel={false} />
              {qtyUnit(part.stock, part.unit)}
            </span>
            {Number(part.min_stock) > 0 && <span className="text-sm text-muted">mínimo {qtyUnit(part.min_stock, part.unit)}</span>}
            {part.last_price && <span className="text-sm text-muted">último precio {money(part.last_price, part.last_currency ?? "MXN")}</span>}
          </div>
          <div className="mt-4 flex flex-wrap gap-2">
            {can("stock.consume") && Number(part.stock) > 0 && (
              <Button onClick={() => setDialog({ action: "consume" })}>
                <Minus size={18} /> Consumir
              </Button>
            )}
            {can("stock.intake") && (
              <Link to={`/ingreso?pieza=${part.id}`}>
                <Button variant="secondary">
                  <PackagePlus size={18} /> Ingreso
                </Button>
              </Link>
            )}
            {can("catalog.edit") && (
              <>
                <Link to={`/piezas/${part.id}/editar`}>
                  <Button variant="secondary">
                    <Pencil size={16} /> Editar
                  </Button>
                </Link>
                <Link to={`/piezas/nueva?clonar=${part.id}`}>
                  <Button variant="ghost" title="Crear una pieza parecida">
                    <Copy size={16} /> Clonar
                  </Button>
                </Link>
              </>
            )}
            {activeLots.length > 0 && (
              <Link to={`/etiquetas?lots=${activeLots.map((l) => l.id).join(",")}`}>
                <Button variant="ghost">
                  <Printer size={16} /> Etiquetas
                </Button>
              </Link>
            )}
          </div>
        </div>
      </div>

      {/* Parámetros */}
      {(paramEntries.length > 0 || part.description || part.tags.length > 0 || part.msl || part.esd_sensitive) && (
        <Card className="mb-6">
          {part.description && <p className="mb-3 text-sm">{part.description}</p>}
          {paramEntries.length > 0 && (
            <dl className="grid grid-cols-2 gap-x-6 gap-y-2 text-sm sm:grid-cols-3 lg:grid-cols-4">
              {paramEntries.map(([key, v]) => {
                const template = categories.data?.find((c) => c.id === part.category_id)?.param_template as
                  | { key: string; label: string }[]
                  | undefined;
                const label = template?.find((p) => p.key === key)?.label;
                return (
                  <div key={key}>
                    <dt className="text-xs text-muted">{label ?? key}</dt>
                    <dd className="font-mono font-semibold">{v.display}</dd>
                  </div>
                );
              })}
            </dl>
          )}
          <div className="mt-3 flex flex-wrap gap-2 text-xs">
            {part.lifecycle !== "unknown" && <span className="rounded border border-border px-2 py-0.5">{LIFECYCLE_LABEL[part.lifecycle]}</span>}
            {part.msl && <span className="rounded border border-border px-2 py-0.5">MSL {part.msl}</span>}
            {part.esd_sensitive && <span className="rounded border border-border px-2 py-0.5">⚡ Sensible a ESD</span>}
            {part.rohs === true && <span className="rounded border border-border px-2 py-0.5">RoHS</span>}
            {part.tags.map((t) => (
              <Link key={t} to={`/inventario?q=${encodeURIComponent(t)}`} className="rounded bg-surface-2 px-2 py-0.5">
                #{t}
              </Link>
            ))}
          </div>
        </Card>
      )}

      <Tabs<Tab>
        value={tab}
        onChange={setTab}
        tabs={[
          { key: "lots", label: "Lotes", count: part.lots.length },
          { key: "files", label: "Fotos y archivos", count: part.attachments.length },
          { key: "history", label: "Historial" },
          { key: "kicad", label: "KiCad y proveedores" },
        ]}
      />

      {tab === "lots" && (
        <div className="space-y-3">
          {part.lots.length === 0 && (
            <EmptyState title="Sin lotes">
              {can("stock.intake") && (
                <Link to={`/ingreso?pieza=${part.id}`} className="underline">
                  Registrar el primer ingreso
                </Link>
              )}
            </EmptyState>
          )}
          {[...activeLots, ...emptyLots].map((lot) => (
            <LotRow key={lot.id} lot={lot} unit={part.unit} onAction={(action) => setDialog({ action, lot })} />
          ))}
        </div>
      )}

      {tab === "files" && <Attachments partId={part.id} attachments={part.attachments} />}

      {tab === "history" && (
        <Card className="p-0">{movements.isLoading ? <Spinner /> : <MovementList movements={movements.data ?? []} />}</Card>
      )}

      {tab === "kicad" && (
        <div className="grid gap-4 md:grid-cols-2">
          <Card>
            <h3 className="mb-3 font-semibold">KiCad</h3>
            <KicadField label="Símbolo" value={part.symbol} override={!!part.symbol_override} />
            <KicadField label="Footprint" value={part.footprint} override={!!part.footprint_override} />
          </Card>
          <Card>
            <h3 className="mb-3 font-semibold">Proveedores</h3>
            {part.supplier_links.length === 0 ? (
              <p className="text-sm text-muted">Sin enlaces.</p>
            ) : (
              <ul className="space-y-2 text-sm">
                {part.supplier_links.map((l) => (
                  <li key={l.id}>
                    <span className="font-semibold">{l.supplier_name}</span>
                    {l.sku && <span className="ml-2 font-mono">{l.sku}</span>}
                    {l.url && (
                      <a href={l.url} target="_blank" rel="noreferrer" className="ml-2 underline">
                        abrir
                      </a>
                    )}
                  </li>
                ))}
              </ul>
            )}
          </Card>
          {part.notes && (
            <Card className="md:col-span-2">
              <h3 className="mb-2 font-semibold">Notas</h3>
              <p className="text-sm whitespace-pre-wrap">{part.notes}</p>
            </Card>
          )}
          {can("catalog.edit") && (
            <div className="md:col-span-2">
              <Button variant="ghost" onClick={remove}>
                <Trash2 size={16} /> Borrar pieza
              </Button>
            </div>
          )}
        </div>
      )}

      {dialog && (
        <StockDialog
          action={dialog.action}
          lot={dialog.lot}
          partId={part.id}
          unit={part.unit}
          available={dialog.lot ? dialog.lot.quantity : part.stock}
          onClose={() => setDialog(null)}
        />
      )}
    </>
  );
}

function KicadField({ label, value, override }: { label: string; value: string; override: boolean }) {
  const toast = useToast();
  return (
    <div className="mb-3">
      <p className="text-xs text-muted">
        {label} {override && "(personalizado)"}
      </p>
      {value ? (
        <button
          className="flex max-w-full items-center gap-2 font-mono text-sm break-all hover:underline"
          onClick={() => navigator.clipboard?.writeText(value).then(() => toast({ kind: "ok", message: "Copiado" }))}
          title="Copiar"
        >
          {value} <Copy size={13} className="shrink-0 text-muted" />
        </button>
      ) : (
        <p className="text-sm text-muted">Sin definir</p>
      )}
    </div>
  );
}

function LotRow({ lot, unit, onAction }: { lot: Schemas["LotBrief"]; unit: string; onAction: (a: StockAction) => void }) {
  const { can } = useAuth();
  const [more, setMore] = useState(false);
  const empty = Number(lot.quantity) === 0;
  return (
    <Card className={`p-4 ${empty ? "opacity-60" : ""}`}>
      <div className="flex flex-wrap items-start gap-x-6 gap-y-2">
        <div className="min-w-0 flex-1">
          <p className="flex flex-wrap items-center gap-2">
            <Link to={`/lotes/${lot.id}`} className="font-mono font-bold underline-offset-2 hover:underline">
              {lot.code}
            </Link>
            <span className="text-lg font-bold">
              {qtyUnit(lot.quantity, unit)}
              {lot.approximate && <span title="Cantidad aproximada"> ≈</span>}
            </span>
            <span className="text-sm text-muted">de {qtyUnit(lot.initial_quantity, unit)}</span>
            <ExpiryBadge date={lot.expires_on} />
          </p>
          <p className="mt-1 text-sm">
            {lot.location_path ? (
              <Link to={`/ubicaciones/${lot.location_id}`} className="underline decoration-dotted underline-offset-2">
                📍 {lot.location_path}
              </Link>
            ) : (
              <span className="text-muted">Sin ubicación</span>
            )}
          </p>
          <p className="mt-1 text-xs text-muted">
            {SOURCE_LABEL[lot.source]} · {date(lot.purchase_date)}
            {lot.supplier_name && ` · ${lot.supplier_name}`}
            {lot.unit_price && ` · ${money(lot.unit_price, lot.currency)} c/u`}
            {lot.order_ref && ` · pedido ${lot.order_ref}`}
          </p>
          {lot.notes && <p className="mt-1 text-xs">{lot.notes}</p>}
        </div>
        <div className="flex flex-wrap gap-2">
          {can("stock.consume") && !empty && (
            <Button variant="secondary" onClick={() => onAction("consume")}>
              <Minus size={16} /> Consumir
            </Button>
          )}
          {can("stock.consume") && (
            <Button variant="secondary" onClick={() => onAction("return")}>
              <Undo2 size={16} /> Devolver
            </Button>
          )}
          <Button variant="ghost" onClick={() => setMore((v) => !v)} aria-expanded={more} title="Más acciones">
            <MoreHorizontal size={18} />
          </Button>
        </div>
      </div>
      {more && (
        <div className="mt-3 flex flex-wrap gap-2 border-t border-border pt-3">
          {can("stock.transfer") && (
            <Button variant="ghost" onClick={() => onAction("transfer")}>
              Trasladar
            </Button>
          )}
          {can("stock.adjust") && (
            <>
              <Button variant="ghost" onClick={() => onAction("adjust")}>
                Ajustar conteo
              </Button>
              {!empty && (
                <Button variant="ghost" onClick={() => onAction("scrap")}>
                  Dar de baja
                </Button>
              )}
            </>
          )}
          <Link to={`/etiquetas?lots=${lot.id}`}>
            <Button variant="ghost">
              <Printer size={16} /> Etiqueta
            </Button>
          </Link>
        </div>
      )}
    </Card>
  );
}
