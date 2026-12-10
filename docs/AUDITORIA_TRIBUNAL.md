# Auditoría previa a la defensa — WALL-E · Inventario multisucursal

Fecha: 03/12/2026 · Rama auditada: `main` (commit `6157321`) · Modo: solo lectura (no se modificó código, no se hicieron commits ni `migrate`).

**Cómo se comprobó**

- Backend: `manage.py test apps` dio **357 pruebas OK** y **98 % de cobertura** (sin contar migraciones ni archivos de pruebas). `makemigrations --check` no encontró cambios pendientes. `check --deploy` dio 5 avisos.
- Frontend: `tsc -b` y `oxlint src` pasan sin errores; `vite build` compila bien. `npm audit --omit=dev` encontró **2 vulnerabilidades (1 alta)**.
- 30 pruebas propias de verificación, con el cliente de pruebas de Django contra una base temporal aparte (`test_eoq_verif_tribunal`, ya borrada). Todas pasan, es decir, **cada hallazgo marcado como "verificado" se reprodujo**. El caso concreto va en la columna "Cómo reproducirlo".
- Cálculos rehechos a mano con la base real de desarrollo, solo con lecturas.
- Tiempos y cantidad de consultas medidos en 17 endpoints con los datos reales (1361 movimientos).
- **No se revisó en el navegador:** la consola sin errores, el modo oscuro y lo visual. Esos puntos quedan como pendientes de comprobar (ver D-9).

---

## A. Resumen

1. **Veredicto: listo CON CONDICIONES.** El núcleo (stock, movimientos inmutables, transferencias, EOQ/ROP/ABC y auditoría) es sólido, está probado y aguanta concurrencia real: dos salidas simultáneas no dejan el stock negativo (verificado).
2. **Hay un fallo de seguridad que hay que cerrar antes de la defensa:** la `SECRET_KEY` real es la misma que está publicada en `backend/.env.example` (versionado). Con ella se firma un token de Administrador válido (verificado).
3. **Una historia no está construida (HU10, ingreso por lote)** y el backlog oficial (.docx) y `ESTADO_DEL_PROYECTO.md` contradicen lo que hace el sistema. Un jurado que lea los documentos lo nota enseguida.
4. **Reglas por sucursal inconsistentes:** un Supervisor puede vaciar la sucursal de otro con una transferencia que él mismo solicita y aprueba, o con un ajuste negativo. En cambio, promociones y cierre diario sí están limitados a su sucursal.
5. Con la Tanda 1 (unas 9 h) el sistema queda defendible. Puntaje global actual: **6,5/10**.

---

## B. Hallazgos (de más grave a menos grave)

Gravedad: **Crítico** = rompe datos, seguridad o una historia de usuario · **Alto** = un jurado lo encuentra probando 5 minutos · **Medio** = se nota si revisan el código · **Bajo** = estética o detalle. "V" = verificado con prueba o ejecución; "L" = comprobado leyendo el código; "S" = sospecha.

| N° | Gravedad | Área | Qué falla | Archivo:línea | Cómo reproducirlo | Arreglo propuesto | Esfuerzo (min) |
|---|---|---|---|---|---|---|---|
| 1 | Crítico | Seguridad | La `SECRET_KEY` de `backend/.env` es **idéntica** a la publicada en `backend/.env.example`, que está en git. SimpleJWT firma con ella (HS256), así que cualquiera con el repo puede **forjar un token de Administrador**. (V) | `backend/.env.example:8`, `backend/config/settings.py:26` | Se toma el payload de un access token del admin y se firma con `settings.SECRET_KEY` (la del ejemplo): `jwt.encode(payload, KEY, "HS256")` → `GET /api/usuarios/usuarios/` con ese token → **200** | Poner un marcador (`<generar-una-clave-propia>`) en `.env.example`, generar una clave nueva en `.env` y hacer que `settings.py` se niegue a arrancar si la clave es el marcador o tiene menos de 50 caracteres. Al rotarla se invalidan los tokens viejos | 10 |
| 2 | Crítico | Funcionalidad (HU10) | **No existe el ingreso de mercadería por lote**: no hay endpoint, caso de uso ni pantalla. CA1–CA3 sin cumplir. (V) | `backend/apps/movimientos/interfaces/api/urls.py` (solo CRUD + `ajustes` + `stock`); `grep -ri lote apps/ frontend/src` solo aparece en `cargar_demo.py` | Buscar en Swagger `/api/docs/`: no hay ninguna operación de lote; tampoco hay una pantalla | `POST /api/movimientos/lote/` con `[{herramienta, tipo_unidad, cantidad}]` y una sucursal; un caso de uso que llama a `registrar_entrada` por línea dentro de **una** `transaction.atomic()` y devuelve los errores indexados (`{"lineas": {"2": {"cantidad": [...]}}}`); pantalla con filas dinámicas; pruebas de "una línea mala no guarda ninguna" | 150 |
| 3 | Crítico | Reglas / IDOR (HU12) | Un **Supervisor de B solicita una transferencia desde A y él mismo la completa**: mueve el stock de otra sucursal sin la autorización del encargado del origen. Solo se valida la sucursal del Empleado. (V) | `backend/apps/transferencias/use_cases/gestionar_transferencias.py:83` y `:111-121` | Como `supb` (Supervisor de B): `POST /api/transferencias/ {origen: A, destino: B, cantidad: 50}` → 201, y luego `POST /api/transferencias/{id}/completar/` → **200**. El stock de A queda en 0 | Al solicitar: el Supervisor también solo desde su sucursal (como el Empleado). Al completar o rechazar: solo un Administrador o el Supervisor **de la sucursal origen**, y nunca el mismo que la solicitó. Agregar pruebas | 30 |
| 4 | Alto | Reglas / IDOR (HU27) | Un Supervisor registra **ajustes negativos (y salidas) en otra sucursal**. El README lo permite para entradas y salidas, pero no justifica los ajustes. Es inconsistente con promociones y cierre diario, que sí se limitan a su sucursal. (V) | `backend/apps/movimientos/use_cases/registrar_movimiento.py:90` y `:181` | Como `supa`: `POST /api/movimientos/ajustes/ {sucursal: B, sentido: NEGATIVO, cantidad: 10, motivo: "x"}` → **201** | Extender la regla de `:90` al Supervisor en los ajustes (y decidir si también en las salidas). Documentar la decisión en el README | 15 |
| 5 | Alto | Seguridad (datos de demo) | En la base de desarrollo, las cuentas **Supervisor `Marvin` y `Beymar` son superusuarios de Django** (`is_staff` e `is_superuser` en True): en `/admin/` se saltan todas las reglas (ver N° 9). (V) | Datos (tabla `usuarios`), no código | `Usuario.objects.values_list('username','rol','is_superuser')` → `('Marvin','SUPERVISOR',True,True)` | Quitar `is_staff` e `is_superuser` a los no-Administradores desde `/admin/` (es un cambio de datos, no de código) | 5 |
| 6 | Alto | Auditoría (HU3/HU13) | **Restablecer una contraseña no deja ningún registro** en el historial: como la contraseña se excluye de la "foto", el UPDATE parece no tener cambios y se descarta. (V) | `backend/apps/auditoria/infrastructure/signals.py:37` y `:102` | Admin: `POST /api/usuarios/usuarios/{id}/restablecer-password/` → 204. Las filas de `historial_modificaciones` de ese usuario siguen siendo las mismas | En `pre_save`, comparar el hash viejo con el nuevo sin guardarlo y, si cambió, registrar un UPDATE con `{"password": "(cambiada)"}` | 20 |
| 7 | Alto | Seguridad (HU2) | **Cerrar sesión no invalida el refresh token**: sigue sirviendo durante 1 día (está documentado como pendiente, pero el jurado lo pregunta). (V) | `frontend/src/features/auth/hooks/useLogout.ts:9`; `backend/config/settings.py:167` | Login → guardar `refresh` → "cerrar sesión" → `POST /api/token/refresh/` con ese refresh → **200** | `rest_framework_simplejwt.token_blacklist` + `POST /api/token/logout/` que pone el refresh en la lista negra; `ROTATE_REFRESH_TOKENS` y `BLACKLIST_AFTER_ROTATION`. *Requiere `migrate` de la app de terceros: lo corre el equipo* | 40 |
| 8 | Alto | Seguridad | **No hay límite de intentos de login** (fuerza bruta). (V) | `backend/config/settings.py:155` (sin `DEFAULT_THROTTLE_*`) | 30 `POST /api/token/` con una contraseña mala → los 30 responden 401 y nunca 429 | `ScopedRateThrottle` en `CustomTokenObtainPairView` (por ejemplo `5/min`) y un mensaje en español en el frontend para el 429 | 15 |
| 9 | Alto | Seguridad / HU7 | El **admin de Django** usa `ModelAdmin` genérico: (a) en Usuario, la contraseña aparece como **campo de texto con el hash** (si se escribe una clave ahí, se guarda en texto plano); (b) en Herramienta, el **costo unitario se cambia sin fila en `historial_costos`** (se salta HU7 CA2). El README manda a los usuarios a `/admin/`. (V) | `backend/apps/usuarios/admin.py:10`, `backend/apps/catalogo/admin.py:5` | Superusuario → `/admin/usuarios/usuario/<id>/change/` muestra `<input type="text" name="password" value="pbkdf2…">`; en `/admin/catalogo/herramienta/<id>/change/` el costo es editable y `HistorialCosto` queda en 0 filas | Registrar Usuario con una subclase de `django.contrib.auth.admin.UserAdmin` (que agregue `rol` y `sucursal`); en Herramienta, `readonly_fields = ["costo_unitario"]` (o pasar por el caso de uso) | 20 |
| 10 | Alto | Validaciones / Errores | **Las cantidades enormes provocan un error 500** (desborde del entero de PostgreSQL). Con `DEBUG=True` se muestra la página técnica de Django con el traceback. (V) | `backend/apps/movimientos/interfaces/api/serializers.py:23` y `:34`; `transferencias/.../serializers.py:19`; `catalogo/.../serializers.py:55` (sin `max_value`) | `POST /api/movimientos/ {tipo_unidad: CAJA, cantidad: 200000000}` en una herramienta de 12 por caja → **500**; `PATCH /api/catalogo/herramientas/{id}/ {unidades_por_caja: 99999999999}` → **500** | `max_value` en `EnteroEstricto` (por ejemplo 1 000 000 en cantidad y 10 000 en unidades por caja), validar en el caso de uso que `cantidad × unidades_por_caja` cabe en el entero, y el mismo tope en `shared/validacion` | 20 |
| 11 | Alto | Frontend | **No hay ruta 404 ni `errorElement`**: una URL inexistente, o un fallo al descargar una página diferida, muestra la pantalla por defecto de React Router **en inglés** ("Unexpected Application Error! 404 Not Found"). (L) | `frontend/src/app/router.tsx:48` | Abrir `http://localhost:5173/cualquier-cosa` | `{ path: '*', element: <NoEncontradaPage/> }` dentro de `AppLayout` y un `errorElement` en español con un botón "Recargar" | 25 |
| 12 | Alto | Documentación | El **backlog oficial está desactualizado** (12/10/2026): dice "17 hechas, 4 parciales, 6 pendientes", y en HU7, HU8, HU14, HU23 y HU25 pone "Aún no está construido" o "Falta incorporarlo". En el código hay 24 hechas, 2 parciales (HU15 y HU25) y 1 pendiente (HU10). También dice que el historial es solo del Administrador, pero el Supervisor también lo ve. (V) | `docs/Historias_Backlog_Sprint_Walle.docx` §2.2 y §5.1 | Leer §5.1 y comparar con la tabla de la sección D | Actualizar el estado, los "criterios cumplidos" y el "estado en el sistema" de cada HU. Anotar en §5.2 los cambios (proveedores, Supervisor en el historial, EOQ por sucursal) | 60 |
| 13 | Alto | Documentación | `ESTADO_DEL_PROYECTO.md` **contradice el código**: (a) dice "EOQ/ROP usan la demanda **estimada**", pero usan la observada (HU21); (b) describe "actualizar la demanda", que se eliminó (hay una prueba que espera 404); (c) cabecera del "27/10, Sprint 4, rama sprint4"; (d) "npm audit: 0 vulnerabilidades", pero hoy hay 2; (e) la lista de tablas auditadas no incluye Promoción. (V) | `ESTADO_DEL_PROYECTO.md:7`, `:125`, `:148-152`, `:82` | Comparar con `indicadores/domain/formulas.py:61` y `indicadores/tests.py:614` | Corregir esas líneas y fecharlo al 03/12 | 30 |
| 14 | Alto | Documentación | **`docs/GUIA_DE_ESTUDIO.md` no existe** (es parte de lo que se pidió revisar). (V) | `docs/` | `ls docs` | Escribirla: fórmulas con el ejemplo resuelto, reglas por rol, decisiones de diseño y las preguntas de la sección E | 90 |
| 15 | Medio | Calidad / mensajes | **Texto con mojibake** (UTF-8 codificado dos veces) en 4 archivos del último merge, incluido un **mensaje de la API**: "No existe esa sucursal o no estÃ¡ activa". (V) | `backend/apps/indicadores/interfaces/api/views.py:108,127,143`; `indicadores/domain/entities.py:136-177`; `indicadores/interfaces/api/serializers.py:84`; `frontend/src/features/dashboard/api/indicadoresApi.ts:110-113` | `GET /api/indicadores/productos-para-pedir/?sucursal=999` → la respuesta contiene "estÃ¡" | Reemplazar `Ã¡→á`, `Ã³→ó`, `Ãº→ú` y revisar la codificación del editor | 10 |
| 16 | Medio | Reglas / BD (HU6) | Una herramienta **recién creada con costo unitario no se puede borrar** (409), aunque no tenga movimientos, porque su fila de `historial_costos` es PROTECT. Como **no hay baja lógica**, un alta con un error de tipeo queda para siempre en catálogo, ABC, EOQ y panel. (V) | `backend/apps/catalogo/infrastructure/models.py:95-97`; `repositories.py:102` | Admin: alta `{codigo:"TYPO-1", costo_unitario:"10.00", imagen}` → 201; `DELETE` → **409** | Opción A: campo `activa` (con `makemigrations`) y excluir las inactivas de indicadores y selectores. Opción B: si no hay movimientos, transferencias ni promociones, borrar también su historial de costos. Documentar la decisión | 60 |
| 17 | Medio | Seguridad / Auditoría | **El Supervisor ve el historial de auditoría completo**: todas las sucursales y los cambios de cuentas que hace el Admin (incluidos datos personales). (V) | `backend/apps/auditoria/use_cases/consultar_historial.py:26` | Como `supa`: `GET /api/auditoria/historial/?tabla=usuarios.Usuario` → 200 con registros | Para el Supervisor, ocultar `usuarios.Usuario` y filtrar por su sucursal (los registros guardan `sucursal_id` en los datos), o reservar el historial al Admin como dice el backlog | 30 |
| 18 | Medio | Seguridad / alcance | **El Empleado lee el historial de movimientos de otras sucursales.** (V) | `backend/apps/movimientos/interfaces/api/views.py:58` | Como `empa` (sucursal A): `GET /api/movimientos/?sucursal=B` → 200 con los movimientos de B | Decidirlo: si es intencional (HU11), documentarlo en la tabla de roles; si no, para el Empleado filtrar por `actor.sucursal_id` | 15 |
| 19 | Medio | Rendimiento | `GET /api/movimientos/` (y `/api/transferencias/`) **no tienen paginación**: hoy son 297 KB con 1361 movimientos y crecen sin límite. El resto de endpoints usan de 1 a 9 consultas y responden en menos de 40 ms. (V) | `backend/apps/movimientos/interfaces/api/views.py:58` | `GET /api/movimientos/` → lista completa (297 KB) | Paginación como la del historial (`pagina` y `tamano`), o hacer obligatorio el filtro por herramienta | 30 |
| 20 | Medio | Frontend | `QueryClient` usa los valores por defecto: **3 reintentos** (los errores 403/404 tardan unos 7 s en aparecer) y **cerrar sesión no limpia la caché** (si otra persona entra en la misma pestaña, ve datos del usuario anterior hasta que se recargan). (L) | `frontend/src/app/providers/QueryProvider.tsx:8`; `features/auth/hooks/useLogout.ts:9` | Abrir `/indicadores?herramienta=999999` (S: medir la demora) | `retry: (n, e) => n < 1 && !esError4xx(e)` y `queryClient.clear()` al cerrar e iniciar sesión | 15 |
| 21 | Medio | Frontend | **Si el token vence en medio de un formulario** (refresh vencido tras 1 día), `window.location.assign('/login')` recarga la página y **se pierde lo escrito sin aviso**. (L) | `frontend/src/shared/api/httpClient.ts:79` | Dejar la pestaña abierta más de 24 h, llenar un formulario y enviar | Mostrar un modal "Tu sesión venció" con login en el mismo lugar (sin recargar) y reintentar la petición, o guardar un borrador en `sessionStorage` | 60 |
| 22 | Medio | Frontend | En **Indicadores y Movimientos**, si falla la carga del catálogo **no se muestra ningún error** (queda un select vacío). (L) | `frontend/src/features/dashboard/pages/IndicadoresPage.tsx:38`; `features/movimientos/pages/MovimientosPage.tsx:75` | Detener el backend y abrir `/indicadores` | Agregar el `<Aviso tono="error">` que ya tienen las otras páginas | 15 |
| 23 | Medio | Calidad / pruebas | **La suite de pruebas es muy lenta** con el hasher de contraseñas por defecto (PBKDF2): con coverage se vieron unas 170 de 357 pruebas en 35 min. Con un hasher rápido de pruebas: **357 en 42 s**. Si el jurado pide "córranlas", se espera mucho. (V) | `backend/config/settings.py` (sin settings de pruebas) | `python manage.py test apps` | En pruebas, `PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]` (con un `settings_test.py` o detectando `test` en `sys.argv`) | 10 |
| 24 | Medio | Calidad / pruebas | **No hay prueba de concurrencia en el repo**: el `select_for_update` (la regla estrella de HU9) no se prueba, porque no hay ningún `TransactionTestCase`. Con una prueba propia de dos hilos se comprobó que funciona: una salida 201, la otra 400, stock final 2. (V) | `backend/apps/movimientos/tests.py` | `grep -r TransactionTestCase apps` → sin resultados | Agregar la prueba de dos hilos con `threading.Barrier` (está en el anexo) | 30 |
| 25 | Medio | Calidad / pruebas (HU1) | **Ninguna prueba verifica que el login devuelva rol y sucursal** (HU1 CA1): `get_token` tiene 0 % de cobertura. (V) | `backend/apps/usuarios/interfaces/api/serializers.py:59-66` | `coverage report -m` → faltan las líneas 59-66 | Una prueba que haga login y decodifique los claims `rol` y `sucursal_id` | 10 |
| 26 | Medio | Cálculos (ABC) | La pantalla **ABC clasifica por unidades** y Reportes **por valor**: el mismo producto puede ser A en una y B en otra. El docstring dice "No hay costo unitario en el catálogo", lo que es falso desde HU7. (L) | `backend/apps/indicadores/use_cases/clasificar_abc.py:14` | Comparar `/abc` con el ABC de `/reportes` | Corregir el docstring y hacer que la pantalla ABC muestre **las dos** columnas (unidades y valor), o pasarla a valor con una explicación | 20 |
| 27 | Medio | Cálculos (HU21) | **La demanda observada no se anualiza**: con menos de 12 meses de historia (una herramienta nueva), la D usa unos pocos meses de ventas como si fueran un año y subestima el EOQ y el ROP. (L) | `backend/apps/indicadores/domain/formulas.py:61-71` | Una herramienta con 2 meses de ventas: D = las ventas de 2 meses | `D = ventas × 365 / días_con_historia` (con un mínimo de unos 30 días), y mostrarlo en `fuente_demanda` | 30 |
| 28 | Medio | Cálculos / defensa | **Los números cambian cada día** (ventana móvil de 365 días). El ejemplo MAR-16 del informe (D=258, EOQ 75,72, ROP 9,9) **hoy da D=252, EOQ 74,83, ROP 9,67** (las 7 cajas no cambian). (V) | `backend/apps/indicadores/use_cases/calcular_eoq.py:34-39` | Ver la sección D-3 | Recalcular las cifras del informe el día anterior a la defensa, o explicar la ventana móvil en la diapositiva | 15 |
| 29 | Medio | Funcionalidad (HU25) | CA1 dice "**cada** reporte tiene Exportar a Excel", pero **Productos para pedir, Reposición e Historial no lo tienen** (solo Cierre, Antigüedad, ABC y Reportes). (V) | `frontend/src/features/dashboard/pages/ProductosParaPedirPage.tsx`, `ReposicionPage.tsx`, `auditoria/pages/HistorialPage.tsx` | Abrir esas pantallas | Agregar el endpoint `/excel/` con el mismo caso de uso y el componente `ExportarExcel` | 45 |
| 30 | Medio | Seguridad / dependencias | `npm audit` encuentra **1 vulnerabilidad alta y 1 moderada** en `react-router` 7.18.3 (afectan sobre todo al SSR, pero el jurado ve "high"). (V) | `frontend/package.json` | `npm audit --omit=dev` | `npm audit fix` (sube versión menor) y volver a correr tsc y build | 5 |
| 31 | Medio | Base de datos | Las reglas viven **solo en la aplicación**: no hay CHECK `cantidad > 0` ni `cantidad_unidades > 0` (`PositiveIntegerField` acepta 0), ni CHECK `origen <> destino` en transferencias, y nada impide un `UPDATE` de movimientos desde fuera de la API. (L) | `backend/apps/movimientos/infrastructure/models.py:40-43`; `transferencias/infrastructure/models.py:35-42` | `Movimiento.objects.create(..., cantidad=0, cantidad_unidades=0)` se guarda | `CheckConstraint` en los dos modelos (`makemigrations`). Opcional: trigger o regla `ON UPDATE DO INSTEAD NOTHING` documentada | 30 |
| 32 | Medio | Instalación | El README obliga a **saltar al paso 5** (levantar el servidor) para asignar el rol en `/admin/` y crear sucursales: `createsuperuser` deja el rol en Empleado. No dice que `DEMO_PASSWORD` tiene que cumplir la política (si no, el comando se detiene). Con una base recién migrada, `cargar_demo --usuarios` **sí funciona** (verificado: 20 herramientas, 1354 movimientos, login de `empleado_central` OK). (V) | `README.md` pasos 2-3; `backend/apps/catalogo/management/commands/cargar_demo.py:157` | `DEMO_PASSWORD=1234` → "No se crearon las cuentas de demo: …" | Comando `inicializar` (sucursales y admin con rol) o un `createsuperuser` que asigne ADMINISTRADOR; anotar en el README la política de contraseñas | 30 |
| 33 | Bajo | Arquitectura | **Ciclo entre bounded contexts**: `movimientos.use_cases` importa `indicadores.domain.formulas` (la conversión caja↔unidad) e `indicadores` importa `movimientos`. La conversión (HU26) pertenece al catálogo. (L) | `backend/apps/movimientos/use_cases/registrar_movimiento.py:23`; `indicadores/domain/formulas.py:109` | `grep "from apps.indicadores" apps/movimientos` | Mover `cajas_a_unidades` y `unidades_a_cajas` a `catalogo/domain/` (o `comun/`) y reexportar | 20 |
| 34 | Bajo | Cálculos | Para el ROP del panel se suma también el **stock de sucursales inactivas**, aunque ahí no se puede vender ni transferir. (L) | `backend/apps/indicadores/use_cases/panel_auditoria.py:47-54` | Desactivar una sucursal con stock: la alerta no se dispara | Sumar solo las sucursales activas | 10 |
| 35 | Bajo | Seguridad | Imágenes: el tamaño (5 MB) se revisa **después** de recibir el archivo completo; no hay tope en el servidor (`DATA_UPLOAD_MAX_MEMORY_SIZE` no cubre archivos). El tipo sí se valida por contenido con Pillow (verificado: un PHP renombrado a `.png` da 400). (L) | `backend/apps/catalogo/use_cases/gestionar_herramientas.py:129-137` | Subir un archivo de 200 MB: se recibe entero antes del 400 | `client_max_body_size` en el servidor web o un `FILE_UPLOAD_HANDLERS` que corte; documentarlo | 15 |
| 36 | Bajo | Calidad | **Código muerto**: `EsSupervisor`, `EsEmpleado` y `EsAdministradorOSupervisor` no se usan; `frontend/README.md` es la plantilla de Vite en inglés; `src/assets/vite.svg` y `public/icons.svg` no se usan; `docker-compose.yml` no se usa (lo reconoce ESTADO). (V) | `backend/apps/usuarios/interfaces/api/permissions.py:21,26,46`; `frontend/README.md` | `grep -r EsSupervisor apps` → solo la definición | Borrar, o reemplazar `frontend/README.md` por un enlace al README raíz | 15 |
| 37 | Bajo | Calidad | **Duplicación**: `_actor(request)` está copiado en 8 vistas (y `views_estadisticas` importa el `_actor` privado de `views`); la conversión caja→unidad está repetida en 3 formularios del frontend. (V) | `grep -rn "def _actor" apps` → 8; `AjusteForm.tsx:41`, `MovimientoForm.tsx:38`, `SolicitudForm.tsx:44` | — | `apps/usuarios/interfaces/api/actor.py::actor_de(request)`; `features/catalogo/conversion.ts` | 20 |
| 38 | Bajo | Seguridad (producción) | `check --deploy` da 5 avisos (HSTS, SSL redirect, cookies seguras, `DEBUG`); los tokens se guardan en `localStorage` (documentado). (V) | `backend/config/settings.py` | `python manage.py check --deploy` | Un bloque `if not DEBUG:` con las 4 opciones; mencionarlo como "fuera de alcance (despliegue)" | 10 |
| 39 | Bajo | Base de datos | La unicidad **sin distinguir mayúsculas** (username y nombre de proveedor) solo vive en el caso de uso; el `unique` de la base sí distingue: hay una carrera teórica. (L) | `backend/apps/proveedores/infrastructure/models.py:10` | Dos altas simultáneas de "Acme" y "ACME" | `UniqueConstraint(Lower("nombre"), name=…)` (`makemigrations`) | 20 |
| 40 | Bajo | Validaciones | El `\d` de Python acepta dígitos Unicode ("٣٣٣٣٣٣٣") en el teléfono; el frontend los rechaza. (L) | `backend/apps/comun/reglas.py:33` | `POST /api/proveedores/ {telefono: "٣٣٣٣٣٣٣"}` (S) | `re.compile(r"\+?[0-9 -]+")` | 5 |
| 41 | Bajo | Frontend | En el login, toda respuesta que no sea 401 (400, 429 o 500) muestra "No se pudo conectar con el servidor", lo que confunde cuando el servidor sí respondió. (L) | `frontend/src/features/auth/pages/LoginPage.tsx:41` | Provocar un 500 o un 429 (tras el N° 8) | Usar `mensajeDeError` y tratar el 429 aparte ("Demasiados intentos…") | 10 |

### Lo que se probó y está bien (para la defensa)

- **Stock nunca negativo, también con concurrencia:** dos salidas simultáneas de 8 con stock 10 dan 201 + 400 y el stock final es 2 (verificado con dos hilos reales sobre PostgreSQL).
- Movimientos **inmutables**: PUT, PATCH y DELETE dan 405; en `/admin/` son de solo lectura.
- Transferencias: completar dos veces da 409, y rechazar una completada también da 409 (con bloqueo de la fila).
- Cantidades `0`, `-1`, `"2.5"`, `"1e3"`, `2.0` y `true` dan 400. Una salida de 2 cajas (24 u.) con 20 en stock da 400. Una sucursal inactiva da 400. El Empleado en otra sucursal recibe 403.
- Promoción sobre una herramienta no estancada: 409 con un mensaje claro.
- Un usuario desactivado: su access y su refresh dan 401.
- Imagen falsa (PHP con extensión `.png`): 400. El formato se toma del contenido, no de la extensión.
- Sin datos: EOQ/ROP responden 200 con `null` y `datos_faltantes` (HU15 CA3, HU16 CA3, HU17 CA3).
- `makemigrations --check`: sin cambios. FKs con PROTECT en todo lo histórico; índices en `(sucursal, fecha)` de movimientos, `(herramienta, -fecha)` de costos y `-fecha` del historial.
- Rendimiento: el panel usa 5 consultas en 15 ms, ABC 2 en 5 ms y productos para pedir 5 en 10 ms, con 1361 movimientos. No se encontraron consultas N+1.
- Las validaciones del frontend y del backend usan las mismas reglas: nombre, usuario, teléfono, código, montos y enteros estrictos.

---

## C. Mejoras que no son fallas (por impacto frente a esfuerzo)

| # | Mejora | Impacto | Esfuerzo |
|---|---|---|---|
| 1 | `settings_test.py` con hasher MD5: las pruebas pasan de más de 1 h a 42 s y se pueden correr **en vivo** frente al tribunal | Muy alto | 10 min |
| 2 | Agregar al repo la prueba de concurrencia de dos hilos (N° 24): demuestra `select_for_update` con evidencia | Muy alto | 30 min |
| 3 | GitHub Actions o un script `verificar.ps1` que corra pruebas, tsc, oxlint y build con un comando | Alto | 30 min |
| 4 | Pruebas del frontend con Vitest para `shared/validacion` y `session.ts` (hoy hay 0) | Alto | 90 min |
| 5 | Una "fecha de corte" fija para la demo (`--hasta`) para que los indicadores no cambien de un día a otro | Alto | 45 min |
| 6 | ABC con dos columnas (por unidades y por valor) y la explicación del criterio (pregunta segura de IO II) | Medio | 40 min |
| 7 | Tiempo de entrega **por proveedor** (HU8 ya existe), con la herramienta pudiendo sobrescribirlo | Medio | 60 min |
| 8 | Endpoint `/api/me/` y refrescar los claims al cambiar el rol (hoy el frontend usa el rol del token, que puede quedar viejo hasta 30 min) | Medio | 30 min |
| 9 | Capturas y un diagrama de capas en el README | Medio | 30 min |
| 10 | Registrar en la auditoría los inicios de sesión fallidos y exitosos | Bajo-medio | 30 min |

---

## D. Autoevaluación (1–10)

| # | Área | Puntaje | Justificación | Qué falta para el 10 |
|---|---|---|---|---|
| 1 | Funcionalidad vs. backlog | **7** | 24 de 27 historias cumplen sus criterios. HU10 no existe, HU25 es parcial (CA1) y HU15 sigue parcial (no hay un registro de flete y aduana). | HU10, Excel en todos los reportes y gastos de importación detallados |
| 2 | Reglas de negocio | **7** | El stock, la inmutabilidad, la doble resolución y las promociones están bien y probados, también con concurrencia. Pero el Supervisor opera sobre otras sucursales y se aprueba a sí mismo, y no hay baja lógica de herramientas. | N° 3, 4 y 16 |
| 3 | Cálculos | **8** | EOQ, ROP, cajas, ABC y días sin venta coinciden a mano. Sin datos devuelven `null` y la lista de faltantes; con D=0 no hay división por cero (EOQ=0). Falta anualizar la D, y el ABC difiere entre pantallas. | N° 26, 27 y 28 |
| 4 | Seguridad | **4** | Hay una clave secreta publicada que permite forjar un token de Administrador, no hay límite de intentos, cerrar sesión no invalida el refresh, hay superusuarios Supervisor, un 500 con la página técnica y un admin genérico. Los permisos por rol en el backend sí están bien. | N° 1, 5, 7, 8, 9 y 10 |
| 5 | Validaciones | **8** | El frontend y el backend comparten reglas; los enteros y montos son estrictos y el backend no acepta datos inválidos. Faltan topes máximos. | N° 10 y 40 |
| 6 | Auditoría | **7** | Signals en 7 tablas, con el autor y el origen (usuario o comando) correctos. Pero el reseteo de contraseña no queda registrado, el admin cambia costos sin historial y el Supervisor ve todo el historial. | N° 6, 9 y 17 |
| 7 | Base de datos | **7** | PROTECT bien elegido, índices para las consultas frecuentes y migraciones limpias. Faltan CHECK de cantidades y de origen ≠ destino, y la unicidad sin distinguir mayúsculas en la base. | N° 31 y 39 |
| 8 | Rendimiento | **8** | Agregaciones con 1–9 consultas por endpoint y menos de 40 ms; páginas con carga diferida. Movimientos y transferencias no tienen paginación. | N° 19 |
| 9 | Frontend | **6** | Hay estados de carga, vacío y error en casi todas las pantallas y rutas protegidas por rol. Faltan la 404 y el `errorElement`, hay 2 pantallas sin error, reintentos lentos, se pierde el formulario si vence el token y la caché no se limpia. **No se revisó** en el navegador la consola ni el modo oscuro. | N° 11, 20, 21 y 22, y revisar en el navegador |
| 10 | Calidad del código | **7** | Las capas se respetan (ningún `domain/` ni `use_cases/` importa Django), el backend tiene 98 % de cobertura y tsc/oxlint pasan limpios. Pero hay mojibake, código muerto, duplicación, 0 pruebas en el frontend y una suite lenta. | N° 15, 23–25 y 33–37, y pruebas del frontend |
| 11 | Documentación | **4** | El backlog oficial y ESTADO contradicen el código y falta la guía de estudio. El README sí es fiel. | N° 12, 13 y 14 |
| 12 | Instalación desde cero | **7** | Verificado: con una base recién migrada, `cargar_demo --usuarios` carga todo y la cuenta de demo entra. Pero hay que saltar al paso 5 para el admin y no se aclara la política de `DEMO_PASSWORD`. | N° 32 |

**Puntaje global: 6,5 / 10.**

**Veredicto honesto:** técnicamente está por encima del promedio de un proyecto académico. La arquitectura es limpia, la cobertura es alta, los cálculos son correctos y la concurrencia está bien resuelta. Pero hoy un jurado estricto encuentra en pocos minutos tres cosas que bajan mucho la nota: la clave secreta publicada, la historia HU10 ausente y un backlog oficial que dice lo contrario del sistema. Con la Tanda 1 sube a un 8 aproximado; con la 1 y la 2, a 8,5–9.

### Estado real de las 27 historias

| HU | Estado | Nota |
|---|---|---|
| HU1 | ✔ | Claims sin prueba (N° 25) |
| HU2 | ✔ con reparo | Cerrar sesión solo actúa en el cliente (N° 7) |
| HU3 | ✔ con reparo | No queda en la auditoría (N° 6) |
| HU4 | ✔ | |
| HU5 | ✔ | |
| HU6 | ✔ con reparo | 409 sin movimientos si hay historial de costo (N° 16) |
| HU7 | ✔ con reparo | Se salta desde `/admin/` (N° 9) |
| HU8 | ✔ | "Pedidos asociados" = herramientas asociadas |
| HU9 | ✔ | Concurrencia verificada; desborde (N° 10) |
| **HU10** | **✘** | **No implementada** (N° 2) |
| HU11 | ✔ | |
| HU12 | ✔ con reparo | Autoaprobación entre sucursales (N° 3) |
| HU13 | ✔ con reparo | N° 6, 9 y 17 |
| HU14 | ✔ | |
| HU15 | Parcial | S y H sí; no hay registro de gastos de importación |
| HU16 | ✔ | Por herramienta (el proveedor ya existe; mejora C-7) |
| HU17–HU20 | ✔ | Verificado a mano |
| HU21 | ✔ con reparo | Sin anualizar (N° 27) |
| HU22 | ✔ | |
| HU23 | ✔ | Solo estancadas, verificado |
| HU24 | ✔ | |
| HU25 | Parcial | Falta en 3 reportes (N° 29) |
| HU26 | ✔ | Conversión en `indicadores/domain` (N° 33) |
| HU27 | ✔ con reparo | Supervisor en otra sucursal (N° 4) |

### D-3. Cálculos rehechos a mano (base real, 03/12/2026)

D = salidas reales de los últimos 365 días (HU21); EOQ = √(2DS/H); cajas = ⌈EOQ / caja⌉; ROP = D/365 × L.

| Herramienta | D | S | H | L | Caja | EOQ (sistema / a mano) | Cajas | ROP (sistema / a mano) | Stock | ¿Pedir? |
|---|---|---|---|---|---|---|---|---|---|---|
| MAR-16 | 252 | 100 | 9 | 14 | 12 | 74,83 / 74,83 | 7 (84 u.) | 9,67 / 9,67 | 102 | No |
| TAL-13 | 64 | 150 | 84 | 30 | 4 | 15,12 / 15,12 | 4 (16 u.) | 5,26 / 5,26 | 2 | **Sí** |
| SIE-CIR | 6 | 150 | 138 | 25 | 2 | 3,61 / 3,61 | 2 (4 u.) | 0,41 / 0,41 | 9 | No |

Con el D=258 del ejemplo del enunciado se obtiene EOQ 75,72, 7 cajas y ROP 9,90, igual que el informe: la fórmula está bien, pero el dato cambia cada día. **ABC (80/95):** LLA-AJU10 es A con un acumulado previo de 77,33 % (el acumulado propio es 81,63 %); SER-CAR es B con un previo de 93,69 %; ATO-12V, sin ventas, es C. Coincide con la regla del "acumulado anterior". **Por sucursal (MAR-16):** Central D=168 → EOQ 61,10, ROP 6,44; Sucursal 2 D=84 → EOQ 43,20, ROP 3,22.

---

## E. Las 15 preguntas más difíciles del tribunal

1. **¿Qué pasa si dos empleados venden la última unidad al mismo tiempo?** Las dos salidas toman `SELECT … FOR UPDATE` sobre la fila de la herramienta *antes* de leer el stock; la segunda espera, ve el stock ya descontado y recibe 400. Se probó con dos hilos. → `movimientos/infrastructure/repositories.py::bloquear_stock`, `use_cases/registrar_movimiento.py:101-109`.
2. **¿Por qué el stock no es una columna?** Se deriva de la suma de movimientos inmutables (entradas, salidas, ajustes y transferencias), así no puede desincronizarse y queda auditable. → `movimientos/domain/stock.py`.
3. **Si cambio las unidades por caja, ¿cambia el stock histórico?** No: cada movimiento guarda `cantidad_unidades` cuando se registra. → `movimientos/infrastructure/models.py:43`.
4. **¿Qué D usan EOQ y ROP?** Las salidas reales de los últimos 365 días; si no hubo ventas, la estimada del catálogo. Ajustes y transferencias no cuentan. → `indicadores/domain/formulas.py:61`. *(Prepararse para "¿y con 2 meses de historia?": N° 27.)*
5. **¿Por qué el ABC es por unidades y no por valor, como dice la teoría?** Se decidió antes de que existiera el costo unitario (HU7). Reportes ya usa el valor. → `indicadores/use_cases/clasificar_abc.py`. *(Corregir el N° 26 antes de la defensa.)*
6. **¿Qué pasa con el EOQ si H = 0 o falta S?** Devuelve `null` con `datos_faltantes`, nunca divide por cero. → `formulas.py:22-38`, `calcular_eoq.py:48-56`.
7. **¿Cómo garantizan que una transferencia no se completa dos veces?** `select_for_update` sobre la transferencia y la revisión de que su estado sea PENDIENTE dentro de la misma transacción; si no, 409. → `transferencias/infrastructure/repositories.py::obtener_para_resolver`.
8. **¿Un Supervisor puede sacar stock de la otra sucursal?** *Hoy sí* (N° 3 y 4). Respuesta después del arreglo: solo desde su sucursal, y aprueba el encargado del origen. → `gestionar_transferencias.py`.
9. **¿Qué pasa con los tokens al cerrar sesión?** Hoy se borran solo en el navegador; el refresh dura 1 día. Después del arreglo: lista negra. → `useLogout.ts`, `settings.py:167`.
10. **¿Dónde está la regla de negocio, en la vista o en el modelo?** En ninguno de los dos: en `use_cases/`, puros, que reciben repositorios como interfaces. Las vistas solo traducen las excepciones a HTTP. → cualquier `interfaces/api/views.py` + `use_cases/`.
11. **¿Cómo se registra la auditoría sin que el programador se acuerde?** Con signals `pre_save`, `post_save` y `post_delete` sobre 7 modelos, más un middleware que publica el request para conocer al autor. → `auditoria/infrastructure/signals.py`, `interfaces/middleware.py`.
12. **¿Se puede alterar el historial?** No por la API ni por el admin (solo lectura). En la base sí, con acceso directo (ver N° 31). → `auditoria/admin.py`.
13. **¿Cómo validan que la foto sea realmente una imagen?** Pillow abre el contenido y el formato sale de ahí, no de la extensión: JPG, PNG o WebP de hasta 5 MB. → `catalogo/interfaces/api/serializers.py:23-29`, `use_cases/gestionar_herramientas.py:129`.
14. **¿Qué pasa si se desactiva una sucursal con stock o transferencias pendientes?** No acepta movimientos (400), completar responde 409 y su stock *sigue sumando* al ROP del panel (N° 34). → `registrar_movimiento.py:87`, `transferencias/interfaces/api/views.py:135`.
15. **¿Por qué no se puede borrar una herramienta y qué hago con una mal cargada?** PROTECT por la trazabilidad (movimientos, costos, promociones). *Hoy no hay baja lógica* (N° 16): conviene llevar decidida la respuesta. → `catalogo/infrastructure/models.py:95`.

---

## F. Plan de arreglos por tandas

Rama `auditoria-tribunal`, sin push, sin `migrate` (solo `makemigrations`) y sin Co-Authored-By.

**Tanda 1: críticos y altos (N° 1–14), unas 8 h 50 min**

| Orden | N° | Qué | min |
|---|---|---|---|
| 1 | 1 | Rotar la SECRET_KEY, poner un marcador en `.env.example` y la validación en settings | 10 |
| 2 | 5 | Quitar el superusuario a `Marvin` y `Beymar` (cambio de datos: lo hace el equipo o se aprueba aparte) | 5 |
| 3 | 3, 4 | Reglas de sucursal del Supervisor en transferencias y ajustes, con sus pruebas | 45 |
| 4 | 6 | Registrar en la auditoría el cambio de contraseña | 20 |
| 5 | 8 | Límite de intentos en el login | 15 |
| 6 | 9 | `UserAdmin` y costo de solo lectura en el admin | 20 |
| 7 | 10 | Topes máximos en cantidades y unidades por caja (backend y frontend) | 20 |
| 8 | 11 | Página 404 y `errorElement` en español | 25 |
| 9 | 7 | Lista negra de refresh y endpoint de logout (*el equipo corre `migrate`*) | 40 |
| 10 | 2 | HU10 ingreso por lote (backend, frontend y pruebas) | 150 |
| 11 | 12, 13 | Actualizar el backlog .docx y ESTADO | 90 |
| 12 | 14 | Escribir `docs/GUIA_DE_ESTUDIO.md` | 90 |

**Tanda 2: medios (N° 15–32), unas 7 h 40 min**

Mojibake (10) · baja lógica o borrado de herramientas sin movimientos (60) · alcance del historial para el Supervisor (30) · alcance de movimientos del Empleado (15) · paginación de movimientos y transferencias (30) · reintentos y limpieza de caché (15) · sesión vencida sin perder el formulario (60) · errores en Indicadores y Movimientos (15) · hasher rápido en pruebas (10) · prueba de concurrencia (30) · prueba de claims del login (10) · ABC con unidades y valor y docstring (20) · anualizar D (30) · recalcular las cifras del informe (15) · Excel en 3 reportes (45) · `npm audit fix` (5) · CHECK constraints (30) · comando `inicializar` y README (30).

**Tanda 3: bajos y mejoras (N° 33–41 y la sección C), unas 2 h 05 min los bajos; las mejoras opcionales C-3 a C-10 suman unas 6 h**

Mover la conversión caja↔unidad (20) · ROP solo con sucursales activas (10) · tope de subida (15) · código muerto (15) · duplicación de `_actor` y de la conversión en el frontend (20) · bloque de producción en settings (10) · unicidad sin distinguir mayúsculas en la base (20) · regex del teléfono (5) · mensajes del login (10). Mejoras C-3 a C-10 según el tiempo.

---

### Anexo: pruebas de verificación

Las 30 pruebas que confirman los hallazgos se escribieron fuera del repo (en el scratchpad de la sesión) y corren con:

```
PYTHONPATH=<carpeta> python manage.py test verif_tribunal --settings=verif_settings
```

`verif_settings` usa una base de prueba propia y el hasher MD5. Si se aprueba, se pueden incorporar al repo como pruebas de regresión en la Tanda 1 o 2 (las que hoy "confirman la falla" pasarían a afirmar el comportamiento corregido).

---

## G. Qué se arregló (Tanda 1, rama `auditoria-tribunal`, 03/12/2026)

Un commit por punto, sin push. Al cerrar: 396 pruebas del backend en verde
(~35 s), y `tsc`, `oxlint` y build del frontend sin errores.

| Commit | Qué se hizo | Hallazgos |
|---|---|---|
| `08fe4ac` | Hasher MD5 solo al correr `manage.py test`: la suite completa pasa de más de 1 h a ~35 s | N° 23, mejora C-1 |
| `9490a49` | El Supervisor solo solicita transferencias desde su sucursal, no completa las que pidió él (sí puede rechazarlas) y solo ajusta stock en su sucursal; el frontend esconde o bloquea esas opciones. 9 pruebas | N° 3, N° 4 (ajustes) |
| `1a3c406` | `.env.example` trae `cambia-esto` y el backend no arranca con ese texto ni con la clave vacía. 3 pruebas | N° 1 (cerrado: el dueño cambió su clave el 05/12) |
| `2c22028` | Topes: 100.000 por operación (unidades o cajas), 1.000.000 unidades ya convertidas y 10.000 unidades por caja: 400 en vez de 500. Los formularios repiten el tope. 7 pruebas | N° 10 |
| `7c70050` | Restablecer o cambiar la contraseña queda en el historial como `password: (oculta) → (cambiada)`, nunca el hash | N° 6 |
| `bd1fb9d` | `POST /api/token/logout/` pone el refresh en la lista negra (`token_blacklist`; pide `migrate`) y el frontend lo llama al cerrar sesión. Tras 5 logins fallidos (usuario + IP), 429 durante 5 minutos, con su mensaje en el login. 7 pruebas, incluida la de los claims del token | N° 7, N° 8, N° 25, N° 41 (429) |
| `badea45` | `/admin/`: Usuario con `UserAdmin` (la contraseña no se ve como texto y se cambia cifrada); herramientas e historial de costos de solo lectura. 3 pruebas | N° 9 |
| `1152d8b` | Página 404 dentro del marco con «Volver al Panel», y pantalla de error de rutas en español | N° 11 |
| `e9941df` | Backlog .docx y `ESTADO_DEL_PROYECTO.md` con el estado real de las historias y la regla de la demanda (observada; sin ventas, estimada). `docs/GUIA_DE_ESTUDIO.md` recuperada de la rama `pulido-entrega` y puesta al día | N° 12, N° 13, N° 14 |
| `ea5d5e1` | HU10: `POST /api/movimientos/lote/` y pantalla «Ingreso por lote»: hasta 50 entradas de una sucursal en una sola transacción (una línea mala no guarda ninguna; el error va en su fila). 11 pruebas. Documentos actualizados | N° 2 |
| `58fe5e9` | `npm audit fix` sin `--force`: react-router y react-router-dom 7.18.3 → 7.18.7, set-cookie-parser 2.7.2 → 2.7.3; 0 vulnerabilidades | N° 30 |

**Estado de las historias después de la Tanda 1:** 25 hechas y 2
parciales (HU15 y HU25). Las notas «con reparo» de HU2, HU3, HU7, HU12,
HU13 (en parte) y HU27 de la sección D ya no aplican.

**Hecho por el dueño del proyecto (05/12/2026):** corrió `migrate`
(tablas de `token_blacklist`), puso una `DJANGO_SECRET_KEY` nueva en
`backend/.env` (cierra el **N° 1**) y les quitó `is_superuser` /
`is_staff` a las cuentas Supervisor `Marvin` y `Beymar` desde `/admin/`
(cierra el **N° 5**).

**N° 4 cerrado (05/12/2026):** el Supervisor ya registra entradas,
salidas e ingresos por lote solo en su sucursal (commit «Supervisor:
entradas, salidas e ingreso por lote solo en su sucursal»).

**Sobre los números de commit:** son los de `git log main..HEAD`. El de
`npm audit fix` apareció primero en la terminal como `762eee7`; se le
agregó la nota de `ESTADO_DEL_PROYECTO.md` con `--amend` antes de seguir
y quedó como `58fe5e9`. `762eee7` ya no está en la rama.

### Después de la Tanda 1 y Tanda 2 (05/12/2026)

| Commit | Qué se hizo | Hallazgos |
|---|---|---|
| `e685330` | HU15 dada por hecha: el desglose de flete y aduana queda fuera del alcance | HU15 |
| `c173817` | HU25: Excel en Productos para pedir, Reposición EOQ e Historial | N° 29 (HU25) |
| `658def2` | El Supervisor registra entradas, salidas e ingresos por lote solo en su sucursal | N° 4 |
| `a8f9491` | Comandos `exportar_datos` / `importar_datos` (respaldo completo en un .zip) | — |
| `42ff552` | Comando `importar_herramientas` (alta masiva desde CSV) y plantillas | — |
| `10c9c6b` | El Empleado solo ve el historial de movimientos de su sucursal (403 / 404 en otra) | N° 18 |
| `a1bba6c` | Mojibake corregido en indicadores (comentarios) | N° 15 |
| `a61c47b` | ABC: clase por valor al lado de la clase por unidades | N° 26 |
| `caeedc3` | Login: un 500 o un 400 ya no dicen «No se pudo conectar» | N° 41 |
| `8dfcb64` | Sin reintentos en errores 4xx y caché vacía al cerrar sesión | N° 20 |
| `955037d` | Aviso con «Reintentar» si falla la carga del catálogo o de las sucursales | N° 22 |
| `500c5ac` | Paginación en movimientos y transferencias (50 por página, hasta 100) | N° 19 |
| `ab1773a` | Prueba de concurrencia de `select_for_update`, con prueba de control | N° 24 |
| `b2dad64` | Restricciones CHECK en movimientos y transferencias (migraciones movimientos 0009 y transferencias 0006: **falta `migrate`**) | N° 31 |
| `c998038` | Comando `inicializar` (sucursales y primer Administrador) y README sin pasar por `/admin/` | N° 32 |

**Estado de las historias:** las 27 hechas.

### Merge de `herramienta-activa` y N° 17 (09/12/2026)

`origin/main` traía `286d136` «Merge herramienta-activa en main» (baja
lógica de herramientas con el campo `activa` y borrado real si no tiene
movimientos), que esta rama no tenía. Se juntó con merge (sin rebase).

| Commit | Qué se hizo | Hallazgos |
|---|---|---|
| `476bc74` | Merge de `origin/main`. Conflictos resueltos conservando las dos cosas: `_registrar` recibe `es_transferencia` (permisos de sucursal, tanda) y `exigir_activa` (baja lógica); las vistas atrapan `CantidadExcesivaError` y `HerramientaInactivaError`; Movimientos, Indicadores y Transferencias conservan los permisos del Supervisor y solo ofrecen herramientas activas. Ajustes por la combinación: el ingreso por lote rechaza en su línea una herramienta inactiva (antes daba 500) y su pantalla solo ofrece activas; `docs/plantilla_herramientas.sql` escribe `activa_herramienta`; la prueba del historial de una inactiva lee la respuesta paginada (N° 19). 8 pruebas nuevas o ampliadas (lote, Supervisor que completa una pendiente de una herramienta ya desactivada y que no ajusta una inactiva, Excel de reposición y productos para pedir, `exportar_datos`/`importar_datos` conservan `activa`, `importar_herramientas` y la plantilla SQL la dejan activa) | N° 16 |
| `ad98a5b` | El Supervisor ve en la auditoría solo su sucursal (movimientos, promociones, transferencias de las que es origen o destino, el registro de su sucursal) y el catálogo común (herramientas y proveedores), sin los cambios de cuentas de usuario. Igual en la consulta, el Excel y las opciones de los filtros. Lista blanca: una tabla auditada nueva queda fuera para el Supervisor hasta que se diga a quién pertenece. 6 pruebas | N° 17 |

**Migraciones:** la única nueva es `catalogo/0009_herramienta_activa`
(depende de la 0008); no choca con las de las tandas (movimientos 0009,
transferencias 0006) porque son de otras apps, y `makemigrations --check`
no detecta cambios: no hizo falta migración de merge. **Falta `migrate`**
(catalogo 0009, además de las del N° 31).

**N° 16 cerrado** por `herramienta-activa`: baja lógica (solo el
Administrador desactiva o reactiva; la inactiva conserva su historial y
sigue en reportes y auditoría, pero no se opera con ella ni aparece en
reposición, productos para pedir ni promociones) y borrado real cuando no
tiene movimientos, transferencias ni promociones (su historial de costos
y su foto se van con ella).

**Al cerrar:** 487 pruebas del backend en verde (~45 s), y `tsc`, `oxlint`
y build del frontend sin errores.

### Tanda 3, parte recomendada (rama `tanda-3`, 09/12/2026)

Antes de la defensa del 12/12 se hizo solo lo rápido y sin riesgo. Un
commit por punto, sin `migrate` (no hay migraciones nuevas).

| Commit | Qué se hizo | Hallazgos |
|---|---|---|
| `ab425a8` | Topes de 10.000.000 unidades al año para la demanda anual y de 365 días para el tiempo de entrega, en el caso de uso del catálogo (alta, edición e `importar_herramientas`) y en el formulario. Antes, un número enorme daba 500 («entero fuera de rango»). 4 pruebas | N° 42 (nuevo, de la revisión para la demo) |
| `f5ce02a` | Teléfono: solo dígitos 0-9 (el `\d` de Python aceptaba «٣٣٣٣٣٣٣»). 3 casos de prueba | N° 40 |
| `9e7a110` | El ROP general suma solo el stock de sucursales activas, con la misma regla en el panel, el endpoint de ROP y el ROP general de EOQ por sucursal. 2 pruebas | N° 34 |
| `c2e3918` | Fuera `EsSupervisor`, `EsEmpleado`, `EsAdministradorOSupervisor`, `vite.svg` e `icons.svg` (antes se confirmó con `git grep` en todo el repo y el build que nada los usa); `frontend/README.md` en español. `docker-compose.yml` se queda: tiene cambios locales, se usa | N° 36 |
| `178ee18` | HTTPS, HSTS y cookies seguras solo con `DJANGO_HTTPS=1`, que no viene puesta y **no depende de `DEBUG`**: con el `.env` actual el sistema sigue igual en `http://localhost`. README: «Despliegue (fuera del alcance)». 3 pruebas (Django arrancado con DEBUG True y False) | N° 38 |
| `ad5f5ec` | Documentado en el README y en el código que el tope de 5 MB se revisa con el archivo ya recibido, y que el corte previo le toca al servidor web | N° 35 (solo documentado) |
| `edfcbba` | Mensajes de SimpleJWT en español en la API («Usuario o contraseña incorrectos…», «El token venció.»), con una traducción propia en `backend/locale/es/`. 3 pruebas | Revisión para la demo |
| `a933c36` | Prueba que limita las consultas SQL de Productos para pedir, el panel, ABC e Indicadores: iguales con 3 y con 15 herramientas, y como máximo 8. Comprobado que falla si se mete una N+1 | Medición del 09/12 |

**Medición del 09/12/2026 (antes de esta tanda):** con los datos reales
(50 herramientas, 1361 movimientos), las pantallas de compra hacían de 2
a 6 consultas, sin N+1, y respondían en 5 a 13 ms dentro de Django y en
55 a 75 ms en el navegador. La lentitud que se veía era una consola de
Vite trabada.

**Revisión para la demo (09/12/2026):** 1395 GET a la base real con los 3
roles y 2397 envíos de formularios con entradas absurdas (en una base de
prueba). El único 500 fue el del N° 42.

**Sobre la cantidad de herramientas en Estadísticas:** cuenta también las
inactivas, igual que la pantalla ABC (herramienta-activa decidió que una
inactiva siga en los reportes). Se deja así: contar solo las activas
descuadraría el ABC por valor cuando una inactiva tuvo ventas.

**Al cerrar:** 501 pruebas del backend en verde (~46 s), y `tsc`, `oxlint`
y build del frontend sin errores.

**Queda pendiente:**
- **Para después de la defensa:** N° 33 (mover la conversión caja↔unidad
  a un módulo común), N° 37 (función repetida para armar el usuario de la
  petición en 8 vistas y conversión de cajas repetida en 3 formularios) y
  N° 39 (unicidad sin distinguir mayúsculas en la base; pide `migrate`).
- **Decidido no hacer por ahora:** N° 21 (sesión vencida en medio de un
  formulario) y N° 27 (anualizar la demanda).
- **Para decidir:**
  - N° 28: actualizar el ejemplo MAR-16 del informe. Al 05/12/2026 da
    D = 250, EOQ 74,54 → 7 cajas (84 u.), ROP 9,59 y stock 102.

