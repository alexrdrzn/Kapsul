import { useQuery, useQueryClient } from "@tanstack/react-query";
import { createContext, useContext, type ReactNode } from "react";
import { api, ApiError, type Schemas } from "../api/client";

type Me = Schemas["MeOut"];

interface AuthState {
  user: Me | null;
  loading: boolean;
  needsSetup: boolean;
  can: (perm: string) => boolean;
  refresh: () => Promise<void>;
  logout: () => Promise<void>;
}

const AuthContext = createContext<AuthState | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const qc = useQueryClient();

  const setup = useQuery({
    queryKey: ["setup"],
    queryFn: async () => (await api.GET("/api/auth/setup")).data!,
  });

  const me = useQuery({
    queryKey: ["me"],
    enabled: setup.data?.needs_setup === false,
    retry: false,
    queryFn: async () => {
      try {
        return (await api.GET("/api/auth/me")).data!;
      } catch (e) {
        if (e instanceof ApiError && e.status === 401) return null;
        throw e;
      }
    },
  });

  const user = me.data ?? null;
  const value: AuthState = {
    user,
    loading: setup.isLoading || (setup.data?.needs_setup === false && me.isLoading),
    needsSetup: setup.data?.needs_setup ?? false,
    can: (perm) => user?.permissions.includes(perm) ?? false,
    refresh: async () => {
      await qc.invalidateQueries({ queryKey: ["setup"] });
      await qc.invalidateQueries({ queryKey: ["me"] });
    },
    logout: async () => {
      await api.POST("/api/auth/logout");
      // Borra los datos del usuario anterior y deja la sesión vacía.
      qc.removeQueries({ predicate: (q) => q.queryKey[0] !== "me" && q.queryKey[0] !== "setup" });
      qc.setQueryData(["me"], null);
    },
  };

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthState {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth fuera de AuthProvider");
  return ctx;
}
