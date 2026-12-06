"""
Exportación de reportes a Excel (HU25). Es presentación, igual que los
serializers: recibe el DTO que ya armó el caso de uso (con sus permisos y
reglas aplicados) y lo escribe como .xlsx. No calcula nada nuevo, así el
Excel siempre muestra lo mismo que la pantalla.
"""

from datetime import date
from typing import Optional, Sequence

from openpyxl import Workbook

from apps.comun.excel import (  # noqa: F401  (TIPO_XLSX y respuesta_excel los usan las vistas)
    FORMATO_FECHA_HORA,
    FORMATO_MONTO,
    FORMATO_PORCENTAJE,
    TIPO_XLSX,
    Columna,
    escribir_hoja,
    generado,
    guardar,
    libro_de_una_hoja,
    respuesta_excel,
)

from ..domain.entities import ClasificacionABC, CierreDiario, PanelAuditoria, ProductosParaPedir, ReporteAntiguedad
from ..domain.estadisticas import (
    AntiguedadPorTramo,
    EstadisticaABC,
    EstadisticaTransferencias,
    MovimientosPorMes,
    ResumenEstadistico,
    StockPorSucursal,
    TopHerramientas,
)

# Mismos textos que la pantalla (frontend/src/features/movimientos/formato.ts).
NOMBRE_TIPO = {
    "ENTRADA": "Entrada",
    "SALIDA": "Salida",
    "AJUSTE_POSITIVO": "Ajuste +",
    "AJUSTE_NEGATIVO": "Ajuste −",
    "TRANSFERENCIA_SALIDA": "Transferencia enviada",
    "TRANSFERENCIA_ENTRADA": "Transferencia recibida",
}

def excel_cierre_diario(cierre: CierreDiario) -> tuple[bytes, str]:
    columnas = [
        Columna("Hora", 18, FORMATO_FECHA_HORA), Columna("Tipo", 22), Columna("Código", 14),
        Columna("Herramienta", 36), Columna("Cantidad", 10), Columna("Unidad", 10),
        Columna("Unidades", 10), Columna("Usuario", 16), Columna("Motivo", 36),
    ]
    filas = [
        (l.fecha_hora, NOMBRE_TIPO.get(l.tipo_movimiento, l.tipo_movimiento), l.codigo, l.nombre, l.cantidad,
         "Caja" if l.tipo_unidad == "CAJA" else "Unidad", l.cantidad_unidades, l.usuario, l.motivo)
        for l in cierre.lineas
    ]
    total = ("Total de salidas del día", "", "", "", "", "", cierre.total_salidas_unidades, "", "")
    detalle = f"{cierre.sucursal_nombre} · {cierre.fecha:%d/%m/%Y} · {generado()}"
    nombre = f"cierre-diario-{cierre.sucursal_nombre}-{cierre.fecha.isoformat()}"
    return libro_de_una_hoja("Cierre diario", detalle, columnas, filas, total), nombre


def excel_antiguedad(reporte: ReporteAntiguedad, sucursal_nombre: Optional[str]) -> tuple[bytes, str]:
    columnas = [
        Columna("Código", 14), Columna("Herramienta", 36), Columna("Sucursal", 16), Columna("Stock", 10),
        Columna("Última venta", 18, FORMATO_FECHA_HORA), Columna("Días sin venta", 14), Columna("Tramo", 16),
        Columna("Estancada", 11), Columna("Costo unitario", 14, FORMATO_MONTO),
        Columna("Valor inmovilizado", 18, FORMATO_MONTO),
    ]
    filas = [
        (l.codigo, l.nombre, l.sucursal_nombre, l.stock, l.ultima_venta or "Nunca vendida", l.dias_sin_venta,
         l.tramo, "Sí" if l.estancada else "No", l.costo_unitario, l.valor_inmovilizado)
        for l in reporte.lineas
    ]
    total = ("Total", "", "", reporte.total_unidades, "", "", "", reporte.total_estancadas, "",
             reporte.valor_inmovilizado_estancado)
    alcance = sucursal_nombre or "Todas las sucursales"
    filtro = f" · desde {reporte.dias_minimos} días sin venta" if reporte.dias_minimos else ""
    detalle = (f"{alcance}{filtro} · estancada = más de {reporte.dias_para_estancamiento} días; el total de "
               f"valor es solo de las estancadas · {generado()}")
    nombre = f"antiguedad-{alcance}-{reporte.fecha.isoformat()}"
    return libro_de_una_hoja("Antigüedad del stock", detalle, columnas, filas, total), nombre


def excel_abc(clasificacion: Sequence[ClasificacionABC], hoy: date) -> tuple[bytes, str]:
    columnas = [
        Columna("Clase", 8), Columna("Código", 14), Columna("Herramienta", 36),
        Columna("Unidades vendidas", 18), Columna("% del total", 12, FORMATO_PORCENTAJE),
        Columna("% acumulado", 12, FORMATO_PORCENTAJE),
        Columna("Valor vendido (Bs)", 18, FORMATO_MONTO), Columna("Clase por valor", 16),
    ]
    filas = [
        (c.clase, c.codigo, c.nombre, c.unidades_vendidas, c.porcentaje, c.porcentaje_acumulado,
         c.valor_vendido, c.clase_por_valor or "Sin costo")
        for c in clasificacion
    ]
    valores = [c.valor_vendido for c in clasificacion if c.valor_vendido is not None]
    total = ("Total", "", "", sum(c.unidades_vendidas for c in clasificacion), "", "",
             sum(valores) if valores else None, "")
    detalle = (f"Clase por unidades vendidas en los últimos 12 meses; al lado, por valor (unidades × costo "
               f"actual, como en Reportes) · A < 80 %, B < 95 % · {generado()}")
    return libro_de_una_hoja("Clasificación ABC", detalle, columnas, filas, total), f"clasificacion-abc-{hoy.isoformat()}"


def _cajas(pedido: Optional[float], unidades_por_caja: int) -> Optional[int]:
    """Pedido sugerido (unidades, ya en cajas cerradas) expresado en cajas,
    como en la pantalla (dashboard/formato.ts::pedidoEnCajas)."""
    if pedido is None:
        return None
    return round(round(pedido) / unidades_por_caja) if unidades_por_caja > 1 else round(pedido)


def _unidades(pedido: Optional[float]) -> Optional[int]:
    return None if pedido is None else round(pedido)


FALTAN_COSTOS = "Faltan costos en el catálogo"


def excel_reposicion(panel: PanelAuditoria, hoy: date) -> tuple[bytes, str]:
    """Pantalla «Reposición EOQ»: las alertas de reorden del panel (stock
    total de todas las sucursales)."""
    columnas = [
        Columna("Código", 14), Columna("Herramienta", 36), Columna("Stock total", 12),
        Columna("Punto de reorden", 16, "0.00"), Columna("Unidades por caja", 16),
        Columna("Pedido sugerido (cajas)", 22), Columna("Pedido sugerido (unidades)", 24),
    ]
    filas = [
        (a.codigo, a.nombre, a.stock_total, a.punto_reorden, a.unidades_por_caja,
         _cajas(a.pedido_sugerido, a.unidades_por_caja) if a.pedido_sugerido is not None else FALTAN_COSTOS,
         _unidades(a.pedido_sugerido))
        for a in panel.alertas
    ]
    sin_datos = (f" · {panel.herramientas_sin_datos_rop} sin demanda o tiempo de entrega (no se calcula su ROP)"
                 if panel.herramientas_sin_datos_rop else "")
    detalle = f"Stock total de todas las sucursales en o bajo su punto de reorden{sin_datos} · {generado()}"
    return libro_de_una_hoja("Reposición EOQ", detalle, columnas, filas), f"reposicion-eoq-{hoy.isoformat()}"


def excel_productos_para_pedir(
    reporte: ProductosParaPedir, sucursal_nombre: Optional[str], hoy: date
) -> tuple[bytes, str]:
    columnas = [
        Columna("Código", 14), Columna("Herramienta", 36), Columna("Sucursal", 16), Columna("Stock", 10),
        Columna("Punto de reorden", 16, "0.00"), Columna("Vendido en 12 meses", 18),
        Columna("Demanda usada", 15), Columna("Fuente de la demanda", 20), Columna("Unidades por caja", 16),
        Columna("Pedido sugerido (cajas)", 22), Columna("Pedido sugerido (unidades)", 24),
    ]
    filas = [
        (l.codigo, l.nombre, l.sucursal_nombre, l.stock, l.punto_reorden, l.demanda_observada, l.demanda_usada,
         "Observada" if l.fuente_demanda == "OBSERVADA" else "Estimada (sin ventas)", l.unidades_por_caja,
         _cajas(l.eoq_ajustado_cajas, l.unidades_por_caja) if l.eoq_ajustado_cajas is not None else FALTAN_COSTOS,
         _unidades(l.eoq_ajustado_cajas))
        for l in reporte.lineas
    ]
    alcance = sucursal_nombre or "Todas las sucursales"
    detalle = (f"{alcance} · {reporte.total_lineas} líneas de {reporte.total_herramientas} herramientas · "
               f"stock de la sucursal en o bajo su punto de reorden · {generado()}")
    return (libro_de_una_hoja("Productos para pedir", detalle, columnas, filas),
            f"productos-para-pedir-{alcance}-{hoy.isoformat()}")


# --- Reportes estadísticos (/reportes): un libro, una hoja por gráfico ---

NOMBRE_ESTADO = {"PENDIENTE": "Pendiente", "COMPLETADA": "Completada", "RECHAZADA": "Rechazada"}


def _mes(mes: date) -> str:
    return f"{mes:%m/%Y}"


def excel_estadisticas(datos: dict, sucursal_nombre: Optional[str]) -> tuple[bytes, str]:
    """`datos`: los DTOs de use_cases/estadisticas.py del mismo periodo,
    con las claves resumen, movimientos, top, stock, abc, antiguedad y
    transferencias. Cada hoja es la tabla de un gráfico de la pantalla."""
    resumen: ResumenEstadistico = datos["resumen"]
    movimientos: MovimientosPorMes = datos["movimientos"]
    top: TopHerramientas = datos["top"]
    stock: StockPorSucursal = datos["stock"]
    abc: EstadisticaABC = datos["abc"]
    antiguedad: AntiguedadPorTramo = datos["antiguedad"]
    transferencias: EstadisticaTransferencias = datos["transferencias"]

    periodo = resumen.periodo
    alcance = sucursal_nombre or "Todas las sucursales"
    rango = f"{periodo.desde:%d/%m/%Y} al {periodo.hasta:%d/%m/%Y}"
    detalle = f"{alcance} · {rango} · {generado()}"
    al_cierre = f"{alcance} · al cierre del {periodo.hasta:%d/%m/%Y} · {generado()}"

    libro = Workbook()
    hojas = [
        ("Resumen", detalle, [Columna("Indicador", 34), Columna("Valor", 18)], [
            ("Movimientos del periodo", resumen.total_movimientos),
            ("Unidades vendidas", resumen.unidades_vendidas),
            ("Valor del inventario (Bs)", resumen.valor_inventario),
            ("Herramientas en alerta de reorden (hoy)", resumen.alertas_reorden),
            ("Herramientas estancadas", resumen.herramientas_estancadas),
        ], None),
        ("Movimientos por mes", detalle, [
            Columna("Mes", 10), Columna("Entradas", 12), Columna("Salidas", 12),
            Columna("Ajustes +", 12), Columna("Ajustes −", 12),
        ], [
            (_mes(m.mes), m.entradas, m.salidas, m.ajustes_positivos, m.ajustes_negativos)
            for m in movimientos.meses
        ], None),
        ("Top 10 vendidas", detalle, [
            Columna("Código", 14), Columna("Herramienta", 36), Columna("Unidades", 12),
            Columna("Monto (Bs)", 16, FORMATO_MONTO),
        ], [(h.codigo, h.nombre, h.unidades, h.monto) for h in top.herramientas], None),
        ("Stock por sucursal", al_cierre, [
            Columna("Sucursal", 20), Columna("Unidades", 12), Columna("Valor (Bs)", 16, FORMATO_MONTO),
            Columna("Unidades sin costo", 18),
        ], [(s.nombre, s.unidades, s.valor, s.unidades_sin_costo) for s in stock.sucursales],
            ("Total", stock.total_unidades, stock.total_valor, "") if stock.sucursales else None),
        ("Clasificación ABC", f"Por valor vendido · A < 80 %, B < 95 % · {detalle}", [
            Columna("Clase", 8), Columna("Código", 14), Columna("Herramienta", 36),
            Columna("Valor vendido (Bs)", 18, FORMATO_MONTO), Columna("% del valor", 12, FORMATO_PORCENTAJE),
            Columna("% acumulado", 12, FORMATO_PORCENTAJE),
        ], [
            (p.clase, p.codigo, p.nombre, p.valor, p.porcentaje, p.porcentaje_acumulado) for p in abc.pareto
        ], ("Total", "", "", abc.valor_total, "", "") if abc.pareto else None),
        ("Antigüedad del stock", al_cierre, [
            Columna("Tramo", 16), Columna("Herramientas", 14), Columna("Unidades", 12),
            Columna("Valor inmovilizado (Bs)", 22, FORMATO_MONTO),
        ], [(t.tramo, t.herramientas, t.unidades, t.valor) for t in antiguedad.tramos],
            ("Total", "", "", antiguedad.valor_total) if antiguedad.tramos else None),
        ("Transferencias", detalle, [
            Columna("Mes", 10), Columna("Pendientes", 12), Columna("Completadas", 12), Columna("Rechazadas", 12),
        ], [(_mes(m.mes), m.pendientes, m.completadas, m.rechazadas) for m in transferencias.por_mes],
            ("Total", *(e.cantidad for e in transferencias.por_estado)) if transferencias.por_estado else None),
    ]
    for indice, (titulo, texto, columnas, filas, total) in enumerate(hojas):
        hoja = libro.active if indice == 0 else libro.create_sheet()
        escribir_hoja(hoja, titulo, texto, columnas, filas, total)
    return guardar(libro), f"reportes-{alcance}-{periodo.desde.isoformat()}-{periodo.hasta.isoformat()}"
