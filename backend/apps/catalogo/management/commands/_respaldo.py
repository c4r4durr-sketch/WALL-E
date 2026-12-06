"""
Lógica compartida por exportar_datos e importar_datos (no es un comando:
el guion bajo hace que Django no lo liste).

Formato del .zip:
  datos.json        dumpdata de las apps propias y los grupos de Django
  manifiesto.json   fecha, migraciones aplicadas y cantidad de filas
  media/productos/  las fotos de las herramientas

Es independiente del motor y de la versión de la base: los datos van en
JSON (no en un volcado de PostgreSQL), así se puede exportar en
PostgreSQL 18 e importar en 16. Lo único que tiene que coincidir son las
migraciones (el esquema), y eso se revisa antes de borrar nada.
"""

import io
import json
import zipfile
from datetime import datetime
from pathlib import Path, PurePosixPath

from django.apps import apps
from django.conf import settings
from django.core.management import call_command
from django.core.management.color import no_style
from django.db import connection
from django.db.migrations.recorder import MigrationRecorder
from django.utils import timezone

# Lo que se exporta. Quedan fuera, a propósito: contenttypes y permisos (los
# recrea migrate y se referencian por nombre natural), sesiones, la lista
# negra de tokens (son sesiones abiertas) y el log del admin de Django.
ETIQUETAS = ["auth.group", "usuarios", "catalogo", "proveedores", "movimientos", "transferencias", "auditoria"]
APPS_CON_MIGRACIONES = ["usuarios", "catalogo", "proveedores", "movimientos", "transferencias", "auditoria"]
CARPETA_FOTOS = "productos"
DATOS = "datos.json"
MANIFIESTO = "manifiesto.json"
FORMATO = 1


class RespaldoInvalido(Exception):
    pass


def migraciones_aplicadas() -> dict[str, list[str]]:
    aplicadas = MigrationRecorder(connection).applied_migrations()
    return {app: sorted(nombre for a, nombre in aplicadas if a == app) for app in APPS_CON_MIGRACIONES}


def _modelos():
    modelos = [apps.get_model("auth", "Group")]
    for etiqueta in ETIQUETAS[1:]:
        modelos.extend(apps.get_app_config(etiqueta).get_models())
    return modelos


def conteo_actual() -> dict[str, int]:
    return {m._meta.label: m._default_manager.count() for m in _modelos()}


def nombre_por_defecto(prefijo: str = "walle-datos") -> Path:
    return settings.BASE_DIR / "respaldos" / f"{prefijo}-{timezone.localtime():%Y%m%d-%H%M%S}.zip"


def exportar(destino: Path) -> dict:
    """Escribe el .zip y devuelve el manifiesto."""
    salida = io.StringIO()
    # natural_foreign: grupos y permisos van por nombre (app, código), no por
    # id, porque los ids de contenttypes cambian de una base a otra.
    call_command("dumpdata", *ETIQUETAS, natural_foreign=True, format="json", stdout=salida)
    fotos = settings.MEDIA_ROOT and Path(settings.MEDIA_ROOT) / CARPETA_FOTOS
    archivos = sorted(p for p in fotos.rglob("*") if p.is_file()) if fotos and fotos.exists() else []
    manifiesto = {
        "formato": FORMATO,
        "generado": timezone.localtime().isoformat(timespec="seconds"),
        "motor": connection.vendor,
        "version_motor": _version_motor(),
        "migraciones": migraciones_aplicadas(),
        "filas": conteo_actual(),
        "fotos": len(archivos),
    }
    destino.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(destino, "w", zipfile.ZIP_DEFLATED) as zipf:
        zipf.writestr(DATOS, salida.getvalue())
        zipf.writestr(MANIFIESTO, json.dumps(manifiesto, ensure_ascii=False, indent=2))
        for archivo in archivos:
            relativo = archivo.relative_to(Path(settings.MEDIA_ROOT)).as_posix()
            zipf.write(archivo, f"media/{relativo}")
    return manifiesto


def _version_motor() -> str:
    try:
        with connection.cursor() as cursor:
            cursor.execute("SHOW server_version" if connection.vendor == "postgresql" else "SELECT 1")
            return str(cursor.fetchone()[0])
    except Exception:  # noqa: BLE001 (solo informativo)
        return "desconocida"


def leer_manifiesto(origen: Path) -> dict:
    if not origen.is_file():
        raise RespaldoInvalido(f"No existe el archivo {origen}.")
    try:
        with zipfile.ZipFile(origen) as zipf:
            nombres = set(zipf.namelist())
            if DATOS not in nombres or MANIFIESTO not in nombres:
                raise RespaldoInvalido("El .zip no es un respaldo de exportar_datos (le falta datos.json o manifiesto.json).")
            return json.loads(zipf.read(MANIFIESTO).decode("utf8"))
    except zipfile.BadZipFile:
        raise RespaldoInvalido("El archivo no es un .zip válido.")


def diferencias_de_esquema(manifiesto: dict) -> list[str]:
    """Migraciones que no coinciden entre el respaldo y esta base."""
    actuales = migraciones_aplicadas()
    diferencias = []
    for app in APPS_CON_MIGRACIONES:
        en_respaldo = set(manifiesto.get("migraciones", {}).get(app, []))
        aca = set(actuales.get(app, []))
        if faltan := sorted(en_respaldo - aca):
            diferencias.append(f"{app}: esta base no tiene {', '.join(faltan)} (corre migrate)")
        if sobran := sorted(aca - en_respaldo):
            diferencias.append(f"{app}: el respaldo es anterior a {', '.join(sobran)}")
    return diferencias


def _rutas_de_fotos(zipf: zipfile.ZipFile):
    """Solo media/productos/..., y sin rutas que se salgan de la carpeta
    (un .zip armado a mano podría traer "../" o rutas absolutas)."""
    for nombre in zipf.namelist():
        ruta = PurePosixPath(nombre)
        if nombre.endswith("/") or ruta.is_absolute() or ".." in ruta.parts:
            continue
        if ruta.parts[:2] == ("media", CARPETA_FOTOS) and len(ruta.parts) > 2:
            yield nombre, Path(*ruta.parts[1:])


def importar(origen: Path) -> dict[str, int]:
    """Borra todo, carga el respaldo, copia las fotos y reinicia las
    secuencias. La base va en una sola transacción: si loaddata falla, no
    se borra nada. Devuelve las filas cargadas por modelo."""
    from django.db import transaction

    with zipfile.ZipFile(origen) as zipf:
        datos = zipf.read(DATOS)
        with transaction.atomic():
            call_command("flush", interactive=False, verbosity=0)
            _cargar(datos)
            _reiniciar_secuencias()
        media = Path(settings.MEDIA_ROOT)
        for nombre, relativo in _rutas_de_fotos(zipf):
            destino = media / relativo
            destino.parent.mkdir(parents=True, exist_ok=True)
            destino.write_bytes(zipf.read(nombre))
    return conteo_actual()


def _cargar(datos: bytes) -> None:
    # loaddata necesita un archivo con extensión: se usa uno temporal.
    import tempfile

    with tempfile.TemporaryDirectory() as carpeta:
        archivo = Path(carpeta) / DATOS
        archivo.write_bytes(datos)
        call_command("loaddata", str(archivo), verbosity=0)


def _reiniciar_secuencias() -> None:
    """Después de loaddata (que trae los ids), la próxima fila nueva debe
    seguir al id más alto, no empezar en 1."""
    sentencias = connection.ops.sequence_reset_sql(no_style(), _modelos())
    if sentencias:
        with connection.cursor() as cursor:
            for sql in sentencias:
                cursor.execute(sql)


def fecha_legible(iso: str) -> str:
    try:
        return datetime.fromisoformat(iso).strftime("%d/%m/%Y %H:%M")
    except (TypeError, ValueError):
        return str(iso)
