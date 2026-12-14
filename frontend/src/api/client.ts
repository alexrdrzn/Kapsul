import createClient, { type Middleware } from "openapi-fetch";
import type { components, paths } from "./schema";

export type Schemas = components["schemas"];

/** Error con el mensaje en español que manda el backend (campo `detail`). */
export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
  }
}

function detailMessage(detail: unknown): string {
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) return "Revisa los datos del formulario";
  return "Ocurrió un error inesperado";
}

const throwOnError: Middleware = {
  async onResponse({ response }) {
    if (!response.ok) {
      const body = await response
        .clone()
        .json()
        .catch(() => ({}));
      throw new ApiError(response.status, detailMessage(body.detail));
    }
    return response;
  },
};

// La web usa la cookie de sesión. Las apps (Android/escritorio) usarán Bearer.
export const api = createClient<paths>({ baseUrl: "/", credentials: "include" });
api.use(throwOnError);
