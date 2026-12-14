import { useQuery } from "@tanstack/react-query";
import { api } from "../api/client";
import { CategoryTile } from "../components/badges";
import { Card, PageHeader } from "../components/ui";

/** Fase 0: muestra la clasificación (familias y categorías). El listado de piezas llega en la fase 1. */
export function InventoryPage() {
  const families = useQuery({ queryKey: ["families"], queryFn: async () => (await api.GET("/api/families")).data! });
  const categories = useQuery({ queryKey: ["categories"], queryFn: async () => (await api.GET("/api/categories")).data! });

  return (
    <>
      <PageHeader title="Inventario" subtitle="Clasificación por familias. Cada bandeja lleva el color de su familia y la letra de su categoría." />
      <div className="grid gap-4 md:grid-cols-2">
        {families.data?.map((fam) => {
          // Orden de árbol: cada categoría seguida de sus subcategorías.
          const famCats = categories.data?.filter((c) => c.family_id === fam.id) ?? [];
          const cats = famCats
            .filter((c) => c.parent_id === null)
            .flatMap((parent) => [parent, ...famCats.filter((c) => c.parent_id === parent.id)]);
          return (
            <Card key={fam.id}>
              <div className="mb-3 flex items-center gap-3">
                <span className="h-5 w-5 rounded border border-black/40" style={{ backgroundColor: fam.color }} />
                <h2 className="font-semibold">{fam.name}</h2>
                <span className="ml-auto text-xs text-muted">{fam.filament}</span>
              </div>
              <ul className="space-y-2">
                {cats.map((c) => (
                  <li key={c.id} className={c.parent_id ? "ml-8 flex items-center gap-3" : "flex items-center gap-3"}>
                    <CategoryTile letter={c.ref_prefix} color={fam.color} size="sm" title={fam.name} />
                    <span className="text-sm">{c.name}</span>
                    {c.default_symbol && <code className="ml-auto font-mono text-xs text-muted">{c.default_symbol}</code>}
                  </li>
                ))}
              </ul>
            </Card>
          );
        })}
      </div>
    </>
  );
}
