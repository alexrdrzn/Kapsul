import { useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, ChevronDown, Plus, Trash2 } from "lucide-react";
import { useEffect, useMemo, useState, type FormEvent } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router";
import { api, ApiError, errorMessage, type Schemas } from "../api/client";
import { useCategories, useFamilies, useManufacturers, usePackages, usePart, useSuppliers } from "../api/hooks";
import { CategoryTile } from "../components/badges";
import { partTitle } from "../components/parts";
import { CategorySelect, PackageSelect } from "../components/selects";
import { KicadPicker } from "../components/kicad/KicadPicker";
import { Button, Card, ErrorMessage, Field, Input, PageHeader, Select, Spinner, Textarea } from "../components/ui";
import { LIFECYCLE_LABEL } from "../lib/format";

type PartIn = Schemas["PartIn"];
type ParamSpec = { key: string; label: string; type: string; unit?: string; options?: string[] };

const EMPTY: PartIn = {
  name: "",
  description: "",
  category_id: 0,
  manufacturer: "",
  mpn: "",
  package_id: null,
  symbol_override: "",
  footprint_override: "",
  params: {},
  lifecycle: "unknown",
  unit: "pcs",
  min_stock: "0",
  alert_enabled: false,
  msl: null,
  esd_sensitive: false,
  rohs: null,
  notes: "",
  tags: [],
  supplier_links: [],
};

/** Convierte una pieza guardada al formulario (los parámetros vuelven a texto). */
function fromPart(p: Schemas["PartDetail"]): PartIn {
  return {
    name: p.name,
    description: p.description,
    category_id: p.category_id,
    manufacturer: p.manufacturer,
    mpn: p.mpn,
    package_id: p.package_id,
    symbol_override: p.symbol_override,
    footprint_override: p.footprint_override,
    params: Object.fromEntries(
      Object.entries(p.params as Record<string, { display: string }>).map(([k, v]) => [k, v.display.replace(/\s/g, "")]),
    ),
    lifecycle: p.lifecycle,
    unit: p.unit,
    min_stock: String(Number(p.min_stock)),
    alert_enabled: p.alert_enabled,
    msl: p.msl,
    esd_sensitive: p.esd_sensitive,
    rohs: p.rohs,
    notes: p.notes,
    tags: p.tags,
    supplier_links: p.supplier_links.map((l) => ({ supplier_id: l.supplier_id, sku: l.sku, url: l.url })),
  };
}

export function PartFormPage() {
  const params = useParams();
  const [search] = useSearchParams();
  const editId = params.id ? Number(params.id) : null;
  const cloneId = search.get("clonar") ? Number(search.get("clonar")) : null;
  const sourceId = editId ?? cloneId;
  const source = usePart(sourceId ?? 0);
  const loading = sourceId !== null && source.isLoading;

  if (loading) return <Spinner />;
  const initial = source.data && sourceId ? fromPart(source.data) : EMPTY;
  return <PartForm key={sourceId ?? "new"} initial={initial} editId={editId} cloned={!!cloneId} />;
}

function PartForm({ initial, editId, cloned }: { initial: PartIn; editId: number | null; cloned: boolean }) {
  const navigate = useNavigate();
  const qc = useQueryClient();
  const [search] = useSearchParams();
  const categories = useCategories();
  const packages = usePackages();
  const manufacturers = useManufacturers();
  const suppliers = useSuppliers();
  const [form, setForm] = useState<PartIn>(initial);
  const [nameTouched, setNameTouched] = useState(!!editId || cloned);
  const [advanced, setAdvanced] = useState(false);
  const [error, setError] = useState("");
  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);
  const [duplicates, setDuplicates] = useState<Schemas["DuplicateCandidate"][]>([]);

  const set = <K extends keyof PartIn>(key: K, value: PartIn[K]) => setForm((f) => ({ ...f, [key]: value }));
  const category = categories.data?.find((c) => c.id === form.category_id);
  // Filtros de footprint del símbolo efectivo, para sugerir primero los compatibles.
  const effectiveSymbol = form.symbol_override || category?.default_symbol || "";
  const symbolInfo = useQuery({
    queryKey: ["kicad-symbol", effectiveSymbol],
    enabled: advanced && !!effectiveSymbol,
    retry: false,
    queryFn: async () => (await api.GET("/api/kicad/symbol", { params: { query: { id: effectiveSymbol } } })).data!,
  });
  const template = (category?.param_template ?? []) as ParamSpec[];
  const families = useFamilies();
  const familyColor = families.data?.find((f) => f.id === category?.family_id)?.color ?? "#888888";
  const pkg = packages.data?.find((p) => p.id === form.package_id);

  // Nombre sugerido mientras no lo edites: "Resistencias 10k 0805" → más útil al buscar.
  const suggestedName = useMemo(() => {
    if (!category) return "";
    const first = template[0] ? form.params?.[template[0].key] : "";
    return [category.name.replace(/es$|s$/, ""), first, pkg?.name].filter(Boolean).join(" ");
  }, [category, template, form.params, pkg]);
  useEffect(() => {
    if (!nameTouched) setForm((f) => ({ ...f, name: suggestedName }));
  }, [suggestedName, nameTouched]);

  // Revisión de duplicados con una pequeña espera.
  useEffect(() => {
    if (!form.category_id || (!form.name && !form.mpn)) return setDuplicates([]);
    const t = setTimeout(async () => {
      try {
        const r = await api.POST("/api/parts/check-duplicates", {
          body: form,
          params: { query: editId ? { exclude_id: editId } : {} },
        });
        setDuplicates(r.data ?? []);
      } catch {
        setDuplicates([]);
      }
    }, 500);
    return () => clearTimeout(t);
  }, [form, editId]);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError("");
    setFieldErrors({});
    try {
      const body = { ...form, min_stock: String(form.min_stock || "0").replace(",", ".") };
      const saved = editId
        ? (await api.PUT("/api/parts/{part_id}", { params: { path: { part_id: editId } }, body })).data!
        : (await api.POST("/api/parts", { body })).data!;
      qc.invalidateQueries({ queryKey: ["parts"] });
      qc.invalidateQueries({ queryKey: ["part", saved.id] });
      qc.invalidateQueries({ queryKey: ["manufacturers"] });
      if (search.get("despues") === "ingreso") navigate(`/ingreso?pieza=${saved.id}`, { replace: true });
      else navigate(`/piezas/${saved.id}`, { replace: true });
    } catch (err) {
      setError(errorMessage(err));
      if (err instanceof ApiError) setFieldErrors(err.fields);
    } finally {
      setBusy(false);
    }
  };

  const links = form.supplier_links ?? [];

  return (
    <>
      <PageHeader
        title={editId ? "Editar pieza" : cloned ? "Nueva pieza (copia)" : "Nueva pieza"}
        subtitle="Solo la categoría y el nombre son obligatorios; lo demás puedes completarlo después."
      />
      <form onSubmit={submit} className="space-y-5">
        <Card className="space-y-4">
          <div className="grid gap-4 sm:grid-cols-2">
            <Field label="Categoría *">
              <div className="flex items-center gap-2">
                {category && <CategoryTile letter={category.ref_prefix} color={familyColor} />}
                <CategorySelect
                  value={form.category_id || null}
                  onChange={(id) => set("category_id", id ?? 0)}
                  emptyLabel="— Elige una categoría —"
                  required
                  autoFocus={!editId}
                />
              </div>
            </Field>
            <Field label="Encapsulado" hint={pkg ? `Montaje ${pkg.mounting.toUpperCase()}` : undefined}>
              <PackageSelect value={form.package_id ?? null} onChange={(id) => set("package_id", id)} />
            </Field>
          </div>

          {template.length > 0 && (
            <div className="grid gap-4 rounded-lg border border-border bg-bg/40 p-4 sm:grid-cols-2 lg:grid-cols-3">
              {template.map((p) => (
                <ParamField
                  key={p.key}
                  spec={p}
                  value={String(form.params?.[p.key] ?? "")}
                  error={fieldErrors[p.key]}
                  onChange={(v) => set("params", { ...form.params, [p.key]: v })}
                />
              ))}
            </div>
          )}

          <Field label="Nombre *" hint={!nameTouched ? "Se sugiere a partir de la categoría y el valor" : undefined}>
            <Input
              value={form.name}
              onChange={(e) => (setNameTouched(true), set("name", e.target.value))}
              required
              maxLength={200}
            />
          </Field>

          <div className="grid gap-4 sm:grid-cols-2">
            <Field label="Número de parte (MPN)">
              <Input value={form.mpn ?? ""} onChange={(e) => set("mpn", e.target.value)} className="font-mono" />
            </Field>
            <Field label="Fabricante" hint="Escribe uno nuevo o elige de la lista">
              <Input value={form.manufacturer ?? ""} onChange={(e) => set("manufacturer", e.target.value)} list="manufacturers" />
              <datalist id="manufacturers">
                {manufacturers.data?.map((m) => <option key={m.id} value={m.name} />)}
              </datalist>
            </Field>
          </div>
          <Field label="Descripción">
            <Input value={form.description ?? ""} onChange={(e) => set("description", e.target.value)} />
          </Field>
        </Card>

        {duplicates.length > 0 && (
          <div role="alert" className="rounded-xl border-2 border-warn bg-warn/10 p-4">
            <p className="mb-2 flex items-center gap-2 font-semibold">
              <AlertTriangle size={18} /> ¿Ya la tienes? Encontré piezas parecidas:
            </p>
            <ul className="space-y-1 text-sm">
              {duplicates.map((d) => (
                <li key={d.part.id}>
                  <Link to={`/piezas/${d.part.id}`} target="_blank" className="font-semibold underline">
                    {partTitle(d.part)} {d.part.value && `· ${d.part.name}`}
                  </Link>{" "}
                  <span className="text-muted">— {d.reason}</span>
                </li>
              ))}
            </ul>
          </div>
        )}

        <Card className="space-y-4">
          <h2 className="font-semibold">Stock</h2>
          <div className="grid gap-4 sm:grid-cols-3">
            <Field label="Unidad">
              <Select value={form.unit} onChange={(e) => set("unit", e.target.value as PartIn["unit"])}>
                <option value="pcs">Piezas</option>
                <option value="m">Metros (cable)</option>
                <option value="g">Gramos (estaño)</option>
                <option value="ml">Mililitros (flux)</option>
              </Select>
            </Field>
            <Field label="Stock mínimo">
              <Input inputMode="decimal" value={String(form.min_stock ?? "")} onChange={(e) => set("min_stock", e.target.value)} />
            </Field>
            <label className="flex items-center gap-2 self-end pb-2.5 text-sm">
              <input type="checkbox" checked={form.alert_enabled} onChange={(e) => set("alert_enabled", e.target.checked)} className="h-4 w-4" />
              Avisarme cuando baje del mínimo
            </label>
          </div>
        </Card>

        <Card className="space-y-4">
          <button type="button" className="flex w-full items-center justify-between font-semibold" onClick={() => setAdvanced((v) => !v)} aria-expanded={advanced}>
            Más detalles: KiCad, proveedores, notas
            <ChevronDown size={18} className={advanced ? "rotate-180" : ""} />
          </button>
          {advanced && (
            <>
              <div className="grid gap-4 sm:grid-cols-2">
                <Field label="Símbolo KiCad (opcional)" hint={`Por defecto: ${category?.default_symbol || "—"}`}>
                  <KicadPicker kind="symbol" value={form.symbol_override ?? ""} onChange={(v) => set("symbol_override", v)} placeholder={category?.default_symbol} />
                </Field>
                <Field
                  label="Footprint KiCad (opcional)"
                  hint={`Por defecto: ${(pkg && (pkg.footprints[category?.ref_prefix ?? ""] ?? pkg.footprints["*"])) || "—"}`}
                >
                  <KicadPicker
                    kind="footprint"
                    value={form.footprint_override ?? ""}
                    onChange={(v) => set("footprint_override", v)}
                    filters={symbolInfo.data?.fp_filters}
                  />
                </Field>
              </div>
              <div className="grid gap-4 sm:grid-cols-4">
                <Field label="Ciclo de vida">
                  <Select value={form.lifecycle} onChange={(e) => set("lifecycle", e.target.value as PartIn["lifecycle"])}>
                    {Object.entries(LIFECYCLE_LABEL).map(([k, v]) => (
                      <option key={k} value={k}>
                        {v}
                      </option>
                    ))}
                  </Select>
                </Field>
                <Field label="MSL (humedad)">
                  <Select value={form.msl ?? ""} onChange={(e) => set("msl", e.target.value ? Number(e.target.value) : null)}>
                    <option value="">—</option>
                    {[1, 2, 3, 4, 5, 6].map((n) => (
                      <option key={n} value={n}>
                        {n}
                      </option>
                    ))}
                  </Select>
                </Field>
                <label className="flex items-center gap-2 self-end pb-2.5 text-sm">
                  <input type="checkbox" checked={form.esd_sensitive} onChange={(e) => set("esd_sensitive", e.target.checked)} className="h-4 w-4" />
                  Sensible a ESD
                </label>
                <label className="flex items-center gap-2 self-end pb-2.5 text-sm">
                  <input type="checkbox" checked={form.rohs === true} onChange={(e) => set("rohs", e.target.checked ? true : null)} className="h-4 w-4" />
                  RoHS
                </label>
              </div>
              <Field label="Etiquetas" hint="Separadas por coma, p. ej.: básico, audio">
                <Input
                  value={(form.tags ?? []).join(", ")}
                  onChange={(e) => set("tags", e.target.value.split(",").map((t) => t.trimStart()))}
                />
              </Field>
              <div>
                <p className="mb-2 text-sm font-medium">Enlaces de proveedor</p>
                <div className="space-y-2">
                  {links.map((l, i) => (
                    <div key={i} className="grid grid-cols-[1fr_1fr_auto] gap-2 sm:grid-cols-[10rem_10rem_1fr_auto]">
                      <Select
                        value={l.supplier_id}
                        onChange={(e) => set("supplier_links", links.map((x, j) => (j === i ? { ...x, supplier_id: Number(e.target.value) } : x)))}
                      >
                        {suppliers.data?.map((s) => (
                          <option key={s.id} value={s.id}>
                            {s.name}
                          </option>
                        ))}
                      </Select>
                      <Input
                        placeholder="SKU / código"
                        value={l.sku ?? ""}
                        onChange={(e) => set("supplier_links", links.map((x, j) => (j === i ? { ...x, sku: e.target.value } : x)))}
                      />
                      <Input
                        placeholder="https://…"
                        value={l.url ?? ""}
                        onChange={(e) => set("supplier_links", links.map((x, j) => (j === i ? { ...x, url: e.target.value } : x)))}
                        className="col-span-2 sm:col-span-1"
                      />
                      <Button type="button" variant="ghost" onClick={() => set("supplier_links", links.filter((_, j) => j !== i))} title="Quitar">
                        <Trash2 size={16} />
                      </Button>
                    </div>
                  ))}
                  <Button
                    type="button"
                    variant="secondary"
                    onClick={() => set("supplier_links", [...links, { supplier_id: suppliers.data?.[0]?.id ?? 0, sku: "", url: "" }])}
                  >
                    <Plus size={16} /> Agregar enlace
                  </Button>
                </div>
              </div>
              <Field label="Notas">
                <Textarea value={form.notes ?? ""} onChange={(e) => set("notes", e.target.value)} />
              </Field>
            </>
          )}
        </Card>

        <ErrorMessage>{error}</ErrorMessage>
        <div className="flex gap-2">
          <Button type="submit" disabled={busy}>
            {busy ? "Guardando…" : editId ? "Guardar cambios" : "Crear pieza"}
          </Button>
          <Button type="button" variant="secondary" onClick={() => navigate(-1)}>
            Cancelar
          </Button>
        </div>
      </form>
    </>
  );
}

function ParamField({ spec, value, error, onChange }: { spec: ParamSpec; value: string; error?: string; onChange: (v: string) => void }) {
  const hint = spec.type === "quantity" && spec.unit ? `En ${spec.unit}. Acepta 10k, 4k7, 100n, 2,2u` : undefined;
  return (
    <Field label={spec.label} hint={hint} error={error}>
      {spec.type === "choice" ? (
        <>
          <Input value={value} onChange={(e) => onChange(e.target.value)} list={`opt-${spec.key}`} />
          <datalist id={`opt-${spec.key}`}>{spec.options?.map((o) => <option key={o} value={o} />)}</datalist>
        </>
      ) : (
        <Input
          value={value}
          onChange={(e) => onChange(e.target.value)}
          inputMode={spec.type === "int" ? "numeric" : undefined}
          aria-invalid={!!error}
          className={error ? "border-danger font-mono" : "font-mono"}
          placeholder={spec.unit}
        />
      )}
    </Field>
  );
}
