"""
python manage.py importar_datos <archivo.zip> [--noinput] [--sin-respaldo]

Restaura un respaldo hecho con exportar_datos. BORRA TODOS LOS DATOS
ACTUALES de la base (flush) y los reemplaza por los del .zip; después copia
las fotos a media/ y reinicia las secuencias de los ids.

Antes de borrar:
  - revisa que el .zip sea un respaldo válido y que las migraciones del
    respaldo coincidan con las de esta base (si no, no toca nada);
  - muestra qué se va a borrar y qué se va a cargar, y pide escribir SI;
  - guarda un respaldo de los datos actuales en backend/respaldos/
    (salvo con --sin-respaldo).
La base se reemplaza en una sola transacción: si la carga falla, queda
como estaba.
"""

from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from ._respaldo import (
    RespaldoInvalido,
    conteo_actual,
    diferencias_de_esquema,
    exportar,
    fecha_legible,
    importar,
    leer_manifiesto,
    nombre_por_defecto,
)

CONFIRMACION = "SI"


class Command(BaseCommand):
    help = "Reemplaza TODOS los datos por los de un .zip de exportar_datos (pide confirmación)."

    def add_arguments(self, parser):
        parser.add_argument("archivo", help="El .zip creado con exportar_datos.")
        parser.add_argument("--noinput", "--no-input", action="store_false", dest="interactivo",
                            help="No pedir confirmación (para scripts).")
        parser.add_argument("--sin-respaldo", action="store_true",
                            help="No guardar antes un respaldo de los datos actuales.")

    def handle(self, *args, **opciones):
        origen = Path(opciones["archivo"])
        try:
            manifiesto = leer_manifiesto(origen)
        except RespaldoInvalido as error:
            raise CommandError(str(error))
        if diferencias := diferencias_de_esquema(manifiesto):
            raise CommandError(
                "El respaldo no coincide con el esquema de esta base; no se borró nada:\n  - "
                + "\n  - ".join(diferencias)
            )

        actuales = sum(conteo_actual().values())
        a_cargar = sum(manifiesto.get("filas", {}).values())
        self.stdout.write(self.style.WARNING(
            "ATENCIÓN: se van a BORRAR TODOS LOS DATOS ACTUALES de la base "
            f"({actuales} filas: cuentas, catálogo, movimientos, auditoría…) y se reemplazarán por el respaldo."
        ))
        self.stdout.write(
            f"Respaldo: {origen.name}, generado el {fecha_legible(manifiesto.get('generado'))} "
            f"({manifiesto.get('motor', '?')} {manifiesto.get('version_motor', '')}), "
            f"{a_cargar} filas y {manifiesto.get('fotos', 0)} fotos."
        )
        self.stdout.write("Las cuentas de usuario y sus contraseñas pasan a ser las del respaldo.")
        if opciones["interactivo"]:
            respuesta = input(f"Escribe {CONFIRMACION} para continuar (cualquier otra cosa cancela): ")
            if respuesta.strip().upper() != CONFIRMACION:
                self.stdout.write("Cancelado: no se modificó nada.")
                return

        if not opciones["sin_respaldo"]:
            previo = nombre_por_defecto("antes-de-importar")
            exportar(previo)
            self.stdout.write(f"Respaldo de los datos que había: {previo.resolve()}")

        try:
            filas = importar(origen)
        except Exception as error:  # noqa: BLE001 (se informa y la transacción ya se deshizo)
            raise CommandError(f"No se pudo importar; la base quedó como estaba. Detalle: {error}")
        self.stdout.write(self.style.SUCCESS(
            f"Importación terminada: {sum(filas.values())} filas cargadas y {manifiesto.get('fotos', 0)} fotos copiadas."
        ))
