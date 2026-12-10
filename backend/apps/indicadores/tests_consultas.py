"""
Límite de consultas SQL de las pantallas de compra: Productos para pedir,
el panel (también Reposición), ABC e Indicadores (EOQ, ROP y EOQ por
sucursal). Cada endpoint se llama con pocas y con muchas herramientas: la
cantidad de consultas tiene que ser la MISMA (si crece con las
herramientas, hay una N+1) y no pasar de TOPE.

Al 09/12/2026, con los datos reales (50 herramientas, 1361 movimientos),
cada una hace de 2 a 6 consultas y responde en menos de 15 ms.
"""

from django.db import connection
from django.test.utils import CaptureQueriesContext
from rest_framework.test import APITestCase

from apps.catalogo.infrastructure.models import Herramienta
from apps.movimientos.infrastructure.models import Movimiento
from apps.usuarios.infrastructure.models import Sucursal, Usuario

TOPE = 8


class ConsultasDeIndicadoresTests(APITestCase):
    def setUp(self):
        self.central = Sucursal.objects.create(nombre="Central")
        self.norte = Sucursal.objects.create(nombre="Norte")
        self.admin = Usuario.objects.create_user("admin", password="x", rol="ADMINISTRADOR")
        self.client.force_authenticate(self.admin)
        self.creadas = 0

    def _agregar_herramientas(self, cantidad):
        """Herramientas con datos de EOQ/ROP, stock y ventas en las dos
        sucursales (para que todas las ramas del cálculo trabajen)."""
        movimientos = []
        for _ in range(cantidad):
            self.creadas += 1
            h = Herramienta.objects.create(
                codigo=f"H-{self.creadas}", nombre=f"Herramienta {self.creadas}", unidades_por_caja=6,
                demanda_anual=500, tiempo_entrega_dias=10, costo_pedido=50, costo_almacenamiento_unitario=4,
                costo_unitario=20,
            )
            # Vende mucho y queda poco: stock 5 en cada sucursal, bajo su ROP
            # (Central D 395 -> ROP 10,8; Norte D 295 -> ROP 8,1).
            for sucursal, entrada, salida in ((self.central, 400, 395), (self.norte, 300, 295)):
                movimientos += [
                    Movimiento(herramienta=h, sucursal=sucursal, usuario=self.admin, tipo_movimiento=tipo,
                               tipo_unidad="UNIDAD", cantidad=n, cantidad_unidades=n)
                    for tipo, n in (("ENTRADA", entrada), ("SALIDA", salida))
                ]
        Movimiento.objects.bulk_create(movimientos)

    def _consultas(self, url):
        with CaptureQueriesContext(connection) as ctx:
            respuesta = self.client.get(url)
        self.assertEqual(respuesta.status_code, 200, (url, respuesta.content[:200]))
        return len(ctx.captured_queries)

    def _urls(self):
        h = Herramienta.objects.order_by("id").first().id
        return [
            "/api/indicadores/productos-para-pedir/",
            f"/api/indicadores/productos-para-pedir/?sucursal={self.central.id}",
            "/api/indicadores/panel/",
            "/api/indicadores/abc/",
            f"/api/indicadores/eoq/{h}/",
            f"/api/indicadores/rop/{h}/",
            f"/api/indicadores/eoq/{h}/sucursales/",
        ]

    def test_las_consultas_no_crecen_con_las_herramientas_y_no_pasan_del_tope(self):
        self._agregar_herramientas(3)
        pocas = {url: self._consultas(url) for url in self._urls()}
        self._agregar_herramientas(12)
        muchas = {url: self._consultas(url) for url in self._urls()}
        for url in pocas:
            with self.subTest(url=url):
                self.assertEqual(muchas[url], pocas[url], "crece con las herramientas: ¿una consulta por herramienta?")
                self.assertLessEqual(muchas[url], TOPE)

    def test_el_panel_tiene_resultados(self):
        # Control: con 15 herramientas el cálculo trabajó de verdad (hay
        # alertas), así que el conteo de arriba no es de una lista vacía.
        self._agregar_herramientas(15)
        panel = self.client.get("/api/indicadores/panel/").json()
        pedir = self.client.get("/api/indicadores/productos-para-pedir/").json()
        self.assertEqual(panel["total_alertas_stock"], 15)
        self.assertEqual(pedir["total_lineas"], 30)  # 15 herramientas x 2 sucursales
