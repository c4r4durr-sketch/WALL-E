"""
Pruebas de exportar_datos e importar_datos: el respaldo completo (datos y
fotos) y su restauración, que borra lo actual, carga el .zip, copia las
fotos y reinicia las secuencias de los ids.
"""

import io
import json
import shutil
import tempfile
import zipfile
from pathlib import Path
from unittest import mock

from django.core.management import CommandError, call_command
from django.test import TransactionTestCase, override_settings

from apps.auditoria.infrastructure.models import HistorialModificacion
from apps.catalogo.infrastructure.models import Herramienta
from apps.movimientos.infrastructure.models import Movimiento
from apps.usuarios.infrastructure.models import Sucursal, Usuario


class RespaldoTests(TransactionTestCase):
    # TransactionTestCase: importar_datos hace flush (TRUNCATE) y su propia
    # transacción, como en uso real.

    def setUp(self):
        self.carpeta = Path(tempfile.mkdtemp(prefix="walle-respaldo-"))
        self.addCleanup(shutil.rmtree, self.carpeta, ignore_errors=True)
        self.media = self.carpeta / "media"
        (self.media / "productos").mkdir(parents=True)
        (self.media / "productos" / "mar-16.png").write_bytes(b"foto-del-martillo")
        ajuste = override_settings(MEDIA_ROOT=str(self.media), BASE_DIR=self.carpeta)
        ajuste.enable()
        self.addCleanup(ajuste.disable)

        self.central = Sucursal.objects.create(nombre="Central")
        self.admin = Usuario.objects.create_user("admin_r", password="Clave-Segura-123!", rol="ADMINISTRADOR")
        self.h = Herramienta.objects.create(codigo="MAR-16", nombre="Martillo", unidades_por_caja=6,
                                            imagen="productos/mar-16.png")
        Movimiento.objects.create(herramienta=self.h, sucursal=self.central, usuario=self.admin,
                                  tipo_movimiento="ENTRADA", tipo_unidad="UNIDAD", cantidad=5, cantidad_unidades=5)
        self.zip = self.carpeta / "respaldo.zip"

    def _exportar(self):
        call_command("exportar_datos", str(self.zip), stdout=io.StringIO())

    def _importar(self, *extra):
        salida = io.StringIO()
        call_command("importar_datos", str(self.zip), "--noinput", *extra, stdout=salida)
        return salida.getvalue()

    def test_exportar_arma_el_zip_con_datos_manifiesto_y_fotos(self):
        self._exportar()
        with zipfile.ZipFile(self.zip) as zipf:
            nombres = set(zipf.namelist())
            self.assertTrue({"datos.json", "manifiesto.json", "media/productos/mar-16.png"} <= nombres)
            datos = json.loads(zipf.read("datos.json"))
            manifiesto = json.loads(zipf.read("manifiesto.json"))
        modelos = {fila["model"] for fila in datos}
        self.assertTrue({"usuarios.usuario", "usuarios.sucursal", "catalogo.herramienta",
                         "movimientos.movimiento"} <= modelos)
        # Fuera: contenttypes, sesiones, permisos, lista negra de tokens.
        self.assertFalse(any(m.startswith(("contenttypes.", "sessions.", "token_blacklist.", "auth.permission"))
                             for m in modelos))
        self.assertEqual(manifiesto["filas"]["catalogo.Herramienta"], 1)
        self.assertEqual(manifiesto["fotos"], 1)
        self.assertIn("0001_initial", manifiesto["migraciones"]["catalogo"])

    def test_importar_reemplaza_los_datos_copia_las_fotos_y_reinicia_secuencias(self):
        self._exportar()
        # Cambios después del respaldo: se pierden al importar.
        Herramienta.objects.create(codigo="NUE-1", nombre="Nueva")
        self.h.nombre = "Martillo cambiado"
        self.h.save()
        shutil.rmtree(self.media / "productos")
        auditoria_antes = HistorialModificacion.objects.count()

        salida = self._importar("--sin-respaldo")

        self.assertIn("Importación terminada", salida)
        self.assertEqual(list(Herramienta.objects.values_list("codigo", "nombre")), [("MAR-16", "Martillo")])
        self.assertEqual(Movimiento.objects.get().cantidad_unidades, 5)
        self.assertTrue(Usuario.objects.get(username="admin_r").check_password("Clave-Segura-123!"))
        self.assertEqual((self.media / "productos" / "mar-16.png").read_bytes(), b"foto-del-martillo")
        # loaddata no genera filas nuevas de auditoría (raw): queda la del respaldo.
        self.assertLess(HistorialModificacion.objects.count(), auditoria_antes)
        # Secuencias: la próxima herramienta sigue al id más alto.
        nueva = Herramienta.objects.create(codigo="OTRA-1", nombre="Otra")
        self.assertGreater(nueva.id, self.h.id)

    def test_la_baja_logica_de_una_herramienta_viaja_en_el_respaldo(self):
        self.h.activa = False
        self.h.save()
        self._exportar()
        self.h.activa = True
        self.h.save()
        self._importar("--sin-respaldo")
        self.assertFalse(Herramienta.objects.get(codigo="MAR-16").activa)

    def test_guarda_un_respaldo_de_lo_que_habia(self):
        self._exportar()
        salida = self._importar()
        self.assertIn("Respaldo de los datos que había", salida)
        self.assertEqual(len(list((self.carpeta / "respaldos").glob("antes-de-importar-*.zip"))), 1)

    def test_pide_confirmacion_y_cancelar_no_toca_nada(self):
        self._exportar()
        Herramienta.objects.create(codigo="NUE-1", nombre="Nueva")
        salida = io.StringIO()
        with mock.patch("builtins.input", return_value="no") as pregunta:
            call_command("importar_datos", str(self.zip), stdout=salida)
        pregunta.assert_called_once()
        self.assertIn("BORRAR TODOS LOS DATOS", salida.getvalue())
        self.assertIn("Cancelado", salida.getvalue())
        self.assertEqual(Herramienta.objects.count(), 2)

    def test_confirmar_con_si(self):
        self._exportar()
        Herramienta.objects.create(codigo="NUE-1", nombre="Nueva")
        with mock.patch("builtins.input", return_value="si"):
            call_command("importar_datos", str(self.zip), "--sin-respaldo", stdout=io.StringIO())
        self.assertEqual(Herramienta.objects.count(), 1)

    def test_archivo_invalido_o_de_otro_esquema_no_borra_nada(self):
        self.zip.write_bytes(b"no soy un zip")
        with self.assertRaisesMessage(CommandError, "no es un .zip"):
            self._importar()
        with zipfile.ZipFile(self.zip, "w") as zipf:
            zipf.writestr("otra-cosa.txt", "x")
        with self.assertRaisesMessage(CommandError, "datos.json"):
            self._importar()

        self._exportar()
        with zipfile.ZipFile(self.zip) as zipf:
            contenido = {n: zipf.read(n) for n in zipf.namelist()}
        manifiesto = json.loads(contenido["manifiesto.json"])
        manifiesto["migraciones"]["catalogo"].append("9999_del_futuro")
        contenido["manifiesto.json"] = json.dumps(manifiesto).encode()
        with zipfile.ZipFile(self.zip, "w") as zipf:
            for nombre, datos in contenido.items():
                zipf.writestr(nombre, datos)
        with self.assertRaisesMessage(CommandError, "9999_del_futuro"):
            self._importar()
        self.assertEqual(Herramienta.objects.count(), 1)

    def test_una_carga_que_falla_deja_la_base_como_estaba(self):
        self._exportar()
        with zipfile.ZipFile(self.zip) as zipf:
            contenido = {n: zipf.read(n) for n in zipf.namelist()}
        datos = json.loads(contenido["datos.json"])
        datos.append({"model": "catalogo.herramienta", "pk": 999, "fields": {"codigo": None}})
        contenido["datos.json"] = json.dumps(datos).encode()
        with zipfile.ZipFile(self.zip, "w") as zipf:
            for nombre, d in contenido.items():
                zipf.writestr(nombre, d)
        Herramienta.objects.create(codigo="NUE-1", nombre="Nueva")
        with self.assertRaisesMessage(CommandError, "quedó como estaba"):
            self._importar("--sin-respaldo")
        self.assertEqual(Herramienta.objects.count(), 2)

    def test_no_extrae_rutas_fuera_de_media_productos(self):
        self._exportar()
        with zipfile.ZipFile(self.zip, "a") as zipf:
            zipf.writestr("media/productos/../../fuera.txt", "malo")
            zipf.writestr("media/otra/x.txt", "otra")
        self._importar("--sin-respaldo")
        self.assertFalse((self.carpeta / "fuera.txt").exists())
        self.assertFalse((self.media / "otra").exists())
