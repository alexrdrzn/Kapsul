import { useState, type FormEvent, type ReactNode } from "react";
import { api, ApiError } from "../api/client";
import { useAuth } from "../auth/AuthProvider";
import { Button, Card, ErrorMessage, Field, Input } from "../components/ui";

function AuthLayout({ title, subtitle, children }: { title: string; subtitle: string; children: ReactNode }) {
  return (
    <div className="flex min-h-full items-center justify-center p-4">
      <div className="w-full max-w-sm">
        <div className="mb-6 flex flex-col items-center text-center">
          <img src="/favicon.svg" alt="" className="mb-3 h-14 w-14" />
          <h1 className="text-2xl font-bold">{title}</h1>
          <p className="mt-1 text-sm text-muted">{subtitle}</p>
        </div>
        <Card>{children}</Card>
      </div>
    </div>
  );
}

function useSubmit(fn: () => Promise<void>) {
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const onSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      await fn();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "No se pudo conectar con el servidor");
    } finally {
      setBusy(false);
    }
  };
  return { error, busy, onSubmit };
}

export function LoginPage() {
  const { refresh } = useAuth();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const { error, busy, onSubmit } = useSubmit(async () => {
    await api.POST("/api/auth/login", { body: { username, password } });
    await refresh();
  });

  return (
    <AuthLayout title="Kapsul" subtitle="Inventario del taller">
      <form onSubmit={onSubmit} className="space-y-4">
        <Field label="Usuario">
          <Input autoFocus autoComplete="username" value={username} onChange={(e) => setUsername(e.target.value)} required />
        </Field>
        <Field label="Contraseña">
          <Input type="password" autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} required />
        </Field>
        <ErrorMessage>{error}</ErrorMessage>
        <Button type="submit" className="w-full" disabled={busy}>
          {busy ? "Entrando…" : "Entrar"}
        </Button>
      </form>
    </AuthLayout>
  );
}

export function SetupPage() {
  const { refresh } = useAuth();
  const [form, setForm] = useState({ username: "", display_name: "", password: "", confirm: "" });
  const set = (k: keyof typeof form) => (e: React.ChangeEvent<HTMLInputElement>) => setForm({ ...form, [k]: e.target.value });

  const { error, busy, onSubmit } = useSubmit(async () => {
    if (form.password !== form.confirm) throw new ApiError(400, "Las contraseñas no coinciden");
    await api.POST("/api/auth/setup", {
      body: { username: form.username, display_name: form.display_name, password: form.password },
    });
    await refresh();
  });

  return (
    <AuthLayout title="Bienvenido a Kapsul" subtitle="Crea la cuenta de administrador para empezar">
      <form onSubmit={onSubmit} className="space-y-4">
        <Field label="Nombre" hint="Cómo te mostrará la aplicación">
          <Input autoFocus value={form.display_name} onChange={set("display_name")} required />
        </Field>
        <Field label="Usuario" hint="Letras, números, punto, guion y guion bajo">
          <Input autoComplete="username" value={form.username} onChange={set("username")} pattern="[A-Za-z0-9_.\-]{3,50}" required />
        </Field>
        <Field label="Contraseña" hint="Mínimo 8 caracteres">
          <Input type="password" autoComplete="new-password" minLength={8} value={form.password} onChange={set("password")} required />
        </Field>
        <Field label="Repite la contraseña">
          <Input type="password" autoComplete="new-password" minLength={8} value={form.confirm} onChange={set("confirm")} required />
        </Field>
        <ErrorMessage>{error}</ErrorMessage>
        <Button type="submit" className="w-full" disabled={busy}>
          {busy ? "Creando…" : "Crear cuenta"}
        </Button>
      </form>
    </AuthLayout>
  );
}
