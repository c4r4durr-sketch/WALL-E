"""
Armado de archivos Excel (.xlsx) para los reportes (HU25). Compartido por
indicadores (cierre, antigüedad, ABC, reposición, reportes) y auditoría
(historial). Es presentación: escribe lo que ya armó un caso de uso, no
calcula nada.
"""

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from io import BytesIO
from typing import Any, Iterable, Optional, Sequence

from django.http import HttpResponse
from django.utils import timezone
from django.utils.text import slugify
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter


TIPO_XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"

FORMATO_MONTO = "#,##0.00"
FORMATO_PORCENTAJE = '0.00"%"'
FORMATO_FECHA_HORA = "dd/mm/yyyy hh:mm"


@dataclass(frozen=True)
class Columna:
    titulo: str
    ancho: int = 14
    formato: Optional[str] = None


def a_celda(valor: Any) -> Any:
    # Excel no guarda zona horaria: las fechas van en hora de La Paz, como
    # en la pantalla.
    if isinstance(valor, datetime):
        return timezone.localtime(valor).replace(tzinfo=None)
    if isinstance(valor, Decimal):
        return float(valor)
    return valor


def escribir_hoja(
    hoja,
    titulo: str,
    detalle: str,
    columnas: Sequence[Columna],
    filas: Iterable[Sequence[Any]],
    total: Optional[Sequence[Any]] = None,
) -> None:
    hoja.title = titulo[:31]  # límite de Excel para el nombre de la hoja
    hoja.append([titulo])
    hoja["A1"].font = Font(size=14, bold=True)
    hoja.append([detalle])
    hoja["A2"].font = Font(color="6E6E73")
    hoja.append([])

    hoja.append([c.titulo for c in columnas])
    fila_cabecera = hoja.max_row
    for celda in hoja[fila_cabecera]:
        celda.font = Font(bold=True)
        celda.fill = PatternFill("solid", fgColor="F2F2F5")
        celda.alignment = Alignment(vertical="center")
    hoja.freeze_panes = f"A{fila_cabecera + 1}"

    for fila in filas:
        hoja.append([a_celda(v) for v in fila])
    if total is not None:
        hoja.append([a_celda(v) for v in total])
        for celda in hoja[hoja.max_row]:
            celda.font = Font(bold=True)

    for indice, columna in enumerate(columnas, start=1):
        hoja.column_dimensions[get_column_letter(indice)].width = columna.ancho
        if columna.formato:
            for (celda,) in hoja.iter_rows(min_row=fila_cabecera + 1, min_col=indice, max_col=indice):
                celda.number_format = columna.formato


def guardar(libro: Workbook) -> bytes:
    salida = BytesIO()
    libro.save(salida)
    return salida.getvalue()


def libro_de_una_hoja(
    titulo: str,
    detalle: str,
    columnas: Sequence[Columna],
    filas: Iterable[Sequence[Any]],
    total: Optional[Sequence[Any]] = None,
) -> bytes:
    libro = Workbook()
    escribir_hoja(libro.active, titulo, detalle, columnas, filas, total)
    return guardar(libro)


def respuesta_excel(contenido: bytes, nombre: str) -> HttpResponse:
    respuesta = HttpResponse(contenido, content_type=TIPO_XLSX)
    respuesta["Content-Disposition"] = f'attachment; filename="{slugify(nombre)}.xlsx"'
    return respuesta


def generado() -> str:
    return f"Generado el {timezone.localtime().strftime('%d/%m/%Y %H:%M')} (hora de La Paz)"
