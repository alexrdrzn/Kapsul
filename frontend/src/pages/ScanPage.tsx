import { CameraOff, Keyboard, ScanLine } from "lucide-react";
import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import { Link, useNavigate, useParams } from "react-router";
import { api, ApiError } from "../api/client";
import { Button, Card, ErrorMessage, Input, PageHeader, Spinner } from "../components/ui";
import { createDetector } from "../lib/scanner";

/** Convierte lo escaneado en una ruta de la app, o lanza error si no se reconoce. */
async function resolveCode(code: string): Promise<string> {
  const r = (await api.GET("/api/scan/resolve", { params: { query: { code } } })).data!;
  return r.kind === "lot" ? `/lotes/${r.id}` : r.kind === "part" ? `/piezas/${r.id}` : `/ubicaciones/${r.id}`;
}

export function ScanPage() {
  const navigate = useNavigate();
  const video = useRef<HTMLVideoElement>(null);
  const [status, setStatus] = useState<"starting" | "scanning" | "error">("starting");
  const [cameraError, setCameraError] = useState("");
  const [unknown, setUnknown] = useState<string | null>(null);
  const [manual, setManual] = useState("");
  const busy = useRef(false);
  const lastCode = useRef("");

  const handle = useCallback(
    async (code: string) => {
      if (busy.current || code === lastCode.current) return;
      busy.current = true;
      lastCode.current = code;
      try {
        const path = await resolveCode(code);
        navigator.vibrate?.(60);
        navigate(path);
      } catch (e) {
        if (e instanceof ApiError && e.status === 404) setUnknown(code);
        else setCameraError("No se pudo consultar el servidor");
      } finally {
        busy.current = false;
      }
    },
    [navigate],
  );

  useEffect(() => {
    let stream: MediaStream | null = null;
    let stopped = false;
    let timer: number | undefined;

    (async () => {
      if (!window.isSecureContext || !navigator.mediaDevices?.getUserMedia) {
        setStatus("error");
        setCameraError("La cámara solo funciona con HTTPS. Abre Kapsul con https:// o escribe el código abajo.");
        return;
      }
      try {
        stream = await navigator.mediaDevices.getUserMedia({
          video: { facingMode: { ideal: "environment" }, width: { ideal: 1280 } },
          audio: false,
        });
        if (stopped) return stream.getTracks().forEach((t) => t.stop());
        video.current!.srcObject = stream;
        await video.current!.play();
        const detect = await createDetector();
        setStatus("scanning");
        const loop = async () => {
          if (stopped) return;
          try {
            const code = video.current && (await detect(video.current));
            if (code) await handle(code);
          } catch {
            /* fotograma ilegible: seguimos */
          }
          timer = window.setTimeout(loop, 200);
        };
        loop();
      } catch {
        setStatus("error");
        setCameraError("No se pudo abrir la cámara. Revisa el permiso del navegador.");
      }
    })();

    return () => {
      stopped = true;
      clearTimeout(timer);
      stream?.getTracks().forEach((t) => t.stop());
    };
  }, [handle]);

  const submitManual = (e: FormEvent) => {
    e.preventDefault();
    lastCode.current = "";
    if (manual.trim()) handle(manual.trim());
  };

  return (
    <>
      <PageHeader title="Escanear" subtitle="Apunta al QR de un lote, una pieza o una ubicación." />
      <div className="relative mb-4 aspect-[3/4] w-full overflow-hidden rounded-2xl border border-border bg-black sm:aspect-video">
        <video ref={video} playsInline muted className="h-full w-full object-cover" />
        {status === "scanning" && (
          <div className="pointer-events-none absolute inset-0 flex items-center justify-center">
            <div className="h-56 w-56 rounded-2xl border-4 border-copper shadow-[0_0_0_9999px_rgba(0,0,0,0.35)]" />
          </div>
        )}
        {status === "starting" && (
          <div className="absolute inset-0 flex items-center justify-center">
            <Spinner label="Abriendo cámara…" />
          </div>
        )}
        {status === "error" && (
          <div className="absolute inset-0 flex flex-col items-center justify-center gap-2 p-6 text-center">
            <CameraOff size={32} className="text-muted" />
            <p className="text-sm">{cameraError}</p>
          </div>
        )}
        {status === "scanning" && (
          <p className="absolute inset-x-0 bottom-3 flex items-center justify-center gap-2 text-sm font-semibold">
            <ScanLine size={16} /> Buscando código…
          </p>
        )}
      </div>

      {unknown && (
        <Card className="mb-4">
          <p className="mb-2 text-sm">
            ✕ No reconozco el código <span className="font-mono break-all">{unknown}</span>.
          </p>
          <div className="flex flex-wrap gap-2">
            <Link to={`/inventario?q=${encodeURIComponent(unknown)}`}>
              <Button variant="secondary">Buscar en el inventario</Button>
            </Link>
            <Button variant="ghost" onClick={() => ((lastCode.current = ""), setUnknown(null))}>
              Seguir escaneando
            </Button>
          </div>
        </Card>
      )}

      <form onSubmit={submitManual} className="flex gap-2">
        <div className="relative flex-1">
          <Keyboard className="pointer-events-none absolute top-1/2 left-3 -translate-y-1/2 text-muted" size={18} />
          <Input value={manual} onChange={(e) => setManual(e.target.value)} placeholder="O escribe el código: L-000123, ORG-A3…" className="pl-10 font-mono" />
        </div>
        <Button type="submit">Ir</Button>
      </form>
    </>
  );
}

/** Rutas cortas de los QR: /l/L-000123, /u/ORG-A3, /p/P-000001. */
export function ResolvePage({ kind }: { kind: "l" | "u" | "p" }) {
  const { code = "" } = useParams();
  const navigate = useNavigate();
  const [error, setError] = useState("");
  useEffect(() => {
    resolveCode(`/${kind}/${code}`)
      .then((path) => navigate(path, { replace: true }))
      .catch((e) => setError(e instanceof ApiError ? e.message : "Error"));
  }, [kind, code, navigate]);
  return error ? <ErrorMessage>{error}</ErrorMessage> : <Spinner />;
}
