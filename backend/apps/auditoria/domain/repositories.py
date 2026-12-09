"""Puerto de repositorio del historial de modificaciones (solo lectura:
el historial lo escriben los signals de infraestructura, nunca un caso de
uso). Ver justificación en apps/usuarios/domain/repositories.py."""

from abc import ABC, abstractmethod
from typing import Optional

from .entities import AlcanceSucursal, FiltroHistorial, OpcionFiltro, RegistroHistorial


class HistorialRepository(ABC):
    @abstractmethod
    def buscar(self, filtro: FiltroHistorial, desde: int, limite: int) -> tuple[int, list[RegistroHistorial]]:
        """(total que cumple el filtro, registros [desde, desde+limite)),
        del más reciente al más antiguo. Respeta filtro.alcance."""
        ...

    @abstractmethod
    def tablas(self, alcance: Optional[AlcanceSucursal] = None) -> list[OpcionFiltro]:
        """Tablas que aparecen en el historial (valor = etiqueta del modelo),
        contando solo los registros dentro del alcance."""
        ...

    @abstractmethod
    def autores(self, alcance: Optional[AlcanceSucursal] = None) -> list[OpcionFiltro]:
        """Usuarios que aparecen como autores (valor = id del usuario),
        contando solo los registros dentro del alcance."""
        ...
