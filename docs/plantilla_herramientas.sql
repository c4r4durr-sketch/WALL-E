-- Plantilla: alta de una herramienta directamente en PostgreSQL.
--
-- Lo recomendado es el formulario del catálogo o el comando
--   python manage.py importar_herramientas docs\plantilla_herramientas.csv
-- porque pasan por las reglas del sistema y dejan la auditoría. Este SQL
-- NO valida nada (formato del código, costos > 0, proveedor activo…) y NO
-- escribe en el historial de modificaciones (auditoría): úsalo solo si
-- sabes lo que haces, y respeta tú mismo esas reglas.
--
-- Tablas y columnas reales (los nombres de Django no sirven acá):
--   herramientas      cod_herramienta (identity, no se escribe),
--                     codigo_fabrica_herramienta (único, MAYÚSCULAS, letras,
--                     números y guiones), nombre_herramienta, modelo_herramienta
--                     ('' si no hay), unidades_por_caja_herramienta (>= 1),
--                     demanda_anual_herramienta, costo_pedido_herramienta,
--                     costo_almacenamiento_herramienta, dias_entrega_herramienta,
--                     costo_unitario_herramienta (opcionales, NULL si no hay),
--                     cod_proveedor (NULL o un proveedor activo),
--                     imagen_herramienta (ruta dentro de backend/media, o NULL),
--                     activa_herramienta (TRUE al darla de alta; FALSE es la
--                     baja lógica), fecha_registro_herramienta, fecha_actualizacion_herramienta
--                     (sin valor por defecto en la base: hay que darlas).
--   historial_costos  una fila por cada carga o cambio del costo unitario:
--                     cod_herramienta, costo_anterior_historial_costo (NULL en
--                     el alta), costo_nuevo_historial_costo, cod_usuario (quien
--                     lo cargó; debe ser Administrador), fecha_historial_costo.
--
-- La foto: copiar el archivo a backend\media\productos\pic-acero.jpg (si no
-- hay foto, dejar imagen_herramienta en NULL y subirla después desde el
-- catálogo). Cambiar 'admin' por el nombre de usuario de un Administrador.

BEGIN;

INSERT INTO herramientas (
    codigo_fabrica_herramienta, nombre_herramienta, modelo_herramienta,
    unidades_por_caja_herramienta, demanda_anual_herramienta,
    costo_pedido_herramienta, costo_almacenamiento_herramienta,
    dias_entrega_herramienta, costo_unitario_herramienta,
    cod_proveedor, imagen_herramienta, activa_herramienta,
    fecha_registro_herramienta, fecha_actualizacion_herramienta
) VALUES (
    'PIC-ACERO', 'Pico de acero con mango', 'Mango de madera 90 cm',
    4, 150,
    80.00, 13.60,
    10, 68.00,
    (SELECT cod_proveedor FROM proveedores
      WHERE nombre_proveedor = 'Distribuidora El Constructor' AND estado_proveedor),
    'productos/pic-acero.jpg', TRUE,
    now(), now()
);

-- El alta con costo deja su fila en el historial (costo anterior NULL).
INSERT INTO historial_costos (
    cod_herramienta, costo_anterior_historial_costo, costo_nuevo_historial_costo,
    cod_usuario, fecha_historial_costo
) VALUES (
    (SELECT cod_herramienta FROM herramientas WHERE codigo_fabrica_herramienta = 'PIC-ACERO'),
    NULL, 68.00,
    (SELECT cod_usuario FROM usuarios
      WHERE nombre_usuario = 'admin' AND rol_usuario = 'ADMINISTRADOR' AND estado_usuario),
    now()
);

COMMIT;
