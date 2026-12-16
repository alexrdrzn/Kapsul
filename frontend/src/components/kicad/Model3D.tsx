import occtimportjs from "occt-import-js";
import wasmUrl from "occt-import-js/dist/occt-import-js.wasm?url";
import { useEffect, useRef, useState } from "react";
import * as THREE from "three";
import { OrbitControls } from "three/examples/jsm/controls/OrbitControls.js";
/** Transformación del modelo según el footprint (mm y grados). */
type Transform = { offset: number[]; scale: number[]; rotate: number[] };

let occtPromise: ReturnType<typeof occtimportjs> | null = null;
const loadOcct = () => (occtPromise ??= occtimportjs({ locateFile: () => wasmUrl }));

/**
 * Visor de modelos STEP (los de las bibliotecas de KiCad). Arrastra para girar,
 * rueda o pellizco para acercar.
 */
export default function Model3D({ url, transform }: { url: string; transform?: Transform | null }) {
  const mount = useRef<HTMLDivElement>(null);
  const [state, setState] = useState<"loading" | "ready" | "error">("loading");
  const [message, setMessage] = useState("");

  useEffect(() => {
    const el = mount.current;
    if (!el) return;
    let disposed = false;
    const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
    renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    el.appendChild(renderer.domElement);

    const scene = new THREE.Scene();
    const camera = new THREE.PerspectiveCamera(35, 1, 0.1, 5000);
    camera.up.set(0, 0, 1); // KiCad: Z hacia arriba
    scene.add(new THREE.HemisphereLight(0xffffff, 0x404040, 2.2));
    const sun = new THREE.DirectionalLight(0xffffff, 2.2);
    sun.position.set(30, -40, 60);
    scene.add(sun);
    const controls = new OrbitControls(camera, renderer.domElement);
    controls.enableDamping = true;

    const resize = () => {
      const { clientWidth: w, clientHeight: h } = el;
      renderer.setSize(w, h);
      camera.aspect = w / Math.max(h, 1);
      camera.updateProjectionMatrix();
    };
    const observer = new ResizeObserver(resize);
    observer.observe(el);
    resize();

    let frame = 0;
    const loop = () => {
      frame = requestAnimationFrame(loop);
      controls.update();
      renderer.render(scene, camera);
    };
    loop();

    (async () => {
      try {
        const [occt, buffer] = await Promise.all([
          loadOcct(),
          fetch(url, { credentials: "include" }).then(async (r) => {
            if (!r.ok) {
              const body = await r.json().catch(() => ({}));
              throw new Error(body.detail || "No se pudo descargar el modelo");
            }
            return r.arrayBuffer();
          }),
        ]);
        if (disposed) return;
        const result = occt.ReadStepFile(new Uint8Array(buffer), null);
        if (!result.success || result.meshes.length === 0) throw new Error("El archivo STEP no se pudo leer");

        const group = new THREE.Group();
        for (const m of result.meshes) {
          const geometry = new THREE.BufferGeometry();
          geometry.setAttribute("position", new THREE.Float32BufferAttribute(m.attributes.position.array, 3));
          if (m.attributes.normal) geometry.setAttribute("normal", new THREE.Float32BufferAttribute(m.attributes.normal.array, 3));
          geometry.setIndex(m.index.array);
          if (!m.attributes.normal) geometry.computeVertexNormals();
          const color = m.color ? new THREE.Color(m.color[0], m.color[1], m.color[2]) : new THREE.Color(0x9aa5ad);
          const material = new THREE.MeshStandardMaterial({ color, metalness: 0.15, roughness: 0.6, side: THREE.DoubleSide });
          group.add(new THREE.Mesh(geometry, material));
        }
        if (transform) {
          const [sx, sy, sz] = transform.scale;
          group.scale.set(sx || 1, sy || 1, sz || 1);
          const [rx, ry, rz] = transform.rotate.map((d) => (-d * Math.PI) / 180);
          group.rotation.set(rx, ry, rz);
          const [ox, oy, oz] = transform.offset;
          group.position.set(ox, oy, oz);
        }
        scene.add(group);

        // Placa de referencia (1.6 mm) bajo el componente.
        const box = new THREE.Box3().setFromObject(group);
        const size = box.getSize(new THREE.Vector3());
        const center = box.getCenter(new THREE.Vector3());
        const pad = Math.max(size.x, size.y) * 0.35 + 1;
        const board = new THREE.Mesh(
          new THREE.BoxGeometry(size.x + pad * 2, size.y + pad * 2, 1.6),
          new THREE.MeshStandardMaterial({ color: 0x1f3a2c, roughness: 0.9 }),
        );
        board.position.set(center.x, center.y, -0.8);
        scene.add(board);

        const radius = Math.max(size.length(), 2);
        camera.position.set(center.x + radius * 0.9, center.y - radius * 1.3, center.z + radius * 1.1);
        controls.target.copy(center);
        camera.near = radius / 100;
        camera.far = radius * 100;
        camera.updateProjectionMatrix();
        setState("ready");
      } catch (e) {
        if (disposed) return;
        setMessage(e instanceof Error ? e.message : "No se pudo mostrar el modelo");
        setState("error");
      }
    })();

    return () => {
      disposed = true;
      cancelAnimationFrame(frame);
      observer.disconnect();
      controls.dispose();
      scene.traverse((o) => {
        if (o instanceof THREE.Mesh) {
          o.geometry.dispose();
          (o.material as THREE.Material).dispose();
        }
      });
      renderer.dispose();
      el.removeChild(renderer.domElement);
    };
  }, [url, transform]);

  return (
    <div className="relative h-72 w-full overflow-hidden rounded-lg bg-bg md:h-96">
      <div ref={mount} className="absolute inset-0 touch-none" />
      {state === "loading" && (
        <p className="absolute inset-0 flex items-center justify-center text-sm text-muted">Cargando modelo 3D…</p>
      )}
      {state === "error" && (
        <p role="alert" className="absolute inset-0 flex items-center justify-center gap-2 p-4 text-center text-sm">
          <span aria-hidden className="font-bold">✕</span> {message}
        </p>
      )}
      {state === "ready" && (
        <p className="pointer-events-none absolute bottom-2 left-3 text-xs text-muted">Arrastra para girar · rueda para acercar</p>
      )}
    </div>
  );
}
