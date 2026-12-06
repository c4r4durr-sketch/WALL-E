"""
python manage.py inicializar --sucursal "Central" --sucursal "Norte"
    --admin admin --nombres "Ana" --apellidos "Pérez"

Deja una base recién migrada lista para entrar, sin pasar por /admin/:
crea las sucursales (las que ya existen se saltan) y la primera cuenta de
Administrador. La cuenta se crea con el mismo caso de uso que la pantalla
Cuentas del sistema, así que cumple las mismas reglas (usuario único y la
política de contraseñas: 8 caracteres o más, mayúscula, minúscula, número y
símbolo, y que no sea común ni parecida al usuario).

La contraseña se pide por teclado dos veces (no queda en el historial de
la terminal). Para scripts, se puede pasar en la variable ADMIN_PASSWORD.
Los registros de la auditoría quedan firmados como "inicializar".
"""

import getpass
import os

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from apps.auditoria.domain.value_objects import AUTOR_INICIALIZAR
from apps.auditoria.infrastructure.contexto import registrar_como

from ...domain.entities import Actor
from ...domain.exceptions import DatosUsuarioInvalidosError, UsernameDuplicadoError
from ...domain.value_objects import Rol
from ...infrastructure.models import Sucursal
from ...infrastructure.repositories import SucursalRepositoryDjango, UsuarioRepositoryDjango, ValidadorPasswordDjango
from ...use_cases import gestionar_usuarios

# Quien crea la primera cuenta todavía no existe: el comando actúa como un
# Administrador del sistema (el caso de uso solo mira el rol).
SISTEMA = Actor(usuario_id=0, rol=Rol.ADMINISTRADOR, sucursal_id=None)
# Para que los errores del caso de uso nombren la opción del comando.
OPCION = {"username": "--admin", "first_name": "--nombres", "last_name": "--apellidos", "email": "--email",
          "password": "contraseña"}


class Command(BaseCommand):
    help = "Crea las sucursales y la primera cuenta de Administrador en una base recién migrada."

    def add_arguments(self, parser):
        parser.add_argument("--sucursal", action="append", default=[], metavar="NOMBRE",
                            help="Nombre de una sucursal (repetir por cada una).")
        parser.add_argument("--admin", metavar="USUARIO", help="Nombre de usuario del primer Administrador.")
        parser.add_argument("--nombres", default="", help="Nombres del Administrador (obligatorio con --admin).")
        parser.add_argument("--apellidos", default="", help="Apellidos del Administrador (obligatorio con --admin).")
        parser.add_argument("--email", default="", help="Correo del Administrador (opcional).")

    def handle(self, *args, **opciones):
        nombres = [" ".join(n.split()) for n in opciones["sucursal"] if n.strip()]
        if not nombres and not opciones["admin"]:
            raise CommandError('Indica al menos una --sucursal "Nombre" o un --admin usuario.')
        if opciones["admin"] and not (opciones["nombres"].strip() and opciones["apellidos"].strip()):
            raise CommandError('Con --admin van también --nombres "…" y --apellidos "…".')
        password = self._password() if opciones["admin"] else None

        with registrar_como(AUTOR_INICIALIZAR), transaction.atomic():
            for nombre in nombres:
                if Sucursal.objects.filter(nombre__iexact=nombre).exists():
                    self.stdout.write(f"La sucursal {nombre} ya existe: no se tocó.")
                else:
                    Sucursal.objects.create(nombre=nombre)
                    self.stdout.write(self.style.SUCCESS(f"Sucursal creada: {nombre}"))
            if opciones["admin"]:
                self._crear_admin(opciones, password)

    def _password(self) -> str:
        if os.environ.get("ADMIN_PASSWORD"):
            return os.environ["ADMIN_PASSWORD"]
        primera = getpass.getpass("Contraseña del Administrador: ")
        if getpass.getpass("Repítela: ") != primera:
            raise CommandError("Las contraseñas no coinciden: no se creó nada.")
        return primera

    def _crear_admin(self, opciones, password) -> None:
        datos = {"username": opciones["admin"], "nombres": opciones["nombres"], "apellidos": opciones["apellidos"],
                 "email": opciones["email"], "rol": Rol.ADMINISTRADOR, "sucursal_id": None}
        try:
            usuario = gestionar_usuarios.crear_usuario(
                SISTEMA, UsuarioRepositoryDjango(), SucursalRepositoryDjango(), ValidadorPasswordDjango(), datos, password,
            )
        except UsernameDuplicadoError:
            raise CommandError(f"No se creó nada (tampoco las sucursales):\n  - --admin: ya existe una cuenta {datos['username']}.")
        except DatosUsuarioInvalidosError as error:
            detalle = "\n".join(f"  - {OPCION.get(campo, campo)}: {' '.join(mensajes)}"
                                for campo, mensajes in error.errores.items())
            raise CommandError(f"No se creó nada (tampoco las sucursales):\n{detalle}")
        self.stdout.write(self.style.SUCCESS(f"Administrador creado: {usuario.username}. Ya puedes entrar al sistema."))
