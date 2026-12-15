import { categoryTree, useCategories, useLocations, usePackages, useSuppliers } from "../api/hooks";
import { Select } from "./ui";

type SelectProps = Omit<React.SelectHTMLAttributes<HTMLSelectElement>, "value" | "onChange">;

export function CategorySelect({
  value,
  onChange,
  emptyLabel,
  ...props
}: SelectProps & { value: number | null; onChange: (id: number | null) => void; emptyLabel?: string }) {
  const { data = [] } = useCategories();
  return (
    <Select value={value ?? ""} onChange={(e) => onChange(e.target.value ? Number(e.target.value) : null)} {...props}>
      {emptyLabel !== undefined && <option value="">{emptyLabel}</option>}
      {categoryTree(data).map(({ category, depth }) => (
        <option key={category.id} value={category.id}>
          {"   ".repeat(depth)}
          {category.ref_prefix ? `${category.ref_prefix} · ` : ""}
          {category.name}
        </option>
      ))}
    </Select>
  );
}

export function PackageSelect({
  value,
  onChange,
  ...props
}: SelectProps & { value: number | null; onChange: (id: number | null) => void }) {
  const { data = [] } = usePackages();
  const groups = [
    ["smd", "SMD"],
    ["tht", "THT"],
    ["other", "Otros"],
  ] as const;
  return (
    <Select value={value ?? ""} onChange={(e) => onChange(e.target.value ? Number(e.target.value) : null)} {...props}>
      <option value="">— Sin encapsulado —</option>
      {groups.map(([key, label]) => (
        <optgroup key={key} label={label}>
          {data
            .filter((p) => p.mounting === key)
            .map((p) => (
              <option key={p.id} value={p.id}>
                {p.name}
              </option>
            ))}
        </optgroup>
      ))}
    </Select>
  );
}

export function SupplierSelect({
  value,
  onChange,
  ...props
}: SelectProps & { value: number | null; onChange: (id: number | null) => void }) {
  const { data = [] } = useSuppliers();
  return (
    <Select value={value ?? ""} onChange={(e) => onChange(e.target.value ? Number(e.target.value) : null)} {...props}>
      <option value="">— Sin proveedor —</option>
      {data.map((s) => (
        <option key={s.id} value={s.id}>
          {s.name}
        </option>
      ))}
    </Select>
  );
}

export function LocationSelect({
  value,
  onChange,
  emptyLabel = "— Sin ubicación —",
  ...props
}: SelectProps & { value: number | null; onChange: (id: number | null) => void; emptyLabel?: string }) {
  const { data = [] } = useLocations();
  const sorted = [...data].sort((a, b) => a.path.localeCompare(b.path, "es", { numeric: true }));
  return (
    <Select value={value ?? ""} onChange={(e) => onChange(e.target.value ? Number(e.target.value) : null)} {...props}>
      <option value="">{emptyLabel}</option>
      {sorted.map((l) => (
        <option key={l.id} value={l.id}>
          {l.path} ({l.code})
        </option>
      ))}
    </Select>
  );
}
