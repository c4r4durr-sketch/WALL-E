"""Implementación concreta (ORM) del repositorio de movimientos.

Único lugar de movimientos que traduce entre el modelo ORM y la entidad de
dominio. Guarda con .save() para que se disparen los signals de auditoría
(HU13)."""

from collections import defaultdict
from typing import Optional

from django.db.models import Max, Min, Q, Sum
from django.utils import timezone

from apps.catalogo.infrastructure.models import Herramienta as HerramientaModel

from ..domain.entities import Movimiento, ResumenInventario
from ..domain.repositories import MovimientoRepository
from ..domain.value_objects import TipoMovimiento, TipoUnidad
from .models import Movimiento as MovimientoModel


def _a_entidad(modelo: MovimientoModel) -> Movimiento:
    return Movimiento(
        id=modelo.id,
        herramienta_id=modelo.herramienta_id,
        sucursal_id=modelo.sucursal_id,
        tipo_movimiento=TipoMovimiento(modelo.tipo_movimiento),
        tipo_unidad=TipoUnidad(modelo.tipo_unidad),
        cantidad=modelo.cantidad,
        cantidad_unidades=modelo.cantidad_unidades,
        usuario_id=modelo.usuario_id,
        motivo=modelo.motivo,
        creado_en=modelo.creado_en,
        usuario_username=modelo.usuario.username,
    )


class MovimientoRepositoryDjango(MovimientoRepository):
    def obtener_por_id(self, movimiento_id: int) -> Optional[Movimiento]:
        modelo = MovimientoModel.objects.select_related("usuario").filter(pk=movimiento_id).first()
        return _a_entidad(modelo) if modelo else None

    @staticmethod
    def _filtrados(herramienta_id: Optional[int], sucursal_id: Optional[int]):
        consulta = MovimientoModel.objects.all()
        if herramienta_id is not None:
            consulta = consulta.filter(herramienta_id=herramienta_id)
        if sucursal_id is not None:
            consulta = consulta.filter(sucursal_id=sucursal_id)
        return consulta

    def listar(
        self,
        herramienta_id: Optional[int] = None,
        sucursal_id: Optional[int] = None,
        desde: int = 0,
        limite: Optional[int] = None,
    ) -> list[Movimiento]:
        consulta = self._filtrados(herramienta_id, sucursal_id).select_related("usuario").order_by("-creado_en", "-id")
        hasta = None if limite is None else desde + limite
        return [_a_entidad(m) for m in consulta[desde:hasta]]

    def contar(self, herramienta_id: Optional[int] = None, sucursal_id: Optional[int] = None) -> int:
        return self._filtrados(herramienta_id, sucursal_id).count()

    def listar_del_dia(self, sucursal_id: int, fecha) -> list[Movimiento]:
        # __date convierte creado_en (UTC en la base) a la zona actual
        # (TIME_ZONE = America/La_Paz) antes de comparar: el "día" es el de
        # La Paz, no el de UTC. Usa el índice (sucursal, fecha).
        consulta = (
            MovimientoModel.objects.select_related("usuario")
            .filter(sucursal_id=sucursal_id, creado_en__date=fecha)
            .order_by("creado_en", "id")
        )
        return [_a_entidad(m) for m in consulta]

    def unidades_por_tipo(self, herramienta_id: int, sucursal_id: int) -> dict[TipoMovimiento, int]:
        filas = (
            MovimientoModel.objects.filter(herramienta_id=herramienta_id, sucursal_id=sucursal_id)
            .values("tipo_movimiento")
            .annotate(total=Sum("cantidad_unidades"))
        )
        return {TipoMovimiento(f["tipo_movimiento"]): f["total"] for f in filas}

    def unidades_por_herramienta(self, tipos, desde) -> dict[int, int]:
        filas = (
            MovimientoModel.objects.filter(
                tipo_movimiento__in=[TipoMovimiento(t).value for t in tipos], creado_en__gte=desde
            )
            .values("herramienta_id")
            .annotate(total=Sum("cantidad_unidades"))
        )
        return {f["herramienta_id"]: f["total"] for f in filas}

    def unidades_por_herramienta_y_sucursal(self, tipos, desde) -> dict[tuple[int, int], int]:
        filas = (
            MovimientoModel.objects.filter(
                tipo_movimiento__in=[TipoMovimiento(t).value for t in tipos], creado_en__gte=desde
            )
            .values("herramienta_id", "sucursal_id")
            .annotate(total=Sum("cantidad_unidades"))
        )
        return {(f["herramienta_id"], f["sucursal_id"]): f["total"] for f in filas}

    def resumen_inventario(self) -> list[ResumenInventario]:
        # Dos consultas agregadas en total, sin importar cuántos movimientos
        # haya: totales por tipo, y fechas (primer movimiento y última venta).
        totales: dict[tuple[int, int], dict[TipoMovimiento, int]] = defaultdict(dict)
        for fila in (
            MovimientoModel.objects.values("herramienta_id", "sucursal_id", "tipo_movimiento")
            .annotate(total=Sum("cantidad_unidades"))
        ):
            clave = (fila["herramienta_id"], fila["sucursal_id"])
            totales[clave][TipoMovimiento(fila["tipo_movimiento"])] = fila["total"]

        fechas = (
            MovimientoModel.objects.values("herramienta_id", "sucursal_id")
            .annotate(
                primero=Min("creado_en"),
                ultima_salida=Max("creado_en", filter=Q(tipo_movimiento=TipoMovimiento.SALIDA.value)),
            )
        )
        return [
            ResumenInventario(
                herramienta_id=f["herramienta_id"],
                sucursal_id=f["sucursal_id"],
                unidades_por_tipo=totales[(f["herramienta_id"], f["sucursal_id"])],
                # En hora local (TIME_ZONE): el panel compara su .date() con
                # la fecha local de hoy; en UTC, una venta hecha después de
                # las 20:00 en La Paz contaría como del día siguiente.
                primer_movimiento=timezone.localtime(f["primero"]),
                ultima_salida=timezone.localtime(f["ultima_salida"]) if f["ultima_salida"] else None,
            )
            for f in fechas
        ]

    def bloquear_stock(self, herramienta_id: int) -> None:
        # SELECT ... FOR UPDATE sobre la fila de la herramienta: toda salida
        # de esa herramienta pasa por acá, así que quedan en fila una tras
        # otra. Requiere una transacción abierta (la abre la vista).
        list(HerramientaModel.objects.select_for_update().filter(pk=herramienta_id).values_list("pk"))

    def guardar(self, movimiento: Movimiento) -> Movimiento:
        if movimiento.id is not None:
            raise ValueError("Los movimientos son inmutables: solo se pueden crear.")
        modelo = MovimientoModel(
            herramienta_id=movimiento.herramienta_id,
            sucursal_id=movimiento.sucursal_id,
            usuario_id=movimiento.usuario_id,
            tipo_movimiento=movimiento.tipo_movimiento.value,
            tipo_unidad=movimiento.tipo_unidad.value,
            cantidad=movimiento.cantidad,
            cantidad_unidades=movimiento.cantidad_unidades,
            motivo=movimiento.motivo,
        )
        modelo.save()
        return self.obtener_por_id(modelo.id)
