import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { createBrowserRouter, RouterProvider } from "react-router";
import { AuthProvider, useAuth } from "./auth/AuthProvider";
import { ToastProvider } from "./components/Toast";
import "./index.css";
import { AppShell } from "./layout/AppShell";
import { LoginPage, SetupPage } from "./pages/AuthPages";
import { HomePage } from "./pages/HomePage";
import { IntakePage } from "./pages/IntakePage";
import { InventoryPage } from "./pages/InventoryPage";
import { LabelsPage } from "./pages/LabelsPage";
import { LocationPage, LocationsPage } from "./pages/LocationsPage";
import { LotPage } from "./pages/LotPage";
import { PartFormPage } from "./pages/PartFormPage";
import { PartPage } from "./pages/PartPage";
import { PlaceholderPage } from "./pages/PlaceholderPage";
import { ProjectPage } from "./pages/ProjectPage";
import { ProjectsPage } from "./pages/ProjectsPage";
import { ResolvePage, ScanPage } from "./pages/ScanPage";
import { SettingsPage } from "./pages/SettingsPage";
import { UsersPage } from "./pages/UsersPage";

const queryClient = new QueryClient({
  defaultOptions: { queries: { staleTime: 15_000, refetchOnWindowFocus: false, retry: 1 } },
});

const router = createBrowserRouter([
  {
    element: <AppShell />,
    children: [
      { index: true, element: <HomePage /> },
      { path: "inventario", element: <InventoryPage /> },
      { path: "piezas/nueva", element: <PartFormPage /> },
      { path: "piezas/:id", element: <PartPage /> },
      { path: "piezas/:id/editar", element: <PartFormPage /> },
      { path: "lotes/:id", element: <LotPage /> },
      { path: "ingreso", element: <IntakePage /> },
      { path: "ubicaciones", element: <LocationsPage /> },
      { path: "ubicaciones/:id", element: <LocationPage /> },
      { path: "escanear", element: <ScanPage /> },
      { path: "etiquetas", element: <LabelsPage /> },
      // Rutas cortas de los códigos QR (no distinguen mayúsculas)
      { path: "l/:code", element: <ResolvePage kind="l" /> },
      { path: "u/:code", element: <ResolvePage kind="u" /> },
      { path: "p/:code", element: <ResolvePage kind="p" /> },
      { path: "proyectos", element: <ProjectsPage /> },
      { path: "proyectos/:id", element: <ProjectPage /> },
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
      <ToastProvider>
        <AuthProvider>
          <Gate />
        </AuthProvider>
      </ToastProvider>
    </QueryClientProvider>
  </StrictMode>,
);
