"""
Prueba de concurrencia de la regla estrella de HU9 (N° 24 de la auditoría):
dos salidas simultáneas de la misma herramienta no pueden dejar el stock
negativo. La salida bloquea la fila de la herramienta con
SELECT ... FOR UPDATE (MovimientoRepositoryDjango.bloquear_stock), así que
la segunda espera a que la primera termine y ve el stock ya descontado.

TransactionTestCase: cada hilo usa su propia conexión y su propia
transacción, como dos requests reales. `guardar` se demora a propósito para
que las dos salidas se pisen: sin el bloqueo, las dos leerían 10 unidades y
las dos pasarían (eso lo demuestra la prueba de control).
"""

import threading
import time
from unittest import mock

from django.db import connection, transaction
from django.test import TransactionTestCase

from apps.catalogo.infrastructure.models import Herramienta as HerramientaModel
from apps.catalogo.infrastructure.repositories import HerramientaRepositoryDjango
from apps.usuarios.domain.entities import Actor
from apps.usuarios.infrastructure.models import Sucursal as SucursalModel, Usuario
from apps.usuarios.infrastructure.repositories import SucursalRepositoryDjango

from .domain.exceptions import StockInsuficienteError
from .domain.value_objects import TipoUnidad
from .infrastructure.models import Movimiento as MovimientoModel
from .infrastructure.repositories import MovimientoRepositoryDjango
from .use_cases.registrar_movimiento import registrar_entrada, registrar_salida, stock_disponible

DEMORA_SEGUNDOS = 0.4


class SalidasSimultaneasTests(TransactionTestCase):
    def setUp(self):
        self.central = SucursalModel.objects.create(nombre="Central")
        self.herramienta = HerramientaModel.objects.create(codigo="T-1", nombre="Taladro")
        admin = Usuario.objects.create_user("admin_c", password="x", rol="ADMINISTRADOR")
        self.actor = Actor(usuario_id=admin.id, rol=admin.rol, sucursal_id=None)
        self.repos = (MovimientoRepositoryDjango(), HerramientaRepositoryDjango(), SucursalRepositoryDjango())
        registrar_entrada(*self.repos, self.actor, self.herramienta.id, self.central.id, TipoUnidad.UNIDAD, 10)

    def _dos_salidas_de_7(self):
        """Lanza dos salidas de 7 unidades a la vez (hay 10). Devuelve
        cuántas pasaron y cuántas fallaron por stock insuficiente."""
        guardar_original = MovimientoRepositoryDjango.guardar

        def guardar_lento(repo, movimiento):
            time.sleep(DEMORA_SEGUNDOS)  # ya leyó el stock y todavía no guardó
            return guardar_original(repo, movimiento)

        largada = threading.Barrier(2)
        resultados, errores = [], []

        def vender():
            try:
                largada.wait()
                with transaction.atomic():  # como la vista
                    registrar_salida(*self.repos, self.actor, self.herramienta.id, self.central.id,
                                     TipoUnidad.UNIDAD, 7)
                resultados.append("ok")
            except StockInsuficienteError:
                resultados.append("sin stock")
            except Exception as error:  # noqa: BLE001 (se informa en la prueba)
                errores.append(error)
            finally:
                connection.close()  # cada hilo cierra su conexión

        with mock.patch.object(MovimientoRepositoryDjango, "guardar", guardar_lento):
            hilos = [threading.Thread(target=vender) for _ in range(2)]
            for hilo in hilos:
                hilo.start()
            for hilo in hilos:
                hilo.join(timeout=30)
        self.assertEqual(errores, [])
        return sorted(resultados)

    def test_la_segunda_salida_espera_y_no_deja_stock_negativo(self):
        self.assertEqual(self._dos_salidas_de_7(), ["ok", "sin stock"])
        self.assertEqual(stock_disponible(self.repos[0], self.herramienta.id, self.central.id), 3)
        self.assertEqual(MovimientoModel.objects.filter(tipo_movimiento="SALIDA").count(), 1)

    def test_control_sin_el_bloqueo_las_dos_pasan(self):
        # Demuestra que la prueba de arriba detecta la carrera: sin
        # SELECT ... FOR UPDATE, el stock queda en -4.
        with mock.patch.object(MovimientoRepositoryDjango, "bloquear_stock", lambda repo, herramienta_id: None):
            self.assertEqual(self._dos_salidas_de_7(), ["ok", "ok"])
        self.assertEqual(stock_disponible(self.repos[0], self.herramienta.id, self.central.id), -4)
