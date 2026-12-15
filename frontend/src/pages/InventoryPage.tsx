import { useInfiniteQuery } from "@tanstack/react-query";
import { PackagePlus, Plus, Search, SearchX } from "lucide-react";
import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router";
import { api } from "../api/client";
import { useFamilies } from "../api/hooks";
import { useAuth } from "../auth/AuthProvider";
import { PartCard } from "../components/parts";
import { CategorySelect, LocationSelect } from "../components/selects";
import { Button, EmptyState, Input, PageHeader, Select, Spinner } from "../components/ui";

const PAGE = 48;

export function InventoryPage() {
  const { can } = useAuth();
  const [params, setParams] = useSearchParams();
  const [text, setText] = useState(params.get("q") ?? "");
  const families = useFamilies();

  const get = (k: string) => params.get(k) || undefined;
  const num = (k: string) => (params.get(k) ? Number(params.get(k)) : undefined);
  const setParam = (k: string, v: string | number | null | undefined) => {
    const next = new URLSearchParams(params);
    if (v === null || v === undefined || v === "") next.delete(k);
    else next.set(k, String(v));
    setParams(next, { replace: true });
  };

  // Búsqueda con pequeña espera mientras se escribe.
  useEffect(() => {
    const t = setTimeout(() => {
      if ((params.get("q") ?? "") !== text) setParam("q", text);
    }, 250);
    return () => clearTimeout(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [text]);

  const filters = {
    q: get("q"),
    category_id: num("category"),
    family_id: num("family"),
    mounting: get("mounting") as "smd" | "tht" | "other" | undefined,
    stock: get("stock") as "in" | "low" | "out" | undefined,
    location_id: num("location"),
  };

  const query = useInfiniteQuery({
    queryKey: ["parts", filters],
    initialPageParam: 0,
    queryFn: async ({ pageParam }) =>
      (await api.GET("/api/parts", { params: { query: { ...filters, limit: PAGE, offset: pageParam } } })).data!,
    getNextPageParam: (last, pages) => {
      const loaded = pages.reduce((n, p) => n + p.items.length, 0);
      return loaded < last.total ? loaded : undefined;
    },
  });

  const items = query.data?.pages.flatMap((p) => p.items) ?? [];
  const total = query.data?.pages[0]?.total ?? 0;
  const anyFilter = Object.values(filters).some((v) => v !== undefined);

  return (
    <>
      <PageHeader
        title="Inventario"
        subtitle={query.isSuccess ? `${total} pieza${total === 1 ? "" : "s"}` : undefined}
        actions={
          <div className="flex gap-2">
            {can("stock.intake") && (
              <Link to="/ingreso">
                <Button variant="secondary">
                  <PackagePlus size={18} /> Ingreso
                </Button>
              </Link>
            )}
            {can("catalog.edit") && (
              <Link to="/piezas/nueva">
                <Button>
                  <Plus size={18} /> Nueva pieza
                </Button>
              </Link>
            )}
          </div>
        }
      />

      <div className="relative mb-3">
        <Search className="pointer-events-none absolute top-1/2 left-3 -translate-y-1/2 text-muted" size={18} />
        <Input
          type="search"
          value={text}
          onChange={(e) => setText(e.target.value)}
          placeholder='Buscar: "10k 0805", "100nF", "LM358", MPN, fabricante…'
          className="pl-10 text-base"
          autoFocus
          aria-label="Buscar piezas"
        />
      </div>

      <div className="mb-5 grid grid-cols-2 gap-2 md:grid-cols-5">
        <Select value={filters.family_id ?? ""} onChange={(e) => setParam("family", e.target.value)} aria-label="Familia">
          <option value="">Todas las familias</option>
          {families.data?.map((f) => (
            <option key={f.id} value={f.id}>
              {f.name}
            </option>
          ))}
        </Select>
        <CategorySelect
          value={filters.category_id ?? null}
          onChange={(id) => setParam("category", id)}
          emptyLabel="Todas las categorías"
          aria-label="Categoría"
        />
        <Select value={filters.mounting ?? ""} onChange={(e) => setParam("mounting", e.target.value)} aria-label="Montaje">
          <option value="">SMD y THT</option>
          <option value="smd">Solo SMD</option>
          <option value="tht">Solo THT</option>
          <option value="other">Otros</option>
        </Select>
        <Select value={filters.stock ?? ""} onChange={(e) => setParam("stock", e.target.value)} aria-label="Stock">
          <option value="">Cualquier stock</option>
          <option value="in">✓ Con stock</option>
          <option value="low">! Stock bajo</option>
          <option value="out">✕ Agotadas</option>
        </Select>
        <LocationSelect
          value={filters.location_id ?? null}
          onChange={(id) => setParam("location", id)}
          emptyLabel="Todas las ubicaciones"
          aria-label="Ubicación"
          className="col-span-2 md:col-span-1"
        />
      </div>

      {query.isLoading ? (
        <Spinner />
      ) : items.length === 0 ? (
        <EmptyState icon={<SearchX size={32} />} title={anyFilter ? "No hay piezas con esos filtros" : "Aún no hay piezas"}>
          {anyFilter ? (
            <button className="underline" onClick={() => (setText(""), setParams({}, { replace: true }))}>
              Quitar filtros
            </button>
          ) : (
            can("catalog.edit") && <Link to="/piezas/nueva" className="underline">Agrega la primera pieza</Link>
          )}
        </EmptyState>
      ) : (
        <>
          <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
            {items.map((p) => (
              <PartCard key={p.id} part={p} />
            ))}
          </div>
          {query.hasNextPage && (
            <div className="mt-6 flex justify-center">
              <Button variant="secondary" onClick={() => query.fetchNextPage()} disabled={query.isFetchingNextPage}>
                Cargar más
              </Button>
            </div>
          )}
        </>
      )}
    </>
  );
}
