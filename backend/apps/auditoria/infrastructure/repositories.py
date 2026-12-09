"""Implementación concreta (ORM) del repositorio de historial, de solo
lectura. Único lugar de auditoría que traduce entre el modelo ORM y la
entidad de dominio."""

from typing import Optional

from django.apps import apps
from django.db.models import Q

from ..domain.entities import AlcanceSucursal, FiltroHistorial, OpcionFiltro, RegistroHistorial
from ..domain.repositories import HistorialRepository
from ..domain.value_objects import AUTORES_DE_COMANDOS, AccionAuditoria, OrigenHistorial
from .models import HistorialModificacion


def _nombre_de_tabla(etiqueta: str) -> str:
    """'catalogo.Herramienta' -> 'Herramientas' (verbose_name_plural del
    modelo). Si el modelo ya no existe, se muestra la etiqueta tal cual."""
    try:
        return str(apps.get_model(etiqueta)._meta.verbose_name_plural).capitalize()
    except (LookupError, ValueError):
        return etiqueta


def _a_entidad(modelo: HistorialModificacion) -> RegistroHistorial:
    return RegistroHistorial(
        id=modelo.id,
        fecha=modelo.fecha,
        tabla=modelo.tabla_afectada,
        tabla_nombre=_nombre_de_tabla(modelo.tabla_afectada),
        registro_id=modelo.registro_id,
        accion=AccionAuditoria(modelo.accion),
        usuario_id=modelo.usuario_id,
        usuario_username=modelo.usuario_username,
        datos_anteriores=modelo.datos_anteriores,
        datos_nuevos=modelo.datos_nuevos,
    )


# Alcance de una sucursal (N° 17). Lista blanca: una tabla auditada nueva
# queda fuera para el Supervisor hasta que se diga acá a quién pertenece.
TABLAS_COMUNES = ("catalogo.Herramienta", "proveedores.Proveedor")
TABLAS_CON_SUCURSAL = ("movimientos.Movimiento", "catalogo.Promocion")
TABLA_TRANSFERENCIAS = "transferencias.Transferencia"
TABLA_SUCURSALES = "usuarios.Sucursal"
# usuarios.Usuario (las cuentas, con datos personales) no entra nunca.


def _de_la_sucursal(campo: str, sucursal_id: int) -> Q:
    # Antes o después del cambio: un alta solo tiene datos nuevos y una
    # baja solo anteriores. Los datos guardan las FKs como <campo>_id.
    return Q(**{f"datos_nuevos__{campo}": sucursal_id}) | Q(**{f"datos_anteriores__{campo}": sucursal_id})


def _condicion_de_alcance(alcance: Optional[AlcanceSucursal]) -> Q:
    if alcance is None:
        return Q()
    condicion = Q(tabla_afectada__in=TABLAS_COMUNES)
    sucursal_id = alcance.sucursal_id
    if sucursal_id is None:
        return condicion
    condicion |= Q(tabla_afectada__in=TABLAS_CON_SUCURSAL) & _de_la_sucursal("sucursal_id", sucursal_id)
    # Una transferencia es de las dos sucursales: la ven ambos Supervisores.
    condicion |= Q(tabla_afectada=TABLA_TRANSFERENCIAS) & (
        _de_la_sucursal("sucursal_origen_id", sucursal_id) | _de_la_sucursal("sucursal_destino_id", sucursal_id)
    )
    condicion |= Q(tabla_afectada=TABLA_SUCURSALES, registro_id=str(sucursal_id))
    return condicion


class HistorialRepositoryDjango(HistorialRepository):
    def buscar(self, filtro: FiltroHistorial, desde: int, limite: int) -> tuple[int, list[RegistroHistorial]]:
        condiciones = _condicion_de_alcance(filtro.alcance)
        # fecha__date compara en TIME_ZONE (La Paz), no en UTC; usa el
        # índice por fecha.
        if filtro.desde:
            condiciones &= Q(fecha__date__gte=filtro.desde)
        if filtro.hasta:
            condiciones &= Q(fecha__date__lte=filtro.hasta)
        if filtro.usuario_id is not None:
            condiciones &= Q(usuario_id=filtro.usuario_id)
        if filtro.tabla:
            condiciones &= Q(tabla_afectada=filtro.tabla)
        if filtro.accion:
            condiciones &= Q(accion=AccionAuditoria(filtro.accion).value)
        if filtro.origen:
            # Sin usuario y sin nombre (o firmado por cargar_demo). Un
            # usuario borrado también deja la FK en NULL, pero conserva su
            # nombre: sigue contando como cambio de un usuario.
            de_comandos = Q(usuario__isnull=True, usuario_username__in=AUTORES_DE_COMANDOS)
            condiciones &= de_comandos if filtro.origen == OrigenHistorial.COMANDOS else ~de_comandos
        consulta = HistorialModificacion.objects.filter(condiciones).order_by("-fecha", "-id")
        total = consulta.count()
        return total, [_a_entidad(m) for m in consulta[desde:desde + limite]]

    def tablas(self, alcance: Optional[AlcanceSucursal] = None) -> list[OpcionFiltro]:
        # order_by() vacío: el orden por defecto del modelo (-fecha) entraría
        # en el SELECT DISTINCT y repetiría cada tabla una vez por fecha.
        etiquetas = (
            HistorialModificacion.objects.filter(_condicion_de_alcance(alcance))
            .order_by().values_list("tabla_afectada", flat=True).distinct()
        )
        return sorted(
            (OpcionFiltro(e, _nombre_de_tabla(e)) for e in etiquetas), key=lambda o: o.texto
        )

    def autores(self, alcance: Optional[AlcanceSucursal] = None) -> list[OpcionFiltro]:
        filas = (
            HistorialModificacion.objects.filter(_condicion_de_alcance(alcance), usuario__isnull=False)
            .values_list("usuario_id", "usuario__username")
            .distinct()
            .order_by("usuario__username")
        )
        return [OpcionFiltro(str(usuario_id), username) for usuario_id, username in filas]
