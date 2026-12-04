"""
Límite de intentos fallidos de inicio de sesión (contra fuerza bruta).

Regla: con MAXIMO_INTENTOS_FALLIDOS intentos fallidos seguidos para un
mismo nombre de usuario desde una misma IP, el login queda bloqueado
BLOQUEO_SEGUNDOS desde el último fallo (responde 429 aunque la contraseña
sea correcta). Un
login correcto reinicia el contador. Solo cuentan los fallidos: entrar y
salir varias veces no bloquea a nadie.

Es infraestructura (usa la caché de Django), no regla del dominio. Con la
caché por defecto (memoria del proceso) el contador vive mientras corre el
servidor; con varios procesos habría que usar una caché compartida.
"""

from django.core.cache import cache

MAXIMO_INTENTOS_FALLIDOS = 5
BLOQUEO_SEGUNDOS = 5 * 60


def _clave(username: str, ip: str) -> str:
    return f"login-fallido:{ip}:{(username or '').strip().lower()}"


def ip_de(request) -> str:
    return request.META.get("REMOTE_ADDR", "") or "desconocida"


def esta_bloqueado(username: str, ip: str) -> bool:
    return cache.get(_clave(username, ip), 0) >= MAXIMO_INTENTOS_FALLIDOS


def registrar_fallo(username: str, ip: str) -> None:
    # Cada fallo renueva el plazo: la racha se olvida tras BLOQUEO_SEGUNDOS
    # sin fallos, y el bloqueo dura ese tiempo desde el último intento.
    clave = _clave(username, ip)
    cache.set(clave, cache.get(clave, 0) + 1, BLOQUEO_SEGUNDOS)


def reiniciar(username: str, ip: str) -> None:
    cache.delete(_clave(username, ip))
