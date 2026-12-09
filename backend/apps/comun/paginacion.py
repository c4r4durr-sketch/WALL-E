"""
Paginación de listas largas (movimientos y transferencias, N° 19 de la
auditoría). Pura: la usan los casos de uso; los repositorios reciben
`desde` y `limite` y cuentan el total por separado.
"""

from dataclasses import dataclass, field
from typing import Generic, TypeVar

T = TypeVar("T")

TAMANO_PAGINA = 50
TAMANO_MAXIMO = 100


@dataclass(frozen=True)
class Pagina(Generic[T]):
    total: int
    pagina: int
    tamano: int
    resultados: tuple[T, ...] = field(default_factory=tuple)

    @property
    def paginas(self) -> int:
        return max(1, -(-self.total // self.tamano))


def normalizar(pagina: int, tamano: int) -> tuple[int, int, int]:
    """Página desde 1 y tamaño entre 1 y TAMANO_MAXIMO. Devuelve
    (pagina, tamano, desde)."""
    pagina = max(1, pagina)
    tamano = min(max(1, tamano), TAMANO_MAXIMO)
    return pagina, tamano, (pagina - 1) * tamano
