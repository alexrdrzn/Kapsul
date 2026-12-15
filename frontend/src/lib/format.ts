import type { Schemas } from "../api/client";

/** "50.000" → "50"; "10.250" → "10.25" */
export function qty(value: string | number): string {
  const n = typeof value === "number" ? value : Number(value);
  return n.toLocaleString("es-MX", { maximumFractionDigits: 3 });
}

export const UNIT_LABEL: Record<string, string> = { pcs: "pzas", m: "m", g: "g", ml: "ml" };

export function qtyUnit(value: string | number, unit: string): string {
  return `${qty(value)} ${UNIT_LABEL[unit] ?? unit}`;
}

export function money(value: string | number | null | undefined, currency = "MXN"): string {
  if (value === null || value === undefined) return "—";
  return Number(value).toLocaleString("es-MX", { style: "currency", currency, maximumFractionDigits: 4 });
}

export function date(value: string | null | undefined): string {
  if (!value) return "—";
  // Fechas "YYYY-MM-DD" sin zona horaria: se muestran tal cual.
  const d = value.length === 10 ? new Date(`${value}T12:00:00`) : new Date(value);
  return d.toLocaleDateString("es-MX", { day: "2-digit", month: "short", year: "numeric" });
}

export function dateTime(value: string): string {
  return new Date(value).toLocaleString("es-MX", { day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit" });
}

/** Días hasta una fecha (negativo = ya pasó). */
export function daysUntil(value: string): number {
  const target = new Date(`${value}T00:00:00`).getTime();
  const today = new Date(new Date().toDateString()).getTime();
  return Math.round((target - today) / 86_400_000);
}

export const MOVEMENT_LABEL: Record<Schemas["MovementKind"], string> = {
  intake: "Ingreso",
  consume: "Consumo",
  return: "Devolución",
  adjust: "Ajuste",
  transfer: "Traslado",
  scrap: "Baja",
};

export const SOURCE_LABEL: Record<Schemas["LotSource"], string> = {
  purchase: "Compra",
  sample: "Muestra",
  salvaged: "Recuperada",
  gift: "Regalo",
  unknown: "Desconocido",
};

export const LOCATION_KIND_LABEL: Record<Schemas["LocationKind"], string> = {
  room: "Habitación",
  cabinet: "Organizador / caja",
  drawer: "Cajón",
  bin: "Bandeja",
  compartment: "Compartimiento",
  other: "Otro",
};

export const LIFECYCLE_LABEL: Record<Schemas["Lifecycle"], string> = {
  active: "Activo",
  nrnd: "No recomendado (NRND)",
  obsolete: "Obsoleto",
  unknown: "Desconocido",
};
