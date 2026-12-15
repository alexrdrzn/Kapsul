import { useQuery, useQueryClient } from "@tanstack/react-query";
import clsx from "clsx";
import { ChevronRight, Grid3x3, MapPin, Pencil, Plus, Printer, Trash2 } from "lucide-react";
import { useState, type FormEvent } from "react";
import { Link, useNavigate, useParams } from "react-router";
import { api, errorMessage, type Schemas } from "../api/client";
import { useLocations } from "../api/hooks";
import { useAuth } from "../auth/AuthProvider";
import { CategoryTile } from "../components/badges";
import { ExpiryBadge, partTitle } from "../components/parts";
import { LocationSelect } from "../components/selects";
import { useToast } from "../components/Toast";
import { Button, Card, EmptyState, ErrorMessage, Field, Input, Modal, PageHeader, Select, Spinner, Textarea } from "../components/ui";
import { LOCATION_KIND_LABEL, qtyUnit } from "../lib/format";

type Loc = Schemas["LocationOut"];

/** Lista en árbol de todas las ubicaciones. */
export function LocationsPage() {
  const { data = [], isLoading } = useLocations();
  const { can } = useAuth();
  const [creating, setCreating] = useState(false);

  const byParent = new Map<number | null, Loc[]>();
  for (const l of data) {
    const list = byParent.get(l.parent_id) ?? [];
    list.push(l);
    byParent.set(l.parent_id, list);
  }
  const sortLocs = (a: Loc, b: Loc) => a.code.localeCompare(b.code, "es", { numeric: true });

  const renderTree = (parent: number | null, depth: number): React.ReactNode =>
    (byParent.get(parent) ?? []).sort(sortLocs).map((l) => {
      // Las cuadrículas grandes (cajones) no se despliegan aquí: se ven en el mapa.
      const isGrid = !!l.layout?.cols;
      return (
        <div key={l.id}>
          <Link
            to={`/ubicaciones/${l.id}`}
            className="flex items-center gap-2 rounded-lg px-3 py-2 hover:bg-surface-2"
            style={{ paddingLeft: `${0.75 + depth * 1.25}rem` }}
          >
            {isGrid ? <Grid3x3 size={16} className="text-muted" /> : <MapPin size={16} className="text-muted" />}
            <span className="font-medium">{l.name}</span>
            <span className="font-mono text-xs text-muted">{l.code}</span>
            <span className="ml-auto text-xs text-muted">
              {l.lot_count > 0 && `${l.lot_count} lote${l.lot_count === 1 ? "" : "s"}`}
              {isGrid && ` · ${l.child_count} cajones`}
            </span>
            <ChevronRight size={16} className="text-muted" />
          </Link>
          {!isGrid && renderTree(l.id, depth + 1)}
        </div>
      );
    });

  return (
    <>
      <PageHeader
        title="Ubicaciones"
        subtitle="Dónde está cada cosa: taller, organizadores, cajones y bandejas."
        actions={
          can("location.edit") && (
            <Button onClick={() => setCreating(true)}>
              <Plus size={18} /> Nueva ubicación
            </Button>
          )
        }
      />
      {isLoading ? (
        <Spinner />
      ) : data.length === 0 ? (
        <EmptyState icon={<MapPin size={32} />} title="Aún no hay ubicaciones">
          Empieza por tu organizador (p. ej. «ORG-64») y luego crea su cuadrícula de cajones.
        </EmptyState>
      ) : (
        <Card className="p-2">{renderTree(null, 0)}</Card>
      )}
      {creating && <LocationDialog onClose={() => setCreating(false)} />}
    </>
  );
}

/** Detalle de una ubicación, con mapa si tiene cuadrícula. */
export function LocationPage() {
  const id = Number(useParams().id);
  const { can } = useAuth();
  const navigate = useNavigate();
  const toast = useToast();
  const qc = useQueryClient();
  const [dialog, setDialog] = useState<"edit" | "child" | "grid" | null>(null);
  const { data: loc, isLoading } = useQuery({
    queryKey: ["location", id],
    queryFn: async () => (await api.GET("/api/locations/{location_id}", { params: { path: { location_id: id } } })).data!,
  });

  if (isLoading) return <Spinner />;
  if (!loc) return <EmptyState title="Ubicación no encontrada" />;
  const cols = Number(loc.layout?.cols ?? 0);
  const rows = Number(loc.layout?.rows ?? 0);
  const gridChildren = loc.children.filter((c) => c.layout && c.layout.x !== undefined);

  const remove = async () => {
    if (!confirm(`¿Borrar la ubicación ${loc.name}?`)) return;
    try {
      await api.DELETE("/api/locations/{location_id}", { params: { path: { location_id: id } } });
      qc.invalidateQueries({ queryKey: ["locations"] });
      navigate(loc.parent_id ? `/ubicaciones/${loc.parent_id}` : "/ubicaciones");
    } catch (e) {
      toast({ kind: "error", message: errorMessage(e) });
    }
  };

  const labelIds = [loc.id, ...loc.children.map((c) => c.id)].join(",");

  return (
    <>
      <nav className="mb-2 flex flex-wrap items-center gap-1 text-sm text-muted" aria-label="Ruta">
        <Link to="/ubicaciones" className="hover:underline">
          Ubicaciones
        </Link>
        {loc.ancestors.map((a) => (
          <span key={a.id} className="flex items-center gap-1">
            <ChevronRight size={14} />
            <Link to={`/ubicaciones/${a.id}`} className="hover:underline">
              {a.name}
            </Link>
          </span>
        ))}
      </nav>
      <PageHeader
        title={loc.name}
        subtitle={`${LOCATION_KIND_LABEL[loc.kind]} · código ${loc.code}`}
        actions={
          <div className="flex flex-wrap gap-2">
            <Link to={`/etiquetas?locations=${labelIds}`}>
              <Button variant="secondary">
                <Printer size={16} /> Etiquetas
              </Button>
            </Link>
            {can("location.edit") && (
              <>
                <Button variant="secondary" onClick={() => setDialog("child")}>
                  <Plus size={16} /> Dentro
                </Button>
                {loc.children.length === 0 && (
                  <Button variant="secondary" onClick={() => setDialog("grid")}>
                    <Grid3x3 size={16} /> Cuadrícula
                  </Button>
                )}
                <Button variant="ghost" onClick={() => setDialog("edit")} title="Editar">
                  <Pencil size={16} />
                </Button>
                <Button variant="ghost" onClick={remove} title="Borrar">
                  <Trash2 size={16} />
                </Button>
              </>
            )}
          </div>
        }
      />
      {loc.notes && <p className="mb-4 text-sm whitespace-pre-wrap">{loc.notes}</p>}

      {cols > 0 && rows > 0 && gridChildren.length > 0 && (
        <section className="mb-6">
          <h2 className="mb-2 font-semibold">Mapa</h2>
          <div className="overflow-x-auto">
            <div
              className="grid min-w-fit gap-1.5"
              style={{ gridTemplateColumns: `repeat(${cols}, minmax(4.5rem, 1fr))`, gridTemplateRows: `repeat(${rows}, auto)` }}
            >
              {gridChildren.map((c) => {
                const l = c.layout as { x: number; y: number; w?: number; h?: number };
                const full = c.lot_count > 0 || c.child_count > 0;
                return (
                  <Link
                    key={c.id}
                    to={`/ubicaciones/${c.id}`}
                    style={{ gridColumn: `${l.x + 1} / span ${l.w ?? 1}`, gridRow: `${l.y + 1} / span ${l.h ?? 1}` }}
                    className={clsx(
                      "flex min-h-16 flex-col justify-between rounded-lg border p-2 text-left hover:border-copper",
                      full ? "border-border bg-surface-2" : "border-dashed border-border bg-transparent",
                    )}
                    title={c.path}
                  >
                    <span className="font-mono text-sm font-bold">{c.name}</span>
                    <span className="text-[11px] text-muted">{full ? `▣ ${c.lot_count}` : "vacío"}</span>
                  </Link>
                );
              })}
            </div>
          </div>
        </section>
      )}

      {loc.children.length > 0 && !(cols > 0 && gridChildren.length === loc.children.length) && (
        <section className="mb-6">
          <h2 className="mb-2 font-semibold">Dentro de esta ubicación</h2>
          <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
            {loc.children.map((c) => (
              <Link key={c.id} to={`/ubicaciones/${c.id}`}>
                <Card className="p-3 hover:border-copper">
                  <p className="font-semibold">{c.name}</p>
                  <p className="text-xs text-muted">
                    <span className="font-mono">{c.code}</span> · {c.lot_count} lotes
                  </p>
                </Card>
              </Link>
            ))}
          </div>
        </section>
      )}

      <section>
        <h2 className="mb-2 font-semibold">Piezas aquí</h2>
        {loc.lots.length === 0 ? (
          <p className="text-sm text-muted">No hay lotes guardados directamente aquí.</p>
        ) : (
          <Card className="divide-y divide-border p-0">
            {loc.lots.map((lot) => (
              <Link key={lot.id} to={`/lotes/${lot.id}`} className="flex items-center gap-3 px-4 py-3 hover:bg-surface-2">
                <CategoryTile letter={lot.part.category.ref_prefix} color={lot.part.category.color} size="sm" />
                <div className="min-w-0 flex-1">
                  <p className="truncate font-semibold">{partTitle(lot.part)}</p>
                  <p className="truncate text-xs text-muted">
                    {lot.part.value && `${lot.part.name} · `}
                    <span className="font-mono">{lot.code}</span>
                  </p>
                </div>
                <ExpiryBadge date={lot.expires_on} />
                <span className="font-semibold">{qtyUnit(lot.quantity, lot.part.unit)}</span>
              </Link>
            ))}
          </Card>
        )}
      </section>

      {dialog === "edit" && <LocationDialog location={loc} onClose={() => setDialog(null)} />}
      {dialog === "child" && <LocationDialog parentId={loc.id} onClose={() => setDialog(null)} />}
      {dialog === "grid" && <GridDialog location={loc} onClose={() => setDialog(null)} />}
    </>
  );
}

function LocationDialog({ location, parentId, onClose }: { location?: Loc; parentId?: number; onClose: () => void }) {
  const qc = useQueryClient();
  const navigate = useNavigate();
  const [form, setForm] = useState({
    name: location?.name ?? "",
    code: location?.code ?? "",
    kind: location?.kind ?? ("cabinet" as Schemas["LocationKind"]),
    parent_id: location ? location.parent_id : (parentId ?? null),
    notes: location?.notes ?? "",
  });
  const [error, setError] = useState("");

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    try {
      const body = { ...form, layout: location?.layout ?? {} };
      const saved = location
        ? (await api.PATCH("/api/locations/{location_id}", { params: { path: { location_id: location.id } }, body })).data!
        : (await api.POST("/api/locations", { body })).data!;
      qc.invalidateQueries({ queryKey: ["locations"] });
      qc.invalidateQueries({ queryKey: ["location"] });
      onClose();
      if (!location) navigate(`/ubicaciones/${saved.id}`);
    } catch (err) {
      setError(errorMessage(err));
    }
  };

  return (
    <Modal open title={location ? "Editar ubicación" : "Nueva ubicación"} onClose={onClose}>
      <form onSubmit={submit} className="space-y-4">
        <Field label="Nombre *">
          <Input value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} required autoFocus />
        </Field>
        <div className="grid grid-cols-2 gap-3">
          <Field label="Código" hint="Va impreso en la etiqueta. Vacío = automático">
            <Input value={form.code} onChange={(e) => setForm({ ...form, code: e.target.value.toUpperCase() })} className="font-mono" placeholder="ORG" />
          </Field>
          <Field label="Tipo">
            <Select value={form.kind} onChange={(e) => setForm({ ...form, kind: e.target.value as Schemas["LocationKind"] })}>
              {Object.entries(LOCATION_KIND_LABEL).map(([k, v]) => (
                <option key={k} value={k}>
                  {v}
                </option>
              ))}
            </Select>
          </Field>
        </div>
        <Field label="Dentro de" hint="Mover una ubicación mueve todo lo que contiene">
          <LocationSelect value={form.parent_id} onChange={(id) => setForm({ ...form, parent_id: id })} emptyLabel="— Nivel principal —" />
        </Field>
        <Field label="Notas">
          <Textarea value={form.notes} onChange={(e) => setForm({ ...form, notes: e.target.value })} />
        </Field>
        <ErrorMessage>{error}</ErrorMessage>
        <Button type="submit" className="w-full">
          Guardar
        </Button>
      </form>
    </Modal>
  );
}

function GridDialog({ location, onClose }: { location: Loc; onClose: () => void }) {
  const qc = useQueryClient();
  const [form, setForm] = useState({ cols: 8, rows: 8, kind: "drawer" as Schemas["LocationKind"], naming: "letter-number" });
  const [error, setError] = useState("");
  const example =
    form.naming === "letter-number" ? `${location.code}-A1 … ${location.code}-${String.fromCharCode(64 + Math.min(form.rows, 26))}${form.cols}` : `${location.code}-01 …`;

  return (
    <Modal open title="Crear cuadrícula" onClose={onClose}>
      <form
        className="space-y-4"
        onSubmit={async (e) => {
          e.preventDefault();
          try {
            await api.POST("/api/locations/{location_id}/grid", { params: { path: { location_id: location.id } }, body: form });
            qc.invalidateQueries({ queryKey: ["locations"] });
            qc.invalidateQueries({ queryKey: ["location", location.id] });
            onClose();
          } catch (err) {
            setError(errorMessage(err));
          }
        }}
      >
        <p className="text-sm text-muted">
          Crea un cajón o bandeja por cada posición, por ejemplo los cajones de un organizador o una base Gridfinity.
        </p>
        <div className="grid grid-cols-2 gap-3">
          <Field label="Columnas">
            <Input type="number" min={1} max={30} value={form.cols} onChange={(e) => setForm({ ...form, cols: Number(e.target.value) })} />
          </Field>
          <Field label="Filas">
            <Input type="number" min={1} max={30} value={form.rows} onChange={(e) => setForm({ ...form, rows: Number(e.target.value) })} />
          </Field>
        </div>
        <div className="grid grid-cols-2 gap-3">
          <Field label="Cada posición es">
            <Select value={form.kind} onChange={(e) => setForm({ ...form, kind: e.target.value as Schemas["LocationKind"] })}>
              <option value="drawer">Cajón</option>
              <option value="bin">Bandeja</option>
              <option value="compartment">Compartimiento</option>
            </Select>
          </Field>
          <Field label="Nombres">
            <Select value={form.naming} onChange={(e) => setForm({ ...form, naming: e.target.value })}>
              <option value="letter-number">A1, A2, B1… (fila letra)</option>
              <option value="number">01, 02, 03…</option>
            </Select>
          </Field>
        </div>
        <p className="text-sm">
          Se crearán <strong>{form.cols * form.rows}</strong> ubicaciones: <span className="font-mono">{example}</span>
        </p>
        <ErrorMessage>{error}</ErrorMessage>
        <Button type="submit" className="w-full">
          Crear
        </Button>
      </form>
    </Modal>
  );
}
