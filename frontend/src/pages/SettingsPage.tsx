import { useQuery } from "@tanstack/react-query";
import { api } from "../api/client";
import { CategoryTile, MountingBadge, StockStatus } from "../components/badges";
import { Card, PageHeader } from "../components/ui";

/** Por ahora: vista previa del sistema visual (útil para validar la paleta). */
export function SettingsPage() {
  const families = useQuery({ queryKey: ["families"], queryFn: async () => (await api.GET("/api/families")).data! });
  return (
    <>
      <PageHeader title="Ajustes" subtitle="Vista previa del sistema visual" />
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
    </>
  );
}
