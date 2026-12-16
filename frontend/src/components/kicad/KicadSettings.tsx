import { useQuery, useQueryClient } from "@tanstack/react-query";
import { CircleCheck, Download, KeyRound, LoaderCircle, OctagonX, RefreshCw, Trash2, TriangleAlert } from "lucide-react";
import { useState } from "react";
import { api, errorMessage } from "../../api/client";
import { useAuth } from "../../auth/AuthProvider";
import { dateTime } from "../../lib/format";
import { useToast } from "../Toast";
import { Button, Card, ErrorMessage, Field, Input } from "../ui";

/** Estado y sincronización de las bibliotecas oficiales de KiCad. */
export function LibraryCard() {
  const { can } = useAuth();
  const toast = useToast();
  const qc = useQueryClient();
  const [error, setError] = useState("");
  const status = useQuery({
    queryKey: ["kicad-library"],
    queryFn: async () => (await api.GET("/api/kicad/library")).data!,
    refetchInterval: (q) => (q.state.data?.state === "running" ? 2000 : false),
  });
  const s = status.data;

  const sync = async () => {
    setError("");
    try {
      await api.POST("/api/kicad/library/sync");
      qc.invalidateQueries({ queryKey: ["kicad-library"] });
    } catch (e) {
      setError(errorMessage(e));
    }
  };

  // Al terminar, refresca lo que depende del índice.
  const [lastState, setLastState] = useState<string>();
  if (s && s.state !== lastState) {
    if (lastState === "running" && s.state === "ready") {
      toast({ kind: "ok", message: `Bibliotecas listas: ${s.symbols.toLocaleString("es-MX")} símbolos` });
      qc.invalidateQueries({ queryKey: ["part"] });
    }
    setLastState(s.state);
  }

  const badge = !s ? null : s.state === "ready" ? (
    <span className="flex items-center gap-1.5 font-semibold">
      <CircleCheck size={18} className="text-ok" aria-hidden /> Listas
    </span>
  ) : s.state === "running" ? (
    <span className="flex items-center gap-1.5 font-semibold">
      <LoaderCircle size={18} className="animate-spin" aria-hidden /> {s.step || "Trabajando…"}
    </span>
  ) : s.state === "error" ? (
    <span className="flex items-center gap-1.5 font-semibold">
      <OctagonX size={18} className="text-danger" aria-hidden /> Falló
    </span>
  ) : (
    <span className="flex items-center gap-1.5 font-semibold">
      <TriangleAlert size={18} className="text-warn" aria-hidden /> Sin sincronizar
    </span>
  );

  return (
    <Card>
      <div className="mb-3 flex flex-wrap items-center justify-between gap-3">
        <h3 className="font-semibold">Bibliotecas de KiCad</h3>
        {badge}
      </div>
      <p className="mb-4 text-sm text-muted">
        Kapsul usa las bibliotecas oficiales de símbolos y footprints para dibujarlos, sugerir nombres y comprobar que
        existan. Los modelos 3D se descargan uno por uno al verlos.
      </p>
      {s && (
        <dl className="mb-4 grid grid-cols-2 gap-x-4 gap-y-2 text-sm sm:grid-cols-4">
          <div>
            <dt className="text-xs text-muted">Origen</dt>
            <dd>{s.source === "local" ? "Carpeta local" : "GitLab de KiCad"}</dd>
          </div>
          <div>
            <dt className="text-xs text-muted">Versión</dt>
            <dd className="font-mono">{s.version || s.target_version}</dd>
          </div>
          <div>
            <dt className="text-xs text-muted">Contenido</dt>
            <dd>
              {s.symbols.toLocaleString("es-MX")} símbolos · {s.footprints.toLocaleString("es-MX")} footprints
            </dd>
          </div>
          <div>
            <dt className="text-xs text-muted">Última sincronización</dt>
            <dd>{s.synced_at ? dateTime(s.synced_at) : "—"}</dd>
          </div>
        </dl>
      )}
      {s?.source === "local" && <p className="mb-3 font-mono text-xs text-muted">{s.local_dir}</p>}
      {s?.state === "error" && <ErrorMessage>{s.message}</ErrorMessage>}
      <ErrorMessage>{error}</ErrorMessage>
      {can("settings.manage") && (
        <Button onClick={sync} disabled={s?.state === "running"} className="mt-2">
          <RefreshCw size={16} aria-hidden /> {s?.state === "ready" ? "Volver a sincronizar" : "Sincronizar ahora"}
        </Button>
      )}
      {s?.source === "download" && (
        <p className="mt-3 text-xs text-muted">
          Descarga unos 70 MB la primera vez y tarda alrededor de un minuto.
        </p>
      )}
    </Card>
  );
}

function httplibFile(token: string) {
  const content = {
    meta: { version: 1.0 },
    name: "Kapsul",
    description: "Piezas del inventario Kapsul",
    source: {
      type: "REST_API",
      api_version: "v1",
      root_url: `${window.location.origin}/api/kicad`,
      token,
      timeout_parts_seconds: 60,
      timeout_categories_seconds: 600,
    },
  };
  const blob = new Blob([JSON.stringify(content, null, 2)], { type: "application/json" });
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = "kapsul.kicad_httplib";
  a.click();
  URL.revokeObjectURL(a.href);
}

/** Biblioteca HTTP: tokens y archivo .kicad_httplib. */
export function HttpLibraryCard() {
  const toast = useToast();
  const qc = useQueryClient();
  const [name, setName] = useState("KiCad");
  const [created, setCreated] = useState<string | null>(null);
  const [error, setError] = useState("");
  const tokens = useQuery({ queryKey: ["api-tokens"], queryFn: async () => (await api.GET("/api/api-tokens")).data! });

  const create = async () => {
    setError("");
    try {
      const { data } = await api.POST("/api/api-tokens", { body: { name } });
      setCreated(data!.token);
      qc.invalidateQueries({ queryKey: ["api-tokens"] });
    } catch (e) {
      setError(errorMessage(e));
    }
  };

  const revoke = async (id: number, label: string) => {
    if (!confirm(`¿Revocar el token «${label}»? KiCad dejará de ver la biblioteca hasta que pongas otro.`)) return;
    try {
      await api.DELETE("/api/api-tokens/{token_id}", { params: { path: { token_id: id } } });
      qc.invalidateQueries({ queryKey: ["api-tokens"] });
      toast({ kind: "ok", message: "Token revocado" });
    } catch (e) {
      toast({ kind: "error", message: errorMessage(e) });
    }
  };

  return (
    <Card>
      <h3 className="mb-2 font-semibold">Biblioteca HTTP para KiCad</h3>
      <p className="mb-4 text-sm text-muted">
        Tus piezas aparecen en el selector de símbolos de KiCad con su footprint, valor, MPN y el campo{" "}
        <code className="font-mono">KAPSUL_ID</code>. Se muestran también las que tienen stock 0, con la cantidad en la
        descripción. El token solo permite consultar.
      </p>

      {created ? (
        <div className="mb-4 space-y-3 rounded-lg border-2 border-copper p-4">
          <p className="flex items-center gap-2 font-semibold">
            <KeyRound size={18} aria-hidden /> Token creado
          </p>
          <p className="text-sm">Descarga el archivo ahora: el token no se volverá a mostrar.</p>
          <code className="block rounded bg-bg p-2 font-mono text-xs break-all">{created}</code>
          <div className="flex flex-wrap gap-2">
            <Button onClick={() => httplibFile(created)}>
              <Download size={16} aria-hidden /> Descargar kapsul.kicad_httplib
            </Button>
            <Button variant="ghost" onClick={() => setCreated(null)}>
              Listo
            </Button>
          </div>
        </div>
      ) : (
        <div className="mb-4 flex flex-wrap items-end gap-2">
          <div className="min-w-48 flex-1">
            <Field label="Nombre del token" hint="Para reconocerlo, p. ej. «KiCad laptop»">
              <Input value={name} onChange={(e) => setName(e.target.value)} />
            </Field>
          </div>
          <Button onClick={create} disabled={!name.trim()} className="mb-6">
            <KeyRound size={16} aria-hidden /> Crear token y archivo
          </Button>
        </div>
      )}
      <ErrorMessage>{error}</ErrorMessage>

      {tokens.data && tokens.data.length > 0 && (
        <ul className="mb-4 divide-y divide-border rounded-lg border border-border">
          {tokens.data.map((t) => (
            <li key={t.id} className="flex items-center gap-3 px-3 py-2 text-sm">
              <KeyRound size={16} className="shrink-0 text-muted" aria-hidden />
              <div className="min-w-0 flex-1">
                <p className="font-semibold">{t.name}</p>
                <p className="text-xs text-muted">
                  <span className="font-mono">{t.prefix}…</span> · creado {dateTime(t.created_at)} ·{" "}
                  {t.last_used_at ? `usado ${dateTime(t.last_used_at)}` : "sin usar"}
                </p>
              </div>
              <Button variant="ghost" onClick={() => revoke(t.id, t.name)} aria-label={`Revocar ${t.name}`}>
                <Trash2 size={15} aria-hidden /> Revocar
              </Button>
            </li>
          ))}
        </ul>
      )}

      <details className="text-sm">
        <summary className="cursor-pointer font-semibold">Cómo agregarla en KiCad 10</summary>
        <ol className="mt-3 list-decimal space-y-2 pl-5 text-muted">
          <li>Guarda <code className="font-mono">kapsul.kicad_httplib</code> en una carpeta fija (p. ej. junto a tus bibliotecas).</li>
          <li>
            En KiCad: <span className="text-text">Preferencias → Administrar bibliotecas de símbolos</span>, pestaña{" "}
            <span className="text-text">Bibliotecas globales</span>.
          </li>
          <li>
            Agrega una fila: apodo <code className="font-mono">Kapsul</code>, ruta al archivo y formato{" "}
            <span className="text-text">HTTP</span>.
          </li>
          <li>
            En el esquemático, presiona <kbd className="rounded border border-border px-1">A</kbd> y busca en la biblioteca
            Kapsul por categoría o valor.
          </li>
          <li>
            KiCad necesita confiar en el certificado de Kapsul: instala el certificado raíz de Caddy en tu PC (ver README,
            «Certificado HTTPS»). En Fedora:{" "}
            <code className="font-mono">sudo trust anchor kapsul-root.crt</code>.
          </li>
        </ol>
      </details>
    </Card>
  );
}
