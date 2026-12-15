/**
 * Lectura de códigos QR / Data Matrix / Code 128 desde la cámara.
 * Usa BarcodeDetector del navegador si existe (Chrome/Android) y si no, zxing-wasm
 * (el .wasm se sirve desde nuestro propio servidor, sin CDN).
 */
import wasmUrl from "zxing-wasm/reader/zxing_reader.wasm?url";

type Detector = (source: HTMLVideoElement) => Promise<string | null>;

interface NativeDetector {
  detect(source: CanvasImageSource): Promise<{ rawValue: string }[]>;
}
declare global {
  interface Window {
    BarcodeDetector?: {
      new (opts: { formats: string[] }): NativeDetector;
      getSupportedFormats(): Promise<string[]>;
    };
  }
}

export async function createDetector(): Promise<Detector> {
  if (window.BarcodeDetector) {
    const supported = await window.BarcodeDetector.getSupportedFormats();
    const formats = ["qr_code", "data_matrix", "code_128"].filter((f) => supported.includes(f));
    if (formats.includes("qr_code")) {
      const native = new window.BarcodeDetector({ formats });
      return async (video) => (await native.detect(video))[0]?.rawValue ?? null;
    }
  }
  const zxing = await import("zxing-wasm/reader");
  zxing.prepareZXingModule({ overrides: { locateFile: (path: string) => (path.endsWith(".wasm") ? wasmUrl : path) } });
  const canvas = document.createElement("canvas");
  const ctx = canvas.getContext("2d", { willReadFrequently: true })!;
  return async (video) => {
    if (!video.videoWidth) return null;
    // Se reduce la imagen para que sea rápido en celulares.
    const scale = Math.min(1, 960 / video.videoWidth);
    canvas.width = Math.round(video.videoWidth * scale);
    canvas.height = Math.round(video.videoHeight * scale);
    ctx.drawImage(video, 0, 0, canvas.width, canvas.height);
    const results = await zxing.readBarcodes(ctx.getImageData(0, 0, canvas.width, canvas.height), {
      formats: ["QRCode", "DataMatrix", "Code128"],
      tryHarder: true,
      maxNumberOfSymbols: 1,
    });
    return results[0]?.text || null;
  };
}
