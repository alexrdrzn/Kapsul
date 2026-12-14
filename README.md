# Kapsul

Inventario autoalojado de componentes electrónicos para el taller, pensado
alrededor de **KiCad 10**: fotos, footprints, modelos 3D, lotes por compra,
ubicaciones con código QR, consumo y devolución de piezas, usuarios con roles.

Diseñado para ser **accesible con deuteranopia**: el color nunca es la única
pista; siempre hay letra, forma, ícono o textura.

> Estado: **fase 0** (base del proyecto). Ver [docs/PLAN.md](docs/PLAN.md) para el
> diseño completo y la hoja de ruta.

## Stack

- **Backend:** Python · FastAPI · SQLAlchemy 2 · Alembic · PostgreSQL 16
- **Frontend:** React · Vite · TypeScript · Tailwind CSS
- **Despliegue:** Docker Compose + Caddy (HTTPS)

## Instalación en Proxmox

Recomendado: una **VM Debian 12** con 2 vCPU, 2 GB de RAM y 20 GB de disco.
(También funciona en un LXC sin privilegios con `nesting=1`, pero Docker dentro
de LXC da problemas de vez en cuando con las actualizaciones.)

1. Instala Docker en la VM:

   ```bash
   curl -fsSL https://get.docker.com | sh
   ```

2. Clona el repositorio y crea tu `.env`:

   ```bash
   git clone https://github.com/alexrdrzn/kapsul.git && cd kapsul
   ```

   ```bash
   cp .env.example .env
   ```

   Edita `.env`: pon una contraseña larga en `POSTGRES_PASSWORD` y en
   `KAPSUL_HOST` el nombre con el que entrarás (p. ej. `kapsul.lan`).

3. Haz que ese nombre apunte a la IP de la VM (en tu router, Pi-hole, AdGuard o
   el `hosts` de cada equipo).

4. Arranca:

   ```bash
   docker compose up -d --build
   ```

5. Abre `https://kapsul.lan` y crea la cuenta de administrador.

### Certificado HTTPS

El HTTPS es obligatorio: sin él, el navegador no deja usar la cámara para
escanear códigos.

**Opción A — CA interna de Caddy (por defecto).** Caddy genera su propio
certificado. Instala su certificado raíz una vez en cada dispositivo
(computadora y celular) para que el navegador lo acepte:

```bash
docker compose cp caddy:/data/caddy/pki/authorities/local/root.crt ./kapsul-root.crt
```

**Opción B — Tailscale.** Si la VM está en tu tailnet con HTTPS activado,
`tailscale cert <nombre>.<tailnet>.ts.net` te da un certificado real, válido en
todos tus dispositivos sin instalar nada. Cambia `tls internal` en
`deploy/Caddyfile` por la ruta del certificado y la llave.

### Respaldos

```bash
docker compose exec db pg_dump -U kapsul kapsul | gzip > kapsul-$(date +%F).sql.gz
```

Respalda también el volumen `files` (fotos, datasheets, modelos). Encima de eso,
Proxmox Backup Server sobre la VM completa.

### Comandos útiles

```bash
docker compose exec app python -m app.cli reset-password <usuario>
```

```bash
docker compose logs -f app
```

## Desarrollo

Requisitos: Python 3.12+, [uv](https://docs.astral.sh/uv/), Node 22, pnpm y un
PostgreSQL 16 local.

```bash
cd backend && uv sync && uv run alembic upgrade head && uv run uvicorn app.main:app --reload
```

```bash
cd frontend && pnpm install && pnpm dev
```

Abre `http://localhost:5173` (Vite redirige `/api` al backend).

### Pruebas y calidad

```bash
cd backend && uv run pytest && uv run ruff check . && uv run ruff format --check .
```

Las pruebas usan la base `kapsul_test` (cámbiala con `KAPSUL_TEST_DATABASE_URL`).

### Cambios en la API o en los modelos

El backend es la fuente de verdad. Tras cambiar modelos o rutas:

```bash
cd backend && uv run alembic revision --autogenerate -m "descripción"
```

```bash
cd backend && uv run python -m app.export_openapi && cd ../frontend && pnpm gen:api
```

## Estructura

```
backend/
  app/
    api/        rutas y dependencias (auth, permisos)
    core/       configuración, BD, seguridad, catálogo de permisos
    models/     modelos SQLAlchemy
    schemas/    esquemas Pydantic (entrada/salida de la API)
    services/   lógica de negocio
    seed/       datos iniciales (familias, categorías, encapsulados, proveedores)
  alembic/      migraciones
  tests/
frontend/
  src/
    api/        cliente tipado generado desde OpenAPI
    auth/       sesión y permisos
    components/ UI e insignias accesibles
    layout/     estructura (barra lateral / barra inferior móvil)
    pages/
deploy/         Caddyfile
docs/           plan y decisiones
```
