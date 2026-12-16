import { keepPreviousData, useQuery, useQueryClient } from "@tanstack/react-query";
import clsx from "clsx";
import {
  CircleCheck,
  CircleHelp,
  CircleSlash,
  Download,
  FileUp,
  Hammer,
  Link2,
  Minus,
  Pencil,
  Plus,
  RefreshCw,
  Search,
  Trash2,
  TriangleAlert,
  Undo2,
  Unlink,
} from "lucide-react";
import { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router";
import { api, errorMessage, type Schemas } from "../api/client";
import { useStockOperation } from "../api/hooks";
import { postForm } from "../api/upload";
import { useAuth } from "../auth/AuthProvider";
import { CategoryTile } from "../components/badges";
import { PartCard, partTitle } from "../components/parts";
import { useToast } from "../components/Toast";
import { Button, Card, ErrorMessage, Field, Input, Modal, PageHeader, Spinner, Textarea } from "../components/ui";
import { dateTime, qty } from "../lib/format";
import { FileHelp, ProjectChips } from "./ProjectsPage";

type Line = Schemas["ProjectLineOut"];
type Detail = Schemas["ProjectDetail"];

const MATCH_LABEL: Record<Schemas["MatchMethod"], string> = {
  kapsul_id: "por KAPSUL_ID",
  mpn: "por MPN",
  value: "por valor y footprint",
  manual: "elegida a mano",
  none: "",
};

/** Estado de una línea: ícono con forma distinta + texto. */
function LineStatus({ line }: { line: Line }) {
  const base = "inline-flex items-center gap-1.5 whitespace-nowrap text-sm font-medium";
  switch (line.status) {
    case "ok":
      return (
        <span className={base}>
          <CircleCheck size={17} className="text-ok" aria-hidden /> Completo
        </span>
      );
    case "short":
      return (
        <span className={base}>
          <TriangleAlert size={17} className="text-warn" aria-hidden /> Faltan {qty(line.missing)}
        </span>
      );
    case "dnp":
      return (
        <span className={clsx(base, "text-muted")}>
          <CircleSlash size={17} aria-hidden /> No montar
        </span>
      );
    default:
      return (
        <span className={base}>
          <CircleHelp size={17} className="text-muted" aria-hidden /> No está en inventario
        </span>
      );
  }
}

function Refs({ refs }: { refs: string[] }) {
  const [all, setAll] = useState(false);
  const shown = all ? refs : refs.slice(0, 8);
  return (
    <span className="font-mono text-xs">
      {shown.join(", ")}
      {refs.length > 8 && !all && (
        <button className="ml-1 text-copper underline" onClick={() => setAll(true)}>
          +{refs.length - 8} más
        </button>
      )}
    </span>
  );
}

function LinePart({ line, onLink, canEdit }: { line: Line; onLink: () => void; canEdit: boolean }) {
  if (line.dnp && !line.part) return <span className="text-sm text-muted">—</span>;
  return (
    <div className="flex items-start gap-2">
      {line.part ? (
        <Link to={`/piezas/${line.part.id}`} className="flex min-w-0 items-start gap-2 hover:underline">
          <CategoryTile
            letter={line.part.category.ref_prefix}
            color={line.part.category.color}
            size="sm"
            title={line.part.category.name}
          />
          <span className="min-w-0">
            <span className="block truncate font-semibold">{partTitle(line.part)}</span>
            <span className="block truncate text-xs text-muted">
              <span className="font-mono">{line.part.code}</span> · {MATCH_LABEL[line.match]}
            </span>
          </span>
        </Link>
      ) : (
        <span className="text-sm text-muted">Sin pieza</span>
      )}
      {canEdit && (
        <button
          onClick={onLink}
          className="ml-auto shrink-0 rounded p-1.5 text-muted hover:bg-surface-2 hover:text-text"
          aria-label={line.part ? `Cambiar pieza de ${line.references.join(", ")}` : `Elegir pieza para ${line.references.join(", ")}`}
          title={line.part ? "Cambiar pieza" : "Elegir pieza"}
        >
          <Link2 size={16} aria-hidden />
        </button>
      )}
    </div>
  );
}

function BomValue({ line }: { line: Line }) {
  return (
    <div className="min-w-0">
      <p className="font-semibold">{line.value || "—"}</p>
      {line.footprint && <p className="truncate font-mono text-xs text-muted">{line.footprint}</p>}
      {line.mpn && <p className="truncate font-mono text-xs text-muted">MPN {line.mpn}</p>}
    </div>
  );
}

function Lines({ lines, onLink, canEdit }: { lines: Line[]; onLink: (l: Line) => void; canEdit: boolean }) {
  return (
    <>
      {/* Escritorio: tabla */}
      <div className="hidden overflow-x-auto md:block">
        <table className="w-full text-left text-sm">
          <thead className="border-b border-border text-xs text-muted">
            <tr>
              <th className="px-3 py-2 font-medium">Referencias</th>
              <th className="px-3 py-2 font-medium">Valor / footprint</th>
              <th className="px-3 py-2 font-medium">Pieza en Kapsul</th>
              <th className="px-3 py-2 text-right font-medium">Necesarias</th>
              <th className="px-3 py-2 text-right font-medium">Hay</th>
              <th className="px-3 py-2 font-medium">Estado</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-border">
            {lines.map((l) => (
              <tr key={l.id} className={clsx(l.dnp && "opacity-70")}>
                <td className="max-w-48 px-3 py-2 align-top">
                  <Refs refs={l.references} />
                </td>
                <td className="max-w-64 px-3 py-2 align-top">
                  <BomValue line={l} />
                </td>
                <td className="max-w-72 px-3 py-2 align-top">
                  <LinePart line={l} onLink={() => onLink(l)} canEdit={canEdit} />
                </td>
                <td className="px-3 py-2 text-right align-top tabular-nums">{qty(l.needed)}</td>
                <td className="px-3 py-2 text-right align-top tabular-nums">{l.part ? qty(l.available) : "—"}</td>
                <td className="px-3 py-2 align-top">
                  <LineStatus line={l} />
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {/* Móvil: tarjetas */}
      <ul className="divide-y divide-border md:hidden">
        {lines.map((l) => (
          <li key={l.id} className={clsx("space-y-2 p-3", l.dnp && "opacity-70")}>
            <div className="flex items-start justify-between gap-3">
              <BomValue line={l} />
              <LineStatus line={l} />
            </div>
            <Refs refs={l.references} />
            <p className="text-sm">
              Necesarias <span className="font-semibold tabular-nums">{qty(l.needed)}</span>
              {l.part && (
                <>
                  {" "}
                  · hay <span className="font-semibold tabular-nums">{qty(l.available)}</span>
                </>
              )}
            </p>
            <LinePart line={l} onLink={() => onLink(l)} canEdit={canEdit} />
          </li>
        ))}
      </ul>
    </>
  );
}

/** Elegir a mano la pieza de una línea. */
function LinkDialog({ project, line, onClose }: { project: Detail; line: Line | null; onClose: () => void }) {
  const qc = useQueryClient();
  const toast = useToast();
  const [text, setText] = useState("");
  const [q, setQ] = useState("");

  useEffect(() => {
    if (line) {
      const initial = line.mpn || line.value;
      setText(initial);
      setQ(initial);
    }
  }, [line]);
  useEffect(() => {
    const t = setTimeout(() => setQ(text), 250);
    return () => clearTimeout(t);
  }, [text]);

  const results = useQuery({
    queryKey: ["parts", "link", q],
    queryFn: async () => (await api.GET("/api/parts", { params: { query: { q: q || undefined, limit: 12 } } })).data!,
    enabled: !!line,
  });

  const save = async (part_id: number | null) => {
    if (!line) return;
    try {
      await api.PUT("/api/projects/{project_id}/lines/{line_id}", {
        params: { path: { project_id: project.id, line_id: line.id } },
        body: { part_id },
      });
      qc.invalidateQueries({ queryKey: ["project", project.id] });
      qc.invalidateQueries({ queryKey: ["projects"] });
      toast({ kind: "ok", message: part_id ? "Pieza asignada" : "Pieza quitada" });
      onClose();
    } catch (e) {
      toast({ kind: "error", message: errorMessage(e) });
    }
  };

  return (
    <Modal open={!!line} title={`Pieza para ${line?.references.slice(0, 6).join(", ") ?? ""}`} onClose={onClose} wide>
      {line && (
        <div className="space-y-4">
          <p className="text-sm text-muted">
            En el esquemático: <span className="font-semibold text-text">{line.value || "sin valor"}</span>
            {line.footprint && <span className="font-mono"> · {line.footprint}</span>}
          </p>
          <div className="relative">
            <Search size={16} className="absolute top-3 left-3 text-muted" aria-hidden />
            <Input
              autoFocus
              className="pl-9"
              placeholder="Buscar por valor, nombre o MPN"
              aria-label="Buscar pieza"
              value={text}
              onChange={(e) => setText(e.target.value)}
            />
          </div>
          {!results.data ? (
            <Spinner />
          ) : results.data.items.length === 0 ? (
            <p className="p-4 text-center text-sm text-muted">Ninguna pieza coincide.</p>
          ) : (
            <div className="grid gap-2 sm:grid-cols-2">
              {results.data.items.map((p) => (
                <PartCard key={p.id} part={p} onPick={save} />
              ))}
            </div>
          )}
          <p className="text-xs text-muted">
            La elección se conserva al reimportar el esquemático mientras la línea no cambie de valor, footprint o MPN.
          </p>
          {line.part && (
            <Button variant="secondary" onClick={() => save(null)}>
              <Unlink size={16} aria-hidden /> Quitar la pieza
            </Button>
          )}
        </div>
      )}
    </Modal>
  );
}

function BuildHistory({ projectId }: { projectId: number }) {
  const op = useStockOperation(() => "Armado deshecho: las piezas volvieron a sus lotes");
  const { can } = useAuth();
  const movements = useQuery({
    queryKey: ["movements", "project", projectId],
    queryFn: async () =>
      (await api.GET("/api/movements", { params: { query: { project_id: projectId, limit: 500 } } })).data!,
  });
  if (!movements.data) return <Spinner />;

  // Una fila por armado (lote de movimientos).
  const batches = new Map<string, Schemas["MovementOut"][]>();
  for (const m of movements.data) {
    if (m.reverses_id !== null) continue;
    batches.set(m.batch_id, [...(batches.get(m.batch_id) ?? []), m]);
  }
  if (batches.size === 0) return <p className="p-4 text-sm text-muted">Todavía no has armado este proyecto.</p>;

  return (
    <ul className="divide-y divide-border">
      {[...batches.entries()].map(([batch, group]) => {
        const m = group[0];
        const undone = group.every((x) => x.reversed);
        const parts = new Set(group.map((x) => x.part_id)).size;
        const total = group.reduce((acc, x) => acc - Number(x.delta), 0);
        return (
          <li key={batch} className={clsx("flex items-start gap-3 px-4 py-3 text-sm", undone && "opacity-60")}>
            <Hammer size={18} className="mt-0.5 shrink-0 text-muted" aria-hidden />
            <div className="min-w-0 flex-1">
              <p className={clsx("font-semibold", undone && "line-through")}>{m.note || "Armado"}</p>
              <p className="text-xs text-muted">
                {parts} piezas distintas · {total.toLocaleString("es-MX")} unidades · {dateTime(m.created_at)}
                {m.user_name && ` · ${m.user_name}`}
                {undone && " · deshecho"}
              </p>
            </div>
            {!undone && can("stock.consume") && (
              <Button
                variant="ghost"
                className="px-2 py-1"
                onClick={() => {
                  if (confirm("¿Deshacer este armado? Las piezas vuelven a sus lotes.")) {
                    op.mutate(() => api.POST("/api/stock/undo", { body: { batch_id: batch } }));
                  }
                }}
              >
                <Undo2 size={15} aria-hidden /> Deshacer
              </Button>
            )}
          </li>
        );
      })}
    </ul>
  );
}

function EditDialog({ project, open, onClose }: { project: Detail; open: boolean; onClose: () => void }) {
  const qc = useQueryClient();
  const [name, setName] = useState(project.name);
  const [description, setDescription] = useState(project.description);
  const [error, setError] = useState("");
  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await api.PATCH("/api/projects/{project_id}", {
        params: { path: { project_id: project.id } },
        body: { name, description },
      });
      qc.invalidateQueries({ queryKey: ["project", project.id] });
      qc.invalidateQueries({ queryKey: ["projects"] });
      onClose();
    } catch (err) {
      setError(errorMessage(err));
    }
  };
  return (
    <Modal open={open} title="Editar proyecto" onClose={onClose}>
      <form onSubmit={submit} className="space-y-4">
        <Field label="Nombre">
          <Input value={name} onChange={(e) => setName(e.target.value)} required maxLength={200} />
        </Field>
        <Field label="Descripción">
          <Textarea value={description} onChange={(e) => setDescription(e.target.value)} />
        </Field>
        <ErrorMessage>{error}</ErrorMessage>
        <div className="flex justify-end gap-2">
          <Button type="button" variant="ghost" onClick={onClose}>
            Cancelar
          </Button>
          <Button type="submit">Guardar</Button>
        </div>
      </form>
    </Modal>
  );
}

function ReimportDialog({ project, open, onClose }: { project: Detail; open: boolean; onClose: () => void }) {
  const qc = useQueryClient();
  const toast = useToast();
  const [files, setFiles] = useState<File[]>([]);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError("");
    const form = new FormData();
    for (const f of files) form.append("files", f);
    try {
      await postForm(`/api/projects/${project.id}/import`, form);
      qc.invalidateQueries({ queryKey: ["project", project.id] });
      qc.invalidateQueries({ queryKey: ["projects"] });
      toast({ kind: "ok", message: "Lista de materiales actualizada" });
      setFiles([]);
      onClose();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };
  return (
    <Modal open={open} title="Reimportar" onClose={onClose} wide>
      <form onSubmit={submit} className="space-y-4">
        <p className="text-sm text-muted">
          Reemplaza la lista de materiales con la versión nueva del esquemático. Las piezas que elegiste a mano se
          conservan.
        </p>
        <Field label="Archivos">
          <Input
            type="file"
            multiple
            accept=".kicad_sch,.csv,.tsv,.txt,.kicad_pro"
            onChange={(e) => setFiles(Array.from(e.target.files ?? []))}
          />
        </Field>
        <FileHelp />
        <ErrorMessage>{error}</ErrorMessage>
        <div className="flex justify-end gap-2">
          <Button type="button" variant="ghost" onClick={onClose}>
            Cancelar
          </Button>
          <Button type="submit" disabled={busy || files.length === 0}>
            <FileUp size={16} aria-hidden /> {busy ? "Importando…" : "Reimportar"}
          </Button>
        </div>
      </form>
    </Modal>
  );
}

type Filter = "all" | "todo" | "ok";

export function ProjectPage() {
  const id = Number(useParams().id);
  const { can } = useAuth();
  const qc = useQueryClient();
  const toast = useToast();
  const navigate = useNavigate();
  const op = useStockOperation((o) => `Armado: ${new Set(o.movements.map((m) => m.part_id)).size} piezas descontadas`);
  const [builds, setBuilds] = useState(1);
  const [filter, setFilter] = useState<Filter>("all");
  const [linking, setLinking] = useState<Line | null>(null);
  const [dialog, setDialog] = useState<"edit" | "import" | "build" | null>(null);

  const project = useQuery({
    queryKey: ["project", id, builds],
    queryFn: async () =>
      (await api.GET("/api/projects/{project_id}", { params: { path: { project_id: id }, query: { builds } } })).data!,
    placeholderData: keepPreviousData,
    enabled: id > 0,
  });
  const p = project.data;

  if (project.isError) return <ErrorMessage>{errorMessage(project.error)}</ErrorMessage>;
  if (!p) return <Spinner />;

  const canEdit = can("project.edit");
  const canBuild = can("stock.consume");
  const active = p.lines.filter((l) => !l.dnp);
  const pending = active.filter((l) => l.status !== "ok");
  const lines =
    filter === "todo" ? p.lines.filter((l) => l.status === "short" || l.status === "unmatched") : filter === "ok" ? p.lines.filter((l) => l.status === "ok") : p.lines;
  const shortNow = p.lines.filter((l) => l.status === "short").length;
  const unmatchedNow = p.lines.filter((l) => l.status === "unmatched").length;
  const canBuildNow = shortNow === 0 && active.some((l) => l.part);

  const rematch = async () => {
    try {
      await api.POST("/api/projects/{project_id}/rematch", { params: { path: { project_id: id } } });
      qc.invalidateQueries({ queryKey: ["project", id] });
      qc.invalidateQueries({ queryKey: ["projects"] });
      toast({ kind: "ok", message: "Coincidencias actualizadas" });
    } catch (e) {
      toast({ kind: "error", message: errorMessage(e) });
    }
  };

  const remove = async () => {
    if (!confirm(`¿Borrar el proyecto «${p.name}»? Los movimientos de stock ya hechos se conservan.`)) return;
    try {
      await api.DELETE("/api/projects/{project_id}", { params: { path: { project_id: id } } });
      qc.invalidateQueries({ queryKey: ["projects"] });
      navigate("/proyectos");
    } catch (e) {
      toast({ kind: "error", message: errorMessage(e) });
    }
  };

  const build = () => {
    op.mutate(() => api.POST("/api/projects/{project_id}/build", { params: { path: { project_id: id } }, body: { builds, note: "" } }), {
      onSuccess: (res) => {
        setDialog(null);
        qc.invalidateQueries({ queryKey: ["project", id] });
        qc.invalidateQueries({ queryKey: ["projects"] });
        const skipped = (res as Schemas["BuildOut"]).skipped;
        if (skipped > 0) toast({ kind: "ok", message: `${skipped} líneas sin pieza no se descontaron` });
      },
    });
  };

  return (
    <>
      <PageHeader
        title={p.name}
        subtitle={p.description || `Importado de ${p.source || "KiCad"}`}
        actions={
          <div className="flex flex-wrap gap-2">
            {canEdit && (
              <>
                <Button variant="secondary" onClick={() => setDialog("import")}>
                  <FileUp size={16} aria-hidden /> Reimportar
                </Button>
                <Button variant="ghost" onClick={() => setDialog("edit")} aria-label="Editar proyecto">
                  <Pencil size={16} aria-hidden />
                </Button>
                <Button variant="ghost" onClick={remove} aria-label="Borrar proyecto">
                  <Trash2 size={16} aria-hidden />
                </Button>
              </>
            )}
          </div>
        }
      />

      {p.warnings.length > 0 && (
        <div role="status" className="mb-4 rounded-lg border border-warn/60 bg-warn/10 p-3 text-sm">
          <p className="mb-1 flex items-center gap-2 font-semibold">
            <TriangleAlert size={16} aria-hidden /> Avisos de la importación
          </p>
          <ul className="list-disc space-y-0.5 pl-6">
            {p.warnings.map((w) => (
              <li key={w}>{w}</li>
            ))}
          </ul>
        </div>
      )}

      <div className="mb-4 grid gap-4 lg:grid-cols-[1fr_auto]">
        <Card className="flex flex-wrap items-center gap-x-8 gap-y-4">
          <div>
            <p className="text-xs text-muted">Placas a armar</p>
            <div className="mt-1 flex items-center gap-1">
              <Button
                variant="secondary"
                className="px-2.5"
                onClick={() => setBuilds((b) => Math.max(1, b - 1))}
                disabled={builds <= 1}
                aria-label="Una placa menos"
              >
                <Minus size={16} aria-hidden />
              </Button>
              <Input
                type="number"
                min={1}
                max={1000}
                value={builds}
                onChange={(e) => setBuilds(Math.min(1000, Math.max(1, Number(e.target.value) || 1)))}
                className="w-20 text-center text-lg font-bold"
                aria-label="Placas a armar"
              />
              <Button variant="secondary" className="px-2.5" onClick={() => setBuilds((b) => Math.min(1000, b + 1))} aria-label="Una placa más">
                <Plus size={16} aria-hidden />
              </Button>
            </div>
          </div>
          <div>
            <p className="text-xs text-muted">Con el stock actual alcanza para</p>
            <p className="text-2xl font-bold">
              {p.max_builds} {p.max_builds === 1 ? "placa" : "placas"}
            </p>
            {unmatchedNow > 0 && <p className="text-xs text-muted">sin contar las líneas sin pieza</p>}
          </div>
          <div className="text-sm">
            <p>
              {p.component_count} componentes · {p.line_count} líneas
            </p>
            <div className="mt-1">
              <ProjectChips p={{ ...p, short: shortNow, unmatched: unmatchedNow }} />
            </div>
          </div>
        </Card>
        <Card className="flex flex-col justify-center gap-2">
          {canBuild && (
            <Button onClick={() => setDialog("build")} disabled={!canBuildNow}>
              <Hammer size={16} aria-hidden /> Armar {builds} {builds === 1 ? "placa" : "placas"}
            </Button>
          )}
          <a
            href={`/api/projects/${id}/shortages.csv?builds=${builds}`}
            className="inline-flex items-center justify-center gap-2 rounded-lg border border-border bg-surface-2 px-4 py-2.5 text-sm font-semibold hover:bg-border"
          >
            <Download size={16} aria-hidden /> Faltantes (CSV)
          </a>
          {canEdit && (
            <Button variant="ghost" onClick={rematch}>
              <RefreshCw size={16} aria-hidden /> Volver a buscar coincidencias
            </Button>
          )}
        </Card>
      </div>

      <Card className="mb-6 p-0">
        <div className="flex flex-wrap items-center gap-2 border-b border-border p-3" role="radiogroup" aria-label="Mostrar">
          {(
            [
              ["all", `Todas (${p.lines.length})`],
              ["todo", `Pendientes (${pending.length})`],
              ["ok", `Completas (${active.length - pending.length})`],
            ] as [Filter, string][]
          ).map(([key, label]) => (
            <button
              key={key}
              role="radio"
              aria-checked={filter === key}
              onClick={() => setFilter(key)}
              className={clsx(
                "rounded-full border px-3 py-1 text-sm",
                filter === key ? "border-copper font-bold" : "border-border text-muted hover:text-text",
              )}
            >
              {filter === key && <span aria-hidden>● </span>}
              {label}
            </button>
          ))}
        </div>
        {lines.length === 0 ? (
          <p className="p-6 text-center text-sm text-muted">Nada que mostrar con este filtro.</p>
        ) : (
          <Lines lines={lines} onLink={setLinking} canEdit={canEdit} />
        )}
      </Card>

      <h2 className="mb-2 text-lg font-bold">Armados</h2>
      <Card className="p-0">
        <BuildHistory projectId={id} />
      </Card>

      <LinkDialog project={p} line={linking} onClose={() => setLinking(null)} />
      {dialog === "edit" && <EditDialog project={p} open onClose={() => setDialog(null)} />}
      <ReimportDialog project={p} open={dialog === "import"} onClose={() => setDialog(null)} />
      <Modal open={dialog === "build"} title={`Armar ${builds} ${builds === 1 ? "placa" : "placas"}`} onClose={() => setDialog(null)}>
        <div className="space-y-4 text-sm">
          <p>
            Se descontarán del inventario las piezas de{" "}
            <span className="font-semibold">{active.filter((l) => l.part).length} líneas</span>, tomando primero los lotes
            más antiguos.
          </p>
          {unmatchedNow > 0 && (
            <p className="flex items-start gap-2">
              <CircleHelp size={16} className="mt-0.5 shrink-0" aria-hidden />
              {unmatchedNow} {unmatchedNow === 1 ? "línea no tiene" : "líneas no tienen"} pieza en Kapsul y no se
              descontarán.
            </p>
          )}
          <p className="text-muted">Podrás deshacerlo después desde el historial de armados.</p>
          <div className="flex justify-end gap-2">
            <Button variant="ghost" onClick={() => setDialog(null)}>
              Cancelar
            </Button>
            <Button onClick={build} disabled={op.isPending}>
              <Hammer size={16} aria-hidden /> Armar
            </Button>
          </div>
        </div>
      </Modal>
    </>
  );
}
