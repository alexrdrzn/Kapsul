import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { UserPlus } from "lucide-react";
import { useState, type FormEvent } from "react";
import { api, ApiError } from "../api/client";
import { useAuth } from "../auth/AuthProvider";
import { Button, Card, ErrorMessage, Field, Input, PageHeader, Select } from "../components/ui";

export function UsersPage() {
  const qc = useQueryClient();
  const { user: me } = useAuth();
  const users = useQuery({ queryKey: ["users"], queryFn: async () => (await api.GET("/api/users")).data! });
  const roles = useQuery({ queryKey: ["roles"], queryFn: async () => (await api.GET("/api/roles")).data! });
  const [showForm, setShowForm] = useState(false);
  const [error, setError] = useState("");

  const toggleActive = useMutation({
    mutationFn: async ({ id, is_active }: { id: number; is_active: boolean }) =>
      api.PATCH("/api/users/{user_id}", { params: { path: { user_id: id } }, body: { is_active } }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["users"] }),
    onError: (e) => setError(e instanceof ApiError ? e.message : "Error"),
  });

  return (
    <>
      <PageHeader
        title="Usuarios"
        subtitle="Cuentas y roles con acceso a Kapsul"
        actions={
          <Button onClick={() => setShowForm((v) => !v)}>
            <UserPlus size={18} /> Nuevo usuario
          </Button>
        }
      />
      {showForm && roles.data && <NewUserForm roles={roles.data} onDone={() => setShowForm(false)} />}
      <ErrorMessage>{error}</ErrorMessage>
      <Card className="mt-4 overflow-x-auto p-0">
        <table className="w-full text-sm">
          <thead className="border-b border-border text-left text-muted">
            <tr>
              <th className="px-4 py-3 font-medium">Nombre</th>
              <th className="px-4 py-3 font-medium">Usuario</th>
              <th className="px-4 py-3 font-medium">Rol</th>
              <th className="px-4 py-3 font-medium">Estado</th>
              <th className="px-4 py-3" />
            </tr>
          </thead>
          <tbody>
            {users.data?.map((u) => (
              <tr key={u.id} className="border-b border-border last:border-0">
                <td className="px-4 py-3 font-medium">{u.display_name}</td>
                <td className="px-4 py-3 font-mono">{u.username}</td>
                <td className="px-4 py-3">{u.role.name}</td>
                <td className="px-4 py-3">{u.is_active ? "● Activo" : "○ Inactivo"}</td>
                <td className="px-4 py-3 text-right">
                  {u.id !== me?.id && (
                    <Button variant="ghost" onClick={() => toggleActive.mutate({ id: u.id, is_active: !u.is_active })}>
                      {u.is_active ? "Desactivar" : "Activar"}
                    </Button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </Card>
    </>
  );
}

function NewUserForm({ roles, onDone }: { roles: { id: number; name: string; description: string }[]; onDone: () => void }) {
  const qc = useQueryClient();
  const [form, setForm] = useState({
    username: "",
    display_name: "",
    password: "",
    role_id: roles.find((r) => r.name === "operador")?.id ?? roles[0].id,
  });
  const [error, setError] = useState("");

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setError("");
    try {
      await api.POST("/api/users", { body: form });
      await qc.invalidateQueries({ queryKey: ["users"] });
      onDone();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Error");
    }
  };

  return (
    <Card className="mb-4">
      <form onSubmit={submit} className="grid gap-4 sm:grid-cols-2">
        <Field label="Nombre">
          <Input value={form.display_name} onChange={(e) => setForm({ ...form, display_name: e.target.value })} required />
        </Field>
        <Field label="Usuario">
          <Input value={form.username} onChange={(e) => setForm({ ...form, username: e.target.value })} required />
        </Field>
        <Field label="Contraseña" hint="Mínimo 8 caracteres">
          <Input type="password" minLength={8} value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} required />
        </Field>
        <Field label="Rol">
          <Select value={form.role_id} onChange={(e) => setForm({ ...form, role_id: Number(e.target.value) })}>
            {roles.map((r) => (
              <option key={r.id} value={r.id}>
                {r.name} — {r.description}
              </option>
            ))}
          </Select>
        </Field>
        <div className="sm:col-span-2">
          <ErrorMessage>{error}</ErrorMessage>
        </div>
        <div className="flex gap-2 sm:col-span-2">
          <Button type="submit">Crear usuario</Button>
          <Button type="button" variant="secondary" onClick={onDone}>
            Cancelar
          </Button>
        </div>
      </form>
    </Card>
  );
}
