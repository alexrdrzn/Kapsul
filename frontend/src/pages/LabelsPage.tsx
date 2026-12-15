import { useQuery } from "@tanstack/react-query";
import { ExternalLink, Printer } from "lucide-react";
import { useMemo, useState } from "react";
import { useSearchParams } from "react-router";
import { api } from "../api/client";
import { Card, Field, Input, PageHeader, Select } from "../components/ui";

const STORAGE_KEY = "kapsul.labelTemplate";

export function LabelsPage() {
  const [params] = useSearchParams();
  const lots = params.get("lots") ?? "";
  const locations = params.get("locations") ?? "";
  const parts = params.get("parts") ?? "";
  const [template, setTemplate] = useState(() => localStorage.getItem(STORAGE_KEY) ?? "a4-3x8");
  const [skip, setSkip] = useState(0);
  const [copies, setCopies] = useState(1);
  const templates = useQuery({
    queryKey: ["label-templates"],
    queryFn: async () => (await api.GET("/api/labels/templates")).data!,
  });
  const current = templates.data?.find((t) => t.key === template);
  const count = [lots, locations, parts].join(",").split(",").filter(Boolean).length * copies;

  const url = useMemo(() => {
    const q = new URLSearchParams({ template, skip: String(skip), copies: String(copies) });
    if (lots) q.set("lots", lots);
    if (locations) q.set("locations", locations);
    if (parts) q.set("parts", parts);
    return `/api/labels.pdf?${q}`;
  }, [template, skip, copies, lots, locations, parts]);

  return (
    <>
      <PageHeader title="Etiquetas" subtitle={`${count} etiqueta${count === 1 ? "" : "s"} con código QR`} />
      <div className="grid gap-5 lg:grid-cols-[20rem_1fr]">
        <Card className="h-fit space-y-4">
          <Field label="Formato">
            <Select
              value={template}
              onChange={(e) => {
                setTemplate(e.target.value);
                localStorage.setItem(STORAGE_KEY, e.target.value);
              }}
            >
              <optgroup label="Hojas A4 (impresora normal)">
                {templates.data?.filter((t) => t.per_page).map((t) => (
                  <option key={t.key} value={t.key}>
                    {t.name}
                  </option>
                ))}
              </optgroup>
              <optgroup label="Impresora de etiquetas Brother QL">
                {templates.data?.filter((t) => !t.per_page).map((t) => (
                  <option key={t.key} value={t.key}>
                    {t.name}
                  </option>
                ))}
              </optgroup>
            </Select>
          </Field>
          {current?.per_page && (
            <Field label="Etiquetas ya usadas en la hoja" hint="Para aprovechar hojas empezadas">
              <Input type="number" min={0} max={current.per_page - 1} value={skip} onChange={(e) => setSkip(Number(e.target.value))} />
            </Field>
          )}
          <Field label="Copias de cada una">
            <Input type="number" min={1} max={50} value={copies} onChange={(e) => setCopies(Number(e.target.value))} />
          </Field>
          <p className="text-xs text-muted">
            Imprime al <strong>100 %</strong> (sin «ajustar a la página») para que coincidan las medidas.
          </p>
          <a href={url} target="_blank" rel="noreferrer" className="block">
            <span className="inline-flex w-full items-center justify-center gap-2 rounded-lg bg-primary px-4 py-2.5 text-sm font-semibold text-white hover:bg-primary-hover">
              <Printer size={18} /> Abrir PDF para imprimir <ExternalLink size={14} />
            </span>
          </a>
        </Card>
        <Card className="p-0">
          {count > 0 ? (
            <iframe key={url} src={url} title="Vista previa de etiquetas" className="h-[70vh] w-full rounded-xl bg-white" />
          ) : (
            <p className="p-6 text-sm text-muted">Elige lotes o ubicaciones para imprimir sus etiquetas.</p>
          )}
        </Card>
      </div>
    </>
  );
}
