import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useToast } from "../components/Toast";
import { MOVEMENT_LABEL } from "../lib/format";
import { api, errorMessage, type Schemas } from "./client";

const STALE = 60_000;

export const useFamilies = () =>
  useQuery({ queryKey: ["families"], staleTime: STALE, queryFn: async () => (await api.GET("/api/families")).data! });

export const useCategories = () =>
  useQuery({ queryKey: ["categories"], staleTime: STALE, queryFn: async () => (await api.GET("/api/categories")).data! });

export const usePackages = () =>
  useQuery({ queryKey: ["packages"], staleTime: STALE, queryFn: async () => (await api.GET("/api/packages")).data! });

export const useSuppliers = () =>
  useQuery({ queryKey: ["suppliers"], staleTime: STALE, queryFn: async () => (await api.GET("/api/suppliers")).data! });

export const useManufacturers = () =>
  useQuery({ queryKey: ["manufacturers"], staleTime: STALE, queryFn: async () => (await api.GET("/api/manufacturers")).data! });

export const useLocations = () =>
  useQuery({ queryKey: ["locations"], queryFn: async () => (await api.GET("/api/locations")).data! });

export const usePart = (id: number) =>
  useQuery({
    queryKey: ["part", id],
    queryFn: async () => (await api.GET("/api/parts/{part_id}", { params: { path: { part_id: id } } })).data!,
    enabled: Number.isInteger(id) && id > 0,
  });

/** Categorías en orden de árbol con su profundidad (para selects con sangría). */
export function categoryTree(categories: Schemas["CategoryOut"][]) {
  const byParent = new Map<number | null, Schemas["CategoryOut"][]>();
  for (const c of categories) {
    const list = byParent.get(c.parent_id) ?? [];
    list.push(c);
    byParent.set(c.parent_id, list);
  }
  const out: { category: Schemas["CategoryOut"]; depth: number }[] = [];
  const walk = (parent: number | null, depth: number) => {
    for (const c of byParent.get(parent) ?? []) {
      out.push({ category: c, depth });
      walk(c.id, depth + 1);
    }
  };
  walk(null, 0);
  return out;
}

type Op = Schemas["OperationOut"];

/**
 * Ejecuta una operación de stock, refresca los datos y muestra un aviso con «Deshacer».
 */
export function useStockOperation(describe?: (op: Op) => string) {
  const qc = useQueryClient();
  const toast = useToast();

  const refresh = () => {
    for (const key of ["part", "parts", "lot", "location", "locations", "dashboard", "movements", "project", "projects"]) {
      qc.invalidateQueries({ queryKey: [key] });
    }
  };

  const undo = async (batch_id: string) => {
    try {
      await api.POST("/api/stock/undo", { body: { batch_id } });
      toast({ kind: "ok", message: "Operación deshecha" });
    } catch (e) {
      toast({ kind: "error", message: errorMessage(e) });
    }
    refresh();
  };

  return useMutation({
    mutationFn: async (run: () => Promise<{ data?: Op }>) => (await run()).data!,
    onSuccess: (op) => {
      refresh();
      if (!op.batch_id || op.movements.length === 0) {
        toast({ kind: "ok", message: "Sin cambios" });
        return;
      }
      const m = op.movements[0];
      const total = op.movements.reduce((acc, x) => acc + Number(x.delta), 0);
      const amount = m.kind === "transfer" ? "" : ` ${total > 0 ? "+" : "−"}${Math.abs(total).toLocaleString("es-MX")}`;
      toast({
        kind: "ok",
        message: describe ? describe(op) : `${MOVEMENT_LABEL[m.kind]}${amount} · ${m.part_value || m.part_name}`,
        action: { label: "Deshacer", run: () => undo(op.batch_id!) },
      });
    },
    onError: (e) => toast({ kind: "error", message: errorMessage(e) }),
  });
}
