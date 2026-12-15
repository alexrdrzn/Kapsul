import createClient, { type Middleware } from "openapi-fetch";
import type { components, paths } from "./schema";

export type Schemas = components["schemas"];

/** Error con el mensaje en español que manda el backend (campo `detail`). */
export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
    /** Errores por campo (p. ej. parámetros con valores inválidos). */
    public fields: Record<string, string> = {},
  ) {
    super(message);
  }
}

function parseDetail(detail: unknown): { message: string; fields: Record<string, string> } {
  if (typeof detail === "string") return { message: detail, fields: {} };
  if (detail && typeof detail === "object" && "message" in detail) {
    const d = detail as { message: string; fields?: Record<string, string> };
    return { message: d.message, fields: d.fields ?? {} };
  }
  if (Array.isArray(detail)) return { message: "Revisa los datos del formulario", fields: {} };
  return { message: "Ocurrió un error inesperado", fields: {} };
}

export function errorMessage(e: unknown): string {
  if (e instanceof ApiError) return e.message;
  return "No se pudo conectar con el servidor";
}

const throwOnError: Middleware = {
  async onResponse({ response }) {
    if (!response.ok) {
      const body = await response
        .clone()
        .json()
        .catch(() => ({}));
      const { message, fields } = parseDetail(body.detail);
      throw new ApiError(response.status, message, fields);
    }
    return response;
  },
};

// La web usa la cookie de sesión. Las apps (Android/escritorio) usarán Bearer.
export const api = createClient<paths>({ baseUrl: "/", credentials: "include" });
api.use(throwOnError);
