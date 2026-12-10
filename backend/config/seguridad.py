"""Revisión de la SECRET_KEY al arrancar y ajustes de HTTPS para un
despliegue (los usa settings.py)."""

from django.core.exceptions import ImproperlyConfigured

# Texto de ejemplo de .env.example: nunca es una clave válida.
CLAVE_DE_EJEMPLO = "cambia-esto"


def validar_secret_key(valor: str) -> str:
    """Devuelve la clave si sirve; si está vacía o es la de ejemplo, el
    backend no arranca (con la clave publicada en el repositorio cualquiera
    podría firmar tokens de acceso)."""
    if not valor or valor.strip() == CLAVE_DE_EJEMPLO:
        raise ImproperlyConfigured(
            "DJANGO_SECRET_KEY no está configurada: en backend/.env reemplaza "
            f'"{CLAVE_DE_EJEMPLO}" por una clave propia. Para generarla: '
            'python -c "from django.core.management.utils import get_random_secret_key as k; print(k())"'
        )
    return valor


# Despliegue con HTTPS (N° 38): fuera del alcance del proyecto, que se
# entrega y se demuestra en http://localhost. Estos ajustes NO dependen de
# DEBUG: se activan solo con DJANGO_HTTPS=1 en backend/.env, que no viene
# puesta. Así, con DEBUG en True o en False, el sistema sigue funcionando
# igual por http; activarlos sin HTTPS haría que el navegador no guarde
# las cookies y que todo redirija a https.
HSTS_SEGUNDOS_POR_DEFECTO = 3600


def ajustes_https(activo: bool, hsts_segundos: int = HSTS_SEGUNDOS_POR_DEFECTO) -> dict:
    """Los ajustes que pide `manage.py check --deploy` para servir por
    HTTPS, o ninguno si no está activo."""
    if not activo:
        return {}
    return {
        # Todo lo que llega por http se redirige a https.
        "SECURE_SSL_REDIRECT": True,
        # Detrás de un servidor web (nginx) que atiende el HTTPS y le pasa
        # la petición a Django por http: sin esto la redirección sería un
        # bucle. Ese servidor debe pisar siempre este encabezado.
        "SECURE_PROXY_SSL_HEADER": ("HTTP_X_FORWARDED_PROTO", "https"),
        # HSTS: el navegador recuerda usar solo https. Arranca corto (1 h)
        # porque no se puede deshacer en los navegadores que ya lo vieron;
        # se sube con DJANGO_HSTS_SECONDS cuando el HTTPS ya está probado.
        "SECURE_HSTS_SECONDS": hsts_segundos,
        "SESSION_COOKIE_SECURE": True,
        "CSRF_COOKIE_SECURE": True,
    }
