import { useQuery } from "@tanstack/react-query";
import { CheckCircle2, Plus, Printer, Search } from "lucide-react";
import { useState, type FormEvent } from "react";
import { Link, useSearchParams } from "react-router";
import { api, type Schemas } from "../api/client";
import { usePart, useStockOperation } from "../api/hooks";
import { useAuth } from "../auth/AuthProvider";
import { PartCard } from "../components/parts";
import { LocationSelect, SupplierSelect } from "../components/selects";
import { Button, Card, Field, Input, PageHeader, Select, Textarea } from "../components/ui";
import { qtyUnit, SOURCE_LABEL } from "../lib/format";

const today = () => new Date().toLocaleDateString("en-CA"); // YYYY-MM-DD local

export function IntakePage() {
  const [params, setParams] = useSearchParams();
  const partId = params.get("pieza") ? Number(params.get("pieza")) : null;
  const [done, setDone] = useState<Schemas["OperationOut"] | null>(null);

  if (done?.lot) {
    return (
      <>
        <PageHeader title="Ingreso registrado" />
        <Card className="space-y-4 text-center">
          <CheckCircle2 size={40} className="mx-auto text-primary" />
          <p className="text-lg">
            Lote <strong className="font-mono">{done.lot.code}</strong> ·{" "}
            {qtyUnit(done.lot.quantity, done.movements[0]?.unit ?? "pcs")}
            {done.lot.location_path && <> en {done.lot.location_path}</>}
          </p>
          <div className="flex flex-wrap justify-center gap-2">
            <Link to={`/etiquetas?lots=${done.lot.id}`}>
              <Button>
                <Printer size={18} /> Imprimir etiqueta
              </Button>
            </Link>
            <Button variant="secondary" onClick={() => (setDone(null), setParams({}))}>
              <Plus size={18} /> Otro ingreso
            </Button>
            <Link to={`/piezas/${done.movements[0]?.part_id}`}>
              <Button variant="ghost">Ver pieza</Button>
            </Link>
          </div>
        </Card>
      </>
    );
  }

  return (
    <>
      <PageHeader title="Nuevo ingreso" subtitle="Registra una compra: cada ingreso crea un lote con su fecha, precio y ubicación." />
      {partId ? (
        <IntakeForm partId={partId} onChangePart={() => setParams({})} onDone={setDone} />
      ) : (
        <PartPicker onPick={(id) => setParams({ pieza: String(id) })} />
      )}
    </>
  );
}

function PartPicker({ onPick }: { onPick: (id: number) => void }) {
  const { can } = useAuth();
  const [q, setQ] = useState("");
  const results = useQuery({
    queryKey: ["parts", "picker", q],
    enabled: q.trim().length > 0,
    queryFn: async () => (await api.GET("/api/parts", { params: { query: { q, limit: 12 } } })).data!,
  });
  return (
    <Card className="space-y-4">
      <p className="font-semibold">1. ¿Qué pieza compraste?</p>
      <div className="relative">
        <Search className="pointer-events-none absolute top-1/2 left-3 -translate-y-1/2 text-muted" size={18} />
        <Input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Busca por valor, nombre o MPN" className="pl-10" autoFocus />
      </div>
      {results.data && (
        <div className="grid gap-2 sm:grid-cols-2">
          {results.data.items.map((p) => (
            <PartCard key={p.id} part={p} onPick={onPick} />
          ))}
        </div>
      )}
      {can("catalog.edit") && (
        <p className="text-sm text-muted">
          ¿No está en el catálogo?{" "}
          <Link to="/piezas/nueva?despues=ingreso" className="font-semibold text-text underline">
            Crea la pieza
          </Link>{" "}
          y regresas aquí automáticamente.
        </p>
      )}
    </Card>
  );
}

function IntakeForm({
  partId,
  onChangePart,
  onDone,
}: {
  partId: number;
  onChangePart: () => void;
  onDone: (op: Schemas["OperationOut"]) => void;
}) {
  const part = usePart(partId);
  const op = useStockOperation();
  // Sugiere la ubicación del lote más reciente de la pieza.
  const lastLocation = part.data?.lots.find((l) => l.location_id)?.location_id ?? null;
  const [form, setForm] = useState({
    quantity: "",
    location_id: null as number | null,
    supplier_id: null as number | null,
    source: "purchase" as Schemas["LotSource"],
    purchase_date: today(),
    unit_price: "",
    currency: "MXN",
    order_ref: "",
    expires_on: "",
    approximate: false,
    notes: "",
  });
  const [locTouched, setLocTouched] = useState(false);
  const location = locTouched ? form.location_id : (form.location_id ?? lastLocation);
  const set = <K extends keyof typeof form>(k: K, v: (typeof form)[K]) => setForm((f) => ({ ...f, [k]: v }));

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    const result = await op
      .mutateAsync(() =>
        api.POST("/api/stock/intake", {
          body: {
            part_id: partId,
            quantity: form.quantity.replace(",", "."),
            location_id: location,
            supplier_id: form.supplier_id,
            source: form.source,
            purchase_date: form.purchase_date || null,
            unit_price: form.unit_price ? form.unit_price.replace(",", ".") : null,
            currency: form.currency,
            order_ref: form.order_ref,
            expires_on: form.expires_on || null,
            approximate: form.approximate,
            notes: form.notes,
          },
        }),
      )
      .catch(() => null);
    if (result) onDone(result);
  };

  return (
    <form onSubmit={submit} className="space-y-5">
      <Card>
        <div className="mb-3 flex items-center justify-between">
          <p className="font-semibold">1. Pieza</p>
          <Button type="button" variant="ghost" onClick={onChangePart}>
            Cambiar
          </Button>
        </div>
        {part.data && <PartCard part={part.data} />}
      </Card>

      <Card className="space-y-4">
        <p className="font-semibold">2. Datos de la compra</p>
        <div className="grid gap-4 sm:grid-cols-3">
          <Field label="Cantidad *" hint={part.data ? `En ${part.data.unit === "pcs" ? "piezas" : part.data.unit}` : undefined}>
            <Input
              autoFocus
              inputMode="decimal"
              value={form.quantity}
              onChange={(e) => set("quantity", e.target.value)}
              pattern="[0-9]+([.,][0-9]{1,3})?"
              required
              className="text-lg"
            />
          </Field>
          <Field label="Fecha de compra">
            <Input type="date" value={form.purchase_date} onChange={(e) => set("purchase_date", e.target.value)} />
          </Field>
          <Field label="Origen">
            <Select value={form.source} onChange={(e) => set("source", e.target.value as Schemas["LotSource"])}>
              {Object.entries(SOURCE_LABEL).map(([k, v]) => (
                <option key={k} value={k}>
                  {v}
                </option>
              ))}
            </Select>
          </Field>
        </div>
        <Field label="Ubicación" hint={!locTouched && lastLocation ? "Sugerida: donde está el lote más reciente" : undefined}>
          <LocationSelect value={location} onChange={(id) => (setLocTouched(true), set("location_id", id))} />
        </Field>
        <div className="grid gap-4 sm:grid-cols-4">
          <Field label="Proveedor">
            <SupplierSelect value={form.supplier_id} onChange={(id) => set("supplier_id", id)} />
          </Field>
          <Field label="Precio unitario">
            <Input inputMode="decimal" value={form.unit_price} onChange={(e) => set("unit_price", e.target.value)} placeholder="0.00" />
          </Field>
          <Field label="Moneda">
            <Select value={form.currency} onChange={(e) => set("currency", e.target.value)}>
              <option>MXN</option>
              <option>USD</option>
              <option>EUR</option>
            </Select>
          </Field>
          <Field label="No. de pedido">
            <Input value={form.order_ref} onChange={(e) => set("order_ref", e.target.value)} />
          </Field>
        </div>
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="Caducidad" hint="Pasta de soldar, flux, baterías, adhesivos…">
            <Input type="date" value={form.expires_on} onChange={(e) => set("expires_on", e.target.value)} />
          </Field>
          <label className="flex items-center gap-2 self-end pb-2.5 text-sm">
            <input type="checkbox" checked={form.approximate} onChange={(e) => set("approximate", e.target.checked)} className="h-4 w-4" />
            Cantidad aproximada (cinta cortada, carrete)
          </label>
        </div>
        <Field label="Notas">
          <Textarea value={form.notes} onChange={(e) => set("notes", e.target.value)} />
        </Field>
      </Card>

      <Button type="submit" disabled={op.isPending} className="w-full sm:w-auto">
        Registrar ingreso
      </Button>
    </form>
  );
}
