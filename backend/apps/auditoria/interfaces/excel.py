"""
Historial de modificaciones en Excel (HU25). Presentación: escribe lo que
devolvió el caso de uso exportar_historial (mismos filtros y permisos que la
pantalla). Una fila por cambio; en una edición, solo los campos que
cambiaron, con su valor antes y después.
"""

import json
from typing import Any, Optional

from apps.comun.excel import FORMATO_FECHA_HORA, Columna, generado, libro_de_una_hoja

from ..domain.entities import FiltroHistorial, PaginaHistorial, RegistroHistorial
from ..domain.value_objects import AccionAuditoria
from ..use_cases.consultar_historial import ETIQUETA_ACCION

# Excel corta una celda en 32.767 caracteres; un valor largo (una foto en
# base64, un texto enorme) se acorta antes.
LARGO_MAXIMO_VALOR = 300


def _valor(valor: Any) -> str:
    if valor is None:
        return "—"
    texto = valor if isinstance(valor, str) else json.dumps(valor, ensure_ascii=False)
    return texto if len(texto) <= LARGO_MAXIMO_VALOR else texto[:LARGO_MAXIMO_VALOR] + "…"


def _datos(datos: Optional[dict], campos) -> str:
    if not datos:
        return ""
    return "\n".join(f"{c}: {_valor(datos.get(c))}" for c in campos)


def _fila(r: RegistroHistorial):
    if r.accion == AccionAuditoria.UPDATE:
        campos = r.campos_cambiados
    else:
        campos = sorted((r.datos_nuevos or r.datos_anteriores or {}).keys())
    return (
        r.fecha, r.usuario_username or "Sistema", ETIQUETA_ACCION[r.accion], r.tabla_nombre, r.registro_id,
        ", ".join(r.campos_cambiados),
        _datos(r.datos_anteriores, campos) if r.accion != AccionAuditoria.INSERT else "",
        _datos(r.datos_nuevos, campos) if r.accion != AccionAuditoria.DELETE else "",
    )


def _filtros(filtro: FiltroHistorial, tabla_nombre: Optional[str], usuario: Optional[str]) -> str:
    partes = []
    if filtro.desde or filtro.hasta:
        desde = f"{filtro.desde:%d/%m/%Y}" if filtro.desde else "el inicio"
        hasta = f"{filtro.hasta:%d/%m/%Y}" if filtro.hasta else "hoy"
        partes.append(f"del {desde} a {hasta}")
    if filtro.tabla:
        partes.append(f"tabla {tabla_nombre or filtro.tabla}")
    if filtro.usuario_id:
        partes.append(f"usuario {usuario or filtro.usuario_id}")
    if filtro.accion:
        partes.append(ETIQUETA_ACCION[filtro.accion].lower())
    if filtro.origen:
        partes.append(f"origen {filtro.origen.value.lower()}")
    return ", ".join(partes) if partes else "sin filtros"


def excel_historial(
    pagina: PaginaHistorial,
    filtro: FiltroHistorial,
    hoy,
    tabla_nombre: Optional[str] = None,
    usuario: Optional[str] = None,
) -> tuple[bytes, str]:
    columnas = [
        Columna("Fecha", 18, FORMATO_FECHA_HORA), Columna("Usuario", 16), Columna("Acción", 10),
        Columna("Tabla", 22), Columna("Registro", 10), Columna("Campos cambiados", 28),
        Columna("Antes", 48), Columna("Después", 48),
    ]
    filas = [_fila(r) for r in pagina.resultados]
    exportados = len(filas)
    cantidad = (f"{exportados} cambios" if exportados == pagina.total
                else f"los {exportados} más recientes de {pagina.total} (afina los filtros para ver el resto)")
    filtros = _filtros(filtro, tabla_nombre, usuario)
    detalle = f"{filtros[:1].upper()}{filtros[1:]} · {cantidad} · {generado()}"
    return libro_de_una_hoja("Historial de modificaciones", detalle, columnas, filas), f"historial-{hoy.isoformat()}"
