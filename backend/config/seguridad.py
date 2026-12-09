"""Revisión de la SECRET_KEY al arrancar (la usa settings.py)."""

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
