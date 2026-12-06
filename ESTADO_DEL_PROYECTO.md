# Estado del proyecto — Inventario Multisucursal (WALL-E)

> "Memoria" del proyecto entre sesiones: si se abre una terminal o chat
> nuevo, leer esto primero. Se actualiza en el mismo commit que cambia algo
> importante. Versiones exactas del stack: ver `STACK_VERSIONES.md`.
>
> **Última actualización: 03/12/2026**, tras la auditoría previa al
> tribunal (`docs/AUDITORIA_TRIBUNAL.md`). Rama de trabajo:
> `auditoria-tribunal`, salida de `main`, sin push. Reglas visuales:
> `docs/DISENO.md`. Guía para la defensa: `docs/GUIA_DE_ESTUDIO.md`.

## Equipo y materia
Proyecto académico (Programación III y Análisis y Diseño II) para una
importadora de herramientas con 2 sucursales. Jostin = backend,
Beymar = frontend. Repo: `github.com/c4r4durr-sketch/WALL-E`, rama `main`.

## Cronograma
16 semanas desde el **01/09/2026**.

| Semanas | Sprint | Estado |
|---|---|---|
| 1–3 | Sprint 1: login, usuarios, base | ✅ |
| 4–6 | Sprint 2: catálogo | ✅ (entregable del sábado 27/09: CRUD de catálogo probado — superado) |
| 7–10 | Sprint 3: movimientos | ✅ adelantado (entradas, salidas, ajustes, stock) |
| — | Dashboard (HU24) | ✅ adelantado para el 27/09 |
| — | Transferencias (HU12) | ✅ adelantado |
| — | EOQ / ROP / ABC (HU17–HU21) | ✅ adelantado |
| 8–9 | Deuda: zona horaria, usuarios en 4 capas, HU3, HU7 | ✅ (bloque a-d) |
| 9–10 | HU8 proveedores, HU14 cierre diario, HU13 pantalla de historial | ✅ adelantado (bloque e-g) |
| — | Adelanto Sprint 4: HU22, HU23, HU25 | ✅ (rama `sprint4`) |
| — | Adelanto Sprint 5: HU21 | ✅ (rama `sprint4`) |
| 14 | Auditoría previa al tribunal, Tanda 1 (seguridad, permisos del Supervisor, topes, 404, documentos) | ✅ (rama `auditoria-tribunal`) |

## Estado de las historias (verificado en el código, 03/12/2026)

**Las 27 hechas** (57 de 57 puntos).

| Estado | Historias |
|---|---|
| ✅ Hechas | HU1–HU27 |

## Entorno real de esta máquina (verificado 22/09/2026)
- **PostgreSQL 18.6 nativo** (servicio de Windows `postgresql-x64-18`) en
  el puerto **5433**. **No se usa Docker** (no está instalado).
  `docker-compose.yml` (postgres:16) quedó de un plan inicial y **no se usa**.
- Base `eoq_db`; usuario y contraseña solo en `backend/.env` (no versionado;
  plantilla en `backend/.env.example`). El usuario necesita el
  permiso `CREATEDB` para que `manage.py test` pueda crear la base de pruebas.
- Python 3.12.10 en `backend/venv`. Node 24 + npm 11.

## Arquitectura (no cambiar sin acordarlo)
- **Backend**: Django 5.1 + DRF + SimpleJWT + drf-spectacular. Clean
  Architecture por app: `domain/` (puro, sin Django) → `use_cases/` (puro,
  reciben repositorios como interfaces) → `infrastructure/` (modelos ORM,
  repositorios concretos, migraciones) → `interfaces/api/` (serializers y
  vistas DRF que solo orquestan).
- Apps (los 7 módulos del informe): `usuarios`, `catalogo`, `proveedores`,
  `movimientos`, `transferencias`, `indicadores`, `auditoria`.
  `indicadores` no tiene `infrastructure/` porque no tiene tablas propias.
- **Zona horaria**: `TIME_ZONE = "America/La_Paz"` (la base guarda en UTC).
  "Hoy" y los días sin venta se cuentan en hora de La Paz.
- **Errores de la API, formato único**: 400 → `{campo: ["mensaje"]}`;
  401/403/404/409 → `{"detail": "mensaje"}`. El frontend los lee con
  `shared/api/errores.ts`.
- **Diferencias con el informe**: se anotan en `docs/CAMBIOS_PARA_EL_INFORME.md`
  (no se improvisa en el código).
- **El esquema de la base lo definen SOLO los modelos y migraciones de
  Django.** `base_datos.sql` se descartó (sus tablas no coincidían con las
  de Django y empezaba con `DROP SCHEMA public CASCADE`); está archivado en
  `docs/archivo/base_datos_descartado.sql` como referencia. **No ejecutarlo.**
  Tampoco ejecutar `walle_importaciones_db_v7.sql` (Jostin): también empieza
  con `DROP SCHEMA public CASCADE`.
- **Nombres físicos de la base** según la convención de la base académica
  (`walle_importaciones_db_v7.sql`): tablas en plural (`herramientas`,
  `movimientos`…), PK `cod_<entidad>`, columnas `<dato>_<entidad>`. Se aplica
  **solo en la base** con `Meta.db_table` / `db_column`; en Python, la API y
  el frontend los nombres siguen siendo los de siempre. Mapa completo en
  `docs/DICCIONARIO_DE_DATOS.md`. Al agregar un campo o modelo, seguir la
  misma convención (`db_column="<dato>_<entidad>"`).
- **Frontend**: React 18 + TypeScript + Vite + Tailwind v4 + Axios +
  TanStack Query, carpetas por feature (`features/<feature>/{api,hooks,components,pages}`).
  Iconos con `lucide-react` (sin emojis); solo escritorio. TypeScript
  `strict`, sin `any`. Fechas en hora de La Paz con `shared/formato`.

## Qué funciona hoy (en `auditoria-tribunal`)

| Módulo | Backend | Frontend |
|---|---|---|
| **Login JWT** (HU1/HU2) | `POST /api/token/`, `/api/token/refresh/` y `/api/token/logout/` (pone el refresh en la lista negra, app `token_blacklist`); el token lleva rol y sucursal. Tras 5 intentos fallidos (usuario + IP), 429 durante 5 minutos | Login (con el aviso del 429), rutas protegidas por sesión y por rol, **refresh automático** del access (30 min) mientras el refresh (1 día) siga vigente; cerrar sesión avisa al backend. Página 404 dentro del marco |
| **Usuarios** (HU3/HU4/HU5) | Use case `gestionar_usuarios.py`, solo Admin: crear, editar, desactivar (no hay DELETE: 405), `POST /usuarios/<id>/restablecer-password/`. Sucursal activa obligatoria para Supervisor y Empleado; username único sin mayúsculas; política de contraseñas de Django (en español); nadie se desactiva ni se quita el rol a sí mismo y siempre queda un Admin activo (409) | `/usuarios` (lista, editar, restablecer contraseña, desactivar/activar) y `/usuarios/nuevo`, solo Admin |
| **Auditoría** (HU13) | App `auditoria` (4 capas): signals guardan INSERT/UPDATE/DELETE de Usuario, Sucursal, Herramienta, Proveedor, Movimiento, Transferencia y Promoción con autor y datos antes/después. La contraseña nunca se guarda: un cambio o restablecimiento queda como `password: (oculta) → (cambiada)`. `GET /api/auditoria/historial/` (filtros por días, usuario, tabla, acción; paginado; campos cambiados) y `.../opciones/`. Admin y Supervisor; Empleado 403; solo lectura | `/historial` (Admin y Supervisor): filtros, paginación y detalle antes/después. También en `/admin/` (solo lectura) |
| **Proveedores** (HU8) | App `proveedores` (4 capas). CRUD `/api/proveedores/` con `?buscar=` y `?activos=`; nombre único sin mayúsculas, teléfono obligatorio (7–15 dígitos), correo opcional. Solo el Admin escribe (403), todos consultan. Con herramientas asociadas no se elimina (409): se desactiva. Herramienta → proveedor (opcional, solo activos) | `/proveedores`: búsqueda, alta, edición, activar/desactivar, eliminar sin herramientas; selector y columna de proveedor en el catálogo |
| **Catálogo** (HU6/HU7) | CRUD real con use cases; código único, caja ≥ 1 unidad, datos EOQ/ROP opcionales. Admin/Supervisor escriben, Empleado solo lee (403). **Costo unitario** (HU7): > 0, solo el Admin lo cambia (403), no se puede quitar; cada cambio va a `historial_costos` en la misma transacción; `GET /catalogo/herramientas/<id>/historial-costos/`. Borrar una herramienta con movimientos o historial de costos → **409**. En `/admin/`, herramientas e historial de costos son de solo lectura | `/catalogo`: alta, edición, borrado con confirmación, columna de costo y panel de historial de costos (todos los roles); el Supervisor ve el costo deshabilitado |
| **Movimientos** (HU9/HU11) | Entrada, salida, **ajuste** (+/−, motivo obligatorio, solo Admin/Supervisor). Conversión caja→unidad. **Nunca stock negativo** (bloqueo `select_for_update`). Stock derivado de los movimientos. Inmutables para todos (405, `/admin/` solo lectura). Empleado y Supervisor solo registran (entradas, salidas, lotes y ajustes) en su sucursal; el Admin en cualquiera. Tope por operación: 100.000 (unidades o cajas) y 1.000.000 unidades ya convertidas → 400. **Ingreso por lote** (HU10): `POST /api/movimientos/lote/`, de 1 a 50 entradas de una sucursal en una sola transacción (una línea mala → no se guarda ninguna, error por línea), con referencia opcional. Historial `GET /api/movimientos/` **paginado** (`{total, pagina, paginas, tamano, resultados}`, 50 por página, hasta 100); el Empleado solo ve su sucursal | `/movimientos`: registro, sección de ajuste aparte, stock por sucursal e historial paginado con motivo. `/movimientos/lote`: ingreso por lote con filas |
| **Fórmulas** | `indicadores/domain/formulas.py`: EOQ, ROP, ajuste a cajas, cajas↔unidades (probadas) | — |
| **Transferencias** (HU12) | Solicitar (cualquier rol; Empleado y Supervisor solo desde su sucursal, el Admin desde cualquiera) → PENDIENTE sin mover stock. Admin/Supervisor COMPLETAN (un Supervisor no completa las que pidió él: 403) (salida en origen + entrada en destino, misma validación y bloqueo de stock; si ya no alcanza → 409) o RECHAZAN con motivo. No se completa dos veces (bloqueo). Sin editar ni borrar. Listado paginado como el de movimientos | `/transferencias`: solicitud, pendientes/todas (por páginas), completar y rechazar en la fila |
| **Indicadores** (HU17–HU21) | `GET /api/indicadores/eoq/<id>/` (EOQ con S/H del catálogo y la D de HU21, ajustado a cajas), `rop/<id>/` (ROP vs stock total, `requiere_reorden`), `abc/` (por unidades vendidas en 12 meses: A < 80 % acumulado previo, B < 95 %, C resto y sin ventas; con `valor_vendido` y `clase_por_valor`). Si faltan datos: 200 con `null` + `datos_faltantes`. **HU21**: EOQ, ROP y panel usan automáticamente lo vendido en 12 meses (`fuente_demanda` = OBSERVADA); sin ventas, la demanda estimada del catálogo (ESTIMADA) | `/indicadores`: tabla ABC; al elegir una herramienta, "cuánto pedir" (EOQ) y "cuándo pedir" (ROP), con la demanda usada |
| **Cierre diario** (HU14) | `GET /api/indicadores/cierre-diario/?sucursal=&fecha=`: movimientos del día en hora de La Paz, totales por tipo, salidas destacadas. Admin cualquier sucursal, Supervisor la suya, Empleado 403; fecha futura 400 | `/cierre-diario` (Admin y Supervisor): fecha y sucursal, tarjetas de totales, tabla y aviso si no hubo salidas |
| **Antigüedad del stock** (HU22) | `GET /api/indicadores/antiguedad/?sucursal=&dias_minimos=`: por herramienta y sucursal con stock, días sin venta, tramo (0–30, 31–40, 41–90, más de 90), estancada (> 40 días) y valor inmovilizado (stock × costo unitario). Admin todas o una sucursal, Supervisor la suya, Empleado 403. Misma regla que el panel (`domain/antiguedad.py`) | `/antiguedad` (Admin y Supervisor, grupo Análisis): sucursal, rango de días, tarjetas y tabla por tramo |
| **Promociones** (HU23) | Tabla `promociones` (catalogo, `0007`); reglas en `indicadores/use_cases/promociones.py`. `GET /api/indicadores/promociones/?vigentes=` (todos), `POST` (Admin en cualquier sucursal, Supervisor en la suya; solo herramientas estancadas en esa sucursal; descuento opcional 1–90 %, `0008`; desde hoy hasta `fecha_fin`; una vigente por herramienta y sucursal → 409), `POST .../<id>/terminar/` (quitarla; mismos permisos). Sin editar ni borrar; auditadas | `/promociones` (todos; quitar: Admin y Supervisor de esa sucursal), botón "Promocionar" en `/antiguedad` y etiqueta en catálogo y panel |
| **Excel** (HU25) | `GET .../cierre-diario/excel/`, `.../antiguedad/excel/`, `.../abc/excel/`, `.../productos-para-pedir/excel/`, `.../reposicion/excel/`, `.../estadisticas/excel/` y `/api/auditoria/historial/excel/` (hasta 5.000 filas, avisa si se corta): el mismo caso de uso, filtros y permisos que la versión JSON; el armado común está en `comun/excel.py` (openpyxl); reporte vacío → 409 con aviso, sin archivo | Botón "Exportar a Excel" en Cierre diario, Antigüedad, Clasificación ABC, Reportes, Productos para pedir, Reposición EOQ y Auditoría |
| **Dashboard** (HU24) | `GET /api/indicadores/panel/` (todos los roles): alertas de reorden (stock total ≤ ROP, con pedido sugerido = EOQ en cajas), herramientas sin ventas hace > 40 días, totales. Equivale a las vistas SQL `vw_panel_auditoria` / `vw_alertas_reorden` / `vw_herramientas_estancadas` | `/` (inicio): indicadores + tablas de alertas y estancadas |
| **EOQ por sucursal y Productos para pedir** (rama `eoq-sucursales`) | `GET /api/indicadores/eoq/<id>/sucursales/` (EOQ/ROP generales + los de cada sucursal activa) y `GET /api/indicadores/productos-para-pedir/?sucursal=` (todos los roles): misma fórmula con lo vendido en 12 meses y el stock de esa sucursal; S, H y tiempo de entrega del catálogo. Hay que pedir si stock de la sucursal ≤ su ROP y tiene demanda. Sin ventas en ninguna sucursal: estimada repartida entre las activas. `use_cases/reposicion_por_sucursal.py`; sin migraciones | `/productos-para-pedir` (Análisis): filtro de sucursal, 3 tarjetas y tabla con pedido sugerido en cajas; `/indicadores`: tabla "Por sucursal" bajo las tarjetas |
| **Reportes estadísticos** | `GET /api/indicadores/estadisticas/{resumen,movimientos-por-mes,top-herramientas,stock-por-sucursal,abc,antiguedad,transferencias,excel}/?desde=&hasta=&sucursal=`: agregaciones del ORM (`indicadores/infrastructure/estadisticas.py`) y casos de uso en `use_cases/estadisticas.py`; sin fechas, últimos 12 meses; Admin todas o una sucursal, Supervisor la suya, Empleado 403 | `/reportes` (Análisis, Admin y Supervisor): filtros con atajos, 5 KPI y 6 gráficos Recharts (carga diferida), Exportar a Excel e Imprimir / PDF |

Pruebas: `backend/venv/Scripts/python.exe manage.py test apps` → **357 pruebas OK** (20/11/2026, rama `eoq-sucursales`).

**Validación de formularios** (rama `validaciones`, 19/11/2026): reglas en
`frontend/src/shared/validacion/` y `backend/apps/comun/` (las mismas en los
dos lados; detalle en `docs/CAMBIOS_PARA_EL_INFORME.md`, punto 23).
Formularios con `useFormulario`, `Field obligatorio` y, para contraseñas,
`PasswordInput` + `PasswordStrength`. Al agregar un formulario, usar esas
reglas en vez de escribir otras.

**Fase 1 de diseño** (cerrada y fusionada en `sprint3-cierre` el 27/10): todas las pantallas sobre el sistema
de `docs/DISENO.md` (componentes en `frontend/src/components/ui/`, barra
lateral en `frontend/src/app/layout/`), modo claro y oscuro, y **foto
obligatoria** al dar de alta una herramienta (`herramientas.imagen_herramienta`,
archivos en `backend/media/productos/`, fuera del repo). Para tener fotos de
muestra: `manage.py cargar_fotos_demo` (solo completa las que no tienen).
**Datos de demo:** `manage.py cargar_demo --reiniciar` reemplaza el
inventario (no toca usuarios, sucursales ni auditoría) por 4 proveedores, 20
herramientas con foto y datos EOQ, y 12 meses de entradas, salidas y
transferencias, con 4 alertas de reorden, herramientas estancadas, clases A,
B y C y una promoción vigente. Sin `--reiniciar` no hace nada si ya hay
herramientas. `--usuarios` crea antes un Supervisor y un Empleado por
sucursal (`supervisor_central`, `empleado_central`…) si no existen, con la
contraseña de la variable `DEMO_PASSWORD`. Respaldar antes con `python manage.py exportar_datos` (va a `backend/respaldos/`)
(ignorada por git).
Frontend: `npx tsc -b`, `npx vite build` y `npx oxlint src` sin errores ni
avisos. Cada página se carga por ruta (`React.lazy` en `app/router.tsx`,
skeleton mientras llega): el archivo más grande es el de librerías
compartidas (400 kB, 133 kB gzip); antes era uno solo de 621 kB.
`npm audit`: 0 vulnerabilidades (03/12/2026: `npm audit fix` sin
`--force` subió react-router y react-router-dom 7.18.3 → 7.18.7 y
set-cookie-parser 2.7.2 → 2.7.3; ninguna versión mayor).

## Pendiente (en orden)
1. `docker-compose.yml`: decidir si se borra o se actualiza (hoy no refleja
   el entorno real; ya no tiene credenciales escritas).

## Decisiones tomadas (para no volver a discutirlas)
- Borrar herramienta con movimientos o historial de costos → 409; **no** hay
  campo "activo" en herramientas.
- Las cuentas de usuario no se borran: se desactivan.
- Proveedores: solo el Administrador los gestiona; con herramientas no se
  borran (se desactivan); uno inactivo no se asigna a herramientas nuevas.
- Cierre diario e historial: Admin y Supervisor (en el cierre, el
  Supervisor solo ve su sucursal). El "día" siempre es el de La Paz.
- HU7 es **costo unitario de compra** (no precio de venta); solo el
  Administrador lo cambia; historial propio en `historial_costos` (la
  auditoría genérica sigue registrando todo, pero es oculta).
- Movimientos inmutables; los errores se corrigen con ajustes.
- HU15: S y H por herramienta cumplen la historia; el desglose de gastos de
  importación (flete, aduana) queda fuera del alcance (05/12/2026).
- Cada movimiento guarda `cantidad_unidades` al registrarse (cambiar el
  tamaño de caja no altera el stock histórico).
- Los ajustes y las transferencias no cuentan como demanda para EOQ/ABC.
- HU21: EOQ, ROP, el panel y la reposición usan **automáticamente** la
  demanda **observada**: las salidas reales de los últimos 12 meses, tal
  cual, sin anualizar (`fuente_demanda = OBSERVADA`). Solo si no hubo
  ventas en ese período se usa la demanda **estimada** del catálogo
  (`ESTIMADA`). La regla está en `indicadores/domain/formulas.py`
  (`demanda_para_formulas`). Ya no existe el botón ni el endpoint de
  "actualizar la demanda" (responde 404): `demanda_anual` del catálogo no
  se sobrescribe.
- ABC por **unidades vendidas** (se decidió antes de HU7; pasar a valor está
  anotado en `docs/CAMBIOS_PARA_EL_INFORME.md`). Una
  herramienta es A si el acumulado *anterior* a ella es < 80 % (la más
  vendida siempre es A). Al lado, cada fila muestra su valor vendido y su
  **clase por valor** (unidades × costo actual), el mismo criterio del ABC
  de Reportes; sin costo cargado dice "Sin costo".
- Empleado: solo su sucursal en movimientos; solo lectura en catálogo.
- Convención de nombres de la base académica aplicada **solo en la base**
  (14/10/2026): no se renombró nada en Python, serializers ni frontend. Las
  migraciones solo renombran tablas y columnas (los datos se conservan).
  `is_staff`, `is_superuser` y las tablas de permisos de Django
  (`usuarios_groups`, `usuarios_user_permissions`, `auth_*`, `django_*`)
  quedan con su nombre de Django. Las PK siguen siendo enteros.
- La auditoría guarda la etiqueta del modelo (`catalogo.Herramienta`) y los
  nombres de campo de Python, no los nombres físicos: no cambia con el renombre.
- Antigüedad (HU22): permisos como el cierre diario; el valor inmovilizado
  usa el costo unitario de HU7 y las líneas sin costo se cuentan aparte.
- Promociones (HU23): etiqueta con descuento opcional en % (no hay precio
  de venta), solo sobre estancadas; la ponen y la quitan el Supervisor en
  su sucursal y el Admin en todas; todos las ven; se quitan, no se borran. Una herramienta con promociones no se elimina.
- Excel (HU25): cada reporte con tabla tiene su Excel (cierre diario,
  antigüedad, ABC, reportes, productos para pedir, reposición e
  historial), con los mismos filtros y permisos que su pantalla; sin
  plantillas ni gráficos. Fechas en hora de La Paz. El historial exporta
  hasta 5.000 filas (las más recientes) y lo dice en el encabezado.
- Estancamiento: más de 40 días sin una SALIDA real (los ajustes no son
  ventas); si nunca se vendió, se cuenta desde su primer movimiento en esa
  sucursal (el SQL original la marcaba estancada desde el primer día).

## Respaldo y traspaso de datos
`python manage.py exportar_datos [archivo.zip]`: todos los datos (JSON de
dumpdata, con claves naturales para grupos y permisos) y las fotos de
`media/productos/` en un .zip, con un manifiesto de migraciones y filas.
`python manage.py importar_datos <archivo.zip>`: revisa que coincidan las
migraciones, avisa y pide `SI`, respalda lo actual en
`backend/respaldos/antes-de-importar-*.zip`, y en una transacción hace
flush + loaddata y reinicia las secuencias; copia las fotos. Sirve entre
versiones de PostgreSQL (18 → 16) porque no es un volcado del motor.
Código: `catalogo/management/commands/` (`_respaldo.py`). Paso a paso en el
README.

## Carga masiva de herramientas
`python manage.py importar_herramientas <archivo.csv> [--imagenes carpeta] [--usuario admin]`:
cada fila pasa por `registrar_herramienta` (mismas reglas, historial de
costos y auditoría firmada por el Administrador). Todo o nada, con los
errores por número de fila. Fotos por código de fábrica (`MAR-16.jpg`).
Lectura del CSV en `catalogo/interfaces/importacion_csv.py` (separador `;`
o `,`, UTF-8 o cp1252, coma decimal). Plantillas:
`docs/plantilla_herramientas.csv` y `docs/plantilla_herramientas.sql`.

## Cómo levantar el proyecto
```bash
# Backend (desde backend/)
./venv/Scripts/python.exe manage.py migrate
# Base nueva: sucursales y primer Administrador (pide la contraseña)
./venv/Scripts/python.exe manage.py inicializar --sucursal "Central" --sucursal "Norte" --admin admin --nombres "Ana" --apellidos "Pérez"
./venv/Scripts/python.exe manage.py runserver          # :8000, Swagger en /api/docs/
# Frontend (desde frontend/)
npm run dev                                            # :5173, proxy /api -> :8000
```
Rama `auditoria-tribunal`: correr `migrate` (suma las tablas de
`token_blacklist`, la lista negra de SimpleJWT, y las restricciones CHECK
de movimientos 0009 y transferencias 0006) y poner en `backend/.env`
una `DJANGO_SECRET_KEY` nueva: con el texto de ejemplo `cambia-esto` el
backend no arranca.

Después de cada `git pull`: correr `migrate` y, si cambió
`requirements.txt` o `package.json`, `pip install -r requirements.txt` y
`npm install`. Sprint 4 suma `catalogo.0007_promociones` (tabla nueva, no
toca datos). Fase 1 suma `catalogo.0006` (columna de la foto, nula) y
la dependencia openpyxl (sprint 4) y Pillow, motion, @radix-ui/react-dialog y
@fontsource-variable/inter. (Al 20/10 la base local tiene
pendientes las 5 migraciones de nombres del 14/10, `catalogo.0004` y
`0005`, `proveedores.0001`, `movimientos.0008` y `auditoria.0003`: solo
agregan tablas, columnas e índices, o renombran; no borran datos.)

## Convenciones
- Nada de lógica de negocio en `views.py` ni en `models.py`: va en un use case.
- `domain/` y `use_cases/` no importan Django ni DRF.
- Los repositorios concretos son el único lugar que traduce ORM ↔ entidad,
  y guardan con `.save()`/`.delete()` por instancia (así se dispara la auditoría).
- Un commit por paso/sub-paso; ramas por paso, se fusionan a `main` tras revisión.
