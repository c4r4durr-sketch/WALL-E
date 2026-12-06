"""
python manage.py exportar_datos [archivo.zip]

Respaldo completo del sistema en un .zip: todos los datos (usuarios,
sucursales, catálogo, proveedores, movimientos, transferencias,
promociones, historial de costos y auditoría) y las fotos de los
productos. Se restaura con importar_datos. Sin archivo, se guarda en
backend/respaldos/walle-datos-<fecha>.zip (carpeta fuera de git).
"""

from pathlib import Path

from django.core.management.base import BaseCommand

from ._respaldo import exportar, nombre_por_defecto


class Command(BaseCommand):
    help = "Exporta todos los datos y las fotos de productos a un .zip (se restaura con importar_datos)."

    def add_arguments(self, parser):
        parser.add_argument("archivo", nargs="?", help="Ruta del .zip (por defecto, backend/respaldos/).")

    def handle(self, *args, **opciones):
        destino = Path(opciones["archivo"]) if opciones["archivo"] else nombre_por_defecto()
        if destino.suffix.lower() != ".zip":
            destino = destino.with_suffix(".zip")
        manifiesto = exportar(destino)
        filas = sum(manifiesto["filas"].values())
        self.stdout.write(self.style.SUCCESS(f"Respaldo creado: {destino.resolve()}"))
        self.stdout.write(f"  {filas} filas de {len(manifiesto['filas'])} tablas y {manifiesto['fotos']} fotos.")
        for modelo, cantidad in manifiesto["filas"].items():
            if cantidad:
                self.stdout.write(f"  {modelo}: {cantidad}")
