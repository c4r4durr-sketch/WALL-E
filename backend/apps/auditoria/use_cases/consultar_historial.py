"""
Casos de uso de consulta del historial de modificaciones (HU13): búsqueda
paginada con filtros y las opciones para armar esos filtros.

Puros: reciben el repositorio como interfaz. Reglas que viven acá:
  - solo Administrador y Supervisor consultan (el historial es oculto
    para el Empleado);
  - el Administrador ve todo; el Supervisor, solo lo de su sucursal y el
    catálogo común, sin los cambios de cuentas de usuario (N° 17). Vale
    igual para la consulta, el Excel y las opciones de los filtros;
  - `desde` no puede ser posterior a `hasta`;
  - páginas de TAMANO_PAGINA registros (máximo TAMANO_MAXIMO);
  - en una edición se informa qué campos cambiaron.
El historial es de solo lectura: no hay casos de uso para modificarlo.
"""

from dataclasses import replace
from typing import Optional

from apps.usuarios.domain.entities import Actor
from apps.usuarios.domain.value_objects import Rol

from ..domain.entities import AlcanceSucursal, FiltroHistorial, OpcionFiltro, PaginaHistorial, RegistroHistorial
from ..domain.exceptions import ConsultaNoPermitidaError, FiltroInvalidoError
from ..domain.repositories import HistorialRepository
from ..domain.value_objects import CAMPOS_AUTOMATICOS, AccionAuditoria, OrigenHistorial

TAMANO_PAGINA = 25
TAMANO_MAXIMO = 100
# Exportación a Excel (HU25): los más recientes, hasta este tope.
EXPORTACION_MAXIMA = 5000
ROLES_CON_ACCESO = frozenset({Rol.ADMINISTRADOR, Rol.SUPERVISOR})
ETIQUETA_ACCION = {
    AccionAuditoria.INSERT: "Alta",
    AccionAuditoria.UPDATE: "Edición",
    AccionAuditoria.DELETE: "Baja",
}
ETIQUETA_ORIGEN = {
    OrigenHistorial.USUARIOS: "Usuarios",
    OrigenHistorial.COMANDOS: "Comandos",
}


def _exigir_acceso(actor: Actor) -> None:
    if Rol(actor.rol) not in ROLES_CON_ACCESO:
        raise ConsultaNoPermitidaError()


def alcance_del_actor(actor: Actor) -> Optional[AlcanceSucursal]:
    """None (todo) para el Administrador; su sucursal para el Supervisor."""
    if Rol(actor.rol) == Rol.ADMINISTRADOR:
        return None
    return AlcanceSucursal(actor.sucursal_id)


def campos_cambiados(registro: RegistroHistorial) -> tuple[str, ...]:
    """Campos cuyo valor difiere entre antes y después (solo ediciones),
    sin contar los que Django actualiza solo."""
    if registro.accion != AccionAuditoria.UPDATE:
        return ()
    antes = registro.datos_anteriores or {}
    despues = registro.datos_nuevos or {}
    return tuple(sorted(
        c for c in (antes.keys() | despues.keys()) - CAMPOS_AUTOMATICOS if antes.get(c) != despues.get(c)
    ))


def _validar(actor: Actor, filtro: FiltroHistorial) -> FiltroHistorial:
    """Revisa permisos y fechas, y devuelve el filtro con el alcance del
    rol (el que traiga quien llama se ignora)."""
    _exigir_acceso(actor)
    if filtro.desde and filtro.hasta and filtro.desde > filtro.hasta:
        raise FiltroInvalidoError({"desde": "La fecha inicial no puede ser posterior a la final."})
    return replace(filtro, alcance=alcance_del_actor(actor))


def consultar_historial(
    repo: HistorialRepository,
    actor: Actor,
    filtro: FiltroHistorial,
    pagina: int = 1,
    tamano: int = TAMANO_PAGINA,
) -> PaginaHistorial:
    filtro = _validar(actor, filtro)
    pagina = max(1, pagina)
    tamano = min(max(1, tamano), TAMANO_MAXIMO)
    total, registros = repo.buscar(filtro, desde=(pagina - 1) * tamano, limite=tamano)
    return PaginaHistorial(
        total=total,
        pagina=pagina,
        tamano=tamano,
        resultados=tuple(replace(r, campos_cambiados=campos_cambiados(r)) for r in registros),
    )


def opciones_de_filtro(repo: HistorialRepository, actor: Actor) -> dict[str, list[OpcionFiltro]]:
    _exigir_acceso(actor)
    alcance = alcance_del_actor(actor)
    return {
        "tablas": repo.tablas(alcance),
        "usuarios": repo.autores(alcance),
        "acciones": [OpcionFiltro(a.value, ETIQUETA_ACCION[a]) for a in AccionAuditoria],
        "origenes": [OpcionFiltro(o.value, ETIQUETA_ORIGEN[o]) for o in OrigenHistorial],
    }


def exportar_historial(
    repo: HistorialRepository, actor: Actor, filtro: FiltroHistorial, limite: int = EXPORTACION_MAXIMA
) -> PaginaHistorial:
    """HU25: todos los registros del filtro (no una página), del más
    reciente al más antiguo, hasta `limite`. Mismos permisos y reglas que la
    consulta; `total` dice cuántos hay en realidad, por si se cortó."""
    filtro = _validar(actor, filtro)
    total, registros = repo.buscar(filtro, desde=0, limite=limite)
    return PaginaHistorial(
        total=total, pagina=1, tamano=limite,
        resultados=tuple(replace(r, campos_cambiados=campos_cambiados(r)) for r in registros),
    )
