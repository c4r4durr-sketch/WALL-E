"""
Pruebas del historial de modificaciones (HU13):
  - consulta con un repositorio falso (permisos, filtros, paginación,
    campos cambiados);
  - la API real: los cambios hechos por la API quedan registrados y se
    consultan con filtros; la contraseña nunca aparece; solo lectura.

Correr con: python manage.py test apps.auditoria
"""

from datetime import date, datetime, time, timedelta

from django.test import SimpleTestCase
from django.utils import timezone
from rest_framework.test import APITestCase

from apps.catalogo.tests import MediaTemporal, imagen_de_prueba

from apps.usuarios.domain.entities import Actor
from apps.usuarios.domain.value_objects import Rol
from apps.usuarios.infrastructure.models import Sucursal, Usuario

from .domain.entities import AlcanceSucursal, FiltroHistorial, OpcionFiltro, RegistroHistorial
from .domain.exceptions import ConsultaNoPermitidaError, FiltroInvalidoError
from .domain.repositories import HistorialRepository
from .domain.value_objects import AccionAuditoria
from .infrastructure.models import HistorialModificacion
from .use_cases import consultar_historial as casos

URL = "/api/auditoria/historial/"
ADMIN = Actor(usuario_id=1, rol=Rol.ADMINISTRADOR, sucursal_id=None)
SUPERVISOR = Actor(usuario_id=2, rol=Rol.SUPERVISOR, sucursal_id=1)
EMPLEADO = Actor(usuario_id=3, rol=Rol.EMPLEADO, sucursal_id=1)


def _registro(id, accion=AccionAuditoria.UPDATE, antes=None, despues=None):
    return RegistroHistorial(
        id=id, fecha=datetime(2026, 10, 20, 10, 0), tabla="catalogo.Herramienta", tabla_nombre="Herramientas",
        registro_id="1", accion=accion, usuario_id=1, usuario_username="admin",
        datos_anteriores=antes, datos_nuevos=despues,
    )


class _HistorialFalso(HistorialRepository):
    def __init__(self, registros):
        self.registros = registros
        self.pedido = None

    def buscar(self, filtro, desde, limite):
        self.pedido = (filtro, desde, limite)
        return len(self.registros), self.registros[desde:desde + limite]

    def tablas(self, alcance=None):
        self.alcance_opciones = alcance
        return [OpcionFiltro("catalogo.Herramienta", "Herramientas")]

    def autores(self, alcance=None):
        return [OpcionFiltro("1", "admin")]


class ConsultarHistorialTests(SimpleTestCase):
    def test_campos_cambiados_solo_en_ediciones(self):
        edicion = _registro(1, antes={"nombre": "A", "codigo": "T", "costo": 1, "actualizado_en": "x"},
                            despues={"nombre": "B", "codigo": "T", "costo": 2, "actualizado_en": "y"})
        self.assertEqual(casos.campos_cambiados(edicion), ("costo", "nombre"))
        alta = _registro(2, AccionAuditoria.INSERT, despues={"nombre": "A"})
        self.assertEqual(casos.campos_cambiados(alta), ())

    def test_empleado_no_consulta(self):
        repo = _HistorialFalso([])
        with self.assertRaises(ConsultaNoPermitidaError):
            casos.consultar_historial(repo, EMPLEADO, FiltroHistorial())
        with self.assertRaises(ConsultaNoPermitidaError):
            casos.opciones_de_filtro(repo, EMPLEADO)
        casos.consultar_historial(repo, SUPERVISOR, FiltroHistorial())

    def test_desde_posterior_a_hasta(self):
        with self.assertRaises(FiltroInvalidoError):
            casos.consultar_historial(
                _HistorialFalso([]), ADMIN, FiltroHistorial(desde=date(2026, 10, 20), hasta=date(2026, 10, 1))
            )

    def test_paginacion(self):
        repo = _HistorialFalso([_registro(i) for i in range(1, 8)])
        pagina = casos.consultar_historial(repo, ADMIN, FiltroHistorial(), pagina=2, tamano=3)
        self.assertEqual(([r.id for r in pagina.resultados], pagina.total, pagina.paginas), ([4, 5, 6], 7, 3))
        casos.consultar_historial(repo, ADMIN, FiltroHistorial(), pagina=0, tamano=1000)
        self.assertEqual(repo.pedido[1:], (0, casos.TAMANO_MAXIMO))

    def test_el_alcance_lo_pone_el_rol_y_no_quien_llama(self):
        # N° 17: el Supervisor queda en su sucursal; el Administrador ve todo
        # aunque le llegue un alcance.
        repo = _HistorialFalso([])
        casos.consultar_historial(repo, SUPERVISOR, FiltroHistorial())
        self.assertEqual(repo.pedido[0].alcance, AlcanceSucursal(1))
        casos.exportar_historial(repo, SUPERVISOR, FiltroHistorial(alcance=AlcanceSucursal(99)))
        self.assertEqual(repo.pedido[0].alcance, AlcanceSucursal(1))
        casos.consultar_historial(repo, ADMIN, FiltroHistorial(alcance=AlcanceSucursal(1)))
        self.assertIsNone(repo.pedido[0].alcance)
        casos.opciones_de_filtro(repo, SUPERVISOR)
        self.assertEqual(repo.alcance_opciones, AlcanceSucursal(1))
        casos.opciones_de_filtro(repo, ADMIN)
        self.assertIsNone(repo.alcance_opciones)

    def test_opciones_con_acciones_en_espanol(self):
        opciones = casos.opciones_de_filtro(_HistorialFalso([]), ADMIN)
        self.assertEqual([a.texto for a in opciones["acciones"]], ["Alta", "Edición", "Baja"])


class HistorialApiTests(MediaTemporal, APITestCase):
    def setUp(self):
        self.central = Sucursal.objects.create(nombre="Central")
        self.admin = Usuario.objects.create_user("admin_test", password="x", rol="ADMINISTRADOR")
        self.sup = Usuario.objects.create_user("sup", password="x", rol="SUPERVISOR", sucursal=self.central)
        self.emp = Usuario.objects.create_user("emp", password="x", rol="EMPLEADO", sucursal=self.central)
        # Cambios reales hechos por la API: quedan en el historial con autor.
        self.client.force_authenticate(self.admin)
        self.herramienta_id = self.client.post(
            "/api/catalogo/herramientas/", {"codigo": "T-1", "nombre": "Taladro", "imagen": imagen_de_prueba()},
            format="multipart",
        ).json()["id"]
        self.client.patch(f"/api/catalogo/herramientas/{self.herramienta_id}/", {"nombre": "Taladro grande"}, format="json")
        self.client.post(f"/api/usuarios/usuarios/{self.emp.id}/restablecer-password/",
                         {"password": "Nueva-Clave-789"}, format="json")

    def test_admin_y_supervisor_consultan_con_autor_y_cambios(self):
        for usuario in (self.admin, self.sup):
            self.client.force_authenticate(usuario)
            respuesta = self.client.get(URL, {"tabla": "catalogo.Herramienta"})
            self.assertEqual(respuesta.status_code, 200)
            datos = respuesta.json()
            self.assertEqual(datos["total"], 2)
            edicion, alta = datos["resultados"]  # del más reciente al más antiguo
            self.assertEqual((edicion["accion"], edicion["usuario"], edicion["tabla_nombre"]),
                             ("UPDATE", "admin_test", "Herramientas"))
            self.assertEqual(edicion["campos_cambiados"], ["nombre"])
            self.assertEqual((edicion["datos_anteriores"]["nombre"], edicion["datos_nuevos"]["nombre"]),
                             ("Taladro", "Taladro grande"))
            self.assertEqual(alta["accion"], "INSERT")

    def test_empleado_403_y_sin_sesion_401(self):
        self.client.force_authenticate(self.emp)
        self.assertEqual(self.client.get(URL).status_code, 403)
        self.assertEqual(self.client.get(f"{URL}opciones/").status_code, 403)
        self.client.force_authenticate(None)
        self.assertEqual(self.client.get(URL).status_code, 401)

    def test_solo_lectura(self):
        self.assertEqual(self.client.post(URL, {}, format="json").status_code, 405)
        self.assertEqual(self.client.delete(URL).status_code, 405)

    def test_la_password_nunca_aparece(self):
        # Solo las marcas "(oculta)" / "(cambiada)": ni el hash ni el texto.
        datos = self.client.get(URL, {"tabla": "usuarios.Usuario", "tamano": 100}).json()
        self.assertGreater(datos["total"], 0)
        self.emp.refresh_from_db()
        for registro in datos["resultados"]:
            for foto in (registro["datos_anteriores"] or {}, registro["datos_nuevos"] or {}):
                self.assertIn(foto.get("password"), (None, "(oculta)", "(cambiada)"))
                self.assertNotIn(self.emp.password, str(foto))
                self.assertNotIn("Nueva-Clave-789", str(foto))

    def test_restablecer_password_queda_registrado_sin_la_password(self):
        datos = self.client.get(URL, {"tabla": "usuarios.Usuario", "accion": "UPDATE"}).json()
        cambio = next(r for r in datos["resultados"] if r["registro_id"] == str(self.emp.id))
        self.assertEqual((cambio["usuario"], cambio["campos_cambiados"]), ("admin_test", ["password"]))
        self.assertEqual((cambio["datos_anteriores"]["password"], cambio["datos_nuevos"]["password"]),
                         ("(oculta)", "(cambiada)"))

    def test_filtros_por_usuario_y_accion(self):
        sin_autor = HistorialModificacion.objects.filter(usuario__isnull=True).count()
        por_admin = self.client.get(URL, {"usuario": self.admin.id}).json()
        self.assertEqual(por_admin["total"], HistorialModificacion.objects.count() - sin_autor)
        altas = self.client.get(URL, {"accion": "INSERT", "tabla": "catalogo.Herramienta"}).json()
        self.assertEqual(altas["total"], 1)

    def test_filtro_por_dia_de_la_paz(self):
        la_paz = timezone.get_current_timezone()
        ayer = timezone.localdate() - timedelta(days=1)
        # 23:30 de ayer en La Paz = 03:30 UTC de hoy: cuenta como AYER.
        fila = HistorialModificacion.objects.filter(accion="INSERT", tabla_afectada="catalogo.Herramienta").get()
        HistorialModificacion.objects.filter(pk=fila.pk).update(
            fecha=datetime.combine(ayer, time(23, 30), tzinfo=la_paz)
        )
        datos = self.client.get(URL, {"desde": ayer.isoformat(), "hasta": ayer.isoformat()}).json()
        self.assertEqual([r["id"] for r in datos["resultados"]], [fila.pk])

    def test_validaciones_400(self):
        self.assertEqual(self.client.get(URL, {"desde": "2026-10-20", "hasta": "2026-10-01"}).status_code, 400)
        self.assertEqual(self.client.get(URL, {"accion": "BORRAR"}).status_code, 400)
        self.assertEqual(self.client.get(URL, {"tamano": 500}).status_code, 400)

    def test_paginacion_y_consultas_constantes(self):
        for i in range(30):
            HistorialModificacion.objects.create(tabla_afectada="catalogo.Herramienta", registro_id=str(i),
                                                 accion="UPDATE", usuario=self.admin, usuario_username="admin_test")
        with self.assertNumQueries(2):  # COUNT + página
            datos = self.client.get(URL, {"pagina": 2, "tamano": 10}).json()
        self.assertEqual((datos["pagina"], datos["tamano"], len(datos["resultados"])), (2, 10, 10))
        self.assertEqual(datos["paginas"], -(-datos["total"] // 10))

    def test_opciones(self):
        datos = self.client.get(f"{URL}opciones/").json()
        tablas = {t["valor"]: t["texto"] for t in datos["tablas"]}
        self.assertEqual(tablas["catalogo.Herramienta"], "Herramientas")
        self.assertIn({"valor": str(self.admin.id), "texto": "admin_test"}, datos["usuarios"])
        self.assertEqual([a["valor"] for a in datos["acciones"]], ["INSERT", "UPDATE", "DELETE"])

    def test_filtro_por_origen_separa_los_comandos(self):
        from apps.auditoria.infrastructure.contexto import registrar_como
        # Un comando sin nombre (consola) y cargar_demo, que firma lo suyo.
        HistorialModificacion.objects.create(tabla_afectada="usuarios.Sucursal", registro_id="1", accion="UPDATE")
        with registrar_como("cargar_demo"):
            Sucursal.objects.create(nombre="Norte")
        demo = HistorialModificacion.objects.get(tabla_afectada="usuarios.Sucursal", accion="INSERT",
                                                 registro_id=str(Sucursal.objects.get(nombre="Norte").pk))
        self.assertEqual((demo.usuario_id, demo.usuario_username), (None, "cargar_demo"))
        # Un usuario borrado conserva su nombre: sigue siendo de usuarios.
        HistorialModificacion.objects.create(tabla_afectada="usuarios.Sucursal", registro_id="2", accion="UPDATE",
                                             usuario_username="ex_empleado")

        comandos = self.client.get(URL, {"origen": "COMANDOS"}).json()
        self.assertTrue(all(r["usuario_id"] is None and r["usuario"] in ("", "cargar_demo")
                            for r in comandos["resultados"]))
        self.assertIn("cargar_demo", [r["usuario"] for r in comandos["resultados"]])
        usuarios = self.client.get(URL, {"origen": "USUARIOS"}).json()
        self.assertNotIn("cargar_demo", [r["usuario"] for r in usuarios["resultados"]])
        self.assertIn("ex_empleado", [r["usuario"] for r in usuarios["resultados"]])
        self.assertEqual(comandos["total"] + usuarios["total"], HistorialModificacion.objects.count())
        self.assertEqual(self.client.get(URL, {"origen": "OTRO"}).status_code, 400)
        opciones = self.client.get(f"{URL}opciones/").json()["origenes"]
        self.assertEqual([o["valor"] for o in opciones], ["USUARIOS", "COMANDOS"])

    def test_opciones_sin_tablas_repetidas(self):
        # Varias filas de la misma tabla en fechas distintas: una sola opción.
        for dias in range(3):
            fila = HistorialModificacion.objects.create(tabla_afectada="usuarios.Sucursal", registro_id="9", accion="UPDATE")
            HistorialModificacion.objects.filter(pk=fila.pk).update(fecha=timezone.now() - timedelta(days=dias))
        valores = [t["valor"] for t in self.client.get(f"{URL}opciones/").json()["tablas"]]
        self.assertEqual(len(valores), len(set(valores)))
        self.assertEqual(valores.count("usuarios.Sucursal"), 1)


class ValidacionFiltroHistorialApiTests(APITestCase):
    """Filtro de fechas de Auditoría: sin fechas futuras y "hasta" no
    anterior a "desde"."""

    def setUp(self):
        admin = Usuario.objects.create_user("admin_v", password="x", rol="ADMINISTRADOR")
        self.client.force_authenticate(admin)
        from django.utils import timezone
        self.hoy = timezone.localdate()

    def test_fecha_futura_es_400(self):
        manana = (self.hoy + timedelta(days=1)).isoformat()
        for campo in ("desde", "hasta"):
            with self.subTest(campo=campo):
                respuesta = self.client.get(URL, {campo: manana})
                self.assertEqual(respuesta.status_code, 400)
                self.assertIn(campo, respuesta.json())

    def test_hasta_anterior_a_desde_es_400(self):
        respuesta = self.client.get(URL, {"desde": self.hoy.isoformat(),
                                          "hasta": (self.hoy - timedelta(days=3)).isoformat()})
        self.assertEqual(respuesta.status_code, 400)


class HistorialExcelTests(HistorialApiTests):
    """HU25: el historial se exporta con los mismos filtros y permisos."""

    URL_EXCEL = f"{URL}excel/"

    def _filas(self, respuesta):
        from io import BytesIO
        from openpyxl import load_workbook

        hoja = load_workbook(BytesIO(respuesta.content)).active
        return [[c.value for c in fila] for fila in hoja.iter_rows()]

    def test_excel_con_filtro_de_tabla(self):
        respuesta = self.client.get(self.URL_EXCEL, {"tabla": "catalogo.Herramienta"})
        self.assertEqual(respuesta.status_code, 200)
        self.assertIn('filename="historial-', respuesta["Content-Disposition"])
        filas = self._filas(respuesta)
        self.assertEqual(filas[0][0], "Historial de modificaciones")
        self.assertIn("Tabla Herramientas · 2 cambios", filas[1][0])
        self.assertEqual(filas[3][:6], ["Fecha", "Usuario", "Acción", "Tabla", "Registro", "Campos cambiados"])
        edicion, alta = filas[4], filas[5]  # del más reciente al más antiguo
        self.assertEqual(edicion[1:6], ["admin_test", "Edición", "Herramientas", str(self.herramienta_id), "nombre"])
        self.assertEqual((edicion[6], edicion[7]), ("nombre: Taladro", "nombre: Taladro grande"))
        self.assertEqual(alta[2], "Alta")
        self.assertIsNone(alta[6])  # un alta no tiene "antes"

    def test_la_password_no_aparece_en_el_excel(self):
        self.emp.refresh_from_db()
        texto = str(self._filas(self.client.get(self.URL_EXCEL, {"tabla": "usuarios.Usuario"})))
        self.assertIn("(cambiada)", texto)
        self.assertNotIn(self.emp.password, texto)

    def test_sin_resultados_409_y_permisos(self):
        respuesta = self.client.get(self.URL_EXCEL, {"tabla": "no.Existe"})
        self.assertEqual(respuesta.status_code, 409)
        self.assertIn("vacío", respuesta.json()["detail"])
        self.client.force_authenticate(self.sup)
        self.assertEqual(self.client.get(self.URL_EXCEL).status_code, 200)
        self.client.force_authenticate(self.emp)
        self.assertEqual(self.client.get(self.URL_EXCEL).status_code, 403)
        self.client.force_authenticate(None)
        self.assertEqual(self.client.get(self.URL_EXCEL).status_code, 401)

    def test_fechas_invertidas_400(self):
        from django.utils import timezone

        hoy = timezone.localdate()
        respuesta = self.client.get(self.URL_EXCEL, {"desde": hoy, "hasta": hoy - timedelta(days=1)})
        self.assertEqual(respuesta.status_code, 400)

    def test_tope_de_filas_avisa_en_el_detalle(self):
        from apps.auditoria.interfaces.excel import excel_historial
        from apps.auditoria.infrastructure.repositories import HistorialRepositoryDjango
        from apps.auditoria.use_cases.consultar_historial import exportar_historial

        admin = Actor(usuario_id=self.admin.id, rol=Rol.ADMINISTRADOR, sucursal_id=None)
        pagina = exportar_historial(HistorialRepositoryDjango(), admin, FiltroHistorial(), limite=2)
        self.assertEqual(len(pagina.resultados), 2)
        self.assertGreater(pagina.total, 2)
        contenido, _ = excel_historial(pagina, FiltroHistorial(), timezone.localdate())
        from io import BytesIO
        from openpyxl import load_workbook

        detalle = load_workbook(BytesIO(contenido)).active["A2"].value
        self.assertIn(f"los 2 más recientes de {pagina.total}", detalle)


class HistorialDelSupervisorTests(APITestCase):
    """N° 17: el Supervisor ve en la auditoría solo lo de su sucursal y el
    catálogo común (herramientas y proveedores), sin los cambios de cuentas
    de usuario. El Administrador ve todo."""

    def setUp(self):
        from apps.catalogo.infrastructure.models import Herramienta, Promocion
        from apps.movimientos.infrastructure.models import Movimiento
        from apps.proveedores.infrastructure.models import Proveedor
        from apps.transferencias.infrastructure.models import Transferencia

        self.central = Sucursal.objects.create(nombre="Central")
        self.norte = Sucursal.objects.create(nombre="Norte")
        self.admin = Usuario.objects.create_user("admin_t", password="x", rol="ADMINISTRADOR")
        self.sup_central = Usuario.objects.create_user("sup_c", password="x", rol="SUPERVISOR", sucursal=self.central)
        self.sup_norte = Usuario.objects.create_user("sup_n", password="x", rol="SUPERVISOR", sucursal=self.norte)
        self.norte.direccion = "Av. Norte 1"
        self.norte.save()
        h = Herramienta.objects.create(codigo="T-1", nombre="Taladro")
        Proveedor.objects.create(nombre="Proveedor Uno", telefono="77700000")

        def movimiento(sucursal, cantidad):
            return Movimiento.objects.create(
                herramienta=h, sucursal=sucursal, usuario=self.admin, tipo_movimiento="ENTRADA",
                tipo_unidad="UNIDAD", cantidad=cantidad, cantidad_unidades=cantidad,
            )

        self.mov_central = movimiento(self.central, 5)
        self.mov_norte = movimiento(self.norte, 7)
        self.transferencia = Transferencia.objects.create(
            herramienta=h, sucursal_origen=self.central, sucursal_destino=self.norte, usuario=self.admin,
            tipo_unidad="UNIDAD", cantidad=1, cantidad_unidades=1,
        )
        hoy = timezone.localdate()
        self.promo_norte = Promocion.objects.create(
            herramienta=h, sucursal=self.norte, descuento_porcentaje=10, fecha_inicio=hoy,
            fecha_fin=hoy + timedelta(days=7), usuario=self.admin,
        )
        # Una baja: el registro solo tiene datos anteriores.
        borrado = movimiento(self.central, 1)
        self.borrado_id = borrado.id
        borrado.delete()

    def _registros(self, usuario, **filtro):
        self.client.force_authenticate(usuario)
        respuesta = self.client.get(URL, {"tamano": 100, **filtro})
        self.assertEqual(respuesta.status_code, 200, respuesta.content)
        return {(r["tabla"], r["registro_id"]) for r in respuesta.json()["resultados"]}

    def test_el_supervisor_ve_su_sucursal_y_el_catalogo_comun(self):
        vistos = self._registros(self.sup_central)
        tablas = {t for t, _ in vistos}
        self.assertEqual(tablas, {"catalogo.Herramienta", "proveedores.Proveedor", "movimientos.Movimiento",
                                  "transferencias.Transferencia", "usuarios.Sucursal"})
        self.assertEqual({r for t, r in vistos if t == "movimientos.Movimiento"},
                         {str(self.mov_central.id), str(self.borrado_id)})
        self.assertEqual({r for t, r in vistos if t == "usuarios.Sucursal"}, {str(self.central.id)})

    def test_la_transferencia_la_ven_las_dos_sucursales_y_la_promocion_solo_la_suya(self):
        vistos = self._registros(self.sup_norte)
        self.assertIn(("transferencias.Transferencia", str(self.transferencia.id)), vistos)
        self.assertIn(("catalogo.Promocion", str(self.promo_norte.id)), vistos)
        self.assertNotIn(("movimientos.Movimiento", str(self.mov_central.id)), vistos)
        self.assertNotIn(("catalogo.Promocion", str(self.promo_norte.id)), self._registros(self.sup_central))

    def test_el_supervisor_no_ve_cambios_de_cuentas(self):
        self.assertEqual(self._registros(self.sup_central, tabla="usuarios.Usuario"), set())
        self.client.force_authenticate(self.sup_central)
        opciones = self.client.get(f"{URL}opciones/").json()
        self.assertNotIn("usuarios.Usuario", [t["valor"] for t in opciones["tablas"]])
        excel = self.client.get(f"{URL}excel/", {"tabla": "usuarios.Usuario"})
        self.assertEqual(excel.status_code, 409)

    def test_el_excel_del_supervisor_tiene_el_mismo_recorte(self):
        from io import BytesIO
        from openpyxl import load_workbook

        def tablas_en_excel(usuario):
            self.client.force_authenticate(usuario)
            hoja = load_workbook(BytesIO(self.client.get(f"{URL}excel/").content)).active
            return {str(c) for fila in hoja.iter_rows(values_only=True) for c in fila if c is not None}

        # Control: el del Administrador sí las trae.
        self.assertTrue({"Usuarios", "Promociones"} <= tablas_en_excel(self.admin))
        self.assertFalse({"Usuarios", "Promociones"} & tablas_en_excel(self.sup_central))

    def test_el_administrador_ve_todo(self):
        tablas = {t for t, _ in self._registros(self.admin)}
        self.assertTrue({"usuarios.Usuario", "catalogo.Promocion", "usuarios.Sucursal"} <= tablas)
        self.assertIn(("movimientos.Movimiento", str(self.mov_norte.id)), self._registros(self.admin))
