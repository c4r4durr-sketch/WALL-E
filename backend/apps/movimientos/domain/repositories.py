"""Puerto de repositorio de movimientos. Ver justificación en
apps/usuarios/domain/repositories.py.

No hay métodos de actualizar ni eliminar A PROPÓSITO: un movimiento
registrado es inmutable (HU13, auditable). Un error se corrige con un
movimiento nuevo, nunca editando el original."""

from abc import ABC, abstractmethod
from datetime import date, datetime
from typing import Iterable, Optional

from .entities import Movimiento, ResumenInventario
from .value_objects import TipoMovimiento


class MovimientoRepository(ABC):
    @abstractmethod
    def obtener_por_id(self, movimiento_id: int) -> Optional[Movimiento]:
        ...

    @abstractmethod
    def listar(
        self,
        herramienta_id: Optional[int] = None,
        sucursal_id: Optional[int] = None,
        desde: int = 0,
        limite: Optional[int] = None,
    ) -> list[Movimiento]:
        """Historial, del más reciente al más antiguo, con filtros opcionales.
        `desde`/`limite`: la porción que se pide (para paginar)."""
        ...

    @abstractmethod
    def contar(self, herramienta_id: Optional[int] = None, sucursal_id: Optional[int] = None) -> int:
        """Cuántos movimientos hay con esos filtros."""
        ...

    @abstractmethod
    def listar_del_dia(self, sucursal_id: int, fecha: date) -> list[Movimiento]:
        """Movimientos de una sucursal en un día calendario de la zona
        horaria del negocio (TIME_ZONE), del más antiguo al más reciente.
        Insumo del cierre diario (HU14)."""
        ...

    @abstractmethod
    def unidades_por_tipo(
        self, herramienta_id: int, sucursal_id: int
    ) -> dict[TipoMovimiento, int]:
        """Total de unidades registradas por tipo de movimiento para una
        herramienta en una sucursal (insumo de domain/stock.py)."""
        ...

    @abstractmethod
    def unidades_por_herramienta(
        self, tipos: Iterable[TipoMovimiento], desde: datetime
    ) -> dict[int, int]:
        """Total de unidades de los tipos indicados registradas desde una
        fecha, por herramienta (todas las sucursales). Ej.: ventas de los
        últimos 12 meses para EOQ y ABC. Qué tipos cuentan lo decide el
        dominio (stock.TIPOS_QUE_CUENTAN_COMO_DEMANDA), no el repositorio."""
        ...

    @abstractmethod
    def unidades_por_herramienta_y_sucursal(
        self, tipos: Iterable[TipoMovimiento], desde: datetime
    ) -> dict[tuple[int, int], int]:
        """Lo mismo que unidades_por_herramienta, pero separado por
        sucursal: {(herramienta_id, sucursal_id): unidades}. Insumo del EOQ
        y el ROP por sucursal."""
        ...

    @abstractmethod
    def resumen_inventario(self) -> list[ResumenInventario]:
        """Un resumen por cada par herramienta/sucursal que tenga al menos
        un movimiento (insumo del panel y de los reportes)."""
        ...

    @abstractmethod
    def bloquear_stock(self, herramienta_id: int) -> None:
        """Impide que otra operación modifique el stock de esta herramienta
        hasta que termine la actual. Evita que dos salidas simultáneas
        pasen ambas la validación y dejen el stock en negativo."""
        ...

    @abstractmethod
    def guardar(self, movimiento: Movimiento) -> Movimiento:
        """Solo altas: el movimiento debe venir con id=None."""
        ...
