import clsx from "clsx";
import { Boxes, FolderKanban, Home, LogOut, MapPin, PackagePlus, ScanLine, Settings, Users } from "lucide-react";
import { NavLink, Outlet } from "react-router";
import { useAuth } from "../auth/AuthProvider";

const NAV = [
  { to: "/", label: "Inicio", icon: Home, end: true },
  { to: "/inventario", label: "Inventario", icon: Boxes },
  { to: "/ingreso", label: "Ingreso", icon: PackagePlus },
  { to: "/ubicaciones", label: "Ubicaciones", icon: MapPin },
  { to: "/proyectos", label: "Proyectos", icon: FolderKanban },
];

function Logo() {
  return (
    <div className="flex items-center gap-2 px-2">
      <img src="/favicon.svg" alt="" className="h-8 w-8" />
      <span className="text-lg font-bold tracking-tight">Kapsul</span>
    </div>
  );
}

export function AppShell() {
  const { user, can, logout } = useAuth();

  const linkClass = ({ isActive }: { isActive: boolean }) =>
    clsx(
      "flex items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium",
      // Activo: barra lateral cobre + negrita + fondo (no solo color).
      isActive ? "bg-surface-2 font-bold text-text shadow-[inset_3px_0_0_var(--color-copper)]" : "text-muted hover:bg-surface-2 hover:text-text",
    );

  return (
    <div className="flex h-full">
      {/* Barra lateral (escritorio) */}
      <aside className="hidden w-60 shrink-0 flex-col border-r border-border bg-surface p-3 md:flex">
        <Logo />
        <NavLink
          to="/escanear"
          className="mt-5 flex items-center justify-center gap-2 rounded-lg bg-copper px-3 py-2.5 text-sm font-bold text-black hover:brightness-110"
        >
          <ScanLine size={18} /> Escanear
        </NavLink>
        <nav className="mt-4 flex flex-col gap-1">
          {NAV.map(({ to, label, icon: Icon, end }) => (
            <NavLink key={to} to={to} end={end} className={linkClass}>
              <Icon size={18} /> {label}
            </NavLink>
          ))}
        </nav>
        <div className="mt-auto flex flex-col gap-1 border-t border-border pt-3">
          {can("user.manage") && (
            <NavLink to="/usuarios" className={linkClass}>
              <Users size={18} /> Usuarios
            </NavLink>
          )}
          <NavLink to="/ajustes" className={linkClass}>
            <Settings size={18} /> Ajustes
          </NavLink>
          <div className="flex items-center justify-between px-3 py-2">
            <div className="min-w-0">
              <p className="truncate text-sm font-semibold">{user?.display_name}</p>
              <p className="text-xs text-muted">{user?.role.name}</p>
            </div>
            <button onClick={logout} title="Cerrar sesión" className="rounded p-1.5 text-muted hover:bg-surface-2 hover:text-text">
              <LogOut size={18} />
            </button>
          </div>
        </div>
      </aside>

      <main className="flex-1 overflow-y-auto px-4 pt-6 pb-28 md:px-8 md:pb-8">
        <div className="mx-auto max-w-6xl">
          <Outlet />
        </div>
      </main>

      {/* Barra inferior (móvil) con Escanear al centro */}
      <nav className="fixed inset-x-0 bottom-0 z-10 grid grid-cols-5 border-t border-border bg-surface pb-[env(safe-area-inset-bottom)] md:hidden">
        {[NAV[0], NAV[1]].map(({ to, label, icon: Icon, end }) => (
          <MobileLink key={to} to={to} label={label} end={end}>
            <Icon size={22} />
          </MobileLink>
        ))}
        <NavLink to="/escanear" className="flex items-center justify-center" aria-label="Escanear">
          <span className="-mt-6 flex h-16 w-16 items-center justify-center rounded-full border-4 border-bg bg-copper text-black shadow-lg">
            <ScanLine size={28} />
          </span>
        </NavLink>
        <MobileLink to="/ubicaciones" label="Ubicaciones">
          <MapPin size={22} />
        </MobileLink>
        <MobileLink to="/ajustes" label="Más">
          <Settings size={22} />
        </MobileLink>
      </nav>
    </div>
  );
}

function MobileLink({ to, label, end, children }: { to: string; label: string; end?: boolean; children: React.ReactNode }) {
  return (
    <NavLink
      to={to}
      end={end}
      className={({ isActive }) =>
        clsx("flex flex-col items-center gap-0.5 py-2 text-[11px]", isActive ? "font-bold text-text" : "text-muted")
      }
    >
      {({ isActive }) => (
        <>
          {children}
          <span className={clsx(isActive && "underline decoration-copper decoration-2 underline-offset-4")}>{label}</span>
        </>
      )}
    </NavLink>
  );
}
