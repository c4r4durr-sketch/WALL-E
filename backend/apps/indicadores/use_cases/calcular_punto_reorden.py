"""
Caso de uso: Punto de Reorden (ROP, HU18).

Fórmula: ROP = (D / 365) * tiempo de entrega en días  (domain/formulas.py)
D es la demanda observada de los últimos 12 meses o, sin ventas, la
estimada del catálogo (HU21, misma regla que el EOQ).

Se compara con el stock TOTAL de la herramienta, sumando las sucursales
ACTIVAS (en una inactiva no se vende ni se transfiere: ese stock no cubre
la demanda, N° 34): si stock_total <= ROP, hay que pedir al proveedor. Es
la misma regla que usan el panel de inicio para sus alertas y el ROP
general de EOQ por sucursal.

Puro: recibe repositorios como interfaces; no importa Django.
"""

from collections import defaultdict
from datetime import datetime

from apps.catalogo.domain.entities import Herramienta
from apps.catalogo.domain.exceptions import HerramientaNoEncontradaError
from apps.catalogo.domain.repositories import HerramientaRepository
from apps.movimientos.domain.repositories import MovimientoRepository
from apps.movimientos.domain.stock import stock_desde_totales
from apps.usuarios.domain.repositories import SucursalRepository

from ..domain import formulas
from ..domain.entities import ResultadoROP
from .calcular_eoq import ventas_de_12_meses


def resultado_rop(herramienta: Herramienta, stock_total: int, demanda_observada: int = 0) -> ResultadoROP:
    """Cálculo puro para una herramienta ya cargada (lo reutiliza el panel)."""
    demanda, fuente = formulas.demanda_para_formulas(herramienta.demanda_anual, demanda_observada)
    entrega = herramienta.tiempo_entrega_dias
    faltantes = tuple(
        campo for campo, valor in (("demanda_anual", demanda), ("tiempo_entrega_dias", entrega))
        if valor is None
    )
    rop = formulas.calcular_rop(None if demanda is None else float(demanda), entrega)
    return ResultadoROP(
        herramienta_id=herramienta.id,
        codigo=herramienta.codigo,
        nombre=herramienta.nombre,
        demanda_anual=herramienta.demanda_anual,
        demanda_observada=demanda_observada,
        demanda_usada=demanda,
        fuente_demanda=fuente,
        demanda_diaria_promedio=None if demanda is None else round(demanda / formulas.DIAS_POR_ANIO, 4),
        lead_time_dias=entrega,
        punto_reorden=None if rop is None else round(rop, 2),
        stock_total=stock_total,
        requiere_reorden=rop is not None and stock_total <= rop,
        datos_faltantes=faltantes,
    )


def stock_en_sucursales_activas(resumen, sucursales_activas: set[int]) -> dict[int, int]:
    """herramienta_id -> stock total para el ROP general: suma solo las
    sucursales activas (N° 34). `resumen` son las filas de
    MovimientoRepository.resumen_inventario()."""
    total: dict[int, int] = defaultdict(int)
    for fila in resumen:
        if fila.sucursal_id in sucursales_activas:
            total[fila.herramienta_id] += stock_desde_totales(fila.unidades_por_tipo)
    return total


def calcular_punto_reorden(
    herramientas: HerramientaRepository,
    movimientos: MovimientoRepository,
    sucursales: SucursalRepository,
    herramienta_id: int,
    ahora: datetime,
) -> ResultadoROP:
    herramienta = herramientas.obtener_por_id(herramienta_id)
    if herramienta is None:
        raise HerramientaNoEncontradaError(herramienta_id)
    activas = {s.id for s in sucursales.listar() if s.activa}
    stock_total = stock_en_sucursales_activas(movimientos.resumen_inventario(), activas)[herramienta_id]
    return resultado_rop(herramienta, stock_total, ventas_de_12_meses(movimientos, ahora).get(herramienta_id, 0))
