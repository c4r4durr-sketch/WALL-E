# WALL-E · Inventario multisucursal

Sistema web de inventario para una importadora de herramientas con dos
sucursales. Lleva el catálogo, las entradas, salidas, ajustes y
transferencias entre sucursales, y calcula cuánto y cuándo pedir (EOQ y
punto de reorden), la clasificación ABC y la antigüedad del stock. Cada
cambio queda en un historial de auditoría.

Proyecto académico (Programación III y Análisis y Diseño II). El estado
detallado y las decisiones tomadas están en `ESTADO_DEL_PROYECTO.md`; las
versiones exactas, en `STACK_VERSIONES.md`.

## Stack

| Capa | Tecnología |
|---|---|
| Backend | Python 3.12, Django 5.1, Django REST Framework, SimpleJWT (login con token), drf-spectacular (Swagger), openpyxl (Excel) |
| Base de datos | PostgreSQL (desarrollo en el puerto 5433) |
| Frontend | React 18, TypeScript, Vite, Tailwind CSS 4, TanStack Query, Axios, lucide-react, motion |

## Requisitos

- **Python 3.12** (con el lanzador `py` de Windows o `python` en el PATH).
- **Node.js** 24 y npm 11 (sirve cualquier Node LTS reciente).
- **PostgreSQL** 16 o superior, con una base `eoq_db` y un usuario dueño
  de ella con permiso `CREATEDB` (las pruebas crean una base temporal).
- Git.

## Instalación en Windows

Los comandos son para PowerShell, desde la carpeta del repositorio.

### 1. Base de datos

En `psql` (o pgAdmin), como superusuario:

```sql
CREATE USER eoq_user WITH PASSWORD '<contraseña>' CREATEDB;
CREATE DATABASE eoq_db OWNER eoq_user;
```

### 2. Backend

```powershell
cd backend
py -3.12 -m venv venv
.\venv\Scripts\Activate.ps1          # si PowerShell lo bloquea: Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
pip install -r requirements.txt
Copy-Item .env.example .env
```

Abrir `backend\.env` y completar:

- `DJANGO_SECRET_KEY`: reemplazar `cambia-esto` por una clave propia (con
  el texto de ejemplo el backend no arranca). Para generarla:
  `python -c "from django.core.management.utils import get_random_secret_key as k; print(k())"`
- `DATABASE_URL`: `postgres://eoq_user:<contraseña>@localhost:5433/eoq_db`
  (cambiar el puerto si PostgreSQL usa otro, normalmente 5432).
- `DEBUG=True` solo en desarrollo.

Después:

```powershell
python manage.py migrate
python manage.py inicializar --sucursal "Central" --sucursal "Norte" --admin admin --nombres "Ana" --apellidos "Pérez"
```

`inicializar` crea las sucursales (si ya existen, las salta) y la primera
cuenta con el rol **Administrador**, sin pasar por `/admin/`. Pide la
contraseña dos veces por teclado; tiene que cumplir la **política de
contraseñas** del sistema: 8 caracteres o más, con mayúscula, minúscula,
número y símbolo, que no sea una contraseña común ni parecida al usuario
(por ejemplo `Walle-Inicio-2026!`). Si algo no cumple, no crea nada y dice
qué corregir.

Desde ahí, las demás cuentas se crean en la pantalla Cuentas del sistema.
`/admin/` de Django es opcional (para revisar datos): si se quiere usar,
`python manage.py createsuperuser` crea una cuenta para eso (tiene permisos
totales en `/admin/`: no darla a Supervisores ni Empleados).

### 3. Datos de demo (opcional)

Con al menos una sucursal y un Administrador activos:

```powershell
$env:DEMO_PASSWORD = "<contraseña-de-demo>"
python manage.py cargar_demo --usuarios
Remove-Item Env:DEMO_PASSWORD
```

- `--usuarios` crea, si no existen, un Supervisor y un Empleado por
  sucursal activa (`supervisor_central`, `empleado_central`, …) con la
  contraseña de `DEMO_PASSWORD`. Sin esa variable, el comando se detiene.
  `DEMO_PASSWORD` tiene que cumplir la misma política de contraseñas (ver
  el paso 2); si no, no crea las cuentas y dice por qué.
  Nunca modifica cuentas que ya existen.
- Sin opciones, carga 4 proveedores, 20 herramientas con foto y 12 meses
  de movimientos, solo si todavía no hay herramientas.
- `--reiniciar` reemplaza el inventario (no toca usuarios, sucursales ni
  auditoría). Respaldar antes con `python manage.py exportar_datos` (ver
  [Respaldo y traspaso de datos](#respaldo-y-traspaso-de-datos)).

### 4. Frontend

En otra terminal:

```powershell
cd frontend
npm install
Copy-Item .env.example .env
```

### 5. Levantar los dos servidores

Terminal 1, backend (http://localhost:8000, Swagger en `/api/docs/`):

```powershell
cd backend
.\venv\Scripts\Activate.ps1
python manage.py runserver
```

Terminal 2, frontend (http://localhost:5173):

```powershell
cd frontend
npm run dev
```

Vite redirige `/api` al backend, así que se entra solo por
`http://localhost:5173`.

Después de cada `git pull`: `python manage.py migrate` y, si cambiaron,
`pip install -r requirements.txt` y `npm install`.

## Respaldo y traspaso de datos

Dos comandos para guardar **todo** el sistema en un `.zip` y restaurarlo,
en la misma máquina o en otra (por ejemplo, de PostgreSQL 18 a 16): los
datos van en JSON, no en un volcado de PostgreSQL, así que no depende de
la versión del motor. Lo único que tiene que coincidir son las migraciones.

**Qué entra en el .zip:** cuentas de usuario (con su contraseña cifrada),
sucursales, catálogo, historial de costos, promociones, proveedores,
movimientos, transferencias, auditoría, los grupos de Django y las fotos
de `backend/media/productos/`. **No entran:** contenttypes y permisos (los
crea `migrate`), sesiones, la lista negra de tokens ni el registro del
`/admin/`. Los `.zip` no se suben a git (`backend/respaldos/` y `*.zip`
están en `.gitignore`).

### Exportar

Desde `backend\`, con el venv activo:

```powershell
python manage.py exportar_datos                          # a backend\respaldos\walle-datos-<fecha>.zip
python manage.py exportar_datos C:\respaldos\walle.zip   # o a un archivo que elijas
```

Muestra cuántas filas y fotos guardó. No modifica nada.

### Importar (reemplaza todo)

**Borra todos los datos actuales** de la base y los reemplaza por los del
`.zip`. Paso a paso, en la máquina de destino:

1. Instalar el proyecto como en [Instalación en Windows](#instalación-en-windows)
   (base vacía, `.env` y `pip install`).
2. Dejar el esquema al día: `python manage.py migrate`. No hace falta
   `createsuperuser`: las cuentas vienen en el respaldo.
3. Importar:

   ```powershell
   python manage.py importar_datos C:\respaldos\walle.zip
   ```

   El comando:
   - revisa que el `.zip` sea un respaldo de `exportar_datos` y que sus
     migraciones coincidan con las de la base. Si no coinciden, se detiene
     sin borrar nada y dice qué falta (por lo general, correr `migrate` o
     actualizar el código);
   - muestra cuántas filas se van a borrar y cuántas se van a cargar, y
     pide escribir `SI`. Cualquier otra respuesta cancela;
   - guarda los datos que había en
     `backend\respaldos\antes-de-importar-<fecha>.zip` (se puede omitir
     con `--sin-respaldo`);
   - borra todo (`flush`) y carga el respaldo (`loaddata`) en una sola
     transacción: si algo falla, la base queda como estaba;
   - copia las fotos a `backend\media\productos\` y reinicia las
     secuencias de los ids, para que lo nuevo siga al id más alto.
4. Entrar con las cuentas y contraseñas del respaldo.

Para scripts, `--noinput` omite la confirmación. Las fotos que ya había
en `media\productos\` no se borran.

## Carga masiva de herramientas desde un CSV

`importar_herramientas` da de alta muchas herramientas de una vez, con el
**mismo caso de uso que el formulario del catálogo**: las mismas
validaciones, el costo unitario queda en el historial de costos y cada alta
queda en la auditoría, firmada por el Administrador que importa.

Paso a paso:

1. Copiar `docs\plantilla_herramientas.csv` y abrirla con Excel. Trae la
   cabecera y 2 filas de ejemplo: reemplazarlas por las herramientas
   reales (una por fila, sin dejar la cabecera de lado).

   | Columna | Obligatoria | Ejemplo |
   |---|---|---|
   | `codigo` | Sí | `PIC-ACERO` (letras, números y guiones; se pasa a mayúsculas) |
   | `nombre` | Sí | `Pico de acero con mango` |
   | `modelo` | No | `Mango de madera 90 cm` |
   | `unidades_por_caja` | No (1) | `4` |
   | `costo_unitario` | No | `68,00` (Bs; coma o punto decimal) |
   | `demanda_anual`, `costo_pedido`, `costo_almacenamiento_unitario`, `tiempo_entrega_dias` | No | datos del EOQ/ROP |
   | `proveedor` | No | nombre exacto de un proveedor **activo** |

2. Guardar como **CSV UTF-8 (delimitado por comas)**. Con Excel en
   español el separador queda en `;`: el comando acepta `;` o `,`, y también
   el "CSV (delimitado por comas)" común de Excel.
3. (Opcional) Juntar las fotos en una carpeta, cada una con el nombre del
   código de fábrica: `PIC-ACERO.jpg`, `BRO-SET.png`… (JPG, PNG o WebP de
   hasta 5 MB). Si se usa `--imagenes`, **todas** las filas deben tener su
   foto. Sin `--imagenes`, las herramientas quedan sin foto y se les puede
   subir después desde el catálogo.
4. Desde `backend\`, con el venv activo:

   ```powershell
   python manage.py importar_herramientas C:\carga\herramientas.csv --imagenes C:\carga\fotos
   ```

   `--usuario <nombre>` elige qué Administrador firma las altas (por
   defecto, el primero activo).
5. Si alguna fila tiene un error, **no se guarda ninguna**. El comando
   lista todos los errores con el número de fila de Excel (la cabecera es
   la fila 1) y el motivo:

   ```
   No se importó ninguna herramienta. Corrige estas filas y vuelve a intentar:
     Fila 3: codigo: Solo letras, números y guiones entre ellos (sin espacios).
     Fila 5: codigo: ya existe una herramienta con el código EXI-1
     Fila 7: no existe el proveedor «Nadie»
   ```

   Corregir el CSV y volver a correr el mismo comando.

`docs\plantilla_herramientas.sql` muestra el mismo alta hecho a mano en
PostgreSQL (tabla `herramientas` y su fila en `historial_costos`), con los
nombres reales de las columnas. No valida nada ni deja auditoría: es una
referencia; lo recomendado es el comando.

## Pruebas y verificaciones

```powershell
# Backend (desde backend\, con el venv activo)
python manage.py test apps

# Frontend (desde frontend\)
npx tsc -b          # tipos
npx oxlint src      # lint
npx vite build      # compilación de producción
```

## Estructura de carpetas

### Backend (`backend/`)

```
config/                 settings.py (lee .env), urls.py
apps/
  usuarios/             cuentas, roles, sucursales, login JWT
  catalogo/             herramientas, fotos, costos, promociones; comandos cargar_demo y cargar_fotos_demo
  proveedores/
  movimientos/          entradas, salidas, ajustes y stock
  transferencias/
  indicadores/          EOQ, ROP, ABC, panel, cierre diario, antigüedad, Excel (sin tablas propias)
  auditoria/            historial de cambios (signals)
media/                  fotos subidas (no se versiona)
```

Cada app sigue Clean Architecture:

```
<app>/
  domain/               entidades y reglas puras (sin Django)
  use_cases/            casos de uso; reciben repositorios como interfaces
  infrastructure/       modelos ORM, repositorios concretos, migrations/
  interfaces/api/       serializers, vistas y urls de DRF (solo orquestan)
  tests.py
```

### Frontend (`frontend/src/`)

```
app/                    router.tsx, layout/ (barra lateral), providers/ (tema, TanStack Query), paginas/ (404 y error)
components/ui/          sistema de diseño: Button, Input, PasswordInput, Field, Modal, Table…
features/<feature>/     auth, catalogo, movimientos, transferencias, promociones, proveedores,
                        dashboard, reportes, usuarios, auditoria
  api/                  llamadas a la API
  hooks/                hooks de TanStack Query
  components/
  pages/
shared/                 api/ (cliente HTTP, tokens, errores), formato/ (fechas en hora de La Paz), hooks/, types/
```

Las reglas visuales están en `docs/DISENO.md`.

## Roles

| Puede… | Administrador | Supervisor | Empleado |
|---|:-:|:-:|:-:|
| Ver panel, catálogo, stock, indicadores (EOQ, ROP, ABC), proveedores y promociones | ✔ | ✔ | ✔ |
| Ver el historial de movimientos | Todas las sucursales | Todas las sucursales | Solo su sucursal |
| Registrar entradas, salidas e ingresos por lote | Todas las sucursales | Solo su sucursal | Solo su sucursal |
| Registrar ajustes de stock (con motivo) | Todas las sucursales | Su sucursal | — |
| Solicitar transferencias | Desde cualquier sucursal | Solo desde su sucursal | Solo desde su sucursal |
| Completar o rechazar transferencias | ✔ | ✔ (no completa las que pidió él) | — |
| Crear, editar y borrar herramientas | ✔ | ✔ (sin cambiar el costo) | — |
| Cambiar el costo unitario | ✔ | — | — |
| Poner y quitar promociones | Todas las sucursales | Su sucursal | — |
| Cierre diario y antigüedad del stock (y su Excel) | Todas las sucursales | Su sucursal | — |
| Ver la auditoría | ✔ | ✔ | — |
| Gestionar proveedores | ✔ | — | — |
| Gestionar cuentas (crear, editar, desactivar, restablecer contraseña) | ✔ | — | — |

Supervisor y Empleado siempre tienen una sucursal asignada; el
Administrador es global. Las cuentas no se borran: se desactivan.

## Seguridad

- `DEBUG`, `DJANGO_SECRET_KEY`, `DJANGO_ALLOWED_HOSTS`, `DATABASE_URL` y
  `CORS_ALLOWED_ORIGINS` salen de `backend/.env`, que no se versiona. Sin
  `DJANGO_SECRET_KEY`, o con el texto de ejemplo `cambia-esto`, Django no arranca.
- Toda la API exige token salvo el login (`/api/token/`), su renovación y
  el cierre de sesión (`/api/token/logout/`), que piden el refresh token.
  La documentación Swagger es pública solo con `DEBUG=True`.
- El token de acceso dura 30 minutos y el de renovación, 1 día. Cerrar
  sesión pone el refresh token en la lista negra (app
  `token_blacklist` de SimpleJWT); para borrar los vencidos:
  `python manage.py flushexpiredtokens`.
- Tras 5 intentos fallidos de login seguidos (mismo usuario y misma IP), el
  login responde 429 durante 5 minutos.
- Los mensajes de SimpleJWT (login fallido, token vencido o inválido) salen
  en español con una traducción propia en `backend/locale/es/` (el `.po` es
  la fuente; después de editarlo, `python manage.py compilemessages -l es`,
  que requiere GNU gettext).

## Despliegue (fuera del alcance)

El proyecto se entrega y se demuestra en `http://localhost`, con el
servidor de desarrollo de Django y el de Vite. Publicarlo en internet
(servidor web, HTTPS, dominio) queda **fuera del alcance**. Lo que haría
falta del lado de Django ya está preparado, pero apagado:

- **HTTPS** (`DJANGO_HTTPS=1` en `backend/.env`). Activa la redirección de
  http a https, HSTS y las cookies solo por https (`config/seguridad.py`).
  **No depende de `DEBUG`**: sin `DJANGO_HTTPS`, con `DEBUG=True` o
  `DEBUG=False`, el sistema funciona igual en `http://localhost`. No
  activarla sin HTTPS de verdad: el navegador dejaría de guardar las cookies
  y todo redirigiría a https.
  - Pensado para correr detrás de un servidor web (por ejemplo nginx) que
    atiende el HTTPS y le pasa la petición a Django con el encabezado
    `X-Forwarded-Proto`.
  - HSTS arranca en 1 hora porque los navegadores lo recuerdan y no se puede
    deshacer; se sube con `DJANGO_HSTS_SECONDS` cuando el HTTPS ya esté
    probado. HSTS para subdominios y la lista de precarga quedan apagados a
    propósito (son los 2 avisos que deja `check --deploy`).
- `DEBUG=False` y un `DJANGO_ALLOWED_HOSTS` con el dominio real.
- **Tope de subida de archivos.** El tope de 5 MB de la foto de una
  herramienta lo revisa Django recién cuando el archivo ya llegó entero:
  un archivo de 200 MB se recibe completo antes de responder 400. Sí se
  revisa el contenido (un archivo que no es imagen da 400 aunque se llame
  `.png`). El riesgo es bajo: el formulario rechaza la foto antes de
  enviarla, solo el Administrador y el Supervisor con sesión pueden subir
  fotos, y Django guarda en un archivo temporal lo que pasa de 2,5 MB (no
  llena la memoria). Cortar antes le toca al servidor web del despliegue:
  en nginx, `client_max_body_size 6m;`.

`python manage.py check --deploy` muestra lo que falta: con el `.env` de
desarrollo da 5 avisos (HSTS, redirección a https, cookies seguras y
`DEBUG`); con `DJANGO_HTTPS=1` y `DEBUG=False` quedan solo los 2 de HSTS
mencionados.

Los tokens de sesión se guardan en el `localStorage` del navegador, que es
lo habitual en una API con JWT: con HTTPS y sin código de terceros en la
página, el riesgo es bajo.
