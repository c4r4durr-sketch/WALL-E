# Cambios para el informe

> Diferencias entre el código y `Informe_Walle_Importaciones.docx` /
> `Historias_Backlog_Sprint_Walle.docx`. Cada punto dice qué cambiar en el
> informe (o qué decidir) y por qué. Se agregan puntos a medida que avanzan
> las historias; se marcan como resueltos cuando el informe se actualiza.

## Pendientes de decidir

1. **Diccionario de datos: v7 (16 tablas) vs. base real (18).** Ver
   `docs/COMPARACION_DICCIONARIO_v7.md`. Coinciden 7 tablas, con columnas
   distintas: `sucursales`, `usuarios`, `proveedores`, `herramientas`,
   `transferencias`, `promociones` e `historial_modificaciones`. Del v7 no
   existen 9: tres tienen equivalente (`costos` → `historial_costos`;
   `ingresos_inventario` y `salidas_inventario` → `movimientos`), dos no se
   guardan (`calculo_eoq_rop` se calcula al consultar; `sesiones_usuario`
   no hace falta con JWT), `presentaciones` es el campo `tipo_unidad`, y
   `marcas`, `categorias` y `lotes_compra` no se implementaron. La base
   suma `historial_costos`, `movimientos` y 9 tablas internas de Django.
   En todas, las claves son bigint autoincremental, no varchar(8).
   Recomendación: el diccionario del informe sale de
   `docs/DICCIONARIO_DE_DATOS.md` (las 9 tablas del dominio), y el v7 se
   presenta como diseño inicial con la tabla de equivalencias.

2. **¿Dónde viven los reportes?** El informe habla de un "Módulo de
   Reportes y Auditoría", pero los 7 módulos del backend no incluyen
   `reportes`. Se está implementando así: cierre diario (HU14), antigüedad
   (HU22) y Excel (HU25) en `indicadores`; historial de modificaciones
   (HU13) en `auditoria`. El diagrama de paquetes debería reflejarlo.

## Para corregir en el informe

### Capítulo 2 (delimitación)
3. **Umbral de estancamiento.** 2.3 dice "sin salidas en 1 mes"; el
   backlog (HU22), la tabla 11 y el sistema usan **40 días**. Unificar a
   40 días.

### Capítulo 3 (diseño)
4. **Rutas de la API en los diagramas de secuencia.** Las reales son:
   | Informe | Sistema |
   |---|---|
   | `POST /api/usuarios/` | `POST /api/usuarios/usuarios/` |
   | `POST /api/herramientas/` | `POST /api/catalogo/herramientas/` |
   | `POST /api/indicadores/eoq` | `GET /api/indicadores/eoq/<id>/` (y `GET .../rop/<id>/`): son consultas, no crean nada |
   | `GET /api/reportes/estancadas` | `GET /api/indicadores/antiguedad/` (HU22, ver punto 18) |

5. **Cuatro capas "en cada módulo".** `indicadores` no tiene capa
   `infrastructure` porque no tiene tablas propias: usa los repositorios de
   `catalogo` y `movimientos` a través de sus interfaces. Decirlo así en
   3.2.1 en lugar de afirmar que los 7 módulos tienen las cuatro capas.

6. **Clasificación ABC.** Existe en el sistema (`GET /api/indicadores/abc/`
   y pantalla "Indicadores") pero no aparece en el informe. Agregarla a la
   tabla 12 (Asistente de Compras) y al objetivo específico de EOQ/ROP.
   Hoy clasifica por **unidades vendidas**; con el costo unitario de HU7 se
   podría clasificar por **valor** (unidades × costo), que es la forma
   clásica. Decidir cuál se documenta (cambiarlo en el código es poco).

### Historias de usuario y backlog
7. **HU7: "Actualización de precios" → "Actualización de costos".** La
   historia, sus criterios y el sistema hablan del **costo unitario de
   compra**, no de un precio de venta (el sistema no tiene ventas POS).
   Proponer renombrarla. Implementación: campo `costo_unitario` y tabla
   nueva `historial_costos` (fecha, usuario, costo anterior y nuevo); solo
   el Administrador lo cambia. Además: un costo cargado no se puede borrar,
   solo reemplazar, y una herramienta con historial de costos no se elimina
   (409). Agregar la tabla al diccionario.

8. **HU8, CA3.** Dice "un proveedor con pedidos asociados no puede
   eliminarse", pero el sistema no registra pedidos. Se implementa como
   "un proveedor con **herramientas** asociadas no puede eliminarse; solo
   desactivarse". El tiempo de entrega (HU16) sigue en la herramienta.
   Otras decisiones de HU8 a documentar (se tomó la opción conservadora):
   - **quién escribe**: la HU dice "como administrador" y la tabla 9 lista
     Administrador y Supervisor para todo el módulo. Se aplicó **solo el
     Administrador** registra, edita, desactiva o elimina; Supervisor y
     Empleado consultan. Si el Supervisor también debe gestionar
     proveedores, es un cambio de una línea;
   - **datos**: nombre y teléfono obligatorios, correo opcional (CA1 nombra
     los tres; muchos proveedores solo dan teléfono). Nombre único sin
     distinguir mayúsculas. No se agregaron otros campos (dirección, NIT,
     persona de contacto) porque el criterio no los pide;
   - un proveedor **inactivo** no se puede asignar a herramientas nuevas;
     las que ya lo tenían lo conservan;
   - cada herramienta tiene **un** proveedor (opcional), no varios.

9. **HU15 está completa** (decidido el 05/12/2026, ya marcada como Hecha
   en el backlog). Cumple sus tres criterios (S y H por herramienta, no
   negativos, "datos faltantes" si no están). El desglose de gastos de
   importación (flete, aduana) **queda fuera del alcance**: no es un
   criterio de la historia. Si se quisiera, sería una historia nueva.

10. **Cuentas de usuario (HU3/HU4/HU5, tabla 8).** Comportamiento a
    documentar:
    - las cuentas **no se eliminan**, se **desactivan** (quedan
      referenciadas por movimientos, transferencias y el historial); una
      cuenta desactivada no puede iniciar sesión;
    - nadie puede desactivarse ni quitarse el rol de Administrador a sí
      mismo, y siempre queda al menos un Administrador activo;
    - política de contraseñas: mínimo 8 caracteres, no comunes, no solo
      números, no parecida al usuario; se aplica al crear, editar y
      restablecer;
    - el nombre de usuario es único sin distinguir mayúsculas.

11. **Zona horaria.** El sistema trabaja en hora de La Paz (UTC-4): "hoy"
    para el cierre diario y los días sin venta se cuentan en esa zona.
    Mencionarlo en los supuestos o en el diseño.

12. **HU14, cierre diario.** CA2 pide "cada salida y el total del día";
    el sistema muestra **todos** los movimientos del día (entradas,
    salidas, transferencias y ajustes) con totales por tipo, y destaca las
    salidas y su total. Ajustar la redacción del criterio o de la tabla 11.
    Permisos (opción conservadora, tabla 11): Administrador cualquier
    sucursal, **Supervisor solo la suya**, Empleado no lo ve. Vive en el
    módulo `indicadores` (ver punto 2).

13. **HU13, historial de modificaciones.** La HU dice "como administrador,
    quiero un registro **oculto**" y CA4 "solo lectura en el panel de
    administración"; la tabla 11 lista Administrador y Supervisor. Ahora
    hay una pantalla propia (`/historial`, solo lectura) para
    **Administrador y Supervisor**, con filtros por fechas, usuario, tabla
    y acción, y el detalle de qué cambió. Actualizar CA4 ("solo lectura,
    visible para Administrador y Supervisor") y quitar "oculto" o aclarar
    que es oculto para el Empleado. Además, el historial ahora también
    registra **proveedores**, que no estaban en CA1.

14. **Módulo `auditoria` con cuatro capas.** Ya no está vacío: tiene
    entidades, repositorio de solo lectura, caso de uso y API. Los signals
    (infraestructura) siguen siendo los únicos que escriben el historial.

15. **Foto del producto (fase 1 de diseño).** Nueva columna
    `herramientas.imagen_herramienta` (ruta del archivo; los archivos
    viven en `backend/media/productos/`, fuera del repo). Toda herramienta
    nueva **debe** tener foto (JPG, PNG o WebP, máx. 5 MB, recortada 1:1
    en el formulario); las ya cargadas quedan sin foto y la pantalla
    muestra "Sin foto". No estaba en ninguna HU: agregarla al criterio de
    HU6 ("registrar herramienta con su foto") y al diccionario de datos.
    El alta de herramientas ahora se envía como `multipart/form-data`.
    El historial de modificaciones guarda la ruta de la foto, no el
    archivo.

16. **Rediseño visual del frontend.** Modo claro y oscuro, barra lateral
    con grupos (Inventario, Análisis, Compras, Administración) y catálogo
    en tarjetas con foto. Las reglas están en `docs/DISENO.md`. Si el
    informe trae capturas de pantalla, hay que rehacerlas.

### Sprint 4
17. **HU21, las fórmulas usan la demanda observada.** Corregido contra el
    backlog (CA4: «las fórmulas usan automáticamente la demanda
    observada»): EOQ, ROP, el pedido sugerido y las alertas del panel
    calculan con D = salidas reales de los últimos 12 meses (sin ajustes
    ni transferencias). Solo si la herramienta no vendió nada en ese
    período se usa la demanda estimada del catálogo (con D = 0 el EOQ
    sería 0 y nunca habría alerta). Se toma el total de 12 meses sin
    anualizar. `GET .../eoq/<id>/` y `.../rop/<id>/` devuelven además
    `demanda_usada` y `fuente_demanda` (OBSERVADA o ESTIMADA).
    **Base de datos:** sin cambios; la demanda anual del catálogo ya no se
    sobrescribe. Se quitó la acción manual
    `POST .../eoq/<id>/actualizar-demanda/` de la primera versión.

18. **HU22, reporte de antigüedad.** `GET /api/indicadores/antiguedad/`
    y pantalla `/antiguedad`. **Base de datos:** sin cambios (se calcula
    con los movimientos y el catálogo). Decisiones: tramos 0–30, 31–40,
    41–90 y más de 90 días (el corte de 40 es el de estancamiento); días
    desde la última **salida** real, o desde el primer movimiento si nunca
    se vendió; valor inmovilizado = stock × costo unitario (HU7), sin
    sumar las herramientas que no tienen costo. Permisos como el cierre
    diario: Administrador todas o una sucursal, Supervisor la suya,
    Empleado no. El panel (HU24) sigue mostrando las estancadas a todos.

19. **HU23, promociones. Base de datos: tabla nueva `promociones`**
    (migración `catalogo.0007_promociones`): `cod_promocion`,
    `cod_herramienta`, `cod_sucursal`, `descuento_promocion` (1–90, CHECK),
    `fecha_inicio_promocion`, `fecha_fin_promocion` (CHECK fin ≥ inicio),
    `motivo_promocion`, `activa_promocion`, `cod_usuario`,
    `fecha_registro_promocion`. Agregarla al diccionario, al diagrama
    entidad-relación (herramientas, sucursales y usuarios 1 ──< promociones)
    y al diagrama de clases. Se audita en `historial_modificaciones`.
    Una herramienta con promociones no se puede eliminar (409, igual que
    con movimientos). API: `GET/POST /api/indicadores/promociones/` y
    `POST .../promociones/<id>/terminar/`; pantalla `/promociones` y botón
    "Promocionar" en Antigüedad del stock.
    Ajustado al backlog («Como supervisor, quiero marcar las herramientas
    estancadas con una etiqueta de promoción»; CA1 solo estancadas, CA2
    visible en las listas y se puede quitar):
    - es una **etiqueta** por herramienta y sucursal con un **descuento
      opcional en %** (el sistema no tiene precio de venta; solo informa
      el descuento que aplica el mostrador). **Base de datos:**
      `descuento_promocion` pasa a admitir NULL (migración
      `catalogo.0008_descuento_opcional`, `ALTER COLUMN ... DROP NOT
      NULL`; el CHECK 1–90 se mantiene y deja pasar NULL);
    - solo sobre herramientas **estancadas** en esa sucursal (> 40 días,
      la regla de HU22);
    - empieza el día en que se crea y dura hasta una fecha de fin elegida;
      una sola vigente por herramienta y sucursal; no se edita ni se
      borra, se **quita** (activa = false);
    - la pone y la quita el **Supervisor en su sucursal** y el
      **Administrador en cualquiera**; el Empleado no (403); **todos los
      roles** la ven;
    - la etiqueta se ve en las listas: catálogo (tarjetas y tabla, con la
      sucursal), tabla de estancadas del panel, Antigüedad y Promociones;
    - vive en `indicadores` (reglas) + `catalogo` (tabla): `indicadores`
      sigue sin tablas propias (punto 5).

20. **HU25, exportar a Excel.** **Base de datos:** sin cambios. Endpoints
    `GET /api/indicadores/cierre-diario/excel/`, `.../antiguedad/excel/` y
    `.../abc/excel/` (.xlsx con título, filtros, fecha de generación y
    totales). Decisiones: se exportan los tres reportes con tabla, con los
    mismos filtros y permisos que su pantalla (cierre y antigüedad:
    Administrador y Supervisor de su sucursal; ABC: todos). Si la HU pide
    exportar otro listado (por ejemplo, el catálogo o los movimientos), se
    agrega con el mismo módulo `indicadores/interfaces/excel.py`.
    Dependencia nueva: `openpyxl` 3.1.5.
    Comparado con el backlog: CA1 (botón en cada reporte) y CA2 (columnas
    y totales) ya se cumplían; se agregó CA3: un reporte vacío no genera
    archivo (el endpoint responde 409 con el aviso y el botón lo muestra
    sin descargar).
    **Completada el 05/12/2026** (CA1, «cada reporte»): se agregaron
    `GET /api/indicadores/productos-para-pedir/excel/?sucursal=`,
    `GET /api/indicadores/reposicion/excel/` y
    `GET /api/auditoria/historial/excel/` (mismos filtros que la pantalla;
    hasta 5.000 filas, las más recientes, y el encabezado avisa si se
    cortó; en una edición, solo los campos que cambiaron, con su valor
    antes y después; la contraseña nunca aparece). El armado del .xlsx
    pasó a `apps/comun/excel.py`, compartido por indicadores y auditoría.
    Con esto las 27 historias quedan hechas.
21. **Datos de ejemplo (`manage.py cargar_demo`).** **Base de datos:** sin
    cambios de estructura; solo carga datos. Con `--reiniciar` borra las
    filas de `herramientas` (y sus fotos), `movimientos`, `transferencias`,
    `promociones`, `historial_costos` y `proveedores`; nunca `usuarios`,
    `sucursales` ni `historial_modificaciones`. Todo se registra con los
    casos de uso, así que cada alta y cada borrado queda en el historial de
    modificaciones (unas 1.400 filas nuevas por cada carga, y otras tantas
    por cada borrado). Como los casos de uso fechan todo "ahora", el comando
    corrige después las fechas (`fecha_movimiento`, fechas de transferencias,
    de herramientas, de proveedores y del historial de costos) para simular
    12 meses de historia. Sirve para las capturas del informe: panel con
    alertas y estancadas, ABC con las tres clases y una promoción vigente.

22. **Auditoría: filtro por origen.** **Base de datos:** sin cambios de
    estructura. `GET /api/auditoria/historial/?origen=USUARIOS|COMANDOS`:
    COMANDOS son las filas sin usuario (`cod_usuario` NULL) y sin nombre o
    firmadas como `cargar_demo`; USUARIOS, el resto (un usuario borrado
    conserva su nombre y sigue contando como usuario). Desde ahora
    `cargar_demo` guarda `cargar_demo` en `nombre_usuario_historial`, y
    la pantalla lo muestra como «Datos de demo». Las filas de cargas
    anteriores quedaron sin nombre: el filtro las agrupa con los demás
    comandos (consola, `createsuperuser`, `cargar_fotos_demo`) y no se
    pueden separar de ellos sin modificar el historial, que no se toca.

23. **Validación de todos los formularios.** **Base de datos:** sin
    cambios (no hay migraciones; los CHECK de la base no cambian, las
    reglas nuevas viven en los casos de uso y los serializers). Reglas,
    iguales en el frontend (`shared/validacion/`) y en el backend
    (`apps/comun/reglas.py` y `apps/comun/campos.py`, código compartido
    que no es una app de Django ni un módulo nuevo del informe):
    - **nombre y apellido** de las cuentas: obligatorios, 2 a 50
      caracteres, solo letras (con tildes y ñ), espacios, apóstrofo y
      guion. Antes podían quedar vacíos;
    - **usuario**: 3 a 30 caracteres, letras sin tildes, números, punto,
      guion y guion bajo. Antes: hasta 150 y se aceptaban `@` y `+`;
    - **contraseña**: a los validadores de Django se suma
      `ComplejidadPasswordValidator` (mayúscula, minúscula, número y
      símbolo). Nueva cuenta y Restablecer muestran una barra de
      seguridad y piden repetir la contraseña;
    - **teléfono** del proveedor: 7 a 15 dígitos con `+`, espacios o
      guiones; ya **no se aceptan paréntesis**;
    - **código de herramienta**: se guarda en mayúsculas; solo letras,
      números y guiones entre ellos;
    - **datos EOQ**: demanda anual, costo de pedido y de almacenamiento
      deben ser **mayores que 0** (antes se aceptaba 0); días de entrega,
      entero ≥ 0;
    - **cantidades y enteros** (unidades, cajas, unidades por caja,
      descuento): se rechazan `2.5`, `2.0` y `1e3` (DRF aceptaba los dos
      últimos); **montos**: mayores que 0 con hasta 2 decimales, sin
      notación `e`;
    - **fechas**: el filtro de Auditoría no acepta fechas futuras y
      "Hasta" no puede ser anterior a "Desde";
    - **motivos** (ajuste, rechazo, promoción): hasta 255 caracteres;
      obligatorios en ajuste y rechazo (como antes).
    Datos anteriores a las reglas: al editar, el usuario, los nombres,
    el código de herramienta y el teléfono solo se revisan **si cambian**,
    así una cuenta, herramienta o proveedor antiguo se sigue pudiendo
    editar. El login no valida formatos (solo que no estén vacíos).
    En el frontend: asterisco en los obligatorios, mensaje debajo de cada
    campo y botón de guardar deshabilitado mientras haya errores.
    Los proveedores no tienen "nombre de contacto": el nombre es el de la
    empresa y admite números y símbolos.

24. **Reportes estadísticos con gráficos (página `/reportes`).** **Base de
    datos:** sin cambios (no hay modelos nuevos ni migraciones; todo se
    calcula con consultas agregadas del ORM sobre movimientos, catálogo,
    transferencias y sucursales). Es un módulo dentro de la app
    `indicadores`, no una app nueva: puerto `EstadisticasRepository`
    (`domain/repositories.py`), implementación ORM
    (`infrastructure/estadisticas.py`, la primera carpeta
    `infrastructure` de indicadores), casos de uso
    (`use_cases/estadisticas.py`) y vistas
    (`interfaces/api/views_estadisticas.py`). Endpoints de solo lectura en
    `/api/indicadores/estadisticas/`: `resumen`, `movimientos-por-mes`,
    `top-herramientas`, `stock-por-sucursal`, `abc`, `antiguedad`,
    `transferencias` y `excel` (un libro con una hoja por gráfico; 409 si
    el periodo no tiene datos). Filtro común `desde`, `hasta`, `sucursal`:
    sin fechas son los últimos 12 meses calendario; fechas futuras o
    "hasta" anterior a "desde" → 400. Permisos como el cierre diario:
    Administrador todas o una sucursal, Supervisor solo la suya (otra →
    403), Empleado 403. Decisiones que conviene citar:
    - **monto vendido = unidades × costo unitario actual**: el sistema no
      guarda precio de venta ni el costo histórico de cada venta;
    - **stock, valor del inventario y antigüedad** son la foto al cierre
      del día "hasta" ("desde" no los cambia);
    - **la clasificación ABC de esta página es por valor vendido en el
      periodo** (unidades × costo), con los mismos cortes 80 % / 95 %; la
      pantalla "Clasificación ABC" sigue siendo por unidades de los
      últimos 12 meses, así que las dos pueden diferir;
    - **alertas de reorden** del resumen = las del panel (hoy, stock de
      todas las sucursales); **estancadas** = más de 40 días sin venta
      en la sucursal del filtro, al cierre de "hasta";
    - las transferencias se cuentan por fecha de solicitud y estado
      actual; con sucursal, las que salen de ella o llegan a ella.
    Frontend: Recharts (nueva dependencia `recharts`, más `react-is` 18
    que pide como dependencia par), solo en el archivo de la página
    (carga diferida). Colores de los tokens de `DISENO.md` mediante
    `--graf-1/2/3` en `index.css` (naranja y grises), hoja de impresión
    (`@media print`) en blanco y negro sin menú. Los filtros de fecha usan
    las reglas del punto 23 (`shared/validacion`: obligatorias, sin fechas
    futuras, "hasta" no anterior a "desde"). Pruebas: 25 nuevas
    (`indicadores/tests_estadisticas.py`); con las del punto 23, **336
    pruebas OK** en total.

25. **Cuentas de demo (`cargar_demo --usuarios`).** **Base de datos:** sin
    cambios de estructura; agrega filas a `usuarios`. Crea, si no existen,
    un Supervisor y un Empleado por sucursal activa
    (`supervisor_<sucursal>`, `empleado_<sucursal>`; con las sucursales
    actuales: `supervisor_central`, `empleado_central`, `supervisor_2`,
    `empleado_2`). La contraseña sale de la variable de entorno
    `DEMO_PASSWORD` (no está en el código ni en el repositorio) y pasa por
    la misma política que la API; sin la variable el comando se detiene.
    Nunca modifica cuentas existentes. Las altas quedan en el historial
    firmadas como `cargar_demo`, sin la contraseña.

26. **Ver contraseña (frontend).** Todos los campos de contraseña (login,
    nueva cuenta, restablecer contraseña) tienen un botón de ojo para
    mostrarla; vuelve a ocultarse al enviar o al cerrar el panel. Si el
    informe tiene capturas de esas pantallas, ahora se ve el ícono.

27. **Revisión de seguridad básica.** Capítulo de seguridad o requisitos no
    funcionales: `DEBUG`, `DJANGO_SECRET_KEY` y `DJANGO_ALLOWED_HOSTS`
    salen de `.env` (desde ahora sin `DJANGO_SECRET_KEY` Django no
    arranca); CORS solo para el origen del frontend
    (`CORS_ALLOWED_ORIGINS`); JWT de acceso de 30 min y de renovación de
    1 día; toda la API exige token salvo login y renovación (hay una
    prueba que recorre todas las rutas); Swagger es público solo con
    `DEBUG=True`. Pendientes conocidos, sin cambiar: los tokens se guardan
    en `localStorage` (expuestos si hubiera XSS) y no hay lista negra de
    refresh al cerrar sesión.

28. **EOQ por sucursal y dashboard «Productos para pedir».** **Base de
    datos:** sin cambios (sin migraciones). **Indicadores (HU17–HU21):** el
    EOQ y el ROP se calculan también por sucursal, con la misma fórmula: D
    es lo vendido en esa sucursal en los últimos 12 meses y el stock es el
    de esa sucursal; S, H y el tiempo de entrega siguen siendo los del
    catálogo (iguales para todas). Si la herramienta no se vendió en
    ninguna sucursal, se usa la demanda estimada repartida entre las
    sucursales activas; si se vende en otras pero no en esa, su D es 0 y
    no se pide. **Dashboard:** nueva pantalla `/productos-para-pedir`
    (todos los roles) con cada herramienta y sucursal cuyo stock está en o
    bajo su punto de reorden, y el pedido sugerido (EOQ de la sucursal en
    cajas cerradas). El panel de inicio y `/reposicion` no cambian (siguen
    con el stock total). **API:** `GET /api/indicadores/eoq/<id>/sucursales/`
    y `GET /api/indicadores/productos-para-pedir/?sucursal=`. **Aclaración
    para el informe:** registrar una ENTRADA no cambia el EOQ (depende de
    las ventas y de S y H); solo sube el stock, y con eso puede quitar la
    herramienta de la lista para pedir.

29. **HU10, ingreso de mercadería por lote.** **Base de datos:** sin
    cambios (cada línea es un movimiento ENTRADA normal en `movimientos`).
    **API:** `POST /api/movimientos/lote/` con la sucursal, una referencia
    opcional (factura o guía del proveedor, hasta 100 caracteres) y de 1 a
    50 líneas (herramienta, unidad o caja, cantidad). **Pantalla:**
    `/movimientos/lote` («Ingreso por lote», botón en Movimientos), con
    filas que se agregan y se quitan y el total de unidades. Cumple los
    tres criterios: varias herramientas en un formulario (CA1); todo en
    **una transacción**: si una línea es inválida no se registra ninguna y
    el error se muestra en su fila (CA2); cada línea queda como una entrada
    en el historial, con el motivo «Ingreso por lote: <referencia>» (CA3).
    Decisiones: mismas reglas que una entrada suelta (conversión de cajas,
    tope de 100.000 por línea y 1.000.000 unidades; el Empleado y el
    Supervisor solo en su sucursal); una herramienta no puede repetirse en
    el mismo lote (se suma en una fila). La HU dice «como administrador»,
    pero cualquier rol que registra entradas puede usarlo, igual que HU9.

30. **Permisos del Supervisor por sucursal (tabla de roles).** Tras la
    auditoría previa al tribunal, el Supervisor opera **solo en su
    sucursal**, igual que el Empleado: entradas, salidas, ingresos por
    lote (HU9/HU10) y ajustes (HU27); solo solicita transferencias desde
    su sucursal y no completa una transferencia que pidió él (HU12). El
    Administrador opera en todas. Actualizar la tabla de roles y los
    criterios que digan otra cosa. **Base de datos:** sin cambios.

