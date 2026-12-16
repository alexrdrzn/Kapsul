import { useQuery } from "@tanstack/react-query";
import { Box, Copy, TriangleAlert } from "lucide-react";
import { lazy, Suspense, useState } from "react";
import { api } from "../../api/client";
import { Card, Spinner } from "../ui";
import { useToast } from "../Toast";

const Model3D = lazy(() => import("./Model3D"));

const enc = encodeURIComponent;
export const symbolSvgUrl = (id: string, unit = 1) => `/api/kicad/symbol.svg?id=${enc(id)}&unit=${unit}`;
export const footprintSvgUrl = (id: string, dims = false) => `/api/kicad/footprint.svg?id=${enc(id)}${dims ? "&dims=true" : ""}`;

/** Aviso cuando el nombre no existe en las bibliotecas (ícono + texto, no solo color). */
function NotFound({ what }: { what: string }) {
  return (
    <p role="alert" className="flex items-start gap-2 rounded-lg border border-warn/60 bg-warn/10 px-3 py-2 text-sm">
      <TriangleAlert size={16} className="mt-0.5 shrink-0" aria-hidden />
      <span>
        {what} no está en las bibliotecas de KiCad sincronizadas. Revisa el nombre o, si es de una biblioteca propia,
        ignora este aviso.
      </span>
    </p>
  );
}

function CopyName({ value }: { value: string }) {
  const toast = useToast();
  return (
    <button
      className="flex max-w-full items-center gap-2 text-left font-mono text-sm break-all hover:underline"
      onClick={() => navigator.clipboard?.writeText(value).then(() => toast({ kind: "ok", message: "Copiado" }))}
      title="Copiar"
    >
      {value} <Copy size={13} className="shrink-0 text-muted" aria-hidden />
    </button>
  );
}

export function SymbolPreview({ id, found, custom }: { id: string; found: boolean | null | undefined; custom?: boolean }) {
  const [unit, setUnit] = useState(1);
  const info = useQuery({
    queryKey: ["kicad-symbol", id],
    enabled: !!id && found === true,
    queryFn: async () => (await api.GET("/api/kicad/symbol", { params: { query: { id } } })).data!,
  });
  const units = info.data?.units ?? 1;
  return (
    <Card>
      <div className="mb-3 flex items-baseline justify-between gap-2">
        <h3 className="font-semibold">Símbolo</h3>
        {custom && <span className="text-xs text-muted">personalizado</span>}
      </div>
      {!id ? (
        <p className="text-sm text-muted">Sin definir. La categoría no tiene símbolo por defecto.</p>
      ) : (
        <div className="space-y-3">
          <CopyName value={id} />
          {found === false && <NotFound what="El símbolo" />}
          {found && (
            <>
              <img
                src={symbolSvgUrl(id, unit)}
                alt={`Símbolo ${id}, unidad ${unit}`}
                className="h-64 w-full rounded-lg bg-bg object-contain p-2"
              />
              {units > 1 && (
                <div className="flex flex-wrap items-center gap-1" role="group" aria-label="Unidad del símbolo">
                  <span className="mr-1 text-xs text-muted">Unidad</span>
                  {Array.from({ length: units }, (_, i) => i + 1).map((u) => (
                    <button
                      key={u}
                      onClick={() => setUnit(u)}
                      aria-pressed={u === unit}
                      className={
                        u === unit
                          ? "rounded-md border-2 border-copper px-2.5 py-0.5 text-sm font-bold"
                          : "rounded-md border border-border px-2.5 py-0.5 text-sm text-muted hover:text-text"
                      }
                    >
                      {String.fromCharCode(64 + u)}
                    </button>
                  ))}
                </div>
              )}
              {info.data?.description && <p className="text-xs text-muted">{info.data.description}</p>}
            </>
          )}
          {found == null && <p className="text-xs text-muted">Sincroniza las bibliotecas de KiCad en Ajustes para ver el dibujo.</p>}
        </div>
      )}
    </Card>
  );
}

const useFootprint = (id: string, found: boolean | null | undefined) =>
  useQuery({
    queryKey: ["kicad-footprint", id],
    enabled: !!id && found === true,
    queryFn: async () => (await api.GET("/api/kicad/footprint", { params: { query: { id } } })).data!,
  });

const mm = (v: number) => `${v.toLocaleString("es-MX", { maximumFractionDigits: 3 })}`;

export function FootprintPreview({ id, found, custom }: { id: string; found: boolean | null | undefined; custom?: boolean }) {
  const fp = useFootprint(id, found).data;
  const d = fp?.dimensions;
  return (
    <Card>
      <div className="mb-3 flex items-baseline justify-between gap-2">
        <h3 className="font-semibold">Footprint</h3>
        {custom && <span className="text-xs text-muted">personalizado</span>}
      </div>
      {!id ? (
        <p className="text-sm text-muted">Sin definir. Elige un encapsulado o escribe el footprint en «Editar».</p>
      ) : (
        <div className="space-y-3">
          <CopyName value={id} />
          {found === false && <NotFound what="El footprint" />}
          {found && (
            <>
              <img
                src={footprintSvgUrl(id, true)}
                alt={`Footprint ${id} con cotas en milímetros`}
                className="h-64 w-full rounded-lg bg-bg object-contain p-2"
              />
              {fp && (
                <dl className="grid grid-cols-2 gap-x-4 gap-y-1 text-xs">
                  <dt className="text-muted">Pads</dt>
                  <dd>
                    {fp.pad_count} · {fp.mounting === "smd" ? "SMD" : fp.mounting === "tht" ? "THT" : "—"}
                  </dd>
                  {d?.pitch != null && (
                    <>
                      <dt className="text-muted">Paso (pad 1 → vecino)</dt>
                      <dd>{mm(d.pitch)} mm</dd>
                    </>
                  )}
                  {d?.rows != null && (
                    <>
                      <dt className="text-muted">Entre filas</dt>
                      <dd>{mm(d.rows)} mm</dd>
                    </>
                  )}
                  {d?.body && (
                    <>
                      <dt className="text-muted">Cuerpo</dt>
                      <dd>
                        {mm(d.body[0])} × {mm(d.body[1])} mm
                      </dd>
                    </>
                  )}
                  {d?.courtyard && (
                    <>
                      <dt className="text-muted">Patio (espacio en la placa)</dt>
                      <dd>
                        {mm(d.courtyard[0])} × {mm(d.courtyard[1])} mm
                      </dd>
                    </>
                  )}
                </dl>
              )}
              <FootprintLegend dims />
            </>
          )}
          {found == null && <p className="text-xs text-muted">Sincroniza las bibliotecas de KiCad en Ajustes para ver el dibujo.</p>}
        </div>
      )}
    </Card>
  );
}

export function ModelPreview({ id, found }: { id: string; found: boolean | null | undefined }) {
  const query = useFootprint(id, found);
  const fp = query.data;
  return (
    <Card>
      <h3 className="mb-3 flex items-center gap-2 font-semibold">
        <Box size={17} aria-hidden /> Modelo 3D
      </h3>
      {!id || found === false ? (
        <p className="text-sm text-muted">Sin footprint válido, no hay modelo que mostrar.</p>
      ) : found == null ? (
        <p className="text-xs text-muted">Sincroniza las bibliotecas de KiCad en Ajustes para ver el modelo.</p>
      ) : !fp ? (
        <Spinner />
      ) : fp.model_url ? (
        <div className="space-y-3">
          <Suspense fallback={<Spinner label="Cargando visor 3D…" />}>
            <Model3D url={fp.model_url} transform={fp.model_transform} />
          </Suspense>
          <p className="text-xs text-muted">Modelo STEP de las bibliotecas oficiales de KiCad, sobre una placa de 1,6 mm.</p>
        </div>
      ) : (
        <p className="text-sm text-muted">Este footprint no tiene modelo 3D en KiCad.</p>
      )}
    </Card>
  );
}

/** Leyenda: cada capa se distingue por forma de trazo además de color. */
export function FootprintLegend({ dims = false }: { dims?: boolean }) {
  const item = (svg: React.ReactNode, label: string) => (
    <span className="flex items-center gap-1.5">
      <svg width="22" height="10" aria-hidden>
        {svg}
      </svg>
      {label}
    </span>
  );
  return (
    <div className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-muted">
      {item(<rect x="1" y="1" width="20" height="8" rx="2" fill="#D4873A" />, "Pad (con su número)")}
      {item(<line x1="1" y1="5" x2="21" y2="5" stroke="#F2F2F2" strokeWidth="2" />, "Serigrafía")}
      {item(<line x1="1" y1="5" x2="21" y2="5" stroke="#8C8C8C" strokeWidth="1" />, "Fabricación")}
      {item(<line x1="1" y1="5" x2="21" y2="5" stroke="#56B4E9" strokeWidth="1.5" strokeDasharray="3 2" />, "Patio (punteado)")}
      {dims &&
        item(
          <>
            <line x1="3" y1="5" x2="19" y2="5" stroke="#F0E442" strokeWidth="1" />
            <path d="M1 5l4-3v6zM21 5l-4-3v6z" fill="#F0E442" />
          </>,
          "Cota en mm (con flechas)",
        )}
    </div>
  );
}
