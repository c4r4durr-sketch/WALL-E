"""Pruebas del comando inicializar (N° 32 de la auditoría)."""

import io
from unittest import mock

from django.core.management import CommandError, call_command
from django.test import TestCase

from apps.auditoria.infrastructure.models import HistorialModificacion

from .infrastructure.models import Sucursal, Usuario

CLAVE = "Walle-Inicio-2026!"
ADMIN = ("--admin", "admin", "--nombres", "Ana", "--apellidos", "Pérez")


class InicializarTests(TestCase):
    def _correr(self, *args, password=CLAVE):
        salida = io.StringIO()
        with mock.patch.dict("os.environ", {"ADMIN_PASSWORD": password}):
            call_command("inicializar", *args, stdout=salida)
        return salida.getvalue()

    def test_crea_sucursales_y_administrador_que_puede_entrar(self):
        salida = self._correr("--sucursal", "Central", "--sucursal", " Norte ", *ADMIN)
        self.assertIn("Administrador creado: admin", salida)
        self.assertEqual(sorted(Sucursal.objects.values_list("nombre", flat=True)), ["Central", "Norte"])
        admin = Usuario.objects.get(username="admin")
        self.assertEqual((admin.rol, admin.sucursal_id, admin.is_superuser, admin.is_staff), ("ADMINISTRADOR", None, False, False))
        self.assertTrue(admin.check_password(CLAVE))
        respuesta = self.client.post("/api/token/", {"username": "admin", "password": CLAVE}, content_type="application/json")
        self.assertEqual(respuesta.status_code, 200)
        # La auditoría lo firma como comando.
        self.assertTrue(HistorialModificacion.objects.filter(usuario_username="inicializar").exists())

    def test_se_puede_repetir_sin_duplicar_sucursales(self):
        self._correr("--sucursal", "Central")
        salida = self._correr("--sucursal", "central", "--sucursal", "Norte")
        self.assertIn("ya existe", salida)
        self.assertEqual(Sucursal.objects.count(), 2)

    def test_contrasena_debil_no_crea_nada(self):
        with self.assertRaises(CommandError) as error:
            self._correr("--sucursal", "Central", *ADMIN, password="1234")
        self.assertIn("contraseña:", str(error.exception))
        self.assertFalse(Sucursal.objects.exists())
        self.assertFalse(Usuario.objects.exists())

    def test_usuario_repetido_y_sin_argumentos(self):
        self._correr(*ADMIN)
        with self.assertRaisesMessage(CommandError, "--admin:"):
            self._correr("--admin", "ADMIN", "--nombres", "Otro", "--apellidos", "Más")
        with self.assertRaisesMessage(CommandError, "--nombres"):
            self._correr("--admin", "otro")
        with self.assertRaisesMessage(CommandError, "Indica al menos"):
            call_command("inicializar", stdout=io.StringIO())

    def test_pide_la_contrasena_dos_veces_si_no_hay_variable(self):
        with mock.patch.dict("os.environ", {"ADMIN_PASSWORD": ""}), \
                mock.patch("getpass.getpass", side_effect=[CLAVE, "otra"]):
            with self.assertRaisesMessage(CommandError, "no coinciden"):
                call_command("inicializar", *ADMIN, stdout=io.StringIO())
        self.assertFalse(Usuario.objects.exists())
