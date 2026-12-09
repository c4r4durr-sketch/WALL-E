"""
Caso de uso: clasificación ABC por rotación (y por valor, al lado).

Se ordenan las herramientas por unidades vendidas en los últimos 12 meses
(salidas reales: ajustes y transferencias no son ventas), de mayor a menor,
y se acumula su participación en el total:
  A: las que entran antes de llegar al 80 % acumulado
  B: las que entran antes de llegar al 95 %
  C: el resto, y siempre las que no vendieron nada

Se clasifica por el acumulado ANTERIOR a cada herramienta: así la más
vendida es siempre A aunque ella sola supere el 80 %.

La clase principal es por unidades (rotación): no depende de que el
costo unitario esté cargado (HU7 lo hizo opcional). Al lado se calcula la
clase por valor vendido (unidades × costo unitario actual) con la misma
regla que el ABC de Reportes (domain/estadisticas.py::clasificar_por_valor),
para que las dos pantallas se puedan comparar: un producto barato que se
vende mucho puede ser A por unidades y C por valor. Las que vendieron sin
costo cargado quedan sin clase por valor.

Depende de MovimientoRepository y HerramientaRepository (imports
domain -> domain entre bounded contexts, sin Django).
"""

from datetime import datetime, timedelta

from apps.catalogo.domain.entities import Herramienta
from apps.catalogo.domain.repositories import HerramientaRepository
from apps.movimientos.domain.repositories import MovimientoRepository
from apps.movimientos.domain.stock import TIPOS_QUE_CUENTAN_COMO_DEMANDA

from ..domain.entities import PERIODO_DEMANDA_DIAS, UMBRAL_A, UMBRAL_B, ClasificacionABC
from ..domain.estadisticas import VentaHerramienta, clasificar_por_valor


def clasificar(herramientas: list[Herramienta], vendidas: dict[int, int]) -> list[ClasificacionABC]:
    """Regla ABC pura: recibe el catálogo y las unidades vendidas por
    herramienta; devuelve la clasificación de mayor a menor rotación."""
    total = sum(vendidas.get(h.id, 0) for h in herramientas)
    valores = {
        h.id: vendidas.get(h.id, 0) * h.costo_unitario
        for h in herramientas if h.costo_unitario is not None
    }
    _, pareto, _ = clasificar_por_valor(
        [VentaHerramienta(h.id, h.codigo, h.nombre, vendidas.get(h.id, 0), valores.get(h.id))
         for h in herramientas if vendidas.get(h.id, 0)],
        sin_ventas=0,
    )
    clase_por_valor = {p.herramienta_id: p.clase for p in pareto}
    ordenadas = sorted(herramientas, key=lambda h: (-vendidas.get(h.id, 0), h.codigo))

    resultado = []
    acumulado = 0.0
    for herramienta in ordenadas:
        unidades = vendidas.get(herramienta.id, 0)
        porcentaje = unidades * 100 / total if total else 0.0
        if unidades == 0:
            clase = "C"
        elif acumulado < UMBRAL_A:
            clase = "A"
        elif acumulado < UMBRAL_B:
            clase = "B"
        else:
            clase = "C"
        acumulado += porcentaje
        resultado.append(ClasificacionABC(
            herramienta_id=herramienta.id,
            codigo=herramienta.codigo,
            nombre=herramienta.nombre,
            unidades_vendidas=unidades,
            porcentaje=round(porcentaje, 2),
            porcentaje_acumulado=round(acumulado, 2),
            clase=clase,
            valor_vendido=valores.get(herramienta.id),
            # Sin ventas: C con valor 0. Vendió sin costo: no se puede valorar.
            clase_por_valor=clase_por_valor.get(herramienta.id, "C" if unidades == 0 else None),
        ))
    return resultado


def clasificar_abc(
    herramientas: HerramientaRepository,
    movimientos: MovimientoRepository,
    ahora: datetime,
) -> list[ClasificacionABC]:
    vendidas = movimientos.unidades_por_herramienta(
        TIPOS_QUE_CUENTAN_COMO_DEMANDA, desde=ahora - timedelta(days=PERIODO_DEMANDA_DIAS)
    )
    return clasificar(herramientas.listar(), vendidas)
