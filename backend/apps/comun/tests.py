"""
Pruebas de las reglas de formato compartidas (apps/comun/reglas.py), del
validador propio de contraseñas y de los campos estrictos de DRF
(apps/comun/campos.py). Las pruebas de cada formulario contra la API
están en el tests.py de su módulo.

Correr con: python manage.py test apps.comun
"""

from decimal import Decimal

from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.test import SimpleTestCase
from rest_framework import serializers

from apps.usuarios.infrastructure.models import Usuario

from . import reglas
from .campos import EnteroEstricto, Monto


class NombrePersonaTests(SimpleTestCase):
    def test_validos(self):
        for nombre in ("Ana", "María José", "Núñez", "O'Brien", "Pérez-Gómez", "Lü"):
            with self.subTest(nombre=nombre):
                self.assertIsNone(reglas.error_nombre_persona(nombre))

    def test_invalidos(self):
        for nombre in ("", "A", "Ana2", "Ana_", "Ana!", "J.", "-Ana", "Ana--Paz", "x" * 51):
            with self.subTest(nombre=nombre):
                self.assertIsNotNone(reglas.error_nombre_persona(nombre))

    def test_normalizar_quita_espacios_y_solo_espacios_queda_vacio(self):
        self.assertEqual(reglas.normalizar_espacios("  María   José "), "María José")
        self.assertEqual(reglas.normalizar_espacios("    "), "")
        self.assertIn("obligatorio", reglas.error_nombre_persona(reglas.normalizar_espacios("   ")))


class UsernameTests(SimpleTestCase):
    def test_validos(self):
        for username in ("ana", "ana.perez", "ana_p-2", "A1b"):
            with self.subTest(username=username):
                self.assertIsNone(reglas.error_username(username))

    def test_invalidos(self):
        for username in ("", "ab", "ana perez", "ana@x", "josé", "x" * 31, "ana+1"):
            with self.subTest(username=username):
                self.assertIsNotNone(reglas.error_username(username))


class TelefonoTests(SimpleTestCase):
    def test_validos(self):
        for telefono in ("7771234", "+591 2 2456789", "777-12345", "123456789012345"):
            with self.subTest(telefono=telefono):
                self.assertIsNone(reglas.error_telefono(telefono))

    def test_invalidos(self):
        # Los dígitos de otras escrituras tampoco (N° 40): árabes y de ancho completo.
        for telefono in ("", "123456", "1234567890123456", "(2) 2123456", "77a12345", "591+7771234",
                         "٣٣٣٣٣٣٣", "７７７１２３４", "777١٢٣٤"):
            with self.subTest(telefono=telefono):
                self.assertIsNotNone(reglas.error_telefono(telefono))


class CodigoTests(SimpleTestCase):
    def test_normaliza_a_mayusculas(self):
        self.assertEqual(reglas.normalizar_codigo("  tal-18v "), "TAL-18V")

    def test_validos_e_invalidos(self):
        for codigo in ("T-1", "TAL18V", "SIE-CIR-2"):
            with self.subTest(codigo=codigo):
                self.assertIsNone(reglas.error_codigo(codigo))
        for codigo in ("", "T 1", "T_1", "-T1", "T--1", "T1-", "Ñ-1", "X" * 31):
            with self.subTest(codigo=codigo):
                self.assertIsNotNone(reglas.error_codigo(codigo))


class TextoTests(SimpleTestCase):
    def test_obligatorio_y_largo_maximo(self):
        self.assertIsNotNone(reglas.error_texto("", "El motivo", obligatorio=True))
        self.assertIsNone(reglas.error_texto("", "El motivo", obligatorio=False))
        self.assertIsNotNone(reglas.error_texto("x" * 256, "El motivo", obligatorio=False))
        self.assertIsNone(reglas.error_texto("x" * 255, "El motivo", obligatorio=True))


class PoliticaPasswordTests(SimpleTestCase):
    """La política completa de AUTH_PASSWORD_VALIDATORS: la de Django más
    ComplejidadPasswordValidator. Es la misma que muestra la barra de
    seguridad del frontend."""

    def _errores(self, password, **datos):
        usuario = Usuario(username=datos.get("username", "cuenta"), first_name=datos.get("first_name", ""))
        try:
            validate_password(password, user=usuario)
        except ValidationError as error:
            return error.messages
        return []

    def test_cumple_la_politica(self):
        self.assertEqual(self._errores("Clave-Segura-123"), [])

    def test_le_falta_cada_requisito(self):
        for password, falta in [
            ("clave-segura-123", "mayúscula"),
            ("CLAVE-SEGURA-123", "minúscula"),
            ("Clave-Segura", "número"),
            ("ClaveSegura123", "símbolo"),
        ]:
            with self.subTest(password=password):
                self.assertIn(falta, " ".join(self._errores(password)))

    def test_corta_y_parecida_al_usuario(self):
        self.assertIn("8", " ".join(self._errores("Ab1-")))
        self.assertTrue(self._errores("Rodrigo.Perez1", username="rodrigo.perez1"))

    def test_faltantes_es_la_regla_pura(self):
        self.assertEqual(reglas.faltantes_password("abc"), ["una mayúscula", "un número", "un símbolo"])
        self.assertEqual(reglas.faltantes_password("Ab1!"), [])


class _Forma(serializers.Serializer):
    cantidad = EnteroEstricto(min_value=1)
    monto = Monto(required=False, allow_null=True)


class CamposEstrictosTests(SimpleTestCase):
    def _valida(self, **datos):
        forma = _Forma(data={"cantidad": 1, **datos})
        return forma.is_valid(), forma.errors

    def test_entero_acepta_enteros_y_su_texto(self):
        for valor in (5, "5", " 7 "):
            with self.subTest(valor=valor):
                self.assertTrue(self._valida(cantidad=valor)[0])

    def test_entero_rechaza_decimales_negativos_e_y_booleanos(self):
        for valor in (2.5, 2.0, "2.0", "2,5", "1e3", 1e3, -3, "-3", 0, True, "", "abc"):
            with self.subTest(valor=valor):
                valido, errores = self._valida(cantidad=valor)
                self.assertFalse(valido)
                self.assertIn("cantidad", errores)

    def test_monto_mayor_que_cero_con_dos_decimales(self):
        valido, _ = self._valida(monto="12.50")
        self.assertTrue(valido)
        self.assertEqual(_Forma(data={"cantidad": 1, "monto": "0.01"}).is_valid(), True)
        for valor in ("0", 0, "-1", "1.234", "1e3", "abc"):
            with self.subTest(valor=valor):
                self.assertFalse(self._valida(monto=valor)[0])

    def test_monto_devuelve_decimal(self):
        forma = _Forma(data={"cantidad": 1, "monto": "3.5"})
        forma.is_valid()
        self.assertEqual(forma.validated_data["monto"], Decimal("3.50"))


class SecretKeyTests(SimpleTestCase):
    """config/seguridad.py: con la clave de ejemplo el backend no arranca."""

    def test_rechaza_la_clave_de_ejemplo_y_la_vacia(self):
        from django.core.exceptions import ImproperlyConfigured

        from config.seguridad import validar_secret_key

        for valor in ("cambia-esto", " cambia-esto ", ""):
            with self.assertRaises(ImproperlyConfigured):
                validar_secret_key(valor)

    def test_acepta_una_clave_propia(self):
        from config.seguridad import validar_secret_key

        self.assertEqual(validar_secret_key("x" * 50), "x" * 50)


class AjustesHttpsTests(SimpleTestCase):
    """N° 38: los ajustes de HTTPS se activan solo con DJANGO_HTTPS=1, nunca
    por DEBUG. Sin esa variable, con DEBUG en True o en False, el sistema
    sigue funcionando igual en http://localhost."""

    CAMPOS = ("SECURE_SSL_REDIRECT", "SECURE_HSTS_SECONDS", "SESSION_COOKIE_SECURE", "CSRF_COOKIE_SECURE",
              "SECURE_PROXY_SSL_HEADER")

    def test_la_funcion(self):
        from config.seguridad import ajustes_https

        self.assertEqual(ajustes_https(False), {})
        activos = ajustes_https(True, hsts_segundos=60)
        self.assertEqual(set(activos), set(self.CAMPOS))
        self.assertTrue(activos["SECURE_SSL_REDIRECT"] and activos["SESSION_COOKIE_SECURE"]
                        and activos["CSRF_COOKIE_SECURE"])
        self.assertEqual(activos["SECURE_HSTS_SECONDS"], 60)

    def _settings_con(self, **variables):
        """Los ajustes tal como quedan al arrancar Django con backend/.env y
        estas variables (en otro proceso: settings se lee una sola vez)."""
        import json
        import os
        import subprocess
        import sys

        from django.conf import settings

        entorno = {k: v for k, v in os.environ.items() if k not in ("DEBUG", "DJANGO_HTTPS", "DJANGO_HSTS_SECONDS")}
        entorno.update(variables)
        codigo = ("import json; from django.conf import settings as s; print(json.dumps({c: getattr(s, c, None) "
                  f"for c in {self.CAMPOS!r} + ('DEBUG',)}}))")
        salida = subprocess.run([sys.executable, "manage.py", "shell", "-c", codigo], cwd=settings.BASE_DIR,
                                env=entorno, capture_output=True, text=True, timeout=120, check=True)
        return json.loads(salida.stdout.strip().splitlines()[-1])

    def test_sin_django_https_no_cambia_nada_sea_cual_sea_debug(self):
        for debug in ("True", "False"):
            with self.subTest(debug=debug):
                ajustes = self._settings_con(DEBUG=debug)
                self.assertEqual(ajustes["DEBUG"], debug == "True")
                self.assertEqual(
                    {c: ajustes[c] for c in self.CAMPOS},
                    {"SECURE_SSL_REDIRECT": False, "SECURE_HSTS_SECONDS": 0, "SESSION_COOKIE_SECURE": False,
                     "CSRF_COOKIE_SECURE": False, "SECURE_PROXY_SSL_HEADER": None},
                )

    def test_con_django_https_se_activan(self):
        ajustes = self._settings_con(DEBUG="False", DJANGO_HTTPS="1", DJANGO_HSTS_SECONDS="120")
        self.assertTrue(ajustes["SECURE_SSL_REDIRECT"] and ajustes["SESSION_COOKIE_SECURE"]
                        and ajustes["CSRF_COOKIE_SECURE"])
        self.assertEqual(ajustes["SECURE_HSTS_SECONDS"], 120)
        self.assertEqual(ajustes["SECURE_PROXY_SSL_HEADER"], ["HTTP_X_FORWARDED_PROTO", "https"])
