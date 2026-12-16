# Kapsul

Inventario autoalojado de componentes electrónicos para el taller, pensado
alrededor de **KiCad 10**: fotos, footprints, modelos 3D, lotes por compra,
ubicaciones con código QR, consumo y devolución de piezas, usuarios con roles.

Diseñado para ser **accesible con deuteranopia**: el color nunca es la única
pista; siempre hay letra, forma, ícono o textura.

> Estado: **fase 2** (MVP + KiCad). Ver [docs/PLAN.md](docs/PLAN.md) para el
> diseño completo y la hoja de ruta.

## Qué hace hoy

- **Catálogo:** piezas con parámetros por categoría (escribe `10k`, `4k7`, `100n`,
  `2,2u`), encapsulado SMD/THT, MPN, fabricante, fotos (también desde la cámara del
  celular), datasheets y archivos, y aviso de posibles duplicados mientras escribes.
- **Lotes:** cada compra es un lote con fecha, proveedor, precio, ubicación y
  caducidad opcional. Consumir toma primero lo más viejo (FIFO).
- **Movimientos:** ingreso, consumo, devolución, ajuste de conteo, traslado y baja.
  Todo queda en el historial y cualquier operación se puede **deshacer**.
- **Ubicaciones:** árbol libre (taller › caja › cajón) y generador de cuadrícula
  (p. ej. 8 × 8 para el ORG‑64, códigos `ORG-A1`…) con mapa visual.
- **Etiquetas QR** en PDF para Brother QL (12, 29 y 62 mm) o A4 adhesiva.
- **Escáner:** lee los QR de Kapsul con la cámara (o escribe el código a mano).
- **KiCad:** vista del símbolo y del footprint de cada pieza, visor 3D del modelo
  STEP, selector con búsqueda en las bibliotecas oficiales y **biblioteca HTTP**
  para elegir tus piezas desde el esquemático (ver abajo).
- **Proyectos:** sube el esquemático (`.kicad_sch`) o un CSV de BOM y ve qué
  tienes, qué falta y para cuántas placas alcanza; descarga los faltantes en CSV
  y descuenta todo de un golpe al **armar** (también se puede deshacer).

## Primeros pasos

1. Crea la cuenta de administrador (la primera vez que abres Kapsul).
2. **Ubicaciones → Nueva ubicación** para tu organizador y luego **Cuadrícula**.
3. **Ingreso**: busca la pieza (o créala) y registra la compra.
4. **Etiquetas**: imprime las de lotes y cajones; pégalas y escanéalas con el celular.
5. **Ajustes → KiCad → Sincronizar ahora** para descargar las bibliotecas de
   KiCad (unos 70 MB, alrededor de un minuto).

## KiCad

### Biblioteca HTTP

Tus piezas aparecen en el selector de símbolos de KiCad 10 con footprint, valor,
MPN, datasheet y el campo `KAPSUL_ID`. También las que tienen stock 0 (la
cantidad va en la descripción), así nunca te bloquea mientras diseñas.

1. En Kapsul: **Ajustes → KiCad → Crear token y archivo** y descarga
   `kapsul.kicad_httplib`. El token es de solo lectura y no se vuelve a mostrar.
2. Guarda el archivo en una carpeta fija.
3. En KiCad: **Preferencias → Administrar bibliotecas de símbolos**, agrega una
   fila con apodo `Kapsul`, la ruta al archivo y formato **HTTP**.
4. KiCad debe confiar en el certificado de Kapsul. Con la CA interna de Caddy,
   instala el certificado raíz (ver [Certificado HTTPS](#certificado-https)); en
   Fedora:

   ```bash
   sudo trust anchor kapsul-root.crt
   ```

### Proyectos y coincidencias

Kapsul busca la pieza de cada línea así: campo `KAPSUL_ID` del símbolo (lo pone
la biblioteca HTTP) → campo `MPN` → valor + footprint para pasivos (`10k`,
`4k7`, `100nF`…). Lo que no encuentre lo eliges a mano y se recuerda al
reimportar.

### Bibliotecas sin internet

Si prefieres no descargarlas, monta una copia de las bibliotecas
(`symbols/` y `footprints/`, y opcionalmente `3dmodels/`) en el contenedor y
apunta `KAPSUL_KICAD_LIBRARY_DIR` a esa carpeta.

## Stack

- **Backend:** Python · FastAPI · SQLAlchemy 2 · Alembic · PostgreSQL 16
- **Frontend:** React · Vite · TypeScript · Tailwind CSS · three.js (visor 3D)
- **Despliegue:** Docker Compose + Caddy (HTTPS)

Los modelos STEP se convierten en el navegador con
[occt-import-js](https://github.com/kovacsv/occt-import-js) (OpenCascade,
LGPL-2.1), que se distribuye sin modificar como archivo WebAssembly aparte.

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

```bash
docker compose exec app python -m app.cli kicad-sync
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
