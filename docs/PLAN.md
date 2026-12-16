# Kapsul — Plan del proyecto

Inventario autoalojado de componentes electrónicos para un taller casero,
pensado alrededor de **KiCad 10**. Web primero; después app Android (Capacitor)
y de escritorio (Tauri) usando el mismo frontend.

> Este documento recoge las decisiones tomadas. Si algo cambia, se actualiza aquí.

---

## 1. Principios

1. **Funcional antes que bonito**, pero visual e intuitivo.
2. **El color nunca es la única pista.** El usuario principal tiene
   **deuteranopia**: todo estado o tipo se distingue además por forma, letra,
   ícono o textura.
3. **El stock no se edita: se mueve.** La cantidad sale de un libro de
   movimientos; todo es auditable y reversible.
4. **Mínimos campos obligatorios.** Nombre, categoría y cantidad. Lo demás se
   completa después.
5. **KiCad es ciudadano de primera clase.** Símbolos, footprints, modelos 3D,
   biblioteca HTTP, BOMs y submódulos.
6. **Solo español** en la interfaz.

## 2. Stack

| Capa | Tecnología |
|---|---|
| Backend | Python 3.12+ · **FastAPI** · **SQLAlchemy 2.0** (síncrono, psycopg 3) · **Alembic** · Pydantic v2 |
| Base de datos | **PostgreSQL 16** (JSONB para parámetros, `pg_trgm` para búsqueda difusa) |
| Tareas de fondo | **Procrastinate** (cola sobre Postgres, sin Redis) — fase 2 |
| KiCad | `kicad-cli` 10 en el worker (footprint/símbolo → SVG), `sexpdata` para leer `.kicad_sch` y design blocks |
| 3D | STEP → GLB en el worker (OpenCascade vía `cadquery-ocp`), visor three.js |
| Etiquetas | PDF (A4) + `brother_ql` para Brother QL por red |
| Frontend | React + Vite + TypeScript + Tailwind v4 · TanStack Query · React Router |
| Contrato API | OpenAPI generado por FastAPI → tipos TS generados (`openapi-typescript`). **Python manda.** |
| Auth | Sesiones en BD. Cookie httpOnly (web) o `Authorization: Bearer` (Android/escritorio). Contraseñas con argon2 |
| Android / escritorio | Capacitor / Tauri — fase 5 |

### Despliegue (Proxmox)

```
VM Debian 12 (recomendado) o LXC sin privilegios con nesting=1
└── Docker Compose
    ├── caddy     → HTTPS (obligatorio: la cámara del navegador lo exige)
    ├── api       → FastAPI (sirve también el frontend compilado)
    ├── worker    → tareas de fondo (fase 2)
    └── db        → PostgreSQL 16
```

Acceso remoto solo por Tailscale/WireGuard. Respaldo diario: `pg_dump` + carpeta
de archivos, y Proxmox Backup Server encima.

## 3. Modelo de datos

```
Familia ─► Categoría (árbol) ─┐
                              ├─► PIEZA ──► LOTE ──► MOVIMIENTOS
Encapsulado ──────────────────┘      │        │
  (footprint + 3D por defecto)       │        └─► Ubicación (árbol)
Fabricante ──────────────────────────┘
Proveedor ──► enlaces de proveedor (SKU/URL) y lotes
Adjuntos: fotos, datasheets, footprints, modelos 3D
Auditoría: quién cambió qué y cuándo
```

### Entidades

| Entidad | Campos clave | Notas |
|---|---|---|
| **Familia** | nombre, color, filamento sugerido, orden | 6–7 familias, color pensado para deuteranopia |
| **Categoría** | padre, familia, nombre, **prefijo de referencia KiCad** (R, C, U…), ícono, símbolo KiCad por defecto, plantilla de parámetros | Árbol. La letra es la pista principal en bandejas y en la app |
| **Encapsulado** | nombre (0805, SOT-23, DIP-8), montaje (SMD/THT/otro), pines, **footprints por prefijo** (`{"R": "Resistor_SMD:R_0805…", "C": "Capacitor_SMD:C_0805…", "*": …}`), modelo 3D | Una resistencia 0805 y un capacitor 0805 usan footprints distintos; los footprints de KiCad ya traen su modelo 3D |
| **Fabricante** | nombre, web | |
| **Proveedor** | nombre, web, tipo | Sembrados: AliExpress, Mouser, DigiKey, LCSC, Tayda |
| **Ubicación** | padre, código corto, nombre, tipo, distribución (cuadrícula) | Árbol con códigos QR |
| **Pieza** | código `P-000123` (derivado del id), nombre, descripción, categoría, fabricante, MPN, encapsulado, overrides de footprint/símbolo, parámetros (JSONB normalizado a SI), ciclo de vida, unidad, stock mínimo, alerta activada, MSL, ESD, RoHS, notas, etiquetas | El precio y la fecha **no** viven aquí |
| **Lote** | código `L-000123` (derivado del id), pieza, ubicación, proveedor, fecha de compra, cantidad inicial, **cantidad actual (caché)**, precio unitario, moneda, pedido, origen (compra/muestra/recuperada/regalo), caducidad, fecha de apertura (MSL), aproximado, notas | Cada compra es un lote |
| **Movimiento** | lote, tipo, delta, ubicación origen/destino, proyecto, revierte a, usuario, nota, fecha | Nunca se borra; deshacer = movimiento inverso |
| **Adjunto** | pieza o encapsulado, tipo, archivo, mime, tamaño, sha256, principal | Datasheets se **descargan y guardan** |
| **Auditoría** | usuario, acción, entidad, id, diferencias, fecha | |

### Tipos de movimiento

| Tipo | Efecto |
|---|---|
| `intake` (ingreso) | Crea stock en un lote nuevo |
| `consume` (consumo) | Descuenta; por defecto FIFO (lote más antiguo); opcionalmente ligado a proyecto |
| `return` (devolución) | Regresa al lote de origen por defecto |
| `adjust` (ajuste) | Corrección por conteo físico |
| `transfer` (traslado) | Cambia la ubicación del lote |
| `scrap` (baja) | Dañadas o perdidas |

La cantidad caché del lote se actualiza en la **misma transacción** que el
movimiento y la BD impide que sea negativa.

### Unidades
`pcs` (piezas), `m` (cable), `g` (estaño), `ml` (flux, alcohol). Cantidades con
3 decimales.

### Parámetros
Plantilla por categoría (p. ej. resistencia: `resistance` Ω, `tolerance` %,
`power` W, `tcr` ppm/°C). Se guardan normalizados:

```json
{"resistance": {"value": 10000, "unit": "Ω", "display": "10k"}}
```

Se aceptan entradas como `10k`, `4k7`, `100n`, `2.2u`, `4R7`. El decodificador de
códigos SMD (`103` → 10 kΩ) es solo texto.

## 4. Usuarios y permisos

Permisos granulares definidos en código, agrupados en roles editables:

| Rol | Puede |
|---|---|
| **Admin** | Todo, incluidos usuarios, roles y configuración |
| **Editor** | Crear/editar catálogo, lotes y ubicaciones; mover stock |
| **Operador** | Consumir, devolver y trasladar |
| **Lector** | Solo consultar |

Auditoría de cambios. Tokens de API para integraciones (fase 2, biblioteca HTTP
de KiCad).

## 5. Accesibilidad visual (deuteranopia)

### Familias y colores

Paleta basada en Okabe‑Ito, elegida para que las familias se separen sobre el
eje **azul ↔ amarillo** y por **luminosidad**, que es lo que la deuteranopia
conserva. La **letra** sigue siendo la pista principal.

| Familia | Color | Filamento PLA | Letras (categorías) |
|---|---|---|---|
| Pasivos | Amarillo `#F0E442` | Amarillo | R, C, L, Y (cristal), F (fusible) |
| Semiconductores discretos | Bermellón `#D55E00` (se percibe café oscuro) | Naranja oscuro | D (diodo/LED), Q (transistor) |
| Circuitos integrados | Azul `#0072B2` | Azul | U (IC, MCU, MPU, reguladores) |
| Electromecánicos | Negro `#2B2B2B` | Negro | J (conector), SW, K (relé), BZ |
| Módulos y tarjetas | Azul cielo `#56B4E9` | Azul claro | A (tarjetas de desarrollo, módulos) |
| Visualización | Blanco `#E8E8E8` | Blanco | DS (pantallas, displays) |
| Consumibles y varios | Gris `#8C8C8C` | Gris | — (estaño, flux, cable, tornillería) |

Todo es editable. La configuración incluirá una vista previa con simulación de
deuteranopia.

### Insignias y estados

| Elemento | Distinción |
|---|---|
| SMD | Relleno sólido + ícono de chip plano + texto `SMD` |
| THT | Solo contorno + **rayas diagonales** + ícono con patitas + texto `THT` |
| Stock correcto | ✓ en círculo |
| Stock bajo | ! en triángulo |
| Agotado | ✕ en octágono |

Gráficas con tramas además de colores. Sin bandas de color de resistencias.

### Tipografía y tema
Modo oscuro por defecto (claro disponible). Inter para la interfaz,
JetBrains Mono para MPN, valores y códigos. Contraste AA mínimo.

| Token | Valor |
|---|---|
| Fondo | `#0F1417` |
| Superficie | `#182026` |
| Primario | `#2FA36B` (acciones; siempre con texto/ícono) |
| Acento | `#D4873A` cobre |
| Texto | `#E6EDF3` / secundario `#8B98A5` |

## 6. Almacenamiento físico y ubicaciones

- **Actual:** organizador Truper ORG‑64 (64 cajones). Se modela como una
  ubicación con distribución en cuadrícula, un hijo por cajón.
- **Destino:** caja HDX de 102 L con **bandejas impresas en 3D**. Recomendación:
  sistema **Gridfinity** (cuadrícula de 42 mm), con pestaña de etiqueta y la
  **letra de la categoría en relieve**. El color del filamento sigue la familia.
- Las ubicaciones guardan su distribución (`cols × rows`, o posición `x, y, w, h`
  en unidades Gridfinity) para dibujar el **mapa visual**.
- Mover un contenedor (bandeja) a otro padre mueve todo su contenido: la
  migración ORG‑64 → HDX es reasignar el padre de cada bandeja.

## 7. Etiquetas y códigos

- QR con URL corta: `https://<host>/l/L-000123` (lote), `/u/<código>` (ubicación)
  y `/p/P-000123` (pieza). Cualquier cámara de celular la abre. La URL se codifica en
  **mayúsculas** para que el QR use el modo alfanumérico (menos denso, más legible en
  12 mm); dominio y rutas no distinguen mayúsculas. El host sale de
  `KAPSUL_PUBLIC_URL` (en Docker: `https://$KAPSUL_HOST`).
- Las etiquetas llevan la letra de la familia (prefijo KiCad), código, valor y
  ubicación: se leen en blanco y negro, sin depender del color. Fuente DejaVu (Ω, µ).
- Impresora recomendada: **Brother QL‑820NWB** (red; el servidor imprime).
- Plantillas:

| Uso | Medio | Plantilla |
|---|---|---|
| Pestaña Gridfinity / cajón pequeño | Cinta 12 mm (DK‑22214) | `ql-12x36` (12 × 36 mm, QR ~10 mm) |
| Bolsa / lote, frente de cajón | Cinta 29 mm (DK‑22210) | `ql-29x60` (29 × 60 mm) |
| Cajas grandes | Cinta 62 mm (DK‑22205) | `ql-62x100` (62 × 100 mm) |
| Sin impresora | A4 adhesiva | `a4-3x8` (70 × 37 mm), `a4-l7160` (Avery L7160), `a4-cut-29x60` y `a4-cut-12x36` (con marcas de corte) |

- Códigos de proveedores: Data Matrix ECIA (Mouser, DigiKey) y QR de LCSC.
  AliExpress y Tayda: ingreso manual rápido (clonar pieza, pegar enlace, foto).

## 8. KiCad 10

- Se parte de cero: los símbolos son los de KiCad por defecto (`Device:R`, …).
  La **categoría** define el símbolo por defecto y el **encapsulado** el
  footprint; cada pieza puede sobrescribirlos (selector con búsqueda y vista
  previa).
- **Bibliotecas oficiales** ✅: Kapsul descarga de GitLab las bibliotecas de
  símbolos y footprints de la versión fijada (`KAPSUL_KICAD_VERSION`, hoy
  10.0.9; ~70 MB) y las indexa en PostgreSQL (búsqueda por trigramas). También
  puede leerlas de una carpeta local (`KAPSUL_KICAD_LIBRARY_DIR`). Se
  sincronizan desde **Ajustes → KiCad** o con `python -m app.cli kicad-sync`.
- **Render propio** ✅ de símbolos y footprints a SVG en Python (no se usa
  `kicad-cli`: añadiría más de 1 GB a la imagen). Símbolos con unidades
  (A, B…), símbolos derivados (`extends`), pads, serigrafía, courtyard y
  fabricación; las capas se distinguen también por estilo de línea. En la
  ficha, el footprint lleva **cotas en mm** (cuerpo, paso entre pads y
  distancia entre filas) y se muestran juntos símbolo, footprint y modelo 3D.
- **Visor 3D** ✅: los modelos STEP se descargan uno por uno al pedirlos
  (KiCad 10 solo publica STEP) y se guardan en caché en el volumen de archivos.
  El navegador los convierte con `occt-import-js` (WebAssembly, LGPL-2.1) y los
  muestra con three.js, aplicando el desplazamiento/rotación/escala del
  footprint. Se carga solo al abrir el visor.
- **Biblioteca HTTP** ✅ (`/api/kicad/v1/`): expone todas las piezas con
  símbolo resuelto, incluidas las de stock 0, con `[N pzas en stock]` en la
  descripción y los campos `KAPSUL_ID`, `MPN`, `Manufacturer`, `Datasheet`.
  Las categorías de KiCad son las de Kapsul («Pasivos / Resistencias»). Nunca
  bloquea el diseño: las bibliotecas normales siguen disponibles.
- **Tokens de API** ✅: personales y **solo lectura** (`Authorization: Token
  kps_…`); se muestran una vez. Ajustes → KiCad genera el archivo
  `.kicad_httplib` listo para agregar en KiCad.
- **Proyectos** ✅: se suben los `.kicad_sch` (hoja principal y subhojas; se
  recorre la jerarquía y las hojas repetidas cuentan por instancia) o un CSV de
  BOM (`,` `;` o tabulador; rangos `R1-R4`). Se omiten símbolos de
  alimentación, `in_bom no` y se marcan los DNP. Coincidencia por `KAPSUL_ID`
  → MPN → valor + footprint (pasivos, tolerancia ±0,1 %); la elección manual
  se conserva al reimportar. Estados por línea: completo, falta N, no está en
  inventario, no montar. Faltantes exportables a CSV para N placas.
- **Armar placas** ✅: un solo movimiento agrupado (consumo FIFO de todas las
  líneas, ligado al proyecto) que se puede deshacer completo.
- **Submódulos** (fase 3): importados de *design blocks* o de hojas
  jerárquicas. Muestra cuántos se pueden armar con el stock y permite
  consumir/devolver completos y resincronizar.

## 9. Funciones

| Incluido | Descartado |
|---|---|
| Alertas de stock mínimo (ntfy/Telegram), solo en piezas marcadas | Lista de compras automática |
| Detección de duplicados | Conteo por peso |
| Importar/exportar CSV y Excel | Bandas de color de resistencias |
| Modo inventario físico | |
| Caducidad y vida fuera de bolsa (MSL) | |
| Submódulos desde KiCad | |
| Fotos desde el celular | |
| Biblioteca HTTP KiCad | |
| Faltantes por proyecto (exportable) | |

## 10. Hoja de ruta

| Fase | Alcance |
|---|---|
| **0. Base** ✅ | Repo, Docker Compose, FastAPI + Postgres + Alembic, modelo de datos, auth y roles, semillas, CI, esqueleto del frontend |
| **1. MVP** ✅ | CRUD de catálogo/ubicaciones/lotes, movimientos, búsqueda, fotos y datasheets, duplicados, caducidad, etiquetas QR, escaneo |
| **2. KiCad** ✅ | SVG de footprint/símbolo, visor 3D, biblioteca HTTP, proyectos y faltantes |
| **3. Submódulos y operación** | Submódulos, inventario físico, alertas, importar/exportar, mapa visual |
| **4. Proveedores** | Data Matrix Mouser/DigiKey, QR LCSC, APIs de datos |
| **5. Multiplataforma** | PWA, Android (Capacitor), escritorio (Tauri) |
