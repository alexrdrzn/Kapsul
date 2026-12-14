import { Boxes, PackagePlus, ScanLine } from "lucide-react";
import { Link } from "react-router";
import { useAuth } from "../auth/AuthProvider";
import { Card, PageHeader } from "../components/ui";

const ACTIONS = [
  { to: "/escanear", icon: ScanLine, title: "Escanear", text: "Lee el QR de un lote o ubicación" },
  { to: "/inventario", icon: Boxes, title: "Inventario", text: "Busca y consulta tus piezas" },
  { to: "/inventario/nuevo", icon: PackagePlus, title: "Nuevo ingreso", text: "Da de alta una compra" },
];

export function HomePage() {
  const { user } = useAuth();
  return (
    <>
      <PageHeader title={`Hola, ${user?.display_name}`} subtitle="Resumen de tu taller" />
      <div className="grid gap-4 sm:grid-cols-3">
        {ACTIONS.map(({ to, icon: Icon, title, text }) => (
          <Link key={to} to={to} className="group">
            <Card className="h-full transition-colors group-hover:border-copper">
              <Icon className="mb-3 text-copper" size={26} />
              <p className="font-semibold">{title}</p>
              <p className="text-sm text-muted">{text}</p>
            </Card>
          </Link>
        ))}
      </div>
      <Card className="mt-6">
        <p className="text-sm text-muted">
          Aquí aparecerán las piezas con stock bajo, los lotes por caducar y los últimos movimientos.
        </p>
      </Card>
    </>
  );
}
