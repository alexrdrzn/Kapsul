import { useQuery } from "@tanstack/react-query";
import { Boxes, MapPin, PackagePlus, ScanLine } from "lucide-react";
import { Link } from "react-router";
import { api } from "../api/client";
import { useAuth } from "../auth/AuthProvider";
import { CategoryTile, StockStatus } from "../components/badges";
import { ExpiryBadge, partTitle } from "../components/parts";
import { MovementList } from "../components/stock/MovementList";
import { Card, PageHeader, Spinner } from "../components/ui";
import { money, qtyUnit } from "../lib/format";

const ACTIONS = [
  { to: "/escanear", icon: ScanLine, title: "Escanear", text: "QR de un lote o ubicación" },
  { to: "/inventario", icon: Boxes, title: "Inventario", text: "Busca y consulta piezas" },
  { to: "/ingreso", icon: PackagePlus, title: "Nuevo ingreso", text: "Da de alta una compra" },
  { to: "/ubicaciones", icon: MapPin, title: "Ubicaciones", text: "Organizadores y cajones" },
];

export function HomePage() {
  const { user } = useAuth();
  const { data, isLoading } = useQuery({ queryKey: ["dashboard"], queryFn: async () => (await api.GET("/api/dashboard")).data! });

  return (
    <>
      <PageHeader title={`Hola, ${user?.display_name}`} subtitle="Resumen de tu taller" />
      <div className="mb-6 grid grid-cols-2 gap-3 lg:grid-cols-4">
        {ACTIONS.map(({ to, icon: Icon, title, text }) => (
          <Link key={to} to={to} className="group">
            <Card className="h-full p-4 transition-colors group-hover:border-copper">
              <Icon className="mb-2 text-copper" size={24} />
              <p className="font-semibold">{title}</p>
              <p className="text-xs text-muted">{text}</p>
            </Card>
          </Link>
        ))}
      </div>

      {isLoading || !data ? (
        <Spinner />
      ) : (
        <>
          <div className="mb-6 grid grid-cols-2 gap-3 lg:grid-cols-4">
            <Stat label="Piezas en catálogo" value={data.part_count.toLocaleString("es-MX")} />
            <Stat label="Lotes con stock" value={data.lot_count.toLocaleString("es-MX")} />
            <Stat label="Ubicaciones" value={data.location_count.toLocaleString("es-MX")} />
            <Stat
              label="Valor del inventario"
              value={Object.entries(data.value_by_currency).map(([c, v]) => money(v, c)).join(" · ") || "—"}
            />
          </div>

          <div className="grid gap-5 lg:grid-cols-2">
            <Card className="p-0">
              <h2 className="border-b border-border px-4 py-3 font-semibold">Stock bajo (piezas con aviso)</h2>
              {data.low_stock.length === 0 ? (
                <p className="p-4 text-sm text-muted">Todo en orden.</p>
              ) : (
                <ul className="divide-y divide-border">
                  {data.low_stock.map((p) => (
                    <li key={p.id}>
                      <Link to={`/piezas/${p.id}`} className="flex items-center gap-3 px-4 py-2.5 hover:bg-surface-2">
                        <CategoryTile letter={p.category.ref_prefix} color={p.category.color} size="sm" />
                        <span className="min-w-0 flex-1 truncate">{partTitle(p)}</span>
                        <StockStatus level={p.stock_status as "ok" | "low" | "out"} showLabel={false} />
                        <span className="text-sm font-semibold">
                          {qtyUnit(p.stock, p.unit)} / {qtyUnit(p.min_stock, p.unit)}
                        </span>
                      </Link>
                    </li>
                  ))}
                </ul>
              )}
            </Card>

            <Card className="p-0">
              <h2 className="border-b border-border px-4 py-3 font-semibold">Caducan pronto (60 días)</h2>
              {data.expiring.length === 0 ? (
                <p className="p-4 text-sm text-muted">Nada por caducar.</p>
              ) : (
                <ul className="divide-y divide-border">
                  {data.expiring.map((l) => (
                    <li key={l.id}>
                      <Link to={`/lotes/${l.id}`} className="flex items-center gap-3 px-4 py-2.5 hover:bg-surface-2">
                        <CategoryTile letter={l.part.category.ref_prefix} color={l.part.category.color} size="sm" />
                        <span className="min-w-0 flex-1 truncate">{partTitle(l.part)}</span>
                        <ExpiryBadge date={l.expires_on} />
                      </Link>
                    </li>
                  ))}
                </ul>
              )}
            </Card>

            <Card className="p-0 lg:col-span-2">
              <h2 className="border-b border-border px-4 py-3 font-semibold">Últimos movimientos</h2>
              <MovementList movements={data.recent} showPart />
            </Card>
          </div>
        </>
      )}
    </>
  );
}

function Stat({ label, value }: { label: string; value: string }) {
  return (
    <Card className="p-4">
      <p className="text-xs text-muted">{label}</p>
      <p className="mt-1 text-xl font-bold">{value}</p>
    </Card>
  );
}
