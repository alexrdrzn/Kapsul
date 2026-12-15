import { useQueryClient } from "@tanstack/react-query";
import { Camera, FileText, Link2, Star, Trash2, Upload } from "lucide-react";
import { useRef, useState } from "react";
import { api, errorMessage, type Schemas } from "../api/client";
import { useAuth } from "../auth/AuthProvider";
import { Button, Field, Input, Modal } from "./ui";
import { useToast } from "./Toast";

type Attachment = Schemas["AttachmentOut"];

async function upload(partId: number, file: File, kind: "photo" | "datasheet" | "other") {
  const form = new FormData();
  form.append("file", file);
  form.append("kind", kind);
  const r = await fetch(`/api/parts/${partId}/attachments`, { method: "POST", body: form, credentials: "include" });
  if (!r.ok) {
    const body = await r.json().catch(() => ({}));
    throw new Error(typeof body.detail === "string" ? body.detail : "No se pudo subir el archivo");
  }
}

function sizeText(bytes: number) {
  return bytes > 1024 * 1024 ? `${(bytes / 1024 / 1024).toFixed(1)} MB` : `${Math.ceil(bytes / 1024)} KB`;
}

export function Attachments({ partId, attachments }: { partId: number; attachments: Attachment[] }) {
  const qc = useQueryClient();
  const toast = useToast();
  const { can } = useAuth();
  const [busy, setBusy] = useState(false);
  const [urlOpen, setUrlOpen] = useState(false);
  const camera = useRef<HTMLInputElement>(null);
  const photoFile = useRef<HTMLInputElement>(null);
  const docFile = useRef<HTMLInputElement>(null);
  const editable = can("file.upload");

  const photos = attachments.filter((a) => a.kind === "photo");
  const docs = attachments.filter((a) => a.kind !== "photo");
  const refresh = () => {
    qc.invalidateQueries({ queryKey: ["part", partId] });
    qc.invalidateQueries({ queryKey: ["parts"] });
  };

  const handleFiles = async (files: FileList | null, kind: "photo" | "datasheet" | "other") => {
    if (!files?.length) return;
    setBusy(true);
    try {
      for (const f of Array.from(files)) {
        const k = kind === "datasheet" && !f.type.includes("pdf") ? "other" : kind;
        await upload(partId, f, k);
      }
      toast({ kind: "ok", message: files.length > 1 ? "Archivos subidos" : "Archivo subido" });
    } catch (e) {
      toast({ kind: "error", message: e instanceof Error ? e.message : "Error al subir" });
    } finally {
      setBusy(false);
      refresh();
    }
  };

  const act = async (fn: () => Promise<unknown>) => {
    try {
      await fn();
    } catch (e) {
      toast({ kind: "error", message: errorMessage(e) });
    }
    refresh();
  };

  return (
    <div className="space-y-6">
      <section>
        <div className="mb-3 flex flex-wrap items-center gap-2">
          <h3 className="mr-auto font-semibold">Fotos</h3>
          {editable && (
            <>
              <input ref={camera} type="file" accept="image/*" capture="environment" hidden onChange={(e) => handleFiles(e.target.files, "photo")} />
              <input ref={photoFile} type="file" accept="image/*" multiple hidden onChange={(e) => handleFiles(e.target.files, "photo")} />
              <Button variant="secondary" onClick={() => camera.current?.click()} disabled={busy}>
                <Camera size={16} /> Tomar foto
              </Button>
              <Button variant="secondary" onClick={() => photoFile.current?.click()} disabled={busy}>
                <Upload size={16} /> Subir
              </Button>
            </>
          )}
        </div>
        {photos.length === 0 ? (
          <p className="text-sm text-muted">Sin fotos.</p>
        ) : (
          <div className="grid grid-cols-3 gap-3 sm:grid-cols-4 lg:grid-cols-6">
            {photos.map((p) => (
              <figure key={p.id} className="group relative">
                <a href={p.url} target="_blank" rel="noreferrer">
                  <img
                    src={p.thumb_url!}
                    alt={p.filename}
                    className={`aspect-square w-full rounded-lg bg-white object-contain ${p.is_primary ? "ring-3 ring-copper" : ""}`}
                  />
                </a>
                {p.is_primary && (
                  <span className="absolute top-1 left-1 flex items-center gap-1 rounded bg-black/75 px-1.5 py-0.5 text-[11px] font-bold">
                    <Star size={11} fill="currentColor" /> Principal
                  </span>
                )}
                {editable && (
                  <div className="absolute right-1 bottom-1 flex gap-1 opacity-100 sm:opacity-0 sm:group-hover:opacity-100">
                    {!p.is_primary && (
                      <button
                        title="Usar como principal"
                        className="rounded bg-black/75 p-1"
                        onClick={() => act(() => api.POST("/api/attachments/{attachment_id}/primary", { params: { path: { attachment_id: p.id } } }))}
                      >
                        <Star size={14} />
                      </button>
                    )}
                    <button
                      title="Borrar foto"
                      className="rounded bg-black/75 p-1"
                      onClick={() =>
                        confirm("¿Borrar esta foto?") &&
                        act(() => api.DELETE("/api/attachments/{attachment_id}", { params: { path: { attachment_id: p.id } } }))
                      }
                    >
                      <Trash2 size={14} />
                    </button>
                  </div>
                )}
              </figure>
            ))}
          </div>
        )}
      </section>

      <section>
        <div className="mb-3 flex flex-wrap items-center gap-2">
          <h3 className="mr-auto font-semibold">Datasheets y documentos</h3>
          {editable && (
            <>
              <input ref={docFile} type="file" multiple hidden onChange={(e) => handleFiles(e.target.files, "datasheet")} />
              <Button variant="secondary" onClick={() => setUrlOpen(true)} disabled={busy}>
                <Link2 size={16} /> Desde enlace
              </Button>
              <Button variant="secondary" onClick={() => docFile.current?.click()} disabled={busy}>
                <Upload size={16} /> Subir
              </Button>
            </>
          )}
        </div>
        {docs.length === 0 ? (
          <p className="text-sm text-muted">Sin documentos.</p>
        ) : (
          <ul className="divide-y divide-border rounded-lg border border-border">
            {docs.map((d) => (
              <li key={d.id} className="flex items-center gap-3 px-3 py-2 text-sm">
                <FileText size={18} className="shrink-0 text-muted" />
                <a href={d.url} target="_blank" rel="noreferrer" className="min-w-0 flex-1 truncate underline-offset-2 hover:underline">
                  {d.filename}
                </a>
                <span className="text-xs text-muted">
                  {d.kind === "datasheet" ? "Datasheet" : "Documento"} · {sizeText(d.size)}
                </span>
                {editable && (
                  <button
                    title="Borrar"
                    className="rounded p-1 text-muted hover:bg-surface-2 hover:text-text"
                    onClick={() =>
                      confirm(`¿Borrar ${d.filename}?`) &&
                      act(() => api.DELETE("/api/attachments/{attachment_id}", { params: { path: { attachment_id: d.id } } }))
                    }
                  >
                    <Trash2 size={16} />
                  </button>
                )}
              </li>
            ))}
          </ul>
        )}
      </section>

      {urlOpen && <FromUrlDialog partId={partId} onClose={() => (setUrlOpen(false), refresh())} />}
    </div>
  );
}

function FromUrlDialog({ partId, onClose }: { partId: number; onClose: () => void }) {
  const toast = useToast();
  const [url, setUrl] = useState("");
  const [kind, setKind] = useState<"datasheet" | "photo">("datasheet");
  const [busy, setBusy] = useState(false);
  return (
    <Modal open title="Descargar desde un enlace" onClose={onClose}>
      <form
        className="space-y-4"
        onSubmit={async (e) => {
          e.preventDefault();
          setBusy(true);
          try {
            await api.POST("/api/parts/{part_id}/attachments/from-url", { params: { path: { part_id: partId } }, body: { url, kind } });
            toast({ kind: "ok", message: "Archivo descargado y guardado" });
            onClose();
          } catch (err) {
            toast({ kind: "error", message: errorMessage(err) });
          } finally {
            setBusy(false);
          }
        }}
      >
        <p className="text-sm text-muted">Kapsul descarga y guarda una copia: los enlaces de los fabricantes cambian con el tiempo.</p>
        <Field label="Enlace">
          <Input type="url" value={url} onChange={(e) => setUrl(e.target.value)} placeholder="https://…/datasheet.pdf" required autoFocus />
        </Field>
        <div className="flex gap-4 text-sm">
          <label className="flex items-center gap-2">
            <input type="radio" checked={kind === "datasheet"} onChange={() => setKind("datasheet")} /> Datasheet
          </label>
          <label className="flex items-center gap-2">
            <input type="radio" checked={kind === "photo"} onChange={() => setKind("photo")} /> Foto
          </label>
        </div>
        <Button type="submit" disabled={busy} className="w-full">
          {busy ? "Descargando…" : "Descargar"}
        </Button>
      </form>
    </Modal>
  );
}
