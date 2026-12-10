"""
Pruebas de importar_herramientas: alta desde CSV con el mismo caso de uso
que el catálogo (validaciones, historial de costos y auditoría), todo o
nada, errores con número de fila y fotos buscadas por código.
"""

import io
import shutil
import tempfile
from decimal import Decimal
from pathlib import Path

from django.conf import settings
from django.core.management import CommandError, call_command
from django.db import connection
from django.test import TestCase
from PIL import Image

from apps.auditoria.infrastructure.models import HistorialModificacion
from apps.catalogo.infrastructure.models import HistorialCosto, Herramienta
from apps.catalogo.tests import MediaTemporal
from apps.proveedores.infrastructure.models import Proveedor
from apps.usuarios.infrastructure.models import Usuario

CABECERA = "codigo;nombre;modelo;unidades_por_caja;costo_unitario;demanda_anual;costo_pedido;" \
           "costo_almacenamiento_unitario;tiempo_entrega_dias;proveedor"
PLANTILLA = Path(settings.BASE_DIR).parent / "docs" / "plantilla_herramientas.csv"


class ImportarHerramientasTests(MediaTemporal, TestCase):
    def setUp(self):
        self.admin = Usuario.objects.create_user("admin_i", password="x", rol="ADMINISTRADOR")
        Proveedor.objects.create(nombre="Ferretera Andina", telefono="77712345")
        Proveedor.objects.create(nombre="Cerrada", telefono="77712346", activo=False)
        self.carpeta = Path(tempfile.mkdtemp(prefix="walle-csv-"))
        self.addCleanup(shutil.rmtree, self.carpeta, ignore_errors=True)

    def _csv(self, *filas, cabecera=CABECERA, codificacion="utf-8-sig"):
        archivo = self.carpeta / "herramientas.csv"
        archivo.write_bytes(("\r\n".join([cabecera, *filas]) + "\r\n").encode(codificacion))
        return archivo

    def _foto(self, nombre, formato="JPEG"):
        salida = io.BytesIO()
        Image.new("RGB", (8, 8), "#C2410C").save(salida, format=formato)
        (self.carpeta / "fotos").mkdir(exist_ok=True)
        (self.carpeta / "fotos" / nombre).write_bytes(salida.getvalue())

    def _importar(self, archivo, *extra):
        salida = io.StringIO()
        call_command("importar_herramientas", str(archivo), *extra, stdout=salida)
        return salida.getvalue()

    def test_alta_con_historial_de_costos_auditoria_y_foto(self):
        self._foto("MAR-16.jpg")
        self._foto("ale-08.png", "PNG")
        archivo = self._csv(
            "MAR-16;Martillo de uña 16 oz;Truper;6;85,50;240;50;8,55;7;Ferretera Andina",
            "ale-08;Alicate universal 8\";;12;45.00;;;;;",
        )
        salida = self._importar(archivo, "--imagenes", str(self.carpeta / "fotos"))
        self.assertIn("Importadas 2 herramientas", salida)
        martillo = Herramienta.objects.get(codigo="MAR-16")
        self.assertEqual(martillo.costo_unitario, Decimal("85.50"))
        self.assertEqual(martillo.costo_almacenamiento_unitario, Decimal("8.55"))
        self.assertEqual(martillo.proveedor.nombre, "Ferretera Andina")
        self.assertTrue(martillo.imagen.name.startswith("productos/mar-16"))
        alicate = Herramienta.objects.get(codigo="ALE-08")  # el código se normaliza a mayúsculas
        self.assertEqual(alicate.nombre, 'Alicate universal 8"')
        self.assertIsNone(alicate.demanda_anual)
        # Historial de costos y auditoría, firmados por el Administrador.
        alta = HistorialCosto.objects.get(herramienta=martillo)
        self.assertEqual((alta.costo_anterior, alta.costo_nuevo, alta.usuario), (None, Decimal("85.50"), self.admin))
        registro = HistorialModificacion.objects.get(tabla_afectada="catalogo.Herramienta", registro_id=str(martillo.id))
        self.assertEqual(registro.usuario, self.admin)

    def test_una_fila_con_error_no_guarda_ninguna_y_dice_fila_y_motivo(self):
        Herramienta.objects.create(codigo="EXI-1", nombre="Ya existe")
        archivo = self._csv(
            "BUE-1;Buena;;1;10;;;;;",
            "MAL 2;Código con espacio;;1;;;;;;",
            "BUE-3;;;0;-5;;;;;",
            "EXI-1;Duplicada en la base;;1;;;;;;",
            "BUE-5;Proveedor inactivo;;1;;;;;;Cerrada",
            "BUE-6;Proveedor que no existe;;1;;;;;;Nadie",
            "BUE-7;Número mal escrito;;dos;12,345;;;;;",
            "bue-1;Repetida en el archivo;;1;;;;;;",
        )
        with self.assertRaises(CommandError) as error:
            self._importar(archivo)
        mensaje = str(error.exception)
        self.assertIn("No se importó ninguna herramienta", mensaje)
        for esperado in ("Fila 3: codigo", "Fila 4: nombre", "Fila 4: unidades_por_caja", "Fila 4: costo_unitario",
                         "Fila 5: codigo: ya existe", "Fila 6: proveedor", "Fila 7: no existe el proveedor «Nadie»",
                         "Fila 8: unidades_por_caja «dos»", "Fila 8: costo_unitario «12,345» admite hasta 2 decimales",
                         "Fila 9: el código BUE-1 ya está en la fila 2"):
            self.assertIn(esperado, mensaje)
        self.assertEqual(list(Herramienta.objects.values_list("codigo", flat=True)), ["EXI-1"])
        self.assertFalse(HistorialCosto.objects.exists())

    def test_valores_enormes_de_eoq_se_informan_por_fila(self):
        # N° 42: antes el comando se caía con «entero fuera de rango».
        archivo = self._csv(
            "BUE-1;Buena;;1;;10000000;;;365;",
            "MAL-2;Demanda enorme;;1;;99999999999999999999;;;;",
            "MAL-3;Entrega enorme;;1;;;;;3000000000;",
        )
        with self.assertRaises(CommandError) as error:
            self._importar(archivo)
        mensaje = str(error.exception)
        self.assertIn("Fila 3: demanda_anual: La demanda anual puede ser como máximo 10.000.000 unidades.", mensaje)
        self.assertIn("Fila 4: tiempo_entrega_dias: El tiempo de entrega puede ser como máximo 365 días.", mensaje)
        self.assertNotIn("Fila 2", mensaje)
        self.assertFalse(Herramienta.objects.exists())

    def test_fotos_faltantes_o_invalidas(self):
        (self.carpeta / "fotos").mkdir()
        (self.carpeta / "fotos" / "ROT-1.jpg").write_bytes(b"no es imagen")
        archivo = self._csv("SIN-1;Sin foto;;1;;;;;;", "ROT-1;Foto rota;;1;;;;;;")
        with self.assertRaises(CommandError) as error:
            self._importar(archivo, "--imagenes", str(self.carpeta / "fotos"))
        self.assertIn("Fila 2: no hay foto SIN-1.jpg", str(error.exception))
        self.assertIn("Fila 3: la foto ROT-1.jpg no es una imagen válida", str(error.exception))
        self.assertFalse(Herramienta.objects.exists())

    def test_si_falla_una_fila_borra_las_fotos_ya_guardadas(self):
        self._foto("BUE-1.jpg")
        self._foto("MAL-2.jpg")
        archivo = self._csv("BUE-1;Buena;;1;;;;;;", "MAL-2;Mala;;0;;;;;;")
        with self.assertRaises(CommandError):
            self._importar(archivo, "--imagenes", str(self.carpeta / "fotos"))
        productos = Path(settings.MEDIA_ROOT) / "productos"
        self.assertEqual([*productos.glob("bue-1*"), *productos.glob("mal-2*")], [])

    def test_cabecera_invalida_y_archivo_vacio(self):
        with self.assertRaisesMessage(CommandError, "faltan las columnas nombre"):
            self._importar(self._csv("X-1;", cabecera="codigo;precio"))
        with self.assertRaisesMessage(CommandError, "columnas desconocidas: precio"):
            self._importar(self._csv("X-1;Uno;3", cabecera="codigo;nombre;precio"))
        with self.assertRaisesMessage(CommandError, "no tiene filas de datos"):
            self._importar(self._csv(";;", cabecera="codigo;nombre;modelo"))

    def test_acepta_comas_cabeceras_con_tildes_y_excel_en_cp1252(self):
        archivo = self._csv('"PIN-2","Pinza ñata","",3,"1.234,50"',
                            cabecera="Código,Nombre,Modelo,Unidades por caja,Costo unitario", codificacion="cp1252")
        self._importar(archivo)
        pinza = Herramienta.objects.get(codigo="PIN-2")
        self.assertEqual((pinza.nombre, pinza.unidades_por_caja, pinza.costo_unitario),
                         ("Pinza ñata", 3, Decimal("1234.50")))

    def test_requiere_un_administrador_activo(self):
        self.admin.is_active = False
        self.admin.save()
        with self.assertRaisesMessage(CommandError, "No hay un Administrador activo"):
            self._importar(self._csv("X-1;Uno;;1;;;;;;"))
        with self.assertRaisesMessage(CommandError, "no es un Administrador activo"):
            self._importar(self._csv("X-1;Uno;;1;;;;;;"), "--usuario", "admin_i")

    def test_la_plantilla_de_docs_se_importa(self):
        Proveedor.objects.create(nombre="Distribuidora El Constructor", telefono="77712347")
        salida = self._importar(PLANTILLA)
        self.assertIn("Importadas 2 herramientas", salida)
        self.assertEqual(Herramienta.objects.get(codigo="PIC-ACERO").proveedor.nombre, "Distribuidora El Constructor")
        self.assertEqual(Herramienta.objects.get(codigo="BRO-SET").costo_unitario, Decimal("55.50"))
        # Nacen activas (baja lógica de herramienta-activa).
        self.assertTrue(all(Herramienta.objects.values_list("activa", flat=True)))

    def test_el_sql_de_la_plantilla_es_valido_para_las_tablas_reales(self):
        Usuario.objects.create_user("admin", password="x", rol="ADMINISTRADOR")
        Proveedor.objects.create(nombre="Distribuidora El Constructor", telefono="77712347")
        script = PLANTILLA.with_suffix(".sql").read_text(encoding="utf8")
        # BEGIN/COMMIT los maneja la transacción de la prueba.
        script = "\n".join(l for l in script.splitlines() if l.strip() not in ("BEGIN;", "COMMIT;"))
        with connection.cursor() as cursor:
            cursor.execute(script)
        pico = Herramienta.objects.get(codigo="PIC-ACERO")
        self.assertEqual((pico.unidades_por_caja, pico.costo_unitario, pico.proveedor.nombre, pico.imagen.name),
                         (4, Decimal("68.00"), "Distribuidora El Constructor", "productos/pic-acero.jpg"))
        self.assertTrue(pico.activa)
        costo = HistorialCosto.objects.get(herramienta=pico)
        self.assertEqual((costo.costo_anterior, costo.costo_nuevo, costo.usuario.username), (None, Decimal("68.00"), "admin"))
