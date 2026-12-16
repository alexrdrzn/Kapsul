import { useQuery, useQueryClient } from "@tanstack/react-query";
import { CircleCheck, CircleHelp, CircuitBoard, FileUp, Plus, TriangleAlert } from "lucide-react";
import { useState } from "react";
import { Link, useNavigate } from "react-router";
import { api, errorMessage, type Schemas } from "../api/client";
import { postForm } from "../api/upload";
import { useAuth } from "../auth/AuthProvider";
import { Button, EmptyState, ErrorMessage, Field, Input, Modal, PageHeader, Spinner, Textarea } from "../components/ui";
import { dateTime } from "../lib/format";

const ACCEPT = ".kicad_sch,.csv,.tsv,.txt,.kicad_pro";

/** Resumen de un proyecto: cada estado con ícono y texto. */
export function ProjectChips({ p }: { p: Schemas["ProjectSummary"] }) {
  const ok = p.unmatched === 0 && p.short === 0;
  return (
    <div className="flex flex-wrap gap-2 text-xs">
      {ok && (
        <span className="inline-flex items-center gap-1 rounded-full border border-ok/60 px-2 py-0.5">
          <CircleCheck size={14} aria-hidden /> Todo en stock
        </span>
      )}
      {p.short > 0 && (
        <span className="inline-flex items-center gap-1 rounded-full border border-warn/60 px-2 py-0.5">
          <TriangleAlert size={14} aria-hidden /> {p.short} {p.short === 1 ? "línea con faltante" : "líneas con faltante"}
        </span>
      )}
      {p.unmatched > 0 && (
        <span className="inline-flex items-center gap-1 rounded-full border border-dashed border-muted px-2 py-0.5">
          <CircleHelp size={14} aria-hidden /> {p.unmatched} sin pieza
        </span>
      )}
    </div>
  );
}

export function ProjectsPage() {
  const { can } = useAuth();
  const [creating, setCreating] = useState(false);
  const projects = useQuery({
    queryKey: ["projects"],
    queryFn: async () => (await api.GET("/api/projects")).data!,
  });

  return (
    <>
      <PageHeader
        title="Proyectos"
        subtitle="Esquemáticos de KiCad: qué piezas tienes y cuáles faltan"
        actions={
          can("project.edit") && (
            <Button onClick={() => setCreating(true)}>
              <Plus size={16} aria-hidden /> Nuevo proyecto
            </Button>
          )
        }
      />
      {!projects.data ? (
        <Spinner />
      ) : projects.data.length === 0 ? (
        <EmptyState icon={<CircuitBoard size={36} />} title="Aún no hay proyectos">
          Importa el esquemático (<code className="font-mono">.kicad_sch</code>) o una lista de materiales en CSV para ver
          qué tienes en el inventario.
        </EmptyState>
      ) : (
        <ul className="grid gap-3 md:grid-cols-2">
          {projects.data.map((p) => (
            <li key={p.id}>
              <Link
                to={`/proyectos/${p.id}`}
                className="block h-full rounded-xl border border-border bg-surface p-4 transition-colors hover:border-copper"
              >
                <div className="mb-1 flex items-start justify-between gap-3">
                  <p className="font-semibold">{p.name}</p>
                  <span className="shrink-0 text-xs text-muted">{dateTime(p.updated_at)}</span>
                </div>
                {p.description && <p className="mb-2 line-clamp-2 text-sm text-muted">{p.description}</p>}
                <p className="mb-2 text-sm">
                  {p.component_count} componentes · {p.line_count} líneas ·{" "}
                  <span className="font-semibold">
                    {p.max_builds > 0 ? `alcanza para ${p.max_builds}` : "no alcanza para ninguna"}
                  </span>
                </p>
                <ProjectChips p={p} />
              </Link>
            </li>
          ))}
        </ul>
      )}
      <NewProjectDialog open={creating} onClose={() => setCreating(false)} />
    </>
  );
}

export function FileHelp() {
  return (
    <ul className="list-disc space-y-1 pl-5 text-xs text-muted">
      <li>
        <span className="text-text">Esquemático de KiCad:</span> elige todos los{" "}
        <code className="font-mono">.kicad_sch</code> del proyecto (la hoja principal y sus subhojas).
      </li>
      <li>
        <span className="text-text">CSV:</span> la lista de materiales exportada desde KiCad u otro programa, con columnas
        de referencias, valor y footprint.
      </li>
      <li>
        Si pones el campo <code className="font-mono">KAPSUL_ID</code> o <code className="font-mono">MPN</code> en tus
        símbolos, la coincidencia es exacta.
      </li>
    </ul>
  );
}

function NewProjectDialog({ open, onClose }: { open: boolean; onClose: () => void }) {
  const qc = useQueryClient();
  const navigate = useNavigate();
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [files, setFiles] = useState<File[]>([]);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const pick = (list: FileList | null) => {
    const arr = Array.from(list ?? []);
    setFiles(arr);
    if (!name && arr.length > 0) {
      const main = arr.find((f) => f.name.endsWith(".kicad_pro")) ?? arr[0];
      setName(main.name.replace(/\.(kicad_sch|kicad_pro|csv|tsv|txt)$/i, ""));
    }
  };

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    setBusy(true);
    const form = new FormData();
    form.append("name", name.trim());
    form.append("description", description);
    for (const f of files) form.append("files", f);
    try {
      const p = await postForm<Schemas["ProjectDetail"]>("/api/projects", form);
      qc.invalidateQueries({ queryKey: ["projects"] });
      onClose();
      setName("");
      setDescription("");
      setFiles([]);
      navigate(`/proyectos/${p.id}`);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <Modal open={open} title="Nuevo proyecto" onClose={onClose} wide>
      <form onSubmit={submit} className="space-y-4">
        <Field label="Archivos del proyecto">
          <Input type="file" multiple accept={ACCEPT} onChange={(e) => pick(e.target.files)} />
        </Field>
        {files.length > 0 && (
          <p className="text-xs text-muted">
            {files.length} {files.length === 1 ? "archivo" : "archivos"}: {files.map((f) => f.name).join(", ")}
          </p>
        )}
        <FileHelp />
        <Field label="Nombre">
          <Input value={name} onChange={(e) => setName(e.target.value)} required maxLength={200} />
        </Field>
        <Field label="Descripción (opcional)">
          <Textarea value={description} onChange={(e) => setDescription(e.target.value)} />
        </Field>
        <ErrorMessage>{error}</ErrorMessage>
        <div className="flex justify-end gap-2">
          <Button type="button" variant="ghost" onClick={onClose}>
            Cancelar
          </Button>
          <Button type="submit" disabled={busy || !name.trim() || files.length === 0}>
            <FileUp size={16} aria-hidden /> {busy ? "Importando…" : "Importar"}
          </Button>
        </div>
      </form>
    </Modal>
  );
}
