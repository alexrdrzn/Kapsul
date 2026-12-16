import { useQueryClient } from "@tanstack/react-query";
import { Pencil, Plus, Trash2 } from "lucide-react";
import { useState, type FormEvent, type ReactNode } from "react";
import { api, errorMessage, type Schemas } from "../api/client";
import { categoryTree, useCategories, useFamilies, usePackages, useSuppliers } from "../api/hooks";
import { useAuth } from "../auth/AuthProvider";
import { CategoryTile, MountingBadge, StockStatus } from "../components/badges";
import { CategorySelect } from "../components/selects";
import { useToast } from "../components/Toast";
import { KicadPicker } from "../components/kicad/KicadPicker";
import { HttpLibraryCard, LibraryCard } from "../components/kicad/KicadSettings";
import { Button, Card, ErrorMessage, Field, Input, Modal, PageHeader, Select, Tabs } from "../components/ui";

type Tab = "categories" | "packages" | "families" | "suppliers" | "kicad" | "visual";
type ParamSpec = { key: string; label: string; type: string; unit?: string; options?: string[] };

export function SettingsPage() {
  const [tab, setTab] = useState<Tab>("categories");
  return (
    <>
      <PageHeader title="Ajustes" subtitle="Catálogo, KiCad y sistema visual" />
      <Tabs<Tab>
        value={tab}
        onChange={setTab}
        tabs={[
          { key: "categories", label: "Categorías" },
          { key: "packages", label: "Encapsulados" },
          { key: "families", label: "Familias y colores" },
          { key: "suppliers", label: "Proveedores" },
          { key: "kicad", label: "KiCad" },
          { key: "visual", label: "Vista previa" },
        ]}
      />
      {tab === "categories" && <CategoriesTab />}
      {tab === "packages" && <PackagesTab />}
      {tab === "families" && <FamiliesTab />}
      {tab === "suppliers" && <SuppliersTab />}
      {tab === "kicad" && (
        <div className="space-y-4">
          <LibraryCard />
          <HttpLibraryCard />
        </div>
      )}
      {tab === "visual" && <VisualTab />}
    </>
  );
}

/** Ejecuta una llamada de guardado/borrado y refresca la lista. */
function useSave(key: string) {
  const qc = useQueryClient();
  const toast = useToast();
  return async (fn: () => Promise<unknown>, ok = "Guardado") => {
    try {
      await fn();
      toast({ kind: "ok", message: ok });
      qc.invalidateQueries({ queryKey: [key] });
      return true;
    } catch (e) {
      toast({ kind: "error", message: errorMessage(e) });
      return false;
    }
  };
}

function ListHeader({ onAdd, children }: { onAdd?: () => void; children: ReactNode }) {
  return (
    <div className="mb-3 flex items-center justify-between gap-2">
      <p className="text-sm text-muted">{children}</p>
      {onAdd && (
        <Button onClick={onAdd}>
          <Plus size={16} /> Agregar
        </Button>
      )}
    </div>
  );
}

// --- Categorías ---------------------------------------------------------------------

function CategoriesTab() {
  const { data = [] } = useCategories();
  const families = useFamilies();
  const { can } = useAuth();
  const save = useSave("categories");
  const [editing, setEditing] = useState<Schemas["CategoryOut"] | "new" | null>(null);
  const color = (id: number) => families.data?.find((f) => f.id === id)?.color ?? "#888";

  return (
    <>
      <ListHeader onAdd={can("catalog.edit") ? () => setEditing("new") : undefined}>
        Cada categoría define su letra (prefijo KiCad), el símbolo por defecto y los campos de parámetros.
      </ListHeader>
      <Card className="divide-y divide-border p-0">
        {categoryTree(data).map(({ category: c, depth }) => (
          <div key={c.id} className="flex items-center gap-3 px-4 py-2.5" style={{ paddingLeft: `${1 + depth * 1.5}rem` }}>
            <CategoryTile letter={c.ref_prefix} color={color(c.family_id)} size="sm" />
            <span className="font-medium">{c.name}</span>
            <span className="hidden text-xs text-muted sm:inline">{(c.param_template as ParamSpec[]).map((p) => p.label).join(", ")}</span>
            <code className="ml-auto hidden font-mono text-xs text-muted md:inline">{c.default_symbol}</code>
            {can("catalog.edit") && (
              <>
                <Button variant="ghost" onClick={() => setEditing(c)} title="Editar">
                  <Pencil size={15} />
                </Button>
                <Button
                  variant="ghost"
                  title="Borrar"
                  onClick={() =>
                    confirm(`¿Borrar la categoría ${c.name}?`) &&
                    save(() => api.DELETE("/api/categories/{category_id}", { params: { path: { category_id: c.id } } }), "Categoría borrada")
                  }
                >
                  <Trash2 size={15} />
                </Button>
              </>
            )}
          </div>
        ))}
      </Card>
      {editing && <CategoryDialog category={editing === "new" ? null : editing} onClose={() => setEditing(null)} />}
    </>
  );
}

function slug(text: string) {
  return text
    .normalize("NFD")
    .replace(/[̀-ͯ]/g, "")
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "_")
    .replace(/^_|_$/g, "")
    .slice(0, 40);
}

function CategoryDialog({ category, onClose }: { category: Schemas["CategoryOut"] | null; onClose: () => void }) {
  const families = useFamilies();
  const save = useSave("categories");
  const [error, setError] = useState("");
  const [form, setForm] = useState({
    name: category?.name ?? "",
    family_id: category?.family_id ?? families.data?.[0]?.id ?? 0,
    parent_id: category?.parent_id ?? null,
    ref_prefix: category?.ref_prefix ?? "",
    icon: category?.icon ?? "",
    default_symbol: category?.default_symbol ?? "",
    sort_order: category?.sort_order ?? 0,
    param_template: (category?.param_template ?? []) as ParamSpec[],
  });
  const params = form.param_template;
  const setParam = (i: number, patch: Partial<ParamSpec>) =>
    setForm({ ...form, param_template: params.map((p, j) => (j === i ? { ...p, ...patch } : p)) });

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    const body = {
      ...form,
      param_template: params.map((p) => ({ ...p, key: p.key || slug(p.label), unit: p.unit ?? "", options: p.options ?? [] })),
    };
    const ok = await save(() =>
      category
        ? api.PATCH("/api/categories/{category_id}", { params: { path: { category_id: category.id } }, body })
        : api.POST("/api/categories", { body }),
    );
    if (ok) onClose();
    else setError("Revisa los datos");
  };

  return (
    <Modal open wide title={category ? "Editar categoría" : "Nueva categoría"} onClose={onClose}>
      <form onSubmit={submit} className="space-y-4">
        <div className="grid gap-3 sm:grid-cols-2">
          <Field label="Nombre *">
            <Input value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} required autoFocus />
          </Field>
          <Field label="Familia (color)">
            <Select value={form.family_id} onChange={(e) => setForm({ ...form, family_id: Number(e.target.value) })}>
              {families.data?.map((f) => (
                <option key={f.id} value={f.id}>
                  {f.name}
                </option>
              ))}
            </Select>
          </Field>
          <Field label="Dentro de">
            <CategorySelect value={form.parent_id} onChange={(id) => setForm({ ...form, parent_id: id })} emptyLabel="— Nivel principal —" />
          </Field>
          <Field label="Letra (prefijo KiCad)" hint="R, C, U, SW…">
            <Input value={form.ref_prefix} maxLength={8} onChange={(e) => setForm({ ...form, ref_prefix: e.target.value.toUpperCase() })} className="font-mono" />
          </Field>
          <Field label="Símbolo KiCad por defecto" hint="Biblioteca:Símbolo, p. ej. Device:R">
            <KicadPicker kind="symbol" value={form.default_symbol} onChange={(v) => setForm({ ...form, default_symbol: v })} />
          </Field>
          <Field label="Orden">
            <Input type="number" value={form.sort_order} onChange={(e) => setForm({ ...form, sort_order: Number(e.target.value) })} />
          </Field>
        </div>
        <div>
          <p className="mb-2 text-sm font-medium">Parámetros</p>
          <div className="space-y-2">
            {params.map((p, i) => (
              <div key={i} className="grid grid-cols-2 gap-2 rounded-lg border border-border p-2 sm:grid-cols-[1fr_7rem_5rem_1fr_auto]">
                <Input placeholder="Nombre (p. ej. Voltaje)" value={p.label} onChange={(e) => setParam(i, { label: e.target.value })} required />
                <Select value={p.type} onChange={(e) => setParam(i, { type: e.target.value })}>
                  <option value="quantity">Número con unidad</option>
                  <option value="int">Entero</option>
                  <option value="text">Texto</option>
                  <option value="choice">Opciones</option>
                </Select>
                <Input placeholder="Unidad" value={p.unit ?? ""} onChange={(e) => setParam(i, { unit: e.target.value })} disabled={p.type !== "quantity"} />
                <Input
                  placeholder="Opciones: a, b, c"
                  value={(p.options ?? []).join(", ")}
                  onChange={(e) => setParam(i, { options: e.target.value.split(",").map((x) => x.trim()).filter(Boolean) })}
                  disabled={p.type !== "choice"}
                />
                <Button type="button" variant="ghost" onClick={() => setForm({ ...form, param_template: params.filter((_, j) => j !== i) })} title="Quitar">
                  <Trash2 size={15} />
                </Button>
              </div>
            ))}
            <Button type="button" variant="secondary" onClick={() => setForm({ ...form, param_template: [...params, { key: "", label: "", type: "quantity", unit: "" }] })}>
              <Plus size={16} /> Agregar parámetro
            </Button>
          </div>
          <p className="mt-2 text-xs text-muted">El primer parámetro es el «valor» que se muestra en tarjetas y etiquetas.</p>
        </div>
        <ErrorMessage>{error}</ErrorMessage>
        <Button type="submit" className="w-full">
          Guardar
        </Button>
      </form>
    </Modal>
  );
}

// --- Encapsulados ------------------------------------------------------------------------

function PackagesTab() {
  const { data = [] } = usePackages();
  const { can } = useAuth();
  const save = useSave("packages");
  const [editing, setEditing] = useState<Schemas["PackageOut"] | "new" | null>(null);
  return (
    <>
      <ListHeader onAdd={can("catalog.edit") ? () => setEditing("new") : undefined}>
        El encapsulado define el footprint de KiCad según la letra de la categoría («*» = cualquiera).
      </ListHeader>
      <Card className="divide-y divide-border p-0">
        {data.map((p) => (
          <div key={p.id} className="flex flex-wrap items-center gap-3 px-4 py-2.5">
            <MountingBadge mounting={p.mounting} />
            <span className="w-28 font-semibold">{p.name}</span>
            <span className="min-w-0 flex-1 truncate font-mono text-xs text-muted">
              {Object.entries(p.footprints)
                .map(([k, v]) => `${k}: ${v}`)
                .join(" · ")}
            </span>
            {can("catalog.edit") && (
              <>
                <Button variant="ghost" onClick={() => setEditing(p)} title="Editar">
                  <Pencil size={15} />
                </Button>
                <Button
                  variant="ghost"
                  title="Borrar"
                  onClick={() =>
                    confirm(`¿Borrar ${p.name}?`) &&
                    save(() => api.DELETE("/api/packages/{package_id}", { params: { path: { package_id: p.id } } }), "Encapsulado borrado")
                  }
                >
                  <Trash2 size={15} />
                </Button>
              </>
            )}
          </div>
        ))}
      </Card>
      {editing && <PackageDialog pkg={editing === "new" ? null : editing} onClose={() => setEditing(null)} />}
    </>
  );
}

function PackageDialog({ pkg, onClose }: { pkg: Schemas["PackageOut"] | null; onClose: () => void }) {
  const save = useSave("packages");
  const [form, setForm] = useState({
    name: pkg?.name ?? "",
    mounting: pkg?.mounting ?? ("smd" as Schemas["Mounting"]),
    pin_count: pkg?.pin_count ?? null,
    description: pkg?.description ?? "",
  });
  const [footprints, setFootprints] = useState<[string, string][]>(Object.entries(pkg?.footprints ?? { "*": "" }));

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    const body = { ...form, footprints: Object.fromEntries(footprints.filter(([k, v]) => k && v)) };
    const ok = await save(() =>
      pkg ? api.PATCH("/api/packages/{package_id}", { params: { path: { package_id: pkg.id } }, body }) : api.POST("/api/packages", { body }),
    );
    if (ok) onClose();
  };

  return (
    <Modal open wide title={pkg ? "Editar encapsulado" : "Nuevo encapsulado"} onClose={onClose}>
      <form onSubmit={submit} className="space-y-4">
        <div className="grid gap-3 sm:grid-cols-3">
          <Field label="Nombre *">
            <Input value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} required autoFocus />
          </Field>
          <Field label="Montaje">
            <Select value={form.mounting} onChange={(e) => setForm({ ...form, mounting: e.target.value as Schemas["Mounting"] })}>
              <option value="smd">SMD</option>
              <option value="tht">THT</option>
              <option value="other">Otro</option>
            </Select>
          </Field>
          <Field label="Pines">
            <Input
              type="number"
              value={form.pin_count ?? ""}
              onChange={(e) => setForm({ ...form, pin_count: e.target.value ? Number(e.target.value) : null })}
            />
          </Field>
        </div>
        <div>
          <p className="mb-2 text-sm font-medium">Footprints de KiCad</p>
          <div className="space-y-2">
            {footprints.map(([k, v], i) => (
              <div key={i} className="grid grid-cols-[4.5rem_1fr_auto] gap-2">
                <Input
                  value={k}
                  placeholder="*"
                  aria-label="Prefijo de referencia (* = cualquiera)"
                  className="font-mono"
                  onChange={(e) => setFootprints(footprints.map((x, j) => (j === i ? [e.target.value.toUpperCase().replace("**", "*"), x[1]] : x)))}
                />
                <KicadPicker
                  kind="footprint"
                  value={v}
                  placeholder="Package_SO:SOIC-8_3.9x4.9mm_P1.27mm"
                  onChange={(val) => setFootprints(footprints.map((x, j) => (j === i ? [x[0], val] : x)))}
                />
                <Button type="button" variant="ghost" onClick={() => setFootprints(footprints.filter((_, j) => j !== i))}>
                  <Trash2 size={15} />
                </Button>
              </div>
            ))}
            <Button type="button" variant="secondary" onClick={() => setFootprints([...footprints, ["", ""]])}>
              <Plus size={16} /> Agregar footprint
            </Button>
          </div>
        </div>
        <Button type="submit" className="w-full">
          Guardar
        </Button>
      </form>
    </Modal>
  );
}

// --- Familias -------------------------------------------------------------------------------

function FamiliesTab() {
  const { data = [] } = useFamilies();
  const { can } = useAuth();
  const [editing, setEditing] = useState<Schemas["FamilyOut"] | "new" | null>(null);
  return (
    <>
      <ListHeader onAdd={can("catalog.edit") ? () => setEditing("new") : undefined}>
        El color de la familia es el de las bandejas. La paleta por defecto está pensada para deuteranopia.
      </ListHeader>
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
        {data.map((f) => (
          <Card key={f.id} className="flex items-center gap-3 p-4">
            <CategoryTile letter="A" color={f.color} size="lg" />
            <div className="min-w-0 flex-1">
              <p className="font-semibold">{f.name}</p>
              <p className="font-mono text-xs text-muted">{f.color.toUpperCase()}</p>
              <p className="text-xs text-muted">{f.filament}</p>
            </div>
            {can("catalog.edit") && (
              <Button variant="ghost" onClick={() => setEditing(f)} title="Editar">
                <Pencil size={15} />
              </Button>
            )}
          </Card>
        ))}
      </div>
      {editing && <FamilyDialog family={editing === "new" ? null : editing} onClose={() => setEditing(null)} />}
    </>
  );
}

function FamilyDialog({ family, onClose }: { family: Schemas["FamilyOut"] | null; onClose: () => void }) {
  const save = useSave("families");
  const qc = useQueryClient();
  const [form, setForm] = useState({
    name: family?.name ?? "",
    color: family?.color ?? "#888888",
    filament: family?.filament ?? "",
    sort_order: family?.sort_order ?? 0,
  });
  return (
    <Modal open title={family ? "Editar familia" : "Nueva familia"} onClose={onClose}>
      <form
        className="space-y-4"
        onSubmit={async (e) => {
          e.preventDefault();
          const ok = await save(() =>
            family
              ? api.PATCH("/api/families/{family_id}", { params: { path: { family_id: family.id } }, body: form })
              : api.POST("/api/families", { body: form }),
          );
          if (ok) {
            qc.invalidateQueries({ queryKey: ["parts"] });
            onClose();
          }
        }}
      >
        <Field label="Nombre *">
          <Input value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} required autoFocus />
        </Field>
        <Field label="Color">
          <div className="flex items-center gap-3">
            <input type="color" value={form.color} onChange={(e) => setForm({ ...form, color: e.target.value })} className="h-11 w-14 rounded border border-border bg-bg" />
            <Input value={form.color} onChange={(e) => setForm({ ...form, color: e.target.value })} pattern="#[0-9A-Fa-f]{6}" className="font-mono" />
            <CategoryTile letter="R" color={/^#[0-9A-Fa-f]{6}$/.test(form.color) ? form.color : "#888888"} size="lg" />
          </div>
        </Field>
        <Field label="Filamento sugerido">
          <Input value={form.filament} onChange={(e) => setForm({ ...form, filament: e.target.value })} />
        </Field>
        <Field label="Orden">
          <Input type="number" value={form.sort_order} onChange={(e) => setForm({ ...form, sort_order: Number(e.target.value) })} />
        </Field>
        <Button type="submit" className="w-full">
          Guardar
        </Button>
      </form>
    </Modal>
  );
}

// --- Proveedores ---------------------------------------------------------------------------

function SuppliersTab() {
  const { data = [] } = useSuppliers();
  const { can } = useAuth();
  const save = useSave("suppliers");
  const [editing, setEditing] = useState<Schemas["SupplierOut"] | "new" | null>(null);
  const [form, setForm] = useState({ name: "", website: "", sort_order: 0 });
  const open = (s: Schemas["SupplierOut"] | "new") => {
    setEditing(s);
    setForm(s === "new" ? { name: "", website: "", sort_order: data.length } : { name: s.name, website: s.website, sort_order: s.sort_order });
  };
  return (
    <>
      <ListHeader onAdd={can("catalog.edit") ? () => open("new") : undefined}>Proveedores en el orden en que aparecen en los formularios.</ListHeader>
      <Card className="divide-y divide-border p-0">
        {data.map((s) => (
          <div key={s.id} className="flex items-center gap-3 px-4 py-2.5">
            <span className="font-semibold">{s.name}</span>
            <a href={s.website} target="_blank" rel="noreferrer" className="truncate text-xs text-muted hover:underline">
              {s.website}
            </a>
            {can("catalog.edit") && (
              <Button variant="ghost" className="ml-auto" onClick={() => open(s)} title="Editar">
                <Pencil size={15} />
              </Button>
            )}
          </div>
        ))}
      </Card>
      {editing && (
        <Modal open title={editing === "new" ? "Nuevo proveedor" : "Editar proveedor"} onClose={() => setEditing(null)}>
          <form
            className="space-y-4"
            onSubmit={async (e) => {
              e.preventDefault();
              const ok = await save(() =>
                editing === "new"
                  ? api.POST("/api/suppliers", { body: form })
                  : api.PATCH("/api/suppliers/{supplier_id}", { params: { path: { supplier_id: editing.id } }, body: form }),
              );
              if (ok) setEditing(null);
            }}
          >
            <Field label="Nombre *">
              <Input value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} required autoFocus />
            </Field>
            <Field label="Sitio web">
              <Input type="url" value={form.website} onChange={(e) => setForm({ ...form, website: e.target.value })} />
            </Field>
            <Field label="Orden">
              <Input type="number" value={form.sort_order} onChange={(e) => setForm({ ...form, sort_order: Number(e.target.value) })} />
            </Field>
            <Button type="submit" className="w-full">
              Guardar
            </Button>
          </form>
        </Modal>
      )}
    </>
  );
}

// --- Vista previa --------------------------------------------------------------------------

function VisualTab() {
  const families = useFamilies();
  return (
    <div className="grid gap-4 md:grid-cols-2">
      <Card>
        <h2 className="mb-4 font-semibold">Montaje</h2>
        <div className="flex gap-3">
          <MountingBadge mounting="smd" />
          <MountingBadge mounting="tht" />
          <MountingBadge mounting="other" />
        </div>
      </Card>
      <Card>
        <h2 className="mb-4 font-semibold">Estado del stock</h2>
        <div className="flex flex-wrap gap-4">
          <StockStatus level="ok" />
          <StockStatus level="low" />
          <StockStatus level="out" />
        </div>
      </Card>
      <Card className="md:col-span-2">
        <h2 className="mb-4 font-semibold">Familias (bandejas)</h2>
        <div className="flex flex-wrap gap-3">
          {families.data?.map((f, i) => (
            <div key={f.id} className="flex items-center gap-2">
              <CategoryTile letter={["R", "Q", "U", "J", "A", "DS", "·"][i] ?? "·"} color={f.color} size="lg" />
              <span className="text-sm">{f.name}</span>
            </div>
          ))}
        </div>
      </Card>
    </div>
  );
}
