"""
python manage.py importar_herramientas <archivo.csv> [--imagenes carpeta] [--usuario admin]

Da de alta herramientas desde un CSV (plantilla: docs/plantilla_herramientas.csv)
con el MISMO caso de uso que el formulario del catálogo: mismas
validaciones, el costo unitario va al historial de costos y cada alta
queda en la auditoría firmada por el Administrador que importa.

Si una fila tiene error no se guarda ninguna: se informan todas con su
número de fila (como en Excel) y el motivo. Con --imagenes, cada fila debe
tener su foto en esa carpeta, con el nombre del código de fábrica
(MAR-16.jpg, MAR-16.png…); sin --imagenes, las herramientas quedan sin foto
y se les puede subir desde el catálogo.
"""

from pathlib import Path

from django.core.files.storage import default_storage
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from apps.auditoria.infrastructure.contexto import actuar_como
from apps.proveedores.infrastructure.repositories import ProveedorRepositoryDjango
from apps.usuarios.domain.entities import Actor
from apps.usuarios.domain.value_objects import Rol
from apps.usuarios.infrastructure.models import Usuario

from ...domain.exceptions import CambioDeCostoNoPermitidoError, CodigoDuplicadoError, DatosHerramientaInvalidosError
from ...infrastructure.repositories import HerramientaRepositoryDjango, HistorialCostoRepositoryDjango
from ...interfaces.importacion_csv import ArchivoInvalido, leer_csv
from ...use_cases import gestionar_herramientas


class _HayErrores(Exception):
    """Para deshacer la transacción cuando alguna fila falló."""


class Command(BaseCommand):
    help = "Da de alta herramientas desde un CSV (todo o nada), con el mismo caso de uso que el catálogo."

    def add_arguments(self, parser):
        parser.add_argument("archivo", help="CSV con las herramientas (ver docs/plantilla_herramientas.csv).")
        parser.add_argument("--imagenes", help="Carpeta con las fotos, una por código (MAR-16.jpg).")
        parser.add_argument("--usuario", help="Administrador que firma las altas (por defecto, el primero activo).")

    def handle(self, *args, **opciones):
        archivo = Path(opciones["archivo"])
        if not archivo.is_file():
            raise CommandError(f"No existe el archivo {archivo}.")
        carpeta = Path(opciones["imagenes"]) if opciones["imagenes"] else None
        if carpeta is not None and not carpeta.is_dir():
            raise CommandError(f"No existe la carpeta de imágenes {carpeta}.")
        admin = self._administrador(opciones["usuario"])

        try:
            lectura = leer_csv(archivo.read_bytes(), carpeta)
        except ArchivoInvalido as error:
            raise CommandError(str(error))

        # Las filas bien formadas pasan igual por el caso de uso, aunque otras
        # tengan errores de formato: así se informan todos los errores de una
        # vez. Si hubo alguno, la transacción se deshace entera.
        errores = list(lectura.errores)
        fotos_guardadas: list[str] = []
        registradas = []
        try:
            with actuar_como(admin), transaction.atomic():
                registradas = self._registrar(lectura.filas, admin, errores, fotos_guardadas)
                if errores:
                    raise _HayErrores()
        except _HayErrores:
            registradas = []
            # La base volvió atrás; las fotos ya escritas en disco no.
            for nombre in fotos_guardadas:
                default_storage.delete(nombre)

        if errores:
            lineas = "\n".join(f"  Fila {fila}: {motivo}" for fila, motivo in sorted(errores))
            raise CommandError(f"No se importó ninguna herramienta. Corrige estas filas y vuelve a intentar:\n{lineas}")

        self.stdout.write(self.style.SUCCESS(
            f"Importadas {len(registradas)} herramientas (firmadas por {admin.username})."
        ))
        for h in registradas:
            foto = "con foto" if h.imagen else "sin foto"
            costo = f", costo {h.costo_unitario} Bs" if h.costo_unitario is not None else ""
            self.stdout.write(f"  {h.codigo} · {h.nombre} ({foto}{costo})")

    def _administrador(self, username):
        consulta = Usuario.objects.filter(rol=Rol.ADMINISTRADOR.value, is_active=True)
        if username:
            admin = consulta.filter(username__iexact=username).first()
            if admin is None:
                raise CommandError(f"{username} no es un Administrador activo.")
            return admin
        admin = consulta.order_by("id").first()
        if admin is None:
            raise CommandError("No hay un Administrador activo: hace falta uno para registrar las herramientas.")
        return admin

    def _registrar(self, filas, admin, errores, fotos_guardadas):
        repo = HerramientaRepositoryDjango()
        historial = HistorialCostoRepositoryDjango()
        proveedores = ProveedorRepositoryDjango()
        actor = Actor(usuario_id=admin.id, rol=admin.rol, sucursal_id=admin.sucursal_id)
        registradas = []
        for fila in filas:
            datos = dict(fila.datos)
            if fila.proveedor:
                proveedor = proveedores.obtener_por_nombre(fila.proveedor)
                if proveedor is None:
                    errores.append((fila.numero, f"no existe el proveedor «{fila.proveedor}»"))
                    continue
                datos["proveedor_id"] = proveedor.id
            try:
                # Un savepoint por fila: un error de la base en una fila no
                # impide revisar las siguientes.
                with transaction.atomic():
                    herramienta = gestionar_herramientas.registrar_herramienta(
                        repo, datos, actor=actor, historial=historial, proveedores=proveedores, imagen=fila.imagen,
                    )
            except DatosHerramientaInvalidosError as error:
                errores.extend((fila.numero, f"{campo}: {mensaje}") for campo, mensaje in error.errores.items())
                continue
            except CodigoDuplicadoError:
                errores.append((fila.numero, f"codigo: ya existe una herramienta con el código {datos['codigo'].upper()}"))
                continue
            except CambioDeCostoNoPermitidoError:
                errores.append((fila.numero, "costo_unitario: solo el Administrador puede cargar el costo"))
                continue
            if herramienta.imagen:
                fotos_guardadas.append(herramienta.imagen)
            registradas.append(herramienta)
        return registradas
