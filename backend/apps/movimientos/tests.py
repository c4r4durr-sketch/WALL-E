"""
Pruebas de movimientos:
  - use_cases con repositorios en memoria (sin base de datos);
  - la API: entradas, salidas, conversión caja->unidad, stock insuficiente,
    stock por sucursal, historial, inmutabilidad y permisos por rol.

Correr con: python manage.py test apps.movimientos
"""

from dataclasses import replace
from typing import Optional

from django.test import SimpleTestCase
from rest_framework.test import APITestCase

from apps.catalogo.domain.entities import Herramienta
from apps.catalogo.infrastructure.models import Herramienta as HerramientaModel
from apps.usuarios.domain.entities import Actor, Sucursal
from apps.usuarios.infrastructure.models import Sucursal as SucursalModel
from apps.usuarios.infrastructure.models import Usuario

from .domain.entities import Movimiento
from .domain.exceptions import (
    HerramientaInexistenteError,
    StockInsuficienteError,
    SucursalInvalidaError,
    SucursalNoPermitidaError,
)
from .domain.stock import stock_desde_totales
from .domain.value_objects import TipoMovimiento
from .infrastructure.models import Movimiento as MovimientoModel
from .use_cases import registrar_movimiento as casos

URL = "/api/movimientos/"


# --- Repositorios falsos en memoria para probar los use_cases ---

class MovimientosEnMemoria:
    def __init__(self):
        self.datos: list[Movimiento] = []
        self.bloqueos: list[int] = []

    def obtener_por_id(self, movimiento_id):
        return next((m for m in self.datos if m.id == movimiento_id), None)

    def listar(self, herramienta_id=None, sucursal_id=None, desde=0, limite=None):
        filtrados = [m for m in self.datos
                     if herramienta_id in (None, m.herramienta_id) and sucursal_id in (None, m.sucursal_id)]
        return filtrados[desde:None if limite is None else desde + limite]

    def contar(self, herramienta_id=None, sucursal_id=None):
        return len(self.listar(herramienta_id, sucursal_id))

    def unidades_por_tipo(self, herramienta_id, sucursal_id):
        totales: dict[TipoMovimiento, int] = {}
        for m in self.listar(herramienta_id, sucursal_id):
            totales[m.tipo_movimiento] = totales.get(m.tipo_movimiento, 0) + m.cantidad_unidades
        return totales

    def bloquear_stock(self, herramienta_id):
        self.bloqueos.append(herramienta_id)

    def guardar(self, movimiento):
        movimiento = replace(movimiento, id=len(self.datos) + 1)
        self.datos.append(movimiento)
        return movimiento


class HerramientasEnMemoria:
    def __init__(self, *herramientas: Herramienta):
        self.datos = {h.id: h for h in herramientas}

    def obtener_por_id(self, herramienta_id) -> Optional[Herramienta]:
        return self.datos.get(herramienta_id)


class SucursalesEnMemoria:
    def __init__(self, *sucursales: Sucursal):
        self.datos = {s.id: s for s in sucursales}

    def obtener_por_id(self, sucursal_id):
        return self.datos.get(sucursal_id)

    def listar(self):
        return list(self.datos.values())


class StockDominioTests(SimpleTestCase):
    def test_entradas_suman_salidas_restan(self):
        self.assertEqual(stock_desde_totales({TipoMovimiento.ENTRADA: 50, TipoMovimiento.SALIDA: 12}), 38)
        self.assertEqual(stock_desde_totales({}), 0)


class _UseCaseBase(SimpleTestCase):
    """setUp y helpers compartidos (sin pruebas propias)."""

    def setUp(self):
        self.movs = MovimientosEnMemoria()
        self.herrs = HerramientasEnMemoria(Herramienta(id=1, codigo="T", nombre="Taladro", modelo="", unidades_por_caja=12))
        self.sucs = SucursalesEnMemoria(
            Sucursal(id=1, nombre="Central", direccion=""),
            Sucursal(id=2, nombre="Norte", direccion=""),
            Sucursal(id=3, nombre="Cerrada", direccion="", activa=False),
        )
        self.admin = Actor(usuario_id=1, rol="ADMINISTRADOR", sucursal_id=None)
        self.empleado = Actor(usuario_id=2, rol="EMPLEADO", sucursal_id=1)

    def _entrada(self, actor=None, sucursal=1, unidad="UNIDAD", cantidad=10, herramienta=1):
        return casos.registrar_entrada(self.movs, self.herrs, self.sucs, actor or self.admin,
                                       herramienta, sucursal, unidad, cantidad)

    def _salida(self, actor=None, sucursal=1, unidad="UNIDAD", cantidad=1):
        return casos.registrar_salida(self.movs, self.herrs, self.sucs, actor or self.admin,
                                      1, sucursal, unidad, cantidad)


class RegistrarMovimientoUseCaseTests(_UseCaseBase):
    def test_entrada_en_cajas_se_convierte_a_unidades(self):
        movimiento = self._entrada(unidad="CAJA", cantidad=2)
        self.assertEqual((movimiento.cantidad, movimiento.cantidad_unidades), (2, 24))

    def test_salida_con_stock_suficiente_y_exacto(self):
        self._entrada(cantidad=10)
        self._salida(cantidad=4)
        self._salida(cantidad=6)  # deja el stock exactamente en 0
        self.assertEqual(casos.consultar_stock(self.movs, self.herrs, self.sucs, 1, 1)[0].unidades, 0)

    def test_salida_sin_stock_suficiente(self):
        self._entrada(cantidad=10)
        with self.assertRaises(StockInsuficienteError) as ctx:
            self._salida(unidad="CAJA", cantidad=1)  # 12 unidades > 10
        self.assertEqual((ctx.exception.disponible, ctx.exception.solicitado), (10, 12))
        self.assertEqual(len(self.movs.datos), 1)  # no se guardó la salida

    def test_el_stock_es_por_sucursal(self):
        self._entrada(sucursal=2, cantidad=10)
        with self.assertRaises(StockInsuficienteError):
            self._salida(sucursal=1, cantidad=1)

    def test_salida_bloquea_el_stock_antes_de_validar(self):
        self._entrada(cantidad=5)
        self._salida(cantidad=1)
        self.assertEqual(self.movs.bloqueos, [1])

    def test_empleado_solo_en_su_sucursal(self):
        self._entrada(actor=self.empleado, sucursal=1)
        with self.assertRaises(SucursalNoPermitidaError):
            self._entrada(actor=self.empleado, sucursal=2)

    def test_herramienta_o_sucursal_invalida(self):
        with self.assertRaises(HerramientaInexistenteError):
            self._entrada(herramienta=99)
        with self.assertRaises(SucursalInvalidaError):
            self._entrada(sucursal=3)  # inactiva
        with self.assertRaises(SucursalInvalidaError):
            self._entrada(sucursal=99)

    def test_consultar_stock_en_todas_las_sucursales_activas(self):
        self._entrada(sucursal=1, unidad="CAJA", cantidad=2)
        self._entrada(sucursal=1, cantidad=5)
        stock = casos.consultar_stock(self.movs, self.herrs, self.sucs, 1)
        self.assertEqual([(s.sucursal_id, s.unidades, s.cajas_completas, s.unidades_sueltas) for s in stock],
                         [(1, 29, 2, 5), (2, 0, 0, 0)])


class _ApiBase(APITestCase):
    """setUp y helpers compartidos (sin pruebas propias)."""

    def setUp(self):
        self.central = SucursalModel.objects.create(nombre="Central")
        self.norte = SucursalModel.objects.create(nombre="Norte")
        self.herramienta = HerramientaModel.objects.create(codigo="T-1", nombre="Taladro", unidades_por_caja=12)
        self.admin = Usuario.objects.create_user("admin_t", password="x", rol="ADMINISTRADOR")
        self.supervisor = Usuario.objects.create_user("sup_t", password="x", rol="SUPERVISOR", sucursal=self.central)
        self.empleado = Usuario.objects.create_user("emp_t", password="x", rol="EMPLEADO", sucursal=self.central)
        self.client.force_authenticate(self.admin)

    def _registrar(self, tipo="ENTRADA", unidad="UNIDAD", cantidad=10, sucursal=None, herramienta=None):
        return self.client.post(URL, {
            "herramienta": herramienta or self.herramienta.id,
            "sucursal": sucursal or self.central.id,
            "tipo_movimiento": tipo, "tipo_unidad": unidad, "cantidad": cantidad,
        }, format="json")

    def _stock(self, sucursal=None):
        params = {"herramienta": self.herramienta.id}
        if sucursal:
            params["sucursal"] = sucursal
        return self.client.get(f"{URL}stock/", params)


class MovimientoApiTests(_ApiBase):
    def test_entrada_en_cajas_guarda_unidades_y_usuario(self):
        respuesta = self._registrar(unidad="CAJA", cantidad=2)
        self.assertEqual(respuesta.status_code, 201)
        datos = respuesta.json()
        self.assertEqual((datos["cantidad"], datos["tipo_unidad"], datos["cantidad_unidades"]), (2, "CAJA", 24))
        self.assertEqual(datos["usuario_username"], "admin_t")

    def test_salida_mayor_al_stock_es_400_con_mensaje_claro(self):
        self._registrar(cantidad=10)
        respuesta = self._registrar(tipo="SALIDA", unidad="CAJA", cantidad=1)
        self.assertEqual(respuesta.status_code, 400)
        mensaje = respuesta.json()["cantidad"][0]
        self.assertIn("Stock insuficiente", mensaje)
        self.assertIn("10", mensaje)
        self.assertIn("12", mensaje)
        self.assertEqual(MovimientoModel.objects.filter(tipo_movimiento="SALIDA").count(), 0)

    def test_salida_valida_descuenta_stock(self):
        self._registrar(unidad="CAJA", cantidad=3)  # 36
        self.assertEqual(self._registrar(tipo="SALIDA", cantidad=10).status_code, 201)
        stock = self._stock(self.central.id).json()[0]
        self.assertEqual((stock["unidades"], stock["cajas_completas"], stock["unidades_sueltas"]), (26, 2, 2))

    def test_stock_en_ambas_sucursales(self):
        self._registrar(cantidad=5, sucursal=self.norte.id)
        stock = {s["sucursal_nombre"]: s["unidades"] for s in self._stock().json()}
        self.assertEqual(stock, {"Central": 0, "Norte": 5})

    def test_cambiar_caja_en_catalogo_no_altera_stock_historico(self):
        self._registrar(unidad="CAJA", cantidad=2)  # 24 con cajas de 12
        self.client.patch(f"/api/catalogo/herramientas/{self.herramienta.id}/", {"unidades_por_caja": 6}, format="json")
        self.assertEqual(self._stock(self.central.id).json()[0]["unidades"], 24)

    def test_historial_por_herramienta(self):
        otra = HerramientaModel.objects.create(codigo="A-1", nombre="Amoladora")
        self._registrar(cantidad=5)
        self._registrar(tipo="SALIDA", cantidad=2)
        self._registrar(cantidad=1, herramienta=otra.id)
        historial = self.client.get(URL, {"herramienta": self.herramienta.id}).json()["resultados"]
        self.assertEqual([m["tipo_movimiento"] for m in historial], ["SALIDA", "ENTRADA"])  # más reciente primero

    def test_datos_invalidos(self):
        self.assertIn("herramienta", self._registrar(herramienta=999).json())
        self.assertEqual(self._registrar(cantidad=0).status_code, 400)
        self.assertEqual(self._registrar(unidad="PALET").status_code, 400)
        self.assertEqual(self._stock_de(999).status_code, 404)

    def _stock_de(self, herramienta_id):
        return self.client.get(f"{URL}stock/", {"herramienta": herramienta_id})

    def test_nadie_puede_editar_ni_borrar_movimientos(self):
        movimiento_id = self._registrar().json()["id"]
        detalle = f"{URL}{movimiento_id}/"
        for usuario in [self.admin, self.supervisor, self.empleado]:
            self.client.force_authenticate(usuario)
            with self.subTest(rol=usuario.rol):
                self.assertEqual(self.client.put(detalle, {"cantidad": 1}, format="json").status_code, 405)
                self.assertEqual(self.client.patch(detalle, {"cantidad": 1}, format="json").status_code, 405)
                self.assertEqual(self.client.delete(detalle).status_code, 405)
        self.assertEqual(MovimientoModel.objects.get(pk=movimiento_id).cantidad, 10)

    def test_empleado_registra_en_su_sucursal_pero_no_en_otra(self):
        self.client.force_authenticate(self.empleado)
        self.assertEqual(self._registrar(sucursal=self.central.id).status_code, 201)
        self.assertEqual(self._registrar(sucursal=self.norte.id).status_code, 403)
        self.assertEqual(self.client.get(URL).status_code, 200)

    def test_sin_sesion_es_401(self):
        self.client.force_authenticate(None)
        self.assertEqual(self.client.get(URL).status_code, 401)
        self.assertEqual(self._registrar().status_code, 401)


# --- 4.3c: ajustes de stock ---

class AjusteDominioTests(SimpleTestCase):
    def test_efecto_y_demanda_por_tipo(self):
        from .domain.stock import cuenta_como_demanda, resta_stock
        self.assertEqual(stock_desde_totales({
            TipoMovimiento.ENTRADA: 10, TipoMovimiento.AJUSTE_POSITIVO: 5,
            TipoMovimiento.SALIDA: 3, TipoMovimiento.AJUSTE_NEGATIVO: 2,
        }), 10)
        self.assertEqual([t for t in TipoMovimiento if resta_stock(t)],
                         [TipoMovimiento.SALIDA, TipoMovimiento.AJUSTE_NEGATIVO,
                          TipoMovimiento.TRANSFERENCIA_SALIDA])
        # Solo las salidas reales son demanda para EOQ/ABC; los ajustes no.
        self.assertEqual([t for t in TipoMovimiento if cuenta_como_demanda(t)], [TipoMovimiento.SALIDA])


class RegistrarAjusteUseCaseTests(_UseCaseBase):

    supervisor = Actor(usuario_id=3, rol="SUPERVISOR", sucursal_id=1)

    def _ajuste(self, positivo, cantidad=1, motivo="Conteo físico", actor=None, unidad="UNIDAD", sucursal=1):
        return casos.registrar_ajuste(self.movs, self.herrs, self.sucs, actor or self.supervisor,
                                      1, sucursal, positivo, unidad, cantidad, motivo)

    def _stock_central(self):
        return casos.consultar_stock(self.movs, self.herrs, self.sucs, 1, 1)[0].unidades

    def test_ajuste_positivo_y_negativo_mueven_el_stock(self):
        self._entrada(cantidad=10)
        self._ajuste(True, cantidad=1, unidad="CAJA")  # +12
        self._ajuste(False, cantidad=4)
        self.assertEqual(self._stock_central(), 18)
        self.assertEqual(self.movs.datos[-1].motivo, "Conteo físico")

    def test_ajuste_negativo_no_deja_stock_negativo_y_usa_el_bloqueo(self):
        self._entrada(cantidad=3)
        with self.assertRaises(StockInsuficienteError):
            self._ajuste(False, cantidad=4)
        self.assertEqual(self.movs.bloqueos, [1])
        self.assertEqual(self._stock_central(), 3)

    def test_ajuste_positivo_no_bloquea(self):
        self._ajuste(True)
        self.assertEqual(self.movs.bloqueos, [])

    def test_motivo_obligatorio(self):
        from .domain.exceptions import MotivoObligatorioError
        for motivo in ["", "   ", None]:
            with self.subTest(motivo=motivo), self.assertRaises(MotivoObligatorioError):
                self._ajuste(True, motivo=motivo)
        self.assertEqual(self._ajuste(True, motivo="  Rotura  ").motivo, "Rotura")

    def test_solo_admin_y_supervisor(self):
        from .domain.exceptions import AjusteNoPermitidoError
        self._ajuste(True, actor=self.admin)
        with self.assertRaises(AjusteNoPermitidoError):
            self._ajuste(True, actor=self.empleado)


class AjusteApiTests(_ApiBase):

    URL_AJUSTES = f"{URL}ajustes/"

    def _ajustar(self, sentido="POSITIVO", cantidad=5, motivo="Conteo físico", unidad="UNIDAD"):
        return self.client.post(self.URL_AJUSTES, {
            "herramienta": self.herramienta.id, "sucursal": self.central.id,
            "sentido": sentido, "tipo_unidad": unidad, "cantidad": cantidad, "motivo": motivo,
        }, format="json")

    def test_supervisor_ajusta_y_queda_en_el_historial_con_motivo(self):
        self.client.force_authenticate(self.supervisor)
        respuesta = self._ajustar(unidad="CAJA", cantidad=1)
        self.assertEqual(respuesta.status_code, 201)
        datos = respuesta.json()
        self.assertEqual((datos["tipo_movimiento"], datos["cantidad_unidades"], datos["motivo"]),
                         ("AJUSTE_POSITIVO", 12, "Conteo físico"))
        self.assertEqual(self._stock(self.central.id).json()[0]["unidades"], 12)
        self.assertEqual(self.client.get(URL, {"herramienta": self.herramienta.id}).json()["resultados"][0]["motivo"], "Conteo físico")

    def test_empleado_no_puede_ajustar(self):
        self.client.force_authenticate(self.empleado)
        self.assertEqual(self._ajustar().status_code, 403)
        self.assertEqual(MovimientoModel.objects.count(), 0)

    def test_motivo_vacio_es_400(self):
        for motivo in ["", "   "]:
            with self.subTest(motivo=motivo):
                respuesta = self._ajustar(motivo=motivo)
                self.assertEqual(respuesta.status_code, 400)
                self.assertIn("motivo", respuesta.json())

    def test_ajuste_negativo_mayor_al_stock_es_400(self):
        self._registrar(cantidad=3)
        respuesta = self._ajustar(sentido="NEGATIVO", cantidad=5)
        self.assertEqual(respuesta.status_code, 400)
        self.assertIn("el ajuste pide 5", respuesta.json()["cantidad"][0])
        self.assertEqual(self._ajustar(sentido="NEGATIVO", cantidad=3).status_code, 201)
        self.assertEqual(self._stock(self.central.id).json()[0]["unidades"], 0)

    def test_el_endpoint_normal_no_acepta_ajustes(self):
        self.assertEqual(self._registrar(tipo="AJUSTE_POSITIVO").status_code, 400)
        self.assertEqual(self._registrar(tipo="AJUSTE_NEGATIVO").status_code, 400)

    def test_los_ajustes_tampoco_se_editan_ni_borran(self):
        movimiento_id = self._ajustar().json()["id"]
        self.assertEqual(self.client.delete(f"{URL}{movimiento_id}/").status_code, 405)
        self.assertEqual(self.client.patch(f"{URL}{movimiento_id}/", {"motivo": "x"}, format="json").status_code, 405)


class ValidacionMovimientosApiTests(_ApiBase):
    """Formularios de movimientos y ajustes contra la API."""

    URL_AJUSTES = f"{URL}ajustes/"

    def _ajustar(self, cantidad=5, motivo="Conteo físico"):
        return self.client.post(self.URL_AJUSTES, {
            "herramienta": self.herramienta.id, "sucursal": self.central.id,
            "sentido": "POSITIVO", "tipo_unidad": "UNIDAD", "cantidad": cantidad, "motivo": motivo,
        }, format="json")

    def test_cantidad_negativa_cero_decimal_o_e_es_400(self):
        for cantidad in (-5, 0, 2.5, 2.0, "2.5", "1e2", True):
            with self.subTest(cantidad=cantidad):
                respuesta = self._registrar(cantidad=cantidad)
                self.assertEqual(respuesta.status_code, 400)
                self.assertIn("cantidad", respuesta.json())

    def test_cantidad_en_ajuste_negativa_o_decimal_es_400(self):
        for cantidad in (-1, 1.5):
            with self.subTest(cantidad=cantidad):
                self.assertIn("cantidad", self._ajustar(cantidad=cantidad).json())

    def test_motivo_del_ajuste_obligatorio_y_con_largo_maximo(self):
        for motivo in ("", "    ", "x" * 256):
            with self.subTest(largo=len(motivo)):
                respuesta = self._ajustar(motivo=motivo)
                self.assertEqual(respuesta.status_code, 400)
                self.assertIn("motivo", respuesta.json())


class AjusteSupervisorOtraSucursalTests(_ApiBase):
    """El Supervisor corrige stock solo en su sucursal; el Administrador,
    en cualquiera."""

    def _ajustar(self, sucursal, sentido="NEGATIVO"):
        return self.client.post(f"{URL}ajustes/", {
            "herramienta": self.herramienta.id, "sucursal": sucursal.id,
            "sentido": sentido, "tipo_unidad": "UNIDAD", "cantidad": 5, "motivo": "Conteo físico",
        }, format="json")

    def test_supervisor_no_ajusta_otra_sucursal(self):
        self._registrar(sucursal=self.norte.id, cantidad=10)
        self.client.force_authenticate(self.supervisor)  # Supervisor de Central
        for sentido in ("NEGATIVO", "POSITIVO"):
            respuesta = self._ajustar(self.norte, sentido)
            self.assertEqual(respuesta.status_code, 403)
            self.assertIn("tu sucursal", respuesta.json()["detail"])
        self.assertEqual(MovimientoModel.objects.filter(tipo_movimiento__startswith="AJUSTE").count(), 0)

    def test_supervisor_ajusta_su_sucursal(self):
        self._registrar(sucursal=self.central.id, cantidad=10)
        self.client.force_authenticate(self.supervisor)
        self.assertEqual(self._ajustar(self.central).status_code, 201)

    def test_admin_ajusta_cualquier_sucursal(self):
        self._registrar(sucursal=self.norte.id, cantidad=10)
        self.assertEqual(self._ajustar(self.norte).status_code, 201)


class CantidadesMaximasTests(_ApiBase):
    """Una cantidad enorme se rechaza con 400 (antes desbordaba el entero de
    PostgreSQL y respondía 500)."""

    def setUp(self):
        super().setUp()
        self.client.raise_request_exception = False

    def test_cantidad_mayor_al_maximo_es_400(self):
        from apps.comun.reglas import CANTIDAD_MAXIMA

        for tipo in ("ENTRADA", "SALIDA"):
            respuesta = self._registrar(tipo=tipo, cantidad=CANTIDAD_MAXIMA + 1)
            self.assertEqual(respuesta.status_code, 400)
            self.assertIn("cantidad", respuesta.json())
        self.assertEqual(self._registrar(cantidad=200_000_000, unidad="CAJA").status_code, 400)

    def test_cajas_que_convertidas_superan_el_maximo_de_unidades_es_400(self):
        # 100.000 cajas de 12 = 1.200.000 unidades > 1.000.000.
        respuesta = self._registrar(cantidad=100_000, unidad="CAJA")
        self.assertEqual(respuesta.status_code, 400)
        self.assertIn("como máximo", respuesta.json()["cantidad"][0])
        self.assertEqual(MovimientoModel.objects.count(), 0)

    def test_el_maximo_exacto_se_acepta(self):
        from apps.comun.reglas import CANTIDAD_MAXIMA

        self.assertEqual(self._registrar(cantidad=CANTIDAD_MAXIMA).status_code, 201)

    def test_ajuste_enorme_es_400(self):
        for cantidad, unidad in ((10**12, "UNIDAD"), (100_000, "CAJA")):
            respuesta = self.client.post(f"{URL}ajustes/", {
                "herramienta": self.herramienta.id, "sucursal": self.central.id, "sentido": "POSITIVO",
                "tipo_unidad": unidad, "cantidad": cantidad, "motivo": "Conteo",
            }, format="json")
            self.assertEqual(respuesta.status_code, 400)

    def test_unidades_por_caja_enorme_es_400(self):
        respuesta = self.client.patch(f"/api/catalogo/herramientas/{self.herramienta.id}/",
                                      {"unidades_por_caja": 99_999_999_999}, format="json")
        self.assertEqual(respuesta.status_code, 400)
        self.assertIn("unidades_por_caja", respuesta.json())


class IngresoPorLoteTests(_ApiBase):
    """HU10: POST /api/movimientos/lote/ registra varias entradas en una sola
    transacción; si una línea está mal, no se guarda ninguna."""

    def setUp(self):
        super().setUp()
        self.amoladora = HerramientaModel.objects.create(codigo="A-1", nombre="Amoladora", unidades_por_caja=6)
        self.sierra = HerramientaModel.objects.create(codigo="S-1", nombre="Sierra", unidades_por_caja=1)

    def _lote(self, lineas, sucursal=None, referencia=""):
        return self.client.post(f"{URL}lote/", {
            "sucursal": sucursal or self.central.id, "referencia": referencia, "lineas": lineas,
        }, format="json")

    def _linea(self, herramienta, cantidad=1, unidad="UNIDAD"):
        return {"herramienta": herramienta.id, "tipo_unidad": unidad, "cantidad": cantidad}

    def test_lote_correcto_guarda_todas_las_entradas_con_la_referencia(self):
        respuesta = self._lote([
            self._linea(self.herramienta, 2, "CAJA"),
            self._linea(self.amoladora, 5),
            self._linea(self.sierra, 3, "CAJA"),
        ], referencia="  Factura 0042 ")
        self.assertEqual(respuesta.status_code, 201)
        datos = respuesta.json()
        self.assertEqual([m["cantidad_unidades"] for m in datos], [24, 5, 3])
        self.assertTrue(all(m["tipo_movimiento"] == "ENTRADA" for m in datos))
        self.assertTrue(all(m["motivo"] == "Ingreso por lote: Factura 0042" for m in datos))
        self.assertTrue(all(m["usuario_username"] == "admin_t" for m in datos))
        self.assertEqual(self._stock(self.central.id).json()[0]["unidades"], 24)

    def test_sin_referencia_el_motivo_es_ingreso_por_lote(self):
        respuesta = self._lote([self._linea(self.amoladora, 1)])
        self.assertEqual(respuesta.json()[0]["motivo"], "Ingreso por lote")

    def test_una_linea_mala_no_guarda_ninguna_y_el_error_va_en_su_fila(self):
        respuesta = self._lote([
            self._linea(self.herramienta, 2),
            {"herramienta": 9999, "tipo_unidad": "UNIDAD", "cantidad": 1},
            self._linea(self.amoladora, 3),
        ])
        self.assertEqual(respuesta.status_code, 400)
        lineas = respuesta.json()["lineas"]
        self.assertEqual(lineas[0], {})
        self.assertIn("herramienta", lineas[1])
        self.assertEqual(lineas[2], {})
        self.assertEqual(MovimientoModel.objects.count(), 0)

    def test_cantidad_invalida_en_una_fila_es_400_en_esa_fila(self):
        respuesta = self._lote([self._linea(self.herramienta, 1), self._linea(self.amoladora, 0)])
        self.assertEqual(respuesta.status_code, 400)
        self.assertIn("cantidad", respuesta.json()["lineas"][1])
        self.assertEqual(MovimientoModel.objects.count(), 0)

    def test_cajas_que_superan_el_maximo_de_unidades_es_400(self):
        respuesta = self._lote([self._linea(self.herramienta, 100_000, "CAJA")])
        self.assertEqual(respuesta.status_code, 400)
        self.assertIn("como máximo", respuesta.json()["lineas"][0]["cantidad"][0])

    def test_herramienta_repetida_es_400_en_la_segunda_fila(self):
        respuesta = self._lote([self._linea(self.herramienta, 1), self._linea(self.herramienta, 2)])
        self.assertEqual(respuesta.status_code, 400)
        lineas = respuesta.json()["lineas"]
        self.assertEqual(lineas[0], {})
        self.assertIn("fila 1", lineas[1]["herramienta"][0])
        self.assertEqual(MovimientoModel.objects.count(), 0)

    def test_lote_vacio_o_de_mas_de_50_lineas_es_400(self):
        self.assertIn("al menos una", self._lote([]).json()["lineas"][0])
        muchas = [self._linea(self.herramienta, 1)] * 51
        self.assertIn("50", self._lote(muchas).json()["lineas"][0])
        self.assertEqual(MovimientoModel.objects.count(), 0)

    def test_empleado_solo_en_su_sucursal(self):
        self.client.force_authenticate(self.empleado)
        self.assertEqual(self._lote([self._linea(self.amoladora)], sucursal=self.norte.id).status_code, 403)
        self.assertEqual(self._lote([self._linea(self.amoladora)], sucursal=self.central.id).status_code, 201)

    def test_sucursal_inactiva_es_400(self):
        self.norte.activa = False
        self.norte.save()
        respuesta = self._lote([self._linea(self.amoladora)], sucursal=self.norte.id)
        self.assertEqual(respuesta.status_code, 400)
        self.assertIn("sucursal", respuesta.json())

    def test_sin_sesion_es_401(self):
        self.client.force_authenticate(None)
        self.assertEqual(self._lote([self._linea(self.amoladora)]).status_code, 401)

    def test_queda_en_la_auditoria_con_autor(self):
        from apps.auditoria.infrastructure.models import HistorialModificacion

        self._lote([self._linea(self.herramienta, 1), self._linea(self.amoladora, 1)])
        altas = HistorialModificacion.objects.filter(tabla_afectada="movimientos.Movimiento", accion="INSERT")
        self.assertEqual(altas.count(), 2)


class SupervisorSoloEnSuSucursalTests(_ApiBase):
    """N° 4 de la auditoría: el Supervisor registra entradas, salidas e
    ingresos por lote solo en su sucursal, igual que el Empleado. El
    Administrador, en cualquiera."""

    def setUp(self):
        super().setUp()
        self._registrar(cantidad=50, sucursal=self.norte.id)  # stock en Norte (admin)
        self.client.force_authenticate(self.supervisor)  # Supervisor de Central

    def _lote(self, sucursal):
        return self.client.post(f"{URL}lote/", {"sucursal": sucursal, "lineas": [
            {"herramienta": self.herramienta.id, "tipo_unidad": "UNIDAD", "cantidad": 1}]}, format="json")

    def test_en_otra_sucursal_es_403(self):
        for tipo in ("ENTRADA", "SALIDA"):
            respuesta = self._registrar(tipo=tipo, cantidad=1, sucursal=self.norte.id)
            self.assertEqual(respuesta.status_code, 403, tipo)
            self.assertIn("tu sucursal", respuesta.json()["detail"])
        self.assertEqual(self._lote(self.norte.id).status_code, 403)
        self.assertEqual(MovimientoModel.objects.filter(sucursal=self.norte).count(), 1)

    def test_en_su_sucursal_puede(self):
        self.assertEqual(self._registrar(cantidad=5, sucursal=self.central.id).status_code, 201)
        self.assertEqual(self._registrar(tipo="SALIDA", cantidad=1, sucursal=self.central.id).status_code, 201)
        self.assertEqual(self._lote(self.central.id).status_code, 201)

    def test_el_administrador_sigue_en_cualquiera(self):
        self.client.force_authenticate(self.admin)
        self.assertEqual(self._registrar(tipo="SALIDA", cantidad=1, sucursal=self.norte.id).status_code, 201)
        self.assertEqual(self._lote(self.norte.id).status_code, 201)


class EmpleadoVeSoloSuSucursalTests(_ApiBase):
    """N° 18 de la auditoría: el Empleado no lee los movimientos de otra sucursal."""

    def setUp(self):
        super().setUp()
        self.de_central = self._registrar(cantidad=5, sucursal=self.central.id).json()["id"]
        self.de_norte = self._registrar(cantidad=3, sucursal=self.norte.id).json()["id"]

    def _sucursales(self, params=None):
        return {m["sucursal"] for m in self.client.get(URL, params or {}).json()["resultados"]}

    def test_sin_filtro_ve_solo_su_sucursal(self):
        self.client.force_authenticate(self.empleado)
        self.assertEqual(self._sucursales({"herramienta": self.herramienta.id}), {self.central.id})
        self.assertEqual(self._sucursales({"sucursal": self.central.id}), {self.central.id})

    def test_pedir_otra_sucursal_es_403_y_el_detalle_404(self):
        self.client.force_authenticate(self.empleado)
        self.assertEqual(self.client.get(URL, {"sucursal": self.norte.id}).status_code, 403)
        self.assertEqual(self.client.get(f"{URL}{self.de_norte}/").status_code, 404)
        self.assertEqual(self.client.get(f"{URL}{self.de_central}/").status_code, 200)

    def test_administrador_y_supervisor_ven_todas(self):
        for usuario in (self.admin, self.supervisor):
            self.client.force_authenticate(usuario)
            with self.subTest(rol=usuario.rol):
                self.assertEqual(self._sucursales(), {self.central.id, self.norte.id})
                self.assertEqual(self.client.get(f"{URL}{self.de_norte}/").status_code, 200)


class PaginacionMovimientosTests(_ApiBase):
    """N° 19 de la auditoría: el historial viene por páginas."""

    def setUp(self):
        super().setUp()
        for cantidad in range(1, 8):  # 7 entradas, la de cantidad 7 es la más reciente
            self._registrar(cantidad=cantidad)

    def test_pagina_con_total_y_orden(self):
        datos = self.client.get(URL, {"tamano": 3}).json()
        self.assertEqual((datos["total"], datos["pagina"], datos["paginas"], datos["tamano"]), (7, 1, 3, 3))
        self.assertEqual([m["cantidad"] for m in datos["resultados"]], [7, 6, 5])
        ultima = self.client.get(URL, {"tamano": 3, "pagina": 3}).json()
        self.assertEqual([m["cantidad"] for m in ultima["resultados"]], [1])
        fuera = self.client.get(URL, {"tamano": 3, "pagina": 9}).json()
        self.assertEqual((fuera["total"], fuera["resultados"]), (7, []))

    def test_por_defecto_50_y_tope_100(self):
        self.assertEqual(self.client.get(URL).json()["tamano"], 50)
        self.assertEqual(self.client.get(URL, {"tamano": 101}).status_code, 400)
        self.assertEqual(self.client.get(URL, {"pagina": 0}).status_code, 400)

    def test_el_filtro_de_sucursal_cuenta_bien(self):
        self._registrar(cantidad=1, sucursal=self.norte.id)
        self.assertEqual(self.client.get(URL, {"sucursal": self.norte.id}).json()["total"], 1)
        self.client.force_authenticate(self.empleado)
        self.assertEqual(self.client.get(URL).json()["total"], 7)


class RestriccionesDeLaBaseTests(_ApiBase):
    """N° 31: aunque se salte la aplicación (SQL u ORM directo), la base
    rechaza cantidades en 0 o negativas."""

    def _crear(self, **cambios):
        from django.db import IntegrityError, transaction
        datos = dict(herramienta=self.herramienta, sucursal=self.central, usuario=self.admin,
                     tipo_movimiento="ENTRADA", tipo_unidad="UNIDAD", cantidad=1, cantidad_unidades=1)
        datos.update(cambios)
        with self.assertRaises(IntegrityError), transaction.atomic():
            MovimientoModel.objects.create(**datos)

    def test_cantidad_y_unidades_mayores_que_cero(self):
        self._crear(cantidad=0)
        self._crear(cantidad_unidades=0)
        self.assertEqual(MovimientoModel.objects.count(), 0)
