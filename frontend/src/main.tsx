import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { createBrowserRouter, RouterProvider } from "react-router";
import { AuthProvider, useAuth } from "./auth/AuthProvider";
import "./index.css";
import { AppShell } from "./layout/AppShell";
import { LoginPage, SetupPage } from "./pages/AuthPages";
import { HomePage } from "./pages/HomePage";
import { InventoryPage } from "./pages/InventoryPage";
import { PlaceholderPage } from "./pages/PlaceholderPage";
import { SettingsPage } from "./pages/SettingsPage";
import { UsersPage } from "./pages/UsersPage";

const queryClient = new QueryClient({
  defaultOptions: { queries: { staleTime: 30_000, refetchOnWindowFocus: false } },
});

const router = createBrowserRouter([
  {
    element: <AppShell />,
    children: [
      { index: true, element: <HomePage /> },
      { path: "inventario", element: <InventoryPage /> },
      { path: "inventario/nuevo", element: <PlaceholderPage title="Nuevo ingreso" text="Disponible en la fase 1." /> },
      { path: "ubicaciones", element: <PlaceholderPage title="Ubicaciones" text="El mapa del ORG-64 y de la caja HDX llega en la fase 1." /> },
      { path: "proyectos", element: <PlaceholderPage title="Proyectos" text="Importación de proyectos de KiCad en la fase 2." /> },
      { path: "escanear", element: <PlaceholderPage title="Escanear" text="El escáner QR llega en la fase 1." /> },
      { path: "usuarios", element: <UsersPage /> },
      { path: "ajustes", element: <SettingsPage /> },
      { path: "*", element: <PlaceholderPage title="No encontrado" text="Esta página no existe." /> },
    ],
  },
]);

/** Decide qué mostrar: configuración inicial, inicio de sesión o la aplicación. */
function Gate() {
  const { loading, needsSetup, user } = useAuth();
  if (loading) return <div className="flex h-full items-center justify-center text-muted">Cargando…</div>;
  if (needsSetup) return <SetupPage />;
  if (!user) return <LoginPage />;
  return <RouterProvider router={router} />;
}

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <QueryClientProvider client={queryClient}>
      <AuthProvider>
        <Gate />
      </AuthProvider>
    </QueryClientProvider>
  </StrictMode>,
);
