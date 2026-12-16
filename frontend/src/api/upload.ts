import { ApiError } from "./client";

/** Envía un formulario multipart (archivos) y devuelve el JSON, con los mismos errores que `api`. */
export async function postForm<T>(url: string, form: FormData): Promise<T> {
  let res: Response;
  try {
    res = await fetch(url, { method: "POST", body: form, credentials: "include" });
  } catch {
    throw new Error("network");
  }
  const body = await res.json().catch(() => ({}));
  if (!res.ok) {
    const detail = body.detail;
    throw new ApiError(res.status, typeof detail === "string" ? detail : "No se pudo importar el archivo");
  }
  return body as T;
}
